"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Clapperboard,
  Film,
  FolderKanban,
  HelpCircle,
  Home,
  LayoutGrid,
  LogOut,
  Menu,
  Music,
  Plus,
  Search,
  Sparkles,
  Users,
  X,
  Zap,
} from "lucide-react";
import type { HealthInfo, Job } from "@/lib/types";

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [recent, setRecent] = useState<Job[]>([]);

  useEffect(() => {
    if (pathname === "/login") return;
    let mounted = true;
    const load = async () => {
      try {
        const [hRes, jRes] = await Promise.all([
          fetch("/api/health", { cache: "no-store" }),
          fetch("/api/jobs", { cache: "no-store" }),
        ]);
        if (mounted && hRes.ok) setHealth(await hRes.json());
        if (mounted && jRes.ok) {
          const d = await jRes.json();
          setRecent((d.jobs || []).slice(0, 3));
        }
      } catch {
        // ignore transient
      }
    };
    load();
    const id = setInterval(load, 8000);
    return () => {
      mounted = false;
      clearInterval(id);
    };
  }, [pathname]);

  if (pathname === "/login") {
    return <div className="min-h-screen bg-[#0b0a0a] text-[#f5f2ee]">{children}</div>;
  }

  const activeCount = (health?.active_job_id ? 1 : 0) + (health?.queue_size || 0);
  const vramFree = health?.gpu ? `${(health.gpu.vram_free_mb / 1024).toFixed(1)} GB` : "—";

  const onLogout = async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
    router.refresh();
  };

  const navLink = (href: string, label: string, Icon: React.ComponentType<{ className?: string }>, badge?: number) => {
    const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
    return (
      <Link
        href={href}
        onClick={() => setDrawerOpen(false)}
        className={`flex items-center justify-between rounded-xl px-3 py-2 text-[13px] font-medium transition ${
          active
            ? "bg-white/[0.08] text-white"
            : "text-stone-400 hover:bg-white/[0.04] hover:text-stone-100"
        }`}
      >
        <span className="flex items-center gap-2.5">
          <Icon className={`h-4 w-4 ${active ? "text-orange-400" : ""}`} />
          {label}
        </span>
        {badge !== undefined && badge > 0 && (
          <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-orange-500 px-1.5 text-[10px] font-bold text-white">
            {badge}
          </span>
        )}
      </Link>
    );
  };

  const sidebarContent = (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <img src="/logo.svg" alt="EmberFrame" className="h-9 w-9 shrink-0 rounded-xl shadow-md" />
          <div>
            <div className="text-sm font-extrabold leading-tight tracking-tight text-white">EmberFrame</div>
            <div className="text-[11px] text-stone-400">AI Video Studio</div>
          </div>
        </Link>
        <button type="button" onClick={() => setDrawerOpen(false)} className="rounded-lg p-1 text-stone-400 lg:hidden">
          <X className="h-4 w-4" />
        </button>
      </div>

      <Link
        href="/#composer"
        onClick={() => setDrawerOpen(false)}
        className="flex items-center justify-between rounded-xl bg-white px-3.5 py-2.5 text-sm font-bold text-black transition hover:bg-stone-200"
      >
        <span>New project</span>
        <Plus className="h-4 w-4" />
      </Link>

      <div className="space-y-4 overflow-y-auto pr-0.5">
        <div>
          <div className="mb-1.5 px-2 text-[10px] font-bold tracking-wider text-stone-500 uppercase">Create</div>
          <nav className="space-y-0.5">
            {navLink("/", "Home", Home)}
            {navLink("/#composer", "Generate", Clapperboard)}
            {navLink("/queue", "Render queue", Zap, activeCount)}
          </nav>
        </div>

        <div>
          <div className="mb-1.5 px-2 text-[10px] font-bold tracking-wider text-stone-500 uppercase">Library</div>
          <nav className="space-y-0.5">
            {navLink("/projects", "Projects", FolderKanban)}
            {navLink("/characters", "Characters", Users)}
            {navLink("/music", "Music library", Music)}
            {navLink("/templates", "Templates", LayoutGrid)}
          </nav>
        </div>

        {recent.length > 0 && (
          <div>
            <div className="mb-1.5 px-2 text-[10px] font-bold tracking-wider text-stone-500 uppercase">Recent</div>
            <div className="space-y-1">
              {recent.map((j) => (
                <Link
                  key={j.id}
                  href={`/jobs/${j.id}`}
                  onClick={() => setDrawerOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-2 py-1.5 text-xs text-stone-300 hover:bg-white/[0.04]"
                >
                  {j.thumbnail_url ? (
                    <img src={j.thumbnail_url} alt="" className="h-7 w-7 rounded-lg object-cover bg-black" />
                  ) : (
                    <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-stone-800">
                      <Film className="h-3.5 w-3.5 text-stone-400" />
                    </div>
                  )}
                  <span className="truncate font-medium">{j.storyboard?.title || j.title || j.prompt.slice(0, 24)}</span>
                </Link>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="mt-auto space-y-2 pt-3">
        <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
          <div className="flex items-center justify-between text-xs font-bold">
            <span className="text-orange-400">RTX 3050</span>
            <span className="text-stone-400">{health?.db_ok ? "Online" : "Offline"}</span>
          </div>
          <p className="mt-1 text-[11px] text-stone-400">
            VRAM free: {vramFree} · Disk: {health?.disk_free_gb ?? "—"} GB
          </p>
        </div>

        <Link
          href="/help"
          onClick={() => setDrawerOpen(false)}
          className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-[13px] font-medium transition ${
            pathname.startsWith("/help") ? "bg-white/[0.08] text-white" : "text-stone-400 hover:bg-white/[0.04] hover:text-stone-100"
          }`}
        >
          <HelpCircle className={`h-4 w-4 ${pathname.startsWith("/help") ? "text-orange-400" : ""}`} />
          Help &amp; guide
        </Link>

        <button
          type="button"
          onClick={onLogout}
          className="flex w-full items-center justify-between rounded-xl border border-white/[0.07] bg-white/[0.02] px-3 py-2 text-xs font-semibold text-stone-300 hover:bg-white/[0.06] hover:text-white"
        >
          <span>Sign out</span>
          <LogOut className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );

  const crumb =
    pathname === "/"
      ? "Home / Overview"
      : pathname.startsWith("/characters")
      ? "Library / Characters"
      : pathname.startsWith("/music")
      ? "Library / Music"
      : pathname.startsWith("/projects")
      ? "Library / Projects"
      : pathname.startsWith("/templates")
      ? "Library / Templates"
      : pathname.startsWith("/queue")
      ? "Create / Render queue"
      : pathname.startsWith("/help")
      ? "Help / Guide"
      : pathname.startsWith("/jobs/")
      ? "Projects / Job Detail"
      : "Studio";

  return (
    <div className="flex min-h-screen bg-[#0b0a0a] text-[#f5f2ee]">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-[236px] shrink-0 border-r border-white/[0.06] bg-[#110f0e] lg:block">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70" onClick={() => setDrawerOpen(false)} />
          <aside className="relative z-10 h-full w-[256px] border-r border-white/[0.08] bg-[#110f0e]">
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.06] bg-[#0b0a0a]/85 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => setDrawerOpen(true)} className="rounded-lg border border-white/[0.08] p-1.5 text-stone-300 lg:hidden">
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-sm font-medium text-stone-300">{crumb}</span>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full border border-orange-500/25 bg-orange-500/10 px-3 py-1 text-xs font-bold text-orange-300 sm:inline-flex">
              <Zap className="h-3.5 w-3.5" />
              {health?.orchestrator === "google-adk" ? "Google ADK" : "Studio"} · {vramFree}
            </span>
            <Link href="/projects" className="rounded-full border border-white/[0.08] bg-white/[0.03] p-2 text-stone-300 hover:bg-white/[0.08]">
              <Search className="h-3.5 w-3.5" />
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
