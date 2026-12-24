"use client";

import Link from "next/link";
import { useId, useMemo, useRef, useState } from "react";
import { Download, FolderKanban, LayoutGrid, List, Search, Sparkles, Trash2 } from "lucide-react";
import { ProjectCard } from "@/components/ProjectCard";
import { ACTIVE_STATUSES, engineLabel, jobTitle, timeAgo, useJobs } from "@/lib/useJobs";
import type { Job } from "@/lib/types";

type StatusFilter = "all" | "active" | "done" | "failed";
type TypeFilter = "all" | "video" | "story" | "3d";
type SortKey = "newest" | "oldest" | "longest";

export default function ProjectsPage() {
  const dialogHeadingId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const { jobs, loading, reload } = useJobs();

  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [type, setType] = useState<TypeFilter>("all");
  const [sort, setSort] = useState<SortKey>("newest");
  const [view, setView] = useState<"grid" | "list">("grid");
  const [pendingDelete, setPendingDelete] = useState<Job | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const counts = useMemo(
    () => ({
      all: jobs.length,
      active: jobs.filter((j) => ACTIVE_STATUSES.includes(j.status)).length,
      done: jobs.filter((j) => j.status === "done").length,
      failed: jobs.filter((j) => j.status === "failed").length,
    }),
    [jobs]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = jobs.filter((j) => {
      if (status === "active" && !ACTIVE_STATUSES.includes(j.status)) return false;
      if (status === "done" && j.status !== "done") return false;
      if (status === "failed" && j.status !== "failed") return false;
      if (type === "video" && j.preset !== "comfyui-video") return false;
      if (type === "story" && j.preset !== "comfyui-story") return false;
      if (type === "3d" && j.preset !== "zach-d-films" && j.preset !== "hyperframes") return false;
      if (q && !(jobTitle(j) + " " + j.prompt).toLowerCase().includes(q)) return false;
      return true;
    });
    list.sort((a, b) =>
      sort === "oldest" ? a.created_at - b.created_at : sort === "longest" ? b.duration - a.duration : b.created_at - a.created_at
    );
    return list;
  }, [jobs, query, status, type, sort]);

  const askDelete = (j: Job) => {
    setPendingDelete(j);
    dialogRef.current?.showModal();
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      const r = await fetch(`/api/jobs/${pendingDelete.id}`, { method: "DELETE" });
      dialogRef.current?.close();
      setMsg(
        r.ok
          ? { kind: "ok", text: `Deleted "${jobTitle(pendingDelete)}" and its S3 files.` }
          : { kind: "err", text: r.status === 409 ? "Cannot delete a job that is rendering right now." : "Delete failed." }
      );
      setPendingDelete(null);
      await reload(true);
    } finally {
      setDeleting(false);
    }
  };

  const statusTabs: [StatusFilter, string][] = [
    ["all", "All"],
    ["active", "Rendering"],
    ["done", "Ready"],
    ["failed", "Failed"],
  ];

  return (
    <div className="space-y-6">
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
              <FolderKanban className="h-3.5 w-3.5 text-orange-400" />
              Project Library · SeaweedFS S3 archive
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">Projects</h1>
            <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
              Every video you have generated. Search, filter, download finished MP4s, or clean up old renders.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {[
              ["Total", counts.all],
              ["Ready", counts.done],
              ["Rendering", counts.active],
              ["Failed", counts.failed],
            ].map(([k, v]) => (
              <div key={k} className="rounded-2xl border border-white/[0.08] bg-black/40 px-4 py-2.5">
                <div className="text-[10px] font-bold tracking-wider text-stone-400 uppercase">{k}</div>
                <div className="text-lg font-extrabold text-white">{v}</div>
              </div>
            ))}
            <Link
              href="/#composer"
              className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-xs font-extrabold text-black transition hover:bg-stone-200"
            >
              <Sparkles className="h-3.5 w-3.5" /> New project
            </Link>
          </div>
        </div>
      </section>

      {/* Toolbar */}
      <section className="flex flex-col gap-3 rounded-2xl border border-white/[0.08] bg-[#141211] p-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-full border border-white/[0.08] bg-black/30 p-1 text-xs">
            {statusTabs.map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setStatus(k)}
                className={`rounded-full px-3 py-1 font-semibold transition ${
                  status === k ? "bg-white text-black" : "text-stone-400 hover:text-white"
                }`}
              >
                {label} <span className="opacity-60">{counts[k]}</span>
              </button>
            ))}
          </div>
          <label className="visually-hidden" htmlFor="proj-type">Type</label>
          <select
            id="proj-type"
            value={type}
            onChange={(e) => setType(e.target.value as TypeFilter)}
            className="rounded-full border border-white/10 bg-black/30 px-3 py-1.5 text-xs font-medium text-stone-200"
          >
            <option value="all" className="bg-stone-900">All types</option>
            <option value="video" className="bg-stone-900">Image to video</option>
            <option value="story" className="bg-stone-900">Animated story</option>
            <option value="3d" className="bg-stone-900">3D / HTML</option>
          </select>
          <label className="visually-hidden" htmlFor="proj-sort">Sort</label>
          <select
            id="proj-sort"
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            className="rounded-full border border-white/10 bg-black/30 px-3 py-1.5 text-xs font-medium text-stone-200"
          >
            <option value="newest" className="bg-stone-900">Newest first</option>
            <option value="oldest" className="bg-stone-900">Oldest first</option>
            <option value="longest" className="bg-stone-900">Longest first</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          <search className="w-full sm:w-64">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-stone-400" />
              <label htmlFor="proj-search" className="visually-hidden">Search projects</label>
              <input
                id="proj-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search title or prompt…"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                className="w-full rounded-full border border-white/10 bg-black/30 py-2 pr-3.5 pl-9 text-xs text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
              />
            </div>
          </search>
          <div className="flex items-center rounded-full border border-white/[0.08] bg-black/30 p-1">
            {([["grid", LayoutGrid], ["list", List]] as const).map(([k, Icon]) => (
              <button
                key={k}
                type="button"
                aria-label={`${k} view`}
                aria-pressed={view === k}
                onClick={() => setView(k)}
                className={`rounded-full p-1.5 ${view === k ? "bg-white text-black" : "text-stone-400 hover:text-white"}`}
              >
                <Icon className="h-3.5 w-3.5" />
              </button>
            ))}
          </div>
        </div>
      </section>

      <div role="status" aria-live="polite" className="min-h-4">
        {msg && (
          <p
            className={`rounded-xl border px-3 py-2 text-xs font-medium ${
              msg.kind === "ok"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                : "border-rose-500/30 bg-rose-500/10 text-rose-200"
            }`}
          >
            {msg.text}
          </p>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="aspect-[3/4] animate-pulse rounded-2xl border border-white/[0.06] bg-[#141211]" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-white/12 bg-[#141211] p-12 text-center">
          <FolderKanban className="mx-auto mb-3 h-8 w-8 text-orange-400" />
          <h3 className="text-sm font-extrabold text-white">
            {jobs.length === 0 ? "No projects yet" : "No projects match these filters"}
          </h3>
          <p className="mt-1 text-xs text-stone-400">
            {jobs.length === 0 ? "Create your first video from the Composer." : "Clear the search or switch filter tabs."}
          </p>
        </div>
      ) : view === "grid" ? (
        <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {filtered.map((j) => (
            <div key={j.id} className="group relative">
              <ProjectCard job={j} />
              <div className="absolute right-2 bottom-2 z-20 flex gap-1.5 opacity-0 transition group-focus-within:opacity-100 group-hover:opacity-100">
                {j.status === "done" && j.output_url && (
                  <a
                    href={j.output_url}
                    download
                    aria-label={`Download ${jobTitle(j)}`}
                    className="rounded-lg bg-black/70 p-1.5 text-white backdrop-blur hover:bg-orange-500 hover:text-black"
                  >
                    <Download className="h-3.5 w-3.5" />
                  </a>
                )}
                <button
                  type="button"
                  aria-label={`Delete ${jobTitle(j)}`}
                  onClick={() => askDelete(j)}
                  className="rounded-lg bg-black/70 p-1.5 text-white backdrop-blur hover:bg-rose-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map((j) => (
            <div
              key={j.id}
              className="flex items-center gap-3 rounded-2xl border border-white/[0.08] bg-[#141211] p-3 transition hover:border-white/15"
            >
              <Link href={`/jobs/${j.id}`} className="flex min-w-0 flex-1 items-center gap-3">
                {j.thumbnail_url ? (
                  <img src={j.thumbnail_url} alt="" className="h-14 w-10 shrink-0 rounded-lg bg-black object-cover" />
                ) : (
                  <div className="h-14 w-10 shrink-0 rounded-lg bg-stone-800" />
                )}
                <div className="min-w-0">
                  <div className="truncate text-sm font-bold text-white">{jobTitle(j)}</div>
                  <div className="truncate text-[11px] text-stone-400">
                    {engineLabel(j)} · {j.width}×{j.height} · {j.duration}s · {timeAgo(j.created_at)}
                  </div>
                </div>
              </Link>
              <span
                className={`hidden rounded-full px-2.5 py-1 text-[10px] font-bold capitalize sm:inline ${
                  j.status === "done"
                    ? "bg-emerald-500/15 text-emerald-300"
                    : j.status === "failed"
                    ? "bg-rose-500/15 text-rose-300"
                    : "bg-orange-500/15 text-orange-300"
                }`}
              >
                {j.status === "done" ? "Ready" : j.status === "failed" ? "Failed" : `${j.progress ?? 0}%`}
              </span>
              {j.status === "done" && j.output_url && (
                <a
                  href={j.output_url}
                  download
                  aria-label={`Download ${jobTitle(j)}`}
                  className="rounded-xl border border-white/[0.08] p-2 text-stone-300 hover:bg-white/[0.08]"
                >
                  <Download className="h-3.5 w-3.5" />
                </a>
              )}
              <button
                type="button"
                aria-label={`Delete ${jobTitle(j)}`}
                onClick={() => askDelete(j)}
                className="rounded-xl border border-white/[0.08] p-2 text-stone-400 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      <dialog
        ref={dialogRef}
        aria-labelledby={dialogHeadingId}
        className="m-auto w-full max-w-md rounded-3xl border border-white/12 bg-[#161312] p-6 text-[#f5f2ee] shadow-2xl"
      >
        <h1 id={dialogHeadingId} className="text-base font-extrabold text-white">
          Delete &ldquo;{pendingDelete ? jobTitle(pendingDelete) : ""}&rdquo;?
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-stone-300">
          The MP4, thumbnail, and beat images are permanently removed from the render node and S3 storage.
        </p>
        <form method="dialog" className="mt-5 flex items-center justify-end gap-2.5">
          <button
            value="cancel"
            autoFocus
            className="rounded-xl border border-white/12 bg-white/[0.05] px-4 py-2 text-xs font-bold text-stone-200 hover:bg-white/[0.1]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={confirmDelete}
            className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-extrabold text-white hover:bg-rose-400 disabled:opacity-50"
          >
            {deleting ? "Deleting…" : "Delete project"}
          </button>
        </form>
      </dialog>
    </div>
  );
}
