---
name: yt
description: >-
  Transcreve vídeos do YouTube de qualquer duração usando o motor 100% gratuito (youtube-transcript-api + yt-dlp), segmenta por capítulos/chunks, grava síntese executiva limpa e indexa no DuckDB Lakehouse. Use quando o usuário enviar / <link_youtube>, /yt <link> ou pedir transcrição.
---

# Skill `/yt` — Ingestão Gratuita de Vídeos do YouTube

## Passos
1. Rode `uv run scripts/utilitarios/yt_transcribe_and_catalog.py "<link>"`.
2. Leia o arquivo gerado em `yt_base/yt_lake/<slug>.md` (se >30 min, rode `lakehouse_index.py build` e inspecione seções `### [...]` ou `--chunks` para cobrir o vídeo inteiro sem estourar o contexto).
3. Gere um resumo executivo objetivo (sem propagandas, cupons ou CTAs) e regrave no frontmatter + `## 📌 Assunto Resumido` e atualize `yt_base/README.md` com `uv run scripts/utilitarios/yt_transcribe_and_catalog.py --rebuild-catalog`.
4. Extraia conceitos, ferramentas, repos GitHub e oportunidades relevantes para `knowledge/conceitos/` ou `knowledge/recursos/` com `resource_type` apropriado.
5. Rode `uv run scripts/utilitarios/lakehouse_index.py build` e responda com links clicáveis.
