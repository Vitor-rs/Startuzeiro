# Startuzeiro v2

> **Laboratório agêntico enxuto para descobrir, pesquisar, criticar e validar oportunidades de negócio em qualquer país ou moeda.**  
> *Princípio #1: A infraestrutura deve ser menor que a pesquisa.*

---

## Arquitetura do Repositório

```text
Startuzeiro/
├── AGENTS.md                        # Regras constitucionais enxutas (multi-país, custo zero, isolamento)
├── pyproject.toml                   # Mantido vazio (scripts usam PEP 723 via uv)
├── .env.example                     # APENAS placeholders (segredos ficam no GCP Secret Manager)
├── .agents/
│   ├── hooks.json                   # PreToolUse guard_secrets.py (bloqueia vazamentos)
│   ├── rules/                       # 4 regras modulares (youtube_ingest, ingestion, opportunities, research)
│   ├── agents/                      # startuzeiro-chief + 5 subagentes especializados
│   └── skills/                      # scrapling (oficial) + radar, dossie, criticar, experimento, ingerir, yt
├── dashboards/                      # 4 Obsidian Bases nativos (.base — zero servidor web!)
│   ├── Lakehouse-Recursos.base      # Catálogo universal estilo Zotero por resource_type
│   ├── Pipeline-Oportunidades.base  # Kanban + Ranking ICE (I × C × E) internacional
│   ├── Radar-Pesquisas.base         # Dossiês competitivos e de mercado
│   └── Tracker-Experimentos.base    # Testes falseáveis isolados (≤7 dias)
├── oportunidades/                   # Fichas OPP-XXX isoladas por nicho/categoria
├── pesquisas/                       # Dossiês PESQ-XXX (concorrentes, mercado, ferramentas)
├── experimentos/                    # Pastas isoladas EXP-XXX/
├── knowledge/                       # conceitos/, playbooks/, ferramentas/, recursos/ (GitHub, HF, livros, artigos)
├── yt_base/                         # README.md + yt_lake/ (motor 100% grátis p/ qualquer duração)
├── datasets/                        # raw/, processed/, docs/ (PDF/EPUB -> MD via PyMuPDF4LLM), lakehouse.duckdb
├── metodologia/                     # Critérios ICE únicos, funil, arquitetura Lakehouse/RAG e templates
├── scripts/                         # setup/ (sync_secrets.py, setup_machine.ps1), hooks/, utilitarios/
├── docs/                            # Guias de setup multi-máquina
└── archive/                         # Cemitério de hipóteses e ferramentas fora de escopo
```

---

## Comandos do Dia a Dia (Antigravity)

| Comando | O que faz |
| :--- | :--- |
| `/ <link_youtube>` ou `/yt <link>` | Transcreve grátis (qualquer duração, com capítulos/seções), resume sem patrocínio e indexa no Lakehouse |
| `/ingerir <arquivo_ou_url>` | PDF/EPUB via **PyMuPDF4LLM**, Office via MarkItDown, sites via **Scrapling**/**Keenable**, repos GitHub/HF/artigos |
| `/radar <nicho / país>` | Descoberta paralela isolada de oportunidades (`OPP-XXX`) multi-país/multi-moeda |
| `/dossie <alvo>` | Dossiê competitivo/mercado verificável em `pesquisas/` |
| `/criticar <OPP-XXX>` | Auditoria adversarial em contexto limpo ("Goldfish") via `devils-advocate` |
| `/experimento <OPP-XXX>` | Cria pasta isolada `experimentos/EXP-XXX/` com teste falseável ≤7 dias |

---

## Stack de Coleta & Inteligência em 4 Tiers (Custo-Zero Primeiro)

- **Tier 0 — Local & APIs Públicas (`$0`):**
  1. **Multi-Crawler Adaptativo** (`scripts/utilitarios/ingest_router.py`) — classifica alvo (`light`/`standard`/`deep`), usa APIs grátis (Wikipedia, GitHub, HF, Reddit), cascata HTTP → Scrapling `get` → `fetch`, delega PDF/EPUB/YouTube/Instagram e acopla `site_company_intel.py`.
  2. **Raio-X 360° de Sites/Empresas** (`scripts/utilitarios/site_company_intel.py`) — RDAP, Cloudflare DoH DNS (MX/SPF/DMARC/TXT), `crt.sh`, tech stack/pagamentos/analytics, Shopify `/products.json`, `robots`/`sitemap`/`llms.txt`, Wayback CDX, BrasilAPI (CNPJ+QSA), GLEIF, SEC EDGAR e GitHub API.
  3. **Monitor de Mudanças Local** (`scripts/utilitarios/site_watch.py`) — diffs em `ferramentas/watchlist.yaml` sem Docker (substituto enxuto ao `FER-014` Changedetection.io).
  4. **PyMuPDF4LLM** (`scripts/utilitarios/doc_to_markdown.py`) — PDFs (com detecção `needs_ocr`), EPUBs, MOBI, XPS, FB2, CBZ + MarkItDown (Office).
  5. **YouTube Grátis** (`scripts/utilitarios/yt_transcribe_and_catalog.py`) — `youtube-transcript-api` + `yt-dlp` + `oEmbed`.
  6. **Transcrição Oficial Áudio/Vídeo Local e Reels** (`scripts/utilitarios/audio_transcribe.py`) — **`gemini-transcribe-1`** (`v1beta`, até 8h, 93 idiomas, timestamps e diarização ≤15 min; `GEMINI_API_KEY` em `startuzeiro-lab`).
- **Tier 1 — MCPs Gratuitos (`$0`):** **Scrapling MCP**, **Keenable MCP**, **VirusTotal MCP** e **Chrome DevTools MCP**.
- **Tier 2 — Freemium / Opcionais:** **Apify MCP + `ig_ingest.py` + `apify_intel.py`** (US\$ 5/mês grátis: Instagram, `meta-ads`, `gmaps`, `trustpilot`, `g2`) + `--enrich-optional` (Hunter/Exa/Apollo).
- **Tier 3 — Pagos em Fallback Estrito:** **Semrush MCP**, **Bigdata.com MCP** e **Bright Data MCP** (acionados apenas quando Tiers 0–2 não cobrirem o dado).
- **Infraestrutura & Segurança:** **DuckDB Lakehouse + Hybrid Graph-RAG** (`scripts/utilitarios/lakehouse_index.py`) e **Google Cloud Secret Manager** (`scripts/setup/sync_secrets.py`, projeto `startuzeiro-lab`).

---

## Scripts Principais

```powershell
# Multi-crawler adaptativo universal ($0)
uv run scripts/utilitarios/ingest_router.py "https://en.wikipedia.org/wiki/DuckDB"
uv run scripts/utilitarios/ingest_router.py "https://empresa.com" --profile deep --intel

# Raio-X 360° de domínio/empresa ($0 + opcional --enrich-optional)
uv run scripts/utilitarios/site_company_intel.py "https://stripe.com"

# Monitor local de mudanças em URLs/preços (sem Docker)
uv run scripts/utilitarios/site_watch.py add "https://exemplo.com/pricing" --name "Exemplo Pricing"
uv run scripts/utilitarios/site_watch.py check --all --save-report

# Inteligência Apify multi-Actor (valide custo antes com --dry-run)
uv run scripts/utilitarios/apify_intel.py meta-ads "crm" --country US --limit 10 --dry-run
uv run scripts/utilitarios/apify_intel.py trustpilot "stripe.com" --limit 20 --dry-run

# Transcrição de áudio/vídeo local (gemini-transcribe-1)
uv run scripts/utilitarios/audio_transcribe.py "reuniao.mp3" --mode verbatim --timestamps --speakers
uv run scripts/utilitarios/ig_ingest.py "https://www.instagram.com/reel/SHORTCODE/" --transcribe

# Buscar no Lakehouse (BM25 + grafo 1 salto)
uv run scripts/utilitarios/lakehouse_index.py search "agent" --hops 1

# Buscar trechos dentro de vídeos longos / livros PDF/EPUB
uv run scripts/utilitarios/lakehouse_index.py search "pricing" --chunks --top 5

# Reconstruir índice DuckDB
uv run scripts/utilitarios/lakehouse_index.py build

# Converter livro em Modo Híbrido automático (integral gitignored + ficha BOOK-XXX)
uv run scripts/utilitarios/doc_to_markdown.py "caminho/livro.epub" --type book --index
# (Use --full para salvar o texto integral em datasets/docs/)

# SQL rápido em CSV/JSON/Parquet ou no Lakehouse
uv run scripts/utilitarios/duckdb_query.py "SELECT resource_type, count(*) FROM resources GROUP BY 1" -d datasets/lakehouse.duckdb --format markdown

# Gerenciar segredos (GCP Secret Manager: startuzeiro-lab)
uv run scripts/setup/sync_secrets.py status
uv run scripts/setup/sync_secrets.py pull
```

Veja também: [`docs/setup-laptop.md`](./docs/setup-laptop.md) e [`metodologia/arquitetura-lakehouse-rag.md`](./metodologia/arquitetura-lakehouse-rag.md).
