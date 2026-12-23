# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "google-genai>=3.8.0",
#     "pyyaml>=6.0.0",
# ]
# ///
"""
audio_transcribe.py - Motor oficial de transcrição de áudio e vídeo local via Gemini Transcribe 1 (Startuzeiro v2.1).

Usa o SDK oficial `google-genai` (>=3.8.0) com Interactions API em `v1beta`:
- Até 8 horas por requisição (usa `background=True` + polling automaticamente para gravações >= 50 min)
- 93 idiomas (autodetecção ou dicas BCP-47 via `--lang`)
- Vocabulário customizado até 1.000 termos (`--vocab`)
- Timestamps por palavra (até 8h) e diarização até 8 falantes (<= 15 min)
- Extrai faixa de áudio automaticamente de vídeos via `ffmpeg` e mede duração via `ffprobe`
- Lê `GEMINI_API_KEY` do ambiente ou `.env` local (nunca imprime a chave)

Uso:
  uv run scripts/utilitarios/audio_transcribe.py "audio.mp3"
  uv run scripts/utilitarios/audio_transcribe.py "reuniao.mp4" --mode verbatim --timestamps --speakers
  uv run scripts/utilitarios/audio_transcribe.py "nota.m4a" --mode smart --lang pt-BR
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_PATH = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "datasets" / "raw"
DEFAULT_OUT_DIR = REPO_ROOT / "datasets" / "docs"
MODEL_NAME = "gemini-transcribe-1"

AUDIO_MIME_MAP = {
    ".wav": "audio/wav",
    ".mp3": "audio/mp3",
    ".aiff": "audio/aiff",
    ".aif": "audio/aiff",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".m4a": "audio/m4a",
    ".opus": "audio/opus",
    ".webm": "audio/webm",
}
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".m4v"}


def slugify(text: str, max_len: int = 44) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return clean[:max_len].strip("-") or "midia"


def is_placeholder(val: str) -> bool:
    return not val or bool(re.match(r"^(sua_|seu_|your_|<)", val.strip(), re.I))


def load_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key and not is_placeholder(key):
        return key
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            if k.strip() == "GEMINI_API_KEY":
                val = v.strip().strip('"').strip("'")
                if not is_placeholder(val):
                    return val
    print(
        "[ERRO] GEMINI_API_KEY não encontrada no ambiente nem em .env. "
        "Execute: uv run scripts/setup/sync_secrets.py pull",
        file=sys.stderr,
    )
    sys.exit(1)


def probe_duration_sec(file_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        res = subprocess.run(
            [
                ffprobe,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if res.returncode == 0 and res.stdout.strip():
            return max(0.0, float(res.stdout.strip()))
    except Exception:
        pass
    return 0.0


def extract_audio_from_video(video_path: Path, tmp_dir: Path) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg não encontrado no PATH para extrair áudio do vídeo.")
    out_mp3 = tmp_dir / "extracted_audio.mp3"
    res = subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(video_path),
            "-vn",
            "-ac", "1",
            "-ar", "16000",
            "-b:a", "64k",
            str(out_mp3),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if res.returncode != 0 or not out_mp3.exists():
        raise RuntimeError(f"ffmpeg falhou ao extrair áudio: {(res.stderr or res.stdout)[:300]}")
    return out_mp3


def _state_name(obj: Any) -> str:
    st = getattr(obj, "state", None)
    if st is None:
        return ""
    if hasattr(st, "name"):
        return str(st.name).upper()
    return str(st).upper()


def _parse_offset_sec(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().lower()
    if s.endswith("ms"):
        try:
            return float(s[:-2]) / 1000.0
        except ValueError:
            return None
    if s.endswith("s"):
        try:
            return float(s[:-1])
        except ValueError:
            return None
    try:
        return float(s)
    except ValueError:
        return None


def _fmt_mmss(sec: float | None) -> str:
    if sec is None or sec < 0:
        return "00:00"
    total = int(sec)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def extract_word_annotations(response: Any) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for step in getattr(response, "steps", None) or []:
        for content in getattr(step, "content", None) or []:
            for ann in getattr(content, "annotations", None) or []:
                if getattr(ann, "type", None) == "word_info":
                    words.append({
                        "text": str(getattr(ann, "text", "") or ""),
                        "speaker": str(getattr(ann, "speaker", "") or ""),
                        "start_offset": str(getattr(ann, "start_offset", "") or ""),
                        "end_offset": str(getattr(ann, "end_offset", "") or ""),
                        "language_code": str(getattr(ann, "language_code", "") or ""),
                    })
    return words


def format_transcript(output_text: str, words: list[dict[str, Any]], block_sec: float = 45.0) -> str:
    has_speaker = any(w.get("speaker") for w in words)
    has_time = any(_parse_offset_sec(w.get("start_offset")) is not None for w in words)
    if not words or (not has_speaker and not has_time):
        return output_text.strip()

    lines: list[str] = []
    cur_tokens: list[str] = []
    cur_speaker: str = ""
    cur_start: float | None = None

    def flush() -> None:
        if not cur_tokens:
            return
        text_line = " ".join(t for t in cur_tokens if t).strip()
        text_line = re.sub(r"\s+([,.!?;:])", r"\1", text_line)
        prefix_parts = []
        if cur_speaker:
            prefix_parts.append(f"**[{cur_speaker}]**")
        if cur_start is not None:
            prefix_parts.append(f"[{_fmt_mmss(cur_start)}]")
        prefix = (" ".join(prefix_parts) + " ") if prefix_parts else ""
        lines.append(f"{prefix}{text_line}")

    for w in words:
        tok = w.get("text", "").strip()
        if not tok:
            continue
        spk = w.get("speaker") or ""
        t_sec = _parse_offset_sec(w.get("start_offset"))

        should_break = False
        if not cur_tokens:
            cur_speaker = spk
            cur_start = t_sec
        elif spk and cur_speaker and spk != cur_speaker:
            should_break = True
        elif (not has_speaker or spk == cur_speaker) and cur_start is not None and t_sec is not None and (t_sec - cur_start) >= block_sec:
            should_break = True

        if should_break:
            flush()
            cur_tokens = [tok]
            cur_speaker = spk
            cur_start = t_sec
        else:
            cur_tokens.append(tok)

    flush()
    return "\n\n".join(lines).strip() or output_text.strip()


def transcribe_media_file(
    input_path: Path,
    mode: str = "verbatim",
    speakers: bool = False,
    timestamps: bool = False,
    lang: str = "",
    vocab: str = "",
    output_path: Path | None = None,
    rebuild_index: bool = True,
    keep_remote_file: bool = False,
) -> dict[str, Any]:
    from google import genai

    if not input_path.exists() or not input_path.is_file():
        raise FileNotFoundError(f"Arquivo de mídia não encontrado: {input_path}")

    api_key = load_gemini_api_key()
    ext = input_path.suffix.lower()
    is_video = ext in VIDEO_EXTS
    duration_sec = probe_duration_sec(input_path)

    # Defaults inteligentes no modo verbatim
    use_timestamps = timestamps
    use_speakers = speakers
    if mode == "smart":
        if speakers or timestamps:
            print(
                "[AVISO] Modo 'smart' não é compatível com diarização nem timestamps; flags ignoradas.",
                file=sys.stderr,
            )
        use_timestamps = False
        use_speakers = False
    else:
        if not timestamps and not speakers:
            use_timestamps = True
        if use_speakers and duration_sec > 900:
            print(
                f"[AVISO] Áudio tem {duration_sec/60:.1f} min (>15 min). Diarização do {MODEL_NAME} "
                "suporta até 15 min; desabilitando diarização automaticamente.",
                file=sys.stderr,
            )
            use_speakers = False

    transcription_config: dict[str, Any] = {}
    if mode == "smart":
        transcription_config["mode"] = "smart"
    else:
        mode_cfg: dict[str, Any] = {"type": "verbatim"}
        if use_timestamps:
            mode_cfg["timestamp_granularities"] = ["word"]
        if use_speakers:
            mode_cfg["diarization_mode"] = "speaker"
        transcription_config["mode"] = mode_cfg

    if lang.strip():
        transcription_config["language_codes"] = [c.strip() for c in lang.split(",") if c.strip()]
    if vocab.strip():
        transcription_config["custom_vocabulary"] = [v.strip() for v in vocab.split(",") if v.strip()][:1000]

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": 600_000})

    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        if is_video:
            print(f"[INFO] Extraindo faixa de áudio leve via ffmpeg de '{input_path.name}'...")
            audio_to_upload = extract_audio_from_video(input_path, tmp_dir)
            mime_type = "audio/mp3"
            if duration_sec == 0.0:
                duration_sec = probe_duration_sec(audio_to_upload)
        elif ext in AUDIO_MIME_MAP:
            audio_to_upload = input_path
            mime_type = AUDIO_MIME_MAP[ext]
        else:
            raise ValueError(
                f"Formato não suportado: '{ext}'. Áudios aceitos: {', '.join(sorted(AUDIO_MIME_MAP))}; "
                f"vídeos: {', '.join(sorted(VIDEO_EXTS))}."
            )

        print(f"[INFO] Enviando '{audio_to_upload.name}' ({mime_type}, {duration_sec/60:.2f} min) para Files API...")
        uploaded = client.files.upload(file=str(audio_to_upload), config={"mime_type": mime_type})
        remote_name = getattr(uploaded, "name", "")
        try:
            # Aguarda processamento se necessário
            waited = 0
            while _state_name(uploaded) == "PROCESSING" and waited < 300:
                time.sleep(2)
                waited += 2
                uploaded = client.files.get(name=remote_name)
            st = _state_name(uploaded)
            if st and st not in ("ACTIVE", ""):
                raise RuntimeError(f"Upload do arquivo terminou em estado inesperado: {st}")

            use_background = duration_sec >= 3000  # >= 50 min até 8h
            print(
                f"[INFO] Transcrevendo com {MODEL_NAME} (mode={mode}, timestamps={use_timestamps}, "
                f"speakers={use_speakers}, background={use_background})..."
            )
            interaction = client.interactions.create(
                model=MODEL_NAME,
                input=[
                    {
                        "type": "audio",
                        "uri": uploaded.uri,
                        "mime_type": getattr(uploaded, "mime_type", None) or mime_type,
                    }
                ],
                generation_config={"transcription_config": transcription_config},
                background=True if use_background else None,
            ) if use_background else client.interactions.create(
                model=MODEL_NAME,
                input=[
                    {
                        "type": "audio",
                        "uri": uploaded.uri,
                        "mime_type": getattr(uploaded, "mime_type", None) or mime_type,
                    }
                ],
                generation_config={"transcription_config": transcription_config},
            )

            if use_background:
                iid = interaction.id
                while True:
                    status_val = str(getattr(interaction, "status", "") or "").lower()
                    if status_val == "completed":
                        break
                    if status_val in ("failed", "cancelled", "incomplete"):
                        raise RuntimeError(f"Transcrição background falhou: status={status_val}, error={getattr(interaction, 'error', '')}")
                    time.sleep(5)
                    interaction = client.interactions.get(iid)

            raw_text = str(getattr(interaction, "output_text", "") or "").strip()
            words = extract_word_annotations(interaction)
            languages = sorted({w["language_code"] for w in words if w.get("language_code")})
            formatted = format_transcript(raw_text, words)
        finally:
            if remote_name and not keep_remote_file:
                try:
                    client.files.delete(name=remote_name)
                    print(f"[INFO] Arquivo remoto removido da Files API: {remote_name}")
                except Exception as del_err:
                    print(f"[AVISO] Falha ao remover arquivo remoto '{remote_name}': {del_err}", file=sys.stderr)

    today = datetime.now().strftime("%Y%m%d")
    slug = slugify(input_path.stem)
    raw_dir = RAW_DIR / f"transcribe_{today}_{slug}"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL_NAME,
        "source_file": input_path.name,
        "mode": mode,
        "timestamps": use_timestamps,
        "speakers": use_speakers,
        "duration_sec": round(duration_sec, 2),
        "languages": languages,
        "output_text": raw_text,
        "word_info_count": len(words),
        "word_info": words[:5000],
    }
    raw_json_path = raw_dir / "transcript_raw.json"
    raw_json_path.write_text(json.dumps(raw_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        raw_rel = raw_dir.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        raw_rel = str(raw_dir)

    res_type = "video" if is_video else "document"
    word_count = len(raw_text.split())
    duration_min = round(duration_sec / 60.0, 2)
    title = input_path.stem.replace("_", " ").replace("-", " ").strip().title()
    fm = {
        "id": f"TR-{slug.upper()[:24]}",
        "resource_type": res_type,
        "title": title,
        "source_file": input_path.name,
        "engine": MODEL_NAME,
        "mode": mode,
        "duration_min": duration_min,
        "languages": languages,
        "word_count": word_count,
        "raw_dir": raw_rel,
        "status": "raw",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "topics": ["transcricao", "audio-local" if not is_video else "video-local"],
        "tags": ["transcricao", MODEL_NAME, res_type],
    }

    md_doc = (
        "---\n"
        + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n\n"
        + f"# {title}\n\n"
        + f"- **Arquivo de origem:** `{input_path.name}`\n"
        + f"- **Motor:** `{MODEL_NAME}` (`mode={mode}`, `v1beta`)\n"
        + f"- **Duração:** `{duration_min}` min | **Palavras:** `{word_count}` | **Idiomas:** {', '.join(languages) or 'auto'}\n"
        + f"- **Bronze Raw:** `{raw_rel}/transcript_raw.json`\n\n"
        + "---\n\n## Transcrição\n\n"
        + (formatted if formatted else "*(sem fala detectada)*")
        + "\n"
    )

    out_path = output_path or (DEFAULT_OUT_DIR / f"transcricao_{slug}.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md_doc, encoding="utf-8")

    if rebuild_index:
        idx_script = REPO_ROOT / "scripts" / "utilitarios" / "lakehouse_index.py"
        subprocess.run(["uv", "run", str(idx_script), "build"], cwd=str(REPO_ROOT))

    return {
        "output_md": str(out_path),
        "raw_json": str(raw_json_path),
        "raw_text": raw_text,
        "formatted": formatted,
        "word_count": word_count,
        "duration_min": duration_min,
        "languages": languages,
        "speakers_enabled": use_speakers,
        "timestamps_enabled": use_timestamps,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcrição oficial de áudio e vídeo local via Gemini Transcribe 1.")
    parser.add_argument("input_file", help="Caminho do arquivo de áudio ou vídeo")
    parser.add_argument("--mode", choices=["verbatim", "smart"], default="verbatim")
    parser.add_argument("--speakers", action="store_true", help="Ativa diarização (até 8 falantes, <= 15 min)")
    parser.add_argument("--timestamps", action="store_true", help="Ativa timestamps por palavra (padrão no verbatim)")
    parser.add_argument("--lang", default="", help="Dicas BCP-47 separadas por vírgula (ex.: pt-BR,en-US)")
    parser.add_argument("--vocab", default="", help="Vocabulário customizado separado por vírgula (até 1.000 termos)")
    parser.add_argument("-o", "--output", help="Caminho do arquivo Markdown de saída")
    parser.add_argument("--no-index", action="store_true", help="Não reconstrói datasets/lakehouse.duckdb")
    parser.add_argument("--keep-remote-file", action="store_true", help="Mantém o arquivo na Files API após transcrever")
    args = parser.parse_args()

    res = transcribe_media_file(
        Path(args.input_file),
        mode=args.mode,
        speakers=args.speakers,
        timestamps=args.timestamps,
        lang=args.lang,
        vocab=args.vocab,
        output_path=Path(args.output) if args.output else None,
        rebuild_index=not args.no_index,
        keep_remote_file=args.keep_remote_file,
    )
    print(f"[OK] Transcrição salva em: {res['output_md']}")
    print(
        f"     palavras={res['word_count']} | duracao={res['duration_min']} min | "
        f"idiomas={res['languages'] or ['auto']} | raw={res['raw_json']}"
    )


if __name__ == "__main__":
    main()
