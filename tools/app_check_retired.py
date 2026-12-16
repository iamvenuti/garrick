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

BRIDGE = ("The page's messages to the app went with the web view (P7b: userContentController and appScript left AppBridge.swift, "
          "AppPage.swift and AppWebView.swift were deleted)")
STORAGE = ("The one-time reads of the page's storage went (decision 3, P7b: liveLearnPage left AppLive.swift, readHead left AppHead.swift, "
           "importLayout and the thought's page read left AppWork.swift, readPageFollows left AppSettings.swift): the app's own copy is the one")
NO_LOAD = "No page loads in the window (P7b: AppPage.swift deleted), so nothing happens at a page's load"
CARD_READ = ("The app read the page's Waiting on you now card (NeedsModel's extract, read and press in AppNeeds.swift); since P7b it draws only "
             "the helper's rows")
PAGE_ONLY = "The page's own controls are not in the app (P7b: the main window holds no web view)"

RETIRED += [
    ("the menu and the panel say the page's rows", "the helper starts and the menu reads its document",
     BRIDGE + ": the page sends no menu message (AppMenu.swift's setMenu went). The rows come from the helper's menu document only."),
    ("the menu keeps the choices the page stored", None, STORAGE + "."),
    ("the update from the last release keeps the saved choices", None, STORAGE + ": choices a v0.87.0 page kept in its storage are not read."),
    ("the app and the web Overview agree a zone is busy", None, "The web Overview is not in the app (P7b): AppActions.swift is the one owner of what is busy, and no second surface holds a copy."),
    ("native todo and web overview agree a zone is busy", None, "The web Overview is not in the app (P7b): AppActions.swift is the one owner of what is busy, and no second surface holds a copy."),
    ("an older app with the new page still acts", None, BRIDGE + ": an app and a page no longer meet, so their versions cannot mix."),
    ("a new app with an older page leaves the page's own state alone", None, BRIDGE + ": an app and a page no longer meet, so their versions cannot mix."),
    ("a late tab from the page does not overwrite the tab the app chose", "the tab row turns on with no page",
     BRIDGE + ": no page says a tab (tabsIgnored and tabsToldPage left AppTodo.swift)."),
    ("the app draws waiting on you now and the page hides its card", "Waiting on you now is whole from the helper, with no page", CARD_READ + "."),
    ("every row of Waiting on you now has the page's buttons in the accessibility tree", "Waiting on you now is whole from the helper, with no page", CARD_READ + "."),
    ("the Waiting card keeps its buttons when the page's saved layout put it on another tab or hid it", "Waiting on you now is whole from the helper, with no page", CARD_READ + "."),
    ("the inboxes' row is drawn once when the page and the helper count it differently", "Waiting on you now is whole from the helper, with no page", CARD_READ + ": there is one row, the helper's."),
    ("the app draws the tab row and the todo tab", "the tab row turns on with no page", BRIDGE + ": the other tabs were the page's; every tab is the app's now."),
    ("an older app gets the pages todo tab and row", None, BRIDGE + ": an app and a page no longer meet, so their versions cannot mix."),
    ("a page that does not say its tabs keeps its own row", None, BRIDGE + ": an app and a page no longer meet, so their versions cannot mix."),
    ("a helper that stops with the tab on gives the page its tab back", "P7d: a helper that stops leaves the kept documents marked old on the next launch",
     "There is no page to give a tab back to (P7b); a helper that stops leaves the kept documents on show, marked old (P7d, AppLive.swift)."),
    ("a graph choice made on the page is read in the explore view", None, STORAGE + ": Explore keeps its own storage, in its own view."),
    ("the head's built words follow the page shown", "the head says the helper's time and role and the theme is the app's, with no page",
     "The head says the helper's time alone (P7b: pageBuiltMs left AppHead.swift)."),
    ("the head's theme buttons switch the app and the page", "the head says the helper's time and role and the theme is the app's, with no page",
     "The theme is the app's alone (P7b: kThemeRead and the page's theme call left AppHead.swift)."),
    ("Settings left open by a page that loads again gives the app its Overview back", None, NO_LOAD + ": settingsGone left AppHead.swift, and Settings is the app's own window."),
    ("the layout the page kept is read once, and a layout that cannot be read gives the default order", None, STORAGE + "."),
    ("a layout made by the last release survives the update", "a card moved, hidden or dragged stays so after a rebuild and a restart",
     STORAGE + ". The app's own layout key (overview.layout, AppOverview.swift) is unchanged since 0.91.0."),
    ("the page's own Park and Wake buttons are still the app's", None, PAGE_ONLY + ": the page's buttons reached the app through AppBridge.swift's message handler, which went."),
    ("a thought left in the page shows once at the top of the Overview", None, STORAGE + "."),
    ("the page's own queue is hidden while the app draws it and is the page's again when it does not", None, PAGE_ONLY + ": GarrickContextNative and syncPage left AppContext.swift."),
    ("a page queue left open when the app takes over is closed and the page takes clicks", None, PAGE_ONLY + ": GarrickContextNative and syncPage left AppContext.swift."),
    ("Settings taken over while the page's dialog is open closes it and opens the window", None, PAGE_ONLY + ": settingsOver and syncPage left AppSettings.swift."),
    ("the app's test for names alike is the page's", None, PAGE_ONLY + ": the page's test (MANAGE_JS in status.py) is not loaded; the app's own test is held by tests/test_dialogs_identity.py."),
    ("Reset view stays reset after the next page load", None, NO_LOAD + ": the page's old layout is never read (importLayout left AppWork.swift, decision 3)."),
    ("the graph's following is carried over once and set on the page", None, STORAGE + ": tellPageFollows left AppSettings.swift."),
    ("a tab chosen in the app is the app's own and the page is not told", "the tab row turns on with no page", BRIDGE + ": there is no page to tell."),
    ("Settings from the head never opens the page's dialog", "P7h: a second try at Settings with no document names the log",
     "There is no page dialog to open (P7b); with no document the head's Settings asks the helper again and, at the second try, names the log (AppHead.swift's openSettings)."),
    ("the page's theme and thought are read once and kept by the app", None, STORAGE + "."),
    ("Commit them keeps the page's Undo while a page is loaded", "P7c: Commit them draws its note and Undo with no page",
     PAGE_ONLY + ": Commit them is the app's own button with its own note and Undo (P7c, AppNeeds.swift)."),
    ("on the page a click opens a row's card and resting the pointer opens none", "a click opens a row's card and hover only lights it", PAGE_ONLY + "."),
    ("on the page a one-job project's row has the button", "a one-job project has the button and a separate-jobs project has none", PAGE_ONLY + "."),
    ("the app's rename plan says what the page's dialog says and an app without it gets the page's dialog", "the app's rename shows its plan before it writes and cancel writes nothing",
     PAGE_ONLY + ": the page's dialog (GarrickManage in status.py) is not loaded, and AppDialogs.swift's dialogs read the helper's document (AppManage.swift), not the page."),
    ("one click sends one request", "a native tick is one request and a refused one puts the box back",
     PAGE_ONLY + ": the page's tick reached the app through AppBridge.swift's message handler, which went; the app's own tick is the one."),
    ("a waiting button reaches only its own row", "Waiting on you now is whole from the helper, with no page",
     CARD_READ + ": the app no longer presses the page's own buttons (NeedsModel's press went from AppNeeds.swift)."),
    ("the window has a smallest width", "P7b: at its least width the tab row and the head cut nothing",
     "The width was measured on the page's own Todo tab and head (TODO_ROWS, HEAD_FIT), which are not in the window since P7b (AppPage.swift deleted); "
     "the app's tab row and head are measured at the least width by the replacement."),
    ("the native tab says what the page tab says", "the flat todo list holds one line for each action at the least width and at 1280, light and dark",
     PAGE_ONLY + ": the page's Todo tab (PAGE_TODO_LINES) is not loaded, so there is nothing to compare the app's tab with (AppTodo.swift's lines() is the one list)."),
]
