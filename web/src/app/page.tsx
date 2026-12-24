"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Download, ExternalLink, Trash2 } from "lucide-react";
import type { Character, HealthInfo, Job, MusicTrack, PresetInfo, VoiceInfo } from "@/lib/types";

const SIZES = [
  { value: "512x768", label: "9:16 Vertical (512×768 · Fast)" },
  { value: "720x1280", label: "9:16 HD Vertical (720×1280)" },
  { value: "768x512", label: "16:9 Landscape (768×512 · Fast)" },
  { value: "1280x720", label: "16:9 HD Landscape (1280×720)" },
  { value: "768x768", label: "1:1 Square (768×768)" },
];

export default function StudioPage() {
  const [presets, setPresets] = useState<Record<string, PresetInfo>>({});
  const [voices, setVoices] = useState<VoiceInfo[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [characters, setCharacters] = useState<Character[]>([]);
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const lastSig = useRef("");

  const [preset, setPreset] = useState("comfyui-video");
  const [prompt, setPrompt] = useState("");
  const [title, setTitle] = useState("");
  const [characterId, setCharacterId] = useState("");
  const [character, setCharacter] = useState("");
  const [model, setModel] = useState("qwen2.5-coder:7b");
  const [size, setSize] = useState("512x768");
  const [duration, setDuration] = useState(12);
  const [voiceName, setVoiceName] = useState("en-US-AndrewNeural");
  const [musicTrack, setMusicTrack] = useState("");
  const [voice, setVoice] = useState(true);
  const [captions, setCaptions] = useState(true);
  const [music, setMusic] = useState(true);
  const [qaCheck, setQaCheck] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState("");

  const loadJobs = async (force = false) => {
    try {
      const r = await fetch("/api/jobs", { cache: "no-store" });
      if (!r.ok) return;
      const d = await r.json();
      const list: Job[] = d.jobs || [];
      const sig = JSON.stringify(list.map((j) => [j.id, j.status, j.logs?.length || 0, j.output_url, j.size_bytes]));
      if (!force && sig === lastSig.current) return;
      lastSig.current = sig;
      setJobs(list);
    } catch {
      // ignore transient poll errors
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
        setVoices(pData.voices || []);
        setModels(hData.models || []);
        setCharacters(cData.characters || []);
        setTracks(mData.tracks || []);
      } catch {
        // ignore
      }
      await loadJobs(true);
    })();
    const id = setInterval(() => loadJobs(false), 5000);
    return () => clearInterval(id);
  }, []);

  const onPresetChange = (val: string) => {
    setPreset(val);
    const p = presets[val];
    if (p) {
      const def = `${p.width}x${p.height}`;
      if (SIZES.some((s) => s.value === def)) setSize(def);
    }
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setMsg("Queueing job…");
    try {
      const [w, h] = size.split("x").map(Number);
      const r = await fetch("/api/jobs", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          prompt: prompt.trim(),
          title: title.trim() || null,
          preset,
          model,
          duration: Number(duration) || 12,
          width: w || 512,
          height: h || 768,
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
      if (!r.ok) throw new Error(await r.text());
      const created = await r.json();
      setMsg(`Queued job ${created.id}`);
      setPrompt("");
      setTitle("");
      await loadJobs(true);
    } catch (err) {
      setMsg(`Error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSubmitting(false);
    }
  };

  const onDelete = async (id: string) => {
    await fetch(`/api/jobs/${encodeURIComponent(id)}`, { method: "DELETE" });
    await loadJobs(true);
  };

  const badge = (s: string) =>
    s === "done"
      ? "bg-emerald-500/15 text-emerald-400"
      : s === "failed"
      ? "bg-rose-500/15 text-rose-400"
      : "bg-sky-500/15 text-sky-400";

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[400px_1fr]">
      <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
        <h2 className="mb-4 text-base font-bold">Generate New Video</h2>
        <form onSubmit={onSubmit} className="space-y-3 text-sm">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Preset</label>
            <select value={preset} onChange={(e) => onPresetChange(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2">
              {Object.entries(presets).map(([k, v]) => (
                <option key={k} value={k}>{v.name}</option>
              ))}
            </select>
            {presets[preset] && <p className="mt-1 text-xs text-slate-400">{presets[preset].description}</p>}
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Video Prompt</label>
            <textarea
              required
              rows={4}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="e.g. A cute baby dinosaur helps a tiny bird learn to fly under a glowing rainbow."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Title (optional)</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-generated if blank" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Saved Character (optional)</label>
            <select
              value={characterId}
              onChange={(e) => {
                setCharacterId(e.target.value);
                const ch = characters.find((c) => c.id === e.target.value);
                if (ch) setCharacter(ch.description);
              }}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2"
            >
              <option value="">None (custom below)</option>
              {characters.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            <input
              value={character}
              onChange={(e) => setCharacter(e.target.value)}
              placeholder="Or type consistent character look…"
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-400">Render Size</label>
              <select value={size} onChange={(e) => setSize(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs">
                {SIZES.map((s) => (
                  <option key={s.value} value={s.value}>{s.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-400">Duration (s)</label>
              <input type="number" min={4} max={30} value={duration} onChange={(e) => setDuration(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-400">Ollama Model</label>
              <select value={model} onChange={(e) => setModel(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs">
                {models.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-400">Voice</label>
              <select value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs">
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>{v.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Background Music</label>
            <select value={musicTrack} onChange={(e) => setMusicTrack(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs">
              <option value="">Auto (random uploaded track or ambient pad)</option>
              {tracks.map((t) => (
                <option key={t.name} value={t.name}>{t.name}</option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1 text-xs font-semibold">
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2">
              <input type="checkbox" checked={voice} onChange={(e) => setVoice(e.target.checked)} className="accent-sky-400" /> Voiceover
            </label>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2">
              <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} className="accent-sky-400" /> Captions
            </label>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2">
              <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} className="accent-sky-400" /> Music
            </label>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2">
              <input type="checkbox" checked={qaCheck} onChange={(e) => setQaCheck(e.target.checked)} className="accent-sky-400" /> Vision QA Retry
            </label>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-gradient-to-r from-sky-400 to-indigo-400 py-3 text-sm font-extrabold text-slate-950 hover:opacity-95 disabled:opacity-50"
          >
            {submitting ? "Queueing…" : "Generate Video"}
          </button>
          {msg && <p className="text-xs text-slate-400">{msg}</p>}
        </form>
      </section>

      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold">Jobs & Rendered Videos ({jobs.length})</h2>
        </div>
        {jobs.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center text-sm text-slate-400">
            No videos yet. Submit a prompt on the left!
          </div>
        ) : (
          jobs.map((j) => {
            const jobTitle = j.storyboard?.title || j.title || j.prompt.slice(0, 60);
            return (
              <article key={j.id} className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <Link href={`/jobs/${j.id}`} className="text-base font-bold hover:text-sky-400">
                      {jobTitle}
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-400">
                      {j.preset} · {j.model} · {j.duration}s ({j.width}×{j.height})
                      {j.size_bytes ? ` · ${(j.size_bytes / 1048576).toFixed(2)} MB` : ""}
                    </p>
                  </div>
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase ${badge(j.status)}`}>
                    {j.status}
                  </span>
                </div>

                {j.status === "done" && j.output_url && (
                  <video controls preload="metadata" src={j.output_url} className="mt-3 max-h-80 w-full rounded-xl bg-black" />
                )}

                {j.error && <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-rose-400">{j.error}</pre>}

                <div className="mt-3 flex flex-wrap items-center gap-2 text-xs font-semibold">
                  <Link href={`/jobs/${j.id}`} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 hover:bg-slate-800">
                    <ExternalLink className="h-3.5 w-3.5" /> Beats & QA
                  </Link>
                  {j.output_url && (
                    <a href={j.output_url} download className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-sky-400 hover:bg-slate-800">
                      <Download className="h-3.5 w-3.5" /> MP4
                    </a>
                  )}
                  {j.thumbnail_url && (
                    <a href={j.thumbnail_url} download className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-emerald-400 hover:bg-slate-800">
                      <Download className="h-3.5 w-3.5" /> Thumbnail
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={() => onDelete(j.id)}
                    className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-rose-400 hover:bg-slate-800"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </button>
                </div>
              </article>
            );
          })
        )}
      </section>
    </div>
  );
}
