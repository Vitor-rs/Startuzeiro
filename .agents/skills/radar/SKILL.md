---
name: radar
description: >-
  Varredura paralela de oportunidades de negócio em um nicho, país ou idioma específico (multi-país / multi-moeda), com isolamento estrito entre ideias, Apify multi-Actor (meta-ads/gmaps/trustpilot/g2), site_company_intel e fallbacks pagos (Semrush/Bigdata.com), gerando fichas OPP-XXX ranqueadas por ICE. Use quando o usuário pedir /radar <nicho/mercado>.
---

# Skill `/radar` — Descoberta Internacional Isolada

## Passos
1. Consulte o Lakehouse primeiro para evitar retrabalho:
   `uv run scripts/utilitarios/lakehouse_index.py search "<nicho>" --hops 1`
2. Confirme (ou pergunte se ambíguo) o escopo: **nicho**, **país(es)/região**, **idioma** e **teto de investimento inicial**.
3. Acione em paralelo (respeitando a escada Tier 0 → Tier 3 Pago Fallback):
   - `opportunity-scout`: sinais reais de bolso aberto usando `apify_intel.py` (`meta-ads`, `gmaps`, `trustpilot`, `g2` — valide com `--dry-run` se o lote for grande), Keenable/Scrapling em Reddit/HN/marketplaces.
   - `competitor-analyst`: `site_company_intel.py` nos principais incumbentes (stack, pagamentos, Wayback, rotas comerciais, CNPJ/GLEIF/SEC), recorrendo a **Semrush MCP** / **Bigdata.com MCP** / **Bright Data MCP** apenas como fallback para lacunas.
4. Crie notas isoladas em `oportunidades/<categoria>/OPP-XXX-<slug>.md` seguindo `metodologia/templates/template-oportunidade.md` (`ice_score = ice_i * ice_c * ice_e`, `payment_rail` realista para o Brasil).
5. Rode `uv run scripts/utilitarios/lakehouse_index.py build` e apresente tabela resumida com links clicáveis e recomendação de quais enviar para `/criticar`.
