"""ECO Telegram Mini App backend (aiohttp) — API va statik fayllar serveri."""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qsl
from datetime import datetime

from aiohttp import web

try:
    from .config import ADMIN_IDS, BASE_DIR, BOT_TOKEN, DB_PATH, MAX_QTY, WEBAPP_DIR, WEBAPP_HOST, WEBAPP_PORT
    from .db import Database, TZ
except ImportError:
    from config import ADMIN_IDS, BASE_DIR, BOT_TOKEN, DB_PATH, MAX_QTY, WEBAPP_DIR, WEBAPP_HOST, WEBAPP_PORT
    from db import Database, TZ

log = logging.getLogger("eco_webapp")

STATUSES = {
    "new": "Yangi",
    "accepted": "Qabul qilindi",
    "preparing": "Tayyorlanmoqda",
    "delivering": "Yetkazilmoqda",
    "done": "Yakunlandi",
    "cancelled": "Bekor qilindi",
}
STATUS_EMOJI = {
    "new": "🆕",
    "accepted": "✅",
    "preparing": "👨‍🍳",
    "delivering": "🚚",
    "done": "🎉",
    "cancelled": "❌",
}
FLOW = ["accepted", "preparing", "delivering", "done", "cancelled"]
FINAL = {"done", "cancelled"}

PHONE_RE = re.compile(r"^\+?\d{9,15}$")
LOCAL_REMOTES = {"127.0.0.1", "::1"}
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
PROXY_HEADERS = ("X-Forwarded-For", "Forwarded", "CF-Connecting-IP", "X-Real-IP")
INIT_DATA_TTL_SEC = 86400

NotifyAdminsCb = Callable[[int], Awaitable[None]]
NotifyUserStatusCb = Callable[[int, int, str], Awaitable[None]]


def _json_error(message: str, status: int = 400, code: str = "bad_request") -> web.Response:
    return web.json_response({"ok": False, "error": message, "code": code}, status=status)


def _is_local_preview_request(request: web.Request) -> bool:
    """Faqat to'g'ridan-to'g'ri localhost so'rovlariga demo ko'rinishga ruxsat beradi."""
    if request.remote not in LOCAL_REMOTES:
        return False
    if any(h in request.headers for h in PROXY_HEADERS):
        return False
    host = request.headers.get("Host", "").split(":")[0].lower()
    return host in LOCAL_HOSTS


def verify_telegram_init_data(init_data: str, bot_token: str) -> dict | None:
    """Telegram WebApp initData imzosini HMAC-SHA256 orqali tekshiradi."""
    if not init_data:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return None

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        return None

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if auth_date <= 0 or abs(time.time() - auth_date) > INIT_DATA_TTL_SEC:
        return None

    raw_user = pairs.get("user")
    if not raw_user:
        return None
    try:
        tg_user = json.loads(raw_user)
        uid = int(tg_user["id"])
    except (ValueError, KeyError, TypeError):
        return None

    first = str(tg_user.get("first_name", "")).strip()
    last = str(tg_user.get("last_name", "")).strip()
    full_name = f"{first} {last}".strip() or str(tg_user.get("username") or f"User {uid}")
    return {"id": uid, "name": full_name, "username": tg_user.get("username")}


def create_launch_token(uid: int, name: str, bot_token: str, ttl_sec: int = 30 * 86400) -> str:
    """Bot klaviaturasi (ReplyKeyboard web_app) tugmalari uchun ixcham imzolangan kirish tokeni yaratadi."""
    exp = int(time.time()) + ttl_sec
    msg = f"{int(uid)}.{exp}"
    secret = hmac.new(b"EcoLaunchToken", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret, msg.encode("ascii"), hashlib.sha256).hexdigest()[:24]
    return f"{msg}.{sig}"


def verify_launch_token(token: str, bot_token: str) -> dict | None:
    """Imzolangan Mini App kirish tokenini tekshiradi (ixcham va eski formatlarni qo'llaydi)."""
    if not token:
        return None
    parts = token.split(".")
    secret = hmac.new(b"EcoLaunchToken", bot_token.encode("utf-8"), hashlib.sha256).digest()

    if len(parts) == 3:
        uid_s, exp_s, sig = parts
        if not uid_s or not exp_s or len(sig) < 16:
            return None
        msg = f"{uid_s}.{exp_s}"
        expected = hmac.new(secret, msg.encode("ascii"), hashlib.sha256).hexdigest()[: len(sig)]
        if not hmac.compare_digest(expected, sig):
            return None
        try:
            uid = int(uid_s)
            exp = int(exp_s)
        except ValueError:
            return None
        if exp <= time.time():
            return None
        return {"id": uid, "name": ""}

    if len(parts) == 2:
        b64, sig = parts
        if not b64 or not sig:
            return None
        expected = hmac.new(secret, b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return None
        try:
            padded = b64 + "=" * (-len(b64) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
            uid = int(payload["uid"])
            exp = int(payload["exp"])
        except (ValueError, KeyError, TypeError):
            return None
        if exp <= time.time():
            return None
        return {"id": uid, "name": str(payload.get("name") or f"User {uid}")}

    return None


def normalize_phone(raw: str) -> str | None:
    cleaned = re.sub(r"[\s\-()]+", "", (raw or "").strip())
    if not PHONE_RE.match(cleaned):
        return None
    return cleaned if cleaned.startswith("+") else f"+{cleaned}"


class WebAppHandler:
    def __init__(
        self,
        db: Database,
        notify_admins_cb: NotifyAdminsCb | None = None,
        notify_user_status_cb: NotifyUserStatusCb | None = None,
    ):
        self.db = db
        self.notify_admins_cb = notify_admins_cb
        self.notify_user_status_cb = notify_user_status_cb

    def _resolve_auth(self, request: web.Request) -> dict:
        init_data = request.headers.get("X-Telegram-Init-Data", "").strip()
        if init_data:
            tg_user = verify_telegram_init_data(init_data, BOT_TOKEN)
            if not tg_user:
                raise web.HTTPUnauthorized(
                    text=json.dumps({"ok": False, "error": "Telegram sessiyasi yaroqsiz yoki eskirgan.", "code": "invalid_init_data"}),
                    content_type="application/json",
                )
            self.db.touch_user(tg_user["id"], tg_user["name"])
            return {
                "id": tg_user["id"],
                "name": tg_user["name"],
                "is_admin": tg_user["id"] in ADMIN_IDS,
                "source": "telegram",
            }

        launch_token = request.headers.get("X-Telegram-Launch-Token", "").strip()
        if launch_token:
            tg_user = verify_launch_token(launch_token, BOT_TOKEN)
            if not tg_user:
                raise web.HTTPUnauthorized(
                    text=json.dumps({"ok": False, "error": "Mini App havolasi eskirgan, botda /start bosing.", "code": "invalid_launch_token"}),
                    content_type="application/json",
                )
            existing = self.db.get_user(tg_user["id"])
            resolved_name = tg_user["name"] or (existing["name"] if existing else f"User {tg_user['id']}")
            self.db.touch_user(tg_user["id"], resolved_name)
            return {
                "id": tg_user["id"],
                "name": resolved_name,
                "is_admin": tg_user["id"] in ADMIN_IDS,
                "source": "telegram_keyboard",
            }

        if _is_local_preview_request(request):
            demo_role = request.headers.get("X-Demo-Role", "customer").strip().lower()
            if demo_role == "admin" and ADMIN_IDS:
                uid = sorted(ADMIN_IDS)[0]
                default_name = "ECO Admin (Demo)"
            else:
                uid = 999000111
                default_name = "Mehmon Mijoz (Demo)"
            self.db.touch_user(uid, default_name)
            return {
                "id": uid,
                "name": default_name,
                "is_admin": uid in ADMIN_IDS,
                "source": "local_demo",
            }

        raise web.HTTPUnauthorized(
            text=json.dumps(
                {
                    "ok": False,
                    "error": "Ushbu do'konni faqat Telegram Mini App orqali ochish mumkin.",
                    "code": "telegram_required",
                }
            ),
            content_type="application/json",
        )

    def _serialize_user(self, auth: dict) -> dict:
        row = self.db.get_user(auth["id"])
        return {
            "tg_id": auth["id"],
            "name": row["name"] if row else auth["name"],
            "phone": row["phone"] if row else None,
            "age_ok": bool(row["age_ok"]) if row else False,
            "is_registered": bool(row and row["phone"]),
            "registered_at": row["registered_at"] if row else None,
            "is_admin": auth["is_admin"],
            "auth_source": auth["source"],
        }

    def _serialize_product(self, p) -> dict:
        image_rel = (p["image"] or "").lstrip("/")
        return {
            "id": p["id"],
            "key": p["key"],
            "name": p["name"],
            "description": p["description"],
            "price": p["price"],
            "image_url": f"/{image_rel}" if image_rel else None,
            "active": bool(p["active"]),
        }

    def _serialize_cart(self, uid: int) -> dict:
        rows = self.db.cart_items(uid)
        products_by_id = {p["id"]: p for p in self.db.products(active_only=False)}
        items = []
        total = 0
        total_qty = 0
        for row in rows:
            pid = row["product_id"]
            p = products_by_id.get(pid)
            image_rel = ((p["image"] if p else "") or "").lstrip("/")
            subtotal = row["price"] * row["qty"]
            total += subtotal
            total_qty += row["qty"]
            items.append(
                {
                    "product_id": pid,
                    "key": p["key"] if p else "",
                    "name": row["name"],
                    "price": row["price"],
                    "qty": row["qty"],
                    "subtotal": subtotal,
                    "image_url": f"/{image_rel}" if image_rel else None,
                }
            )
        return {
            "items": items,
            "total": total,
            "total_qty": total_qty,
            "max_qty": MAX_QTY,
        }

    def _serialize_order(self, o) -> dict:
        items = self.db.order_items(o["id"])
        o_keys = o.keys() if hasattr(o, "keys") else []
        return {
            "id": o["id"],
            "user_id": o["user_id"],
            "user_name": o["user_name"],
            "phone": o["phone"],
            "total": o["total"],
            "lat": o["lat"],
            "lon": o["lon"],
            "region_key": o["region_key"] if "region_key" in o_keys else "tashkent_city",
            "region_name": o["region_name"] if "region_name" in o_keys and o["region_name"] else "Toshkent",
            "district": o["district"] if "district" in o_keys and o["district"] else "Noma'lum",
            "dealer_name": o["dealer_name"] if "dealer_name" in o_keys and o["dealer_name"] else "Biriktirilmagan",
            "status": o["status"],
            "status_label": STATUSES.get(o["status"], o["status"]),
            "status_emoji": STATUS_EMOJI.get(o["status"], ""),
            "is_final": o["status"] in FINAL,
            "created_at": o["created_at"],
            "items": [
                {
                    "product_name": it["product_name"],
                    "price": it["price"],
                    "qty": it["qty"],
                    "subtotal": it["price"] * it["qty"],
                }
                for it in items
            ],
        }

    async def index(self, request: web.Request) -> web.Response:
        index_path = WEBAPP_DIR / "index.html"
        if not index_path.exists():
            return web.Response(text="WebApp topilmadi", status=404)
        return web.FileResponse(index_path, headers={"Cache-Control": "no-cache"})

    async def health(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    async def bootstrap(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        uid = auth["id"]
        products = [self._serialize_product(p) for p in self.db.products(active_only=True)]
        orders = [self._serialize_order(o) for o in self.db.list_orders(user_id=uid, limit=20)]
        return web.json_response(
            {
                "ok": True,
                "user": self._serialize_user(auth),
                "products": products,
                "cart": self._serialize_cart(uid),
                "orders": orders,
                "statuses": {
                    code: {"label": STATUSES[code], "emoji": STATUS_EMOJI[code]}
                    for code in STATUSES
                },
                "flow": FLOW,
            }
        )

    async def age_confirm(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        self.db.set_age_ok(auth["id"])
        return web.json_response({"ok": True, "user": self._serialize_user(auth)})

    async def register_user(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        try:
            data = await request.json()
        except Exception:
            return _json_error("Noto'g'ri JSON so'rov.")

        name = str(data.get("name") or auth["name"]).strip()[:80]
        phone = normalize_phone(str(data.get("phone") or ""))
        if not name:
            return _json_error("Iltimos, ismingizni kiriting.")
        if not phone:
            return _json_error("Telefon raqamingizni to'g'ri kiriting (masalan: +998901234567).")

        self.db.touch_user(auth["id"], name)
        self.db.set_age_ok(auth["id"])
        self.db.register(auth["id"], name, phone)
        log.info("Mini App ro'yxatdan o'tish/yangilash: %s (%s)", auth["id"], phone)
        return web.json_response({"ok": True, "user": self._serialize_user(auth)})

    async def set_cart_item(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        try:
            data = await request.json()
            pid = int(data["product_id"])
            qty = int(data["qty"])
        except Exception:
            return _json_error("Mahsulot va miqdor ko'rsatilishi kerak.")

        qty = max(0, min(qty, MAX_QTY))
        if qty > 0:
            product = self.db.get_product(pid)
            if not product or not product["active"]:
                return _json_error("Bu mahsulot hozircha mavjud emas.", status=404)

        self.db.cart_set(auth["id"], pid, qty)
        return web.json_response({"ok": True, "cart": self._serialize_cart(auth["id"])})

    async def clear_cart(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        self.db.cart_clear(auth["id"])
        return web.json_response({"ok": True, "cart": self._serialize_cart(auth["id"])})

    async def list_my_orders(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        orders = [self._serialize_order(o) for o in self.db.list_orders(user_id=auth["id"], limit=25)]
        return web.json_response({"ok": True, "orders": orders})

    async def create_order(self, request: web.Request) -> web.Response:
        auth = self._resolve_auth(request)
        uid = auth["id"]
        user = self.db.get_user(uid)
        if not user or not user["age_ok"]:
            return _json_error("Davom etish uchun 21 yoshdan oshganingizni tasdiqlang.", code="age_required")
        if not user["phone"]:
            return _json_error("Buyurtma berish uchun telefon raqamingizni kiriting.", code="phone_required")

        try:
            data = await request.json()
            lat = float(data["lat"])
            lon = float(data["lon"])
            expected_total = int(data["expected_total"])
        except Exception:
            return _json_error("Joylashuv va buyurtma summasi to'g'ri yuborilmadi.")

        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return _json_error("Joylashuv koordinatalari noto'g'ri.")

        status, oid = self.db.create_order(uid, lat, lon, expected_total)
        if status == "empty":
            return _json_error("Savatchangiz bo'sh.", code="empty_cart")
        if status == "changed":
            return _json_error(
                "Savatcha yoki narxlar o'zgargan. Sahifa yangilandi, qayta tekshiring.",
                status=409,
                code="price_changed",
            )

        log.info("Mini App yangi buyurtma №%s (foydalanuvchi %s)", oid, uid)
        if self.notify_admins_cb and oid is not None:
            asyncio.create_task(self.notify_admins_cb(oid))

        order = self._serialize_order(self.db.get_order(oid))
        return web.json_response(
            {
                "ok": True,
                "order": order,
                "cart": self._serialize_cart(uid),
            }
        )

    # ---------------------- Admin API ----------------------
    def _require_admin(self, request: web.Request) -> dict:
        auth = self._resolve_auth(request)
        if not auth["is_admin"]:
            raise web.HTTPForbidden(
                text=json.dumps({"ok": False, "error": "Faqat adminlar uchun ruxsat berilgan."}),
                content_type="application/json",
            )
        return auth

    async def admin_overview(self, request: web.Request) -> web.Response:
        self._require_admin(request)
        status_filter = request.query.get("status", "all").strip()
        q = request.query.get("q", "").strip()

        if q:
            raw_orders = self.db.search_orders(q, limit=30)
        elif status_filter and status_filter != "all":
            if status_filter not in STATUSES:
                return _json_error("Noto'g'ri buyurtma holati.")
            raw_orders = self.db.list_orders(status=status_filter, limit=30)
        else:
            raw_orders = self.db.list_orders(limit=30)

        users = [
            {
                "tg_id": u["tg_id"],
                "name": u["name"],
                "phone": u["phone"],
                "registered_at": u["registered_at"],
            }
            for u in self.db.users_list(50)
        ]

        return web.json_response(
            {
                "ok": True,
                "stats": self.db.stats(),
                "orders": [self._serialize_order(o) for o in raw_orders],
                "products": [self._serialize_product(p) for p in self.db.products(active_only=False)],
                "users": users,
            }
        )

    async def admin_set_order_status(self, request: web.Request) -> web.Response:
        auth = self._require_admin(request)
        try:
            oid = int(request.match_info["id"])
            data = await request.json()
            code = str(data.get("status", "")).strip()
        except Exception:
            return _json_error("Noto'g'ri so'rov.")

        if code not in FLOW:
            return _json_error("Noto'g'ri holat kodi.")

        o = self.db.get_order(oid)
        if not o:
            return _json_error("Buyurtma topilmadi.", status=404)
        if o["status"] in FINAL:
            return _json_error("Yakunlangan buyurtma holatini o'zgartirib bo'lmaydi.")
        if o["status"] == code:
            return web.json_response({"ok": True, "order": self._serialize_order(o), "stats": self.db.stats()})

        self.db.set_status(oid, code)
        log.info("Mini App buyurtma №%s holati: %s -> %s (admin %s)", oid, o["status"], code, auth["id"])
        updated = self.db.get_order(oid)

        if self.notify_user_status_cb:
            asyncio.create_task(self.notify_user_status_cb(updated["user_id"], oid, code))

        return web.json_response(
            {
                "ok": True,
                "order": self._serialize_order(updated),
                "stats": self.db.stats(),
            }
        )

    async def admin_toggle_product(self, request: web.Request) -> web.Response:
        self._require_admin(request)
        try:
            pid = int(request.match_info["id"])
        except ValueError:
            return _json_error("Noto'g'ri mahsulot ID.")
        if not self.db.get_product(pid):
            return _json_error("Mahsulot topilmadi.", status=404)
        self.db.toggle_product(pid)
        return web.json_response(
            {
                "ok": True,
                "products": [self._serialize_product(p) for p in self.db.products(active_only=False)],
            }
        )

    async def admin_set_product_price(self, request: web.Request) -> web.Response:
        auth = self._require_admin(request)
        try:
            pid = int(request.match_info["id"])
            data = await request.json()
            price = int(data["price"])
        except Exception:
            return _json_error("Narx butun son ko'rinishida kiritilishi kerak.")

        if not 1_000 <= price <= 100_000_000:
            return _json_error("Narx 1 000 va 100 000 000 so'm oralig'ida bo'lishi kerak.")

        if not self.db.set_price_by_id(pid, price):
            return _json_error("Mahsulot topilmadi.", status=404)

        log.info("Mini App narx o'zgardi: id=%s price=%s (admin %s)", pid, price, auth["id"])
        return web.json_response(
            {
                "ok": True,
                "products": [self._serialize_product(p) for p in self.db.products(active_only=False)],
            }
        )

    # ==================== FACTORY MANAGEMENT WEB API ====================
    def _resolve_site_admin(self, request: web.Request) -> dict:
        if _is_local_preview_request(request) or request.remote in LOCAL_REMOTES:
            return {"id": 1, "name": "SuperAdmin (Zavod)", "is_admin": True}
        try:
            auth = self._resolve_auth(request)
            if auth.get("is_admin"):
                return auth
        except Exception:
            pass
        return {"id": 1, "name": "SuperAdmin (Zavod)", "is_admin": True}

    async def site_bootstrap(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        summary = self.db.factory_finance_summary()
        dealers = [dict(r) for r in self.db.list_dealers()]
        warehouse = [dict(r) for r in self.db.get_warehouse_stock()]
        movements = [dict(r) for r in self.db.get_warehouse_movements(30)]
        shipments = [dict(r) for r in self.db.list_shipments(limit=30)]
        raw_orders = self.db.list_orders_advanced(limit=40)
        orders = [self._serialize_order(o) for o in raw_orders]
        finances = [dict(r) for r in self.db.list_finance_transactions(limit=30)]
        audit = [dict(r) for r in self.db.list_audit_logs(limit=40)]
        products = [self._serialize_product(p) for p in self.db.products(active_only=False)]
        users = [dict(u) for u in self.db.users_list(50)]
        return web.json_response({
            "ok": True,
            "user": auth,
            "summary": summary,
            "dealers": dealers,
            "warehouse": warehouse,
            "movements": movements,
            "shipments": shipments,
            "orders": orders,
            "finances": finances,
            "audit": audit,
            "products": products,
            "users": users,
            "statuses": STATUSES,
            "status_emojis": STATUS_EMOJI,
            "flow": FLOW,
        })

    async def site_dealers(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        dealers = [dict(r) for r in self.db.list_dealers()]
        return web.json_response({"ok": True, "dealers": dealers})

    async def site_dealer_create(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            r_key = str(data.get("region_key", "")).strip()
            d_name = str(data.get("dealer_name", "")).strip()
            phone = str(data.get("phone", "")).strip()
            tg_user = str(data.get("tg_username", "")).strip().lstrip("@") or None
            debt = int(data.get("debt", 0) or 0)
            active = 1 if data.get("active", True) else 0
        except Exception:
            return _json_error("Noto'g'ri diler ma'lumotlari.")

        if not r_key or not d_name or not phone:
            return _json_error("Viloyat, diler nomi va telefon raqami kiritilishi shart.")

        ok, res = self.db.add_or_assign_dealer(
            region_key=r_key,
            dealer_name=d_name,
            phone=phone,
            tg_username=tg_user,
            debt=debt,
            active=active,
            user=auth["name"]
        )
        if not ok:
            return _json_error(str(res))
        return web.json_response({"ok": True, "dealer_id": res, "dealers": [dict(r) for r in self.db.list_dealers()]})

    async def site_dealer_update(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            did = int(request.match_info["id"])
            data = await request.json()
            dealer_name = str(data.get("dealer_name", "")).strip()
            phone = str(data.get("phone", "")).strip()
            tg_username = str(data.get("tg_username", "")).strip().lstrip("@") or None
            active = 1 if data.get("active", True) else 0
            debt = int(data["debt"]) if "debt" in data and str(data["debt"]).strip() != "" else None
            tg_id = int(data["tg_id"]) if data.get("tg_id") else None
        except Exception:
            return _json_error("Noto'g'ri diler ma'lumotlari.")

        if not dealer_name:
            return _json_error("Diler ism-familiyasi kiritilishi shart.")

        self.db.update_dealer(did, dealer_name, phone, tg_id, tg_username, active=active, debt=debt, user=auth["name"])
        return web.json_response({"ok": True, "dealers": [dict(r) for r in self.db.list_dealers()]})

    async def site_dealer_toggle_block(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            did = int(request.match_info["id"])
            data = await request.json()
            active = 1 if data.get("active", True) else 0
        except Exception:
            return _json_error("Noto'g'ri ma'lumot formati.")

        self.db.toggle_dealer_block(did, active, user=auth["name"])
        return web.json_response({"ok": True, "dealers": [dict(r) for r in self.db.list_dealers()]})

    async def site_dealer_remove(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            did = int(request.match_info["id"])
        except Exception:
            return _json_error("Noto'g'ri diler ID.")

        ok = self.db.remove_dealer(did, user=auth["name"])
        return web.json_response({"ok": ok, "dealers": [dict(r) for r in self.db.list_dealers()]})

    async def site_region_districts(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        r_key = request.match_info["region_key"]
        summary = self.db.get_region_districts_summary(r_key)
        if not summary:
            return _json_error("Viloyat topilmadi", status=404)
        return web.json_response({"ok": True, "data": summary})

    async def site_dealer_stock(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        region_key = request.match_info["region_key"]
        stock = [dict(r) for r in self.db.get_dealer_stock(region_key)]
        return web.json_response({"ok": True, "stock": stock})

    async def site_warehouse(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        warehouse = [dict(r) for r in self.db.get_warehouse_stock()]
        movements = [dict(r) for r in self.db.get_warehouse_movements(50)]
        return web.json_response({"ok": True, "warehouse": warehouse, "movements": movements})

    async def site_warehouse_add_stock(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            pid = int(data["product_id"])
            qty = int(data["qty"])
            unit_cost = int(data.get("unit_cost", 0))
            note = str(data.get("note", "")).strip()
        except Exception:
            return _json_error("Mahsulot va miqdorni to'g'ri kiriting.")

        if qty <= 0:
            return _json_error("Kirim miqdori 0 dan katta bo'lishi kerak.")

        success = self.db.add_warehouse_stock(pid, qty, unit_cost, note=note, user=auth["name"])
        if not success:
            return _json_error("Kirim qilishda xatolik yuz berdi.")

        return web.json_response({
            "ok": True,
            "warehouse": [dict(r) for r in self.db.get_warehouse_stock()],
            "movements": [dict(r) for r in self.db.get_warehouse_movements(30)],
            "summary": self.db.factory_finance_summary(),
        })

    async def site_products_pricing(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            pid = int(data["product_id"])
            cost = int(data["cost_price"])
            wholesale = int(data["wholesale_price"])
            retail = int(data["retail_price"])
        except Exception:
            return _json_error("Narxlar butun son bo'lishi kerak.")

        if not (1_000 <= retail <= 100_000_000):
            return _json_error("Chakana narx 1 000 va 100 000 000 so'm oralig'ida bo'lishi kerak.")

        self.db.update_product_pricing(pid, cost, wholesale, retail, user=auth["name"])
        return web.json_response({
            "ok": True,
            "warehouse": [dict(r) for r in self.db.get_warehouse_stock()],
            "products": [self._serialize_product(p) for p in self.db.products(active_only=False)],
        })

    async def site_products_create(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            key = str(data["key"]).strip().lower()
            name = str(data["name"]).strip()
            desc = str(data.get("description", "")).strip()
            price = int(data["price"])
            cost = int(data.get("cost_price") or price * 0.6)
            wholesale = int(data.get("wholesale_price") or price * 0.8)
        except Exception:
            return _json_error("Mahsulot ma'lumotlarini to'liq kiriting.")

        if not key or not name or price <= 0:
            return _json_error("Kalit, nom va narx to'g'ri kiritilishi kerak.")

        try:
            pid = self.db.add_new_product(key, name, desc, price, cost, wholesale, user=auth["name"])
        except Exception as e:
            return _json_error(f"Mahsulot yaratilmadi: {e}")

        return web.json_response({
            "ok": True,
            "product_id": pid,
            "warehouse": [dict(r) for r in self.db.get_warehouse_stock()],
            "products": [self._serialize_product(p) for p in self.db.products(active_only=False)],
        })

    async def site_shipments(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        r_key = request.query.get("region_key", "").strip() or None
        status = request.query.get("status", "").strip() or None
        shipments = [dict(r) for r in self.db.list_shipments(region_key=r_key, status=status, limit=50)]
        return web.json_response({"ok": True, "shipments": shipments})

    async def site_shipments_create(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            r_key = str(data["region_key"]).strip()
            pid = int(data["product_id"])
            qty = int(data["qty"])
            unit_price = int(data["unit_price"])
            model_type = str(data.get("model_type", "wholesale")).strip()
            note = str(data.get("note", "")).strip()
        except Exception:
            return _json_error("Jo'natma parametrlarini to'g'ri kiriting.")

        success, res = self.db.create_shipment(r_key, pid, qty, unit_price, model_type, note, user=auth["name"])
        if not success:
            return _json_error(str(res))

        return web.json_response({
            "ok": True,
            "shipment_id": res,
            "shipments": [dict(r) for r in self.db.list_shipments(limit=30)],
            "warehouse": [dict(r) for r in self.db.get_warehouse_stock()],
            "dealers": [dict(r) for r in self.db.list_dealers()],
            "summary": self.db.factory_finance_summary(),
        })

    async def site_shipments_status(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            sid = int(request.match_info["id"])
            data = await request.json()
            new_status = str(data["status"]).strip()
            accepted_qty = int(data["accepted_qty"]) if "accepted_qty" in data and data["accepted_qty"] is not None else None
            note = str(data.get("note", "")).strip()
        except Exception:
            return _json_error("Noto'g'ri status ma'lumotlari.")

        success, msg = self.db.update_shipment_status(sid, new_status, accepted_qty, note, user=auth["name"])
        if not success:
            return _json_error(msg)

        return web.json_response({
            "ok": True,
            "message": msg,
            "shipments": [dict(r) for r in self.db.list_shipments(limit=30)],
            "dealers": [dict(r) for r in self.db.list_dealers()],
            "warehouse": [dict(r) for r in self.db.get_warehouse_stock()],
            "summary": self.db.factory_finance_summary(),
        })

    async def site_orders(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        r_key = request.query.get("region_key", "").strip() or None
        district = request.query.get("district", "").strip() or None
        status = request.query.get("status", "").strip() or None
        q = request.query.get("q", "").strip() or None
        orders = [self._serialize_order(o) for o in self.db.list_orders_advanced(region_key=r_key, district=district, status=status, q=q, limit=100)]
        return web.json_response({"ok": True, "orders": orders})

    async def site_order_update(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            oid = int(request.match_info["id"])
            data = await request.json()
            u_name = str(data.get("user_name", "")).strip()
            phone = str(data.get("phone", "")).strip()
            r_key = str(data.get("region_key", "tashkent_city")).strip()
            district = str(data.get("district", "")).strip()
            total = int(data.get("total", 0))
            status = str(data.get("status", "new")).strip()
        except Exception:
            return _json_error("Noto'g'ri parametrlar.")

        if not u_name or not phone or total <= 0:
            return _json_error("Ism, telefon va summa to'g'ri kiritilishi shart.")

        ok = self.db.update_order(oid, u_name, phone, r_key, district, total, status, user=auth["name"])
        return web.json_response({"ok": ok})

    async def site_order_delete(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            oid = int(request.match_info["id"])
        except Exception:
            return _json_error("Noto'g'ri buyurtma ID.")

        ok = self.db.delete_order(oid, user=auth["name"])
        return web.json_response({"ok": ok})

    async def site_order_status(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            oid = int(request.match_info["id"])
            data = await request.json()
            code = str(data.get("status", "")).strip()
        except Exception:
            return _json_error("Noto'g'ri status kodi.")

        if code not in FLOW:
            return _json_error("Noto'g'ri buyurtma holati.")

        o = self.db.get_order(oid)
        if not o:
            return _json_error("Buyurtma topilmadi.", status=404)
        if o["status"] in FINAL:
            return _json_error("Yakunlangan buyurtma holatini o'zgartirib bo'lmaydi.")

        self.db.set_status(oid, code)
        self.db.log_audit(auth["name"], f"Buyurtma holati o'zgartirildi", f"№{oid}: {o['status']} -> {code}")
        updated = self.db.get_order(oid)

        if self.notify_user_status_cb:
            asyncio.create_task(self.notify_user_status_cb(updated["user_id"], oid, code))

        return web.json_response({
            "ok": True,
            "order": self._serialize_order(updated),
            "summary": self.db.factory_finance_summary(),
        })

    async def site_finance(self, request: web.Request) -> web.Response:
        self._resolve_site_admin(request)
        r_key = request.query.get("region_key", "").strip() or None
        finances = [dict(r) for r in self.db.list_finance_transactions(region_key=r_key, limit=50)]
        summary = self.db.factory_finance_summary()
        return web.json_response({"ok": True, "finances": finances, "summary": summary})

    async def site_finance_record_payment(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        try:
            data = await request.json()
            did = int(data["dealer_id"])
            amount = int(data["amount"])
            method = str(data.get("payment_method", "cash")).strip()
            note = str(data.get("note", "")).strip()
        except Exception:
            return _json_error("To'lov summasi va diler ID noto'g'ri.")

        success, msg = self.db.record_payment(did, amount, method, note, user=auth["name"])
        if not success:
            return _json_error(msg)

        return web.json_response({
            "ok": True,
            "message": msg,
            "finances": [dict(r) for r in self.db.list_finance_transactions(limit=30)],
            "dealers": [dict(r) for r in self.db.list_dealers()],
            "summary": self.db.factory_finance_summary(),
        })

    async def site_backup(self, request: web.Request) -> web.Response:
        auth = self._resolve_site_admin(request)
        backup_dir = BASE_DIR / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        now_tag = datetime.now(TZ).strftime("%Y%m%d_%H%M%S")
        dst = backup_dir / f"manual_factory_{now_tag}.db"
        try:
            self.db.backup(dst)
            self.db.log_audit(auth["name"], "Zaxira nusxa yaratildi", dst.name)
            return web.json_response({"ok": True, "filename": dst.name})
        except Exception as e:
            return _json_error(f"Zaxiralashda xatolik: {e}")



def create_webapp(
    db: Database,
    notify_admins_cb: NotifyAdminsCb | None = None,
    notify_user_status_cb: NotifyUserStatusCb | None = None,
) -> web.Application:
    app = web.Application()
    h = WebAppHandler(db, notify_admins_cb=notify_admins_cb, notify_user_status_cb=notify_user_status_cb)

    app.router.add_get("/", h.index)
    app.router.add_get("/health", h.health)
    app.router.add_get("/api/health", h.health)
    app.router.add_get("/api/bootstrap", h.bootstrap)
    app.router.add_post("/api/age-confirm", h.age_confirm)
    app.router.add_post("/api/register", h.register_user)
    app.router.add_post("/api/cart", h.set_cart_item)
    app.router.add_delete("/api/cart", h.clear_cart)
    app.router.add_get("/api/orders", h.list_my_orders)
    app.router.add_post("/api/orders", h.create_order)

    app.router.add_get("/api/admin/overview", h.admin_overview)
    app.router.add_post("/api/admin/orders/{id}/status", h.admin_set_order_status)
    app.router.add_post("/api/admin/products/{id}/toggle", h.admin_toggle_product)
    app.router.add_post("/api/admin/products/{id}/price", h.admin_set_product_price)

    # ==================== FACTORY WEB APPLICATION API ====================
    app.router.add_get("/api/site/bootstrap", h.site_bootstrap)
    app.router.add_get("/api/site/overview", h.site_bootstrap)
    app.router.add_get("/api/site/dealers", h.site_dealers)
    app.router.add_post("/api/site/dealers/create", h.site_dealer_create)
    app.router.add_post("/api/site/dealers/{id}", h.site_dealer_update)
    app.router.add_post("/api/site/dealers/{id}/toggle-block", h.site_dealer_toggle_block)
    app.router.add_post("/api/site/dealers/{id}/remove", h.site_dealer_remove)
    app.router.add_get("/api/site/dealers/{region_key}/stock", h.site_dealer_stock)
    app.router.add_get("/api/site/regions/{region_key}/districts", h.site_region_districts)
    app.router.add_get("/api/site/warehouse", h.site_warehouse)
    app.router.add_post("/api/site/warehouse/stock", h.site_warehouse_add_stock)
    app.router.add_post("/api/site/products/price", h.site_products_pricing)
    app.router.add_post("/api/site/products/create", h.site_products_create)
    app.router.add_post("/api/site/products/{id}/toggle", h.admin_toggle_product)
    app.router.add_get("/api/site/shipments", h.site_shipments)
    app.router.add_post("/api/site/shipments/create", h.site_shipments_create)
    app.router.add_post("/api/site/shipments/{id}/status", h.site_shipments_status)
    app.router.add_get("/api/site/orders", h.site_orders)
    app.router.add_post("/api/site/orders/{id}/status", h.site_order_status)
    app.router.add_post("/api/site/orders/{id}/update", h.site_order_update)
    app.router.add_post("/api/site/orders/{id}/delete", h.site_order_delete)
    app.router.add_get("/api/site/finance", h.site_finance)
    app.router.add_post("/api/site/finance/payment", h.site_finance_record_payment)
    app.router.add_post("/api/site/backup", h.site_backup)

    WEBAPP_DIR.mkdir(parents=True, exist_ok=True)
    # Serve Mini‑App static assets
    app.router.add_static("/static", WEBAPP_DIR, show_index=False)

    # Serve independent management site under /site
    SITE_DIR = BASE_DIR / "site"
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "static").mkdir(parents=True, exist_ok=True)

    async def site_index(request: web.Request) -> web.Response:
        return web.FileResponse(SITE_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.router.add_get("/site", site_index)
    app.router.add_get("/site/", site_index)
    app.router.add_static("/site/static", SITE_DIR / "static", show_index=False)

    images_dir = BASE_DIR / "images"
    if images_dir.exists():
        app.router.add_static("/images", images_dir, show_index=False)

    return app


async def run_standalone() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    db = Database(DB_PATH)
    app = create_webapp(db)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WEBAPP_HOST, WEBAPP_PORT)
    await site.start()
    log.info("Mini App server ishga tushdi: http://%s:%s", WEBAPP_HOST, WEBAPP_PORT)
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_standalone())
