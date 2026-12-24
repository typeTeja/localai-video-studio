import asyncio
import shutil
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import db, queue_manager, storage
from .agents.codegen import ollama_embed
from .agents.comfyui import comfyui_gpu_stats, comfyui_ping, wan22_available
from .agents.pipeline import retry_single_beat, run_job_pipeline
from .config import (
    DEFAULT_VIDEO_ENGINE,
    DEFAULT_VOICE,
    JOBS_DIR,
    MUSIC_DIR,
    OLLAMA_URL,
    OUTPUTS_DIR,
    PRESETS,
    VIDEO_ENGINES,
    VOICES,
)

app = FastAPI(title="LocalAI Video Studio API", version="5.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

active_job_id: Optional[str] = None


class JobRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=12000)
    preset: str = Field(default="comfyui-video")
    engine: Optional[str] = Field(default=None)
    model: Optional[str] = None
    title: Optional[str] = None
    duration: Optional[int] = Field(default=None, ge=3, le=60)
    width: Optional[int] = Field(default=None, ge=320, le=1920)
    height: Optional[int] = Field(default=None, ge=320, le=1920)
    fps: Optional[int] = Field(default=None, ge=12, le=30)
    voice: bool = Field(default=True)
    voice_name: Optional[str] = None
    captions: bool = Field(default=True)
    music: bool = Field(default=True)
    music_track: Optional[str] = None
    character_id: Optional[str] = None
    character: Optional[str] = Field(default=None, max_length=400)
    qa_check: bool = Field(default=True)


class CharacterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(..., min_length=5, max_length=500)
    style_hint: Optional[str] = Field(default=None, max_length=200)


class BeatRetryRequest(BaseModel):
    image_prompt: Optional[str] = None
    motion_prompt: Optional[str] = None


class SimilarRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=12000)


async def worker_loop():
    global active_job_id
    while True:
        task = await queue_manager.dequeue_task(timeout=3)
        if not task:
            await asyncio.sleep(0.2)
            continue
        job_id = task["job_id"]
        if not db.get_job(job_id):
            continue
        active_job_id = job_id
        try:
            if task.get("type") == "retry_beat":
                await retry_single_beat(job_id, task["beat_index"], task.get("image_prompt"), task.get("motion_prompt"))
            else:
                await run_job_pipeline(job_id)
        except Exception as exc:
            db.update_job(job_id, status="failed", stage="Failed", error=str(exc))
            db.append_log(job_id, f"FAILED: {exc}")
        finally:
            active_job_id = None


@app.on_event("startup")
async def on_startup():
    db.init_db()
    # Recover any jobs stuck in generating/rendering before a restart when queue is empty
    if queue_manager.queue_length() == 0:
        for row in db.list_stuck_jobs():
            db.append_log(row["id"], "[Recovery] Re-queued interrupted job on startup.")
            await queue_manager.enqueue_task({"type": "job", "job_id": row["id"]})
    asyncio.create_task(worker_loop())


@app.get("/health")
async def health():
    ollama_ok = False
    models: List[str] = []
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            if r.status_code == 200:
                ollama_ok = True
                models = [m["name"] for m in r.json().get("models", []) if "embed" not in m["name"]]
    except Exception:
        pass
    comfy_ok, gpu, wan_ok = await asyncio.gather(comfyui_ping(), comfyui_gpu_stats(), wan22_available())
    disk = shutil.disk_usage(str(OUTPUTS_DIR))
    ollama_host = urlparse(OLLAMA_URL).hostname or "localhost"
    return {
        "status": "ok",
        "version": "5.0.0",
        "orchestrator": "google-adk",
        "ollama_ok": ollama_ok,
        "ollama_host": ollama_host,
        "comfyui_ok": comfy_ok,
        "wan22_ok": wan_ok,
        "db_ok": db.db_ping(),
        "redis_ok": queue_manager.redis_ping(),
        "s3_ok": storage.s3_ping(),
        "gpu": gpu,
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "models": models,
        "active_job_id": active_job_id,
        "queue_size": queue_manager.queue_length(),
    }


@app.get("/models")
async def list_models():
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(f"{OLLAMA_URL}/api/tags")
        r.raise_for_status()
        return {"models": [m["name"] for m in r.json().get("models", []) if "embed" not in m["name"]]}


@app.get("/presets")
async def list_presets():
    wan_ok = await wan22_available()
    engines = [
        {**e, "ready": wan_ok if e["id"] == "wan22" else True}
        for e in VIDEO_ENGINES
    ]
    return {"presets": PRESETS, "voices": VOICES, "engines": engines}


@app.get("/jobs")
async def list_jobs():
    return {"jobs": db.list_jobs()}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/jobs/similar")
async def check_similar_jobs(req: SimilarRequest):
    vec = await ollama_embed(req.prompt)
    if not vec:
        return {"similar": []}
    return {"similar": db.find_similar_jobs(vec, limit=3)}


@app.post("/jobs")
async def create_job(req: JobRequest):
    if req.preset not in PRESETS:
        raise HTTPException(status_code=400, detail=f"Unknown preset '{req.preset}'")
    p = PRESETS[req.preset]
    char_text = req.character
    if req.character_id and not char_text:
        ch = db.get_character(req.character_id)
        if ch:
            char_text = ch["description"]
    eng = req.engine or p.get("default_engine") or DEFAULT_VIDEO_ENGINE
    if eng not in ("wan22", "ltx2b", "none"):
        eng = DEFAULT_VIDEO_ENGINE
    job = db.create_job(
        {
            "prompt": req.prompt,
            "title": req.title,
            "character_id": req.character_id,
            "character": char_text,
            "preset": req.preset,
            "engine": eng,
            "model": req.model or p["default_model"],
            "duration": req.duration or p["duration"],
            "width": req.width or p["width"],
            "height": req.height or p["height"],
            "fps": req.fps or p["fps"],
            "voice": req.voice,
            "voice_name": req.voice_name or DEFAULT_VOICE,
            "captions": req.captions,
            "music": req.music,
            "music_track": req.music_track,
            "qa_check": req.qa_check,
        }
    )
    await queue_manager.enqueue_task({"type": "job", "job_id": job["id"]})
    return job


@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    if active_job_id == job_id:
        raise HTTPException(status_code=409, detail="Cannot delete active job")
    job = db.delete_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    for p in OUTPUTS_DIR.glob(f"{job_id}*"):
        p.unlink(missing_ok=True)
    shutil.rmtree(JOBS_DIR / job_id, ignore_errors=True)
    storage.delete_prefix(f"jobs/{job_id}/")
    return {"deleted": job_id}


@app.post("/jobs/{job_id}/beats/{beat_index}/retry")
async def retry_beat(job_id: str, beat_index: int, req: BeatRetryRequest):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["preset"] != "comfyui-video":
        raise HTTPException(status_code=400, detail="Single-beat retry is only supported for comfyui-video jobs")
    queue_manager.set_progress(job_id, 5, f"Queued retry for beat {beat_index + 1}", status="queued")
    db.append_log(job_id, f"Queued retry for beat {beat_index + 1}.")
    await queue_manager.enqueue_task(
        {
            "type": "retry_beat",
            "job_id": job_id,
            "beat_index": beat_index,
            "image_prompt": req.image_prompt,
            "motion_prompt": req.motion_prompt,
        }
    )
    return {"queued": True, "job_id": job_id, "beat_index": beat_index}


@app.post("/backfill-s3")
async def backfill_s3():
    """Upload any existing local job MP4s/thumbnails/beats/music into SeaweedFS S3 so 245 can serve 100% directly from S3."""
    if not storage.s3_enabled():
        raise HTTPException(status_code=400, detail="S3 not enabled")
    uploaded = 0
    for job in db.list_jobs(limit=200):
        jid = job["id"]
        mp4 = OUTPUTS_DIR / f"{jid}.mp4"
        if mp4.exists():
            storage.upload_file(mp4, f"jobs/{jid}/final.mp4", "video/mp4")
            db.update_job(jid, s3_video_key=f"jobs/{jid}/final.mp4")
            uploaded += 1
        th = OUTPUTS_DIR / f"{jid}_thumb.png"
        if th.exists():
            storage.upload_file(th, f"jobs/{jid}/thumbnail.png", "image/png")
            db.update_job(jid, s3_thumb_key=f"jobs/{jid}/thumbnail.png")
            uploaded += 1
        for bp in OUTPUTS_DIR.glob(f"{jid}_beat_*.png"):
            idx_name = bp.name.split("_beat_", 1)[-1]
            storage.upload_file(bp, f"jobs/{jid}/beats/beat_{idx_name}", "image/png")
            uploaded += 1
    for mp in MUSIC_DIR.glob("*"):
        if mp.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"):
            storage.upload_file(mp, f"music/{mp.name}", "audio/mpeg")
            uploaded += 1
    return {"uploaded_objects": uploaded}


@app.get("/characters")
async def get_characters():
    return {"characters": db.list_characters()}


@app.post("/characters")
async def add_character(req: CharacterRequest):
    return db.create_character(req.name, req.description, req.style_hint)


@app.delete("/characters/{char_id}")
async def remove_character(char_id: str):
    if not db.delete_character(char_id):
        raise HTTPException(status_code=404, detail="Character not found")
    return {"deleted": char_id}


@app.get("/music")
async def list_music():
    files = []
    for p in sorted(MUSIC_DIR.glob("*")):
        if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"):
            files.append({"name": p.name, "size_bytes": p.stat().st_size, "url": f"/outputs/music/{p.name}"})
    return {"tracks": files}


@app.post("/music")
async def upload_music(file: UploadFile = File(...)):
    safe = Path(file.filename or "track.mp3").name
    if Path(safe).suffix.lower() not in (".mp3", ".wav", ".m4a", ".ogg"):
        raise HTTPException(status_code=400, detail="Only .mp3, .wav, .m4a, .ogg files allowed")
    dest = MUSIC_DIR / safe
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 25 MB)")
    dest.write_bytes(data)
    if storage.s3_enabled():
        try:
            storage.upload_file(dest, f"music/{safe}", "audio/mpeg")
        except Exception:
            pass
    return {"name": safe, "size_bytes": len(data)}


@app.delete("/music/{filename}")
async def delete_music(filename: str):
    safe = Path(filename).name
    p = MUSIC_DIR / safe
    if not p.exists():
        raise HTTPException(status_code=404, detail="Track not found")
    p.unlink()
    storage.delete_key(f"music/{safe}")
    return {"deleted": safe}


@app.get("/outputs/music/{filename}")
async def get_music_file(filename: str):
    safe = Path(filename).name
    p = MUSIC_DIR / safe
    if not p.exists():
        raise HTTPException(status_code=404, detail="Track not found")
    return FileResponse(p)


@app.get("/outputs/{filename}")
async def get_output(filename: str):
    safe = Path(filename).name
    p = OUTPUTS_DIR / safe
    if not p.exists():
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "image/png" if p.suffix.lower() == ".png" else "video/mp4"
    return FileResponse(p, media_type=media_type, filename=safe)
