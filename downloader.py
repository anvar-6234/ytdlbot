"""yt-dlp ustidagi yupqa qatlam: ma'lumot olish va yuklash."""
import os
import time
import uuid

import yt_dlp

import config

QUALITIES = {
    "1080": "1080p",
    "720": "720p",
    "480": "480p",
    "360": "360p",
    "audio": "🎵 MP3",
}


def _base_opts() -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if config.COOKIES_FILE and os.path.exists(config.COOKIES_FILE):
        opts["cookiefile"] = config.COOKIES_FILE
    if config.PROXY:
        opts["proxy"] = config.PROXY
    return opts


def extract_info(url: str) -> dict:
    """Videoni yuklamasdan ma'lumotini oladi. Playlist bo'lsa — yuzaki ro'yxat."""
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def cache_key(info: dict, quality: str) -> str:
    extractor = info.get("extractor_key") or info.get("ie_key") or "generic"
    vid = info.get("id") or info.get("webpage_url") or info.get("url")
    return f"{extractor}:{vid}:{quality}"


class Progress:
    """Yuklash holati: yt-dlp oqimidan yoziladi, asyncio tsiklidan o'qiladi."""

    def __init__(self):
        self.downloaded = 0
        self.total = 0
        self.speed = 0.0
        self.eta = None
        self.stage = "download"

    def hook(self, d: dict):
        if d["status"] == "downloading":
            self.downloaded = d.get("downloaded_bytes") or 0
            self.total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            self.speed = d.get("speed") or 0.0
            self.eta = d.get("eta")
        elif d["status"] == "finished":
            self.stage = "process"

    def pp_hook(self, d: dict):
        if d["status"] == "started":
            self.stage = "process"


def download(url: str, quality: str, progress: Progress) -> tuple[str, dict]:
    """Bitta videoni yuklaydi. (fayl_yo'li, info) qaytaradi."""
    workdir = os.path.join(config.DOWNLOAD_DIR, uuid.uuid4().hex)
    os.makedirs(workdir, exist_ok=True)

    opts = _base_opts() | {
        "outtmpl": os.path.join(workdir, "%(title).80B [%(id)s].%(ext)s"),
        "progress_hooks": [progress.hook],
        "postprocessor_hooks": [progress.pp_hook],
        "noplaylist": True,
        "writethumbnail": True,
        "max_filesize": config.MAX_FILE_SIZE,
    }

    if quality == "audio":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
            {"key": "FFmpegMetadata"},
            {"key": "EmbedThumbnail"},
        ]
    else:
        h = int(quality)
        opts["format"] = (
            f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/"
            f"bv*[height<={h}]+ba/"
            f"b[height<={h}]/bv*+ba/b"
        )
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
        ]

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    media, thumb = None, None
    for name in os.listdir(workdir):
        path = os.path.join(workdir, name)
        if name.endswith((".jpg", ".jpeg", ".png", ".webp")):
            thumb = path
        elif not name.endswith((".part", ".ytdl")):
            if media is None or os.path.getsize(path) > os.path.getsize(media):
                media = path
    if media is None:
        raise RuntimeError("Fayl yuklanmadi (hajmi chegaradan katta bo'lishi mumkin).")
    info["_thumb"] = thumb
    info["_workdir"] = workdir
    return media, info


def cleanup_old(max_age_sec: int = 3600):
    """Qolib ketgan eski vaqtinchalik papkalarni o'chiradi."""
    if not os.path.isdir(config.DOWNLOAD_DIR):
        return
    now = time.time()
    for name in os.listdir(config.DOWNLOAD_DIR):
        path = os.path.join(config.DOWNLOAD_DIR, name)
        if now - os.path.getmtime(path) > max_age_sec:
            import shutil
            shutil.rmtree(path, ignore_errors=True)
