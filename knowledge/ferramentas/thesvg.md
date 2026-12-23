---
id: FER-068
resource_type: tool
nome: theSVG
title: theSVG
slug: thesvg
categoria: design-assets
tipo: open-source
status: avaliar
url: https://thesvg.org/
github_url: https://github.com/glincker/thesvg
docs_url: https://thesvg.org/docs
topics:
- svg
- design-assets
- brand-logos
- mcp
- ui
- icons
created_at: '2026-12-23'
tags:
- ferramenta
- design-assets
- open-source
- icons
- svg
---

# FER-068: theSVG

## O que é
Biblioteca open-source de logotipos oficiais de marcas, ícones de arquitetura cloud, bandeiras e ícones de interface (**GLINR Studios**), com manifest estático, `llms.txt` e servidor MCP — sem cadastro e sem API key.

- **GitHub:** [`glincker/thesvg`](https://github.com/glincker/thesvg) — **`3.571` stars**, `300` forks, `TypeScript`, licença **`MIT`**, último push `2026-12-23` *(OpenSSF Best Practices + npm provenance verificada)*.
- **Escala do acervo:** **`8.100+` ícones** e **`15.100+` variantes** em `150+` categorias e `21` famílias (Google `103`, Microsoft `75`, Adobe `32`, Amazon `18`, Apple `16`, JetBrains `16`, IBM `14`, Atlassian `10`, Meta `8`, Vercel `8`, etc.):
  - Brand icons (`4.800+`), Auth badges (`858`), AWS Architecture (`739`, 2026-Q1), Azure (`626`, 2026-Q1), Community dev tools (`256`), Google Cloud (`214`, 2026-Q1), Kubernetes CNCF (`38`), Flags (`263` países/regiões em `4x3`/`square`/`circle`), UI icons próprios (`1.243` em 7 estilos).
- **Variantes padronizadas:** `default`, `mono`, `light`, `dark`, `wordmark`, `wordmarkLight`, `wordmarkDark`.
- **Tração recente:** post no [daily.dev](https://daily.dev/posts/thesvg-the-open-svg-brand-library-8-000-logos-as-svg-react-vue-svelte-cdn-cli-or-mcp-3-3k-s-hdehfnh36) (`@gdsks`, 16/12/2026) somou `23K` impressões, `46` upvotes e `3.3k` stars (já em `3.571` na checagem atual).

## Formas de Consumo
- **CDN / HTML (zero install):** `https://thesvg.org/icons/<slug>/default.svg` ou jsDelivr `https://cdn.jsdelivr.net/npm/@thesvg/static@latest/dist/svg/<slug>/default.svg`
- **REST API estática (JSON sem auth):** `https://thesvg.org/api/registry.json`, `/api/icons-full.json`, `/api/families.json`
- **CLI (estilo shadcn):** `npx @thesvg/cli add github`
- **Pacotes npm (tree-shakeable, ESM/CJS, tipados):** `thesvg`, `@thesvg/icons`, `@thesvg/react`, `@thesvg/vue`, `@thesvg/svelte`, `@thesvg/react-native`, `@thesvg/flags`, `@thesvg/ui`, `@thesvg/ui-react`, `@thesvg/ui-vue`, `@thesvg/ui-svelte`, `@thesvg/ui-react-native`
- **MCP Server local (`stdio`):** `npx @thesvg/mcp-server` *(não instalado no Antigravity por ora para preservar o orçamento de contexto; prefira CDN/CLI/API ou instale só se criar muitos frontends).*
- **Agent Skill:** `npx skills add glincker/thesvg`
- **Ecossistema extra:** plugin Figma, extensão VS Code, Raycast, Neovim, Alfred, Browser Extension (Beta), Homebrew (`glincker/thesvg`) e conjuntos **Iconify** (`thesvg` / `thesvg-color` — compatível com diagramas Mermaid e Draw.io/Excalidraw).

## Raio-X Técnico (`site_company_intel.py` em `thesvg.org`)
- **Infraestrutura:** Next.js estático servido via **GitHub Pages** (`server: GitHub.com`, `via: 1.1 varnish`), DNS **Cloudflare**, **Google Analytics / GTM**, TXT `Brevo / Sendinblue` + `Google` + `Cloudflare`.
- **Domínio (RDAP):** registrado em `2026-03-07` (`Spaceship, Inc.`, expira `2027-03-07`), `9` snapshots mensais no Wayback (`2026-03-23` → `2026-12-17`).
- **SEO & IA-Readiness:** `robots.txt` presente, `sitemap.xml` com `9.666` entradas, **`llms.txt` presente**, Schema.org `SoftwareApplication` (`USD 0`) e `WebSite`.

## Licenças e Cuidados
- **Código/catálogo:** `MIT`.
- **Coleções com licenças próprias:** **Auth Badges** (`CC0-1.0` domínio público), **AWS Architecture** (`CC BY-ND 2.0`), **UI Icons** (`CC BY 4.0` — exige atribuição).
- **Marcas registradas:** cada logotipo pertence à sua respectiva marca; o catálogo inclui link para licença e *brand guidelines* oficiais em cada item.

## Aplicação no Startuzeiro
- **MVPs, micro-SaaS e landing pages:** logos oficiais e bandeiras prontas (`@thesvg/flags` p/ negócios internacionais/multi-país!) sem redesenho manual, combinável com **Stitch**, **Mobbin** e `FER-049` Impeccable.
- **Pitch decks, relatórios e dossiês competitivos:** ícones limpos via CDN ou Iconify para ilustrar integrações, stacks de concorrentes e diagramas Mermaid.
- **Zero lock-in/custo:** ótimo candidato para ativar sob demanda via CDN/CLI em `experimentos/` sem inflar o orçamento de MCPs do Antigravity.

## Fontes Verificadas
- [https://thesvg.org/](https://thesvg.org/)
- [https://thesvg.org/docs](https://thesvg.org/docs)
- [https://github.com/glincker/thesvg](https://github.com/glincker/thesvg)
- [https://daily.dev/posts/thesvg-the-open-svg-brand-library-8-000-logos-as-svg-react-vue-svelte-cdn-cli-or-mcp-3-3k-s-hdehfnh36](https://daily.dev/posts/thesvg-the-open-svg-brand-library-8-000-logos-as-svg-react-vue-svelte-cdn-cli-or-mcp-3-3k-s-hdehfnh36)

## Conexões
- [[knowledge/ferramentas/README|Índice de Ferramentas]]
- [[knowledge/ferramentas/free-design-resources|Free Design Resources]]
- [[knowledge/ferramentas/impeccable|Impeccable]]
