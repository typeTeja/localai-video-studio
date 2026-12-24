# 3-Server Production Video Studio Plan (v5.0)

## Goal Description

Design and deploy a **zero-bottleneck, 3-server distributed agentic video production pipeline** for your Kids YouTube Shorts studio — assigning each physical/virtual machine a **single dedicated workload** so GPUs never fight for VRAM, video playback never depends on the render worker, and jobs run in parallel stages.

### Verified Live Hardware & Discovery Across Your 3 Servers

| Server | Hardware | Current Live Software | New v5.0 Dedicated Role |
|---|---|---|---|
| **Server 1: `<CONTROL_SERVER_IP>`** (`agentos`) | i7-8700 (12t) · 7.6 GB RAM · **173 GB free SSD** · No GPU | Coolify, Cloudflared, **Next.js 16.5.3** (`videos.dotnetwork.in`), **PostgreSQL 18 (`pgvector`)**, **Redis 7.2**, **SeaweedFS S3** (`video-studio` bucket) | **Control, Queue & Media Origin Plane:** Web UI, Auth, Durable Redis Queue + live progress, Postgres/pgvector DB, and direct S3 video/thumbnail streaming |
| **Server 2: `<BRAIN_SERVER_IP>`** (`ai-server` VM on Proxmox 9.3 `247`) | **i7-13700 (16 cores)** · 11.2 GB RAM · **47 GB free** (+248 GB expandable) · **GTX 1660 SUPER (6 GB, driver `595.112.07`)** | **Ollama already running on `:11434`!** (`qwen2.5:7b`, `gemma4:e2b`, `gemma4:latest`, `nomic-embed-text`, `llama3.2`) + Open WebUI | **Dedicated AI Brain & QA Node:** All LLM storyboards, codegen, `gemma4:e2b` Vision QA Critic (runs **in parallel** while `246` animates!), and `pgvector` story embeddings |
| **Server 3: `<RENDER_SERVER_IP>`** (`localai`) | i7-12700 (20t) · 15 GB RAM · **354.7 GB free NVMe** · **RTX 3050 (8 GB)** | FastAPI + **Google ADK 2.17**, ComfyUI (`Flux.2 Klein 4B`, `LTX-Video 2B`), Playwright, `edge-tts`, FFmpeg `h264_nvenc` | **Dedicated Video Diffusion & Render Node:** 100% of 8 GB VRAM reserved for ComfyUI (**`Wan 2.2 TI2V-5B` FP8** + `LTX-Video 2B` + `Flux.2`) + `1080×1920` NVENC mastering |

---

## Architecture & Parallel Execution Flow

```mermaid
flowchart TB
  subgraph U["Creator (Anywhere)"]
    B["Browser / Phone (https://videos.example.com)"]
  end

  subgraph S1["Server 1: <CONTROL_SERVER_IP> (Control & Storage Plane)"]
    NX["Next.js 16.5.3 + Base UI (Coolify :8910)"]
    PG[("PostgreSQL 18 + pgvector (:5432)")]
    RD[("Redis 7.2 Queue + Live Progress (:6379)")]
    S3[("SeaweedFS S3 Bucket: video-studio")]
  end

  subgraph S2["Server 2: <BRAIN_SERVER_IP> on Proxmox 247 (GTX 1660 SUPER 6GB — AI Brain)"]
    OL["Ollama (:11434)\nqwen2.5-coder:7b · qwen3:8b\ngemma4:e2b (Vision QA)\nnomic-embed-text (768d)"]
  end

  subgraph S3N["Server 3: <RENDER_SERVER_IP> (RTX 3050 8GB — Dedicated Video GPU + ADK Coordinator)"]
    API["FastAPI + Google ADK 2.17 (:8900)"]
    CF["ComfyUI (:8188)\nFlux.2 Klein 4B\nWan 2.2 TI2V-5B (Quality)\nLTX-Video 2B (Fast Draft)"]
    FF["edge-tts + ASS Captions + FFmpeg h264_nvenc"]
  end

  B --> NX
  NX -->|"Stream MP4 / PNG directly (<1ms)"| S3
  NX -->|"/api/* control calls"| API
  API <-->|"Jobs, Beats, Characters, Vectors"| PG
  API <-->|"Durable Queue & % Progress"| RD
  API <-->|"LAN HTTP: Storyboard, Codegen, Parallel Vision QA"| OL
  API <-->|"Localhost: 100% Dedicated 8GB VRAM"| CF
  CF --> FF
  FF -->|"Upload jobs/<id>/final.mp4, thumbnail.png, beats/*"| S3
```

### Why Splitting `244` (Brain) and `246` (Video GPU) Changes Everything

Previously on `246` alone, every single job had to:
`Load Qwen into VRAM → Unload Qwen → Load Flux.2 → Unload Flux.2 → Load LTX-Video → Unload LTX-Video → Load Gemma Vision QA → Unload Gemma → Reload LTX-Video for retry`.

With the **3-server pipeline**, `244` and `246` run **simultaneously**:

```mermaid
sequenceDiagram
  participant S1 as 245 (Next.js + Redis + S3)
  participant ADK as 246 (Google ADK Coordinator)
  participant S2 as 244 (GTX 1660S: Ollama Brain + QA)
  participant GPU as 246 (RTX 3050: ComfyUI + NVENC)

  S1->>ADK: Enqueue Job (Redis LPUSH)
  ADK->>S2: 1. DirectorAgent (Storyboard + YouTube Meta + 768d Embedding)
  par Parallel Audio & Keyframes
    ADK->>ADK: 2a. edge-tts Voiceover + Exact Beat/Word Durations
  and
    ADK->>GPU: 2b. Flux.2 Klein 4B Keyframes (Beat 1..N)
  end
  loop Pipelined Animation + Vision QA
    ADK->>GPU: 3a. Animate Clip i (Wan 2.2 TI2V-5B or LTX-Video 2B)
    ADK->>S2: 3b. Vision QA Clip i-1 on 244 (while 246 animates Clip i!)
  end
  opt Any Clip Failed QA
    ADK->>GPU: 3c. Re-animate ONLY failed clip(s) (tighter motion / new seed)
  end
  ADK->>GPU: 4. EditorAgent (0.25s xfade + 1080x1920 upscale + ASS captions + Music + NVENC)
  ADK->>S1: 5. Upload to SeaweedFS S3 (jobs/<id>/*) + Delete temp files on 246
```

---

## Key Quality & Architecture Upgrades

### 1. Audio-Driven Timing (Fixes Voice/Video Mismatch!)
Right now, video duration is fixed first (e.g. `15s`) and voiceover is generated last — so speech can finish at `10s` (leaving 5s of silence) or get cut off at `15s`.
- **v5.0 Fix:** Run **`edge-tts` per beat immediately after `DirectorAgent`** (takes ~2s, 0 VRAM). Measure each beat's exact spoken duration $d_i$, then request the exact matching frame count ($\text{frames}_i = \text{snap}(d_i \times 24)$) from ComfyUI! Every scene cut lands right on the spoken sentence boundary.

### 2. Dual Video Engines from [tools.md](tools.md) (`Wan 2.2 TI2V-5B` + `LTX-Video 2B`)
ComfyUI on `246` already has the native **`Wan22ImageToVideoLatent`** node built in!
- **`wan22` (Production Quality — Default for Final Uploads):** Download quantized **Wan 2.2 `TI2V-5B` FP8** + `Wan2.2_VAE` + `umt5_xxl_fp8` onto `246` (`354 GB` free). Uses ComfyUI automatic CPU/RAM block offloading to fit 8 GB VRAM while delivering dramatically better character anatomy and motion stability than LTX-Video 0.9.5.
- **`ltx2b` (Fast Draft):** Existing `ltx-video-2b-v0.9.5` (~25–30s/clip) for rapid prompt/story testing.
- **1080×1920 Mastering:** Generate I2V at safe 8 GB VRAM resolution (`512×768` or `480×832`), stitch with smooth `0.25s` FFmpeg `xfade` transitions, sharpen/upscale to crisp **`1080×1920`** (`flags=lanczos+unsharp`), and burn ASS captions at full 1080p clarity.

### 3. Direct S3 Streaming on `245` (Zero Worker Dependency for Playback)
- Update Next.js `web/src/app/outputs/[...file]/route.ts` on `245` to stream MP4s, thumbnails, beat images, and music **directly from SeaweedFS S3 (`http://s3.example.com` / local internal container)** with HTTP `Range` (`206 Partial Content`) support, falling back to `246:8900` only if an old pre-S3 file isn't in S3 yet.
- Backfill your existing 8 videos into SeaweedFS `video-studio` so 100% of your library lives in S3.

### 4. Durable Redis Queue + Real-Time Step Progress %
- Use your Coolify **Redis (`245:6379`)** for:
  - `vs:queue` (durable FIFO job list — survives `246` restarts; crashed `rendering` jobs auto-recover on boot).
  - `vs:progress:<job_id>` (live JSON: `stage`, `percent: 0..100`, `current_beat`, `eta_sec`) so the **Right Rail Render Queue** in your Lumora dashboard shows real **0% → 100%** progress instead of a static pulsing bar!

### 5. `pgvector` Story Memory & Duplicate Guard
- Use `nomic-embed-text` (already on `244`!) + `pgvector` (`245:5432`) to store a `vector(768)` embedding on `jobs` and `characters`.
- Enables **"Similar Past Episodes"** warning in the UI (so your YouTube channel never accidentally repeats the same kids story) and semantic search across your library.

---

## Proposed File Changes

### Phase 1 — Offload AI Brain to `<BRAIN_SERVER_IP>`
- Pull `qwen2.5-coder:7b` (and optional `qwen3:8b`) onto `<BRAIN_SERVER_IP>:11434`; verify `gemma4:e2b` vision QA and `nomic-embed-text` embeddings over LAN from `246`.
- Update `api/config.py` & `/etc/systemd/system/video-studio-worker.service` on `246`:
  - `OLLAMA_URL=http://<BRAIN_SERVER_IP>:11434` (with automatic fallback to `http://127.0.0.1:11434` on `246` if `244` is ever down!).
  - `QA_MODEL=gemma4:e2b` (fast 6 GB VRAM fit on GTX 1660 SUPER).
  - `EMBED_MODEL=nomic-embed-text:latest`.
- Remove unnecessary Ollama VRAM unload pauses between ComfyUI steps when `OLLAMA_URL` points to `244`.

---

### Phase 2 — Durable Redis Queue, Live `%` Progress & `pgvector` Memory (`api/`)

#### [MODIFY] [config.py](api/config.py)
Add `OLLAMA_FALLBACK_URL`, `EMBED_MODEL`, `DEFAULT_VIDEO_ENGINE` (`"wan22"` or `"ltx2b"`), and `RETENTION_HOURS`.

#### [MODIFY] [db.py](api/db.py)
- Add `engine TEXT DEFAULT 'ltx2b'`, `progress INTEGER DEFAULT 0`, `stage TEXT`, `s3_video_key TEXT`, `s3_thumb_key TEXT`, and `embedding vector(768)` columns (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`).
- Add `find_similar_jobs(embedding, limit=3)` using pgvector cosine distance (`<=>`).

#### [NEW] `api/queue_manager.py`
- Durable Redis queue (`LPUSH` / `BRPOP` via `redis.asyncio`) + live progress hash writer (`set_progress(job_id, percent, stage)`) with automatic in-memory fallback if Redis is temporarily unreachable.

---

### Phase 3 — Audio-First Pipeline, Parallel QA & Wan 2.2 Engine (`api/agents/`)

#### [MODIFY] [comfyui.py](api/agents/comfyui.py)
- Download quantized **Wan 2.2 `TI2V-5B` FP8** + `Wan2.2_VAE.safetensors` onto `246` (`~/ComfyUI/models/`).
- Add `animate_image_wan22(...)` using native `Wan22ImageToVideoLatent` (`start_image` = Flux.2 keyframe).
- Route `animate_clip(engine="wan22" | "ltx2b", ...)`.

#### [MODIFY] [media.py](api/agents/media.py)
- Add `synthesize_beats_audio(beats, voice_name)` **before** video rendering so each beat gets an exact target duration & word timestamps.
- Upgrade `concat_clips_sync` to support smooth `0.25s` `xfade` transitions and crisp **`1080×1920`** (or `1920×1080`) Lanczos + mild unsharp mastering before burning 1080p ASS captions.

#### [MODIFY] [pipeline.py](api/agents/pipeline.py)
- Reorder Google ADK `SequentialAgent`:
  1. `DirectorAgent` (on `244` Ollama + `pgvector` embedding) — `10%`
  2. `VoiceAndTimingAgent` (per-beat `edge-tts` + exact beat frame budgets) — `20%`
  3. `KeyframeAgent` (`246` Flux.2 Klein 4B) — `40%`
  4. `PipelinedAnimateQAAgent` (`246` animates Clip $i$ while `244` runs `gemma4:e2b` Vision QA on Clip $i-1$, then retries failed clips) — `85%`
  5. `EditorAndArchiveAgent` (`xfade` + 1080p upscale + ASS captions + Music + SeaweedFS S3 upload + temp cleanup) — `100%`

---

### Phase 4 — Direct S3 Media Origin & Studio UI Polish (`web/`)

#### [MODIFY] [route.ts](web/src/app/outputs/%5B...file%5D/route.ts)
- Fetch media directly from SeaweedFS S3 (`S3_INTERNAL_URL` on `245`) with `Range` pass-through (`206 Partial Content`), falling back to `WORKER_URL/outputs/...` for legacy files.
- Run a one-time backfill script to upload existing 8 MP4s/thumbnails on `246` into `s3://video-studio/jobs/<id>/`.

#### [MODIFY] [page.tsx](web/src/app/page.tsx) & [RightRail.tsx](web/src/components/RightRail.tsx) & [StudioShell.tsx](web/src/components/StudioShell.tsx)
- Add **Video Engine selector pill** in the hero composer: **`Wan 2.2 (5B Quality)`** vs **`LTX-Video (2B Fast)`**.
- Bind the Right Rail **Render queue** progress bar & percentage (`0%–100%` + live stage label) to `job.progress` and `job.stage`.
- Show **3-Server Cluster Health** indicator in sidebar/header (`245 S3/DB` · `244 Brain GPU` · `246 Render GPU`).

---

## User Review Required

> [!IMPORTANT]
> **Confirm 2 Quick Choices Before Execution:**
> 1. **Wan 2.2 `TI2V-5B` Download (~6–8 GB on `246`):** Approve downloading quantized `Wan 2.2 TI2V-5B` + `Wan2.2_VAE` onto `246` (`354.7 GB` free) so both **Wan 2.2 (Quality)** and **LTX-Video 2B (Fast)** are selectable in the UI?
> 2. **Open WebUI on `244` (`:3000`):** Leave `open-webui` running on `<BRAIN_SERVER_IP>:3000` (it uses almost zero VRAM when idle) or stop it so 100% of `244` is dedicated to Video Studio?

---

## Verification Plan

### Automated End-to-End Verification
1. **3-Server Health Check (`GET /api/health`):**
   - Confirm `ollama_node: "<BRAIN_SERVER_IP>"`, `ollama_ok: true`, `comfyui_ok: true`, `db_ok: true`, `redis_ok: true`, `s3_ok: true`, and both GPUs (`GTX 1660 SUPER` + `RTX 3050`) reporting free VRAM.
2. **S3 Backfill & Direct Origin Check:**
   - Backfill existing jobs to SeaweedFS S3; verify `https://videos.example.com/outputs/<id>.mp4` returns `206 Partial Content` directly from S3.
3. **Full Distributed Render Test:**
   - Submit a 15-second Kids Story job using **Character Bible + Voiceover (`Ava`) + Captions + Music**:
     - Verify `244` runs Storyboard + `gemma4:e2b` Vision QA (`nvidia-smi` active on `244`) while `246` runs Flux.2 + Wan 2.2 / LTX-Video (`nvidia-smi` active on `246`, zero Ollama VRAM loaded on `246`).
     - Verify audio-driven duration matches narration cleanly with zero cut-off sentences, `1080×1920` output resolution, and automatic archival under `s3://video-studio/jobs/<id>/`.

### Manual Verification
- Log into `https://videos.example.com/`, pick a **Starter Template**, toggle between **LTX-Video (Fast)** and **Wan 2.2 (Quality)**, watch live `0% → 100%` stage progress in the Right Rail, and play/download the finished `1080×1920` Short + Thumbnail PNG.
