"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Job } from "@/lib/types";

export function useJobs(intervalMs = 4000) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const lastSig = useRef("");

  const reload = useCallback(async (force = false) => {
    try {
      const r = await fetch("/api/jobs", { cache: "no-store" });
      if (!r.ok) return;
      const d = await r.json();
      const list: Job[] = d.jobs || [];
      const sig = JSON.stringify(
        list.map((j) => [j.id, j.status, j.progress, j.stage, j.logs?.length || 0, j.output_url, j.thumbnail_url])
      );
      if (!force && sig === lastSig.current) return;
      lastSig.current = sig;
      setJobs(list);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reload(true);
    const id = setInterval(() => reload(false), intervalMs);
    return () => clearInterval(id);
  }, [reload, intervalMs]);

  return { jobs, loading, reload };
}

export const ACTIVE_STATUSES = ["queued", "generating", "rendering"];

export function jobTitle(j: Job): string {
  return j.storyboard?.title || j.title || j.prompt.slice(0, 48);
}

export function engineLabel(j: Job): string {
  if (j.preset === "comfyui-video") return j.engine === "wan22" ? "Wan 2.2" : "LTX-2B";
  if (j.preset === "comfyui-story") return "Animated story";
  if (j.preset === "zach-d-films") return "3D explainer";
  if (j.preset === "hyperframes") return "Motion graphics";
  return j.preset;
}

export function timeAgo(ts: number): string {
  const s = Math.max(0, Math.floor(Date.now() / 1000 - ts));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}
