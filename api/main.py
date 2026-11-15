"""HTTP API for the UI: start a run, read it, and send the two human decisions.

The endpoints are ``async def`` on purpose: resuming a paused pipeline
(``pipeline.decide``) has to happen on the event loop, not in a worker thread.
"""

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api import pipeline
from api.config import settings

app = FastAPI(title="triage-dvwa")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",  # the UI in dev, on any port
    allow_methods=["*"],
    allow_headers=["*"],
)


class StartRun(BaseModel):
    scan_path: str = ""


class Selection(BaseModel):
    selected_ids: list[str]


class Decision(BaseModel):
    action: Literal["approve", "request_changes", "reject"]
    comment: str = ""


@app.get("/health")
async def health():
    return {
        "openai_key": bool(settings.openai_api_key),
        "github_repo": settings.github_repo,
        "github_base_branch": settings.github_base_branch,
        "github_token": bool(settings.github_token),
        "default_scan_path": settings.default_scan_path,
    }


@app.post("/runs")
async def start_run(body: StartRun):
    if not settings.openai_api_key:
        raise HTTPException(400, "Falta OPENAI_API_KEY en .env.")
    if not settings.github_repo:
        raise HTTPException(400, "Falta GITHUB_REPO en .env (tu fork, por ejemplo usuario/DVWA).")
    run = pipeline.new_run(body.scan_path.strip() or settings.default_scan_path)
    return {"id": run.id}


@app.get("/runs")
async def list_runs():
    return [
        {"id": r.id, "repo": r.repo, "scan_path": r.scan_path, "status": r.status,
         "findings": len(r.findings)}
        for r in reversed(pipeline.RUNS.values())
    ]


@app.get("/runs/{run_id}")
async def get_run(run_id: str):
    return _get_run(run_id)


@app.post("/runs/{run_id}/selection")
async def select_findings(run_id: str, body: Selection):
    run = _get_run(run_id)
    if not pipeline.decide(run, {"selected_ids": body.selected_ids}):
        raise HTTPException(409, "La corrida no está esperando la selección.")
    return {"ok": True}


@app.post("/runs/{run_id}/findings/{finding_id}/decision")
async def decide_finding(run_id: str, finding_id: str, body: Decision):
    finding = _get_run(run_id).finding(finding_id)
    if finding is None:
        raise HTTPException(404, "No existe ese hallazgo.")
    if body.action == "approve" and not (finding.step("rescan").result or {}).get("cleared"):
        raise HTTPException(409, "No se puede aprobar: el re-escaneo todavía encuentra la vulnerabilidad.")
    if body.action == "request_changes" and not body.comment.strip():
        raise HTTPException(400, "Para pedir cambios hace falta un comentario.")
    if not pipeline.decide(finding, {"action": body.action, "comment": body.comment.strip()}):
        raise HTTPException(409, "Ese hallazgo no está esperando una decisión.")
    return {"ok": True}


def _get_run(run_id: str) -> pipeline.Run:
    run = pipeline.RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "No existe esa corrida.")
    return run
