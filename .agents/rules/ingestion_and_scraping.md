---
trigger: model_decision
description: "Rules whenever scraping websites, fetching SERPs, extracting PDF/EPUB/DOCX documents, or cataloging tools, GitHub repos, Hugging Face resources, papers, or books into the Startuzeiro Lakehouse."
---

# Padrão de Ingestão, Scraping e Classificação do Lakehouse

1. **Escada de scraping:** tente primeiro **Scrapling MCP** (`scrapling`), depois **Keenable**, depois **Bright Data** (SERPs por país e páginas difíceis) e **Chrome DevTools** (Ad Libraries / SPA interativa).
2. **Documentos locais (PDF/EPUB/MOBI/XPS/FB2/CBZ):** converta obrigatoriamente com **PyMuPDF4LLM** via:
   ```powershell
   uv run scripts/utilitarios/doc_to_markdown.py "<arquivo>" --type <book|paper|document|report>
   ```
3. **Classificação obrigatória (`resource_type`):** toda nota salva em `knowledge/`, `datasets/docs/`, `yt_base/yt_lake/`, `pesquisas/`, `oportunidades/` ou `experimentos/` deve declarar no YAML um `resource_type` válido:
   - `tool` | `github_repo` | `hf_resource` | `paper` | `book` | `document` | `report` | `video` | `website` | `concept` | `playbook` | `research` | `opportunity` | `experiment`
4. **Atualização do índice:** ao finalizar a ingestão, execute `uv run scripts/utilitarios/lakehouse_index.py build` para atualizar BM25 (`resources` + `chunks`) e arestas do grafo.
