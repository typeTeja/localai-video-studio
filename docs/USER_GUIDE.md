# EmberFrame User Guide

EmberFrame is a self-hosted AI video studio. You describe a video; a three-server cluster writes the script, draws the scenes, animates them, adds voice, captions and music, and publishes an MP4.

The same content is available in the app under **Help** in the sidebar.

## 1. Quick start

1. Open **Home** and write what you want in the Composer, or pick a **Template**.
2. Choose a **video type** (see section 3), size and duration.
3. Click **Generate**. Watch progress in **Render queue**.
4. When the job is **Ready**, open it from **Projects** to play, download, copy YouTube metadata, or retry weak scenes.

## 2. Pages

| Page | What it is for |
| :--- | :--- |
| Home | Composer plus recent projects and templates. |
| Render queue | Live view of the job rendering now, what is waiting, and cluster health. |
| Projects | Every video. Search, filter, sort, download, delete. |
| Characters | Character Bible: save a mascot's exact look so it stays consistent across videos. |
| Music library | Upload background tracks. Used automatically or picked per video. |
| Templates | Ready-made prompts that open pre-filled in the Composer. |
| Help | This guide inside the app. |

## 3. Which video type to use

| You want | Use | Engine | Default size |
| :--- | :--- | :--- | :--- |
| Characters that really move (walking, flying, waving) | **Image to video** (`comfyui-video`) | Wan 2.2 for quality, LTX-Video 2B for fast drafts | 1080×1920 |
| A fast illustrated story with pan and zoom, no true motion | **Animated story** (`comfyui-story`) | Flux.2 images + camera motion | 1080×1920 |
| A "how does it work" explainer with 3D shapes and objects | **3D explainer** (`zach-d-films`) | Three.js scene written by the language model | 720×1280 |
| Diagrams, kinetic text, charts, motion graphics | **Motion graphics** (`hyperframes`) | HTML/CSS/SVG animation written by the language model | 1280×720 |

Notes:

- The `remotion` preset exists in the configuration but has no rendering code behind it. Do not use it.
- Image to video is the slowest and best-looking option. Animated story is much faster but does not animate characters.
- 3D explainer and Motion graphics are best for objects, shapes and text. They are not good at animals or people.

## 4. Which model does what

### Video engines (GPU server, RTX 3050 8 GB)

| Model | Role | Pick it when |
| :--- | :--- | :--- |
| **Flux.2 Klein 4B** | Draws the keyframe image for every scene | Always used by Image to video and Animated story. |
| **Wan 2.2 TI2V-5B (FP8)** | Animates each keyframe into a clip (up to 57 frames per clip) | Final videos. Best character stability and smooth motion. |
| **LTX-Video 2B** | Animates each keyframe (up to 65 frames per clip) | Drafts and testing a prompt quickly. |

If Wan 2.2 is not available, the system falls back to LTX-Video 2B.

### Language models (brain server, GTX 1660 SUPER 6 GB)

You choose the **Brain Model** under Options. It writes the storyboard (scenes, captions, image prompts, motion prompts, YouTube title, description and tags) and, for 3D and Motion graphics, the animation code.

| Model | Pick it for |
| :--- | :--- |
| `qwen2.5-coder:7b` (default) | 3D explainer and Motion graphics, because it writes the code. Reliable for structured storyboards. |
| `qwen2.5:7b` | Story-style writing for Image to video and Animated story. A reasonable alternative if the default sounds stiff. |
| `gemma4:latest` | General alternative. |
| `llama3.2:latest` | Smaller and faster; weaker on long or strict structured output. |

These are practical suggestions, not benchmark results. If a model returns a broken storyboard, switch to `qwen2.5-coder:7b`.

Two models run automatically and are not selectable:

- `gemma4:e2b` is the **Vision QA critic**. It looks at finished clips and flags bad ones for retry.
- `nomic-embed-text` powers "similar prompt" detection.

### Voices

Narration uses Microsoft Edge neural voices (`edge-tts`):

| Voice | Good for |
| :--- | :--- |
| Ava (US female) | Storytelling, bedtime. Default. |
| Aria (US female) | Bright kids content. |
| Andrew (US male) | Warm explainers. |
| Brian (US male) | Narrator style. |
| Sonia (UK female) | British English. |
| Neerja / Prabhat (Indian English) | Indian audiences. |

## 5. Settings explained

- **Duration.** The Composer offers 6 to 30 seconds. The API accepts 3 to 60. Longer videos mean more scenes (about one scene per 2.6 seconds, between 4 and 10) and a longer render.
- **Size.** 9:16 for Shorts and Reels, 16:9 for standard YouTube, 1:1 for square. "Fast" sizes are drafts.
- **Voiceover, Captions, Music.** Independent switches. Captions are word-synced.
- **Music track.** "Auto" picks one of your uploads, or a soft generated pad if you have none. Pick a specific track to force it.
- **Vision QA.** Checks each clip and retries bad ones. Turn off for speed.
- **Character Bible.** Selecting a character adds its description to every scene prompt.

## 6. Tips for better videos

- Describe **who**, **where**, and **what happens**. Name colours and style ("3D Pixar-style", "soft pastel storybook").
- Use a **Character** for any recurring mascot.
- Draft with LTX-Video 2B, then re-render the final with Wan 2.2.
- If one scene looks wrong, open the project and use **Retry This Beat** with an edited motion prompt instead of re-rendering everything.
- Keep short prompts focused on one story. One idea per video works best.

## 7. Architecture

```
Browser ──► Web (Next.js, FastAPI proxy)
              │   Postgres + pgvector, Redis queue, S3 storage
              ▼
        Coordinator API (FastAPI + Google ADK) ──► Brain server (Ollama: script + QA)
              │
              ▼
        Video GPU (ComfyUI: Flux.2, Wan 2.2, LTX; FFmpeg NVENC)
```

Pipeline stages: Storyboard → Voiceover per scene → Keyframes (Flux.2) → Animate (Wan 2.2 or LTX) → Vision QA → Assemble (captions, music, mastering) → Upload to S3.

Scene lengths follow the spoken audio, so voice and picture stay in sync.

## 8. Troubleshooting

| Problem | What to do |
| :--- | :--- |
| Job stuck at Queued | Check **Render queue** cluster health. An offline server blocks the queue. |
| A scene looks wrong | Open the project, edit the motion prompt, **Retry This Beat**. |
| Storyboard is nonsense or empty | Pick `qwen2.5-coder:7b` as Brain Model and try again. |
| 3D / Motion graphics render fails | These rely on generated code. Retry; the system auto-fixes up to three times. Simplify the prompt. |
| Video will not play | Hard-refresh. Files stream from S3 with range requests. |
| Cannot delete a job | A job that is rendering right now cannot be deleted. |

## 9. Deployment notes

All credentials (database, Redis, S3, login) are environment variables set in Coolify and on the render server. Never commit them. See `PLAN.md` for the roadmap.
