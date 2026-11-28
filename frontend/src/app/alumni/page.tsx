"use client";

/* Alumni dashboard: relevant student requests, incoming introductions,
 * recommended students, opportunities, mentorships, contributions,
 * availability controls. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Badge,
  Button,
  Card,
  EmptyState,
  LinkButton,
  Skeleton,
  Stat,
} from "@/components/ui";
import { get, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Feed {
  incoming_requests: number;
  mentorships_active: number;
  my_opportunities: number;
  contributions: number;
}

interface RelevantRequest {
  request_id: string;
  raw_text: string;
  student_name: string;
  relevance: number;
  matched_terms: string[];
  created_at: string;
}

interface Intro {
  id: string;
  status: string;
  requester_name: string;
  message: string;
  can_respond: boolean;
  created_at: string;
}

export default function AlumniDashboard() {
  const { user, refreshUser } = useAuth();
  const [feed, setFeed] = useState<Feed | null>(null);
  const [requests, setRequests] = useState<RelevantRequest[]>([]);
  const [intros, setIntros] = useState<Intro[]>([]);
  const [aiMode, setAiMode] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [responding, setResponding] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [availability, setAvailability] = useState<{
    availability_status: string;
    accepts_students: boolean;
    available_hours_week: number;
    opt_out_categories: string[];
  } | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      get<Feed>("/api/discovery/feed"),
      get<{ requests: RelevantRequest[] }>("/api/matching/incoming-requests"),
      get<{ introductions: Intro[] }>("/api/introductions"),
      get<{ mode: string }>("/api/ai/status").catch(() => ({ mode: "local" })),
      get<Record<string, unknown>>("/api/profiles/me").catch(() => ({} as Record<string, unknown>)),
    ])
      .then(([f, r, i, ai, p]) => {
        setFeed(f);
        setRequests(r.requests.slice(0, 5));
        setIntros(
          i.introductions
            .filter((x) => x.status === "pending" || x.status === "more_info_requested")
            .slice(0, 5)
        );
        setAiMode(ai.mode);
        setAvailability({
          availability_status: String(p.availability_status ?? "available"),
          accepts_students: Boolean(p.accepts_students ?? true),
          available_hours_week: Number(p.available_hours_week ?? 2),
          opt_out_categories: (p.opt_out_categories as string[]) ?? [],
        });
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [user]);

  async function respond(id: string, action: "accept" | "decline" | "request_more_info") {
    setSavedMsg(null);
    try {
      await post(`/api/introductions/${id}/respond`, {
        action,
        response_message: reply || undefined,
      });
      setIntros((list) => list.filter((x) => x.id !== id));
      setResponding(null);
      setReply("");
      setSavedMsg(
        action === "accept"
          ? "Accepted — your permitted contact details are now shared with the requester."
          : action === "decline"
            ? "Request declined."
            : "More information requested."
      );
      if (action === "accept") void refreshUser();
    } catch (err) {
      setSavedMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  async function saveAvailability() {
    if (!availability) return;
    try {
      const p = await get<Record<string, unknown>>("/api/profiles/me");
      const { put } = await import("@/lib/api");
      await put("/api/profiles/alumni", {
        graduation_year: Number(p.graduation_year) || 2020,
        department: String(p.department ?? ""),
        current_org: String(p.current_org ?? ""),
        role_title: String(p.role_title ?? ""),
        industry: String(p.industry ?? ""),
        skills: (p.skills as unknown[]) ?? [],
        expertise: (p.expertise as unknown[]) ?? [],
        projects: (p.projects as unknown[]) ?? [],
        professional_interests: (p.professional_interests as unknown[]) ?? [],
        mentorship_preferences:
          (p.mentorship_preferences as Record<string, unknown>) ?? {},
        availability_status: availability.availability_status,
        available_hours_week: availability.available_hours_week,
        available_slots: (p.available_slots as string[]) ?? [],
        can_provide: (p.can_provide as string[]) ?? [],
        opportunities_offered: (p.opportunities_offered as string[]) ?? [],
        opt_out_categories: availability.opt_out_categories,
        accepts_students: availability.accepts_students,
        visibility: (p.visibility as string) ?? "institution",
      });
      setSavedMsg("Availability saved.");
    } catch (err) {
      setSavedMsg(err instanceof Error ? err.message : "Save failed");
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold">
              Alumni dashboard, {user?.full_name?.split(" ")[0]}
            </h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {user?.institution_name} · Your expertise, matched to real needs.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <AiModeBadge mode={aiMode} />
            <LinkButton href="/assistant">Find students →</LinkButton>
            <LinkButton href="/opportunities" variant="secondary">
              Publish opportunity
            </LinkButton>
          </div>
        </div>

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[...Array(4)].map((_, i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Incoming requests" value={feed?.incoming_requests ?? 0} sub="Awaiting your response" tone="warning" />
            <Stat label="Active mentorships" value={feed?.mentorships_active ?? 0} sub="Collaborations in progress" tone="success" />
            <Stat label="My opportunities" value={feed?.my_opportunities ?? 0} sub="Published & active" />
            <Stat label="Contributions" value={feed?.contributions ?? 0} sub="Accepted introductions" tone="accent" />
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          {/* Incoming introduction requests */}
          <div className="lg:col-span-2 space-y-4">
            <h2 className="font-semibold">Incoming introduction requests</h2>
            {savedMsg && (
              <div className="rounded-lg border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-3 text-sm text-[var(--success)]">
                {savedMsg}
              </div>
            )}
            {intros.length ? (
              intros.map((i) => (
                <Card key={i.id}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-medium">{i.requester_name}</p>
                      <p className="text-[11px] text-[var(--muted)]">
                        {new Date(i.created_at).toLocaleString()}
                      </p>
                    </div>
                    <Badge tone="warning">{i.status.replace("_", " ")}</Badge>
                  </div>
                  <p className="mt-3 text-sm leading-relaxed text-[var(--muted)]">
                    &ldquo;{i.message}&rdquo;
                  </p>

                  {responding === i.id ? (
                    <div className="mt-4 space-y-3">
                      <textarea
                        value={reply}
                        onChange={(e) => setReply(e.target.value)}
                        rows={3}
                        placeholder="Optional message to the requester…"
                        className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-sm focus:border-[var(--accent)] focus:outline-none"
                      />
                      <div className="flex flex-wrap gap-2">
                        <Button size="sm" onClick={() => respond(i.id, "accept")}>
                          Accept &amp; share contact
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => respond(i.id, "request_more_info")}
                        >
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
                    <div className="mt-4 flex gap-2">
                      <Button size="sm" onClick={() => setResponding(i.id)}>
                        Respond
                      </Button>
                    </div>
                  )}
                </Card>
              ))
            ) : (
              <EmptyState
                title="No pending requests"
                description="When students request an introduction to you, it appears here with full context."
                icon="◎"
              />
            )}

            {/* Relevant student requests (event-triggered discovery) */}
            <h2 className="pt-4 font-semibold">Student requests matching your expertise</h2>
            {requests.length ? (
              <div className="space-y-3">
                {requests.map((r) => (
                  <Card key={r.request_id} hover>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-sm font-medium">{r.student_name}</p>
                        <p className="mt-1 text-sm text-[var(--muted)]">
                          &ldquo;{r.raw_text.length > 220 ? r.raw_text.slice(0, 220) + "…" : r.raw_text}&rdquo;
                        </p>
                      </div>
                      <Badge tone={r.relevance > 0.5 ? "success" : "neutral"}>
                        {Math.round(r.relevance * 100)}% relevant
                      </Badge>
                    </div>
                    {r.matched_terms.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {r.matched_terms.map((t) => (
                          <Badge key={t} tone="info">
                            {t}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--muted)]">
                No recent student requests match your profile.
              </p>
            )}
          </div>

          {/* Sidebar: availability + discovery */}
          <div className="space-y-4">
            <Card>
              <h2 className="font-semibold">Availability controls</h2>
              <p className="mt-1 text-xs text-[var(--muted)]">
                Opted-out or unavailable profiles are never recommended — hard
                constraint in the ranking engine.
              </p>
              {availability && (
                <div className="mt-4 space-y-3">
                  <label className="flex items-center justify-between text-sm">
                    Accepting introduction requests
                    <input
                      type="checkbox"
                      checked={availability.accepts_students}
                      onChange={(e) =>
                        setAvailability({
                          ...availability,
                          accepts_students: e.target.checked,
                        })
                      }
                      className="accent-[var(--accent)]"
                    />
                  </label>
                  <label className="block text-sm">
                    Status
                    <select
                      value={availability.availability_status}
                      onChange={(e) =>
                        setAvailability({
                          ...availability,
                          availability_status: e.target.value,
                        })
                      }
                      className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
                    >
                      <option value="available">Available</option>
                      <option value="limited">Limited</option>
                      <option value="unavailable">Unavailable</option>
                    </select>
                  </label>
                  <label className="block text-sm">
                    Hours / week: {availability.available_hours_week}
                    <input
                      type="range"
                      min={0}
                      max={10}
                      value={availability.available_hours_week}
                      onChange={(e) =>
                        setAvailability({
                          ...availability,
                          available_hours_week: Number(e.target.value),
                        })
                      }
                      className="mt-1 w-full accent-[var(--accent)]"
                    />
                  </label>
                  <div>
                    <p className="text-xs font-medium text-[var(--muted)]">
                      Opt out of recommendation categories
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {["edtech", "media", "marketing", "recruiting", "fintech", "healthcare"].map(
                        (cat) => {
                          const on = availability.opt_out_categories.includes(cat);
                          return (
                            <button
                              key={cat}
                              onClick={() =>
                                setAvailability({
                                  ...availability,
                                  opt_out_categories: on
                                    ? availability.opt_out_categories.filter((c) => c !== cat)
                                    : [...availability.opt_out_categories, cat],
                                })
                              }
                              className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                                on
                                  ? "border-[var(--danger)] bg-[var(--danger)]/10 text-[var(--danger)]"
                                  : "border-[var(--border)] text-[var(--muted)] hover:border-[var(--accent)]"
                              }`}
                            >
                              {on ? "✗ " : "+ "}
                              {cat}
                            </button>
                          );
                        }
                      )}
                    </div>
                  </div>
                  <Button size="sm" onClick={saveAvailability} className="w-full">
                    Save availability
                  </Button>
                </div>
              )}
            </Card>

            <Card>
              <h2 className="font-semibold">Discover students</h2>
              <p className="mt-1 text-xs text-[var(--muted)]">
                Browse student profiles and projects relevant to your expertise.
              </p>
              <div className="mt-3 flex flex-col gap-2">
                <LinkButton href="/assistant" variant="secondary" size="sm">
                  AI-powered student discovery
                </LinkButton>
                <LinkButton href="/graph" variant="ghost" size="sm">
                  Explore the knowledge graph →
                </LinkButton>
              </div>
            </Card>

            <Card>
              <h2 className="font-semibold">Contribution history</h2>
              <p className="mt-2 text-xs text-[var(--muted)]">
                Verified outcomes from your mentorships become ranking signals —
                better matches for future students.
              </p>
              <Link
                href="/introductions"
                className="mt-3 inline-block text-xs text-[var(--accent)] hover:underline"
              >
                View collaborations & outcomes →
              </Link>
            </Card>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
