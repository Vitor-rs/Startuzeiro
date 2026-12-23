# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
guard_secrets.py - Hook PreToolUse anti-vazamento de segredos para o Startuzeiro.

Contrato Antigravity (protojson / camelCase):
- Lê JSON do stdin com `toolCall.name`, `toolCall.args`, `cwd`.
- Retorna exit 0 + JSON em stdout:
    {"decision": "allow"}
  ou:
    {"decision": "deny", "reason": "..."}
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

SECRET_PATTERNS = [
    ("Firecrawl key", re.compile(r"fc-[A-Za-z0-9]{20,}")),
    ("Secret sk_ token", re.compile(r"sk_[A-Za-z0-9_-]{15,}")),
    ("Secret sk- token", re.compile(r"sk-[A-Za-z0-9_-]{20,}")),
    ("Hugging Face token", re.compile(r"hf_[A-Za-z0-9]{20,}")),
    ("Google AQ API key", re.compile(r"AQ\.Ab[A-Za-z0-9_-]{20,}")),
    ("Google AIza API key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("GitHub PAT", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("Apify API token", re.compile(r"apify_api_[A-Za-z0-9]{20,}")),
    ("Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{15,}")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "Inline API key assignment",
        re.compile(
            r"(?:BRIGHTDATA|GEMINI|EXA|HUNTER|APOLLO|CLAY|APIFY|ASSEMBLYAI|SEMRUSH|BIGDATA|DATAFORSEO|GITHUB)_(?:API_KEY|TOKEN)\s*=\s*['\"]?(?!sua_|seu_|your_|<)[A-Za-z0-9_.-]{16,}",
            re.IGNORECASE,
        ),
    ),
]

GIT_C_RE = re.compile(r"\bgit\s+-C\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))", re.IGNORECASE)
GIT_WRITE_RE = re.compile(r"\bgit(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))?\s+(commit|push)\b", re.IGNORECASE)
GIT_COMMIT_ALL_RE = re.compile(
    r"\bgit(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))?\s+commit\b.*(?:\s-[A-Za-z]*a[A-Za-z]*(?:\s|$)|\s--all\b)",
    re.IGNORECASE,
)
ENV_STAGE_RE = re.compile(
    r"\bgit(?:\s+-C\s+\S+)?\s+(?:add|stage)\b.*?(?:[\s'\"/\\])\.env(?:\.(?!example\b)[A-Za-z0-9_.-]+)?(?:[\s'\"]|$)",
    re.IGNORECASE,
)


def find_secret_in_text(text: str) -> str | None:
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return label
    return None


def resolve_git_cwd(cmd: str, default_cwd: str) -> str:
    m = GIT_C_RE.search(cmd)
    if not m:
        return default_cwd
    candidate = m.group(1) or m.group(2) or m.group(3)
    if not candidate:
        return default_cwd
    p = Path(candidate)
    if p.is_absolute():
        return str(p)
    return str(Path(default_cwd) / p)


def _scan_git_diff(cwd: str, args: list[str], label_prefix: str) -> str | None:
    diff = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
    )
    if diff.returncode == 0:
        added_lines = "\n".join(
            ln[1:] for ln in diff.stdout.splitlines() if ln.startswith("+") and not ln.startswith("+++")
        )
        hit = find_secret_in_text(added_lines)
        if hit:
            return f"Padrão de segredo ({hit}) detectado {label_prefix}."
    return None


def check_git_changes(cwd: str, include_tracked_unstaged: bool = False) -> str | None:
    try:
        names = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if names.returncode == 0:
            for line in names.stdout.splitlines():
                fname = Path(line.strip()).name
                if fname == ".env" or (fname.startswith(".env.") and fname != ".env.example"):
                    return f"Arquivo sensível staged no Git: {line.strip()}"

        hit = _scan_git_diff(cwd, ["diff", "--cached", "-U0"], "no diff staged")
        if hit:
            return hit

        if include_tracked_unstaged:
            hit_wt = _scan_git_diff(cwd, ["diff", "-U0"], "nas alterações rastreadas (-a/--all)")
            if hit_wt:
                return hit_wt
    except Exception:
        pass
    return None


def extract_file_edit_texts(tool_name: str, args: dict) -> tuple[str, list[str]]:
    target_path = str(args.get("Path") or "")
    texts: list[str] = []
    if tool_name == "write_file":
        if "Content" in args and args["Content"] is not None:
            texts.append(str(args["Content"]))
    elif tool_name == "edit_file":
        if "Replacement" in args and args["Replacement"] is not None:
            texts.append(str(args["Replacement"]))
        edits = args.get("Edits")
        if isinstance(edits, list):
            for ed in edits:
                if isinstance(ed, dict) and ed.get("Replacement") is not None:
                    texts.append(str(ed["Replacement"]))
    return target_path, texts


def respond(decision: str, reason: str = "") -> None:
    payload: dict[str, str] = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.exit(0)


def main() -> None:
    raw = sys.stdin.read()
    if not raw.strip():
        respond("allow")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        respond("allow")

    tool_call = data.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    cwd = str(data.get("cwd") or ".")

    # Protege write_file / edit_file fora do .env local
    if tool_name in ("write_file", "edit_file"):
        target_path, texts = extract_file_edit_texts(tool_name, args)
        if Path(target_path).name == ".env":
            respond("allow")
        for text in texts:
            hit = find_secret_in_text(text)
            if hit:
                respond(
                    "deny",
                    f"Bloqueado pelo guard_secrets: padrão '{hit}' detectado ao editar '{target_path}'.",
                )
        respond("allow")

    if tool_name != "run_command":
        respond("allow")

    cmd = str(args.get("CommandLine") or "")
    if not cmd:
        respond("allow")

    # 1. Bloqueia segredos literais colados no comando
    hit = find_secret_in_text(cmd)
    if hit:
        respond("deny", f"Bloqueado pelo guard_secrets: padrão '{hit}' detectado no comando.")

    # 2. Bloqueia tentativa direta de `git add .env` / `git stage .env`
    if ENV_STAGE_RE.search(cmd):
        respond("deny", "Bloqueado pelo guard_secrets: não adicione '.env' ao staging do Git.")

    # 3. Em git commit/push, inspeciona staged (e tracked unstaged em -a/-am/--all)
    if GIT_WRITE_RE.search(cmd):
        git_cwd = resolve_git_cwd(cmd, cwd)
        include_all = bool(GIT_COMMIT_ALL_RE.search(cmd))
        reason = check_git_changes(git_cwd, include_tracked_unstaged=include_all)
        if reason:
            respond("deny", f"Bloqueado pelo guard_secrets: {reason}")

    respond("allow")


if __name__ == "__main__":
    main()
