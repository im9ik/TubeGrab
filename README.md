# TubeGrab – YouTube Video, Audio & Reels Downloader

**Created by Nitish (Imnik)**

TubeGrab is a simple website that runs on your own computer. Paste a YouTube link, pick a quality, and download the video, the music only, or short reels cut from the best moments of the video.

---

## Features

- **Paste and go:** paste a YouTube, Shorts or Instagram Reel link and the video details load right away.
- **🎬 Video download:** every quality the video has (4K, 2K, 1080p, 720p, 480p, 360p, 240p, 144p), saved as MP4 with frame rate and approximate size shown.
- **🎵 Music / Audio download:** MP3 at 320, 192 or 128 kbps, or M4A at the original quality.
- **📱 Best reels from your video:**
  - Finds the best moments using YouTube's "Most replayed" data (or chapters, or evenly spaced parts).
  - Cuts them into 30-second reels.
  - **Vertical 9:16** option for Instagram Reels, YouTube Shorts and WhatsApp Status.
  - Preview each reel before downloading.
  - **Make your own reel** by typing a start and end time.
- **More Shorts from the same channel**, each downloadable as video or MP3.
- **Auto-save:** files save to your Downloads folder as soon as they are ready, with a live progress bar.
- **Auto clean-up:** temporary files on the server are deleted after 1 hour.

---

## Requirements

- [Python 3.10+](https://www.python.org/downloads/)
- [FFmpeg](https://ffmpeg.org/download.html), installed and on your PATH (needed to join video and sound, make MP3s and cut reels)

On Windows you can install FFmpeg with:

```powershell
winget install Gyan.FFmpeg
```

---

## Setup and run

1. Open a terminal in this folder.
2. Install the packages:

   ```powershell
   pip install -r requirements.txt
   ```

3. Start the website:

   ```powershell
   python app.py
   ```

4. Open **http://127.0.0.1:5000** in your browser.

---

## How to use

1. Copy a video link from YouTube.
2. Paste it in the box (Ctrl+V or the 📋 Paste button).
3. Choose a tab:
   - **🎬 Video:** pick a quality and click ⬇ Download.
   - **🎵 Music / Audio:** pick MP3 or M4A and click ⬇ Download.
   - **📱 Reels / Shorts:** preview the best moments and click ⬇ Download Reel, or make your own reel.
4. The file saves to your Downloads folder when it is ready.

---

## Deploy online (Render, free)

The project includes a `Dockerfile` that installs Python, FFmpeg and gunicorn.

1. Go to [render.com](https://render.com) and sign in with GitHub.
2. Click **New → Web Service** and choose the `TubeGrab` repository.
3. Render detects the `Dockerfile`. Choose the **Free** plan and click **Create Web Service**.
4. After the build finishes, your site is live at `https://<your-app>.onrender.com`.

You can also run it with Docker anywhere (VPS, Railway, Fly.io):

```powershell
docker build -t tubegrab .
docker run -p 8000:8000 tubegrab
```

**Note:** YouTube often blocks downloads from cloud servers ("Sign in to confirm you're not a bot"). If that happens, the site works best when run on your own computer. Free hosting also sleeps when idle and has limited disk and bandwidth, so large 4K downloads may fail.

---

## Project files

| File | What it does |
|---|---|
| `app.py` | The server (Flask + yt-dlp): reads videos, finds best moments, downloads and cuts reels |
| `static/index.html` | The website page |
| `requirements.txt` | Python packages needed |
| `Dockerfile` | Builds the app with FFmpeg for online hosting |
| `downloads/` | Temporary files (deleted automatically) |

---

## Tips

- If a video stops working, update yt-dlp, because YouTube changes often:

  ```powershell
  pip install -U yt-dlp
  ```

- 4K videos are large and take longer to prepare.

---

## Disclaimer

This tool is for **personal use only**. Download only videos you own or have permission to download. Downloading YouTube videos may go against YouTube's Terms of Service, so respect copyright and the rights of creators.

---

Made with ❤️ by **Nitish (Imnik)**
