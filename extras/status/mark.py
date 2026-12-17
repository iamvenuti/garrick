#!/usr/bin/env python3
"""mark.py: Garrick's mark (0.98.0, P7i): the drawing Explore's page and the app's icon carry. `make-app.sh` takes the app's icon from
`app_icon()` here. Until 0.98.0 it was `status.py`'s, and building the app loaded the page builder for it. Standard library only.
"""

from __future__ import annotations

import html
import urllib.parse

E = html.escape


# Garrick's mark: a cabinet of three compartments behind walls, a narrow spine
# on the left, the open one in blue and a closed one beneath. The blue is one
# colour tuned for each ground: BRAND on light, the lighter BRAND_ON_DARK on
# dark, where BRAND falls to 3.4 to 1. The small cut, for 32 pixels and below,
# is drawn on the 16-pixel grid so its walls stay a pixel wide in the tab.
BRAND = "#3D73E0"
BRAND_ON_DARK = "#8EB1F5"
MARK_INK = "#1E2833"
MARK_INK_ON_DARK = "#F5F0E6"
_MARK = {
    True: ("M22.75 6V58H8.5C7.12 58 6 56.88 6 55.5V8.5C6 7.12 7.12 6 8.5 6ZM26.75 32H58V55.5C58 56.88 56.88 58 55.5 58H26.75Z",
           "M26.75 6H55.5C56.88 6 58 7.12 58 8.5V28H26.75Z"),
    False: ("M24 4V60H6C4.9 60 4 59.1 4 58V6C4 4.9 4.9 4 6 4ZM28 32H60V58C60 59.1 59.1 60 58 60H28Z",
            "M28 4H58C59.1 4 60 4.9 60 6V28H28Z"),
}


def mark(full: bool = True, attrs: str = "", image: bool = False) -> str:
    """The mark as SVG: the full one, or the small cut. Inside the page its
    colours follow the page's theme through CSS; an SVG used as an image needs
    its namespace and follows the browser's own light or dark setting."""
    ink, blue = _MARK[full]
    if image:
        style = ("<style>.mi{fill:%s}.mb{fill:%s}@media (prefers-color-scheme:dark){.mi{fill:%s}.mb{fill:%s}}</style>"
                 % (MARK_INK, BRAND, MARK_INK_ON_DARK, BRAND_ON_DARK))
        return ('<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">%s<path class="mi" d="%s"/><path class="mb" d="%s"/></svg>'
                % (style, ink, blue))
    return ('<svg viewBox="0 0 64 64"%s><path class="mi" fill="%s" d="%s"/><path class="mb" fill="%s" d="%s"/></svg>'
            % (attrs, MARK_INK, ink, BRAND, blue))


def app_icon() -> str:
    """The Mac app's icon at 1024 pixels: the mark in its dark colours on a navy
    tile, on the macOS icon grid (an 824-unit rounded square, centred), with
    the mark at three fifths of the tile. Plain fills, so any rasteriser draws it."""
    ink, blue = _MARK[True]
    k = 0.6 * 824 / 52
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">'
            '<rect x="100" y="100" width="824" height="824" rx="185.4" fill="%s"/>'
            '<g transform="translate(%.2f %.2f) scale(%.4f)"><path fill="%s" d="%s"/><path fill="%s" d="%s"/></g></svg>'
            % (MARK_INK, 512 - 32 * k, 512 - 32 * k, k, MARK_INK_ON_DARK, ink, BRAND_ON_DARK, blue))


def favicon() -> str:
    """The tab icon, carried in the page as a data URI: nothing is fetched."""
    return '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%s">' % urllib.parse.quote(mark(full=False, image=True), safe="")
