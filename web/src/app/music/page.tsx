"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  Disc3,
  Download,
  FileAudio,
  Music,
  Pause,
  Play,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  X,
} from "lucide-react";
import type { MusicTrack } from "@/lib/types";

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1048576).toFixed(2)} MB`;
}

function formatClock(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s < 10 ? "0" : ""}${s}`;
}

function extBadge(name: string): string {
  const idx = name.lastIndexOf(".");
  return idx >= 0 ? name.slice(idx + 1).toUpperCase() : "AUDIO";
}

export default function MusicPage() {
  const formHeadingId = useId();
  const dialogHeadingId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [extFilter, setExtFilter] = useState<"ALL" | "MP3" | "WAV" | "OTHER">("ALL");

  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [statusMsg, setStatusMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const [playingTrack, setPlayingTrack] = useState<string | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  const [pendingDelete, setPendingDelete] = useState<MusicTrack | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = async () => {
    try {
      const r = await fetch("/api/music", { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        setTracks(d.tracks || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  const totalBytes = useMemo(() => tracks.reduce((acc, t) => acc + (t.size_bytes || 0), 0), [tracks]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tracks.filter((t) => {
      if (q && !t.name.toLowerCase().includes(q)) return false;
      const ext = extBadge(t.name);
      if (extFilter === "MP3" && ext !== "MP3") return false;
      if (extFilter === "WAV" && ext !== "WAV") return false;
      if (extFilter === "OTHER" && (ext === "MP3" || ext === "WAV")) return false;
      return true;
    });
  }, [tracks, query, extFilter]);

  const pickFile = (candidate: File | null) => {
    if (!candidate) return;
    const lower = candidate.name.toLowerCase();
    if (![".mp3", ".wav", ".m4a", ".ogg"].some((ext) => lower.endsWith(ext))) {
      setStatusMsg({ kind: "err", text: "Unsupported format. Choose an .mp3, .wav, .m4a, or .ogg audio file." });
      return;
    }
    if (candidate.size > 25 * 1024 * 1024) {
      setStatusMsg({ kind: "err", text: "File exceeds 25 MB limit. Trim or compress to MP3/M4A first." });
      return;
    }
    setFile(candidate);
    setStatusMsg(null);
  };

  const upload = (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setStatusMsg({ kind: "err", text: "Select or drop an audio track first." });
      return;
    }
    setUploading(true);
    setUploadPct(0);
    setStatusMsg(null);

    const fd = new FormData();
    fd.append("file", file);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/music");
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) {
        setUploadPct(Math.round((ev.loaded / ev.total) * 100));
      }
    };
    xhr.onload = async () => {
      setUploading(false);
      if (xhr.status >= 200 && xhr.status < 300) {
        const uploadedName = file.name;
        setFile(null);
        setUploadPct(100);
        setStatusMsg({ kind: "ok", text: `Uploaded "${uploadedName}" and synced to SeaweedFS S3.` });
        await load();
      } else {
        setStatusMsg({ kind: "err", text: `Upload failed (${xhr.status}): ${xhr.responseText || "Server error"}` });
      }
    };
    xhr.onerror = () => {
      setUploading(false);
      setStatusMsg({ kind: "err", text: "Network error during upload." });
    };
    xhr.send(fd);
  };

  const togglePlay = (track: MusicTrack) => {
    if (playingTrack === track.name && audioRef.current) {
      audioRef.current.pause();
      setPlayingTrack(null);
      return;
    }
    if (audioRef.current) {
      audioRef.current.pause();
    }
    const audio = new Audio(track.url);
    audioRef.current = audio;
    setPlayingTrack(track.name);
    setCurrentTime(0);
    setDuration(0);

    audio.addEventListener("loadedmetadata", () => setDuration(audio.duration || 0));
    audio.addEventListener("timeupdate", () => setCurrentTime(audio.currentTime || 0));
    audio.addEventListener("ended", () => {
      setPlayingTrack(null);
      setCurrentTime(0);
    });
    audio.play().catch(() => {
      setPlayingTrack(null);
      setStatusMsg({ kind: "err", text: `Could not stream "${track.name}".` });
    });
  };

  const seek = (sec: number) => {
    if (audioRef.current) {
      audioRef.current.currentTime = sec;
      setCurrentTime(sec);
    }
  };

  const askDelete = (t: MusicTrack) => {
    setPendingDelete(t);
    dialogRef.current?.showModal();
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      if (playingTrack === pendingDelete.name && audioRef.current) {
        audioRef.current.pause();
        setPlayingTrack(null);
      }
      await fetch(`/api/music/${encodeURIComponent(pendingDelete.name)}`, { method: "DELETE" });
      dialogRef.current?.close();
      setStatusMsg({ kind: "ok", text: `Deleted "${pendingDelete.name}" from S3 & studio library.` });
      setPendingDelete(null);
      await load();
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Hero header */}
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
              <Music className="h-3.5 w-3.5 text-orange-400" />
              Soundtrack Deck · SeaweedFS S3 · Auto -14 dB Voice Ducking
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
              Background Music Library
            </h1>
            <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
              Upload royalty-free loops and kids soundtracks once. FFmpeg automatically loops, trims, fades out, and
              ducks background music beneath your neural voiceover during final assembly.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 px-4 py-2.5">
              <div className="text-[10px] font-bold tracking-wider text-stone-400 uppercase">Tracks</div>
              <div className="text-lg font-extrabold text-white">{tracks.length}</div>
            </div>
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 px-4 py-2.5">
              <div className="text-[10px] font-bold tracking-wider text-stone-400 uppercase">Storage</div>
              <div className="text-lg font-extrabold text-white">{formatBytes(totalBytes)}</div>
            </div>
            <Link
              href="/#composer"
              className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-xs font-extrabold text-black transition hover:bg-stone-200"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Open Composer
            </Link>
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[400px_1fr]">
        {/* Left column: Drag & Drop Uploader */}
        <section className="space-y-4 self-start">
          <div className="panel-glow rounded-3xl border border-white/[0.08] p-5 sm:p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 id={formHeadingId} className="flex items-center gap-2 text-base font-extrabold text-white">
                <Upload className="h-4 w-4 text-orange-400" />
                Upload Soundtrack
              </h2>
              <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[10px] font-semibold text-stone-400">
                Max 25 MB
              </span>
            </div>

            <form onSubmit={upload} aria-labelledby={formHeadingId} className="space-y-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  pickFile(e.dataTransfer.files?.[0] || null);
                }}
                className={`relative rounded-2xl border-2 border-dashed p-6 text-center transition ${
                  dragActive
                    ? "border-orange-400 bg-orange-500/12"
                    : "border-white/12 bg-black/35 hover:border-orange-500/40 hover:bg-black/50"
                }`}
              >
                <input
                  id="music-upload-input"
                  name="file"
                  type="file"
                  accept=".mp3,.wav,.m4a,.ogg"
                  onChange={(e) => pickFile(e.target.files?.[0] || null)}
                  className="visually-hidden"
                />
                <label
                  htmlFor="music-upload-input"
                  className="flex cursor-pointer flex-col items-center gap-2.5"
                >
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-500/15 text-orange-400">
                    <FileAudio className="h-6 w-6" />
                  </div>
                  <div>
                    <span className="text-xs font-extrabold text-white underline decoration-orange-400/70 underline-offset-4">
                      Choose an audio file
                    </span>
                    <span className="text-xs text-stone-400"> or drag &amp; drop here</span>
                  </div>
                  <span className="text-[11px] text-stone-500">MP3, WAV, M4A, or OGG · Auto-synced to S3</span>
                </label>
              </div>

              {file && (
                <div className="flex items-center justify-between gap-3 rounded-2xl border border-orange-500/30 bg-orange-500/10 px-3.5 py-2.5 text-xs">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span className="rounded-lg bg-orange-500 px-2 py-0.5 text-[10px] font-extrabold text-black">
                      {extBadge(file.name)}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate font-bold text-white">{file.name}</p>
                      <p className="text-[11px] text-orange-200/80">{formatBytes(file.size)}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setFile(null)}
                    aria-label="Clear selected file"
                    className="rounded-lg p-1 text-orange-200 hover:bg-black/30"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}

              {uploading && (
                <div className="space-y-1.5 text-xs">
                  <div className="flex items-center justify-between text-stone-300">
                    <span>Uploading to studio &amp; S3…</span>
                    <span className="font-bold text-orange-300">{uploadPct}%</span>
                  </div>
                  <progress value={uploadPct} max={100} className="h-2 w-full overflow-hidden rounded-full" />
                </div>
              )}

              <button
                type="submit"
                disabled={uploading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-orange-500 to-amber-500 px-4 py-3 text-sm font-extrabold text-black shadow-lg shadow-orange-950/40 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-white disabled:opacity-50"
              >
                <Upload className="h-4 w-4" />
                {uploading ? `Uploading (${uploadPct}%)…` : "Upload Track"}
              </button>

              <div role="status" aria-live="polite" className="min-h-4">
                {statusMsg && (
                  <p
                    className={`rounded-xl border px-3 py-2 text-xs font-medium ${
                      statusMsg.kind === "ok"
                        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                        : "border-rose-500/30 bg-rose-500/10 text-rose-200"
                    }`}
                  >
                    {statusMsg.text}
                  </p>
                )}
              </div>
            </form>
          </div>

          {/* Built-in procedural pad info */}
          <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4 text-xs">
            <div className="flex items-center gap-2 font-bold text-white">
              <Volume2 className="h-4 w-4 text-orange-400" />
              Built-in Procedural Ambient Pad
            </div>
            <p className="mt-1.5 leading-relaxed text-stone-400">
              When <strong className="text-stone-200">Auto</strong> music is selected in Composer, EmberFrame picks randomly
              from your uploaded tracks — or synthesizes a warm stereo harmonic pad if your library is empty. For Kids
              Shorts, instrumental loops around <strong className="text-stone-200">95–115 BPM</strong> keep narration crystal clear.
            </p>
          </div>
        </section>

        {/* Right column: Soundtrack Deck */}
        <section className="space-y-4">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-extrabold text-white">
                Soundtrack Deck{" "}
                <span className="ml-1 text-sm font-semibold text-stone-400">({filtered.length})</span>
              </h2>
              <div className="flex items-center gap-1 rounded-full border border-white/[0.08] bg-[#141211] p-1 text-[11px]">
                {(["ALL", "MP3", "WAV", "OTHER"] as const).map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => setExtFilter(f)}
                    className={`rounded-full px-2.5 py-0.5 font-bold transition ${
                      extFilter === f ? "bg-white text-black" : "text-stone-400 hover:text-white"
                    }`}
                  >
                    {f === "ALL" ? "All" : f === "OTHER" ? "M4A / OGG" : f}
                  </button>
                ))}
              </div>
            </div>

            <search className="w-full sm:w-64">
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-stone-400" />
                <label htmlFor="music-search" className="visually-hidden">
                  Search music tracks
                </label>
                <input
                  id="music-search"
                  name="q"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search filename…"
                  autocorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  className="w-full rounded-full border border-white/10 bg-[#141211] py-2 pr-3.5 pl-9 text-xs text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
                />
              </div>
            </search>
          </div>

          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((n) => (
                <div key={n} className="h-24 animate-pulse rounded-2xl border border-white/[0.06] bg-[#141211]" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-white/12 bg-[#141211] p-10 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-500/12 text-orange-400">
                <Disc3 className="h-6 w-6" />
              </div>
              <h3 className="text-sm font-extrabold text-white">
                {tracks.length === 0 ? "No custom soundtracks uploaded yet" : "No tracks match this filter"}
              </h3>
              <p className="mx-auto mt-1 max-w-md text-xs text-stone-400">
                {tracks.length === 0
                  ? "Drop an upbeat .mp3 or .wav loop on the left to build your channel's signature sound. Until then, videos automatically use the soft ambient pad."
                  : "Switch filter tabs or clear your search query to see all uploaded audio."}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {filtered.map((t) => {
                const isPlaying = playingTrack === t.name;
                return (
                  <article
                    key={t.name}
                    className={`rounded-2xl border p-4 transition ${
                      isPlaying
                        ? "border-orange-500/50 bg-[#1a1512] shadow-lg shadow-orange-950/20"
                        : "border-white/[0.08] bg-[#141211] hover:border-white/15 hover:bg-[#181513]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex min-w-0 flex-1 items-center gap-3.5">
                        <button
                          type="button"
                          onClick={() => togglePlay(t)}
                          aria-label={isPlaying ? `Pause ${t.name}` : `Play ${t.name}`}
                          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl transition focus-visible:outline-2 focus-visible:outline-white ${
                            isPlaying
                              ? "bg-orange-500 text-black shadow-md shadow-orange-500/30"
                              : "border border-white/10 bg-white/[0.05] text-white hover:border-orange-500/40 hover:text-orange-300"
                          }`}
                        >
                          {isPlaying ? <Pause className="h-4 w-4 fill-current" /> : <Play className="ml-0.5 h-4 w-4 fill-current" />}
                        </button>

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <h3 className="truncate text-sm font-extrabold text-white">{t.name}</h3>
                            <span className="shrink-0 rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 text-[10px] font-bold text-stone-300">
                              {extBadge(t.name)}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-stone-400">
                            {formatBytes(t.size_bytes)} · S3 Stream Ready
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <Link
                          href={`/?musicTrack=${encodeURIComponent(t.name)}#composer`}
                          className="inline-flex items-center gap-1 rounded-full border border-orange-500/40 bg-orange-500/15 px-3 py-1.5 text-[11px] font-bold text-orange-200 transition hover:bg-orange-500 hover:text-black focus-visible:outline-2 focus-visible:outline-orange-400"
                        >
                          Use in Video <ArrowRight className="h-3 w-3" />
                        </Link>
                        <a
                          href={t.url}
                          download={t.name}
                          aria-label={`Download ${t.name}`}
                          className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-2 text-stone-300 transition hover:bg-white/[0.08] hover:text-white focus-visible:outline-2 focus-visible:outline-orange-400"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </a>
                        <button
                          type="button"
                          onClick={() => askDelete(t)}
                          aria-label={`Delete ${t.name}`}
                          className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-2 text-stone-400 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300 focus-visible:outline-2 focus-visible:outline-orange-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    {isPlaying && (
                      <div className="mt-3 flex items-center gap-3 border-t border-white/[0.07] pt-3 text-[11px] text-stone-300">
                        <span className="w-9 font-mono text-orange-300">{formatClock(currentTime)}</span>
                        <label htmlFor={`seek-${t.name}`} className="visually-hidden">
                          Seek playback position
                        </label>
                        <input
                          id={`seek-${t.name}`}
                          type="range"
                          min={0}
                          max={duration || 100}
                          step={0.1}
                          value={currentTime}
                          onChange={(e) => seek(Number(e.target.value))}
                          className="h-1.5 flex-1 cursor-pointer"
                        />
                        <span className="w-9 text-right font-mono text-stone-400">{formatClock(duration)}</span>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Native accessible confirmation modal */}
      <dialog
        ref={dialogRef}
        aria-labelledby={dialogHeadingId}
        className="m-auto w-full max-w-md rounded-3xl border border-white/12 bg-[#161312] p-6 text-[#f5f2ee] shadow-2xl"
      >
        <h1 id={dialogHeadingId} className="text-base font-extrabold text-white">
          Delete track &ldquo;{pendingDelete?.name}&rdquo;?
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-stone-300">
          This removes the audio file from both your render node and SeaweedFS S3 bucket. Previously rendered MP4 videos
          are unaffected.
        </p>
        <form method="dialog" className="mt-5 flex items-center justify-end gap-2.5">
          <button
            value="cancel"
            autoFocus
            className="rounded-xl border border-white/12 bg-white/[0.05] px-4 py-2 text-xs font-bold text-stone-200 transition hover:bg-white/[0.1] focus-visible:outline-2 focus-visible:outline-orange-400"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={confirmDelete}
            className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-extrabold text-white transition hover:bg-rose-400 focus-visible:outline-2 focus-visible:outline-white disabled:opacity-50"
          >
            {deleting ? "Deleting…" : "Delete Track"}
          </button>
        </form>
      </dialog>
    </div>
  );
}
