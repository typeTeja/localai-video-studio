import asyncio
import json
import random
from pathlib import Path
from typing import Optional

import httpx

from ..config import COMFYUI_URL

WAN22_UNET = "Wan2_2-TI2V-5B_fp8_e4m3fn_scaled_KJ.safetensors"
WAN22_CLIP = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
WAN22_VAE = "wan2.2_vae.safetensors"


async def comfyui_ping() -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{COMFYUI_URL}/system_stats")
            return r.status_code == 200
    except Exception:
        return False


async def wan22_available() -> bool:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.get(f"{COMFYUI_URL}/object_info/UNETLoader")
            if r.status_code != 200:
                return False
            names = r.json()["UNETLoader"]["input"]["required"]["unet_name"][0]
            return WAN22_UNET in names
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


async def _wait_and_download_comfy_output(client: httpx.AsyncClient, prompt_id: str, out_path: Path, poll_sec: float = 2.0, max_polls: int = 450):
    for _ in range(max_polls):
        await asyncio.sleep(poll_sec)
        hr = await client.get(f"{COMFYUI_URL}/history/{prompt_id}")
        if hr.status_code != 200:
            continue
        hist = hr.json()
        if prompt_id in hist:
            entry = hist[prompt_id]
            status_info = entry.get("status", {})
            if status_info.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error: {json.dumps(status_info)[:450]}")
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
                    out_path.write_bytes(vr.content)
                    return
    raise RuntimeError(f"ComfyUI timed out waiting for prompt {prompt_id}")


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
        await _wait_and_download_comfy_output(client, r.json()["prompt_id"], out_path, poll_sec=1.5, max_polls=120)


async def animate_image_wan22(
    image_path: Path,
    motion_prompt: str,
    out_mp4: Path,
    width: int = 480,
    height: int = 832,
    frames: int = 49,
    fps: int = 24,
    steps: int = 16,
    seed: Optional[int] = None,
):
    """Wan 2.2 TI2V-5B FP8 Image-to-Video via native ComfyUI Wan22ImageToVideoLatent (step=32 dims, step=4+1 length)."""
    if seed is None:
        seed = random.randint(1, 2**31 - 1)
    # Keep latent dimensions safe for 8 GB RTX 3050 VRAM (480x832 or 832x480 or 640x640, divisible by 32)
    if height > width:
        w, h = 480, 832
    elif width > height:
        w, h = 832, 480
    else:
        w, h = 640, 640
    # Wan 2.2 length = 4*k + 1, capped at 57 frames for 8 GB VRAM safety
    clamped = max(25, min(57, frames))
    length = ((clamped - 1) // 4) * 4 + 1

    async with httpx.AsyncClient(timeout=900.0) as client:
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
            "1": {"class_type": "UNETLoader", "inputs": {"unet_name": WAN22_UNET, "weight_dtype": "fp8_e4m3fn"}},
            "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 5.0}},
            "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": WAN22_CLIP, "type": "wan"}},
            "4": {"class_type": "VAELoader", "inputs": {"vae_name": WAN22_VAE}},
            "5": {"class_type": "LoadImage", "inputs": {"image": uploaded_name}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": motion_prompt, "clip": ["3", 0]}},
            "7": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "blurry, deformed, mutated, ugly, extra limbs, distorted face, static, watermark, text, low quality, flickering",
                    "clip": ["3", 0],
                },
            },
            "8": {
                "class_type": "Wan22ImageToVideoLatent",
                "inputs": {
                    "vae": ["4", 0],
                    "width": w,
                    "height": h,
                    "length": length,
                    "batch_size": 1,
                    "start_image": ["5", 0],
                },
            },
            "9": {
                "class_type": "KSampler",
                "inputs": {
                    "model": ["2", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["8", 0],
                    "seed": seed,
                    "steps": steps,
                    "cfg": 5.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                },
            },
            "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["4", 0]}},
            "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": float(fps)}},
            "12": {"class_type": "SaveVideo", "inputs": {"video": ["11", 0], "filename_prefix": "vs_wan22", "format": "mp4", "codec": "h264"}},
        }

        r = await client.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow})
        if r.status_code != 200:
            raise RuntimeError(f"ComfyUI Wan 2.2 /prompt error {r.status_code}: {r.text[:400]}")
        await _wait_and_download_comfy_output(client, r.json()["prompt_id"], out_mp4, poll_sec=2.5, max_polls=400)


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
    if height > width:
        w, h = 512, 768
    elif width > height:
        w, h = 768, 512
    else:
        w, h = 640, 640
    length = max(25, ((min(65, frames) - 1) // 8) * 8 + 1)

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
        await _wait_and_download_comfy_output(client, r.json()["prompt_id"], out_mp4, poll_sec=2.0, max_polls=300)


async def animate_clip(
    engine: str,
    image_path: Path,
    motion_prompt: str,
    out_mp4: Path,
    width: int,
    height: int,
    frames: int,
    fps: int,
    is_retry: bool = False,
):
    if engine == "wan22" and await wan22_available():
        await animate_image_wan22(
            image_path,
            motion_prompt,
            out_mp4,
            width=width,
            height=height,
            frames=frames,
            fps=fps,
            steps=18 if is_retry else 14,
        )
    else:
        await animate_image_ltx2b(
            image_path,
            motion_prompt,
            out_mp4,
            width=width,
            height=height,
            frames=frames,
            fps=fps,
            strength=0.58 if is_retry else 0.72,
        )
