import asyncio
import json
import math
import shutil
from pathlib import Path
from typing import AsyncGenerator, List, Optional

from google.adk.agents import BaseAgent, LoopAgent, SequentialAgent
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ConfigDict

from .. import db, storage
from ..config import DEFAULT_VOICE, JOBS_DIR, OUTPUTS_DIR, QA_MODEL
from .codegen import (
    build_comfy_story_html,
    build_fallback_html,
    generate_custom_hyperframes_html,
    generate_custom_threejs_html,
    ollama_chat,
    run_render_sync,
)
from .comfyui import animate_image_ltx2b, free_comfyui, generate_image_flux2
from .media import (
    build_ass_captions,
    concat_clips_sync,
    mux_media_sync,
    synthesize_voiceover_with_words,
)
from .qa_critic import extract_json, qa_check_clip, unload_ollama


def _event(author: str, text: str, escalate: bool = False) -> Event:
    return Event(
        author=author,
        content=types.Content(role="model", parts=[types.Part(text=text)]),
        actions=EventActions(escalate=True) if escalate else EventActions(),
    )


async def _generate_storyboard(prompt: str, preset: str, model: str, duration: int, title_hint: Optional[str], character: Optional[str]) -> dict:
    num_beats = max(4, min(10, math.ceil(duration / 2.5))) if preset == "comfyui-video" else 4
    char_rule = f"\nCONSISTENT MAIN CHARACTER (include this exact description in EVERY beat's image_prompt): {character}\n" if character else ""
    system_msg = (
        "You are a video scriptwriter and visual director. Return ONLY valid JSON with no extra text. Schema:\n"
        "{\n"
        '  "title": "Short punchy title (max 6 words)",\n'
        '  "youtube_title": "Catchy YouTube Shorts title with emoji (max 65 chars)",\n'
        '  "youtube_description": "2-sentence kid-friendly description with 3 hashtags",\n'
        '  "youtube_tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],\n'
        '  "accent": "#38bdf8",\n'
        '  "bg": "#0f172a",\n'
        '  "beats": [\n'
        '    {"heading": "2-4 words", "caption": "Short punchy line (max 10 words)", "color": "#38bdf8", '
        '"image_prompt": "Rich vivid visual description", '
        '"motion_prompt": "ONE simple gentle motion only"}\n'
        "  ]\n"
        "}\n"
        f"{char_rule}"
        f"Create exactly {num_beats} beats for a {duration}-second {preset} video. "
        "Keep the main character's appearance 100% consistent in every image_prompt."
    )
    user_msg = f"Topic: {prompt}" + (f"\nPreferred title: {title_hint}" if title_hint else "")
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
                {"heading": f"Scene {i + 1}", "caption": prompt[:60], "color": "#38bdf8", "image_prompt": prompt, "motion_prompt": "Slow gentle camera push-in"}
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
        db.update_job(jid, status="generating")
        db.append_log(jid, f"[ADK DirectorAgent] Prompt: {job['prompt']}")
        db.append_log(jid, f"[ADK DirectorAgent] Generating storyboard with {job['model']}...")
        sb = await _generate_storyboard(job["prompt"], job["preset"], job["model"], job["duration"], job.get("title"), job.get("character"))
        beats = sb.get("beats", [])
        db.update_job(jid, storyboard=sb)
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
        await unload_ollama(job["model"])
        yield _event(self.name, f"Storyboard ready ({len(beats)} beats)")


class KeyframeAndRenderAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        job_dir = JOBS_DIR / jid
        job_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = OUTPUTS_DIR / f"{jid}.mp4"
        beats = st.get("beats", [])
        sb = st.get("storyboard", {})

        if job["preset"] == "comfyui-video":
            img_w, img_h = (512, 768) if job["height"] >= job["width"] else (768, 512)
            char_prefix = f"{job['character'].strip()}. " if job.get("character") else ""
            img_paths: List[str] = []
            for idx, beat in enumerate(beats):
                base_ip = beat.get("image_prompt") or f"{job['prompt']}, {beat.get('caption', '')}"
                img_prompt = char_prefix + base_ip if (char_prefix and job["character"].strip().lower() not in base_ip.lower()) else base_ip
                ip = job_dir / f"beat_{idx}.png"
                db.append_log(jid, f"[ADK KeyframeAgent] Flux.2 keyframe {idx + 1}/{len(beats)} ({img_w}x{img_h})...")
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
            st["retry_indices"] = list(range(len(beats)))
            st["qa_round"] = 0
            yield _event(self.name, "Flux.2 keyframes ready")
        elif job["preset"] == "comfyui-story":
            img_w, img_h = (576, 1024) if job["height"] >= job["width"] else (1024, 576)
            img_names: List[str] = []
            for idx, beat in enumerate(beats):
                ip = job_dir / f"beat_{idx}.png"
                db.append_log(jid, f"[ADK KeyframeAgent] Flux.2 image {idx + 1}/{len(beats)}...")
                await generate_image_flux2(beat.get("image_prompt") or job["prompt"], ip, width=img_w, height=img_h)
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
            html_path.write_text(build_comfy_story_html(sb, img_names, job["width"], job["height"], job["duration"]))
            db.update_job(jid, status="rendering")
            db.append_log(jid, f"[ADK RenderAgent] Rendering slideshow {job['width']}x{job['height']}...")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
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
                db.append_log(jid, f"[ADK CodegenAgent] Attempt {attempt}/3 ({job['preset']})...")
                code = await gen_fn(job["prompt"], sb, job["width"], job["height"], job["duration"], job["model"], prev_err, prev_code)
                html_path.write_text(code)
                if attempt == 1:
                    await unload_ollama(job["model"])
                db.update_job(jid, status="rendering")
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
                if res.returncode == 0:
                    ok = True
                    break
                prev_err = (res.stderr or res.stdout or "JS error")[-600:]
                prev_code = code
                db.append_log(jid, f"Attempt {attempt} failed: {prev_err.splitlines()[-1][:140]}")
                db.update_job(jid, status="generating")
            if not ok:
                db.append_log(jid, "Using safe fallback template.")
                html_path.write_text(build_fallback_html(job["preset"], sb, job["width"], job["height"], job["duration"]))
                res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
                if res.returncode != 0:
                    raise RuntimeError(res.stderr[-400:] or "Fallback render failed")
            yield _event(self.name, "Custom scene rendered")
        else:
            html_path = job_dir / "scene.html"
            html_path.write_text(build_fallback_html(job["preset"], sb, job["width"], job["height"], job["duration"]))
            db.update_job(jid, status="rendering")
            res = await asyncio.to_thread(run_render_sync, html_path, out_mp4, job["width"], job["height"], job["fps"], job["duration"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-400:] or "render.mjs failed")
            yield _event(self.name, "Storyboard cards rendered")


class AnimateAndQAAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        if job["preset"] != "comfyui-video":
            yield _event(self.name, "Skipped (not comfyui-video)", escalate=True)
            return

        indices = st.get("retry_indices") or []
        if not indices:
            yield _event(self.name, "No beats to animate", escalate=True)
            return

        qa_round = int(st.get("qa_round", 0))
        strength = 0.72 if qa_round == 0 else 0.58
        beats = st["beats"]
        img_paths = st["img_paths"]
        clip_paths = st["clip_paths"]
        img_w, img_h = st["img_w"], st["img_h"]
        clip_dur = max(1.8, job["duration"] / max(1, len(beats)))
        clip_frames = max(25, min(57, int(round(clip_dur * job["fps"]))))
        clip_frames = max(25, ((clip_frames - 1) // 8) * 8 + 1)

        db.update_job(jid, status="rendering")
        for idx in indices:
            beat = beats[idx]
            mp = beat.get("motion_prompt") if qa_round == 0 else "Very gentle slow camera push-in, subtle natural movement, keep subject face and body completely stable"
            db.append_log(jid, f"[ADK AnimateAgent] LTX-Video clip {idx + 1}/{len(beats)} (round {qa_round + 1}, {clip_frames}f, strength={strength})...")
            await animate_image_ltx2b(Path(img_paths[idx]), mp or "Slow gentle motion", Path(clip_paths[idx]), width=img_w, height=img_h, frames=clip_frames, fps=job["fps"], strength=strength)
            db.upsert_beat(jid, idx, clip_file=Path(clip_paths[idx]).name, attempts=qa_round + 1)
        await free_comfyui()

        if not job.get("qa_check", True) or qa_round >= 1:
            yield _event(self.name, "Animation pass complete", escalate=True)
            return

        failed: List[int] = []
        for idx in indices:
            expected = f"{job.get('character') or ''} {beats[idx].get('caption', '')}".strip()
            verdict = await qa_check_clip(Path(clip_paths[idx]), expected, qa_model=QA_MODEL)
            db.upsert_beat(jid, idx, qa_pass=verdict["pass"], qa_reason=verdict["reason"])
            if verdict["pass"]:
                db.append_log(jid, f"[ADK VisionQA] PASS clip {idx + 1}: {verdict['reason']}")
            else:
                db.append_log(jid, f"[ADK VisionQA] FAIL clip {idx + 1}: {verdict['reason']} -> retry")
                failed.append(idx)
        await unload_ollama(QA_MODEL)

        st["qa_round"] = qa_round + 1
        st["retry_indices"] = failed
        if not failed:
            yield _event(self.name, "All clips passed Vision QA", escalate=True)
        else:
            yield _event(self.name, f"Retrying {len(failed)} failed clip(s)")


class EditorAgent(BaseAgent):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:
        st = ctx.session.state
        jid = st["job_id"]
        job = db.get_job(jid)
        job_dir = JOBS_DIR / jid
        out_mp4 = OUTPUTS_DIR / f"{jid}.mp4"
        beats = st.get("beats", [])
        sb = st.get("storyboard", {})

        if job["preset"] == "comfyui-video":
            clip_paths = [Path(p) for p in st["clip_paths"]]
            db.append_log(jid, "[ADK EditorAgent] Stitching animated clips...")
            res = await asyncio.to_thread(concat_clips_sync, clip_paths, out_mp4, job["width"], job["height"], job["fps"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-400:] or "Clip concat failed")

        audio_mp3: Optional[Path] = None
        ass_path: Optional[Path] = None
        if job.get("voice", True):
            narration = " ".join(b.get("caption", "") for b in beats if b.get("caption")).strip() or sb.get("title") or job["prompt"][:120]
            voice_name = job.get("voice_name") or DEFAULT_VOICE
            audio_mp3 = job_dir / "voiceover.mp3"
            db.append_log(jid, f"[ADK EditorAgent] Voiceover & word timings ({voice_name})...")
            try:
                words = await synthesize_voiceover_with_words(narration, audio_mp3, voice_name)
                if job.get("captions", True) and words:
                    ass_path = job_dir / "captions.ass"
                    build_ass_captions(words, job["width"], job["height"], ass_path, chunk_size=3)
                    db.append_log(jid, f"Synced captions built ({len(words)} words).")
            except Exception as exc:
                audio_mp3 = None
                db.append_log(jid, f"TTS warning: {str(exc)[:140]}")

        music_on = bool(job.get("music", True))
        if audio_mp3 or ass_path or music_on:
            muxed = OUTPUTS_DIR / f"{jid}_final.mp4"
            db.append_log(jid, f"[ADK EditorAgent] Mixing final MP4 (voice={'on' if audio_mp3 else 'off'}, captions={'on' if ass_path else 'off'}, music={'on' if music_on else 'off'})...")
            res = await asyncio.to_thread(mux_media_sync, out_mp4, audio_mp3, ass_path, job["duration"], muxed, music_on, job.get("music_track"))
            if res.returncode == 0 and muxed.exists():
                muxed.replace(out_mp4)
            else:
                db.append_log(jid, f"Mix warning: {res.stderr[-160:]}")

        size_bytes = out_mp4.stat().st_size if out_mp4.exists() else 0

        # Archive outputs to SeaweedFS S3 under clean prefix layout: jobs/<job_id>/...
        if storage.s3_enabled():
            try:
                storage.upload_file(out_mp4, f"jobs/{jid}/final.mp4", "video/mp4")
                thumb_p = OUTPUTS_DIR / f"{jid}_thumb.png"
                if thumb_p.exists():
                    storage.upload_file(thumb_p, f"jobs/{jid}/thumbnail.png", "image/png")
                for bp in sorted(OUTPUTS_DIR.glob(f"{jid}_beat_*.png")):
                    idx_name = bp.name.split("_beat_", 1)[-1]
                    storage.upload_file(bp, f"jobs/{jid}/beats/beat_{idx_name}", "image/png")
                vo_p = job_dir / "voiceover.mp3"
                if vo_p.exists():
                    storage.upload_file(vo_p, f"jobs/{jid}/audio/voiceover.mp3", "audio/mpeg")
                db.append_log(jid, f"[S3] Archived job assets to s3://video-studio/jobs/{jid}/")
            except Exception as s3_exc:
                db.append_log(jid, f"[S3] Upload warning: {str(s3_exc)[:140]}")

        db.update_job(jid, status="done", output_file=out_mp4.name, output_url=f"/outputs/{out_mp4.name}", size_bytes=size_bytes)
        db.append_log(jid, f"[ADK EditorAgent] Done! {out_mp4.name} ({size_bytes} bytes)")
        yield _event(self.name, "Pipeline complete")


def build_pipeline() -> SequentialAgent:
    qa_loop = LoopAgent(
        name="RenderQALoop",
        sub_agents=[AnimateAndQAAgent(name="AnimateAndQAAgent")],
        max_iterations=2,
    )
    return SequentialAgent(
        name="VideoStudioPipeline",
        sub_agents=[
            DirectorAgent(name="DirectorAgent"),
            KeyframeAndRenderAgent(name="KeyframeAndRenderAgent"),
            qa_loop,
            EditorAgent(name="EditorAgent"),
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
        db.update_job(job_id, status="failed", error=str(exc))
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
    clip_dur = max(1.8, job["duration"] / max(1, len(beats)))
    clip_frames = max(25, min(57, int(round(clip_dur * job["fps"]))))
    clip_frames = max(25, ((clip_frames - 1) // 8) * 8 + 1)

    db.update_job(job_id, status="rendering")
    db.append_log(job_id, f"[BeatRetry] Regenerating beat {beat_index + 1}...")
    ip_path = job_dir / f"beat_{beat_index}.png"
    cp_path = job_dir / f"clip_{beat_index}.mp4"

    if image_prompt:
        await generate_image_flux2(new_ip, ip_path, width=img_w, height=img_h)
        beat_out = OUTPUTS_DIR / f"{job_id}_beat_{beat_index}.png"
        shutil.copyfile(ip_path, beat_out)
        await free_comfyui()
        db.upsert_beat(job_id, beat_index, image_prompt=new_ip, image_file=beat_out.name)

    await animate_image_ltx2b(ip_path, new_mp, cp_path, width=img_w, height=img_h, frames=clip_frames, fps=job["fps"], strength=0.65)
    await free_comfyui()
    db.upsert_beat(job_id, beat_index, motion_prompt=new_mp, clip_file=cp_path.name, attempts=(target.get("attempts") or 0) + 1)

    if job.get("qa_check", True):
        verdict = await qa_check_clip(cp_path, target.get("caption") or new_ip, qa_model=QA_MODEL)
        db.upsert_beat(job_id, beat_index, qa_pass=verdict["pass"], qa_reason=verdict["reason"])
        db.append_log(job_id, f"[BeatRetry QA] {'PASS' if verdict['pass'] else 'FAIL'}: {verdict['reason']}")
        await unload_ollama(QA_MODEL)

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
        job["duration"],
        muxed,
        bool(job.get("music", True)),
        job.get("music_track"),
    )
    if res.returncode == 0 and muxed.exists():
        muxed.replace(out_mp4)
    size_bytes = out_mp4.stat().st_size if out_mp4.exists() else 0
    db.update_job(job_id, status="done", size_bytes=size_bytes)
    db.append_log(job_id, f"[BeatRetry] Re-stitched final MP4 ({size_bytes} bytes).")
