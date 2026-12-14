"""App cases of the Threads card's lone project, zone headings and first paint (0.92.0): #812 and #813.

tools/app_check.py attaches them: `attach(module)` hands this file its helpers and adds the cases to CASES. The cases that feed the card use the helpers of
tools/app_check_work.py (a `work` document as the helper would send it, invented names only); the first-paint case reads the seed's own page.
"""
import json
import time
from pathlib import Path

import app_check_work as W

A = None          # tools/app_check.py, as the run loaded it


class _Names:
    """The names of tools/app_check.py, read as attributes whichever way the file was loaded."""

    def __init__(self, names):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name)


def attach(names):
    global A
    A = _Names(names)
    W.A = A if W.A is None else W.A
    names["CASES"].extend((name, case) for name, case in CASES)


def units():
    """A project of two threads, then a project that is its own one thread."""
    return [W.unit("Acme Rollout", [W.trow("Plan", "Acme Rollout"), W.trow("Launch", "Acme Rollout")]),
            W.unit("Solo Job", [W.trow("Solo Job", "Solo Job")], own=True)]


def settings_path(fx):
    return fx.ws / "System" / "garrick-settings.json"


# ---- T1 (#812): a lone project lines up with the others, with a greyed chevron; a zone heading has its icon and colour ----

def _body_a_project_that_is_its_own_thread_lines_up_with_the_other_projects(d, fx, base):
    """The name of a project that is its own one thread starts where the name of a project with threads starts (the frame of the latter holds the dot before it), and it has a chevron in the fold's place."""
    W.feed(d, units=units())
    tree = W.frames(d, present=["threads-name-Acme Rollout", "threads-name-Solo Job"])
    other, lone = tree["threads-name-Acme Rollout"], tree["threads-name-Solo Job"]
    # Both rows draw the dot and its gap (13 points) before the name; the project's frame holds them, the lone project's frame is the name alone.
    assert abs(other["left"] + 13 - lone["left"]) < 1.5, "the lone project's name starts at x=%.1f, the other project's at x=%.1f" % (lone["left"], other["left"] + 13)
    assert "threads-lone-chevron-Solo Job" in tree, "the lone project has no chevron (frames: %s)" % sorted(k for k in tree if k.startswith("threads-"))
    fold = tree["threads-fold-sub-work-acme-rollout"]
    chevron = tree["threads-lone-chevron-Solo Job"]
    assert abs(chevron["left"] - fold["left"]) < 1.5 and abs(chevron["width"] - fold["width"]) < 1.5, "the chevron is not in the fold's place: %s against %s" % (chevron, fold)


def case_a_project_that_is_its_own_thread_lines_up_with_the_other_projects(d, fx, base):
    try:
        W.ready(d)
        W.clean_folds(d)
        _body_a_project_that_is_its_own_thread_lines_up_with_the_other_projects(d, fx, base)
    finally:
        try:
            W.clean_folds(d)
        except Exception:
            pass


case_a_project_that_is_its_own_thread_lines_up_with_the_other_projects.seed = "overview"


def _body_a_zone_heading_shows_the_icon_and_colour_set_in_settings(d, fx, base):
    """A zone with an icon and a colour in Settings › Look shows the icon, in the colour, before its name; a zone with neither shows none."""
    path = settings_path(fx)
    kept = path.read_bytes() if path.exists() else None
    try:
        path.write_text(json.dumps({"zones": {"Work": {"color": "blue", "icon": "briefcase"}, "Birch": {"color": "nonesuch", "icon": "nonesuch"}}}), encoding="utf-8")
        W.feed(d, units=units())                       # a document: the app reads the settings with each
        d.wait(lambda: d.ask("rowact", do="zonelook", zone="Work").get("symbol"), 10, "the zone's look to be read (%s)" % d.ask("rowact", do="zonelook", zone="Work"))
        look = d.ask("rowact", do="zonelook", zone="Work")
        assert look["colour"] == "Blue" and look["symbol"] == "briefcase", look                    # matched whatever the case; the icon as an SF Symbol
        assert d.ask("rowact", do="zonelook", zone="Birch").get("symbol") is None, "an unknown icon was kept"
        # Settings › Look saved again: the page loads, with no new document, and the heading follows
        path.write_text(json.dumps({"zones": {"Work": {"color": "green", "icon": "house"}}}), encoding="utf-8")
        loads = d.loads()
        d.js("location.reload();0")
        d.wait(lambda: d.loads() > loads, 60, "the page to load again")
        d.wait(lambda: d.ask("rowact", do="zonelook", zone="Work").get("colour") == "Green", 10,
               "the heading to follow the saved look when the page loaded (%s)" % d.ask("rowact", do="zonelook", zone="Work"))
        assert d.ask("rowact", do="zonelook", zone="Work")["symbol"] == "house"
        tree = W.frames(d, present=["threads-zone-work", "threads-zone-icon-Work"])
        icon, head = tree["threads-zone-icon-Work"], tree["threads-zone-work"]
        assert icon["width"] > 8 and head["left"] <= icon["left"] < head["left"] + head["width"], "the icon is not in the heading: %s in %s" % (icon, head)
    finally:
        if kept is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(kept)
        try:
            W.feed(d, units=units())
        except Exception:
            pass


def case_a_zone_heading_shows_the_icon_and_colour_set_in_settings(d, fx, base):
    try:
        W.ready(d)
        W.clean_folds(d)
        _body_a_zone_heading_shows_the_icon_and_colour_set_in_settings(d, fx, base)
    finally:
        try:
            W.clean_folds(d)
        except Exception:
            pass


case_a_zone_heading_shows_the_icon_and_colour_set_in_settings.seed = "overview"


# ---- T2 (#813): a project's layout is asked for again when the page has loaded ----------------------------------------------

def one_job_project(d):
    """(zone, project, offers) of a project the seed's page offers a change of layout for."""
    for m in A.dialog_cards(d):
        if not m[2] and m[6]:
            return m[0], m[1], m[6]
    raise AssertionError("the seed's page offers no project a change of layout")


def _body_a_one_job_projects_button_is_right_on_the_first_paint(d, fx, base):
    """A row drawn before the page has answered has its layout from the helper's data (0.95.0, P2), so a project set to one job has its button on the
    first paint, with no page to answer. When the page finishes loading, the app asks again for every shown project, and the answer is the same."""
    zone, project, offers = one_job_project(d)
    d.ask("rowact", do="offersreset", zone=zone, project=project)
    page = d.js("window.GarrickManageRead=null;0")                                # the page, before it can answer
    d.ask("rowact", do="offersask", zone=zone, project=project)
    d.wait(lambda: d.ask("rowact", do="offersread", zone=zone, project=project)["held"], 10, "the row's first ask to be answered")
    assert d.ask("rowact", do="offersread", zone=zone, project=project)["value"] == offers, "the helper's data did not answer the row's first ask"
    before = d.ask("rowact", do="offersread", zone=zone, project=project)["pageLoads"]
    loads = d.loads()
    d.js("location.reload();0")                                                   # the page loads again, and has its answer
    d.wait(lambda: d.loads() > loads, 60, "the page to load again")
    try:
        d.wait(lambda: d.ask("rowact", do="offersread", zone=zone, project=project)["value"] == offers, 10, "the app to ask for the layout when the page loaded")
    except AssertionError:
        raise AssertionError("after the page loaded, the app still holds %s for %s/%s, not %s (page loads seen: %s)" % (
            d.ask("rowact", do="offersread", zone=zone, project=project)["value"], zone, project, offers, d.ask("rowact", do="offersread", zone=zone, project=project)["pageLoads"]))
    assert d.ask("rowact", do="offersread", zone=zone, project=project)["pageLoads"] > before


def case_a_one_job_projects_button_is_right_on_the_first_paint(d, fx, base):
    try:
        W.ready(d)
        _body_a_one_job_projects_button_is_right_on_the_first_paint(d, fx, base)
    finally:
        try:
            d.js("location.reload();0")
        except Exception:
            pass


case_a_one_job_projects_button_is_right_on_the_first_paint.seed = "overview"

CASES = [("a project that is its own thread lines up with the other projects", case_a_project_that_is_its_own_thread_lines_up_with_the_other_projects),
         ("a zone heading shows the icon and colour set in settings", case_a_zone_heading_shows_the_icon_and_colour_set_in_settings),
         ("a one-job project's button is right on the first paint", case_a_one_job_projects_button_is_right_on_the_first_paint)]
