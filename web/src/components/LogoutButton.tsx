"use client";

import { usePathname, useRouter } from "next/navigation";
import { LogOut } from "lucide-react";

export function LogoutButton() {
  const pathname = usePathname();
  const router = useRouter();
  if (pathname === "/login") return null;

  const onLogout = async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
    router.refresh();
  };

  return (
    <button
      type="button"
      onClick={onLogout}
      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs font-semibold text-slate-300 hover:bg-slate-700 hover:text-white"
    >
      <LogOut className="h-3.5 w-3.5" /> Logout
    </button>
  );
}
