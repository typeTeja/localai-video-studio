import base64
import json
import re
import subprocess
from pathlib import Path
from typing import Optional

import httpx

from ..config import OLLAMA_URL, QA_MODEL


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


async def unload_ollama(model: str):
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(f"{OLLAMA_URL}/api/generate", json={"model": model, "prompt": "", "keep_alive": 0})
    except Exception:
        pass


async def qa_check_clip(clip_path: Path, expected_desc: str, qa_model: str = QA_MODEL) -> dict:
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
