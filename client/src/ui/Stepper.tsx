/**
 * Wizard progress stepper — the visual spine of the 5-step flow. Purely presentational:
 * it derives each dot's state (done / active / upcoming) from the current step index.
 */

import type { FlowStep } from "../flow/FlowWizard";

const STEP_META: ReadonlyArray<{ step: FlowStep; label: string }> = [
  { step: "upload", label: "Upload" },
  { step: "fit", label: "Fit" },
  { step: "enhance", label: "Enhance" },
  { step: "preview", label: "Preview 4K" },
  { step: "cut", label: "Cut" },
  { step: "play", label: "Play" },
];

export function Stepper({ current }: { current: FlowStep }) {
  const currentIndex = STEP_META.findIndex((m) => m.step === current);
  return (
    <ol className="stepper">
      {STEP_META.map((meta, i) => {
        const state = i < currentIndex ? "done" : i === currentIndex ? "active" : "upcoming";
        return (
          <li key={meta.step} className="stepper__item" data-state={state}>
            <span className="stepper__dot" aria-current={state === "active" ? "step" : undefined}>
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className="stepper__label">{meta.label}</span>
            {i < STEP_META.length - 1 ? <span className="stepper__bar" aria-hidden="true" /> : null}
          </li>
        );
      })}
    </ol>
  );
}
