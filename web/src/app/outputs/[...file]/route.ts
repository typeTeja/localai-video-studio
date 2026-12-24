import { NextRequest, NextResponse } from "next/server";

const WORKER_URL = () => (process.env.WORKER_URL || "http://127.0.0.1:8900").replace(/\/$/, "");

export async function GET(req: NextRequest, ctx: { params: Promise<{ file: string[] }> }) {
  const { file } = await ctx.params;
  const target = `${WORKER_URL()}/outputs/${file.join("/")}`;
  const headers: Record<string, string> = {};
  const range = req.headers.get("range");
  if (range) headers["range"] = range;

  try {
    const resp = await fetch(target, { headers, cache: "no-store" });
    if (!resp.ok && resp.status !== 206) {
      return new NextResponse("Not found", { status: resp.status });
    }
    const outHeaders = new Headers();
    outHeaders.set("content-type", resp.headers.get("content-type") || "video/mp4");
    outHeaders.set("accept-ranges", "bytes");
    for (const h of ["content-length", "content-range", "content-disposition"]) {
      const v = resp.headers.get(h);
      if (v) outHeaders.set(h, v);
    }
    return new NextResponse(resp.body, { status: resp.status, headers: outHeaders });
  } catch {
    return new NextResponse("Worker unreachable", { status: 502 });
  }
}

export const dynamic = "force-dynamic";
