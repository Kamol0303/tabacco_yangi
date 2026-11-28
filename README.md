# ECO — ZAVOD BOSHQARUVI, DILERLAR VA TELEGRAM MINI-APP EKOTIZIMI
## Factory Management, Regional Distribution & Telegram Bot Ecosystem

Ushbu loyiha tamaki va filtr mahsulotlari zavodi hamda butun respublika bo'ylab hududiy dilerlar tarmoqlarini to'liq boshqarish, nazorat qilish va mijozlardan buyurtma olish uchun mo'ljallangan yagona professional platformadir.

---

## 🌟 Tizim Tarkibi

1. **🏭 SuperAdmin ERP & Boshqaruv Sayti (`/site/`):**
   - **14 ta viloyat va dilerlar xaritasi:** Har bir viloyatga biriktirilgan bosh dilerlar, ularning kontaktlari, biriktirilgan hududlar va dilerlik shartnomalari.
   - **Tumanlar bo'yicha drill-down:** Viloyat ichiga kirib har bir tumandagi mijozlar, ularning manzili, telefon raqami va buyurtma tarixi.
   - **Interaktiv xarita (CartoDB / OpenStreetMap):** Buyurtmachilar joylashuvini xaritada ko'rish va Yandex / Google Maps orqali marshrut qurish.
   - **Dilerlarni boshqarish:** Yangi diler qo'shish, diler ma'lumotlarini tahrirlash, dilerlik huquqini to'xtatish (bloklash) yoki chiqarish.
   - **Markaziy ombor va zaxiralar:** 3 xil turdagi mahsulot (ECO Mint, ECO Classic, ECO Premium) qoldiqlari, partiyalar kirimi va dilerlarga jo'natmalar balansi.
   - **Moliya & Kassa:** Real vaqt rejimida tushumlar, dilerlar qarzdorligi va to'lovlar hisobi.

2. **🛍️ Telegram Mini App (Do'kon — `/`):**
   - Mijozlar uchun zamonaviy Dark & Gold interfeys.
   - Jonli mahsulotlar katalogi (fotosuratlar, tavsif va aktual narxlar).
   - Qulay savatcha, xaritada manzilni belgilash va buyurtma berish.

3. **🤖 Telegram Bot (`@eco_tabaco_bot`):**
   - Mijozlarni ro'yxatdan o'tkazish (kontakt yuborish).
   - Do'konni ochish (Mini App).
   - Adminlar uchun buyurtmalar bildirishnomasi, statusni o'zgartirish (Tasdiqlandi, Yo'lda, Yetkazildi).
   - Kompyuter yoki Chrome orqali to'g'ridan-to'g'ri SuperAdmin ERP saytiga o'tish tugmalari (`/site`, `/superadmin`, `/admin`).

---

## 🚀 Ishga Tushirish Yo'riqnomasi

### 1. Talablar
- Python 3.10+
- SQLite3
- Git

### 2. O'rnatish
```bash
# Repozitoriyani yuklab oling
git clone https://github.com/Kamol0303/tabacco_yangi.git
cd tabacco_yangi

# Virtual muhit yaratish va faollashtirish
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

# Kerakli kutubxonalarni o'rnatish
pip install -r requirements.txt
```

### 3. Sozlamalar (`.env`)
`.env.example` faylidan nusxa olib, `.env` faylini yarating:
```env
BOT_TOKEN=Sizning_Telegram_Bot_Tokeningiz
ADMIN_IDS=8031548575
PORT=8080
WEBAPP_URL=https://sizning-domen-yoki-tunnel.trycloudflare.com
```

### 4. Ishga tushirish
```bash
# Bot va Web serverni (Mini App + Zavod ERP sayti) birgalikda ishga tushirish:
python bot.py
```
*Server ishga tushgach:*
- **SuperAdmin ERP sayti:** `http://127.0.0.1:8080/site/`
- **Mini App do'kon:** `http://127.0.0.1:8080/`
- **Sog'lik tekshiruvi:** `http://127.0.0.1:8080/health`

---

## 💻 Web-sayt / Telegram Bot Buyurtmalari Uchun Aloqa:
- 📞 **Telefon:** [+998 99 570 09 13](tel:+998995700913)
- ✈️ **Telegram:** [@kamolbek222](https://t.me/kamolbek222)
- 📸 **Instagram:** [@kamol.cyber](https://www.instagram.com/kamol.cyber/)
