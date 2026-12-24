"use client";

import { ArrowRight, BookOpen, Heart, Moon, PawPrint } from "lucide-react";

export interface TemplateItem {
  id: string;
  label: string;
  sub: string;
  duration: number;
  preset: string;
  voice: string;
  prompt: string;
  icon: "book" | "paw" | "moon" | "heart";
  category?: "Stories" | "Learning" | "Calm";
}

export const STARTER_TEMPLATES: TemplateItem[] = [
  {
    id: "moral",
    label: "Moral Story",
    sub: "Kindness · 15s",
    duration: 15,
    preset: "comfyui-video",
    voice: "en-US-AvaNeural",
    prompt: "A cute little cartoon bunny shares her umbrella with a tiny shivering kitten during a gentle spring rain. Bright 3D Pixar-style animation, warm glowing sunshine appears at the end.",
    icon: "heart",
    category: "Stories",
  },
  {
    id: "animal",
    label: "Animal Fun Fact",
    sub: "Kids Short · 12s",
    duration: 12,
    preset: "comfyui-video",
    voice: "en-US-AriaNeural",
    prompt: "Fun kids fact: How baby sea turtles find the ocean using moonlight reflections. Cute 3D cartoon style, sparkling night beach, gentle waves.",
    icon: "paw",
    category: "Learning",
  },
  {
    id: "bedtime",
    label: "Bedtime Tale",
    sub: "Calm · 15s",
    duration: 15,
    preset: "comfyui-story",
    voice: "en-US-AvaNeural",
    prompt: "A sleepy little bear counts glowing golden stars from his treehouse window as fluffy clouds drift past a smiling moon. Soft pastel 3D storybook style.",
    icon: "moon",
    category: "Calm",
  },
  {
    id: "science",
    label: "How It Works",
    sub: "3D Explainer · 12s",
    duration: 12,
    preset: "zach-d-films",
    voice: "en-US-AndrewNeural",
    prompt: "Explain in 4 simple steps how rainbows form when sunlight shines through raindrops.",
    icon: "book",
    category: "Learning",
  },
  {
    id: "adventure",
    label: "Mini Adventure",
    sub: "Stories · 20s",
    duration: 20,
    preset: "comfyui-video",
    voice: "en-US-AriaNeural",
    prompt: "A tiny baby dinosaur learns to fly his first paper kite on a sunny hill, tumbles, laughs, and finally soars above fluffy clouds. Bright 3D Pixar-style animation.",
    icon: "heart",
    category: "Stories",
  },
  {
    id: "counting",
    label: "Counting Song",
    sub: "Learning · 15s",
    duration: 15,
    preset: "comfyui-story",
    voice: "en-US-AvaNeural",
    prompt: "Five colorful ducklings splash in a pond and one by one swim to their mama duck. Cheerful counting from five down to one, soft pastel 3D storybook style.",
    icon: "paw",
    category: "Learning",
  },
  {
    id: "lullaby",
    label: "Lullaby Night",
    sub: "Calm · 20s",
    duration: 20,
    preset: "comfyui-story",
    voice: "en-US-AvaNeural",
    prompt: "Fireflies drift over a quiet meadow while a sleepy fox curls up under a giant moon-lit mushroom. Gentle, dreamy pastel night scene.",
    icon: "moon",
    category: "Calm",
  },
];

export const TEMPLATE_ICONS = {
  book: BookOpen,
  paw: PawPrint,
  moon: Moon,
  heart: Heart,
};

export function StarterTemplates({ onSelect }: { onSelect: (t: TemplateItem) => void }) {
  return (
    <div id="templates" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {STARTER_TEMPLATES.slice(0, 4).map((t) => {
        const Icon = TEMPLATE_ICONS[t.icon];
        return (
          <button
            key={t.id}
            type="button"
            onClick={() => onSelect(t)}
            className="group flex items-center justify-between gap-3 rounded-2xl border border-white/[0.07] bg-[#141211] p-3 text-left transition hover:border-orange-500/40 hover:bg-[#1a1614]"
          >
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-500/12 text-orange-400">
                <Icon className="h-4.5 w-4.5" />
              </div>
              <div className="min-w-0">
                <div className="truncate text-xs font-bold text-white">{t.label}</div>
                <div className="truncate text-[11px] text-stone-400">{t.sub}</div>
              </div>
            </div>
            <ArrowRight className="h-3.5 w-3.5 shrink-0 text-stone-500 transition group-hover:translate-x-0.5 group-hover:text-orange-400" />
          </button>
        );
      })}
    </div>
  );
}
