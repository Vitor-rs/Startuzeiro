# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "pymupdf>=1.24.0",
#     "pymupdf4llm>=0.0.17",
#     "markitdown[all]>=0.1.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
doc_to_markdown.py - Conversor universal de documentos com Modo Híbrido automático para livros (Startuzeiro v2.1).

Regras de motores:
- `.pdf`: PyMuPDF4LLM (primário; preserva layout, títulos e tabelas + detecção `needs_ocr`).
- `.epub`: MarkItDown direto (com `pymupdf.open()` apenas para `page_count` real, sem ruído `is no PDF`; fallback `pymupdf` texto).
- `.mobi`, `.fb2`, `.xps`, `.cbz`: `pymupdf` texto (fallback `MarkItDown`).
- `.docx`, `.pptx`, `.xlsx`, `.html`, `.csv`: `MarkItDown`.

Modo Híbrido (padrão automático para livros: `.epub`/`.mobi`/`.fb2` ou `--type book` quando `-o`/`--full` não são passados):
- Integral (gitignored, fora do BM25): `datasets/processed/books/<slug_under>.md`
- Ficha Silver (versionável, indexada no Lakehouse): `knowledge/recursos/livro-<slug_dash>.md` (`id: BOOK-XXX`)

Uso:
  uv run scripts/utilitarios/doc_to_markdown.py "arquivo.pdf"
  uv run scripts/utilitarios/doc_to_markdown.py "livro.epub" --type book --hybrid --slug "meu-livro" --title "Meu Livro" --author "Autor" --year 2025
  uv run scripts/utilitarios/doc_to_markdown.py "livro.pdf" --type book --full
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT_DIR = REPO_ROOT / "datasets" / "docs"
BOOKS_FULL_DIR = REPO_ROOT / "datasets" / "processed" / "books"
BOOKS_CARD_DIR = REPO_ROOT / "knowledge" / "recursos"
BOOK_EXTS = {".epub", ".mobi", ".fb2"}
PYMUPDF_OTHER_EXTS = {".mobi", ".fb2", ".xps", ".cbz"}


def clean_filename_stem(name: str) -> str:
    stem = Path(name).stem
    # Remove sufixos comuns de bibliotecas (z-library, Anna's Archive, hashes, isbn)
    stem = re.sub(r"\s*\((?:z-library|1lib|z-lib)[^)]*\)", "", stem, flags=re.I)
    stem = re.sub(r"\s*--\s*anna['’]s\s+archive.*$", "", stem, flags=re.I)
    stem = re.sub(r"\s*--\s*isbn\d*\s+\d+.*$", "", stem, flags=re.I)
    stem = re.sub(r"\s*--\s*[0-9a-f]{24,}.*$", "", stem, flags=re.I)
    if " -- " in stem:
        stem = stem.split(" -- ", 1)[0]
    return stem.strip(" _-.") or Path(name).stem


def normalize_slug(text: str, sep: str = "_") -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = nfkd.encode("ASCII", "ignore").decode("ASCII")
    cleaned = re.sub(r"[^a-z0-9]+", sep, ascii_str.lower()).strip(sep)
    return cleaned or "documento"


def sanitize_title(name: str) -> str:
    cleaned = clean_filename_stem(name)
    cleaned = re.sub(r"[_]+", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or Path(name).stem


def infer_resource_type(ext: str, explicit_type: str | None) -> str:
    if explicit_type:
        return explicit_type
    if ext in BOOK_EXTS:
        return "book"
    return "document"


def get_page_count_pymupdf(file_path: Path) -> int:
    try:
        import pymupdf

        pymupdf.TOOLS.mupdf_display_errors(False)
        with pymupdf.open(str(file_path)) as doc:
            return len(doc)
    except Exception:
        return 0


def convert_pdf_with_pymupdf4llm(file_path: Path) -> tuple[str, int]:
    import pymupdf
    import pymupdf4llm

    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(str(file_path)) as doc:
        page_count = len(doc)
    md_text = pymupdf4llm.to_markdown(str(file_path))
    return md_text, page_count


def convert_text_with_pymupdf(file_path: Path) -> tuple[str, int]:
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    parts: list[str] = []
    with pymupdf.open(str(file_path)) as doc:
        page_count = len(doc)
        for page in doc:
            txt = page.get_text("text").strip()
            if txt:
                parts.append(txt)
    return "\n\n".join(parts), page_count


def convert_with_markitdown(file_path: Path) -> tuple[str, int]:
    from markitdown import MarkItDown

    md = MarkItDown()
    result = md.convert(str(file_path))
    return result.text_content or "", 0


def next_book_id() -> str:
    max_num = 0
    if BOOKS_CARD_DIR.exists():
        for p in BOOKS_CARD_DIR.glob("livro-*.md"):
            head = p.read_text(encoding="utf-8", errors="replace")[:500]
            m = re.search(r"(?m)^id:\s*BOOK-(\d+)\s*$", head)
            if m:
                max_num = max(max_num, int(m.group(1)))
    return f"BOOK-{max_num + 1:03d}"


def extract_chapter_outline(md_text: str, max_items: int = 35) -> list[str]:
    outline: list[str] = []
    seen: set[str] = set()
    skip_noise = {"sumário", "sumario", "table of contents", "contents", "capa", "cover", "créditos", "creditos", "index", "índice"}
    for m in re.finditer(r"^(#{1,2})\s+(.+)$", md_text, re.MULTILINE):
        raw = re.sub(r"\s+", " ", m.group(2)).strip(" *_`")
        if len(raw) < 4 or len(raw) > 130:
            continue
        if re.fullmatch(r"[\d.\-–—/\s]+", raw):
            continue
        low = raw.lower()
        if low in skip_noise or low in seen:
            continue
        seen.add(low)
        outline.append(raw)
        if len(outline) >= max_items:
            break
    return outline


def get_toc_outline(file_path: Path, max_items: int = 35) -> list[str]:
    outline: list[str] = []
    seen: set[str] = set()
    skip_noise = {
        "sumário", "sumario", "table of contents", "contents", "capa", "cover",
        "créditos", "creditos", "index", "índice", "folha de rosto", "title page",
        "copyright", "dedicatória", "dedication", "agradecimentos", "acknowledgments",
    }
    try:
        import pymupdf

        pymupdf.TOOLS.mupdf_display_errors(False)
        with pymupdf.open(str(file_path)) as doc:
            for level, title, _ in doc.get_toc():
                if level > 2:
                    continue
                raw = re.sub(r"\s+", " ", str(title or "")).strip(" *_`")
                if len(raw) < 4 or len(raw) > 130:
                    continue
                # Filtra ruídos de paginação/números (ex.: "2010.16", "127", "fidelidade1")
                if re.fullmatch(r"[\d.\-–—/\s]+", raw):
                    continue
                if re.search(r"\.\d+$", raw):
                    continue
                low = raw.lower()
                if low in skip_noise or low in seen:
                    continue
                seen.add(low)
                outline.append(raw)
                if len(outline) >= max_items:
                    break
    except Exception:
        return []
    return outline


def extract_content(input_path: Path, engine_pref: str) -> tuple[str, int, str]:
    ext = input_path.suffix.lower()
    if engine_pref == "pymupdf":
        if ext == ".pdf":
            c, p = convert_pdf_with_pymupdf4llm(input_path)
            return c, p, "pymupdf4llm"
        c, p = convert_text_with_pymupdf(input_path)
        return c, p, "pymupdf-text"
    if engine_pref == "markitdown":
        p = get_page_count_pymupdf(input_path) if ext in (BOOK_EXTS | {".pdf"}) else 0
        c, _ = convert_with_markitdown(input_path)
        return c, p, "markitdown"

    # auto
    if ext == ".pdf":
        try:
            c, p = convert_pdf_with_pymupdf4llm(input_path)
            return c, p, "pymupdf4llm"
        except Exception as e:
            print(f"[AVISO] PyMuPDF4LLM falhou ({e}); tentando fallback MarkItDown...", file=sys.stderr)
            p = get_page_count_pymupdf(input_path)
            c, _ = convert_with_markitdown(input_path)
            return c, p, "markitdown-fallback"

    if ext == ".epub":
        page_count = get_page_count_pymupdf(input_path)
        try:
            c, _ = convert_with_markitdown(input_path)
            return c, page_count, "markitdown"
        except Exception as e:
            print(f"[AVISO] MarkItDown falhou em EPUB ({e}); tentando fallback PyMuPDF texto...", file=sys.stderr)
            c, p2 = convert_text_with_pymupdf(input_path)
            return c, (page_count or p2), "pymupdf-text-fallback"

    if ext in PYMUPDF_OTHER_EXTS:
        try:
            c, p = convert_text_with_pymupdf(input_path)
            return c, p, "pymupdf-text"
        except Exception as e:
            print(f"[AVISO] PyMuPDF falhou ({e}); tentando fallback MarkItDown...", file=sys.stderr)
            c, _ = convert_with_markitdown(input_path)
            return c, 0, "markitdown-fallback"

    c, _ = convert_with_markitdown(input_path)
    return c, 0, "markitdown"


def write_hybrid_card(
    card_path: Path,
    input_path: Path,
    full_rel: str,
    title: str,
    author: str,
    year: int | None,
    page_count: int,
    word_count: int,
    size_kb: float,
    engine: str,
    topics: list[str],
    outline: list[str],
    overwrite: bool,
) -> tuple[bool, str]:
    if card_path.exists() and not overwrite:
        print(
            f"[INFO] Ficha Silver já existe e foi preservada (use --overwrite-card para substituir): {card_path}",
            file=sys.stderr,
        )
        return False, ""

    book_id = next_book_id()
    fm: dict = {
        "id": book_id,
        "resource_type": "book",
        "title": title,
    }
    if author:
        fm["author"] = author
    if year:
        fm["year"] = year
    fm.update({
        "categoria": "livro-referencia",
        "status": "pendente_curadoria",
        "source_file": input_path.name,
        "source_path": str(input_path.resolve()),
        "local_full_md": full_rel,
        "extraction_engine": engine,
        "page_count": page_count,
        "word_count_full": word_count,
        "topics": topics,
        "created_at": datetime.now().strftime("%Y-%m-%d"),
        "tags": ["livro", "modo-hibrido", "pendente-curadoria"],
    })

    outline_md = "\n".join(f"- {item}" for item in outline) if outline else "*(sem capítulos detectados automaticamente)*"
    subtitle_author = f" ({author}{', ' + str(year) if year else ''})" if author else ""
    body = (
        "---\n"
        + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n\n"
        + f"# {book_id}: {title}{subtitle_author}\n\n"
        + f"> **Modo Híbrido:** o binário original permanece fora do repositório e o Markdown integral "
        + f"(`{word_count}` palavras, `{size_kb}` KB) fica apenas localmente em `{full_rel}` "
        + "(gitignored e fora do índice BM25). Destile abaixo apenas o que gera valor prático no Startuzeiro "
        + "e altere `status` para `curado`.\n\n"
        + "## Mapa de Capítulos (Extraído Automaticamente)\n"
        + outline_md
        + "\n\n## Principais Frameworks e Regras Práticas\n"
        + "*(Pendente de curadoria — ler trechos-chave do Markdown integral local.)*\n\n"
        + "## Aplicação Direta no Startuzeiro\n"
        + "- *(Conectar a `/radar`, `/dossie`, `/criticar`, `/experimento` ou `oportunidades/`.)*\n\n"
        + "## Conexões\n"
        + "- [[metodologia/funil-de-validacao]]\n"
    )
    card_path.parent.mkdir(parents=True, exist_ok=True)
    card_path.write_text(body, encoding="utf-8")
    return True, book_id


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Conversor universal de documentos (Modo Híbrido automático para livros) — Startuzeiro v2.1."
    )
    parser.add_argument("input_file", help="Caminho do arquivo (PDF, EPUB, DOCX, PPTX, XLSX, HTML, etc.)")
    parser.add_argument("-o", "--output", help="Caminho de saída único .md (desativa Modo Híbrido automático)")
    parser.add_argument("--hybrid", action="store_true", help="Força Modo Híbrido (integral gitignored + ficha BOOK-XXX)")
    parser.add_argument("--full", action="store_true", help="Força Modo Integral em datasets/docs/")
    parser.add_argument("--slug", default="", help="Slug limpo opcional (ex.: a-biblia-do-varejo)")
    parser.add_argument("--title", default="", help="Título limpo opcional para YAML/cabeçalho")
    parser.add_argument("--author", default="", help="Autor opcional para ficha BOOK-XXX")
    parser.add_argument("--year", type=int, default=0, help="Ano de publicação opcional")
    parser.add_argument("--overwrite-card", action="store_true", help="Sobrescreve ficha Silver já existente")
    parser.add_argument(
        "--engine",
        choices=["auto", "pymupdf", "markitdown"],
        default="auto",
        help="Motor de conversão (padrão: auto)",
    )
    parser.add_argument(
        "--type",
        dest="resource_type",
        choices=["book", "paper", "document", "report", "research"],
        help="Classificação resource_type no Lakehouse (padrão: inferido pela extensão)",
    )
    parser.add_argument("--topics", default="", help="Lista de tópicos separados por vírgula")
    parser.add_argument("--index", action="store_true", help="Reconstrói datasets/lakehouse.duckdb após converter")
    args = parser.parse_args()

    if args.hybrid and args.full:
        print("[ERRO] Use apenas --hybrid ou --full, não ambos.", file=sys.stderr)
        sys.exit(2)

    input_path = Path(args.input_file)
    if not input_path.exists():
        print(f"[ERRO] Arquivo não encontrado: {input_path}", file=sys.stderr)
        sys.exit(1)

    ext = input_path.suffix.lower()
    resource_type = infer_resource_type(ext, args.resource_type)
    use_hybrid = args.hybrid or (
        not args.full and not args.output and (resource_type == "book" or ext in BOOK_EXTS)
    )

    try:
        content, page_count, selected_engine = extract_content(input_path, args.engine)
    except Exception as e:
        print(f"[ERRO] Falha ao converter '{input_path}': {e}", file=sys.stderr)
        sys.exit(1)

    base_name = args.slug or clean_filename_stem(input_path.name)
    slug_under = normalize_slug(base_name, sep="_")
    slug_dash = normalize_slug(base_name, sep="-")
    title = args.title.strip() or sanitize_title(input_path.name)
    word_count = len(content.split())
    needs_ocr = bool(ext == ".pdf" and page_count > 0 and (word_count / page_count) < 25)
    file_size_kb = round(input_path.stat().st_size / 1024, 2)
    topics = [t.strip() for t in args.topics.split(",") if t.strip()]
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fm: dict = {
        "id": f"DOC-{slug_under[:32].upper()}",
        "resource_type": resource_type,
        "title": title,
        "source_file": input_path.name,
        "format": ext.lstrip("."),
        "page_count": page_count,
        "word_count": word_count,
        "size_kb": file_size_kb,
        "engine": selected_engine,
        "needs_ocr": needs_ocr,
        "topics": topics,
        "status": "raw",
        "created_at": now_iso,
        "tags": ["documento-ingerido", ext.lstrip("."), resource_type],
    }

    yaml_header = "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n"
    final_md = yaml_header + f"# {title}\n\n" + content.strip() + "\n"

    if use_hybrid:
        full_path = BOOKS_FULL_DIR / f"{slug_under}.md"
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(final_md, encoding="utf-8")
        try:
            full_rel = full_path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            full_rel = str(full_path)

        full_md_kb = round(full_path.stat().st_size / 1024, 2)
        outline = extract_chapter_outline(content)
        if len(outline) < 5:
            toc_outline = get_toc_outline(input_path)
            if len(toc_outline) > len(outline):
                outline = toc_outline
        card_path = Path(args.output) if args.output else (BOOKS_CARD_DIR / f"livro-{slug_dash}.md")
        created, book_id = write_hybrid_card(
            card_path=card_path,
            input_path=input_path,
            full_rel=full_rel,
            title=title,
            author=args.author.strip(),
            year=args.year if args.year > 0 else None,
            page_count=page_count,
            word_count=word_count,
            size_kb=full_md_kb,
            engine=selected_engine,
            topics=topics,
            outline=outline,
            overwrite=args.overwrite_card,
        )
        print(f"[OK] Modo Híbrido via {selected_engine}: {input_path.name}")
        print(f"     integral (gitignored): {full_path} ({full_md_kb} KB)")
        print(f"     ficha Silver: {card_path} ({'criada ' + book_id if created else 'preservada'})")
        print(f"     tipo={resource_type} | paginas={page_count} | palavras={word_count}")
    else:
        out_path = Path(args.output) if args.output else (DEFAULT_OUT_DIR / f"{slug_under}.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(final_md, encoding="utf-8")
        print(f"[OK] Convertido via {selected_engine}: {input_path.name} -> {out_path}")
        print(f"     tipo={resource_type} | paginas={page_count} | palavras={word_count}")

    if needs_ocr:
        print(
            "[AVISO] PDF aparenta ser escaneado (<25 palavras/pág); recomenda-se OCR "
            "(FER-018 PaddleOCR ou visão multimodal).",
            file=sys.stderr,
        )
    if args.index:
        idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
        subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))


if __name__ == "__main__":
    main()
