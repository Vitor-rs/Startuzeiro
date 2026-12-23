---
name: ingerir
description: >-
  Pipeline universal de ingestão para o Data Lakehouse do Startuzeiro: PDF/EPUB/MOBI via PyMuPDF4LLM, Office via MarkItDown, multi-crawler adaptativo (light/standard/deep + intel 360°) via ingest_router.py, Instagram via ig_ingest.py, YouTube via /yt e fallbacks em 4 Tiers. Use quando o usuário pedir /ingerir <arquivo_ou_url>.
---

# Skill `/ingerir` — Multi-Crawler & Ingestão Universal no Lakehouse

## Porta de Entrada Recomendada
```powershell
uv run scripts/utilitarios/ingest_router.py "<arquivo_ou_url>" --profile auto
```
- Use `--profile light` para texto simples (ex.: Wikipedia via API `$0`).
- Use `--profile standard` para docs, GitHub, Hugging Face, Reddit ou artigos.
- Use `--profile deep --intel` para empresas, landing pages, lojas e concorrentes (acopla `site_company_intel.py`).
- Use `--allow-apify` se a URL for do Instagram e quiser autorizar consumo na cota grátis da Apify.
- Use `--transcribe-engine gemini|none` para áudio/vídeo local (padrão: `gemini` via `audio_transcribe.py` / `gemini-transcribe-1`).

## Motores Especializados (diretos)
- **PDF/EPUB/MOBI/XPS/FB2/CBZ/Office:** `uv run scripts/utilitarios/doc_to_markdown.py "<arquivo>" --type <book|paper|document|report> --index` (usa **PyMuPDF4LLM** + MarkItDown e detecta PDF escaneado com `needs_ocr: true`).
- **Áudio / Vídeo local (`gemini-transcribe-1`):** `uv run scripts/utilitarios/audio_transcribe.py "<arquivo>" --mode verbatim|smart [--speakers] [--timestamps] [--lang pt-BR] [--vocab "termos"]`.
- **Instagram (sem login):** `uv run scripts/utilitarios/ig_ingest.py "<url_instagram>" [--transcribe]`.
- **Vídeo do YouTube:** redirecione para a skill `/yt` (`yt_transcribe_and_catalog.py`).
- **Fallback se bloqueado/SPA severa:** **Keenable MCP** → **Chrome DevTools MCP** → (Tier 3 Pago Fallback) **Bright Data MCP**. Nunca burlar login, age-gate ou CAPTCHA.

## Entrega
1. Garanta o frontmatter YAML com `resource_type` válido (`tool`, `github_repo`, `hf_resource`, `paper`, `book`, `document`, `report`, `research`, `video`, `website`, `concept`, `playbook`), `title`, `url`/`source_file`, `topics`, `status` e `tags`.
2. Confirme o manifest Bronze em `datasets/raw/` e o rebuild do Lakehouse (`uv run scripts/utilitarios/lakehouse_index.py build`).
3. Retorne o link clicável + resumo dos motores/fallbacks usados.
