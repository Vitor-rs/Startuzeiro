# Regras Constitucionais — Startuzeiro v2

## 1. Princípio Fundamental
- **A infraestrutura deve ser menor que a pesquisa.**
- Todo conhecimento vive em **Markdown + metadados YAML**, indexado no **DuckDB Lakehouse** (`datasets/lakehouse.duckdb`) e navegado via **Obsidian Bases** (`dashboards/*.base`). Não crie servidores web customizados.

## 2. Mandato Internacional (Multi-País / Multi-Moeda)
- O objetivo é estruturar **2 a 3 nichos consistentes** gerando equivalente a **R$ 5.000 a R$ 15.000+/mês** em qualquer país ou moeda (EUA, Europa, UK, LATAM, Brasil, Global — **sem viés exclusivo para USD**).
- Toda oportunidade precisa declarar `target_markets`, `currency` e um trilho real de recebimento no Brasil (`payment_rail`: Paddle, Lemon Squeezy, Polar.sh, PartnerStack, Wise, Payoneer, Stripe, Pix, etc.).

## 3. Escada Completa de Coleta em 4 Tiers (Custo-Zero Primeiro + Pagos em Fallback Estrito)
Ao pesquisar ou extrair conteúdo web/empresarial, siga sempre esta ordem:
- **Tier 0 — Local & APIs Públicas (`$0`, zero key):** `scripts/utilitarios/ingest_router.py` (roteador adaptativo `light`/`standard`/`deep`), `site_company_intel.py` (RDAP, Cloudflare DoH DNS, `crt.sh`, tech stack/checkout, `robots`/`sitemap`/`llms.txt`, Wayback CDX, BrasilAPI CNPJ/QSA, GLEIF, SEC EDGAR, GitHub API), `site_watch.py` (diff local sem Docker), `yt_transcribe_and_catalog.py` (YouTube grátis), `doc_to_markdown.py` (PyMuPDF4LLM + MarkItDown) e `audio_transcribe.py` (`gemini-transcribe-1`, usa `GEMINI_API_KEY` do `startuzeiro-lab` — free tier disponível).
- **Tier 1 — MCPs Gratuitos (`$0`):** **Scrapling MCP** (`scrapling` local, stealth/adaptive), **Keenable MCP** (`keenable`, Markdown limpo sem key), **VirusTotal MCP** (reputação de domínio/URL) e **Chrome DevTools MCP** (Ad Libraries, fluxos JS interativos e QA visual).
- **Tier 2 — Freemium / Chaves Opcionais:** **Apify MCP + `ig_ingest.py` + `apify_intel.py`** (`apify`, US\$ 5/mês grátis sem cartão: Instagram, Meta Ad Library, Google Maps, Trustpilot, G2, Shopify App Store) e enriquecimento B2B opcional (`--enrich-optional`: Hunter, Exa, Apollo — somente se houver chave válida no `.env`).
- **Tier 3 — Pagos em Fallback Estrito (SOMENTE se Tiers 0–2 não resolverem ou para dado proprietário):** **Semrush MCP** (`semrush_mcp` — tráfego/SEO/backlinks/gap), **Bigdata.com MCP** (`bigdata-com` — financials/filings/notícias/sentimento corporativo) e **Bright Data MCP** (`bright-data` — SERPs por país e páginas protegidas quando ativo).
- **Política anti-bypass:** nunca burlar logins, age-gates, paywalls ou CAPTCHAs. Em caso de bloqueio, registrar `blocked_reason` e acionar apenas fallbacks públicos/sancionados.
*(Firecrawl e TranscriptAPI foram removidos deste projeto.)*

## 4. Ingestão de Documentos e Lakehouse
- **PDFs e documentos:** usam **PyMuPDF4LLM** via `uv run scripts/utilitarios/doc_to_markdown.py` (EPUB usa MarkItDown direto com `page_count` real via PyMuPDF).
- **Livros em Modo Híbrido (padrão automático):** arquivos `.epub`/`.mobi`/`.fb2` ou `--type book` nunca copiam binários para o repositório — o Markdown integral vai para `datasets/processed/books/` (**gitignored e fora do BM25**) e apenas a ficha Silver `BOOK-XXX` (`knowledge/recursos/livro-*.md`) entra no Git e no Lakehouse. Use `--full` somente se quiser o texto inteiro em `datasets/docs/`.
- Antes de pesquisar um tema do zero, consulte o Lakehouse: `uv run scripts/utilitarios/lakehouse_index.py search "<tema>" --hops 1`.
- Ao adicionar ou atualizar notas/recursos/pesquisas/vídeos, rode `uv run scripts/utilitarios/lakehouse_index.py build`.

## 5. Isolamento, Score ICE e Segurança
- **Fórmula ICE única:** `ICE = I × C × E` (escala 1 a 1.000) + Gate de Viabilidade de Recebimento.
- **Isolamento estrito:** cada oportunidade (`OPP-XXX`) e experimento (`EXP-XXX`) deve ser analisado sem contaminar premissas com outros nichos. Críticas usam o subagente `devils-advocate` em contexto limpo.
- **Segredos:** nunca grave chaves de API em código, `.env.example` ou Markdown; use `uv run scripts/setup/sync_secrets.py` (Google Cloud Secret Manager `startuzeiro-lab`).

## 6. Comunicação Ativa
- Sempre que houver ambiguidade estratégica, escolha de nicho/país ou trade-off de negócio durante o pipeline, **pergunte diretamente ao usuário** antes de assumir.
