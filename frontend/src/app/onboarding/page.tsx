"use client";

/* Conversational onboarding: AI extracts structured profile fields from
 * free-text answers; the user reviews and approves before anything is saved. */
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  AiModeBadge,
  Badge,
  Button,
  Card,
  Input,
  Spinner,
  Toast,
} from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { post, put } from "@/lib/api";

type Step = 0 | 1 | 2 | 3 | 4;

const STUDENT_QUESTIONS = [
  { key: "studying", q: "What are you studying?" },
  { key: "interested", q: "What are you interested in?" },
  { key: "building", q: "What are you building right now?" },
  { key: "goals", q: "What are your current goals?" },
  { key: "support", q: "What kind of support would help you most?" },
];

const ALUMNI_QUESTIONS = [
  { key: "graduated", q: "What year did you graduate, and from which department?" },
  { key: "working", q: "Where do you work now, and what is your role?" },
  { key: "skills", q: "What are your key skills and areas of expertise?" },
  { key: "provide", q: "What can you provide to students? (mentorship, internships, reviews…)" },
  { key: "interests", q: "What kinds of projects or domains interest you?" },
];

export default function OnboardingPage() {
  const { user, refreshUser } = useAuth();
  const router = useRouter();
  const role = user?.role === "ALUMNI" ? "alumni" : "student";
  const questions = role === "alumni" ? ALUMNI_QUESTIONS : STUDENT_QUESTIONS;

  const [step, setStep] = useState<Step>(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [draft, setDraft] = useState("");
  const [extracted, setExtracted] = useState<Record<string, unknown> | null>(null);
  const [mode, setMode] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const current = questions[step];

  function next() {
    if (!draft.trim()) return;
    setAnswers((a) => ({ ...a, [current.key]: draft.trim() }));
    setDraft("");
    if (step < questions.length - 1) {
      setStep((s) => (s + 1) as Step);
    } else {
      void extract();
    }
  }

  async function extract() {
    setBusy(true);
    setError(null);
    try {
      const all = { ...answers, [current.key]: draft.trim() };
      setAnswers(all);
      const res = await post<{ extracted: Record<string, unknown>; mode: string; note: string }>(
        "/api/profiles/onboarding/extract",
        { role, answers: all }
      );
      setExtracted(res.extracted);
      setMode(res.mode);
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!extracted) return;
    setBusy(true);
    setError(null);
    try {
      if (role === "student") {
        await put("/api/profiles/student", {
          program: String(extracted.program || ""),
          department: String(extracted.department || ""),
          graduation_year: Number(extracted.graduation_year) || null,
          current_year: Number(extracted.current_year) || null,
          interests: (extracted.interests as string[]) || [],
          goals: (extracted.goals as string[]) || [],
          building: (extracted.building as string[]) || [],
          support_needs: (extracted.support_needs as string[]) || [],
          visibility: "institution",
        });
      } else {
        const grad = Number(extracted.graduation_year);
        await put("/api/profiles/alumni", {
          graduation_year: grad >= 1950 && grad <= 2100 ? grad : 2020,
          department: String(extracted.department || ""),
          current_org: String(extracted.current_org || ""),
          role_title: String(extracted.role_title || ""),
          industry: String(extracted.industry || ""),
          skills: (extracted.skills as string[]) || [],
          expertise: (extracted.expertise as string[]) || [],
          projects: [],
          professional_interests: (extracted.professional_interests as string[]) || [],
          mentorship_preferences: {},
          availability_status: "available",
          available_hours_week: 2,
          available_slots: [],
          can_provide: (extracted.can_provide as string[]) || [],
          opportunities_offered: [],
          opt_out_categories: [],
          accepts_students: true,
          visibility: "institution",
        });
      }
      await refreshUser();
      setSaved(true);
      setTimeout(() => router.replace(role === "alumni" ? "/alumni" : "/student"), 900);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  const progress = Math.round((step / questions.length) * 100);

  return (
    <div className="mx-auto max-w-2xl px-4 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">
            {role === "alumni" ? "Alumni" : "Student"} onboarding
          </h1>
          <p className="text-sm text-[var(--muted)]">
            Answer a few questions — AI structures them for your review.
          </p>
        </div>
        <Badge tone="accent">{progress}%</Badge>
      </div>

      <div className="mb-6 h-1.5 overflow-hidden rounded-full bg-[var(--surface-2)]">
        <div
          className="h-full rounded-full bg-[var(--accent)] transition-all duration-500"
          style={{ width: `${progress}%` }}
        />
      </div>

      {error && <div className="mb-4"><Toast kind="error">{error}</Toast></div>}

      {step < 4 && (
        <Card className="animate-fade-up" key={step}>
          <p className="text-[11px] uppercase tracking-widest text-[var(--muted)]">
            Question {step + 1} of {questions.length}
          </p>
          <h2 className="mt-2 text-lg font-medium">{current.q}</h2>
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) next();
            }}
            rows={4}
            autoFocus
            placeholder="Type your answer naturally — a sentence or two is enough…"
            className="mt-4 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-4 py-3 text-sm focus:border-[var(--accent)] focus:outline-none resize-y"
          />
          <div className="mt-4 flex items-center justify-between">
            <Button
              variant="ghost"
              onClick={() => setStep((s) => Math.max(0, s - 1) as Step)}
              disabled={step === 0}
            >
              ← Back
            </Button>
            <div className="flex items-center gap-3">
              <span className="text-[11px] text-[var(--muted)]">⌘+Enter to continue</span>
              <Button onClick={next} disabled={!draft.trim() || busy}>
                {busy ? <Spinner /> : step === questions.length - 1 ? "Extract my profile →" : "Continue →"}
              </Button>
            </div>
          </div>
        </Card>
      )}

      {step === 4 && (
        <div className="space-y-4 animate-fade-up">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-medium">Review your profile</h2>
            <AiModeBadge mode={mode} />
          </div>
          <p className="text-sm text-[var(--muted)]">
            Nothing has been saved yet — edit anything that looks wrong, then approve.
          </p>

          {busy && !extracted ? (
            <Card>
              <div className="flex items-center gap-3 text-sm text-[var(--muted)]">
                <Spinner /> Extracting structured profile from your answers…
              </div>
              <div className="mt-4 space-y-2">
                <div className="skeleton h-4 w-2/3 rounded" />
                <div className="skeleton h-4 w-1/2 rounded" />
                <div className="skeleton h-4 w-3/4 rounded" />
              </div>
            </Card>
          ) : extracted ? (
            <>
              <Card>
                <div className="grid gap-3 sm:grid-cols-2">
                  {Object.entries(extracted).map(([key, value]) => (
                    <EditableField
                      key={key}
                      label={key.replace(/_/g, " ")}
                      value={value}
                      onChange={(v) =>
                        setExtracted((e) => ({ ...e!, [key]: v }))
                      }
                      wide={Array.isArray(value) || String(value).length > 40}
                    />
                  ))}
                </div>
              </Card>
              <div className="flex gap-3">
                <Button variant="secondary" onClick={() => setStep(0)} disabled={busy}>
                  ← Answer again
                </Button>
                <Button onClick={save} disabled={busy} className="flex-1">
                  {busy ? <Spinner /> : saved ? "✓ Saved — redirecting…" : "Approve & save profile"}
                </Button>
              </div>
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}

function EditableField({
  label,
  value,
  onChange,
  wide,
}: {
  label: string;
  value: unknown;
  onChange: (v: unknown) => void;
  wide?: boolean;
}) {
  if (Array.isArray(value)) {
    return (
      <div className={wide ? "sm:col-span-2" : ""}>
        <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted)]">
          {label}
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {value.map((item, i) => (
            <span
              key={i}
              className="group inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 text-xs"
            >
              {String(item)}
              <button
                onClick={() => onChange(value.filter((_, j) => j !== i))}
                className="text-[var(--muted)] hover:text-[var(--danger)]"
                aria-label="Remove"
              >
                ×
              </button>
            </span>
          ))}
          <button
            onClick={() => {
              const v = prompt(`Add to ${label}:`);
              if (v) onChange([...value, v]);
            }}
            className="rounded-full border border-dashed border-[var(--border)] px-2.5 py-1 text-xs text-[var(--muted)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
          >
            + add
          </button>
        </div>
      </div>
    );
  }
  return (
    <Input
      label={label}
      value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value)}
      className={wide ? "sm:col-span-2" : ""}
    />
  );
}
