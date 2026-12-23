---
trigger: glob
globs: "**/pesquisas/**/*.md"
description: "Padrão de evidência, URLs verificadas e benchmark multi-país para dossiês de pesquisa."
---

# Padrão de Dossiês de Pesquisa (`PESQ-XXX`)

1. **Frontmatter obrigatório:** `id`, `resource_type: research`, `title`, `niche`, `target_markets`, `currency`, `status`, `sources`, `topics`, `created_at`, `tags`.
2. **Evidência real obrigatória:** cite URLs exatas de todas as fontes coletadas; nunca invente preços, tráfego ou avaliações.
3. **Tabela comparativa:** inclua coluna de **país/mercado** e **moeda/preço** de cada concorrente, além de reclamações reais (1–3★) e lacunas exploráveis.
4. **Indexação:** após gravar/atualizar, execute `uv run scripts/utilitarios/lakehouse_index.py build`.
