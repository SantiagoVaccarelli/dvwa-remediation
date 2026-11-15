// What each step shows once it has a result. Every component returns null
// while there is nothing to show yet.
import { Finding, Run, stepOf } from "@/lib/api";

const CONFIDENCE: Record<string, string> = { low: "baja", medium: "media", high: "alta" };
const CATEGORY: Record<string, string> = {
  security: "Seguridad",
  functionality: "Funcionalidad",
  scope: "Alcance",
};
export const VERDICT: Record<string, { label: string; tone: string }> = {
  approve: { label: "Recomienda aprobar", tone: "good" },
  request_changes: { label: "Recomienda pedir cambios", tone: "warn" },
  reject: { label: "Recomienda rechazar", tone: "bad" },
};
const DECISION: Record<string, string> = {
  approve: "Aprobaste el cambio.",
  request_changes: "Pediste cambios.",
  reject: "Rechazaste el cambio.",
};

export function InjectionBanner({ text }: { text?: string | null }) {
  if (!text) return null;
  return (
    <div className="alert">
      ⚠ Posible prompt injection en el código del repo: “{text}”. Lo reportamos y no cambia nada:
      igual decide una persona.
    </div>
  );
}

export function ReadResult({ result }: { result: any }) {
  if (!result) return null;
  return (
    <p>
      <a href={`https://github.com/${result.repo}/tree/${result.sha}`} target="_blank" rel="noreferrer">
        {result.repo}
      </a>{" "}
      · rama <code>{result.branch}</code> · commit <code>{result.sha.slice(0, 7)}</code>
    </p>
  );
}

export function DetectResult({ result }: { result: any[] | null }) {
  if (!result) return null;
  if (result.length === 0) return <p>No se encontraron hallazgos en esa ruta.</p>;
  return (
    <>
      <p>{result.length === 1 ? "1 hallazgo:" : `${result.length} hallazgos:`}</p>
      {result.map((hit) => (
        <div key={hit.file + hit.rule} className="hit">
          <div>
            <span className="chip">{hit.cwe}</span> <code>{hit.file}</code> · línea(s){" "}
            {hit.lines.join(", ")}
          </div>
          <pre className="code">{hit.snippet}</pre>
        </div>
      ))}
    </>
  );
}

export function TriageResult({ result }: { result: any }) {
  if (!result) return null;
  return (
    <>
      <div className="row">
        <span className={`verdict ${result.is_true_positive ? "bad" : "good"}`}>
          {result.is_true_positive ? "Vulnerabilidad real" : "Falso positivo"}
        </span>
        <span className="muted small">
          confianza {CONFIDENCE[result.confidence]} ·{" "}
          {result.requires_auth ? "requiere login" : "no requiere login"}
        </span>
      </div>
      <p>{result.explanation}</p>
      {result.chains?.length > 0 && <p className="small">🔗 {result.chains.join(" · ")}</p>}
      <InjectionBanner text={result.injection_detected} />
    </>
  );
}

export function SelectionResult({ run }: { run: Run }) {
  if (stepOf(run, "selection").status !== "done") return null;
  const chosen = run.findings.filter((f) => f.status !== "discarded");
  if (chosen.length === 0) return <p>No elegiste ningún hallazgo: se descartaron todos.</p>;
  return <p>Elegiste corregir: {chosen.map((f) => `#${f.id} ${f.cwe} en ${f.file}`).join(", ")}.</p>;
}

export function FixResult({ finding, result }: { finding: Finding; result: any }) {
  if (!result) return null;
  return (
    <>
      {finding.attempt > 1 && (
        <div className="note">
          <b>Intento {finding.attempt}.</b> Pediste: “{finding.feedback[finding.feedback.length - 1]}”
          {result.addressed_feedback?.length > 0 && (
            <ul>
              {result.addressed_feedback.map((text: string, i: number) => (
                <li key={i}>{text}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      <p>{result.rationale}</p>
      {result.deviation && (
        <p className="small">
          <b>Se aparta de la corrección esperada:</b> {result.deviation}
        </p>
      )}
      <Diff text={result.diff} />
      {result.config_recommendations?.length > 0 && (
        <div className="small">
          <b>Fuera del código:</b>
          <ul>
            {result.config_recommendations.map((text: string, i: number) => (
              <li key={i}>{text}</li>
            ))}
          </ul>
        </div>
      )}
      <InjectionBanner text={result.injection_detected} />
    </>
  );
}

export function ReviewResult({ result }: { result: any }) {
  if (!result) return null;
  const verdict = VERDICT[result.verdict];
  return (
    <>
      <span className={`verdict ${verdict.tone}`}>{verdict.label}</span>
      <p>{result.summary}</p>
      {result.issues.length > 0 && (
        <ul className="small">
          {result.issues.map((issue: any, i: number) => (
            <li key={i}>
              <b>{CATEGORY[issue.category]}</b> (gravedad {CONFIDENCE[issue.severity]}
              {issue.line ? `, línea ${issue.line}` : ""}): {issue.detail}
            </li>
          ))}
        </ul>
      )}
      <InjectionBanner text={result.injection_detected} />
    </>
  );
}

export function RescanResult({ result }: { result: any }) {
  if (!result) return null;
  return (
    <>
      {result.cleared ? (
        <p className="ok">✅ La regla ya no aparece en el archivo corregido.</p>
      ) : (
        <p className="fail">
          ❌ Semgrep todavía encuentra: {result.remaining.join(", ")}. Así no se puede aprobar.
        </p>
      )}
      <p className="small muted">php -l: {result.php_lint}</p>
    </>
  );
}

export function DecisionResult({ result }: { result: any }) {
  if (!result) return null;
  return (
    <p>
      {DECISION[result.action]}
      {result.comment && <> Comentario: “{result.comment}”</>}
    </p>
  );
}

export function PrResult({ result }: { result: any }) {
  if (!result) return null;
  return (
    <>
      <p>
        Se abrió el{" "}
        <a href={result.url} target="_blank" rel="noreferrer">
          PR #{result.number}
        </a>
        : {result.title}
      </p>
      <p className="small muted">
        Rama <code>{result.branch}</code>. El merge lo hace una persona en GitHub.
      </p>
    </>
  );
}

export function Diff({ text }: { text: string }) {
  return (
    <div className="diff">
      {text.split("\n").map((line, i) => {
        let tone = "";
        if (line.startsWith("+++") || line.startsWith("---")) tone = "meta";
        else if (line.startsWith("@@")) tone = "hunk";
        else if (line.startsWith("+")) tone = "add";
        else if (line.startsWith("-")) tone = "del";
        return (
          <span key={i} className={`ln ${tone}`}>
            {line || " "}
          </span>
        );
      })}
    </div>
  );
}
