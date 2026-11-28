"use client";

/* Lightweight design-system primitives (shadcn-style API, zero deps). */
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes, SelectHTMLAttributes } from "react";
import Link from "next/link";

export function cn(...parts: Array<string | false | null | undefined>) {
  return parts.filter(Boolean).join(" ");
}

/* ------------------------------------------------------------------ */
export function Button({
  variant = "primary",
  size = "md",
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "outline";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary:
      "bg-[var(--accent)] text-white hover:brightness-110 disabled:opacity-50",
    secondary:
      "bg-[var(--surface-2)] text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--accent)] disabled:opacity-50",
    ghost:
      "text-[var(--muted)] hover:text-[var(--foreground)] hover:bg-[var(--surface-2)] disabled:opacity-50",
    danger:
      "bg-[var(--danger)]/15 text-[var(--danger)] border border-[var(--danger)]/40 hover:bg-[var(--danger)]/25 disabled:opacity-50",
    outline:
      "border border-[var(--accent)]/60 text-[var(--accent)] hover:bg-[var(--accent)]/10 disabled:opacity-50",
  };
  const sizes = {
    sm: "px-3 py-1.5 text-xs",
    md: "px-4 py-2 text-sm",
    lg: "px-6 py-3 text-base",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function LinkButton({
  href,
  variant = "primary",
  size = "md",
  className,
  children,
}: {
  href: string;
  variant?: "primary" | "secondary" | "ghost" | "outline";
  size?: "sm" | "md" | "lg";
  className?: string;
  children: ReactNode;
}) {
  const variants = {
    primary: "bg-[var(--accent)] text-white hover:brightness-110",
    secondary:
      "bg-[var(--surface-2)] text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--accent)]",
    ghost: "text-[var(--muted)] hover:text-[var(--foreground)] hover:bg-[var(--surface-2)]",
    outline: "border border-[var(--accent)]/60 text-[var(--accent)] hover:bg-[var(--accent)]/10",
  };
  const sizes = { sm: "px-3 py-1.5 text-xs", md: "px-4 py-2 text-sm", lg: "px-6 py-3 text-base" };
  return (
    <Link
      href={href}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </Link>
  );
}

/* ------------------------------------------------------------------ */
export function Card({
  className,
  children,
  hover,
}: {
  className?: string;
  children: ReactNode;
  hover?: boolean;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5",
        hover && "card-hover",
        className
      )}
    >
      {children}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "accent" | "success" | "warning" | "danger" | "info";
  className?: string;
}) {
  const tones = {
    neutral: "bg-[var(--surface-2)] text-[var(--muted)] border-[var(--border)]",
    accent: "bg-[var(--accent)]/12 text-[var(--accent)] border-[var(--accent)]/35",
    success: "bg-[var(--success)]/12 text-[var(--success)] border-[var(--success)]/35",
    warning: "bg-[var(--warning)]/12 text-[var(--warning)] border-[var(--warning)]/35",
    danger: "bg-[var(--danger)]/12 text-[var(--danger)] border-[var(--danger)]/35",
    info: "bg-[var(--accent-2)]/12 text-[var(--accent-2)] border-[var(--accent-2)]/35",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------ */
export function Input({
  className,
  label,
  hint,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label?: string; hint?: string }) {
  return (
    <label className="block space-y-1.5">
      {label && (
        <span className="text-xs font-medium text-[var(--muted)]">{label}</span>
      )}
      <input
        className={cn(
          "w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--foreground)] placeholder:text-[var(--muted)]/60 transition-colors focus:border-[var(--accent)] focus:outline-none",
          className
        )}
        {...props}
      />
      {hint && <span className="block text-[11px] text-[var(--muted)]">{hint}</span>}
    </label>
  );
}

export function Textarea({
  className,
  label,
  hint,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string; hint?: string }) {
  return (
    <label className="block space-y-1.5">
      {label && (
        <span className="text-xs font-medium text-[var(--muted)]">{label}</span>
      )}
      <textarea
        className={cn(
          "w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--foreground)] placeholder:text-[var(--muted)]/60 transition-colors focus:border-[var(--accent)] focus:outline-none resize-y",
          className
        )}
        {...props}
      />
      {hint && <span className="block text-[11px] text-[var(--muted)]">{hint}</span>}
    </label>
  );
}

export function Select({
  className,
  label,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  return (
    <label className="block space-y-1.5">
      {label && (
        <span className="text-xs font-medium text-[var(--muted)]">{label}</span>
      )}
      <select
        className={cn(
          "w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 text-sm text-[var(--foreground)] transition-colors focus:border-[var(--accent)] focus:outline-none",
          className
        )}
        {...props}
      >
        {children}
      </select>
    </label>
  );
}

/* ------------------------------------------------------------------ */
export function Stat({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: ReactNode;
  sub?: string;
  tone?: "accent" | "success" | "warning";
}) {
  const toneCls =
    tone === "success"
      ? "text-[var(--success)]"
      : tone === "warning"
        ? "text-[var(--warning)]"
        : "text-[var(--foreground)]";
  return (
    <Card className="p-4">
      <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
        {label}
      </p>
      <p className={cn("mt-1 text-2xl font-semibold tabular-nums", toneCls)}>
        {value}
      </p>
      {sub && <p className="mt-0.5 text-[11px] text-[var(--muted)]">{sub}</p>}
    </Card>
  );
}

/* ------------------------------------------------------------------ */
export function EmptyState({
  title,
  description,
  action,
  icon = "◇",
}: {
  title: string;
  description: string;
  action?: ReactNode;
  icon?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface)]/50 px-6 py-12 text-center">
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-[var(--accent)]/12 text-lg text-[var(--accent)]">
        {icon}
      </div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mt-1 max-w-sm text-xs leading-relaxed text-[var(--muted)]">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent",
        className
      )}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton rounded-lg", className)} />;
}

/* ------------------------------------------------------------------ */
export function Toast({
  kind,
  children,
}: {
  kind: "success" | "error" | "info";
  children: ReactNode;
}) {
  const tones = {
    success: "border-[var(--success)]/40 bg-[var(--success)]/10 text-[var(--success)]",
    error: "border-[var(--danger)]/40 bg-[var(--danger)]/10 text-[var(--danger)]",
    info: "border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]",
  };
  return (
    <div className={cn("rounded-lg border px-4 py-3 text-sm", tones[kind])}>
      {children}
    </div>
  );
}

/* AI mode badge — always shows whether responses come from an LLM provider
 * or the local heuristic engine (honest labelling requirement). */
export function AiModeBadge({ mode }: { mode?: string | null }) {
  if (!mode) return null;
  return mode === "llm" ? (
    <Badge tone="accent">✦ AI provider active</Badge>
  ) : (
    <Badge tone="warning">⚙ Local heuristic mode</Badge>
  );
}
