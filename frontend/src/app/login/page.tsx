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

  function useDemo(address: string) {
    setEmail(address);
    setPassword("DemoPass123!");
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
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-md animate-fade-up">
        <Link href="/" className="mb-8 flex items-center justify-center gap-2 text-lg font-semibold">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--accent)] text-white">
            A
          </span>
          AlumniMeet <span className="text-[var(--accent)]">AI</span>
        </Link>
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-7">
          <h1 className="text-xl font-semibold">Welcome back</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Sign in to your institutional account.
          </p>

          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            {warming && (
              <p className="text-sm text-[var(--muted)]">
                Preparing the demo campus. The first open takes about a minute, then sign-in works.
              </p>
            )}
            {error && <Toast kind="error">{error}</Toast>}
            <Input
              label="Email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@institution.edu"
            />
            <Input
              label="Password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
            <Button type="submit" disabled={busy || warming} className="w-full">
              {busy ? <Spinner /> : "Sign in"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-[var(--muted)]">
            No account?{" "}
            <Link href="/register" className="text-[var(--accent)] hover:underline">
              Register
            </Link>
          </p>
        </div>

        <div className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--surface)]/60 p-4 text-[11px] leading-relaxed text-[var(--muted)]">
          <p className="font-semibold text-[var(--foreground)]">Demo accounts</p>
          <p className="mt-1">
            Student ·{" "}
            <button type="button" className="underline" onClick={() => useDemo("aarav.drone@students.demoit.edu")}>
              aarav.drone@students.demoit.edu
            </button>
          </p>
          <p>
            Alumni ·{" "}
            <button type="button" className="underline" onClick={() => useDemo("vikram.rao@alumni.demoit.edu")}>
              vikram.rao@alumni.demoit.edu
            </button>
          </p>
          <p>
            Institution admin ·{" "}
            <button type="button" className="underline" onClick={() => useDemo("admin@demoit.edu")}>
              admin@demoit.edu
            </button>
          </p>
          <p>
            Super admin ·{" "}
            <button type="button" className="underline" onClick={() => useDemo("superadmin@alumnimeet.ai")}>
              superadmin@alumnimeet.ai
            </button>
          </p>
          <p className="mt-1">Password for every demo account: DemoPass123!</p>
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
