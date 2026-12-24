import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, isValidSession } from "@/lib/auth";

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (
    pathname === "/healthz" ||
    pathname === "/login" ||
    pathname === "/api/auth/login" ||
    pathname === "/api/auth/logout" ||
    pathname.startsWith("/_next/") ||
    pathname === "/favicon.ico" ||
    pathname === "/logo.svg" ||
    pathname === "/logo.png" ||
    pathname.startsWith("/icon") ||
    pathname.startsWith("/apple-icon")
  ) {
    return NextResponse.next();
  }

  const expectedPass = process.env.STUDIO_PASS || "";
  if (!expectedPass) return NextResponse.next();
  const expectedUser = process.env.STUDIO_USER || "admin";

  // 1. Check HttpOnly session cookie (browser login page)
  const cookieVal = request.cookies.get(SESSION_COOKIE)?.value;
  if (await isValidSession(cookieVal)) {
    return NextResponse.next();
  }

  // 2. Also allow Authorization: Basic header for CLI/API scripts
  const auth = request.headers.get("authorization");
  if (auth && auth.startsWith("Basic ")) {
    try {
      const decoded = atob(auth.slice(6));
      const idx = decoded.indexOf(":");
      const user = idx >= 0 ? decoded.slice(0, idx) : "";
      const pass = idx >= 0 ? decoded.slice(idx + 1) : "";
      if (user === expectedUser && pass === expectedPass) {
        return NextResponse.next();
      }
    } catch {
      // invalid base64
    }
  }

  // API/media calls get JSON 401; browser pages redirect to /login
  if (pathname.startsWith("/api/") || pathname.startsWith("/outputs/")) {
    return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  }

  const loginUrl = request.nextUrl.clone();
  loginUrl.pathname = "/login";
  loginUrl.search = "";
  return NextResponse.redirect(loginUrl);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
