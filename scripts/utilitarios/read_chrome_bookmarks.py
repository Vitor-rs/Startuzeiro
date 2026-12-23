# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
read_chrome_bookmarks.py - Utilitário opcional para inspecionar favoritos 'Ferramentas > Tools' do Chrome.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")


def default_bookmarks_path() -> Path:
    return Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data" / "Default" / "AccountBookmarks"


def explore(node: dict, current_path: list[str] | None = None) -> None:
    if current_path is None:
        current_path = []

    name = node.get("name", "")
    node_type = node.get("type")
    new_path = current_path + [name]

    if node_type == "folder":
        lower_name = name.lower().strip()
        lower_path = [x.lower().strip() for x in current_path]

        if lower_name == "tools" and any("ferramentas" in x for x in lower_path):
            print("\n=======================================================")
            print(f"ALVO ENCONTRADO: {' > '.join(new_path)}")
            print("=======================================================\n")
            children = node.get("children", [])
            print(f"Total de itens encontrados: {len(children)}\n")
            for i, c in enumerate(children, 1):
                ctype = c.get("type")
                cname = c.get("name")
                curl = c.get("url")
                if ctype == "url":
                    print(f"{i:2d}. {cname}\n    {curl}\n")
                elif ctype == "folder":
                    sub_count = len(c.get("children", []))
                    print(f"{i:2d}. [PASTA] {cname} ({sub_count} itens)\n")
                    for j, sc in enumerate(c.get("children", []), 1):
                        print(f"     {i}.{j}. {sc.get('name')} -> {sc.get('url')}")
            return

        for child in node.get("children", []):
            explore(child, new_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lista favoritos na pasta Ferramentas > Tools do Chrome.")
    parser.add_argument(
        "--path",
        default=str(default_bookmarks_path()),
        help="Caminho para o arquivo AccountBookmarks/Bookmarks do Chrome",
    )
    args = parser.parse_args()

    p = Path(args.path)
    if not p.exists():
        print(f"Arquivo de favoritos não encontrado: {p}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(p.read_text(encoding="utf-8"))
    for rname, rnode in data.get("roots", {}).items():
        explore(rnode, [rname])


if __name__ == "__main__":
    main()
