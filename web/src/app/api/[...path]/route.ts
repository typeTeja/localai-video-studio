import { NextRequest, NextResponse } from "next/server";

const WORKER_URL = () => (process.env.WORKER_URL || "http://127.0.0.1:8900").replace(/\/$/, "");

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const target = `${WORKER_URL()}/${path.join("/")}${req.nextUrl.search}`;
  const headers: Record<string, string> = {};
  const ct = req.headers.get("content-type");
  if (ct) headers["content-type"] = ct;

  try {
    const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer();
    const resp = await fetch(target, {
      method: req.method,
      headers,
      body,
      cache: "no-store",
    });
    const out = await resp.arrayBuffer();
    return new NextResponse(out, {
      status: resp.status,
      headers: {
        "content-type": resp.headers.get("content-type") || "application/json",
        "cache-control": "no-store",
      },
    });
  } catch (err) {
    return NextResponse.json(
      { detail: `Worker unreachable: ${err instanceof Error ? err.message : String(err)}` },
      { status: 502 }
    );
  }
}

export const GET = handle;
export const POST = handle;
export const DELETE = handle;
export const dynamic = "force-dynamic";
