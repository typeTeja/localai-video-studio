export const SESSION_COOKIE = "vs_session";

function toHex(buf: ArrayBuffer): string {
  return Array.from(new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function makeSessionToken(user: string, pass: string): Promise<string> {
  const data = new TextEncoder().encode(`localai-video-studio:${user}:${pass}`);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return toHex(hash);
}

export async function isValidSession(cookieVal: string | undefined): Promise<boolean> {
  const pass = process.env.STUDIO_PASS || "";
  if (!pass) return true;
  if (!cookieVal) return false;
  const user = process.env.STUDIO_USER || "admin";
  const expected = await makeSessionToken(user, pass);
  if (cookieVal.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < expected.length; i++) {
    diff |= cookieVal.charCodeAt(i) ^ expected.charCodeAt(i);
  }
  return diff === 0;
}
