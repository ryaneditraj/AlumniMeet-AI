"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Input, Select, Toast, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({
    email: "",
    password: "",
    full_name: "",
    role: "STUDENT",
    institution_slug: "demo-institute-of-technology",
    institution_name: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const payload: Record<string, unknown> = { ...form };
      if (form.role !== "INSTITUTION_ADMIN" || !form.institution_name) {
        delete payload.institution_name;
      }
      if (form.role !== "INSTITUTION_ADMIN") delete payload.institution_name;
      await register(payload);
      router.replace("/onboarding");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-md animate-fade-up">
        <Link href="/" className="mb-8 flex items-center justify-center gap-2 text-lg font-semibold">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--accent)] text-white">
            A
          </span>
          AlumniMeet <span className="text-[var(--accent)]">AI</span>
        </Link>
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-7">
          <h1 className="text-xl font-semibold">Create your account</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Join your institutional opportunity network.
          </p>

          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            {error && <Toast kind="error">{error}</Toast>}
            <Input
              label="Full name"
              required
              value={form.full_name}
              onChange={(e) => set("full_name", e.target.value)}
              placeholder="Your name"
            />
            <Input
              label="Email"
              type="email"
              required
              value={form.email}
              onChange={(e) => set("email", e.target.value)}
              placeholder="you@institution.edu"
            />
            <Input
              label="Password"
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => set("password", e.target.value)}
              hint="At least 8 characters"
              placeholder="••••••••"
            />
            <Select
              label="I am a…"
              value={form.role}
              onChange={(e) => set("role", e.target.value)}
            >
              <option value="STUDENT">Student</option>
              <option value="ALUMNI">Alumnus / Alumna</option>
              <option value="INSTITUTION_ADMIN">Institution administrator</option>
            </Select>
            {form.role === "INSTITUTION_ADMIN" ? (
              <Input
                label="New institution name"
                value={form.institution_name}
                onChange={(e) => set("institution_name", e.target.value)}
                placeholder="Leave blank to join an existing institution"
              />
            ) : (
              <Input
                label="Institution slug"
                value={form.institution_slug}
                onChange={(e) => set("institution_slug", e.target.value)}
                hint="Demo: demo-institute-of-technology"
              />
            )}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? <Spinner /> : "Create account"}
            </Button>
          </form>

          <p className="mt-5 text-center text-sm text-[var(--muted)]">
            Already registered?{" "}
            <Link href="/login" className="text-[var(--accent)] hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
