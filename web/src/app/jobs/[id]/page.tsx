"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, RefreshCw, XCircle } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import type { Job } from "@/lib/types";

export default function JobDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [job, setJob] = useState<Job | null>(null);
  const [retrying, setRetrying] = useState<number | null>(null);
  const [edits, setEdits] = useState<Record<number, { image_prompt: string; motion_prompt: string }>>({});

  const load = async () => {
    const r = await fetch(`/api/jobs/${id}`, { cache: "no-store" });
    if (r.ok) {
      const data: Job = await r.json();
      setJob(data);
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [id]);

  const retryBeat = async (idx: number) => {
    setRetrying(idx);
    try {
      const e = edits[idx];
      await fetch(`/api/jobs/${id}/beats/${idx}/retry`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          image_prompt: e?.image_prompt || null,
          motion_prompt: e?.motion_prompt || null,
        }),
      });
      await load();
    } finally {
      setRetrying(null);
    }
  };

  if (!job) return <div className="p-8 text-sm text-slate-400">Loading job…</div>;

  const sb = job.storyboard || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/" className="mb-2 inline-flex items-center gap-1 text-xs font-semibold text-slate-400 hover:text-white">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Studio
          </Link>
          <h1 className="text-2xl font-extrabold">{sb.title || job.title || job.prompt.slice(0, 60)}</h1>
          <p className="text-xs text-slate-400">{job.preset} · {job.model} · {job.duration}s ({job.width}×{job.height}) · Status: {job.status}</p>
        </div>
      </div>

      {job.output_url && job.status === "done" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_360px]">
          <video controls src={job.output_url} className="max-h-[480px] w-full rounded-2xl border border-slate-800 bg-black" />
          <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-4 text-sm">
            <h2 className="font-bold">YouTube Metadata</h2>
            {sb.youtube_title && (
              <div>
                <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
                  <span>Title</span>
                  <CopyButton text={sb.youtube_title} />
                </div>
                <p className="rounded-lg bg-slate-950 p-2 text-xs">{sb.youtube_title}</p>
              </div>
            )}
            {sb.youtube_description && (
              <div>
                <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
                  <span>Description</span>
                  <CopyButton text={sb.youtube_description} />
                </div>
                <p className="rounded-lg bg-slate-950 p-2 text-xs">{sb.youtube_description}</p>
              </div>
            )}
            {sb.youtube_tags && sb.youtube_tags.length > 0 && (
              <div>
                <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
                  <span>Tags</span>
                  <CopyButton text={sb.youtube_tags.join(", ")} />
                </div>
                <p className="rounded-lg bg-slate-950 p-2 text-xs">{sb.youtube_tags.join(", ")}</p>
              </div>
            )}
            {job.thumbnail_url && (
              <a href={job.thumbnail_url} download className="block rounded-lg border border-slate-700 px-3 py-2 text-center text-xs font-bold text-emerald-400 hover:bg-slate-800">
                Download Thumbnail PNG
              </a>
            )}
          </div>
        </div>
      )}

      {(job.beats || []).length > 0 && (
        <section>
          <h2 className="mb-3 text-base font-bold">Storyboard Beats & Vision QA</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {(job.beats || []).map((b) => {
              const cur = edits[b.beat_index] || { image_prompt: b.image_prompt || "", motion_prompt: b.motion_prompt || "" };
              return (
                <div key={b.beat_index} className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold">Beat {b.beat_index + 1}: {b.heading}</span>
                    {b.qa_pass === true && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-bold text-emerald-400">
                        <CheckCircle2 className="h-3 w-3" /> QA PASS
                      </span>
                    )}
                    {b.qa_pass === false && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-rose-400">
                        <XCircle className="h-3 w-3" /> QA FAIL
                      </span>
                    )}
                  </div>
                  {b.image_file && (
                    <img src={`/outputs/${b.image_file}`} alt={b.heading || "beat"} className="h-48 w-full rounded-lg object-cover bg-black" />
                  )}
                  <p className="text-xs text-slate-300">{b.caption}</p>
                  {b.qa_reason && <p className="text-[11px] text-slate-400">QA: {b.qa_reason}</p>}
                  {job.preset === "comfyui-video" && (
                    <div className="space-y-2 pt-1">
                      <textarea
                        rows={2}
                        value={cur.motion_prompt}
                        onChange={(e) => setEdits({ ...edits, [b.beat_index]: { ...cur, motion_prompt: e.target.value } })}
                        placeholder="Edit motion prompt…"
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2 text-xs"
                      />
                      <button
                        type="button"
                        disabled={retrying === b.beat_index}
                        onClick={() => retryBeat(b.beat_index)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-bold text-sky-300 hover:bg-sky-500/20 disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Retry This Beat
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
        <h2 className="mb-2 text-sm font-bold">Original Prompt & Logs</h2>
        <pre className="mb-3 overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300 whitespace-pre-wrap">{job.prompt}</pre>
        <pre className="max-h-72 overflow-y-auto overflow-x-auto rounded-lg bg-slate-950 p-3 text-[11px] text-slate-400 whitespace-pre-wrap">
          {(job.logs || []).join("\n")}
        </pre>
      </section>
    </div>
  );
}
