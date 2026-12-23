---
trigger: model_decision
description: "Rules whenever scraping websites, fetching SERPs, extracting PDF/EPUB/DOCX documents, or cataloging tools, GitHub repos, Hugging Face resources, papers, or books into the Startuzeiro Lakehouse."
---

# Padrão de Ingestão, Multi-Crawler e Inteligência 360°

1. **Porta de entrada adaptativa (Tier 0, `$0`):** prefira `scripts/utilitarios/ingest_router.py "<url_ou_arquivo>"` (perfis `auto` / `light` / `standard` / `deep` + `--intel`).
   - Wikipedia → API REST/MediaWiki (`light`, `$0`)
   - GitHub / Hugging Face / Reddit / Gov → APIs públicas ou HTTP/Scrapling
   - Sites comerciais / landing pages / lojas → cascata HTTP → Scrapling `get` → Scrapling `fetch` + `site_company_intel.py`
2. **Inteligência estruturada de sites/empresas:**
   - **Tier 0 (`$0`):** `uv run scripts/utilitarios/site_company_intel.py "<url>"` (RDAP, Cloudflare DoH DNS, `crt.sh`, tech stack/checkout, `robots`/`sitemap`/`llms.txt`, Wayback CDX, BrasilAPI CNPJ/QSA, GLEIF, SEC EDGAR, GitHub API) e `uv run scripts/utilitarios/site_watch.py` (diff local de preços/LPs sem Docker).
   - **Tier 1 (`$0`):** Scrapling MCP, Keenable MCP, VirusTotal MCP e Chrome DevTools MCP.
   - **Tier 2 (Freemium):** `uv run scripts/utilitarios/ig_ingest.py "<url_ig>"` (Instagram sem login) e `uv run scripts/utilitarios/apify_intel.py <meta-ads|gmaps|trustpilot|g2> ...` (use `--dry-run` antes de lotes grandes). Chaves B2B opcionais (Hunter/Exa/Apollo) só rodam com `--enrich-optional`.
   - **Tier 3 (Pagos em Fallback Estrito):** **Semrush MCP**, **Bigdata.com MCP** e **Bright Data MCP** — acione **apenas** se os Tiers 0–2 não fornecerem o dado necessário (ex.: tráfego estimado, filings/financials ou SERP bloqueada).
3. **Documentos e livros locais:**
   - **PDFs:** converta com **PyMuPDF4LLM** via `uv run scripts/utilitarios/doc_to_markdown.py "<arquivo>" --type <book|paper|document|report> [--index]` (se sinalizar `needs_ocr: true`, recomende OCR `FER-018` PaddleOCR ou visão multimodal).
   - **Livros (`.epub`/`.mobi`/`.fb2` ou `--type book`) — Modo Híbrido automático:** **nunca** copie `.epub`/`.pdf` para o repo. O pipeline (`ingest_router.py` / `doc_to_markdown.py`) grava o integral em `datasets/processed/books/` (gitignored, fora do BM25) e cria a ficha Silver `knowledge/recursos/livro-<slug>.md` (`id: BOOK-XXX`, `status: pendente_curadoria`). Destile os frameworks reais a partir do integral e mude para `status: curado`. Use `--full` apenas quando quiser indexar o livro inteiro em `datasets/docs/`.
4. **Mídia local e Reels (áudio/vídeo):** motor oficial **`gemini-transcribe-1`** via `uv run scripts/utilitarios/audio_transcribe.py "<arquivo>"` (padrão de `ingest_router.py`; também integrado em `ig_ingest.py --transcribe`). Suporta até 8h (`background=True` para ≥50 min), 93 idiomas, timestamps por palavra e diarização até 8 falantes (≤15 min).
5. **Ética / Anti-bypass:** nunca burlar logins, age-gates, paywalls ou CAPTCHAs; registre `blocked_reason` no `manifest.json` Bronze.
6. **Classificação obrigatória (`resource_type`):** `tool` | `github_repo` | `hf_resource` | `paper` | `book` | `document` | `report` | `video` | `website` | `concept` | `playbook` | `research` | `opportunity` | `experiment`.
7. **Atualização do índice:** ao finalizar, execute `uv run scripts/utilitarios/lakehouse_index.py build`.
