from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

# Least-privilege scope: only creates/manages files opened or created by this app.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def export_to_local_dir(note_path: Path, local_dir: Path) -> Path:
    if not note_path.is_file():
        raise FileNotFoundError(f"Note file not found: {note_path}")
    target_dir = local_dir.expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / note_path.name
    shutil.copy2(note_path, dest)
    return dest


def _get_drive_service(credentials_path: Path, token_path: Path) -> Any:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Google Drive dependencies missing. Run `uv sync --extra gdrive`."
        ) from exc

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not credentials_path.is_file():
                raise FileNotFoundError(
                    f"Missing OAuth client file: {credentials_path}. "
                    "Download Desktop App OAuth credentials from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(credentials_path), SCOPES
            )
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("drive", "v3", credentials=creds)


def upload_to_gdrive_api(
    note_path: Path,
    credentials_path: Path,
    token_path: Path,
    folder_id: str | None = None,
    as_google_doc: bool = True,
    service: Any | None = None,
) -> dict[str, Any]:
    if not note_path.is_file():
        raise FileNotFoundError(f"Note file not found: {note_path}")
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        if service is None:
            raise RuntimeError(
                "Google Drive dependencies missing. Run `uv sync --extra gdrive`."
            ) from exc
        MediaFileUpload = None  # type: ignore[assignment]

    drive = service or _get_drive_service(credentials_path, token_path)
    metadata: dict[str, Any] = {
        "name": note_path.stem if as_google_doc else note_path.name,
    }
    if as_google_doc:
        metadata["mimeType"] = "application/vnd.google-apps.document"
    if folder_id:
        metadata["parents"] = [folder_id]

    media = (
        MediaFileUpload(str(note_path), mimetype="text/plain", resumable=False)
        if MediaFileUpload is not None
        else str(note_path)
    )
    return (
        drive.files()
        .create(body=metadata, media_body=media, fields="id,name,webViewLink")
        .execute()
    )
