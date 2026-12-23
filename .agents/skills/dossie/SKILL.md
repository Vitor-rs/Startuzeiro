---
name: dossie
description: >-
  Monta um dossiê 360° verificável sobre um concorrente, site, empresa, mercado ou repositório, usando a suite Tier 0 ($0: site_company_intel, ingest_router, site_watch), Tier 1 ($0: Scrapling, Keenable, VirusTotal, Chrome DevTools), Tier 2 (Apify meta-ads/gmaps/trustpilot/g2) e Tier 3 Pago Fallback (Semrush, Bigdata.com, Bright Data). Use quando o usuário pedir /dossie <alvo>.
---

# Skill `/dossie` — Inteligência 360° (4 Tiers)

## Fluxo Obrigatório (Custo-Zero Primeiro → Pagos Apenas em Fallback)
1. **Lakehouse primeiro:** `uv run scripts/utilitarios/lakehouse_index.py search "<alvo>" --hops 1`.
2. **Tier 0 (`$0`, local + APIs públicas):**
   - Raio-X estrutural/corporativo: `uv run scripts/utilitarios/site_company_intel.py "<url_ou_dominio>"` (RDAP, Cloudflare DoH DNS, `crt.sh`, tech stack/checkout, `robots`/`sitemap`/`llms.txt`, Wayback CDX, BrasilAPI CNPJ/QSA, GLEIF, SEC EDGAR, GitHub API).
   - Extração profunda da LP/oferta: `uv run scripts/utilitarios/ingest_router.py "<url>" --profile deep --intel`.
   - Monitoramento contínuo (opcional, sem Docker): `uv run scripts/utilitarios/site_watch.py add "<url>/pricing" --name "<Alvo Pricing>"`.
3. **Tier 1 (`$0`, MCPs gratuitos):**
   - **Scrapling MCP** / **Keenable MCP** para páginas adicionais (pricing, termos, docs, changelogs).
   - **VirusTotal MCP** para reputação/histórico de domínio quando aplicável.
   - **Chrome DevTools MCP** para fluxos JS interativos e evidência visual.
4. **Tier 2 (Freemium — Apify US\$ 5/mês grátis; rode `--dry-run` antes em lotes grandes):**
   - Anúncios ativos: `uv run scripts/utilitarios/apify_intel.py meta-ads "<alvo>" --country ALL --limit 20`
   - Dores em reviews: `uv run scripts/utilitarios/apify_intel.py trustpilot "<dominio>" --limit 30 --max-stars 3`
   - SaaS B2B: `uv run scripts/utilitarios/apify_intel.py g2 "<slug>" --limit 20`
   - Negócios locais: `uv run scripts/utilitarios/apify_intel.py gmaps "<termo>" --location "<cidade, país>" --limit 20`
   - Enriquecimento B2B opcional (`--enrich-optional` em `site_company_intel.py` se houver `HUNTER_API_KEY` / `EXA_API_KEY` / `APOLLO_API_KEY`).
5. **Tier 3 (Pagos — Fallback Estrito, SOMENTE se Tiers 0–2 não cobrirem):**
   - **Semrush MCP** (`semrush_mcp`): tráfego estimado, keywords orgânicas, backlinks, PPC e gap de concorrentes.
   - **Bigdata.com MCP** (`bigdata-com`): financials, filings, notícias e sentimento corporativo.
   - **Bright Data MCP** (`bright-data`): SERP por país ou página protegida (quando ativo).
6. **Consolidar & Indexar:** salve o dossiê final em `pesquisas/<concorrentes|mercado|ferramentas>/PESQ-XXX-<slug>.md` (`metodologia/templates/template-pesquisa.md`), rode `uv run scripts/utilitarios/lakehouse_index.py build` e entregue links clicáveis.
