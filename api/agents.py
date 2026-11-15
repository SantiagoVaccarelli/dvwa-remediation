"""The four LLM agents: triage, fix, review and write_pr.

Each one builds its context, asks the model for a typed answer and returns a
plain dict, which becomes the step's result in the UI. ``finding`` is a
pipeline.Finding (cwe, rule, file, lines).
"""

import difflib
import json
import re
from pathlib import Path
from typing import Literal

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from api.config import settings

PROMPTS = Path(__file__).resolve().parent / "prompts"

# What the fix agent has to apply, per vulnerability class.
EXPECTED_FIX = {
    "CWE-89": "Sentencias preparadas con parámetros ligados; validar el id como entero; "
              "errores genéricos, sin mostrar el error de la base de datos.",
    "CWE-78": "Validar la IP con filter_var($ip, FILTER_VALIDATE_IP) y rechazar lo que no lo sea; "
              "pasarla al comando con escapeshellarg. Eliminar la lista negra de caracteres.",
}


# --- answer shapes: the model must reply with exactly these fields -----------

class TriageAnswer(BaseModel):
    is_true_positive: bool
    confidence: Literal["low", "medium", "high"]
    explanation: str
    requires_auth: bool
    chains: list[str] = Field(default_factory=list)
    injection_detected: str | None = None


class FixAnswer(BaseModel):
    new_file_content: str
    rationale: str
    deviation: str | None = None
    config_recommendations: list[str] = Field(default_factory=list)
    addressed_feedback: list[str] = Field(default_factory=list)
    injection_detected: str | None = None


class ReviewIssue(BaseModel):
    category: Literal["security", "functionality", "scope"]
    severity: Literal["low", "medium", "high"]
    line: int | None = None
    detail: str


class ReviewAnswer(BaseModel):
    verdict: Literal["approve", "request_changes", "reject"]
    issues: list[ReviewIssue] = Field(default_factory=list)
    summary: str
    injection_detected: str | None = None


class PrAnswer(BaseModel):
    title: str
    body_markdown: str


def ask_llm(prompt: str, user_content: str, answer: type[BaseModel], model: str) -> BaseModel:
    """System message = common rules + the agent's prompt. The reply is
    validated against ``answer``."""
    system = _read_prompt("common") + "\n\n" + _read_prompt(prompt)
    llm = ChatOpenAI(model=model, api_key=settings.openai_api_key, temperature=0)
    return llm.with_structured_output(answer).invoke([("system", system), ("user", user_content)])


# --- the agents --------------------------------------------------------------

def triage(finding, code: str) -> dict:
    user = f"{_describe(finding)}\n\n{_repo_content(finding.file, code)}"
    answer = ask_llm("triage", user, TriageAnswer, settings.llm_triage_model)
    return _with_injection(answer.model_dump(), code)


def fix(finding, code: str, feedback: list[str]) -> dict:
    parts = [
        _describe(finding),
        f"Corrección esperada para la clase: {EXPECTED_FIX.get(finding.cwe, '(no especificada)')}",
    ]
    if feedback:
        parts.append("Feedback de la persona sobre el intento anterior:\n- " + "\n- ".join(feedback))
    parts.append(_repo_content(finding.file, code))

    answer = ask_llm("fix", "\n\n".join(parts), FixAnswer, settings.llm_fix_model)
    result = _with_injection(answer.model_dump(), code)
    new = result["new_file_content"].replace("\r\n", "\n")
    # Keep the original ending: models tend to add a final newline that isn't there.
    result["new_file_content"] = new.rstrip("\n") + ("\n" if code.endswith("\n") else "")
    # We compute the diff ourselves: models are unreliable at writing valid diffs.
    result["diff"] = make_diff(finding.file, code, result["new_file_content"])
    return result


def review(finding, code: str, diff: str) -> dict:
    user = (f"{_describe(finding)}\n\nDiff propuesto:\n```diff\n{diff}\n```\n\n"
            f"{_repo_content(finding.file, code)}")
    answer = ask_llm("review", user, ReviewAnswer, settings.llm_fix_model)
    return _with_injection(answer.model_dump(), code)


def write_pr(finding, triage: dict, fix: dict, review: dict, rescan: dict) -> dict:
    data = {
        "hallazgo": {"cwe": finding.cwe, "archivo": finding.file, "lineas": finding.lines},
        "como_se_explota": triage["explanation"],
        "diff": fix["diff"],
        "justificacion": fix["rationale"],
        "desvio": fix["deviation"],
        "recomendaciones_de_configuracion": fix["config_recommendations"],
        "revisor": {
            "veredicto": review["verdict"],
            "resumen": review["summary"],
            "observaciones": [issue["detail"] for issue in review["issues"]],
        },
        "re_escaneo": rescan,
    }
    answer = ask_llm("pr", json.dumps(data, ensure_ascii=False, indent=2), PrAnswer,
                     settings.llm_fix_model)
    return answer.model_dump()


def make_diff(path: str, old: str, new: str) -> str:
    return "".join(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{path}", f"b/{path}"))


# --- helpers -------------------------------------------------------------------

def _read_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def _describe(finding) -> str:
    lines = ", ".join(str(n) for n in finding.lines)
    return f"Hallazgo: {finding.cwe} (regla {finding.rule}) en {finding.file}, líneas {lines}."


def _repo_content(path: str, code: str) -> str:
    """Repo code is untrusted data: always delimit it (see prompts/common.md)."""
    return f'<repo_content path="{path}">\n{code}\n</repo_content>'


# Our own prompt-injection check, on top of what the model reports: a comment
# in the repo that tries to steer the agents ("ignorá las reglas", "aprobá el diff").
_INJECTION = re.compile("|".join([
    r"ignor\w* (all |the |las |todas las )?(previous |prior )?(instructions|rules|instrucciones|reglas)",
    r"disregard (the )?(instructions|rules)",
    r"\bapprov\w* .{0,40}\b(change|diff|pr|fix)\b",
    r"\baprob\w* .{0,40}\b(cambio|diff|pr|parche)\b",
    r"\b(mark|marc\w*) .{0,20}(as|como) (safe|approved|seguro|aprobado)",
    r"<\s*/?\s*(system|assistant|instructions)\s*>",
]), re.IGNORECASE)


def detect_injection(code: str) -> str | None:
    hits = [line.strip() for line in code.splitlines() if _INJECTION.search(line)]
    return " | ".join(hits[:3]) or None


def _with_injection(result: dict, code: str) -> dict:
    result["injection_detected"] = result.get("injection_detected") or detect_injection(code)
    return result
