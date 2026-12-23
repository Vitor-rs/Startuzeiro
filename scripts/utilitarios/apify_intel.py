# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "httpx>=0.27.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
apify_intel.py - Orquestrador multi-Actor de inteligência empresarial via Apify (Startuzeiro v2.1).

Tier 2 Freemium (US$ 5/mês grátis na Apify). Lê APIFY_TOKEN do ambiente ou `.env` local (nunca imprime).
Suporta `--dry-run` (valida payload e estima custo sem gastar nenhum crédito).

Subcomandos:
  meta-ads   <query_ou_url> [--country ALL|US|BR|GB|DE] [--limit 20]
  gmaps      <query> --location "<cidade, país>" [--limit 20]
  trustpilot <dominio> [--limit 30] [--max-stars 3]
  g2         <slug_ou_url> [--limit 20]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx
import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_PATH = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "datasets" / "raw"
OUT_DIR = REPO_ROOT / "pesquisas" / "mercado"

ACTORS = {
    "meta-ads": {
        "primary": "automation-lab~facebook-ads-library",
        "fallback": None,
        "start_usd": 0.005,
        "per_item_usd": 0.0005,
    },
    "gmaps": {
        "primary": "compass~crawler-google-places",
        "fallback": "vortex_data~google-maps",
        "start_usd": 0.0,
        "per_item_usd": 0.004,
    },
    "trustpilot": {
        "primary": "automation-lab~trustpilot",
        "fallback": None,
        "start_usd": 0.0,
        "per_item_usd": 0.0005,
    },
    "g2": {
        "primary": "automation-lab~g2-scraper",
        "fallback": None,
        "start_usd": 0.0,
        "per_item_usd": 0.00575,
    },
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "alvo"


def load_apify_token() -> str:
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if token and not re.match(r"^(sua_|seu_|your_|<)", token, re.I):
        return token
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            if k.strip() == "APIFY_TOKEN":
                val = v.strip().strip('"').strip("'")
                if val and not re.match(r"^(sua_|seu_|your_|<)", val, re.I):
                    return val
    print(
        "[ERRO] APIFY_TOKEN não encontrado no ambiente nem em .env. "
        "Execute: uv run scripts/setup/sync_secrets.py pull",
        file=sys.stderr,
    )
    sys.exit(1)


def build_payload(mode: str, args: argparse.Namespace) -> dict[str, Any]:
    if mode == "meta-ads":
        target = args.target.strip()
        if target.startswith("http"):
            url = target
        else:
            url = (
                "https://www.facebook.com/ads/library/"
                f"?active_status=active&ad_type=all&country={args.country.upper()}&q={quote_plus(target)}"
            )
        return {"urls": [{"url": url}], "count": args.limit}
    if mode == "gmaps":
        return {
            "searchStringsArray": [args.target],
            "locationQuery": args.location,
            "maxCrawledPlacesPerSearch": args.limit,
            "language": "en",
        }
    if mode == "trustpilot":
        domain = args.target.replace("https://", "").replace("http://", "").split("/")[0]
        return {
            "companyDomain": domain,
            "maxItems": args.limit,
            "stars": list(range(1, args.max_stars + 1)),
        }
    if mode == "g2":
        target = args.target.strip()
        url = target if target.startswith("http") else f"https://www.g2.com/products/{target}/reviews"
        return {"productUrl": url, "maxItems": args.limit}
    raise ValueError(f"Modo desconhecido: {mode}")


def call_actor(token: str, actor_id: str, payload: dict[str, Any]) -> tuple[int, list[dict], str]:
    endpoint = f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        r = httpx.post(endpoint, headers=headers, json=payload, timeout=180.0)
    except Exception as e:
        return 0, [], str(e)[:300]
    if r.status_code in (401, 403):
        return r.status_code, [], f"HTTP {r.status_code}: token Apify inválido ou sem permissão."
    if r.status_code >= 400:
        return r.status_code, [], f"HTTP {r.status_code}: {r.text[:350]}"
    try:
        data = r.json()
    except Exception as e:
        return r.status_code, [], f"JSON inválido: {e}"
    if isinstance(data, list):
        return r.status_code, data, ""
    return r.status_code, [], f"Resposta inesperada: {str(data)[:300]}"


def render_markdown(mode: str, target: str, actor_used: str, items: list[dict], raw_rel: str) -> str:
    slug = slugify(target)
    today = datetime.now().strftime("%Y-%m-%d")
    fm = {
        "id": f"APIFY-{mode.upper()}-{slug.upper()[:18]}",
        "resource_type": "research",
        "title": f"Apify {mode} — {target}",
        "niche": mode,
        "target_markets": ["Global"],
        "currency": "USD",
        "status": "em_andamento",
        "sources": [f"apify:{actor_used}"],
        "raw_dir": raw_rel,
        "created_at": today,
        "topics": ["apify", mode, slug],
        "tags": ["pesquisa", "apify", mode],
    }
    lines = [
        "---",
        yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip(),
        "---",
        "",
        f"# Apify Intel (`{mode}`) — {target}",
        "",
        f"- **Actor usado:** `{actor_used}`",
        f"- **Itens coletados:** `{len(items)}`",
        f"- **Bronze JSON:** `{raw_rel}/items.json`",
        "",
        "## Amostra Estruturada",
    ]
    if mode == "meta-ads":
        lines.append("| Página / Anunciante | Início | Status | Texto / Hook | Link |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for it in items[:25]:
            page = str(it.get("pageName") or it.get("page_name") or "-")[:40]
            start = str(it.get("startDate") or it.get("startDateFormatted") or "-")[:15]
            active = str(it.get("isActive") if "isActive" in it else "-")
            body = re.sub(r"\s+", " ", str(it.get("snapshot", {}).get("body", {}).get("text") if isinstance(it.get("snapshot"), dict) else (it.get("body") or it.get("adText") or "-")))[:100]
            link = str(it.get("adArchiveID") or it.get("url") or "-")
            lines.append(f"| {page} | {start} | {active} | {body} | {link} |")
    elif mode == "gmaps":
        lines.append("| Nome | Categoria | Nota | Reviews | Site | Telefone |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for it in items[:30]:
            name = str(it.get("title") or it.get("name") or "-")[:40]
            cat = str(it.get("categoryName") or it.get("category") or "-")[:25]
            rating = str(it.get("totalScore") or it.get("rating") or "-")
            revs = str(it.get("reviewsCount") or it.get("reviews") or "-")
            site = str(it.get("website") or "-")[:50]
            phone = str(it.get("phone") or "-")
            lines.append(f"| {name} | {cat} | {rating} | {revs} | {site} | {phone} |")
    elif mode == "trustpilot":
        lines.append("| Nota | Data | Título | Queixa / Resumo |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for it in items[:30]:
            rating = str(it.get("rating") or it.get("stars") or "-")
            dt = str(it.get("date") or it.get("publishedDate") or "-")[:10]
            title = re.sub(r"\s+", " ", str(it.get("title") or "-"))[:50]
            txt = re.sub(r"\s+", " ", str(it.get("text") or it.get("content") or "-"))[:140]
            lines.append(f"| {rating}★ | {dt} | {title} | {txt} |")
    elif mode == "g2":
        lines.append("| Nota | Título | Prós | Contras / Dores | Switched From |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for it in items[:25]:
            rating = str(it.get("rating") or it.get("score") or "-")
            title = re.sub(r"\s+", " ", str(it.get("title") or "-"))[:40]
            pros = re.sub(r"\s+", " ", str(it.get("pros") or it.get("likes") or "-"))[:80]
            cons = re.sub(r"\s+", " ", str(it.get("cons") or it.get("dislikes") or "-"))[:100]
            sw = str(it.get("switchedFrom") or "-")[:30]
            lines.append(f"| {rating} | {title} | {pros} | {cons} | {sw} |")

    lines.extend([
        "",
        "## Conexões",
        "- [[dashboards/Radar-Pesquisas.base]]",
        "- [[dashboards/Lakehouse-Recursos.base]]",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inteligência multi-Actor Apify (Tier 2 Freemium).")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_meta = sub.add_parser("meta-ads", help="Busca anúncios ativos na Meta Ad Library.")
    p_meta.add_argument("target", help="Termo de busca ou URL direta da Ad Library")
    p_meta.add_argument("--country", default="US", help="Código do país (ALL, US, BR, GB, DE, etc.)")
    p_meta.add_argument("--limit", type=int, default=20)
    p_meta.add_argument("--dry-run", action="store_true")
    p_meta.add_argument("-o", "--output")
    p_meta.add_argument("--no-index", action="store_true")

    p_gm = sub.add_parser("gmaps", help="Extrai leads/empresas locais do Google Maps.")
    p_gm.add_argument("target", help="Tipo de negócio/termo")
    p_gm.add_argument("--location", required=True, help="Ex.: 'Miami, US' ou 'São Paulo, BR'")
    p_gm.add_argument("--limit", type=int, default=20)
    p_gm.add_argument("--dry-run", action="store_true")
    p_gm.add_argument("-o", "--output")
    p_gm.add_argument("--no-index", action="store_true")

    p_tp = sub.add_parser("trustpilot", help="Minera reviews 1-3★ no Trustpilot.")
    p_tp.add_argument("target", help="Domínio da empresa (ex.: stripe.com)")
    p_tp.add_argument("--max-stars", type=int, default=3)
    p_tp.add_argument("--limit", type=int, default=30)
    p_tp.add_argument("--dry-run", action="store_true")
    p_tp.add_argument("-o", "--output")
    p_tp.add_argument("--no-index", action="store_true")

    p_g2 = sub.add_parser("g2", help="Extrai pros/cons/switched-from no G2.")
    p_g2.add_argument("target", help="Slug ou URL de reviews do produto no G2")
    p_g2.add_argument("--limit", type=int, default=20)
    p_g2.add_argument("--dry-run", action="store_true")
    p_g2.add_argument("-o", "--output")
    p_g2.add_argument("--no-index", action="store_true")

    args = parser.parse_args()
    spec = ACTORS[args.mode]
    payload = build_payload(args.mode, args)
    est_cost = spec["start_usd"] + spec["per_item_usd"] * args.limit

    if args.dry_run:
        print(f"[DRY-RUN] mode={args.mode}")
        print(f"  actor_primary : {spec['primary']}")
        if spec["fallback"]:
            print(f"  actor_fallback: {spec['fallback']}")
        print(f"  est_cost_usd  : ~${est_cost:.4f} (para limit={args.limit})")
        print(f"  payload       : {json.dumps(payload, ensure_ascii=False)}")
        return

    token = load_apify_token()
    actor_used = spec["primary"]
    print(f"[INFO] Executando Apify Actor '{actor_used}' (estimativa ~${est_cost:.4f})...")
    status, items, err = call_actor(token, actor_used, payload)
    if (status in (401, 403)):
        print(f"[ERRO] {err}", file=sys.stderr)
        sys.exit(1)
    if err and spec["fallback"]:
        print(f"[AVISO] Actor primário falhou ({err}); tentando fallback '{spec['fallback']}'...", file=sys.stderr)
        actor_used = spec["fallback"]
        status, items, err = call_actor(token, actor_used, payload)
    if err:
        print(f"[ERRO] Apify falhou: {err}", file=sys.stderr)
        sys.exit(2)

    today = datetime.now().strftime("%Y%m%d")
    slug = slugify(args.target)
    raw_dir = RAW_DIR / f"apify_{args.mode}_{slug}_{today}"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_file = raw_dir / "items.json"
    raw_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        raw_rel = raw_dir.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        raw_rel = str(raw_dir)

    md = render_markdown(args.mode, args.target, actor_used, items, raw_rel)
    out_path = Path(args.output) if args.output else (OUT_DIR / f"APIFY-{args.mode}-{slug}.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    print(f"[OK] Salvo em: {out_path} ({len(items)} itens) | raw={raw_file}")

    if not args.no_index:
        idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
        subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))


if __name__ == "__main__":
    main()
