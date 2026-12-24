import asyncio
import shutil
from pathlib import Path
from typing import List, Optional

import httpx
import redis
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import db, storage
from .agents.comfyui import comfyui_gpu_stats, comfyui_ping
from .agents.pipeline import retry_single_beat, run_job_pipeline
from .config import (
    DEFAULT_VOICE,
    JOBS_DIR,
    MUSIC_DIR,
    OLLAMA_URL,
    OUTPUTS_DIR,
    PRESETS,
    REDIS_URL,
    VOICES,
)

app = FastAPI(title="LocalAI Video Studio API", version="4.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

job_queue: asyncio.Queue = asyncio.Queue()
active_job_id: Optional[str] = None
redis_client = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None


class JobRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)
    preset: str = Field(default="comfyui-video")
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


def _redis_ping() -> bool:
    if not redis_client:
        return False
    try:
        return bool(redis_client.ping())
    except Exception:
        return False


async def worker_loop():
    global active_job_id
    while True:
        task = await job_queue.get()
        job_id = task["job_id"]
        active_job_id = job_id
        try:
            if task["type"] == "retry_beat":
                await retry_single_beat(job_id, task["beat_index"], task.get("image_prompt"), task.get("motion_prompt"))
            else:
                await run_job_pipeline(job_id)
        except Exception as exc:
            db.update_job(job_id, status="failed", error=str(exc))
            db.append_log(job_id, f"FAILED: {exc}")
        finally:
            active_job_id = None
            job_queue.task_done()


@app.on_event("startup")
async def on_startup():
    db.init_db()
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
                models = [m["name"] for m in r.json().get("models", []) if "embedding" not in m["name"]]
    except Exception:
        pass
    comfy_ok = await comfyui_ping()
    gpu = await comfyui_gpu_stats()
    disk = shutil.disk_usage(str(OUTPUTS_DIR))
    return {
        "status": "ok",
        "version": "4.0.0",
        "orchestrator": "google-adk",
        "ollama_ok": ollama_ok,
        "comfyui_ok": comfy_ok,
        "db_ok": db.db_ping(),
        "redis_ok": _redis_ping(),
        "s3_ok": storage.s3_ping(),
        "gpu": gpu,
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "models": models,
        "active_job_id": active_job_id,
        "queue_size": job_queue.qsize(),
    }


@app.get("/models")
async def list_models():
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(f"{OLLAMA_URL}/api/tags")
        r.raise_for_status()
        return {"models": [m["name"] for m in r.json().get("models", []) if "embedding" not in m["name"]]}


@app.get("/presets")
async def list_presets():
    return {"presets": PRESETS, "voices": VOICES}


@app.get("/jobs")
async def list_jobs():
    return {"jobs": db.list_jobs()}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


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
    job = db.create_job(
        {
            "prompt": req.prompt,
            "title": req.title,
            "character_id": req.character_id,
            "character": char_text,
            "preset": req.preset,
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
    await job_queue.put({"type": "job", "job_id": job["id"]})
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
    db.update_job(job_id, status="queued")
    db.append_log(job_id, f"Queued retry for beat {beat_index + 1}.")
    await job_queue.put(
        {
            "type": "retry_beat",
            "job_id": job_id,
            "beat_index": beat_index,
            "image_prompt": req.image_prompt,
            "motion_prompt": req.motion_prompt,
        }
    )
    return {"queued": True, "job_id": job_id, "beat_index": beat_index}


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
