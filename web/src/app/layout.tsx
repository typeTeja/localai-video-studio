import type { Metadata } from "next";
import { StudioShell } from "@/components/StudioShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "LocalAI Video Studio",
  description: "Agentic local AI video studio powered by Google ADK, Ollama, ComfyUI, Next.js 16 & Base UI",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0b0a0a] text-[#f5f2ee] antialiased">
        <StudioShell>{children}</StudioShell>
      </body>
    </html>
  );
}
