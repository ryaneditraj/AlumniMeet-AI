"use client";

/* Opportunities: browse, publish (alumni/admin), manage own. */
import { useEffect, useState } from "react";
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

interface Opportunity {
  id: string;
  title: string;
  summary: string;
  description?: string;
  type: string;
  domain: string | null;
  location: string | null;
  publisher_name: string;
  created_at: string;
  is_publisher?: boolean;
}

const TYPES = [
  "mentorship", "internship", "research", "collaboration",
  "funding", "job", "event", "other",
];

export default function OpportunitiesPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<Opportunity[]>([]);
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [mine, setMine] = useState(false);
  const [loading, setLoading] = useState(true);
  const [composing, setComposing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [form, setForm] = useState({
    title: "",
    summary: "",
    description: "",
    type: "mentorship",
    domain: "",
    skills_required: "",
    location: "",
  });

  const canPublish = user?.role === "ALUMNI" || user?.role === "INSTITUTION_ADMIN" || user?.role === "SUPER_ADMIN";

  useEffect(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (type) params.set("type", type);
    if (mine) params.set("mine", "true");
    get<{ opportunities: Opportunity[] }>(`/api/opportunities?${params}`)
      .then((d) => setItems(d.opportunities))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [q, type, mine]);

  async function publish(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const res = await post<{ id: string; discovered_students: number }>(
        "/api/opportunities",
        {
          ...form,
          skills_required: form.skills_required
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }
      );
      setMsg({
        kind: "success",
        text: `Published — ${res.discovered_students} student(s) whose goals match were notified.`,
      });
      setComposing(false);
      setForm({ title: "", summary: "", description: "", type: "mentorship", domain: "", skills_required: "", location: "" });
      const d = await get<{ opportunities: Opportunity[] }>("/api/opportunities");
      setItems(d.opportunities);
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" });
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive(o: Opportunity) {
    try {
      await patch(`/api/opportunities/${o.id}`, { is_active: false });
      setItems((l) => l.filter((x) => x.id !== o.id));
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" });
    }
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">Opportunities</h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              Published by alumni &amp; admins — proactive discovery notifies
              matching students automatically.
            </p>
          </div>
          {canPublish && (
            <Button onClick={() => setComposing((v) => !v)}>
              {composing ? "Cancel" : "+ Publish opportunity"}
            </Button>
          )}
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

        {composing && (
          <Card className="animate-fade-up">
            <form onSubmit={publish} className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Title"
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="Computer Vision Mentorship Cohort"
              />
              <Select
                label="Type"
                value={form.type}
                onChange={(e) => setForm({ ...form, type: e.target.value })}
              >
                {TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </Select>
              <div className="sm:col-span-2">
                <Textarea
                  label="Summary"
                  required
                  rows={2}
                  value={form.summary}
                  onChange={(e) => setForm({ ...form, summary: e.target.value })}
                  placeholder="One or two sentences describing the opportunity"
                />
              </div>
              <div className="sm:col-span-2">
                <Textarea
                  label="Description"
                  rows={4}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                />
              </div>
              <Input
                label="Domain"
                value={form.domain}
                onChange={(e) => setForm({ ...form, domain: e.target.value })}
                placeholder="computer vision"
              />
              <Input
                label="Skills (comma separated)"
                value={form.skills_required}
                onChange={(e) => setForm({ ...form, skills_required: e.target.value })}
                placeholder="Computer Vision, PyTorch"
              />
              <Input
                label="Location"
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                placeholder="Remote"
              />
              <div className="flex items-end">
                <Button type="submit" disabled={busy} className="w-full">
                  {busy ? <Spinner /> : "Publish"}
                </Button>
              </div>
            </form>
          </Card>
        )}

        {/* Filters */}
        <div className="flex flex-wrap gap-3">
          <Input
            placeholder="Search opportunities…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setLoading(true);
            }}
            className="max-w-xs"
          />
          <select
            value={type}
            onChange={(e) => {
              setType(e.target.value);
              setLoading(true);
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2.5 text-sm"
          >
            <option value="">All types</option>
            {TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          {canPublish && (
            <label className="flex items-center gap-2 text-sm text-[var(--muted)]">
              <input
                type="checkbox"
                checked={mine}
                onChange={(e) => {
                  setMine(e.target.checked);
                  setLoading(true);
                }}
                className="accent-[var(--accent)]"
              />
              Only mine
            </label>
          )}
        </div>

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="skeleton h-40 rounded-xl" />
            ))}
          </div>
        ) : items.length ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((o) => (
              <Card key={o.id} hover className="flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <Badge tone="neutral">{o.type}</Badge>
                  {o.domain && <Badge tone="info">{o.domain}</Badge>}
                </div>
                <h3 className="mt-3 font-medium">{o.title}</h3>
                <p className="mt-1.5 line-clamp-3 flex-1 text-sm text-[var(--muted)]">
                  {o.summary}
                </p>
                <div className="mt-4 flex items-center justify-between text-[11px] text-[var(--muted)]">
                  <span>{o.publisher_name}</span>
                  <span>{new Date(o.created_at).toLocaleDateString()}</span>
                </div>
                {mine && (
                  <Button
                    size="sm"
                    variant="danger"
                    className="mt-3"
                    onClick={() => toggleActive(o)}
                  >
                    Deactivate
                  </Button>
                )}
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No opportunities found"
            description="Adjust your filters, or publish the first opportunity for your institution."
            action={canPublish ? <Button onClick={() => setComposing(true)}>Publish one</Button> : undefined}
            icon="◈"
          />
        )}
      </div>
    </AppShell>
  );
}
