#!/usr/bin/env python3
"""explore_page.py: Explore's own page, drawn (0.98.0, P7i): its graph card, its HTML, its styles and its script.

`explore.py` writes `System/generated/explore.html` from `explore_page()` and `graph_cards()` here. Until 0.98.0 they were `status.py`'s,
and Explore's writer loaded the whole page builder to draw its page. Explore keeps its page: its styles (`CSS`, `LOOK_CSS`,
`NOTE_CSS`, `EXPLORE_CSS`) and its scripts (`PANEL_JS`, `NOTE_JS`, `GRAPH_JS`, `EXPLORE_JS`) moved here whole. The notes, threads
and launchers it draws are read by `status_reads.py`. Reads only; the page is written by `explore.py`.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import fcntl
except ImportError:       # no file locks here: files are still renamed whole
    fcntl = None

sys.dont_write_bytecode = True


def _beside(name: str):
    """A module beside this file, loaded once for this folder. The module that loads this one may hand its own copy in first (status.py
    does, `_GIVEN`), so one load of the extra shares one copy of each reader and of what it keeps."""
    given = globals().get("_GIVEN") or {}
    if name in given:
        return given[name]
    here = Path(__file__).resolve().parent
    key = "garrick_beside_%s_%s" % (name, hashlib.sha1(str(here).encode("utf-8")).hexdigest()[:12])
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(here / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def _take(mod) -> None:
    """Every name of `mod` as a name of this module, so the code moved here from status.py reads as it did there."""
    globals().update({k: v for k, v in vars(mod).items() if not k.startswith("__") and k not in ("_beside", "_take", "_GIVEN")})


if not globals().get("_INCLUDED"):        # status.py runs this file in its own namespace, where these names already are
    _take(_beside("status_reads"))
    _take(_beside("mark"))


CHEV = '<svg class="chev" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5L10.5 8 6 12.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'


# The icons a zone can take: a fixed set, so each stays legible at label size.
# Drawn as the page's other icons are, a 16-unit square in one stroke of the
# text's own colour, so an icon takes its zone's colour with the name.
ZONE_ICONS = {
    "briefcase": '<rect x="2.5" y="5" width="11" height="8.5" rx="1.5"/><path d="M6 5V3.8c0-.5.4-.8.8-.8h2.4c.5 0 .8.3.8.8V5M2.5 9h11"/>',
    "house": '<path d="M2.5 7.5L8 3l5.5 4.5M4 6.5V13h8V6.5M6.7 13V9.8h2.6V13"/>',
    "flask": '<path d="M6 2.5h4M6.8 2.5v4.2l-3.5 5.8c-.4.7.1 1.5.9 1.5h7.6c.8 0 1.3-.8.9-1.5L9.2 6.7V2.5M4.6 10.5h6.8"/>',
    "rocket": '<path d="M8 1.8c2.1 1.5 3.1 3.8 2.9 6.7L9.6 11H6.4L5.1 8.5C4.9 5.6 5.9 3.3 8 1.8zM5.1 8.5l-1.6 2.2.4 2 2.5-1.7M10.9 8.5l1.6 2.2-.4 2-2.5-1.7M7 13.4l1 1.3 1-1.3"/>'
              '<circle cx="8" cy="6.3" r="1.1"/>',
    "book": '<path d="M8 4.5C6.8 3.6 5 3.2 2.5 3.3v9.2c2.5-.1 4.3.3 5.5 1.2 1.2-.9 3-1.3 5.5-1.2V3.3C11 3.2 9.2 3.6 8 4.5zM8 4.5v9.2"/>',
    "globe": '<circle cx="8" cy="8" r="5.5"/><path d="M2.5 8h11M8 2.5C6.4 4.1 5.6 5.9 5.6 8s.8 3.9 2.4 5.5c1.6-1.6 2.4-3.4 2.4-5.5S9.6 4.1 8 2.5z"/>',
    "heart": '<path d="M8 13.5S2.5 10.2 2.5 6.3c0-1.7 1.3-3 2.9-3 1.1 0 2 .6 2.6 1.5.6-.9 1.5-1.5 2.6-1.5 1.6 0 2.9 1.3 2.9 3 0 3.9-5.5 7.2-5.5 7.2z"/>',
    "star": '<path d="M8 2.3l1.75 3.6 3.95.55-2.86 2.78.68 3.94L8 11.3l-3.52 1.87.68-3.94L2.3 6.45l3.95-.55z"/>',
    "leaf": '<path d="M13.5 2.5C7 2.5 3 5.5 3 10c0 2.4 1.6 4 4 4 4.5 0 6.5-4.5 6.5-11.5zM2.5 13.5C5.5 10.5 8 8 11 5.5"/>',
    "wrench": '<path d="M10.6 2.6a3.2 3.2 0 0 0-3.9 4.2l-3.9 3.8a1.5 1.5 0 0 0 2.1 2.1l3.9-3.9a3.2 3.2 0 0 0 4.2-3.9l-1.9 1.9-1.6-.5-.5-1.6z"/>',
    "chart": '<path d="M2.5 2.5v11h11M5.5 11V8.5M8.5 11V5.5M11.5 11V7.5"/>',
    "shield": '<path d="M8 2l5 2v3.8c0 3-2.1 5.4-5 6.2-2.9-.8-5-3.2-5-6.2V4z"/>',
}


def zone_icon(name: str) -> str:
    """A zone's icon, drawn inline in its text's colour; "" for none."""
    body = ZONE_ICONS.get(name)
    if not body:
        return ""
    return ('<svg class="zi" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" '
            'stroke-linecap="round" stroke-linejoin="round">%s</svg>' % body)


def zone_class(zone: str, styles: Dict[str, dict]) -> str:
    """The classes that put a zone's colour on a label's text, with a space in front; "" for none."""
    colour = styles.get(zone, {}).get("color")
    return " zc zc-%s" % colour.lower() if colour else ""


def zone_attr(zone: str, styles: Dict[str, dict]) -> str:
    """zone_class() as a class attribute, for a label with no class of its own; "" for none."""
    c = zone_class(zone, styles)
    return ' class="%s"' % c.strip() if c else ""


def zone_name(zone: str, styles: Dict[str, dict]) -> str:
    """A zone's name as a label shows it: its icon, if it has one, then the name."""
    return zone_icon(styles.get(zone, {}).get("icon", "")) + E(zone)


def zone_css() -> str:
    """Each colour's ink as a variable for each theme, set as the page sets its
    own, and the rule that puts it on a label. Two classes and the root, so a
    zone's colour holds over a button's own, selected or hovered."""
    light = ";".join("--zc-%s:%s" % (k.lower(), on) for k, (on, _) in ZONE_COLOURS.items())
    dark = ";".join("--zc-%s:%s" % (k.lower(), on) for k, (_, on) in ZONE_COLOURS.items())
    rules = "".join(":root .zc.zc-%s{color:var(--zc-%s)}" % (k.lower(), k.lower()) for k in ZONE_COLOURS)
    return ('\n:root{%s}\n@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){%s}}\n'
            ':root[data-theme="dark"]{%s}\n%s\n'
            '.zi{width:1.15em;height:1.15em;flex:none;vertical-align:-.2em;margin-right:.4em}.seg button .zi{margin-right:0}\n'
            '.gzw{position:relative;display:inline-flex;align-items:center}.gzw .gzi{position:absolute;left:9px;display:flex;pointer-events:none}\n'
            '.gzw .gzi .zi{margin:0}.gzw.hasi .gzsel{padding-left:27px}\n'
            '.zrow,.gkrow{display:flex;align-items:center;gap:8px;padding:3px 0}.zrow .zprev,.gkrow .zprev{flex:1;min-width:0;font-size:var(--fs-meta);font-weight:560;'
            'overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gkrow .zprev .zsw{display:inline-block;vertical-align:-.15em;margin-right:.5em}\n'
            '.zpick{position:relative}.zbtn{display:inline-flex;align-items:center;gap:6px;min-width:112px;font:inherit;font-size:var(--fs-meta);'
            'color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:4px 9px;cursor:pointer}'
            '.zbtn .zi{margin:0}.zbtn:focus-visible,.zcell:focus-visible{outline:2px solid var(--accent,#2D6CDF);outline-offset:1px}\n'
            '.zsw{display:inline-block;width:14px;height:14px;border-radius:50%%;flex:none}'
            '.znone{display:inline-block;width:14px;height:14px;border-radius:50%%;border:1.5px dashed var(--muted);box-sizing:border-box;flex:none}\n'
            '.zpop{position:absolute;right:0;top:calc(100%% + 4px);z-index:5;display:grid;gap:4px;padding:8px;background:var(--surface);'
            'border:1px solid var(--line);border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.18)}.zpop[hidden]{display:none}'
            '.zp-col{grid-template-columns:repeat(6,26px)}.zp-ico{grid-template-columns:repeat(5,30px)}\n'
            '.zcell{display:flex;align-items:center;justify-content:center;height:26px;padding:0;border:1px solid transparent;'
            'border-radius:7px;background:none;color:var(--ink);cursor:pointer}.zp-ico .zcell{height:30px}.zp-ico .zcell .zi{margin:0;width:16px;height:16px}'
            '.zcell:hover{background:var(--line)}.zcell.on{border-color:var(--ink)}\n' % (light, dark, dark, rules))


def script_json(data) -> str:
    """JSON safe inside a <script> element: with <, > and & written as escapes,
    no title can close the element or open a comment in it."""
    return (json.dumps(data, separators=(",", ":"), ensure_ascii=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


GRIP = ('<svg viewBox="0 0 16 16" aria-hidden="true"><g fill="currentColor"><circle cx="6" cy="4" r="1.2"/><circle cx="10" cy="4" r="1.2"/>'
        '<circle cx="6" cy="8" r="1.2"/><circle cx="10" cy="8" r="1.2"/><circle cx="6" cy="12" r="1.2"/><circle cx="10" cy="12" r="1.2"/></g></svg>')
CLOSE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'


MOVE = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 5.5h9.5M10 3l2.5 2.5L10 8M13 10.5H3.5M6 8l-2.5 2.5L6 13" fill="none" '
        'stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def card(id_: str, title: str, meta: str, body: str, open_: bool = True, fixed: bool = False, chip: str = "") -> str:
    """A folding card. Unless fixed, its header has a grip to drag it elsewhere
    and a button to hide it; the browser remembers both."""
    tools = "" if fixed else ('<span class="tools"><span class="grip" draggable="true" title="Drag to move" aria-hidden="true">%s</span>'
                              '<button class="totab" type="button" title="Move to…" aria-label="Move %s to another tab" aria-haspopup="menu">%s</button>'
                              '<button class="hide" type="button" title="Hide this card" aria-label="Hide %s">%s</button></span>'
                              % (GRIP, E(title), MOVE, E(title), CLOSE))
    return ('<details class="card" id="%s"%s><summary class="head">%s<h2>%s</h2>%s<span class="meta">%s</span>%s</summary>'
            '<div class="body">%s</div></details>' % (id_, " open" if open_ else "", CHEV, E(title), chip, E(meta), tools, body))


CSS = r"""
:root{color-scheme:light;--fs-meta:13px;--fs-sub:14px;--fs-body:15px;--fs-h3:17px;--fs-h2:20px;--fs-h1:38px;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
--page:#f4f2ed;--side:#ecebe6;--surface:#fbfaf7;--raise:#fff;--sunk:#efede7;--ink:#16150f;--ink2:#45443f;--muted:#6b6963;
--line:rgba(22,21,15,.10);--line2:rgba(22,21,15,.18);--grid:#e4e1d9;--base:#b9b5aa;--accent:#2f5fc4;--accent-ink:#fff;--track:#d3ddf3;--wash:rgba(47,95,196,.09);
--good:#1d7a3a;--good-wash:rgba(29,122,58,.10);--warning:#9a5b00;--warning-wash:rgba(196,128,10,.13);--critical:#b42f2f;--critical-wash:rgba(180,47,47,.10);--none:#e6e3dc;
--shadow:0 1px 2px rgba(22,21,15,.05),0 4px 16px rgba(22,21,15,.04);--mark-ink:#1e2833;--mark-blue:#3d73e0}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--page:#0f0f0e;--side:#141413;--surface:#1a1a19;--raise:#222120;--sunk:#141413;
--ink:#f3f1ec;--ink2:#cfccc4;--muted:#a29f97;--line:rgba(255,255,255,.09);--line2:rgba(255,255,255,.16);--grid:#2c2c2a;--base:#44443f;--accent:#7ea3ee;--accent-ink:#0f0f0e;--track:#1f3568;--wash:rgba(126,163,238,.13);
--good:#6fcf8a;--good-wash:rgba(111,207,138,.12);--warning:#e8a93a;--warning-wash:rgba(232,169,58,.13);--critical:#f08a8a;--critical-wash:rgba(240,138,138,.12);--none:#2a2a28;--shadow:none;--mark-ink:#f5f0e6;--mark-blue:#8eb1f5}}
:root[data-theme="dark"]{color-scheme:dark;--page:#0f0f0e;--side:#141413;--surface:#1a1a19;--raise:#222120;--sunk:#141413;
--ink:#f3f1ec;--ink2:#cfccc4;--muted:#a29f97;--line:rgba(255,255,255,.09);--line2:rgba(255,255,255,.16);--grid:#2c2c2a;--base:#44443f;--accent:#7ea3ee;--accent-ink:#0f0f0e;--track:#1f3568;--wash:rgba(126,163,238,.13);
--good:#6fcf8a;--good-wash:rgba(111,207,138,.12);--warning:#e8a93a;--warning-wash:rgba(232,169,58,.13);--critical:#f08a8a;--critical-wash:rgba(240,138,138,.12);--none:#2a2a28;--shadow:none;--mark-ink:#f5f0e6;--mark-blue:#8eb1f5}
*{box-sizing:border-box}html{scroll-behavior:smooth}
button,input,select,textarea{font-family:inherit}
body{margin:0;background:var(--page);color:var(--ink);font:var(--fs-body)/1.55 var(--sans);-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:2px}
.app{min-height:100vh}
.mark .mi{fill:var(--mark-ink)}.mark .mb{fill:var(--mark-blue)}
.dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--none)}.dot.good{background:var(--good)}.dot.warning{background:var(--warning)}.dot.critical{background:var(--critical)}
.switch{display:flex;align-items:center;gap:8px;font-size:var(--fs-meta);color:var(--ink2);cursor:pointer}
.switch input{appearance:none;width:30px;height:18px;border-radius:9px;background:var(--base);position:relative;cursor:pointer;margin:0}
.switch input::after{content:"";position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#fff;transition:left .15s}
.switch input:checked{background:var(--accent)}.switch input:checked::after{left:14px}
main{padding:22px 30px 80px;min-width:0}
.stale{display:none;margin:0 0 16px;padding:10px 14px;border-radius:10px;background:var(--surface);border:1px solid var(--critical);font-weight:600}
a.go{color:inherit;text-decoration:none;cursor:pointer;display:block}a.go:hover{border-color:var(--base)}
.meter{height:6px;border-radius:3px;background:var(--track);overflow:hidden}.meter i{display:block;height:100%;border-radius:3px;background:var(--accent)}
.meter.warning i{background:var(--warning)}.meter.critical i{background:var(--critical)}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:16px;align-items:start}
.full{grid-column:span 12}.stack{grid-column:span 5;display:flex;flex-direction:column;gap:16px;min-width:0}.stack.left{grid-column:span 7}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);min-width:0;scroll-margin-top:80px}
summary{list-style:none;cursor:pointer}summary::-webkit-details-marker{display:none}
.head{display:flex;align-items:center;gap:10px;padding:14px 16px}.head h2{font:700 var(--fs-h3)/1.25 var(--sans);margin:0}
.head .meta{color:var(--muted);font-size:var(--fs-meta);margin-left:auto;text-align:right}
.chev{width:16px;height:16px;flex:none;color:var(--muted);transition:transform .15s}details[open]>summary .chev{transform:rotate(90deg)}
.body{padding:0 16px 16px}.muted{color:var(--muted)}.ink2{color:var(--ink2)}.num{font-variant-numeric:tabular-nums}
.row{display:grid;align-items:center;gap:12px;padding:8px 2px;border-top:1px solid var(--grid)}.rows>.row:first-child{border-top:0}
.jobs .row{grid-template-columns:18px minmax(160px,1fr) 180px 86px minmax(0,300px)}.jobs .row .status{min-width:0;overflow:hidden}.calls td:first-child{white-space:nowrap}.jobs .status .say{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jgroup h3{margin:12px 0 2px;font-size:var(--fs-meta);font-weight:600;color:var(--muted)}.jgroup:first-child h3{margin-top:0}.jgroup>h3+.row{border-top:0}
.jname{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;text-align:left}.jname:hover{color:var(--accent)}
.jobs .name small{overflow:hidden;text-overflow:ellipsis}.jobs .name small.about{color:var(--ink2)}
.jpanel{margin:0 0 8px 30px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--raise);font-size:var(--fs-meta)}
.jpanel p{margin:0 0 6px}.jpanel dl{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;margin:0}.jpanel dt{color:var(--muted)}.jpanel dd{margin:0}
.jpanel h4{margin:8px 0 2px;font-size:var(--fs-meta);font-weight:600;color:var(--muted)}.jpanel ul{margin:0;padding-left:18px}
.jpanel pre{margin:0;max-height:240px;overflow:auto;font:var(--fs-meta)/1.4 var(--sans);white-space:pre-wrap;overflow-wrap:anywhere}
.row>svg,.item>svg{width:16px;height:16px}
.name{font-weight:560;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.name small{display:block;font-weight:400;color:var(--muted);font-size:var(--fs-meta)}
.strip{display:flex;gap:2px}.strip i{width:11px;height:18px;border-radius:3px;background:var(--none);flex:none}
.strip i.good{background:var(--good)}.strip i.warning{background:var(--warning)}.strip i.critical{background:var(--critical)}.strip i:hover,.strip i:focus{outline:2px solid var(--ink)}
.status{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-meta);color:var(--ink2);white-space:nowrap}.status svg{width:14px;height:14px;flex:none}
.legend{display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;color:var(--muted);font-size:var(--fs-meta)}.legend>span{display:inline-flex;align-items:center;gap:6px}.legend>span>i{flex:none}
.legend i{width:10px;height:10px;border-radius:2px;background:var(--none)}.legend i.good{background:var(--good)}.legend i.warning{background:var(--warning)}.legend i.critical{background:var(--critical)}
.attn{display:flex;flex-direction:column;gap:6px}.attn a{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:10px;background:var(--raise);border:1px solid var(--line)}
.attn a:hover{text-decoration:none;border-color:var(--base)}.attn svg{width:16px;height:16px;flex:none}
.attn .adrift{display:flex;align-items:center;gap:6px}.attn .adrift>a{flex:1;min-width:0}.attn .adrift>.act{flex:none}
.zones{display:grid;grid-template-columns:minmax(0,1fr);max-width:760px}
/* Zones, projects and threads read as three levels (#619): a zone header is body text at weight 600 in the ink colour, its colour on its icon
   alone; a 1px rule sits above every zone but the first; a project's name starts 24px in and a thread's 22px further, its chevron in the zone's column. */
.zone>summary{display:flex;align-items:center;gap:8px;padding:7px 0;cursor:pointer}
.zone+.zone>summary{border-top:1px solid var(--line)}
.zone>summary h3{margin:0;display:flex;align-items:center;gap:8px;min-width:0;font-size:var(--fs-body);font-weight:600;letter-spacing:0;text-transform:none;color:var(--ink)}
.zone>summary .chev{width:14px;height:14px;flex:none;color:var(--muted)}.zone>summary .zic{display:inline-flex;flex:none}
.zone>summary .meta{margin-left:auto;font-size:var(--fs-meta);color:var(--muted);white-space:nowrap}.zone>summary .meta .late{color:var(--critical)}
/* the chevrons of a zone and of a project share one column; the names and the project's rule step in 24px, then a thread's 22px more */
.zone .tunit>.thread{position:relative;border-top:0}.zone .tunit>.thread::before{content:"";position:absolute;top:0;left:24px;right:0;border-top:1px solid var(--grid)}
.zone .tunit>.thread.proj>.t{display:flex;align-items:center}.zone .tunit>.thread.proj .pchev{margin-right:30px;flex:none}.zone .tunit>.thread.proj>.t>a{min-width:0}.zone .tunit>.thread:not(.proj)>.t{padding-left:46px}.zone .thread.sub{margin-left:68px}
.thread{display:grid;grid-template-columns:minmax(0,1fr) 70px 34px;align-items:center;gap:10px;padding:7px 0;border-top:1px solid var(--grid);font-size:var(--fs-body)}
.thread .t{min-width:0}.thread .t a{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.thread .t small{display:block;color:var(--muted);font-size:var(--fs-meta);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip{display:inline-flex;align-items:center;font-size:var(--fs-meta);padding:0 6px;border-radius:999px;border:1px solid var(--line);color:var(--ink2);margin-left:4px}
.fresh{height:6px;border-radius:3px;background:var(--grid);position:relative}.fresh i{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--good)}
.fresh.warning i{background:var(--warning)}.fresh.critical i{background:var(--critical)}.fresh.age i{background:var(--base)}
.group>summary{display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:8px;font-size:var(--fs-meta)}.group>summary:hover{background:var(--wash)}
.group>summary .counts{margin-left:auto;display:flex;gap:6px}
.group ul{list-style:none;margin:2px 0 8px;padding:0 0 0 32px}.group li{display:flex;gap:8px;padding:5px 0;color:var(--ink2);font-size:var(--fs-meta);border-top:1px solid var(--grid)}
.group li:first-child{border-top:0}.group li svg{width:14px;height:14px;flex:none;margin-top:2px}
.group li .cline{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}.group li .act{flex:none;align-self:flex-start;font-size:var(--fs-meta);padding:2px 8px}
.clean{display:flex;align-items:center;gap:8px;color:var(--ink2);padding:8px 2px}.clean svg{width:16px;height:16px}
.bullet{display:grid;grid-template-columns:110px minmax(0,1fr) 40px;align-items:center;gap:10px;font-size:var(--fs-meta);padding:5px 0}
.bar{position:relative;height:10px;background:var(--track);border-radius:3px}.bar i{position:absolute;left:0;top:0;bottom:0;background:var(--accent);border-radius:3px}
.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.item{display:flex;align-items:center;gap:9px;padding:8px 10px;border-radius:10px;background:var(--raise);border:1px solid var(--line);min-width:0}
.meters{display:flex;flex-direction:column;gap:12px}.meters .m{display:grid;grid-template-columns:1fr auto;gap:4px 10px;font-size:var(--fs-meta)}.meters .m .meter{grid-column:1/-1}
table{border-collapse:collapse;width:100%;font-size:var(--fs-meta)}th{text-align:left;color:var(--muted);font-weight:500;font-size:var(--fs-meta);padding:6px;border-bottom:1px solid var(--grid)}
td{padding:6px;border-bottom:1px solid var(--grid)}tr:last-child td{border-bottom:0}th.r,td.r{text-align:right;font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}
.thread{border-radius:6px;transition:background .1s}.thread:hover,.thread.on{background:var(--wash)}
.act{font:inherit;font-size:var(--fs-meta);font-weight:560;line-height:1;padding:5px 8px;border-radius:7px;border:1px solid var(--line);background:var(--raise);color:var(--ink2);white-space:nowrap;cursor:pointer}
.act:hover{color:var(--ink);border-color:var(--base)}.act.wide{display:block;width:100%;padding:8px;font-size:var(--fs-meta)}
.parked>summary{display:flex;align-items:center;gap:6px;padding:8px 0 4px;font-size:var(--fs-meta);color:var(--muted)}.parked>summary .n{margin-left:auto}
.parked .chev{width:13px;height:13px}.parked .thread{opacity:.8}
.thread.proj .rbtn{flex:none;margin-left:8px}
.pchev{box-sizing:border-box;width:16px;border:0;background:none;padding:0 3px 0 0;margin:0;cursor:pointer;color:var(--muted);line-height:0;vertical-align:-2px}
.pchev .chev{width:14px;height:14px}.pchev[aria-expanded="true"] .chev{transform:rotate(90deg)}
/* a project with no chevron keeps its room, so every name starts in one column */
.tunit>.thread:not(.proj)>.t{padding-left:16px}
/* the thread count has a column of its own before the bar, and goes where the bar goes in the Time and Cost views (.mu) */
.thread.proj{grid-template-columns:minmax(0,1fr) auto 70px 34px}.thread .cnt{text-align:right;white-space:nowrap;font-size:var(--fs-meta);color:var(--muted)}
@media (max-width:520px){.thread .cnt{white-space:normal;max-width:9em;line-height:1.3}}
.thread:not(.proj)>.t{display:flex;flex-wrap:wrap;align-items:center;column-gap:6px}.thread:not(.proj)>.t>a{flex:0 1 auto;min-width:0;max-width:none}
.thread:not(.proj)>.t>.live{flex:none}.thread:not(.proj)>.t>.tchips{flex:none;display:inline-flex;align-items:center;gap:4px}
.thread:not(.proj)>.t>small{flex:0 0 100%;min-width:0}.tchips .chip{margin:0}
.thread .t .subn{font-size:var(--fs-meta)}.thread.proj .t>a{display:inline}.thread.sub{padding-left:0;border-top:1px dashed var(--grid);font-size:var(--fs-sub)}.thread .num,.thread .chip,.thread .tchips,.thread .thr{font-size:var(--fs-meta)}
.gsum{margin:6px 0 0}
.onlybar{display:flex;justify-content:flex-end;margin:-4px 0 12px}
.phead{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;padding:6px 14px 0}.phead h4{margin:0;min-width:0}.gpop .phead{padding-right:34px}
/* the row card (#620): lines of muted text, Open in, then plain menu rows; the chip is the card's only bordered element */
.pl{padding:0 14px;margin-top:2px;color:var(--muted);font-size:var(--fs-meta)}.pl1{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:4px}.pl1 .chip{margin:0}
.psess .live{margin:0 6px 1px 0}
.popen{padding:0 10px;margin:10px 0 8px;align-items:center;gap:4px}.popen .act{border-color:transparent;background:transparent}
.plbl{display:none;color:var(--muted);font-size:var(--fs-meta);margin:0 6px 0 4px}.appicons .plbl{display:inline}
.pmenu{border-top:1px solid var(--grid);margin-top:4px;padding-top:4px}.psep{height:1px;background:var(--grid);margin:4px 0}
.pmi{display:flex;align-items:center;gap:10px;width:100%;border:0;border-radius:0;background:none;font:inherit;font-size:var(--fs-meta);color:var(--ink);padding:6px 14px;text-align:left;cursor:pointer}
.pmi:hover{background:var(--wash)}.pmi svg{width:15px;height:15px;flex:none;color:var(--muted)}.pmi.del,.pmi.del svg{color:var(--critical)}
.gzsel{font:inherit;font-size:var(--fs-meta);color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:5px 26px 5px 10px;
appearance:none;background-image:linear-gradient(45deg,transparent 50%,var(--muted) 50%),linear-gradient(135deg,var(--muted) 50%,transparent 50%);
background-position:calc(100% - 13px) 50%,calc(100% - 9px) 50%;background-size:4px 4px;background-repeat:no-repeat;cursor:pointer}
.tabs{display:flex;gap:2px;margin:0 0 18px;border-bottom:1px solid var(--line)}
.tabs button{border:0;background:none;font:inherit;font-size:var(--fs-sub);font-weight:560;color:var(--ink2);padding:8px 12px 9px;border-bottom:2px solid transparent;margin-bottom:-1px;cursor:pointer;display:inline-flex;gap:7px;align-items:center}
.tabs button:hover{color:var(--ink)}.tabs button.on{color:var(--ink);border-bottom-color:var(--accent)}
.tabs .n{font-size:var(--fs-meta);color:var(--muted);font-weight:500;font-variant-numeric:tabular-nums}
.tick{width:18px;height:18px;margin-top:1px;border-radius:5px;border:1.5px solid var(--base);background:var(--raise);cursor:pointer;padding:0;display:grid;place-items:center}
.tick:hover{border-color:var(--accent)}
.flagrow{display:grid;grid-template-columns:1fr auto;gap:2px 10px;padding:6px 0;border-top:1px solid var(--line);font-size:var(--fs-meta)}
.flagrow{cursor:help}.chip.on{color:var(--good);border-color:var(--good)}
#toast{position:fixed;left:50%;bottom:calc(22px + var(--work-h,0px));transform:translateX(-50%);background:var(--ink);color:var(--surface);font-size:var(--fs-meta);padding:9px 14px;border-radius:10px;opacity:0;transition:opacity .15s;pointer-events:none;z-index:10;max-width:90vw}
@media (hover:none){.head .tools{opacity:1}}
#tip{position:fixed;pointer-events:none;z-index:9;background:var(--ink);color:var(--surface);font-size:var(--fs-meta);padding:6px 9px;border-radius:7px;max-width:280px;opacity:0}
.only [data-ok="1"]{display:none}
.only .rows:not(:has([data-ok="0"]))::after,.only .zone:not(:has([data-ok="0"]))::after,.only .tiles:not(:has([data-ok="0"]))::after{content:"Nothing wrong here.";display:block;color:var(--muted);font-size:var(--fs-meta);padding:8px 2px}
.slot{display:flex;flex-direction:column;gap:16px;min-width:0}.slot.full{grid-column:span 12}.slot .card{grid-column:auto}
.slot:not(:has(>.card:not([hidden]):not(.nowait))){display:none}
/* one column takes the width when the other is empty, except while a card is dragged: then both show, side by side */
body:not(.dragging) .grid:not(:has(.stack.right>.card:not([hidden]):not(.nowait))) .stack.left,body:not(.dragging) .grid:not(:has(.stack.left>.card:not([hidden]):not(.nowait))) .stack.right{grid-column:span 12}
.stack .zones{grid-template-columns:1fr}[hidden]{display:none!important}
.head .tools{display:flex;gap:2px;align-items:center;opacity:0;transition:opacity .12s;margin-left:2px}
.head:hover .tools,.head:focus-within .tools{opacity:1}
.moveto{position:absolute;z-index:30;min-width:150px;background:var(--surface);border:1px solid var(--line);border-radius:10px;box-shadow:var(--shadow);padding:4px;display:flex;flex-direction:column}
.moveto button{font:inherit;font-size:var(--fs-meta);color:var(--ink);background:none;border:0;border-radius:6px;padding:6px 10px;text-align:left;cursor:pointer}.moveto button:hover{background:var(--wash)}
.unhide .dot.tr{display:inline-block;margin-left:6px;vertical-align:middle}
.grip,.hide,.totab{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:6px;color:var(--muted);border:0;background:none;padding:0;cursor:pointer}
.grip{cursor:grab}.grip:hover,.hide:hover,.totab:hover{background:var(--wash);color:var(--ink)}.grip svg,.hide svg,.totab svg{width:14px;height:14px}
.dragging .slot{display:flex!important;min-height:64px;border-radius:14px;outline:2px dashed var(--grid);outline-offset:4px}
.ph{border:2px dashed var(--accent);border-radius:14px;background:var(--wash);flex:none}.card.lifted{display:none}
.hint{font-size:var(--fs-meta);color:var(--muted);margin:0}
.changes .hint{margin:6px 0 2px}.paths{margin:0;padding-left:18px;font-size:var(--fs-meta)}.paths code{word-break:break-all}
.zt{display:flex;align-items:baseline;gap:8px;margin:8px 0 2px}.zt .act{margin-left:auto;align-self:center}a.act:hover{text-decoration:none}
.gwrap{position:relative;height:560px;border-radius:10px;background:var(--raise);border:1px solid var(--line);overflow:hidden}
.gwrap canvas{display:block;width:100%;height:100%;touch-action:none;cursor:grab}.gwrap canvas.drag{cursor:grabbing}.gwrap canvas.hot{cursor:pointer}
.gbar{position:absolute;left:10px;top:10px;right:10px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;pointer-events:none}
.gbar.gcorner{left:auto;top:auto;bottom:10px;justify-content:flex-end}.gbar>*{pointer-events:auto}
.gbar .gfind{font:inherit;font-size:var(--fs-meta);color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:5px 9px;width:150px;min-width:0}
.gbar button{border:0;background:none;color:var(--ink2);font:inherit;font-size:var(--fs-meta);padding:4px 9px;border-radius:6px;cursor:pointer}
.gbar button.on{background:var(--wash);color:var(--ink)}.gbar>button{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:5px 9px}
.gpop,.tcard{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:8px 0;box-shadow:0 6px 24px rgba(0,0,0,.14);font-size:var(--fs-meta)}
.gpop{position:absolute;right:10px;top:10px;width:264px;max-height:calc(100% - 20px);overflow:auto}
.tcard{position:fixed;left:0;top:0;width:264px;max-width:calc(100vw - 16px);z-index:9}
.gpop h4,.tcard h4{margin:0;font-size:var(--fs-sub);font-weight:640;overflow-wrap:anywhere}
.gpop .x{position:absolute;right:8px;top:6px;z-index:1;border:0;background:none;color:var(--muted);font-size:var(--fs-h3);line-height:1;cursor:pointer;padding:2px 4px}
.gacts{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 4px}.gacts a.act:hover{text-decoration:none}
.gacts.popen{gap:4px;margin:10px 0 8px}
/* the card's controls (#633): the state is a chip you press, beside the party's label; a finished thread's is a label too */
.ctl{display:inline-flex;align-items:center;gap:5px;border:1px solid transparent;background:var(--wash);border-radius:999px;padding:0 8px 0 7px;line-height:22px;font:inherit;font-size:var(--fs-meta);color:var(--ink);cursor:pointer}
.ctl:hover{border-color:var(--line);background:var(--surface)}
.ctl .dot{width:7px;height:7px;flex:none;border-radius:50%;background:var(--good)}.ctl.parked .dot{background:transparent;border:1.5px solid var(--muted)}
.ctl.done{cursor:default;background:none;border-color:var(--line);color:var(--muted)}.ctl.done:hover{background:none;border-color:var(--line)}
.ctl svg{width:13px;height:13px;flex:none;color:var(--muted)}
/* In Garrick.app, which sets --icon-<app> and .appicons: each way to open a note is its app's icon, as in its
   menu bar, the default on a tinted square. A browser keeps the words. */
.act[data-k=note]{--ic:var(--icon-note)}
.act[data-k=finder]{--ic:var(--icon-finder)}.act[data-k=cmux]{--ic:var(--icon-cmux)}.act[data-k=codex]{--ic:var(--icon-codex)}.act[data-k=claude]{--ic:var(--icon-claude)}.act[data-k=claude-new]{--ic:var(--icon-claude)}.act[data-k=codex-new]{--ic:var(--icon-codex)}
.appicons .gacts{align-items:center}
.appicons .act[data-k]{position:relative;width:30px;height:30px;padding:0;font-size:0;color:transparent;border:0;border-radius:7px;background:transparent var(--ic) center/22px no-repeat}
/* the default app, the one a click on the name uses, is the one with a 4px accent dot under it */
.appicons .act[data-k][data-d]::after{content:"";position:absolute;left:50%;bottom:-3px;width:4px;height:4px;margin-left:-2px;border-radius:50%;background:var(--accent)}
.appicons .act[data-k]:hover{background-color:var(--wash)}
/* five apps fit the card's 264px on one row (#633): Open in, then 28px squares 4px apart; the default keeps its dot */
.appicons .gacts.popen{flex-wrap:nowrap}.appicons .gacts.popen .plbl{flex:none;margin:0 4px}
.appicons .gacts.popen .act[data-k]{flex:none;width:28px;height:28px;min-height:0;background-size:20px}
/* Seven icons are 26px too wide at the card's 264px with 28px squares (#652): from the sixth icon on, 24px squares, 4px gaps, 168 + 24 = 192px beside the label */
.appicons .gacts.popen:has(>.act[data-k]:nth-child(7)) .act[data-k]{width:24px;height:24px;background-size:18px}
.gpop .glinks{display:flex;flex-direction:column;margin-top:8px;border-top:1px solid var(--grid);padding-top:6px}
.gpop .glinks button{display:flex;align-items:center;gap:7px;text-align:left;border:0;background:none;color:var(--ink2);font:inherit;font-size:var(--fs-meta);padding:4px;border-radius:6px;cursor:pointer}
.gpop .glinks button:hover{background:var(--wash);color:var(--ink)}.gpop .glinks i{width:8px;height:8px;border-radius:50%;flex:none}
.gpop .glinks span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gpop .glinks small{white-space:nowrap;font-size:var(--fs-meta)}
.legend i.ring{background:none;border-radius:50%;border:2px solid}
.glegend>button{display:inline-flex;align-items:center;gap:6px;border:0;background:none;padding:0;font:inherit;color:inherit;cursor:pointer}.glegend>button>i{flex:none}
.glegend>button:hover{color:var(--ink)}.glegend>button[aria-pressed="false"]{opacity:.5}
.glegend>button[aria-pressed="false"]>i{background:none!important;border:1.5px solid var(--muted)}
.live{display:inline-block;width:6px;height:6px;border-radius:50%;flex:none;margin:0 2px 1px 6px;vertical-align:middle;background:var(--good)}
.live.working{background:var(--accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 25%,transparent);animation:livepulse 1.4s ease-in-out infinite}
@keyframes livepulse{50%{box-shadow:0 0 0 5px color-mix(in srgb,var(--accent) 8%,transparent)}}
@media (prefers-reduced-motion:reduce){.live.working{animation:none}}
.thread .t a+.live{margin-left:.4em}.thread.pending{opacity:.55}.tline .live{margin:0 7px 1px 1px}
.thread .t>a{display:inline-block;max-width:calc(100% - 16px);vertical-align:bottom}
.chip.nores{color:var(--muted);border-style:dashed}.phead .pbtns{display:flex;gap:6px;flex:none}
.status.running{color:var(--accent)}
.cols{display:flex;align-items:flex-end;gap:2px;height:96px;border-bottom:1px solid var(--base);padding-top:16px}
.cols div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;position:relative}
.cols b{display:block;width:100%;max-width:22px;background:var(--accent);border-radius:4px 4px 0 0;min-height:0}
.cols em{position:absolute;top:-16px;font-style:normal;font-size:var(--fs-meta);color:var(--ink2)}
.ticks{display:flex;gap:2px;font-size:var(--fs-meta);color:var(--muted);margin-top:4px}.ticks span{flex:1;text-align:center}
.act.armed{background:var(--critical);border-color:var(--critical);color:var(--accent-ink)}
@media (max-width:1180px){.stack,.stack.left{grid-column:span 12}}
@media (max-width:820px){main{padding:16px}
.jobs .row{grid-template-columns:18px minmax(0,1fr) auto}.jobs .row>:nth-child(4){display:none}.jobs .row .strip{grid-column:2/-1;grid-row:2}.tiles{grid-template-columns:1fr}
.gwrap{height:440px}.gpop{left:10px;right:10px;top:auto;bottom:10px;width:auto;max-height:55%}}
"""


# What a note's panel in the graph and a thread's card in the list both show,
# built in one place, so the two offer the same actions under the same labels.
# Each action opens a file or copies a phrase; none acts on the workspace.
# Inside Garrick.app (extras/status/app/), which answers to
# window.webkit.messageHandlers.garrick, a project or thread with a folder
# (`f`, there only where cmux is installed) also gets Open in cmux: a cmux tab
# in that folder, with the phrase that resumes it on the clipboard. There, the app takes
# the place of Copy "open X"; where no app is offered, Copy stays.
# Claude and Codex each open a new session in the app's own window (#652, #682): the
# button sends page_action.py's `session-url` with the key and the folder, and
# the app opens the link it gets back, with "open X" typed in for you to send.
# No route on the page or in the app runs Claude Code's command-line tool.
PANEL_JS = r"""
/* Which apps a card offers and what clicking a thread's name does. In the
   app, the settings saved for every viewer (#launch-settings, written by
   page_action.py from what Settings sends) come first; a browser keeps its own. */
var GarrickPrefs=(function(){
var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick,KEYS=['note','preview','finder','cmux','codex','claude'];
var el=document.getElementById('launch-settings'),shared=null;if(host&&el){try{shared=JSON.parse(el.textContent)}catch(e){}}
if(shared&&!Array.isArray(shared.launchers))shared=null;
function local(k){try{return localStorage.getItem(k)}catch(e){return null}}
/* 0.79.0's two rows for an app, kept by a window, read as one (#682): on when either is on, a Default of either the app's */
var OLD={claude:'claude-new',codex:'codex-new'};
function merged(o){if(!o||typeof o!=='object')return{};Object.keys(OLD).forEach(function(k){var x=OLD[k];if(x in o){o[k]=o[k]!==false||o[x]!==false;delete o[x]}});return o}
function launchers(){if(shared){var o={};KEYS.forEach(function(k){o[k]=shared.launchers.indexOf(k)>=0});return o}
try{return merged(JSON.parse(local('garrick-launchers')||'{}')||{})}catch(e){return{}}}
function def(){var d=(shared?shared['default']:local('garrick-default'))||'note';return d==='claude-new'?'claude':d==='codex-new'?'codex':d}
function set(on,d){if(shared)shared={launchers:KEYS.filter(function(k){return on[k]!==false}),'default':d||'note'};
try{localStorage.setItem('garrick-launchers',JSON.stringify(on));localStorage.setItem('garrick-default',d||'note')}catch(e){}}
function request(){var on=launchers();return{verb:'settings',launchers:KEYS.filter(function(k){return on[k]!==false}),'default':def()}}
/* The app's one owner of the launch choices (AppShared.swift) says what a window holds, for a view that has no Settings of its own (Explore's) */
function adopt(o){if(!o||!Array.isArray(o.launchers))return;var on={};
var had=shared&&shared.launchers;KEYS.forEach(function(k){on[k]=o.on&&k in o.on?o.on[k]!==false:k==='note'?o.note!==false:k==='preview'?(had?had.indexOf(k)>=0:true):o.launchers.indexOf(k)>=0});
shared={launchers:KEYS.filter(function(k){return on[k]!==false}),'default':o.def||'note'}}
return{launchers:launchers,def:def,set:set,request:request,adopt:adopt}})();
var Panel=(function(){
var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function copy(p){return'<button class="act" type="button" data-copy="'+esc(p)+'" data-say="'+esc('Copied “'+p+'”. Paste it to your assistant.')+'">Copy “'+esc(p)+'”</button>'}
var LABEL={claude:'Claude',codex:'Codex',cmux:'cmux',finder:'Finder'};
/* Claude or Codex (#652, #682): a new session in the app's own window, the work's folder, "open <name>" typed in and not sent */
var NS={claude:'Claude',codex:'Codex'};
function prefs(){return GarrickPrefs.launchers()}
function chosen(){var on=prefs();return(document.body.dataset.launchers||'').split(',').filter(function(k){return k&&on[k]!==false})}
function phrase(o){return o.w?'open '+o.w:o.lw?'open '+o.lw:''}
/* What the page says the moment the button is pressed: that it is opening, never that it
   opened. The host says what opened, and only it can: a cold Claude is started and waited
   for, Codex and cmux say the clipboard now holds the phrase, Finder names the phrase it
   cannot take, and a failure says what is left to do. An app built before 0.28.0 says
   nothing back, and then this line is all there is. */
function launch(k,o,pl){if(NS[k]){if(!o.f)return'';var nl='A new session in '+NS[k],nt=pl?(pl.i||'')+esc(pl.l)+(pl.t?TICK:''):NS[k],nm=pl?' data-way="'+k+'"':' data-k="'+k+'"'+dmark(k,o),nq={verb:'session-url',key:k,folder:o.f};
return'<button class="'+(pl?'act ymi':'act')+'" type="button"'+nm+' title="'+(pl?pl.l:nl)+'" aria-label="'+(pl?pl.l:nl)+'" data-act="'+esc(JSON.stringify(nq))+'" data-say="'+esc('Opening a new session in '+NS[k]+'…')+'">'+nt+'</button>'}
var p=phrase(o),say=k==='finder'?'Showing '+o.n+' in Finder…':'Opening '+o.n+' in '+LABEL[k]+'…';
var l=pl?pl.l:k==='finder'?'Reveal in Finder':'Open in '+LABEL[k],txt=pl?(pl.i||'')+esc(pl.l)+(pl.t?TICK:''):l,mk=pl?' data-way="'+k+'"':' data-k="'+k+'"'+dmark(k,o),cls=pl?'act ymi':'act';
if(k==='cmux'&&o.dk)return'<button class="'+cls+'" type="button"'+mk+' title="'+l+'" aria-label="'+l+'" data-act="'+desk(o,'open')+'"'
+(o.f?' data-expect="'+esc('live:'+o.f)+'"':'')+' data-say="'+esc('Opening '+o.n+' in cmux…')+'">'+txt+'</button>';
return'<button class="'+cls+'" type="button" data-launch="'+k+'"'+mk+' title="'+l+'" aria-label="'+l+'" data-folder="'+esc(o.f)+'" data-phrase="'+esc(p)+'" data-say="'+esc(say)+'">'+txt+'</button>'}
/* the cmux extra's desk: open a session for the thread, or close the project's */
function deskReq(o,v){var q={verb:v,zone:o.dk[0],project:o.dk[1]};if(o.dk[2])q.thread=o.dk[2];return q}
function desk(o,v){return esc(JSON.stringify(deskReq(o,v)))}
/* data-k names the app, so Garrick.app can draw the button as its icon, as its menu bar does; data-d marks the default */
function dmark(k,o){var d=GarrickPrefs.def();if(!d||!o.f||chosen().indexOf(d)<0)d='note';return k===d?' data-d':''}
function noteLink(o,pl){if(pl)return'<a class="act ymi" href="'+esc(o.u)+'" data-way="note" title="'+pl.l+'" aria-label="'+pl.l+'">'+(pl.i||'')+esc(pl.l)+(pl.t?TICK:'')+'</a>';
return'<a class="act" href="'+esc(o.u)+'" data-k="note"'+dmark('note',o)+' title="Open the note" aria-label="Open the note">Open</a>'}
function acts(o,pre){var a=(pre||'')+(prefs().note===false?'':noteLink(o));
if(o.f&&host)chosen().forEach(function(k){a+=launch(k,o)});
/* the phrase to copy only where nothing opens it: a browser, or a host with no app offered */
if(o.w&&!(o.f&&host&&chosen().length))a+=copy('open '+o.w);return'<div class="gacts popen"><span class="plbl">Open in</span>'+a+'</div>'}
/* One way to resume, for a row of Your work (#523, #559): a text button, Resume, which runs Settings' Default, and beside it a
   menu of labelled rows, each with a 16 px icon, the default ticked: the ways that are on and installed, then a divider and the
   folder and the note. One way on: Resume alone. The rows carry no data-k, so the app never draws them as its icons. */
var IC={cmux:'<path d="M3 4.5l3.5 3.5L3 11.5M8.5 12h4.5"/>',claude:'<path d="M8 2.5v11M2.5 8h11M4.2 4.2l7.6 7.6M11.8 4.2l-7.6 7.6"/>',codex:'<path d="M6 4L2.5 8 6 12M10 4l3.5 4L10 12"/>',finder:'<path d="M2 4.5h4l1.2 1.5H14v6.5H2z"/>',note:'<path d="M4 2.5h5.5L12 5v8.5H4zM9.5 2.5V5H12"/>'};
function ico(k){return'<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+IC[k]+'</svg>'}
var TICK='<svg class="ytick" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5l3 3 6-7"/></svg>';
var RESUME={cmux:'Resume in cmux',claude:'Resume in Claude',codex:'Resume in Codex',finder:'Open folder',note:'Open the note'};
function opener(o){var ways=(prefs().note===false?[]:['note']).concat(o.f&&host?chosen():[]),d=GarrickPrefs.def();
if(!ways.length)ways=['note'];if(ways.indexOf(d)<0)d=ways[0];
function one(k,pl){return k==='note'?noteLink(o,pl):launch(k,o,pl)}
var main=one(d,{l:'Resume'});
if(ways.length<2)return'<span class="ysplit">'+main+'</span>';
function row(k){return one(k,{l:RESUME[k],i:ico(k),t:k===d}).replace(/^<(button|a) /,'<$1 role="menuitem" ')}
var apps=['cmux','claude','codex'].filter(function(k){return ways.indexOf(k)>=0}),rest=['finder','note'].filter(function(k){return ways.indexOf(k)>=0});
var items=apps.map(row).join('')+(apps.length&&rest.length?'<hr class="ydiv" role="separator">':'')+rest.map(row).join('');
return'<span class="ysplit">'+main+'<details class="ymore"><summary class="act" title="Other ways to resume" aria-label="Other ways to resume" aria-haspopup="menu">▾</summary><div class="ymenu" role="menu">'+items+'</div></details></span>'}
/* The state, a chip beside the party's on line 1 (#633): Active or Parked, and a button that does what the menu's Park and Wake did, by
   its note for a thread (pa) or by its name for a project (pp), its hub then holding every thread in it. A finished thread says Done
   and a thread parked with its project says so, neither a button. In the app it parks or wakes; elsewhere it copies the phrase. */
function stchip(o){if(o.fin)return'<span class="ctl done">Done</span>';
if(o.held)return'<span class="ctl done" title="Parked with its project">Parked</span>';
if(o.pend||(o.h&&o.hp==null))return'';
var s=o.h?o.hp:o.s,who=o.N||o.n,label=s?'Wake '+who:'Park '+who+(o.h&&o.tn?' and its thread'+(o.tn===1?'':'s'):''),
inner='<span class="dot"></span>'+(s?'Parked':'Active'),cls='ctl'+(s?' parked':'')+' pflip',
tip=' title="'+esc(label)+'" aria-label="'+esc(label)+'"';
if(host&&(o.h?o.pp:o.pa)){var v=s?'wake':'park',q=o.h?{verb:v,zone:o.pp[0],project:o.pp[1]}:{verb:v,zone:o.pa[0],file:o.pa[1]},
k=o.h?o.pp[0]+'/'+o.pp[1]+'/'+o.pp[1]+'.md':o.pa[0]+'/'+o.pa[1];
return'<button class="'+cls+'" type="button" data-act="'+esc(JSON.stringify(q))+'" data-expect="'+esc((s?'active:':'parked:')+k)
+'" data-say="'+(s?'Waking ':'Parking ')+esc(who)+'…"'+tip+'>'+inner+'</button>'}
if(!o.w)return'<span class="ctl done">'+(s?'Parked':'Active')+'</span>';
var p=(s?'wake ':'park ')+o.w;
return'<button class="'+cls+'" type="button" data-copy="'+esc(p)+'" data-say="'+esc('Copied “'+p+'”. Paste it to your assistant.')+'" title="'+esc(label+'. Copies “'+p+'”')+'" aria-label="'+esc(label)+'">'+inner+'</button>'}
function pi(d){return'<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+d+'</svg>'}
function shut(o){return o.dk&&o.live&&host?'<button class="pmi pflip" type="button" data-act="'+desk(o,'close')+'"'+(o.f?' data-expect="'+esc('none:'+o.f)+'"':'')
+' data-say="Closing the session…">'+pi('<path d="M4 4l8 8M12 4l-8 8"/>')+'Close session</button>':''}
function ago(d){return d===0?'today':d===1?'yesterday':d+' days ago'}
/* how long since the note moved, as a figure: age is not urgency, so nothing here reads as a fault */
function state(o){if(o.fin)return'Finished'+(o.d!=null?', updated '+ago(o.d):'');if(o.held)return'Parked with its project';if(o.pend)return'Woken with its project';if(o.d==null)return'';
return'Touched '+ago(o.d)}
/* the thread's resume point: the date its Resume here block gives, or that it has none */
function resume(o){if(o.r==null||o.s)return'';if(!o.r)return'No resume block';return o.rd!=null?'Resume point dated '+ago(o.rd):'Resume point not dated'}
/* A row's card (row) leaves out the kind, zone and project: the section it sits in says the zone, the row above it the project; the
   graph's panel, which floats free of any list, keeps them. The card reads top to bottom (#620, #633): what it is and what can be changed (line 1:
   the party as a chip, then the state, Active or Parked, as a button; line 2: when it was touched, a thread's resume point and an open session),
   where to open it (acts), what is done once (menu), and last, set apart, what removes it. The party's chip is the only bordered label. */
function head(o,row){var chips=o.t&&o.t.length?o.t.map(function(t){return'<span class="chip">'+esc(t)+'</span>'}).join(''):'',
ctls=stchip(o)+(window.GarrickLayoutChip?window.GarrickLayoutChip(o):''),st=[state(o),resume(o)].filter(Boolean).join(' · ');
return'<div class="phead"><h4>'+esc(o.N||o.n)+'</h4></div>'+(row?'':'<div class="pl pkind">'+esc([o.kl,o.z,o.p].filter(Boolean).join(' · '))+'</div>')
+(chips||ctls?'<div class="pl pl1">'+chips+ctls+'</div>':'')+(st?'<div class="pl pl2">'+esc(st)+'</div>':'')
+(o.live?'<div class="pl pl2 psess"><span class="live '+esc(o.live)+'"></span>Session open in cmux, '+esc(o.live)+'</div>':'')}
function menu(o){var mid=shut(o),m=window.GarrickManage?GarrickManage(o,mid):'';return m||(mid?'<div class="pmenu" role="group">'+mid+'</div>':'')}
function card(o,row,pre){return head(o,row)+acts(o,pre)+menu(o)}
/* what clicking a thread's name does, on its row or among what the search box found (.sres): its own link,
   unless Settings picked an app the Mac app can open it in */
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.thread:not(.proj) .t>a,.sres .t>a');if(!a||!host)return;
var d=GarrickPrefs.def();if(!d||d==='note'||chosen().indexOf(d)<0)return;
var row=a.closest('.thread,.sres'),o;try{o=JSON.parse(row.dataset.card)}catch(x){return}if(!o.f)return;
e.preventDefault();e.stopPropagation();if(d==='cmux'&&o.dk){if(o.f&&window.GarrickExpect)GarrickExpect('live:'+o.f);host.postMessage({act:deskReq(o,'open')});return}
host.postMessage({launch:d,folder:o.f,phrase:phrase(o)})},true);
/* The button on a one-job project's row (#804, #807): the hub's resume point with the default way, worded as the app words it: Reveal for Finder,
   Resume for cmux, Claude and Codex, Open for the note. */
function oneWord(){var d=GarrickPrefs.def();return d==='finder'?'Reveal':d==='cmux'||d==='claude'||d==='codex'?'Resume':'Open'}
function oneTip(){var d=GarrickPrefs.def();return d==='finder'?'Reveal in Finder':d==='cmux'?'Resume in cmux':d==='claude'?'Resume in Claude':d==='codex'?'Resume in Codex':'Open the note'}
function oneWords(root){var r=root||document;if(!r.querySelectorAll)return;r.querySelectorAll('.rbtn').forEach(function(b){b.textContent=oneWord();b.title=oneTip();b.setAttribute('aria-label',oneTip()+': '+(b.closest('.thread').querySelector('.t>a')||{textContent:''}).textContent)})}
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.rbtn');if(!b)return;
var row=b.closest('.thread'),a=row&&row.querySelector('.t>a'),o;try{o=JSON.parse(row.dataset.card)}catch(x){return}e.preventDefault();e.stopPropagation();
var d=GarrickPrefs.def();
if(host&&d&&d!=='note'&&o.f&&chosen().indexOf(d)>=0){if(d==='cmux'&&o.dk){if(window.GarrickExpect)GarrickExpect('live:'+o.f);host.postMessage({act:deskReq(o,'open')});return}
host.postMessage({launch:d,folder:o.f,phrase:phrase(o)});return}
if(host){host.postMessage({open:a.href,place:a.dataset.place||undefined});return}window.open(a.href)},true);
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){oneWords()});else oneWords();
return{esc:esc,acts:acts,head:head,menu:menu,card:card,opener:opener,oneWords:oneWords}})();
"""


# Preview (#206): a node's note read inside Garrick, over the graph, as Quick
# Look reads a file. The card offers it where the host reads a note for it
# (window.GarrickReadsNotes, set by Garrick.app); an
# app built before it cannot read one, so it never offers it, and neither does a card
# while Settings › Opening a thread has it switched off (#219: `preview`,
# among the launchers). The card draws it as a magnifier. The note is read by
# page_action.py's `note-read`, drawn there by guide.py's renderer, and
# `note-open` opens it in the app the Mac uses for a .md file, which is not
# a launcher Settings chooses. A <dialog> shown modal holds it, so the card
# and the graph underneath keep their selection, place and zoom while it is
# open, and get them back as they were: it closes on Close, Escape, which it
# keeps from the card, or a click outside it, and hands the keyboard back to
# the Preview it was opened from. It never edits, and nothing stays open.
NOTE_CSS = r"""
/* Preview on the card, a magnifier: as tall as the card's words outside the app, and in Garrick.app, whose
   ways to open a note are icons (.appicons), on the same square as they are */
.act.nv-glass{display:inline-flex;align-items:center;justify-content:center;padding:4px 6px}.act.nv-glass svg{display:block;width:13px;height:13px}
.appicons .act.nv-glass{width:34px;height:34px;padding:0;border-color:transparent;border-radius:8px;background:transparent}
.appicons .act.nv-glass svg{width:20px;height:20px}.appicons .act.nv-glass:hover{border-color:var(--base)}
dialog.nview{padding:0;border:0;background:transparent;color:var(--ink);width:min(820px,calc(100vw - 32px));max-width:none;max-height:none;overflow:visible}
dialog.nview::backdrop{background:rgba(0,0,0,.32)}
.nv-panel{display:flex;flex-direction:column;min-height:160px;max-height:calc(100vh - 64px);background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:0 18px 60px rgba(0,0,0,.3);overflow:hidden}
.nv-head{display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px 12px;padding:14px 16px 12px 24px;border-bottom:1px solid var(--grid)}
.nv-t{flex:1 1 260px;min-width:0}.nv-t h3{margin:0;font:700 var(--fs-h2)/1.25 var(--sans);overflow-wrap:anywhere}
.nv-path{display:block;margin-top:3px;font-size:var(--fs-meta);color:var(--muted);overflow-wrap:anywhere}
.nv-acts{display:flex;gap:6px;flex:none}.nv-acts .act{font-size:var(--fs-meta);padding:5px 10px}
.nv-said{margin:0;padding:14px 24px 0;font-size:var(--fs-meta);color:var(--ink2)}.nv-said:empty{display:none}.nv-said.bad{color:var(--critical)}
.nv-body{flex:1 1 auto;min-height:0;overflow:auto;padding:6px 24px 26px;line-height:1.6;font-size:var(--fs-body);overflow-wrap:break-word}
.nv-body:focus{outline:none}.nv-body:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.nv-body>:not(.gd-table){max-width:70ch}
.nv-body h1{font:700 var(--fs-h2)/1.2 var(--sans);margin:18px 0 12px}.nv-body h2{font:700 var(--fs-h2)/1.25 var(--sans);margin:24px 0 8px}
.nv-body h3{font-size:var(--fs-h3);margin:20px 0 6px}.nv-body :is(h4,h5,h6){font-size:var(--fs-body);margin:16px 0 4px}
.nv-body code{font:var(--fs-meta)/1.4 var(--sans);background:var(--raise);border:1px solid var(--line);border-radius:4px;padding:0 4px}
.nv-body pre{background:var(--raise);border:1px solid var(--line);border-radius:10px;padding:12px 14px;overflow:auto}
.nv-body pre code{border:0;padding:0;background:none;white-space:pre}
.nv-body blockquote{margin:12px 0;padding:2px 16px;border-left:3px solid var(--accent);color:var(--ink2);background:var(--wash);border-radius:0 8px 8px 0}
.nv-body ul,.nv-body ol{padding-left:22px}.nv-body li{margin:3px 0}.nv-body hr{border:0;border-top:1px solid var(--grid);margin:18px 0}
.nv-props{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 14px;margin:14px 0 6px;padding:10px 12px;font-size:var(--fs-meta);line-height:1.45;background:var(--raise);border:1px solid var(--line);border-radius:10px}
.nv-props div{display:contents}.nv-props dt{color:var(--muted)}.nv-props dd{margin:0;color:var(--ink2)}.nv-none{color:var(--muted)}
@media (max-width:560px){.nv-head{padding-left:16px}.nv-said{padding-left:16px}.nv-body{padding:4px 16px 20px}}
"""


NOTE_JS = r"""
(function(){var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick,dlg=null,cur=null,back=null,down=null;
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
/* only where the host reads a note for the page: a browser, or an app built before it, offers no Preview; and only while
   Settings › Opening a thread offers it (PANEL_JS's GarrickPrefs, #219): switched off, nothing here opens the preview */
function able(){var P=window.GarrickPrefs;return!!host&&!!window.GarrickReadsNotes&&!(P&&P.launchers().preview===false)}
/* a magnifier, as the card's other actions are icons, named Preview for the pointer and the screen reader */
var GLASS='<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="6.8" cy="6.8" r="4.6" fill="none" stroke="currentColor" stroke-width="1.6"/>'
+'<path d="M10.2 10.2L14 14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
function button(path,title){return path&&able()?'<button class="act nv-glass" type="button" data-note="'+esc(path)+'" data-title="'+esc(title)+'" title="Preview" aria-label="Preview" aria-haspopup="dialog">'+GLASS+'</button>':''}
function el(s){return dlg.querySelector(s)}
function make(){dlg=document.createElement('dialog');dlg.className='nview';dlg.setAttribute('role','dialog');dlg.setAttribute('aria-modal','true');dlg.setAttribute('aria-labelledby','nview-h');
dlg.innerHTML='<div class="nv-panel"><div class="nv-head"><div class="nv-t"><h3 id="nview-h"></h3><small class="nv-path"></small></div>'
+'<div class="nv-acts"><button class="act" type="button" data-nv="open">Open in default app</button><button class="act" type="button" data-nv="close">Close</button></div></div>'
+'<p class="nv-said" role="status" aria-live="polite"></p><div class="nv-body" tabindex="0" aria-label="The note"></div></div>';
document.body.appendChild(dlg);
/* outside the panel is the dialog itself, behind its backdrop: a press that starts and ends there closes it, and text selected
   in the note and dragged past its edge does not */
dlg.addEventListener('pointerdown',function(e){down=e.target});
dlg.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-nv]');if(b){if(b.dataset.nv==='open')openIn(cur&&cur.path);else shut();return}
if(e.target===dlg&&down===dlg)shut()});
/* Escape is the preview's alone, and never reaches the card underneath, whose own Escape closes it */
dlg.addEventListener('keydown',function(e){if(e.key==='Escape'){e.preventDefault();e.stopPropagation();shut()}});
dlg.addEventListener('cancel',function(e){e.preventDefault();shut()})}
function said(s,bad){var p=el('.nv-said');p.textContent=s||'';p.classList.toggle('bad',!!bad);if(window.GarrickFailClear)GarrickFailClear(p)}
/* a failed reply (#511): the row's sentence and its one next step, the reply's own text under Details; a note that is not there
   has nothing to try again */
function failed(code,out,fallback,again){if(!window.GarrickFail){said((out&&out.say)||fallback,true);return}
var p=el('.nv-said');p.classList.add('bad');GarrickFail(p,code,out&&out.say,out&&out.missing?null:again)}
/* the note asked for, named and placed at once, its body once the host has read it */
function read(path,title,btn){if(!dlg)make();cur={path:path};back=btn||null;
el('#nview-h').textContent=title||path.split('/').pop().replace(/\.md$/,'');el('.nv-path').textContent=path;
el('.nv-body').innerHTML='';el('[data-nv="open"]').hidden=false;said('Reading the note…');if(!dlg.open)dlg.showModal();el('.nv-body').focus();
host.postMessage({act:{verb:'note-read',path:path}})}
function openIn(path){if(!path)return;said('Opening it…');
host.postMessage({act:{verb:'note-open',path:path}})}
function shut(){if(!dlg||!dlg.open)return;dlg.close();cur=null;down=null;
var b=back&&document.contains(back)?back:document.querySelector('#gpop button[data-note]');back=null;if(b)b.focus({preventScroll:true})}
/* a reply for a note no longer shown is dropped. A note that is not there has nothing to open, so Open in default app goes */
function heard(q,out){if(!cur||!dlg.open||q.path!==cur.path)return;if(out&&out.missing)el('[data-nv="open"]').hidden=true;
if(q.verb==='note-open'){if(out&&out.ok)shut();else failed('note-open',out,'That did not open.',function(){openIn(cur&&cur.path)});return}
if(out&&out.ok&&typeof out.html==='string'){said('');el('.nv-body').innerHTML=out.html;el('.nv-body').scrollTop=0}
else{var t=el('#nview-h').textContent,b=back;failed('note-read',out,'That note could not be read.',function(){read(cur.path,t,b)})}}
var prev=window.GarrickActed;window.GarrickActed=function(q,out){if(q&&(q.verb==='note-read'||q.verb==='note-open')){heard(q,out);return}
if(prev)return prev(q,out)};
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('button[data-note]');if(!b||!able())return;e.preventDefault();read(b.dataset.note,b.dataset.title,b)});
window.GarrickNote={button:button,shown:function(){return!!(dlg&&dlg.open)}};
})();
"""


# The graph: a force layout on a canvas, written here because the page loads
# nothing from the network. Each zone and wiki has its own spot, laid along the
# card in its proportions, so a zone reads as a cluster and the notes fill the
# card. It sways a few degrees when left alone and stops for a hover, a drag,
# an open panel, or the system's reduced-motion setting.
GRAPH_JS = r"""
(function(){
/* An app that draws Explore in a view of its own (window.GarrickExplore, AppExplore.swift) has no graph here: the card goes,
   and what follows the zone in view (FOLLOW_JS) tells that view, through the app. */
if(window.GarrickExplore){var gone=document.getElementById('graph');if(gone)gone.remove();var hb=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
window.GarrickGraph={focus:function(){return false},place:function(){var s=window.GarrickShared;return s&&s.place||''},
follow:function(z){if(hb)hb.postMessage({shared:{follow:z}});return true}};return}
var src=document.getElementById('graph-data'),cv=document.getElementById('gcv');if(!src||!cv)return;
var G=JSON.parse(src.textContent),wrap=cv.parentNode,ctx=cv.getContext('2d'),pop=document.getElementById('gpop');
var st={get:function(k){try{return localStorage.getItem(k)}catch(e){return null}},set:function(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
var hostX=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
var reduce=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
var places=[];G.nodes.forEach(function(n){if(places.indexOf(n.z)<0)places.push(n.z)});
/* which place the graph shows: the one asked for last, else Work when there is one, else the first. All went in #250,
   so a window that stored it, *, falls back too */
var zsel=st.get('garrick-graph-place');
/* in its own view the zone is the app's (AppShared.swift): the zone the page and the menu show, which a pick here sets */
if(window.GarrickExploreView&&window.GarrickShared&&window.GarrickShared.place&&places.indexOf(window.GarrickShared.place)>=0)zsel=window.GarrickShared.place;
if(places.indexOf(zsel)<0)zsel=places.indexOf('Work')>=0?'Work':places[0]||'';
/* the Threads card leads with the zone the graph shows, the others after it by name; a wiki puts them all by name */
function leadZone(z){var box=document.querySelector('.tview .zones');if(!box)return;
var all=[].slice.call(box.children).filter(function(d){return d.matches('details.zone[data-zone]')});
all.sort(function(a,b){var x=a.dataset.zone,y=b.dataset.zone;return (x===z?0:1)-(y===z?0:1)||x.localeCompare(y)});
all.forEach(function(d){box.appendChild(d)})}leadZone(zsel);
/* Following the zone in view on the Threads card (#142, FOLLOW_JS) changes the graph and the drop-down for this page
   only. Picking a wiki, which the card cannot be in, pauses it until the page reloads. */
var held=false;function cardZone(z){return[].some.call(document.querySelectorAll('.tview .zones>details.zone[data-zone]'),function(d){return d.dataset.zone===z})}
/* The kinds shown, kept for each place (#250): the ones last chosen in its legend; else as the view #250 replaced
   was left, every kind for Everything and the hubs for the other; else the hubs, or every kind the model knows where
   the place is small (G.modes) or has no hub. A kind found from the pages starts hidden. */
function kindsFor(z){var o={},s=st.get('garrick-graph-kinds-'+z),m=st.get('garrick-graph-mode-'+z),all={},hub={},model={},k;
var op=(G.op||{})[z];      /* Meetings opens on its people, though its entities are hubs too (#320) */
G.nodes.forEach(function(n){if(n.z!==z)return;all[n.k]=1;if(n.c&&(!op||op.indexOf(n.k)>=0))hub[n.k]=1;if(n.k<G.known)model[n.k]=1});
if(s)try{JSON.parse(s).forEach(function(x){var i=G.keys.indexOf(x);if(i>=0)o[i]=1});return o}catch(e){}
var pick=m==='all'?all:m==='core'?hub:((G.modes&&G.modes[z])||G.mode)==='all'?model:hub;for(k in pick)return pick;for(k in model)return model;return all}
/* Whether the parked notes are drawn is a choice for each place, kept like the kinds shown: the legend's Parked button (E3). A page that kept the one choice of the
   old button reads it as the place's own until the place has one. */
function parkedMap(){try{var m=JSON.parse(st.get('garrick-graph-parked-for')||'{}');return m&&typeof m==='object'?m:{}}catch(e){return{}}}
function parkedFor(z){var m=parkedMap();return m[z]===undefined?st.get('garrick-graph-parked')==='1':m[z]===1}
function setParked(on){var m=parkedMap();m[zsel]=on?1:0;st.set('garrick-graph-parked-for',JSON.stringify(m))}
function keep(){st.set('garrick-graph-kinds-'+zsel,JSON.stringify(Object.keys(ks).map(function(k){return G.keys[k]})))}
var ks=kindsFor(zsel),spin=!reduce&&st.get('garrick-graph-spin')!=='0',parked=parkedFor(zsel),q='',mt={},hits=[],hi=-1,more={};
/* Settings › Explore no longer offers Obsidian's graph colours (#292): what a window saved for it is dropped, unread */
try{localStorage.removeItem('garrick-graph-obsidian')}catch(e){}
var N=G.nodes,seed=7;function rnd(){seed=(seed*16807)%2147483647;return seed/2147483647}
N.forEach(function(n,i){n.i=i;n.adj=[]});
G.edges.forEach(function(e){N[e[0]].adj.push(e[1]);N[e[1]].adj.push(e[0])});
var places=[];N.forEach(function(n){if(places.indexOf(n.z)<0)places.push(n.z);n.r=(n.h?7:n.c?5:4)+Math.min(5,Math.sqrt(n.adj.length)*.8)});
/* A page that was left in 3D (#372) opens flat: its stored value is dropped, unread */
try{localStorage.removeItem('garrick-graph-3d')}catch(e){}
var V=[],E=[],alpha=1,theta=0,phase=0,SWAY=.1,pull=1.4,ticks=0,scale=1,px=0,py=0,auto=true,hover=null,sel=null,drag=null,W=0,H=0,dpr=1,asp=2,running=false,shown=false,glides=0,last=0,idle=0,C={},bar=wrap.querySelector('.gbar'),top=58;
/* Where each zone and wiki sits: its notes are drawn toward that spot. A few
   places that fit across the card go in a row, more go round an ellipse in the
   card's proportions, each given room by how many notes it draws, and in the
   order that keeps linked places next to each other. */
function room(k){return 30*Math.sqrt(k)+20}
function spots(nodes,links){var cnt={},live=[],w={},A={};nodes.forEach(function(n){cnt[n.z]=(cnt[n.z]||0)+1});
places.forEach(function(p){if(cnt[p])live.push(p)});links.forEach(function(e){var a=N[e[0]].z,b=N[e[1]].z;if(a!==b)w[a+'\n'+b]=w[b+'\n'+a]=(w[a+'\n'+b]||0)+1});
if(!live.length)return A;if(live.length===1){A[live[0]]=[0,0];return A}
var long=Math.max(asp,1/asp),gap=40,sum=0,big=0;live.forEach(function(p){var r=room(cnt[p]);sum+=2*r;big=Math.max(big,r)});
var row=live.length<=3&&(sum+gap*(live.length-1))/(2*big)<=long*1.25;
live=order(live,w,row);
if(row){var x=-(sum+gap*(live.length-1))/2;live.forEach(function(p){var r=room(cnt[p]);x+=r;A[p]=asp>=1?[x,0]:[0,x];x+=r+gap});return A}
var rm=sum/2/live.length,k=rm,a,b,per;
for(var i=0;i<80;i++){a=asp>=1?k*asp+(asp-1)*rm:k;b=asp>=1?k:k/asp+(1/asp-1)*rm;
per=Math.PI*(3*(a+b)-Math.sqrt((3*a+b)*(a+3*b)));if(per>=sum*1.15)break;k*=1.08}
var M=720,cum=[0],pts=[];for(i=0;i<=M;i++){var t=Math.PI+i/M*6.2832;pts.push([a*Math.cos(t),b*Math.sin(t)]);if(i)cum.push(cum[i-1]+Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]))}
var at=-room(cnt[live[0]])/sum*cum[M],j=0;
live.forEach(function(p){var share=2*room(cnt[p])/sum*cum[M],s=((at+share/2)%cum[M]+cum[M])%cum[M];at+=share;
for(j=0;j<M&&cum[j+1]<s;j++);A[p]=pts[j]});return A}
/* the order of places along the row or round the ellipse that puts the most
   links between neighbours: every order is tried when there are few places */
function order(live,w,row){if(live.length<3||live.length>7)return live;var best=live,score=1e18;
function cost(o){var c=0,n=o.length;for(var i=0;i<n;i++)for(var j=i+1;j<n;j++){var d=j-i;if(!row)d=Math.min(d,n-d);c+=(w[o[i]+'\n'+o[j]]||0)*d*d}return c}
(function perm(o,rest){if(!rest.length){var c=cost(o);if(c<score){score=c;best=o}return}
rest.forEach(function(p,i){perm(o.concat([p]),rest.slice(0,i).concat(rest.slice(i+1)))})})(row?[]:[live[0]],row?live:live.slice(1));return best}
function anchors(){var A=spots(V,E);V.forEach(function(n){var a=A[n.z]||[0,0];n.ax=a[0];n.ay=a[1]})}
/* the place shown in its zone's colour, from Settings › Zones, with its icon over the drop-down's left edge */
function zmark(zs){var o=zs.options[zs.selectedIndex],w=zs.parentNode,on=false;zs.className='gzsel'+(o&&o.className?' '+o.className:'');
w.querySelectorAll('.gzi').forEach(function(i){i.hidden=i.dataset.z!==zs.value;on=on||!i.hidden});w.classList.toggle('hasi',on)}
/* parked threads and projects stay off the graph unless asked for, as in the lists */
function visible(n){return!!ks[n.k]&&(parked||!n.s)&&n.z===zsel}
/* With only hubs drawn, two are joined where one page links both (ce, from graph()); with any other kind drawn, the
   lines are the notes' own links (#250) */
function rebuild(){V=N.filter(visible);var on={};V.forEach(function(n){on[n.i]=1});var hubs=V.every(function(n){return n.c});E=(hubs?G.edges.concat(G.ce||[]):G.edges).filter(function(e){return on[e[0]]&&on[e[1]]});
/* a note no link joins has one faint line to its thread or project (fe, from graph()): it shapes the layout and is drawn faint, and is no link. It is marked 'f', a value no weight takes: a hub join (ce) carries its number of pages as its third value */
if(!hubs)(G.fe||[]).forEach(function(e){if(on[e[0]]&&on[e[1]])E.push([e[0],e[1],'f'])});
N.forEach(function(n){n.deg=0});E.forEach(function(e){if(e[2]==='f')return;N[e[0]].deg++;N[e[1]].deg++});anchors();
/* the legend offers every kind the place has, pressed when shown */
var have={};N.forEach(function(n){if(n.z===zsel&&(parked||!n.s))have[n.k]=1});
document.querySelectorAll('.glegend [data-k]').forEach(function(s){var k=+s.dataset.k;s.hidden=!have[k];s.setAttribute('aria-pressed',ks[k]?'true':'false')});
var zs=document.querySelector('.gzsel');if(zs){zs.value=zsel;zmark(zs)}
var faint=E.filter(function(e){return e[2]==='f'}).length,sum=document.getElementById('gsum');if(sum)sum.textContent=zsel+' · '+V.length+(V.length===1?' note, ':' notes, ')+(E.length-faint)+(E.length-faint===1?' link':' links')+' · names only';seek()}
/* Every note pushes every other away, which costs the square of the notes a
   step. Past BIG notes a quadtree stands in for each far group by its centre,
   which keeps a step near n log n; near notes still push one by one. */
var BIG=400;
function quad(x,y,s){return{x:x,y:y,s:s,m:0,cx:0,cy:0,kids:null,pts:null}}
function put(q,n,d){q.cx=(q.cx*q.m+n.x)/(q.m+1);q.cy=(q.cy*q.m+n.y)/(q.m+1);q.m++;if(q.kids)return into(q,n,d);
if(!q.pts||d>24){(q.pts||(q.pts=[])).push(n);return}var o=q.pts,h=q.s/2;q.pts=null;
q.kids=[quad(q.x,q.y,h),quad(q.x+h,q.y,h),quad(q.x,q.y+h,h),quad(q.x+h,q.y+h,h)];o.forEach(function(p){into(q,p,d)});into(q,n,d)}
function into(q,n,d){var h=q.s/2;put(q.kids[(n.x>=q.x+h?1:0)+(n.y>=q.y+h?2:0)],n,d+1)}
function tree(){var x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;V.forEach(function(n){x0=Math.min(x0,n.x);y0=Math.min(y0,n.y);x1=Math.max(x1,n.x);y1=Math.max(y1,n.y)});
var t=quad(x0,y0,Math.max(x1-x0,y1-y0)+1);V.forEach(function(n){put(t,n,0)});return t}
function apart(a,b,S){var dx=b.x-a.x,dy=b.y-a.y,d2=dx*dx+dy*dy||1,k,m;if(d2>360000)return;k=S*alpha/d2;a.vx-=dx*k;a.vy-=dy*k;
m=a.r+b.r+(a.h&&b.h?55:a.h||b.h?28:14);if(d2<m*m){k=(m-Math.sqrt(d2))/Math.sqrt(d2)*.25;a.x-=dx*k;a.y-=dy*k}}
function shove(q,a,S){if(!q.m)return;if(q.pts){for(var i=0;i<q.pts.length;i++)if(q.pts[i]!==a)apart(a,q.pts[i],S);return}
var dx=q.cx-a.x,dy=q.cy-a.y,d2=dx*dx+dy*dy,inside=a.x>=q.x&&a.x<q.x+q.s&&a.y>=q.y&&a.y<q.y+q.s;
if(!inside&&q.s*q.s<.81*d2){if(d2<=360000){var k=S*alpha*q.m/d2;a.vx-=dx*k;a.vy-=dy*k}return}
for(var j=0;j<4;j++)shove(q.kids[j],a,S)}
function step(){var L=70,S=900,i,j,a,b,dx,dy,d2,k,m;
if(V.length>BIG){var t=tree();V.forEach(function(n){shove(t,n,S)})}
else for(i=0;i<V.length;i++){a=V[i];for(j=i+1;j<V.length;j++){b=V[j];dx=b.x-a.x;dy=b.y-a.y;d2=dx*dx+dy*dy||1;if(d2>360000)continue;
k=S*alpha/d2;a.vx-=dx*k;a.vy-=dy*k;b.vx+=dx*k;b.vy+=dy*k;
m=a.r+b.r+(a.h&&b.h?55:a.h||b.h?28:14);if(d2<m*m){k=(m-Math.sqrt(d2))/Math.sqrt(d2)*.25;a.x-=dx*k;a.y-=dy*k;b.x+=dx*k;b.y+=dy*k}}}
E.forEach(function(e){a=N[e[0]];b=N[e[1]];dx=b.x+b.vx-a.x-a.vx;dy=b.y+b.vy-a.y-a.vy;var d=Math.sqrt(dx*dx+dy*dy)||1;
k=(d-L)/d*alpha*(a.z===b.z?.3:.09)/Math.max(1,Math.min(a.deg,b.deg));a.vx+=dx*k;a.vy+=dy*k;b.vx-=dx*k;b.vy-=dy*k});
/* The pull toward a place's spot is weaker across the card than down it, so
   the notes spread in the card's proportions. Every few steps it is adjusted
   by how far the notes' own proportions still are from the card's. */
if(alpha>.05&&++ticks%10===0&&V.length>1){var bx=box2([0]),la=(bx[1]-bx[0]+40)/(bx[3]-bx[2]+40);pull=Math.max(.7,Math.min(4,pull*Math.pow(asp/la,.3)))}
var q=pull;V.forEach(function(n){var g=(n.deg?.04:.08)*alpha;n.vx-=(n.x-n.ax)*g/q;n.vy-=(n.y-n.ay)*g*q;if(n===drag)return;n.vx*=.6;n.vy*=.6;n.x+=n.vx;n.y+=n.vy});
var mx=0,my=0;V.forEach(function(n){mx+=n.x;my+=n.y});mx/=V.length||1;my/=V.length||1;if(!drag)V.forEach(function(n){n.x-=mx;n.y-=my});
alpha=Math.max(0,alpha-(alpha>.02?.005:.0005)*(V.length>BIG?2:1))}
function tick(){step()}
function toScreen(n){var c=Math.cos(theta),s=Math.sin(theta);return[W/2+px+scale*(n.x*c-n.y*s),H/2+py+scale*(n.x*s+n.y*c),0,1]}
function toWorld(x,y){var c2=Math.cos(theta),s2=Math.sin(theta),u2=(x-W/2-px)/scale,v2=(y-H/2-py)/scale;return[u2*c2+v2*s2,-u2*s2+v2*c2]}
/* Fit: the box the visible notes fill, as drawn, over the whole sway while it
   sways, scaled the same both ways into the card and centred in it. Room is
   kept for the buttons at the top and the names under the lowest notes. */
function box2(turns){var b=[1e9,-1e9,1e9,-1e9];(turns||(spin?[-SWAY,SWAY,theta]:[theta])).forEach(function(t){var c=Math.cos(t),s=Math.sin(t);
V.forEach(function(n){var x=n.x*c-n.y*s,y=n.x*s+n.y*c;if(x<b[0])b[0]=x;if(x>b[1])b[1]=x;if(y<b[2])b[2]=y;if(y>b[3])b[3]=y})});return b}
function box(){return box2()}
function fit(now){if(!W||!H||!V.length)return;var b=box(),l=34,r=34,t=top,u=36,
k=Math.min((W-l-r)/Math.max(1,b[1]-b[0]),(H-t-u)/Math.max(1,b[3]-b[2]),2.2),
x=l+(W-l-r)/2-W/2-k*(b[0]+b[1])/2,y=t+(H-t-u)/2-H/2-k*(b[2]+b[3])/2;
if(now){scale=k;px=x;py=y;return false}var going=Math.abs(k-scale)>scale*.001||Math.abs(x-px)>.2||Math.abs(y-py)>.2;
scale+=(k-scale)*.08;px+=(x-px)*.08;py+=(y-py)*.08;return going}
/* the theme's colours, and each kind's chosen in Settings › Graph colours (#291), a variable with a shade for each theme */
function cvar(c){var m=/^var\((--[\w-]+)\)$/.exec(c||'');return m&&m[1]}
function colors(){var cs=getComputedStyle(document.documentElement);['--ink','--ink2','--muted','--base','--accent','--warning','--critical','--raise'].concat(G.colors.map(cvar).filter(Boolean)).forEach(function(v){C[v]=cs.getPropertyValue(v).trim()})}
/* a note takes its kind's colour, in every place (#292): the one chosen for the theme in use, or the one shipped (#291) */
function fill(n){var c=G.colors[n.k],v=cvar(c);return(v?C[v]:c)||C['--muted']}
/* a ring for a thread whose own next action is late (lt), never for age alone */
function ring(n){return n.s||!n.lt?null:C['--critical']}
function draw(){ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
var f=sel||hover,near={},M=q?mt:null;if(f){near[f.i]=1;f.adj.forEach(function(i){near[i]=1})}
var P={};V.forEach(function(n){P[n.i]=toScreen(n)});
E.forEach(function(e){var a=P[e[0]],b=P[e[1]],hot=f&&(e[0]===f.i||e[1]===f.i);
ctx.globalAlpha=(f&&!hot||!f&&M&&!(M[e[0]]&&M[e[1]])?.12:e[2]==='f'?.2:(N[e[0]].s||N[e[1]].s)?.25:.55);ctx.strokeStyle=hot?C['--accent']:C['--base'];ctx.lineWidth=hot?1.6:1;
ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke()});
var zs=Math.max(.7,Math.min(1.6,scale));
V.forEach(function(n){var p=P[n.i],r=n.r*zs;ctx.globalAlpha=(f&&!near[n.i]||!f&&M&&!M[n.i]?.15:n.s?.3:1);
ctx.fillStyle=fill(n);ctx.beginPath();ctx.arc(p[0],p[1],r,0,6.283);ctx.fill();
var rc=ring(n);if(rc){ctx.strokeStyle=rc;ctx.lineWidth=2.2;ctx.beginPath();ctx.arc(p[0],p[1],r+3.2,0,6.283);ctx.stroke()}
if(n===sel){ctx.strokeStyle=C['--ink'];ctx.lineWidth=2;ctx.beginPath();ctx.arc(p[0],p[1],r+(rc?6.4:3),0,6.283);ctx.stroke()}});
ctx.textAlign='left';ctx.textBaseline='top';ctx.lineJoin='round';
LAB=names(P,f,near,zs);LAB.forEach(function(l){var n=l.n;ctx.globalAlpha=(f&&!near[n.i]||!f&&M&&!M[n.i]?.2:n.s?.45:1);ctx.font=l.font;
ctx.strokeStyle=C['--raise'];ctx.lineWidth=3.5;ctx.strokeText(n.n,l.x,l.y);ctx.fillStyle=l.big?C['--ink']:C['--ink2'];ctx.fillText(n.n,l.x,l.y)});
ctx.globalAlpha=1}
/* Which names to draw, and where. They are placed most wanted first: the note
   in focus, its linked notes, projects, hubs, then every other note drawn, the
   most linked first, at any zoom: a kind is drawn because it was asked for (#252).
   A name whose box would cover one already placed tries above its note, then
   beside it, and is left out when none of those is free, unless it is the
   note in focus or a project, which are always named. A name keeps the side it
   had while that stays free, so names do not hop as the graph moves. The
   list comes back least wanted first, so the most wanted is drawn on top.
   Of the notes that are neither in focus, linked, found, projects nor hubs,
   at most BIG on the card are tried a frame, the most linked first: measured
   with 2,000 notes drawn, a frame took 6.6 ms trying them all and 2.3 ms so,
   and with 650 it was 2.2 ms and 1.6 ms. Zooming in leaves the rest off the
   card, which frees the count for those still on it (#252). */
var FONT='system-ui,-apple-system,sans-serif',LAB=[];
function names(P,f,near,zs){var want=[],out=[],cells={},M=q?mt:null,few=M&&hits.length<=20;
/* a hub of the kinds its place opens on is named before the rest: in Meetings its people, then its entities with the other notes (#320) */
var op=(G.op||{})[zsel];V.forEach(function(n){want.push([n===f?0:f&&near[n.i]||M&&M[n.i]?1:n.h?2:n.c&&(!op||op.indexOf(n.k)>=0)?3:4,n])});
want.sort(function(a,b){return a[0]-b[0]||b[1].deg-a[1].deg||a[1].i-b[1].i});
function each(b,fn){for(var x=Math.floor(b[0]/64);x<=Math.floor(b[2]/64);x++)for(var y=Math.floor(b[1]/64);y<=Math.floor(b[3]/64);y++)if(fn(x+' '+y))return true;return false}
function free(b,id){return!each(b,function(k){return(cells[k]||[]).some(function(o){return o[4]!==id&&b[0]<o[2]&&o[0]<b[2]&&b[1]<o[3]&&o[1]<b[3]})})}
/* every dot is taken before any name, so a name never covers a dot (E4) */
V.forEach(function(n){var p=P[n.i];if(p[0]<-200||p[0]>W+200||p[1]<-40||p[1]>H+40)return;var r=n.r*zs*p[3]+(ring(n)?3.2:0)+1,d=[p[0]-r,p[1]-r,p[0]+r,p[1]+r,n.i];
each(d,function(k){(cells[k]||(cells[k]=[])).push(d)})});
var tried=0;want.forEach(function(e){var n=e[1],p=P[n.i],big=n.h||n===f;if(p[0]<-200||p[0]>W+200||p[1]<-40||p[1]>H+40||e[0]===4&&++tried>BIG){n.lp=-1;return}
var font=(big?'600 12px ':'11px ')+FONT,lw=n.tw||(n.tw={});if(lw[font]==null){ctx.font=font;lw[font]=ctx.measureText(n.n).width}
var w=lw[font],h=big?14:13,r=n.r*zs*p[3]+(ring(n)?6:3),got=-1,box=null,
/* a name sits level with its dot, to the right or to the left, and keeps the side it had while that stays free, so names do not hop as the graph moves; it is never above or below, and it is left out where neither side is free: the less wanted of two that would meet (E4) */
at=[[p[0]+r+4,p[1]-h/2],[p[0]-r-4-w,p[1]-h/2]],tries=n.lp===1?[1,0]:[0,1];
for(var i=0;i<tries.length&&got<0;i++){var q=at[tries[i]];if(q[0]<2||q[0]+w+2>W)continue;var b=[q[0]-2,q[1],q[0]+w+2,q[1]+h];if(free(b,n.i)){got=tries[i];box=[q[0],q[1],b]}}
if(got<0&&(n===f||few&&M[n.i])){got=0;box=[Math.max(2,Math.min(W-w-2,p[0]-w/2)),p[1]+r+1];box.push([box[0]-2,box[1],box[0]+w+2,box[1]+h])}
n.lp=got;if(got<0)return;each(box[2],function(k){(cells[k]||(cells[k]=[])).push(box[2])});out.push({n:n,x:box[0],y:box[1],font:font,big:big})});
return out.reverse()}
/* One frame. The loop runs only while something moves: the layout settling,
   the fit easing, a drag, a glide, or the sway (with its pause after a touch).
   When all is still it stops, and any touch, button or new size wakes it. */
function frame(t){if(!running)return;var dt=Math.min(64,t-(last||t)),moving=alpha>0||!!drag||glides>0;last=t;
if(alpha>0){tick();if(V.length<=BIG)tick()}if(auto&&fit())moving=true;
idle+=dt;if(spin&&!hover&&!sel&&!drag){moving=true;if(idle>2500){phase+=dt*.0002;theta=SWAY*Math.sin(phase)}}
if((frame.k=(frame.k||0)+1)%30===0||!C['--ink'])colors();draw();if(moving)requestAnimationFrame(frame);else running=false}
function size(){var r=wrap.getBoundingClientRect();W=r.width;H=r.height;dpr=window.devicePixelRatio||1;cv.width=W*dpr;cv.height=H*dpr;
if(bar&&bar.offsetHeight)top=bar.offsetTop+bar.offsetHeight+14;/* the buttons, however many lines they wrap to */
var a=W>120&&H>top+120?Math.max(.5,Math.min(3,(W-68)/(H-top-36))):asp;if(Math.abs(Math.log(a/asp))>.15){asp=a;return true}}
function wake(){if(shown&&!running){running=true;last=0;requestAnimationFrame(frame)}}
function start(){shown=true;wake()}function stop(){shown=false;running=false}
function at(e){var r=cv.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,best=null,bd=1e9;
/* the note closest to the pointer */
V.forEach(function(n){var p=toScreen(n),d=Math.hypot(p[0]-x,p[1]-y);if(d<n.r*Math.max(.7,Math.min(1.6,scale))+5&&d<bd){bd=d;best=n}});return{x:x,y:y,n:best}}
var down=null;
cv.addEventListener('pointerdown',function(e){var h=at(e);idle=0;down={x:h.x,y:h.y,n:h.n,px:px,py:py,moved:false};if(h.n){drag=h.n;alpha=Math.max(alpha,.25)}cv.classList.add('drag');cv.setPointerCapture(e.pointerId);wake()});
cv.addEventListener('pointermove',function(e){var h=at(e);idle=0;if(down||h.n!==hover)wake();
if(down){if(Math.hypot(h.x-down.x,h.y-down.y)>4)down.moved=true;
if(drag&&down.moved){var w=toWorld(h.x,h.y);drag.x=w[0];drag.y=w[1];drag.vx=drag.vy=0;alpha=Math.max(alpha,.2)}
else if(!drag&&down.moved){auto=false;
px=down.px+h.x-down.x;py=down.py+h.y-down.y}return}
hover=h.n;cv.classList.toggle('hot',!!h.n);
if(h.n){var n=h.n;cv.dataset.tip=(n.N||n.n)+' · '+G.kinds.filter(function(k){return k[0]===n.k})[0][1]+(n.d!=null?' · updated '+n.d+'d ago':'')+(n.s?' · parked':'')+' · click for options'}else delete cv.dataset.tip});
cv.addEventListener('pointerup',function(){cv.classList.remove('drag');if(!down)return;if(!down.moved){if(down.n)select(down.n);else close()}drag=null;down=null;wake()});
cv.addEventListener('pointerleave',function(){if(!down){hover=null;delete cv.dataset.tip;wake()}});
/* A row in the threads list lights its node as hovering the node does (#62): found by its note's link among the
   nodes shown, so a node the graph does not show is left alone; nothing is selected, centred or zoomed. */
var lit=null;
window.GarrickGraph={focus:function(u){if(down)return false;if(!u){if(lit&&hover===lit)hover=null;lit=null;wake();return false}
var n=null;V.forEach(function(m){if(m.u===u)n=m});if(!n)return false;lit=hover=n;wake();return true},
/* the place shown, and showing a zone as the drop-down would, without storing it or reordering the card (#142) */
cam:{screen:toScreen,world:toWorld,notes:function(){return V},labels:function(){return LAB.map(function(l){return{i:l.n.i,box:[l.x,l.y,l.x+(l.n.tw&&l.n.tw[l.font]||0),l.y+(l.big?14:13)]}})},
dots:function(){var zs=Math.max(.7,Math.min(1.6,scale));return V.map(function(n){var p=toScreen(n),r=n.r*zs;return{i:n.i,x:p[0],y:p[1],r:r}})}},
place:function(){return zsel},follow:function(z){if(held||z===zsel||places.indexOf(z)<0)return false;show(z);return true},
/* the app says the zone was picked elsewhere (the menu, the panel or the page): shown as a pick is, and stored here */
set:function(z){if(z===zsel||places.indexOf(z)<0)return false;st.set('garrick-graph-place',z);show(z);if(zsl)zsl.value=z;return true}};
/* a double-click opens the note over the app's bridge, as every file link goes (#318) */
cv.addEventListener('dblclick',function(e){var h=at(e),hb=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick;
if(!hb||!h.n||!h.n.u)return;if(!/^file:/i.test(h.n.u)){location.href=h.n.u;return}hb.postMessage({open:h.n.u,place:h.n.pl||undefined})});
cv.addEventListener('wheel',function(e){if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();idle=0;auto=false;
var r=cv.getBoundingClientRect(),x=e.clientX-r.left-W/2,y=e.clientY-r.top-H/2,k=Math.exp(-e.deltaY*.01);k=Math.max(.2,Math.min(5,scale*k))/scale;px=x-(x-px)*k;py=y-(y-py)*k;scale*=k;wake()},{passive:false});
var esc=Panel.esc;
/* the note behind a node, from the workspace's folder, for Preview (#206, NOTE_JS) */
function notePath(n){return n.m!=null&&G.pr&&G.pr[n.z]?G.pr[n.z]+'/'+n.m+'.md':''}
function kindName(n){var k=G.kinds.filter(function(x){return x[0]===n.k})[0];return k?k[1]:'note'}
function select(n,centre){sel=n;hover=null;delete cv.dataset.tip;
var o={n:n.n,kl:kindName(n),z:n.z,p:n.p,t:n.t,d:n.d,s:n.s,w:n.w,h:n.h,u:n.u,f:n.f,lw:n.lw,dk:n.dk,live:n.live,pa:n.pa,pp:n.pp,hp:n.hp,held:n.held};
var nb=n.adj.map(function(i){return N[i]}).sort(function(a,b){return(b.h-a.h)||(b.c-a.c)||a.n.localeCompare(b.n)});
/* each linked note's dot in its kind's colour as the page holds it, so a chosen colour follows the theme (#291) */
var links=nb.map(function(m){return'<button data-i="'+m.i+'"><i style="background:'+esc(G.colors[m.k]||'var(--muted)')+'"></i><span>'+esc(m.n)+'</span>'+(visible(m)?'':'<small class="muted">'+esc(m.z!==zsel?m.z:m.s&&!parked?'parked':'hidden')+'</small>')+'</button>'}).join('');
pop.innerHTML='<button class="x" aria-label="Close">×</button>'+Panel.card(o,0,window.GarrickNote?GarrickNote.button(notePath(n),n.N||n.n):'')
+(nb.length?'<div class="glinks"><div class="muted" style="font-size:var(--fs-meta);padding:2px 4px">Linked notes · '+nb.length+'</div>'+links+'</div>':'<p class="muted">No links to or from this note.</p>');
pop.hidden=false;wake();if(centre){var p=toScreen(n);auto=false;glide(px-(p[0]-W/2)+(W>700?-150:0),py-(p[1]-H/2))}}
function close(){sel=null;pop.hidden=true;wake()}
function glide(tx,ty){var sx=px,sy=py,t0=performance.now();glides++;wake();(function g(t){var k=Math.min(1,(t-t0)/350),e=1-Math.pow(1-k,3);px=sx+(tx-sx)*e;py=sy+(ty-sy)*e;if(k<1)requestAnimationFrame(g);else glides--})(t0)}
pop.addEventListener('click',function(e){if(e.target.closest('.x'))return close();
/* a linked note not drawn is shown: its place, as following shows one, and its kind (#250) */
var b=e.target.closest('button[data-i]');if(b){var m=N[+b.dataset.i];if(!visible(m)){if(m.z!==zsel){if(!cardZone(m.z))held=true;show(m.z)}if(!ks[m.k]){ks[m.k]=1;keep()}
if(m.s&&!parked){parked=true;setParked(true);parkBtn()}rebuild();alpha=Math.max(alpha,.3)}select(m,true)}});
/* Escape closes the card, unless a preview is open over it: that Escape is the preview's (NOTE_JS) */
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&sel&&!(window.GarrickNote&&GarrickNote.shown()))close()});
function redo(){if(sel&&!visible(sel))close();rebuild();alpha=Math.max(alpha,.5);auto=true;wake()}
function show(z){zsel=z;if(window.GarrickWaitingZone)GarrickWaitingZone(z);ks=kindsFor(z);parked=parkedFor(z);if(typeof parkBtn==='function')parkBtn();if(fq)fq.value='';q='';hi=-1;redo()}
/* a pick is stored, leads the card (#72) and is what a reload opens on */
var zsl=document.querySelector('.gzsel');if(zsl)zsl.onchange=function(){var z=zsl.value;st.set('garrick-graph-place',z);leadZone(z);if(!cardZone(z))held=true;show(z);
if(window.GarrickExploreView&&hostX)hostX.postMessage({shared:{place:z}})};
/* the legend is the filter: a kind's button shows or hides it, kept for the place (#250) */
document.querySelectorAll('.glegend [data-k]').forEach(function(b){b.onclick=function(){var k=+b.dataset.k;if(ks[k])delete ks[k];else ks[k]=1;keep();redo()}});
/* Find a note (#250): from the second letter, the notes whose name holds what is typed, whatever its case and accents,
   keep their colour and their names, and the rest dim. Enter goes to each in turn and opens its card; Escape clears.
   A match in a kind not shown is counted beside the box, and the count shows that kind. Nothing is stored. */
function fold(s){return String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase()}
function kindSaid(k){var b=document.querySelector('.glegend [data-k="'+k+'"]');return b&&b.textContent||G.keys[k]}
function seek(){mt={};hits=[];more={};if(q)N.forEach(function(n){if(n.z!==zsel||!(parked||!n.s)||fold(n.N||n.n).indexOf(q)<0)return;if(ks[n.k]){mt[n.i]=1;hits.push(n)}else more[n.k]=(more[n.k]||0)+1});
hits.sort(function(a,b){return(b.h-a.h)||(b.c-a.c)||(a.N||a.n).localeCompare(b.N||b.n)});
var mk=Object.keys(more),c=0;mk.forEach(function(k){c+=more[k]});if(fm){fm.hidden=!c;fm.textContent=c?c+' more in '+(mk.length===1?kindSaid(mk[0]):mk.length+' hidden kinds'):''}wake()}
var fq=document.getElementById('gfind'),fm=document.getElementById('gfmore');
if(fq){fq.value='';fq.addEventListener('input',function(){var v=fold(fq.value.trim());q=v.length>=2?v:'';hi=-1;seek()});
fq.addEventListener('keydown',function(e){if(e.isComposing)return;if(e.key==='Enter'){e.preventDefault();if(hits.length){hi=(hi+1)%hits.length;select(hits[hi],true)}}
else if(e.key==='Escape'&&(fq.value||q)){e.preventDefault();e.stopPropagation();fq.value='';q='';hi=-1;seek()}})}
if(fm)fm.onclick=function(){Object.keys(more).forEach(function(k){ks[k]=1});keep();redo()};
var sp=document.getElementById('gspin');function spinBtn(){sp.textContent=spin?'Pause rotation':'Rotate';sp.disabled=reduce;if(reduce)sp.title='Reduced motion is on'}
sp.onclick=function(){spin=!spin;st.set('garrick-graph-spin',spin?'1':'0');spinBtn();wake()};spinBtn();
document.getElementById('gfit').onclick=function(){auto=true;theta=phase=0;wake()};
var pk=document.getElementById('gparked');
function parkBtn(){if(!pk)return;pk.setAttribute('aria-pressed',parked?'true':'false');
pk.setAttribute('aria-label','Parked notes, '+(parked?'shown. Press to hide them and their links.':'hidden. Press to show them and their links.'))}
if(pk)pk.onclick=function(){parked=!parked;setParked(parked);parkBtn();if(sel&&!visible(sel))close();rebuild();alpha=Math.max(alpha,.5);auto=true;wake()};parkBtn();
/* Every note starts near its place's spot, as if everything were drawn, so a
   note that a wider view brings in arrives from where it belongs. */
size();var A0=spots(N,G.edges);N.forEach(function(n){var a=A0[n.z]||[0,0],t=rnd()*6.2832,d=Math.sqrt(rnd())*room(8);
n.x=a[0]+Math.cos(t)*d;n.y=a[1]+Math.sin(t)*d;n.vx=n.vy=0});
/* The warm-up: 400 steps, or 160 cooling twice as fast past BIG notes, so a
   large workspace opens in about a second rather than ten. */
rebuild();for(var i=0;i<(V.length>BIG?160:400);i++)tick();colors();fit(true);
if('ResizeObserver' in window)new ResizeObserver(function(){if(size()){anchors();alpha=Math.max(alpha,.3)}if(auto)fit(true);draw();wake()}).observe(wrap);
/* a still graph redraws itself when the theme changes, by the switch or the system */
function recolor(){colors();draw()}
if('MutationObserver' in window)new MutationObserver(recolor).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
var dark=window.matchMedia&&matchMedia('(prefers-color-scheme: dark)');if(dark)dark.addEventListener?dark.addEventListener('change',recolor):dark.addListener&&dark.addListener(recolor);
if('IntersectionObserver' in window)new IntersectionObserver(function(es){es[0].isIntersecting?start():stop()}).observe(wrap);else start();
})();
"""


# Last in the page's CSS, so each rule here settles what the blocks before it say at the same weight.
LOOK_CSS = r"""
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hint,.head .meta,.name small,.thread .t small,.tmeta,th,.legend{font-size:var(--fs-meta)}
button.act,a.act,.tabs button,.seg button,.cog,.gbar button,.gbar .gfind,.gzsel,.switch,.zbtn,.moveto button{min-height:40px}
button.act,a.act{display:inline-flex;align-items:center;justify-content:center}
.appicons .act[data-k]{width:40px;height:40px}
.qhelp::after{content:"";position:absolute;inset:-4px}
dialog.settings .setsec .qhelp{margin-right:4px}   /* the 24px target reaches 4px past the "?"; keep it inside the section, or the section scrolls sideways by 3px */
.grip,.hide,.totab,.tick,.pchev,button.chip,.jname{position:relative}
.grip::after,.hide::after,.totab::after,.tick::after,.pchev::after,button.chip::after,.jname::after{content:"";position:absolute;inset:-9px -6px}
.trow.done .tick::after{inset:auto}
.act,.btn,.tabs button,.seg button,.cog,.chip,.card,.thread,.trow,.yrow{transition:background-color .18s ease,border-color .18s ease,color .18s ease}
/* status in words: a pill with an icon and a word, colour as support only */
.st{display:inline-flex;align-items:center;gap:6px;padding:2px 10px 2px 8px;border-radius:999px;font-size:var(--fs-meta);font-weight:600;line-height:1.45;white-space:nowrap;flex:none}
.st svg,.status .st svg{width:15px;height:15px;flex:none}
.st.good{color:var(--good);background:var(--good-wash)}.st.warn{color:var(--warning);background:var(--warning-wash)}
.st.crit{color:var(--critical);background:var(--critical-wash)}.st.idle{color:var(--ink2);background:var(--sunk)}
.item>.st{margin-left:auto}.chip .st{padding:0 8px 0 6px;margin-right:4px}
.jobs .row{grid-template-columns:18px minmax(160px,1fr) 180px 86px minmax(0,300px)}
@media (max-width:820px){.jobs .row{grid-template-columns:18px minmax(0,1fr) auto}}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
/* the Overview's lead: one sentence, its reasons, one button */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 16px;border-radius:8px;border:1px solid var(--line2);background:var(--raise);color:var(--ink);font:600 var(--fs-sub)/1 var(--sans);cursor:pointer;text-decoration:none;white-space:nowrap}
.btn:hover{border-color:var(--ink2);text-decoration:none}.btn svg{flex:none}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}.btn.primary:hover{filter:brightness(1.08)}
/* Waiting on you now: an icon, one sentence, its zone, how late, one button */
.wrow{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;padding:10px 0}.wrow .wname{flex:1 1 220px}.wrow .wwhat,.wrow .wfor,.wrow .wwhere{flex:none}
.wico{width:36px;height:36px;border-radius:9px;display:grid;place-items:center;background:var(--wash);color:var(--accent)}.wico svg{width:18px;height:18px}
.wico.crit{background:var(--critical-wash);color:var(--critical)}.wico.warn{background:var(--warning-wash);color:var(--warning)}
.wrow .act{margin-left:auto}.wname{overflow-wrap:anywhere}.wico{flex:none}
/* the two groups of what waits (#559): Broken, then To do, which starts folded when something is broken */
.wgroup{margin:0 0 6px}.wgh{display:flex;align-items:baseline;gap:8px;margin:10px 0 2px;font-size:var(--fs-meta);font-weight:600;color:var(--muted);cursor:default;list-style:none}
details.wgroup>summary.wgh{cursor:pointer}details.wgroup>summary.wgh::-webkit-details-marker{display:none}
details.wgroup>summary.wgh::before{content:"\25B8";font-size:var(--fs-meta)}details.wgroup[open]>summary.wgh::before{content:"\25BE"}
.wgn{font-weight:600;color:var(--ink2)}
/* a tab's count */
.tabs .n{min-width:22px;height:20px;padding:0 6px;border-radius:10px;background:var(--sunk);color:var(--ink2);font-size:var(--fs-meta);font-weight:700;display:inline-flex;gap:3px;align-items:center;justify-content:center;font-variant-numeric:tabular-nums}
.tabs .n.warn{background:var(--warning-wash);color:var(--warning)}.tabs .n.crit{background:var(--critical-wash);color:var(--critical)}
.tabs .n .bi{flex:none}.tabs .n:empty,.tabs .n[hidden]{display:none}
/* a hidden card that holds trouble says so in words (LAYOUT_JS sets the dot's class and title) */
.unhide .dot.tr{width:auto;height:auto;border-radius:999px;padding:0 8px;font-size:var(--fs-meta);font-weight:600;line-height:20px}
.unhide .dot.tr::after{content:"Look soon"}.unhide .dot.tr.critical::after{content:"Act now"}
.unhide .dot.tr.warning{background:var(--warning-wash);color:var(--warning)}
.unhide .dot.tr.critical{background:var(--critical-wash);color:var(--critical)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
"""


# ---- Explore, in a web view of its own (AppExplore.swift) -------------------------------------------------------------
# The same card as the Overview's, with the same script, in a page of its own that only an app that says so loads. It keeps
# the zone choice, the note preview, the open action and the count; it reads the launch choices, the zone and the feedback
# from the app's one owner (window.GarrickShared), and it never writes: the notes in it carry no park, wake or close, and
# the only requests it sends are the note's preview and the note's opening. A browser, or an app that does not say it draws
# Explore itself, keeps the card on the Overview.
EXPLORE_CSS = """
body.explore{margin:0;overflow:hidden}.exview{padding:14px 18px}
.exview>details.card>summary{pointer-events:none;cursor:default}.exview>details.card>summary .chev{display:none}
.exview .gwrap{height:calc(100vh - 150px);min-height:340px}
.exview .gpop{max-height:calc(100% - 20px)}
/* The card of the Overview (the app puts `excard` on <html> before the first paint): the graph and its controls only. The app's card has the title, the
   frame and the margin already, so the page draws none, and the graph takes the card's whole height, the legend and the counts under it. */
html.excard,html.excard body.explore{height:100%;background:transparent}
html.excard .app{min-height:0;height:100%}
html.excard .exview{padding:0;height:100%}
html.excard .exview>details.card{border:0;border-radius:0;box-shadow:none;background:transparent;height:100%}
html.excard .exview>details.card>summary{display:none}
html.excard .exview>details.card>.body{padding:0;height:100vh;display:flex;flex-direction:column;gap:6px}
html.excard .exview .gwrap{flex:1 1 0;height:auto;min-height:200px}
/* A node's details panel in the card (#806): at the right of the graph, 264 points at most and never more than half its width, as high as the graph less its
   margins, scrolling inside; where the graph is under about 520 points wide, a bottom sheet no taller than 45% of it, so the top half stays in view. Both rules
   name the card's panel, so the narrow-page sheet and the window's own panel are as they were. */
html.excard .exview .gpop{left:auto;right:10px;top:10px;bottom:auto;width:min(264px,50%);max-height:calc(100% - 20px)}
@media (max-width:520px){html.excard .exview .gpop{left:10px;right:10px;top:auto;bottom:10px;width:auto;max-height:45%}}
html.excard .exview .glegend,html.excard .exview .gsum{flex:none;margin:0}
"""


EXPLORE_JS = r"""
(function(){var host=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.garrick,root=document.documentElement,t=null;
try{t=localStorage.getItem('garrick-status-theme')}catch(e){}if(t&&t!=='auto')root.setAttribute('data-theme',t);
var toast=document.getElementById('toast');
function say(s){if(!toast)return;toast.textContent=s;toast.style.opacity=1;clearTimeout(say.t);say.t=setTimeout(function(){toast.style.opacity=0},2600)}
window.GarrickSay=say;
/* a link to a file is the app's to open, as the page's are (#318) */
document.addEventListener('click',function(e){if(!host||e.defaultPrevented||e.button!==0)return;
var a=e.target.closest&&e.target.closest('a[href]');if(!a||!/^file:/i.test(a.getAttribute('href')||'')||a.closest('.thread.proj>.t'))return;e.preventDefault();
host.postMessage({open:a.href,place:a.dataset.place||undefined})},true);
/* A new session in Claude or Codex: the page's own request, which builds a link and writes nothing; any other button's request is the page's, not this view's */
document.addEventListener('click',function(e){if(!host)return;var b=e.target.closest&&e.target.closest('button[data-act]');if(!b)return;var r;try{r=JSON.parse(b.dataset.act)}catch(x){return}
if(!r||r.verb!=='session-url')return;e.preventDefault();host.postMessage({act:r});say(b.dataset.say||'')},true);
/* the ways to open a note's folder, and the phrase to copy: the buttons the card draws, sent as the page sends them */
document.addEventListener('click',function(e){if(!host)return;var c=e.target.closest&&e.target.closest('button[data-launch]');
if(c){var m={launch:c.dataset.launch,folder:c.dataset.folder,phrase:c.dataset.phrase||''};if(m.launch==='cmux'){m.cmux=m.folder;m.copy=m.phrase}host.postMessage(m);say(c.dataset.say);return}
var b=e.target.closest&&e.target.closest('button[data-copy]');if(b){host.postMessage({copy:b.dataset.copy});say(b.dataset.say)}});
/* what the app's owner says: the launch choices the card offers, and the zone the graph shows when it was picked elsewhere */
function adopt(){var S=window.GarrickShared;if(S&&S.launch&&window.GarrickPrefs&&window.GarrickPrefs.adopt)window.GarrickPrefs.adopt(S.launch)}
window.GarrickSharedSet=function(s,what){window.GarrickShared=s;what=what||[];if(what.indexOf('launch')>=0)adopt();
if(what.indexOf('place')>=0&&window.GarrickGraph&&window.GarrickGraph.set)window.GarrickGraph.set(s.place)};
/* the app asks the page whether it can be replaced: not while a note is open in the preview */
window.GarrickExploreBusy=function(){return!!(window.GarrickNote&&window.GarrickNote.shown())};
/* the app holds a newer page while a note is open: it is told when the note closes, to take it then */
var wasBusy=false;setInterval(function(){var b=window.GarrickExploreBusy();if(wasBusy&&!b&&host)host.postMessage({explore:{idle:true}});wasBusy=b},700);
adopt();if(host)host.postMessage({explore:{ready:true}});
/* In the Overview's card a scroll over the graph moves the Overview; over a part that scrolls (the details panel and its linked notes) it moves that part. The
   app cannot see inside the page, so the page says when the pointer is over such a part and whether it is at its top or its bottom (#797). */
if(window.GarrickExploreCard)(function(){var lastScroll='',cur=null,px=-1,py=-1,again=0;
function scrollPart(t){for(var e=t;e&&e.nodeType===1&&e!==document.body&&e!==root;e=e.parentNode){var o=getComputedStyle(e).overflowY;
if((o==='auto'||o==='scroll')&&e.scrollHeight>e.clientHeight+1)return e}return null}
function tellScroll(t){var p=t&&scrollPart(t);cur=p;var s=p?{over:true,top:p.scrollTop<=0,bottom:p.scrollTop+p.clientHeight>=p.scrollHeight-1}:{over:false},k=JSON.stringify(s);
if(k===lastScroll)return;lastScroll=k;if(host)host.postMessage({explore:{scroll:s}})}
document.addEventListener('mousemove',function(e){px=e.clientX;py=e.clientY;tellScroll(e.target)},true);
/* a panel that opens, closes or fills under a pointer that does not move: read again from where the pointer last was */
function reread(){again=0;if(px>=0)tellScroll(document.elementFromPoint(px,py))}
new MutationObserver(function(){if(!again)again=requestAnimationFrame(reread)}).observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','class','style']});
document.addEventListener('mouseout',function(e){if(!e.relatedTarget)tellScroll(null)},true);
document.addEventListener('scroll',function(e){if(e.target&&e.target===cur)tellScroll(cur)},true);
window.GarrickScrollPart=scrollPart})();
})();
"""


def explore_page(card_html: str, launch: Tuple[str, ...], shared: Optional[dict], now: dt.datetime, zones: str) -> str:
    """The page the app loads in Explore's view: the Explore card, and the scripts it needs, nothing of the Overview."""
    launch_json = '<script type="application/json" id="launch-settings">%s</script>' % script_json(shared) if shared is not None else ""
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Explore</title>%s<style>%s</style></head><body class="explore" data-built="%s" data-launchers="%s"><div class="app">'
            '<main class="exview">%s</main></div>%s<div id="tip" role="tooltip"></div><div id="toast" role="status"></div>%s</body></html>'
            % (favicon(), CSS + NOTE_CSS + LOOK_CSS + zones + EXPLORE_CSS, now.isoformat(timespec="seconds"), E(",".join(launch)), card_html, launch_json,
               "".join("<script>%s</script>" % js for js in (PANEL_JS, EXPLORE_JS, NOTE_JS, GRAPH_JS))))


def graph_cards(ws: Path, T: Dict[str, dict], link: "Links", now: dt.datetime, cmux: bool, acting: bool, S, DK: bool, urgent: set, model,
                GS: dict, ZS: dict) -> Tuple[str, str, List[Tuple[str, str, str]]]:
    """The graph behind Explore (0.96.0, P6f: out of build(), so Explore's own writer, explore.py, draws the same card from the same
    inputs): the Overview's card, folded shut; the same card for Explore's own page, open and fixed, whose notes carry no request that
    changes a thread; and each kind as shipped, for Settings (#291)."""
    GR = graph(ws, T, link, now, cmux, acting, S, DK, urgent, model)
    GK = [(k, plural(k), c) for k, c in zip(GR["keys"], GR["colors"])]    # each kind as shipped, for Settings (#291)
    GR["colors"] = graph_colours(GR["keys"], GR["colors"], GS)
    core = sum(1 for n in GR["nodes"] if n["c"])
    # each kind a toggle that shows or hides it (#250), then the two states
    legend = "".join('<button type="button" data-k="%d" aria-pressed="true"><i style="background:%s"></i>%s</button>'
                     % (i, GR["colors"][i], E(plural(GR["keys"][i]))) for i, _ in GR["kinds"])
    legend = ('<div class="legend glegend">%s<span><i class="ring" style="border-color:var(--critical)"></i>Next action late'
              '</span><button type="button" id="gparked" aria-pressed="false" aria-label="Parked notes, hidden. Press to show them and their links."><i style="background:var(--muted)"></i>Parked</button></div>' % legend)
    data = script_json(GR)
    places = list(dict.fromkeys(n["z"] for n in GR["nodes"]))
    places = sorted(places, key=lambda z: (z != "Work", z not in T, places.index(z)))      # Work, the other zones, then the wikis
    # one place at a time, the zones and the wikis under a heading each (#250)
    zoned = [z for z in places if GR["pr"].get(z, "").startswith("Zones/")]
    switch = "".join('<optgroup label="%s">%s</optgroup>' % (head, "".join(
        '<option value="%s"%s>%s</option>' % (E(z), zone_attr(z, ZS), E(z)) for z in group))
        for head, group in (("Zones", zoned), ("Wikis", [z for z in places if z not in zoned])) if group)
    # a select cannot draw an icon in its options, so the chosen place's icon sits over its left edge
    marks = "".join('<span class="gzi%s" data-z="%s" hidden>%s</span>' % (zone_class(z, ZS), E(z), zone_icon(ZS[z]["icon"]))
                    for z in places if ZS.get(z, {}).get("icon"))
    def graph_body(graph_data: str) -> str:
        return ('<div class="gwrap"><canvas id="gcv" role="img" aria-label="Graph of the notes in a zone or wiki, and the links between them"></canvas>'
                '<div class="gbar"><span class="gzw">' + marks + '<select class="gzsel" aria-label="Place">' + switch + '</select></span>'
                '<input type="search" class="gfind" id="gfind" placeholder="Find a note" aria-label="Find a note on the graph" autocomplete="off" spellcheck="false">'
                '<button id="gfmore" type="button" hidden></button></div>'
                '<div class="gbar gcorner"><button id="gspin"></button><button id="gfit">Fit</button></div>'
                '<div class="gpop" id="gpop" hidden></div></div>%s<p class="hint gsum" id="gsum">%s, %s · %s · names only</p>'
                '<script type="application/json" id="graph-data">%s</script>' % (legend, counted(len(GR["nodes"]), "note"), counted(len(GR["edges"]), "link"),
                                                                                 counted(core, "project or thread", "projects and threads"), graph_data))
    graph_card = card("graph", "Explore", "", graph_body(data), open_=False)
    # The same card for an app that draws Explore in a view of its own (AppExplore.swift): the view opens notes and sessions and
    # never writes, so a note carries no request that changes a thread (park, wake, the desk's close). Nothing else differs.
    read_only = dict(GR, nodes=[{k: v for k, v in n.items() if k not in ("pa", "pp", "dk")} for n in GR["nodes"]])
    return graph_card, card("graph", "Explore", "", graph_body(script_json(read_only)), open_=True, fixed=True), GK
