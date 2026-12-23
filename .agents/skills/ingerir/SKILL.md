---
name: ingerir
description: >-
  Pipeline universal de ingestão para o Data Lakehouse do Startuzeiro: PDF/EPUB/MOBI via PyMuPDF4LLM, Office via MarkItDown, sites via Scrapling/Keenable, repositórios GitHub, recursos Hugging Face, livros, artigos ou ferramentas, todos classificados com resource_type. Use quando o usuário pedir /ingerir <arquivo_ou_url>.
---

# Skill `/ingerir` — Ingestão Universal no Lakehouse

## Passos
1. Identifique o tipo de entrada e escolha o motor:
   - **`.pdf`, `.epub`, `.mobi`, `.xps`, `.fb2`, `.cbz`:** `uv run scripts/utilitarios/doc_to_markdown.py "<arquivo>" --type <book|paper|document|report>` (usa **PyMuPDF4LLM**).
   - **`.docx`, `.pptx`, `.xlsx`, `.html`, `.csv`:** mesmo script (usa `MarkItDown`).
   - **URL (site, artigo, repo GitHub, Hugging Face):** extraia com **Scrapling MCP** → **Keenable** → **Bright Data**.
   - **Vídeo do YouTube:** redirecione para a skill `/yt`.
2. Garanta o frontmatter YAML com `resource_type` (`tool`, `github_repo`, `hf_resource`, `paper`, `book`, `document`, `report`, `research`, `video`, `website`, `concept`, `playbook`), `title`, `url` (ou `source_file`), `topics`, `status` e `tags`.
   - Documentos longos vão para `datasets/docs/`; recursos curados (GitHub, HF, livros, artigos, sites) vão para `knowledge/recursos/`; ferramentas ativas vão para `knowledge/ferramentas/`.
3. Execute `uv run scripts/utilitarios/lakehouse_index.py build` e retorne o link clicável + estatísticas de indexação.
