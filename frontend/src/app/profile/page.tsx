"use client";

/* Profile view & edit for students and alumni (incl. CV upload for alumni). */
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  AiModeBadge,
  Button,
  Card,
  Input,
  Select,
  Spinner,
} from "@/components/ui";
import { get, put } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const VALID_PROVIDE = [
  "mentor_students", "offer_internships", "review_projects",
  "technical_guidance", "career_advice", "support_startups",
  "funding_guidance", "industry_introductions",
];

export default function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const isAlumni = user?.role === "ALUMNI";
  const [profile, setProfile] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [cvMsg, setCvMsg] = useState<string | null>(null);
  const [extractProposal, setExtractProposal] = useState<Record<string, unknown> | null>(null);
  const [mode, setMode] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    get<Record<string, unknown>>("/api/profiles/me")
      .then(setProfile)
      .catch(() => setProfile({}))
      .finally(() => setLoading(false));
  }, []);

  function set(k: string, v: unknown) {
    setProfile((p) => ({ ...(p ?? {}), [k]: v }));
  }

  function listField(k: string) {
    const v = profile?.[k];
    return Array.isArray(v) ? (v as string[]) : [];
  }

  function toggleListItem(k: string, item: string) {
    const cur = listField(k);
    set(k, cur.includes(item) ? cur.filter((x) => x !== item) : [...cur, item]);
  }

  async function save() {
    if (!profile) return;
    setBusy(true);
    setMsg(null);
    try {
      if (isAlumni) {
        await put("/api/profiles/alumni", {
          graduation_year: Number(profile.graduation_year) || 2020,
          department: String(profile.department ?? ""),
          current_org: String(profile.current_org ?? ""),
          role_title: String(profile.role_title ?? ""),
          industry: String(profile.industry ?? ""),
          skills: listField("skills"),
          expertise: listField("expertise"),
          projects: listField("projects"),
          professional_interests: listField("professional_interests"),
          mentorship_preferences:
            (profile.mentorship_preferences as Record<string, unknown>) ?? {},
          availability_status: String(profile.availability_status ?? "available"),
          available_hours_week: Number(profile.available_hours_week ?? 2),
          available_slots: listField("available_slots"),
          can_provide: listField("can_provide"),
          opportunities_offered: listField("opportunities_offered"),
          opt_out_categories: listField("opt_out_categories"),
          accepts_students: profile.accepts_students !== false,
          visibility: String(profile.visibility ?? "institution"),
        });
      } else {
        await put("/api/profiles/student", {
          program: String(profile.program ?? ""),
          department: String(profile.department ?? ""),
          graduation_year: Number(profile.graduation_year) || null,
          current_year: Number(profile.current_year) || null,
          interests: listField("interests"),
          goals: listField("goals"),
          building: listField("building"),
          support_needs: listField("support_needs"),
          visibility: String(profile.visibility ?? "institution"),
        });
      }
      await refreshUser();
      setMsg({ kind: "success", text: "Profile saved." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Save failed" });
    } finally {
      setBusy(false);
    }
  }

  async function uploadCv(file: File) {
    setCvMsg("Uploading & extracting…");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { tokens } = await import("@/lib/api");
      const res = await fetch("/api/profiles/alumni/cv", {
        method: "POST",
        headers: tokens.access ? { Authorization: `Bearer ${tokens.access}` } : {},
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error?.message ?? "Upload failed");
      setMode(data.mode);
      if (data.proposal) {
        setExtractProposal(data.proposal);
        setCvMsg("CV saved — review the AI-extracted fields below, then approve.");
      } else {
        setCvMsg(data.warning ?? "CV saved.");
      }
    } catch (err) {
      setCvMsg(err instanceof Error ? err.message : "Upload failed");
    }
  }

  function approveProposal() {
    if (!extractProposal) return;
    setProfile((p) => ({
      ...(p ?? {}),
      skills: extractProposal.skills ?? p?.skills ?? [],
      expertise: extractProposal.expertise ?? p?.expertise ?? [],
      professional_interests:
        extractProposal.professional_interests ?? p?.professional_interests ?? [],
      can_provide: extractProposal.capabilities ?? p?.can_provide ?? [],
      current_org: extractProposal.current_org ?? p?.current_org ?? "",
      role_title: extractProposal.role_title ?? p?.role_title ?? "",
      industry: extractProposal.industry ?? p?.industry ?? "",
      department: extractProposal.department ?? p?.department ?? "",
    }));
    setExtractProposal(null);
    setMsg({ kind: "success", text: "Extracted fields applied — review and Save." });
  }

  if (loading) {
    return (
      <AppShell>
        <div className="grid h-64 place-items-center">
          <Spinner className="text-[var(--accent)]" />
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">Your profile</h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {user?.full_name} · {user?.role.replace("_", " ")} ·{" "}
              {user?.institution_name}
            </p>
          </div>
          <AiModeBadge mode={mode} />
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

        {isAlumni ? (
          <>
            {/* CV upload */}
            <Card>
              <h2 className="font-semibold">CV / Résumé</h2>
              <p className="mt-1 text-xs text-[var(--muted)]">
                Upload a PDF, TXT or DOCX — AI extracts capabilities for your
                review. Nothing is saved until you approve.
              </p>
              <input
                type="file"
                accept=".pdf,.txt,.docx"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void uploadCv(f);
                }}
                className="mt-3 block w-full text-xs text-[var(--muted)] file:mr-3 file:rounded-lg file:border-0 file:bg-[var(--surface-2)] file:px-4 file:py-2 file:text-xs file:font-medium file:text-[var(--foreground)]"
              />
              {cvMsg && <p className="mt-2 text-xs text-[var(--muted)]">{cvMsg}</p>}
              {extractProposal && (
                <div className="mt-4 rounded-lg border border-[var(--border)] p-4">
                  <p className="text-xs font-medium">Extracted proposal</p>
                  <pre className="mt-2 max-h-48 overflow-auto text-[11px] text-[var(--muted)]">
                    {JSON.stringify(extractProposal, null, 2)}
                  </pre>
                  <div className="mt-3 flex gap-2">
                    <Button size="sm" onClick={approveProposal}>
                      Approve &amp; apply
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setExtractProposal(null)}>
                      Discard
                    </Button>
                  </div>
                </div>
              )}
            </Card>

            <Card>
              <h2 className="font-semibold">Professional details</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <Input
                  label="Graduation year"
                  type="number"
                  value={String(profile?.graduation_year ?? "")}
                  onChange={(e) => set("graduation_year", e.target.value)}
                />
                <Input
                  label="Department"
                  value={String(profile?.department ?? "")}
                  onChange={(e) => set("department", e.target.value)}
                />
                <Input
                  label="Current organization"
                  value={String(profile?.current_org ?? "")}
                  onChange={(e) => set("current_org", e.target.value)}
                />
                <Input
                  label="Role title"
                  value={String(profile?.role_title ?? "")}
                  onChange={(e) => set("role_title", e.target.value)}
                />
                <Input
                  label="Industry"
                  value={String(profile?.industry ?? "")}
                  onChange={(e) => set("industry", e.target.value)}
                />
                <Select
                  label="Availability"
                  value={String(profile?.availability_status ?? "available")}
                  onChange={(e) => set("availability_status", e.target.value)}
                >
                  <option value="available">Available</option>
                  <option value="limited">Limited</option>
                  <option value="unavailable">Unavailable</option>
                </Select>
              </div>

              <div className="mt-5 grid gap-4">
                <ChipsEditor
                  label="Skills"
                  items={listField("skills")}
                  onChange={(v) => set("skills", v)}
                />
                <ChipsEditor
                  label="Expertise"
                  items={listField("expertise")}
                  onChange={(v) => set("expertise", v)}
                />
                <ChipsEditor
                  label="Professional interests"
                  items={listField("professional_interests")}
                  onChange={(v) => set("professional_interests", v)}
                />
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted)]">
                    I can provide (capabilities)
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {VALID_PROVIDE.map((c) => {
                      const on = listField("can_provide").includes(c);
                      return (
                        <button
                          key={c}
                          onClick={() => toggleListItem("can_provide", c)}
                          className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                            on
                              ? "border-[var(--accent)] bg-[var(--accent)]/15 text-[var(--accent)]"
                              : "border-[var(--border)] text-[var(--muted)] hover:border-[var(--accent)]/60"
                          }`}
                        >
                          {on ? "✓ " : "+ "}
                          {c.replace(/_/g, " ")}
                        </button>
                      );
                    })}
                  </div>
                </div>
                <ChipsEditor
                  label="Opt-out categories (never recommended these)"
                  items={listField("opt_out_categories")}
                  onChange={(v) => set("opt_out_categories", v)}
                />
              </div>
            </Card>
          </>
        ) : (
          <Card>
            <h2 className="font-semibold">Student details</h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <Input
                label="Program"
                value={String(profile?.program ?? "")}
                onChange={(e) => set("program", e.target.value)}
                placeholder="B.Tech Computer Science"
              />
              <Input
                label="Department"
                value={String(profile?.department ?? "")}
                onChange={(e) => set("department", e.target.value)}
              />
              <Input
                label="Graduation year"
                type="number"
                value={String(profile?.graduation_year ?? "")}
                onChange={(e) => set("graduation_year", e.target.value)}
              />
              <Input
                label="Current year"
                type="number"
                value={String(profile?.current_year ?? "")}
                onChange={(e) => set("current_year", e.target.value)}
              />
            </div>
            <div className="mt-5 grid gap-4">
              <ChipsEditor label="Interests" items={listField("interests")} onChange={(v) => set("interests", v)} />
              <ChipsEditor label="Goals" items={listField("goals")} onChange={(v) => set("goals", v)} />
              <ChipsEditor label="Building" items={listField("building")} onChange={(v) => set("building", v)} />
              <ChipsEditor
                label="Support needs"
                items={listField("support_needs")}
                onChange={(v) => set("support_needs", v)}
              />
            </div>
          </Card>
        )}

        <div className="flex justify-end gap-3 pb-8">
          <Select
            value={String(profile?.visibility ?? "institution")}
            onChange={(e) => set("visibility", e.target.value)}
            className="w-48"
          >
            <option value="institution">Visible to institution</option>
            <option value="public">Public</option>
            <option value="private">Private</option>
          </Select>
          <Button onClick={save} disabled={busy}>
            {busy ? <Spinner /> : "Save profile"}
          </Button>
        </div>
      </div>
    </AppShell>
  );
}

function ChipsEditor({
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
