"use client";

/* Premium landing page — no fake statistics, no fake testimonials. */
import Link from "next/link";
import { Badge, LinkButton } from "@/components/ui";

const FEATURES = [
  {
    icon: "✦",
    title: "Intent-aware matching",
    body: "Describe what you need in plain language. The AI engine interprets your request, validates it, and ranks alumni against a transparent weighted model — expertise, capability, willingness, context, availability and relationships.",
  },
  {
    icon: "⬡",
    title: "Support network assembly",
    body: "One mentor is rarely enough. Our set-cover engine assembles the smallest complementary team across your requirements and explains every pick — before anyone is contacted.",
  },
  {
    icon: "◈",
    title: "Institutional knowledge graph",
    body: "Skills, expertise, needs, projects and collaborations live in a real relationship graph. Every edge is sourced, timestamped and consent-aware — never decorative.",
  },
  {
    icon: "◎",
    title: "Consent-first introductions",
    body: "Requests carry full context. Recipients accept, decline or ask for more information. Contact details are shared only after acceptance — every step is audited.",
  },
  {
    icon: "⬡",
    title: "Bidirectional discovery",
    body: "Students find alumni who can help. Alumni find students and projects worth their time. One intelligence layer serves both directions.",
  },
  {
    icon: "⚙",
    title: "Admin-configurable AI",
    body: "Bring your own OpenAI-compatible provider — OpenAI, Groq, Gemini, OpenRouter, Mistral, Together, Hack Club, or any custom endpoint. Keys are encrypted at rest, masked in the UI, and switchable without a redeploy.",
  },
];

const FLOW = [
  { step: "01", title: "Express", body: "A student types a goal in natural language — no endless forms." },
  { step: "02", title: "Interpret", body: "AI extracts a structured intent you review and confirm." },
  { step: "03", title: "Assemble", body: "Hybrid retrieval + ranking finds people; set-cover builds the network." },
  { step: "04", title: "Consent", body: "Every introduction requires explicit acceptance before contact is shared." },
  { step: "05", title: "Collaborate", body: "Track goals, progress and verified outcomes that improve future matching." },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-screen flex-col">
      {/* Nav */}
      <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[var(--background)]/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-5">
          <Link href="/" className="flex items-center gap-2.5 font-semibold">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--accent)] text-white">
              A
            </span>
            AlumniMeet <span className="text-[var(--accent)]">AI</span>
          </Link>
          <nav className="flex items-center gap-2 sm:gap-4">
            <a href="#how" className="hidden text-sm text-[var(--muted)] hover:text-[var(--foreground)] sm:block">
              How it works
            </a>
            <a href="#features" className="hidden text-sm text-[var(--muted)] hover:text-[var(--foreground)] sm:block">
              Platform
            </a>
            <LinkButton href="/login" variant="ghost" size="sm">
              Sign in
            </LinkButton>
            <LinkButton href="/register" size="sm">
              Get started
            </LinkButton>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(700px 320px at 20% -10%, rgba(124,108,255,.22), transparent), radial-gradient(600px 300px at 85% 10%, rgba(79,209,197,.12), transparent)",
          }}
        />
        <div className="relative mx-auto max-w-[1200px] px-5 pt-20 pb-24 sm:pt-28">
          <Badge tone="accent" className="mb-5">
            AI-native institutional opportunity network
          </Badge>
          <div className="grid items-center gap-12 lg:grid-cols-[1.05fr_0.95fr]">
            <div>
              <h1 className="font-display max-w-3xl text-5xl leading-[1.02] tracking-tight sm:text-7xl">
                Don&rsquo;t just connect people.
                <span className="mt-2 block bg-gradient-to-r from-[#c4b5fd] via-white to-[var(--accent-2)] bg-clip-text text-transparent">
                  Connect potential to opportunity.
                </span>
              </h1>
              <p className="mt-6 max-w-xl text-base leading-relaxed text-[var(--muted)] sm:text-lg">
                One sentence from a student. Four alumni, each with a job.
                Contact stays hidden until both sides agree.
              </p>
              <div className="mt-9 flex flex-wrap gap-3">
                <LinkButton href="/login" size="lg" className="rounded-full px-7 shadow-[0_10px_40px_-12px_rgba(124,108,255,0.8)]">
                  Open the demo
                </LinkButton>
                <LinkButton href="/register" variant="secondary" size="lg" className="rounded-full">
                  Join an institution
                </LinkButton>
              </div>
            </div>

            <div className="rounded-3xl border border-white/10 bg-white/[0.03] p-5 shadow-[0_30px_80px_-40px_rgba(124,108,255,0.7)] backdrop-blur">
              <p className="text-[10px] font-semibold uppercase tracking-[0.22em] text-[var(--muted)]">
                Live match · AgriSight
              </p>
              <p className="font-display mt-3 text-2xl leading-snug">
                “I am launching an agricultural AI drone. I need vision, manufacturing, and funding.”
              </p>
              <div className="mt-5 space-y-2">
                {[
                  ["Computer vision", "Vikram Rao", "Orbital Systems"],
                  ["Manufacturing", "Meera Iyer", "Ironbridge"],
                  ["Funding", "Arjun Mehta", "Crestline Ventures"],
                  ["Field robotics", "Lakshmi Nair", "AgriSense"],
                ].map(([slot, name, org]) => (
                  <div key={slot} className="flex items-center justify-between rounded-2xl border border-white/8 bg-black/20 px-4 py-3">
                    <div>
                      <p className="text-sm font-medium">{name}</p>
                      <p className="text-xs text-[var(--muted)]">{slot} · {org}</p>
                    </div>
                    <span className="h-2 w-2 rounded-full bg-[var(--accent-2)]" />
                  </div>
                ))}
              </div>
              <p className="mt-4 text-xs text-[var(--accent-2)]">4 of 4 requirements covered · consent still required</p>
            </div>
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="border-t border-[var(--border)] bg-[var(--surface)]/40 py-20">
        <div className="mx-auto max-w-[1200px] px-5">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            From a sentence to a support network
          </h2>
          <p className="mt-3 max-w-2xl text-sm text-[var(--muted)]">
            A deterministic pipeline with AI where it belongs — interpretation,
            explanation and orchestration — and proven algorithms where they
            belong — permissions, retrieval, ranking and optimization.
          </p>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {FLOW.map((f) => (
              <div
                key={f.step}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 card-hover"
              >
                <p className="font-mono text-xs text-[var(--accent)]">{f.step}</p>
                <p className="mt-2 font-semibold">{f.title}</p>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--muted)]">
                  {f.body}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-20">
        <div className="mx-auto max-w-[1200px] px-5">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Built as an intelligence layer, not a chatbot
          </h2>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 card-hover"
              >
                <span className="grid h-9 w-9 place-items-center rounded-lg bg-[var(--accent)]/12 text-[var(--accent)]">
                  {f.icon}
                </span>
                <h3 className="mt-4 font-semibold">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[var(--muted)]">
                  {f.body}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-[var(--border)] py-20">
        <div className="mx-auto max-w-[1200px] px-5 text-center">
          <h2 className="text-2xl font-semibold sm:text-3xl">
            Ready to activate your institutional network?
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-sm text-[var(--muted)]">
            Register with your institution slug, create a student or alumni
            profile through conversational onboarding, and run your first match
            in minutes.
          </p>
          <div className="mt-8 flex justify-center gap-3">
            <LinkButton href="/register" size="lg">
              Create an account
            </LinkButton>
            <LinkButton href="/login" variant="secondary" size="lg">
              Sign in
            </LinkButton>
          </div>
          <p className="mt-6 text-[11px] text-[var(--muted)]">
            Demo institution: <code className="text-[var(--accent-2)]">demo-institute-of-technology</code>
            {" · "}Demo credentials are listed in the repository README.
          </p>
        </div>
      </section>

      <footer className="border-t border-[var(--border)] py-6 text-center text-[11px] text-[var(--muted)]">
        AlumniMeet AI · All demo data is fictional · © {new Date().getFullYear()}
      </footer>
    </div>
  );
}
