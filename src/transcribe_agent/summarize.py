from __future__ import annotations

import json
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "You are an executive meeting assistant. Produce concise, accurate Markdown notes "
    "from the timestamped transcript using exactly these sections:\n"
    "## Summary\n"
    "## Key Decisions\n"
    "## Action Items\n"
    "## Topics & Timestamps\n"
    "Never invent facts, owners, or deadlines not present in the transcript."
)


def summarize_transcript(
    transcript_text: str,
    title: str,
    base_url: str = "http://localhost:11434/v1",
    model: str = "llama3.2",
    api_key: str = "ollama",
    timeout: int = 120,
) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Meeting title: {title}\n\nTranscript:\n{transcript_text}",
            },
        ],
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"LLM request failed ({url}): {exc}. "
            "Start Ollama locally or set LLM_BASE_URL/LLM_API_KEY, or pass --no-summary."
        ) from exc

    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected LLM response shape: {data!r}") from exc
