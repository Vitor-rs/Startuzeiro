# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
sync_secrets.py - Sincronizador seguro .env <-> Google Cloud Secret Manager.

Projeto GCP padrão: startuzeiro-lab (configurável via --project ou GCP_PROJECT_ID).
NÃO altera a configuração global do gcloud (ex.: datalab).
NUNCA imprime valores de segredos em stdout ou stderr.

Convenção de nomes:
  ENV_KEY <-> startuzeiro-<env-key-em-kebab-case>
  Exemplo: GEMINI_API_KEY <-> startuzeiro-gemini-api-key

Uso:
  uv run scripts/setup/sync_secrets.py status
  uv run scripts/setup/sync_secrets.py list
  uv run scripts/setup/sync_secrets.py pull [--env-file .env] [--dry-run]
  uv run scripts/setup/sync_secrets.py push --key GEMINI_API_KEY [--from-env]
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

DEFAULT_PROJECT = "startuzeiro-lab"
DEFAULT_PREFIX = "startuzeiro-"
REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def find_gcloud() -> str:
    exe = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not exe:
        print("[ERRO] CLI 'gcloud' não encontrada no PATH.", file=sys.stderr)
        sys.exit(1)
    return exe


def run_gcloud(args: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    gcloud = find_gcloud()
    return subprocess.run(
        [gcloud, *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def env_key_to_secret_id(env_key: str, prefix: str = DEFAULT_PREFIX) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", env_key.strip().lower()).strip("-")
    if not clean:
        raise ValueError(f"Chave de ambiente inválida: {env_key!r}")
    return f"{prefix}{clean}"


def secret_id_to_env_key(secret_id: str, prefix: str = DEFAULT_PREFIX) -> str:
    name = secret_id.split("/")[-1]
    if name.startswith(prefix):
        name = name[len(prefix) :]
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").upper()


def parse_env_file(path: Path) -> tuple[list[str], dict[str, str]]:
    if not path.exists():
        return [], {}
    lines = path.read_text(encoding="utf-8").splitlines()
    values: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return lines, values


def update_env_file(path: Path, updates: dict[str, str]) -> None:
    lines, _ = parse_env_file(path)
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        new_lines.append(line)

    missing = [k for k in updates if k not in seen]
    if missing:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.append("# Chaves sincronizadas via Google Cloud Secret Manager")
        for k in missing:
            new_lines.append(f"{k}={updates[k]}")

    content = "\n".join(new_lines) + "\n"
    path.write_text(content, encoding="utf-8")


def list_secrets_json(project: str, prefix: str) -> list[dict]:
    res = run_gcloud(
        [
            "secrets",
            "list",
            f"--project={project}",
            f"--filter=name:{prefix}",
            "--format=json(name,createTime)",
            "--quiet",
        ]
    )
    if res.returncode != 0:
        print(f"[ERRO] Falha ao listar segredos em '{project}': {res.stderr.strip()}", file=sys.stderr)
        sys.exit(res.returncode)
    raw = res.stdout.strip()
    if not raw:
        return []
    items = json.loads(raw)
    return [s for s in items if s.get("name", "").split("/")[-1].startswith(prefix)]


def cmd_status(project: str, prefix: str) -> None:
    find_gcloud()
    acc = run_gcloud(["config", "get-value", "account", "--quiet"])
    active_acc = acc.stdout.strip() or "(não autenticado)"
    active_cfg = run_gcloud(["config", "get-value", "project", "--quiet"]).stdout.strip() or "(nenhum)"

    svc = run_gcloud(
        [
            "services",
            "list",
            f"--project={project}",
            "--enabled",
            "--filter=config.name:secretmanager.googleapis.com",
            "--format=value(config.name)",
            "--quiet",
        ]
    )
    api_enabled = svc.returncode == 0 and "secretmanager.googleapis.com" in svc.stdout

    print(f"Conta gcloud ativa: {active_acc}")
    print(f"Projeto global atual (intocado): {active_cfg}")
    print(f"Projeto Secret Manager alvo: {project}")
    print(f"Prefixo de segredos: {prefix}")
    print(f"API secretmanager.googleapis.com: {'HABILITADA' if api_enabled else 'DESABILITADA / SEM PERMISSÃO'}")

    if not api_enabled:
        print(
            f"[DICA] Para habilitar: gcloud services enable secretmanager.googleapis.com --project={project} --quiet"
        )
        sys.exit(1)

    secrets = list_secrets_json(project, prefix)
    print(f"Segredos encontrados ({len(secrets)}):")
    if not secrets:
        print("  (nenhum segredo com prefixo configurado ainda)")
    for s in secrets:
        sid = s.get("name", "").split("/")[-1]
        ctime = s.get("createTime", "")
        print(f"  - {sid}  ->  {secret_id_to_env_key(sid, prefix)}  (criado: {ctime})")


def cmd_list(project: str, prefix: str) -> None:
    secrets = list_secrets_json(project, prefix)
    if not secrets:
        print(f"Nenhum segredo com prefixo '{prefix}' encontrado no projeto '{project}'.")
        return
    print(f"Segredos em '{project}' (prefixo '{prefix}'):")
    for s in secrets:
        sid = s.get("name", "").split("/")[-1]
        print(f"  {sid:<40} {secret_id_to_env_key(sid, prefix):<30} {s.get('createTime', '')}")


def cmd_pull(project: str, prefix: str, env_file: Path, dry_run: bool) -> None:
    secrets = list_secrets_json(project, prefix)
    if not secrets:
        print(f"[INFO] Nenhum segredo com prefixo '{prefix}' em '{project}'. Nada alterado em {env_file}.")
        return

    updates: dict[str, str] = {}
    for s in secrets:
        sid = s.get("name", "").split("/")[-1]
        env_key = secret_id_to_env_key(sid, prefix)
        if dry_run:
            updates[env_key] = "<oculto>"
            continue
        acc = run_gcloud(
            [
                "secrets",
                "versions",
                "access",
                "latest",
                f"--secret={sid}",
                f"--project={project}",
                "--quiet",
            ]
        )
        if acc.returncode != 0:
            print(f"[AVISO] Não foi possível ler '{sid}': {acc.stderr.strip()}", file=sys.stderr)
            continue
        # Remove apenas quebra de linha final, sem imprimir o conteúdo.
        updates[env_key] = acc.stdout.rstrip("\r\n")

    if dry_run:
        print(f"[DRY-RUN] {len(updates)} chaves seriam atualizadas em {env_file}: {', '.join(sorted(updates))}")
        return

    if not updates:
        print("[AVISO] Nenhuma chave pôde ser baixada.")
        sys.exit(1)

    update_env_file(env_file, updates)
    print(f"[OK] Atualizadas {len(updates)} chaves em {env_file} (valores ocultos): {', '.join(sorted(updates))}")


def cmd_push(project: str, prefix: str, env_key: str, from_env: bool, env_file: Path) -> None:
    key = env_key.strip().upper()
    secret_id = env_key_to_secret_id(key, prefix)

    if from_env:
        _, values = parse_env_file(env_file)
        secret_value = values.get(key) or os.environ.get(key, "")
        if not secret_value:
            print(f"[ERRO] Chave '{key}' não encontrada ou vazia em {env_file} / ambiente.", file=sys.stderr)
            sys.exit(1)
    else:
        secret_value = getpass.getpass(f"Digite o valor para {key} (entrada oculta): ").strip()
        if not secret_value:
            print("[ERRO] Valor vazio cancelado.", file=sys.stderr)
            sys.exit(1)

    desc = run_gcloud(["secrets", "describe", secret_id, f"--project={project}", "--quiet"])
    if desc.returncode != 0:
        created = run_gcloud(
            [
                "secrets",
                "create",
                secret_id,
                "--replication-policy=automatic",
                f"--project={project}",
                "--quiet",
            ]
        )
        if created.returncode != 0:
            print(f"[ERRO] Falha ao criar segredo '{secret_id}': {created.stderr.strip()}", file=sys.stderr)
            sys.exit(created.returncode)
        print(f"[OK] Segredo criado no GCP: {secret_id}")

    # Passa valor APENAS via stdin (--data-file=-), nunca na linha de comando!
    add = run_gcloud(
        [
            "secrets",
            "versions",
            "add",
            secret_id,
            "--data-file=-",
            f"--project={project}",
            "--quiet",
        ],
        stdin_text=secret_value,
    )
    if add.returncode != 0:
        print(f"[ERRO] Falha ao adicionar versão ao segredo '{secret_id}': {add.stderr.strip()}", file=sys.stderr)
        sys.exit(add.returncode)

    print(f"[OK] Nova versão enviada para '{secret_id}' no projeto '{project}' (valor oculto).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sincronização segura .env <-> Google Cloud Secret Manager (Startuzeiro)."
    )
    parser.add_argument(
        "--project",
        default=os.environ.get("GCP_PROJECT_ID", DEFAULT_PROJECT),
        help=f"Projeto GCP (padrão: {DEFAULT_PROJECT})",
    )
    parser.add_argument(
        "--prefix",
        default=DEFAULT_PREFIX,
        help=f"Prefixo dos segredos no GCP (padrão: {DEFAULT_PREFIX})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Verifica gcloud, API Secret Manager e lista nomes de segredos.")
    sub.add_parser("list", help="Lista segredos do Startuzeiro no GCP (sem valores).")

    p_pull = sub.add_parser("pull", help="Baixa segredos do GCP para o .env local.")
    p_pull.add_argument("--env-file", default=str(REPO_ROOT / ".env"), help="Caminho do arquivo .env alvo.")
    p_pull.add_argument("--dry-run", action="store_true", help="Mostra apenas quais chaves seriam atualizadas.")

    p_push = sub.add_parser("push", help="Envia/atualiza uma chave no GCP Secret Manager via stdin.")
    p_push.add_argument("--key", required=True, help="Nome da variável de ambiente (ex.: GEMINI_API_KEY).")
    p_push.add_argument("--from-env", action="store_true", help="Lê o valor do .env local em vez de pedir no prompt.")
    p_push.add_argument("--env-file", default=str(REPO_ROOT / ".env"), help="Caminho do arquivo .env origem.")

    args = parser.parse_args()
    if args.command == "status":
        cmd_status(args.project, args.prefix)
    elif args.command == "list":
        cmd_list(args.project, args.prefix)
    elif args.command == "pull":
        cmd_pull(args.project, args.prefix, Path(args.env_file), args.dry_run)
    elif args.command == "push":
        cmd_push(args.project, args.prefix, args.key, args.from_env, Path(args.env_file))


if __name__ == "__main__":
    main()
