import type { Metadata, Viewport } from "next";
import { StudioShell } from "@/components/StudioShell";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "EmberFrame — AI Video Studio",
    template: "%s · EmberFrame",
  },
  description: "Distributed 3-server AI video studio powered by Google ADK, Wan 2.2, Flux.2, Ollama & SeaweedFS S3.",
  applicationName: "EmberFrame",
  icons: {
    icon: [
      { url: "/logo.svg", type: "image/svg+xml" },
      { url: "/favicon.ico", sizes: "16x16 32x32 48x48" },
    ],
    shortcut: "/favicon.ico",
  },
};

export const viewport: Viewport = {
  themeColor: "#0b0a0a",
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
