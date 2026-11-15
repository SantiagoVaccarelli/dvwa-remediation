"""The use case, top to bottom.

Stage 1, once per run:        read repo → detect → triage each finding → Approval 1
Stage 2, per chosen finding:  fix → review → re-scan → Approval 2 → open the PR

Every step is a ``Step`` that the UI renders. The two human steps pause the
pipeline in ``wait_for_human`` until the API calls ``decide``.
"""

import asyncio
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, PrivateAttr

from api import agents, github, scanner
from api.config import settings

# (id, title, who does it, what we do). The UI shows these texts as they are.
RUN_STEPS = [
    ("read", "Leer el repo", "Código",
     "Descargamos tu fork de GitHub (la rama base) para analizarlo."),
    ("detect", "Detectar", "Código",
     "Semgrep corre nuestras reglas (SQL injection y command injection): busca entrada del "
     "usuario que llega sin protección a una consulta SQL o a un comando del sistema."),
    ("selection", "Aprobación 1: elegir qué corregir", "Persona",
     "Mirás los hallazgos y su triage, y elegís cuáles corregir. El resto se descarta."),
]
FINDING_STEPS = [
    ("triage", "Triage", "Agente",
     "Un agente confirma si el hallazgo es real, explica cómo se explota y qué tan seguro está."),
    ("fix", "Proponer corrección", "Agente",
     "Un agente reescribe el archivo con la corrección mínima. El diff lo calculamos nosotros."),
    ("review", "Revisar", "Agente",
     "Otro agente revisa el diff: seguridad, funcionalidad y alcance. Recomienda, no decide."),
    ("rescan", "Re-escanear", "Código",
     "Corremos Semgrep sobre el archivo corregido: la regla no tiene que aparecer más."),
    ("approval", "Aprobación 2: decidir", "Persona",
     "Aprobás el cambio, pedís cambios con un comentario (vuelve a la corrección) o lo rechazás."),
    ("pr", "Abrir el PR", "Agente + Código",
     "Un agente redacta la descripción; el código crea la rama, el commit y el PR en tu fork."),
]


class Step(BaseModel):
    id: str
    title: str
    actor: str
    description: str
    status: str = "pending"  # pending | running | waiting | done | error | skipped
    result: Any = None
    error: str | None = None


class Finding(BaseModel):
    id: str
    cwe: str
    rule: str
    file: str
    lines: list[int]
    message: str
    snippet: str
    status: str = "detected"  # detected | selected | discarded | pr_open | rejected | error
    attempt: int = 0
    feedback: list[str] = []
    steps: list[Step] = []
    _waiter: asyncio.Future | None = PrivateAttr(default=None)
    _crlf: bool = PrivateAttr(default=False)

    def step(self, step_id: str) -> Step:
        return next(s for s in self.steps if s.id == step_id)


class Run(BaseModel):
    id: str
    repo: str
    scan_path: str
    status: str = "running"  # running | done | error
    error: str | None = None
    steps: list[Step] = []
    findings: list[Finding] = []
    # Stage-2 steps, always pending: lets the UI show the whole pipeline
    # before there are findings.
    finding_steps: list[Step] = []
    _waiter: asyncio.Future | None = PrivateAttr(default=None)
    _repo_dir: str = PrivateAttr(default="")
    _task: asyncio.Task | None = PrivateAttr(default=None)

    def step(self, step_id: str) -> Step:
        return next(s for s in self.steps if s.id == step_id)

    def finding(self, finding_id: str) -> Finding | None:
        return next((f for f in self.findings if f.id == finding_id), None)


RUNS: dict[str, Run] = {}  # in memory: a backend restart forgets them


def new_run(scan_path: str) -> Run:
    run = Run(id=uuid.uuid4().hex[:8], repo=settings.github_repo, scan_path=scan_path,
              steps=_make_steps(RUN_STEPS), finding_steps=_make_steps(FINDING_STEPS))
    RUNS[run.id] = run
    run._task = asyncio.create_task(run_pipeline(run))
    return run


# --- the pipeline ------------------------------------------------------------

async def run_pipeline(run: Run) -> None:
    try:
        repo = await do_step(run.step("read"), github.download_repo, settings.workdir / run.id)
        run._repo_dir = repo["dir"]

        hits = await do_step(run.step("detect"), scanner.scan, run._repo_dir, run.scan_path)
        run.findings = [Finding(id=str(n), steps=_make_steps(FINDING_STEPS), **hit)
                        for n, hit in enumerate(hits, start=1)]

        for f in run.findings:
            await do_step(f.step("triage"), agents.triage, f, read_code(run, f))

        if not run.findings:
            run.step("selection").status = "skipped"
        else:
            chosen = await wait_for_human(run, run.step("selection"))  # Approval 1
            for f in run.findings:
                f.status = "selected" if f.id in chosen["selected_ids"] else "discarded"
            for f in run.findings:
                if f.status == "selected":
                    await remediate(run, f)
        run.status = "done"
    except Exception as exc:
        run.status, run.error = "error", str(exc)


async def remediate(run: Run, f: Finding) -> None:
    code = read_code(run, f)
    try:
        while True:
            f.attempt += 1
            f.step("approval").status = "pending"
            fix = await do_step(f.step("fix"), agents.fix, f, code, f.feedback)
            await do_step(f.step("review"), agents.review, f, code, fix["diff"])
            await do_step(f.step("rescan"), scanner.rescan, fix["new_file_content"], f.rule)

            decision = await wait_for_human(f, f.step("approval"))  # Approval 2
            if decision["action"] == "approve":
                await do_step(f.step("pr"), open_pr, run, f)
                f.status = "pr_open"
                return
            if decision["action"] == "reject":
                f.status = "rejected"
                f.step("pr").status = "skipped"
                return
            f.feedback.append(decision["comment"])  # request_changes: back to the fix
    except Exception:
        f.status = "error"  # the step that failed shows the message


def open_pr(run: Run, f: Finding) -> dict:
    """The agent writes the PR text; the code creates the branch, the commit and the PR."""
    fix = f.step("fix").result
    text = agents.write_pr(f, f.step("triage").result, fix, f.step("review").result,
                           f.step("rescan").result)
    module = _module(f.file)
    branch = f"fix/{f.cwe.lower()}-{module}-{run.id}-{f.id}"
    content = fix["new_file_content"]
    if f._crlf:
        content = content.replace("\n", "\r\n")  # keep the file's original line endings

    github.create_branch(branch)
    github.commit_file(branch, f.file, content, f"fix({module}): {f.cwe} en {f.file}")
    pr = github.open_pr(branch, text["title"], text["body_markdown"])
    return {"branch": branch, "title": text["title"], **pr}


# --- step plumbing -----------------------------------------------------------

async def do_step(step: Step, fn, *args):
    """Run one step: mark it running, run ``fn`` in a thread, keep its result."""
    step.status, step.result, step.error = "running", None, None
    try:
        step.result = await asyncio.to_thread(fn, *args)
    except Exception as exc:
        step.status, step.error = "error", str(exc)
        raise
    step.status = "done"
    return step.result


async def wait_for_human(owner: Run | Finding, step: Step) -> dict:
    """Pause until the API calls ``decide(owner, answer)``."""
    step.status = "waiting"
    owner._waiter = asyncio.get_running_loop().create_future()
    answer = await owner._waiter
    owner._waiter = None
    step.status, step.result = "done", answer
    return answer


def decide(owner: Run | Finding, answer: dict) -> bool:
    """Resume a paused pipeline. False if ``owner`` isn't waiting for a decision."""
    if owner._waiter is None or owner._waiter.done():
        return False
    owner._waiter.set_result(answer)
    return True


def read_code(run: Run, f: Finding) -> str:
    """The finding's file with "\\n" line endings (DVWA ships CRLF). We remember
    the original style so the commit can restore it."""
    raw = (Path(run._repo_dir) / f.file).read_bytes().decode("utf-8", errors="replace")
    f._crlf = "\r\n" in raw
    return raw.replace("\r\n", "\n")


def _make_steps(catalog) -> list[Step]:
    return [Step(id=i, title=t, actor=a, description=d) for i, t, a, d in catalog]


def _module(path: str) -> str:
    """vulnerabilities/sqli/source/medium.php → sqli"""
    parts = Path(path).parts
    return parts[1] if len(parts) > 2 and parts[0] == "vulnerabilities" else Path(path).stem
