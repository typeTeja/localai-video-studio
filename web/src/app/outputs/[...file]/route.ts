import { NextRequest, NextResponse } from "next/server";

const WORKER_URL = () => (process.env.WORKER_URL || "http://127.0.0.1:8900").replace(/\/$/, "");
const S3_INTERNAL_URL = () => (process.env.S3_INTERNAL_URL || "").replace(/\/$/, "");
const S3_BUCKET = () => process.env.S3_BUCKET || "video-studio";

function mapOutputToS3Key(segments: string[]): string | null {
  if (segments.length === 2 && segments[0] === "music") {
    return `music/${segments[1]}`;
  }
  if (segments.length === 1) {
    const name = segments[0];
    const beatMatch = name.match(/^([a-f0-9]+)_beat_(\d+\.png)$/i);
    if (beatMatch) return `jobs/${beatMatch[1]}/beats/beat_${beatMatch[2]}`;
    const thumbMatch = name.match(/^([a-f0-9]+)_thumb\.png$/i);
    if (thumbMatch) return `jobs/${thumbMatch[1]}/thumbnail.png`;
    const mp4Match = name.match(/^([a-f0-9]+)\.mp4$/i);
    if (mp4Match) return `jobs/${mp4Match[1]}/final.mp4`;
  }
  return null;
}

function buildStreamingResponse(resp: Response, fallbackType: string): NextResponse {
  const outHeaders = new Headers();
  outHeaders.set("content-type", resp.headers.get("content-type") || fallbackType);
  outHeaders.set("accept-ranges", "bytes");
  for (const h of ["content-length", "content-range", "content-disposition"]) {
    const v = resp.headers.get(h);
    if (v) outHeaders.set(h, v);
  }
  return new NextResponse(resp.body, { status: resp.status, headers: outHeaders });
}

export async function GET(req: NextRequest, ctx: { params: Promise<{ file: string[] }> }) {
  const { file } = await ctx.params;
  const headers: Record<string, string> = {};
  const range = req.headers.get("range");
  if (range) headers["range"] = range;

  const last = file[file.length - 1] || "";
  const fallbackType = last.endsWith(".png")
    ? "image/png"
    : last.endsWith(".mp3")
    ? "audio/mpeg"
    : "video/mp4";

  // 1. Primary Origin: Direct local SeaweedFS S3 on Server 1 (245) — zero worker dependency!
  const s3Base = S3_INTERNAL_URL();
  const s3Key = mapOutputToS3Key(file);
  if (s3Base && s3Key) {
    try {
      const s3Resp = await fetch(`${s3Base}/${S3_BUCKET()}/${s3Key}`, { headers, cache: "no-store" });
      if (s3Resp.ok || s3Resp.status === 206) {
        return buildStreamingResponse(s3Resp, fallbackType);
      }
    } catch {
      // fall through to worker origin
    }
  }

  // 2. Fallback Origin: FastAPI Render Node (246:8900)
  try {
    const resp = await fetch(`${WORKER_URL()}/outputs/${file.join("/")}`, { headers, cache: "no-store" });
    if (!resp.ok && resp.status !== 206) {
      return new NextResponse("Not found", { status: resp.status });
    }
    return buildStreamingResponse(resp, fallbackType);
  } catch {
    return new NextResponse("Media origin unreachable", { status: 502 });
  }
}

export const dynamic = "force-dynamic";
