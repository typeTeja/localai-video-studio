import asyncio
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path.home() / "video-studio"
JOBS_DIR = BASE_DIR / "jobs"
OUTPUTS_DIR = BASE_DIR / "outputs"
WORKER_DIR = BASE_DIR / "worker"
SHARED_DIR = BASE_DIR / "shared"
STATE_FILE = BASE_DIR / "jobs_state.json"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("DEFAULT_OLLAMA_MODEL", "qwen2.5-coder:7b")

for d in (JOBS_DIR, OUTPUTS_DIR, WORKER_DIR):
    d.mkdir(parents=True, exist_ok=True)

PRESETS: Dict[str, dict] = {
    "zach-d-films": {
        "name": "Zack D. Films 3D Explainer",
        "description": "9:16 3D cartoon 'what if' short with studio sky, procedural 3D objects, camera motion, and bold lower-third captions.",
        "width": 720,
        "height": 1280,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
    "hyperframes": {
        "name": "HyperFrames Motion Graphics",
        "description": "16:9 crisp HTML/CSS timeline explainer with animated title card, kinetic beats, and clean typography.",
        "width": 1280,
        "height": 720,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
    "remotion": {
        "name": "Remotion Storyboard Video",
        "description": "16:9 modern card-based storyboard video with spring-like motion, highlights, and beat transitions.",
        "width": 1280,
        "height": 720,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
}

app = FastAPI(title="LocalAI Video Studio Worker", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JobRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)
    preset: str = Field(default="hyperframes")
    model: Optional[str] = None
    title: Optional[str] = None
    duration: Optional[int] = Field(default=None, ge=3, le=60)
    width: Optional[int] = Field(default=None, ge=320, le=1920)
    height: Optional[int] = Field(default=None, ge=320, le=1920)
    fps: Optional[int] = Field(default=None, ge=12, le=30)


jobs: Dict[str, dict] = {}
job_queue: asyncio.Queue = asyncio.Queue()
active_job_id: Optional[str] = None


def load_state():
    global jobs
    if STATE_FILE.exists():
        try:
            jobs = json.loads(STATE_FILE.read_text())
        except Exception:
            jobs = {}


def save_state():
    try:
        STATE_FILE.write_text(json.dumps(jobs, indent=2))
    except Exception:
        pass


def append_log(job_id: str, message: str):
    if job_id in jobs:
        ts = time.strftime("%H:%M:%S")
        jobs[job_id]["logs"].append(f"[{ts}] {message}")
        jobs[job_id]["updated_at"] = time.time()
        save_state()


def extract_json(text: str) -> Optional[dict]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.S)
        if brace:
            text = brace.group(0)
    try:
        return json.loads(text)
    except Exception:
        return None


async def generate_storyboard(prompt: str, preset: str, model: str, duration: int, title_hint: Optional[str]) -> dict:
    system_msg = (
        "You are a video scriptwriter and motion-design director. "
        "Return ONLY valid JSON with no extra text. Schema:\n"
        "{\n"
        '  "title": "Short punchy title (max 6 words)",\n'
        '  "accent": "#38bdf8",\n'
        '  "bg": "#0f172a",\n'
        '  "beats": [\n'
        '    {"heading": "2-4 words", "caption": "Short punchy line (max 10 words)", "color": "#38bdf8"}\n'
        "  ]\n"
        "}\n"
        f"Create exactly 4 beats for a {duration}-second {preset} video. "
        "Use the format: Hook -> Misconception/Context -> Twist/Mechanism -> Payoff."
    )
    user_msg = f"Topic: {prompt}"
    if title_hint:
        user_msg += f"\nPreferred title: {title_hint}"

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.6},
            },
        )
        resp.raise_for_status()
        content = resp.json().get("message", {}).get("content", "")
        data = extract_json(content) or {}

    if not data.get("beats") or not isinstance(data["beats"], list):
        data = {
            "title": title_hint or prompt[:40],
            "accent": "#38bdf8",
            "bg": "#0f172a",
            "beats": [
                {"heading": "The Question", "caption": prompt[:60], "color": "#38bdf8"},
                {"heading": "What Most Think", "caption": "It looks simple on the surface.", "color": "#a78bfa"},
                {"heading": "The Twist", "caption": "Physics and timing change everything.", "color": "#f97316"},
                {"heading": "The Takeaway", "caption": "Now you see how it really works.", "color": "#22c55e"},
            ],
        }
    return data


async def unload_ollama(model: str):
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{OLLAMA_URL}/api/generate",
                json={"model": model, "prompt": "", "keep_alive": 0},
            )
    except Exception:
        pass


def build_html(preset: str, storyboard: dict, width: int, height: int, duration: int) -> str:
    safe_data = json.dumps(storyboard)
    three_path = str(SHARED_DIR / "node_modules" / "three" / "build" / "three.min.js")

    if preset == "zach-d-films":
        return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  html, body {{ margin: 0; padding: 0; overflow: hidden; background: #64b5f6; width: {width}px; height: {height}px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  canvas {{ display: block; }}
  #hud {{ position: fixed; inset: 0; pointer-events: none; display: flex; flex-direction: column; justify-content: space-between; align-items: center; padding: 72px 48px 130px; box-sizing: border-box; }}
  #badge {{ background: rgba(15, 23, 42, 0.72); color: #fff; font-weight: 800; font-size: 28px; letter-spacing: 0.06em; padding: 12px 26px; border-radius: 999px; text-transform: uppercase; }}
  #caption {{ color: #fff; font-weight: 900; font-size: 56px; text-align: center; line-height: 1.1; text-shadow: 0 6px 24px rgba(0,0,0,0.45), 0 2px 0 rgba(0,0,0,0.65); max-width: 92%; }}
</style>
</head>
<body>
<div id="hud">
  <div id="badge"></div>
  <div id="caption"></div>
</div>
<script type="module">
  import * as THREE from '/three/three.module.js';
  const DATA = {safe_data};
  const DURATION = {duration};
  const W = {width}, H = {height};
  const beats = DATA.beats || [];
  const renderer = new THREE.WebGLRenderer({{ antialias: true, preserveDrawingBuffer: true }});
  renderer.setSize(W, H);
  document.body.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#5da9f6');
  const camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 100);

  const ambient = new THREE.AmbientLight(0xffffff, 0.75);
  scene.add(ambient);
  const sun = new THREE.DirectionalLight(0xffffff, 1.1);
  sun.position.set(6, 10, 8);
  scene.add(sun);

  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(14, 48),
    new THREE.MeshStandardMaterial({{ color: '#dbeafe', roughness: 0.9 }})
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -1.5;
  scene.add(floor);

  const mainObj = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.CylinderGeometry(0.9, 1.1, 2.2, 24),
    new THREE.MeshStandardMaterial({{ color: DATA.accent || '#f97316', metalness: 0.35, roughness: 0.35 }})
  );
  const head = new THREE.Mesh(
    new THREE.SphereGeometry(0.75, 24, 24),
    new THREE.MeshStandardMaterial({{ color: '#fde68a', roughness: 0.5 }})
  );
  head.position.y = 1.8;
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(1.7, 0.08, 12, 48),
    new THREE.MeshStandardMaterial({{ color: '#ef4444', emissive: '#dc2626', emissiveIntensity: 0.5 }})
  );
  ring.rotation.x = Math.PI / 2;
  ring.position.y = 0.2;
  mainObj.add(body, head, ring);
  scene.add(mainObj);

  const badgeEl = document.getElementById('badge');
  const captionEl = document.getElementById('caption');

  window.renderAt = function(t) {{
    const p = Math.min(1, Math.max(0, t / DURATION));
    const idx = Math.min(beats.length - 1, Math.floor(p * beats.length));
    const beat = beats[idx] || {{ heading: DATA.title, caption: '', color: '#38bdf8' }};
    badgeEl.textContent = beat.heading || DATA.title;
    captionEl.textContent = beat.caption || '';
    const angle = p * Math.PI * 2;
    camera.position.set(Math.sin(angle * 0.6) * 5.2, 1.6 + Math.sin(p * Math.PI) * 0.7, 6.2 + Math.cos(angle * 0.5) * 0.8);
    camera.lookAt(0, 0.5, 0);
    mainObj.rotation.y = angle;
    mainObj.position.y = Math.sin(t * 2.5) * 0.15;
    ring.scale.setScalar(1 + 0.35 * Math.abs(Math.sin(t * 3.0)));
    body.material.color.set(beat.color || DATA.accent || '#38bdf8');
    renderer.render(scene, camera);
  }};
  window.renderAt(0);
</script>
</body>
</html>"""

    # HyperFrames & Remotion clean motion-graphics HTML templates
    is_remotion = preset == "remotion"
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; width: {width}px; height: {height}px; overflow: hidden; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0b1120; color: #f8fafc; }}
  #stage {{ position: relative; width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 72px; background: radial-gradient(circle at 20% 20%, rgba(56,189,248,0.22), transparent 45%), radial-gradient(circle at 80% 80%, rgba(167,139,250,0.18), transparent 45%), #0b1120; }}
  #card {{ width: 88%; max-width: 1060px; padding: 56px 64px; border-radius: { '32px' if is_remotion else '20px' }; background: rgba(15, 23, 42, 0.86); border: 2px solid rgba(148, 163, 184, 0.25); box-shadow: 0 30px 90px rgba(0, 0, 0, 0.55); }}
  #tag {{ font-size: 20px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; margin-bottom: 20px; color: #38bdf8; }}
  #heading {{ font-size: 64px; font-weight: 900; line-height: 1.05; margin: 0 0 22px 0; }}
  #caption {{ font-size: 32px; font-weight: 500; line-height: 1.35; color: #cbd5e1; margin: 0; }}
  #barWrap {{ position: fixed; left: 72px; right: 72px; bottom: 52px; height: 8px; background: rgba(255,255,255,0.12); border-radius: 99px; overflow: hidden; }}
  #bar {{ height: 100%; width: 0%; background: linear-gradient(90deg, #38bdf8, #a78bfa); }}
  #meta {{ position: fixed; top: 40px; left: 72px; right: 72px; display: flex; justify-content: space-between; font-size: 18px; color: #94a3b8; font-weight: 600; }}
</style>
</head>
<body>
<div id="stage">
  <div id="meta"><span id="title"></span><span>{ 'REMOTION' if is_remotion else 'HYPERFRAMES' }</span></div>
  <div id="card">
    <div id="tag"></div>
    <h1 id="heading"></h1>
    <p id="caption"></p>
  </div>
  <div id="barWrap"><div id="bar"></div></div>
</div>
<script>
  const DATA = {safe_data};
  const DURATION = {duration};
  const beats = DATA.beats || [];
  const titleEl = document.getElementById('title');
  const tagEl = document.getElementById('tag');
  const headingEl = document.getElementById('heading');
  const captionEl = document.getElementById('caption');
  const cardEl = document.getElementById('card');
  const barEl = document.getElementById('bar');
  titleEl.textContent = DATA.title || 'LocalAI Video';

  function easeOutCubic(x) {{ return 1 - Math.pow(1 - x, 3); }}

  window.renderAt = function(t) {{
    const p = Math.min(1, Math.max(0, t / DURATION));
    const beatDur = DURATION / Math.max(1, beats.length);
    const idx = Math.min(beats.length - 1, Math.floor(t / beatDur));
    const local = Math.min(1, Math.max(0, (t - idx * beatDur) / 0.55));
    const e = easeOutCubic(local);
    const beat = beats[idx] || {{ heading: DATA.title, caption: '', color: '#38bdf8' }};
    const color = beat.color || DATA.accent || '#38bdf8';

    tagEl.textContent = `STEP ${{idx + 1}} OF ${{beats.length}}`;
    tagEl.style.color = color;
    headingEl.textContent = beat.heading || '';
    captionEl.textContent = beat.caption || '';
    cardEl.style.borderColor = color + '66';
    cardEl.style.transform = `translateY(${{(1 - e) * 32}}px) scale(${{0.96 + 0.04 * e}})`;
    cardEl.style.opacity = `${{0.2 + 0.8 * e}}`;
    barEl.style.width = `${{p * 100}}%`;
    barEl.style.background = color;
  }};
  window.renderAt(0);
</script>
</body>
</html>"""


async def process_job(job_id: str):
    global active_job_id
    active_job_id = job_id
    job = jobs[job_id]
    try:
        job["status"] = "generating"
        append_log(job_id, f"Generating storyboard with Ollama ({job['model']})...")
        storyboard = await generate_storyboard(
            job["prompt"], job["preset"], job["model"], job["duration"], job.get("title")
        )
        job["storyboard"] = storyboard
        append_log(job_id, f"Storyboard ready: '{storyboard.get('title')}' ({len(storyboard.get('beats', []))} beats)")

        await unload_ollama(job["model"])
        append_log(job_id, "Unloaded Ollama model from VRAM.")

        job_dir = JOBS_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        html_path = job_dir / "scene.html"
        html_path.write_text(build_html(job["preset"], storyboard, job["width"], job["height"], job["duration"]))
        out_mp4 = OUTPUTS_DIR / f"{job_id}.mp4"

        job["status"] = "rendering"
        append_log(job_id, f"Rendering {job['width']}x{job['height']} @ {job['fps']}fps ({job['duration']}s)...")

        def run_render():
            return subprocess.run(
                [
                    "node",
                    str(WORKER_DIR / "render.mjs"),
                    str(html_path),
                    str(out_mp4),
                    str(job["width"]),
                    str(job["height"]),
                    str(job["fps"]),
                    str(job["duration"]),
                ],
                cwd=str(SHARED_DIR),
                capture_output=True,
                text=True,
                timeout=300,
            )

        res = await asyncio.to_thread(run_render)
        if res.returncode != 0:
            raise RuntimeError(res.stderr[-500:] or res.stdout[-500:] or "render.mjs failed")

        job["status"] = "done"
        job["output_file"] = out_mp4.name
        job["output_url"] = f"/outputs/{out_mp4.name}"
        job["size_bytes"] = out_mp4.stat().st_size if out_mp4.exists() else 0
        append_log(job_id, f"Done! Output: {out_mp4.name} ({job['size_bytes']} bytes) {res.stdout.strip()}")
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = str(exc)
        append_log(job_id, f"FAILED: {exc}")
    finally:
        active_job_id = None
        save_state()


async def worker_loop():
    while True:
        job_id = await job_queue.get()
        try:
            await process_job(job_id)
        finally:
            job_queue.task_done()


@app.on_event("startup")
async def on_startup():
    load_state()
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
                models = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        pass
    return {
        "status": "ok",
        "ollama_ok": ollama_ok,
        "models": models,
        "active_job_id": active_job_id,
        "queue_size": job_queue.qsize(),
        "total_jobs": len(jobs),
    }


@app.get("/models")
async def list_models():
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            r.raise_for_status()
            return {"models": [m["name"] for m in r.json().get("models", [])]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ollama unavailable: {exc}")


@app.get("/presets")
async def list_presets():
    return {"presets": PRESETS}


@app.post("/jobs")
async def create_job(req: JobRequest):
    if req.preset not in PRESETS:
        raise HTTPException(status_code=400, detail=f"Unknown preset '{req.preset}'. Choose from: {list(PRESETS)}")
    p = PRESETS[req.preset]
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {
        "id": job_id,
        "prompt": req.prompt,
        "title": req.title,
        "preset": req.preset,
        "model": req.model or p["default_model"],
        "duration": req.duration or p["duration"],
        "width": req.width or p["width"],
        "height": req.height or p["height"],
        "fps": req.fps or p["fps"],
        "status": "queued",
        "logs": [],
        "created_at": time.time(),
        "updated_at": time.time(),
        "output_url": None,
        "error": None,
    }
    append_log(job_id, "Job queued.")
    await job_queue.put(job_id)
    return jobs[job_id]


@app.get("/jobs")
async def list_jobs():
    ordered = sorted(jobs.values(), key=lambda j: j.get("created_at", 0), reverse=True)
    return {"jobs": ordered}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]


@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    if active_job_id == job_id:
        raise HTTPException(status_code=409, detail="Cannot delete active job")
    out_file = jobs[job_id].get("output_file")
    if out_file:
        p = OUTPUTS_DIR / Path(out_file).name
        if p.exists():
            p.unlink()
    del jobs[job_id]
    save_state()
    return {"deleted": job_id}


@app.get("/outputs/{filename}")
async def get_output(filename: str):
    safe = Path(filename).name
    path = OUTPUTS_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type="video/mp4", filename=safe)
