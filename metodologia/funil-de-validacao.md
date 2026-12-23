# Funil de Validação do Startuzeiro v2

> **Princípio Fundamental:** *"A infraestrutura deve ser menor que a pesquisa."*  
> Antes de construir software complexo ou pagar ferramentas caras, validamos disposição real a pagar com evidências e experimentos isolados.

---

## 1. Estágios Oficiais (Alinhados ao Kanban `dashboards/Pipeline-Oportunidades.base`)

```text
descoberta → pesquisando → critica → validando → executando
                                         │
                                         └──→ arquivada (archive/)
```

1. **`descoberta`:** hipótese inicial registrada em `oportunidades/<categoria>/OPP-XXX-<slug>.md` (problema + hipótese de monetização + `target_markets` + `currency`).
2. **`pesquisando`:** dossiê real em `pesquisas/` (`PESQ-XXX`) via escada em 4 Tiers — Tier 0 (`site_company_intel.py` / `ingest_router.py`) → Tier 1 (`Scrapling` / `Keenable` / `VirusTotal` / `Chrome DevTools`) → Tier 2 (`apify_intel.py`: `meta-ads`, `gmaps`, `trustpilot`, `g2`) → Tier 3 Pago Fallback (`Semrush` / `Bigdata.com` / `Bright Data`) — com URLs verificadas, preços por país/moeda e reclamações reais (1–3★).
3. **`critica`:** auditoria adversarial em **contexto limpo ("Goldfish")** via `/criticar OPP-XXX` (`devils-advocate`), checando CAC, saturação, unidade econômica e `payment_rail` Brasil → mercado-alvo.
4. **`validando`:** teste falseável de até 7 dias em pasta dedicada **`experimentos/EXP-XXX/README.md`** (outreach, LP de lista de espera, pré-venda manual ou micro-campanha). Gate obrigatório: `payment_rail` viável confirmado.
5. **`executando`:** tração real / pagamento comprovado. Aqui o negócio pode evoluir para repositório próprio ou produto recorrente.
6. **`arquivada`:** hipótese encerrada com aprendizado registrado (mover para `archive/` sem apagar o histórico).

---

## 2. Regra de Isolamento entre Nichos e Projetos

- Cada oportunidade (`OPP-XXX`) e experimento (`EXP-XXX`) vive isolado.
- **Nunca** misture premissas, taxas de conversão ou preços de um nicho em outro durante pesquisas ou críticas.
- O objetivo do portfólio é escolher **2 a 3 nichos consistentes** que juntos (ou individualmente) alcancem o equivalente a **R$ 5.000–15.000+/mês**.
