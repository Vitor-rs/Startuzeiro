---
name: criticar
description: >-
  Executa crítica adversarial em contexto limpo ("Goldfish") sobre uma única oportunidade OPP-XXX usando o subagente devils-advocate, sem contaminação de outros nichos. Use quando o usuário pedir /criticar <OPP-XXX>.
---

# Skill `/criticar` — Auditoria Adversarial Isolada

## Passos
1. Localize apenas o arquivo da `OPP-XXX` solicitada e os dossiês `PESQ-XXX` diretamente linkados nela. **Não** carregue outras oportunidades.
2. Invoque o subagente `devils-advocate` passando somente o conteúdo dessa `OPP-XXX` e suas evidências diretas.
3. Registre a seção `## Crítica Adversarial` no arquivo da oportunidade, atualize `status` (`critica`, `validando` ou `arquivada` após confirmação do usuário) e rode `uv run scripts/utilitarios/lakehouse_index.py build`.
4. Apresente o veredito (`GO`, `PIVOT` ou `KILL`), os 3 principais riscos e o próximo passo mais barato.
