"use client";

/* Introductions inbox + collaborations + outcomes. */
import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { get, post, patch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Intro {
  id: string;
  status: string;
  requester_name: string;
  target_name: string;
  message: string;
  response_message: string | null;
  counterpart_contact: string | null;
  can_respond: boolean;
  can_withdraw: boolean;
  created_at: string;
}

interface Collaboration {
  id: string;
  title: string;
  goal: string;
  expected_contribution: string | null;
  status: string;
  progress_pct: number;
  requester_name: string | null;
  target_name: string | null;
  outcomes: {
    id: string;
    type: string;
    description: string | null;
    verified: boolean;
    feedback_rating: number | null;
  }[];
}

const OUTCOME_TYPES = [
  "mentorship_completed",
  "internship_secured",
  "funding_guidance_received",
  "project_collaboration_initiated",
  "research_collaboration_completed",
  "industry_introduction_completed",
  "other",
];

function IntroductionsInner() {
  const { user } = useAuth();
  const params = useSearchParams();
  const target = params.get("target");
  const targetName = params.get("name");

  const [intros, setIntros] = useState<Intro[]>([]);
  const [collabs, setCollabs] = useState<Collaboration[]>([]);
  const [tab, setTab] = useState<"inbox" | "collabs">(target ? "collabs" : "inbox");
  const [loading, setLoading] = useState(true);
  const [responding, setResponding] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const [composing, setComposing] = useState(Boolean(target));
  const [compose, setCompose] = useState({
    target_id: target ?? "",
    message: `Hi ${targetName?.split(" ")[0] ?? "there"}, I would value your guidance regarding my goals.`,
  });
  const [busy, setBusy] = useState(false);

  const [outcomeFor, setOutcomeFor] = useState<string | null>(null);
  const [outcome, setOutcome] = useState({ type: "mentorship_completed", description: "", rating: 5 });

  function load() {
    return Promise.all([
      get<{ introductions: Intro[] }>("/api/introductions"),
      get<{ collaborations: Collaboration[] }>("/api/introductions/collaborations"),
    ])
      .then(([i, c]) => {
        setIntros(i.introductions);
        setCollabs(c.collaborations);
      })
      .catch(() => {
        /* ignore */
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    void load();
  }, []);

  async function respond(id: string, action: "accept" | "decline" | "request_more_info") {
    try {
      await post(`/api/introductions/${id}/respond`, {
        action,
        response_message: reply || undefined,
      });
      setMsg(
        action === "accept"
          ? "Accepted — contact details shared with the requester."
          : action === "decline"
            ? "Declined."
            : "More information requested."
      );
      setResponding(null);
      setReply("");
      void load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  async function withdraw(id: string) {
    try {
      await post(`/api/introductions/${id}/withdraw`, {});
      void load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  async function sendRequest(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await post("/api/introductions", compose);
      setMsg("Introduction request sent — awaiting consent.");
      setComposing(false);
      void load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  async function recordOutcome(collabId: string) {
    setBusy(true);
    try {
      await post(`/api/introductions/collaborations/${collabId}/outcomes`, {
        type: outcome.type,
        description: outcome.description,
        feedback_rating: Number(outcome.rating) || null,
      });
      setOutcomeFor(null);
      setOutcome({ type: "mentorship_completed", description: "", rating: 5 });
      setMsg("Outcome recorded — an admin can verify it to count as a ranking signal.");
      void load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  async function setProgress(collabId: string, pct: number, status?: string) {
    try {
      await patch(`/api/introductions/collaborations/${collabId}`, {
        progress_pct: pct,
        status,
      });
      void load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">Introductions &amp; collaborations</h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              Consent-gated introductions · contact shared only after acceptance
            </p>
          </div>
          <div className="flex gap-2">
            <Button variant={tab === "inbox" ? "primary" : "secondary"} size="sm" onClick={() => setTab("inbox")}>
              Inbox ({intros.length})
            </Button>
            <Button variant={tab === "collabs" ? "primary" : "secondary"} size="sm" onClick={() => setTab("collabs")}>
              Collaborations ({collabs.length})
            </Button>
            {(user?.role === "STUDENT" || user?.role === "ALUMNI") && (
              <Button size="sm" onClick={() => setComposing((v) => !v)}>
                + New request
              </Button>
            )}
          </div>
        </div>

        {msg && (
          <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-3 text-sm text-[var(--accent)]">
            {msg}
          </div>
        )}

        {composing && (
          <Card className="animate-fade-up">
            <h2 className="font-semibold">Request an introduction</h2>
            <form onSubmit={sendRequest} className="mt-3 space-y-3">
              <Input
                label="Target user ID"
                required
                value={compose.target_id}
                onChange={(e) => setCompose({ ...compose, target_id: e.target.value })}
                hint="Pick a person from recommendations or discovery"
              />
              <Textarea
                label="Message with context"
                required
                minLength={20}
                rows={4}
                value={compose.message}
                onChange={(e) => setCompose({ ...compose, message: e.target.value })}
                hint="Explain who you are and what you hope to gain — at least 20 characters"
              />
              <div className="flex gap-2">
                <Button type="submit" disabled={busy}>
                  {busy ? <Spinner /> : "Send request"}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setComposing(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          </Card>
        )}

        {tab === "inbox" ? (
          loading ? (
            <div className="space-y-3">
              <div className="skeleton h-28 rounded-xl" />
              <div className="skeleton h-28 rounded-xl" />
            </div>
          ) : intros.length ? (
            <div className="space-y-3">
              {intros.map((i) => (
                <Card key={i.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="font-medium">
                        {i.can_respond ? i.requester_name : i.target_name}
                      </p>
                      <p className="text-[11px] text-[var(--muted)]">
                        {i.can_respond ? "→ you" : "you →"} ·{" "}
                        {new Date(i.created_at).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge
                        tone={
                          i.status === "accepted"
                            ? "success"
                            : i.status === "declined" || i.status === "withdrawn"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {i.status.replace("_", " ")}
                      </Badge>
                    </div>
                  </div>
                  <p className="mt-3 text-sm text-[var(--muted)]">&ldquo;{i.message}&rdquo;</p>
                  {i.response_message && (
                    <p className="mt-2 rounded-lg bg-[var(--surface-2)] px-3 py-2 text-sm">
                      ↳ {i.response_message}
                    </p>
                  )}
                  {i.counterpart_contact && (
                    <p className="mt-2 text-xs text-[var(--success)]">
                      ✓ Contact shared: <code>{i.counterpart_contact}</code>
                    </p>
                  )}
                  {!i.counterpart_contact && i.status === "pending" && !i.can_respond && (
                    <p className="mt-2 text-[11px] text-[var(--muted)]">
                      Contact details hidden until the recipient accepts.
                    </p>
                  )}

                  {i.can_respond && (
                    <div className="mt-4">
                      {responding === i.id ? (
                        <div className="space-y-2">
                          <Textarea
                            rows={3}
                            value={reply}
                            onChange={(e) => setReply(e.target.value)}
                            placeholder="Optional response message…"
                          />
                          <div className="flex flex-wrap gap-2">
                            <Button size="sm" onClick={() => respond(i.id, "accept")}>
                              Accept &amp; share contact
                            </Button>
                            <Button size="sm" variant="secondary" onClick={() => respond(i.id, "request_more_info")}>
                              Request more info
                            </Button>
                            <Button size="sm" variant="danger" onClick={() => respond(i.id, "decline")}>
                              Decline
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setResponding(null)}>
                              Cancel
                            </Button>
                          </div>
                        </div>
                      ) : (
                        <Button size="sm" onClick={() => setResponding(i.id)}>
                          Respond
                        </Button>
                      )}
                    </div>
                  )}
                  {i.can_withdraw && (
                    <Button size="sm" variant="ghost" className="mt-2" onClick={() => withdraw(i.id)}>
                      Withdraw
                    </Button>
                  )}
                </Card>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No introductions yet"
              description="Requests you send and receive will appear here with full context."
              icon="◎"
            />
          )
        ) : loading ? (
          <div className="space-y-3">
            <div className="skeleton h-32 rounded-xl" />
          </div>
        ) : collabs.length ? (
          <div className="space-y-4">
            {collabs.map((c) => (
              <Card key={c.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-medium">{c.title}</h3>
                    <p className="text-xs text-[var(--muted)]">
                      {[c.requester_name, c.target_name].filter(Boolean).join(" ↔ ")}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={c.status === "active" ? "accent" : c.status === "completed" ? "success" : "neutral"}>
                      {c.status}
                    </Badge>
                    <Badge tone="neutral">{c.progress_pct}%</Badge>
                  </div>
                </div>
                <p className="mt-3 text-sm text-[var(--muted)]">
                  <span className="text-[var(--foreground)]">Goal:</span> {c.goal}
                </p>
                {c.expected_contribution && (
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    Expected contribution: {c.expected_contribution}
                  </p>
                )}

                {/* Progress control */}
                <div className="mt-4">
                  <div className="flex items-center gap-3">
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={10}
                      value={c.progress_pct}
                      onChange={(e) => setProgress(c.id, Number(e.target.value))}
                      className="flex-1 accent-[var(--accent)]"
                    />
                    <span className="text-xs tabular-nums text-[var(--muted)]">
                      {c.progress_pct}%
                    </span>
                    {c.status === "active" && (
                      <Button size="sm" variant="secondary" onClick={() => setProgress(c.id, 100, "completed")}>
                        Mark complete
                      </Button>
                    )}
                  </div>
                </div>

                {/* Outcomes */}
                <div className="mt-4 border-t border-[var(--border)] pt-3">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
                      Outcomes
                    </p>
                    <Button size="sm" variant="ghost" onClick={() => setOutcomeFor(outcomeFor === c.id ? null : c.id)}>
                      + Record outcome
                    </Button>
                  </div>
                  {c.outcomes.length ? (
                    <ul className="mt-2 space-y-1.5">
                      {c.outcomes.map((o) => (
                        <li key={o.id} className="flex items-center justify-between rounded-lg bg-[var(--surface-2)] px-3 py-2 text-xs">
                          <span>
                            {o.type.replace(/_/g, " ")}
                            {o.description ? ` — ${o.description}` : ""}
                          </span>
                          <span className="flex items-center gap-2">
                            {o.feedback_rating ? <span>★ {o.feedback_rating}</span> : null}
                            <Badge tone={o.verified ? "success" : "warning"}>
                              {o.verified ? "verified" : "reported"}
                            </Badge>
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-2 text-xs text-[var(--muted)]">
                      No outcomes recorded. Acceptance of an intro alone is never
                      counted as an outcome.
                    </p>
                  )}
                  {outcomeFor === c.id && (
                    <div className="mt-3 space-y-2 rounded-lg border border-[var(--border)] p-3">
                      <Select
                        label="Outcome type"
                        value={outcome.type}
                        onChange={(e) => setOutcome({ ...outcome, type: e.target.value })}
                      >
                        {OUTCOME_TYPES.map((t) => (
                          <option key={t} value={t}>{t.replace(/_/g, " ")}</option>
                        ))}
                      </Select>
                      <Textarea
                        label="Description"
                        rows={2}
                        value={outcome.description}
                        onChange={(e) => setOutcome({ ...outcome, description: e.target.value })}
                      />
                      <label className="block text-xs text-[var(--muted)]">
                        Feedback rating
                        <select
                          value={outcome.rating}
                          onChange={(e) => setOutcome({ ...outcome, rating: Number(e.target.value) })}
                          className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
                        >
                          {[5, 4, 3, 2, 1].map((n) => (
                            <option key={n} value={n}>{n} ★</option>
                          ))}
                        </select>
                      </label>
                      <Button size="sm" disabled={busy} onClick={() => recordOutcome(c.id)}>
                        {busy ? <Spinner /> : "Record outcome"}
                      </Button>
                    </div>
                  )}
                </div>
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No collaborations yet"
            description="Accepted introductions create collaboration records where you track goals, progress and outcomes."
            icon="⬡"
          />
        )}
      </div>
    </AppShell>
  );
}

export default function IntroductionsPage() {
  return (
    <Suspense>
      <IntroductionsInner />
    </Suspense>
  );
}
