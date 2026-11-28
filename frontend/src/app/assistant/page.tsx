"use client";

/* Conversational AI request interface.
 * 1. Student/alumni types a natural-language request
 * 2. AI extracts a structured intent → user reviews & edits
 * 3. Confirm → matching pipeline → explainable recommendations
 * 4. Optionally assemble a support network (students) */
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Badge,
  Button,
  Card,
  Skeleton,
  Spinner,
  Toast,
} from "@/components/ui";
import { post } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Intent {
  need_types: string[];
  domains: string[];
  skills_required: string[];
  goals: string[];
  preferences: string[];
  timeline: string;
  keywords: string[];
  institution_scope: string;
  available_only: boolean;
  max_candidates: number;
}

interface Rec {
  user_id: string;
  name: string;
  score: number;
  breakdown: Record<string, number>;
  signals: string[];
  explanation: string;
  meta: Record<string, unknown>;
}

interface NetworkMember {
  user_id: string;
  name: string;
  role: string;
  rationale: string;
  contribution: string;
  score: number;
  covered_slots: string[];
}

interface Network {
  network_id?: string;
  title: string;
  summary: string;
  requirements: { slot: string; priority: number; covered_by: string[] }[];
  members: NetworkMember[];
  coverage_pct: number;
  mode: string;
  status?: string;
  next_step?: string;
}

const PRESETS = [
  "I want to find a cybersecurity mentor.",
  "I am building an AI startup and need fundraising guidance.",
  "I need an internship at a fintech company.",
  "I want to collaborate with someone doing robotics research.",
  "I need a manufacturing contact for my prototype.",
  "I am launching an agricultural AI drone startup. I need computer vision expertise, manufacturing guidance and funding advice.",
];

const WEIGHT_LABELS: Record<string, string> = {
  expertise_relevance: "Expertise",
  capability_fit: "Capability",
  willingness: "Willingness",
  goal_context: "Goal fit",
  availability: "Availability",
  relationship_access: "Relationship",
};

export default function AssistantPage() {
  const { user } = useAuth();
  const isAlumni = user?.role === "ALUMNI";
  const [text, setText] = useState("");
  const [step, setStep] = useState<"compose" | "review" | "results">("compose");
  const [intent, setIntent] = useState<Intent | null>(null);
  const [mode, setMode] = useState<string | null>(null);
  const [recs, setRecs] = useState<Rec[]>([]);
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [network, setNetwork] = useState<Network | null>(null);
  const [, setRequestId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [introFor, setIntroFor] = useState<{ id: string; name: string } | null>(null);
  const [introMsg, setIntroMsg] = useState("");
  const [introSent, setIntroSent] = useState<string | null>(null);

  async function interpret(sample?: string) {
    const t = sample ?? text;
    if (!t.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await post<{ intent: Intent; mode: string; note: string }>(
        "/api/matching/interpret",
        { text: t, direction: isAlumni ? "alumni_to_student" : "student_to_alumni" }
      );
      setIntent(res.intent);
      setMode(res.mode);
      setText(t);
      setStep("review");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Interpretation failed");
    } finally {
      setBusy(false);
    }
  }

  async function runMatch() {
    if (!intent) return;
    setBusy(true);
    setError(null);
    try {
      const res = await post<{
        request_id: string | null;
        intent: Intent;
        recommendations: Rec[];
        mode: string;
        weights: Record<string, number>;
      }>("/api/matching/run", {
        text,
        intent,
        top_n: 10,
        save_request: true,
      });
      setRecs(res.recommendations);
      setWeights(res.weights);
      setMode(res.mode);
      setRequestId(res.request_id);
      setStep("results");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Matching failed");
    } finally {
      setBusy(false);
    }
  }

  async function assembleNetwork() {
    if (!intent) return;
    setBusy(true);
    setError(null);
    try {
      const res = await post<Network>("/api/matching/network", {
        text,
        intent,
        max_members: 6,
      });
      setNetwork(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assembly failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendIntro() {
    if (!introFor || !introMsg.trim()) return;
    setBusy(true);
    try {
      await post("/api/introductions", {
        target_id: introFor.id,
        message: introMsg.trim(),
        context: { source: "assistant", request_text: text.slice(0, 500) },
      });
      setIntroSent(introFor.name);
      setIntroFor(null);
      setIntroMsg("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">
              {isAlumni ? "Find students & projects" : "AI opportunity assistant"}
            </h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {isAlumni
                ? "Describe what you can offer — the engine discovers students who need exactly that."
                : "Describe what you need in plain language. You review the interpretation before anything runs."}
            </p>
          </div>
          <AiModeBadge mode={mode} />
        </div>

        {error && <Toast kind="error">{error}</Toast>}
        {introSent && (
          <Toast kind="success">
            Introduction request sent to {introSent} — they must accept before
            contact details are shared.
          </Toast>
        )}

        {step === "compose" && (
          <Card className="animate-fade-up">
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={5}
              placeholder={
                isAlumni
                  ? "e.g. I can mentor students interested in cybersecurity, offer internships and review their security projects…"
                  : "e.g. I am launching an agricultural AI drone startup. I need computer vision expertise, manufacturing guidance and funding advice…"
              }
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-4 py-3 text-sm focus:border-[var(--accent)] focus:outline-none resize-y"
            />
            <div className="mt-3 flex items-center justify-between gap-3">
              <span className="text-[11px] text-[var(--muted)]">
                {text.length}/4000 · Ctrl+Enter to interpret
              </span>
              <Button
                onClick={() => interpret()}
                disabled={!text.trim() || busy}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) interpret();
                }}
              >
                {busy ? <Spinner /> : "Interpret request →"}
              </Button>
            </div>

            <div className="mt-5 border-t border-[var(--border)] pt-4">
              <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                Try an example
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {PRESETS.map((p) => (
                  <button
                    key={p}
                    onClick={() => interpret(p)}
                    disabled={busy}
                    className="rounded-full border border-[var(--border)] px-3 py-1.5 text-left text-xs text-[var(--muted)] transition-colors hover:border-[var(--accent)] hover:text-[var(--foreground)] disabled:opacity-50"
                  >
                    {p.length > 64 ? p.slice(0, 64) + "…" : p}
                  </button>
                ))}
              </div>
            </div>
          </Card>
        )}

        {step === "review" && intent && (
          <div className="space-y-4 animate-fade-up">
            <Card>
              <div className="flex items-center justify-between">
                <h2 className="font-semibold">Review the interpretation</h2>
                <AiModeBadge mode={mode} />
              </div>
              <p className="mt-1 text-xs text-[var(--muted)]">
                Edit anything that looks wrong — this drives the matching
                pipeline. Nothing was stored until you confirm.
              </p>

              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <ChipEditor
                  label="Need types"
                  items={intent.need_types}
                  onChange={(v) => setIntent({ ...intent, need_types: v })}
                />
                <ChipEditor
                  label="Domains"
                  items={intent.domains}
                  onChange={(v) => setIntent({ ...intent, domains: v })}
                />
                <ChipEditor
                  label="Skills required"
                  items={intent.skills_required}
                  onChange={(v) => setIntent({ ...intent, skills_required: v })}
                />
                <ChipEditor
                  label="Goals"
                  items={intent.goals}
                  onChange={(v) => setIntent({ ...intent, goals: v })}
                />
              </div>

              <div className="mt-4 flex flex-wrap gap-4 text-xs text-[var(--muted)]">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={intent.available_only}
                    onChange={(e) =>
                      setIntent({ ...intent, available_only: e.target.checked })
                    }
                    className="accent-[var(--accent)]"
                    disabled
                  />
                  Only available &amp; opted-in people (enforced)
                </label>
                <span>Timeline: {intent.timeline.replace("_", " ")}</span>
                <span>Max candidates: {intent.max_candidates}</span>
              </div>
            </Card>

            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => setStep("compose")}>
                ← Rewrite
              </Button>
              <Button onClick={runMatch} disabled={busy} className="flex-1">
                {busy ? <Spinner /> : "Confirm & run matching →"}
              </Button>
            </div>
          </div>
        )}

        {step === "results" && (
          <div className="space-y-6 animate-fade-up">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">
                  {isAlumni ? "Recommended students" : "Recommended alumni"}
                </h2>
                <p className="text-xs text-[var(--muted)]">
                  {recs.length} candidates · hybrid retrieval + weighted ranking
                </p>
              </div>
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => setStep("compose")}>
                  ← New request
                </Button>
                <Button variant="secondary" onClick={() => setStep("review")}>
                  Edit intent
                </Button>
              </div>
            </div>

            {/* Weight legend */}
            <div className="flex flex-wrap gap-2">
              {Object.entries(weights).map(([k, v]) => (
                <Badge key={k} tone="neutral">
                  {WEIGHT_LABELS[k] ?? k} {Math.round(v * 100)}%
                </Badge>
              ))}
            </div>

            {/* Network assembly (students only) */}
            {!isAlumni && (
              <Card className="border-[var(--accent)]/35">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="font-semibold">⬡ Assemble a support network</h3>
                    <p className="text-xs text-[var(--muted)]">
                      Instead of top-5 lists — cover every requirement with the
                      smallest complementary team.
                    </p>
                  </div>
                  <Button onClick={assembleNetwork} disabled={busy}>
                    {busy ? <Spinner /> : "Assemble network"}
                  </Button>
                </div>

                {network && (
                  <div className="mt-5 space-y-4 border-t border-[var(--border)] pt-4">
                    <div className="flex flex-wrap items-center gap-3">
                      <Badge tone="success">{network.coverage_pct}% coverage</Badge>
                      <AiModeBadge mode={network.mode} />
                      <span className="text-xs text-[var(--muted)]">
                        {network.members.length} members
                      </span>
                    </div>
                    <p className="text-sm text-[var(--muted)]">{network.summary}</p>

                    <div className="grid gap-3 sm:grid-cols-2">
                      {network.members.map((m) => (
                        <div
                          key={m.user_id}
                          className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-4"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <p className="text-sm font-medium">{m.name}</p>
                              <p className="text-[11px] text-[var(--accent)]">{m.role}</p>
                            </div>
                            <Badge tone="accent">{Math.round(m.score * 100)}</Badge>
                          </div>
                          <p className="mt-2 text-xs leading-relaxed text-[var(--muted)]">
                            {m.rationale}
                          </p>
                          <div className="mt-2 flex flex-wrap gap-1">
                            {m.covered_slots.map((s) => (
                              <Badge key={s} tone="info">
                                {s}
                              </Badge>
                            ))}
                          </div>
                          <Button
                            size="sm"
                            variant="secondary"
                            className="mt-3"
                            onClick={() => {
                              setIntroFor({ id: m.user_id, name: m.name });
                              setIntroMsg(
                                `Hi ${m.name.split(" ")[0]}, I am putting together a support network and would value your help with: ${m.covered_slots.join(", ")}.`
                              );
                            }}
                          >
                            Request introduction
                          </Button>
                        </div>
                      ))}
                    </div>
                    <p className="text-[11px] text-[var(--muted)]">
                      {network.next_step}
                    </p>
                  </div>
                )}
              </Card>
            )}

            {/* Recommendations */}
            {busy && !recs.length ? (
              <div className="space-y-3">
                <Skeleton className="h-32" />
                <Skeleton className="h-32" />
              </div>
            ) : recs.length ? (
              <div className="space-y-4">
                {recs.map((r, idx) => (
                  <Card key={r.user_id} hover>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <span className="grid h-9 w-9 place-items-center rounded-full bg-[var(--accent)]/12 text-sm font-semibold text-[var(--accent)]">
                          {idx + 1}
                        </span>
                        <div>
                          <p className="font-medium">{r.name}</p>
                          <p className="text-xs text-[var(--muted)]">
                            {[r.meta?.org, r.meta?.role_title, r.meta?.department]
                              .map((x) => String(x ?? ""))
                              .filter(Boolean)
                              .join(" · ") || String(r.meta?.program ?? "") || ""}
                          </p>
                        </div>
                      </div>
                      <div className="text-right">
                        <Badge tone="accent">{Math.round(r.score * 100)}% match</Badge>
                        {r.meta?.verified ? (
                          <p className="mt-1 text-[10px] text-[var(--success)]">
                            ✓ verified alumnus
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <p className="mt-3 text-sm leading-relaxed">{r.explanation}</p>

                    {/* Score breakdown bar */}
                    <div className="mt-4">
                      <div className="flex h-2 overflow-hidden rounded-full bg-[var(--surface-2)]">
                        {Object.entries(r.breakdown).map(([k, v]) => (
                          <div
                            key={k}
                            title={`${WEIGHT_LABELS[k] ?? k}: ${(v * 100).toFixed(0)}`}
                            style={{
                              width: `${Math.max(
                                    0,
                                    (v * (weights[k] ?? 0.1)) * 100
                                  )}%`,
                            }}
                            className={
                              k === "expertise_relevance"
                                ? "bg-[var(--accent)]"
                                : k === "capability_fit"
                                  ? "bg-[var(--accent-2)]"
                                  : k === "willingness"
                                    ? "bg-[var(--success)]"
                                    : k === "goal_context"
                                      ? "bg-[#a78bfa]"
                                      : k === "availability"
                                        ? "bg-[var(--warning)]"
                                        : "bg-[var(--muted)]"
                            }
                          />
                        ))}
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-[var(--muted)]">
                        {Object.entries(r.breakdown).map(([k, v]) => (
                          <span key={k}>
                            {WEIGHT_LABELS[k] ?? k} {Math.round(v * 100)}
                          </span>
                        ))}
                      </div>
                    </div>

                    {r.signals?.length ? (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {r.signals.map((s) => (
                          <Badge key={s} tone="info">
                            {s}
                          </Badge>
                        ))}
                      </div>
                    ) : null}

                    <div className="mt-4 flex gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setIntroFor({ id: r.user_id, name: r.name });
                          setIntroMsg(
                            `Hi ${r.name.split(" ")[0]}, I came across your profile through AlumniMeet AI and would appreciate your guidance regarding: ${(r.signals ?? []).slice(0, 2).join("; ") || "my goals"}.`
                          );
                        }}
                      >
                        Request introduction
                      </Button>
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              <Card>
                <p className="text-sm text-[var(--muted)]">
                  No candidates matched. Try broadening your request.
                </p>
              </Card>
            )}
          </div>
        )}

        {/* Intro modal (inline) */}
        {introFor && (
          <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4">
            <Card className="w-full max-w-lg animate-fade-up">
              <h3 className="font-semibold">Request introduction to {introFor.name}</h3>
              <p className="mt-1 text-xs text-[var(--muted)]">
                They receive your message with context. Contact details are
                shared only if they accept.
              </p>
              <textarea
                value={introMsg}
                onChange={(e) => setIntroMsg(e.target.value)}
                rows={5}
                className="mt-4 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-3 text-sm focus:border-[var(--accent)] focus:outline-none"
              />
              <div className="mt-4 flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setIntroFor(null)}>
                  Cancel
                </Button>
                <Button onClick={sendIntro} disabled={busy || introMsg.length < 20}>
                  {busy ? <Spinner /> : "Send request"}
                </Button>
              </div>
            </Card>
          </div>
        )}
      </div>
    </AppShell>
  );
}

function ChipEditor({
  label,
  items,
  onChange,
}: {
  label: string;
  items: string[];
  onChange: (v: string[]) => void;
}) {
  return (
    <div>
      <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted)]">
        {label}
      </p>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {items.map((item, i) => (
          <span
            key={`${item}-${i}`}
            className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-xs"
          >
            {item}
            <button
              onClick={() => onChange(items.filter((_, j) => j !== i))}
              className="text-[var(--muted)] hover:text-[var(--danger)]"
              aria-label={`Remove ${item}`}
            >
              ×
            </button>
          </span>
        ))}
        <button
          onClick={() => {
            const v = prompt(`Add to ${label}:`);
            if (v) onChange([...items, v]);
          }}
          className="rounded-full border border-dashed border-[var(--border)] px-2.5 py-1 text-xs text-[var(--muted)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
        >
          + add
        </button>
      </div>
    </div>
  );
}
