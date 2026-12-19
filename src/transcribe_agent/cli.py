from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .gdrive import export_to_local_dir, upload_to_gdrive_api
from .notes import format_transcript, render_markdown, slugify
from .summarize import summarize_transcript
from .transcribe import transcribe_file


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found. Install with `brew install ffmpeg`.")
    return ffmpeg


def cmd_devices(_: argparse.Namespace) -> int:
    ffmpeg = _require_ffmpeg()
    proc = subprocess.run(
        [ffmpeg, "-f", "avfoundation", "-list_devices", "true", "-i", ""],
        capture_output=True,
        text=True,
    )
    # ffmpeg prints device list to stderr and exits non-zero when no input is given.
    sys.stdout.write(proc.stderr)
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    ffmpeg = _require_ffmpeg()
    title = args.title or f"Meeting {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = Path(args.out or f"recordings/{stamp}-{slugify(title)}.wav")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "avfoundation",
        "-i",
        f":{args.device}",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(out_path),
    ]
    print(f"Recording to {out_path} (device :{args.device}). Press Ctrl+C to stop.")
    proc = subprocess.Popen(cmd)
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.send_signal(signal.SIGINT)
        proc.wait()

    print(f"Saved recording: {out_path}")
    if args.process and out_path.is_file() and out_path.stat().st_size > 0:
        args.input = str(out_path)
        args.title = title
        return cmd_process(args)
    return 0


def cmd_process(args: argparse.Namespace) -> int:
    input_path = Path(args.input).expanduser()
    title = args.title or input_path.stem.replace("-", " ").replace("_", " ").title()
    backend = args.backend or os.getenv("WHISPER_BACKEND", "auto")
    model = args.model or os.getenv("WHISPER_MODEL", "small")

    print(f"Transcribing {input_path} (backend={backend}, model={model})...")
    segments = transcribe_file(
        input_path,
        backend=backend,
        model=model,
        language=args.language,
    )
    transcript_text = format_transcript(segments)

    summary: str | None = None
    if not args.no_summary and transcript_text:
        base_url = args.llm_base_url or os.getenv(
            "LLM_BASE_URL", "http://localhost:11434/v1"
        )
        llm_model = args.llm_model or os.getenv("LLM_MODEL", "llama3.2")
        api_key = os.getenv("LLM_API_KEY", "ollama")
        print(f"Summarizing with {llm_model} at {base_url}...")
        try:
            summary = summarize_transcript(
                transcript_text=transcript_text,
                title=title,
                base_url=base_url,
                model=llm_model,
                api_key=api_key,
            )
        except RuntimeError as exc:
            print(f"Warning: {exc}", file=sys.stderr)
            summary = None

    note_md = render_markdown(
        title=title,
        segments=segments,
        summary=summary,
        source=input_path.name,
    )
    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    note_path = out_dir / f"{stamp}-{slugify(title)}.md"
    note_path.write_text(note_md, encoding="utf-8")
    print(f"Saved note: {note_path}")

    local_dir = args.gdrive_local_dir or os.getenv("GDRIVE_LOCAL_DIR", "").strip()
    if local_dir:
        copied = export_to_local_dir(note_path, Path(local_dir))
        print(f"Copied to Google Drive folder: {copied}")

    if args.gdrive_upload:
        creds = Path(
            args.gdrive_credentials or os.getenv("GDRIVE_CREDENTIALS", "credentials.json")
        ).expanduser()
        token = Path(
            args.gdrive_token or os.getenv("GDRIVE_TOKEN", "token.json")
        ).expanduser()
        folder_id = args.gdrive_folder_id or os.getenv("GDRIVE_FOLDER_ID") or None
        uploaded = upload_to_gdrive_api(
            note_path=note_path,
            credentials_path=creds,
            token_path=token,
            folder_id=folder_id,
            as_google_doc=not args.as_markdown,
        )
        link = uploaded.get("webViewLink") or uploaded.get("id")
        print(f"Uploaded to Google Drive: {link}")

    return 0


def _add_process_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--title", help="Meeting title")
    parser.add_argument("--out-dir", default="notes", help="Local notes output directory")
    parser.add_argument("--backend", help="auto | mlx | faster-whisper")
    parser.add_argument("--model", help="Whisper model size (tiny, base, small, medium, large-v3)")
    parser.add_argument("--language", help="Language code (e.g., en, id)")
    parser.add_argument("--no-summary", action="store_true", help="Skip LLM summary step")
    parser.add_argument("--llm-base-url", help="OpenAI-compatible base URL (default: Ollama)")
    parser.add_argument("--llm-model", help="LLM model name")
    parser.add_argument("--gdrive-local-dir", help="Local Google Drive sync directory")
    parser.add_argument("--gdrive-upload", action="store_true", help="Upload via Google Drive API")
    parser.add_argument("--gdrive-credentials", help="Path to OAuth credentials.json")
    parser.add_argument("--gdrive-token", help="Path to OAuth token.json")
    parser.add_argument("--gdrive-folder-id", help="Target Google Drive folder ID")
    parser.add_argument(
        "--as-markdown",
        action="store_true",
        help="Upload raw .md file instead of converting to a Google Doc",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="transcribe-agent",
        description="Local-first meeting recorder, transcriber, summarizer, and Google Drive uploader.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dev = sub.add_parser("devices", help="List macOS audio input devices via ffmpeg")
    dev.set_defaults(func=cmd_devices)

    rec = sub.add_parser("record", help="Record audio from a macOS avfoundation device")
    rec.add_argument("--device", default="0", help="Audio device index (see `devices`)")
    rec.add_argument("--out", help="Output .wav path")
    rec.add_argument(
        "--process",
        action="store_true",
        help="Transcribe, summarize, and export automatically after stopping",
    )
    _add_process_flags(rec)
    rec.set_defaults(func=cmd_record)

    proc = sub.add_parser("process", help="Transcribe/summarize an audio, video, or transcript file")
    proc.add_argument("input", help="Path to audio/video (.mp4, .wav, .m4a, ...) or .txt/.srt/.vtt")
    _add_process_flags(proc)
    proc.set_defaults(func=cmd_process)

    return parser


def main(argv: list[str] | None = None) -> int:
    _load_dotenv()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
