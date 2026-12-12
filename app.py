"""
YouTube Video Downloader - local website
Run:  python app.py   then open http://127.0.0.1:5000
"""
import os
import re
import shutil
import subprocess
import threading
import time
import uuid

from flask import Flask, jsonify, request, send_file, send_from_directory
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static")

# job_id -> dict(status, percent, speed, eta, file, filename, error, created)
JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_TTL_SECONDS = 60 * 60  # delete finished files after 1 hour


# ---------------------------------------------------------------- helpers
def base_opts():
    return {"quiet": True, "no_warnings": True, "noplaylist": True}


BLOCKED_HINTS = ("failed to extract any player response", "sign in to confirm",
                 "not a bot", "http error 429", "precondition check failed")


def friendly_error(e, prefix="Could not read this link"):
    msg = str(e).replace("ERROR: ", "")
    if any(h in msg.lower() for h in BLOCKED_HINTS):
        return ("YouTube is blocking this server right now (it limits downloads from cloud "
                "hosting). Please try again in a few minutes, or run TubeGrab on your own "
                "computer with 'python app.py', where it works fully.")
    if "unsupported url" in msg.lower():
        return "This link is not supported. Please paste a YouTube, Shorts or Instagram Reel link."
    if "private video" in msg.lower():
        return "This video is private."
    if "video unavailable" in msg.lower():
        return "This video is unavailable (deleted, blocked in this country, or age-restricted)."
    return f"{prefix}: {msg[:250]}"


def human_size(num):
    if not num:
        return None
    for unit in ["B", "KB", "MB", "GB"]:
        if num < 1024:
            return f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


def quality_label(h):
    tags = {4320: "8K", 2160: "4K", 1440: "2K", 1080: "Full HD", 720: "HD"}
    return f"{h}p" + (f" ({tags[h]})" if h in tags else "")


def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]+', "", name or "video").strip()
    return name[:120] or "video"


def thumb_for(entry):
    thumbs = entry.get("thumbnails") or []
    if thumbs:
        return thumbs[-1].get("url")
    if entry.get("thumbnail"):
        return entry["thumbnail"]
    vid = entry.get("id")
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None


def fmt_time(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def find_highlights(info, n=6, clip_len=30):
    """Pick the best moments of a video to cut into reels.
    1) YouTube 'Most replayed' heatmap peaks  2) chapters  3) evenly spaced."""
    dur = info.get("duration") or 0
    if dur < 15:
        return []
    clip_len = min(clip_len, dur)
    candidates = []  # (score, center_time, reason)
    heat = info.get("heatmap") or []
    chapters = info.get("chapters") or []
    if heat:
        for i, h in enumerate(heat):
            prev = heat[i - 1]["value"] if i > 0 else -1
            nxt = heat[i + 1]["value"] if i < len(heat) - 1 else -1
            if h["value"] >= prev and h["value"] >= nxt:
                mid = (h["start_time"] + h["end_time"]) / 2
                candidates.append((h["value"], mid, "🔥 Most replayed"))
        candidates.sort(key=lambda c: c[0], reverse=True)
    elif chapters:
        for c in chapters:
            candidates.append((None, c["start_time"] + clip_len / 2, f"📖 {c.get('title', 'Chapter')}"))
    else:
        for k in range(n):
            candidates.append((None, dur * (k + 1) / (n + 1), "✂️ Auto clip"))

    picked = []
    for score, mid, reason in candidates:
        start = max(0, min(mid - clip_len / 2, dur - clip_len))
        end = min(dur, start + clip_len)
        if any(not (end <= p["start"] or start >= p["end"]) for p in picked):
            continue
        picked.append({
            "start": round(start, 1), "end": round(end, 1),
            "label": f"{fmt_time(start)} – {fmt_time(end)}",
            "reason": reason,
            "score": round(score * 100) if score is not None else None,
        })
        if len(picked) >= n:
            break
    return picked


def make_vertical(path):
    """Center-crop a video to 9:16 (reel format) with ffmpeg."""
    out = os.path.splitext(path)[0] + " (reel).mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", path,
        "-vf", "crop='min(iw,ih*9/16)':ih,scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out,
    ], check=True)
    os.remove(path)
    return out


# ---------------------------------------------------------------- pages
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------------------------------------------------------------- info
@app.post("/api/info")
def api_info():
    url = (request.json or {}).get("url", "").strip()
    if not url:
        return jsonify(error="Please paste a link."), 400
    try:
        with yt_dlp.YoutubeDL(base_opts()) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=friendly_error(e)), 400

    formats = info.get("formats") or []
    best_audio_size = 0
    for f in formats:
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none"):
            size = f.get("filesize") or f.get("filesize_approx") or 0
            best_audio_size = max(best_audio_size, size)

    by_height = {}
    for f in formats:
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        size = f.get("filesize") or f.get("filesize_approx") or 0
        cur = by_height.get(h)
        if cur is None or size > cur["size"]:
            by_height[h] = {"size": size, "fps": f.get("fps")}

    videos = []
    for h in sorted(by_height, reverse=True):
        d = by_height[h]
        total = d["size"] + best_audio_size if d["size"] else 0
        videos.append({
            "height": h,
            "label": quality_label(h),
            "fps": int(d["fps"]) if d["fps"] else None,
            "size": human_size(total),
        })

    audios = [
        {"id": "mp3-320", "label": "MP3 · 320 kbps (best)"},
        {"id": "mp3-192", "label": "MP3 · 192 kbps"},
        {"id": "mp3-128", "label": "MP3 · 128 kbps (small)"},
        {"id": "m4a", "label": "M4A · original quality"},
    ]

    return jsonify(
        highlights=find_highlights(info),
        duration_sec=info.get("duration"),
        id=info.get("id"),
        title=info.get("title"),
        uploader=info.get("uploader") or info.get("channel"),
        channel_url=info.get("channel_url") or info.get("uploader_url"),
        thumbnail=info.get("thumbnail"),
        duration=info.get("duration_string") or info.get("duration"),
        views=info.get("view_count"),
        extractor=info.get("extractor_key"),
        webpage_url=info.get("webpage_url") or url,
        videos=videos,
        audios=audios,
    )


# ---------------------------------------------------------------- shorts / reels
@app.post("/api/reels")
def api_reels():
    data = request.json or {}
    url = data.get("url", "").strip()
    channel_url = (data.get("channel_url") or "").strip()
    if not url and not channel_url:
        return jsonify(error="Please paste a link."), 400

    try:
        if not channel_url:
            # Is the pasted link already a channel? otherwise look up its channel
            if re.search(r"youtube\.com/(@|channel/|c/|user/)", url) and "watch" not in url:
                channel_url = re.sub(r"/(videos|shorts|streams|featured).*$", "", url)
            else:
                with yt_dlp.YoutubeDL(base_opts()) as ydl:
                    info = ydl.extract_info(url, download=False)
                channel_url = info.get("channel_url") or info.get("uploader_url")
                if not channel_url:
                    # Non-YouTube (e.g. Instagram reel): return the reel itself
                    return jsonify(channel=info.get("uploader"), reels=[{
                        "id": info.get("id"),
                        "title": info.get("title"),
                        "thumbnail": info.get("thumbnail"),
                        "url": info.get("webpage_url") or url,
                        "views": info.get("view_count"),
                    }])

        opts = base_opts() | {"extract_flat": True, "playlistend": 40, "noplaylist": False}
        with yt_dlp.YoutubeDL(opts) as ydl:
            tab = ydl.extract_info(channel_url.rstrip("/") + "/shorts", download=False)
    except Exception as e:  # noqa: BLE001
        if "does not have a shorts tab" in str(e):
            return jsonify(channel="", reels=[])
        return jsonify(error=friendly_error(e, "Could not load reels")), 400

    reels = []
    for e in tab.get("entries") or []:
        if not e or not e.get("id"):
            continue
        reels.append({
            "id": e["id"],
            "title": e.get("title"),
            "thumbnail": thumb_for(e),
            "url": f"https://www.youtube.com/shorts/{e['id']}",
            "views": e.get("view_count"),
        })
    channel = (tab.get("channel") or tab.get("uploader") or tab.get("title") or "").replace(" - Shorts", "")
    return jsonify(channel=channel, reels=reels)


# ---------------------------------------------------------------- download jobs
def run_job(job_id, url, kind, quality, clip=None):
    job_dir = os.path.join(DOWNLOAD_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    def hook(d):
        with JOBS_LOCK:
            job = JOBS[job_id]
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                done = d.get("downloaded_bytes") or 0
                job["percent"] = round(done * 100 / total, 1) if total else job["percent"]
                job["speed"] = human_size(d.get("speed")) and human_size(d.get("speed")) + "/s"
                job["eta"] = d.get("eta")
                job["status"] = "downloading"
            elif d["status"] == "finished":
                job["status"] = "processing"

    opts = base_opts() | {
        "outtmpl": os.path.join(job_dir, "%(title).120B [%(id)s].%(ext)s"),
        "progress_hooks": [hook],
        "windowsfilenames": True,
    }

    if kind == "audio":
        if quality == "m4a":
            opts["format"] = "bestaudio[ext=m4a]/bestaudio"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]
        else:
            kbps = quality.split("-")[-1] if quality.startswith("mp3") else "192"
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": kbps,
            }]
        opts["postprocessors"].append({"key": "FFmpegMetadata"})
    else:
        h = int(quality) if str(quality).isdigit() else 1080
        opts["format"] = (
            f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
        )
        opts["merge_output_format"] = "mp4"

    if clip:  # cut only a part of the video (reel)
        start, end = float(clip["start"]), float(clip["end"])
        opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(start, end)])
        opts["force_keyframes_at_cuts"] = True
        opts["outtmpl"] = os.path.join(
            job_dir, f"%(title).90B [{fmt_time(start).replace(':', '.')}-{fmt_time(end).replace(':', '.')}].%(ext)s")

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        files = [f for f in os.listdir(job_dir) if not f.endswith((".part", ".ytdl"))]
        if not files:
            raise RuntimeError("No file was produced.")
        files.sort(key=lambda f: os.path.getsize(os.path.join(job_dir, f)), reverse=True)
        path = os.path.join(job_dir, files[0])
        if clip and clip.get("vertical") and kind == "video":
            with JOBS_LOCK:
                JOBS[job_id]["status"] = "processing"
            path = make_vertical(path)
        with JOBS_LOCK:
            JOBS[job_id].update(status="done", percent=100,
                                file=path, filename=os.path.basename(path))
    except Exception as e:  # noqa: BLE001
        with JOBS_LOCK:
            JOBS[job_id].update(status="error", error=friendly_error(e, "Download failed"))


@app.post("/api/download")
def api_download():
    data = request.json or {}
    url = data.get("url", "").strip()
    kind = data.get("kind", "video")
    quality = str(data.get("quality", "720"))
    if not url:
        return jsonify(error="Missing link."), 400
    job_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "starting", "percent": 0, "speed": None, "eta": None,
                        "file": None, "filename": None, "error": None, "created": time.time()}
    clip = data.get("clip")
    if clip:
        try:
            if float(clip["end"]) <= float(clip["start"]):
                return jsonify(error="End time must be after start time."), 400
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Invalid clip times."), 400
    threading.Thread(target=run_job, args=(job_id, url, kind, quality, clip), daemon=True).start()
    return jsonify(job_id=job_id)


@app.get("/api/progress/<job_id>")
def api_progress(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify(error="Unknown job"), 404
        return jsonify({k: v for k, v in job.items() if k != "file"})


@app.get("/api/file/<job_id>")
def api_file(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        return jsonify(error="File not ready"), 404
    return send_file(job["file"], as_attachment=True, download_name=job["filename"])


def cleanup_loop():
    while True:
        time.sleep(300)
        now = time.time()
        with JOBS_LOCK:
            old = [j for j, v in JOBS.items() if now - v["created"] > JOB_TTL_SECONDS]
            for j in old:
                JOBS.pop(j, None)
        for j in old:
            shutil.rmtree(os.path.join(DOWNLOAD_DIR, j), ignore_errors=True)


# start the clean-up thread both for "python app.py" and for gunicorn
threading.Thread(target=cleanup_loop, daemon=True).start()

if __name__ == "__main__":
    # On a server (Render, Railway, VPS...) PORT is given by the host
    port = int(os.environ.get("PORT", 5000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    app.run(host=host, port=port, debug=False, threaded=True)
