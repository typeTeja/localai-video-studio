"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Film, Loader2, Server, Sparkles, Zap } from "lucide-react";
import { ACTIVE_STATUSES, engineLabel, jobTitle, timeAgo, useJobs } from "@/lib/useJobs";
import type { HealthInfo, Job } from "@/lib/types";

function Thumb({ job, className }: { job: Job; className: string }) {
  return job.thumbnail_url ? (
    <img src={job.thumbnail_url} alt="" className={`${className} bg-black object-cover`} />
  ) : (
    <div className={`${className} flex items-center justify-center bg-gradient-to-br from-orange-950/50 to-stone-950`}>
      <Film className="h-5 w-5 text-orange-400/70" />
    </div>
  );
}

export default function QueuePage() {
  const { jobs, loading } = useJobs(3000);
  const [health, setHealth] = useState<HealthInfo | null>(null);

  useEffect(() => {
    let on = true;
    const load = async () => {
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        if (on && r.ok) setHealth(await r.json());
      } catch {
        // ignore
      }
    };
    load();
    const id = setInterval(load, 6000);
    return () => {
      on = false;
      clearInterval(id);
    };
  }, []);

  const active = jobs.filter((j) => ACTIVE_STATUSES.includes(j.status));
  const running = active.find((j) => j.id === health?.active_job_id) || active.find((j) => j.status !== "queued");
  const waiting = active.filter((j) => j.id !== running?.id);
  const finished = jobs.filter((j) => !ACTIVE_STATUSES.includes(j.status)).slice(0, 8);
  const pct = running ? Math.max(5, running.progress || 5) : 0;

  const servers = [
    { name: "S1 · Control, S3 & DB", ok: !!(health?.db_ok && health?.s3_ok && health?.redis_ok), text: "Postgres · Redis · S3" },
    { name: "S2 · Brain & Vision QA", ok: !!health?.ollama_ok, text: "Ollama · Gemma" },
    {
      name: "S3 · Video GPU",
      ok: !!health?.comfyui_ok,
      text: health?.wan22_ok ? "Wan 2.2 + Flux.2" : "LTX + Flux.2",
    },
  ];

  return (
    <div className="space-y-6">
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
              <Zap className="h-3.5 w-3.5 text-orange-400" />
              Live render queue · refreshes every 3s
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">Render queue</h1>
            <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
              Watch the 3-server cluster work through your jobs, one GPU render at a time.
            </p>
          </div>
          <Link
            href="/#composer"
            className="inline-flex items-center gap-2 self-start rounded-full bg-white px-4 py-2.5 text-xs font-extrabold text-black hover:bg-stone-200"
          >
            <Sparkles className="h-3.5 w-3.5" /> New project
          </Link>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {servers.map((s) => (
          <div key={s.name} className="flex items-center justify-between rounded-2xl border border-white/[0.08] bg-[#141211] p-4">
            <div className="flex items-center gap-3">
              <Server className="h-4 w-4 text-orange-400" />
              <div>
                <div className="text-xs font-bold text-white">{s.name}</div>
                <div className="text-[11px] text-stone-400">{s.text}</div>
              </div>
            </div>
            <span className={`text-[11px] font-bold ${s.ok ? "text-emerald-400" : health ? "text-rose-400" : "text-amber-400"}`}>
              {s.ok ? "Online" : health ? "Offline" : "Checking"}
            </span>
          </div>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1fr_380px]">
        <section className="space-y-4">
          <h2 className="text-lg font-extrabold text-white">Now rendering</h2>
          {loading ? (
            <div className="h-56 animate-pulse rounded-3xl border border-white/[0.06] bg-[#141211]" />
          ) : running ? (
            <Link
              href={`/jobs/${running.id}`}
              className="panel-glow block space-y-4 rounded-3xl border border-orange-500/30 p-5 transition hover:border-orange-500/50"
            >
              <div className="flex flex-col gap-4 sm:flex-row">
                <Thumb job={running} className="h-44 w-full shrink-0 rounded-2xl sm:w-32" />
                <div className="min-w-0 flex-1 space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="truncate text-base font-extrabold text-white">{jobTitle(running)}</div>
                      <div className="text-[11px] text-stone-400">
                        {engineLabel(running)} · {running.width}×{running.height} · {running.duration}s
                      </div>
                    </div>
                    <span className="text-3xl font-extrabold text-white">{pct}%</span>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-orange-200">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    {running.stage || "Working…"}
                  </div>
                  <progress value={pct} max={100} className="h-2 w-full overflow-hidden rounded-full" />
                  <pre className="max-h-28 overflow-hidden rounded-xl bg-black/50 p-3 text-[11px] whitespace-pre-wrap text-stone-400">
                    {(running.logs || []).slice(-4).join("\n") || "Waiting for first log line…"}
                  </pre>
                </div>
              </div>
            </Link>
          ) : (
            <div className="rounded-3xl border border-dashed border-white/12 bg-[#141211] p-10 text-center">
              <CheckCircle2 className="mx-auto mb-2 h-7 w-7 text-emerald-400" />
              <p className="text-sm font-bold text-white">All clear — the cluster is idle</p>
              <p className="mt-1 text-xs text-stone-400">Start a new video from the Composer.</p>
            </div>
          )}

          <h2 className="pt-2 text-lg font-extrabold text-white">
            Up next <span className="text-sm font-semibold text-stone-400">({waiting.length})</span>
          </h2>
          {waiting.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-white/10 bg-[#141211] p-5 text-center text-xs text-stone-400">
              Nothing waiting in line.
            </p>
          ) : (
            <ol className="space-y-2">
              {waiting.map((j, i) => (
                <li key={j.id}>
                  <Link
                    href={`/jobs/${j.id}`}
                    className="flex items-center gap-3 rounded-2xl border border-white/[0.08] bg-[#141211] p-3 hover:border-white/15"
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white/[0.06] text-xs font-extrabold text-stone-300">
                      {i + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-bold text-white">{jobTitle(j)}</div>
                      <div className="truncate text-[11px] text-stone-400">
                        {engineLabel(j)} · {j.duration}s · {j.stage || "Queued"}
                      </div>
                    </div>
                    <span className="text-[11px] font-bold text-orange-300">{j.progress ?? 0}%</span>
                  </Link>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-extrabold text-white">Recently finished</h2>
            <Link href="/projects" className="text-[11px] font-semibold text-stone-400 hover:text-orange-400">
              All projects
            </Link>
          </div>
          {finished.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-white/10 bg-[#141211] p-5 text-center text-xs text-stone-400">
              No finished renders yet.
            </p>
          ) : (
            <div className="space-y-2">
              {finished.map((j) => (
                <Link
                  key={j.id}
                  href={`/jobs/${j.id}`}
                  className="flex items-center gap-3 rounded-2xl border border-white/[0.08] bg-[#141211] p-2.5 hover:border-white/15"
                >
                  <Thumb job={j} className="h-12 w-9 shrink-0 rounded-lg" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-bold text-white">{jobTitle(j)}</div>
                    <div className="text-[11px] text-stone-400">{timeAgo(j.updated_at)}</div>
                  </div>
                  {j.status === "done" ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-label="Ready" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" aria-label="Failed" />
                  )}
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
