"""Detection with Semgrep: deterministic code, no LLM."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from api.config import settings

# DVWA's reference solution: never reported, so it never reaches the LLM.
EXCLUDED = {"impossible.php"}


def scan(repo_dir: str, scan_path: str) -> list[dict]:
    """Run our rules over ``repo_dir/scan_path``.

    One hit per (rule, file): the fix agent rewrites the whole file, so two
    hits in the same file are fixed together (and would otherwise produce two
    PRs editing the same file)."""
    hits: dict[tuple, dict] = {}
    for r in _semgrep(Path(repo_dir) / scan_path):
        path = Path(r["path"])
        if path.name in EXCLUDED:
            continue
        rule = r["check_id"].split(".")[-1]
        file = path.relative_to(repo_dir).as_posix()
        line = r["start"]["line"]
        if (rule, file) in hits:
            hits[(rule, file)]["lines"].append(line)
            continue
        hits[(rule, file)] = {
            "rule": rule,
            "cwe": _cwe(r),
            "file": file,
            "lines": [line],
            "message": r["extra"]["message"].strip(),
            "snippet": _lines_around(path, line),
        }
    return list(hits.values())


def rescan(new_code: str, rule: str) -> dict:
    """Scan the corrected code: the rule that found the bug must not fire anymore."""
    with tempfile.TemporaryDirectory() as tmp:
        patched = Path(tmp) / "patched.php"
        patched.write_text(new_code, encoding="utf-8")
        remaining = [r["check_id"].split(".")[-1] for r in _semgrep(patched)]
        php_lint = _php_lint(patched)
    return {"cleared": rule not in remaining, "remaining": remaining, "php_lint": php_lint}


def _semgrep(target: Path) -> list[dict]:
    cmd = [_semgrep_bin(), "scan", "--json", "--quiet", "--metrics=off",
           "--disable-version-check", "--config", str(settings.rules_dir), str(target)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if not out.stdout.strip():
        raise RuntimeError(f"Semgrep falló: {out.stderr[-500:]}")
    return json.loads(out.stdout)["results"]


def _semgrep_bin() -> str:
    """Prefer the semgrep installed next to this Python (the venv)."""
    venv_bin = Path(sys.executable).with_name("semgrep")
    return str(venv_bin) if venv_bin.exists() else (shutil.which("semgrep") or "semgrep")


def _cwe(result: dict) -> str:
    m = re.search(r"CWE-\d+", str(result["extra"].get("metadata", {}).get("cwe", "")))
    return m.group(0) if m else "?"


def _lines_around(path: Path, line: int, context: int = 1) -> str:
    # Semgrep OSS hides the matched code ("requires login"), so read it ourselves.
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[max(0, line - 1 - context): line + context])


def _php_lint(path: Path) -> str:
    php = shutil.which("php")
    if not php:
        return "omitido (php no está instalado)"
    out = subprocess.run([php, "-l", str(path)], capture_output=True, text=True)
    return "ok" if out.returncode == 0 else out.stdout.strip() or out.stderr.strip()
