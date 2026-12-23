import asyncio
import base64
import json
import math
import os
import random
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import edge_tts
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path.home() / "video-studio"
JOBS_DIR = BASE_DIR / "jobs"
OUTPUTS_DIR = BASE_DIR / "outputs"
WORKER_DIR = BASE_DIR / "worker"
SHARED_DIR = BASE_DIR / "shared"
MUSIC_DIR = BASE_DIR / "music"
STATE_FILE = BASE_DIR / "jobs_state.json"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
COMFYUI_URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
DEFAULT_MODEL = os.environ.get("DEFAULT_OLLAMA_MODEL", "qwen2.5-coder:7b")
DEFAULT_VOICE = os.environ.get("DEFAULT_TTS_VOICE", "en-US-AndrewNeural")
EDGE_TTS_BIN = str(BASE_DIR / ".venv" / "bin" / "edge-tts")

for d in (JOBS_DIR, OUTPUTS_DIR, WORKER_DIR, MUSIC_DIR):
    d.mkdir(parents=True, exist_ok=True)

PRESETS: Dict[str, dict] = {
    "comfyui-video": {
        "name": "AI Real Motion Video (Flux.2 + LTX-Video I2V)",
        "description": "9:16 real AI-animated video! Generates a scene image per beat with Flux.2 Klein 4B, then animates real motion (walking, flying, clouds moving) with LTX-Video 2B + voiceover + synced captions + music.",
        "width": 512,
        "height": 768,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
    "comfyui-story": {
        "name": "AI Animated Story (ComfyUI Flux.2)",
        "description": "9:16 unique AI-generated scene per beat using ComfyUI Flux.2 Klein 4B, animated with smooth Ken Burns motion, crossfades & bold captions. Best for Pixar/kids/fantasy prompts.",
        "width": 720,
        "height": 1280,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
    "zach-d-films": {
        "name": "Zack D. Films 3D Explainer (Custom AI 3D)",
        "description": "9:16 custom Three.js 3D scene written by Ollama per prompt (with auto-retry on errors), plus studio lighting, camera motion & bold captions.",
        "width": 720,
        "height": 1280,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
    },
    "hyperframes": {
        "name": "HyperFrames Motion Graphics (Custom AI HTML)",
        "description": "16:9 custom HTML/CSS/JS animated timeline explainer written by Ollama per prompt (with auto-retry) + neural voiceover.",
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

app = FastAPI(title="LocalAI Video Studio Worker", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JobRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)
    preset: str = Field(default="comfyui-story")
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
    character: Optional[str] = Field(default=None, max_length=400)
    qa_check: bool = Field(default=True)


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


def extract_html(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:html)?\s*(<!doctype html.*?</html\s*>|<html.*?</html\s*>)\s*```", text, re.S | re.I)
    if fence:
        return fence.group(1).strip()
    raw = re.search(r"(<!doctype html.*?</html\s*>|<html.*?</html\s*>)", text, re.S | re.I)
    if raw:
        return raw.group(1).strip()
    return text


async def ollama_chat(model: str, messages: list, fmt: Optional[str] = None, temperature: float = 0.6, timeout: float = 120.0) -> str:
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if fmt:
        payload["format"] = fmt
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")


async def unload_ollama(model: str):
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{OLLAMA_URL}/api/generate",
                json={"model": model, "prompt": "", "keep_alive": 0},
            )
    except Exception:
        pass


async def free_comfyui():
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(f"{COMFYUI_URL}/free", json={"unload_models": True, "free_memory": True})
    except Exception:
        pass


async def generate_storyboard(prompt: str, preset: str, model: str, duration: int, title_hint: Optional[str], character: Optional[str] = None) -> dict:
    num_beats = max(4, min(10, math.ceil(duration / 2.5))) if preset == "comfyui-video" else 4
    char_rule = f"\nCONSISTENT MAIN CHARACTER (include this exact description in EVERY beat's image_prompt): {character}\n" if character else ""
    system_msg = (
        "You are a video scriptwriter and visual director. "
        "Return ONLY valid JSON with no extra text. Schema:\n"
        "{\n"
        '  "title": "Short punchy title (max 6 words)",\n'
        '  "youtube_title": "Catchy YouTube Shorts title with emoji (max 65 chars)",\n'
        '  "youtube_description": "2-sentence kid-friendly description with 3 hashtags",\n'
        '  "youtube_tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],\n'
        '  "accent": "#38bdf8",\n'
        '  "bg": "#0f172a",\n'
        '  "beats": [\n'
        '    {\n'
        '      "heading": "2-4 words",\n'
        '      "caption": "Short punchy line (max 10 words)",\n'
        '      "color": "#38bdf8",\n'
        '      "image_prompt": "Rich vivid visual description for an AI image generator (style, exact character look, lighting, colors, composition)",\n'
        '      "motion_prompt": "ONE simple gentle motion only (e.g. slow camera push-in, character smiles and blinks gently, soft breeze sways leaves). Avoid multiple complex actions."\n'
        "    }\n"
        "  ]\n"
        "}\n"
        f"{char_rule}"
        f"Create exactly {num_beats} beats for a {duration}-second {preset} video. "
        "Keep the main character's appearance 100% consistent in every image_prompt."
    )
    user_msg = f"Topic: {prompt}"
    if title_hint:
        user_msg += f"\nPreferred title: {title_hint}"

    content = await ollama_chat(
        model,
        [{"role": "system", "content": system_msg}, {"role": "user", "content": user_msg}],
        fmt="json",
        temperature=0.6,
    )
    data = extract_json(content) or {}

    if not data.get("beats") or not isinstance(data["beats"], list):
        data = {
            "title": title_hint or prompt[:40],
            "accent": "#38bdf8",
            "bg": "#0f172a",
            "beats": [
                {"heading": "Scene 1", "caption": prompt[:60], "color": "#38bdf8", "image_prompt": prompt},
                {"heading": "Scene 2", "caption": "The story unfolds.", "color": "#a78bfa", "image_prompt": prompt + ", wide establishing shot"},
                {"heading": "Scene 3", "caption": "The magical moment arrives.", "color": "#f97316", "image_prompt": prompt + ", dramatic close-up lighting"},
                {"heading": "Scene 4", "caption": "A joyful ending.", "color": "#22c55e", "image_prompt": prompt + ", warm celebratory finale"},
            ],
        }
    return data


async def qa_check_clip(clip_path: Path, expected_desc: str, qa_model: str = "gemma4:e4b") -> dict:
    """Extract a frame from near the end of a clip and ask Ollama vision model to inspect quality."""
    frame_jpg = clip_path.parent / f"qa_{clip_path.stem}.jpg"
    res = subprocess.run(
        ["ffmpeg", "-y", "-sseof", "-0.4", "-i", str(clip_path), "-vframes", "1", "-q:v", "4", str(frame_jpg)],
        capture_output=True, text=True, timeout=20,
    )
    if res.returncode != 0 or not frame_jpg.exists():
        return {"pass": True, "reason": "qa frame extraction skipped"}
    try:
        b64 = base64.b64encode(frame_jpg.read_bytes()).decode()
        prompt = (
            f"Inspect this animation frame. Expected scene: {expected_desc}. "
            "Check for severe AI glitches: melted/deformed face, extra limbs, heavy blur smear, or main character completely missing. "
            'Reply ONLY valid JSON: {"pass": true/false, "reason": "short 1-sentence reason"}'
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": qa_model,
                    "messages": [{"role": "user", "content": prompt, "images": [b64]}],
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                },
            )
            r.raise_for_status()
            parsed = extract_json(r.json().get("message", {}).get("content", "")) or {}
            return {"pass": bool(parsed.get("pass", True)), "reason": str(parsed.get("reason", "ok"))[:160]}
    except Exception as exc:
        return {"pass": True, "reason": f"qa skipped: {str(exc)[:80]}"}
    finally:
        frame_jpg.unlink(missing_ok=True)


async def comfyui_animate_image(image_path: Path, motion_prompt: str, out_mp4: Path, width: int = 512, height: int = 768, frames: int = 49, fps: int = 24, strength: float = 0.72, seed: Optional[int] = None):
    if seed is None:
        seed = random.randint(1, 2**31 - 1)
    # LTX-Video requires dimensions divisible by 32 and length = 8*k + 1
    w = max(256, (width // 32) * 32)
    h = max(256, (height // 32) * 32)
    length = max(9, ((frames - 1) // 8) * 8 + 1)

    async with httpx.AsyncClient(timeout=300.0) as client:
        with open(image_path, "rb") as f:
            ur = await client.post(
                f"{COMFYUI_URL}/upload/image",
                files={"image": (image_path.name, f, "image/png")},
                data={"overwrite": "true"},
            )
        if ur.status_code != 200:
            raise RuntimeError(f"ComfyUI /upload/image error {ur.status_code}: {ur.text[:300]}")
        uploaded_name = ur.json()["name"]

        workflow = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "ltx-video-2b-v0.9.5.safetensors"}},
            "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t5xxl_fp8_e4m3fn_scaled.safetensors", "type": "ltxv"}},
            "3": {"class_type": "LoadImage", "inputs": {"image": uploaded_name}},
            "4": {"class_type": "CLIPTextEncode", "inputs": {"text": motion_prompt, "clip": ["2", 0]}},
            "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "low quality, worst quality, deformed, distorted, static, blurry, jittery, watermark, text", "clip": ["2", 0]}},
            "6": {
                "class_type": "LTXVImgToVideo",
                "inputs": {
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "vae": ["1", 2],
                    "image": ["3", 0],
                    "width": w,
                    "height": h,
                    "length": length,
                    "batch_size": 1,
                    "strength": strength,
                },
            },
            "7": {
                "class_type": "LTXVConditioning",
                "inputs": {
                    "positive": ["6", 0],
                    "negative": ["6", 1],
                    "frame_rate": float(fps),
                },
            },
            "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
            "9": {
                "class_type": "LTXVScheduler",
                "inputs": {
                    "steps": 20,
                    "max_shift": 2.05,
                    "base_shift": 0.95,
                    "stretch": True,
                    "terminal": 0.1,
                    "latent": ["6", 2],
                },
            },
            "10": {
                "class_type": "SamplerCustom",
                "inputs": {
                    "model": ["1", 0],
                    "add_noise": True,
                    "noise_seed": seed,
                    "cfg": 3.0,
                    "positive": ["7", 0],
                    "negative": ["7", 1],
                    "sampler": ["8", 0],
                    "sigmas": ["9", 0],
                    "latent_image": ["6", 2],
                },
            },
            "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["1", 2]}},
            "12": {"class_type": "CreateVideo", "inputs": {"images": ["11", 0], "fps": float(fps)}},
            "13": {"class_type": "SaveVideo", "inputs": {"video": ["12", 0], "filename_prefix": "vs_ltx", "format": "mp4", "codec": "h264"}},
        }

        r = await client.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow})
        if r.status_code != 200:
            raise RuntimeError(f"ComfyUI LTX /prompt error {r.status_code}: {r.text[:400]}")
        prompt_id = r.json()["prompt_id"]

        for _ in range(300):
            await asyncio.sleep(2.0)
            hr = await client.get(f"{COMFYUI_URL}/history/{prompt_id}")
            if hr.status_code != 200:
                continue
            hist = hr.json()
            if prompt_id in hist:
                entry = hist[prompt_id]
                status_info = entry.get("status", {})
                if status_info.get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI LTX error: {json.dumps(status_info)[:400]}")
                outputs = entry.get("outputs", {})
                for node_out in outputs.values():
                    items = node_out.get("videos") or node_out.get("gifs") or node_out.get("images") or []
                    if items:
                        it = items[0]
                        vr = await client.get(
                            f"{COMFYUI_URL}/view",
                            params={
                                "filename": it["filename"],
                                "subfolder": it.get("subfolder", ""),
                                "type": it.get("type", "output"),
                            },
                        )
                        vr.raise_for_status()
                        out_mp4.write_bytes(vr.content)
                        return
        raise RuntimeError(f"ComfyUI LTX timed out waiting for prompt {prompt_id}")


def concat_clips_sync(clip_paths: List[Path], out_mp4: Path, width: int, height: int, fps: int):
    list_file = out_mp4.parent / f"concat_{out_mp4.stem}.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths) + "\n")
    try:
        res = subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}",
                "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(out_mp4),
            ],
            capture_output=True, text=True, timeout=120,
        )
        if res.returncode != 0:
            res = subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                    "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(out_mp4),
                ],
                capture_output=True, text=True, timeout=120,
            )
        return res
    finally:
        list_file.unlink(missing_ok=True)


async def comfyui_generate_image(prompt: str, out_path: Path, width: int = 576, height: int = 1024, seed: Optional[int] = None):
    if seed is None:
        seed = random.randint(1, 2**31 - 1)

    workflow = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b.safetensors", "weight_dtype": "fp8_e4m3fn"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, ugly, distorted, watermark, text, logo, low quality", "clip": ["2", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": seed,
                "steps": 4,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "vs_beat", "images": ["8", 0]}},
    }

    async with httpx.AsyncClient(timeout=180.0) as client:
        r = await client.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow})
        if r.status_code != 200:
            raise RuntimeError(f"ComfyUI /prompt error {r.status_code}: {r.text[:300]}")
        prompt_id = r.json()["prompt_id"]

        for _ in range(120):
            await asyncio.sleep(1.5)
            hr = await client.get(f"{COMFYUI_URL}/history/{prompt_id}")
            if hr.status_code != 200:
                continue
            hist = hr.json()
            if prompt_id in hist:
                entry = hist[prompt_id]
                status_info = entry.get("status", {})
                if status_info.get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI error: {json.dumps(status_info)[:300]}")
                outputs = entry.get("outputs", {})
                for node_out in outputs.values():
                    imgs = node_out.get("images", [])
                    if imgs:
                        img = imgs[0]
                        vr = await client.get(
                            f"{COMFYUI_URL}/view",
                            params={
                                "filename": img["filename"],
                                "subfolder": img.get("subfolder", ""),
                                "type": img.get("type", "output"),
                            },
                        )
                        vr.raise_for_status()
                        out_path.write_bytes(vr.content)
                        return
        raise RuntimeError(f"ComfyUI timed out waiting for prompt {prompt_id}")


async def generate_custom_threejs_html(prompt: str, storyboard: dict, width: int, height: int, duration: int, model: str, prev_error: Optional[str] = None, prev_code: Optional[str] = None) -> str:
    beats_json = json.dumps(storyboard.get("beats", []))
    title = storyboard.get("title", "3D Explainer")
    system_msg = f"""You are an expert Three.js WebGL developer. Write a single complete self-contained HTML file that renders a unique, colorful, playful 3D animated scene specifically matching the user's topic.

STRICT RULES (must follow every single one):
1. Return ONLY raw HTML starting with <!doctype html> and ending with </html>. No markdown fences or explanations.
2. Import Three.js as an ES module from: import * as THREE from '/three/three.module.js';
3. DO NOT use any external CDN URLs, fonts, images, or OrbitControls. Only core THREE geometries, lights, materials, groups, sprites, etc.
4. Set canvas size to {width}x{height} (`renderer.setSize({width}, {height})`, `preserveDrawingBuffer: true`).
5. Expose `window.renderAt = function(t) {{ ... }}` where `t` is time in seconds from 0 to {duration}. It MUST be deterministic (pure function of `t`), call `renderer.render(scene, camera)`, and update the HUD caption for the current beat.
6. Call `window.renderAt(0);` at the end of the script.
7. Build SPECIFIC 3D objects that actually depict the user's prompt (e.g., for a rainbow garden build a curved multi-color rainbow torus arc, blooming flowers, flying winged butterflies, fluffy white clouds, bright sky, green grass, bouncing cute character; for physics/science build the relevant mechanical props, particles, motion).
8. Include a fixed bottom HUD showing the active beat's `heading` badge and bold white `caption` synced to `t`.
Beats data to embed: {beats_json}
Title: {json.dumps(title)}"""

    if prev_error and prev_code:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}"},
            {"role": "assistant", "content": prev_code},
            {"role": "user", "content": f"Your HTML failed with this exact browser error:\n{prev_error}\nFix the error and return the complete corrected HTML document only."},
        ]
    else:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}\nDuration: {duration} seconds\nViewport: {width}x{height}"},
        ]

    raw = await ollama_chat(model, messages, fmt=None, temperature=0.45, timeout=150.0)
    return extract_html(raw)


def build_comfy_story_html(storyboard: dict, image_names: List[str], width: int, height: int, duration: int) -> str:
    safe_data = json.dumps(storyboard)
    safe_imgs = json.dumps(image_names)
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; width: {width}px; height: {height}px; overflow: hidden; background: #000; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  .slide {{ position: fixed; inset: 0; opacity: 0; overflow: hidden; }}
  .slide img {{ width: 100%; height: 100%; object-fit: cover; transform-origin: center center; will-change: transform; }}
  #vignette {{ position: fixed; inset: 0; pointer-events: none; background: linear-gradient(to bottom, rgba(0,0,0,0.42) 0%, transparent 22%, transparent 60%, rgba(0,0,0,0.78) 100%); }}
  #hud {{ position: fixed; inset: 0; pointer-events: none; display: flex; flex-direction: column; justify-content: space-between; align-items: center; padding: 54px 40px 104px; }}
  #badge {{ background: rgba(15, 23, 42, 0.72); color: #fff; font-weight: 800; font-size: 26px; letter-spacing: 0.06em; padding: 10px 24px; border-radius: 999px; text-transform: uppercase; backdrop-filter: blur(4px); }}
  #caption {{ color: #fff; font-weight: 900; font-size: 48px; text-align: center; line-height: 1.12; text-shadow: 0 5px 22px rgba(0,0,0,0.75), 0 2px 0 rgba(0,0,0,0.85); max-width: 92%; }}
  #barWrap {{ position: fixed; left: 40px; right: 40px; bottom: 44px; height: 7px; background: rgba(255,255,255,0.28); border-radius: 99px; overflow: hidden; }}
  #bar {{ height: 100%; width: 0%; background: #fff; }}
</style>
</head>
<body>
<div id="slides"></div>
<div id="vignette"></div>
<div id="hud">
  <div id="badge"></div>
  <div id="caption"></div>
</div>
<div id="barWrap"><div id="bar"></div></div>
<script>
  const DATA = {safe_data};
  const IMGS = {safe_imgs};
  const DURATION = {duration};
  const beats = DATA.beats || [];
  const slidesWrap = document.getElementById('slides');
  const badgeEl = document.getElementById('badge');
  const captionEl = document.getElementById('caption');
  const barEl = document.getElementById('bar');

  const slideEls = IMGS.map((name, i) => {{
    const div = document.createElement('div');
    div.className = 'slide';
    const img = document.createElement('img');
    img.src = '/' + name;
    div.appendChild(img);
    slidesWrap.appendChild(div);
    return {{ div, img, dir: i % 2 === 0 ? 1 : -1 }};
  }});

  const beatDur = DURATION / Math.max(1, slideEls.length);
  const fadeDur = 0.45;

  window.renderAt = function(t) {{
    const p = Math.min(1, Math.max(0, t / DURATION));
    const idx = Math.min(slideEls.length - 1, Math.floor(t / beatDur));
    const localT = t - idx * beatDur;
    const localP = Math.min(1, Math.max(0, localT / beatDur));

    slideEls.forEach((s, i) => {{
      if (i === idx) {{
        s.div.style.opacity = '1';
        const scale = s.dir > 0 ? (1.02 + 0.12 * localP) : (1.14 - 0.12 * localP);
        const tx = s.dir * (-14 + 28 * localP);
        s.img.style.transform = `scale(${{scale.toFixed(4)}}) translateX(${{tx.toFixed(1)}}px)`;
      }} else if (i === idx - 1 && localT < fadeDur) {{
        s.div.style.opacity = String(Math.max(0, 1 - localT / fadeDur));
      }} else {{
        s.div.style.opacity = '0';
      }}
    }});

    const beat = beats[idx] || {{ heading: DATA.title, caption: '', color: '#38bdf8' }};
    badgeEl.textContent = beat.heading || DATA.title || '';
    captionEl.textContent = '';
    barEl.style.width = `${{(p * 100).toFixed(2)}}%`;
    barEl.style.background = beat.color || DATA.accent || '#38bdf8';
  }};
  window.renderAt(0);
</script>
</body>
</html>"""


def build_fallback_html(preset: str, storyboard: dict, width: int, height: int, duration: int) -> str:
    safe_data = json.dumps(storyboard)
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
  scene.add(new THREE.AmbientLight(0xffffff, 0.75));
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
  mainObj.add(body, head);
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
    camera.position.set(Math.sin(angle * 0.6) * 5.2, 1.6, 6.2 + Math.cos(angle * 0.5) * 0.8);
    camera.lookAt(0, 0.5, 0);
    mainObj.rotation.y = angle;
    body.material.color.set(beat.color || DATA.accent || '#38bdf8');
    renderer.render(scene, camera);
  }};
  window.renderAt(0);
</script>
</body>
</html>"""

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


async def generate_custom_hyperframes_html(prompt: str, storyboard: dict, width: int, height: int, duration: int, model: str, prev_error: Optional[str] = None, prev_code: Optional[str] = None) -> str:
    beats_json = json.dumps(storyboard.get("beats", []))
    title = storyboard.get("title", "Motion Explainer")
    system_msg = f"""You are a motion graphics designer and frontend developer. Write a single complete self-contained HTML file that renders a unique, visually stunning kinetic motion-graphics video specifically matching the user's topic.

STRICT RULES:
1. Return ONLY raw HTML starting with <!doctype html> and ending with </html>. No markdown fences or explanations.
2. DO NOT use any external CDN URLs, fonts, images, or libraries. Use pure HTML, CSS, inline SVG illustrations/shapes, and vanilla JS.
3. Root viewport is exactly {width}x{height} (`overflow: hidden`).
4. Expose `window.renderAt = function(t) {{ ... }}` where `t` is time in seconds from 0 to {duration}. It MUST be a pure deterministic function of `t` (no setInterval, no Date.now, no unseeded Math.random).
5. Call `window.renderAt(0);` at the end of the script.
6. Build DISTINCT visual scenes / SVG graphics for each of the 4 beats with smooth easing, kinetic typography, animated progress bar, and colors matching the topic.
Beats data: {beats_json}
Title: {json.dumps(title)}"""

    if prev_error and prev_code:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}"},
            {"role": "assistant", "content": prev_code},
            {"role": "user", "content": f"Your HTML failed with this exact browser error:\n{prev_error}\nFix it and return only the complete corrected HTML document."},
        ]
    else:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}\nDuration: {duration} seconds\nViewport: {width}x{height}"},
        ]

    raw = await ollama_chat(model, messages, fmt=None, temperature=0.45, timeout=150.0)
    return extract_html(raw)


def format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_captions(words: List[dict], width: int, height: int, out_ass: Path, chunk_size: int = 3):
    font_size = max(36, int(min(width, height) * 0.072))
    margin_v = int(height * 0.14) if height > width else int(height * 0.11)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H0000E5FF,&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,4,2,2,40,40,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines: List[str] = []
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        for active_idx, w in enumerate(chunk):
            start = format_ass_time(w["start"])
            end = format_ass_time(w["end"] if active_idx < len(chunk) - 1 else max(w["end"], w["start"] + 0.18))
            parts = []
            for j, cw in enumerate(chunk):
                txt = cw["word"].replace("{", "").replace("}", "").replace("\\", "")
                if j == active_idx:
                    parts.append(r"{\c&H0038D9FF&\fscx110\fscy110}" + txt.upper() + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parts.append(txt.upper())
            lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{' '.join(parts)}")
    out_ass.write_text(header + "\n".join(lines) + "\n")


async def synthesize_voiceover_with_words(text: str, out_mp3: Path, voice_name: str) -> List[dict]:
    comm = edge_tts.Communicate(text, voice_name, boundary="WordBoundary")
    words: List[dict] = []
    audio_chunks: List[bytes] = []
    async for event in comm.stream():
        etype = event.get("type")
        if etype == "audio":
            audio_chunks.append(event["data"])
        elif etype == "WordBoundary":
            start = event["offset"] / 1e7
            dur = event["duration"] / 1e7
            words.append({"word": event["text"], "start": round(start, 3), "end": round(start + dur, 3)})
    out_mp3.write_bytes(b"".join(audio_chunks))
    return words


def pick_music_track() -> Optional[Path]:
    tracks = [p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    return random.choice(tracks) if tracks else None


def mux_media_sync(video_mp4: Path, audio_mp3: Optional[Path], ass_path: Optional[Path], duration: int, out_mp4: Path, music_enabled: bool):
    inputs = ["-i", str(video_mp4)]
    audio_idx = None
    music_idx = None
    if audio_mp3 and audio_mp3.exists():
        audio_idx = len(inputs) // 2
        inputs += ["-i", str(audio_mp3)]

    custom_music = pick_music_track() if music_enabled else None
    if music_enabled:
        if custom_music:
            music_idx = len(inputs) // 2
            inputs += ["-stream_loop", "-1", "-i", str(custom_music)]
        else:
            # Subtle procedural ambient pad (no copyright / no external files needed)
            fade_st = max(0.5, duration - 1.5)
            pad = f"aevalsrc=0.14*sin(2*PI*220*t)+0.10*sin(2*PI*277.18*t)+0.10*sin(2*PI*329.63*t):s=44100:d={duration}"
            music_idx = len(inputs) // 2
            inputs += ["-f", "lavfi", "-i", pad]

    cmd = ["ffmpeg", "-y", *inputs]
    filter_parts: List[str] = []
    map_args = ["-map", "0:v:0"]

    if audio_idx is not None and music_idx is not None:
        fade_st = max(0.5, duration - 1.5)
        filter_parts.append(f"[{audio_idx}:a]apad,loudnorm=I=-14:TP=-1.5[vo]")
        filter_parts.append(f"[{music_idx}:a]lowpass=f=900,volume=0.12,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st}:d=1.4[bg]")
        filter_parts.append("[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]")
        map_args += ["-map", "[aout]"]
    elif audio_idx is not None:
        filter_parts.append(f"[{audio_idx}:a]apad,loudnorm=I=-14:TP=-1.5[aout]")
        map_args += ["-map", "[aout]"]
    elif music_idx is not None:
        fade_st = max(0.5, duration - 1.5)
        filter_parts.append(f"[{music_idx}:a]lowpass=f=900,volume=0.18,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st}:d=1.4[aout]")
        map_args += ["-map", "[aout]"]

    if filter_parts:
        cmd += ["-filter_complex", ";".join(filter_parts)]
    cmd += map_args

    if ass_path and ass_path.exists():
        safe_ass = str(ass_path).replace(":", r"\:")
        cmd += ["-vf", f"ass={safe_ass}"]
        # Re-encode video with NVENC (fallback to libx264) when burning captions
        enc_cmd = cmd + ["-t", str(duration), "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        res = subprocess.run(enc_cmd, capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            fb_cmd = cmd + ["-t", str(duration), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
            return subprocess.run(fb_cmd, capture_output=True, text=True, timeout=120)
        return res
    else:
        cmd += ["-t", str(duration), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=90)


def run_render_sync(html_path: Path, out_mp4: Path, width: int, height: int, fps: int, duration: int):
    return subprocess.run(
        [
            "node",
            str(WORKER_DIR / "render.mjs"),
            str(html_path),
            str(out_mp4),
            str(width),
            str(height),
            str(fps),
            str(duration),
        ],
        cwd=str(SHARED_DIR),
        capture_output=True,
        text=True,
        timeout=300,
    )


async def process_job(job_id: str):
    global active_job_id
    active_job_id = job_id
    job = jobs[job_id]
    try:
        job_dir = JOBS_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        html_path = job_dir / "scene.html"
        out_mp4 = OUTPUTS_DIR / f"{job_id}.mp4"

        job["status"] = "generating"
        append_log(job_id, f"User prompt: {job['prompt']}")
        append_log(job_id, f"Settings: preset={job['preset']}, size={job['width']}x{job['height']}, fps={job['fps']}, dur={job['duration']}s, voice={job.get('voice', True)} ({job.get('voice_name')}), captions={job.get('captions', True)}, music={job.get('music', True)}")
        append_log(job_id, f"Generating storyboard with Ollama ({job['model']})...")
        storyboard = await generate_storyboard(
            job["prompt"], job["preset"], job["model"], job["duration"], job.get("title"), job.get("character")
        )
        job["storyboard"] = storyboard
        beats = storyboard.get("beats", [])
        append_log(job_id, f"Storyboard ready: '{storyboard.get('title')}' ({len(beats)} beats)")
        for i, b in enumerate(beats):
            append_log(job_id, f"Beat {i + 1} [{b.get('heading', '')}]: caption='{b.get('caption', '')}' | img='{b.get('image_prompt', '')[:140]}' | motion='{b.get('motion_prompt', '')[:140]}'")

        if job["preset"] == "comfyui-video":
            await unload_ollama(job["model"])
            append_log(job_id, "Unloaded Ollama model from VRAM before Flux.2.")
            img_w, img_h = (512, 768) if job["height"] >= job["width"] else (768, 512)
            # Phase 1: generate all keyframe images with Flux.2
            img_paths: List[Path] = []
            char_prefix = f"{job['character'].strip()}. " if job.get("character") else ""
            for idx, beat in enumerate(beats):
                base_ip = beat.get("image_prompt") or f"{job['prompt']}, {beat.get('caption', '')}"
                img_prompt = char_prefix + base_ip if (char_prefix and job["character"].strip().lower() not in base_ip.lower()) else base_ip
                ip = job_dir / f"beat_{idx}.png"
                append_log(job_id, f"Flux.2 generating keyframe {idx + 1}/{len(beats)} ({img_w}x{img_h})...")
                await comfyui_generate_image(img_prompt, ip, width=img_w, height=img_h)
                img_paths.append(ip)
            # Save Beat 1 keyframe as thumbnail
            if img_paths:
                thumb_out = OUTPUTS_DIR / f"{job_id}_thumb.png"
                shutil.copyfile(img_paths[0], thumb_out)
                job["thumbnail_url"] = f"/outputs/{thumb_out.name}"
            await free_comfyui()
            append_log(job_id, "Freed Flux.2 VRAM before LTX-Video I2V.")

            # Phase 2: animate each keyframe into a real motion MP4 clip with LTX-Video 2B (tighter strength=0.72, <=57 frames)
            clip_dur = max(1.8, job["duration"] / max(1, len(beats)))
            clip_frames = max(25, min(57, int(round(clip_dur * job["fps"]))))
            clip_frames = max(25, ((clip_frames - 1) // 8) * 8 + 1)
            clip_paths: List[Path] = []
            job["status"] = "rendering"
            for idx, (beat, ip) in enumerate(zip(beats, img_paths)):
                mp = beat.get("motion_prompt") or "Slow gentle camera push-in, subtle natural blinking and breathing"
                cp = job_dir / f"clip_{idx}.mp4"
                append_log(job_id, f"LTX-Video animating clip {idx + 1}/{len(beats)} ({clip_frames} frames, strength=0.72)...")
                await comfyui_animate_image(ip, mp, cp, width=img_w, height=img_h, frames=clip_frames, fps=job["fps"], strength=0.72)
                clip_paths.append(cp)
            await free_comfyui()

            # Phase 3 (Agentic Vision QA Critic): inspect end frames with gemma4:e4b and auto-retry bad clips once
            if job.get("qa_check", True):
                bad_indices = []
                for idx, (beat, cp) in enumerate(zip(beats, clip_paths)):
                    expected = f"{job.get('character') or ''} {beat.get('caption', '')}".strip()
                    verdict = await qa_check_clip(cp, expected, qa_model="gemma4:e4b")
                    if verdict["pass"]:
                        append_log(job_id, f"QA PASS clip {idx + 1}/{len(beats)}: {verdict['reason']}")
                    else:
                        append_log(job_id, f"QA FAIL clip {idx + 1}/{len(beats)}: {verdict['reason']} — will retry with strength=0.58")
                        bad_indices.append(idx)
                await unload_ollama("gemma4:e4b")
                if bad_indices:
                    for idx in bad_indices:
                        beat = beats[idx]
                        ip = img_paths[idx]
                        cp = clip_paths[idx]
                        mp = "Very gentle slow camera push-in, subtle natural movement, keep subject face and body completely stable"
                        append_log(job_id, f"LTX-Video retrying clip {idx + 1}/{len(beats)} (strength=0.58)...")
                        await comfyui_animate_image(ip, mp, cp, width=img_w, height=img_h, frames=clip_frames, fps=job["fps"], strength=0.58)
                    await free_comfyui()

            append_log(job_id, "Stitching clips...")

            res = await asyncio.to_thread(concat_clips_sync, clip_paths, out_mp4, job["width"], job["height"], job["fps"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-500:] or res.stdout[-500:] or "Clip concat failed")

        elif job["preset"] == "comfyui-story":
            await unload_ollama(job["model"])
            append_log(job_id, "Unloaded Ollama model from VRAM before ComfyUI.")
            image_names: List[str] = []
            # Generate 576x1024 (portrait) or 1024x576 (landscape) to stay fast in 8 GB VRAM
            img_w, img_h = (576, 1024) if job["height"] >= job["width"] else (1024, 576)
            for idx, beat in enumerate(beats):
                img_prompt = beat.get("image_prompt") or f"{job['prompt']}, {beat.get('caption', '')}"
                name = f"beat_{idx}.png"
                append_log(job_id, f"ComfyUI generating image {idx + 1}/{len(beats)} ({img_w}x{img_h})...")
                await comfyui_generate_image(img_prompt, job_dir / name, width=img_w, height=img_h)
                image_names.append(name)
            await free_comfyui()
            append_log(job_id, "Freed ComfyUI VRAM.")
            html_path.write_text(build_comfy_story_html(storyboard, image_names, job["width"], job["height"], job["duration"]))
            job["status"] = "rendering"
            append_log(job_id, f"Rendering animated story {job['width']}x{job['height']} @ {job['fps']}fps...")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-500:] or res.stdout[-500:] or "render.mjs failed")

        elif job["preset"] in ("zach-d-films", "hyperframes"):
            is_3d = job["preset"] == "zach-d-films"
            gen_fn = generate_custom_threejs_html if is_3d else generate_custom_hyperframes_html
            label = "custom Three.js scene" if is_3d else "custom HyperFrames HTML"
            prev_err, prev_code = None, None
            rendered_ok = False
            res = None
            for attempt in range(1, 4):
                append_log(job_id, f"Generating {label} (attempt {attempt}/3) with {job['model']}...")
                code = await gen_fn(
                    job["prompt"], storyboard, job["width"], job["height"], job["duration"], job["model"], prev_err, prev_code
                )
                html_path.write_text(code)
                if attempt == 1:
                    await unload_ollama(job["model"])
                    append_log(job_id, "Unloaded Ollama model from VRAM.")
                job["status"] = "rendering"
                append_log(job_id, f"Rendering {label} (attempt {attempt}/3)...")
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
                if res.returncode == 0:
                    rendered_ok = True
                    break
                prev_err = (res.stderr or res.stdout or "Unknown JS error")[-600:]
                prev_code = code
                append_log(job_id, f"Attempt {attempt} failed: {prev_err.splitlines()[-1][:160]}")
                job["status"] = "generating"

            if not rendered_ok:
                append_log(job_id, f"All {label} attempts failed — using safe fallback template.")
                html_path.write_text(build_fallback_html(job["preset"], storyboard, job["width"], job["height"], job["duration"]))
                job["status"] = "rendering"
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
                if res.returncode != 0:
                    raise RuntimeError(res.stderr[-500:] or res.stdout[-500:] or "Fallback render failed")

        else:
            await unload_ollama(job["model"])
            append_log(job_id, "Unloaded Ollama model from VRAM.")
            html_path.write_text(build_fallback_html(job["preset"], storyboard, job["width"], job["height"], job["duration"]))
            job["status"] = "rendering"
            append_log(job_id, f"Rendering {job['width']}x{job['height']} @ {job['fps']}fps ({job['duration']}s)...")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-500:] or res.stdout[-500:] or "render.mjs failed")

        # Synthesize neural voiceover + word-level ASS captions + subtle background music
        audio_mp3: Optional[Path] = None
        ass_path: Optional[Path] = None
        if job.get("voice", True):
            narration_parts = [b.get("caption", "") for b in beats if b.get("caption")]
            narration = " ".join(narration_parts).strip() or storyboard.get("title") or job["prompt"][:120]
            voice_name = job.get("voice_name") or DEFAULT_VOICE
            audio_mp3 = job_dir / "voiceover.mp3"
            append_log(job_id, f"Generating voiceover & word timings ({voice_name})...")
            try:
                words = await synthesize_voiceover_with_words(narration, audio_mp3, voice_name)
                if job.get("captions", True) and words:
                    ass_path = job_dir / "captions.ass"
                    build_ass_captions(words, job["width"], job["height"], ass_path, chunk_size=3)
                    append_log(job_id, f"Synced captions built ({len(words)} words).")
            except Exception as tts_exc:
                audio_mp3 = None
                append_log(job_id, f"TTS warning (keeping silent video): {str(tts_exc)[:160]}")

        music_on = bool(job.get("music", True))
        if audio_mp3 or ass_path or music_on:
            muxed_mp4 = OUTPUTS_DIR / f"{job_id}_final.mp4"
            append_log(job_id, f"Mixing final video (voice={'on' if audio_mp3 else 'off'}, captions={'on' if ass_path else 'off'}, music={'on' if music_on else 'off'})...")
            mux_res = await asyncio.to_thread(mux_media_sync, out_mp4, audio_mp3, ass_path, job["duration"], muxed_mp4, music_on)
            if mux_res.returncode == 0 and muxed_mp4.exists():
                muxed_mp4.replace(out_mp4)
                append_log(job_id, "Final audio/captions mixed into MP4.")
            else:
                append_log(job_id, f"Mix warning (keeping raw video): {mux_res.stderr[-200:]}")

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
    comfy_ok = False
    models: List[str] = []
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            if r.status_code == 200:
                ollama_ok = True
                models = [m["name"] for m in r.json().get("models", []) if "embedding" not in m["name"]]
    except Exception:
        pass
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{COMFYUI_URL}/system_stats")
            comfy_ok = r.status_code == 200
    except Exception:
        pass
    return {
        "status": "ok",
        "ollama_ok": ollama_ok,
        "comfyui_ok": comfy_ok,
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
            return {"models": [m["name"] for m in r.json().get("models", []) if "embedding" not in m["name"]]}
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
        "voice": req.voice,
        "voice_name": req.voice_name or DEFAULT_VOICE,
        "captions": req.captions,
        "music": req.music,
        "character": req.character,
        "qa_check": req.qa_check,
        "thumbnail_url": None,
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
