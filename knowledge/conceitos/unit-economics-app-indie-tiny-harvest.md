---
id: CON-002
resource_type: concept
title: Unit Economics Real de Apps Indie — Bruto vs. Líquido, Infra e CPI
categoria: economia-unitaria
status: ativo
url: https://www.youtube.com/watch?v=KZpL-_VJtaM
topics:
- unit-economics
- cpi
- ltv
- cloud-cost
- app-store
created_at: '2026-12-23'
tags:
- conceito
- unit-economics
- cloud-cost
- case-real
---

# Unit Economics Real de Apps Indie (Lições do *Tiny Harvest*)

Números reais reportados em [[yt_base/yt_lake/my_indie_game_made_43_834_here_s_every_number]] mostrando por que **faturamento bruto engana**.

## De US$ 43.834 Brutos a ~US$ 10k Líquidos (~23% de margem antes da mão de obra)
| Linha | Valor Aproximado | % do Bruto |
| :--- | :--- | :--- |
| Receita bruta | `US$ 43.834` | 100% |
| Taxas Apple/Google | `-US$ 12k–13k` | ~29% |
| Marketing (Apple Ads, criadores, Google Ads) | `-US$ 5k–6k` | ~13% |
| Servidores/Infra (AWS Aurora pós-Instant DB) | `-US$ 4k` | ~9% |
| Ferramentas IA (Claude etc.) | `-US$ 2k` | ~5% |
| Imposto de renda (Alemanha, ~45%) | `-US$ 8k–9k` | ~20% |
| **Sobrou (sem pagar horas de Simon e Joe)** | **`~US$ 10k` (`~$800/mês`)** | **~23%** |

## Armadilhas Reais para Evitar nos Nossos Experimentos
1. **Lock-in e salto de infra:** o encerramento do Instant DB forçou migração para AWS Aurora (`$25–30/mês` → `~$800/mês`, `~30×`). Sempre ative alertas de billing/budget no dia 1 e otimize compressão (economizou `~$140/mês`).
2. **Desperdício em IA generativa:** gerar arte nas configurações padrão custou `~$700` extra; ajustar qualidade/modelo reduziu drasticamente com resultado equivalente.
3. **Mídia paga sem LTV > CPI:**
   - **Apple Ads:** `~$1,30`/install vs `~$0,95` LTV → prejuízo.
   - **Criadores (TikTok/YT):** `~$400` → ~10 installs → ~1 comprador → prejuízo.
   - **Google Ads (Android):** `~$0,43`/install (exige validação de LTV Android vs iOS antes de escalar).
4. **Alavanca imediata no iOS:** abrir ticket para entrar no **App Store Small Business Program** reduz a comissão de **30% para 15%**.
5. **Regra Startuzeiro (`devils-advocate`):** todo cálculo de `OPP-XXX` deve descontar taxas de plataforma, infra variável por usuário, imposto e custo de aquisição (`CPI/CAC < LTV`) antes de aprovar escala.

## Conexões
- [[yt_base/yt_lake/my_indie_game_made_43_834_here_s_every_number]]
- [[knowledge/conceitos/escada-monetizacao-supporter-packs]]
