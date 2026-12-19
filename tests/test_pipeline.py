from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from transcribe_agent.cli import main
from transcribe_agent.gdrive import export_to_local_dir, upload_to_gdrive_api
from transcribe_agent.notes import Segment, format_timestamp, render_markdown, slugify
from transcribe_agent.summarize import summarize_transcript
from transcribe_agent.transcribe import load_text_transcript


def test_format_timestamp_and_slugify() -> None:
    assert format_timestamp(0) == "00:00"
    assert format_timestamp(125.9) == "02:05"
    assert format_timestamp(3723) == "01:02:03"
    assert slugify("Q4 Product Sync: Mobile!") == "q4-product-sync-mobile"
    assert slugify("   ") == "meeting"


def test_load_vtt_and_srt_transcripts(tmp_path: Path) -> None:
    vtt = tmp_path / "call.vtt"
    vtt.write_text(
        "WEBVTT\n\n00:00:01.000 --> 00:00:04.500\nHello team\n\n"
        "00:01:05.000 --> 00:01:08.000\nShip it Friday\n",
        encoding="utf-8",
    )
    segs = load_text_transcript(vtt)
    assert len(segs) == 2
    assert segs[0] == Segment(start=1.0, end=4.5, text="Hello team")
    assert segs[1].text == "Ship it Friday"

    srt = tmp_path / "call.srt"
    srt.write_text(
        "1\n00:00:10,250 --> 00:00:12,750\nAgreed on scope.\n",
        encoding="utf-8",
    )
    assert load_text_transcript(srt) == [
        Segment(start=10.25, end=12.75, text="Agreed on scope.")
    ]


def test_render_markdown_includes_summary_and_transcript() -> None:
    md = render_markdown(
        title="Weekly Sync",
        segments=[Segment(start=65, end=70, text="Let's ship v1.")],
        summary="## Summary\nShort recap.",
        source="weekly.mp4",
        recorded_at=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
    )
    assert "# Weekly Sync" in md
    assert "## Summary\nShort recap." in md
    assert "## Full Transcript" in md
    assert "- **[01:05]** Let's ship v1." in md


def test_summarize_transcript_posts_openai_compatible_request() -> None:
    fake_resp = MagicMock()
    fake_resp.read.return_value = json.dumps(
        {"choices": [{"message": {"content": "## Summary\nDone."}}]}
    ).encode("utf-8")
    fake_resp.__enter__.return_value = fake_resp

    with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
        result = summarize_transcript(
            transcript_text="- **[00:01]** Hi",
            title="Test",
            base_url="http://localhost:11434/v1/",
            model="llama3.2",
            api_key="ollama",
        )
    assert result == "## Summary\nDone."
    req = mock_open.call_args[0][0]
    assert req.full_url == "http://localhost:11434/v1/chat/completions"
    assert req.get_header("Authorization") == "Bearer ollama"


def test_export_to_local_dir_and_drive_api_mock(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("# Hello", encoding="utf-8")
    gdrive_dir = tmp_path / "gdrive"

    copied = export_to_local_dir(note, gdrive_dir)
    assert copied.read_text(encoding="utf-8") == "# Hello"

    mock_service = MagicMock()
    mock_service.files.return_value.create.return_value.execute.return_value = {
        "id": "abc123",
        "name": "note",
        "webViewLink": "https://docs.google.com/document/d/abc123",
    }
    res = upload_to_gdrive_api(
        note_path=note,
        credentials_path=tmp_path / "credentials.json",
        token_path=tmp_path / "token.json",
        folder_id="folder-99",
        as_google_doc=True,
        service=mock_service,
    )
    assert res["id"] == "abc123"
    create_kwargs = mock_service.files.return_value.create.call_args.kwargs
    assert create_kwargs["body"]["mimeType"] == "application/vnd.google-apps.document"
    assert create_kwargs["body"]["parents"] == ["folder-99"]


def test_cli_process_text_transcript_end_to_end(tmp_path: Path) -> None:
    transcript = tmp_path / "standup.txt"
    transcript.write_text("Shipped auth fix.\nNext: onboarding.\n", encoding="utf-8")
    out_dir = tmp_path / "notes"
    gdrive_dir = tmp_path / "drive"

    rc = main(
        [
            "process",
            str(transcript),
            "--title",
            "Daily Standup",
            "--no-summary",
            "--out-dir",
            str(out_dir),
            "--gdrive-local-dir",
            str(gdrive_dir),
        ]
    )
    assert rc == 0
    saved = list(out_dir.glob("*.md"))
    copied = list(gdrive_dir.glob("*.md"))
    assert len(saved) == 1
    assert len(copied) == 1
    assert "Shipped auth fix." in copied[0].read_text(encoding="utf-8")
