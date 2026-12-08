import asyncio
import logging
import os
import re
import shutil
import time
import uuid

from telethon import Button, TelegramClient, events
from telethon.tl.types import DocumentAttributeAudio, DocumentAttributeVideo

import config
import downloader
from db import DB

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ytdlbot")

os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
db = DB(config.DB_PATH)
client = TelegramClient(os.path.join(config.DATA_DIR, "bot"), config.API_ID, config.API_HASH)
semaphore = asyncio.Semaphore(config.MAX_CONCURRENT)

URL_RE = re.compile(r"https?://\S+")
# Tugma bosilganda kerak bo'ladigan linklar (callback_data 64 baytdan oshmasligi kerak)
pending: dict[str, dict] = {}


# ---------------- yordamchi funksiyalar ----------------
def is_allowed(uid: int) -> bool:
    return (
        config.PUBLIC_MODE
        or uid == config.OWNER
        or uid in config.ALLOWED_USERS
        or uid in db.users()
    )


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def bar(done: float, total: float, width: int = 16) -> str:
    if not total:
        return "▱" * width + "  ?%"
    pct = min(done / total, 1.0)
    filled = int(pct * width)
    return "▰" * filled + "▱" * (width - filled) + f"  {pct * 100:.1f}%"


async def safe_edit(msg, text: str):
    try:
        await msg.edit(text)
    except Exception:  # "message not modified", flood va h.k.
        pass


def quality_buttons(token: str):
    q = downloader.QUALITIES
    return [
        [Button.inline(q["1080"], f"{token}|1080"), Button.inline(q["720"], f"{token}|720")],
        [Button.inline(q["480"], f"{token}|480"), Button.inline(q["360"], f"{token}|360")],
        [Button.inline(q["audio"], f"{token}|audio")],
        [Button.inline("❌ Bekor qilish", f"{token}|cancel")],
    ]


# ---------------- buyruqlar ----------------
@client.on(events.NewMessage(pattern=r"^/start"))
async def start(event):
    if not is_allowed(event.sender_id):
        await event.reply(f"⛔ Sizda ruxsat yo'q.\nSizning ID: `{event.sender_id}`")
        return
    await event.reply(
        "👋 Salom! Menga YouTube (yoki boshqa sayt) linkini yuboring — videoni yuklab beraman.\n\n"
        "• Sifatni tanlash (1080p…360p)\n"
        "• 🎵 Audioga (MP3) aylantirish\n"
        "• Playlistlarni yuklash\n"
        "• Kesh: bir marta yuklangan video darhol qayta yuboriladi\n\n"
        "/help — yordam"
    )


@client.on(events.NewMessage(pattern=r"^/help"))
async def help_cmd(event):
    text = (
        "📖 **Foydalanish**: linkni yuboring va sifatni tanlang.\n\n"
        "Qo'llab-quvvatlanadigan saytlar: YouTube, Instagram, TikTok, X/Twitter, "
        "Facebook, Vimeo va yana 1000+ sayt (yt-dlp).\n"
    )
    if event.sender_id == config.OWNER:
        text += (
            "\n👑 **Egasi uchun**:\n"
            "/allow <id> — foydalanuvchiga ruxsat berish\n"
            "/deny <id> — ruxsatni olish\n"
            "/users — ruxsat berilganlar\n"
            "/stats — statistika\n"
            "/update — yt-dlp ni yangilash"
        )
    await event.reply(text)


@client.on(events.NewMessage(pattern=r"^/(allow|deny) (\d+)"))
async def allow_deny(event):
    if event.sender_id != config.OWNER:
        return
    cmd, uid = event.pattern_match.group(1), int(event.pattern_match.group(2))
    if cmd == "allow":
        db.add_user(uid)
        await event.reply(f"✅ `{uid}` ga ruxsat berildi.")
    else:
        db.remove_user(uid)
        await event.reply(f"🚫 `{uid}` dan ruxsat olindi.")


@client.on(events.NewMessage(pattern=r"^/users"))
async def users_cmd(event):
    if event.sender_id != config.OWNER:
        return
    ids = sorted(config.ALLOWED_USERS | db.users())
    await event.reply("👥 Ruxsat berilganlar:\n" + ("\n".join(f"`{i}`" for i in ids) or "— yo'q —"))


@client.on(events.NewMessage(pattern=r"^/stats"))
async def stats_cmd(event):
    if event.sender_id != config.OWNER:
        return
    users, total, cached = db.summary()
    du = shutil.disk_usage(config.DATA_DIR)
    await event.reply(
        f"📊 Foydalanuvchilar: {users}\n⬇️ Yuklashlar: {total}\n💾 Keshdagi fayllar: {cached}\n"
        f"🗄 Disk: {human(du.used)} / {human(du.total)}"
    )


@client.on(events.NewMessage(pattern=r"^/update"))
async def update_cmd(event):
    if event.sender_id != config.OWNER:
        return
    msg = await event.reply("🔄 yt-dlp yangilanmoqda…")
    proc = await asyncio.create_subprocess_exec(
        "pip", "install", "-U", "--no-cache-dir", "yt-dlp[default]",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    tail = out.decode(errors="ignore").strip().splitlines()[-1:] or [""]
    await safe_edit(msg, f"✅ Tayyor. Yangi versiya qo'llanishi uchun botni qayta ishga tushiring.\n`{tail[0]}`")


# ---------------- link qabul qilish ----------------
@client.on(events.NewMessage(func=lambda e: e.is_private and e.text and not e.text.startswith("/")))
async def on_link(event):
    if not is_allowed(event.sender_id):
        await event.reply(f"⛔ Sizda ruxsat yo'q.\nSizning ID: `{event.sender_id}`")
        return
    m = URL_RE.search(event.text)
    if not m:
        await event.reply("🔗 Iltimos, video linkini yuboring.")
        return
    url = m.group(0)
    msg = await event.reply("🔍 Ma'lumot olinmoqda…")
    try:
        info = await asyncio.to_thread(downloader.extract_info, url)
    except Exception as e:
        await safe_edit(msg, f"❌ Linkni o'qib bo'lmadi:\n`{str(e)[:300]}`")
        return

    token = uuid.uuid4().hex[:10]
    if info.get("_type") == "playlist":
        entries = [x for x in (info.get("entries") or []) if x][: config.PLAYLIST_LIMIT]
        pending[token] = {"url": url, "playlist": entries, "user": event.sender_id}
        text = (
            f"📃 **Playlist:** {info.get('title', '')}\n"
            f"Videolar: {len(entries)} ta (maks. {config.PLAYLIST_LIMIT})\n\nSifatni tanlang:"
        )
    else:
        pending[token] = {"url": url, "info": info, "user": event.sender_id}
        dur = info.get("duration")
        dur_s = time.strftime("%H:%M:%S", time.gmtime(dur)) if dur else "—"
        text = (
            f"🎬 **{info.get('title', 'Video')}**\n"
            f"👤 {info.get('uploader') or '—'}   ⏱ {dur_s}\n\nSifatni tanlang:"
        )
    await msg.edit(text, buttons=quality_buttons(token))


@client.on(events.CallbackQuery(pattern=rb"^[0-9a-f]{10}\|"))
async def on_choice(event):
    token, quality = event.data.decode().split("|", 1)
    job = pending.get(token)
    if not job:
        await event.answer("Bu so'rov eskirgan, linkni qayta yuboring.", alert=True)
        return
    if event.sender_id != job["user"]:
        await event.answer("Bu tugma siz uchun emas.", alert=True)
        return
    pending.pop(token, None)
    if quality == "cancel":
        await event.edit("❌ Bekor qilindi.")
        return
    await event.answer()
    msg = await event.edit("⏳ Navbatda…")

    if "playlist" in job:
        entries = job["playlist"]
        for i, entry in enumerate(entries, 1):
            url = entry.get("url") or entry.get("webpage_url")
            if not url:
                continue
            if not url.startswith("http"):
                url = f"https://www.youtube.com/watch?v={url}"
            status = await client.send_message(event.chat_id, f"[{i}/{len(entries)}] ⏳ {entry.get('title', '')}")
            await process(event.chat_id, event.sender_id, url, quality, status, entry)
        await safe_edit(msg, f"✅ Playlist tugadi: {len(entries)} ta video.")
    else:
        await process(event.chat_id, event.sender_id, job["url"], quality, msg, job["info"])


# ---------------- asosiy jarayon ----------------
async def process(chat_id: int, user_id: int, url: str, quality: str, status, info: dict):
    key = downloader.cache_key(info, quality)

    # 1) Kesh: avval yuborilgan faylni qayta yuklamasdan jo'natamiz
    cached = db.get_cache(key)
    if cached:
        try:
            old = await client.get_messages(cached[0], ids=cached[1])
            if old and old.media:
                await client.send_file(chat_id, old.media, caption=old.text)
                await status.delete()
                db.inc(user_id)
                return
        except Exception as e:
            log.warning("Kesh ishlamadi (%s): %s", key, e)
        db.del_cache(key)

    async with semaphore:
        progress = downloader.Progress()
        task = asyncio.create_task(asyncio.to_thread(downloader.download, url, quality, progress))

        # 2) Yuklash jarayonini ko'rsatish
        last = ""
        while not task.done():
            if progress.stage == "process":
                text = "⚙️ Qayta ishlanmoqda (ffmpeg)…"
            else:
                eta = f"{int(progress.eta)} s" if progress.eta else "—"
                text = (
                    f"⬇️ **Yuklanmoqda**\n{bar(progress.downloaded, progress.total)}\n"
                    f"{human(progress.downloaded)} / {human(progress.total)}\n"
                    f"🚀 {human(progress.speed)}/s   ⏳ {eta}"
                )
            if text != last:
                await safe_edit(status, text)
                last = text
            await asyncio.wait({task}, timeout=4)

        try:
            path, full = task.result()
        except Exception as e:
            log.exception("Yuklashda xato")
            await safe_edit(status, f"❌ Yuklab bo'lmadi:\n`{str(e)[:400]}`")
            return

        try:
            size = os.path.getsize(path)
            if size > config.MAX_FILE_SIZE:
                await safe_edit(status, f"❌ Fayl juda katta: {human(size)}")
                return

            # 3) Telegramga yuborish (progress bilan)
            state = {"t": 0.0}

            async def up_cb(cur, tot):
                now = time.monotonic()
                if now - state["t"] < 4:
                    return
                state["t"] = now
                await safe_edit(status, f"⬆️ **Yuborilmoqda**\n{bar(cur, tot)}\n{human(cur)} / {human(tot)}")

            caption = f"🎬 {full.get('title', '')}\n🔗 {full.get('webpage_url', url)}"[:1000]
            thumb = full.get("_thumb")
            if quality == "audio":
                attrs = [DocumentAttributeAudio(
                    duration=int(full.get("duration") or 0),
                    title=full.get("title"),
                    performer=full.get("uploader"),
                )]
                sent = await client.send_file(
                    chat_id, path, caption=caption, attributes=attrs,
                    thumb=thumb, progress_callback=up_cb,
                )
            else:
                attrs = [DocumentAttributeVideo(
                    duration=int(full.get("duration") or 0),
                    w=int(full.get("width") or 0),
                    h=int(full.get("height") or 0),
                    supports_streaming=True,
                )]
                sent = await client.send_file(
                    chat_id, path, caption=caption, attributes=attrs,
                    thumb=thumb, supports_streaming=True, progress_callback=up_cb,
                )
            db.set_cache(key, chat_id, sent.id)
            db.inc(user_id)
            await status.delete()
        except Exception as e:
            log.exception("Yuborishda xato")
            await safe_edit(status, f"❌ Yuborishda xato:\n`{str(e)[:400]}`")
        finally:
            shutil.rmtree(full.get("_workdir", ""), ignore_errors=True)


async def janitor():
    while True:
        downloader.cleanup_old()
        await asyncio.sleep(1800)


if __name__ == "__main__":
    client.start(bot_token=config.BOT_TOKEN)
    log.info("Bot ishga tushdi")
    client.loop.create_task(janitor())
    client.run_until_disconnected()
