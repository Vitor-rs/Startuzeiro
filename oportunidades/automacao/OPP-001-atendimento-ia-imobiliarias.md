---
id: OPP-001
resource_type: opportunity
title: "Automação de Triagem e Agendamento com IA para Imobiliárias Locais"
niche: automacao-imobiliarias
status: descoberta
target_markets:
  - BR
currency: BRL
target_monthly_rev_brl: "3000-9000"
payment_rail: "Pix / Asaas / Boleto"
distribution_channel: "Outreach direto p/ imobiliárias anunciando no Meta Ads"
ice_i: 8
ice_c: 7
ice_e: 8
ice_score: 448
falsifiable_7d_test: "Abordar 15 imobiliárias anunciantes com vídeo Loom de demo; meta >=3 reuniões e 1 piloto pago"
topics: [imobiliaria, whatsapp, automacao, atendimento-ia]
created_at: 2026-09-22
tags: [imobiliaria, whatsapp, n8n, ia, leads]
---

# OPP-001: Automação de Triagem e Agendamento com IA para Imobiliárias Locais

## 1. Resumo Executivo

Implementar um agente de IA no WhatsApp integrado ao CRM imobiliário para qualificar leads que entram fora do horário comercial (noites e finais de semana), respondendo dúvidas sobre imóveis e pré-agendando visitas diretamente na agenda do corretor de plantão.

---

## 2. A Dor & O Público-Alvo (ICP)

- **ICP:** Pequenas e médias imobiliárias locais (3 a 15 corretores) que investem em anúncios (Meta Ads / portais), mas demoram horas para responder contatos.
- **Dor urgente:** Leads esfriam rapidamente (tempo médio de resposta >2h). Corretores perdem tempo com curiosos fora da faixa de renda.
- **Custo de não resolver:** Perda direta de comissões de R$ 5.000 a R$ 20.000 por venda não concluída.

---

## 3. Solução Proposta & Modelo de Receita

- **Modelo:** Setup inicial (R$ 1.500) + Manutenção/Hospedagem recorrente (R$ 450 a R$ 750/mês).
- **Entrega técnica:** Fluxo no [[knowledge/ferramentas/n8n|n8n]] conectado à WhatsApp Cloud API + LLM de triagem e base de imóveis.
- **Trilho de recebimento:** Pix / Asaas (contrato recorrente mensal).

---

## 4. Benchmark & Concorrentes

| Concorrente | Mercado / País | Moeda / Preço | O que faz bem | Brecha explorável |
| :--- | :--- | :--- | :--- | :--- |
| Chatbots SaaS genéricos | BR | BRL 300–800/mês | Painel visual | Respostas robóticas em árvore; pouca integração local |
| Agências de tráfego locais | BR | BRL 1.500–4.000/mês | Geram volume de leads | Não resolvem velocidade de atendimento |

---

## 5. Hipótese Falseável (≤7 Dias)
> **"Se abordarmos 15 imobiliárias anunciando ativamente no Meta Ads oferecendo auditar o tempo de resposta e demonstrar um bot de triagem em vídeo personalizado, pelo menos 3 aceitarão uma reunião e 1 contratará um piloto pago."**

---

## 6. Crítica Adversarial (Preenchido por `/criticar`)
*(Pendente — rodar `/criticar OPP-001` em contexto limpo.)*

---

## 7. Experimentos Associados
- `[[EXP-001-auditoria-tempo-resposta-imobiliarias]]`

## 8. Próximos Passos
- [ ] Listar 15 imobiliárias anunciando ativamente na Biblioteca de Anúncios da Meta
- [ ] Testar tempo de resposta em um domingo à noite
- [ ] Gravar demo de 2 minutos no Loom
