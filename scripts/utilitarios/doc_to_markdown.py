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
doc_to_markdown.py - Conversor universal de documentos para Markdown + YAML (Startuzeiro v2).

Regra de motores:
- PyMuPDF4LLM (primário): .pdf, .epub, .xps, .mobi, .fb2, .cbz (preserva layout, títulos e tabelas para RAG)
- MarkItDown (fallback / Office): .docx, .pptx, .xlsx, .html, .csv e demais formatos

Salva por padrão em `datasets/docs/<nome_normalizado>.md` (ou `-o <caminho>`).

Uso:
  uv run scripts/utilitarios/doc_to_markdown.py "arquivo.pdf"
  uv run scripts/utilitarios/doc_to_markdown.py "livro.epub" --type book
  uv run scripts/utilitarios/doc_to_markdown.py "artigo.pdf" --type paper -o "knowledge/recursos/artigo.md"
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
PYMUPDF_EXTS = {".pdf", ".epub", ".xps", ".mobi", ".fb2", ".cbz"}


def normalize_slug(name: str) -> str:
    stem = Path(name).stem
    nfkd = unicodedata.normalize("NFKD", stem)
    ascii_str = nfkd.encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"[^a-z0-9]+", "_", ascii_str.lower()).strip("_") or "documento"


def sanitize_title(name: str) -> str:
    return Path(name).stem.replace("_", " ").replace("-", " ").strip().title()


def infer_resource_type(ext: str, explicit_type: str | None) -> str:
    if explicit_type:
        return explicit_type
    if ext in {".epub", ".mobi", ".fb2"}:
        return "book"
    if ext == ".pdf":
        return "document"
    return "document"


def convert_with_pymupdf(file_path: Path) -> tuple[str, int]:
    import pymupdf
    import pymupdf4llm

    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(str(file_path)) as doc:
        page_count = len(doc)
    md_text = pymupdf4llm.to_markdown(str(file_path))
    return md_text, page_count


def convert_with_markitdown(file_path: Path) -> tuple[str, int]:
    from markitdown import MarkItDown

    md = MarkItDown()
    result = md.convert(str(file_path))
    return result.text_content or "", 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Conversor universal de documentos (PyMuPDF4LLM p/ PDF/EPUB + MarkItDown) para o Startuzeiro Lakehouse."
    )
    parser.add_argument("input_file", help="Caminho do arquivo (PDF, EPUB, DOCX, PPTX, XLSX, HTML, etc.)")
    parser.add_argument("-o", "--output", help="Caminho de saída .md (padrão: datasets/docs/<slug>.md)")
    parser.add_argument(
        "--engine",
        choices=["auto", "pymupdf", "markitdown"],
        default="auto",
        help="Motor de conversão (padrão: auto — usa PyMuPDF4LLM em PDF/EPUB/MOBI/XPS/FB2/CBZ)",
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

    input_path = Path(args.input_file)
    if not input_path.exists():
        print(f"[ERRO] Arquivo não encontrado: {input_path}", file=sys.stderr)
        sys.exit(1)

    ext = input_path.suffix.lower()
    try:
        if args.engine == "auto":
            if ext in PYMUPDF_EXTS:
                try:
                    content, page_count = convert_with_pymupdf(input_path)
                    selected_engine = "pymupdf4llm"
                except Exception as e:
                    print(f"[AVISO] PyMuPDF4LLM falhou ({e}); tentando fallback MarkItDown...", file=sys.stderr)
                    content, page_count = convert_with_markitdown(input_path)
                    selected_engine = "markitdown"
            else:
                content, page_count = convert_with_markitdown(input_path)
                selected_engine = "markitdown"
        elif args.engine == "pymupdf":
            content, page_count = convert_with_pymupdf(input_path)
            selected_engine = "pymupdf4llm"
        else:
            content, page_count = convert_with_markitdown(input_path)
            selected_engine = "markitdown"
    except Exception as e:
        print(f"[ERRO] Falha ao converter '{input_path}': {e}", file=sys.stderr)
        sys.exit(1)

    slug = normalize_slug(input_path.name)
    title = sanitize_title(input_path.name)
    word_count = len(content.split())
    needs_ocr = bool(ext == ".pdf" and page_count > 0 and (word_count / page_count) < 25)
    file_size_kb = round(input_path.stat().st_size / 1024, 2)
    topics = [t.strip() for t in args.topics.split(",") if t.strip()]
    resource_type = infer_resource_type(ext, args.resource_type)
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fm = {
        "id": f"DOC-{slug[:32].upper()}",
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

    out_path = Path(args.output) if args.output else (DEFAULT_OUT_DIR / f"{slug}.md")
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
