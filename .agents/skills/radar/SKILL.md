---
name: radar
description: >-
  Varredura paralela de oportunidades de negócio em um nicho, país ou idioma específico (multi-país / multi-moeda), com isolamento estrito entre ideias e geração de fichas OPP-XXX ranqueadas por ICE. Use quando o usuário pedir /radar <nicho/mercado> ou quiser descobrir novas oportunidades.
---

# Skill `/radar` — Descoberta Internacional Isolada

## Passos
1. Consulte o Lakehouse primeiro para evitar retrabalho:
   `uv run scripts/utilitarios/lakehouse_index.py search "<nicho>" --hops 1`
2. Confirme (ou pergunte se ambíguo) o escopo: **nicho**, **país(es)/região**, **idioma** e **teto de investimento inicial**.
3. Acione em paralelo (se o runtime permitir subagentes):
   - `opportunity-scout` para mapear dores com disposição real a pagar (reviews 1–3★, anúncios ativos, marketplaces, Reddit/HN).
   - `competitor-analyst` para mapear preços, moedas, canais e brechas dos players atuais.
4. Crie notas isoladas em `oportunidades/<categoria>/OPP-XXX-<slug>.md` seguindo `metodologia/templates/template-oportunidade.md` (`ice_score = ice_i * ice_c * ice_e`, `payment_rail` realista para o Brasil).
5. Rode `uv run scripts/utilitarios/lakehouse_index.py build` e apresente tabela resumida com links clicáveis e recomendação de quais enviar para `/criticar`.
