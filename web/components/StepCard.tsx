import type { ReactNode } from "react";
import type { Step, StepStatus } from "@/lib/api";

const STATUS_LABEL: Record<StepStatus, string> = {
  pending: "pendiente",
  running: "en curso…",
  waiting: "esperando tu decisión",
  done: "listo",
  error: "error",
  skipped: "omitido",
};

function actorClass(actor: string) {
  if (actor === "Persona") return "actor-person";
  if (actor.startsWith("Agente")) return "actor-agent";
  return "actor-code";
}

/** One step of the pipeline: number, title, who does it, status, what we do,
 *  and below that whatever the step produced (children). */
export function StepCard({
  n,
  step,
  subtitle,
  children,
}: {
  n: number;
  step: Step;
  subtitle?: string;
  children?: ReactNode;
}) {
  return (
    <div className={`step step-${step.status}`}>
      <div className="step-num">{n}</div>
      <div className="step-card">
        <div className="step-head">
          <span className="step-title">{step.title}</span>
          {subtitle && <span className="muted small">{subtitle}</span>}
          <span className="spacer" />
          <span className={`badge ${actorClass(step.actor)}`}>{step.actor}</span>
          <span className={`pill pill-${step.status}`}>{STATUS_LABEL[step.status]}</span>
        </div>
        <p className="what">{step.description}</p>
        {step.error && <div className="alert">{step.error}</div>}
        <div className="step-result">{children}</div>
      </div>
    </div>
  );
}
