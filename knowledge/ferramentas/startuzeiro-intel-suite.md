---
id: FER-066
resource_type: tool
nome: Startuzeiro Multi-Crawler & Intel Suite
title: Startuzeiro Multi-Crawler & Intel Suite
slug: startuzeiro-intel-suite
categoria: scraping-automacao
tipo: local-pep723
status: ativo
url: https://github.com/Vitor-rs/Startuzeiro
topics:
- multi-crawler
- site-intel
- monitoramento
- scraping
- lakehouse
tags:
- ferramenta
- scraping-automacao
- core-stack
- tier-0
---

# Startuzeiro Multi-Crawler & Intel Suite

Conjunto de 4 scripts Python PEP 723 (`uv run`, sem Docker) que formam a espinha dorsal **Tier 0 (`$0`) + Tier 2 (Freemium)** de coleta e inteligência do projeto:

1. `scripts/utilitarios/ingest_router.py` — multi-crawler adaptativo (`auto` / `light` / `standard` / `deep` + `--intel`), delega PDF/EPUB (`doc_to_markdown.py`), YouTube (`yt_transcribe_and_catalog.py`), Instagram (`ig_ingest.py`), mídia local (`audio_transcribe.py` via `gemini-transcribe-1`), APIs públicas (Wikipedia, GitHub, Hugging Face, Reddit) e cascata HTTP → Scrapling `get` → `fetch`.
2. `scripts/utilitarios/site_company_intel.py` — Raio-X 360° (`$0`): RDAP, Cloudflare DoH DNS (MX/SPF/DMARC/TXT SaaS), `crt.sh`, tech stack/pagamentos/analytics, Shopify `/products.json`, `robots.txt`/`sitemap.xml`/`llms.txt`, rotas comerciais, Wayback CDX, BrasilAPI (CNPJ+QSA), GLEIF LEI, SEC EDGAR, GitHub API e `--enrich-optional` (Hunter/Exa/Apollo).
3. `scripts/utilitarios/site_watch.py` — substituto leve local sem Docker ao `FER-014` Changedetection.io (`ferramentas/watchlist.yaml` + snapshots/diffs em `datasets/processed/watches/`).
4. `scripts/utilitarios/apify_intel.py` — orquestrador multi-Actor Apify (`meta-ads`, `gmaps`, `trustpilot`, `g2`) com `--dry-run` sem gasto de créditos.

## Conexões
- [[knowledge/ferramentas/README|Índice de Ferramentas]]
- [[knowledge/ferramentas/scrapling|Scrapling]]
- [[knowledge/ferramentas/apify|Apify]]
- [[metodologia/arquitetura-lakehouse-rag|Arquitetura Lakehouse & Hybrid Graph-RAG]]
