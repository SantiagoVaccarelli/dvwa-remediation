"use client";

// The two human decisions: Approval 1 (what to fix) and Approval 2 (the change).
import { useState } from "react";
import { Action, Finding, Run, sendDecision, sendSelection, stepOf } from "@/lib/api";
import { VERDICT } from "@/components/results";

export function SelectionForm({ run, onSent }: { run: Run; onSent: () => void }) {
  // Pre-check what the triage considered real.
  const [chosen, setChosen] = useState<Set<string>>(
    () =>
      new Set(run.findings.filter((f) => stepOf(f, "triage").result?.is_true_positive).map((f) => f.id))
  );
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggle(id: string) {
    const next = new Set(chosen);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setChosen(next);
  }

  async function send() {
    setSending(true);
    setError(null);
    try {
      await sendSelection(run.id, Array.from(chosen));
      onSent();
    } catch (e: any) {
      setError(e.message);
      setSending(false);
    }
  }

  return (
    <div className="form">
      {run.findings.map((f) => {
        const triage = stepOf(f, "triage").result;
        return (
          <label key={f.id} className="check">
            <input type="checkbox" checked={chosen.has(f.id)} onChange={() => toggle(f.id)} />
            <span className="chip">{f.cwe}</span> <code>{f.file}</code>
            {triage && (
              <span className="muted small">
                · {triage.is_true_positive ? "real según el triage" : "falso positivo según el triage"}
              </span>
            )}
          </label>
        );
      })}
      <div className="buttons">
        <button className="btn-primary" disabled={sending} onClick={send}>
          {chosen.size ? `Corregir ${chosen.size} hallazgo(s)` : "Descartar todos"}
        </button>
      </div>
      {error && <div className="alert">{error}</div>}
    </div>
  );
}

export function DecisionForm({ run, finding, onSent }: { run: Run; finding: Finding; onSent: () => void }) {
  const [comment, setComment] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fix = stepOf(finding, "fix").result;
  const review = stepOf(finding, "review").result;
  const rescan = stepOf(finding, "rescan").result;
  const changedLines = fix
    ? fix.diff.split("\n").filter((l: string) => /^[+-]/.test(l) && !/^(\+\+\+|---)/.test(l)).length
    : 0;

  async function send(action: Action) {
    setSending(true);
    setError(null);
    try {
      await sendDecision(run.id, finding.id, action, comment);
      onSent();
    } catch (e: any) {
      setError(e.message);
      setSending(false);
    }
  }

  return (
    <div className="form">
      <ul className="small">
        <li>
          Cambio: {changedLines} líneas en <code>{finding.file}</code>
        </li>
        <li>Revisor: {review ? VERDICT[review.verdict].label.toLowerCase() : "—"}</li>
        <li>Re-escaneo: {rescan?.cleared ? "✅ la regla desapareció" : "❌ la regla sigue"}</li>
      </ul>
      <textarea
        rows={2}
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Comentario. Obligatorio para pedir cambios: el agente lo recibe en el próximo intento."
      />
      <div className="buttons">
        <button className="btn-green" disabled={sending || !rescan?.cleared} onClick={() => send("approve")}>
          Aprobar y abrir el PR
        </button>
        <button className="btn-amber" disabled={sending || !comment.trim()} onClick={() => send("request_changes")}>
          Pedir cambios
        </button>
        <button className="btn-red" disabled={sending} onClick={() => send("reject")}>
          Rechazar
        </button>
      </div>
      {error && <div className="alert">{error}</div>}
    </div>
  );
}
