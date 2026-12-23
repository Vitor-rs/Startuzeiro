---
id: FER-062
resource_type: tool
nome: "Apify"
title: "Apify"
slug: "apify"
categoria: "scraping-automacao"
tipo: "saas-freemium"
status: "ativo"
url: "https://apify.com"
topics: [scraping, instagram, tiktok, google-maps, g2, trustpilot, mcp, automacao]
tags: [ferramenta, scraping-automacao, saas-freemium, mcp, core-stack]
---

# Apify

## O que é
Plataforma de *Actors* prontos para extração estruturada sem login em redes sociais, diretórios e marketplaces (**Instagram, TikTok, Google Maps, G2, Capterra, Trustpilot, Shopify App Store**).

- **URL:** [https://apify.com](https://apify.com)
- **Plano gratuito:** **US\$ 5/mês sem cartão** (~1.850 posts no `apify/instagram-scraper`).
- **Pipeline local:** `uv run scripts/utilitarios/ig_ingest.py "<url_instagram>"` (usa `APIFY_TOKEN` via `.env` / GCP Secret Manager `startuzeiro-apify-token` e reindexa o Lakehouse automaticamente).
- **MCP oficial no Antigravity:** servidor `stdio` `@apify/actors-mcp-server` via `scripts/utilitarios/apify_mcp_launcher.mjs` (`--tools actors,docs,apify/instagram-scraper --telemetry-enabled false`, lendo `APIFY_TOKEN` do `.env` sem gravar segredo no `mcp_config.json`).

## Conexões
- [[knowledge/ferramentas/README|Índice de Ferramentas]]
- [[knowledge/ferramentas/scrapling|Scrapling]]
- [[metodologia/arquitetura-lakehouse-rag|Arquitetura Lakehouse & RAG]]
