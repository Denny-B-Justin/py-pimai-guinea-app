"""Server routes: JSON API (src/app/api/*) and static downloads (public/data/*)."""

from __future__ import annotations

import json

from flask import Flask, Response, abort, send_file

from utils import constants as C
from utils.coverage import commune_coverage, prefecture_coverage
from utils.data_access import table
from utils.documents import register_routes as register_document_routes

CACHE = "public, s-maxage=3600, stale-while-revalidate=86400"


def _json(payload: dict) -> Response:
    return Response(json.dumps(payload, ensure_ascii=False), mimetype="application/json", headers={"Cache-Control": CACHE})


def register_routes(server: Flask) -> None:
    register_document_routes(server)

    @server.route("/api/coverage")
    def api_coverage():
        return _json(
            {
                "communes": commune_coverage(),
                "prefectures": prefecture_coverage(),
                "source": "PAGL2 IA-climat data room, November 2025 master set",
            }
        )

    @server.route("/api/evidence")
    def api_evidence():
        return _json(
            {
                "evidence": table("assessment_evidence"),
                "events": table("hazard_events"),
                "questions": table("second_round_questions"),
                "note": "Text-based measures of how well each participatory report documents its evidence. They describe the written record, not the community process; reports held mostly as photographs are understated.",
            }
        )

    @server.route("/downloads/<path:name>")
    def downloads(name: str):
        path = C.DOWNLOADABLE_FILES.get(name)
        if path is None or not path.exists():
            abort(404)
        mime = "application/geo+json" if name.endswith(".geojson") else None
        return send_file(path, mimetype=mime, as_attachment=name.endswith(".xlsx"), download_name=name, max_age=3600)
