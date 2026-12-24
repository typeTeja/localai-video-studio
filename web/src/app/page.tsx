"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Switch } from "@base-ui/react/switch";
import {
  ArrowRight,
  Clapperboard,
  Cpu,
  Image as ImageIcon,
  Layers,
  Mic,
  SlidersHorizontal,
  Sparkles,
  User,
  Wand2,
} from "lucide-react";
import { ProjectCard } from "@/components/ProjectCard";
import { RightRail } from "@/components/RightRail";
import { STARTER_TEMPLATES, StarterTemplates, type TemplateItem } from "@/components/StarterTemplates";
import type { Character, EngineInfo, HealthInfo, Job, MusicTrack, PresetInfo, VoiceInfo } from "@/lib/types";

const SIZES = [
  { value: "1080x1920", label: "9:16 FHD", full: "9:16 Full HD Shorts (1080×1920)" },
  { value: "720x1280", label: "9:16 HD", full: "9:16 HD Vertical (720×1280)" },
  { value: "512x768", label: "9:16 Fast", full: "9:16 Draft Vertical (512×768)" },
  { value: "1920x1080", label: "16:9 FHD", full: "16:9 Full HD Landscape (1920×1080)" },
  { value: "1280x720", label: "16:9 HD", full: "16:9 HD Landscape (1280×720)" },
  { value: "1080x1080", label: "1:1", full: "1:1 Square (1080×1080)" },
];

const PROMPT_MAX = 12000;

const QUICK_MODES = [
  { key: "comfyui-video", title: "Image to video", sub: "Flux.2 + Wan 2.2 / LTX", icon: Clapperboard },
  { key: "comfyui-story", title: "Animated story", sub: "Fast Flux.2 keyframes", icon: ImageIcon },
  { key: "zach-d-films", title: "3D explainer", sub: "Custom Three.js scene", icon: Wand2 },
  { key: "hyperframes", title: "Motion graphics", sub: "HTML/SVG kinetic cards", icon: Layers },
];

function BaseSwitch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-black/30 px-3 py-2 text-xs font-medium text-stone-200">
      <span>{label}</span>
      <Switch.Root
        checked={checked}
        onCheckedChange={onChange}
        className="relative inline-flex h-5 w-9 shrink-0 items-center rounded-full bg-stone-700 transition data-[checked]:bg-orange-500"
      >
        <Switch.Thumb className="h-3.5 w-3.5 translate-x-1 rounded-full bg-white transition data-[checked]:translate-x-[18px]" />
      </Switch.Root>
    </label>
  );
}

export default function StudioPage() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [presets, setPresets] = useState<Record<string, PresetInfo>>({});
  const [engines, setEngines] = useState<EngineInfo[]>([]);
  const [voices, setVoices] = useState<VoiceInfo[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [filter, setFilter] = useState<"all" | "video" | "story" | "3d">("all");
  const lastSig = useRef("");

  const [preset, setPreset] = useState("comfyui-video");
  const [engine, setEngine] = useState("wan22");
  const [prompt, setPrompt] = useState("");
  const [title, setTitle] = useState("");
  const [characterId, setCharacterId] = useState("");
  const [character, setCharacter] = useState("");
  const [model, setModel] = useState("qwen2.5-coder:7b");
  const [size, setSize] = useState("1080x1920");
  const [duration, setDuration] = useState(15);
  const [voiceName, setVoiceName] = useState("en-US-AvaNeural");
  const [musicTrack, setMusicTrack] = useState("");
  const [voice, setVoice] = useState(true);
  const [captions, setCaptions] = useState(true);
  const [music, setMusic] = useState(true);
  const [qaCheck, setQaCheck] = useState(true);
  const [showMore, setShowMore] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState("");

  const loadJobs = async (force = false) => {
    try {
      const r = await fetch("/api/jobs", { cache: "no-store" });
      if (!r.ok) return;
      const d = await r.json();
      const list: Job[] = d.jobs || [];
      const sig = JSON.stringify(
        list.map((j) => [j.id, j.status, j.progress, j.stage, j.logs?.length || 0, j.output_url, j.size_bytes])
      );
      if (!force && sig === lastSig.current) return;
      lastSig.current = sig;
      setJobs(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    (async () => {
      try {
        const [pRes, hRes, cRes, mRes] = await Promise.all([
          fetch("/api/presets"),
          fetch("/api/health"),
          fetch("/api/characters"),
          fetch("/api/music"),
        ]);
        const pData = await pRes.json();
        const hData: HealthInfo = await hRes.json();
        const cData = await cRes.json();
        const mData = await mRes.json();
        setPresets(pData.presets || {});
        setEngines(pData.engines || []);
        setVoices(pData.voices || []);
        setHealth(hData);
        const availModels = hData.models || [];
        setModels(availModels);
        if (availModels.length > 0 && !availModels.includes("qwen2.5-coder:7b")) {
          setModel(availModels[0]);
        }
        const loadedChars: Character[] = cData.characters || [];
        const loadedTracks: MusicTrack[] = mData.tracks || [];
        setCharacters(loadedChars);
        setTracks(loadedTracks);

        if (typeof window !== "undefined") {
          const sp = new URLSearchParams(window.location.search);
          const qChar = sp.get("characterId");
          const qTrack = sp.get("musicTrack");
          const qTpl = sp.get("template");
          const tpl = qTpl ? STARTER_TEMPLATES.find((x) => x.id === qTpl) : undefined;
          if (tpl) {
            setPrompt(tpl.prompt);
            setPreset(tpl.preset);
            setDuration(tpl.duration);
            setVoiceName(tpl.voice);
            setMsg(`Loaded template: ${tpl.label} — edit anything, then Generate.`);
          }
          if (qChar) {
            const found = loadedChars.find((c) => c.id === qChar);
            if (found) {
              setCharacterId(found.id);
              setCharacter(found.description);
              setShowMore(true);
              setMsg(`Selected mascot "${found.name}" — describe today's episode above!`);
            }
          }
          if (qTrack) {
            const foundTrack = loadedTracks.find((t) => t.name === qTrack);
            if (foundTrack) {
              setMusic(true);
              setMusicTrack(foundTrack.name);
              setShowMore(true);
              setMsg(`Selected soundtrack "${foundTrack.name}" — ready to generate!`);
            }
          }
        }
      } catch {
        // ignore
      }
      await loadJobs(true);
    })();
    const id = setInterval(() => loadJobs(false), 4000);
    return () => clearInterval(id);
  }, []);

  const filteredJobs = useMemo(() => {
    if (filter === "video") return jobs.filter((j) => j.preset === "comfyui-video");
    if (filter === "story") return jobs.filter((j) => j.preset === "comfyui-story");
    if (filter === "3d") return jobs.filter((j) => j.preset === "zach-d-films" || j.preset === "hyperframes");
    return jobs;
  }, [jobs, filter]);

  const applyTemplate = (t: TemplateItem) => {
    setPrompt(t.prompt);
    setPreset(t.preset);
    setDuration(t.duration);
    setVoiceName(t.voice);
    setMsg(`Loaded template: ${t.label}`);
    document.getElementById("composer")?.scrollIntoView({ behavior: "smooth" });
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    setSubmitting(true);
    setMsg("Queueing video job on 3-server cluster…");
    try {
      const [w, h] = size.split("x").map(Number);
      const r = await fetch("/api/jobs", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          prompt: prompt.trim(),
          title: title.trim() || null,
          preset,
          engine: preset === "comfyui-video" ? engine : "none",
          model,
          duration: Number(duration) || 15,
          width: w || 1080,
          height: h || 1920,
          voice,
          voice_name: voiceName,
          captions,
          music,
          music_track: musicTrack || null,
          character_id: characterId || null,
          character: character.trim() || null,
          qa_check: qaCheck,
        }),
      });
      if (!r.ok) {
        const raw = await r.text();
        let friendly = raw;
        try {
          const d = JSON.parse(raw);
          if (Array.isArray(d.detail)) {
            friendly = d.detail
              .map((x: { loc?: string[]; msg?: string }) => `${(x.loc || []).slice(1).join(".")}: ${x.msg}`)
              .join("; ");
          } else if (typeof d.detail === "string") {
            friendly = d.detail;
          }
        } catch {
          // keep raw text
        }
        throw new Error(friendly.slice(0, 300));
      }
      const created = await r.json();
      setMsg(`Queued job ${created.id} — watch live 0–100% progress in Render queue.`);
      setPrompt("");
      setTitle("");
      await loadJobs(true);
    } catch (err) {
      setMsg(`Error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 xl:flex-row">
      {/* Center canvas */}
      <div className="min-w-0 flex-1 space-y-6">
        {/* Hero composer */}
        <section id="composer" className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
          <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
            <span className="h-1.5 w-1.5 rounded-full bg-orange-400" />
            3-Server Distributed Studio · Google ADK · Wan 2.2 · SeaweedFS S3
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
            What will you<br />create today?
          </h1>

          <form onSubmit={onSubmit} className="mt-5 rounded-2xl border border-white/[0.1] bg-black/45 p-4 backdrop-blur">
            <textarea
              required
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              maxLength={PROMPT_MAX}
              aria-describedby="prompt-count"
              placeholder="Describe a scene, a mood, a camera move…"
              className="w-full resize-none bg-transparent text-sm text-white placeholder:text-stone-400 focus:outline-none"
            />
            <div id="prompt-count" className={`mt-1 text-right text-[11px] ${prompt.length > PROMPT_MAX * 0.9 ? "text-amber-400" : "text-stone-500"}`}>
              {prompt.length.toLocaleString()} / {PROMPT_MAX.toLocaleString()}
              {prompt.length > 1500 ? " · long prompt: it is summarised into 4-10 scenes" : ""}
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => setShowMore((v) => !v)}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 font-medium transition ${
                    showMore
                      ? "border-orange-500/50 bg-orange-500/15 text-orange-200"
                      : "border-white/10 bg-white/[0.04] text-stone-200 hover:bg-white/[0.08]"
                  }`}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" /> Options
                </button>

                <select
                  value={size}
                  onChange={(e) => setSize(e.target.value)}
                  className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1.5 font-medium text-stone-200 outline-none"
                >
                  {SIZES.map((s) => (
                    <option key={s.value} value={s.value} className="bg-stone-900">{s.label}</option>
                  ))}
                </select>

                <select
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                  className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1.5 font-medium text-stone-200 outline-none"
                >
                  {[6, 8, 12, 15, 20, 25, 30].map((d) => (
                    <option key={d} value={d} className="bg-stone-900">{d} sec</option>
                  ))}
                </select>

                {preset === "comfyui-video" && (
                  <div className="inline-flex items-center gap-1 rounded-full border border-orange-500/35 bg-orange-500/10 px-2.5 py-1 text-orange-200">
                    <Cpu className="h-3.5 w-3.5 text-orange-400" />
                    <select
                      value={engine}
                      onChange={(e) => setEngine(e.target.value)}
                      className="bg-transparent font-semibold text-orange-200 outline-none"
                    >
                      {(engines.length > 0
                        ? engines
                        : [
                            { id: "wan22", label: "Wan 2.2 TI2V-5B (High Quality)" },
                            { id: "ltx2b", label: "LTX-Video 2B (Fast Draft)" },
                          ]
                      ).map((eng) => (
                        <option key={eng.id} value={eng.id} className="bg-stone-900">
                          {eng.label}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <select
                  value={preset}
                  onChange={(e) => setPreset(e.target.value)}
                  className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1.5 font-medium text-stone-200 outline-none"
                >
                  {Object.entries(presets).map(([k, v]) => (
                    <option key={k} value={k} className="bg-stone-900">{v.name}</option>
                  ))}
                </select>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-full bg-white px-5 py-2 text-xs font-extrabold text-black transition hover:bg-stone-200 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {submitting ? "Queueing…" : "Generate"}
              </button>
            </div>

            {showMore && (
              <div className="mt-4 space-y-3 border-t border-white/[0.07] pt-4 text-xs">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 flex items-center gap-1 font-semibold text-stone-400">
                      <User className="h-3 w-3" /> Character Bible
                    </label>
                    <select
                      value={characterId}
                      onChange={(e) => {
                        setCharacterId(e.target.value);
                        const ch = characters.find((c) => c.id === e.target.value);
                        if (ch) setCharacter(ch.description);
                      }}
                      className="w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-2 text-stone-200"
                    >
                      <option value="">None (custom below)</option>
                      {characters.map((c) => (
                        <option key={c.id} value={c.id}>{c.name}</option>
                      ))}
                    </select>
                    <input
                      value={character}
                      onChange={(e) => setCharacter(e.target.value)}
                      placeholder="e.g. cute green baby dino, cream belly"
                      className="mt-2 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-2 text-stone-200"
                    />
                  </div>
                  <div className="space-y-2">
                    <div>
                      <label className="mb-1 block font-semibold text-stone-400">Title (optional)</label>
                      <input
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        placeholder="Auto-generated if blank"
                        className="w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-2 text-stone-200"
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="mb-1 block font-semibold text-stone-400">244 Brain Model</label>
                        <select value={model} onChange={(e) => setModel(e.target.value)} className="w-full rounded-xl border border-white/10 bg-stone-950 px-2.5 py-2 text-stone-200">
                          {models.map((m) => (
                            <option key={m} value={m}>{m}</option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 flex items-center gap-1 font-semibold text-stone-400">
                          <Mic className="h-3 w-3" /> Voice
                        </label>
                        <select value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="w-full rounded-xl border border-white/10 bg-stone-950 px-2.5 py-2 text-stone-200">
                          {voices.map((v) => (
                            <option key={v.id} value={v.id}>{v.label}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <BaseSwitch checked={voice} onChange={setVoice} label="Voiceover" />
                  <BaseSwitch checked={captions} onChange={setCaptions} label="Captions" />
                  <BaseSwitch checked={music} onChange={setMusic} label="Music" />
                  <BaseSwitch checked={qaCheck} onChange={setQaCheck} label="244 Vision QA" />
                </div>

                <div>
                  <label className="mb-1 block font-semibold text-stone-400">Background Music Track</label>
                  <select value={musicTrack} onChange={(e) => setMusicTrack(e.target.value)} className="w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-2 text-stone-200">
                    <option value="">Auto (random uploaded track or ambient pad)</option>
                    {tracks.map((t) => (
                      <option key={t.name} value={t.name}>{t.name}</option>
                    ))}
                  </select>
                </div>
              </div>
            )}

            {msg && <p className="mt-2 text-xs text-orange-300/90">{msg}</p>}
          </form>

          {/* 4 quick mode cards */}
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {QUICK_MODES.map((m) => {
              const Icon = m.icon;
              const active = preset === m.key;
              return (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => setPreset(m.key)}
                  className={`group flex items-center justify-between gap-2 rounded-2xl border p-3 text-left transition ${
                    active
                      ? "border-orange-500/50 bg-orange-500/12"
                      : "border-white/[0.08] bg-white/[0.03] hover:bg-white/[0.06]"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${active ? "bg-orange-500 text-black" : "bg-white/[0.06] text-stone-300"}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="truncate text-xs font-bold text-white">{m.title}</div>
                      <div className="truncate text-[11px] text-stone-400">{m.sub}</div>
                    </div>
                  </div>
                  <ArrowRight className="h-3.5 w-3.5 shrink-0 text-stone-500 group-hover:text-white" />
                </button>
              );
            })}
          </div>
        </section>

        {/* Recent projects grid */}
        <section id="projects" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-lg font-extrabold text-white">Recent projects</h2>
              <Link href="/projects" className="text-xs font-semibold text-stone-400 hover:text-orange-400">View all</Link>
              <div className="flex items-center gap-1 rounded-full border border-white/[0.08] bg-[#141211] p-1 text-xs">
                {(
                  [
                    ["all", "All"],
                    ["video", "Videos"],
                    ["story", "Stories"],
                    ["3d", "3D / HTML"],
                  ] as const
                ).map(([k, label]) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => setFilter(k)}
                    className={`rounded-full px-3 py-1 font-semibold transition ${
                      filter === k ? "bg-white text-black" : "text-stone-400 hover:text-white"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <span className="text-xs text-stone-500">{filteredJobs.length} items</span>
          </div>

          {filteredJobs.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/10 bg-[#141211] p-10 text-center text-sm text-stone-400">
              No projects match this filter yet.
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-4">
              {filteredJobs.map((j) => (
                <ProjectCard key={j.id} job={j} />
              ))}
            </div>
          )}
        </section>

        {/* Starter templates */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-extrabold text-white">Starter templates</h2>
            <Link href="/templates" className="text-xs font-semibold text-stone-400 hover:text-orange-400">Browse all</Link>
          </div>
          <StarterTemplates onSelect={applyTemplate} />
        </section>
      </div>

      {/* Right rail */}
      <RightRail health={health} jobs={jobs} characters={characters} />
    </div>
  );
}
