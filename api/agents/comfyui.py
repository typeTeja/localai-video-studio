import asyncio
import json
import random
from pathlib import Path
from typing import Optional

import httpx

from ..config import COMFYUI_URL


async def comfyui_ping() -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{COMFYUI_URL}/system_stats")
            return r.status_code == 200
    except Exception:
        return False


async def comfyui_gpu_stats() -> Optional[dict]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{COMFYUI_URL}/system_stats")
            if r.status_code != 200:
                return None
            devices = r.json().get("devices", [])
            if not devices:
                return None
            d = devices[0]
            return {
                "name": d.get("name", "GPU"),
                "vram_total_mb": round(d.get("vram_total", 0) / (1024 * 1024)),
                "vram_free_mb": round(d.get("vram_free", 0) / (1024 * 1024)),
            }
    except Exception:
        return None


async def free_comfyui():
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(f"{COMFYUI_URL}/free", json={"unload_models": True, "free_memory": True})
    except Exception:
        pass


async def generate_image_flux2(prompt: str, out_path: Path, width: int = 512, height: int = 768, seed: Optional[int] = None):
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
                for node_out in entry.get("outputs", {}).values():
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


async def animate_image_ltx2b(
    image_path: Path,
    motion_prompt: str,
    out_mp4: Path,
    width: int = 512,
    height: int = 768,
    frames: int = 49,
    fps: int = 24,
    strength: float = 0.72,
    seed: Optional[int] = None,
):
    if seed is None:
        seed = random.randint(1, 2**31 - 1)
    w = max(256, (width // 32) * 32)
    h = max(256, (height // 32) * 32)
    length = max(25, ((frames - 1) // 8) * 8 + 1)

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
            "7": {"class_type": "LTXVConditioning", "inputs": {"positive": ["6", 0], "negative": ["6", 1], "frame_rate": float(fps)}},
            "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
            "9": {"class_type": "LTXVScheduler", "inputs": {"steps": 20, "max_shift": 2.05, "base_shift": 0.95, "stretch": True, "terminal": 0.1, "latent": ["6", 2]}},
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
                for node_out in entry.get("outputs", {}).values():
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
