# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "youtube-transcript-api>=1.0.0",
#     "httpx>=0.27.0",
#     "yt-dlp>=2024.12.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
yt_transcribe_and_catalog.py - Pipeline gratuito e robusto de transcrição do YouTube.

Motor 100% open-source e gratuito:
- youtube-transcript-api (primário)
- yt-dlp (metadados, capítulos e fallback automático de legendas VTT/JSON3)
- Google oEmbed (metadados rápidos de reserva)

Projetado para vídeos de qualquer duração (3 min a 6h+):
- Usa capítulos nativos do YouTube quando disponíveis (`### [HH:MM:SS] Título`)
- Ou segmenta automaticamente vídeos >30 min em `### Parte N ([HH:MM:SS])` a cada 15 min
- Filtra URLs, patrocínios e CTAs do resumo automático de fallback
- Fonte única da verdade: grava APENAS em `yt_base/yt_lake/<nome_normalizado>.md`

Uso:
  uv run scripts/utilitarios/yt_transcribe_and_catalog.py "https://www.youtube.com/watch?v=VIDEO_ID"
  uv run scripts/utilitarios/yt_transcribe_and_catalog.py "URL" --summary "Resumo executivo limpo"
  uv run scripts/utilitarios/yt_transcribe_and_catalog.py --rebuild-catalog
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx
import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
YT_BASE = REPO_ROOT / "yt_base"
YT_LAKE = YT_BASE / "yt_lake"

SPONSOR_PATTERNS = re.compile(
    r"(https?://|www\.|bit\.ly|youtu\.be|cupom|coupon|promo\s*code|use\s+code|"
    r"desconto|discount|off\b|black\s*friday|sponsor|patrocin|subscribe|"
    r"inscreva|link\s+(in|na)\s+(bio|desc|descri)|sign\s+up\s+free|"
    r"free\s+trial|clique\s+no\s+link|garanta\s+sua|matricule|"
    r"follow\s+me|siga[- ]me|instagram\.com|twitter\.com|x\.com|linkedin\.com|"
    r"newsletter|join\s+my|discord\.gg|telegram|curso\s+completo|mentoria)",
    re.IGNORECASE,
)


def extract_video_id(url_or_id: str) -> str:
    url_or_id = url_or_id.strip()
    if re.match(r"^[a-zA-Z0-9_-]{11}$", url_or_id):
        return url_or_id
    patterns = [
        r"(?:v=|/v/|embed/|shorts/|live/)([a-zA-Z0-9_-]{11})",
        r"youtu\.be/([a-zA-Z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url_or_id)
        if match:
            return match.group(1)
    clean = re.sub(r"[?&].*$", "", url_or_id)
    last = clean.rstrip("/").split("/")[-1]
    if len(last) == 11:
        return last
    return url_or_id


def normalize_filename(title: str) -> str:
    nfkd = unicodedata.normalize("NFKD", title)
    ascii_str = nfkd.encode("ASCII", "ignore").decode("ASCII")
    clean = re.sub(r"[^a-z0-9]+", "_", ascii_str.lower()).strip("_")
    return clean[:120] if clean else "video_sem_titulo"


def format_timestamp(seconds: float) -> str:
    s = max(0, int(seconds))
    hours = s // 3600
    minutes = (s % 3600) // 60
    secs = s % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def fetch_oembed(video_id: str) -> dict:
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        r = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": url, "format": "json"},
            timeout=15.0,
        )
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"[AVISO] Falha oEmbed: {e}", file=sys.stderr)
    return {}


def fetch_ytdlp_metadata(video_id: str) -> dict:
    try:
        import yt_dlp

        opts = {
            "skip_download": True,
            "quiet": True,
            "no_warnings": True,
            "extract_flat": False,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
            if not info:
                return {}
            upload_raw = info.get("upload_date") or ""
            publish_date = (
                f"{upload_raw[:4]}-{upload_raw[4:6]}-{upload_raw[6:]}"
                if len(upload_raw) == 8
                else (upload_raw or "Desconhecido")
            )
            views = info.get("view_count")
            chapters = info.get("chapters") or []
            clean_chapters = [
                {
                    "start_time": float(c.get("start_time", 0.0)),
                    "title": str(c.get("title", "")).strip(),
                }
                for c in chapters
                if c.get("title")
            ]
            return {
                "title": info.get("title"),
                "channel": info.get("uploader") or info.get("channel"),
                "publish_date": publish_date,
                "views": str(views) if views is not None else "Não informado",
                "description": info.get("description") or "",
                "duration": int(info.get("duration") or 0),
                "chapters": clean_chapters,
            }
    except Exception as e:
        print(f"[AVISO] Falha metadados yt-dlp: {e}", file=sys.stderr)
        return {}


def fetch_transcript_ytta(video_id: str) -> list[dict]:
    from youtube_transcript_api import YouTubeTranscriptApi

    ytt = YouTubeTranscriptApi()
    lang_attempts = [["pt", "pt-BR"], ["en", "en-US", "en-GB"], None]
    for langs in lang_attempts:
        try:
            if langs:
                t = ytt.fetch(video_id, languages=langs)
            else:
                t_list = list(ytt.list(video_id))
                if not t_list:
                    continue
                t = t_list[0].fetch()
            snippets = getattr(t, "snippets", None)
            if snippets:
                return [
                    {
                        "start": float(s.start),
                        "duration": float(getattr(s, "duration", 2.0)),
                        "text": str(s.text).strip(),
                    }
                    for s in snippets
                    if str(s.text).strip()
                ]
        except Exception:
            continue
    return []


def _parse_json3_subtitles(data: dict) -> list[dict]:
    snippets: list[dict] = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(str(seg.get("utf8", "")) for seg in segs)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue
        start_ms = float(ev.get("tStartMs", 0))
        dur_ms = float(ev.get("dDurationMs", 2000))
        snippets.append(
            {"start": start_ms / 1000.0, "duration": dur_ms / 1000.0, "text": text}
        )
    return snippets


def _parse_vtt_subtitles(vtt_text: str) -> list[dict]:
    snippets: list[dict] = []
    blocks = re.split(r"\r?\n\r?\n", vtt_text)
    ts_re = re.compile(
        r"(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})"
    )
    prev_text = ""
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        match = None
        text_lines = []
        for ln in lines:
            m = ts_re.search(ln)
            if m:
                match = m
            elif match:
                cleaned = re.sub(r"<[^>]+>", "", ln).strip()
                if cleaned:
                    text_lines.append(cleaned)
        if not match or not text_lines:
            continue
        h = int(match.group(1) or 0)
        mn = int(match.group(2))
        sc = int(match.group(3))
        ms = int(match.group(4))
        start = h * 3600 + mn * 60 + sc + ms / 1000.0
        txt = " ".join(text_lines)
        if txt and txt != prev_text:
            snippets.append({"start": start, "duration": 2.0, "text": txt})
            prev_text = txt
    return snippets


def fetch_transcript_ytdlp_fallback(video_id: str) -> list[dict]:
    """Fallback gratuito via yt-dlp baixando apenas legendas (json3/vtt) em pasta temporária."""
    try:
        import yt_dlp

        with tempfile.TemporaryDirectory() as tmpdir:
            opts = {
                "skip_download": True,
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": ["pt", "pt-BR", "en", "en-orig"],
                "subtitlesformat": "json3/vtt/best",
                "outtmpl": str(Path(tmpdir) / "%(id)s.%(ext)s"),
                "quiet": True,
                "no_warnings": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

            files = sorted(Path(tmpdir).glob(f"{video_id}*"))
            # Prefere json3 em pt -> en, depois vtt
            json3_files = [f for f in files if f.suffix == ".json3"]
            vtt_files = [f for f in files if f.suffix == ".vtt"]
            for f in json3_files:
                data = json.loads(f.read_text(encoding="utf-8", errors="replace"))
                snips = _parse_json3_subtitles(data)
                if snips:
                    return snips
            for f in vtt_files:
                snips = _parse_vtt_subtitles(f.read_text(encoding="utf-8", errors="replace"))
                if snips:
                    return snips
    except Exception as e:
        print(f"[AVISO] Fallback de legenda yt-dlp falhou: {e}", file=sys.stderr)
    return []


def format_segmented_transcript(
    snippets: list[dict], chapters: list[dict] | None = None, duration_sec: int = 0
) -> tuple[str, int]:
    """
    Formata transcrições de qualquer duração em blocos lógicos (~45s),
    agrupados por capítulos nativos ou em seções automáticas de 15 min (vídeos >30 min).
    """
    if not snippets:
        return "", 0

    sections: list[tuple[float, str]] = []
    if chapters:
        sections = sorted(
            [(c["start_time"], c["title"]) for c in chapters], key=lambda x: x[0]
        )
    else:
        total_dur = max(duration_sec, int(snippets[-1]["start"]))
        if total_dur >= 1800:  # > 30 minutos -> cria partes de 15 min
            part = 1
            t = 0
            while t < total_dur:
                sections.append((float(t), f"Parte {part}"))
                part += 1
                t += 900

    out_parts: list[str] = []
    sec_idx = 0
    current_texts: list[str] = []
    block_start = snippets[0]["start"]

    def flush_block() -> None:
        if current_texts:
            out_parts.append(f"[{format_timestamp(block_start)}] " + " ".join(current_texts))
            current_texts.clear()

    for s in snippets:
        start = s["start"]
        txt = s["text"].replace("\n", " ").strip()
        if not txt:
            continue

        while sec_idx < len(sections) and start >= sections[sec_idx][0]:
            flush_block()
            st_ts = format_timestamp(sections[sec_idx][0])
            st_title = sections[sec_idx][1]
            out_parts.append(f"### [{st_ts}] {st_title}")
            block_start = start
            sec_idx += 1

        if not current_texts:
            block_start = start
        current_texts.append(txt)

        elapsed = start - block_start
        if elapsed >= 45 or (elapsed >= 25 and txt.endswith((".", "!", "?"))):
            flush_block()

    flush_block()
    return "\n\n".join(out_parts), len(sections)


def clean_summary_text(text: str, max_len: int = 220) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    clean = clean.replace("|", "/").replace("\n", " ")
    if len(clean) > max_len:
        clean = clean[: max_len - 3].rstrip() + "..."
    return clean


def is_sponsor_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 25:
        return True
    if SPONSOR_PATTERNS.search(stripped):
        return True
    if stripped.count("#") >= 3 or stripped.startswith(("@", "*", "•", "—", "-")):
        return True
    return False


def generate_clean_summary(title: str, description: str, transcript_md: str) -> str:
    """Extrai resumo limpo ignorando patrocínios, URLs, cupons, CTAs e timestamps."""
    if description:
        for raw_line in description.splitlines():
            line = raw_line.strip()
            if not is_sponsor_line(line):
                return clean_summary_text(line)

    # Fallback: primeiros trechos substantivos da transcrição (remove [HH:MM:SS], [MM:SS] e [0.08s])
    plain_lines = []
    for line in transcript_md.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("---"):
            continue
        s = re.sub(r"\[\d{2}:\d{2}(?::\d{2})?\]\s*", "", s)
        s = re.sub(r"\[\d+(?:\.\d+)?s\]\s*", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        if not is_sponsor_line(s):
            plain_lines.append(s)
        if len(" ".join(plain_lines)) >= 220:
            break
    if plain_lines:
        return clean_summary_text(" ".join(plain_lines))
    return clean_summary_text(f"Transcrição de '{title}' (aguardando síntese executiva).")


def parse_frontmatter(md_text: str) -> tuple[dict, str]:
    if md_text.startswith("---"):
        parts = md_text.split("---", 2)
        if len(parts) == 3:
            try:
                data = yaml.safe_load(parts[1]) or {}
                if isinstance(data, dict):
                    return data, parts[2]
            except yaml.YAMLError:
                pass
    return {}, md_text


def build_frontmatter_yaml(meta: dict) -> str:
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip() + "\n---\n"


def update_transcript_summary_block(body: str, new_summary: str) -> str:
    pattern = re.compile(r"(##\s*📌\s*Assunto Resumido\s*\r?\n)(.*?)(\r?\n---)", re.DOTALL)
    if pattern.search(body):
        return pattern.sub(rf"\g<1>{new_summary}\n\g<3>", body, count=1)
    return body


def write_catalog_readme(rows: list[dict]) -> None:
    YT_BASE.mkdir(parents=True, exist_ok=True)
    catalog_md = YT_BASE / "README.md"
    header = """# YouTube Base (`yt_base`)

Catálogo central de vídeos transcritos pelo motor **100% gratuito** (`youtube-transcript-api` + `yt-dlp` + `oEmbed`), com suporte a vídeos de qualquer duração e indexação automática no **DuckDB Lakehouse**.

Todas as transcrições ficam em fonte única: [`yt_lake/`](./yt_lake/).

> **Atalho:** envie `/ <link_do_youtube>` ou `/yt <link>` no Antigravity para transcrever, segmentar e sintetizar automaticamente.

---

## Catálogo de Vídeos Transcritos

| Vídeo / Transcrição | Canal | Publicado em | Duração (min) | Palavras | Assunto Resumido | Link |
| :--- | :--- | :--- | :---: | :---: | :--- | :---: |
"""
    rows_sorted = sorted(rows, key=lambda r: str(r.get("publish_date", "")), reverse=True)
    lines = [header]
    for r in rows_sorted:
        title = str(r.get("title", "Sem título")).replace("|", "/")
        channel = str(r.get("channel", "Desconhecido")).replace("|", "/")
        pub = str(r.get("publish_date", "N/A"))
        dur = r.get("duration_min", "-")
        words = r.get("word_count", "-")
        summary = clean_summary_text(str(r.get("summary", "")), max_len=160)
        rel_stem = r["filename"]
        url = r.get("url", "")
        link_cell = f"[Assistir]({url})" if url else "-"
        lines.append(
            f"| [[yt_base/yt_lake/{rel_stem}\\|{title}]] | {channel} | {pub} | {dur} | {words} | {summary} | {link_cell} |\n"
        )
    catalog_md.write_text("".join(lines), encoding="utf-8")
    print(f"[OK] Catálogo atualizado: {catalog_md} ({len(rows_sorted)} vídeos)")


def extract_transcript_body(body: str) -> str:
    m = re.search(r"##\s*.*Transcrição Completo?a?\s*\r?\n(.+)$", body, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else body.strip()


def rebuild_catalog() -> None:
    YT_LAKE.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for path in sorted(YT_LAKE.glob("*.md")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        fm, body = parse_frontmatter(raw)

        vid_id = str(fm.get("video_id") or fm.get("id", "").removeprefix("YT-") or path.stem)
        title = str(fm.get("title") or fm.get("titulo_original") or path.stem.replace("_", " ").title())
        channel = str(fm.get("channel") or fm.get("canal") or "Desconhecido")
        publish_date = str(fm.get("publish_date") or fm.get("data_publicacao") or "Desconhecido")
        views = str(fm.get("views") or fm.get("visualizacoes") or "Não informado")
        url = str(fm.get("url") or fm.get("url_original") or (f"https://www.youtube.com/watch?v={vid_id}" if len(vid_id) == 11 else ""))
        created_at = str(fm.get("created_at") or fm.get("data_transcricao") or datetime.now().strftime("%Y-%m-%d"))

        transcript_text = extract_transcript_body(body)
        word_count = len(transcript_text.split())
        chapters_count = len(re.findall(r"^###\s+", transcript_text, re.MULTILINE))
        duration_min = fm.get("duration_min")
        if not duration_min or duration_min == "-":
            # Estima duração a partir do último timestamp [HH:MM:SS]/[MM:SS] ou maior [123.4s]
            ts_matches = re.findall(r"\[(?:(\d{2}):)?(\d{2}):(\d{2})\]", transcript_text)
            sec_matches = re.findall(r"\[(\d+(?:\.\d+)?)s\]", transcript_text)
            if ts_matches:
                lh, lm, ls = ts_matches[-1]
                total_sec = int(lh or 0) * 3600 + int(lm) * 60 + int(ls)
                duration_min = max(1, round(total_sec / 60, 1))
            elif sec_matches:
                max_sec = max(float(x) for x in sec_matches)
                duration_min = max(1, round(max_sec / 60, 1))
            else:
                duration_min = "-"

        # Verifica resumo atual e limpa se contiver CTA/patrocínio ou timestamps legados [0.08s]
        cur_summary = str(fm.get("summary") or "").strip()
        if not cur_summary:
            m_sum = re.search(r"##\s*📌\s*Assunto Resumido\s*\r?\n(.*?)\r?\n---", body, re.DOTALL)
            if m_sum:
                cur_summary = m_sum.group(1).strip()
        has_raw_ts = bool(re.search(r"\[\d+(?:\.\d+)?s\]", cur_summary))
        if not cur_summary or is_sponsor_line(cur_summary) or has_raw_ts:
            clean_sum = generate_clean_summary(title, "", transcript_text)
        else:
            clean_sum = clean_summary_text(cur_summary)

        existing_topics = fm.get("topics") if isinstance(fm.get("topics"), list) else []
        existing_status = str(fm.get("status") or "raw")

        normalized_fm = {
            "id": f"YT-{vid_id}",
            "video_id": vid_id,
            "resource_type": "video",
            "title": title,
            "channel": channel,
            "publish_date": publish_date,
            "duration_min": duration_min,
            "word_count": word_count,
            "chapters_count": chapters_count,
            "views": views,
            "url": url,
            "summary": clean_sum,
            "topics": existing_topics,
            "status": existing_status,
            "created_at": created_at,
            "engine": "youtube-transcript-api + yt-dlp (free)",
            "tags": ["youtube", "transcricao", "yt_lake"],
        }

        updated_body = update_transcript_summary_block(body, clean_sum)
        path.write_text(build_frontmatter_yaml(normalized_fm) + "\n" + updated_body.lstrip(), encoding="utf-8")

        rows.append(
            {
                "filename": path.name,
                "title": title,
                "channel": channel,
                "publish_date": publish_date,
                "duration_min": duration_min,
                "word_count": word_count,
                "summary": clean_sum,
                "url": url,
            }
        )

    write_catalog_readme(rows)


def ingest_video(url: str, custom_summary: str | None = None) -> Path:
    video_id = extract_video_id(url)
    full_url = f"https://www.youtube.com/watch?v={video_id}"
    print(f"[INFO] Processando vídeo {video_id} ({full_url})")

    oembed_meta = fetch_oembed(video_id)
    ytdlp_meta = fetch_ytdlp_metadata(video_id)

    title = ytdlp_meta.get("title") or oembed_meta.get("title") or f"YouTube Video {video_id}"
    channel = ytdlp_meta.get("channel") or oembed_meta.get("author_name") or "Canal Desconhecido"
    publish_date = ytdlp_meta.get("publish_date") or "Desconhecido"
    views = ytdlp_meta.get("views") or "Não informado"
    description = ytdlp_meta.get("description") or ""
    duration_sec = int(ytdlp_meta.get("duration") or 0)
    chapters = ytdlp_meta.get("chapters") or []

    snippets = fetch_transcript_ytta(video_id)
    engine_used = "youtube-transcript-api"
    if not snippets:
        print("[INFO] Tentando fallback gratuito de legendas via yt-dlp...")
        snippets = fetch_transcript_ytdlp_fallback(video_id)
        engine_used = "yt-dlp-subtitles"

    if not snippets:
        print(f"[ERRO] Nenhuma legenda encontrada para o vídeo {video_id}.", file=sys.stderr)
        sys.exit(1)

    formatted_md, chapters_count = format_segmented_transcript(snippets, chapters, duration_sec)
    word_count = len(formatted_md.split())
    duration_min = round((duration_sec or int(snippets[-1]["start"])) / 60, 1)
    summary = (
        clean_summary_text(custom_summary)
        if custom_summary
        else generate_clean_summary(title, description, formatted_md)
    )

    YT_LAKE.mkdir(parents=True, exist_ok=True)
    filename = f"{normalize_filename(title)}.md"
    out_path = YT_LAKE / filename
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    fm = {
        "id": f"YT-{video_id}",
        "video_id": video_id,
        "resource_type": "video",
        "title": title,
        "channel": channel,
        "publish_date": publish_date,
        "duration_min": duration_min,
        "word_count": word_count,
        "chapters_count": chapters_count,
        "views": views,
        "url": full_url,
        "summary": summary,
        "topics": [],
        "status": "raw",
        "created_at": now_str,
        "engine": f"{engine_used} (free)",
        "tags": ["youtube", "transcricao", "yt_lake"],
    }

    content = (
        build_frontmatter_yaml(fm)
        + f"""
# {title}

- **Canal:** {channel}
- **Publicado em:** {publish_date}
- **Duração:** {duration_min} min ({word_count} palavras, {chapters_count} seções)
- **Visualizações:** {views}
- **Link Original:** [{full_url}]({full_url})

---

## 📌 Assunto Resumido
{summary}

---

## 🎙️ Transcrição Completa
{formatted_md}
"""
    )
    out_path.write_text(content, encoding="utf-8")
    print(f"[OK] Transcrição salva em: {out_path} ({word_count} palavras, {chapters_count} seções)")

    rebuild_catalog()
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcrição gratuita e catalogação de vídeos do YouTube (Startuzeiro v2)."
    )
    parser.add_argument("url", nargs="?", help="URL ou ID do vídeo do YouTube")
    parser.add_argument("--summary", help="Resumo executivo limpo (ex.: gerado por LLM)")
    parser.add_argument(
        "--rebuild-catalog",
        action="store_true",
        help="Padroniza o frontmatter de todos os .md em yt_base/yt_lake/ e reconstrói yt_base/README.md",
    )
    args = parser.parse_args()

    if args.rebuild_catalog:
        rebuild_catalog()
        return
    if not args.url:
        parser.error("Informe uma URL/ID do YouTube ou use --rebuild-catalog.")
    ingest_video(args.url, custom_summary=args.summary)


if __name__ == "__main__":
    main()
