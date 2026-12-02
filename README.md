# ⚡ SMM BOY BOT — Professional Telegram Marketplace

**SMM BOY BOT** — bu Python 3.12+, Aiogram 3.x, SQLAlchemy 2.0 (async) va PostgreSQL/SQLite asosida qurilgan, **Black + Electric Blue** futuristik dizaynga ega to'liq ishchi raqamli xizmatlar marketplace botidir.

---

## ✨ Asosiy Imkoniyatlar

- **13 ta asosiy bo'limli menyu (O'zbek tilida)**:
  - ⭐ Telegram Stars
  - 💎 Telegram NFT
  - 🎁 Telegram Gifts
  - 👤 Telegram Usernames
  - 📱 SMM Xizmatlar (Telegram, Instagram va b.)
  - 🎮 Onlayn O'yinlar (PUBG UC, MLBB Diamonds)
  - 🛍 Raqamli Mahsulotlar (Telegram Premium, ChatGPT Plus, Canva Pro)
  - 💳 Mening Balansim & Tranzaksiyalar tarixi
  - 📦 Buyurtmalarim (kuzatish, bekor qilish, qaytarish)
  - 👤 Profilim (faqat Telegram ID va Username — telefon raqam so'ralmaydi!)
  - 🎟 Promo-kodlar (chegirma va balans bonusi)
  - 👥 Referal Tizimi (anti-fraud himoyasi bilan)
  - ☎️ Qo'llab-quvvatlash (operator va ticket tizimi)
- **To'lov tizimlari arxitekturasi**:
  - ⭐ Rasmiy Telegram Stars (`XTR` Bot API `send_invoice` + `pre_checkout_query`)
  - 🔷 Click.uz (rasmiy MD5 imzo tekshiruvi va webhook)
  - 💠 Payme.uz (rasmiy JSON-RPC Merchant API va Basic Auth)
  - 🧾 Karta orqali qo'lda to'lov (chek yuborish va Admin tasdiqlashi)
  - 💳 Ichki balans (atomar ledger tranzaksiyalari bilan)
- **Kuchli Admin Panel (`/admin`)**:
  - Dashboard (foydalanuvchilar, tushum, buyurtmalar)
  - Foydalanuvchilarni qidirish, balans qo'shish/yechish, bloklash
  - Kategoriya va mahsulotlar CRUD, narx belgilash
  - Buyurtmalarni boshqarish va Refund (mablag' qaytarish)
  - Qo'lda to'lov cheklarini tasdiqlash / rad etish
  - Promo-kod yaratish
  - API provayderlarni sozlash va ulanishni tekshirish
  - Barcha foydalanuvchilarga xabar tarqatish (Broadcast)
  - Bot sozlamalari (Texnik rejim, referal bonusi, karta, support)

---

## 📁 Loyiha Tuzilmasi

```text
smm_boy_bot/
├── bot.py                 # Asosiy ishga tushirish fayli
├── config.py              # .env sozlamalari (Pydantic Settings)
├── alembic.ini            # Alembic migratsiya konfiguratsiyasi
├── requirements.txt       # Python kutubxonalari
├── start_bot.bat          # Windows CMD tezkor ishga tushirish skripti
├── .env.example           # Muhit o'zgaruvchilari namunasi
├── database/              # SQLAlchemy modellar, engine, seed va Alembic migratsiyalar
├── handlers/              # Foydalanuvchi menyulari va FSM oqimlari
├── keyboards/             # Futuristik inline klaviaturalar
├── services/              # Biznes mantiq (buyurtma, to'lov, referal, promo, xabarnomalar)
├── middlewares/           # DB sessiya, avtorizatsiya va anti-spam throttling
├── payments/              # Stars, Click, Payme, Manual va FastAPI webhook server
├── providers/             # SMM, Digital, Game va Telegram Goods API adapterlari
├── admin/                 # Himoyalangan Admin Panel
├── utils/                 # Formatlash, validatorlar, xavfsizlik va logging
└── tests/                 # Avtomatlashtirilgan Pytest testlar to'plami
```

---

## 🛠 O'rnatish va Sozlash (Windows CMD)

### 1. Loyiha papkasiga o'ting
```cmd
cd C:\Users\Otabek\Desktop\bro\smm_boy_bot
```

### 2. Virtual muhit (venv) yarating va faollashtiring
```cmd
python -m venv venv
venv\Scripts\activate
```

### 3. Kutubxonalarni o'rnating
```cmd
pip install -r requirements.txt
```

### 4. `.env` faylini sozlang
```cmd
copy .env.example .env
notepad .env
```
`.env` ichida kamida quyidagilarni to'ldiring:
- `BOT_TOKEN` — `@BotFather` dan olingan token
- `BOT_USERNAME` — bot username (`@` belgisiz)
- `ADMIN_IDS` — sizning Telegram ID raqamingiz (masalan: `123456789`)
- `DATABASE_URL` — lokal test uchun SQLite qoldiring yoki PostgreSQL manzilini yozing:
  `postgresql+asyncpg://postgres:password@localhost:5432/smm_boy_bot`

### 5. Ma'lumotlar bazasi migratsiyasini ishga tushiring
```cmd
alembic upgrade head
```

### 6. Botni ishga tushiring
```cmd
python bot.py
```
Yoki shunchaki `start_bot.bat` faylini ishga tushiring!

---

## 🧪 Avtomatlashtirilgan Testlarni Ishga Tushirish

```cmd
pytest -v
```

---

## 🔒 Xavfsizlik Tamoyillari

- Tasdiqlanmagan to'lovlar **hech qachon** muvaffaqiyatli deb belgilanmaydi.
- Sozlanmagan tashqi API provayderlar uchun soxta tranzaksiya yaratilmaydi — aniq "mavjud emas" holati ko'rsatiladi.
- Foydalanuvchilarning telefon raqamlari so'ralmaydi va saqlanmaydi.
- Takroriy buyurtma va takroriy to'lovlarga qarshi idempotency himoyasi o'rnatilgan.
