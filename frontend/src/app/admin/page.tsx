"use client";

/* Admin console — 11 sections:
 * Overview · Institutions · Students · Alumni · Opportunities · Knowledge Graph ·
 * Matching Analytics · AI Configuration · AI Usage · Audit Logs · Security */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Select,
  Spinner,
  Stat,
  Textarea,
} from "@/components/ui";
import { del, get, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Section =
  | "overview"
  | "institutions"
  | "students"
  | "alumni"
  | "opportunities"
  | "graph"
  | "matching"
  | "ai-config"
  | "ai-usage"
  | "audit"
  | "security";

const SECTIONS: { id: Section; label: string }[] = [
  { id: "overview", label: "1 · Overview" },
  { id: "institutions", label: "2 · Institutions" },
  { id: "students", label: "3 · Students" },
  { id: "alumni", label: "4 · Alumni" },
  { id: "opportunities", label: "5 · Opportunities" },
  { id: "graph", label: "6 · Knowledge Graph" },
  { id: "matching", label: "7 · Matching Analytics" },
  { id: "ai-config", label: "8 · AI Configuration" },
  { id: "ai-usage", label: "9 · AI Usage" },
  { id: "audit", label: "10 · Audit Logs" },
  { id: "security", label: "11 · Security" },
];

export default function AdminPage() {
  const { user } = useAuth();
  const [section, setSection] = useState<Section>("overview");
  const isSuper = user?.role === "SUPER_ADMIN";

  if (user && user.role === "STUDENT") {
    return (
      <AppShell>
        <EmptyState title="Admin only" description="This console requires an administrator account." />
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
        <aside className="lg:sticky lg:top-20 lg:self-start">
          <h1 className="mb-3 text-lg font-semibold">Admin console</h1>
          <nav className="flex gap-1 overflow-x-auto lg:flex-col lg:overflow-visible">
            {SECTIONS.filter((s) => isSuper || !["institutions", "security"].includes(s.id)).map(
              (s) => (
                <button
                  key={s.id}
                  onClick={() => setSection(s.id)}
                  className={`whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                    section === s.id
                      ? "bg-[var(--accent)]/15 text-[var(--accent)]"
                      : "text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {s.label}
                </button>
              )
            )}
          </nav>
        </aside>

        <div className="min-w-0">
          {section === "overview" && <Overview />}
          {section === "institutions" && isSuper && <Institutions />}
          {section === "students" && <UsersSection role="STUDENT" />}
          {section === "alumni" && <UsersSection role="ALUMNI" />}
          {section === "opportunities" && <OpportunitiesAdmin />}
          {section === "graph" && <GraphAdmin />}
          {section === "matching" && <MatchingAnalytics />}
          {section === "ai-config" && <AiConfig />}
          {section === "ai-usage" && <AiUsage />}
          {section === "audit" && <AuditLogs />}
          {section === "security" && isSuper && <Security />}
        </div>
      </div>
    </AppShell>
  );
}

/* ------------------------------------------------------------------ */
function Overview() {
  const [data, setData] = useState<{
    counts: Record<string, number>;
    outcome_mix: { type: string; count: number }[];
    recent_audit: Record<string, unknown>[];
  } | null>(null);

  useEffect(() => {
    get<typeof data>("/api/admin/overview").then(setData).catch(() => {});
  }, []);

  if (!data) {
    return (
      <div className="grid gap-4 sm:grid-cols-3">
        {[...Array(6)].map((_, i) => (
          <div key={i} className="skeleton h-24 rounded-xl" />
        ))}
      </div>
    );
  }

  const stats: [string, number, string?][] = [
    ["Students", data.counts.students ?? 0],
    ["Alumni", data.counts.alumni ?? 0],
    ["Institutions", data.counts.institutions ?? 0],
    ["Active opportunities", data.counts.opportunities ?? 0],
    ["Accepted introductions", data.counts.introductions ?? 0],
    ["Pending introductions", data.counts.pending_introductions ?? 0],
    ["Collaborations", data.counts.collaborations ?? 0],
    ["Verified outcomes", data.counts.outcomes_verified ?? 0],
    ["Graph edges", data.counts.graph_edges ?? 0],
    ["Student requests", data.counts.requests ?? 0],
  ];

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Overview</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {stats.map(([label, value]) => (
          <Stat key={label} label={label} value={value} />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="font-semibold">Verified outcomes</h3>
          <div className="mt-3 space-y-2">
            {data.outcome_mix.length ? (
              data.outcome_mix.map((o) => (
                <div key={o.type} className="flex items-center justify-between text-sm">
                  <span className="text-[var(--muted)]">{o.type.replace(/_/g, " ")}</span>
                  <Badge tone="success">{o.count}</Badge>
                </div>
              ))
            ) : (
              <p className="text-sm text-[var(--muted)]">No verified outcomes yet.</p>
            )}
          </div>
        </Card>
        <Card>
          <h3 className="font-semibold">Recent administrative actions</h3>
          <ul className="mt-3 space-y-2">
            {data.recent_audit.slice(0, 8).map((a, i) => (
              <li key={i} className="flex items-center justify-between text-xs">
                <span className="text-[var(--muted)]">
                  {String(a.action)} · {String(a.actor_name ?? "system")}
                </span>
                <span className="text-[var(--muted)]">
                  {String(a.created_at).slice(0, 16).replace("T", " ")}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function Institutions() {
  const [items, setItems] = useState<
    { id: string; name: string; slug: string; domain: string | null; status: string; students: number; alumni: number }[]
  >([]);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    get<{ institutions: typeof items }>("/api/admin/institutions")
      .then((d) => setItems(d.institutions))
      .catch(() => {});
  }, []);
  useEffect(load, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    try {
      await post("/api/admin/institutions", { name });
      setName("");
      setMsg("Institution created.");
      load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  async function toggleStatus(id: string, status: string) {
    try {
      await patch(`/api/admin/institutions/${id}`, {
        status: status === "active" ? "suspended" : "active",
      });
      load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <div className="space-y-5">
      <h2 className="text-xl font-semibold">Institutions</h2>
      {msg && (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-2.5 text-sm text-[var(--accent)]">
          {msg}
        </div>
      )}
      <Card>
        <form onSubmit={create} className="flex gap-3">
          <Input
            placeholder="New institution name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="max-w-sm"
          />
          <Button type="submit">Create</Button>
        </form>
      </Card>
      <div className="space-y-3">
        {items.map((i) => (
          <Card key={i.id} className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-medium">{i.name}</p>
              <p className="text-xs text-[var(--muted)]">
                {i.slug} · {i.students} students · {i.alumni} alumni
                {i.domain ? ` · ${i.domain}` : ""}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone={i.status === "active" ? "success" : "danger"}>{i.status}</Badge>
              <Button size="sm" variant="secondary" onClick={() => toggleStatus(i.id, i.status)}>
                {i.status === "active" ? "Suspend" : "Activate"}
              </Button>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function UsersSection({ role }: { role: "STUDENT" | "ALUMNI" }) {
  const [items, setItems] = useState<
    Record<string, unknown>[]
  >([]);
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    get<{ users: Record<string, unknown>[] }>(
      `/api/admin/users?role=${role}${q ? `&q=${encodeURIComponent(q)}` : ""}`
    )
      .then((d) => setItems(d.users))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [role, q]);

  async function verify(id: string, verified: boolean) {
    try {
      await patch(`/api/admin/users/${id}`, { alumni_verified: verified });
      setMsg(verified ? "Alumnus verified." : "Verification removed.");
      setItems((l) =>
        l.map((u) => (u.id === id ? { ...u, alumni_verified: verified } : u))
      );
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  async function toggleStatus(id: string, status: string) {
    try {
      await patch(`/api/admin/users/${id}`, {
        status: status === "active" ? "disabled" : "active",
      });
      setItems((l) =>
        l.map((u) =>
          u.id === id ? { ...u, status: status === "active" ? "disabled" : "active" } : u
        )
      );
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">{role === "STUDENT" ? "Students" : "Alumni"}</h2>
        <Input
          placeholder="Search…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setLoading(true);
          }}
          className="max-w-xs"
        />
      </div>
      {msg && (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-2.5 text-sm text-[var(--accent)]">
          {msg}
        </div>
      )}
      {loading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="skeleton h-16 rounded-xl" />
          ))}
        </div>
      ) : items.length ? (
        <div className="space-y-2.5">
          {items.map((u) => (
            <Card key={String(u.id)} className="flex flex-wrap items-center justify-between gap-3 !p-4">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{String(u.full_name)}</p>
                <p className="truncate text-xs text-[var(--muted)]">
                  {String(u.email)} · {String(u.institution_name ?? "—")}
                  {u.current_org ? ` · ${String(u.current_org)}` : ""}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {role === "ALUMNI" && (
                  <Badge tone={u.alumni_verified ? "success" : "neutral"}>
                    {u.alumni_verified ? "verified" : "unverified"}
                  </Badge>
                )}
                <Badge tone={u.status === "active" ? "success" : "danger"}>
                  {String(u.status)}
                </Badge>
                {role === "ALUMNI" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => verify(String(u.id), !u.alumni_verified)}
                  >
                    {u.alumni_verified ? "Unverify" : "Verify"}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant={u.status === "active" ? "danger" : "secondary"}
                  onClick={() => toggleStatus(String(u.id), String(u.status))}
                >
                  {u.status === "active" ? "Disable" : "Enable"}
                </Button>
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState title="No users found" description="Adjust your search." />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
function OpportunitiesAdmin() {
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  useEffect(() => {
    get<{ opportunities: Record<string, unknown>[] }>("/api/opportunities")
      .then((d) => setItems(d.opportunities))
      .catch(() => {});
  }, []);

  async function remove(id: string) {
    try {
      await del(`/api/opportunities/${id}`);
      setItems((l) => l.filter((o) => o.id !== id));
    } catch {
      /* ignore */
    }
  }

  return (
    <div className="space-y-5">
      <h2 className="text-xl font-semibold">Opportunities</h2>
      <div className="space-y-2.5">
        {items.map((o) => (
          <Card key={String(o.id)} className="flex flex-wrap items-center justify-between gap-3 !p-4">
            <div>
              <p className="text-sm font-medium">{String(o.title)}</p>
              <p className="text-xs text-[var(--muted)]">
                {String(o.type)} · {String(o.publisher_name)} ·{" "}
                {String(o.created_at).slice(0, 10)}
              </p>
            </div>
            <Button size="sm" variant="danger" onClick={() => remove(String(o.id))}>
              Remove
            </Button>
          </Card>
        ))}
        {!items.length && <EmptyState title="No opportunities" description="None published yet." />}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function GraphAdmin() {
  const [data, setData] = useState<{ stats: { nodes: number; edges: number }; rel_types: { rel_type: string; count: number }[] } | null>(null);
  useEffect(() => {
    get<typeof data>("/api/graph?limit=10").then(setData).catch(() => {});
  }, []);
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-semibold">Knowledge Graph</h2>
      {data && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Stat label="Entities" value={data.stats.nodes} sub="In current view" />
          <Stat label="Relationships" value={data.stats.edges} sub="In current view" tone="accent" />
        </div>
      )}
      <Card>
        <h3 className="font-semibold">Relationship distribution</h3>
        <div className="mt-3 space-y-2">
          {(data?.rel_types ?? []).map((r) => (
            <div key={r.rel_type} className="flex items-center justify-between text-sm">
              <span className="text-[var(--muted)]">{r.rel_type.replace(/_/g, " ")}</span>
              <Badge tone="neutral">{r.count}</Badge>
            </div>
          ))}
        </div>
        <Link
          href="/graph"
          className="mt-4 inline-block text-sm text-[var(--accent)] hover:underline"
        >
          Open interactive explorer →
        </Link>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function MatchingAnalytics() {
  const [matching, setMatching] = useState<Record<string, unknown> | null>(null);
  const [outcomes, setOutcomes] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    get<Record<string, unknown>>("/api/analytics/matching").then(setMatching).catch(() => {});
    get<Record<string, unknown>>("/api/analytics/outcomes").then(setOutcomes).catch(() => {});
  }, []);

  if (!matching) return <div className="skeleton h-64 rounded-xl" />;

  const byDir = (matching.by_direction ?? []) as Record<string, unknown>[];
  const funnel = (outcomes?.funnel ?? {}) as Record<string, number>;

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Matching analytics</h2>

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {Object.entries(funnel).map(([k, v]) => (
          <Stat key={k} label={k.replace(/_/g, " ")} value={v ?? 0} />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="font-semibold">By direction</h3>
          <div className="mt-3 space-y-3">
            {byDir.length ? (
              byDir.map((d) => (
                <div key={String(d.direction)} className="rounded-lg border border-[var(--border)] p-3">
                  <div className="flex items-center justify-between">
                    <span className="text-sm">
                      {String(d.direction).replace(/_/g, " ")}
                    </span>
                    <Badge tone="accent">{String(d.count)}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    avg score {String(d.avg_score)} · contacted {String(d.contacted)} ·
                    dismissed {String(d.dismissed)}
                  </p>
                </div>
              ))
            ) : (
              <p className="text-sm text-[var(--muted)]">No recommendations yet.</p>
            )}
          </div>
        </Card>

        <Card>
          <h3 className="font-semibold">Request modes</h3>
          <div className="mt-3 space-y-2">
            {((matching.requests_by_mode ?? []) as Record<string, unknown>[]).map((m) => (
              <div key={String(m.mode)} className="flex items-center justify-between text-sm">
                <span className="text-[var(--muted)]">
                  {m.mode === "llm" ? "LLM-interpreted" : "Local heuristic"}
                </span>
                <Badge tone={m.mode === "llm" ? "accent" : "warning"}>{String(m.count)}</Badge>
              </div>
            ))}
          </div>
          <div className="mt-5">
            <h4 className="text-sm font-medium">Networks</h4>
            <p className="mt-1 text-xs text-[var(--muted)]">
              {String((matching.networks as Record<string, unknown>)?.count ?? 0)} assembled ·
              avg coverage {String((matching.networks as Record<string, unknown>)?.avg_coverage_pct ?? 0)}% ·
              avg members {String((matching.networks as Record<string, unknown>)?.avg_members ?? 0)}
            </p>
          </div>
        </Card>
      </div>

      <Card>
        <h3 className="font-semibold">Top matches</h3>
        <ul className="mt-3 space-y-2">
          {((matching.top_matches ?? []) as Record<string, unknown>[]).map((m, i) => (
            <li key={i} className="flex items-center justify-between text-sm">
              <span>
                {String(m.candidate)}{" "}
                <span className="text-xs text-[var(--muted)]">
                  {((m.signals as string[]) ?? []).slice(0, 2).join(" · ")}
                </span>
              </span>
              <Badge tone="accent">{Math.round(Number(m.score) * 100)}%</Badge>
            </li>
          ))}
          {!((matching.top_matches ?? []) as unknown[]).length && (
            <li className="text-sm text-[var(--muted)]">No matches yet.</li>
          )}
        </ul>
      </Card>
      <p className="text-[11px] text-[var(--muted)]">
        All figures computed from real application data — no fabricated metrics.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
interface Provider {
  id: string;
  name: string;
  base_url: string;
  api_key_masked: string | null;
  has_api_key: boolean;
  model_name: string | null;
  embedding_model_name: string | null;
  organization_id: string | null;
  custom_headers: Record<string, string>;
  purpose: string;
  is_chat_default: boolean;
  is_embeddings_default: boolean;
  status: string;
  last_test_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  fallback_enabled: boolean;
  timeout_seconds: number;
  max_retries: number;
  requests_per_minute: number;
}

const PLATFORM_PRESETS = [
  {
    name: "OpenAI",
    base_url: "https://api.openai.com/v1",
    model_name: "gpt-4o-mini",
    embedding_model_name: "text-embedding-3-small",
    purpose: "both",
  },
  {
    name: "Groq",
    base_url: "https://api.groq.com/openai/v1",
    model_name: "llama-3.3-70b-versatile",
    embedding_model_name: "",
    purpose: "chat",
  },
  {
    name: "Google Gemini",
    base_url: "https://generativelanguage.googleapis.com/v1beta/openai",
    model_name: "gemini-2.0-flash",
    embedding_model_name: "",
    purpose: "chat",
  },
  {
    name: "OpenRouter",
    base_url: "https://openrouter.ai/api/v1",
    model_name: "openrouter/free",
    embedding_model_name: "",
    purpose: "chat",
  },
  {
    name: "Mistral",
    base_url: "https://api.mistral.ai/v1",
    model_name: "mistral-small-latest",
    embedding_model_name: "mistral-embed",
    purpose: "both",
  },
  {
    name: "Together",
    base_url: "https://api.together.xyz/v1",
    model_name: "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo",
    embedding_model_name: "",
    purpose: "chat",
  },
  {
    name: "Hack Club",
    base_url: "https://ai.hackclub.com/proxy/v1",
    model_name: "openai/gpt-4o-mini",
    embedding_model_name: "",
    purpose: "chat",
  },
] as const;

function AiConfig() {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [aiStatus, setAiStatus] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [testing, setTesting] = useState<Record<string, string>>({});
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({
    name: "",
    base_url: "",
    api_key: "",
    model_name: "",
    embedding_model_name: "",
    organization_id: "",
    custom_headers: "",
    purpose: "both",
    fallback_enabled: false,
  });

  const load = useCallback(() => {
    get<{ providers: Provider[]; status: Record<string, unknown> }>("/api/ai/providers")
      .then((d) => {
        setProviders(d.providers);
        setAiStatus(d.status);
      })
      .catch((e) => setMsg({ kind: "error", text: e.message }));
  }, []);
  useEffect(load, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy("create");
    setMsg(null);
    try {
      let headers: Record<string, string> = {};
      if (form.custom_headers.trim()) {
        headers = JSON.parse(form.custom_headers);
      }
      await post("/api/ai/providers", {
        name: form.name,
        base_url: form.base_url,
        api_key: form.api_key || null,
        model_name: form.model_name || null,
        embedding_model_name: form.embedding_model_name || null,
        organization_id: form.organization_id || null,
        custom_headers: headers,
        purpose: form.purpose,
        fallback_enabled: form.fallback_enabled,
      });
      setMsg({ kind: "success", text: "Provider saved." });
      setShowAdd(false);
      setForm({
        name: "", base_url: "", api_key: "", model_name: "",
        embedding_model_name: "", organization_id: "", custom_headers: "",
        purpose: "both", fallback_enabled: false,
      });
      load();
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" });
    } finally {
      setBusy(null);
    }
  }

  async function act(id: string, action: string, label: string) {
    setBusy(`${id}:${action}`);
    setMsg(null);
    try {
      if (action === "test" || action === "test-model") {
        setTesting((t) => ({ ...t, [id]: "Testing…" }));
        const res = await post<Record<string, unknown>>(
          `/api/ai/providers/${id}/${action === "test" ? "test" : "test-model"}`,
          {}
        );
        if (res.ok) {
          setMsg({
            kind: "success",
            text: `Connection OK (${res.latency_ms ?? "?"}ms)${
              res.models ? ` · ${String(res.models).slice(0, 120)}` : ""
            }`,
          });
        } else {
          setMsg({ kind: "error", text: String(res.error ?? "Test failed") });
        }
        setTesting((t) => ({ ...t, [id]: "" }));
      } else {
        await post(`/api/ai/providers/${id}/${action}`, {});
        setMsg({ kind: "success", text: label });
      }
      load();
    } catch (err) {
      setTesting((t) => ({ ...t, [id]: "" }));
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" });
    } finally {
      setBusy(null);
    }
  }

  async function remove(id: string) {
    if (!confirm("Archive this provider? Usage history is retained.")) return;
    setBusy(`${id}:remove`);
    try {
      await del(`/api/ai/providers/${id}`);
      setMsg({ kind: "success", text: "Provider archived." });
      load();
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" });
    } finally {
      setBusy(null);
    }
  }

  const mode = (aiStatus?.mode as string) ?? "local";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">AI Configuration</h2>
          <p className="text-sm text-[var(--muted)]">
            Any OpenAI-compatible platform: OpenAI, Groq, Gemini, OpenRouter,
            Mistral, Together, Hack Club, or your own base URL. Keys are
            encrypted at rest and never returned. A provider stays off until
            you test it and activate it, so the demo keeps running on the
            local heuristic if a key has no credits.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <AiModeBadge mode={mode} />
          <Button onClick={() => setShowAdd((v) => !v)}>
            {showAdd ? "Cancel" : "+ Add provider"}
          </Button>
        </div>
      </div>

      {msg && (
        <div
          className={`rounded-lg border px-4 py-3 text-sm ${
            msg.kind === "success"
              ? "border-[var(--success)]/40 bg-[var(--success)]/10 text-[var(--success)]"
              : "border-[var(--danger)]/40 bg-[var(--danger)]/10 text-[var(--danger)]"
          }`}
        >
          {msg.text}
        </div>
      )}

      {showAdd && (
        <Card className="animate-fade-up">
          <h3 className="font-semibold">Add OpenAI-compatible provider</h3>
          <div className="mt-3 flex flex-wrap gap-2">
            {PLATFORM_PRESETS.map((preset) => (
              <button
                key={preset.name}
                type="button"
                className="rounded-full border border-[var(--border)] px-3 py-1 text-xs hover:border-[var(--accent)]"
                onClick={() =>
                  setForm({
                    ...form,
                    name: preset.name,
                    base_url: preset.base_url,
                    model_name: preset.model_name,
                    embedding_model_name: preset.embedding_model_name,
                    purpose: preset.purpose,
                  })
                }
              >
                {preset.name}
              </button>
            ))}
          </div>
          <form onSubmit={create} className="mt-4 grid gap-4 sm:grid-cols-2">
            <Input
              label="Provider name"
              required
              placeholder="Hack Club"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <Input
              label="API base URL"
              required
              placeholder="https://your-endpoint.example/v1"
              value={form.base_url}
              onChange={(e) => setForm({ ...form, base_url: e.target.value })}
              hint="Must start with http:// or https://"
            />
            <Input
              label="API key"
              type="password"
              placeholder="sk-…"
              value={form.api_key}
              onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              hint="Encrypted at rest · masked in all responses"
            />
            <Input
              label="Chat model"
              placeholder="e.g. gpt-4.1-mini (your provider's model id)"
              value={form.model_name}
              onChange={(e) => setForm({ ...form, model_name: e.target.value })}
            />
            <Input
              label="Embedding model"
              placeholder="e.g. text-embedding-3-small (if supported)"
              value={form.embedding_model_name}
              onChange={(e) => setForm({ ...form, embedding_model_name: e.target.value })}
              hint="Leave blank if this provider has no embeddings"
            />
            <Input
              label="Organization ID (optional)"
              value={form.organization_id}
              onChange={(e) => setForm({ ...form, organization_id: e.target.value })}
            />
            <Select
              label="Purpose"
              value={form.purpose}
              onChange={(e) => setForm({ ...form, purpose: e.target.value })}
            >
              <option value="both">Chat + embeddings</option>
              <option value="chat">Chat only</option>
              <option value="embeddings">Embeddings only</option>
            </Select>
            <label className="flex items-end gap-2 pb-2 text-sm text-[var(--muted)]">
              <input
                type="checkbox"
                checked={form.fallback_enabled}
                onChange={(e) => setForm({ ...form, fallback_enabled: e.target.checked })}
                className="accent-[var(--accent)]"
              />
              Allow automatic fallback to local heuristics on provider failure
            </label>
            <div className="sm:col-span-2">
              <Textarea
                label="Custom headers (JSON, optional)"
                rows={2}
                placeholder='{"X-Custom-Header": "value"}'
                value={form.custom_headers}
                onChange={(e) => setForm({ ...form, custom_headers: e.target.value })}
                hint="Authorization headers are not allowed here — use the API key field"
              />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={busy === "create"}>
                {busy === "create" ? <Spinner /> : "Save configuration"}
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* Provider cards */}
      <div className="space-y-4">
        {providers.map((p) => (
          <Card key={p.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-semibold">{p.name}</h3>
                  {p.is_chat_default && <Badge tone="accent">active · chat</Badge>}
                  {p.is_embeddings_default && <Badge tone="info">active · embeddings</Badge>}
                  <Badge
                    tone={
                      p.status === "healthy"
                        ? "success"
                        : p.status === "error"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {p.status === "healthy"
                      ? "● healthy"
                      : p.status === "error"
                        ? "● error"
                        : "○ untested"}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {p.base_url}
                </p>
                <div className="mt-2 flex flex-wrap gap-2 text-[11px] text-[var(--muted)]">
                  <span>
                    key:{" "}
                    <code className="text-[var(--foreground)]">
                      {p.api_key_masked ?? "not set"}
                    </code>
                  </span>
                  <span>· chat model: {p.model_name ?? "—"}</span>
                  <span>· embeddings: {p.embedding_model_name ?? "—"}</span>
                  <span>· purpose: {p.purpose}</span>
                  <span>· timeout {p.timeout_seconds}s</span>
                  <span>· retries {p.max_retries}</span>
                  <span>· {p.requests_per_minute} req/min</span>
                </div>
                {p.last_success_at && (
                  <p className="mt-1 text-[11px] text-[var(--success)]">
                    Last successful connection: {new Date(p.last_success_at).toLocaleString()}
                  </p>
                )}
                {p.last_error && (
                  <p className="mt-1 max-w-2xl text-[11px] text-[var(--danger)]">
                    {p.last_error}
                  </p>
                )}
                {p.fallback_enabled && (
                  <p className="mt-1 text-[11px] text-[var(--warning)]">
                    ⚠ Automatic fallback enabled by administrator
                  </p>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy !== null}
                  onClick={() => act(p.id, "test", "Tested")}
                >
                  {testing[p.id] ? "Testing…" : "Test connection"}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy !== null}
                  onClick={() => act(p.id, "test-model", "Model OK")}
                >
                  Test model
                </Button>
                {!p.is_chat_default || !p.is_embeddings_default ? (
                  <Button
                    size="sm"
                    disabled={busy !== null}
                    onClick={() => act(p.id, "activate", "Provider activated")}
                  >
                    Activate
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={busy !== null}
                    onClick={() => act(p.id, "deactivate", "Provider deactivated")}
                  >
                    Deactivate
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="danger"
                  disabled={busy !== null}
                  onClick={() => remove(p.id)}
                >
                  Archive
                </Button>
              </div>
            </div>
          </Card>
        ))}
        {!providers.length && (
          <EmptyState
            title="No AI providers configured"
            description="Add an OpenAI-compatible endpoint (Hack Club, OpenAI, or custom) to enable LLM-powered matching. Until then the app runs in clearly-badged Local heuristic mode."
            action={<Button onClick={() => setShowAdd(true)}>Add provider</Button>}
            icon="⚙"
          />
        )}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function AiUsage() {
  const [rollup, setRollup] = useState<Record<string, unknown> | null>(null);
  const [events, setEvents] = useState<Record<string, unknown>[]>([]);
  useEffect(() => {
    get<Record<string, unknown>>("/api/ai/usage").then(setRollup).catch(() => {});
    get<{ events: Record<string, unknown>[] }>("/api/ai/usage/recent").then((d) => setEvents(d.events)).catch(() => {});
  }, []);

  const total = (rollup?.total ?? {}) as Record<string, number>;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold">AI Usage</h2>
        <p className="text-sm text-[var(--muted)]">
          Application-side metrics only — tokens are shown when the provider
          returns them; no provider billing data is ever invented.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Requests" value={total.requests ?? 0} />
        <Stat label="Successes" value={total.successes ?? 0} tone="success" />
        <Stat label="Errors" value={total.errors ?? 0} tone={Number(total.errors) > 0 ? "warning" : undefined} />
        <Stat label="Tokens" value={total.tokens ?? 0} sub="when returned by provider" />
        <Stat label="Avg latency" value={`${Math.round(Number(total.avg_latency_ms) || 0)}ms`} />
        <Stat label="Est. cost" value={Number(total.cost) > 0 ? Number(total.cost).toFixed(4) : "—"} sub="only when pricing configured" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="font-semibold">By model</h3>
          <div className="mt-3 space-y-2">
            {((rollup?.by_model ?? []) as Record<string, unknown>[]).map((m, i) => (
              <div key={i} className="rounded-lg border border-[var(--border)] px-3 py-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{String(m.model)}</span>
                  <Badge tone="neutral">{String(m.operation)}</Badge>
                </div>
                <p className="mt-1 text-[var(--muted)]">
                  {String(m.requests)} req · {String(m.tokens)} tok ·{" "}
                  {Math.round(Number(m.avg_latency_ms))}ms · {String(m.errors)} err
                </p>
              </div>
            ))}
            {!((rollup?.by_model ?? []) as unknown[]).length && (
              <p className="text-sm text-[var(--muted)]">No AI usage recorded yet.</p>
            )}
          </div>
        </Card>

        <Card>
          <h3 className="font-semibold">Recent events</h3>
          <ul className="mt-3 max-h-[400px] space-y-1.5 overflow-y-auto">
            {events.map((e) => (
              <li key={String(e.id)} className="flex items-center justify-between text-[11px]">
                <span className="text-[var(--muted)]">
                  {String(e.operation)} · {String(e.model ?? "local")}
                  {e.total_tokens ? ` · ${String(e.total_tokens)} tok` : ""}
                  {e.latency_ms ? ` · ${String(e.latency_ms)}ms` : ""}
                </span>
                <Badge tone={e.success ? "success" : "danger"}>
                  {e.success ? "ok" : "err"}
                </Badge>
              </li>
            ))}
            {!events.length && (
              <li className="text-sm text-[var(--muted)]">No events yet.</li>
            )}
          </ul>
        </Card>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function AuditLogs() {
  const [logs, setLogs] = useState<Record<string, unknown>[]>([]);
  const [action, setAction] = useState("");
  useEffect(() => {
    get<{ logs: Record<string, unknown>[] }>(
      `/api/admin/audit-logs${action ? `?action=${action}` : ""}`
    )
      .then((d) => setLogs(d.logs))
      .catch(() => {});
  }, [action]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">Audit logs</h2>
        <Input
          placeholder="Filter by action (e.g. ai.provider.create)"
          value={action}
          onChange={(e) => setAction(e.target.value)}
          className="max-w-sm"
        />
      </div>
      <div className="space-y-2">
        {logs.map((l) => (
          <Card key={String(l.id)} className="!p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Badge tone="neutral">{String(l.action)}</Badge>
                <span className="text-sm">{String(l.actor_name ?? "system")}</span>
                {Boolean(l.entity_type) && (
                  <span className="text-xs text-[var(--muted)]">
                    {String(l.entity_type)} · {String(l.entity_id ?? "").slice(0, 8)}
                  </span>
                )}
              </div>
              <span className="text-[11px] text-[var(--muted)]">
                {String(l.created_at).slice(0, 19).replace("T", " ")}
                {l.request_ip ? ` · ${String(l.request_ip)}` : ""}
              </span>
            </div>
            {Boolean(l.after_state || l.before_state) && (
              <pre className="mt-2 overflow-x-auto rounded bg-[var(--background)] p-2 text-[10px] text-[var(--muted)]">
                {[
                  l.before_state ? `before: ${String(l.before_state)}` : "",
                  l.after_state ? `after: ${String(l.after_state)}` : "",
                ]
                  .filter(Boolean)
                  .join("\n")
                  .slice(0, 500)}
              </pre>
            )}
          </Card>
        ))}
        {!logs.length && <EmptyState title="No audit entries" description="Administrative actions will appear here." />}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
function Security() {
  const [data, setData] = useState<{ settings: Record<string, unknown>; notes: string[] } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    get<typeof data>("/api/admin/security").then(setData).catch(() => {});
  }, []);

  async function toggleRegistration() {
    try {
      const res = await patch<{ changes: Record<string, unknown> }>("/api/admin/security", {
        allow_registration: !data?.settings.allow_registration,
      });
      setData((d) =>
        d ? { ...d, settings: { ...d.settings, ...res.changes } } : d
      );
      setMsg("Security settings updated.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed");
    }
  }

  if (!data) return <div className="skeleton h-64 rounded-xl" />;

  return (
    <div className="space-y-5">
      <h2 className="text-xl font-semibold">Security settings</h2>
      {msg && (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-2.5 text-sm text-[var(--accent)]">
          {msg}
        </div>
      )}
      <Card>
        <div className="space-y-3">
          {Object.entries(data.settings).map(([k, v]) => (
            <div key={k} className="flex items-center justify-between border-b border-[var(--border)] py-2.5 last:border-0">
              <span className="text-sm text-[var(--muted)]">
                {k.replace(/_/g, " ")}
              </span>
              <Badge tone={v === true ? "success" : v === false ? "danger" : "neutral"}>
                {String(v)}
              </Badge>
            </div>
          ))}
        </div>
        <div className="mt-4 flex gap-3">
          <Button variant="secondary" onClick={toggleRegistration}>
            {data.settings.allow_registration ? "Disable" : "Enable"} registration
          </Button>
        </div>
      </Card>
      <Card>
        <h3 className="font-semibold">Guarantees</h3>
        <ul className="mt-3 space-y-2">
          {data.notes.map((n) => (
            <li key={n} className="flex items-start gap-2 text-sm text-[var(--muted)]">
              <span className="text-[var(--success)]">✓</span>
              {n}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
