# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "duckdb>=1.1.0",
#     "pandas>=2.2.0",
#     "tabulate>=0.9.0",
# ]
# ///
"""
duckdb_query.py - Motor analítico SQL in-process para datasets e o Lakehouse do Startuzeiro.

Executa consultas SQL em CSV, JSON, Parquet ou `datasets/lakehouse.duckdb` sem servidor.

Uso:
  uv run scripts/utilitarios/duckdb_query.py "SELECT 42 AS ok" --format markdown
  uv run scripts/utilitarios/duckdb_query.py "SELECT resource_type, count(*) FROM resources GROUP BY 1" -d datasets/lakehouse.duckdb --format markdown
"""

from __future__ import annotations

import argparse
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta SQL ultra-rápida via DuckDB in-process.")
    parser.add_argument("query", help="Consulta SQL a ser executada")
    parser.add_argument(
        "-f",
        "--format",
        choices=["table", "markdown", "json", "csv"],
        default="table",
        help="Formato de saída dos resultados (padrão: table)",
    )
    parser.add_argument(
        "-d",
        "--db",
        default=":memory:",
        help="Arquivo de banco DuckDB (ex.: datasets/lakehouse.duckdb; padrão: :memory:)",
    )
    args = parser.parse_args()

    import duckdb

    con = None
    try:
        con = duckdb.connect(database=args.db, read_only=(args.db != ":memory:"))
        rel = con.sql(args.query)
        if rel is None:
            print("[OK] Consulta executada sem retorno de linhas.")
            return

        fmt = args.format
        if fmt == "table":
            rel.show()
        elif fmt == "markdown":
            print(rel.to_df().to_markdown(index=False))
        elif fmt == "json":
            print(rel.to_df().to_json(orient="records", indent=2, force_ascii=False))
        elif fmt == "csv":
            print(rel.to_df().to_csv(index=False))
    except Exception as e:
        print(f"[DuckDB Error] {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if con is not None:
            con.close()


if __name__ == "__main__":
    main()
