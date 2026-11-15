"use client";

import { useCallback, useEffect, useState } from "react";
import { Run, Step, getRun, stepOf } from "@/lib/api";
import { StepCard } from "@/components/StepCard";
import { DecisionForm, SelectionForm } from "@/components/forms";
import {
  DecisionResult,
  DetectResult,
  FixResult,
  PrResult,
  ReadResult,
  RescanResult,
  ReviewResult,
  SelectionResult,
  TriageResult,
} from "@/components/results";

const RUN_STATUS: Record<Run["status"], string> = {
  running: "en curso",
  done: "terminada",
  error: "con error",
};

export default function RunPage({ params }: { params: { id: string } }) {
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    getRun(params.id).then(setRun).catch((e) => setError(e.message));
  }, [params.id]);

  // Poll once a second while the run is in progress.
  useEffect(() => {
    refresh();
    if (run && run.status !== "running") return;
    const timer = setInterval(refresh, 1000);
    return () => clearInterval(timer);
  }, [refresh, run?.status]);

  if (error) return <main className="container"><div className="alert">{error}</div></main>;
  if (!run) return <main className="container"><p className="muted">Cargando…</p></main>;

  const detectDone = stepOf(run, "detect").status === "done";
  const selectionDone = stepOf(run, "selection").status === "done";
  const chosen = run.findings.filter((f) => f.status !== "detected" && f.status !== "discarded");
  const discarded = run.findings.filter((f) => f.status === "discarded");
  const template = (id: string): Step => stepOf({ steps: run.finding_steps }, id);

  return (
    <main className="container">
      <header className="run-head">
        <h1>
          Corrida <code>{run.id}</code>
        </h1>
        <p className="muted">
          {run.repo} · <code>{run.scan_path}</code> · {RUN_STATUS[run.status]}
        </p>
        {run.error && <div className="alert">{run.error}</div>}
      </header>

      <section className="stage">
        <h2>Etapa 1 · Análisis del repo</h2>
        <div className="stepper">
          <StepCard n={1} step={stepOf(run, "read")}>
            <ReadResult result={stepOf(run, "read").result} />
          </StepCard>
          <StepCard n={2} step={stepOf(run, "detect")}>
            <DetectResult result={stepOf(run, "detect").result} />
          </StepCard>
          {run.findings.length > 0 ? (
            run.findings.map((f) => (
              <StepCard key={f.id} n={3} step={stepOf(f, "triage")} subtitle={`#${f.id} ${f.cwe} · ${f.file}`}>
                <TriageResult result={stepOf(f, "triage").result} />
              </StepCard>
            ))
          ) : (
            <StepCard n={3} step={{ ...template("triage"), status: detectDone ? "skipped" : "pending" }} />
          )}
          <StepCard n={4} step={stepOf(run, "selection")}>
            {stepOf(run, "selection").status === "waiting" ? (
              <SelectionForm run={run} onSent={refresh} />
            ) : (
              <SelectionResult run={run} />
            )}
          </StepCard>
        </div>
      </section>

      {chosen.length === 0 ? (
        <section className="stage stage-dim">
          <h2>
            Etapa 2 · Remediación <span className="muted small">(se repite por cada hallazgo que elijas)</span>
          </h2>
          <div className="stepper">
            {["fix", "review", "rescan", "approval", "pr"].map((id, i) => (
              <StepCard
                key={id}
                n={5 + i}
                step={{ ...template(id), status: selectionDone ? "skipped" : "pending" }}
              />
            ))}
          </div>
        </section>
      ) : (
        chosen.map((f) => (
          <section key={f.id} className="stage">
            <h2>
              Etapa 2 · Remediación de {f.cwe} en <code>{f.file}</code>{" "}
              {f.attempt > 1 && <span className="chip">intento {f.attempt}</span>}
            </h2>
            <div className="stepper">
              <StepCard n={5} step={stepOf(f, "fix")}>
                <FixResult finding={f} result={stepOf(f, "fix").result} />
              </StepCard>
              <StepCard n={6} step={stepOf(f, "review")}>
                <ReviewResult result={stepOf(f, "review").result} />
              </StepCard>
              <StepCard n={7} step={stepOf(f, "rescan")}>
                <RescanResult result={stepOf(f, "rescan").result} />
              </StepCard>
              <StepCard n={8} step={stepOf(f, "approval")}>
                {stepOf(f, "approval").status === "waiting" ? (
                  <DecisionForm run={run} finding={f} onSent={refresh} />
                ) : (
                  <DecisionResult result={stepOf(f, "approval").result} />
                )}
              </StepCard>
              <StepCard n={9} step={stepOf(f, "pr")}>
                <PrResult result={stepOf(f, "pr").result} />
              </StepCard>
            </div>
          </section>
        ))
      )}

      {discarded.length > 0 && (
        <p className="muted small">
          Descartados en la Aprobación 1: {discarded.map((f) => `#${f.id} ${f.file}`).join(", ")}.
        </p>
      )}
    </main>
  );
}
