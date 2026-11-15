"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API, Health, RunSummary, getHealth, listRuns, startRun } from "@/lib/api";

// What we can scan with the current rules (rules/*.yaml).
const PRESETS = [
  { path: "vulnerabilities/sqli/source/medium.php", label: "SQL Injection (CWE-89) · sqli/medium.php" },
  { path: "vulnerabilities/exec/source/medium.php", label: "Command Injection (CWE-78) · exec/medium.php" },
  { path: "vulnerabilities/exec", label: "Command Injection · todo el módulo exec (low, medium, high)" },
];

export default function Home() {
  const router = useRouter();
  const [health, setHealth] = useState<Health | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [scanPath, setScanPath] = useState("");
  const [customPath, setCustomPath] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getHealth()
      .then((h) => {
        setHealth(h);
        setScanPath(h.default_scan_path);
      })
      .catch(() => setError(`No se pudo contactar al backend en ${API}.`));
    listRuns().then(setRuns).catch(() => {});
  }, []);

  async function start() {
    setStarting(true);
    setError(null);
    try {
      const { id } = await startRun(scanPath);
      router.push(`/runs/${id}`);
    } catch (e: any) {
      setError(e.message);
      setStarting(false);
    }
  }

  return (
    <main className="container">
      <section className="panel">
        <h1>Nueva corrida</h1>
        <p className="muted">
          Leemos tu fork de DVWA desde GitHub, detectamos vulnerabilidades, un agente propone la
          corrección y, si la aprobás, abrimos el PR. Vos decidís en los dos puntos críticos.
        </p>

        {health && (
          <ul className="config">
            <li>
              Repo:{" "}
              {health.github_repo ? (
                <b>
                  {health.github_repo} @ {health.github_base_branch}
                </b>
              ) : (
                <span className="fail">falta GITHUB_REPO en .env</span>
              )}
            </li>
            <li>
              OpenAI: {health.openai_key ? "✅ key configurada" : <span className="fail">falta OPENAI_API_KEY en .env</span>}
            </li>
            <li>
              GitHub token:{" "}
              {health.github_token ? (
                "✅ configurado"
              ) : (
                <span className="warn">falta GITHUB_TOKEN: podés analizar y corregir, pero no abrir el PR</span>
              )}
            </li>
          </ul>
        )}

        <label className="small muted" htmlFor="scan-preset">
          Qué escanear
        </label>
        <select
          id="scan-preset"
          value={customPath ? "" : scanPath}
          onChange={(e) => {
            setCustomPath(!e.target.value);
            if (e.target.value) setScanPath(e.target.value);
          }}
        >
          {PRESETS.map((p) => (
            <option key={p.path} value={p.path}>
              {p.label}
            </option>
          ))}
          <option value="">Otra ruta…</option>
        </select>
        {customPath && (
          <input
            type="text"
            value={scanPath}
            onChange={(e) => setScanPath(e.target.value)}
            placeholder="Ruta dentro del repo: un archivo o una carpeta"
          />
        )}
        <div className="buttons">
          <button className="btn-primary" onClick={start} disabled={starting || !health}>
            {starting ? "Iniciando…" : "Iniciar corrida"}
          </button>
        </div>
        {error && <div className="alert">{error}</div>}
      </section>

      <section className="panel">
        <h2>Corridas</h2>
        {runs.length === 0 && <p className="muted small">Todavía no hay corridas (se borran al reiniciar el backend).</p>}
        {runs.map((r) => (
          <a key={r.id} className="run-link" href={`/runs/${r.id}`}>
            <code>{r.id}</code> <span className="pill">{r.status}</span>{" "}
            <span className="muted small">
              {r.repo} · {r.scan_path} · {r.findings} hallazgo(s)
            </span>
          </a>
        ))}
      </section>
    </main>
  );
}
