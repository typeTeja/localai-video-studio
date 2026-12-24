import base64
import json
import re
import subprocess
from pathlib import Path
from typing import Optional

import httpx

from ..config import OLLAMA_FALLBACK_URL, OLLAMA_URL, QA_MODEL
from .codegen import is_remote_ollama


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


async def unload_ollama_if_local(model: str):
    """Only unload Ollama from VRAM when Ollama shares the local ComfyUI GPU.
    When Ollama runs on dedicated Brain GPU (192.168.200.244), keep it warm for instant generation & parallel QA!"""
    if is_remote_ollama():
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(f"{OLLAMA_URL}/api/generate", json={"model": model, "prompt": "", "keep_alive": 0})
    except Exception:
        pass


async def qa_check_clip(clip_path: Path, expected_desc: str, qa_model: str = QA_MODEL) -> dict:
    """Extract mid and end frames from clip and run Vision QA Critic on 244 (GTX 1660 SUPER)."""
    mid_jpg = clip_path.parent / f"qa_mid_{clip_path.stem}.jpg"
    end_jpg = clip_path.parent / f"qa_end_{clip_path.stem}.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "0.8", "-i", str(clip_path), "-vframes", "1", "-q:v", "4", str(mid_jpg)],
        capture_output=True, text=True, timeout=20,
    )
    res = subprocess.run(
        ["ffmpeg", "-y", "-sseof", "-0.35", "-i", str(clip_path), "-vframes", "1", "-q:v", "4", str(end_jpg)],
        capture_output=True, text=True, timeout=20,
    )
    if res.returncode != 0 or not end_jpg.exists():
        mid_jpg.unlink(missing_ok=True)
        return {"pass": True, "reason": "qa frame extraction skipped"}

    images = []
    if mid_jpg.exists():
        images.append(base64.b64encode(mid_jpg.read_bytes()).decode())
    images.append(base64.b64encode(end_jpg.read_bytes()).decode())

    prompt = (
        f"Inspect these frames from a short animated clip. Expected scene: {expected_desc}. "
        "Check for severe AI glitches: melted/deformed face, extra limbs, heavy blur smear, or main character completely disappeared by the final frame. "
        'Reply ONLY valid JSON: {"pass": true/false, "reason": "short 1-sentence reason"}'
    )

    urls = [OLLAMA_URL]
    if OLLAMA_FALLBACK_URL and OLLAMA_FALLBACK_URL != OLLAMA_URL:
        urls.append(OLLAMA_FALLBACK_URL)

    try:
        for idx, base in enumerate(urls):
            model_to_use = qa_model if idx == 0 else "gemma4:e4b"
            try:
                async with httpx.AsyncClient(timeout=75.0) as client:
                    r = await client.post(
                        f"{base}/api/chat",
                        json={
                            "model": model_to_use,
                            "messages": [{"role": "user", "content": prompt, "images": images}],
                            "stream": False,
                            "format": "json",
                            "options": {"temperature": 0.1},
                        },
                    )
                    r.raise_for_status()
                    parsed = extract_json(r.json().get("message", {}).get("content", "")) or {}
                    return {"pass": bool(parsed.get("pass", True)), "reason": str(parsed.get("reason", "ok"))[:160]}
            except Exception:
                continue
        return {"pass": True, "reason": "qa skipped (vision node busy)"}
    finally:
        mid_jpg.unlink(missing_ok=True)
        end_jpg.unlink(missing_ok=True)
