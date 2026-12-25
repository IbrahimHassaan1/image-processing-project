/**
 * Design-system primitives (T066 UI). Each maps 1:1 onto a class in `styles.css`, so the
 * whole app shares one token-driven look. Kept presentational and typed — no data logic.
 */

import type { ButtonHTMLAttributes, ReactNode } from "react";

/* ---------- Buttons ------------------------------------------------------ */

type ButtonVariant = "primary" | "ghost";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

export function Button({ variant = "primary", className = "", ...rest }: ButtonProps) {
  return <button className={`btn btn--${variant} ${className}`.trim()} {...rest} />;
}

/* ---------- Panel (card / step surface) ---------------------------------- */

interface PanelProps {
  title: string;
  desc?: ReactNode;
  children: ReactNode;
}

export function Panel({ title, desc, children }: PanelProps) {
  return (
    <section className="panel" aria-label={title}>
      <header className="panel__head">
        <h2 className="panel__title">{title}</h2>
        {desc ? <p className="panel__desc">{desc}</p> : null}
      </header>
      {children}
    </section>
  );
}

/* ---------- Field wrapper ------------------------------------------------ */

interface FieldProps {
  label: string;
  help?: ReactNode;
  children: ReactNode;
}

export function Field({ label, help, children }: FieldProps) {
  return (
    <div className="field">
      <span className="field__label">{label}</span>
      {children}
      {help ? <p className="field__help">{help}</p> : null}
    </div>
  );
}

/* ---------- Segmented control (chips) ------------------------------------ */

interface Option<T extends string | number> {
  value: T;
  label: ReactNode;
}

interface SegmentedProps<T extends string | number> {
  options: ReadonlyArray<Option<T>>;
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
}

export function Segmented<T extends string | number>({
  options,
  value,
  onChange,
  ariaLabel,
}: SegmentedProps<T>) {
  return (
    <div className="segmented" role="group" aria-label={ariaLabel}>
      {options.map((opt) => (
        <button
          key={String(opt.value)}
          type="button"
          className="chip"
          aria-pressed={opt.value === value}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

/* ---------- Radio card grid --------------------------------------------- */

interface CardOption<T extends string | number> extends Option<T> {
  hint?: ReactNode;
}

interface CardRadioGroupProps<T extends string | number> {
  options: ReadonlyArray<CardOption<T>>;
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
}

export function CardRadioGroup<T extends string | number>({
  options,
  value,
  onChange,
  ariaLabel,
}: CardRadioGroupProps<T>) {
  return (
    <div className="card-grid" role="radiogroup" aria-label={ariaLabel}>
      {options.map((opt) => {
        const checked = opt.value === value;
        return (
          <button
            key={String(opt.value)}
            type="button"
            role="radio"
            aria-checked={checked}
            className="card-radio"
            onClick={() => onChange(opt.value)}
          >
            <b>{opt.label}</b>
            {opt.hint ? <span>{opt.hint}</span> : null}
          </button>
        );
      })}
    </div>
  );
}

/* ---------- Badges / banners -------------------------------------------- */

export function Badge({ children, tone = "" }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`.trim()}>{children}</span>;
}

type BannerTone = "warn" | "danger";

export function Banner({ tone, children }: { tone: BannerTone; children: ReactNode }) {
  return (
    <div className={`banner banner--${tone}`} role={tone === "danger" ? "alert" : "status"}>
      <IconWarn />
      <div>{children}</div>
    </div>
  );
}

/* ---------- Progress bar ------------------------------------------------- */

export function ProgressBar({ fraction }: { fraction: number }) {
  const pct = Math.round(Math.min(1, Math.max(0, fraction)) * 100);
  return (
    <div
      className="progress"
      role="progressbar"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/* ---------- Icons (inline, currentColor) -------------------------------- */

export function IconWarn() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}
