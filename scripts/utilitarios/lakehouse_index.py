# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "duckdb>=1.1.0",
#     "pyyaml>=6.0.0",
#     "networkx>=3.3",
# ]
# ///
"""
lakehouse_index.py - Data Lakehouse local + Hybrid BM25/Knowledge-Graph RAG (Startuzeiro v2).

Indexa todo o conhecimento ativo (`knowledge/`, `pesquisas/`, `oportunidades/`,
`experimentos/`, `yt_base/yt_lake/`, `datasets/docs/`, `metodologia/`) em
`datasets/lakehouse.duckdb` com:
- Tabela `resources` + índice DuckDB FTS (BM25)
- Tabela `chunks` (seções `##`/`###` e janelas ~1500 chars com overlap 200) + índice FTS
- Tabela `edges` (wikilinks `[[...]]`, YAML `related`, e tópicos compartilhados <=25 nós)

Uso:
  uv run scripts/utilitarios/lakehouse_index.py build
  uv run scripts/utilitarios/lakehouse_index.py stats
  uv run scripts/utilitarios/lakehouse_index.py search "agent" --hops 1 --top 10
  uv run scripts/utilitarios/lakehouse_index.py search "pricing" --chunks --top 5
  uv run scripts/utilitarios/lakehouse_index.py neighbors "OPP-001"
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import duckdb
import networkx as nx
import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "datasets" / "lakehouse.duckdb"
SCAN_DIRS = [
    "knowledge",
    "pesquisas",
    "oportunidades",
    "experimentos",
    "yt_base/yt_lake",
    "datasets/docs",
    "metodologia",
]
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
HEADING_RE = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            try:
                data = yaml.safe_load(parts[1]) or {}
                if isinstance(data, dict):
                    return data, parts[2]
            except yaml.YAMLError:
                pass
    return {}, text


def infer_resource_type(rel_path: str, fm: dict) -> str:
    if rel_path.startswith("metodologia/templates/"):
        return "template"
    if rel_path.endswith("/README.md") or rel_path == "README.md":
        return "index"
    explicit = fm.get("resource_type")
    if explicit:
        return str(explicit).strip().lower()
    if rel_path.startswith("yt_base/yt_lake/"):
        return "video"
    if rel_path.startswith("knowledge/ferramentas/"):
        return "tool"
    if rel_path.startswith("knowledge/conceitos/"):
        return "concept"
    if rel_path.startswith("knowledge/playbooks/"):
        return "playbook"
    if rel_path.startswith("oportunidades/"):
        return "opportunity"
    if rel_path.startswith("pesquisas/"):
        return "research"
    if rel_path.startswith("experimentos/"):
        return "experiment"
    if rel_path.startswith("datasets/docs/"):
        return "document"
    if rel_path.startswith("metodologia/"):
        return "methodology"
    return "note"


def to_csv_str(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return ", ".join(str(x).strip() for x in val if str(x).strip())
    return str(val).strip()


def extract_ice_score(fm: dict) -> float | None:
    if "ice_score" in fm and fm["ice_score"] is not None:
        try:
            return float(fm["ice_score"])
        except (TypeError, ValueError):
            pass
    nested = fm.get("score_ice")
    if isinstance(nested, dict):
        i, c, e = nested.get("impacto"), nested.get("confianca"), nested.get("facilidade")
        if all(isinstance(v, (int, float)) for v in (i, c, e)):
            return float(i * c * e)
    return None


def chunk_markdown(rel_path: str, body: str, max_chars: int = 1500, overlap: int = 200) -> list[tuple]:
    matches = list(HEADING_RE.finditer(body))
    sections: list[tuple[str, str]] = []
    if not matches:
        sections.append(("Introdução", body.strip()))
    else:
        if matches[0].start() > 0:
            intro = body[: matches[0].start()].strip()
            if intro:
                sections.append(("Introdução", intro))
        for idx, m in enumerate(matches):
            heading = m.group(2).strip()
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
            content = body[start:end].strip()
            if content:
                sections.append((heading, content))

    chunks: list[tuple] = []
    chunk_idx = 0
    for heading, content in sections:
        if len(content) <= max_chars:
            cid = hashlib.md5(f"{rel_path}:{chunk_idx}".encode("utf-8")).hexdigest()[:16]
            chunks.append((cid, rel_path, heading, chunk_idx, content))
            chunk_idx += 1
        else:
            pos = 0
            step = max(200, max_chars - overlap)
            while pos < len(content):
                piece = content[pos : pos + max_chars].strip()
                if piece:
                    cid = hashlib.md5(f"{rel_path}:{chunk_idx}".encode("utf-8")).hexdigest()[:16]
                    chunks.append((cid, rel_path, heading, chunk_idx, piece))
                    chunk_idx += 1
                if pos + max_chars >= len(content):
                    break
                pos += step
    return chunks


def resolve_target(raw_target: str, by_path: set[str], by_stem: dict[str, list[str]], by_id: dict[str, str]) -> str | None:
    t = raw_target.strip().replace("\\", "/")
    if not t:
        return None
    if t in by_path:
        return t
    if f"{t}.md" in by_path:
        return f"{t}.md"
    if t.upper() in by_id:
        return by_id[t.upper()]
    stem = Path(t).stem.lower()
    if stem in by_stem and len(by_stem[stem]) == 1:
        return by_stem[stem][0]
    # Tenta sufixo único
    suffix_matches = [p for p in by_path if p.lower().endswith(f"/{t.lower()}") or p.lower().endswith(f"/{t.lower()}.md")]
    if len(suffix_matches) == 1:
        return suffix_matches[0]
    return None


def collect_markdown_files() -> list[Path]:
    files: list[Path] = []
    for rel_dir in SCAN_DIRS:
        base = REPO_ROOT / rel_dir
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.md")):
            files.append(p)
    return files


def cmd_build() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    files = collect_markdown_files()

    resources_rows: list[tuple] = []
    chunks_rows: list[tuple] = []
    raw_links: list[tuple[str, str, str]] = []
    topic_map: dict[str, list[str]] = defaultdict(list)

    by_path: set[str] = set()
    by_stem: dict[str, list[str]] = defaultdict(list)
    by_id: dict[str, str] = {}

    for p in files:
        rel_path = p.relative_to(REPO_ROOT).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        fm, body = parse_frontmatter(text)

        res_id = str(fm.get("id") or "").strip()
        title = str(
            fm.get("title")
            or fm.get("titulo")
            or fm.get("nome")
            or fm.get("tema")
            or p.stem.replace("-", " ").replace("_", " ").title()
        ).strip()
        res_type = infer_resource_type(rel_path, fm)
        category = str(fm.get("categoria") or fm.get("niche") or fm.get("category") or "").strip()
        status = str(fm.get("status") or "ativo").strip().lower()
        markets = to_csv_str(fm.get("target_markets") or fm.get("markets"))
        currency = str(fm.get("currency") or "").strip().upper()
        ice_score = extract_ice_score(fm)
        url = str(fm.get("url") or fm.get("url_original") or "").strip()
        topics_list = fm.get("topics") if isinstance(fm.get("topics"), list) else []
        topics = to_csv_str(topics_list)
        tags_list = fm.get("tags") if isinstance(fm.get("tags"), list) else []
        tags = to_csv_str(tags_list)
        word_count = len(body.split())
        created_at = str(fm.get("created_at") or fm.get("data_criacao") or fm.get("data") or "").strip()
        updated_at = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")

        by_path.add(rel_path)
        by_stem[p.stem.lower()].append(rel_path)
        if res_id:
            by_id[res_id.upper()] = rel_path

        resources_rows.append(
            (
                rel_path,
                res_id,
                title,
                res_type,
                category,
                status,
                markets,
                currency,
                ice_score,
                url,
                topics,
                tags,
                word_count,
                created_at,
                updated_at,
                body.strip(),
            )
        )

        # Chunks e arestas (ignora index e template para não poluir RAG/grafo)
        if res_type not in {"index", "template"}:
            chunks_rows.extend(chunk_markdown(rel_path, body))

            # Remove blocos/spans de código antes de extrair wikilinks
            body_no_code = INLINE_CODE_RE.sub("", FENCED_CODE_RE.sub("", body))
            for target in WIKILINK_RE.findall(body_no_code):
                raw_links.append((rel_path, target.strip(), "wikilink"))
            related = fm.get("related")
            if isinstance(related, list):
                for target in related:
                    t = str(target).strip().strip("[]")
                    if t:
                        raw_links.append((rel_path, t, "related"))

            # Tópicos compartilhados (evita ruído com tópicos ultra-comuns)
            for topic in topics_list:
                clean_t = str(topic).strip().lower()
                if clean_t:
                    topic_map[clean_t].append(rel_path)

    edges_set: set[tuple[str, str, str, str]] = set()
    for src, target, rel_type in raw_links:
        if target.strip().lower().endswith(".base"):
            continue
        dst = resolve_target(target, by_path, by_stem, by_id)
        if dst == src:
            continue
        edges_set.add((src, target, dst or "", rel_type))

    for topic, nodes in topic_map.items():
        unique_nodes = sorted(set(nodes))
        if 2 <= len(unique_nodes) <= 25:
            for i in range(len(unique_nodes)):
                for j in range(i + 1, len(unique_nodes)):
                    edges_set.add((unique_nodes[i], f"topic:{topic}", unique_nodes[j], "shared_topic"))

    edges_rows = sorted(edges_set)

    con = duckdb.connect(str(DB_PATH))
    con.execute("INSTALL fts; LOAD fts;")
    con.execute("DROP TABLE IF EXISTS edges; DROP TABLE IF EXISTS chunks; DROP TABLE IF EXISTS resources;")

    con.execute(
        """
        CREATE TABLE resources (
            path VARCHAR PRIMARY KEY,
            id VARCHAR,
            title VARCHAR,
            resource_type VARCHAR,
            category VARCHAR,
            status VARCHAR,
            markets VARCHAR,
            currency VARCHAR,
            ice_score DOUBLE,
            url VARCHAR,
            topics VARCHAR,
            tags VARCHAR,
            word_count INTEGER,
            created_at VARCHAR,
            updated_at VARCHAR,
            body VARCHAR
        );
        """
    )
    con.execute(
        """
        CREATE TABLE chunks (
            chunk_id VARCHAR PRIMARY KEY,
            resource_path VARCHAR,
            section_heading VARCHAR,
            chunk_index INTEGER,
            content VARCHAR
        );
        """
    )
    con.execute(
        """
        CREATE TABLE edges (
            src_path VARCHAR,
            dst_target VARCHAR,
            dst_path VARCHAR,
            relation_type VARCHAR
        );
        """
    )

    if resources_rows:
        con.executemany(
            "INSERT INTO resources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            resources_rows,
        )
    if chunks_rows:
        con.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?)", chunks_rows)
    if edges_rows:
        con.executemany("INSERT INTO edges VALUES (?, ?, ?, ?)", edges_rows)

    con.execute(
        "PRAGMA create_fts_index('resources', 'path', 'title', 'topics', 'tags', 'body', overwrite=1);"
    )
    con.execute(
        "PRAGMA create_fts_index('chunks', 'chunk_id', 'section_heading', 'content', overwrite=1);"
    )

    type_counts = con.execute(
        "SELECT resource_type, COUNT(*) AS qtd FROM resources GROUP BY 1 ORDER BY 2 DESC, 1"
    ).fetchall()
    con.close()

    print(f"[OK] Lakehouse construído em: {DB_PATH}")
    print(f"     resources={len(resources_rows)} | chunks={len(chunks_rows)} | edges={len(edges_rows)}")
    for rt, cnt in type_counts:
        print(f"     - {rt}: {cnt}")


def load_graph(con: duckdb.DuckDBPyConnection) -> nx.Graph:
    G = nx.Graph()
    for src, dst, rtype in con.execute(
        "SELECT src_path, dst_path, relation_type FROM edges WHERE dst_path <> ''"
    ).fetchall():
        G.add_edge(src, dst, relation_type=rtype)
    return G


def ensure_db() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        print("[INFO] Lakehouse ainda não existe; executando build inicial...")
        cmd_build()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    con.execute("LOAD fts;")
    return con


def cmd_stats() -> None:
    con = ensure_db()
    print("=== Recursos por tipo ===")
    for rt, qtd, words in con.execute(
        "SELECT resource_type, COUNT(*), SUM(word_count) FROM resources GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall():
        print(f"  {rt:<15} {qtd:>4} itens | {int(words or 0):>8} palavras")
    print("\n=== Recursos por status ===")
    for st, qtd in con.execute(
        "SELECT status, COUNT(*) FROM resources GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall():
        print(f"  {st:<15} {qtd:>4}")
    print(
        f"\nChunks indexados: {con.execute('SELECT COUNT(*) FROM chunks').fetchone()[0]}"
    )
    total_edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
    resolved_edges = con.execute("SELECT COUNT(*) FROM edges WHERE dst_path <> ''").fetchone()[0]
    print(f"Arestas no grafo: {total_edges} (resolvidas: {resolved_edges})")
    con.close()


def cmd_search(
    query: str,
    res_type: str | None,
    market: str | None,
    hops: int,
    top: int,
    use_chunks: bool,
) -> None:
    con = ensure_db()
    params: list = [query]

    if use_chunks:
        inner_where = []
        if res_type:
            inner_where.append("r.resource_type = ?")
            params.append(res_type)
        if market:
            inner_where.append("lower(r.markets) LIKE ?")
            params.append(f"%{market.lower()}%")
        extra = ("WHERE " + " AND ".join(inner_where)) if inner_where else ""
        sql = f"""
            SELECT resource_path, section_heading, content, score
            FROM (
                SELECT c.resource_path, c.section_heading, c.content,
                       fts_main_chunks.match_bm25(c.chunk_id, ?) AS score
                FROM chunks c
                JOIN resources r ON r.path = c.resource_path
                {extra}
            ) sq
            WHERE sq.score IS NOT NULL
            ORDER BY sq.score DESC
            LIMIT ?
        """
        params.append(top)
        hits = con.execute(sql, params).fetchall()
        print(f"=== Chunks BM25 para '{query}' ({len(hits)} hits) ===")
        for path, heading, content, score in hits:
            snippet = re.sub(r"\s+", " ", content)[:240]
            print(f"- [{score:.3f}] {path} § {heading}\n    {snippet}...")
    else:
        inner_where = []
        if res_type:
            inner_where.append("resource_type = ?")
            params.append(res_type)
        if market:
            inner_where.append("lower(markets) LIKE ?")
            params.append(f"%{market.lower()}%")
        extra = ("WHERE " + " AND ".join(inner_where)) if inner_where else ""
        sql = f"""
            SELECT path, id, title, resource_type, status, markets, ice_score, score
            FROM (
                SELECT path, id, title, resource_type, status, markets, ice_score,
                       fts_main_resources.match_bm25(path, ?) AS score
                FROM resources
                {extra}
            ) sq
            WHERE sq.score IS NOT NULL
            ORDER BY sq.score DESC
            LIMIT ?
        """
        params.append(top)
        hits = con.execute(sql, params).fetchall()
        print(f"=== Recursos BM25 para '{query}' ({len(hits)} hits) ===")
        hit_paths: list[str] = []
        for path, rid, title, rt, st, mk, ice, score in hits:
            hit_paths.append(path)
            ice_txt = f" | ICE={ice:.0f}" if ice is not None else ""
            mk_txt = f" | mk={mk}" if mk else ""
            print(f"- [{score:.3f}] ({rt}) {title} [{rid or st}]{mk_txt}{ice_txt}\n    {path}")

        if hops >= 1 and hit_paths:
            G = load_graph(con)
            seen = set(hit_paths)
            expanded: list[tuple[str, str]] = []
            for hp in hit_paths[:5]:
                if hp not in G:
                    continue
                for n, dist in nx.single_source_shortest_path_length(G, hp, cutoff=hops).items():
                    if dist > 0 and n not in seen:
                        seen.add(n)
                        expanded.append((n, f"via {Path(hp).name} (hop={dist})"))
            if expanded:
                print(f"\n=== Expansão no Grafo ({len(expanded[:10])} vizinhos conectados) ===")
                for npath, reason in expanded[:10]:
                    row = con.execute(
                        "SELECT title, resource_type FROM resources WHERE path = ?", [npath]
                    ).fetchone()
                    if row:
                        print(f"- ({row[1]}) {row[0]} — {reason}\n    {npath}")
    con.close()


def cmd_neighbors(target: str) -> None:
    con = ensure_db()
    row = con.execute(
        "SELECT path, title, resource_type FROM resources WHERE path = ? OR upper(id) = upper(?) OR lower(path) LIKE ?",
        [target, target, f"%{target.lower()}%"],
    ).fetchone()
    if not row:
        print(f"[INFO] Nenhum recurso encontrado para '{target}'.")
        con.close()
        return
    rpath, title, rt = row
    print(f"=== Vizinhos de ({rt}) {title} [{rpath}] ===")
    outs = con.execute(
        "SELECT dst_target, dst_path, relation_type FROM edges WHERE src_path = ?", [rpath]
    ).fetchall()
    ins = con.execute(
        "SELECT src_path, relation_type FROM edges WHERE dst_path = ?", [rpath]
    ).fetchall()
    print(f"Saídas ({len(outs)}):")
    for dt, dp, rel in outs:
        print(f"  -> [{rel}] {dp or dt + ' (não resolvido)'}")
    print(f"Entradas ({len(ins)}):")
    for sp, rel in ins:
        print(f"  <- [{rel}] {sp}")
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Data Lakehouse DuckDB + Hybrid BM25/Graph Retrieval (Startuzeiro v2)."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="Reconstrói datasets/lakehouse.duckdb e índices FTS/grafo.")
    sub.add_parser("stats", help="Mostra estatísticas do Lakehouse.")

    p_search = sub.add_parser("search", help="Busca híbrida BM25 + expansão no grafo.")
    p_search.add_argument("query", help="Texto de busca")
    p_search.add_argument("--type", dest="res_type", help="Filtra por resource_type")
    p_search.add_argument("--market", help="Filtra por mercado/país (ex.: US, EU, BR, Global)")
    p_search.add_argument("--hops", type=int, default=1, help="Saltos no grafo de conhecimento (padrão: 1)")
    p_search.add_argument("--top", type=int, default=10, help="Limite de resultados")
    p_search.add_argument("--chunks", action="store_true", help="Busca em chunks de vídeos longos/PDFs/EPUBs")

    p_n = sub.add_parser("neighbors", help="Lista vizinhos de um recurso no grafo.")
    p_n.add_argument("target", help="Caminho, ID ou trecho do nome do recurso")

    args = parser.parse_args()
    if args.command == "build":
        cmd_build()
    elif args.command == "stats":
        cmd_stats()
    elif args.command == "search":
        cmd_search(args.query, args.res_type, args.market, args.hops, args.top, args.chunks)
    elif args.command == "neighbors":
        cmd_neighbors(args.target)


if __name__ == "__main__":
    main()
