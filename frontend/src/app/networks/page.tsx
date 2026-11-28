"use client";

/* Support networks: view assembled networks and send intro requests
 * to members (each member must consent). */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Badge,
  Button,
  Card,
  EmptyState,
  Spinner,
} from "@/components/ui";
import { get, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Member {
  id: string;
  member_id: string;
  full_name: string;
  role: string;
  rationale: string;
  contribution: string | null;
  score: number;
  status: string;
}

interface Network {
  id: string;
  title: string;
  summary: string | null;
  requirements: { slot: string; priority: number; covered_by: string[] }[];
  coverage_pct: number;
  status: string;
  created_by_mode: string;
  student_name: string;
  created_at: string;
  members: Member[];
}

export default function NetworksPage() {
  const { user } = useAuth();
  const router = useRouter();
  const [networks, setNetworks] = useState<Network[]>([]);
  const [loading, setLoading] = useState(true);
  const [introFor, setIntroFor] = useState<{ id: string; name: string; slot: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    get<{ networks: Network[] }>("/api/matching/networks")
      .then((d) => setNetworks(d.networks))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function requestIntro() {
    if (!introFor) return;
    setBusy(true);
    try {
      await post("/api/introductions", {
        target_id: introFor.id,
        message: `Hi, I am assembling a support network and would value your help with: ${introFor.slot}. I would appreciate the chance to connect.`,
        context: { source: "network" },
      });
      setMsg(`Introduction request sent to ${introFor.name} — awaiting their consent.`);
      setIntroFor(null);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-2xl font-semibold">Support networks</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Assembled by weighted set-cover — smallest complementary team across
            your requirements. Nobody is contacted without your confirmation and
            their consent.
          </p>
        </div>

        {msg && (
          <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-3 text-sm text-[var(--accent)]">
            {msg}
          </div>
        )}

        {loading ? (
          <div className="space-y-4">
            <div className="skeleton h-48 rounded-xl" />
            <div className="skeleton h-48 rounded-xl" />
          </div>
        ) : networks.length ? (
          <div className="space-y-6">
            {networks.map((n) => (
              <Card key={n.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-semibold">{n.title}</h2>
                    <p className="text-xs text-[var(--muted)]">
                      {n.student_name} · {new Date(n.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <AiModeBadge mode={n.created_by_mode} />
                    <Badge tone={n.coverage_pct >= 90 ? "success" : "warning"}>
                      {n.coverage_pct}% coverage
                    </Badge>
                    <Badge tone="neutral">{n.status}</Badge>
                  </div>
                </div>

                {n.summary && (
                  <p className="mt-3 text-sm text-[var(--muted)]">{n.summary}</p>
                )}

                {/* Requirements coverage */}
                <div className="mt-4">
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    Requirements
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {(n.requirements ?? []).map((r) => (
                      <Badge key={r.slot} tone={r.covered_by.length ? "success" : "danger"}>
                        {r.covered_by.length ? "✓" : "✗"} {r.slot}
                      </Badge>
                    ))}
                  </div>
                </div>

                {/* Members */}
                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  {n.members.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-4"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-medium">{m.full_name}</p>
                          <p className="text-[11px] text-[var(--accent)]">{m.role}</p>
                        </div>
                        <div className="flex flex-col items-end gap-1">
                          <Badge tone="accent">{Math.round(m.score * 100)}</Badge>
                          <Badge
                            tone={
                              m.status === "accepted"
                                ? "success"
                                : m.status === "declined"
                                  ? "danger"
                                  : m.status === "invited"
                                    ? "warning"
                                    : "neutral"
                            }
                          >
                            {m.status}
                          </Badge>
                        </div>
                      </div>
                      <p className="mt-2 text-xs leading-relaxed text-[var(--muted)]">
                        {m.rationale}
                      </p>
                      {m.contribution && (
                        <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                          ↳ {m.contribution}
                        </p>
                      )}
                      {user?.role === "STUDENT" && m.status === "pending" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          className="mt-3"
                          onClick={() =>
                            setIntroFor({ id: m.member_id, name: m.full_name, slot: m.role })
                          }
                        >
                          Request introduction
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No support networks yet"
            description="Run a multi-requirement request in the AI assistant and choose 'Assemble network' to build one."
            action={
              <Button onClick={() => router.push("/assistant")}>
                Open AI assistant
              </Button>
            }
            icon="⬡"
          />
        )}

        {introFor && (
          <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4">
            <Card className="w-full max-w-lg animate-fade-up">
              <h3 className="font-semibold">Request introduction</h3>
              <p className="mt-1 text-sm text-[var(--muted)]">
                {introFor.name} will receive your request with the role context
                (&ldquo;{introFor.slot}&rdquo;). Contact details are shared only
                after they accept.
              </p>
              <div className="mt-4 flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setIntroFor(null)}>
                  Cancel
                </Button>
                <Button onClick={requestIntro} disabled={busy}>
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
