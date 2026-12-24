import random
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

import edge_tts

from ..config import MUSIC_DIR


def format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_captions(words: List[dict], width: int, height: int, out_ass: Path, chunk_size: int = 3):
    font_size = max(38, int(min(width, height) * 0.072))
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


def probe_audio_duration(path: Path) -> float:
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            return max(0.5, float(res.stdout.strip()))
    except Exception:
        pass
    return 2.5


async def synthesize_beats_audio(
    beats: List[dict],
    job_dir: Path,
    voice_name: str,
    fallback_total_duration: float,
) -> Tuple[Path, List[dict], List[float]]:
    """Audio-First TTS: Synthesize each beat individually so we know exact per-beat spoken durations
    BEFORE rendering video frames, and stitch them with a natural 0.18s pause into voiceover.mp3!"""
    beat_mp3s: List[Path] = []
    all_words: List[dict] = []
    beat_durations: List[float] = []
    cursor = 0.0
    pause_sec = 0.18
    n = max(1, len(beats))
    min_per_beat = max(1.8, (fallback_total_duration / n) * 0.72)

    for idx, beat in enumerate(beats):
        line = (beat.get("caption") or beat.get("heading") or f"Scene {idx + 1}").strip()
        bmp3 = job_dir / f"vo_beat_{idx}.mp3"
        comm = edge_tts.Communicate(line, voice_name, boundary="WordBoundary")
        audio_chunks: List[bytes] = []
        b_words: List[dict] = []
        async for event in comm.stream():
            etype = event.get("type")
            if etype == "audio":
                audio_chunks.append(event["data"])
            elif etype == "WordBoundary":
                st = event["offset"] / 1e7
                du = event["duration"] / 1e7
                b_words.append({"word": event["text"], "start": round(cursor + st, 3), "end": round(cursor + st + du, 3)})
        bmp3.write_bytes(b"".join(audio_chunks))
        raw_dur = probe_audio_duration(bmp3)
        slot_dur = round(max(min_per_beat, raw_dur + pause_sec), 2)
        pad_dur = max(0.05, slot_dur - raw_dur)

        # Pad beat audio to exact slot_dur so concatenated voiceover matches video beat cuts 1:1
        padded_wav = job_dir / f"vo_beat_{idx}_pad.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(bmp3), "-af", f"apad=pad_dur={pad_dur:.3f}", "-t", f"{slot_dur:.3f}", "-ar", "44100", "-ac", "1", str(padded_wav)],
            capture_output=True, text=True, timeout=20,
        )
        beat_mp3s.append(padded_wav if padded_wav.exists() else bmp3)
        all_words.extend(b_words)
        beat_durations.append(slot_dur)
        cursor += slot_dur

    out_mp3 = job_dir / "voiceover.mp3"
    concat_list = job_dir / "vo_concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in beat_mp3s) + "\n")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c:a", "libmp3lame", "-b:a", "160k", str(out_mp3)],
        capture_output=True, text=True, timeout=30,
    )
    concat_list.unlink(missing_ok=True)
    for p in job_dir.glob("vo_beat_*"):
        p.unlink(missing_ok=True)
    return out_mp3, all_words, beat_durations


def pick_music_track(preferred: Optional[str] = None) -> Optional[Path]:
    if preferred:
        p = MUSIC_DIR / Path(preferred).name
        if p.exists():
            return p
    tracks = [p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    return random.choice(tracks) if tracks else None


def concat_clips_sync(clip_paths: List[Path], out_mp4: Path, width: int, height: int, fps: int, xfade_sec: float = 0.22):
    """Master & stitch AI clips to crisp target resolution (e.g. 1080x1920) with smooth Lanczos + unsharp and xfade transitions."""
    scale_vf = (
        f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},unsharp=5:5:0.45:5:5:0.0,fps={fps},format=yuv420p"
    )

    # Pre-normalize each clip first so xfade / concat is rock-solid
    norm_clips: List[Path] = []
    durations: List[float] = []
    for idx, cp in enumerate(clip_paths):
        np = out_mp4.parent / f"_norm_{out_mp4.stem}_{idx}.mp4"
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", str(cp), "-vf", scale_vf, "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20", str(np)],
            capture_output=True, text=True, timeout=90,
        )
        if r.returncode != 0:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(cp), "-vf", scale_vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(np)],
                capture_output=True, text=True, timeout=90,
            )
        use_p = np if np.exists() else cp
        norm_clips.append(use_p)
        durations.append(probe_audio_duration(use_p))

    try:
        if len(norm_clips) >= 2 and xfade_sec > 0 and all(d > xfade_sec * 2.2 for d in durations):
            inputs: List[str] = []
            for p in norm_clips:
                inputs += ["-i", str(p)]
            fc_parts: List[str] = []
            offset = durations[0] - xfade_sec
            prev_label = "0:v"
            for i in range(1, len(norm_clips)):
                out_lbl = f"v{i}"
                fc_parts.append(f"[{prev_label}][{i}:v]xfade=transition=fade:duration={xfade_sec:.2f}:offset={max(0.1, offset):.3f}[{out_lbl}]")
                prev_label = out_lbl
                if i < len(norm_clips) - 1:
                    offset += durations[i] - xfade_sec
            fc = ";".join(fc_parts)
            res = subprocess.run(
                ["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", f"[{prev_label}]", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)],
                capture_output=True, text=True, timeout=120,
            )
            if res.returncode == 0 and out_mp4.exists():
                return res

        # Fallback: clean concat demuxer on pre-normalized clips
        list_file = out_mp4.parent / f"concat_{out_mp4.stem}.txt"
        list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in norm_clips) + "\n")
        try:
            res = subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c:v", "copy", "-movflags", "+faststart", str(out_mp4)],
                capture_output=True, text=True, timeout=90,
            )
            return res
        finally:
            list_file.unlink(missing_ok=True)
    finally:
        for p in norm_clips:
            if p.name.startswith("_norm_"):
                p.unlink(missing_ok=True)


def mux_media_sync(
    video_mp4: Path,
    audio_mp3: Optional[Path],
    ass_path: Optional[Path],
    duration: float,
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
            pad = f"aevalsrc=0.14*sin(2*PI*220*t)+0.10*sin(2*PI*277.18*t)+0.10*sin(2*PI*329.63*t):s=44100:d={duration:.2f}"
            music_idx = len(inputs) // 2
            inputs += ["-f", "lavfi", "-i", pad]

    cmd = ["ffmpeg", "-y", *inputs]
    filter_parts: List[str] = []
    map_args = ["-map", "0:v:0"]
    fade_st = max(0.5, duration - 1.4)

    if audio_idx is not None and music_idx is not None:
        filter_parts.append(f"[{audio_idx}:a]apad,loudnorm=I=-14:TP=-1.5[vo]")
        filter_parts.append(f"[{music_idx}:a]lowpass=f=900,volume=0.12,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.2f}:d=1.3[bg]")
        filter_parts.append("[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]")
        map_args += ["-map", "[aout]"]
    elif audio_idx is not None:
        filter_parts.append(f"[{audio_idx}:a]apad,loudnorm=I=-14:TP=-1.5[aout]")
        map_args += ["-map", "[aout]"]
    elif music_idx is not None:
        filter_parts.append(f"[{music_idx}:a]lowpass=f=900,volume=0.18,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.2f}:d=1.3[aout]")
        map_args += ["-map", "[aout]"]

    if filter_parts:
        cmd += ["-filter_complex", ";".join(filter_parts)]
    cmd += map_args

    dur_str = f"{duration:.2f}"
    if ass_path and ass_path.exists():
        safe_ass = str(ass_path).replace(":", r"\:")
        cmd += ["-vf", f"ass={safe_ass}"]
        enc_cmd = cmd + ["-t", dur_str, "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        res = subprocess.run(enc_cmd, capture_output=True, text=True, timeout=150)
        if res.returncode != 0:
            fb_cmd = cmd + ["-t", dur_str, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
            return subprocess.run(fb_cmd, capture_output=True, text=True, timeout=150)
        return res
    else:
        cmd += ["-t", dur_str, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=90)
