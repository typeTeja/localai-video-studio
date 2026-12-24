import random
import subprocess
from pathlib import Path
from typing import List, Optional

import edge_tts

from ..config import MUSIC_DIR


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


def pick_music_track(preferred: Optional[str] = None) -> Optional[Path]:
    if preferred:
        p = MUSIC_DIR / Path(preferred).name
        if p.exists():
            return p
    tracks = [p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    return random.choice(tracks) if tracks else None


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


def mux_media_sync(
    video_mp4: Path,
    audio_mp3: Optional[Path],
    ass_path: Optional[Path],
    duration: int,
    out_mp4: Path,
    music_enabled: bool,
    music_track: Optional[str] = None,
):
    inputs = ["-i", str(video_mp4)]
    audio_idx = None
    music_idx = None
    if audio_mp3 and audio_mp3.exists():
        audio_idx = len(inputs) // 2
        inputs += ["-i", str(audio_mp3)]

    custom_music = pick_music_track(music_track) if music_enabled else None
    if music_enabled:
        if custom_music:
            music_idx = len(inputs) // 2
            inputs += ["-stream_loop", "-1", "-i", str(custom_music)]
        else:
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
        enc_cmd = cmd + ["-t", str(duration), "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        res = subprocess.run(enc_cmd, capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            fb_cmd = cmd + ["-t", str(duration), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
            return subprocess.run(fb_cmd, capture_output=True, text=True, timeout=120)
        return res
    else:
        cmd += ["-t", str(duration), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=90)
