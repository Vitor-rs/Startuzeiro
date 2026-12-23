# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "httpx>=0.27.0",
#     "beautifulsoup4>=4.12.0",
#     "markdownify>=0.13.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
ingest_router.py - Multi-Crawler & Roteador Adaptativo Universal (Startuzeiro v2.1).

Recebe qualquer URL ou arquivo local, classifica o perfil ideal (`light`, `standard`, `deep`),
executa cascata automática de fallbacks gratuitos ($0) e acopla `site_company_intel.py`
quando o alvo é domínio/landing page/empresa/loja (ou quando `--intel`/`--profile deep`).

Regra de segurança/ética: nunca burla logins, age-gates, paywalls ou CAPTCHAs.
Quando bloqueado, registra `blocked_reason` honestamente no manifest Bronze e lista
os fallbacks sancionados (Keenable MCP -> Apify MCP público -> Chrome DevTools -> Pagos).

Uso:
  uv run scripts/utilitarios/ingest_router.py "https://en.wikipedia.org/wiki/DuckDB"
  uv run scripts/utilitarios/ingest_router.py "https://github.com/D4Vinci/Scrapling"
  uv run scripts/utilitarios/ingest_router.py "https://empresa.com" --profile deep --intel
  uv run scripts/utilitarios/ingest_router.py "livro.epub"
  uv run scripts/utilitarios/ingest_router.py "https://youtu.be/XXXX"
  uv run scripts/utilitarios/ingest_router.py "audio.mp3" --transcribe-engine none
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urljoin, urlparse

import httpx
import yaml
from bs4 import BeautifulSoup
from markdownify import markdownify as md_convert

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
RAW_DIR = REPO_ROOT / "datasets" / "raw"
DEFAULT_RECURSOS_DIR = REPO_ROOT / "knowledge" / "recursos"
DEFAULT_PESQUISAS_DIR = REPO_ROOT / "pesquisas" / "concorrentes"
ENV_PATH = REPO_ROOT / ".env"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

DOC_EXTS = {".pdf", ".epub", ".mobi", ".xps", ".fb2", ".cbz", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".csv"}
MEDIA_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".opus", ".mp4", ".webm", ".mkv", ".mov"}

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
}

BLOCK_MARKERS = (
    "just a moment...",
    "checking your browser",
    "cf-challenge",
    "attention required! | cloudflare",
    "verify you are human",
    "enable javascript and cookies to continue",
    "access denied",
    "sign in to continue",
    "log in to view",
)


def slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].strip("-") or "recurso"


def is_placeholder(val: str) -> bool:
    return not val or bool(re.match(r"^(sua_|seu_|your_|<)", val.strip(), re.I))


def load_env_value(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val and not is_placeholder(val):
        return val
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            st = line.strip()
            if not st or st.startswith("#") or "=" not in st:
                continue
            k, v = st.split("=", 1)
            if k.strip() == key:
                vv = v.strip().strip('"').strip("'")
                if not is_placeholder(vv):
                    return vv
    return ""


def find_scrapling_exe() -> str | None:
    found = shutil.which("scrapling")
    if found:
        return found
    cand = Path.home() / ".local" / "bin" / ("scrapling.exe" if sys.platform == "win32" else "scrapling")
    return str(cand) if cand.exists() else None


def classify_target(target: str) -> tuple[str, str]:
    s = target.strip()
    p = Path(s)
    if not re.match(r"^https?://", s, re.I):
        if p.exists() and p.is_file():
            ext = p.suffix.lower()
            if ext in DOC_EXTS:
                return "local_doc", "standard"
            if ext in MEDIA_EXTS:
                return "local_media", "standard"
            return "local_file", "light"
        if "." in s and " " not in s:
            s = f"https://{s}"
        else:
            return "unknown", "light"

    parsed = urlparse(s)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()

    if any(d in host for d in ("youtube.com", "youtu.be")):
        return "youtube", "standard"
    if "instagram.com" in host:
        return "instagram", "standard"
    if host.endswith("wikipedia.org"):
        return "wikipedia", "light"
    if host in ("github.com", "www.github.com"):
        return "github", "standard"
    if host in ("huggingface.co", "www.huggingface.co"):
        return "huggingface", "standard"
    if host.endswith("reddit.com"):
        return "reddit", "light"
    if any(host == d or host.endswith("." + d) for d in ("x.com", "twitter.com", "tiktok.com", "linkedin.com")):
        return "social_other", "standard"
    if host.endswith(".gov.br") or host.endswith(".gov") or "bcb.gov.br" in host or "ibge.gov.br" in host:
        return "gov_data", "standard"

    is_root_or_commercial = (
        path in ("", "/", "/pricing", "/plans", "/about", "/shop", "/store", "/products")
        or any(seg in path for seg in ("/pricing", "/product/", "/products/", "/plans"))
    )
    return ("website_company" if is_root_or_commercial else "website_article"), ("deep" if is_root_or_commercial else "standard")


def clean_html_to_markdown(html: str, base_url: str = "") -> tuple[str, str, list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    doc_links: list[str] = []
    if base_url:
        for a in soup.find_all("a", href=True):
            href = urljoin(base_url, a["href"].strip())
            if re.search(r"\.(pdf|csv|xlsx|zip|json)(\?|$)", href, re.I) and href not in doc_links:
                doc_links.append(href)
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "iframe"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    md_text = md_convert(str(main), heading_style="ATX", strip=["img"])
    md_text = re.sub(r"\n{3,}", "\n\n", md_text).strip()
    return title, md_text, doc_links[:30]


def scrapling_extract_md(url: str, mode: str = "get", timeout_sec: int = 30) -> tuple[bool, str, str]:
    exe = find_scrapling_exe()
    if not exe:
        return False, "", "scrapling.exe não encontrado"
    with tempfile.TemporaryDirectory() as td:
        out_md = Path(td) / "out.md"
        if mode == "get":
            cmd = [
                exe, "extract", "get",
                "--impersonate", "chrome",
                "--stealthy-headers",
                "--ai-targeted",
                "--timeout", str(timeout_sec),
                url, str(out_md),
            ]
        else:
            cmd = [
                exe, "extract", "fetch",
                "--block-ads",
                "--network-idle",
                "--ai-targeted",
                "--timeout", str(timeout_sec * 1000),
                url, str(out_md),
            ]
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec + 25,
            )
            if res.returncode == 0 and out_md.exists():
                txt = out_md.read_text(encoding="utf-8", errors="replace").strip()
                return True, txt, ""
            return False, "", (res.stderr or res.stdout or f"exit={res.returncode}")[:300]
        except Exception as e:
            return False, "", str(e)[:300]


def is_blocked_text(text: str) -> bool:
    low = text.lower()[:2000]
    return any(m in low for m in BLOCK_MARKERS)


def fetch_wikipedia(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    lang = (parsed.hostname or "en.wikipedia.org").split(".")[0]
    raw_title = unquote(parsed.path.split("/wiki/", 1)[-1]).strip("/") if "/wiki/" in parsed.path else ""
    if not raw_title:
        return {"status": "error", "error": "URL Wikipedia sem /wiki/<titulo>", "engines_used": ["wikipedia_api"]}
    title_q = quote(raw_title, safe="")
    headers = {"User-Agent": "StartuzeiroResearchLab/2.1 (research@startuzeiro.local)"}
    summary_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title_q}"
    summary_data: dict[str, Any] = {}
    extract_text = ""
    try:
        r = httpx.get(summary_url, headers=headers, timeout=15.0)
        if r.status_code == 200:
            summary_data = r.json()
        mw_url = f"https://{lang}.wikipedia.org/w/api.php"
        rm = httpx.get(
            mw_url,
            params={
                "action": "query",
                "prop": "extracts",
                "explaintext": "1",
                "titles": raw_title.replace("_", " "),
                "format": "json",
            },
            headers=headers,
            timeout=20.0,
        )
        if rm.status_code == 200:
            pages = (rm.json().get("query") or {}).get("pages") or {}
            for pg in pages.values():
                if pg.get("extract"):
                    extract_text = str(pg["extract"])
                    break
    except Exception as e:
        return {"status": "error", "error": str(e)[:250], "engines_used": ["wikipedia_api"]}

    body = extract_text or str(summary_data.get("extract") or "")
    title = str(summary_data.get("title") or raw_title.replace("_", " "))
    return {
        "status": "ok" if body else "error",
        "resource_type": "website",
        "title": title,
        "summary": str(summary_data.get("extract") or ""),
        "body": body,
        "engines_used": ["wikipedia_api"],
        "fallbacks_triggered": [],
        "doc_links": [],
        "topics": ["wikipedia", lang, slugify(title, 24)],
    }


def fetch_github(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return {"status": "error", "error": "URL GitHub sem owner", "engines_used": ["github_api"]}
    owner = parts[0]
    repo = parts[1].removesuffix(".git") if len(parts) >= 2 else ""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "StartuzeiroResearchLab/2.1"}
    tok = load_env_value("GITHUB_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    try:
        if repo:
            r = httpx.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers, timeout=18.0)
            if r.status_code != 200:
                return {"status": "error", "error": f"HTTP {r.status_code}", "engines_used": ["github_api"]}
            meta = r.json()
            readme_md = ""
            rr = httpx.get(f"https://api.github.com/repos/{owner}/{repo}/readme", headers=headers, timeout=18.0)
            if rr.status_code == 200:
                content_b64 = rr.json().get("content") or ""
                if content_b64:
                    readme_md = base64.b64decode(content_b64).decode("utf-8", errors="replace")
            info_header = (
                f"- **Repositório:** `{meta.get('full_name')}`\n"
                f"- **Descrição:** {meta.get('description') or '-'}\n"
                f"- **Estrelas:** `{meta.get('stargazers_count')}` | **Forks:** `{meta.get('forks_count')}` | "
                f"**Linguagem:** `{meta.get('language') or '-'}` | **Licença:** `{(meta.get('license') or {}).get('spdx_id') or '-'}`\n"
                f"- **Último push:** `{(meta.get('pushed_at') or '')[:10]}`\n"
                f"- **Topics:** {', '.join(meta.get('topics') or []) or '-'}\n\n---\n\n"
            )
            return {
                "status": "ok",
                "resource_type": "github_repo",
                "title": f"{meta.get('full_name')} (GitHub)",
                "body": info_header + (readme_md[:35000] if readme_md else "*(README não retornado)*"),
                "engines_used": ["github_api"],
                "fallbacks_triggered": [],
                "doc_links": [],
                "meta": meta,
                "topics": ["github", slugify(meta.get("language") or "code", 16)] + [slugify(t, 20) for t in (meta.get("topics") or [])[:5]],
            }
        # Apenas org/user
        ro = httpx.get(f"https://api.github.com/users/{owner}", headers=headers, timeout=15.0)
        if ro.status_code != 200:
            return {"status": "error", "error": f"HTTP {ro.status_code}", "engines_used": ["github_api"]}
        info = ro.json()
        rr = httpx.get(f"https://api.github.com/users/{owner}/repos?per_page=20&sort=pushed", headers=headers, timeout=15.0)
        repos = sorted(rr.json(), key=lambda x: x.get("stargazers_count", 0), reverse=True)[:10] if rr.status_code == 200 else []
        lines = [
            f"- **Perfil/Org:** `{info.get('login')}` ({info.get('type')})",
            f"- **Nome:** {info.get('name') or '-'} | **Repos públicos:** `{info.get('public_repos')}` | **Seguidores:** `{info.get('followers')}`",
            f"- **Bio:** {info.get('bio') or '-'}",
            "\n## Top Repositórios\n",
        ]
        for rp in repos:
            lines.append(f"- [{rp.get('full_name')}]({rp.get('html_url')}) — ★ `{rp.get('stargazers_count')}` ({rp.get('language') or '-'}) — {rp.get('description') or ''}")
        return {
            "status": "ok",
            "resource_type": "github_repo",
            "title": f"{info.get('login')} (GitHub Org/User)",
            "body": "\n".join(lines),
            "engines_used": ["github_api"],
            "fallbacks_triggered": [],
            "doc_links": [],
            "topics": ["github", slugify(owner, 24)],
        }
    except Exception as e:
        return {"status": "error", "error": str(e)[:250], "engines_used": ["github_api"]}


def fetch_huggingface(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return {"status": "error", "error": "URL Hugging Face vazia", "engines_used": ["hf_api"]}
    kind = "models"
    if parts[0] in ("datasets", "spaces") and len(parts) >= 2:
        kind = parts[0]
        repo_id = "/".join(parts[1:3])
        raw_readme_url = f"https://huggingface.co/{kind}/{repo_id}/raw/main/README.md"
    else:
        repo_id = "/".join(parts[:2])
        raw_readme_url = f"https://huggingface.co/{repo_id}/raw/main/README.md"

    headers = {"User-Agent": "StartuzeiroResearchLab/2.1"}
    hf_tok = load_env_value("HF_TOKEN")
    if hf_tok:
        headers["Authorization"] = f"Bearer {hf_tok}"

    try:
        r = httpx.get(f"https://huggingface.co/api/{kind}/{repo_id}", headers=headers, timeout=18.0)
        if r.status_code != 200:
            return {"status": "error", "error": f"HTTP {r.status_code}", "engines_used": ["hf_api"]}
        meta = r.json()
        readme = ""
        rr = httpx.get(raw_readme_url, headers=headers, timeout=15.0)
        if rr.status_code == 200:
            readme = rr.text[:30000]
        header = (
            f"- **ID HF:** `{repo_id}` (`{kind}`)\n"
            f"- **Downloads:** `{meta.get('downloads')}` | **Likes:** `{meta.get('likes')}` | **Pipeline:** `{meta.get('pipeline_tag') or '-'}`\n"
            f"- **Tags:** {', '.join((meta.get('tags') or [])[:12]) or '-'}\n\n---\n\n"
        )
        return {
            "status": "ok",
            "resource_type": "hf_resource",
            "title": f"{repo_id} (Hugging Face {kind})",
            "body": header + (readme or "*(README não retornado)*"),
            "engines_used": ["hf_api"],
            "fallbacks_triggered": [],
            "doc_links": [],
            "meta": meta,
            "topics": ["huggingface", kind],
        }
    except Exception as e:
        return {"status": "error", "error": str(e)[:250], "engines_used": ["hf_api"]}


def fetch_reddit(url: str) -> dict[str, Any]:
    clean = url.split("?")[0].rstrip("/")
    json_url = clean if clean.endswith(".json") else clean + ".json"
    headers = {"User-Agent": "StartuzeiroResearchLab/2.1"}
    try:
        r = httpx.get(json_url, headers=headers, follow_redirects=True, timeout=18.0)
        if r.status_code == 200:
            data = r.json()
            lines = []
            title = "Reddit Thread"
            if isinstance(data, list) and len(data) >= 1:
                posts = (data[0].get("data") or {}).get("children") or []
                if posts:
                    pd = posts[0].get("data") or {}
                    title = str(pd.get("title") or title)
                    lines.append(f"- **Subreddit:** `r/{pd.get('subreddit')}` | **Score:** `{pd.get('score')}` | **Comentários:** `{pd.get('num_comments')}`")
                    if pd.get("selftext"):
                        lines.append(f"\n## Post\n\n{pd['selftext']}\n")
                if len(data) >= 2:
                    comments = (data[1].get("data") or {}).get("children") or []
                    lines.append("\n## Principais Comentários\n")
                    for cm in comments[:15]:
                        cd = cm.get("data") or {}
                        if cd.get("body"):
                            lines.append(f"- **u/{cd.get('author')}** (`{cd.get('score')}`): {str(cd['body'])[:500]}")
            if lines:
                return {
                    "status": "ok",
                    "resource_type": "website",
                    "title": title,
                    "body": "\n".join(lines),
                    "engines_used": ["reddit_json"],
                    "fallbacks_triggered": [],
                    "doc_links": [],
                    "topics": ["reddit"],
                }
    except Exception:
        pass
    # Fallback Scrapling
    res = fetch_web_cascade(url)
    res["fallbacks_triggered"] = ["reddit_json_failed"] + res.get("fallbacks_triggered", [])
    return res


def fetch_social_other(url: str) -> dict[str, Any]:
    engines: list[str] = []
    fallbacks: list[str] = []
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if any(d in host for d in ("x.com", "twitter.com")):
        try:
            r = httpx.get("https://publish.twitter.com/oembed", params={"url": url}, timeout=12.0)
            engines.append("twitter_oembed")
            if r.status_code == 200:
                d = r.json()
                _, text, _ = clean_html_to_markdown(d.get("html") or "")
                return {
                    "status": "ok",
                    "resource_type": "website",
                    "title": f"X/Twitter — {d.get('author_name') or 'Post'}",
                    "body": text,
                    "engines_used": engines,
                    "fallbacks_triggered": fallbacks,
                    "doc_links": [],
                    "topics": ["x-twitter", "social"],
                    "note": "Para artigos/threads longos no X, complemente com Keenable MCP.",
                }
        except Exception:
            fallbacks.append("twitter_oembed_failed")
    res = fetch_web_cascade(url)
    res["engines_used"] = engines + res.get("engines_used", [])
    res["fallbacks_triggered"] = fallbacks + res.get("fallbacks_triggered", [])
    if res.get("status") != "ok":
        res["blocked_reason"] = res.get("blocked_reason") or "social_login_or_bot_gate"
    return res


def fetch_web_cascade(url: str, raw_dir: Path | None = None) -> dict[str, Any]:
    engines: list[str] = []
    fallbacks: list[str] = []
    title = ""
    md_body = ""
    doc_links: list[str] = []
    blocked_reason = ""
    http_status = 0

    # 1. HTTP GET direto ($0)
    try:
        r = httpx.get(url, headers=BROWSER_HEADERS, follow_redirects=True, timeout=20.0)
        http_status = r.status_code
        ctype = (r.headers.get("content-type") or "").lower()
        if r.status_code == 200 and any(t in ctype for t in ("application/json", "text/csv", "application/xml", "text/plain")):
            engines.append("http_raw_data")
            raw_text = r.text
            if raw_dir:
                raw_dir.mkdir(parents=True, exist_ok=True)
                ext = ".json" if "json" in ctype else (".csv" if "csv" in ctype else ".txt")
                (raw_dir / f"raw_data{ext}").write_text(raw_text, encoding="utf-8")
            return {
                "status": "ok",
                "resource_type": "document",
                "title": Path(urlparse(url).path).name or urlparse(url).hostname or "Dados Públicos",
                "body": f"```text\n{raw_text[:20000]}\n```",
                "engines_used": engines,
                "fallbacks_triggered": fallbacks,
                "doc_links": [],
                "topics": ["dados-abertos"],
            }
        engines.append("http_bs4_markdownify")
        if r.status_code == 200 and r.text:
            title, md_body, doc_links = clean_html_to_markdown(r.text, base_url=str(r.url))
        else:
            fallbacks.append(f"http_status_{r.status_code}")
    except Exception as e:
        fallbacks.append(f"http_error:{str(e)[:80]}")

    if md_body and len(md_body) >= 350 and not is_blocked_text(md_body):
        return {
            "status": "ok",
            "resource_type": "website",
            "title": title or urlparse(url).hostname or url,
            "body": md_body[:40000],
            "engines_used": engines,
            "fallbacks_triggered": fallbacks,
            "doc_links": doc_links,
            "topics": ["web"],
        }

    if md_body and is_blocked_text(md_body):
        fallbacks.append("http_blocked_or_js_gate")
    elif http_status == 200:
        fallbacks.append("http_thin_content_spa")

    # 2. Scrapling extract get ($0)
    ok_g, txt_g, err_g = scrapling_extract_md(url, mode="get", timeout_sec=25)
    engines.append("scrapling_get")
    if ok_g and len(txt_g) >= 250 and not is_blocked_text(txt_g):
        return {
            "status": "ok",
            "resource_type": "website",
            "title": title or urlparse(url).hostname or url,
            "body": txt_g[:40000],
            "engines_used": engines,
            "fallbacks_triggered": fallbacks,
            "doc_links": doc_links,
            "topics": ["web"],
        }
    fallbacks.append(f"scrapling_get_insufficient:{err_g[:60]}" if not ok_g else "scrapling_get_blocked_or_thin")

    # 3. Scrapling extract fetch (headless StealthyFetcher, $0 — sem bypass de CAPTCHA!)
    ok_f, txt_f, err_f = scrapling_extract_md(url, mode="fetch", timeout_sec=30)
    engines.append("scrapling_fetch")
    if ok_f and len(txt_f) >= 250 and not is_blocked_text(txt_f):
        return {
            "status": "ok",
            "resource_type": "website",
            "title": title or urlparse(url).hostname or url,
            "body": txt_f[:40000],
            "engines_used": engines,
            "fallbacks_triggered": fallbacks,
            "doc_links": doc_links,
            "topics": ["web"],
        }
    blocked_reason = "anti_bot_or_auth_gate" if is_blocked_text(txt_f or txt_g or md_body) else (err_f or "thin_or_unreachable")
    fallbacks.append(f"scrapling_fetch_failed:{blocked_reason[:60]}")

    return {
        "status": "blocked_needs_mcp_fallback",
        "blocked_reason": blocked_reason,
        "needs_mcp_fallback": ["keenable", "chrome-devtools", "apify (se social/review)", "bright-data (paid fallback)"],
        "resource_type": "website",
        "title": title or urlparse(url).hostname or url,
        "body": (txt_f or txt_g or md_body)[:4000],
        "engines_used": engines,
        "fallbacks_triggered": fallbacks,
        "doc_links": doc_links,
        "topics": ["web"],
    }


def write_manifest(raw_dir: Path, payload: dict[str, Any]) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    mf = raw_dir / "manifest.json"
    mf.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return mf


def build_fallback_table(needs_mcp: list[str] | None = None) -> str:
    extra = f"\n> **Bloqueio / Fallback sugerido:** {', '.join(f'`{x}`' for x in needs_mcp)}\n" if needs_mcp else ""
    return (
        "## Escada de Fallbacks / Enriquecimento Disponível\n"
        + extra
        + "\n| Tier | Ferramenta | Custo | Quando Acionar |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| Tier 0 | `ingest_router.py` + `site_company_intel.py` + `site_watch.py` + `yt_transcribe_and_catalog.py` + `doc_to_markdown.py` | `$0` | Sempre primeiro (local + APIs públicas) |\n"
        "| Tier 1 | **Scrapling MCP**, **Keenable MCP**, **VirusTotal MCP**, **Chrome DevTools MCP** | `$0` | SPA dinâmica, Markdown limpo alternativo, reputação de domínio |\n"
        "| Tier 2 | **Apify (`apify_intel.py` / `ig_ingest.py`)** + chaves opcionais (Hunter/Exa/Apollo) | Freemium (US\\$ 5/mês) | Instagram, Meta Ad Library, Google Maps, Trustpilot, G2 |\n"
        "| Tier 3 | **Semrush MCP**, **Bigdata.com MCP**, **Bright Data MCP** | Pago (Fallback Estrito) | Tráfego/SEO pago, filings/financials, SERP protegida |\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Crawler & Roteador Adaptativo Universal (Startuzeiro v2.1).")
    parser.add_argument("target", help="URL ou caminho de arquivo local")
    parser.add_argument("--profile", choices=["auto", "light", "standard", "deep"], default="auto")
    parser.add_argument("--intel", action="store_true", help="Força execução de site_company_intel.py")
    parser.add_argument("--allow-apify", action="store_true", help="Permite delegar Instagram ao ig_ingest.py (Apify)")
    parser.add_argument(
        "--transcribe-engine",
        choices=["gemini", "none"],
        default="gemini",
        help="Motor de transcrição para áudio/vídeo local (padrão: gemini — gemini-transcribe-1)",
    )
    parser.add_argument(
        "--hybrid",
        action="store_true",
        help="Força Modo Híbrido em documentos/livros (integral gitignored + ficha BOOK-XXX)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Força Modo Integral em datasets/docs/ mesmo para livros",
    )
    parser.add_argument("-o", "--output", help="Caminho de saída da nota Markdown")
    parser.add_argument("--no-index", action="store_true", help="Não reconstrói datasets/lakehouse.duckdb")
    args = parser.parse_args()

    kind, auto_profile = classify_target(args.target)
    profile = auto_profile if args.profile == "auto" else args.profile
    today = datetime.now().strftime("%Y%m%d")
    slug = slugify(Path(args.target).stem if Path(args.target).exists() else urlparse(args.target if "://" in args.target else f"https://{args.target}").hostname or args.target)
    if kind == "wikipedia":
        slug = slugify(unquote(args.target.split("/wiki/", 1)[-1]))
    elif kind in ("github", "huggingface"):
        slug = slugify("-".join(p for p in urlparse(args.target).path.split("/") if p)[:40])

    raw_dir = RAW_DIR / f"ingest_{today}_{slug}"

    # 1. Delegações diretas para scripts existentes
    if kind == "local_doc":
        cmd = ["uv", "run", str(SCRIPT_DIR / "doc_to_markdown.py"), args.target]
        if args.hybrid:
            cmd.append("--hybrid")
        if args.full:
            cmd.append("--full")
        if args.output:
            cmd.extend(["-o", args.output])
        if not args.no_index:
            cmd.append("--index")
        res = subprocess.run(cmd, cwd=str(REPO_ROOT))
        sys.exit(res.returncode)

    if kind == "youtube":
        res = subprocess.run(["uv", "run", str(SCRIPT_DIR / "yt_transcribe_and_catalog.py"), args.target], cwd=str(REPO_ROOT))
        if res.returncode == 0 and not args.no_index:
            subprocess.run(["uv", "run", str(SCRIPT_DIR / "lakehouse_index.py"), "build"], cwd=str(REPO_ROOT))
        sys.exit(res.returncode)

    if kind == "instagram":
        if not args.allow_apify:
            print("[INFO] Instagram detectado. Use --allow-apify ou chame diretamente scripts/utilitarios/ig_ingest.py.")
            write_manifest(raw_dir, {"target": args.target, "kind": kind, "status": "skipped_apify_not_enabled"})
            return
        cmd = ["uv", "run", str(SCRIPT_DIR / "ig_ingest.py"), args.target]
        if args.no_index:
            cmd.append("--no-index")
        res = subprocess.run(cmd, cwd=str(REPO_ROOT))
        if res.returncode == 2:
            write_manifest(raw_dir, {
                "target": args.target,
                "kind": kind,
                "status": "blocked",
                "blocked_reason": "auth_or_age_gate",
                "policy": "sem bypass de login ou restrição de idade",
            })
        sys.exit(res.returncode)

    if kind == "local_media":
        if args.transcribe_engine == "gemini":
            cmd = ["uv", "run", str(SCRIPT_DIR / "audio_transcribe.py"), args.target]
            if args.output:
                cmd.extend(["-o", args.output])
            if args.no_index:
                cmd.append("--no-index")
            res = subprocess.run(cmd, cwd=str(REPO_ROOT))
            sys.exit(res.returncode)
        p = Path(args.target)
        raw_dir.mkdir(parents=True, exist_ok=True)
        size_mb = round(p.stat().st_size / (1024 * 1024), 2)
        manifest = {
            "target": str(p.resolve()),
            "kind": kind,
            "profile": profile,
            "size_mb": size_mb,
            "transcribe_engine": args.transcribe_engine,
            "status": "pending_transcription",
            "options_available": ["gemini (gemini-transcribe-1 via audio_transcribe.py)"],
        }
        write_manifest(raw_dir, manifest)
        out_path = Path(args.output) if args.output else (DEFAULT_RECURSOS_DIR / f"media-{slug}.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fm = {
            "id": f"MEDIA-{slug.upper()[:24]}",
            "resource_type": "video" if p.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"} else "document",
            "title": p.stem.replace("_", " ").replace("-", " ").title(),
            "source_file": str(p.name),
            "status": "pendente_transcricao",
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "tags": ["midia-local", "transcricao-pendente"],
        }
        out_path.write_text(
            "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n"
            + f"# Mídia Local: `{p.name}` ({size_mb} MB)\n\n"
            + f"- **Motor solicitado:** `{args.transcribe_engine}` (use `--transcribe-engine gemini` ou `audio_transcribe.py`)\n"
            + f"- **Manifest Bronze:** `{raw_dir.as_posix()}/manifest.json`\n",
            encoding="utf-8",
        )
        print(f"[OK] Stub de mídia local registrado: {out_path} (motor={args.transcribe_engine})")
        return

    # 2. Alvos Web
    url = args.target if re.match(r"^https?://", args.target, re.I) else f"https://{args.target}"
    raw_dir.mkdir(parents=True, exist_ok=True)

    if kind == "wikipedia":
        result = fetch_wikipedia(url)
    elif kind == "github":
        result = fetch_github(url)
    elif kind == "huggingface":
        result = fetch_huggingface(url)
    elif kind == "reddit":
        result = fetch_reddit(url)
    elif kind == "social_other":
        result = fetch_social_other(url)
    else:
        result = fetch_web_cascade(url, raw_dir=raw_dir)

    (raw_dir / "raw_content.md").write_text(str(result.get("body") or ""), encoding="utf-8")

    run_intel = args.intel or profile == "deep" or (args.profile == "auto" and kind == "website_company")
    intel_summary_md = ""
    intel_data: dict[str, Any] = {}
    if run_intel and kind not in ("wikipedia", "local_doc", "local_media", "youtube"):
        try:
            import site_company_intel

            intel_data = site_company_intel.run_site_company_intel(
                url,
                output_path=raw_dir / "intel_summary.md",
                rebuild_index=False,
                raw_subdir=raw_dir,
            )
            result.setdefault("engines_used", []).append("site_company_intel")
            intel_md_full = (raw_dir / "intel_summary.md").read_text(encoding="utf-8")
            # Remove frontmatter do embed
            intel_summary_md = intel_md_full.split("---", 2)[2].strip() if intel_md_full.startswith("---") else intel_md_full
        except Exception as e:
            result.setdefault("fallbacks_triggered", []).append(f"intel_error:{str(e)[:80]}")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "target": url,
        "kind": kind,
        "profile": profile,
        "status": result.get("status"),
        "blocked_reason": result.get("blocked_reason", ""),
        "needs_mcp_fallback": result.get("needs_mcp_fallback", []),
        "engines_used": result.get("engines_used", []),
        "fallbacks_triggered": result.get("fallbacks_triggered", []),
        "intel_ran": bool(intel_data),
        "doc_links_found": len(result.get("doc_links") or []),
    }
    write_manifest(raw_dir, manifest)

    try:
        raw_rel = raw_dir.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        raw_rel = str(raw_dir)

    res_type = "research" if (run_intel and kind in ("website_company", "website_article")) else str(result.get("resource_type") or "website")
    default_dir = DEFAULT_PESQUISAS_DIR if res_type == "research" else DEFAULT_RECURSOS_DIR
    out_path = Path(args.output) if args.output else (default_dir / f"{slug}.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fm: dict[str, Any] = {
        "id": f"ING-{slug.upper()[:24]}",
        "resource_type": res_type,
        "title": str(result.get("title") or slug),
        "url": url,
        "kind": kind,
        "profile": profile,
        "engines_used": result.get("engines_used", []),
        "fallbacks_triggered": result.get("fallbacks_triggered", []),
        "raw_dir": raw_rel,
        "status": "ativo" if result.get("status") == "ok" else "pendente_fallback",
        "created_at": datetime.now().strftime("%Y-%m-%d"),
        "topics": result.get("topics") or ["web"],
        "tags": ["ingest-router", kind, profile],
    }
    if res_type == "research":
        fm["niche"] = kind
        fm["target_markets"] = ["BR"] if urlparse(url).hostname and str(urlparse(url).hostname).endswith(".br") else ["Global"]
        fm["currency"] = "BRL" if "BR" in fm["target_markets"] else "USD"
        fm["sources"] = result.get("engines_used", [])

    parts = [
        "---",
        yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip(),
        "---",
        "",
        f"# {fm['title']}",
        "",
        f"- **URL:** [{url}]({url})",
        f"- **Classificação:** `{kind}` | **Perfil:** `{profile}` | **Status:** `{result.get('status')}`",
        f"- **Motores usados:** {', '.join(f'`{e}`' for e in result.get('engines_used', []))}",
        f"- **Fallbacks acionados:** {', '.join(f'`{f}`' for f in result.get('fallbacks_triggered', [])) or 'nenhum'}",
        f"- **Bronze Raw:** `{raw_rel}/manifest.json`",
        "",
    ]
    if result.get("doc_links"):
        parts.append("## Anexos / Documentos Descobertos na Página")
        for dl in result["doc_links"][:15]:
            parts.append(f"- {dl}")
        parts.append("")
    if intel_summary_md:
        parts.extend(["---", "", "## Inteligência 360° Acoplada", "", intel_summary_md, ""])
    parts.extend([
        "---",
        "",
        "## Conteúdo Extraído",
        "",
        str(result.get("body") or "*(sem conteúdo extraído)*"),
        "",
        "---",
        "",
        build_fallback_table(result.get("needs_mcp_fallback")),
        "",
        "## Conexões",
        "- [[dashboards/Lakehouse-Recursos.base]]",
        "",
    ])

    out_path.write_text("\n".join(parts), encoding="utf-8")
    print(f"[OK] Ingestão concluída: {out_path}")
    print(
        f"     kind={kind} | profile={profile} | status={result.get('status')} | "
        f"engines={result.get('engines_used')} | intel={bool(intel_data)}"
    )

    if not args.no_index:
        subprocess.run(["uv", "run", str(SCRIPT_DIR / "lakehouse_index.py"), "build"], cwd=str(REPO_ROOT))


if __name__ == "__main__":
    main()
