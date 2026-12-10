"""Unknown page, commune or prefecture (src/app/[locale]/not-found.tsx)."""

from __future__ import annotations

from dash import dcc, html

from utils import constants as C
from utils.i18n import page_href


def title(locale: str, params: dict) -> str:
    return "Page not found · Page introuvable"


def layout(locale: str, params: dict):
    return html.Div(
        [
            html.H1("Page not found · Page introuvable", className="nf-title"),
            html.P("This commune, prefecture or page does not exist. · Cette commune, préfecture ou page n'existe pas.", className="muted mt-2"),
            html.Div(
                [
                    dcc.Link("Back to the map", href=page_href("en", C.PAGE_HOME), className="btn btn-primary"),
                    dcc.Link("Retour à la carte", href=page_href("fr", C.PAGE_HOME), className="btn btn-ghost"),
                ],
                className="nf-actions",
            ),
        ],
        className="container-3xl not-found",
    )
