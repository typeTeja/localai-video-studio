"use client";

import Link from "next/link";
import { useState } from "react";
import { BookOpen, ChevronDown, Cpu, Lightbulb, Mic, Sparkles, Wrench } from "lucide-react";

const VIDEO_TYPES = [
  {
    name: "Image to video",
    key: "comfyui-video",
    best: "Characters that really move: walking, flying, waving, talking.",
    how: "Flux.2 draws each scene, then Wan 2.2 or LTX-Video 2B animates it.",
    speed: "Slowest, best quality",
    size: "9:16 or 16:9",
    avoid: "Quick throwaway tests (use LTX-Video 2B engine for drafts).",
  },
  {
    name: "Animated story",
    key: "comfyui-story",
    best: "Fast illustrated stories and bedtime tales.",
    how: "One Flux.2 image per scene with pan, zoom and crossfades.",
    speed: "Fast",
    size: "9:16 or 16:9",
    avoid: "Anything that needs characters to actually move.",
  },
  {
    name: "3D explainer",
    key: "zach-d-films",
    best: "\"How does it work\" shorts with 3D shapes, objects and big captions.",
    how: "The language model writes a Three.js scene, which is rendered in a headless browser.",
    speed: "Medium",
    size: "9:16 (720×1280)",
    avoid: "Animals and people. Works best for objects and concepts.",
  },
  {
    name: "Motion graphics",
    key: "hyperframes",
    best: "Diagrams, kinetic text, charts and step-by-step cards.",
    how: "The language model writes HTML, CSS and SVG animation.",
    speed: "Medium",
    size: "16:9 (1280×720)",
    avoid: "Characters and realistic scenes.",
  },
];

const VIDEO_MODELS = [
  { model: "Flux.2 Klein 4B", role: "Draws the keyframe for every scene", use: "Always used by Image to video and Animated story." },
  { model: "Wan 2.2 TI2V-5B (FP8)", role: "Animates keyframes, up to 57 frames per clip", use: "Final videos. Best character stability and smooth motion." },
  { model: "LTX-Video 2B", role: "Animates keyframes, up to 65 frames per clip", use: "Drafts and fast prompt testing. Also the fallback if Wan 2.2 is unavailable." },
];

const BRAIN_MODELS = [
  { model: "qwen2.5-coder:7b", use: "Default. Best for 3D explainer and Motion graphics (it writes code). Reliable storyboards." },
  { model: "qwen2.5:7b", use: "Story-style writing for Image to video and Animated story. Try it if the default sounds stiff." },
  { model: "gemma4:latest", use: "General-purpose alternative." },
  { model: "llama3.2:latest", use: "Smaller and faster. Weaker on long or strictly structured output." },
];

const VOICES = [
  ["Ava (US female)", "Storytelling and bedtime. Default."],
  ["Aria (US female)", "Bright kids content."],
  ["Andrew (US male)", "Warm explainers."],
  ["Brian (US male)", "Narrator style."],
  ["Sonia (UK female)", "British English."],
  ["Neerja / Prabhat (Indian English)", "Indian audiences."],
];

const PAGES = [
  ["Home", "/", "Composer plus recent projects and templates."],
  ["Render queue", "/queue", "Live progress, what is waiting, and cluster health."],
  ["Projects", "/projects", "Every video. Search, filter, download and delete."],
  ["Characters", "/characters", "Save a mascot's exact look so it stays consistent."],
  ["Music library", "/music", "Upload background tracks to use in videos."],
  ["Templates", "/templates", "Ready-made prompts that open pre-filled in the Composer."],
] as const;

const SETTINGS = [
  ["Duration", "The Composer offers 6 to 30 seconds (the API accepts 3 to 60). Roughly one scene per 2.6 seconds, 4 to 10 scenes. Longer means a longer render."],
  ["Size", "9:16 for Shorts and Reels, 16:9 for standard YouTube, 1:1 for square. \"Fast\" sizes are drafts."],
  ["Voiceover / Captions / Music", "Independent switches. Captions are word-synced to the voice."],
  ["Music track", "Auto picks one of your uploads, or a soft generated pad if you have none."],
  ["Vision QA", "A vision model checks each clip and retries bad ones. Turn off for speed."],
  ["Character Bible", "Adds the saved character description to every scene prompt."],
];

const TIPS = [
  "Describe who, where, and what happens. Name colours and style, for example \"3D Pixar-style\" or \"soft pastel storybook\".",
  "Use a saved Character for any recurring mascot.",
  "Draft with the LTX-Video 2B engine, then render the final with Wan 2.2.",
  "If one scene looks wrong, open the project and use Retry This Beat with an edited motion prompt instead of re-rendering everything.",
  "One idea per video works best.",
];

const TROUBLE = [
  ["Job stuck at Queued", "Open Render queue and check cluster health. An offline server blocks the queue."],
  ["A scene looks wrong", "Open the project, edit that scene's motion prompt, then Retry This Beat."],
  ["Storyboard is empty or nonsense", "Choose qwen2.5-coder:7b as the Brain Model and try again."],
  ["3D or Motion graphics fails", "These rely on generated code. The system auto-fixes up to three times. Retry or simplify the prompt."],
  ["Video will not play", "Hard-refresh the page. Media streams from storage with range requests."],
  ["Cannot delete a job", "A job that is rendering right now cannot be deleted."],
];

function Section({
  id,
  title,
  icon: Icon,
  children,
  defaultOpen = true,
}: {
  id: string;
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  children: React.ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section id={id} className="scroll-mt-20 rounded-2xl border border-white/[0.08] bg-[#141211]">
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={`${id}-body`}
          onClick={() => setOpen((v) => !v)}
          className="flex w-full items-center justify-between gap-3 p-4 text-left sm:p-5"
        >
          <span className="flex items-center gap-2.5 text-base font-extrabold text-white">
            <Icon className="h-4 w-4 text-orange-400" />
            {title}
          </span>
          <ChevronDown className={`h-4 w-4 text-stone-400 transition ${open ? "rotate-180" : ""}`} />
        </button>
      </h2>
      <div id={`${id}-body`} hidden={!open} className="space-y-4 border-t border-white/[0.06] p-4 sm:p-5">
        {children}
      </div>
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-white/[0.07]">
      <table className="w-full min-w-[480px] text-left text-xs">
        <thead className="bg-white/[0.04] text-stone-300">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-bold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-white/[0.05] text-stone-300">
          {rows.map((r) => (
            <tr key={r[0]}>
              {r.map((c, i) => (
                <td key={i} className={`px-3 py-2 align-top ${i === 0 ? "font-bold text-white" : ""}`}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const TOC = [
  ["quick", "Quick start"],
  ["types", "Video types"],
  ["models", "Models"],
  ["settings", "Settings"],
  ["tips", "Tips"],
  ["trouble", "Troubleshooting"],
];

export default function HelpPage() {
  return (
    <div className="space-y-6">
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
            <BookOpen className="h-3.5 w-3.5 text-orange-400" />
            Documentation
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">Help &amp; guide</h1>
          <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
            How to make a video, which video type and model to choose, and what every setting does.
          </p>
        </div>
        <nav aria-label="On this page" className="mt-4 flex flex-wrap gap-1.5">
          {TOC.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              className="rounded-full border border-white/10 bg-black/30 px-3 py-1 text-[11px] font-semibold text-stone-200 hover:border-orange-500/40 hover:text-orange-200"
            >
              {label}
            </a>
          ))}
        </nav>
      </section>

      <Section id="quick" title="Quick start" icon={Sparkles}>
        <ol className="list-decimal space-y-1.5 pl-5 text-xs leading-relaxed text-stone-300">
          <li>
            Open <Link href="/#composer" className="font-bold text-orange-300 underline">Home</Link>, write what you want, or pick a{" "}
            <Link href="/templates" className="font-bold text-orange-300 underline">template</Link>.
          </li>
          <li>Choose a video type, size and duration.</li>
          <li>
            Click <strong className="text-white">Generate</strong> and follow progress in the{" "}
            <Link href="/queue" className="font-bold text-orange-300 underline">Render queue</Link>.
          </li>
          <li>
            When it is Ready, open it from <Link href="/projects" className="font-bold text-orange-300 underline">Projects</Link> to
            play, download, copy YouTube metadata, or retry weak scenes.
          </li>
        </ol>
        <Table head={["Page", "What it is for"]} rows={PAGES.map(([n, , d]) => [n, d])} />
      </Section>

      <Section id="types" title="Which video type to use" icon={Sparkles}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {VIDEO_TYPES.map((t) => (
            <article key={t.key} className="space-y-2 rounded-xl border border-white/[0.07] bg-black/30 p-4 text-xs">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-extrabold text-white">{t.name}</h3>
                <span className="rounded-full bg-orange-500/15 px-2 py-0.5 text-[10px] font-bold text-orange-300">{t.speed}</span>
              </div>
              <p className="text-stone-200"><strong className="text-white">Best for:</strong> {t.best}</p>
              <p className="text-stone-300"><strong className="text-white">How:</strong> {t.how}</p>
              <p className="text-stone-300"><strong className="text-white">Size:</strong> {t.size}</p>
              <p className="text-stone-400"><strong className="text-stone-200">Avoid for:</strong> {t.avoid}</p>
            </article>
          ))}
        </div>
      </Section>

      <Section id="models" title="Which model does what" icon={Cpu}>
        <div>
          <h3 className="mb-2 text-sm font-bold text-white">Video models (GPU render server)</h3>
          <Table head={["Model", "Role", "Pick it when"]} rows={VIDEO_MODELS.map((m) => [m.model, m.role, m.use])} />
        </div>
        <div>
          <h3 className="mb-2 text-sm font-bold text-white">Brain model (writes the script and animation code)</h3>
          <Table head={["Model", "Pick it for"]} rows={BRAIN_MODELS.map((m) => [m.model, m.use])} />
          <p className="mt-2 text-[11px] text-stone-400">
            These are practical suggestions, not benchmark results. If a model returns a broken storyboard, switch to qwen2.5-coder:7b.
          </p>
        </div>
        <div>
          <h3 className="mb-2 text-sm font-bold text-white">Automatic models (not selectable)</h3>
          <ul className="list-disc space-y-1 pl-5 text-xs text-stone-300">
            <li><strong className="text-white">gemma4:e2b</strong> is the Vision QA critic. It checks finished clips and flags bad ones for retry.</li>
            <li><strong className="text-white">nomic-embed-text</strong> powers similar-prompt detection.</li>
          </ul>
        </div>
        <div>
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-white">
            <Mic className="h-3.5 w-3.5 text-orange-400" /> Voices
          </h3>
          <Table head={["Voice", "Good for"]} rows={VOICES.map((v) => [...v])} />
        </div>
      </Section>

      <Section id="settings" title="Settings explained" icon={Cpu} defaultOpen={false}>
        <Table head={["Setting", "What it does"]} rows={SETTINGS.map((s) => [...s])} />
      </Section>

      <Section id="tips" title="Tips for better videos" icon={Lightbulb} defaultOpen={false}>
        <ul className="list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-stone-300">
          {TIPS.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Section>

      <Section id="trouble" title="Troubleshooting" icon={Wrench} defaultOpen={false}>
        <Table head={["Problem", "What to do"]} rows={TROUBLE.map((t) => [...t])} />
      </Section>
    </div>
  );
}
