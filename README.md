# transcribe-agent

Lightweight, local-first meeting note agent inspired by **tl;dv** — records or ingests meeting audio/transcripts, transcribes locally with Whisper, generates structured summaries via Ollama (or any OpenAI-compatible API), and sends notes directly to **Google Drive** (`mfalfath25.com`).

> **Should you use this or a ready-made free app?**
> - If you want a **polished desktop UI with zero setup**, install **[Meetily](https://github.com/Zackriya-Solutions/meetily)** (`brew tap zackriya-solutions/meetily && brew install --cask meetily`) — MIT open source, ~31k★, runs 100% locally on Mac with no meeting bot joining your call.
> - If you want a **cloud bot that auto-joins Google Meet for free**, **Fathom**'s free tier is stronger than tl;dv's free tier (tl;dv caps full AI notes at 10 meetings lifetime and expires recordings after 3 months).
> - Use **`transcribe-agent`** when you want a tiny, hackable local pipeline that outputs clean Markdown or **Google Docs straight into your personal Google Drive** with no subscriptions or Docker required.

## Requirements

- Python 3.10+ and [`uv`](https://docs.astral.sh/uv/)
- `ffmpeg` (`brew install ffmpeg`) — needed only for `record` / `devices`
- Optional for Google Meet system audio on macOS: [BlackHole 2ch](https://existential.audio/blackhole/) + a macOS Multi-Output/Aggregate Device (Audio MIDI Setup)
- Optional local LLM: [Ollama](https://ollama.com/) (`ollama pull llama3.2`)

## Install

```bash
# Apple Silicon Mac (fastest local transcription via MLX)
uv sync --extra mlx --extra gdrive

# Cross-platform CPU/GPU (faster-whisper)
uv sync --extra whisper --extra gdrive

# Tests only
uv sync --extra dev
```

Copy `.env.example` to `.env` if you want defaults saved.

## Usage

### 1. List macOS audio devices
```bash
uv run transcribe-agent devices
```

### 2. Record a call and auto-process when done (`Ctrl+C` to stop)
```bash
uv run transcribe-agent record --device 0 --title "Product Sync" --process
```

### 3. Process an existing recording or transcript
Works on `.mp4`, `.mov`, `.m4a`, `.wav`, `.mp3`, `.webm`, and also `.txt`/`.srt`/`.vtt` exports:
```bash
# Local Whisper + Ollama summary -> ./notes/<timestamp>-product-sync.md
uv run transcribe-agent process ~/Downloads/meeting.mp4 --title "Product Sync"

# Skip LLM summary (transcript only)
uv run transcribe-agent process ~/Downloads/meeting.mp4 --no-summary

# Summarize an existing Google Meet / tl;dv / Fathom transcript export
uv run transcribe-agent process ~/Downloads/captions.vtt --title "Weekly Standup"
```

### 4. Send notes to Google Drive

**Option A — Google Drive for Desktop (simplest, no OAuth):**
```bash
uv run transcribe-agent process meeting.m4a \
  --gdrive-local-dir "~/Library/CloudStorage/GoogleDrive-you@mfalfath25.com/My Drive/Meeting Notes"
```

**Option B — Google Drive API (creates an editable Google Doc):**
1. Create a Desktop App OAuth client in Google Cloud Console and enable the **Google Drive API**.
2. Save the downloaded JSON as `credentials.json` (gitignored).
3. Run:
   ```bash
   uv run transcribe-agent process meeting.m4a \
     --gdrive-upload \
     --gdrive-folder-id "<your-folder-id>"
   ```
   Pass `--as-markdown` to keep it as a `.md` file instead of converting to a Google Doc.

## Output Format

Each note is saved as Markdown with:
- Metadata (date, source file)
- `## Summary`
- `## Key Decisions`
- `## Action Items`
- `## Topics & Timestamps`
- `## Full Transcript` with `[MM:SS]` / `[HH:MM:SS]` timestamps

## Privacy & Consent

Uses the least-privilege `drive.file` OAuth scope (only touches files it creates). Always inform meeting participants before recording.

## Development

```bash
uv run --extra dev pytest
```
