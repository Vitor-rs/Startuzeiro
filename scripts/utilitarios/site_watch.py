# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "httpx>=0.27.0",
#     "beautifulsoup4>=4.12.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
site_watch.py - Monitor leve local de mudanças em sites/preços (Startuzeiro v2.1).

Alternativa enxuta sem Docker ao FER-014 Changedetection.io.
- Lista declarativa versionável: ferramentas/watchlist.yaml
- Snapshots e diffs (gitignored): datasets/processed/watches/<slug>/

Uso:
  uv run scripts/utilitarios/site_watch.py add "https://exemplo.com/pricing" --name "Exemplo Pricing"
  uv run scripts/utilitarios/site_watch.py list
  uv run scripts/utilitarios/site_watch.py check <slug> [--save-report]
  uv run scripts/utilitarios/site_watch.py check --all [--save-report]
  uv run scripts/utilitarios/site_watch.py remove <slug>
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import yaml
from bs4 import BeautifulSoup

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WATCHLIST_PATH = REPO_ROOT / "ferramentas" / "watchlist.yaml"
WATCH_DIR = REPO_ROOT / "datasets" / "processed" / "watches"
REPORT_DIR = REPO_ROOT / "pesquisas" / "concorrentes"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "watch"


def load_watchlist() -> list[dict[str, Any]]:
    if not WATCHLIST_PATH.exists():
        WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        WATCHLIST_PATH.write_text(
            "# Watchlist declarativa de URLs monitoradas (site_watch.py — alternativa leve ao FER-014 Changedetection.io)\n[]\n",
            encoding="utf-8",
        )
        return []
    data = yaml.safe_load(WATCHLIST_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def save_watchlist(items: list[dict[str, Any]]) -> None:
    WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    header = "# Watchlist declarativa de URLs monitoradas (site_watch.py — alternativa leve ao FER-014 Changedetection.io)\n"
    WATCHLIST_PATH.write_text(header + yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")


def find_scrapling_exe() -> str | None:
    found = shutil.which("scrapling")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / ("scrapling.exe" if sys.platform == "win32" else "scrapling")
    return str(candidate) if candidate.exists() else None


def fetch_html(url: str) -> tuple[str, str]:
    try:
        r = httpx.get(url, headers=HEADERS, follow_redirects=True, timeout=20.0)
        if r.status_code < 400 and len(r.text.strip()) >= 100:
            return r.text, "http"
    except Exception:
        pass
    exe = find_scrapling_exe()
    if exe:
        for mode in ("get", "fetch"):
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "page.html"
                cmd = (
                    [exe, "extract", "get", "--impersonate", "chrome", "--stealthy-headers", "--timeout", "25", url, str(out)]
                    if mode == "get"
                    else [exe, "extract", "fetch", "--block-ads", "--network-idle", "--timeout", "30000", url, str(out)]
                )
                try:
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=50)
                    if res.returncode == 0 and out.exists():
                        txt = out.read_text(encoding="utf-8", errors="replace")
                        if len(txt.strip()) >= 100:
                            return txt, f"scrapling_{mode}"
                except Exception:
                    continue
    raise RuntimeError(f"Não foi possível coletar HTML de {url}")


def extract_clean_text(html: str, selector: str = "") -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    if selector:
        nodes = soup.select(selector)
        raw = "\n".join(n.get_text("\n", strip=True) for n in nodes) if nodes else ""
    else:
        raw = soup.get_text("\n", strip=True)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def cmd_add(url: str, name: str, slug: str, selector: str, tags: str) -> None:
    items = load_watchlist()
    final_slug = slugify(slug or name)
    if any(it.get("slug") == final_slug for it in items):
        print(f"[ERRO] Slug '{final_slug}' já existe na watchlist.", file=sys.stderr)
        sys.exit(1)
    entry = {
        "slug": final_slug,
        "name": name,
        "url": url,
        "selector": selector,
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "added_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    items.append(entry)
    save_watchlist(items)
    print(f"[OK] Adicionado à watchlist: {final_slug} -> {url}")


def cmd_list() -> None:
    items = load_watchlist()
    if not items:
        print("Watchlist vazia.")
        return
    print(f"=== Watchlist ({len(items)} itens) ===")
    for it in items:
        sel = f" | selector='{it['selector']}'" if it.get("selector") else ""
        print(f"- {it['slug']}: {it['name']} ({it['url']}){sel}")


def cmd_remove(slug: str) -> None:
    items = load_watchlist()
    new_items = [it for it in items if it.get("slug") != slug]
    if len(new_items) == len(items):
        print(f"[ERRO] Slug '{slug}' não encontrado na watchlist.", file=sys.stderr)
        sys.exit(1)
    save_watchlist(new_items)
    print(f"[OK] Removido da watchlist: {slug}")


def check_one(entry: dict[str, Any], save_report: bool) -> bool:
    slug = entry["slug"]
    url = entry["url"]
    selector = entry.get("selector") or ""
    html, engine = fetch_html(url)
    text = extract_clean_text(html, selector)
    new_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    slot = WATCH_DIR / slug
    hist = slot / "history"
    hist.mkdir(parents=True, exist_ok=True)
    latest_path = slot / "latest.txt"
    hash_path = slot / "latest.sha256"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    if not latest_path.exists():
        latest_path.write_text(text, encoding="utf-8")
        hash_path.write_text(new_hash, encoding="utf-8")
        (hist / f"{ts}.txt").write_text(text, encoding="utf-8")
        print(f"[BASELINE] {slug} ({engine}): snapshot inicial salvo ({len(text)} chars, sha256={new_hash[:12]}).")
        return False

    old_hash = hash_path.read_text(encoding="utf-8").strip() if hash_path.exists() else ""
    if old_hash == new_hash:
        print(f"[SEM ALTERAÇÕES] {slug} ({engine}): sha256={new_hash[:12]}.")
        return False

    old_text = latest_path.read_text(encoding="utf-8", errors="replace")
    diff_lines = list(
        difflib.unified_diff(
            old_text.splitlines(),
            text.splitlines(),
            fromfile=f"{slug}/previous",
            tofile=f"{slug}/current ({ts})",
            lineterm="",
        )
    )
    diff_body = "\n".join(diff_lines[:300]) if diff_lines else "(diff textual vazio; hash mudou)"
    diff_path = slot / f"diff_{ts}.md"
    diff_md = (
        f"# Diff — {entry['name']} (`{slug}`)\n\n"
        f"- **URL:** {url}\n- **Data:** {ts}\n- **Motor:** `{engine}`\n"
        f"- **Hash anterior:** `{old_hash[:16]}` → **Novo:** `{new_hash[:16]}`\n\n"
        f"```diff\n{diff_body}\n```\n"
    )
    diff_path.write_text(diff_md, encoding="utf-8")
    (hist / f"{ts}.txt").write_text(text, encoding="utf-8")
    latest_path.write_text(text, encoding="utf-8")
    hash_path.write_text(new_hash, encoding="utf-8")
    print(f"[ALTERAÇÃO DETECTADA] {slug} ({engine}): diff salvo em {diff_path}")

    if save_report:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        rep = REPORT_DIR / f"WATCH-{slug}.md"
        fm = {
            "id": f"WATCH-{slug.upper()[:24]}",
            "resource_type": "research",
            "title": f"Watch Diff — {entry['name']}",
            "niche": "monitoramento-concorrentes",
            "target_markets": ["Global"],
            "currency": "USD",
            "status": "em_andamento",
            "url": url,
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "tags": ["pesquisa", "site-watch", "diff"],
        }
        rep_txt = "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n" + diff_md
        rep.write_text(rep_txt, encoding="utf-8")
        print(f"     relatório Silver salvo em: {rep}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Monitor local de mudanças em URLs (Startuzeiro v2.1).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("add", help="Adiciona URL à watchlist.")
    pa.add_argument("url")
    pa.add_argument("--name", required=True)
    pa.add_argument("--slug", default="")
    pa.add_argument("--selector", default="")
    pa.add_argument("--tags", default="pricing,concorrente")

    sub.add_parser("list", help="Lista URLs monitoradas.")

    pr = sub.add_parser("remove", help="Remove URL da watchlist.")
    pr.add_argument("slug")

    pc = sub.add_parser("check", help="Verifica mudanças e gera diff.")
    pc.add_argument("slug", nargs="?", default="")
    pc.add_argument("--all", action="store_true")
    pc.add_argument("--save-report", action="store_true")

    args = parser.parse_args()
    if args.cmd == "add":
        cmd_add(args.url, args.name, args.slug, args.selector, args.tags)
    elif args.cmd == "list":
        cmd_list()
    elif args.cmd == "remove":
        cmd_remove(args.slug)
    elif args.cmd == "check":
        items = load_watchlist()
        targets = items if args.all else [it for it in items if it.get("slug") == args.slug]
        if not targets:
            print("[ERRO] Nenhum item selecionado (informe <slug> válido ou --all).", file=sys.stderr)
            sys.exit(1)
        changed = False
        for it in targets:
            if check_one(it, save_report=args.save_report):
                changed = True
        if changed and args.save_report:
            idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
            subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))


if __name__ == "__main__":
    main()
