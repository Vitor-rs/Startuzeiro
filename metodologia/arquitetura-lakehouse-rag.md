# Arquitetura Data Lakehouse & Hybrid Graph-RAG — Startuzeiro v2

O Startuzeiro organiza **todo** conhecimento (vídeos, PDFs, EPUBs, sites, repositórios GitHub, recursos Hugging Face, artigos, livros, ferramentas, pesquisas e oportunidades) seguindo uma arquitetura enxuta em camadas **Medallion** sobre arquivos locais — sem servidores de banco de dados.

---

## 1. Camadas (Medallion Local)

- **Bronze (bruto / ingestão):**
  - `datasets/raw/` (CSVs, JSONs, Parquets brutos, mídias e manifests — gitignored):
    - `datasets/raw/ingest_<YYYYMMDD>_<slug>/` (`manifest.json`, `raw_content.md`, `raw_intel.json`)
    - `datasets/raw/intel_<slug>_<YYYYMMDD>/` (`raw_intel.json` — Raio-X 360°)
    - `datasets/raw/apify_<modo>_<slug>_<YYYYMMDD>/` (`items.json` — meta-ads, gmaps, trustpilot, g2)
    - `datasets/raw/ig_<shortCode>/` (mídia Instagram via `ig_ingest.py`, transcrição opcional via `--transcribe`)
    - `datasets/raw/transcribe_<YYYYMMDD>_<slug>/` (`transcript_raw.json` — `gemini-transcribe-1`)
  - `datasets/processed/watches/<slug>/` (snapshots e diffs locais do `site_watch.py` — gitignored)
  - `datasets/processed/books/` (Markdown integral de livros em modo híbrido — gitignored, fora do BM25)
  - `datasets/docs/` (Markdown convertido de PDF/EPUB/MOBI via **PyMuPDF4LLM** ou Office via MarkItDown)
  - `yt_base/yt_lake/` (transcrições gratuitas completas segmentadas por capítulos/seções de 15 min)
- **Silver (curado / classificado):**
  - `knowledge/ferramentas/`, `knowledge/recursos/`, `knowledge/conceitos/`, `knowledge/playbooks/`
  - `pesquisas/` (`concorrentes/`, `mercado/`, `ferramentas/`)
  - `oportunidades/` (isoladas por nicho/categoria)
  - `experimentos/EXP-XXX/`
- **Gold (serving / descoberta):**
  - `datasets/lakehouse.duckdb` — índice SQL + FTS BM25 (`resources` e `chunks`) + grafo (`edges`) gerado por `scripts/utilitarios/lakehouse_index.py`
  - `dashboards/*.base` — visualizações nativas do **Obsidian Bases** (estilo Zotero de negócios)

---

## 2. Taxonomia Universal (`resource_type`)

Toda nota indexada declara a propriedade YAML `resource_type`:

| `resource_type` | Exemplos | Onde mora |
| :--- | :--- | :--- |
| `tool` | Scrapling, Keenable, Bright Data, n8n, DuckDB | `knowledge/ferramentas/` |
| `github_repo` | Repositórios open-source relevantes | `knowledge/recursos/` |
| `hf_resource` | Modelos, datasets ou Spaces do Hugging Face | `knowledge/recursos/` |
| `paper` | Artigos científicos / relatórios técnicos | `datasets/docs/` ou `knowledge/recursos/` |
| `book` | Livros (PDF/EPUB via PyMuPDF4LLM) | `datasets/docs/` ou `knowledge/recursos/` |
| `document` | Contratos, manuais, whitepapers, decks | `datasets/docs/` |
| `video` | Transcrições completas do YouTube | `yt_base/yt_lake/` |
| `website` | Sites/diretórios/artigos web salvos | `knowledge/recursos/` |
| `concept` | Conceitos/frameworks destilados | `knowledge/conceitos/` |
| `playbook` | Guias replicáveis de execução | `knowledge/playbooks/` |
| `research` | Dossiês competitivos e de mercado | `pesquisas/` |
| `opportunity` | Fichas isoladas `OPP-XXX` | `oportunidades/` |
| `experiment` | Testes falseáveis `EXP-XXX` | `experimentos/EXP-XXX/` |

---

## 3. Padrão Híbrido Automático para Livros (`doc_to_markdown.py`)

Livros extensos (`.epub`, `.mobi`, `.fb2` ou `--type book`) operam em **Modo Híbrido por padrão** — zero binário no repositório, zero peso no GitHub e zero ruído no BM25:

1. **Extração direta da origem** (Google Drive, Downloads, Calibre) via `doc_to_markdown.py` (PyMuPDF4LLM para PDF; MarkItDown direto para EPUB com `page_count` real via PyMuPDF).
2. **Integral local (gitignored, fora de `SCAN_DIRS`):** `datasets/processed/books/<slug_under>.md` — disponível para leitura e citações sob demanda.
3. **Ficha Silver (Git + DuckDB Lakehouse):** `knowledge/recursos/livro-<slug_dash>.md` (`id: BOOK-XXX`, auto-incrementado, mapa real de capítulos extraído automaticamente, `status: pendente_curadoria` → `curado` após destilação).
4. **Exceção:** passe `--full` se quiser gravar o livro inteiro em `datasets/docs/`.

---

## 4. GraphRAG Pesado vs. Hybrid BM25 + Grafo Local (Decisão Arquitetural)

**Decisão atual: DuckDB FTS (BM25 em `resources` e `chunks`) + Grafo NetworkX (`edges` de wikilinks, `related` e `shared_topic`).**

- **Por quê:** custo `$0`, zero API externa, zero servidor/Docker, reconstrução em ~1 segundo, cobertura excelente de vídeos longos/livros via `chunks` de ~1.500 chars com overlap de 200, e expansão multi-hop (1–2 saltos) sobre as conexões reais do vault.
- **Quando evoluir para embeddings/GraphRAG completo:** apenas quando o acervo curado ultrapassar **~1.000 notas** e consultas puramente semânticas (sinônimos multilíngues onde BM25 não encontra match) começarem a falhar. Nesse ponto, adicionar uma coluna de embeddings (`gemini-embedding` via `gemini-api` + extensão `vss` do DuckDB) preserva 100% do schema atual.
