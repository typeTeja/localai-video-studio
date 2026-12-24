# EmberFrame — AI Video Studio

Self-hosted AI video studio for Shorts and explainers. Describe a video; a local GPU cluster writes the script, draws and animates scenes, adds neural voice, word-synced captions and music, and delivers an MP4.

## Components

- **`web/`** — Next.js 16 + React 19 + Tailwind CSS 4 + Base UI dashboard. Deployed from Dockerfile in Coolify. Proxies `/api/*` to the coordinator and streams media from S3.
- **`api/`** — FastAPI coordinator using Google ADK. Runs on the video GPU server. Talks to Ollama (script and Vision QA), ComfyUI (Flux.2, Wan 2.2, LTX-Video), PostgreSQL (with pgvector), Redis and S3.

## Documentation

- [User guide](docs/USER_GUIDE.md): pages, which video type and model to use, settings, tips, troubleshooting. Also available in the app under **Help**.
- [Roadmap](PLAN.md)

## Configuration

Everything secret is an environment variable. Nothing is committed to git.

Web (Coolify): `WORKER_URL`, `STUDIO_USER`, `STUDIO_PASS`, `S3_INTERNAL_URL`, `S3_BUCKET`.

API (systemd on the GPU server): `OLLAMA_URL`, `COMFYUI_URL`, `DATABASE_URL`, `REDIS_URL`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `DEFAULT_OLLAMA_MODEL`, `QA_MODEL`, `EMBED_MODEL`, `DEFAULT_TTS_VOICE`, `DEFAULT_VIDEO_ENGINE`.

## Deploy the web app in Coolify

1. Create an Application from this GitHub repository.
2. Base directory `/web`, build pack `Dockerfile`.
3. Set the web environment variables above and your domain.
4. Deploy.
