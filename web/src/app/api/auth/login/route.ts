import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, makeSessionToken } from "@/lib/auth";

export async function POST(req: NextRequest) {
  const expectedUser = process.env.STUDIO_USER || "admin";
  const expectedPass = process.env.STUDIO_PASS || "";

  try {
    const { username, password } = await req.json();
    if (expectedPass && (username !== expectedUser || password !== expectedPass)) {
      return NextResponse.json({ error: "Invalid username or password" }, { status: 401 });
    }
    const token = await makeSessionToken(expectedUser, expectedPass);
    const res = NextResponse.json({ ok: true });
    res.cookies.set(SESSION_COOKIE, token, {
      httpOnly: true,
      sameSite: "lax",
      secure: req.nextUrl.protocol === "https:",
      path: "/",
      maxAge: 60 * 60 * 24 * 7,
    });
    return res;
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 });
  }
}
