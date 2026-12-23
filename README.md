# LocalAI Video Studio

Two-part local LLM video generation studio:

- **`web/`** — Lightweight FastAPI Web UI & reverse proxy (deploy in **Coolify** on `192.168.200.245`).
- **`worker/`** — Render Worker API (runs on `192.168.200.246:8900` with Ollama, Playwright, Three.js, and FFmpeg `h264_nvenc`).

## Deploy `web/` in Coolify (via GitHub)

1. Push this repo to GitHub.
2. In Coolify, create a new **Application** from your GitHub repository:
   - **Base Directory:** `/web`
   - **Build Pack:** `Dockerfile`
   - **Port Exposes:** `8910`
   - **Healthcheck Path:** `/healthz`
3. Set Environment Variables in Coolify:
   - `WORKER_URL=http://192.168.200.246:8900`
   - `STUDIO_USER=your_username`
   - `STUDIO_PASS=your_strong_password`
4. Set your domain (e.g. `https://videos.dotnetwork.in`) and deploy.

## Worker (`worker/` on `192.168.200.246`)

Already running as `video-studio-worker.service` on port `8900`.
