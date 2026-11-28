"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Button, Input, Toast, Spinner } from "@/components/ui";
import { useAuth, homeFor } from "@/lib/auth";

function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [warming, setWarming] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      for (let attempt = 0; attempt < 40 && !cancelled; attempt++) {
        try {
          const res = await fetch("/api/health");
          const text = await res.text();
          const lines = text
            .split("\n")
            .map((line) => line.trim())
            .filter((line) => line.startsWith("{"));
          const data = JSON.parse(lines[lines.length - 1] || "{}");
          if (data.demo_ready || data.demo_error) {
            if (!cancelled) setWarming(false);
            return;
          }
        } catch {
          /* API still booting or the rewrite target is down */
        }
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
      if (!cancelled) setWarming(false);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const personas = [
    {
      email: "aarav.drone@students.demoit.edu",
      name: "Aarav",
      role: "Student",
      line: "Launching an agricultural AI drone",
    },
    {
      email: "vikram.rao@alumni.demoit.edu",
      name: "Vikram Rao",
      role: "Alumni",
      line: "Computer vision, Orbital Systems",
    },
    {
      email: "admin@demoit.edu",
      name: "Priya",
      role: "Institution",
      line: "Demo Institute of Technology",
    },
    {
      email: "superadmin@alumnimeet.ai",
      name: "Platform",
      role: "Super admin",
      line: "AI providers and ranking",
    },
  ];

  async function enterAs(address: string) {
    setEmail(address);
    setPassword("DemoPass123!");
    setError(null);
    setBusy(true);
    try {
      const user = await login(address, "DemoPass123!");
      router.replace(params.get("next") || homeFor(user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = await login(email, password);
      router.replace(params.get("next") || homeFor(user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col justify-center px-5 py-10">
      <Link href="/" className="mb-8 flex items-center gap-2 text-lg font-semibold">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--accent)] text-white">A</span>
        AlumniMeet <span className="text-[var(--accent)]">AI</span>
      </Link>
      <div className="grid items-start gap-10 lg:grid-cols-[0.9fr_1.1fr]">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-[var(--accent-2)]">Demo campus</p>
          <h1 className="font-display mt-3 text-5xl leading-[1.05] tracking-tight">Step in as someone on campus.</h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-[var(--muted)]">
            One click. No typing. The agricultural-drone story is already on Aarav&rsquo;s account.
          </p>
          {warming && (
            <p className="mt-4 text-sm text-[var(--muted)]">The campus is finishing its first load. Cards work as soon as it is ready.</p>
          )}
        </div>
        <div>
          <div className="grid gap-3 sm:grid-cols-2">
            {personas.map((persona) => (
              <button
                key={persona.email}
                type="button"
                disabled={busy || warming}
                onClick={() => enterAs(persona.email)}
                className="rounded-3xl border border-white/10 bg-white/[0.04] p-5 text-left transition hover:-translate-y-0.5 hover:border-[var(--accent)]/60 hover:bg-white/[0.07] disabled:opacity-50"
              >
                <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[var(--muted)]">{persona.role}</p>
                <p className="font-display mt-2 text-2xl">{persona.name}</p>
                <p className="mt-1 text-sm text-[var(--muted)]">{persona.line}</p>
              </button>
            ))}
          </div>
          {error && <div className="mt-4"><Toast kind="error">{error}</Toast></div>}
          <form onSubmit={onSubmit} className="mt-6 grid gap-3 rounded-3xl border border-white/10 bg-black/20 p-4 sm:grid-cols-[1fr_1fr_auto]">
            <Input label="Email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@institution.edu" />
            <Input label="Password" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
            <div className="flex items-end">
              <Button type="submit" disabled={busy || warming} className="w-full rounded-full">
                {busy ? <Spinner /> : "Sign in"}
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
