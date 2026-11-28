"""SQLite ma'lumotlar bazasi. Barcha so'rovlar parametrlangan (SQL injection'dan himoya)."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=5))  # Toshkent vaqti (UTC+5)


def now_str() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id         INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    phone         TEXT,
    age_ok        INTEGER NOT NULL DEFAULT 0,
    registered_at TEXT,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    description TEXT NOT NULL,
    price       INTEGER NOT NULL,
    image       TEXT,
    file_id     TEXT,
    active      INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS cart (
    user_id    INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    qty        INTEGER NOT NULL,
    PRIMARY KEY (user_id, product_id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);
CREATE TABLE IF NOT EXISTS orders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    user_name  TEXT NOT NULL,
    phone      TEXT NOT NULL,
    total      INTEGER NOT NULL,
    lat        REAL NOT NULL,
    lon        REAL NOT NULL,
    status     TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id     INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    price        INTEGER NOT NULL,
    qty          INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);
CREATE INDEX IF NOT EXISTS idx_orders_user   ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_date   ON orders(created_at);

-- ==================== FACTORY & REGIONAL DEALER SYSTEM ====================
CREATE TABLE IF NOT EXISTS dealers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    region_key  TEXT NOT NULL UNIQUE,
    region_name TEXT NOT NULL,
    dealer_name TEXT NOT NULL,
    tg_id       INTEGER,
    tg_username TEXT,
    phone       TEXT,
    debt        INTEGER NOT NULL DEFAULT 0,
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS warehouse_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id      INTEGER NOT NULL UNIQUE,
    stock_qty       INTEGER NOT NULL DEFAULT 0,
    cost_price      INTEGER NOT NULL DEFAULT 0,
    wholesale_price INTEGER NOT NULL DEFAULT 0,
    retail_price    INTEGER NOT NULL DEFAULT 0,
    updated_at      TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS warehouse_movements (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     INTEGER NOT NULL,
    movement_type  TEXT NOT NULL,
    qty            INTEGER NOT NULL,
    unit_price     INTEGER NOT NULL DEFAULT 0,
    total_price    INTEGER NOT NULL DEFAULT 0,
    note           TEXT,
    created_at     TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS dealer_shipments (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_no    TEXT NOT NULL UNIQUE,
    region_key     TEXT NOT NULL,
    dealer_id      INTEGER,
    product_id     INTEGER NOT NULL,
    qty            INTEGER NOT NULL,
    unit_price     INTEGER NOT NULL,
    total_amount   INTEGER NOT NULL,
    status         TEXT NOT NULL DEFAULT 'draft',
    accepted_qty   INTEGER DEFAULT 0,
    model_type     TEXT NOT NULL DEFAULT 'wholesale',
    note           TEXT,
    created_at     TEXT NOT NULL,
    accepted_at    TEXT,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS dealer_stock (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    region_key     TEXT NOT NULL,
    product_id     INTEGER NOT NULL,
    stock_qty      INTEGER NOT NULL DEFAULT 0,
    sold_qty       INTEGER NOT NULL DEFAULT 0,
    updated_at     TEXT NOT NULL,
    UNIQUE(region_key, product_id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS finance_transactions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    dealer_id      INTEGER,
    region_key     TEXT,
    type           TEXT NOT NULL,
    amount         INTEGER NOT NULL,
    payment_method TEXT NOT NULL,
    note           TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name      TEXT NOT NULL,
    action         TEXT NOT NULL,
    details        TEXT,
    created_at     TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), isolation_level=None)  # autocommit
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self._run_migrations()
        self._seed_factory_defaults()

    # ---------- mahsulotlar ----------
    def seed_products(self, products: list[tuple]) -> None:
        """products: (key, name, description, price, image). Mavjud bo'lsa o'zgartirmaydi."""
        for key, name, desc, price, image in products:
            self.conn.execute(
                "INSERT OR IGNORE INTO products(key, name, description, price, image) "
                "VALUES (?, ?, ?, ?, ?)",
                (key, name, desc, price, image),
            )

    def products(self, active_only: bool = True):
        sql = "SELECT * FROM products"
        if active_only:
            sql += " WHERE active=1"
        return self.conn.execute(sql + " ORDER BY id").fetchall()

    def get_product(self, pid: int):
        return self.conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()

    def set_file_id(self, pid: int, file_id: str) -> None:
        self.conn.execute("UPDATE products SET file_id=? WHERE id=?", (file_id, pid))

    def set_price(self, key: str, price: int) -> bool:
        cur = self.conn.execute("UPDATE products SET price=? WHERE key=?", (price, key))
        return cur.rowcount > 0

    def set_price_by_id(self, pid: int, price: int) -> bool:
        cur = self.conn.execute("UPDATE products SET price=? WHERE id=?", (price, pid))
        return cur.rowcount > 0

    def toggle_product(self, pid: int) -> None:
        self.conn.execute("UPDATE products SET active = 1 - active WHERE id=?", (pid,))

    # ---------- foydalanuvchilar ----------
    def touch_user(self, tg_id: int, name: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO users(tg_id, name, created_at) VALUES (?, ?, ?)",
            (tg_id, name, now_str()),
        )

    def get_user(self, tg_id: int):
        return self.conn.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()

    def is_registered(self, tg_id: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM users WHERE tg_id=? AND phone IS NOT NULL", (tg_id,)
        ).fetchone()
        return row is not None

    def set_age_ok(self, tg_id: int) -> None:
        self.conn.execute("UPDATE users SET age_ok=1 WHERE tg_id=?", (tg_id,))

    def register(self, tg_id: int, name: str, phone: str) -> None:
        self.conn.execute(
            "UPDATE users SET name=?, phone=?, registered_at=COALESCE(registered_at, ?) WHERE tg_id=?",
            (name, phone, now_str(), tg_id),
        )

    def users_list(self, limit: int = 20):
        return self.conn.execute(
            "SELECT * FROM users WHERE phone IS NOT NULL ORDER BY registered_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def users_count(self) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM users WHERE phone IS NOT NULL"
        ).fetchone()[0]

    # ---------- savatcha (bazada saqlanadi, bot yopilsa ham yo'qolmaydi) ----------
    def cart_items(self, uid: int):
        return self.conn.execute(
            "SELECT p.id AS product_id, p.name, p.price, c.qty "
            "FROM cart c JOIN products p ON p.id = c.product_id "
            "WHERE c.user_id=? AND p.active=1 AND c.qty>0 ORDER BY p.id",
            (uid,),
        ).fetchall()

    def cart_qty(self, uid: int, pid: int) -> int:
        row = self.conn.execute(
            "SELECT qty FROM cart WHERE user_id=? AND product_id=?", (uid, pid)
        ).fetchone()
        return row["qty"] if row else 0

    def cart_set(self, uid: int, pid: int, qty: int) -> None:
        if qty <= 0:
            self.conn.execute("DELETE FROM cart WHERE user_id=? AND product_id=?", (uid, pid))
        else:
            self.conn.execute(
                "INSERT INTO cart(user_id, product_id, qty) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, product_id) DO UPDATE SET qty=excluded.qty",
                (uid, pid, qty),
            )

    def cart_clear(self, uid: int) -> None:
        self.conn.execute("DELETE FROM cart WHERE user_id=?", (uid,))

    # ---------- buyurtmalar ----------
    def create_order(self, uid: int, lat: float, lon: float, expected_total: int):
        """Buyurtmani bitta tranzaksiyada yaratadi va savatchani tozalaydi.

        Qaytaradi: ("ok", order_id) | ("empty", None) | ("changed", None)
        Takroriy bosishda savatcha bo'sh bo'ladi -> ikkinchi buyurtma yaratilmaydi.
        """
        user = self.get_user(uid)
        if not user or not user["phone"]:
            return "empty", None
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            items = self.cart_items(uid)
            if not items:
                self.conn.execute("ROLLBACK")
                return "empty", None
            total = sum(i["price"] * i["qty"] for i in items)
            if total != expected_total:
                self.conn.execute("ROLLBACK")
                return "changed", None
            cur = self.conn.execute(
                "INSERT INTO orders(user_id, user_name, phone, total, lat, lon, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'new', ?)",
                (uid, user["name"], user["phone"], total, lat, lon, now_str()),
            )
            oid = cur.lastrowid
            self.conn.executemany(
                "INSERT INTO order_items(order_id, product_name, price, qty) VALUES (?, ?, ?, ?)",
                [(oid, i["name"], i["price"], i["qty"]) for i in items],
            )
            self.conn.execute("DELETE FROM cart WHERE user_id=?", (uid,))
            self.conn.execute("COMMIT")
            return "ok", oid
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def get_order(self, oid: int):
        return self.conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()

    def order_items(self, oid: int):
        return self.conn.execute(
            "SELECT * FROM order_items WHERE order_id=? ORDER BY id", (oid,)
        ).fetchall()

    def list_orders(self, status: str | None = None, user_id: int | None = None, limit: int = 10):
        where, args = [], []
        if status:
            where.append("status=?")
            args.append(status)
        if user_id:
            where.append("user_id=?")
            args.append(user_id)
        sql = "SELECT * FROM orders"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        return self.conn.execute(sql, (*args, limit)).fetchall()

    def search_orders(self, q: str, limit: int = 10):
        like = f"%{q}%"
        oid = int(q) if q.isdigit() and len(q) <= 9 else -1
        return self.conn.execute(
            "SELECT * FROM orders WHERE id=? OR phone LIKE ? OR user_name LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (oid, like, like, limit),
        ).fetchall()

    def set_status(self, oid: int, status: str) -> None:
        self.conn.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))

    def stats(self) -> dict:
        today = now_str()[:10]
        month = today[:7]

        def agg(where: str, arg: str | None):
            sql = (
                "SELECT COUNT(*) AS c, "
                "COALESCE(SUM(CASE WHEN status!='cancelled' THEN total END), 0) AS s FROM orders "
                + where
            )
            row = self.conn.execute(sql, (arg,) if arg else ()).fetchone()
            return row["c"], row["s"]

        by_status = {
            r["status"]: r["c"]
            for r in self.conn.execute("SELECT status, COUNT(*) AS c FROM orders GROUP BY status")
        }
        return {
            "today": agg("WHERE substr(created_at,1,10)=?", today),
            "month": agg("WHERE substr(created_at,1,7)=?", month),
            "total": agg("", None),
            "by_status": by_status,
            "users": self.users_count(),
        }

    # ---------- zaxira ----------
    def backup(self, dst: Path) -> None:
        dst = Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dst))
        try:
            self.conn.backup(target)
        finally:
            target.close()

    # ==================== MIGRATSIYA VA SEED ====================
    def _run_migrations(self) -> None:
        """Eski jadval strukturasini buzmasdan yangi maydonlarni xavfsiz qo'shadi."""
        # orders.region_key
        order_cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(orders)").fetchall()}
        if "region_key" not in order_cols:
            self.conn.execute("ALTER TABLE orders ADD COLUMN region_key TEXT DEFAULT 'tashkent_city'")

        # users.region_key, users.district
        user_cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(users)").fetchall()}
        if "region_key" not in user_cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN region_key TEXT DEFAULT 'tashkent_city'")
        if "district" not in user_cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN district TEXT")

        # dealers columns
        dealer_cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(dealers)").fetchall()}
        if "region_key" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN region_key TEXT")
        if "region_name" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN region_name TEXT")
        if "dealer_name" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN dealer_name TEXT")
        if "tg_username" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN tg_username TEXT")
        if "debt" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN debt INTEGER NOT NULL DEFAULT 0")
        if "active" not in dealer_cols:
            self.conn.execute("ALTER TABLE dealers ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
            self.conn.execute("UPDATE dealers SET active = CASE WHEN status = 'active' THEN 1 ELSE 0 END WHERE status IS NOT NULL")

        # Sync existing dealer rows
        self.conn.execute("""
            UPDATE dealers SET
                dealer_name = COALESCE(dealer_name, name),
                region_name = COALESCE(region_name, (SELECT name FROM regions WHERE regions.id = dealers.region_id)),
                region_key = COALESCE(region_key, (SELECT code FROM regions WHERE regions.id = dealers.region_id))
            WHERE region_key IS NULL
        """)

        # Order districts, regions and dealer assignment sync
        self.conn.execute("""
            UPDATE orders SET
                region_key = CASE
                    WHEN lat < 40.5 AND lon < 68.0 THEN 'samarkand'
                    ELSE COALESCE(region_key, 'tashkent_city')
                END,
                district = CASE
                    WHEN district IS NOT NULL AND district != '' THEN district
                    WHEN lat BETWEEN 39.50 AND 39.52 AND lon BETWEEN 67.20 AND 67.22 THEN 'Urgut'
                    WHEN lat BETWEEN 39.60 AND 39.61 AND lon BETWEEN 67.08 AND 67.10 THEN 'Toyloq'
                    WHEN lat BETWEEN 39.63 AND 39.65 AND lon BETWEEN 66.99 AND 67.01 THEN 'Samarqand sh.'
                    WHEN lat BETWEEN 39.51 AND 39.52 AND lon BETWEEN 67.20 AND 67.21 THEN 'Pastdarg''om'
                    WHEN lat BETWEEN 41.290 AND 41.305 AND lon BETWEEN 69.235 AND 69.245 THEN 'Chilonzor'
                    WHEN lat BETWEEN 41.290 AND 41.300 AND lon BETWEEN 69.245 AND 69.255 THEN 'Yakkasaroy'
                    ELSE 'Chilonzor'
                END
            WHERE district IS NULL OR district = ''
        """)
        self.conn.execute("""
            UPDATE orders SET dealer_id = (
                SELECT id FROM dealers WHERE dealers.region_key = orders.region_key LIMIT 1
            ) WHERE dealer_id IS NULL
        """)

    def _seed_factory_defaults(self) -> None:
        """14 ta hudud va 3 ta asosiy nos mahsulotini toza (ishga tushirishga tayyor) holatda saqlaydi."""
        now = now_str()
        regions_in_db = self.conn.execute("SELECT id, name, code FROM regions").fetchall()
        for r in regions_in_db:
            rid = r["id"]
            rcode = r["code"]
            rname = r["name"]
            existing = self.conn.execute("SELECT id, dealer_name FROM dealers WHERE region_id=? OR region_key=?", (rid, rcode)).fetchone()
            if not existing:
                # Faqat Samarqand uchun real zavod dileri, qolganlari bo'sh holatda
                if rcode == "samarkand":
                    d_name, d_phone, d_user, st, act = "ECO INNOVATION TOBACCO SAMARQAND", "+998945127090", "eco_tabaco_bot", "active", 1
                else:
                    d_name, d_phone, d_user, st, act = "Biriktirilmagan", "", "", "unassigned", 0

                self.conn.execute(
                    "INSERT INTO dealers(region_id, tg_id, name, phone, wholesale_model, status, created_at, region_key, region_name, dealer_name, tg_username, debt, active) "
                    "VALUES (?, ?, ?, ?, 'wholesale', ?, ?, ?, ?, ?, ?, 0, ?)",
                    (rid, 7000000 + rid, d_name, d_phone, st, now, rcode, rname, d_name, d_user, act),
                )

        # 3 ta original nos mahsuloti (ECO Mint, ECO Classic, ECO Premium)
        products = self.conn.execute("SELECT id, price FROM products").fetchall()
        for p in products:
            pid = p["id"]
            price = p["price"]
            cost = 150000
            wholesale = 190000
            self.conn.execute(
                "INSERT INTO warehouse_items(product_id, stock_qty, cost_price, wholesale_price, retail_price, updated_at) "
                "VALUES (?, 0, ?, ?, ?, ?) "
                "ON CONFLICT(product_id) DO UPDATE SET "
                "cost_price = CASE WHEN cost_price <= 0 THEN excluded.cost_price ELSE cost_price END, "
                "wholesale_price = CASE WHEN wholesale_price <= 0 THEN excluded.wholesale_price ELSE wholesale_price END, "
                "retail_price = CASE WHEN retail_price <= 0 THEN excluded.retail_price ELSE retail_price END",
                (pid, cost, wholesale, price, now),
            )

    # ==================== AUDIT VA FAOLIYAT JURNALI ====================
    def log_audit(self, user_name: str, action: str, details: str = "") -> None:
        self.conn.execute(
            "INSERT INTO audit_logs(user_name, action, details, created_at) VALUES (?, ?, ?, ?)",
            (user_name, action, details, now_str()),
        )

    def list_audit_logs(self, limit: int = 50):
        return self.conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()

    # ==================== MARKAZIY ZAVOD OMBORI ====================
    def get_warehouse_stock(self):
        sql = """
        SELECT w.id, w.product_id, p.key, p.name, p.image, p.active,
               w.stock_qty, w.cost_price, w.wholesale_price, w.retail_price,
               (w.stock_qty * w.cost_price) AS total_cost_value,
               (w.stock_qty * w.retail_price) AS total_retail_value,
               COALESCE((SELECT SUM(ds.qty) FROM dealer_shipments ds WHERE ds.product_id=p.id AND ds.status='sent'), 0) AS in_transit_qty,
               COALESCE((SELECT SUM(dst.stock_qty) FROM dealer_stock dst WHERE dst.product_id=p.id), 0) AS total_dealer_stock,
               w.updated_at
        FROM products p
        LEFT JOIN warehouse_items w ON p.id = w.product_id
        ORDER BY p.id
        """
        return self.conn.execute(sql).fetchall()

    def add_warehouse_stock(self, product_id: int, qty: int, unit_cost: int, note: str = "", user: str = "SuperAdmin") -> bool:
        if qty <= 0:
            return False
        now = now_str()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute(
                "INSERT INTO warehouse_items(product_id, stock_qty, cost_price, wholesale_price, retail_price, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(product_id) DO UPDATE SET "
                "stock_qty = stock_qty + excluded.stock_qty, "
                "cost_price = CASE WHEN excluded.cost_price > 0 THEN excluded.cost_price ELSE cost_price END, "
                "updated_at = excluded.updated_at",
                (product_id, qty, unit_cost, int(unit_cost * 1.3), int(unit_cost * 1.6), now),
            )
            total = qty * unit_cost
            self.conn.execute(
                "INSERT INTO warehouse_movements(product_id, movement_type, qty, unit_price, total_price, note, created_at) "
                "VALUES (?, 'production_in', ?, ?, ?, ?, ?)",
                (product_id, qty, unit_cost, total, note or "Ishlab chiqarishdan kirim", now),
            )
            p = self.get_product(product_id)
            p_name = p["name"] if p else f"ID {product_id}"
            self.log_audit(user, "Zavod omboriga kirim", f"{p_name}: +{qty} dona ({unit_cost} so'mdan)")
            self.conn.execute("COMMIT")
            return True
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def get_warehouse_movements(self, limit: int = 50):
        sql = """
        SELECT wm.*, p.name AS product_name, p.key AS product_key
        FROM warehouse_movements wm
        JOIN products p ON p.id = wm.product_id
        ORDER BY wm.id DESC LIMIT ?
        """
        return self.conn.execute(sql, (limit,)).fetchall()

    def update_product_pricing(self, product_id: int, cost_price: int, wholesale_price: int, retail_price: int, user: str = "SuperAdmin") -> bool:
        now = now_str()
        self.conn.execute(
            "UPDATE warehouse_items SET cost_price=?, wholesale_price=?, retail_price=?, updated_at=? WHERE product_id=?",
            (cost_price, wholesale_price, retail_price, now, product_id),
        )
        self.conn.execute(
            "UPDATE products SET price=? WHERE id=?", (retail_price, product_id)
        )
        p = self.get_product(product_id)
        p_name = p["name"] if p else f"ID {product_id}"
        self.log_audit(user, "Narxlarni yangilash", f"{p_name}: tannarx={cost_price}, ulgurji={wholesale_price}, chakana={retail_price}")
        return True

    def add_new_product(self, key: str, name: str, description: str, price: int, cost_price: int = 0, wholesale_price: int = 0, user: str = "SuperAdmin") -> int:
        now = now_str()
        cur = self.conn.execute(
            "INSERT INTO products(key, name, description, price, active) VALUES (?, ?, ?, ?, 1)",
            (key, name, description, price),
        )
        pid = cur.lastrowid
        cost = cost_price or int(price * 0.6)
        wholesale = wholesale_price or int(price * 0.8)
        self.conn.execute(
            "INSERT INTO warehouse_items(product_id, stock_qty, cost_price, wholesale_price, retail_price, updated_at) "
            "VALUES (?, 0, ?, ?, ?, ?)",
            (pid, cost, wholesale, price, now),
        )
        self.log_audit(user, "Yangi mahsulot yaratildi", f"{name} ({key}) - {price} so'm")
        return pid

    # ==================== HUDUDIY DILERLAR ====================
    def list_dealers(self):
        sql = """
        SELECT d.*,
               COALESCE((SELECT json_array_length(r.districts_json) FROM regions r WHERE r.code = d.region_key OR r.id = d.region_id), 0) AS districts_count,
               (SELECT r.districts_json FROM regions r WHERE r.code = d.region_key OR r.id = d.region_id) AS districts_json,
               COALESCE((SELECT SUM(dst.stock_qty) FROM dealer_stock dst WHERE dst.region_key = d.region_key), 0) AS total_stock,
               COALESCE((SELECT SUM(o.total) FROM orders o WHERE (o.region_key = d.region_key OR o.dealer_id = d.id) AND o.status != 'cancelled'), 0) AS total_sales,
               COALESCE((SELECT COUNT(o.id) FROM orders o WHERE (o.region_key = d.region_key OR o.dealer_id = d.id)), 0) AS total_orders,
               COALESCE((SELECT SUM(ft.amount) FROM finance_transactions ft WHERE ft.dealer_id = d.id AND ft.type='payment_received'), 0) AS total_paid
        FROM dealers d
        ORDER BY d.id
        """
        return self.conn.execute(sql).fetchall()

    def get_dealer(self, dealer_id: int):
        return self.conn.execute("SELECT * FROM dealers WHERE id=?", (dealer_id,)).fetchone()

    def get_dealer_by_region(self, region_key: str):
        return self.conn.execute(
            "SELECT * FROM dealers WHERE (region_key=? OR region_id=(SELECT id FROM regions WHERE code=?)) AND COALESCE(active, 1)=1",
            (region_key, region_key),
        ).fetchone()

    def update_dealer(self, dealer_id: int, dealer_name: str, phone: str, tg_id: int | None = None, tg_username: str | None = None, active: int = 1, debt: int | None = None, user: str = "SuperAdmin") -> bool:
        st = "active" if active else "blocked"
        if debt is not None:
            self.conn.execute(
                "UPDATE dealers SET dealer_name=?, name=COALESCE(?, dealer_name), phone=?, tg_id=?, tg_username=?, active=?, status=?, debt=? WHERE id=?",
                (dealer_name, dealer_name, phone, tg_id, tg_username, active, st, debt, dealer_id),
            )
        else:
            self.conn.execute(
                "UPDATE dealers SET dealer_name=?, name=COALESCE(?, dealer_name), phone=?, tg_id=?, tg_username=?, active=?, status=? WHERE id=?",
                (dealer_name, dealer_name, phone, tg_id, tg_username, active, st, dealer_id),
            )
        d = self.get_dealer(dealer_id)
        r_name = d["region_name"] if d else f"ID {dealer_id}"
        self.log_audit(user, "Diler ma'lumotlari yangilandi", f"{r_name}: {dealer_name} ({phone})")
        return True

    def add_or_assign_dealer(self, region_key: str, dealer_name: str, phone: str, tg_username: str | None = None, debt: int = 0, active: int = 1, user: str = "SuperAdmin"):
        r = self.conn.execute("SELECT id, name, code FROM regions WHERE code=? OR id=?", (region_key, region_key)).fetchone()
        if not r:
            return False, "Bunday viloyat topilmadi"
        rid, rcode, rname = r["id"], r["code"], r["name"]
        st = "active" if active else "blocked"
        existing = self.conn.execute("SELECT id FROM dealers WHERE region_key=? OR region_id=?", (rcode, rid)).fetchone()
        now = now_str()
        if existing:
            did = existing["id"]
            self.conn.execute(
                "UPDATE dealers SET dealer_name=?, name=?, phone=?, tg_username=?, debt=COALESCE(debt, 0)+?, active=?, status=? WHERE id=?",
                (dealer_name, dealer_name, phone, tg_username, debt, active, st, did)
            )
        else:
            cur = self.conn.execute(
                "INSERT INTO dealers(region_id, tg_id, name, phone, wholesale_model, status, created_at, region_key, region_name, dealer_name, tg_username, debt, active) "
                "VALUES (?, ?, ?, ?, 'wholesale', ?, ?, ?, ?, ?, ?, ?, ?)",
                (rid, 7000000 + rid, dealer_name, phone, st, now, rcode, rname, dealer_name, tg_username, debt, active)
            )
            did = cur.lastrowid
        self.log_audit(user, "Diler kiritildi/biriktirildi", f"{rname}: {dealer_name} ({phone})")
        return True, did

    def toggle_dealer_block(self, dealer_id: int, active: int, user: str = "SuperAdmin") -> bool:
        st = "active" if active else "blocked"
        self.conn.execute("UPDATE dealers SET active=?, status=? WHERE id=?", (active, st, dealer_id))
        d = self.get_dealer(dealer_id)
        name = d["dealer_name"] if d else f"ID {dealer_id}"
        action_text = "Diler faollashtirildi" if active else "Diler bloklandi"
        self.log_audit(user, action_text, f"{name} (ID: {dealer_id}) -> {st}")
        return True

    def remove_dealer(self, dealer_id: int, user: str = "SuperAdmin") -> bool:
        d = self.get_dealer(dealer_id)
        if not d:
            return False
        r_name = d["region_name"] or f"ID {dealer_id}"
        old_name = d["dealer_name"] or d["name"]
        self.conn.execute(
            "UPDATE dealers SET dealer_name='Biriktirilmagan', name='Biriktirilmagan', phone='', tg_id=NULL, tg_username=NULL, active=0, status='unassigned' WHERE id=?",
            (dealer_id,)
        )
        self.log_audit(user, "Diler viloyatdan chiqarildi", f"{r_name}: {old_name} bo'shatildi")
        return True

    def get_region_districts_summary(self, region_key: str):
        reg = self.conn.execute("SELECT * FROM regions WHERE code=? OR id=?", (region_key, region_key)).fetchone()
        if not reg:
            return None
        dealer = self.conn.execute("SELECT * FROM dealers WHERE region_key=? OR region_id=?", (reg["code"], reg["id"])).fetchone()
        try:
            districts_list = json.loads(reg["districts_json"]) if reg["districts_json"] else []
        except Exception:
            districts_list = []

        districts_data = []
        for dist in districts_list:
            stats = self.conn.execute("""
                SELECT COUNT(id) AS orders_count,
                       COALESCE(SUM(total), 0) AS total_amount,
                       MAX(created_at) AS last_order_at
                FROM orders
                WHERE (region_key=? OR dealer_id=?) AND district=?
            """, (reg["code"], dealer["id"] if dealer else -1, dist)).fetchone()
            districts_data.append({
                "name": dist,
                "orders_count": stats["orders_count"],
                "total_amount": stats["total_amount"],
                "last_order_at": stats["last_order_at"] or "-"
            })

        orders_rows = self.conn.execute("""
            SELECT o.*, d.dealer_name, d.region_name
            FROM orders o
            LEFT JOIN dealers d ON d.id = o.dealer_id OR d.region_key = o.region_key
            WHERE o.region_key=? OR o.dealer_id=?
            ORDER BY o.id DESC
        """, (reg["code"], dealer["id"] if dealer else -1)).fetchall()

        orders_list = []
        for o in orders_rows:
            items = self.conn.execute("SELECT product_name, price, qty FROM order_items WHERE order_id=?", (o["id"],)).fetchall()
            orders_list.append({
                "id": o["id"],
                "user_name": o["user_name"],
                "phone": o["phone"],
                "region_key": o["region_key"],
                "region_name": o["region_name"] or reg["name"],
                "district": o["district"] or "Noma'lum",
                "dealer_name": o["dealer_name"] or (dealer["dealer_name"] if dealer else "Biriktirilmagan"),
                "total": o["total"],
                "lat": o["lat"],
                "lon": o["lon"],
                "status": o["status"],
                "created_at": o["created_at"],
                "items": [{"product_name": it["product_name"], "price": it["price"], "qty": it["qty"]} for it in items]
            })

        return {
            "region": {
                "id": reg["id"],
                "name": reg["name"],
                "code": reg["code"],
                "districts_count": len(districts_list)
            },
            "dealer": dict(dealer) if dealer else None,
            "districts": districts_data,
            "orders": orders_list
        }

    def get_dealer_stock(self, region_key: str):
        sql = """
        SELECT ds.*, p.name AS product_name, p.key AS product_key, p.price,
               w.wholesale_price, (ds.stock_qty * p.price) AS stock_value
        FROM dealer_stock ds
        JOIN products p ON p.id = ds.product_id
        LEFT JOIN warehouse_items w ON w.product_id = p.id
        WHERE ds.region_key = ?
        ORDER BY p.id
        """
        return self.conn.execute(sql, (region_key,)).fetchall()

    # ==================== ZAVODDAN DILERGA JO'NATMALAR ====================
    def create_shipment(self, region_key: str, product_id: int, qty: int, unit_price: int, model_type: str = "wholesale", note: str = "", user: str = "SuperAdmin"):
        if qty <= 0:
            return False, "Miqdor 0 dan katta bo'lishi kerak"
        w_item = self.conn.execute("SELECT stock_qty FROM warehouse_items WHERE product_id=?", (product_id,)).fetchone()
        if not w_item or w_item["stock_qty"] < qty:
            return False, f"Zavod omborida yetarli qoldiq yo'q (Mavjud: {w_item['stock_qty'] if w_item else 0} ta)"

        dealer = self.get_dealer_by_region(region_key)
        dealer_id = dealer["id"] if dealer else None
        now = now_str()
        shipment_no = f"SHP-{int(datetime.now(TZ).timestamp())}"
        total_amount = qty * unit_price

        self.conn.execute("BEGIN IMMEDIATE")
        try:
            # Zavod omboridan tovar band qilinadi/chiqariladi
            self.conn.execute(
                "UPDATE warehouse_items SET stock_qty = stock_qty - ?, updated_at = ? WHERE product_id = ?",
                (qty, now, product_id),
            )
            self.conn.execute(
                "INSERT INTO warehouse_movements(product_id, movement_type, qty, unit_price, total_price, note, created_at) "
                "VALUES (?, 'shipment_out', ?, ?, ?, ?, ?)",
                (product_id, qty, unit_price, total_amount, f"{shipment_no} - {region_key} dileriga jo'natildi", now),
            )
            cur = self.conn.execute(
                "INSERT INTO dealer_shipments(shipment_no, region_key, dealer_id, product_id, qty, unit_price, total_amount, status, model_type, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'sent', ?, ?, ?)",
                (shipment_no, region_key, dealer_id, product_id, qty, unit_price, total_amount, model_type, note, now),
            )
            p = self.get_product(product_id)
            p_name = p["name"] if p else f"ID {product_id}"
            r_name = dealer["region_name"] if dealer else region_key
            self.log_audit(user, "Dilerga tovar jo'natildi", f"{shipment_no} -> {r_name}: {qty} dona {p_name} ({total_amount:,} so'm)")
            self.conn.execute("COMMIT")
            return True, cur.lastrowid
        except Exception as e:
            self.conn.execute("ROLLBACK")
            return False, str(e)

    def list_shipments(self, region_key: str | None = None, status: str | None = None, limit: int = 50):
        where, args = [], []
        if region_key:
            where.append("s.region_key = ?")
            args.append(region_key)
        if status:
            where.append("s.status = ?")
            args.append(status)
        sql = """
        SELECT s.*, p.name AS product_name, p.key AS product_key,
               d.region_name, d.dealer_name, d.phone AS dealer_phone
        FROM dealer_shipments s
        JOIN products p ON p.id = s.product_id
        LEFT JOIN dealers d ON d.id = s.dealer_id
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY s.id DESC LIMIT ?"
        args.append(limit)
        return self.conn.execute(sql, tuple(args)).fetchall()

    def update_shipment_status(self, shipment_id: int, new_status: str, accepted_qty: int | None = None, note: str = "", user: str = "SuperAdmin"):
        shp = self.conn.execute("SELECT * FROM dealer_shipments WHERE id=?", (shipment_id,)).fetchone()
        if not shp:
            return False, "Jo'natma topilmadi"
        if shp["status"] in ("accepted", "cancelled"):
            return False, "Ushbu jo'natma allaqachon yakunlangan yoki bekor qilingan"

        now = now_str()
        acc_qty = accepted_qty if accepted_qty is not None else shp["qty"]

        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if new_status in ("accepted", "partially_accepted"):
                # Diler virtual omboriga kirim qilinadi
                self.conn.execute(
                    "INSERT INTO dealer_stock(region_key, product_id, stock_qty, updated_at) "
                    "VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(region_key, product_id) DO UPDATE SET "
                    "stock_qty = stock_qty + excluded.stock_qty, updated_at = excluded.updated_at",
                    (shp["region_key"], shp["product_id"], acc_qty, now),
                )
                # Ulgurji model bo'lsa dilerning qarzdorligi ortadi
                if shp["model_type"] == "wholesale" and shp["dealer_id"]:
                    debt_amount = acc_qty * shp["unit_price"]
                    self.conn.execute(
                        "UPDATE dealers SET debt = debt + ? WHERE id = ?",
                        (debt_amount, shp["dealer_id"]),
                    )
                # Qabul qilinmagan tovar qoldig'i (tafovut) bo'lsa zavod omboriga qaytariladi
                diff = shp["qty"] - acc_qty
                if diff > 0:
                    self.conn.execute(
                        "UPDATE warehouse_items SET stock_qty = stock_qty + ?, updated_at = ? WHERE product_id = ?",
                        (diff, now, shp["product_id"]),
                    )
                    self.conn.execute(
                        "INSERT INTO warehouse_movements(product_id, movement_type, qty, unit_price, total_price, note, created_at) "
                        "VALUES (?, 'return_in', ?, ?, ?, ?, ?)",
                        (shp["product_id"], diff, shp["unit_price"], diff * shp["unit_price"], f"Jo'natma №{shp['shipment_no']} qabul qilinmagan qoldiq qaytdi", now),
                    )

                self.conn.execute(
                    "UPDATE dealer_shipments SET status=?, accepted_qty=?, accepted_at=?, note=COALESCE(?, note) WHERE id=?",
                    (new_status, acc_qty, now, note or None, shipment_id),
                )
            elif new_status == "cancelled":
                # Bekor qilinganda mahsulot to'liq zavod omboriga qaytariladi
                self.conn.execute(
                    "UPDATE warehouse_items SET stock_qty = stock_qty + ?, updated_at = ? WHERE product_id = ?",
                    (shp["qty"], now, shp["product_id"]),
                )
                self.conn.execute(
                    "INSERT INTO warehouse_movements(product_id, movement_type, qty, unit_price, total_price, note, created_at) "
                    "VALUES (?, 'return_in', ?, ?, ?, ?, ?)",
                    (shp["product_id"], shp["qty"], shp["unit_price"], shp["qty"] * shp["unit_price"], f"Jo'natma №{shp['shipment_no']} bekor qilindi, tovar zavodga qaytdi", now),
                )
                self.conn.execute(
                    "UPDATE dealer_shipments SET status='cancelled', note=COALESCE(?, note) WHERE id=?",
                    (note or None, shipment_id),
                )

            self.log_audit(user, f"Jo'natma statusi: {new_status}", f"№{shp['shipment_no']}: {acc_qty} dona qabul qilindi")
            self.conn.execute("COMMIT")
            return True, "Muvaffaqiyatli bajarildi"
        except Exception as e:
            self.conn.execute("ROLLBACK")
            return False, str(e)

    # ==================== MOLIYA VA TO'LOVLAR ====================
    def record_payment(self, dealer_id: int, amount: int, payment_method: str = "cash", note: str = "", user: str = "SuperAdmin"):
        if amount <= 0:
            return False, "To'lov summasi 0 dan katta bo'lishi kerak"
        d = self.get_dealer(dealer_id)
        if not d:
            return False, "Diler topilmadi"

        now = now_str()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            # Diler qarzdorligini kamaytirish
            new_debt = max(0, d["debt"] - amount)
            self.conn.execute("UPDATE dealers SET debt=? WHERE id=?", (new_debt, dealer_id))
            self.conn.execute(
                "INSERT INTO finance_transactions(dealer_id, region_key, type, amount, payment_method, note, created_at) "
                "VALUES (?, ?, 'payment_received', ?, ?, ?, ?)",
                (dealer_id, d["region_key"], amount, payment_method, note or "Diler to'lovi", now),
            )
            self.log_audit(user, "To'lov qabul qilindi", f"{d['region_name']} ({d['dealer_name']}): {amount:,} so'm ({payment_method})")
            self.conn.execute("COMMIT")
            return True, "To'lov qabul qilindi va qarzdorlik kamaytirildi"
        except Exception as e:
            self.conn.execute("ROLLBACK")
            return False, str(e)

    def list_finance_transactions(self, region_key: str | None = None, limit: int = 50):
        where, args = [], []
        if region_key:
            where.append("ft.region_key = ?")
            args.append(region_key)
        sql = """
        SELECT ft.*, d.region_name, d.dealer_name, d.phone AS dealer_phone
        FROM finance_transactions ft
        LEFT JOIN dealers d ON d.id = ft.dealer_id
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY ft.id DESC LIMIT ?"
        args.append(limit)
        return self.conn.execute(sql, tuple(args)).fetchall()

    def factory_finance_summary(self):
        # Zavod va 14 ta hudud bo'yicha to'liq konsolidatsiya
        today = now_str()[:10]
        month = today[:7]

        # Savdo tushumlari
        total_orders_sum = self.conn.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE status != 'cancelled'").fetchone()[0]
        today_orders_sum = self.conn.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE status != 'cancelled' AND substr(created_at,1,10)=?", (today,)).fetchone()[0]
        month_orders_sum = self.conn.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE status != 'cancelled' AND substr(created_at,1,7)=?", (month,)).fetchone()[0]

        # Dilerlar qarzdorligi
        total_dealer_debt = self.conn.execute("SELECT COALESCE(SUM(debt), 0) FROM dealers").fetchone()[0]
        total_payments_received = self.conn.execute("SELECT COALESCE(SUM(amount), 0) FROM finance_transactions WHERE type='payment_received'").fetchone()[0]

        # Zavod ombori qiymati
        w_stats = self.conn.execute("""
            SELECT COALESCE(SUM(stock_qty), 0) AS total_qty,
                   COALESCE(SUM(stock_qty * cost_price), 0) AS cost_value,
                   COALESCE(SUM(stock_qty * retail_price), 0) AS retail_value
            FROM warehouse_items
        """).fetchone()

        # Dilerlar ombori qiymati
        d_stats = self.conn.execute("""
            SELECT COALESCE(SUM(ds.stock_qty), 0) AS total_qty,
                   COALESCE(SUM(ds.stock_qty * p.price), 0) AS retail_value
            FROM dealer_stock ds
            JOIN products p ON p.id = ds.product_id
        """).fetchone()

        return {
            "today_sales": today_orders_sum,
            "month_sales": month_orders_sum,
            "total_sales": total_orders_sum,
            "total_dealer_debt": total_dealer_debt,
            "total_payments_received": total_payments_received,
            "warehouse_stock_qty": w_stats["total_qty"],
            "warehouse_cost_value": w_stats["cost_value"],
            "warehouse_retail_value": w_stats["retail_value"],
            "dealers_stock_qty": d_stats["total_qty"],
            "dealers_stock_value": d_stats["retail_value"],
        }

    # ==================== BUYURTMALAR VA REGION RO'YXATI ====================
    def list_orders_advanced(self, region_key: str | None = None, district: str | None = None, status: str | None = None, q: str | None = None, limit: int = 50):
        where, args = [], []
        if region_key and region_key != "all":
            where.append("o.region_key = ?")
            args.append(region_key)
        if district and district != "all":
            where.append("o.district = ?")
            args.append(district)
        if status and status != "all":
            where.append("o.status = ?")
            args.append(status)
        if q:
            like = f"%{q}%"
            oid = int(q) if q.isdigit() and len(q) <= 9 else -1
            where.append("(o.id = ? OR o.phone LIKE ? OR o.user_name LIKE ? OR o.district LIKE ?)")
            args.extend([oid, like, like, like])

        sql = """
        SELECT o.*, d.region_name, d.dealer_name
        FROM orders o
        LEFT JOIN dealers d ON d.region_key = o.region_key OR d.id = o.dealer_id
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY o.id DESC LIMIT ?"
        args.append(limit)
        return self.conn.execute(sql, tuple(args)).fetchall()

    def update_order(self, order_id: int, user_name: str, phone: str, region_key: str, district: str, total: int, status: str, user: str = "SuperAdmin") -> bool:
        d = self.get_dealer_by_region(region_key)
        did = d["id"] if d else None
        self.conn.execute("""
            UPDATE orders SET
                user_name=?, phone=?, region_key=?, district=?, total=?, status=?, dealer_id=COALESCE(?, dealer_id)
            WHERE id=?
        """, (user_name, phone, region_key, district, total, status, did, order_id))
        self.log_audit(user, "Buyurtma tahrirlandi", f"№{order_id}: {user_name} ({phone}) - {district}, {total} so'm, status: {status}")
        return True

    def delete_order(self, order_id: int, user: str = "SuperAdmin") -> bool:
        self.conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
        self.log_audit(user, "Buyurtma bekor qilindi", f"№{order_id}")
        return True


