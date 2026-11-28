"use client";

/* Student dashboard: welcome, goals, AI recommendations, opportunities,
 * active introductions, support networks, collaboration progress. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Badge,
  Card,
  EmptyState,
  LinkButton,
  Skeleton,
  Stat,
} from "@/components/ui";
import { get } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Recommendation {
  id: string;
  score: number;
  explanation: string | null;
  signals: string[] | null;
  full_name: string;
  role: string;
  current_org: string | null;
  created_at: string;
}

interface Feed {
  recommendations: Recommendation[];
  introductions_pending: number;
  networks: number;
  collaborations_active: number;
  goals: {
    goals?: string[];
    interests?: string[];
    building?: string[];
    support_needs?: string[];
  } | null;
}

interface Opportunity {
  id: string;
  title: string;
  summary: string;
  type: string;
  domain: string | null;
  publisher_name: string;
  created_at: string;
}

export default function StudentDashboard() {
  const { user } = useAuth();
  const [feed, setFeed] = useState<Feed | null>(null);
  const [opps, setOpps] = useState<Opportunity[]>([]);
  const [networks, setNetworks] = useState<
    { id: string; title: string; coverage_pct: number; status: string; members: unknown[] }[]
  >([]);
  const [intros, setIntros] = useState<
    { id: string; status: string; target_name: string; created_at: string }[]
  >([]);
  const [aiStatus, setAiStatus] = useState<{ mode: string } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      get<Feed>("/api/discovery/feed"),
      get<{ opportunities: Opportunity[] }>("/api/opportunities?limit=6"),
      get<{ networks: typeof networks }>("/api/matching/networks"),
      get<{ introductions: typeof intros }>("/api/introductions"),
      get<{ mode: string }>("/api/ai/status").catch(() => ({ mode: "local" })),
    ])
      .then(([f, o, n, i, ai]) => {
        setFeed(f);
        setOpps(o.opportunities.slice(0, 4));
        setNetworks(n.networks.slice(0, 3));
        setIntros(
          i.introductions
            .filter((x) => x.status === "pending" || x.status === "accepted")
            .slice(0, 5)
        );
        setAiStatus(ai);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [user]);

  const goals = feed?.goals;

  return (
    <AppShell>
      <div className="space-y-6">
        {/* Welcome */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-display text-4xl tracking-tight">
              {user?.full_name?.split(" ")[0]}, your campus is ready.
            </h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {user?.institution_name} · Your opportunity network is ready.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <AiModeBadge mode={aiStatus?.mode} />
            <LinkButton href="/assistant">✦ Ask the AI assistant</LinkButton>
          </div>
        </div>

        {/* Stats */}
        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[...Array(4)].map((_, i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat
              label="Recommendations"
              value={feed?.recommendations?.length ?? 0}
              sub="AI-ranked alumni matches"
              tone="accent"
            />
            <Stat
              label="Pending introductions"
              value={feed?.introductions_pending ?? 0}
              sub="Awaiting recipient consent"
            />
            <Stat
              label="Support networks"
              value={feed?.networks ?? 0}
              sub="Assembled by set-cover"
              tone="success"
            />
            <Stat
              label="Active collaborations"
              value={feed?.collaborations_active ?? 0}
              sub="In progress"
            />
          </div>
        )}

        {/* Goals */}
        {goals && (goals.goals?.length || goals.interests?.length) ? (
          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Current goals</h2>
              <Link href="/profile" className="text-xs text-[var(--accent)] hover:underline">
                Edit profile
              </Link>
            </div>
            <div className="mt-3 grid gap-4 sm:grid-cols-3">
              {[
                { label: "Goals", items: goals.goals },
                { label: "Interests", items: goals.interests },
                { label: "Building", items: goals.building },
                { label: "Needs support with", items: goals.support_needs },
              ]
                .filter((g) => g.items?.length)
                .map((g) => (
                  <div key={g.label}>
                    <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                      {g.label}
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {g.items!.map((item) => (
                        <Badge key={item} tone="neutral">
                          {item}
                        </Badge>
                      ))}
                    </div>
                  </div>
                ))}
            </div>
          </Card>
        ) : null}

        {/* Recommendations */}
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Recommended alumni</h2>
            <Link href="/assistant" className="text-xs text-[var(--accent)] hover:underline">
              Run a new request →
            </Link>
          </div>
          {loading ? (
            <div className="grid gap-4 lg:grid-cols-2">
              <Skeleton className="h-40" />
              <Skeleton className="h-40" />
            </div>
          ) : feed?.recommendations?.length ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {feed.recommendations.slice(0, 4).map((r) => (
                <Card key={r.id} hover>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-medium">{r.full_name}</p>
                      <p className="text-xs text-[var(--muted)]">
                        {[r.current_org, r.role].filter(Boolean).join(" · ")}
                      </p>
                    </div>
                    <Badge tone="accent">{Math.round(r.score * 100)}% match</Badge>
                  </div>
                  {r.explanation && (
                    <p className="mt-3 text-sm leading-relaxed text-[var(--muted)]">
                      {r.explanation}
                    </p>
                  )}
                  {r.signals?.length ? (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {r.signals.slice(0, 3).map((s) => (
                        <Badge key={s} tone="info">
                          {s.length > 46 ? s.slice(0, 46) + "…" : s}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  <div className="mt-4 flex gap-2">
                    <LinkButton href={`/profile/${r.id}`} variant="secondary" size="sm">
                      View profile
                    </LinkButton>
                    <LinkButton
                      href={`/introductions?target=${r.id}&name=${encodeURIComponent(r.full_name)}`}
                      size="sm"
                    >
                      Request intro
                    </LinkButton>
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No recommendations yet"
              description="Describe what you need in the AI assistant and we will rank alumni against your request."
              action={<LinkButton href="/assistant">Make your first request</LinkButton>}
              icon="✦"
            />
          )}
        </section>

        {/* Networks + Introductions + Opportunities */}
        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Support networks</h2>
              <Link href="/networks" className="text-xs text-[var(--accent)] hover:underline">
                All →
              </Link>
            </div>
            <div className="mt-3 space-y-3">
              {networks.length ? (
                networks.map((n) => (
                  <Link
                    key={n.id}
                    href="/networks"
                    className="block rounded-lg border border-[var(--border)] p-3 hover:border-[var(--accent)]/50"
                  >
                    <p className="text-sm font-medium">{n.title}</p>
                    <div className="mt-1.5 flex items-center gap-2 text-[11px] text-[var(--muted)]">
                      <Badge tone={n.coverage_pct >= 90 ? "success" : "warning"}>
                        {n.coverage_pct}% coverage
                      </Badge>
                      <span>{n.members?.length ?? 0} members</span>
                      <span>· {n.status}</span>
                    </div>
                  </Link>
                ))
              ) : (
                <p className="text-sm text-[var(--muted)]">
                  No networks yet — assemble one from the assistant.
                </p>
              )}
            </div>
          </Card>

          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Introductions</h2>
              <Link
                href="/introductions"
                className="text-xs text-[var(--accent)] hover:underline"
              >
                All →
              </Link>
            </div>
            <div className="mt-3 space-y-2.5">
              {intros.length ? (
                intros.map((i) => (
                  <div
                    key={i.id}
                    className="flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2.5"
                  >
                    <div>
                      <p className="text-sm">{i.target_name}</p>
                      <p className="text-[11px] text-[var(--muted)]">
                        {new Date(i.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <Badge
                      tone={
                        i.status === "accepted"
                          ? "success"
                          : i.status === "declined"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {i.status.replace("_", " ")}
                    </Badge>
                  </div>
                ))
              ) : (
                <p className="text-sm text-[var(--muted)]">No introductions yet.</p>
              )}
            </div>
          </Card>

          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Suggested opportunities</h2>
              <Link
                href="/opportunities"
                className="text-xs text-[var(--accent)] hover:underline"
              >
                All →
              </Link>
            </div>
            <div className="mt-3 space-y-2.5">
              {opps.length ? (
                opps.map((o) => (
                  <Link
                    key={o.id}
                    href="/opportunities"
                    className="block rounded-lg border border-[var(--border)] p-3 hover:border-[var(--accent)]/50"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium">{o.title}</p>
                      <Badge tone="neutral">{o.type}</Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-[var(--muted)]">
                      {o.summary}
                    </p>
                  </Link>
                ))
              ) : (
                <p className="text-sm text-[var(--muted)]">No opportunities posted.</p>
              )}
            </div>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
