# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
guard_secrets.py - Hook PreToolUse anti-vazamento de segredos para o Startuzeiro.

Contrato Antigravity (protojson / camelCase):
- Lê JSON do stdin com `toolCall.name`, `toolCall.args.CommandLine`, `cwd`.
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
    ("Google AQ API key", re.compile(r"AQ\.Ab[A-Za-z0-9_-]{20,}")),
    ("Google AIza API key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("GitHub PAT", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{15,}")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

GIT_WRITE_RE = re.compile(r"\bgit\s+(add|commit|push)\b", re.IGNORECASE)
ENV_STAGE_RE = re.compile(r"\bgit\s+add\s+.*(?<!example)(?<!\.example)(^|[\s/\\])\.env(\s|$|['\"])", re.IGNORECASE)


def find_secret_in_text(text: str) -> str | None:
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return label
    return None


def check_staged_git(cwd: str) -> str | None:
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

        diff = subprocess.run(
            ["git", "diff", "--cached", "-U0"],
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
                return f"Padrão de segredo ({hit}) detectado no diff staged."
    except Exception:
        pass
    return None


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
    cmd = str(args.get("CommandLine") or "")
    cwd = str(data.get("cwd") or ".")

    if tool_name != "run_command" or not cmd:
        respond("allow")

    # 1. Bloqueia segredos literais colados no comando
    hit = find_secret_in_text(cmd)
    if hit:
        respond("deny", f"Bloqueado pelo guard_secrets: padrão '{hit}' detectado no comando.")

    # 2. Bloqueia tentativa direta de `git add .env`
    if ENV_STAGE_RE.search(cmd):
        respond("deny", "Bloqueado pelo guard_secrets: não adicione '.env' ao staging do Git.")

    # 3. Em git commit/push, inspeciona arquivos e linhas staged
    if GIT_WRITE_RE.search(cmd) and re.search(r"\bgit\s+(commit|push)\b", cmd, re.IGNORECASE):
        reason = check_staged_git(cwd)
        if reason:
            respond("deny", f"Bloqueado pelo guard_secrets: {reason}")

    respond("allow")


if __name__ == "__main__":
    main()
