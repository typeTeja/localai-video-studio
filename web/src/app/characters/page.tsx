"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  Copy,
  Palette,
  PenLine,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Users,
  Wand2,
} from "lucide-react";
import type { Character } from "@/lib/types";

const STYLE_PRESETS = [
  "3D Pixar-style cartoon animation",
  "Soft pastel 3D storybook illustration",
  "Stop-motion claymation miniature",
  "Vibrant cel-shaded 2D animation",
  "Plush felt puppet studio look",
];

const TRAIT_CHIPS = [
  "big expressive glossy eyes",
  "chibi rounded proportions",
  "bright yellow rain boots",
  "tiny explorer backpack",
  "warm rim lighting",
  " cheerful friendly smile",
];

const STARTER_MASCOTS = [
  {
    name: "Pip the Baby Dino",
    description:
      "Cute emerald-green baby dinosaur with a soft cream belly, oversized sparkling amber eyes, tiny rounded orange dorsal spikes, and a small red neckerchief",
    style_hint: "3D Pixar-style cartoon animation",
  },
  {
    name: "Luna the Cloud Bunny",
    description:
      "Fluffy snow-white bunny with long floppy pastel-lavender inner ears, rosy cheeks, starry blue eyes, wearing a cozy knitted mustard sweater",
    style_hint: "Soft pastel 3D storybook illustration",
  },
  {
    name: "Sunny the Curious Fox",
    description:
      "Playful little copper-orange fox kit with a snowy white tail tip, round brass aviator goggles resting on forehead, bright turquoise eyes, teal hoodie",
    style_hint: "3D Pixar-style cartoon animation",
  },
];

function avatarGradient(name: string): string {
  const palettes = [
    "from-orange-500/30 via-amber-500/15 to-stone-900 text-orange-300 border-orange-500/30",
    "from-amber-400/25 via-rose-500/15 to-stone-900 text-amber-200 border-amber-400/30",
    "from-emerald-500/25 via-teal-500/10 to-stone-900 text-emerald-300 border-emerald-500/30",
    "from-sky-500/25 via-indigo-500/15 to-stone-900 text-sky-300 border-sky-500/30",
  ];
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) | 0;
  return palettes[Math.abs(hash) % palettes.length];
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "EF";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export default function CharactersPage() {
  const formHeadingId = useId();
  const dialogHeadingId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);

  const [items, setItems] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [styleHint, setStyleHint] = useState(STYLE_PRESETS[0]);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Character | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = async () => {
    try {
      const r = await fetch("/api/characters", { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        setItems(d.characters || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q) ||
        (c.style_hint || "").toLowerCase().includes(q)
    );
  }, [items, query]);

  const appendTrait = (trait: string) => {
    const clean = trait.trim();
    setDescription((prev) => {
      if (!prev.trim()) return clean;
      if (prev.toLowerCase().includes(clean.toLowerCase())) return prev;
      return `${prev.trim().replace(/[,.;]+$/, "")}, ${clean}`;
    });
  };

  const applyStarter = (m: (typeof STARTER_MASCOTS)[number]) => {
    setName(m.name);
    setDescription(m.description);
    setStyleHint(m.style_hint);
    setStatusMsg({ kind: "ok", text: `Loaded "${m.name}" into editor — click Save Character to add.` });
  };

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || description.trim().length < 5) {
      setStatusMsg({ kind: "err", text: "Enter a name and at least 5 characters of visual description." });
      return;
    }
    setSaving(true);
    setStatusMsg(null);
    try {
      const r = await fetch("/api/characters", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          description: description.trim(),
          style_hint: styleHint.trim() || null,
        }),
      });
      if (!r.ok) throw new Error(await r.text());
      const savedName = name.trim();
      setName("");
      setDescription("");
      setStatusMsg({ kind: "ok", text: `Saved "${savedName}" to your Character Bible.` });
      await load();
    } catch (err) {
      setStatusMsg({
        kind: "err",
        text: `Could not save character: ${err instanceof Error ? err.message : String(err)}`,
      });
    } finally {
      setSaving(false);
    }
  };

  const askDelete = (c: Character) => {
    setPendingDelete(c);
    dialogRef.current?.showModal();
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await fetch(`/api/characters/${encodeURIComponent(pendingDelete.id)}`, { method: "DELETE" });
      dialogRef.current?.close();
      setStatusMsg({ kind: "ok", text: `Removed "${pendingDelete.name}" from library.` });
      setPendingDelete(null);
      await load();
    } finally {
      setDeleting(false);
    }
  };

  const copyPrompt = async (c: Character) => {
    const full = c.style_hint ? `${c.description}. Style: ${c.style_hint}` : c.description;
    await navigator.clipboard.writeText(full);
    setCopiedId(c.id);
    setTimeout(() => setCopiedId((curr) => (curr === c.id ? null : curr)), 1800);
  };

  return (
    <div className="space-y-6">
      {/* Hero header */}
      <section className="hero-glow overflow-hidden rounded-3xl border border-white/[0.08] p-5 sm:p-7">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-orange-500/25 bg-black/40 px-3 py-1 text-[11px] font-semibold text-orange-200">
              <Users className="h-3.5 w-3.5 text-orange-400" />
              Character Bible · Multi-Beat Visual Lock
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
              Recurring Mascots &amp; Cast
            </h1>
            <p className="max-w-2xl text-xs leading-relaxed text-stone-300 sm:text-sm">
              Define exact colors, proportions, clothing, and render style once. Google ADK injects your mascot&apos;s
              visual DNA into every Flux.2 keyframe and Wan 2.2 motion beat so characters stay recognizable across episodes.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 px-4 py-2.5">
              <div className="text-[10px] font-bold tracking-wider text-stone-400 uppercase">Saved Cast</div>
              <div className="text-lg font-extrabold text-white">{items.length}</div>
            </div>
            <Link
              href="/#composer"
              className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-xs font-extrabold text-black transition hover:bg-stone-200"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Open Composer
            </Link>
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[420px_1fr]">
        {/* Left column: Creator Form */}
        <section className="panel-glow self-start rounded-3xl border border-white/[0.08] p-5 sm:p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 id={formHeadingId} className="flex items-center gap-2 text-base font-extrabold text-white">
              <Wand2 className="h-4 w-4 text-orange-400" />
              Create Mascot DNA
            </h2>
            <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[10px] font-semibold text-stone-400">
              PostgreSQL
            </span>
          </div>

          {/* Starter mascot quick-fill */}
          <div className="mb-4 rounded-2xl border border-white/[0.07] bg-black/35 p-3">
            <div className="mb-2 text-[11px] font-bold text-stone-400">Quick-fill a starter mascot:</div>
            <div className="flex flex-wrap gap-1.5">
              {STARTER_MASCOTS.map((m) => (
                <button
                  key={m.name}
                  type="button"
                  onClick={() => applyStarter(m)}
                  className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[11px] font-semibold text-stone-200 transition hover:border-orange-500/40 hover:bg-orange-500/10 hover:text-orange-200 focus-visible:outline-2 focus-visible:outline-orange-400"
                >
                  + {m.name}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={add} aria-labelledby={formHeadingId} className="space-y-4 text-xs">
            <div>
              <label htmlFor="char-name" className="mb-1.5 block font-bold text-stone-200">
                Character Name <span aria-hidden="true" className="text-orange-400">*</span>
              </label>
              <input
                id="char-name"
                name="name"
                type="text"
                required
                maxLength={80}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Pip the Baby Dino"
                className="w-full rounded-xl border border-white/12 bg-black/50 px-3.5 py-2.5 text-sm text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="char-desc" className="font-bold text-stone-200">
                  Visual DNA Description <span aria-hidden="true" className="text-orange-400">*</span>
                </label>
                <span id="char-desc-hint" className="text-[11px] text-stone-400">
                  {description.length}/500
                </span>
              </div>
              <textarea
                id="char-desc"
                name="description"
                required
                minLength={5}
                maxLength={500}
                rows={4}
                aria-describedby="char-desc-hint char-desc-help"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Exact colors, species/age, eyes, outfit, accessories, and proportions reused across every scene…"
                className="w-full rounded-xl border border-white/12 bg-black/50 px-3.5 py-2.5 text-sm leading-relaxed text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
              />
              <p id="char-desc-help" className="mt-1 text-[11px] text-stone-400">
                Tap traits below to append consistent details:
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {TRAIT_CHIPS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => appendTrait(t)}
                    className="rounded-lg border border-white/[0.08] bg-white/[0.03] px-2 py-1 text-[11px] text-stone-300 transition hover:border-orange-500/35 hover:text-orange-200 focus-visible:outline-2 focus-visible:outline-orange-400"
                  >
                    + {t.trim()}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="char-style" className="mb-1.5 flex items-center gap-1.5 font-bold text-stone-200">
                <Palette className="h-3.5 w-3.5 text-orange-400" />
                Render Style Lock
              </label>
              <input
                id="char-style"
                name="style_hint"
                type="text"
                maxLength={200}
                value={styleHint}
                onChange={(e) => setStyleHint(e.target.value)}
                placeholder="3D Pixar-style cartoon animation"
                className="w-full rounded-xl border border-white/12 bg-black/50 px-3.5 py-2.5 text-sm text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
              />
              <div className="mt-2 flex flex-wrap gap-1.5">
                {STYLE_PRESETS.map((sp) => {
                  const active = styleHint === sp;
                  return (
                    <button
                      key={sp}
                      type="button"
                      onClick={() => setStyleHint(sp)}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition focus-visible:outline-2 focus-visible:outline-orange-400 ${
                        active
                          ? "border-orange-500/50 bg-orange-500/15 text-orange-200"
                          : "border-white/[0.08] bg-white/[0.03] text-stone-400 hover:text-stone-200"
                      }`}
                    >
                      {sp}
                    </button>
                  );
                })}
              </div>
            </div>

            <button
              type="submit"
              disabled={saving}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-orange-500 to-amber-500 px-4 py-3 text-sm font-extrabold text-black shadow-lg shadow-orange-950/40 transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-white disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              {saving ? "Saving Mascot…" : "Save Character"}
            </button>

            <div role="status" aria-live="polite" className="min-h-4">
              {statusMsg && (
                <p
                  className={`rounded-xl border px-3 py-2 text-xs font-medium ${
                    statusMsg.kind === "ok"
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                      : "border-rose-500/30 bg-rose-500/10 text-rose-200"
                  }`}
                >
                  {statusMsg.text}
                </p>
              )}
            </div>
          </form>
        </section>

        {/* Right column: Character Gallery */}
        <section className="space-y-4">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <h2 className="text-lg font-extrabold text-white">
              Character Library{" "}
              <span className="ml-1 text-sm font-semibold text-stone-400">({filtered.length})</span>
            </h2>

            <search className="w-full sm:w-72">
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-stone-400" />
                <label htmlFor="char-search" className="visually-hidden">
                  Search characters
                </label>
                <input
                  id="char-search"
                  name="q"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search name, traits, or style…"
                  autocorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  className="w-full rounded-full border border-white/10 bg-[#141211] py-2 pr-3.5 pl-9 text-xs text-white placeholder:text-stone-500 focus-visible:border-orange-400 focus-visible:outline-2 focus-visible:outline-orange-400/50"
                />
              </div>
            </search>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[1, 2].map((n) => (
                <div key={n} className="h-44 animate-pulse rounded-2xl border border-white/[0.06] bg-[#141211]" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-white/12 bg-[#141211] p-10 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-500/12 text-orange-400">
                <Users className="h-6 w-6" />
              </div>
              <h3 className="text-sm font-extrabold text-white">
                {items.length === 0 ? "No mascots in your Character Bible yet" : "No characters match your search"}
              </h3>
              <p className="mx-auto mt-1 max-w-md text-xs text-stone-400">
                {items.length === 0
                  ? "Pick one of the starter mascots on the left or describe your channel's main character to lock consistent visuals across videos."
                  : "Try clearing the search box to view all saved characters."}
              </p>
              {items.length === 0 && (
                <button
                  type="button"
                  onClick={() => applyStarter(STARTER_MASCOTS[0])}
                  className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-orange-500/40 bg-orange-500/12 px-4 py-2 text-xs font-bold text-orange-200 transition hover:bg-orange-500/20"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Load &ldquo;Pip the Baby Dino&rdquo;
                </button>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {filtered.map((c) => (
                <article
                  key={c.id}
                  className="group flex flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#141211] p-4 transition hover:border-orange-500/35 hover:bg-[#181513]"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border bg-gradient-to-br text-sm font-extrabold ${avatarGradient(
                            c.name
                          )}`}
                        >
                          {initials(c.name)}
                        </div>
                        <div className="min-w-0">
                          <h3 className="truncate text-sm font-extrabold text-white">{c.name}</h3>
                          {c.style_hint && (
                            <span className="mt-0.5 inline-block max-w-full truncate rounded-full border border-white/10 bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium text-orange-200/90">
                              {c.style_hint}
                            </span>
                          )}
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => askDelete(c)}
                        aria-label={`Delete ${c.name}`}
                        className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-2 text-stone-400 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300 focus-visible:outline-2 focus-visible:outline-orange-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <p className="mt-3 rounded-xl border border-white/[0.06] bg-black/35 p-3 text-xs leading-relaxed text-stone-300">
                      {c.description}
                    </p>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => copyPrompt(c)}
                        className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1.5 text-[11px] font-semibold text-stone-300 transition hover:bg-white/[0.08] hover:text-white focus-visible:outline-2 focus-visible:outline-orange-400"
                      >
                        {copiedId === c.id ? (
                          <>
                            <Check className="h-3 w-3 text-emerald-400" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" /> Copy DNA
                          </>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setName(`${c.name} (Variant)`);
                          setDescription(c.description);
                          setStyleHint(c.style_hint || STYLE_PRESETS[0]);
                          setStatusMsg({ kind: "ok", text: `Cloned "${c.name}" into editor.` });
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1.5 text-[11px] font-semibold text-stone-300 transition hover:bg-white/[0.08] hover:text-white focus-visible:outline-2 focus-visible:outline-orange-400"
                      >
                        <PenLine className="h-3 w-3" /> Clone
                      </button>
                    </div>

                    <Link
                      href={`/?characterId=${encodeURIComponent(c.id)}#composer`}
                      className="inline-flex items-center gap-1 rounded-full border border-orange-500/40 bg-orange-500/15 px-3 py-1.5 text-[11px] font-bold text-orange-200 transition hover:bg-orange-500 hover:text-black focus-visible:outline-2 focus-visible:outline-orange-400"
                    >
                      Use in Video <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Native accessible confirmation modal */}
      <dialog
        ref={dialogRef}
        aria-labelledby={dialogHeadingId}
        className="m-auto w-full max-w-md rounded-3xl border border-white/12 bg-[#161312] p-6 text-[#f5f2ee] shadow-2xl"
      >
        <h1 id={dialogHeadingId} className="text-base font-extrabold text-white">
          Delete mascot &ldquo;{pendingDelete?.name}&rdquo;?
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-stone-300">
          Existing rendered videos will keep their visuals, but this character will no longer appear in the Character
          Bible selector for new episodes.
        </p>
        <form method="dialog" className="mt-5 flex items-center justify-end gap-2.5">
          <button
            value="cancel"
            autoFocus
            className="rounded-xl border border-white/12 bg-white/[0.05] px-4 py-2 text-xs font-bold text-stone-200 transition hover:bg-white/[0.1] focus-visible:outline-2 focus-visible:outline-orange-400"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={confirmDelete}
            className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-extrabold text-white transition hover:bg-rose-400 focus-visible:outline-2 focus-visible:outline-white disabled:opacity-50"
          >
            {deleting ? "Deleting…" : "Delete Character"}
          </button>
        </form>
      </dialog>
    </div>
  );
}
