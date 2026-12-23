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

## Stack de Coleta & Lakehouse (Custo Zero)

1. **Scrapling MCP** (`scrapling[all]` local + stealth/adaptive) — primário.
2. **Keenable MCP** (busca web e Markdown limpo, sem API key).
3. **Bright Data MCP** (5.000 requisições grátis/mês para SERPs internacionais e páginas protegidas).
4. **Chrome DevTools MCP** (Ad Libraries e apps SPA interativos).
5. **PyMuPDF4LLM** (`scripts/utilitarios/doc_to_markdown.py`) — PDFs, EPUBs, MOBI, XPS, FB2, CBZ.
6. **YouTube Grátis** (`scripts/utilitarios/yt_transcribe_and_catalog.py`) — `youtube-transcript-api` + `yt-dlp` + `oEmbed`.
7. **DuckDB Lakehouse + Hybrid Graph-RAG** (`scripts/utilitarios/lakehouse_index.py`) — BM25 em `resources` e `chunks` + grafo NetworkX de wikilinks e tópicos.
8. **Google Cloud Secret Manager** (`scripts/setup/sync_secrets.py`, projeto `startuzeiro-lab`) — sincroniza `.env` entre desktop e laptop sem vazar chaves no Git.

---

## Scripts Principais

```powershell
# Buscar no Lakehouse (BM25 + grafo 1 salto)
uv run scripts/utilitarios/lakehouse_index.py search "agent" --hops 1

# Buscar trechos dentro de vídeos longos / livros PDF/EPUB
uv run scripts/utilitarios/lakehouse_index.py search "pricing" --chunks --top 5

# Reconstruir índice DuckDB
uv run scripts/utilitarios/lakehouse_index.py build

# Converter PDF/EPUB para Markdown (PyMuPDF4LLM)
uv run scripts/utilitarios/doc_to_markdown.py "caminho/livro.epub" --type book

# SQL rápido em CSV/JSON/Parquet ou no Lakehouse
uv run scripts/utilitarios/duckdb_query.py "SELECT resource_type, count(*) FROM resources GROUP BY 1" -d datasets/lakehouse.duckdb --format markdown

# Gerenciar segredos (GCP Secret Manager: startuzeiro-lab)
uv run scripts/setup/sync_secrets.py status
uv run scripts/setup/sync_secrets.py pull
```

Veja também: [`docs/setup-laptop.md`](./docs/setup-laptop.md) e [`metodologia/arquitetura-lakehouse-rag.md`](./metodologia/arquitetura-lakehouse-rag.md).
