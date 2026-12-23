# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "httpx>=0.27.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
ig_ingest.py - Ingestão segura de posts, carrosséis e Reels do Instagram via Apify (sem login).

Lê APIFY_TOKEN do ambiente ou do arquivo `.env` local (nunca imprime o token).
Salva mídia em `datasets/raw/ig_<shortCode>/` (gitignored) e nota estruturada em
`knowledge/recursos/ig-<owner>-<shortCode>.md`.

Uso:
  uv run scripts/utilitarios/ig_ingest.py "https://www.instagram.com/p/SHORTCODE/"
  uv run scripts/utilitarios/ig_ingest.py "https://www.instagram.com/reel/SHORTCODE/" --no-download-media
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_PATH = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "datasets" / "raw"
OUT_DIR = REPO_ROOT / "knowledge" / "recursos"
APIFY_ACTOR_URL = "https://api.apify.com/v2/acts/apify~instagram-scraper/run-sync-get-dataset-items"


def load_apify_token() -> str:
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if token and not token.startswith(("sua_", "seu_", "your_", "<")):
        return token
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            if k.strip() == "APIFY_TOKEN":
                val = v.strip().strip('"').strip("'")
                if val and not val.startswith(("sua_", "seu_", "your_", "<")):
                    return val
    print(
        "[ERRO] APIFY_TOKEN não encontrado no ambiente nem em .env. "
        "Execute: uv run scripts/setup/sync_secrets.py pull",
        file=sys.stderr,
    )
    sys.exit(1)


def normalize_ig_url(url: str) -> str:
    parts = urlsplit(url.strip())
    clean_path = parts.path
    if not clean_path.endswith("/"):
        clean_path += "/"
    return urlunsplit((parts.scheme or "https", parts.netloc or "www.instagram.com", clean_path, "", ""))


def extract_shortcode(url: str) -> str:
    m = re.search(r"/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else "post"


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
    return clean or "instagram"


def call_apify(token: str, url: str, results_type: str) -> tuple[int, list[dict], str]:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {"directUrls": [url], "resultsType": results_type, "resultsLimit": 5}
    try:
        r = httpx.post(APIFY_ACTOR_URL, headers=headers, json=payload, timeout=150.0)
    except Exception as e:
        return 0, [], str(e)
    if r.status_code in (401, 403):
        return r.status_code, [], f"HTTP {r.status_code}: token Apify inválido ou sem permissão."
    if r.status_code >= 400:
        return r.status_code, [], f"HTTP {r.status_code}: {r.text[:400]}"
    try:
        data = r.json()
    except Exception as e:
        return r.status_code, [], f"Resposta JSON inválida: {e}"
    if isinstance(data, list):
        return r.status_code, data, ""
    return r.status_code, [], f"Formato inesperado da Apify: {str(data)[:400]}"


def download_file(url: str, dest: Path) -> bool:
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as r:
            if r.status_code != 200:
                return False
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("wb") as f:
                for chunk in r.iter_bytes(65536):
                    f.write(chunk)
        return True
    except Exception as e:
        print(f"[AVISO] Falha ao baixar mídia ({dest.name}): {e}", file=sys.stderr)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrator de posts/carrosséis/Reels do Instagram via Apify (sem login).")
    parser.add_argument("url", help="URL do post ou Reel do Instagram")
    parser.add_argument("--no-download-media", action="store_true", help="Não baixa vídeo/imagens para datasets/raw/")
    parser.add_argument("--transcribe", action="store_true", help="Transcreve vídeos/Reels baixados usando gemini-transcribe-1")
    parser.add_argument("--no-index", action="store_true", help="Não reconstrói datasets/lakehouse.duckdb automaticamente")
    args = parser.parse_args()

    token = load_apify_token()
    clean_url = normalize_ig_url(args.url)
    fallback_code = extract_shortcode(clean_url)
    print(f"[INFO] Consultando Apify (sem login) para: {clean_url}")

    items: list[dict] = []
    errors: list[str] = []
    for rtype in ("posts", "details"):
        status, data, err = call_apify(token, clean_url, rtype)
        if status in (401, 403):
            print(f"[ERRO] {err}", file=sys.stderr)
            sys.exit(1)
        if err:
            errors.append(f"{rtype}: {err}")
            continue
        valid = [it for it in data if isinstance(it, dict) and not it.get("error")]
        err_items = [it for it in data if isinstance(it, dict) and it.get("error")]
        if err_items:
            for ei in err_items:
                errors.append(f"{rtype}: {ei.get('error')} - {ei.get('errorDescription', '')}")
        if valid:
            items = valid
            break
        if not err_items and not data:
            errors.append(f"{rtype}: lista vazia retornada pela Apify")

    if not items:
        print("[ERRO] Apify não conseguiu extrair o conteúdo (possível restrição de idade/conta privada).", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(2)

    item = items[0]
    short_code = str(item.get("shortCode") or fallback_code)
    owner = str(item.get("ownerUsername") or "instagram")
    owner_full = str(item.get("ownerFullName") or owner)
    post_type = str(item.get("type") or "Post")
    caption = str(item.get("caption") or "").strip()
    hashtags = item.get("hashtags") or []
    mentions = item.get("mentions") or []
    likes = item.get("likesCount")
    comments = item.get("commentsCount")
    plays = item.get("videoPlayCount")
    duration = item.get("videoDuration")
    ts_raw = str(item.get("timestamp") or "")
    published_at = ts_raw[:10] if len(ts_raw) >= 10 else ""
    post_url = str(item.get("url") or clean_url)
    alt = str(item.get("alt") or "").strip()
    video_url = str(item.get("videoUrl") or "").strip()
    images = [str(u) for u in (item.get("images") or []) if u]
    child_posts = item.get("childPosts") or []

    # Download opcional de mídia
    saved_media: list[str] = []
    media_dir = RAW_DIR / f"ig_{short_code}"
    if not args.no_download_media:
        if video_url:
            dest = media_dir / "video.mp4"
            if download_file(video_url, dest):
                saved_media.append(dest.relative_to(REPO_ROOT).as_posix())
        elif child_posts:
            for idx, cp in enumerate(child_posts, 1):
                if not isinstance(cp, dict):
                    continue
                cp_vid = str(cp.get("videoUrl") or "").strip()
                cp_img = str(cp.get("displayUrl") or "").strip()
                if cp_vid:
                    dest = media_dir / f"slide_{idx:02d}.mp4"
                    if download_file(cp_vid, dest):
                        saved_media.append(dest.relative_to(REPO_ROOT).as_posix())
                elif cp_img:
                    dest = media_dir / f"slide_{idx:02d}.jpg"
                    if download_file(cp_img, dest):
                        saved_media.append(dest.relative_to(REPO_ROOT).as_posix())
        elif images:
            for idx, img_url in enumerate(images, 1):
                dest = media_dir / f"slide_{idx:02d}.jpg"
                if download_file(img_url, dest):
                    saved_media.append(dest.relative_to(REPO_ROOT).as_posix())

    is_video = bool(video_url) or post_type.lower() == "video"
    res_type = "video" if is_video else "website"
    first_line = (caption.splitlines()[0].strip() if caption else f"Post Instagram @{owner} ({short_code})")[:100]
    now_str = datetime.now().strftime("%Y-%m-%d")

    fm = {
        "id": f"IG-{short_code}",
        "resource_type": res_type,
        "title": f"Instagram @{owner} — {first_line}",
        "author": f"{owner_full} (@{owner})",
        "categoria": "instagram-conteudo",
        "status": "raw",
        "url": post_url,
        "published_at": published_at,
        "created_at": now_str,
        "post_type": post_type,
        "likes": likes,
        "comments": comments,
        "plays": plays,
        "duration_sec": duration,
        "media_dir": media_dir.relative_to(REPO_ROOT).as_posix() if saved_media else "",
        "topics": [slugify(h) for h in hashtags[:8] if isinstance(h, str)],
        "tags": ["recurso", "instagram", slugify(owner), "apify"],
    }

    alt_lines: list[str] = []
    if alt:
        alt_lines.append(f"- Post: {alt}")
    for idx, cp in enumerate(child_posts, 1):
        if isinstance(cp, dict) and cp.get("alt"):
            alt_lines.append(f"- Slide {idx:02d}: {cp['alt']}")

    media_section = "\n".join(f"- `{m}`" for m in saved_media) if saved_media else "*(nenhuma mídia baixada)*"
    alt_section = "\n".join(alt_lines) if alt_lines else "*(sem texto alternativo retornado)*"

    transcript_section = "*(Pendente de leitura multimodal ou revisão.)*"
    if args.transcribe and saved_media:
        video_files = [REPO_ROOT / m for m in saved_media if m.lower().endswith(".mp4")]
        if video_files:
            tx_parts: list[str] = []
            tx_script = REPO_ROOT / "scripts" / "utilitarios" / "audio_transcribe.py"
            for vf in video_files:
                tmp_tx_md = media_dir / f"{vf.stem}_transcript.md"
                print(f"[INFO] Transcrevendo '{vf.name}' via gemini-transcribe-1...")
                tres = subprocess.run(
                    ["uv", "run", str(tx_script), str(vf), "--mode", "verbatim", "--timestamps", "--no-index", "-o", str(tmp_tx_md)],
                    cwd=str(REPO_ROOT),
                )
                if tres.returncode == 0 and tmp_tx_md.exists():
                    raw_tx = tmp_tx_md.read_text(encoding="utf-8", errors="replace")
                    body_tx = raw_tx.split("## Transcrição", 1)[-1].strip() if "## Transcrição" in raw_tx else raw_tx
                    tx_parts.append(f"### `{vf.name}`\n\n{body_tx}")
                else:
                    tx_parts.append(f"### `{vf.name}`\n\n*(falha ao transcrever via gemini-transcribe-1; exit={tres.returncode})*")
            if tx_parts:
                transcript_section = "\n\n".join(tx_parts)

    md = (
        "---\n"
        + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n\n"
        + f"# Instagram @{owner} ({short_code})\n\n"
        + f"- **Autor:** {owner_full} (`@{owner}`)\n"
        + f"- **Tipo:** `{post_type}` | **Publicado em:** `{published_at or 'N/A'}`\n"
        + f"- **Métricas:** likes=`{likes}` | comentários=`{comments}` | plays=`{plays}` | duração=`{duration}`s\n"
        + f"- **Menções:** {', '.join('@' + str(m) for m in mentions) if mentions else '-'}\n"
        + f"- **Hashtags:** {', '.join('#' + str(h) for h in hashtags) if hashtags else '-'}\n"
        + f"- **URL:** [{post_url}]({post_url})\n\n"
        + "---\n\n## Legenda Completa\n\n"
        + (caption if caption else "*(sem legenda)*")
        + "\n\n---\n\n## Mídia Baixada (gitignored)\n\n"
        + media_section
        + "\n\n---\n\n## Textos Alternativos (Alt)\n\n"
        + alt_section
        + "\n\n---\n\n## Transcrição / Conteúdo Visual\n\n"
        + transcript_section
        + "\n\n---\n\n## Conexões\n- [[dashboards/Lakehouse-Recursos.base]]\n"
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"ig-{slugify(owner)}-{short_code}.md"
    out_path.write_text(md, encoding="utf-8")
    print(f"[OK] Post salvo em: {out_path}")
    print(f"     tipo={post_type} | resource_type={res_type} | midias={len(saved_media)} | chars_legenda={len(caption)}")
    if saved_media:
        for m in saved_media:
            print(f"     -> {m}")

    if not args.no_index:
        print("[INFO] Atualizando DuckDB Lakehouse...")
        idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
        res = subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))
        if res.returncode != 0:
            print("[AVISO] Falha ao atualizar o Lakehouse automaticamente.", file=sys.stderr)


if __name__ == "__main__":
    main()
