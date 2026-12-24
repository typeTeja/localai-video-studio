import type { Metadata } from "next";
import Link from "next/link";
import { Film, Music, Sparkles, Users } from "lucide-react";
import { LogoutButton } from "@/components/LogoutButton";
import { StatusPill } from "@/components/StatusPill";
import "./globals.css";

export const metadata: Metadata = {
  title: "LocalAI Video Studio",
  description: "Agentic local AI video studio powered by Google ADK, Ollama, ComfyUI & Next.js 16",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0b1120] text-slate-100 antialiased">
        <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-900/90 backdrop-blur">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2 text-lg font-extrabold tracking-tight">
                <Sparkles className="h-5 w-5 text-sky-400" />
                <span>LocalAI <span className="text-sky-400">Video Studio</span></span>
              </Link>
              <nav className="flex items-center gap-1 text-sm font-medium text-slate-300">
                <Link href="/" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 hover:bg-slate-800 hover:text-white">
                  <Film className="h-4 w-4" /> Studio
                </Link>
                <Link href="/characters" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 hover:bg-slate-800 hover:text-white">
                  <Users className="h-4 w-4" /> Characters
                </Link>
                <Link href="/music" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 hover:bg-slate-800 hover:text-white">
                  <Music className="h-4 w-4" /> Music
                </Link>
              </nav>
            </div>
            <div className="flex items-center gap-2">
              <StatusPill />
              <LogoutButton />
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
      </body>
    </html>
  );
}
