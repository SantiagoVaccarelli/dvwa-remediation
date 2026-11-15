"""The GitHub REST calls we need: read the fork, create a branch, commit one
file and open a PR. Nothing here merges — a person merges on GitHub."""

import base64
import io
import tarfile
from pathlib import Path

import httpx

from api.config import settings

API = "https://api.github.com"
UPSTREAM = "digininja/DVWA"  # the original repo: we only ever write to your fork


class GitHubError(RuntimeError):
    pass


def _client() -> httpx.Client:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return httpx.Client(base_url=API, headers=headers, timeout=60, follow_redirects=True)


def _repo(path: str) -> str:
    return f"/repos/{settings.github_repo}{path}"


def _check(resp: httpx.Response, what: str) -> httpx.Response:
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("message", "")
        except ValueError:
            detail = resp.text[:200]
        raise GitHubError(f"No se pudo {what}: HTTP {resp.status_code} {detail}")
    return resp


def _can_write() -> None:
    if not settings.github_token:
        raise GitHubError("Falta GITHUB_TOKEN en .env: hace falta para crear la rama y el PR.")
    if settings.github_repo.lower() == UPSTREAM.lower():
        raise GitHubError("GITHUB_REPO apunta al DVWA original; configurá tu fork.")


# --- read -------------------------------------------------------------------

def download_repo(dest: Path) -> dict:
    """Download the base branch as a tarball and extract it into ``dest``."""
    branch = settings.github_base_branch
    with _client() as gh:
        sha = _check(gh.get(_repo(f"/commits/{branch}")), f"leer la rama {branch}").json()["sha"]
        tarball = _check(gh.get(_repo(f"/tarball/{sha}")), "descargar el repo").content

    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as tar:
        # The archive is untrusted: the "data" filter rejects absolute paths,
        # "../" entries and links that point outside dest.
        tar.extractall(dest, filter="data")
    root = next(dest.iterdir())  # GitHub wraps everything in "<owner>-<repo>-<sha>/"
    return {"repo": settings.github_repo, "branch": branch, "sha": sha, "dir": str(root)}


# --- write (branch, commit, PR) ----------------------------------------------

def create_branch(name: str) -> None:
    _can_write()
    with _client() as gh:
        base = _check(gh.get(_repo(f"/git/ref/heads/{settings.github_base_branch}")),
                      "leer la rama base").json()["object"]["sha"]
        _check(gh.post(_repo("/git/refs"), json={"ref": f"refs/heads/{name}", "sha": base}),
               f"crear la rama {name}")


def commit_file(branch: str, path: str, content: str, message: str) -> str:
    """Replace one file on ``branch`` with ``content``; returns the commit sha."""
    _can_write()
    with _client() as gh:
        current = _check(gh.get(_repo(f"/contents/{path}"), params={"ref": branch}),
                         f"leer {path}").json()["sha"]
        resp = _check(gh.put(_repo(f"/contents/{path}"), json={
            "message": message,
            "branch": branch,
            "sha": current,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        }), f"commitear {path}")
    return resp.json()["commit"]["sha"]


def open_pr(branch: str, title: str, body: str) -> dict:
    """Open a PR inside the fork (head = branch, base = the fork's base branch)."""
    _can_write()
    with _client() as gh:
        pr = _check(gh.post(_repo("/pulls"), json={
            "title": title,
            "head": branch,
            "base": settings.github_base_branch,
            "body": body,
        }), "abrir el PR").json()
        # Best effort: forks come with Issues disabled, which can block labels.
        gh.post(_repo(f"/issues/{pr['number']}/labels"), json={"labels": ["ai-proposed"]})
    return {"number": pr["number"], "url": pr["html_url"]}
