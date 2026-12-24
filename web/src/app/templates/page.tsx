"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, Clock, LayoutGrid, Mic, Search } from "lucide-react";
import { STARTER_TEMPLATES, TEMPLATE_ICONS } from "@/components/StarterTemplates";

const PRESET_LABEL: Record<string, string> = {
  "comfyui-video": "Image to video",
  "comfyui-story": "Animated story",
  "zach-d-films": "3D explainer",
  hyperframes: "Motion graphics",
};

const CATEGORIES = ["All", "Stories", "Learning", "Calm"] as const;

export default function TemplatesPage() {
  const [cat, setCat] = useState<(typeof CATEGORIES)[number]>("All");
  const [query, setQuery] = useState("");

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return STARTER_TEMPLATES.filter(
      (t) =>
        (cat === "All" || t.category === cat) &&
        (!q || `${t.label} ${t.prompt}`.toLowerCase().includes(q))
    );
  }, [cat, query]);

  return (
    <div className="space-y-6">
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
            <LayoutGrid className="h-3.5 w-3.5 text-orange-400" />
            Starter recipes · tested prompts
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">Templates</h1>
          <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
            Pick a ready-made recipe. It opens in the Composer pre-filled with the prompt, style, duration, and voice, so
            you can tweak anything before you hit Generate.
          </p>
        </div>
      </section>

      <section className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-1 self-start rounded-full border border-white/[0.08] bg-[#141211] p-1 text-xs">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCat(c)}
              className={`rounded-full px-3 py-1 font-semibold transition ${
                cat === c ? "bg-white text-black" : "text-stone-400 hover:text-white"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
        <search className="w-full sm:w-64">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-stone-400" />
            <label htmlFor="tpl-search" className="visually-hidden">Search templates</label>
            <input
              id="tpl-search"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search templates…"
              autoCorrect="off"
              spellCheck={false}
              className="w-full rounded-full border border-white/10 bg-[#141211] py-2 pr-3.5 pl-9 text-xs text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
            />
          </div>
        </search>
      </section>

      {list.length === 0 ? (
        <p className="rounded-3xl border border-dashed border-white/12 bg-[#141211] p-10 text-center text-xs text-stone-400">
          No templates match your search.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {list.map((t) => {
            const Icon = TEMPLATE_ICONS[t.icon];
            return (
              <article
                key={t.id}
                className="flex flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#141211] p-5 transition hover:border-orange-500/35 hover:bg-[#181513]"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-orange-500/12 text-orange-400">
                      <Icon className="h-5 w-5" />
                    </div>
                    {t.category && (
                      <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[10px] font-bold text-stone-300">
                        {t.category}
                      </span>
                    )}
                  </div>
                  <h2 className="mt-3 text-base font-extrabold text-white">{t.label}</h2>
                  <p className="mt-2 line-clamp-4 rounded-xl border border-white/[0.06] bg-black/35 p-3 text-xs leading-relaxed text-stone-300">
                    {t.prompt}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-stone-300">
                    <span className="inline-flex items-center gap-1 rounded-lg bg-white/[0.05] px-2 py-1">
                      <Clock className="h-3 w-3" /> {t.duration}s
                    </span>
                    <span className="rounded-lg bg-white/[0.05] px-2 py-1">{PRESET_LABEL[t.preset] || t.preset}</span>
                    <span className="inline-flex items-center gap-1 rounded-lg bg-white/[0.05] px-2 py-1">
                      <Mic className="h-3 w-3" /> {t.voice.replace("en-US-", "").replace("Neural", "")}
                    </span>
                  </div>
                </div>
                <Link
                  href={`/?template=${encodeURIComponent(t.id)}#composer`}
                  className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-orange-500 to-amber-500 px-4 py-2.5 text-xs font-extrabold text-black hover:brightness-110"
                >
                  Use this template <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
