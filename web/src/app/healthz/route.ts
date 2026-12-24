import { NextResponse } from "next/server";

export async function GET() {
  return NextResponse.json({
    status: "ok",
    worker_url: process.env.WORKER_URL || "http://127.0.0.1:8900",
  });
}
