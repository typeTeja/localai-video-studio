import Link from "next/link";
import { Film } from "lucide-react";
import type { Job } from "@/lib/types";

function fmtDur(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function ProjectCard({ job }: { job: Job }) {
  const title = job.storyboard?.title || job.title || job.prompt.slice(0, 40);
  const isDone = job.status === "done";
  const isFail = job.status === "failed";
  const pct = job.progress ?? (isDone ? 100 : 12);
  const statusLabel = isDone ? "Ready" : isFail ? "Failed" : `${pct}%`;
  const dotColor = isDone ? "bg-emerald-400" : isFail ? "bg-rose-400" : "bg-orange-400 animate-pulse";
  const engineTag = job.preset === "comfyui-video" ? (job.engine === "wan22" ? "Wan 2.2" : "LTX-2B") : job.preset;

  return (
    <Link
      href={`/jobs/${job.id}`}
      className="group relative flex aspect-[3/4] flex-col justify-between overflow-hidden rounded-2xl border border-white/[0.08] bg-[#171412] transition hover:border-orange-500/40"
    >
      {job.thumbnail_url ? (
        <img
          src={job.thumbnail_url}
          alt={title}
          className="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-105"
        />
      ) : (
        <div className="absolute inset-0 flex items-center justify-center bg-gradient-to-br from-stone-900 via-stone-950 to-orange-950/30">
          <Film className="h-10 w-10 text-stone-600" />
        </div>
      )}

      <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/25 to-black/45" />

      <div className="relative z-10 flex items-center justify-between p-2.5">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-black/50 px-2.5 py-1 text-[10px] font-bold capitalize text-white backdrop-blur">
          <span className={`h-1.5 w-1.5 rounded-full ${dotColor}`} />
          {statusLabel}
        </span>
        <span className="rounded-full bg-black/55 px-2 py-0.5 text-[10px] font-bold text-stone-200 backdrop-blur">
          {fmtDur(job.duration)}
        </span>
      </div>

      <div className="relative z-10 p-3">
        <h3 className="line-clamp-1 text-sm font-bold text-white">{title}</h3>
        <p className="mt-0.5 truncate text-[11px] text-stone-300/80">
          {engineTag} · {job.width}×{job.height}
        </p>
        {!isDone && !isFail && (
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/15">
            <div className="h-full rounded-full bg-orange-400 transition-all duration-500" style={{ width: `${Math.max(8, pct)}%` }} />
          </div>
        )}
      </div>
    </Link>
  );
}
