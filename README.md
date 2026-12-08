# ytdlbot — Telegram video yuklovchi bot

Linkni yuboring → sifatni tanlang → video/audio keladi. Reklamasiz.

## Imkoniyatlar
- YouTube, Instagram, TikTok, X, Facebook va 1000+ sayt (yt-dlp)
- Sifatni tanlash: 1080p / 720p / 480p / 360p
- 🎵 MP3 ga aylantirish (muqova va metadata bilan)
- Playlist yuklash (`PLAYLIST_LIMIT` tagacha)
- Yuklash va yuborishda progress bar
- Kesh: bir video bir marta yuklanadi, keyingi so'rovlarga darhol yuboriladi
- 2 GB gacha fayllar (MTProto / Telethon)
- Faqat ruxsat berilgan foydalanuvchilar (OWNER + ALLOWED_USERS + /allow)

## Ishga tushirish
1. `cp .env.example .env` va to'ldiring:
   - `BOT_TOKEN` — @BotFather dan
   - `API_ID`, `API_HASH` — https://my.telegram.org → API development tools
   - `OWNER` — sizning ID (@userinfobot)
   - `ALLOWED_USERS` — vergul bilan ID'lar
2. Ishga tushiring:
   ```bash
   docker compose up -d --build
   # yoki
   docker build -t ytdlbot . && docker run -d --env-file .env -v $PWD/data:/data --restart unless-stopped ytdlbot
   ```
Docker'siz: `pip install -r requirements.txt`, ffmpeg o'rnating, `DATA_DIR=./data python bot.py`.

## Egasi uchun buyruqlar
`/allow <id>`, `/deny <id>`, `/users`, `/stats`, `/update` (yt-dlp ni yangilash)

## YouTube "Sign in to confirm you're not a bot" desa
Brauzerdan YouTube cookie'larini `cookies.txt` (Netscape formati) qilib eksport qiling va `data/cookies.txt` ga qo'ying.
