"use client";

/* Public profile view (visibility-enforced by the backend). */
import { use, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Spinner, Textarea } from "@/components/ui";
import { get, post } from "@/lib/api";

interface ProfileData {
  id: string;
  full_name: string;
  role: string;
  bio: string | null;
  contact_shared: boolean;
  student_profile: Record<string, unknown> | null;
  alumni_profile: Record<string, unknown> | null;
}

export default function ProfileDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [data, setData] = useState<ProfileData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [introOpen, setIntroOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    get<ProfileData>(`/api/profiles/${id}`)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [id]);

  async function sendIntro() {
    setBusy(true);
    try {
      await post("/api/introductions", {
        target_id: id,
        message: message.trim(),
        context: { source: "profile" },
      });
      setSent(true);
      setIntroOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  if (error) {
    return (
      <AppShell>
        <Card className="mx-auto max-w-lg text-center">
          <p className="text-sm text-[var(--danger)]">{error}</p>
          <p className="mt-2 text-xs text-[var(--muted)]">
            The profile may be private or in another institution.
          </p>
        </Card>
      </AppShell>
    );
  }

  if (!data) {
    return (
      <AppShell>
        <div className="grid h-64 place-items-center">
          <Spinner className="text-[var(--accent)]" />
        </div>
      </AppShell>
    );
  }

  const ap = data.alumni_profile;
  const sp = data.student_profile;
  const arr = (v: unknown): string[] => (Array.isArray(v) ? (v as string[]) : []);
  const named = (v: unknown): string[] =>
    arr(v).map((x) => (typeof x === "string" ? x : String((x as { name?: string })?.name ?? x)));

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-5">
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-3">
                <span className="grid h-14 w-14 place-items-center rounded-full bg-[var(--accent)]/15 text-xl font-semibold text-[var(--accent)]">
                  {data.full_name.charAt(0)}
                </span>
                <div>
                  <h1 className="text-xl font-semibold">{data.full_name}</h1>
                  <p className="text-sm text-[var(--muted)]">
                    {data.role === "ALUMNI"
                      ? [ap?.role_title, ap?.current_org].map((x) => String(x ?? "")).filter(Boolean).join(" at ")
                      : String(sp?.program ?? "")}
                  </p>
                </div>
              </div>
              {data.role === "ALUMNI" && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {Boolean(ap?.verified) && <Badge tone="success">✓ verified alumnus</Badge>}
                  <Badge tone="neutral">Class of {String(ap?.graduation_year ?? "—")}</Badge>
                  {ap?.department ? <Badge tone="neutral">{String(ap.department)}</Badge> : null}
                  {ap?.industry ? <Badge tone="info">{String(ap.industry)}</Badge> : null}
                  <Badge
                    tone={
                      ap?.availability_status === "available"
                        ? "success"
                        : ap?.availability_status === "limited"
                          ? "warning"
                          : "danger"
                    }
                  >
                    {String(ap?.availability_status ?? "available")}
                  </Badge>
                </div>
              )}
            </div>
            <Button onClick={() => setIntroOpen(true)}>Request introduction</Button>
          </div>

          {sent && (
            <div className="mt-4 rounded-lg border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-3 text-sm text-[var(--success)]">
              Introduction request sent — the recipient must accept before
              contact details are shared.
            </div>
          )}
          {data.contact_shared && (
            <p className="mt-4 text-sm text-[var(--success)]">
              ✓ Contact shared — this person accepted an introduction from you.
            </p>
          )}
        </Card>

        {ap && (
          <>
            <Card>
              <h2 className="font-semibold">Expertise</h2>
              <div className="mt-3 grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">Skills</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {named(ap.skills).map((s) => (
                      <Badge key={s} tone="neutral">{s}</Badge>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">Can provide</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {arr(ap.can_provide).map((s) => (
                      <Badge key={s} tone="accent">{String(s).replace(/_/g, " ")}</Badge>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">Expertise</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {named(ap.expertise).map((s) => (
                      <Badge key={s} tone="info">{s}</Badge>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">Interests</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {named(ap.professional_interests).map((s) => (
                      <Badge key={s} tone="neutral">{s}</Badge>
                    ))}
                  </div>
                </div>
              </div>
            </Card>
          </>
        )}

        {sp && (
          <Card>
            <h2 className="font-semibold">Goals &amp; projects</h2>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              {[
                ["Goals", arr(sp.goals)],
                ["Interests", arr(sp.interests)],
                ["Building", arr(sp.building)],
                ["Needs support with", arr(sp.support_needs)],
              ].map(([label, items]) => (
                <div key={label as string}>
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    {label as string}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {(items as string[]).map((s) => (
                      <Badge key={s} tone="neutral">{s}</Badge>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        )}

        {introOpen && (
          <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4">
            <Card className="w-full max-w-lg animate-fade-up">
              <h3 className="font-semibold">Request introduction to {data.full_name}</h3>
              <p className="mt-1 text-xs text-[var(--muted)]">
                Include context — who you are and what you hope to gain.
              </p>
              <Textarea
                rows={5}
                className="mt-4"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Hi, I would value your guidance because…"
              />
              <div className="mt-4 flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setIntroOpen(false)}>
                  Cancel
                </Button>
                <Button onClick={sendIntro} disabled={busy || message.trim().length < 20}>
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
