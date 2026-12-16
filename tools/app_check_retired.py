"""The app cases that probed the page, and what became of each when Garrick.app lost its web view (0.97.0, P7e; the plan's decision 2).

Data only: tests/test_app_check.py reads it. Each row is (the old case's name, its replacement, the reason).
- A replacement is the name of a case in tools/app_check.py's CASES that holds what is left of the old case: the native side it also
  checked, now checked with no page. It may be the old name, where the case was rewritten in place with its page probes taken out.
- With no replacement (None) the case is retired: its subject went with the page, and the reason names the code that took it away.
Nothing retires unnamed: a case taken out of CASES that is not here fails the pins test.
"""

HOLD = ("The reload hold went with AppPage.swift (P7b, the main window holds no web view): the window loads no page, so nothing a person "
        "typed, opened, dragged or ticked can be lost under a newer one, and no subtitle says a newer page waits.")
GENERATION = ("The window's page generation (pageGeneration, generationInRange) went with AppPage.swift (P7b), and the app starts no build "
              "(P7a: rebuild() and liveAskBuild() went from AppLive.swift and AppActions.swift), so no two builds can race in the window.")
NO_BUILD = ("The app's build after an action's reply (rebuild() and liveAskBuild() in AppLive.swift and AppActions.swift) went in P7a: no "
            "reply starts a build.")

RETIRED = [
    ("edit survives a build", None, HOLD),
    ("it survives a loss of focus", None, HOLD),
    ("a saved setting does not hold the page", None, HOLD),
    ("a search typed and cleared or left does not hold the page", None, HOLD),
    ("a refusal only says how to see the newer page", None, HOLD + " The refusal's subtitle (refusedWhileHeld in AppBridge.swift) went with it."),
    ("a refusal under typed text says how to see the newer page", None, HOLD + " The refusal's subtitle (refusedWhileHeld in AppBridge.swift) went with it."),
    ("a dialog holds the page", None, HOLD),
    ("a drag holds the page", None, HOLD),
    ("ticks waiting survive a build", None, HOLD + " A tick not yet sent stays in the app's own queue (AppTodo.swift), which the native Todo cases hold."),
    ("three builds make one load", None, HOLD),
    ("nothing to lose loads as before", None, HOLD),
    ("an older build that finishes last loses", None, GENERATION),
    ("a clock set back does not pass over new pages", None, GENERATION),
    ("a saved action builds at once", "P7a: a press, a Refresh and a saved action start no build", NO_BUILD),
    ("a reply that is not saved builds with the check", "P7a: a press, a Refresh and a saved action start no build", NO_BUILD),
]
