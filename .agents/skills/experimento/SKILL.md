---
name: experimento
description: >-
  Desenha um experimento falseável de até 7 dias em pasta isolada experimentos/EXP-XXX/README.md para validar uma OPP-XXX com custo mínimo antes de construir infraestrutura. Use quando o usuário pedir /experimento <OPP-XXX>.
---

# Skill `/experimento` — Teste Falseável em ≤7 Dias

## Passos
1. Leia a `OPP-XXX` indicada e confirme que `payment_rail` e `falsifiable_7d_test` estão definidos.
2. Crie a pasta isolada `experimentos/EXP-XXX/` com `README.md` baseado em `metodologia/templates/template-experimento.md` (hipótese falseável, métrica objetiva de sucesso/falha, teto de orçamento, canais, prazo ≤7 dias e caminho de dados em `datasets/`).
3. Conecte o experimento na seção `## Experimentos Associados` da `OPP-XXX` (sem alterar outros nichos).
4. Rode `uv run scripts/utilitarios/lakehouse_index.py build` e entregue o checklist de execução diária.
