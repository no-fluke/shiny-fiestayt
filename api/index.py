import os
import re
from importlib.metadata import version
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, jsonify, request

app = Flask(__name__)

# Optional environment variables (set them in Vercel > Settings > Environment Variables)
API_KEY = os.environ.get("API_KEY")                  # if set, /api/info requires header x-api-key
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "*")  # e.g. https://yourwebsite.com
COOKIES_TEXT = os.environ.get("YT_COOKIES")          # optional: Netscape-format cookies.txt contents

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com",
    "music.youtube.com", "youtu.be",
}

COOKIES_PATH = None
if COOKIES_TEXT:
    COOKIES_PATH = "/tmp/cookies.txt"  # /tmp is the only writable path on Vercel
    with open(COOKIES_PATH, "w") as fh:
        fh.write(COOKIES_TEXT)


def is_youtube_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and (p.hostname or "").lower() in YOUTUBE_HOSTS


def clean(msg: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", msg).replace("ERROR: ", "")[:300]


@app.after_request
def add_headers(resp):
    resp.headers["Access-Control-Allow-Origin"] = ALLOWED_ORIGIN
    resp.headers["Access-Control-Allow-Headers"] = "x-api-key, content-type"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.before_request
def guard():
    if request.method == "OPTIONS":
        return "", 204
    if request.path == "/api/info" and API_KEY and request.headers.get("x-api-key") != API_KEY:
        return jsonify(error="Invalid or missing API key"), 401


@app.get("/")
def root():
    return jsonify(ok=True, message="API is running. Try /api/health or /api/info?url=<youtube url>")


@app.get("/api/health")
def health():
    # The GitHub Action compares this version with PyPI to decide when to redeploy.
    return jsonify(
        ok=True,
        yt_dlp=version("yt-dlp"),
        region=os.environ.get("VERCEL_REGION", "local"),
    )


@app.get("/api/info")
def info():
    url = request.args.get("url", "").strip()
    if not is_youtube_url(url):
        return jsonify(error="Provide a valid YouTube URL"), 400

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 10,
    }
    if COOKIES_PATH:
        opts["cookiefile"] = COOKIES_PATH

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            d = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        return jsonify(error="Could not process this video", detail=clean(str(e))), 502
    except Exception:
        return jsonify(error="Unexpected server error"), 500

    if d.get("is_live"):
        return jsonify(error="Live streams are not supported"), 400

    video, audio = [], []
    for f in d.get("formats", []):
        if not f.get("url") or f.get("protocol") != "https":
            continue
        vcodec, acodec = f.get("vcodec", "none"), f.get("acodec", "none")
        item = {
            "format_id": f.get("format_id"),
            "ext": f.get("ext"),
            "filesize": f.get("filesize") or f.get("filesize_approx"),
            "url": f["url"],
        }
        if vcodec != "none" and acodec != "none":      # video + audio in one file (no ffmpeg needed)
            item["height"] = f.get("height")
            video.append(item)
        elif vcodec == "none" and acodec != "none":    # audio only
            item["bitrate"] = f.get("abr")
            audio.append(item)

    video.sort(key=lambda x: x.get("height") or 0, reverse=True)
    audio.sort(key=lambda x: x.get("bitrate") or 0, reverse=True)

    return jsonify(
        title=d.get("title"),
        author=d.get("uploader"),
        duration=d.get("duration"),
        thumbnail=d.get("thumbnail"),
        video=video,
        audio=audio,
    )
