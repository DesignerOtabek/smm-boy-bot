# SMM BOY BOT — 24/7 O'chmaydigan Xostingga Qo'yish Qo'llanmasi

## ⚠️ Muhim eslatma
- **Bepul** xostinglar (Vercel, Render Free, PythonAnywhere Free va h.k.) bir necha daqiqadan keyin uxlab qoladi yoki botni o'chirib qo'yadi.
- **Haqiqiy 24/7 o'chmaydigan** ishlash uchun **Linux VPS (Ubuntu)** yoki **Railway Worker (Docker)** dan foydalaning.
- Botni serverda ishga tushirgach, **kompyuteringizdagi botni to'xtating** (aks holda `TelegramConflictError` chiqadi).

---

## 1-usul (Eng ishonchli va arzon): Ubuntu Linux VPS + `systemd`
Masalan: **Aeza / Timeweb / Contabo / DigitalOcean / Hetzner** (Ubuntu 22.04 / 24.04).

### 1. Loyiha fayllarini serverga yuklang
```bash
mkdir -p /opt/smm_boy_bot
```
`smm_boy_bot` papkasidagi barcha fayllarni (shu jumladan `.env` va `smm_boy_bot.db` ni ham — barcha narxlar va mijozlar saqlanishi uchun) `/opt/smm_boy_bot` ichiga yuklang.

### 2. Python va kutubxonalarni o'rnating
```bash
cd /opt/smm_boy_bot
apt update && apt install -y python3.12 python3.12-venv
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. 24/7 avtomatik ishlaydigan servisni yoqing
```bash
cp /opt/smm_boy_bot/smm_boy_bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable smm_boy_bot
systemctl start smm_boy_bot
systemctl status smm_boy_bot
```
> Server qayta yonsa ham, xatolik chiqsa ham bot **5 soniyada avtomatik qayta ishga tushadi** va hech qachon o'chmaydi.

Loglarni ko'rish:
```bash
journalctl -u smm_boy_bot -f
```

---

## 2-usul: Docker orqali ishga tushirish (istalgan VPS / Cloud)
```bash
cd /opt/smm_boy_bot
docker build -t smm-boy-bot .
docker run -d \
  --name smm-boy-bot \
  --restart unless-stopped \
  --env-file .env \
  -v $(pwd)/smm_boy_bot.db:/app/smm_boy_bot.db \
  smm-boy-bot
```

---

## 3-usul: Railway (`railway.app`) — 24/7 O'chmaydigan Baza va Bot
1. Loyihani **Private GitHub** repoga yuklang (`.env` va `*.db` ni yuklamang).
2. Railway da `New Project -> Deploy from GitHub Repo` ni tanlang (`railway.json`, `Dockerfile` va `Procfile` avtomatik ishlaydi).
3. **Doimiy o'chmaydigan BAZA (foydalanuvchilar, balans, buyurtma va qo'shilgan narxlar o'chib ketmasligi uchun — SHART!):**
   - **Eng zo'r usul (PostgreSQL):** Railway loyihangizda **`+ New` -> `Database` -> `Add PostgreSQL`** bosing, so'ng bot servisingizdagi **Variables** ga `DATABASE_URL = ${{Postgres.DATABASE_URL}}` qilib ulang.
   - *(Yoki Volume usuli:)* Bot servisingizda **Settings -> Volumes -> Add Volume** bosib Mount Path ni `/app/data` qiling — bot `RAILWAY_VOLUME_MOUNT_PATH` orqali bazani avtomatik `/app/data/smm_boy_bot.db` da doimiy saqlaydi!
   - Endi botni yangilab qayta yuklasangiz ham, server o'chib yonsa ham **hamma mijozlar, obunachilar, buyurtmalar va admin paneldan qo'shilgan narx/kategoriyalar joyida turadi!** Istalgan payt Admin Panel → **Broadcast** orqali barcha mijozlarga xabar yuborishingiz mumkin.
4. **Variables** bo'limiga `.env` dagi qiymatlarni kiriting (`BOT_TOKEN`, `BOT_USERNAME`, `ADMIN_IDS`, `MANUAL_PAYMENT_CARD`, `MANUAL_PAYMENT_HOLDER`, `MANUAL_PAYMENT_PHONE`, `SUPPORT_USERNAME`).
5. **Hech kim kirmasa ham o'chib qolmasligi uchun:**
   - Railway -> Service -> **Settings -> Networking**: **Serverless / App Sleeping** tugmasini **O'CHIQ (OFF)** qiling.
   - **Generate Domain** ni bosing — bot avtomatik `$PORT` da `/health` serverini yoqadi va har 50 soniyada (`KEEPALIVE_INTERVAL_SECONDS=50`) Keep-Alive ping yuborib turadi, shuningdek tarmoq uzilsa ham o'zi qayta ulanadi.
   - Qo'shimcha tashqi uyg'otuvchi sifatida **UptimeRobot** (`uptimerobot.com`, bepul) ga `https://<sizning-railway-domeningiz>/health` manzilini har 5 daqiqada ping qiladigan qilib qo'shing.
   - *(Eslatma: Railway Trial bepul krediti tugasa xosting to'xtaydi; doimiy uzluksiz 24/7 ishlashi uchun Railway Hobby \$5/oy reja yoki 1-usuldagi Linux VPS kerak bo'ladi.)*
