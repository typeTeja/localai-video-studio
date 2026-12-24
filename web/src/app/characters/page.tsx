"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { Character } from "@/lib/types";

export default function CharactersPage() {
  const [items, setItems] = useState<Character[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [styleHint, setStyleHint] = useState("3D Pixar-style cartoon animation");

  const load = async () => {
    const r = await fetch("/api/characters", { cache: "no-store" });
    if (r.ok) {
      const d = await r.json();
      setItems(d.characters || []);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    await fetch("/api/characters", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: name.trim(), description: description.trim(), style_hint: styleHint.trim() || null }),
    });
    setName("");
    setDescription("");
    await load();
  };

  const del = async (id: string) => {
    await fetch(`/api/characters/${encodeURIComponent(id)}`, { method: "DELETE" });
    await load();
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_1fr]">
      <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
        <h1 className="mb-4 text-base font-bold">Add Mascot / Character</h1>
        <form onSubmit={add} className="space-y-3 text-sm">
          <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Name (e.g. Pip the Baby Dino)" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
          <textarea required rows={3} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Exact visual description reused in every beat (colors, clothes, eyes, proportions)…" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
          <input value={styleHint} onChange={(e) => setStyleHint(e.target.value)} placeholder="Style hint" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
          <button type="submit" className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-sky-400 py-2.5 font-bold text-slate-950">
            <Plus className="h-4 w-4" /> Save Character
          </button>
        </form>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-bold">Character Library ({items.length})</h2>
        {items.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
            No saved characters yet. Add your first mascot on the left!
          </div>
        ) : (
          items.map((c) => (
            <div key={c.id} className="flex items-start justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900 p-4">
              <div>
                <h3 className="font-bold">{c.name}</h3>
                <p className="mt-1 text-xs text-slate-300">{c.description}</p>
                {c.style_hint && <p className="mt-1 text-[11px] text-slate-500">Style: {c.style_hint}</p>}
              </div>
              <button type="button" onClick={() => del(c.id)} className="rounded-lg border border-slate-700 p-2 text-rose-400 hover:bg-slate-800">
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
