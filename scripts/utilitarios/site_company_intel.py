# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "httpx>=0.27.0",
#     "beautifulsoup4>=4.12.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
site_company_intel.py - Raio-X 360° de Sites e Empresas (Startuzeiro v2.1).

Camada Tier 0 ($0, zero API key) + enriquecimento B2B opcional (--enrich-optional):
- RDAP (idade do domínio, registrar, expiração, nameservers)
- DNS via Cloudflare DoH (A, NS, MX, TXT, SPF, DMARC, verificações SaaS)
- Certificate Transparency (crt.sh) para subdomínios públicos
- HTML/Headers/Meta/JSON-LD + Tech Stack + Checkout/Pagamentos + Analytics/CRM + Links sociais
- Loja Shopify pública (/products.json?limit=5) se detectado Shopify
- robots.txt (bots de IA + sitemaps), sitemap.xml, llms.txt e rotas comerciais (/pricing, /careers, etc.)
- Histórico Wayback Machine CDX (snapshots mensais + comparação de home e /pricing)
- Registros empresariais multi-país ($0): BrasilAPI (CNPJ+QSA), GLEIF LEI (Global), SEC EDGAR (EUA), GitHub API
- Enriquecimento B2B opcional (--enrich-optional): Hunter, Exa, Apollo (somente se chave válida existir no env/.env)

Uso:
  uv run scripts/utilitarios/site_company_intel.py "https://stripe.com"
  uv run scripts/utilitarios/site_company_intel.py "empresa.com.br" --cnpj "00.000.000/0001-91"
  uv run scripts/utilitarios/site_company_intel.py "https://exemplo.com" --enrich-optional -o "pesquisas/concorrentes/INTEL-exemplo.md"
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx
import yaml
from bs4 import BeautifulSoup

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_PATH = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "datasets" / "raw"
SEC_CACHE_PATH = RAW_DIR / "_cache" / "sec_tickers.json"
DEFAULT_OUT_DIR = REPO_ROOT / "pesquisas" / "concorrentes"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
}
SEC_HEADERS = {
    "User-Agent": "StartuzeiroResearchLab/2.1 (research@startuzeiro.local)",
    "Accept": "application/json",
}

COMPOUND_TLDS = {
    "com.br", "org.br", "net.br", "gov.br", "edu.br", "mil.br", "adv.br", "ind.br", "tec.br", "app.br", "dev.br",
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk",
    "com.au", "net.au", "org.au", "gov.au",
    "co.jp", "ne.jp", "or.jp", "go.jp",
    "com.mx", "com.ar", "com.co", "com.cl", "com.pe", "com.pt", "com.es",
    "co.nz", "co.za", "co.in", "co.il", "co.kr",
}

COMMERCIAL_PATHS = [
    "/pricing", "/plans", "/about", "/careers", "/jobs", "/blog", "/changelog",
    "/docs", "/affiliates", "/partners", "/integrations", "/security", "/terms", "/privacy",
]

AI_BOTS = ["GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "CCBot", "Google-Extended", "Applebot-Extended"]

INTERESTING_SUBDOMAIN_PREFIXES = (
    "app", "api", "docs", "doc", "status", "affiliate", "affiliates", "partner", "partners",
    "blog", "shop", "store", "portal", "staging", "admin", "dashboard", "auth", "help", "support", "dev", "beta",
)

TXT_SAAS_SIGNALS: dict[str, list[str]] = {
    "Stripe": ["stripe-verification"],
    "HubSpot": ["hubspot-developer-verification", "hs-verification"],
    "Google Search Console / Workspace": ["google-site-verification", "_spf.google.com"],
    "Meta / Facebook Business": ["facebook-domain-verification"],
    "Atlassian": ["atlassian-domain-verification"],
    "Notion": ["notion-domain-verification"],
    "Brevo / Sendinblue": ["brevo-code", "sendinblue-code"],
    "Mailgun": ["mailgun.org"],
    "Postmark": ["postmark"],
    "DocuSign": ["docusign"],
    "Shopify": ["shopify-verification"],
    "Vercel": ["vc-domain-verify", "vercel"],
    "Cloudflare": ["cloudflare"],
    "Apple Business": ["apple-domain-verification"],
    "Microsoft 365": ["ms=", "protection.outlook.com"],
    "Slack": ["slack-domain-verification"],
    "Linear": ["linear-domain-verification"],
    "Zendesk": ["zendesk"],
    "Klaviyo": ["klaviyo-site-verification"],
    "Intercom": ["intercom"],
}

STACK_PATTERNS: dict[str, dict[str, list[str]]] = {
    "frameworks_cms": {
        "Next.js": [r"/_next/", r"__NEXT_DATA__", r"next-head-count"],
        "Nuxt": [r"/_nuxt/", r"__NUXT__"],
        "Astro": [r"astro-island", r"/_astro/"],
        "React/Vite": [r"data-reactroot", r"/@vite/", r"vite-plugin"],
        "Webflow": [r"website-files\.com", r"webflow\.js", r"data-wf-page"],
        "Framer": [r"framerusercontent\.com", r"framer-body", r"generator[^>]+framer"],
        "WordPress": [r"/wp-content/", r"/wp-includes/", r"generator[\"']?\s+content=[\"']wordpress"],
        "WooCommerce": [r"/plugins/woocommerce/", r"wc-blocks-", r"woocommerce-js", r"generator[\"']?\s+content=[\"']woocommerce"],
        "Shopify": [r"cdn\.shopify\.com", r"shopify\.theme\s*=", r"x-shopify-stage"],
        "Wix": [r"static\.wixstatic\.com", r"wix-code-sdk"],
        "Squarespace": [r"static1\.squarespace\.com", r"squarespace-cdn\.com"],
        "Ghost": [r"generator[\"']?\s+content=[\"']ghost", r"/ghost/api/"],
        "Bubble": [r"cdn\.bubble\.io", r"bubble_page_load"],
        "Cloudflare": [r"cf-ray:", r"cloudflareinsights\.com", r"__cf_bm"],
        "Vercel": [r"x-vercel-id:", r"vercel-insights"],
        "Netlify": [r"x-nf-request-id:"],
        "AWS CloudFront": [r"x-amz-cf-id:", r"d[a-z0-9]+\.cloudfront\.net"],
    },
    "payments": {
        "Stripe": [r"js\.stripe\.com", r"checkout\.stripe\.com", r"billing\.stripe\.com"],
        "Paddle": [r"cdn\.paddle\.com", r"paddle\.js", r"buy\.paddle\.com"],
        "Lemon Squeezy": [r"assets\.lemonsqueezy\.com", r"app\.lemonsqueezy\.com/js"],
        "Whop": [r"whop\.com/checkout", r"assets\.whop\.com"],
        "Hotmart": [r"pay\.hotmart\.com", r"hotmart\.com/pt-br/marketplace/produtos"],
        "Kiwify": [r"pay\.kiwify\.com\.br"],
        "Gumroad": [r"gumroad\.com/js/", r"gumroad\.com/l/", r"assets\.gumroad\.com"],
        "PayPal": [r"paypal\.com/sdk", r"paypalobjects\.com/api"],
        "Mercado Pago": [r"sdk\.mercadopago\.com", r"mercadopago\.com\.br/checkout"],
        "PagSeguro": [r"assets\.pagseguro\.com\.br", r"stc\.pagseguro\.uol\.com\.br"],
        "Asaas": [r"asaas\.com/api", r"asaas\.com/c/"],
        "Google AdSense": [r"pagead2\.googlesyndication\.com", r"adsbygoogle"],
    },
    "analytics_crm": {
        "Google Analytics / GTM": [r"googletagmanager\.com", r"google-analytics\.com", r"gtag\("],
        "Meta Pixel": [r"connect\.facebook\.net/.*/fbevents\.js", r"fbq\("],
        "TikTok Pixel": [r"analytics\.tiktok\.com", r"ttq\.load"],
        "LinkedIn Insight": [r"snap\.licdn\.com", r"_linkedin_partner_id"],
        "PostHog": [r"posthog\.com", r"us\.i\.posthog\.com", r"eu\.i\.posthog\.com"],
        "Plausible": [r"plausible\.io/js/"],
        "Hotjar": [r"static\.hotjar\.com", r"hjSetting"],
        "Microsoft Clarity": [r"clarity\.ms/tag/"],
        "Mixpanel": [r"cdn\.mxpnl\.com", r"mixpanel\.init"],
        "Segment": [r"cdn\.segment\.com", r"analytics\.js"],
        "Intercom": [r"widget\.intercom\.io", r"intercomSettings"],
        "Crisp": [r"client\.crisp\.chat"],
        "Zendesk": [r"static\.zdassets\.com", r"zopim"],
        "Drift": [r"js\.driftt\.com"],
        "HubSpot": [r"js\.hs-scripts\.com", r"hs-analytics\.net"],
        "Klaviyo": [r"static\.klaviyo\.com"],
    },
}

CHALLENGE_MARKERS = (
    "just a moment...",
    "checking your browser",
    "cf-challenge",
    "attention required! | cloudflare",
    "verify you are human",
    "access denied",
    "captcha",
)


def is_placeholder(val: str) -> bool:
    return not val or bool(re.match(r"^(sua_|seu_|your_|<)", val.strip(), re.IGNORECASE))


def load_env_value(key: str) -> str:
    env_val = os.environ.get(key, "").strip()
    if env_val and not is_placeholder(env_val):
        return env_val
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            if k.strip() == key:
                val = v.strip().strip('"').strip("'")
                if not is_placeholder(val):
                    return val
    return ""


def find_scrapling_exe() -> str | None:
    found = shutil.which("scrapling")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / ("scrapling.exe" if sys.platform == "win32" else "scrapling")
    return str(candidate) if candidate.exists() else None


def normalize_target(raw: str) -> dict[str, str]:
    s = raw.strip()
    if not re.match(r"^https?://", s, re.IGNORECASE):
        s = f"https://{s}"
    parsed = urlparse(s)
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        raise ValueError(f"URL ou domínio inválido: {raw}")
    parts = hostname.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in COMPOUND_TLDS:
        root_domain = ".".join(parts[-3:])
    elif len(parts) >= 2:
        root_domain = ".".join(parts[-2:])
    else:
        root_domain = hostname
    base_url = f"{parsed.scheme or 'https'}://{hostname}"
    slug = re.sub(r"[^a-z0-9]+", "-", root_domain).strip("-") or "site"
    return {
        "input": raw,
        "url": s,
        "base_url": base_url,
        "hostname": hostname,
        "root_domain": root_domain,
        "slug": slug,
    }


def is_valid_cnpj(cnpj: str) -> bool:
    digits = re.sub(r"\D", "", cnpj)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False

    def calc_dv(base: str, weights: list[int]) -> str:
        total = sum(int(d) * w for d, w in zip(base, weights))
        rem = total % 11
        return "0" if rem < 2 else str(11 - rem)

    dv1 = calc_dv(digits[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    dv2 = calc_dv(digits[:12] + dv1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digits[-2:] == dv1 + dv2


def fetch_with_scrapling(url: str, mode: str = "get", timeout_sec: int = 30) -> tuple[bool, str, str]:
    exe = find_scrapling_exe()
    if not exe:
        return False, "", "scrapling.exe não encontrado"
    with tempfile.TemporaryDirectory() as td:
        out_file = Path(td) / "page.html"
        if mode == "get":
            cmd = [
                exe, "extract", "get",
                "--impersonate", "chrome",
                "--stealthy-headers",
                "--timeout", str(timeout_sec),
                url, str(out_file),
            ]
        else:
            cmd = [
                exe, "extract", "fetch",
                "--block-ads",
                "--network-idle",
                "--timeout", str(timeout_sec * 1000),
                url, str(out_file),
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
            if res.returncode == 0 and out_file.exists():
                html = out_file.read_text(encoding="utf-8", errors="replace")
                return True, html, ""
            return False, "", (res.stderr or res.stdout or f"exit={res.returncode}")[:300]
        except Exception as e:
            return False, "", str(e)[:300]


def layer_rdap(root_domain: str) -> dict[str, Any]:
    t0 = time.monotonic()
    url = f"https://rdap.org/domain/{root_domain}"
    try:
        r = httpx.get(url, follow_redirects=True, timeout=18.0, headers={"Accept": "application/rdap+json"})
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "url": url, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
        data = r.json()
        events: dict[str, str] = {}
        for ev in data.get("events") or []:
            action = str(ev.get("eventAction") or "").lower()
            date = str(ev.get("eventDate") or "")
            if action and date:
                events[action] = date[:10]
        registrar = ""
        for ent in data.get("entities") or []:
            roles = [str(x).lower() for x in (ent.get("roles") or [])]
            if "registrar" in roles:
                vcard = ent.get("vcardArray") or []
                if len(vcard) == 2 and isinstance(vcard[1], list):
                    for item in vcard[1]:
                        if isinstance(item, list) and len(item) >= 4 and item[0] == "fn":
                            registrar = str(item[3])
                            break
                if not registrar:
                    registrar = str(ent.get("handle") or "")
                break
        ns = [str(n.get("ldhName") or "").lower() for n in (data.get("nameservers") or []) if n.get("ldhName")]
        return {
            "status": "ok",
            "url": url,
            "ldh_name": data.get("ldhName") or root_domain,
            "registrar": registrar,
            "created": events.get("registration", ""),
            "updated": events.get("last changed", events.get("last update of rdap database", "")),
            "expires": events.get("expiration", ""),
            "nameservers": sorted(set(ns)),
            "domain_status": data.get("status") or [],
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }
    except Exception as e:
        return {"status": "error", "url": url, "error": str(e)[:250], "elapsed_ms": int((time.monotonic() - t0) * 1000)}


def _doh_query(client: httpx.Client, name: str, rtype: str) -> list[str]:
    r = client.get(
        "https://cloudflare-dns.com/dns-query",
        params={"name": name, "type": rtype},
        headers={"Accept": "application/dns-json"},
        timeout=15.0,
    )
    if r.status_code != 200:
        return []
    answers = r.json().get("Answer") or []
    return [str(a.get("data") or "").strip().strip('"') for a in answers if a.get("data")]


def detect_email_provider(mx_records: list[str]) -> str:
    joined = " ".join(mx_records).lower()
    if "google.com" in joined or "googlemail.com" in joined:
        return "Google Workspace"
    if "outlook.com" in joined or "protection.outlook" in joined:
        return "Microsoft 365"
    if "zoho." in joined:
        return "Zoho Mail"
    if "protonmail" in joined or "proton.ch" in joined:
        return "Proton Mail"
    if "fastmail" in joined or "messagingengine" in joined:
        return "Fastmail"
    if "amazonses" in joined or "inbound-smtp." in joined:
        return "Amazon SES"
    if "route.mx.cloudflare" in joined:
        return "Cloudflare Email Routing"
    if "mimecast" in joined:
        return "Mimecast"
    if "barracuda" in joined:
        return "Barracuda"
    return "Outro / Custom" if mx_records else "Não detectado"


def layer_dns(root_domain: str) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        with httpx.Client(timeout=15.0) as client:
            a_rec = _doh_query(client, root_domain, "A")
            ns_rec = _doh_query(client, root_domain, "NS")
            mx_rec = _doh_query(client, root_domain, "MX")
            txt_rec = _doh_query(client, root_domain, "TXT")
            dmarc_rec = _doh_query(client, f"_dmarc.{root_domain}", "TXT")
        spf = [t for t in txt_rec if "v=spf1" in t.lower()]
        txt_joined = " ".join(txt_rec).lower()
        saas_signals = sorted(
            name for name, markers in TXT_SAAS_SIGNALS.items() if any(m in txt_joined for m in markers)
        )
        return {
            "status": "ok",
            "source": "cloudflare-dns.com/dns-query",
            "a": a_rec[:10],
            "ns": sorted(set(x.rstrip(".").lower() for x in ns_rec)),
            "mx": mx_rec[:10],
            "email_provider": detect_email_provider(mx_rec),
            "spf": spf[:3],
            "dmarc": dmarc_rec[:3],
            "txt_count": len(txt_rec),
            "txt_saas_signals": saas_signals,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)[:250], "elapsed_ms": int((time.monotonic() - t0) * 1000)}


def layer_crtsh(root_domain: str) -> dict[str, Any]:
    t0 = time.monotonic()
    url = f"https://crt.sh/?q=%25.{root_domain}&output=json"
    try:
        r = httpx.get(url, timeout=22.0, headers={"User-Agent": BROWSER_HEADERS["User-Agent"]})
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "url": url, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
        data = r.json()
        subs: set[str] = set()
        for row in data:
            nv = str(row.get("name_value") or "")
            for line in nv.splitlines():
                host = line.strip().lower().lstrip("*.")
                if host and host.endswith(root_domain) and host != root_domain:
                    subs.add(host)
        sorted_subs = sorted(subs)
        interesting = [
            s for s in sorted_subs
            if s.split(".")[0] in INTERESTING_SUBDOMAIN_PREFIXES
        ]
        return {
            "status": "ok",
            "url": url,
            "total_unique": len(sorted_subs),
            "interesting": interesting[:30],
            "sample": sorted_subs[:50],
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }
    except Exception as e:
        return {"status": "error", "url": url, "error": str(e)[:250], "elapsed_ms": int((time.monotonic() - t0) * 1000)}


def detect_stack(html: str, headers: dict[str, str]) -> dict[str, list[str]]:
    header_blob = "\n".join(f"{k}: {v}" for k, v in headers.items())
    corpus = f"{header_blob}\n{html}"
    out: dict[str, list[str]] = {}
    for group, mapping in STACK_PATTERNS.items():
        found = [name for name, patterns in mapping.items() if any(re.search(p, corpus, re.IGNORECASE) for p in patterns)]
        out[group] = sorted(found)
    return out


def parse_json_ld(soup: BeautifulSoup) -> dict[str, Any]:
    types: set[str] = set()
    offers: list[dict[str, str]] = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = (tag.string or tag.get_text() or "").strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        items = obj if isinstance(obj, list) else (obj.get("@graph") if isinstance(obj, dict) and isinstance(obj.get("@graph"), list) else [obj])
        for it in items:
            if not isinstance(it, dict):
                continue
            t = it.get("@type")
            if isinstance(t, list):
                types.update(str(x) for x in t)
            elif t:
                types.add(str(t))
            off = it.get("offers")
            off_list = off if isinstance(off, list) else ([off] if isinstance(off, dict) else [])
            for o in off_list[:5]:
                if isinstance(o, dict) and (o.get("price") is not None or o.get("lowPrice") is not None):
                    offers.append({
                        "type": str(t or ""),
                        "name": str(it.get("name") or "")[:80],
                        "price": str(o.get("price") if o.get("price") is not None else o.get("lowPrice")),
                        "currency": str(o.get("priceCurrency") or ""),
                    })
    return {"types": sorted(types), "offers": offers[:10]}


def extract_social_links(soup: BeautifulSoup, base_url: str) -> dict[str, str]:
    social_domains = {
        "instagram": "instagram.com/",
        "x": ("x.com/", "twitter.com/"),
        "linkedin": "linkedin.com/",
        "youtube": "youtube.com/",
        "tiktok": "tiktok.com/",
        "github": "github.com/",
    }
    found: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"].strip())
        hl = href.lower()
        for plat, needles in social_domains.items():
            if plat in found:
                continue
            needle_tuple = needles if isinstance(needles, tuple) else (needles,)
            if any(n in hl for n in needle_tuple) and not any(skip in hl for skip in ("/intent/", "/share", "sharer")):
                found[plat] = href
    return found


def find_cnpjs_in_text(text: str) -> list[str]:
    candidates = re.findall(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", text)
    valid: list[str] = []
    for c in candidates:
        d = re.sub(r"\D", "", c)
        if is_valid_cnpj(d) and d not in valid:
            valid.append(d)
    return valid[:5]


def layer_home_and_stack(target_url: str, base_url: str) -> tuple[dict[str, Any], str]:
    t0 = time.monotonic()
    engine = "http"
    html = ""
    headers: dict[str, str] = {}
    http_status = 0
    final_url = target_url
    error = ""
    fallbacks: list[str] = []

    try:
        r = httpx.get(target_url, headers=BROWSER_HEADERS, follow_redirects=True, timeout=20.0)
        http_status = r.status_code
        final_url = str(r.url)
        headers = {k.lower(): v for k, v in r.headers.items()}
        html = r.text or ""
    except Exception as e:
        error = str(e)[:250]

    low_html = html.lower()
    is_blocked = http_status in (0, 403, 429, 503) or any(m in low_html[:5000] for m in CHALLENGE_MARKERS) or len(html.strip()) < 250
    if is_blocked:
        fallbacks.append("scrapling_get")
        ok, sc_html, sc_err = fetch_with_scrapling(target_url, mode="get", timeout_sec=25)
        if ok and len(sc_html.strip()) >= 250 and not any(m in sc_html.lower()[:5000] for m in CHALLENGE_MARKERS):
            html = sc_html
            engine = "scrapling_get"
            error = ""
        else:
            fallbacks.append("scrapling_fetch")
            ok2, sc_html2, sc_err2 = fetch_with_scrapling(target_url, mode="fetch", timeout_sec=30)
            if ok2 and len(sc_html2.strip()) >= 250:
                html = sc_html2
                engine = "scrapling_fetch"
                error = ""
            else:
                error = error or sc_err2 or sc_err

    if not html:
        return {
            "status": "error",
            "engine": engine,
            "http_status": http_status,
            "final_url": final_url,
            "fallbacks": fallbacks,
            "error": error or "sem HTML retornado",
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }, ""

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta_desc = ""
    md_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if md_tag and md_tag.get("content"):
        meta_desc = str(md_tag["content"]).strip()
    canonical = ""
    can_tag = soup.find("link", attrs={"rel": re.compile("canonical", re.I)})
    if can_tag and can_tag.get("href"):
        canonical = str(can_tag["href"]).strip()
    og = {}
    for mt in soup.find_all("meta", attrs={"property": re.compile("^og:", re.I)}):
        prop = str(mt.get("property") or "").lower()
        if prop and mt.get("content"):
            og[prop] = str(mt["content"]).strip()[:200]

    infra_header_keys = ("server", "x-powered-by", "cf-ray", "x-vercel-id", "x-shopify-stage", "x-amz-cf-id", "via", "x-nf-request-id")
    infra_headers = {k: headers[k] for k in infra_header_keys if k in headers}

    stack = detect_stack(html, headers)
    json_ld = parse_json_ld(soup)
    socials = extract_social_links(soup, final_url)
    visible_text = soup.get_text(" ", strip=True)
    detected_cnpjs = find_cnpjs_in_text(visible_text)
    blocked_challenge = any(m in visible_text.lower()[:2000] for m in CHALLENGE_MARKERS)

    shopify_products: list[dict[str, Any]] = []
    if "Shopify" in stack.get("frameworks_cms", []):
        try:
            sr = httpx.get(f"{base_url}/products.json?limit=5", headers=BROWSER_HEADERS, timeout=12.0)
            if sr.status_code == 200:
                for prod in (sr.json().get("products") or [])[:5]:
                    variants = prod.get("variants") or []
                    prices = [v.get("price") for v in variants if v.get("price")]
                    shopify_products.append({
                        "title": str(prod.get("title") or "")[:80],
                        "vendor": str(prod.get("vendor") or ""),
                        "price_sample": prices[0] if prices else "",
                    })
        except Exception:
            pass

    result = {
        "status": "blocked_challenge" if blocked_challenge else "ok",
        "engine": engine,
        "fallbacks": fallbacks,
        "http_status": http_status,
        "final_url": final_url,
        "title": title,
        "meta_description": meta_desc,
        "canonical": canonical,
        "og": og,
        "infra_headers": infra_headers,
        "stack": stack,
        "json_ld": json_ld,
        "social_links": socials,
        "detected_cnpjs": detected_cnpjs,
        "shopify_products_sample": shopify_products,
        "html_chars": len(html),
        "elapsed_ms": int((time.monotonic() - t0) * 1000),
    }
    if error:
        result["error"] = error
    return result, html


def layer_site_files_and_routes(base_url: str) -> dict[str, Any]:
    t0 = time.monotonic()
    out: dict[str, Any] = {
        "robots": {"present": False, "sitemaps": [], "ai_bots": {}},
        "sitemap": {"present": False, "type": "", "count": 0, "sample": []},
        "llms_txt": {"present": False, "preview": ""},
        "commercial_routes": {},
    }
    with httpx.Client(headers=BROWSER_HEADERS, follow_redirects=True, timeout=12.0) as client:
        # robots.txt
        try:
            r = client.get(f"{base_url}/robots.txt")
            if r.status_code == 200 and "text" in r.headers.get("content-type", "text").lower() and "<html" not in r.text[:200].lower():
                txt = r.text
                out["robots"]["present"] = True
                sitemaps = re.findall(r"(?im)^sitemap:\s*(\S+)", txt)
                out["robots"]["sitemaps"] = sitemaps[:10]
                cur_agents: list[str] = []
                bot_rules: dict[str, list[str]] = {}
                for raw_ln in txt.splitlines():
                    ln = raw_ln.split("#", 1)[0].strip()
                    if not ln or ":" not in ln:
                        continue
                    k, v = [p.strip() for p in ln.split(":", 1)]
                    kl = k.lower()
                    if kl == "user-agent":
                        cur_agents = [v]
                    elif kl in ("disallow", "allow"):
                        for b in AI_BOTS:
                            if any(a.lower() == b.lower() for a in cur_agents):
                                bot_rules.setdefault(b, []).append(f"{k}: {v}")
                out["robots"]["ai_bots"] = bot_rules
        except Exception:
            pass

        # sitemap.xml
        sm_url = out["robots"]["sitemaps"][0] if out["robots"]["sitemaps"] else f"{base_url}/sitemap.xml"
        try:
            r = client.get(sm_url)
            if r.status_code == 200 and ("<urlset" in r.text[:1000] or "<sitemapindex" in r.text[:1000]):
                locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
                out["sitemap"] = {
                    "present": True,
                    "url": sm_url,
                    "type": "sitemapindex" if "<sitemapindex" in r.text[:1000] else "urlset",
                    "count": len(locs),
                    "sample": locs[:10],
                }
        except Exception:
            pass

        # llms.txt
        try:
            r = client.get(f"{base_url}/llms.txt")
            if r.status_code == 200 and "<html" not in r.text[:250].lower() and len(r.text.strip()) > 20:
                out["llms_txt"] = {
                    "present": True,
                    "chars": len(r.text),
                    "preview": r.text.strip()[:400],
                }
        except Exception:
            pass

    def probe_route(path: str) -> tuple[str, dict[str, Any]]:
        url = f"{base_url}{path}"
        try:
            r = httpx.head(url, headers=BROWSER_HEADERS, follow_redirects=True, timeout=8.0)
            code = r.status_code
            if code in (405, 403, 400):
                with httpx.stream("GET", url, headers=BROWSER_HEADERS, follow_redirects=True, timeout=8.0) as rg:
                    code = rg.status_code
                    final = str(rg.url)
            else:
                final = str(r.url)
            return path, {"status": code, "exists": 200 <= code < 400, "url": final}
        except Exception as e:
            return path, {"status": 0, "exists": False, "error": str(e)[:100]}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for path, info in ex.map(probe_route, COMMERCIAL_PATHS):
            out["commercial_routes"][path] = info

    out["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    return out


def layer_wayback(root_domain: str, has_pricing: bool) -> dict[str, Any]:
    t0 = time.monotonic()
    cdx = "https://web.archive.org/cdx/search/cdx"
    try:
        r = httpx.get(
            cdx,
            params={
                "url": root_domain,
                "output": "json",
                "fl": "timestamp,statuscode,original",
                "filter": "statuscode:200",
                "collapse": "timestamp:6",
                "limit": -24,
            },
            timeout=20.0,
        )
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
        rows = r.json()
        if not rows or len(rows) < 2:
            return {"status": "empty", "snapshots": 0, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
        snaps = rows[1:]
        first_ts = snaps[0][0]
        last_ts = snaps[-1][0]
        res: dict[str, Any] = {
            "status": "ok",
            "snapshots_monthly_sampled": len(snaps),
            "first_sample": f"{first_ts[:4]}-{first_ts[4:6]}-{first_ts[6:8]}",
            "last_sample": f"{last_ts[:4]}-{last_ts[4:6]}-{last_ts[6:8]}",
            "first_home_url": f"https://web.archive.org/web/{first_ts}/{snaps[0][2]}",
            "last_home_url": f"https://web.archive.org/web/{last_ts}/{snaps[-1][2]}",
            "pricing_history": [],
        }
        if has_pricing:
            try:
                rp = httpx.get(
                    cdx,
                    params={
                        "url": f"{root_domain}/pricing",
                        "output": "json",
                        "fl": "timestamp,statuscode,original",
                        "filter": "statuscode:200",
                        "collapse": "timestamp:6",
                        "limit": -12,
                    },
                    timeout=18.0,
                )
                if rp.status_code == 200:
                    prows = rp.json()
                    if len(prows) >= 2:
                        res["pricing_history"] = [
                            {
                                "date": f"{x[0][:4]}-{x[0][4:6]}-{x[0][6:8]}",
                                "url": f"https://web.archive.org/web/{x[0]}/{x[2]}",
                            }
                            for x in prows[1:]
                        ]
            except Exception:
                pass
        res["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
        return res
    except Exception as e:
        return {"status": "error", "error": str(e)[:250], "elapsed_ms": int((time.monotonic() - t0) * 1000)}


def layer_brasilapi_cnpj(cnpj_digits: str) -> dict[str, Any]:
    url = f"https://brasilapi.com.br/api/cnpj/v1/{cnpj_digits}"
    try:
        r = httpx.get(url, timeout=18.0)
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "url": url}
        d = r.json()
        qsa = [
            {
                "nome": s.get("nome_socio") or "",
                "qualificacao": s.get("qualificacao_socio") or "",
                "faixa_etaria": s.get("faixa_etaria") or "",
            }
            for s in (d.get("qsa") or [])[:15]
        ]
        return {
            "status": "ok",
            "url": url,
            "cnpj": cnpj_digits,
            "razao_social": d.get("razao_social") or "",
            "nome_fantasia": d.get("nome_fantasia") or "",
            "situacao": d.get("descricao_situacao_cadastral") or "",
            "abertura": d.get("data_inicio_atividade") or "",
            "porte": d.get("porte") or "",
            "capital_social": d.get("capital_social"),
            "cnae_principal": f"{d.get('cnae_fiscal', '')} - {d.get('cnae_fiscal_descricao', '')}",
            "municipio_uf": f"{d.get('municipio', '')}/{d.get('uf', '')}",
            "qsa": qsa,
        }
    except Exception as e:
        return {"status": "error", "url": url, "error": str(e)[:250]}


def layer_gleif(company_name: str) -> dict[str, Any]:
    if not company_name:
        return {"status": "skipped", "reason": "nome não informado"}
    url = f"https://api.gleif.org/api/v1/lei-records?filter[entity.legalName]={quote(company_name)}&page[size]=3"
    try:
        r = httpx.get(url, timeout=18.0, headers={"Accept": "application/vnd.api+json"})
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "url": url}
        items = r.json().get("data") or []
        records = []
        for it in items:
            attr = it.get("attributes") or {}
            ent = attr.get("entity") or {}
            legal = ent.get("legalName") or {}
            addr = ent.get("legalAddress") or {}
            records.append({
                "lei": it.get("id") or "",
                "legal_name": legal.get("name") or "",
                "country": addr.get("country") or "",
                "city": addr.get("city") or "",
                "status": ent.get("status") or "",
            })
        return {"status": "ok", "url": url, "records": records}
    except Exception as e:
        return {"status": "error", "url": url, "error": str(e)[:250]}


def layer_sec_edgar(company_name: str, root_domain: str) -> dict[str, Any]:
    needle_name = re.sub(r"[^a-z0-9]+", " ", company_name.lower()).strip()
    needle_dom = root_domain.split(".")[0].lower()
    if len(needle_dom) < 3 and len(needle_name) < 3:
        return {"status": "skipped"}
    try:
        data: dict[str, Any]
        if SEC_CACHE_PATH.exists() and (time.time() - SEC_CACHE_PATH.stat().st_mtime) < 7 * 86400:
            data = json.loads(SEC_CACHE_PATH.read_text(encoding="utf-8"))
        else:
            r = httpx.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS, timeout=20.0)
            if r.status_code != 200:
                return {"status": "error", "http_status": r.status_code}
            data = r.json()
            SEC_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            SEC_CACHE_PATH.write_text(json.dumps(data), encoding="utf-8")
        matches = []
        for v in data.values():
            title = str(v.get("title") or "")
            t_norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
            t_tokens = set(t_norm.split())
            if (needle_name and (t_norm == needle_name or t_norm.startswith(needle_name + " "))) or (
                len(needle_dom) >= 4 and needle_dom in t_tokens
            ):
                cik = str(v.get("cik_str") or "").zfill(10)
                matches.append({
                    "ticker": v.get("ticker") or "",
                    "title": title,
                    "cik": cik,
                    "url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
                })
                if len(matches) >= 5:
                    break
        return {"status": "ok", "matches": matches}
    except Exception as e:
        return {"status": "error", "error": str(e)[:250]}


def layer_github_org(github_url: str) -> dict[str, Any]:
    if not github_url:
        return {"status": "skipped", "reason": "nenhum link github.com encontrado"}
    parsed = urlparse(github_url)
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return {"status": "skipped"}
    org = parts[0]
    if org.lower() in {"features", "topics", "pricing", "enterprise", "about", "login", "explore"}:
        return {"status": "skipped"}
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "StartuzeiroResearchLab/2.1"}
    gh_tok = load_env_value("GITHUB_TOKEN")
    if gh_tok:
        headers["Authorization"] = f"Bearer {gh_tok}"
    try:
        r = httpx.get(f"https://api.github.com/orgs/{org}", headers=headers, timeout=15.0)
        kind = "org"
        if r.status_code == 404:
            r = httpx.get(f"https://api.github.com/users/{org}", headers=headers, timeout=15.0)
            kind = "user"
        if r.status_code != 200:
            return {"status": "error", "http_status": r.status_code, "org": org}
        info = r.json()
        repos_url = f"https://api.github.com/{'orgs' if kind == 'org' else 'users'}/{org}/repos?per_page=30&sort=pushed"
        rr = httpx.get(repos_url, headers=headers, timeout=15.0)
        top_repos = []
        if rr.status_code == 200:
            repos = sorted(rr.json(), key=lambda x: x.get("stargazers_count", 0), reverse=True)[:5]
            top_repos = [
                {
                    "name": rp.get("full_name"),
                    "stars": rp.get("stargazers_count"),
                    "language": rp.get("language") or "",
                    "url": rp.get("html_url"),
                    "description": (rp.get("description") or "")[:120],
                }
                for rp in repos
            ]
        return {
            "status": "ok",
            "org": org,
            "kind": kind,
            "name": info.get("name") or org,
            "public_repos": info.get("public_repos"),
            "followers": info.get("followers"),
            "url": info.get("html_url") or f"https://github.com/{org}",
            "top_repos": top_repos,
        }
    except Exception as e:
        return {"status": "error", "org": org, "error": str(e)[:250]}


def layer_optional_b2b(root_domain: str, target_url: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # Hunter
    hunter_key = load_env_value("HUNTER_API_KEY")
    if hunter_key:
        try:
            r = httpx.get(
                "https://api.hunter.io/v2/domain-search",
                params={"domain": root_domain, "limit": 5, "api_key": hunter_key},
                timeout=18.0,
            )
            if r.status_code == 200:
                d = r.json().get("data") or {}
                out["hunter"] = {
                    "status": "ok",
                    "pattern": d.get("pattern") or "",
                    "organization": d.get("organization") or "",
                    "emails_count": len(d.get("emails") or []),
                }
            else:
                out["hunter"] = {"status": "error", "http_status": r.status_code}
        except Exception as e:
            out["hunter"] = {"status": "error", "error": str(e)[:200]}
    else:
        out["hunter"] = {"status": "skipped_no_key"}

    # Exa
    exa_key = load_env_value("EXA_API_KEY")
    if exa_key:
        try:
            r = httpx.post(
                "https://api.exa.ai/findSimilar",
                headers={"x-api-key": exa_key, "Content-Type": "application/json"},
                json={"url": target_url, "numResults": 5},
                timeout=20.0,
            )
            if r.status_code == 200:
                out["exa"] = {
                    "status": "ok",
                    "similar": [
                        {"title": x.get("title") or "", "url": x.get("url") or ""}
                        for x in (r.json().get("results") or [])[:5]
                    ],
                }
            else:
                out["exa"] = {"status": "error", "http_status": r.status_code}
        except Exception as e:
            out["exa"] = {"status": "error", "error": str(e)[:200]}
    else:
        out["exa"] = {"status": "skipped_no_key"}

    # Apollo
    apollo_key = load_env_value("APOLLO_API_KEY")
    if apollo_key:
        try:
            r = httpx.get(
                "https://api.apollo.io/api/v1/organizations/enrich",
                params={"domain": root_domain},
                headers={"X-Api-Key": apollo_key},
                timeout=18.0,
            )
            if r.status_code == 200:
                org = r.json().get("organization") or {}
                out["apollo"] = {
                    "status": "ok",
                    "name": org.get("name") or "",
                    "industry": org.get("industry") or "",
                    "estimated_num_employees": org.get("estimated_num_employees"),
                }
            else:
                out["apollo"] = {"status": "error", "http_status": r.status_code}
        except Exception as e:
            out["apollo"] = {"status": "error", "error": str(e)[:200]}
    else:
        out["apollo"] = {"status": "skipped_no_key"}

    return out


def infer_company_name(explicit: str, home: dict[str, Any], root_domain: str) -> str:
    if explicit.strip():
        return explicit.strip()
    og_site = (home.get("og") or {}).get("og:site_name", "").strip()
    if og_site:
        return og_site
    title = str(home.get("title") or "").strip()
    if title:
        first_seg = re.split(r"\s+[|\-–—:]\s+", title)[0].strip()
        if 2 <= len(first_seg) <= 45:
            return first_seg
    return root_domain.split(".")[0].capitalize()


def render_markdown(intel: dict[str, Any], raw_rel: str) -> str:
    t = intel["target"]
    rdap = intel.get("rdap") or {}
    dns = intel.get("dns") or {}
    crt = intel.get("crtsh") or {}
    home = intel.get("home") or {}
    files = intel.get("site_files") or {}
    wb = intel.get("wayback") or {}
    corp = intel.get("corporate") or {}
    opt = intel.get("optional_b2b") or {}
    stack = home.get("stack") or {}
    all_stack = sorted(set((stack.get("frameworks_cms") or []) + (stack.get("analytics_crm") or [])))
    rails = stack.get("payments") or []
    sources_ok = ["rdap", "cloudflare-doh"]
    if crt.get("status") == "ok":
        sources_ok.append("crt.sh")
    sources_ok.append(home.get("engine") or "http")
    if wb.get("status") == "ok":
        sources_ok.append("wayback-cdx")
    for k in ("brasilapi", "gleif", "sec_edgar", "github"):
        if (corp.get(k) or {}).get("status") == "ok":
            sources_ok.append(k)

    slug_upper = t["slug"].upper()[:28]
    now_date = datetime.now().strftime("%Y-%m-%d")
    fm = {
        "id": f"INTEL-{slug_upper}",
        "resource_type": "research",
        "title": f"Intel 360° — {intel['company_name']} ({t['root_domain']})",
        "domain": t["root_domain"],
        "url": t["url"],
        "niche": "inteligencia-site-empresa",
        "target_markets": ["BR"] if t["root_domain"].endswith(".br") else ["Global"],
        "currency": "BRL" if t["root_domain"].endswith(".br") else "USD",
        "status": "em_andamento",
        "tech_stack": all_stack,
        "payment_rails_detected": rails,
        "sources": sources_ok,
        "raw_dir": raw_rel,
        "created_at": now_date,
        "topics": ["site-intel", "concorrente", t["root_domain"].split(".")[0]],
        "tags": ["pesquisa", "intel-360", "site-company-intel"],
    }

    lines = [
        "---",
        yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip(),
        "---",
        "",
        f"# Raio-X 360° — {intel['company_name']} (`{t['root_domain']}`)",
        "",
        f"- **URL Analisada:** [{t['url']}]({t['url']})",
        f"- **Motor Home:** `{home.get('engine', 'N/A')}` (status `{home.get('http_status', 0)}`, estado=`{home.get('status')}`)",
        f"- **Bronze Raw:** `{raw_rel}`",
        "",
        "## 1. Resumo da Página Inicial",
        f"- **Título:** {home.get('title') or '*(não capturado)*'}",
        f"- **Descrição:** {home.get('meta_description') or '*(ausente)*'}",
        f"- **Canonical:** {home.get('canonical') or '*(ausente)*'}",
        f"- **Headers de Infra:** `{json.dumps(home.get('infra_headers') or {}, ensure_ascii=False)}`",
    ]
    if home.get("social_links"):
        lines.append("- **Redes / Código:** " + " | ".join(f"[{k}]({v})" for k, v in home["social_links"].items()))
    if home.get("json_ld", {}).get("types"):
        lines.append(f"- **Schema.org (JSON-LD):** {', '.join(home['json_ld']['types'])}")
    if home.get("json_ld", {}).get("offers"):
        lines.append("- **Ofertas detectadas em JSON-LD:**")
        for o in home["json_ld"]["offers"][:5]:
            lines.append(f"  - {o.get('name') or o.get('type')}: `{o.get('currency')} {o.get('price')}`")

    lines.extend([
        "",
        "## 2. Tech Stack, Pagamentos e Marketing",
        f"- **Frameworks / CMS / Infra:** {', '.join(stack.get('frameworks_cms') or []) or '*(nenhum detectado)*'}",
        f"- **Pagamentos / Monetização:** {', '.join(rails) or '*(nenhum detectado na home)*'}",
        f"- **Analytics / Suporte / CRM:** {', '.join(stack.get('analytics_crm') or []) or '*(nenhum detectado)*'}",
    ])
    if home.get("shopify_products_sample"):
        lines.append("- **Amostra Shopify (`/products.json`):**")
        for p in home["shopify_products_sample"]:
            lines.append(f"  - {p['title']} (`{p.get('vendor')}`) — preço amostra: `{p.get('price_sample')}`")

    lines.extend([
        "",
        "## 3. Domínio, DNS e Subdomínios",
        f"- **RDAP:** status=`{rdap.get('status')}` | registrar=`{rdap.get('registrar') or 'N/A'}` | criado=`{rdap.get('created') or 'N/A'}` | expira=`{rdap.get('expires') or 'N/A'}`",
        f"- **DNS A:** `{', '.join(dns.get('a') or []) or 'N/A'}`",
        f"- **DNS NS:** `{', '.join(dns.get('ns') or []) or 'N/A'}`",
        f"- **Provedor de E-mail (MX):** `{dns.get('email_provider') or 'N/A'}`",
        f"- **SPF:** `{'; '.join(dns.get('spf') or []) or 'ausente'}`",
        f"- **DMARC:** `{'; '.join(dns.get('dmarc') or []) or 'ausente'}`",
        f"- **Sinais SaaS via TXT:** {', '.join(dns.get('txt_saas_signals') or []) or '*(nenhum)*'}",
        f"- **Subdomínios (`crt.sh`):** status=`{crt.get('status')}` | únicos=`{crt.get('total_unique', 0)}`",
    ])
    if crt.get("interesting"):
        lines.append("  - **Interessantes:** " + ", ".join(f"`{s}`" for s in crt["interesting"][:20]))

    rb = files.get("robots") or {}
    sm = files.get("sitemap") or {}
    lt = files.get("llms_txt") or {}
    existing_routes = [f"`{p}`" for p, info in (files.get("commercial_routes") or {}).items() if info.get("exists")]
    lines.extend([
        "",
        "## 4. Crawling, IA-Readiness e Rotas Comerciais",
        f"- **`robots.txt`:** `{'presente' if rb.get('present') else 'ausente'}` | sitemaps declarados=`{len(rb.get('sitemaps') or [])}`",
        f"- **Regras p/ bots de IA:** `{json.dumps(rb.get('ai_bots') or {}, ensure_ascii=False)}`",
        f"- **`sitemap.xml`:** `{'presente' if sm.get('present') else 'ausente'}` (tipo=`{sm.get('type') or '-'}`, entradas=`{sm.get('count', 0)}`)",
        f"- **`llms.txt`:** `{'presente' if lt.get('present') else 'ausente'}`",
        f"- **Rotas comerciais ativas:** {', '.join(existing_routes) or '*(nenhuma encontrada na sonda padrão)*'}",
    ])

    lines.extend([
        "",
        "## 5. Histórico (Wayback Machine CDX)",
        f"- **Status:** `{wb.get('status')}` | snapshots mensais amostrados=`{wb.get('snapshots_monthly_sampled', 0)}`",
    ])
    if wb.get("status") == "ok":
        lines.append(f"- **Primeiro / Último snapshot:** `{wb.get('first_sample')}` ([ver]({wb.get('first_home_url')})) → `{wb.get('last_sample')}` ([ver]({wb.get('last_home_url')}))")
        if wb.get("pricing_history"):
            lines.append("- **Histórico `/pricing`:** " + " | ".join(f"[{p['date']}]({p['url']})" for p in wb["pricing_history"][:6]))

    lines.extend(["", "## 6. Registros Empresariais e Código ($0)"])
    br = corp.get("brasilapi") or {}
    if br.get("status") == "ok":
        lines.append(
            f"- **BrasilAPI (CNPJ `{br['cnpj']}`):** {br['razao_social']} | Fantasia: {br['nome_fantasia'] or '-'} | "
            f"Situação: `{br['situacao']}` | Abertura: `{br['abertura']}` | Porte: `{br['porte']}` | "
            f"Capital: `R$ {br['capital_social']}` | CNAE: `{br['cnae_principal']}` | {br['municipio_uf']}"
        )
        if br.get("qsa"):
            lines.append("  - **QSA:** " + "; ".join(f"{s['nome']} ({s['qualificacao']})" for s in br["qsa"][:6]))
    else:
        lines.append(f"- **BrasilAPI (CNPJ):** `{br.get('status', 'skipped')}`")

    gl = corp.get("gleif") or {}
    if gl.get("status") == "ok" and gl.get("records"):
        lines.append("- **GLEIF LEI:** " + "; ".join(f"{r['legal_name']} ({r['country']}, `{r['lei']}`)" for r in gl["records"]))
    else:
        lines.append(f"- **GLEIF LEI:** `{gl.get('status', 'skipped')}` (sem matches ou não consultado)")

    sec = corp.get("sec_edgar") or {}
    if sec.get("status") == "ok" and sec.get("matches"):
        lines.append("- **SEC EDGAR:** " + "; ".join(f"[{m['ticker']} — {m['title']}]({m['url']})" for m in sec["matches"]))
    else:
        lines.append(f"- **SEC EDGAR:** `{sec.get('status', 'skipped')}` (sem match público nos EUA)")

    gh = corp.get("github") or {}
    if gh.get("status") == "ok":
        lines.append(f"- **GitHub:** [{gh['org']}]({gh['url']}) ({gh['public_repos']} repos públicos, {gh['followers']} seguidores)")
        for rp in gh.get("top_repos") or []:
            lines.append(f"  - [{rp['name']}]({rp['url']}) — ★ `{rp['stars']}` ({rp['language']})")
    else:
        lines.append(f"- **GitHub:** `{gh.get('status', 'skipped')}`")

    if opt:
        lines.extend(["", "## 7. Enriquecimento B2B Opcional"])
        for k, v in opt.items():
            lines.append(f"- **{k.title()}:** `{json.dumps(v, ensure_ascii=False)}`")

    lines.extend([
        "",
        "## Fallbacks Pagos/Premium (Acionar Apenas Se Faltar Dado)",
        "- **Apify (Tier 2 Freemium — US\\$ 5/mês grátis):** `uv run scripts/utilitarios/apify_intel.py meta-ads \"...\"` | `trustpilot \"" + t["root_domain"] + "\"` | `g2 \"...\"` | `gmaps \"...\"`",
        "- **VirusTotal MCP (Tier 1):** checar reputação/histórico de URL e domínio se houver suspeita.",
        "- **Semrush MCP (Tier 3 Pago Fallback):** tráfego estimado, keywords orgânicas, backlinks e gap de concorrentes.",
        "- **Bigdata.com MCP (Tier 3 Pago Fallback):** financials, filings, notícias e sentimento corporativo.",
        "- **Bright Data MCP (Tier 3 Pago Fallback):** SERP internacional por país ou páginas protegidas quando ativo.",
        "",
        "## Conexões",
        "- [[dashboards/Radar-Pesquisas.base]]",
        "- [[dashboards/Lakehouse-Recursos.base]]",
        "",
    ])
    return "\n".join(lines)


def run_site_company_intel(
    target_input: str,
    cnpj: str = "",
    company: str = "",
    enrich_optional: bool = False,
    output_path: Path | None = None,
    rebuild_index: bool = True,
    raw_subdir: Path | None = None,
) -> dict[str, Any]:
    target = normalize_target(target_input)
    home, _ = layer_home_and_stack(target["url"], target["base_url"])
    company_name = infer_company_name(company, home, target["root_domain"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        f_rdap = ex.submit(layer_rdap, target["root_domain"])
        f_dns = ex.submit(layer_dns, target["root_domain"])
        f_crt = ex.submit(layer_crtsh, target["root_domain"])
        f_files = ex.submit(layer_site_files_and_routes, target["base_url"])
        rdap = f_rdap.result()
        dns = f_dns.result()
        crtsh = f_crt.result()
        site_files = f_files.result()

    has_pricing = bool(
        ((site_files.get("commercial_routes") or {}).get("/pricing") or {}).get("exists")
    )
    wayback = layer_wayback(target["root_domain"], has_pricing=has_pricing)

    # Registros empresariais ($0)
    corporate: dict[str, Any] = {}
    chosen_cnpj = re.sub(r"\D", "", cnpj) if cnpj else ""
    if not chosen_cnpj and home.get("detected_cnpjs"):
        chosen_cnpj = home["detected_cnpjs"][0]
    if chosen_cnpj and is_valid_cnpj(chosen_cnpj):
        corporate["brasilapi"] = layer_brasilapi_cnpj(chosen_cnpj)
    else:
        corporate["brasilapi"] = {"status": "skipped", "reason": "nenhum CNPJ válido informado/detectado"}

    corporate["gleif"] = layer_gleif(company_name)
    corporate["sec_edgar"] = layer_sec_edgar(company_name, target["root_domain"])
    gh_link = (home.get("social_links") or {}).get("github", "")
    if not gh_link and target["root_domain"] == "github.com":
        gh_link = target["url"]
    corporate["github"] = layer_github_org(gh_link)

    optional_b2b = layer_optional_b2b(target["root_domain"], target["url"]) if enrich_optional else {}

    today = datetime.now().strftime("%Y%m%d")
    raw_dir = raw_subdir or (RAW_DIR / f"intel_{target['slug']}_{today}")
    raw_dir.mkdir(parents=True, exist_ok=True)

    intel = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company_name": company_name,
        "target": target,
        "rdap": rdap,
        "dns": dns,
        "crtsh": crtsh,
        "home": home,
        "site_files": site_files,
        "wayback": wayback,
        "corporate": corporate,
        "optional_b2b": optional_b2b,
    }
    raw_json_path = raw_dir / "raw_intel.json"
    raw_json_path.write_text(json.dumps(intel, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        raw_rel = raw_dir.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        raw_rel = str(raw_dir)

    md_text = render_markdown(intel, raw_rel)
    out_path = output_path or (DEFAULT_OUT_DIR / f"INTEL-{target['slug']}.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md_text, encoding="utf-8")

    if rebuild_index:
        idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
        subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))

    intel["output_md"] = str(out_path)
    intel["raw_json"] = str(raw_json_path)
    return intel


def main() -> None:
    parser = argparse.ArgumentParser(description="Raio-X 360° de Sites e Empresas (Tier 0 $0 + fallback opcional).")
    parser.add_argument("target", help="URL ou domínio (ex.: https://stripe.com ou empresa.com.br)")
    parser.add_argument("--cnpj", default="", help="CNPJ opcional para consulta BrasilAPI")
    parser.add_argument("--company", default="", help="Nome legal/marca opcional para GLEIF/SEC")
    parser.add_argument("--enrich-optional", action="store_true", help="Consulta Hunter/Exa/Apollo se houver chave válida no .env")
    parser.add_argument("-o", "--output", help="Caminho de saída do dossiê .md")
    parser.add_argument("--no-index", action="store_true", help="Não reconstrói datasets/lakehouse.duckdb")
    args = parser.parse_args()

    out = Path(args.output) if args.output else None
    intel = run_site_company_intel(
        args.target,
        cnpj=args.cnpj,
        company=args.company,
        enrich_optional=args.enrich_optional,
        output_path=out,
        rebuild_index=not args.no_index,
    )
    print(f"[OK] Intel 360° salvo em: {intel['output_md']}")
    print(f"     raw: {intel['raw_json']}")
    print(
        f"     home={intel['home'].get('status')} ({intel['home'].get('engine')}) | "
        f"rdap={intel['rdap'].get('status')} | dns={intel['dns'].get('status')} | "
        f"crtsh={intel['crtsh'].get('status')} ({intel['crtsh'].get('total_unique', 0)}) | "
        f"wayback={intel['wayback'].get('status')} ({intel['wayback'].get('snapshots_monthly_sampled', 0)})"
    )


if __name__ == "__main__":
    main()
