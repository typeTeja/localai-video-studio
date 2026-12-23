# LocalAI Video Studio

Two-part local LLM video generation studio:

- **`web/`** — Lightweight FastAPI Web UI & reverse proxy (deploy in **Coolify**).
- **`worker/`** — Render Worker API (runs on your GPU server with Ollama, Playwright, Three.js, and FFmpeg `h264_nvenc`).

## Deploy `web/` in Coolify (via GitHub)

1. Push this repo to GitHub.
2. In Coolify, create a new **Application** from your GitHub repository:
   - **Base Directory:** `/web`
   - **Build Pack:** `Dockerfile`
   - **Port Exposes:** `8910`
   - **Healthcheck Path:** `/healthz`
3. Set Environment Variables in Coolify:
   - `WORKER_URL=http://<WORKER_SERVER_IP>:8900`
   - `STUDIO_USER=<YOUR_USERNAME>`
   - `STUDIO_PASS=<YOUR_STRONG_PASSWORD>`
4. Set your domain (e.g. `https://videos.example.com`) and deploy.

## Worker (`worker/`)

Run `worker/main.py` via `uvicorn` on port `8900` (see `worker/video-studio-worker.service` for an example systemd unit).
