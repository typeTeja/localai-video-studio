import os
from pathlib import Path
from typing import Dict

BASE_DIR = Path.home() / "video-studio"
JOBS_DIR = BASE_DIR / "jobs"
OUTPUTS_DIR = BASE_DIR / "outputs"
API_DIR = BASE_DIR / "api"
SHARED_DIR = BASE_DIR / "shared"
MUSIC_DIR = BASE_DIR / "music"
LEGACY_STATE_FILE = BASE_DIR / "jobs_state.json"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_FALLBACK_URL = os.environ.get("OLLAMA_FALLBACK_URL", "http://127.0.0.1:11434").rstrip("/")
COMFYUI_URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")

DEFAULT_MODEL = os.environ.get("DEFAULT_OLLAMA_MODEL", "qwen2.5-coder:7b")
QA_MODEL = os.environ.get("QA_MODEL", "gemma4:e2b")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text:latest")
DEFAULT_VOICE = os.environ.get("DEFAULT_TTS_VOICE", "en-US-AvaNeural")
DEFAULT_VIDEO_ENGINE = os.environ.get("DEFAULT_VIDEO_ENGINE", "wan22")

DATABASE_URL = os.environ.get("DATABASE_URL", "")
REDIS_URL = os.environ.get("REDIS_URL", "")

S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "").rstrip("/")
S3_BUCKET = os.environ.get("S3_BUCKET", "video-studio")
S3_ACCESS_KEY = os.environ.get("S3_ACCESS_KEY", "")
S3_SECRET_KEY = os.environ.get("S3_SECRET_KEY", "")
S3_VERIFY_SSL = os.environ.get("S3_VERIFY_SSL", "true").lower() not in ("0", "false", "no")

for d in (JOBS_DIR, OUTPUTS_DIR, API_DIR, MUSIC_DIR):
    d.mkdir(parents=True, exist_ok=True)

VIDEO_ENGINES = [
    {
        "id": "wan22",
        "label": "Wan 2.2 TI2V-5B (High Quality)",
        "description": "Best character stability, anatomy & smooth motion (FP8 quantized on RTX 3050).",
    },
    {
        "id": "ltx2b",
        "label": "LTX-Video 2B (Fast Draft)",
        "description": "Rapid ~25s/clip animation for quick storyboarding and drafts.",
    },
]

PRESETS: Dict[str, dict] = {
    "comfyui-video": {
        "name": "AI Real Motion Video (Flux.2 + Wan 2.2 / LTX)",
        "description": "Audio-synced Flux.2 keyframes animated with Wan 2.2 5B or LTX-Video 2B + parallel 244 Vision QA + 1080p mastering.",
        "width": 1080,
        "height": 1920,
        "fps": 24,
        "duration": 15,
        "default_model": DEFAULT_MODEL,
        "default_engine": DEFAULT_VIDEO_ENGINE,
    },
    "comfyui-story": {
        "name": "AI Animated Story (ComfyUI Flux.2)",
        "description": "Unique Flux.2 scene image per beat with Ken Burns motion, crossfades, voiceover & synced captions. Fast!",
        "width": 1080,
        "height": 1920,
        "fps": 24,
        "duration": 15,
        "default_model": DEFAULT_MODEL,
        "default_engine": "none",
    },
    "zach-d-films": {
        "name": "Zack D. Films 3D Explainer (Custom AI 3D)",
        "description": "9:16 custom Three.js 3D scene written by Ollama per prompt (with 3-try auto-fix) + voiceover & captions.",
        "width": 720,
        "height": 1280,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
        "default_engine": "none",
    },
    "hyperframes": {
        "name": "HyperFrames Motion Graphics (Custom AI HTML)",
        "description": "16:9 custom HTML/CSS/SVG/JS animated explainer written by Ollama (with 3-try auto-fix) + voiceover.",
        "width": 1280,
        "height": 720,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
        "default_engine": "none",
    },
    "remotion": {
        "name": "Remotion Storyboard Video",
        "description": "16:9 clean card-based storyboard video with voiceover, synced captions & music.",
        "width": 1280,
        "height": 720,
        "fps": 24,
        "duration": 12,
        "default_model": DEFAULT_MODEL,
        "default_engine": "none",
    },
}

VOICES = [
    {"id": "en-US-AvaNeural", "label": "Ava (US Female · Storyteller)"},
    {"id": "en-US-AriaNeural", "label": "Aria (US Female · Bright Kids)"},
    {"id": "en-US-AndrewNeural", "label": "Andrew (US Male · Warm)"},
    {"id": "en-US-BrianNeural", "label": "Brian (US Male · Narrator)"},
    {"id": "en-GB-SoniaNeural", "label": "Sonia (UK Female)"},
    {"id": "en-IN-NeerjaNeural", "label": "Neerja (Indian Female)"},
    {"id": "en-IN-PrabhatNeural", "label": "Prabhat (Indian Male)"},
]
