# LocalAI Video Studio — Full Upgrade Plan (v4.0)

## Goal Description

Upgrade `localai-video-studio` (currently **2,007 lines** across 8 files, with a monolithic 1,263-line [main.py](worker/main.py), `jobs_state.json`, and a single-file HTML frontend) into a clean, full-stack **Next.js + FastAPI** agentic kids YouTube Shorts studio optimized for your actual two-server hardware:

- **`<WEB_SERVER_IP>` (`agentos` — Next.js Frontend & Gateway):** Intel i7-8700, 7.6 GB RAM, no GPU, Coolify + Cloudflared (`https://videos.example.com/`). Uses Next.js `output: "standalone"` (~80–120 MB RAM) with Basic Auth/Middleware proxy to `246:8900`.
- **`<WORKER_SERVER_IP>` (`localai` — FastAPI + LangGraph + GPU Worker):** Intel i7-12700 (20 threads), 15 GB RAM, **RTX 3050 (8 GB VRAM)**, 355+ GB free disk, Ollama (`qwen2.5-coder:7b`, `qwen3:8b`, `gemma4:e4b`), ComfyUI (`Flux.2 Klein 4B` + `LTX-Video 2B v0.9.5` + optional `Wan 2.1 1.3B`), FFmpeg `h264_nvenc`, `edge-tts`.

### Current Baseline
| File | Lines | Current Role |
|---|---|---|
| [worker/main.py](worker/main.py) | 1,263 | Monolithic FastAPI server, Ollama client, ComfyUI client, HTML templates, TTS/ASS, FFmpeg muxer, queue |
| [worker/render.mjs](worker/render.mjs) | 141 | Local HTTP + Playwright + Chromium + `h264_nvenc` encoder |
| [web/app.py](web/app.py) | 105 | Basic Auth + reverse proxy to `246:8900` |
| [web/static/index.html](web/static/index.html) | 446 | Single-page UI (presets, size, voice, captions, music, Character Bible, Vision QA toggle) |

### Target Repo Layout
```text
localai-video-studio/
├── web/   # Next.js 16.5+ App Router (Coolify on 245, port 8910)
└── api/   # FastAPI + LangGraph + SQLite GPU Worker (246, port 8900)
```

### Target Architecture

```mermaid
flowchart LR
  U["Browser / Phone (HTTPS)"] --> CF["Cloudflare Tunnel"]
  CF --> NX["245: Next.js 16.5+ (web/, standalone)"]
  NX -->|"Route Handlers /api/* & /outputs/*"| API["246: FastAPI Backend (api/, :8900)"]
  API --> DB["SQLite (jobs, beats, characters)"]
  API --> Q["FIFO Job Queue (1 GPU job at a time)"]
  Q --> G["LangGraph Pipeline"]
  G --> D["1. Director Agent (qwen3:8b / qwen2.5-coder:7b)"]
  D --> P["2. Visual Prompt Agent (Character Bible Lock)"]
  P --> R["3. Render Agent (ComfyUI: Flux.2 -> Wan 2.1 / LTX-Video)"]
  R --> QA["4. Vision QA Critic (gemma4:e4b)"]
  QA -->|"FAIL (bad beat only)"| R
  QA -->|"PASS"| E["5. Editor Agent (edge-tts + ASS + Music + NVENC)"]
  E --> OUT["outputs/ MP4 + thumbnail.png + yt_meta.json"]
```

---

## User Review Required

> [!IMPORTANT]
> **VRAM & Runtime Budget (RTX 3050 · 8 GB):**
> Adding **Wan 2.1 (1.3B)** gives noticeably better motion and anatomy stability than LTX-Video 2B v0.9.5, while **LTX-Video 2B** remains the faster draft engine. Expect ~4–8 minutes for a 15s Wan 2.1 clip vs ~3–5 minutes for LTX-Video 2B. Both can coexist as selectable engines in the UI.

> [!WARNING]
> **GitHub Repository Visibility:**
> Commit `673ce47` in `<OWNER>/localai-video-studio` history still contains your old LAN IPs/username even though `main` was scrubbed. If you want full privacy, make the GitHub repo **Private** and re-link Coolify to `<GITHUB_APP_NAME>` or `<ALT_GITHUB_APP>`.

> [!NOTE]
> **No Hardware Upgrade Required:**
> Every component in this plan runs 100% locally on your existing `245` + `246` servers with zero paid APIs. `edge-tts` is the only lightweight internet call (and falls back gracefully to silent video if offline).

---

## Open Questions

> [!IMPORTANT]
> Please confirm these decisions before I execute the plan:
> 1. **Video engine choice:** Should I install **Wan 2.1 (1.3B)** alongside LTX-Video 2B (approx. ~3–6 GB disk) so you can compare both in the dropdown?
> 2. **Background music source:** Do you want me to bundle/generate **3 clean procedural kids tracks** (happy marimba/chime, lullaby, adventure) or will you upload your own royalty-free `.mp3` files through the new UI Music Manager?
> 3. **Coolify management of `246`:** Do you want `<WORKER_SERVER_IP>` left on `systemd` (simple, already working, direct GPU access) or migrated into Coolify as a second server?
> 4. **GitHub repo privacy:** Keep `localai-video-studio` public or switch it to Private?

---

## Proposed Changes

### Phase 1 — Modular FastAPI Backend & SQLite Persistence (`api/`)

Rename/migrate the 1,263-line [worker/main.py](worker/main.py) into a clean **`api/`** package and replace `jobs_state.json` with SQLite (`~/video-studio/studio.db`). (On `246`, update `video-studio-worker.service` `ExecStart` to `uvicorn api.main:app`.)

#### [NEW] `api/config.py`
Centralize env vars (`OLLAMA_URL`, `COMFYUI_URL`, `DEFAULT_MODEL`, `QA_MODEL`, `DEFAULT_VOICE`), directory paths, and preset definitions.

#### [NEW] `api/db.py`
SQLite schema via Python built-in `sqlite3` (zero new heavy deps):
- `jobs`: `id`, `prompt`, `title`, `character_id`, `character_text`, `preset`, `engine`, `model`, `duration`, `width`, `height`, `fps`, `voice`, `voice_name`, `captions`, `music`, `music_track`, `qa_check`, `status`, `output_file`, `thumbnail_file`, `size_bytes`, `storyboard_json`, `youtube_json`, `logs_json`, `error`, `created_at`, `updated_at`.
- `beats`: `id`, `job_id`, `beat_index`, `heading`, `caption`, `image_prompt`, `motion_prompt`, `image_path`, `clip_path`, `qa_pass`, `qa_reason`, `attempts`.
- `characters`: `id`, `name`, `description`, `style_hint`, `sample_thumb`, `created_at` (reusable Character Library!).
- Automatic one-time migration from existing `jobs_state.json`.

#### [NEW] `api/agents/`
- `director.py` — Ollama storyboard + YouTube title/description/tags generation.
- `comfyui.py` — Flux.2 Klein 4B keyframe generator, LTX-Video 2B I2V runner, and (Phase 2) **Wan 2.1 1.3B** I2V runner + VRAM `/free` helper.
- `qa_critic.py` — `gemma4:e4b` vision frame critic (extracts mid + end frames, scores anatomy/presence/blur, returns `{pass, score, reason}`).
- `media.py` — `edge-tts` WordBoundary synthesis, ASS word-synced caption builder, clip concat, music mixing, NVENC encoding.
- `codegen.py` — custom Three.js (`zach-d-films`) and HTML/SVG (`hyperframes`) generators with 3-try auto-fix loop.
- `graph.py` — **LangGraph** state graph orchestrating all stages + per-beat retry edges.

#### [NEW] `api/main.py` & `api/render.mjs`
Shrink FastAPI entry point to ~180 lines of clean routes (moving `worker/render.mjs` → `api/render.mjs` and retiring `worker/`):
- Existing endpoints preserved (`/health`, `/models`, `/presets`, `/jobs`, `/jobs/{id}`, `DELETE /jobs/{id}`, `/outputs/{filename}`)
- New endpoints:
  - `GET/POST/DELETE /characters` — reusable mascot/character bible CRUD
  - `POST /jobs/{id}/beats/{idx}/retry` — **regenerate a single bad beat** (optionally editing its `image_prompt` or `motion_prompt`) and re-stitch the final MP4 in ~5s without re-rendering the whole video!
  - `GET/POST/DELETE /music` — list/upload/remove custom `.mp3`/`.wav`/`.m4a` tracks in `~/video-studio/music/`
  - `POST /cleanup` — purge temporary `frames_*` / old job artifacts older than N days

#### [DELETE] `worker/` (moved into `api/`)

---

### Phase 2 — Video Model Quality Upgrade (ComfyUI on `246`)

#### Download & Wire **Wan 2.1 (1.3B)** I2V (alongside LTX-Video 2B)
- Add `wan2.1` quantized model file(s) to `~/ComfyUI/models/` using existing ComfyUI native `Wan` nodes (CPU offloading enabled automatically for 8 GB VRAM).
- Expose `engine: "wan21" | "ltx2b"` on the `comfyui-video` preset so you can choose:
  - **LTX-Video 2B** — fast draft (~30s/clip, `strength=0.72`)
  - **Wan 2.1 (1.3B)** — higher motion/anatomy fidelity (slower, best for final YouTube uploads)
- Add optional **keyframe-anchored crossfade** between beats (`0.25s` FFmpeg `xfade`) so scene cuts feel smooth and Pixar-like instead of hard jumps.

---

### Phase 3 — LangGraph Multi-Agent Orchestration

Install `langgraph` in `~/video-studio/.venv` (pure Python, tiny footprint, 0 MB VRAM).

```python
# Conceptual node flow in worker/agents/graph.py
graph.add_node("director", director_node)
graph.add_node("keyframes", flux_keyframes_node)
graph.add_node("animate", i2v_animate_node)
graph.add_node("qa_critic", vision_qa_node)
graph.add_node("editor", tts_captions_music_mux_node)

graph.set_entry_point("director")
graph.add_edge("director", "keyframes")
graph.add_edge("keyframes", "animate")
graph.add_edge("animate", "qa_critic")
graph.add_conditional_edges(
    "qa_critic",
    route_after_qa,  # retry ONLY failed beats (max 2 retries) -> else "editor"
    {"retry_beats": "animate", "proceed": "editor"},
)
graph.add_edge("editor", END)
```

---

### Phase 4 — Next.js 16.5+ Frontend (`web/` on `245` Coolify)

Replace the single-file FastAPI HTML proxy with a clean **Next.js `16.5.1+` App Router + TypeScript + Tailwind CSS** app (`output: "standalone"` for low RAM usage on `245`), using Next.js 16's **`src/proxy.ts`** instead of legacy `middleware.ts`.

#### [NEW] `web/` Next.js 16.5+ App Structure
```text
web/
├── Dockerfile                 # Multi-stage node:22-alpine standalone build
├── next.config.ts             # output: "standalone"
├── package.json               # next (^16.5.1), react, tailwindcss, lucide-react
├── src/
│   ├── proxy.ts               # HTTP Basic Auth using STUDIO_USER / STUDIO_PASS (Next.js 16)
│   ├── lib/
│   │   ├── api.ts             # Typed API client & types (Job, Beat, Character, Health)
│   │   └── utils.ts
│   ├── app/
│   │   ├── layout.tsx         # App shell, dark theme, nav bar
│   │   ├── globals.css        # Tailwind CSS theme tokens
│   │   ├── page.tsx           # Studio: Create Video form + live job feed
│   │   ├── jobs/[id]/page.tsx # Job detail: Beat grid, QA badges, Edit & Retry single beat, YouTube meta copy
│   │   ├── characters/page.tsx# Character Library CRUD (save reusable mascots)
│   │   ├── music/page.tsx     # Music Manager (upload/preview/delete .mp3/.wav tracks)
│   │   ├── api/[...path]/route.ts  # Reverse proxy to WORKER_URL (supports JSON + multipart uploads)
│   │   └── outputs/[...file]/route.ts # Streaming MP4/PNG proxy with Accept-Ranges for mobile scrubbing
│   └── components/
│       ├── CreateJobForm.tsx  # Preset, Engine (LTX/Wan), Size, Duration, Voice, Character picker, toggles
│       ├── JobCard.tsx        # Status pill, inline video player, thumbnail download, delete
│       ├── BeatGrid.tsx       # Beat keyframe preview, QA PASS/FAIL badge, Edit & Retry modal
│       ├── StatusPill.tsx     # Live 246 GPU VRAM, disk, Ollama & ComfyUI health
│       └── CopyButton.tsx     # One-click copy for YouTube Title / Description / Tags
```

#### [DELETE] `web/app.py`, `web/requirements.txt`, `web/static/index.html`
Replaced by Next.js App Router (`web/Dockerfile` exposes port **`8910`** so existing Coolify + Cloudflare routing for `https://videos.example.com/` keeps working with zero downtime/config changes!).

---

### Phase 5 — Production Hardening

- **Disk retention:** auto-delete intermediate `frames_*` folders and prune jobs older than configurable `RETENTION_DAYS` (default 30 days) on `246`.
- **Health dashboard:** show live GPU VRAM free/total, disk free, ComfyUI status, Ollama status, and active LangGraph node in `/health`.
- **Security:** ensure no secrets/IPs ever enter git; update `README.md` with the new modular layout and setup script.

---

## Verification Plan

### Automated Tests
1. Unit/syntax check on all new worker modules on `246`:
   ```bash
   ~/video-studio/.venv/bin/python -m py_compile worker/*.py worker/agents/*.py
   ```
2. API smoke test against `http://<WORKER_SERVER_IP>:8900`:
   - `GET /health` → `ollama_ok: true`, `comfyui_ok: true`, `db_ok: true`
   - `POST /characters` → `GET /characters` → `DELETE /characters/{id}`
   - `POST /jobs` (15s `comfyui-video` with Character Bible + `qa_check: true`) → poll until `done` → verify `output_url`, `thumbnail_url`, `beats[]` QA verdicts, and `ffprobe` duration ≈ `15s`
   - `POST /jobs/{id}/beats/0/retry` → verify only beat 0 re-renders and final MP4 updates cleanly
3. Web proxy check via Coolify URL (`https://videos.example.com/`):
   - Unauthenticated `/` → `401`
   - Authenticated `/api/health`, `/api/characters`, `/outputs/{id}.mp4` → `200`

### Manual Verification
1. Open `https://videos.example.com/` on desktop & phone.
2. Save a mascot in **Character Library**, upload a kids `.mp3` track in **Music Manager**, and generate a 15s **Wan 2.1** vs **LTX-Video 2B** test video.
3. Confirm:
   - Character looks consistent across beats.
   - Vision QA catches and retries any bad clip automatically (visible in beat badges & Logs).
   - **Retry This Beat** fixes a single shot without regenerating the rest of the video.
   - Copy **YouTube Title/Description/Tags** + download **Thumbnail PNG** and **MP4**.
