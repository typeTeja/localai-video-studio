"use client";

import Link from "next/link";
import { Film, Plus, User } from "lucide-react";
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
  const queued = activeJobs.slice(1, 3);

  // Build simple 10-day bar chart from real job timestamps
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
    <aside id="queue" className="w-full space-y-4 xl:w-[310px] xl:shrink-0">
      {/* Render queue */}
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
              <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[10px] font-bold text-orange-300 backdrop-blur">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-orange-400" />
                {primaryActive.status}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate font-bold text-white">
                {primaryActive.storyboard?.title || primaryActive.title || primaryActive.prompt.slice(0, 28)}
              </span>
              <span className="text-stone-400">{primaryActive.duration}s</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
              <div className="h-full w-2/3 animate-pulse rounded-full bg-gradient-to-r from-orange-500 to-amber-300" />
            </div>
          </Link>
        ) : (
          <p className="rounded-xl border border-dashed border-white/10 py-6 text-center text-xs text-stone-400">
            No active renders — RTX 3050 ready.
          </p>
        )}

        {queued.length > 0 && (
          <div className="mt-3 space-y-2 border-t border-white/[0.06] pt-3">
            {queued.map((q) => (
              <Link key={q.id} href={`/jobs/${q.id}`} className="flex items-center justify-between text-xs text-stone-300 hover:text-white">
                <span className="truncate">{q.storyboard?.title || q.title || q.prompt.slice(0, 24)}</span>
                <span className="text-[11px] text-stone-500">Queued</span>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* Usage / GPU Stats */}
      <div className="rounded-2xl border border-white/[0.08] bg-[#141211] p-4">
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Studio activity</h3>
          <span className="text-[11px] text-stone-400">Local GPU</span>
        </div>
        <div className="flex items-baseline gap-1.5">
          <span className="text-3xl font-extrabold tracking-tight text-white">{jobs.length}</span>
          <span className="text-xs text-stone-400">videos created</span>
        </div>

        <div className="mt-4 flex h-16 items-end gap-1.5">
          {days.map((d, i) => {
            const pct = Math.max(10, Math.round((d.count / maxCount) * 100));
            const isToday = i === days.length - 1;
            return (
              <div key={d.label} title={`${d.label}: ${d.count}`} className="flex flex-1 flex-col items-center justify-end h-full">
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
            <Link key={c.id} href="/characters" className="flex flex-col items-center gap-1.5 shrink-0">
              <div className="flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-gradient-to-br from-orange-500/20 to-stone-900 text-orange-300">
                <User className="h-5 w-5" />
              </div>
              <span className="w-12 truncate text-center text-[10px] text-stone-300">{c.name}</span>
            </Link>
          ))}
          <Link href="/characters" className="flex flex-col items-center gap-1.5 shrink-0">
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
