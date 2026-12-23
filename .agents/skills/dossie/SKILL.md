---
name: dossie
description: >-
  Monta um dossiê 360° verificável sobre um concorrente, mercado, repositório GitHub ou ferramenta, usando a escada Scrapling -> Keenable -> Bright Data -> Chrome DevTools e salvando em pesquisas/ ou knowledge/recursos/. Use quando o usuário pedir /dossie <alvo>.
---

# Skill `/dossie` — Inteligência 360°

## Passos
1. Consulte o Lakehouse: `uv run scripts/utilitarios/lakehouse_index.py search "<alvo>" --hops 1`.
2. Colete dados reais usando `web-scraper-extractor` (ou diretamente via escada Scrapling → Keenable → Bright Data → Chrome DevTools).
3. Grave o resultado em `pesquisas/<concorrentes|mercado|ferramentas>/PESQ-XXX-<slug>.md` seguindo `metodologia/templates/template-pesquisa.md`, com URLs exatas, tabela de preços/país/moeda e lacunas exploráveis.
4. Atualize o Lakehouse (`uv run scripts/utilitarios/lakehouse_index.py build`) e devolva o resumo com links clicáveis.
