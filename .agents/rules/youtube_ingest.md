---
trigger: always_on
description: "Atalho automático gratuito para transcrever, segmentar por capítulos/chunks e catalogar vídeos do YouTube de qualquer duração."
---

# Automação de Ingestão do YouTube (`/ <link>` ou `/yt <link>`)

Sempre que o usuário enviar uma mensagem começando ou contendo `/ <link_do_youtube>`, `/yt <link>` ou pedir para transcrever um vídeo do YouTube:

1. Execute imediatamente o motor gratuito e resiliente:
   ```powershell
   uv run scripts/utilitarios/yt_transcribe_and_catalog.py "<link>"
   ```
2. Se o vídeo for longo (>30 min), leia por seções (`### [...]`) ou indexe primeiro e consulte via chunks:
   ```powershell
   uv run scripts/utilitarios/lakehouse_index.py build
   ```
3. Produza um **resumo executivo limpo** (sem patrocínios, cupons ou CTAs) e regrave no frontmatter/bloco `## 📌 Assunto Resumido` usando `--summary` ou edição direta do `.md` gerado em `yt_base/yt_lake/<titulo>.md`.
4. Extraia insights, conceitos, ferramentas, repositórios GitHub ou oportunidades aplicáveis e registre-os em `knowledge/conceitos/` ou `knowledge/recursos/` com `resource_type` adequado.
5. Responda com links clicáveis para o arquivo em `yt_base/yt_lake/`, o catálogo `yt_base/README.md`, canal, data, duração e resumo executivo.
