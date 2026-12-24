"use client";

import { useEffect, useState } from "react";
import type { HealthInfo } from "@/lib/types";

export function StatusPill() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [err, setErr] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        if (!r.ok) throw new Error();
        const data = (await r.json()) as HealthInfo;
        if (active) {
          setHealth(data);
          setErr(false);
        }
      } catch {
        if (active) setErr(true);
      }
    };
    load();
    const id = setInterval(load, 8000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, []);

  const ok = !err && health?.ollama_ok && health?.db_ok;
  const vram = health?.gpu ? `${(health.gpu.vram_free_mb / 1024).toFixed(1)}G free` : "";
  const label = err
    ? "Worker unreachable"
    : !health
    ? "Checking…"
    : health.active_job_id
    ? `Running ${health.active_job_id} · Q:${health.queue_size}`
    : `ADK Ready · ${vram}${health.disk_free_gb ? ` · ${health.disk_free_gb}G disk` : ""}`;

  return (
    <div className="flex items-center gap-2 rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs font-semibold text-slate-200">
      <span className={`h-2 w-2 rounded-full ${ok ? "bg-emerald-400" : err ? "bg-rose-500" : "bg-amber-400"}`} />
      <span>{label}</span>
    </div>
  );
}
