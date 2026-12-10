"""Assessment documents, streamed from the Unity Catalog volume with the Databricks credentials only.

The browser never receives a storage URL. Pages link to /documents/<assessment id>/view (PDF copy, shown inline)
and /documents/<assessment id>/download (original file). The Flask routes below look the id up in the
assessments table, build the volume path from its storage key and stream the bytes through the Databricks Files
API, authenticated as the service principal (DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET).

Volume layout: <UC_DOCUMENTS_ROOT>/<commune code>/<assessment id>/<file name>, which is exactly the
storage_path / storage_pdf_path key kept in the assessments table.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from urllib.parse import quote

import dash
from flask import Flask, Response, abort

from utils import constants as C
from utils.data_access import table

log = logging.getLogger(__name__)

MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
    "odt": "application/vnd.oasis.opendocument.text",
}
CHUNK = 1024 * 1024


@lru_cache(maxsize=1)
def _workspace():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(
        host=f"https://{C.DATABRICKS_SERVER_HOSTNAME}",
        client_id=C.DATABRICKS_CLIENT_ID,
        client_secret=C.DATABRICKS_CLIENT_SECRET,
        auth_type="oauth-m2m",
    )


def online() -> bool:
    return C.databricks_files_configured()


def _pdf_key(a: dict) -> str | None:
    return a.get("storage_pdf_path") or (a.get("storage_path") if a.get("format") == "pdf" else None)


def view_url(a: dict) -> str | None:
    """Link that opens the PDF copy in the browser, or None when the document is not online."""
    if not online() or not _pdf_key(a):
        return None
    return dash.get_relative_path(f"/documents/{a['id']}/view")


def download_url(a: dict) -> str | None:
    """Link that downloads the original file (pdf, docx, odt, doc), or None."""
    if not online() or not a.get("storage_path"):
        return None
    return dash.get_relative_path(f"/documents/{a['id']}/download")


def fmt_size(size: int | None) -> str:
    if not size:
        return ""
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{round(size / 1e3)} KB"


def _volume_path(key: str) -> str:
    parts = key.split("/")
    if key.startswith("/") or any(p in ("", ".", "..") for p in parts):
        abort(400)
    return f"{C.UC_DOCUMENTS_ROOT}/{key}"


def _content_disposition(kind: str, filename: str) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode() or "document"
    ascii_name = ascii_name.replace('"', "")
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _stream(key: str, mime: str, disposition: str) -> Response:
    try:
        resp = _workspace().files.download(_volume_path(key))
    except Exception as exc:  # noqa: BLE001
        log.warning("Document %s not served: %s", key, exc)
        status = 404 if "NOT_FOUND" in str(exc).upper() or "404" in str(exc) else 502
        abort(status)

    def generate():
        stream = resp.contents
        try:
            while True:
                chunk = stream.read(CHUNK)
                if not chunk:
                    break
                yield chunk
        finally:
            stream.close()

    headers = {"Content-Disposition": disposition, "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
    if getattr(resp, "content_length", None):
        headers["Content-Length"] = str(resp.content_length)
    return Response(generate(), mimetype=mime, headers=headers, direct_passthrough=True)


def _assessment(assessment_id: int) -> dict:
    a = next((x for x in table("assessments") if x["id"] == assessment_id), None)
    if a is None:
        abort(404)
    return a


def register_routes(server: Flask) -> None:
    @server.route("/documents/<int:assessment_id>/view")
    def document_view(assessment_id: int):
        if not online():
            abort(503)
        a = _assessment(assessment_id)
        key = _pdf_key(a)
        if not key:
            abort(404)
        name = key.rsplit("/", 1)[-1]
        return _stream(key, "application/pdf", _content_disposition("inline", name))

    @server.route("/documents/<int:assessment_id>/download")
    def document_download(assessment_id: int):
        if not online():
            abort(503)
        a = _assessment(assessment_id)
        key = a.get("storage_path")
        if not key:
            abort(404)
        return _stream(key, MIME.get(a.get("format", ""), "application/octet-stream"), _content_disposition("attachment", a["file_name"]))
