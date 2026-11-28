"use client";

/* Signed-in application shell: top bar + role-aware navigation. */
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useAuth, homeFor } from "@/lib/auth";
import { Badge, cn, Spinner } from "./ui";
import { get } from "@/lib/api";

const NAV: Record<string, { href: string; label: string }[]> = {
  STUDENT: [
    { href: "/student", label: "Dashboard" },
    { href: "/assistant", label: "Ask AI" },
    { href: "/opportunities", label: "Opportunities" },
    { href: "/networks", label: "Networks" },
    { href: "/introductions", label: "Introductions" },
    { href: "/graph", label: "Knowledge Graph" },
    { href: "/profile", label: "Profile" },
  ],
  ALUMNI: [
    { href: "/alumni", label: "Dashboard" },
    { href: "/assistant", label: "Find Students" },
    { href: "/opportunities", label: "Opportunities" },
    { href: "/introductions", label: "Introductions" },
    { href: "/graph", label: "Knowledge Graph" },
    { href: "/profile", label: "Profile" },
  ],
  INSTITUTION_ADMIN: [
    { href: "/admin", label: "Console" },
    { href: "/opportunities", label: "Opportunities" },
    { href: "/graph", label: "Knowledge Graph" },
    { href: "/introductions", label: "Introductions" },
    { href: "/profile", label: "Profile" },
  ],
  SUPER_ADMIN: [
    { href: "/admin", label: "Console" },
    { href: "/opportunities", label: "Opportunities" },
    { href: "/graph", label: "Knowledge Graph" },
    { href: "/profile", label: "Profile" },
  ],
};

export function AppShell({ children }: { children: ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [unread, setUnread] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    const load = () =>
      get<{ notifications: { read: boolean }[] }>("/api/introductions/notifications?unread_only=true")
        .then((d) => alive && setUnread(d.notifications.length))
        .catch(() => {});
    load();
    const t = setInterval(load, 45_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [user, pathname]);

  if (loading || !user) {
    return (
      <div className="grid min-h-screen place-items-center">
        <Spinner className="text-[var(--accent)]" />
      </div>
    );
  }

  const nav = NAV[user.role] ?? [];

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[var(--background)]/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-4 px-4 sm:px-6">
          <Link href={homeFor(user.role)} className="flex items-center gap-2 font-semibold">
            <span className="grid h-7 w-7 place-items-center rounded-lg bg-[var(--accent)] text-sm text-white">
              A
            </span>
            <span className="hidden sm:inline">
              AlumniMeet <span className="text-[var(--accent)]">AI</span>
            </span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {nav.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "rounded-lg px-3 py-1.5 text-sm transition-colors",
                  pathname === item.href
                    ? "bg-white/10 text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,0.08)]"
                    : "text-[var(--muted)] hover:text-[var(--foreground)] hover:bg-white/5"
                )}
              >
                {item.label}
                {item.href === "/introductions" && unread > 0 && (
                  <span className="ml-1.5 inline-grid h-4 min-w-4 place-items-center rounded-full bg-[var(--accent)] px-1 text-[10px] text-white">
                    {unread}
                  </span>
                )}
              </Link>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-3">
            <Badge tone={user.role === "SUPER_ADMIN" ? "accent" : "neutral"}>
              {user.role.replace("_", " ")}
            </Badge>
            <div className="hidden text-right sm:block">
              <p className="text-xs font-medium leading-tight">{user.full_name}</p>
              <p className="text-[10px] text-[var(--muted)]">
                {user.institution_name || "—"}
              </p>
            </div>
            <button
              onClick={() => setMenuOpen((v) => !v)}
              className="grid h-8 w-8 place-items-center rounded-full bg-[var(--surface-2)] text-xs font-semibold border border-[var(--border)] md:hidden"
              aria-label="Menu"
            >
              ☰
            </button>
            <button
              onClick={async () => {
                await logout();
                router.replace("/login");
              }}
              className="rounded-lg px-3 py-1.5 text-xs text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--foreground)]"
            >
              Sign out
            </button>
          </div>
        </div>

        {menuOpen && (
          <nav className="border-t border-[var(--border)] px-4 py-2 md:hidden">
            {nav.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMenuOpen(false)}
                className={cn(
                  "block rounded-lg px-3 py-2 text-sm",
                  pathname === item.href
                    ? "bg-[var(--surface-2)] text-[var(--foreground)]"
                    : "text-[var(--muted)]"
                )}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        )}
      </header>

      <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6">
        {children}
      </main>

      <footer className="border-t border-[var(--border)] py-4 text-center text-[11px] text-[var(--muted)]">
        AlumniMeet AI · Demo data is fictional · AI responses are grounded in your
        institutional knowledge graph
      </footer>
    </div>
  );
}
