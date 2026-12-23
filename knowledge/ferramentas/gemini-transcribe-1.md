---
id: FER-067
resource_type: tool
nome: Gemini Transcribe 1
title: Gemini Transcribe 1
slug: gemini-transcribe-1
categoria: audio-voz
tipo: api-google-genai
status: ativo
url: https://aistudio.google.com/docs/transcribe
topics:
- transcricao
- audio
- asr
- gemini-api
tags:
- ferramenta
- audio-voz
- core-stack
- transcricao
---

# Gemini Transcribe 1 (`gemini-transcribe-1`)

Motor oficial de transcrição de áudio e vídeo local (e Reels baixados via Instagram) do **Startuzeiro**, integrado em `scripts/utilitarios/audio_transcribe.py` usando o SDK oficial `google-genai` (`v1beta`).

- **Capacidades:** até **8 horas** por requisição (`background=True` + polling automático em gravações `>= 50 min`), **93 idiomas** (autodetecção ou dicas BCP-47 via `--lang`), timestamps por palavra, **diarização até 8 falantes** (`<= 15 min`), vocabulário customizado (até `1.000` termos) e modo `smart` ou `verbatim`.
- **Segurança:** `GEMINI_API_KEY` sincronizada no Google Cloud Secret Manager (`startuzeiro-lab` → `startuzeiro-gemini-api-key`). Nunca é impressa nem versionada.
- **Integração:**
  - Direto: `uv run scripts/utilitarios/audio_transcribe.py "<arquivo>" --mode verbatim --timestamps --speakers`
  - Via roteador: `uv run scripts/utilitarios/ingest_router.py "<arquivo_audio_ou_video>"`
  - Instagram Reels: `uv run scripts/utilitarios/ig_ingest.py "<url_reel>" --transcribe`

## Conexões
- [[knowledge/ferramentas/README|Índice de Ferramentas]]
- [[knowledge/ferramentas/startuzeiro-intel-suite|Startuzeiro Multi-Crawler & Intel Suite]]
