FROM python:3.12-slim

# ffmpeg is needed to merge video+audio, make MP3s and cut reels
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Deno: JavaScript runtime that yt-dlp needs to read YouTube pages
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt .
# -U so every build gets the newest yt-dlp (YouTube changes often)
RUN pip install --no-cache-dir -U -r requirements.txt gunicorn

COPY . .

ENV PORT=8000
EXPOSE 8000

# 1 worker (download jobs are kept in memory) with many threads
CMD gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 600
