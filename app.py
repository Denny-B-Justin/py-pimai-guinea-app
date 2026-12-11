"""Guinea Climate Coverage (PAGL2 IA-climat pilot): Python Dash version of the Next.js application.

Pages are addressed with query parameters:
    /?page=home&lang=en                      map and summary
    /?page=communes&lang=en                  commune list (optional filters: prefecture, status, polygon, field, invest)
    /?page=commune&code=GN-BOK-BOF-07        one commune
    /?page=prefectures                       prefecture table
    /?page=prefecture&pcode=GN001001         one prefecture
    /?page=assessments                       assessment corpus
    /?page=climate&tab=observed&code=...     climate risk (LDT climate tables): overview, observed, projections, screening, methods
    /?page=data                              data and method
    /?page=release-notes                     release notes
`lang` is en or fr; without it the browser's Accept-Language header decides (English by default).

Server routes: /api/coverage, /api/evidence, /downloads/<file>, /documents/<assessment id>/view|download.
"""

from __future__ import annotations

import logging
from urllib.parse import parse_qs

import flask
from dash import Dash, Input, Output, clientside_callback, dcc, html

from pages import assessments, climate, commune, communes, data_method, home, not_found, prefecture, prefectures, release_notes
from utils import constants as C
from utils.components import footer, header
from utils.i18n import get_dictionary, has_locale, locale_from_accept_language
from utils.routes import register_routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

PAGES = {
    C.PAGE_HOME: home,
    C.PAGE_COMMUNES: communes,
    C.PAGE_COMMUNE: commune,
    C.PAGE_PREFECTURES: prefectures,
    C.PAGE_PREFECTURE: prefecture,
    C.PAGE_ASSESSMENTS: assessments,
    C.PAGE_CLIMATE: climate,
    C.PAGE_DATA: data_method,
    C.PAGE_RELEASES: release_notes,
}

app = Dash(
    __name__,
    title=get_dictionary("en")["meta"]["title"],
    update_title=None,
    suppress_callback_exceptions=True,
    use_pages=False,
    meta_tags=[
        {"name": "viewport", "content": "width=device-width, initial-scale=1"},
        {"name": "description", "content": get_dictionary("en")["meta"]["description"]},
    ],
)
server = app.server  # WSGI entry point for Posit Connect / gunicorn
register_routes(server)

app.index_string = """<!DOCTYPE html>
<html lang="en">
<head>
{%metas%}
<title>{%title%}</title>
{%favicon%}
{%css%}
</head>
<body>
{%app_entry%}
<footer>
{%config%}
{%scripts%}
{%renderer%}
</footer>
</body>
</html>"""

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        dcc.Store(id="page-meta"),
        dcc.Store(id="page-meta-sink"),
        html.Div(id="page-shell", className="app-shell"),
    ]
)


@server.before_request
def default_page():
    """The site's entry point is /?page=home: add the page and language parameters when they are missing."""
    if flask.request.method == "GET" and flask.request.path == "/" and "page" not in flask.request.args:
        lang = flask.request.args.get("lang")
        if not has_locale(lang):
            lang = locale_from_accept_language(flask.request.headers.get("Accept-Language"))
        return flask.redirect(f"?page={C.PAGE_HOME}&lang={lang}", code=302)
    return None


def _params(search: str | None) -> dict:
    return {k: v[0] for k, v in parse_qs((search or "").lstrip("?")).items() if v}


@app.callback(Output("page-shell", "children"), Output("page-meta", "data"), Input("url", "search"))
def render_page(search):
    params = _params(search)
    locale = params.get("lang")
    if not has_locale(locale):
        locale = locale_from_accept_language(flask.request.headers.get("Accept-Language"))
    page = params.get("page") or C.PAGE_HOME
    query = {**params, "page": page, "lang": locale}

    module = PAGES.get(page)
    body = module.layout(locale, params) if module else None
    if body is None:
        module, body = not_found, not_found.layout(locale, params)

    meta = get_dictionary(locale)["meta"]
    page_title = module.title(locale, params)
    full_title = meta["title"] if module is home or not page_title else meta["template"].replace("%s", page_title)
    shell = [header(locale, query), html.Main(body, className="site-main"), footer(locale)]
    return shell, {"title": full_title, "lang": locale}


clientside_callback(
    """
    function(meta) {
        if (meta) {
            document.title = meta.title;
            document.documentElement.lang = meta.lang;
        }
        window.scrollTo(0, 0);
        document.querySelectorAll('details.lang-switcher[open]').forEach(function (d) { d.removeAttribute('open'); });
        return window.dash_clientside.no_update;
    }
    """,
    Output("page-meta-sink", "data"),
    Input("page-meta", "data"),
)


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
