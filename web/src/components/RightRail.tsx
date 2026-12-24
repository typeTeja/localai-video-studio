"use client";

import Link from "next/link";
import { Film, Plus, Server, User } from "lucide-react";
import type { Character, HealthInfo, Job } from "@/lib/types";

export function RightRail({
  health,
  jobs,
  characters,
}: {
  health: HealthInfo | null;
  jobs: Job[];
  characters: Character[];
}) {
  const activeJobs = jobs.filter((j) => j.status === "queued" || j.status === "generating" || j.status === "rendering");
  const primaryActive = activeJobs[0];
  const queued = activeJobs.slice(1, 4);
  const activePct = primaryActive ? Math.max(5, primaryActive.progress || 8) : 0;

  // Build 10-day bar chart from real job timestamps
  const days = Array.from({ length: 10 }, (_, idx) => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - (9 - idx));
    const start = d.getTime() / 1000;
    const end = start + 86400;
    const count = jobs.filter((j) => j.created_at >= start && j.created_at < end).length;
    return { label: d.toLocaleDateString(undefined, { month: "short", day: "numeric" }), count };
  });
  const maxCount = Math.max(1, ...days.map((d) => d.count));
  const recentLogs = jobs
    .flatMap((j) => (j.logs || []).slice(-2).map((line) => ({ id: j.id, line })))
    .slice(0, 4);

  return (
    <aside id="queue" className="w-full space-y-4 xl:w-[316px] xl:shrink-0">
      {/* Render queue with real 0-100% progress */}
      <div className="panel-glow rounded-2xl border border-white/[0.08] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Render queue</h3>
          <span className="text-xs font-bold text-orange-400">
            {activeJobs.length > 0 ? `${activeJobs.length} active` : "Idle"}
          </span>
        </div>

        {primaryActive ? (
          <Link href={`/jobs/${primaryActive.id}`} className="block space-y-2.5">
            <div className="relative h-28 overflow-hidden rounded-xl border border-white/[0.08] bg-stone-900">
              {primaryActive.thumbnail_url ? (
                <img src={primaryActive.thumbnail_url} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full items-center justify-center bg-gradient-to-br from-orange-950/50 to-stone-950">
                  <Film className="h-7 w-7 text-orange-400/70" />
                </div>
              )}
              <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-bold text-orange-300 backdrop-blur">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-orange-400" />
                {primaryActive.engine === "wan22" ? "Wan 2.2 5B" : primaryActive.preset}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate font-bold text-white">
                {primaryActive.storyboard?.title || primaryActive.title || primaryActive.prompt.slice(0, 26)}
              </span>
              <span className="shrink-0 text-base font-extrabold text-white">{activePct}%</span>
            </div>
            {primaryActive.stage && (
              <p className="truncate text-[11px] text-stone-400">{primaryActive.stage}</p>
            )}
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full rounded-full bg-gradient-to-r from-orange-500 to-amber-300 transition-all duration-500"
                style={{ width: `${activePct}%` }}
              />
            </div>
          </Link>
        ) : (
          <p className="rounded-xl border border-dashed border-white/10 py-6 text-center text-xs text-stone-400">
            No active renders — 3-server cluster ready.
          </p>
        )}

        {queued.length > 0 && (
          <div className="mt-3 space-y-2 border-t border-white/[0.06] pt-3">
            {queued.map((q, idx) => (
              <Link key={q.id} href={`/jobs/${q.id}`} className="flex items-center justify-between text-xs text-stone-300 hover:text-white">
                <span className="truncate">{q.storyboard?.title || q.title || q.prompt.slice(0, 24)}</span>
                <span className="text-[11px] text-stone-500">#{idx + 2}</span>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* 3-Server Cluster Health */}
      <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4 space-y-2.5">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-white">
            <Server className="h-3.5 w-3.5 text-orange-400" /> 3-Server Cluster
          </h3>
          <span className="text-[11px] font-semibold text-emerald-400">v{health?.version || "5.0"}</span>
        </div>
        <div className="space-y-1.5 text-[11px]">
          <div className="flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-1.5">
            <span className="text-stone-300">S1 · Control / S3 / DB</span>
            <span className={health?.db_ok && health?.s3_ok ? "font-bold text-emerald-400" : "text-amber-400"}>
              {health?.db_ok && health?.s3_ok ? "S3 + PG + Redis OK" : "Checking"}
            </span>
          </div>
          <div className="flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-1.5">
            <span className="text-stone-300">S2 · Brain & QA (1660S)</span>
            <span className={health?.ollama_ok ? "font-bold text-emerald-400" : "text-rose-400"}>
              {health?.ollama_ok ? "Ollama + Gemma4 OK" : "Offline"}
            </span>
          </div>
          <div className="flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-1.5">
            <span className="text-stone-300">S3 · Video GPU (3050)</span>
            <span className={health?.comfyui_ok ? "font-bold text-emerald-400" : "text-rose-400"}>
              {health?.wan22_ok ? "Wan 2.2 + Flux.2 OK" : health?.comfyui_ok ? "LTX + Flux.2 OK" : "Offline"}
            </span>
          </div>
        </div>
      </div>

      {/* Studio activity chart */}
      <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4">
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Studio activity</h3>
          <span className="text-[11px] text-stone-400">SeaweedFS S3</span>
        </div>
        <div className="flex items-baseline gap-1.5">
          <span className="text-3xl font-extrabold tracking-tight text-white">{jobs.length}</span>
          <span className="text-xs text-stone-400">videos archived</span>
        </div>

        <div className="mt-4 flex h-14 items-end gap-1.5">
          {days.map((d, i) => {
            const pct = Math.max(10, Math.round((d.count / maxCount) * 100));
            const isToday = i === days.length - 1;
            return (
              <div key={d.label} title={`${d.label}: ${d.count}`} className="flex h-full flex-1 flex-col items-center justify-end">
                <div
                  className={`w-full rounded-t-md transition ${
                    isToday ? "bg-gradient-to-t from-orange-600 to-orange-400" : d.count > 0 ? "bg-stone-600" : "bg-white/[0.06]"
                  }`}
                  style={{ height: `${pct}%` }}
                />
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex items-center justify-between text-[10px] text-stone-500">
          <span>{days[0]?.label}</span>
          <span>
            VRAM {health?.gpu ? `${(health.gpu.vram_free_mb / 1024).toFixed(1)}G` : "—"} · Disk {health?.disk_free_gb ?? "—"}G
          </span>
        </div>
      </div>

      {/* Characters strip */}
      <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Your characters</h3>
          <Link href="/characters" className="text-[11px] font-semibold text-stone-400 hover:text-orange-400">
            View all
          </Link>
        </div>
        <div className="flex items-center gap-3 overflow-x-auto pb-1">
          {characters.slice(0, 4).map((c) => (
            <Link key={c.id} href="/characters" className="flex shrink-0 flex-col items-center gap-1.5">
              <div className="flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-gradient-to-br from-orange-500/20 to-stone-900 text-orange-300">
                <User className="h-5 w-5" />
              </div>
              <span className="w-12 truncate text-center text-[10px] text-stone-300">{c.name}</span>
            </Link>
          ))}
          <Link href="/characters" className="flex shrink-0 flex-col items-center gap-1.5">
            <div className="flex h-11 w-11 items-center justify-center rounded-full border border-dashed border-stone-600 text-stone-300 hover:border-orange-400 hover:text-orange-400">
              <Plus className="h-4 w-4" />
            </div>
            <span className="text-[10px] text-stone-400">Add</span>
          </Link>
        </div>
      </div>

      {/* ADK Activity feed */}
      <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">ADK activity</h3>
          <span className="text-[11px] text-stone-500">Live</span>
        </div>
        <div className="space-y-2.5 text-xs">
          {recentLogs.length === 0 ? (
            <p className="text-stone-500">No recent agent events yet.</p>
          ) : (
            recentLogs.map((l, i) => (
              <Link key={`${l.id}-${i}`} href={`/jobs/${l.id}`} className="block truncate text-stone-400 hover:text-stone-200">
                <span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-orange-400/80" />
                {l.line}
              </Link>
            ))
          )}
        </div>
      </div>
    </aside>
  );
}
