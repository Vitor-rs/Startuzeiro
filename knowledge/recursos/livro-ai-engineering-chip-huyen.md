---
id: BOOK-003
resource_type: book
title: "AI Engineering: Building Applications with Foundation Models"
author: "Chip Huyen"
year: 2025
categoria: engenharia-ia
status: curado
source_file: "AI Engineering Building Applications With Foundation Models -- Chip Huyen -- 2025 -- O'Reilly Media -- e5f152362dbe404029776cc82641558d -- Anna’s Archive.epub"
source_drive_path: "G:\\Meu Drive\\AREAS\\PKM\\BASE_LIVROS\\Book_Lake\\AI Engineering Building Applications With Foundation Models -- Chip Huyen -- 2025 -- O'Reilly Media -- e5f152362dbe404029776cc82641558d -- Anna’s Archive.epub"
local_full_md: "datasets/processed/books/ai_engineering_chip_huyen.md"
extraction_engine: markitdown-fallback
page_count: 616
word_count_full: 175336
topics:
- ai-engineering
- llm
- rag
- agentes
- evals
- custos
created_at: '2026-12-23'
tags:
- livro
- ai-engineering
- llm
- rag
- modo-hibrido
---

# BOOK-003: AI Engineering (Chip Huyen, O'Reilly 2025)

> **Modo Híbrido:** o EPUB permanece exclusivamente no Google Drive e o Markdown integral (`175.336` palavras, `1.205,7 KB`) fica apenas localmente em `datasets/processed/books/ai_engineering_chip_huyen.md` (gitignored e fora do índice BM25). Use esta nota para decisões de produto, arquitetura, custo e avaliação — e consulte o Markdown local sob demanda para detalhes técnicos.

## Mapa de Capítulos
1. Introduction to Building AI Applications with Foundation Models (casos de uso, planejamento, *AI Engineering Stack*)
2. Understanding Foundation Models (dados de treino, modelagem, *post-training*, *sampling*)
3. Evaluation Methodology (métricas de LM, avaliação exata, *AI as a Judge*, avaliação comparativa)
4. Evaluate AI Systems (*Evaluation-Driven Development*, custo & latência, seleção de modelos, pipeline em 3 passos)
5. Prompt Engineering (*system* vs. *user*, versionamento, prompts defensivos, *prompt injection*)
6. RAG and Agents (arquitetura RAG, *sparse vs. dense retrieval*, otimização, agentes, planejamento, modos de falha, memória)
7. Finetuning (quando fazer finetuning vs. RAG, gargalos de memória, quantização, PEFT)
8. Dataset Engineering (visão *data-centric*, curadoria, cobertura, síntese, processamento)
9. Inference Optimization (TTFT, TPOT, *throughput*, custo, KV cache)
10. AI Engineering Architecture and User Feedback (arquitetura em 5 passos, *monitoring* vs. *observability*, feedback do usuário)

## Principais Frameworks e Regras Práticas

### 1. *Evaluation-Driven Development* (Ch. 3 e Ch. 4)
- Não ter um pipeline confiável de avaliação é um dos maiores bloqueios à adoção real de aplicações de IA.
- Pipeline em 3 passos: (1) avaliar **cada componente** do sistema isoladamente; (2) criar diretrizes claras de avaliação; (3) definir métodos e dados (exata, *AI-as-a-Judge*, comparativa, + sanity check humano).
- Avalie sempre **qualidade × custo × latência** antes de escolher ou trocar de modelo.

### 2. RAG vs. Finetuning & Recuperação Híbrida (Ch. 6 e Ch. 7)
- **RAG** vence quando o conhecimento muda com frequência, precisa de rastreabilidade/citação ou excede a janela de contexto — melhora precisão reduzindo custo de contexto.
- Comparação central: ***sparse retrieval* (BM25/léxico) vs. *dense retrieval* (embeddings/semântico)** — justifica exatamente começar com DuckDB FTS BM25 + grafo e só evoluir para embeddings/híbrido quando necessário.
- **Agentes:** avalie especificamente os modos de falha únicos de **planejamento, execução de ferramentas (*tool calling*) e eficiência**.

### 3. Prompt Engineering Defensivo (Ch. 5)
- Trate prompts como código (itere, avalie, versione).
- Em apps voltados a clientes externos, inclua defesas contra *jailbreaking*, *prompt injection* e extração reversa de prompts proprietários.

### 4. Trade-off Latência × Throughput × Custo (Ch. 9)
- Latência de LLM se divide em **TTFT** (*Time to First Token*, fase *prefilling*) e **TPOT** (*Time Per Output Token*, fase *decoding*).
- Reduzir custo geralmente aceita maior latência (ex.: processamento em lote/assíncrono); reduzir latência exige mais gasto — variável decisiva na economia unitária de SaaS/serviços de IA.

### 5. Arquitetura Progressiva de Apps de IA em 5 Passos (Ch. 10)
1. **Enhance Context** (RAG / memória / ferramentas)
2. **Put in Guardrails** (validação de entrada e saída)
3. **Add Model Router and Gateway** (rotear tarefas fáceis para modelos baratos e difíceis para frontier)
4. **Reduce Latency with Caches** (*exact caching* e *semantic caching*)
5. **Add Agent Patterns** (somente quando workflows determinísticos não bastarem)
- Feche o ciclo com **observabilidade** e **captura de feedback conversacional**.

## Aplicação Direta no Startuzeiro
- **Evolução do Lakehouse/RAG:** valida a decisão atual em [[metodologia/arquitetura-lakehouse-rag]] — manter BM25 + grafo enquanto o acervo for pequeno e adicionar *dense retrieval* (`gemini-embedding` + `vss`) apenas acima de ~1.000 notas.
- **Ofertas em `oportunidades/ia-aplicada/` e `automacao/`:** precificar usando TTFT/TPOT, **Model Router** (modelo barato p/ triagem, caro só p/ exceção) e **caching** para proteger margem líquida — alinhado a [[knowledge/conceitos/unit-economics-app-indie-tiny-harvest]].
- **Segurança dos nossos agentes:** aplicar *guardrails* de entrada/saída (como já fazemos no `guard_secrets.py`) e tratar páginas raspadas como dados não confiáveis (defesa contra *prompt injection*).

## Conexões
- [[metodologia/arquitetura-lakehouse-rag]]
- [[knowledge/conceitos/unit-economics-app-indie-tiny-harvest]]
- [[knowledge/recursos/livro-the-product-minded-engineer]]
- [[knowledge/ferramentas/startuzeiro-intel-suite]]
