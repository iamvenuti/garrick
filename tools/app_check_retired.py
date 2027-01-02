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
              "(P7a: liveAskBuild() went from AppLive.swift, and rebuild() with AppPage.swift), so no two builds can race in the window.")
NO_BUILD = ("The app's build after an action's reply (liveAskBuild() in AppLive.swift, and rebuild() in AppPage.swift) went in P7a: no "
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
    ("on the page a one-job project's row has the button", "every project has Resume and Open, one job or separate jobs", PAGE_ONLY + "."),
    ("the app's rename plan says what the page's dialog says and an app without it gets the page's dialog", "the app's rename shows its plan before it writes and cancel writes nothing",
     PAGE_ONLY + ": the page's dialog (GarrickManage in status.py) is not loaded, and AppDialogs.swift's dialogs read the helper's document (AppManage.swift), not the page."),
    ("one click sends one request", "a native tick is one request and a refused one puts the box back",
     PAGE_ONLY + ": the page's tick reached the app through AppBridge.swift's message handler, which went; the app's own tick is the one."),
    ("a waiting button reaches only its own row", "Waiting on you now is whole from the helper, with no page",
     CARD_READ + ": the app no longer presses the page's own buttons (NeedsModel's press went from AppNeeds.swift)."),
    ("the window has a smallest width", "P7b: at its least width the tab row and the head cut nothing",
     "The width was measured on the page's own Todo tab and head (TODO_ROWS, HEAD_FIT), which are not in the window since P7b (AppPage.swift deleted); "
     "the app's tab row and head are measured at the least width by the replacement."),
    ("the head says the older of the page's time and the helper's", "the head says the helper's time and role and the theme is the app's, with no page",
     "No page is loaded to have a time (P7b: pageBuiltMs left AppHead.swift, and the head's state has no pageBuilt); the head says the helper's time alone."),
    ("the native tab says what the page tab says", "the flat todo list holds one line for each action at the least width and at 1280, light and dark",
     PAGE_ONLY + ": the page's Todo tab (PAGE_TODO_LINES) is not loaded, so there is nothing to compare the app's tab with (AppTodo.swift's lines() is the one list)."),
]


# The cases kept with a new name, because the old one named the page (0.97.0, P7e): the old name and the new. What each keeps and what it
# dropped is in its docstring.
MOVED = [
    ('a helper of another protocol sends the app back to the page', 'a helper of another protocol is not started again'),
    ('without a helper the page fills the menu', 'without a helper an action is still answered'),
    ('a search in the apps threads list shows what the pages search shows', 'a search in the apps threads list finds and keeps its word'),
    ('park and wake in the apps list are the web buttons request', 'park and wake in the apps list send one request'),
    ('the app draws your work and the page hides its card', 'the app draws your work from the helper'),
    ('a launcher change reaches the apps lists', 'an app installed or removed reaches the apps lists'),
    ('a machine with an outbox keeps the pages todo tab', 'a machine with an outbox keeps the apps todo tab'),
    ('a native tick is the web ticks request and a refused one puts the box back', 'a native tick is one request and a refused one puts the box back'),
    ('a click on a name opens the note the page link opens', "a click on a name opens the line's note at its place"),
    ('find started in one surface shows in each', 'find started in the menu or the panel shows in both'),
    ('the counts are the same on the page, the menu, the panel and the icon', 'the counts are the same in the owner, the menu and the panel'),
    ("one action's feedback is the same in the page and the view", "one action's feedback is the same in the owner and the view"),
    ("the app's rename sends the web dialog's request once and undo puts it back", "the app's rename sends one request and undo puts it back"),
    ("each dialog the app draws sends the web dialog's request once", 'each dialog the app draws sends its request once'),
    ("Settings opens with ⌘, in a window of its own and the page's dialog stays shut", 'Settings opens with ⌘, in a window of its own'),
    ("Status is drawn by the app and the page's own tab is hidden", 'Status is drawn by the app from the document'),
    ('Status, stays chosen after Run now and a page rebuild', 'Status, stays chosen after Run now'),
]

# The cases P7e adds: what only the page told the app, now told by the helper (P7b's two findings while the cases were moved).
RETIRED += [("Status, the attention switch is kept across a start", "Status, Show everything is kept across a start", "The switch is Show everything since 0.116.0 (#1074).")]
ADDED = ["Next: a line is marked as next from its menu",      # 0.117.0 (#1082)
         "Next: Not next takes the mark off",      # 0.117.0 (#1082)
         "Next: a mark that waits for the server shows as asked",      # 0.117.0 (#1082)
         "Next: with older tools there is no mark",      # 0.117.0 (#1082)
         "Next: a thread's row has its next step, or that none is chosen",      # 0.117.0 (#1082)
         "Next: a Join says which thread the project opens",      # 0.117.0 (#1082)
         "Next: the mark agrees with the helper and the file",      # 0.117.0 (#1082)
         "Dock icon: the row and its choices in Settings",      # 0.117.0 (#1085)
         "Dock icon: the number is the total, or none",      # 0.117.0 (#1085)
         "Dock icon: a tick changes the number at once",      # 0.117.0 (#1085)
         "Dock icon: the day changes the number",      # 0.117.0 (#1085)
         "Dock icon: the number agrees with the helper and the file",      # 0.117.0 (#1085)
         "Dock icon: Keep Garrick in the Dock changes only a closed window",      # 0.117.0 (#1085)
         "Dock icon: the row says what macOS allows",      # 0.118.0 (#1090)
         "Dock icon: the row that waits for macOS is one line that reads well",      # 0.118.0 (#1090)
         "Dock icon: a yes that macOS shows a moment later is read again",      # 0.118.0 (#1090)
         "a tick that waits keeps its box and is not drawn as done until it is saved",      # 0.118.0 (#1089)
         "Dock icon: a change in System Settings shows when Garrick comes forward",      # 0.118.0 (#1090)
         "Dock icon: a notice asks macOS for what the number needs",      # 0.118.0 (#1090)
         "Dock icon: on at the start, macOS is asked then",      # 0.118.0 (#1090)
         "Dock icon: each answer of macOS is read as it is",      # 0.118.0 (#1090)
         "Settings, Walls, on trial shows what the trial found",      # 0.117.0 (#1084)
         "Settings, Remote access asks before it ends the sessions of a connection",      # 0.117.0 (#1083)
         "Settings, a second box of a zone never sends the first one's old value",      # 0.116.0, the outside review
         "Settings, a warning that cannot be read turns nothing on",      # 0.116.0, the outside review
         "Settings, quick changes of Never archive end on the last",      # 0.116.0, the outside review
         "Settings, no button puts back a default that does or spends more",      # 0.116.0, the outside review
         "Settings, the page says what is so and what it costs",      # 0.116.0, the outside review
         "Settings, the last release's app writes no default over a choice",      # 0.116.0 (#1072)
         "Settings, each section has at most seven rows before More choices",      # 0.116.0 (#1072)
         "Settings, no section shows a path, a command, a port or a key",      # 0.116.0 (#1072)
         "Settings, a link to a row opens the fold it stands in",      # 0.116.0 (#1072)
         "Settings, More choices says what differs, and a row goes back to its default",      # 0.116.0 (#1072)
         "Settings, Walls, asks about a service only under On",      # 0.116.0 (#1070)
         "Settings, Walls, keeps the faults in front",      # 0.116.0 (#1070)
         "Finder, a link with files is read and one bad file refuses it",      # 0.114.0 (#1055)
         "Finder, a tab that did not take the file says why",      # 0.114.0 (#1055)
         "Start here, set up: the line stands above the steps until it is done",      # 0.115.0 (#1065)
         "Start here, set up: a button for each assistant app this Mac has",      # 0.115.0 (#1065)
         "Start here, set up: the button sends the case alone, and a link that fails leaves the words",      # 0.115.0 (#1065)
         "Start here, set up: an older core leaves the card as it was",      # 0.115.0 (#1065)
         "Finder, every refusal of a file brings the window forward",      # 0.115.0 (#1064)
         "Finder, a file taken after another was refused leaves the reason in front",      # 0.115.0 (#1064)
         "Finder, a file taken late leaves cmux in front",      # 0.115.0 (L1 of the review)
         "Finder, an older action script opens the folder and says the file was left out",      # 0.114.0 (#1055)
         "ask with no assistant holds no key until one is installed",      # 0.113.0 (#1042)
         "Settings, Ask with no assistant dims its rows and says why",      # 0.113.0, the design verdict
         "Settings, Ask with no deny list dims its rows and says why",      # 0.113.0, the design verdict
         "Settings, Ask switched off dims its rows",      # 0.113.0, the design verdict
         "Status, a missing backup or nightly job is said, with Not now",      # 0.114.0 (#1057)
         "B1: an app as new as its folder asks about the band at launch and at Refresh",      # 0.114.0 (#1056)
         "B1: an app that waits or builds itself asks nothing about the band",      # 0.114.0 (#1056)
         "ask with its files or its deny list gone says why",      # 0.113.0 (#1042)
         "ask switched off stays off",      # 0.113.0 (#1042)
         "sessions: an action that waits is drawn whole in Ask",      # work-01120 (#1018)
         "sessions: a no at the Mac reaches the hold through page_action.py",      # work-01120 (#1018)
         "sessions: the card has the switch for work",      # work-01120 (#1018)
         "D1: an old sign of the home server is one row until a new one comes",      # daily-01110 (#931)
         "Settings, Remote access has the same row for every zone, open and walled",      # voice-01100 (#1014)
         "Settings, Remote access shows a connection's switches, and a reader",      # voice-01100 (#1014)
         "Settings, Remote access draws an older extra as it was",      # voice-01100 (#1014)
         "a stale Explore waits until Explore is next seen",      # check-01070 (#938)
         "Status, the list of jobs shows titles and keeps the technical name under them",      # faults-01080 (#992)
         "#947: no changed question, no line on the Context tab",      # faults-01080 (#947)
         "#947: each place says its own number of changed questions",      # faults-01080 (#947)
         "#947: Check these now says it is checking and a run that does not finish keeps the line",      # faults-01080 (#947)
         "#947: Check these now runs the check alone and its end clears the checking words",      # faults-01080 (#947)
         "#994: the drafts to settle are listed, none, one and three",      # revise-01090 (#994)
         "#994: Compare says in words what a draft takes out and puts in",      # revise-01090 (#994)
         "#994: an original that changed is replaced only on a second press",      # revise-01090 (#994)
         "#994: a draft whose original is gone can only be discarded",      # revise-01090 (#994)
         "#994: Replace, Discard and Undo each make one commit",      # revise-01090 (#994)
         "#994: a long change scrolls under the buttons and the window keeps its height",      # revise-01090 (#994)
         "X2: what Garrick could not tidy is one closed line that counts nowhere",      # context-01070 (#970)
         "X2: a row of the closed line sends its answer and keeps what a refusal said",
         "X2: what the night tidied is listed with Undo and a long page says its new page goes",
         "X2: Older pages has the tidy switch with the night's limit under it",
         "Settings, Tell my phone is off until a chat is paired and sends its own verb",      # away-01060 (#966)
         "Settings, Remote access lets a connection start a session only when it is turned on",      # away-01060 (#952)
         "Settings, an update with nothing left to do says All good and nothing more",      # update-01050 (#955)
         "Settings, an update with one thing to do shows one line and its button",
         "Settings, an update's Details hold every line of the report",
         "Settings, the full report of the last update is there after a restart",
         "K1: clicking each shortcut field starts recording and saves the next keys",
         "L2: Older pages has a switch for related notes that sends `related` through the settings verb",
         "T1: Your work shows recorded time, list price and a check on the right thread",
         "P7b: the lists open work as Settings says, and Find has its names",
         "M1: with no Todo list the other tabs are drawn",          # the 0.97.0 review
         "P7c: Tidied for you is drawn and its Undo is answered",   # the 0.97.0 design gate
         "the Guide opens in two parts, with Reference folded",      # docs-01050 (D2, #957); the part was called Advanced before 0.116.0 (#1067)
         "a search of the Guide covers both parts and lists Use Garrick first",
         "a link to a pointer page opens it in the Guide's window",
         "Start here ticks each step and goes when all four are done",     # docs-01050 (D5, #959)
         "closing Start here is kept in the workspace",
         "a workspace with a wrapped piece of work never shows Start here",
         # P7f: the three mixed-version states, each through --app-from (the first and the third run only under it)
         "P7f: the last release's app with this tree's helper and page_action",
         "P7f: this app with the last release's helper draws without the new parts",
         "P7f: an update from the last release with the app rebuild left for later",
         # rests-0980 (0.98.0): the Low findings of 0.97.0's confirmation, held by cases (tools/app_check_rests.py)
         "A3: a quit while a kept document waits leaves a digest that matches its file",
         "A3: the one-time move deletes the old value only after the files are written",
         "A2: on an unread outbox the Overview's Todo lines offer no tick and say why",
         "A1: the hourly start holds four starts an hour, then waits for the next",
         "A1: a start that throws drops the tidy-ups a Refresh asked",
         "G3: Settings, About draws each extra installed, healthy and what it sends",      # extras-0980 (0.98.0)
         # context-0990 (0.99.0, #900): the Context queue (tools/app_check_context.py)
         "C1: a wall finding leaves the queue only when a check says it is gone",
         "L9: a wall finding the check still finds and cannot show offers the place's hand-over",
         "K1: the queue has the keyboard on each question and words being typed keep it",
         "C2: the numbers shown run from one and the key picks the answer with that number",
         "C3: many findings of one kind are one card after the walls and open one by one",
         "C3: a group's hand-over names files only and says how many it takes",
         "C3: Not now on a group puts off the findings that are there and no later one",
         # remote-0990 (0.99.0)
         "Settings, Remote access shows the address with /mcp and Copy copies exactly it",
         "Settings, Remote access names each connection and Revoke asks by name",
         "Settings, Remote access gives one connection several walled zones, each after its notice",      # remote-01000 (#908)
         # app-0990 (0.99.0): tools/app_check_threads099.py, and the last in app_check_settings.py
         "the graph follows the zone opened on the Threads card while the setting is on",
         "the Threads card goes in by one step for each level",
         "the find field's cross and Escape empty it",
         "a cmux that refuses says what to do and the message stays",
         "the Ask window moves up to stay on its screen",
         "an Ask window too tall for its screen is cut and the exchange scrolls",
         "Settings, About says in one line that the band is older and has one row for updates",
         # update-01000 (0.100.0): tools/app_check_update.py
         "U1: About says the app was updated, and Restart holds for an open question",
         "U1: an update asks the app to quit, and it stays for an open question or dialog",
         # app-01040 (#933): tools/app_check_update.py
         "A1: an app older than a folder the update recorded builds itself after one Refresh and asks its relaunch",
         "A1: an app already built from the folder offers the restart and builds nothing",
         "A1: an app older than a folder no update recorded says the command and builds nothing",
         # app-01040 (#946): tools/app_check_settings.py
         "Settings, the dictation key message names the pane of the version and opens it",
         "K3: Walls counts the reads the guard gave up on, under Watch and On and only above zero",
         # guide (#936): tools/app_check_shell.py
         "every page of the Guide opens from its contents",
         "N1: the Context pane with none says why and offers one button",      # todo-01060 (#969)
         "N1: the Context pane with partial says why and offers one button",
         "N1: the Context pane with partial with questions says why and offers one button",
         "N1: the Context pane with fault says why and offers one button",
         "N1: the Context pane with empty says why and offers one button",
         "N1: the Context pane with with questions says why and offers one button",
         "N1: the Context pane with looking says why and offers one button",
         "N1: the Context pane with failed says why and offers one button",
         "N1: a Context pane that has not read the list offers to try again",
         "N1: Look now sends one request with no field and Try again reads again",
         "N1: after Look now the list appears without a restart",
         "Status, a healthy workspace shows one line",      # 0.116.0 (#1074)
         "Status, what is wrong shows with Show everything off",      # 0.116.0 (#1074)
         "Status, a link shows a card that is left out",      # 0.116.0 (#1074)
         "Status, Show everything is kept across a start",
         "N1: the Context pane with not read says why and offers one button",      # 0.120.0 (C1)
         "A1: Settings, About says an old Garrick and offers to check or to tell",      # 0.120.0 (A1)
         "A1: Status says an old Garrick with its two buttons"]      # 0.120.0 (A1)

# Every case that read the page when P7e started, by its name then: each is retired above, moved under a new name, or kept under its name
# with the page taken out of it (the pins test holds each to one of the three).
PAGE_CASES = [
    'edit survives a build',
    'it survives a loss of focus',
    'one click sends one request',
    'an older build that finishes last loses',
    'a dialog holds the page',
    'a drag holds the page',
    'a saved setting does not hold the page',
    'a search typed and cleared or left does not hold the page',
    'a refusal only says how to see the newer page',
    'a refusal under typed text says how to see the newer page',
    'ticks waiting survive a build',
    'three builds make one load',
    'nothing to lose loads as before',
    'a saved action builds at once',
    'a reply that is not saved builds with the check',
    'a clock set back does not pass over new pages',
    "the menu and the panel say the page's rows",
    'the helper starts and the menu reads its document',
    'a note edited with the window closed shows in the menu',
    'a helper of another protocol sends the app back to the page',
    'without a helper the page fills the menu',
    'the menu keeps the choices the page stored',
    'the update from the last release keeps the saved choices',
    'a reply that never comes ends lost and the zone is free',
    'a restart in the middle shows the end once',
    'the same reply twice is applied once',
    'the app and the web Overview agree a zone is busy',
    'an older app with the new page still acts',
    "a new app with an older page leaves the page's own state alone",
    'a search in the apps threads list shows what the pages search shows',
    'park and wake in the apps list are the web buttons request',
    'a cmux session reaches the apps lists with no note changed',
    'the app draws your work and the page hides its card',
    'a late tab from the page does not overwrite the tab the app chose',
    'the app draws waiting on you now and the page hides its card',
    'a launcher change reaches the apps lists',
    'the app draws the tab row and the todo tab',
    'an older app gets the pages todo tab and row',
    'a page that does not say its tabs keeps its own row',
    'a native tick is the web ticks request and a refused one puts the box back',
    'native todo and web overview agree a zone is busy',
    'a click on a name opens the note the page link opens',
    'a helper that stops with the tab on gives the page its tab back',
    'explore keeps its zone, its preview, its open action and its count in its own view',
    'find started in one surface shows in each',
    'the counts are the same on the page, the menu, the panel and the icon',
    "one action's feedback is the same in the page and the view",
    'a graph choice made on the page is read in the explore view',
    "the app's rename shows its plan before it writes and cancel writes nothing",
    "the app's rename sends the web dialog's request once and undo puts it back",
    "the app's rename plan says what the page's dialog says and an app without it gets the page's dialog",
    "each dialog the app draws sends the web dialog's request once",
    'a held return confirms nothing and a page message does not replace a dialog',
    'the Overview is one surface',
    'every tab shows the same one head',
    "the head's built words follow the page shown",
    "the head's buttons refresh, open the graph and settings",
    'Settings left open by a page that loads again gives the app its Overview back',
    "Reset view clears the app's Overview layout",
    "the head's graph button goes to the card when there is one, else the window",
    "the head's theme buttons switch the app and the page",
    'a card moved, hidden or dragged stays so after a rebuild and a restart',
    'the layout the page kept is read once, and a layout that cannot be read gives the default order',
    "the Waiting card keeps its buttons when the page's saved layout put it on another tab or hid it",
    'a click on a waiting row acts only when its first button is a link',
    'a layout made by the last release survives the update',
    "the page's own Park and Wake buttons are still the app's",
    'a thought left in the page shows once at the top of the Overview',
    'the graph switch takes the card off and is kept',
    "every row of Waiting on you now has the page's buttons in the accessibility tree",
    "the app draws the context queue place by place from the helper's document",
    "the page's own queue is hidden while the app draws it and is the page's again when it does not",
    'a page queue left open when the app takes over is closed and the page takes clicks',
    "a hidden queue and the day's picker take no keys",
    'P7a: a press, a Refresh and a saved action start no build',
    'P7b: a broken page in place is never read and every tab is drawn',
    "Settings opens with ⌘, in a window of its own and the page's dialog stays shut",
    "Settings, Opening work, is read from the document and sends the page's request",
    "Settings, Look, is read from the document and sends the page's request",
    'Settings, Remote access with an address of its own sends that way and never a relay',
    "Settings taken over while the page's dialog is open closes it and opens the window",
    'an Overview row to the repositories opens Status at that card',
    "the app's test for names alike is the page's",
    'Reset view stays reset after the next page load',
    "the graph's following is carried over once and set on the page",
    "a tab chosen in the app is the app's own and the page is not told",
    "Settings from the head never opens the page's dialog",
    "the page's theme and thought are read once and kept by the app",
    "the inboxes' row is drawn once when the page and the helper count it differently",
    "Commit them keeps the page's Undo while a page is loaded",
    'Commit them commits its own zone when two zones say the same',
    "Status is drawn by the app and the page's own tab is hidden",
    "Status, Fix sends the page's request",
    'Status, stays chosen after Run now and a page rebuild',
    "Status, the job and pill icons are the page's",
    "a one-job project's button is right on the first paint",
    "a project's fold in the threaded todo view survives a relaunch",
    "on the page a click opens a row's card and resting the pointer opens none",
    "on the page a one-job project's row has the button",
]
