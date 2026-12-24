"use client";

import { useEffect, useState } from "react";
import { Trash2, Upload } from "lucide-react";
import type { MusicTrack } from "@/lib/types";

export default function MusicPage() {
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const r = await fetch("/api/music", { cache: "no-store" });
    if (r.ok) {
      const d = await r.json();
      setTracks(d.tracks || []);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const upload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setMsg("Uploading…");
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/music", { method: "POST", body: fd });
    if (r.ok) {
      setMsg("Uploaded!");
      setFile(null);
      await load();
    } else {
      setMsg("Upload failed.");
    }
  };

  const del = async (name: string) => {
    await fetch(`/api/music/${encodeURIComponent(name)}`, { method: "DELETE" });
    await load();
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_1fr]">
      <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
        <h1 className="mb-4 text-base font-bold">Upload Background Music</h1>
        <form onSubmit={upload} className="space-y-3 text-sm">
          <input
            type="file"
            accept=".mp3,.wav,.m4a,.ogg"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2 text-xs"
          />
          <button type="submit" disabled={!file} className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-sky-400 py-2.5 font-bold text-slate-950 disabled:opacity-50">
            <Upload className="h-4 w-4" /> Upload Track
          </button>
          {msg && <p className="text-xs text-slate-400">{msg}</p>}
        </form>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-bold">Music Library ({tracks.length})</h2>
        {tracks.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
            No custom tracks yet — the worker uses a soft procedural ambient pad until you upload royalty-free kids music.
          </div>
        ) : (
          tracks.map((t) => (
            <div key={t.name} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-4">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-bold">{t.name}</p>
                <p className="text-xs text-slate-400">{(t.size_bytes / 1048576).toFixed(2)} MB</p>
                <audio controls src={t.url} className="mt-2 h-8 w-full max-w-md" />
              </div>
              <button type="button" onClick={() => del(t.name)} className="rounded-lg border border-slate-700 p-2 text-rose-400 hover:bg-slate-800">
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
