---
trigger: glob
globs: "**/oportunidades/**/*.md"
description: "Schema unificado internacional, fórmula ICE única e isolamento anti-contaminação para oportunidades."
---

# Padrão e Isolamento de Oportunidades (`OPP-XXX`)

1. **Frontmatter obrigatório:**
   - `id`, `resource_type: opportunity`, `title`, `niche`, `target_markets` (lista de países/regiões), `currency`, `target_monthly_rev_brl`, `payment_rail`, `distribution_channel`, `ice_i`, `ice_c`, `ice_e`, `ice_score` (`I × C × E`, 1–1000), `status` (`descoberta` | `pesquisando` | `critica` | `validando` | `executando` | `arquivada`), `falsifiable_7d_test`, `created_at`, `tags`.
2. **Fórmula ICE única:** sempre calcule `ice_score = ice_i * ice_c * ice_e`. Não misture média `(I+C+E)/3`.
3. **Isolamento anti-contaminação:** não copie métricas, tickets ou conclusões de outra oportunidade/nicho para dentro deste arquivo. Avaliações críticas devem rodar via subagente `devils-advocate` em contexto limpo.
4. **Gate de recebimento:** nenhuma oportunidade avança para `validando` sem especificar como o dinheiro chega de forma viável no Brasil.
