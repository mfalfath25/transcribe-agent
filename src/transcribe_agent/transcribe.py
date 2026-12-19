from __future__ import annotations

import platform
import re
from pathlib import Path

from .notes import Segment

TEXT_EXTENSIONS = {".txt", ".srt", ".vtt"}
_TIMECODE_RE = re.compile(
    r"^(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})"
)


def _to_seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return (int(h or 0) * 3600) + (int(m) * 60) + int(s) + (int(ms) / 1000.0)


def load_text_transcript(path: Path) -> list[Segment]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".txt":
        return [
            Segment(start=0.0, end=0.0, text=line.strip())
            for line in raw.splitlines()
            if line.strip()
        ]

    segments: list[Segment] = []
    start = end = 0.0
    buf: list[str] = []

    def flush() -> None:
        if buf:
            segments.append(Segment(start=start, end=end, text=" ".join(buf).strip()))
            buf.clear()

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.upper().startswith("WEBVTT") or stripped.isdigit():
            if not stripped:
                flush()
            continue
        match = _TIMECODE_RE.match(stripped)
        if match:
            flush()
            start = _to_seconds(*match.group(1, 2, 3, 4))
            end = _to_seconds(*match.group(5, 6, 7, 8))
            continue
        buf.append(stripped)
    flush()
    return segments


def _resolve_backend(backend: str) -> str:
    if backend != "auto":
        return backend
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        try:
            import mlx_whisper  # noqa: F401

            return "mlx"
        except ImportError:
            pass
    try:
        import faster_whisper  # noqa: F401

        return "faster-whisper"
    except ImportError:
        pass
    raise RuntimeError(
        "No Whisper backend installed. Run `uv sync --extra mlx` (Apple Silicon) "
        "or `uv sync --extra whisper` (cross-platform), or pass a .txt/.srt/.vtt transcript."
    )


def _transcribe_mlx(path: Path, model: str, language: str | None) -> list[Segment]:
    import mlx_whisper

    repo = model if "/" in model else f"mlx-community/whisper-{model}-mlx"
    kwargs: dict[str, object] = {"path_or_hf_repo": repo}
    if language:
        kwargs["language"] = language
    result = mlx_whisper.transcribe(str(path), **kwargs)
    return [
        Segment(
            start=float(seg.get("start", 0.0)),
            end=float(seg.get("end", 0.0)),
            text=str(seg.get("text", "")).strip(),
        )
        for seg in result.get("segments", [])
        if str(seg.get("text", "")).strip()
    ]


def _transcribe_faster_whisper(
    path: Path, model: str, language: str | None
) -> list[Segment]:
    from faster_whisper import WhisperModel

    whisper = WhisperModel(model, device="auto", compute_type="int8")
    segments, _ = whisper.transcribe(str(path), language=language, vad_filter=True)
    return [
        Segment(start=float(seg.start), end=float(seg.end), text=seg.text.strip())
        for seg in segments
        if seg.text.strip()
    ]


def transcribe_file(
    path: Path,
    backend: str = "auto",
    model: str = "small",
    language: str | None = None,
) -> list[Segment]:
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return load_text_transcript(path)

    chosen = _resolve_backend(backend)
    if chosen == "mlx":
        return _transcribe_mlx(path, model, language)
    if chosen == "faster-whisper":
        return _transcribe_faster_whisper(path, model, language)
    raise ValueError(f"Unsupported backend: {chosen!r}")
