from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def slugify(title: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", title.strip().lower()).strip("-")
    return cleaned or "meeting"


def format_transcript(segments: list[Segment]) -> str:
    lines = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        lines.append(f"- **[{format_timestamp(seg.start)}]** {text}")
    return "\n".join(lines)


def render_markdown(
    title: str,
    segments: list[Segment],
    summary: str | None,
    source: str,
    recorded_at: datetime | None = None,
) -> str:
    ts = (recorded_at or datetime.now(timezone.utc)).astimezone()
    date_str = ts.strftime("%Y-%m-%d %H:%M %Z").strip()
    transcript_md = format_transcript(segments) or "_No speech detected._"

    parts = [
        f"# {title}",
        "",
        f"- **Date:** {date_str}",
        f"- **Source:** `{source}`",
        "",
    ]
    if summary and summary.strip():
        parts.extend([summary.strip(), ""])
    parts.extend(["## Full Transcript", "", transcript_md, ""])
    return "\n".join(parts)
