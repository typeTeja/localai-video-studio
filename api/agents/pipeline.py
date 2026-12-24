import asyncio
import math
import shutil
from pathlib import Path
from typing import AsyncGenerator, Dict, List, Optional

from google.adk.agents import BaseAgent, SequentialAgent
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ConfigDict

from .. import db, queue_manager, storage
from ..config import DEFAULT_VIDEO_ENGINE, DEFAULT_VOICE, JOBS_DIR, OUTPUTS_DIR, QA_MODEL
from .codegen import (
    build_comfy_story_html,
    build_fallback_html,
    generate_custom_hyperframes_html,
    generate_custom_threejs_html,
    is_remote_ollama,
    ollama_chat,
    ollama_embed,
    run_render_sync,
)
from .comfyui import animate_clip, free_comfyui, generate_image_flux2, wan22_available
from .media import (
    build_ass_captions,
    concat_clips_sync,
    mux_media_sync,
    synthesize_beats_audio,
)
from .qa_critic import extract_json, qa_check_clip, unload_ollama_if_local


def _event(author: str, text: str) -> Event:
    return Event(
        author=author,
        content=types.Content(role="model", parts=[types.Part(text=text)]),
        actions=EventActions(),
    )


async def _generate_storyboard(prompt: str, preset: str, model: str, duration: int, title_hint: Optional[str], character: Optional[str]) -> dict:
    num_beats = max(4, min(10, math.ceil(duration / 2.6))) if preset in ("comfyui-video", "comfyui-story") else 4
    char_rule = f"\nCONSISTENT MAIN CHARACTER (include this exact description in EVERY beat's image_prompt): {character}\n" if character else ""
    system_msg = (
        "You are a kids video scriptwriter and visual director. Return ONLY valid JSON with no extra text. Schema:\n"
        "{\n"
        '  "title": "Short punchy title (max 6 words)",\n'
        '  "youtube_title": "Catchy YouTube Shorts title with emoji (max 65 chars)",\n'
        '  "youtube_description": "2-sentence kid-friendly description with 3 hashtags",\n'
        '  "youtube_tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],\n'
        '  "accent": "#f97316",\n'
        '  "bg": "#0b0a0a",\n'
        '  "beats": [\n'
        '    {"heading": "2-4 words", "caption": "Natural spoken narration sentence (6-9 words)", "color": "#f97316", '
        '"image_prompt": "Rich vivid visual description (style, exact character look, lighting, colors, composition)", '
        '"motion_prompt": "ONE simple gentle motion only (e.g. gentle smile and blink, slow camera push-in, leaves sway softly)"}\n'
        "  ]\n"
        "}\n"
        f"{char_rule}"
        f"Create exactly {num_beats} beats for a ~{duration}-second {preset} video. "
        "Keep each beat's spoken caption concise (6-9 words) so total spoken narration fits naturally. "
        "Keep the main character's appearance 100% consistent in every image_prompt."
    )
    user_msg = f"Topic: {prompt}" + (f"\nPreferred title: {title_hint}" if title_hint else "")
    content = await ollama_chat(
        model,
        [{"role": "system", "content": system_msg}, {"role": "user", "content": user_msg}],
        fmt="json",
        temperature=0.55,
        timeout=240.0,
        num_ctx=8192 if len(prompt) > 1500 else None,
    )
    data = extract_json(content) or {}
    if not data.get("beats") or not isinstance(data["beats"], list):
        data = {
            "title": title_hint or prompt[:40],
            "accent": "#f97316",
            "bg": "#0b0a0a",
            "beats": [
                {"heading": f"Scene {i + 1}", "caption": prompt[:60], "color": "#f97316", "image_prompt": prompt[:400], "motion_prompt": "Slow gentle camera push-in"}
                for i in range(num_beats)
            ],
        }
    return data


class DirectorAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        queue_manager.set_progress(jid, 5, "Writing storyboard on 244 Brain GPU", status="generating")
        db.append_log(jid, f"[ADK DirectorAgent · 244 Brain] Prompt: {job['prompt']}")

        sb_task = asyncio.create_task(
            _generate_storyboard(job["prompt"], job["preset"], job["model"], job["duration"], job.get("title"), job.get("character"))
        )
        emb_task = asyncio.create_task(ollama_embed(f"{job.get('title') or ''} {job['prompt']}"))
        sb, vec = await asyncio.gather(sb_task, emb_task)

        beats = sb.get("beats", [])
        upd: dict = {"storyboard": sb}
        if vec:
            upd["embedding"] = vec
        db.update_job(jid, **upd)
        for i, b in enumerate(beats):
            db.upsert_beat(
                jid, i,
                heading=b.get("heading", ""),
                caption=b.get("caption", ""),
                image_prompt=b.get("image_prompt", ""),
                motion_prompt=b.get("motion_prompt", ""),
            )
            db.append_log(jid, f"Beat {i + 1} [{b.get('heading', '')}]: {b.get('caption', '')}")
        st["beats"] = beats
        st["storyboard"] = sb
        await unload_ollama_if_local(job["model"])
        queue_manager.set_progress(jid, 14, f"Storyboard ready ({len(beats)} beats)")
        yield _event(self.name, f"Storyboard ready ({len(beats)} beats)")


class VoiceAndTimingAgent(BaseAgent):
    """Audio-First stage: synthesize per-beat voiceover BEFORE rendering video so beat frame counts match narration 1:1!"""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        job_dir = JOBS_DIR / jid
        job_dir.mkdir(parents=True, exist_ok=True)
        beats = st.get("beats", [])
        n = max(1, len(beats))

        if job.get("voice", True):
            voice_name = job.get("voice_name") or DEFAULT_VOICE
            queue_manager.set_progress(jid, 18, f"Synthesizing audio-first narration ({voice_name})")
            db.append_log(jid, f"[ADK VoiceTimingAgent] Synthesizing per-beat narration ({voice_name})...")
            try:
                audio_mp3, words, beat_durs = await synthesize_beats_audio(beats, job_dir, voice_name, float(job["duration"]))
                total_dur = round(sum(beat_durs), 2)
                st["audio_mp3"] = str(audio_mp3)
                st["words"] = words
                st["beat_durations"] = beat_durs
                st["effective_duration"] = total_dur
                for i, d in enumerate(beat_durs):
                    db.upsert_beat(jid, i, duration_sec=d)
                if job.get("captions", True) and words:
                    ass_path = job_dir / "captions.ass"
                    build_ass_captions(words, job["width"], job["height"], ass_path, chunk_size=3)
                    st["ass_path"] = str(ass_path)
                db.append_log(jid, f"[ADK VoiceTimingAgent] Exact beat timings: {beat_durs} (total {total_dur}s, {len(words)} words)")
                queue_manager.set_progress(jid, 24, f"Voiceover synced ({total_dur}s)")
                yield _event(self.name, f"Audio timings ready ({total_dur}s)")
                return
            except Exception as exc:
                db.append_log(jid, f"[ADK VoiceTimingAgent] TTS fallback to uniform timing: {str(exc)[:140]}")

        uniform = round(float(job["duration"]) / n, 2)
        st["audio_mp3"] = None
        st["ass_path"] = None
        st["beat_durations"] = [uniform] * n
        st["effective_duration"] = float(job["duration"])
        yield _event(self.name, "Uniform timings ready")


class KeyframeAndRenderAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        job_dir = JOBS_DIR / jid
        out_mp4 = OUTPUTS_DIR / f"{jid}.mp4"
        beats = st.get("beats", [])
        sb = st.get("storyboard", {})
        beat_durs: List[float] = st.get("beat_durations") or []
        eff_dur = float(st.get("effective_duration") or job["duration"])

        if job["preset"] == "comfyui-video":
            # Keyframe aspect matches requested output orientation
            if job["height"] > job["width"]:
                img_w, img_h = 512, 768
            elif job["width"] > job["height"]:
                img_w, img_h = 768, 512
            else:
                img_w, img_h = 640, 640
            char_prefix = f"{job['character'].strip()}. " if job.get("character") else ""
            img_paths: List[str] = []
            for idx, beat in enumerate(beats):
                pct = 26 + int((idx / max(1, len(beats))) * 18)
                queue_manager.set_progress(jid, pct, f"Flux.2 keyframe {idx + 1}/{len(beats)} on 246 GPU")
                base_ip = beat.get("image_prompt") or f"{job['prompt']}, {beat.get('caption', '')}"
                img_prompt = char_prefix + base_ip if (char_prefix and job["character"].strip().lower() not in base_ip.lower()) else base_ip
                ip = job_dir / f"beat_{idx}.png"
                db.append_log(jid, f"[ADK KeyframeAgent · 246 GPU] Flux.2 keyframe {idx + 1}/{len(beats)} ({img_w}x{img_h})...")
                await generate_image_flux2(img_prompt, ip, width=img_w, height=img_h)
                beat_out = OUTPUTS_DIR / f"{jid}_beat_{idx}.png"
                shutil.copyfile(ip, beat_out)
                db.upsert_beat(jid, idx, image_file=beat_out.name)
                img_paths.append(str(ip))
            if img_paths:
                thumb_out = OUTPUTS_DIR / f"{jid}_thumb.png"
                shutil.copyfile(img_paths[0], thumb_out)
                db.update_job(jid, thumbnail_url=f"/outputs/{thumb_out.name}")
            await free_comfyui()
            st["img_paths"] = img_paths
            st["img_w"] = img_w
            st["img_h"] = img_h
            st["clip_paths"] = [str(job_dir / f"clip_{i}.mp4") for i in range(len(beats))]
            queue_manager.set_progress(jid, 45, "All keyframes ready — starting I2V animation")
            yield _event(self.name, "Flux.2 keyframes ready")

        elif job["preset"] == "comfyui-story":
            img_w, img_h = (576, 1024) if job["height"] >= job["width"] else (1024, 576)
            char_prefix = f"{job['character'].strip()}. " if job.get("character") else ""
            img_names: List[str] = []
            for idx, beat in enumerate(beats):
                pct = 26 + int((idx / max(1, len(beats))) * 34)
                queue_manager.set_progress(jid, pct, f"Flux.2 scene {idx + 1}/{len(beats)} on 246 GPU")
                base_ip = beat.get("image_prompt") or job["prompt"]
                img_prompt = char_prefix + base_ip if (char_prefix and job["character"].strip().lower() not in base_ip.lower()) else base_ip
                ip = job_dir / f"beat_{idx}.png"
                db.append_log(jid, f"[ADK KeyframeAgent · 246 GPU] Flux.2 image {idx + 1}/{len(beats)}...")
                await generate_image_flux2(img_prompt, ip, width=img_w, height=img_h)
                beat_out = OUTPUTS_DIR / f"{jid}_beat_{idx}.png"
                shutil.copyfile(ip, beat_out)
                db.upsert_beat(jid, idx, image_file=beat_out.name)
                img_names.append(ip.name)
            if img_names:
                thumb_out = OUTPUTS_DIR / f"{jid}_thumb.png"
                shutil.copyfile(job_dir / img_names[0], thumb_out)
                db.update_job(jid, thumbnail_url=f"/outputs/{thumb_out.name}")
            await free_comfyui()
            html_path = job_dir / "scene.html"
            html_path.write_text(build_comfy_story_html(sb, img_names, job["width"], job["height"], eff_dur, beat_durs))
            queue_manager.set_progress(jid, 65, f"Rendering {job['width']}x{job['height']} story video", status="rendering")
            db.append_log(jid, f"[ADK RenderAgent] Rendering slideshow {job['width']}x{job['height']} ({eff_dur}s)...")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], eff_dur)
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-400:] or "render.mjs failed")
            yield _event(self.name, "Slideshow rendered")

        elif job["preset"] in ("zach-d-films", "hyperframes"):
            is_3d = job["preset"] == "zach-d-films"
            gen_fn = generate_custom_threejs_html if is_3d else generate_custom_hyperframes_html
            html_path = job_dir / "scene.html"
            prev_err, prev_code = None, None
            ok = False
            for attempt in range(1, 4):
                queue_manager.set_progress(jid, 30 + attempt * 12, f"Generating {job['preset']} code ({attempt}/3) on 244")
                db.append_log(jid, f"[ADK CodegenAgent · 244 Brain] Attempt {attempt}/3 ({job['preset']})...")
                code = await gen_fn(job["prompt"], sb, job["width"], job["height"], eff_dur, job["model"], prev_err, prev_code)
                html_path.write_text(code)
                if attempt == 1:
                    await unload_ollama_if_local(job["model"])
                queue_manager.set_progress(jid, 55 + attempt * 8, f"Rendering {job['preset']} frames ({attempt}/3)", status="rendering")
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], eff_dur)
                if res.returncode == 0:
                    ok = True
                    break
                prev_err = (res.stderr or res.stdout or "JS error")[-600:]
                prev_code = code
                db.append_log(jid, f"Attempt {attempt} failed: {prev_err.splitlines()[-1][:140]}")
                db.update_job(jid, status="generating")
            if not ok:
                db.append_log(jid, "Using safe fallback template.")
                html_path.write_text(build_fallback_html(job["preset"], sb, job["width"], job["height"], eff_dur))
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], eff_dur)
                if res.returncode != 0:
                    raise RuntimeError(res.stderr[-400:] or "Fallback render failed")
            yield _event(self.name, "Custom scene rendered")

        else:
            html_path = job_dir / "scene.html"
            html_path.write_text(build_fallback_html(job["preset"], sb, job["width"], job["height"], eff_dur))
            queue_manager.set_progress(jid, 55, "Rendering Remotion cards", status="rendering")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], eff_dur)
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-400:] or "render.mjs failed")
            yield _event(self.name, "Storyboard cards rendered")


class PipelinedAnimateQAAgent(BaseAgent):
    """3-Server Pipelined Execution:
    While 246 (RTX 3050) animates Clip i with Wan 2.2 / LTX-Video,
    244 (GTX 1660 SUPER) simultaneously inspects Clip i-1 with gemma4:e2b Vision QA!"""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        if job["preset"] != "comfyui-video":
            yield _event(self.name, "Skipped (not comfyui-video)")
            return

        beats = st["beats"]
        img_paths = st["img_paths"]
        clip_paths = st["clip_paths"]
        beat_durs: List[float] = st.get("beat_durations") or []
        img_w, img_h = st["img_w"], st["img_h"]
        req_engine = job.get("engine") or DEFAULT_VIDEO_ENGINE
        use_wan = req_engine == "wan22" and await wan22_available()
        engine_used = "wan22" if use_wan else "ltx2b"
        engine_label = "Wan 2.2 5B" if use_wan else "LTX-Video 2B"
        if req_engine == "wan22" and not use_wan:
            db.append_log(jid, "[ADK AnimateAgent] Wan 2.2 weights still downloading — falling back to LTX-Video 2B for this job.")

        qa_enabled = bool(job.get("qa_check", True))
        remote_qa = is_remote_ollama()
        qa_tasks: Dict[int, asyncio.Task] = {}

        queue_manager.set_progress(jid, 46, f"Animating {len(beats)} clips ({engine_label})", status="rendering")

        for idx, beat in enumerate(beats):
            dur_i = beat_durs[idx] if idx < len(beat_durs) else max(2.0, job["duration"] / max(1, len(beats)))
            # Add +0.25s buffer so xfade transitions keep full audio length
            frames_i = max(25, min(57, int(round((dur_i + 0.25) * job["fps"]))))
            pct = 46 + int((idx / max(1, len(beats))) * 32)
            queue_manager.set_progress(jid, pct, f"{engine_label} clip {idx + 1}/{len(beats)} ({frames_i}f)")
            mp = beat.get("motion_prompt") or "Slow gentle camera push-in, subtle natural movement"
            db.append_log(jid, f"[ADK AnimateAgent · 246 GPU] {engine_label} clip {idx + 1}/{len(beats)} ({frames_i}f for {dur_i}s beat)...")

            await animate_clip(engine_used, Path(img_paths[idx]), mp, Path(clip_paths[idx]), img_w, img_h, frames_i, job["fps"], is_retry=False)
            db.upsert_beat(jid, idx, clip_file=Path(clip_paths[idx]).name, attempts=1)

            # Fire Vision QA immediately in background on 244 while 246 starts animating Clip idx+1!
            if qa_enabled and remote_qa:
                expected = f"{job.get('character') or ''} {beat.get('caption', '')}".strip()
                qa_tasks[idx] = asyncio.create_task(qa_check_clip(Path(clip_paths[idx]), expected, qa_model=QA_MODEL))

        await free_comfyui()

        failed: List[int] = []
        if qa_enabled:
            queue_manager.set_progress(jid, 80, "Collecting 244 Vision QA verdicts")
            for idx, beat in enumerate(beats):
                if idx in qa_tasks:
                    verdict = await qa_tasks[idx]
                else:
                    expected = f"{job.get('character') or ''} {beat.get('caption', '')}".strip()
                    verdict = await qa_check_clip(Path(clip_paths[idx]), expected, qa_model=QA_MODEL)
                db.upsert_beat(jid, idx, qa_pass=verdict["pass"], qa_reason=verdict["reason"])
                if verdict["pass"]:
                    db.append_log(jid, f"[ADK VisionQA · 244 GPU] PASS clip {idx + 1}: {verdict['reason']}")
                else:
                    db.append_log(jid, f"[ADK VisionQA · 244 GPU] FAIL clip {idx + 1}: {verdict['reason']} -> auto-retry")
                    failed.append(idx)
            await unload_ollama_if_local(QA_MODEL)

        if failed:
            for r_i, idx in enumerate(failed):
                dur_i = beat_durs[idx] if idx < len(beat_durs) else 2.4
                frames_i = max(25, min(57, int(round((dur_i + 0.25) * job["fps"]))))
                queue_manager.set_progress(jid, 82 + int((r_i / len(failed)) * 6), f"Retrying QA-failed clip {idx + 1}")
                safe_mp = "Very gentle slow camera push-in, subtle natural movement, keep subject face and body completely stable"
                db.append_log(jid, f"[ADK AnimateAgent · 246 GPU] Retrying clip {idx + 1} with stabilized motion...")
                await animate_clip(engine_used, Path(img_paths[idx]), safe_mp, Path(clip_paths[idx]), img_w, img_h, frames_i, job["fps"], is_retry=True)
                verdict2 = await qa_check_clip(Path(clip_paths[idx]), beats[idx].get("caption", ""), qa_model=QA_MODEL)
                db.upsert_beat(jid, idx, attempts=2, qa_pass=verdict2["pass"], qa_reason=f"Retry: {verdict2['reason']}")
            await free_comfyui()

        yield _event(self.name, f"Animated {len(beats)} clips ({len(failed)} retried)")


class EditorAndArchiveAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        job_dir = JOBS_DIR / jid
        out_mp4 = OUTPUTS_DIR / f"{jid}.mp4"
        eff_dur = float(st.get("effective_duration") or job["duration"])

        if job["preset"] == "comfyui-video":
            clip_paths = [Path(p) for p in st["clip_paths"]]
            queue_manager.set_progress(jid, 89, f"Mastering {job['width']}x{job['height']} with xfade transitions")
            db.append_log(jid, f"[ADK EditorAgent] Mastering & xfade stitching to {job['width']}x{job['height']}...")
            res = await asyncio.to_thread(concat_clips_sync, clip_paths, out_mp4, job["width"], job["height"], job["fps"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-400:] or "Clip concat failed")

        audio_mp3 = Path(st["audio_mp3"]) if st.get("audio_mp3") else None
        ass_path = Path(st["ass_path"]) if st.get("ass_path") else None
        music_on = bool(job.get("music", True))

        if audio_mp3 or ass_path or music_on:
            muxed = OUTPUTS_DIR / f"{jid}_final.mp4"
            queue_manager.set_progress(jid, 94, "Mixing voiceover, synced captions & music (NVENC)")
            db.append_log(jid, f"[ADK EditorAgent] Mixing final MP4 (voice={'on' if audio_mp3 else 'off'}, captions={'on' if ass_path else 'off'}, music={'on' if music_on else 'off'})...")
            res = await asyncio.to_thread(mux_media_sync, out_mp4, audio_mp3, ass_path, eff_dur, muxed, music_on, job.get("music_track"))
            if res.returncode == 0 and muxed.exists():
                muxed.replace(out_mp4)
            else:
                db.append_log(jid, f"Mix warning: {res.stderr[-160:]}")

        size_bytes = out_mp4.stat().st_size if out_mp4.exists() else 0
        s3_vkey, s3_tkey = None, None
        if storage.s3_enabled():
            queue_manager.set_progress(jid, 98, "Archiving master MP4 & assets to SeaweedFS S3 (245)")
            try:
                s3_vkey = storage.upload_file(out_mp4, f"jobs/{jid}/final.mp4", "video/mp4")
                thumb_p = OUTPUTS_DIR / f"{jid}_thumb.png"
                if thumb_p.exists():
                    s3_tkey = storage.upload_file(thumb_p, f"jobs/{jid}/thumbnail.png", "image/png")
                for bp in sorted(OUTPUTS_DIR.glob(f"{jid}_beat_*.png")):
                    idx_name = bp.name.split("_beat_", 1)[-1]
                    storage.upload_file(bp, f"jobs/{jid}/beats/beat_{idx_name}", "image/png")
                if audio_mp3 and audio_mp3.exists():
                    storage.upload_file(audio_mp3, f"jobs/{jid}/audio/voiceover.mp3", "audio/mpeg")
                db.append_log(jid, f"[S3 · 245] Archived master assets to s3://video-studio/jobs/{jid}/")
            except Exception as s3_exc:
                db.append_log(jid, f"[S3] Upload warning: {str(s3_exc)[:140]}")

        db.update_job(
            jid,
            status="done",
            progress=100,
            stage="Ready",
            duration=int(round(eff_dur)),
            output_file=out_mp4.name,
            output_url=f"/outputs/{out_mp4.name}",
            s3_video_key=s3_vkey,
            s3_thumb_key=s3_tkey,
            size_bytes=size_bytes,
        )
        queue_manager.set_progress(jid, 100, "Ready", status="done")
        db.append_log(jid, f"[ADK EditorAgent] Done! {out_mp4.name} ({size_bytes} bytes, {eff_dur}s)")
        yield _event(self.name, "Pipeline complete")


def build_pipeline() -> SequentialAgent:
    return SequentialAgent(
        name="VideoStudioPipelineV5",
        sub_agents=[
            DirectorAgent(name="DirectorAgent"),
            VoiceAndTimingAgent(name="VoiceAndTimingAgent"),
            KeyframeAndRenderAgent(name="KeyframeAndRenderAgent"),
            PipelinedAnimateQAAgent(name="PipelinedAnimateQAAgent"),
            EditorAndArchiveAgent(name="EditorAndArchiveAgent"),
        ],
    )


async def run_job_pipeline(job_id: str):
    try:
        session_service = InMemorySessionService()
        session = await session_service.create_session(
            app_name="localai_video_studio",
            user_id="studio",
            state={"job_id": job_id},
        )
        runner = Runner(agent=build_pipeline(), app_name="localai_video_studio", session_service=session_service)
        async for _ in runner.run_async(
            user_id="studio",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=f"Generate video job {job_id}")]),
        ):
            pass
    except Exception as exc:
        db.update_job(job_id, status="failed", stage="Failed", error=str(exc))
        db.append_log(job_id, f"FAILED: {exc}")


async def retry_single_beat(job_id: str, beat_index: int, image_prompt: Optional[str], motion_prompt: Optional[str]):
    job = db.get_job(job_id)
    if not job:
        raise RuntimeError("Job not found")
    beats = job.get("beats") or []
    target = next((b for b in beats if b["beat_index"] == beat_index), None)
    if not target:
        raise RuntimeError("Beat not found")

    job_dir = JOBS_DIR / job_id
    out_mp4 = OUTPUTS_DIR / f"{job_id}.mp4"
    new_ip = image_prompt or target.get("image_prompt") or job["prompt"]
    new_mp = motion_prompt or target.get("motion_prompt") or "Slow gentle camera push-in"
    img_w, img_h = (512, 768) if job["height"] >= job["width"] else (768, 512)
    dur_i = float(target.get("duration_sec") or max(2.0, job["duration"] / max(1, len(beats))))
    clip_frames = max(25, min(57, int(round((dur_i + 0.25) * job["fps"]))))
    engine_used = job.get("engine") or DEFAULT_VIDEO_ENGINE

    queue_manager.set_progress(job_id, 50, f"Retrying beat {beat_index + 1}", status="rendering")
    db.append_log(job_id, f"[BeatRetry] Regenerating beat {beat_index + 1} ({engine_used})...")
    ip_path = job_dir / f"beat_{beat_index}.png"
    cp_path = job_dir / f"clip_{beat_index}.mp4"

    if image_prompt:
        await generate_image_flux2(new_ip, ip_path, width=img_w, height=img_h)
        beat_out = OUTPUTS_DIR / f"{job_id}_beat_{beat_index}.png"
        shutil.copyfile(ip_path, beat_out)
        await free_comfyui()
        db.upsert_beat(job_id, beat_index, image_prompt=new_ip, image_file=beat_out.name)
        if storage.s3_enabled():
            storage.upload_file(beat_out, f"jobs/{job_id}/beats/beat_{beat_index}.png", "image/png")

    await animate_clip(engine_used, ip_path, new_mp, cp_path, img_w, img_h, clip_frames, job["fps"], is_retry=True)
    await free_comfyui()
    db.upsert_beat(job_id, beat_index, motion_prompt=new_mp, clip_file=cp_path.name, attempts=(target.get("attempts") or 0) + 1)

    if job.get("qa_check", True):
        verdict = await qa_check_clip(cp_path, target.get("caption") or new_ip, qa_model=QA_MODEL)
        db.upsert_beat(job_id, beat_index, qa_pass=verdict["pass"], qa_reason=verdict["reason"])
        db.append_log(job_id, f"[BeatRetry QA] {'PASS' if verdict['pass'] else 'FAIL'}: {verdict['reason']}")
        await unload_ollama_if_local(QA_MODEL)

    all_clips = [job_dir / f"clip_{b['beat_index']}.mp4" for b in sorted(beats, key=lambda x: x["beat_index"])]
    res = await asyncio.to_thread(concat_clips_sync, all_clips, out_mp4, job["width"], job["height"], job["fps"])
    if res.returncode != 0:
        raise RuntimeError(res.stderr[-400:] or "Re-stitch failed")

    audio_mp3 = job_dir / "voiceover.mp3"
    ass_path = job_dir / "captions.ass"
    muxed = OUTPUTS_DIR / f"{job_id}_retry.mp4"
    res = await asyncio.to_thread(
        mux_media_sync,
        out_mp4,
        audio_mp3 if (job.get("voice", True) and audio_mp3.exists()) else None,
        ass_path if (job.get("captions", True) and ass_path.exists()) else None,
        float(job["duration"]),
        muxed,
        bool(job.get("music", True)),
        job.get("music_track"),
    )
    if res.returncode == 0 and muxed.exists():
        muxed.replace(out_mp4)
    size_bytes = out_mp4.stat().st_size if out_mp4.exists() else 0
    if storage.s3_enabled():
        storage.upload_file(out_mp4, f"jobs/{job_id}/final.mp4", "video/mp4")
    db.update_job(job_id, status="done", progress=100, stage="Ready", size_bytes=size_bytes)
    queue_manager.set_progress(job_id, 100, "Ready", status="done")
    db.append_log(job_id, f"[BeatRetry] Re-mastered & uploaded final MP4 ({size_bytes} bytes).")
