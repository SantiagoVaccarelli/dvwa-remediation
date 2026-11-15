export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type StepStatus = "pending" | "running" | "waiting" | "done" | "error" | "skipped";

export type Step = {
  id: string;
  title: string;
  actor: string; // "Código" | "Agente" | "Persona" | "Agente + Código"
  description: string; // what we do in this step, in one sentence
  status: StepStatus;
  result: any;
  error: string | null;
};

export type Finding = {
  id: string;
  cwe: string;
  rule: string;
  file: string;
  lines: number[];
  message: string;
  snippet: string;
  status: "detected" | "selected" | "discarded" | "pr_open" | "rejected" | "error";
  attempt: number;
  feedback: string[];
  steps: Step[];
};

export type Run = {
  id: string;
  repo: string;
  scan_path: string;
  status: "running" | "done" | "error";
  error: string | null;
  steps: Step[];
  findings: Finding[];
  finding_steps: Step[]; // stage-2 template, to show the whole pipeline before there are findings
};

export type Health = {
  openai_key: boolean;
  github_repo: string;
  github_base_branch: string;
  github_token: boolean;
  default_scan_path: string;
};

export type RunSummary = { id: string; repo: string; scan_path: string; status: string; findings: number };

export type Action = "approve" | "request_changes" | "reject";

async function call<T>(path: string, body?: unknown): Promise<T> {
  const init: RequestInit =
    body === undefined
      ? { cache: "no-store" }
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(`${API}${path}`, init);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || res.statusText);
  return data as T;
}

export const getHealth = () => call<Health>("/health");
export const listRuns = () => call<RunSummary[]>("/runs");
export const getRun = (id: string) => call<Run>(`/runs/${id}`);
export const startRun = (scan_path: string) => call<{ id: string }>("/runs", { scan_path });
export const sendSelection = (runId: string, selected_ids: string[]) =>
  call(`/runs/${runId}/selection`, { selected_ids });
export const sendDecision = (runId: string, findingId: string, action: Action, comment: string) =>
  call(`/runs/${runId}/findings/${findingId}/decision`, { action, comment });

export const stepOf = (owner: { steps: Step[] }, id: string) => owner.steps.find((s) => s.id === id)!;
