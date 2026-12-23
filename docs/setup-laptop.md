# Guia de Setup em Nova Máquina (Laptop / Desktop)

Este guia configura o **Startuzeiro v2** em qualquer máquina Windows (desktop ou laptop) **sem copiar e colar chaves de API** e mantendo o repositório 100% livre de segredos.

---

## 1. Pré-requisitos

- **Google Antigravity** (App + CLI `agy`)
- **Git** e conta autenticada no GitHub (`gh auth login` ou plugin `github`)
- **uv** (`powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`)
- **Node.js** (22+, necessário para o launcher stdio do MCP `apify`: `apify_mcp_launcher.mjs`)
- **`ffmpeg` / `ffprobe`** (necessários para extrair áudio e medir duração de vídeos/Reels em `audio_transcribe.py` com `gemini-transcribe-1`)
- **Google Cloud CLI (`gcloud`)** autenticado (`gcloud auth login`) para puxar segredos do projeto `startuzeiro-lab`
- **Obsidian** (com **Bases** ativado em *Core plugins* + plugin comunitário `obsidian-git` para sincronizar notas)

---

## 2. Clonar e rodar o setup automático

```powershell
git clone https://github.com/Vitor-rs/Startuzeiro.git
cd Startuzeiro
.\scripts\setup\setup_machine.ps1
```

O script faz:
1. Confere `uv`, `git`, `agy`, `gcloud`, `obsidian`, `node`, `ffmpeg` e `ffprobe`.
2. Instala `scrapling[all]` (via `uv tool`) + navegadores (`scrapling install`).
3. Registra os servidores MCP locais `scrapling` e `apify` (via `apify_mcp_launcher.mjs`, sem chave hardcoded) no Antigravity.
4. Sincroniza seus segredos do **Google Cloud Secret Manager** (`--project=startuzeiro-lab`, prefixo `startuzeiro-`) direto para o `.env` local — **sem alterar seu projeto global do `gcloud`** (como `datalab`).
5. Constrói o índice local **DuckDB Lakehouse** (`datasets/lakehouse.duckdb`).

> **Nota sobre livros (Modo Híbrido):** apenas as fichas curadas `BOOK-XXX` (`knowledge/recursos/livro-*.md`) são sincronizadas via Git. Os Markdowns integrais ficam localmente em `datasets/processed/books/` (gitignored e fora do BM25).

> **Importante:** Nunca coloque chaves reais em `.env.example`, scripts ou notas Markdown. O arquivo `.env` está no `.gitignore` e existe um hook `PreToolUse` (`.agents/hooks.json`) que bloqueia commits com padrões de segredos.

---

## 3. Como gerenciar segredos via Google Cloud Secret Manager

Todos os segredos do projeto usam o prefixo `startuzeiro-` no projeto GCP **`startuzeiro-lab`**:

| Variável no `.env` | Secret ID no GCP (`startuzeiro-lab`) |
| :--- | :--- |
| `GEMINI_API_KEY` | `startuzeiro-gemini-api-key` |
| `BRIGHTDATA_API_KEY` | `startuzeiro-brightdata-api-key` |
| `CONTEXT7_API_KEY` | `startuzeiro-context7-api-key` |
| `EXA_API_KEY` | `startuzeiro-exa-api-key` |
| `HUNTER_API_KEY` | `startuzeiro-hunter-api-key` |
| `APOLLO_API_KEY` | `startuzeiro-apollo-api-key` |
| `CLAY_API_KEY` | `startuzeiro-clay-api-key` |
| `HF_TOKEN` | `startuzeiro-hf-token` |
| `APIFY_TOKEN` | `startuzeiro-apify-token` |

Comandos disponíveis (nenhum imprime valores no terminal):

```powershell
# Checar status da API e listar segredos cadastrados (apenas nomes)
uv run scripts/setup/sync_secrets.py status

# Salvar/atualizar uma chave no GCP (prompt oculto seguro)
uv run scripts/setup/sync_secrets.py push --key GEMINI_API_KEY

# Ou subir a partir do .env local
uv run scripts/setup/sync_secrets.py push --key BRIGHTDATA_API_KEY --from-env

# Baixar todas as chaves para o .env de outra máquina
uv run scripts/setup/sync_secrets.py pull
```

---

## 4. Plugins recomendados no Antigravity

- **Ativos para o Startuzeiro:** `obsidian`, `chrome-devtools-plugin` (+ MCP standalone `chrome-devtools-mcp`), `scrapling` (MCP local), `apify` (MCP local stdio), `keenable`, `virustotal`, `stitch`, `mobbin`, `modern-web-guidance-plugin`, `gemini-api`, `context7`, `algolia-docsearch`, `google-developer-knowledge`, `github`, `gdrive`, `gdocs`, `gsheets`, `gslides`, `gcalendar`, `egm`.
- **Ativos em Tier 3 (Pagos em Fallback Estrito):** `semrush`, `bigdata-com`, `bright-data` (use somente quando Tiers 0–2 não cobrirem o dado).
- **Desativados neste fluxo:** `harness-antigravity`, `figma`, `firecrawl`, `google-antigravity-sdk`, `android-cli-plugin`, `scientific-literature`, `science-overview`, `firebase`, `google-cloud-developer`, `cloudflare`, `data-agent-kit-plugin`.

Após rodar o setup em uma nova máquina, **reinicie a sessão do Antigravity** para recarregar MCPs, skills, agentes e hooks.
