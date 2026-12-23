# Regras Constitucionais — Startuzeiro v2

## 1. Princípio Fundamental
- **A infraestrutura deve ser menor que a pesquisa.**
- Todo conhecimento vive em **Markdown + metadados YAML**, indexado no **DuckDB Lakehouse** (`datasets/lakehouse.duckdb`) e navegado via **Obsidian Bases** (`dashboards/*.base`). Não crie servidores web customizados.

## 2. Mandato Internacional (Multi-País / Multi-Moeda)
- O objetivo é estruturar **2 a 3 nichos consistentes** gerando equivalente a **R$ 5.000 a R$ 15.000+/mês** em qualquer país ou moeda (EUA, Europa, UK, LATAM, Brasil, Global — **sem viés exclusivo para USD**).
- Toda oportunidade precisa declarar `target_markets`, `currency` e um trilho real de recebimento no Brasil (`payment_rail`: Paddle, Lemon Squeezy, Polar.sh, PartnerStack, Wise, Payoneer, Stripe, Pix, etc.).

## 3. Escada de Coleta Custo-Zero
Ao pesquisar ou extrair conteúdo web, siga sempre esta ordem:
1. **Scrapling MCP** (`scrapling` local, `$0`, stealth/adaptive) — primário.
2. **Keenable MCP** (`keenable`, `$0`, sem API key) — busca web e Markdown limpo.
3. **Bright Data MCP** (`bright-data`, 5.000 grátis/mês) — SERPs internacionais e páginas protegidas.
4. **Chrome DevTools MCP** — Ad Libraries, fluxos JS interativos e QA visual.
*(Firecrawl e TranscriptAPI foram removidos deste projeto.)*

## 4. Ingestão de Documentos e Lakehouse
- PDFs, EPUBs, MOBI, XPS, FB2 e CBZ devem usar **PyMuPDF4LLM** via `uv run scripts/utilitarios/doc_to_markdown.py`.
- Antes de pesquisar um tema do zero, consulte o Lakehouse: `uv run scripts/utilitarios/lakehouse_index.py search "<tema>" --hops 1`.
- Ao adicionar ou atualizar notas/recursos/pesquisas/vídeos, rode `uv run scripts/utilitarios/lakehouse_index.py build`.

## 5. Isolamento, Score ICE e Segurança
- **Fórmula ICE única:** `ICE = I × C × E` (escala 1 a 1.000) + Gate de Viabilidade de Recebimento.
- **Isolamento estrito:** cada oportunidade (`OPP-XXX`) e experimento (`EXP-XXX`) deve ser analisado sem contaminar premissas com outros nichos. Críticas usam o subagente `devils-advocate` em contexto limpo.
- **Segredos:** nunca grave chaves de API em código, `.env.example` ou Markdown; use `uv run scripts/setup/sync_secrets.py` (Google Cloud Secret Manager `startuzeiro-lab`).

## 6. Comunicação Ativa
- Sempre que houver ambiguidade estratégica, escolha de nicho/país ou trade-off de negócio durante o pipeline, **pergunte diretamente ao usuário** antes de assumir.
