#!/usr/bin/env python3
"""Run one shard of the suite, as CI does: `python3 tests/shard.py 2/4`.

CI splits the test modules into shards that run side by side. This script
lists the modules the way `unittest discover` finds them, and deals them out by
the run times in `shard-times.json` beside it: the slowest module first, each to
the shard with the least time so far. A module with no recorded time still runs:
it counts as the median time, goes to the lightest shard once the timed ones are
placed, and starts first in its shard, since an unknown module may be a slow one.
So every module runs in exactly one shard, and a new one needs no list to edit.
A run says how many of its modules have no recorded time; refresh the file from
a full CI run's logs with --merge-times when that number grows.

    python3 tests/shard.py 2/4            run shard 2 of 4, then print each module's time
    python3 tests/shard.py 2/4 --jobs 3   the same, three modules at a time, each in a process
                                          of its own, as CI runs it
    python3 tests/shard.py --list 2/4     name the modules in shard 2 of 4
    python3 tests/shard.py 2/4 --os linux   the second Linux shard of four: CI runs the modules that need
                                          macOS (MACOS_ONLY) apart, with --os macos; --os also splits
                                          a --touched list
    python3 tests/shard.py --touched FILE...
                                          print the modules a pull request that changes FILE... runs, or ALL
    python3 tests/shard.py --touched-from BASE HEAD
                                          the same, for the files git diff BASE...HEAD names
    python3 tests/shard.py --branch-matrix BASE HEAD
                                          the jobs of a branch pull request from BASE to HEAD, as tests.yml
                                          takes them: Linux only
    python3 tests/shard.py --left-for-release BASE HEAD
                                          what that pull request leaves for the release one: what needs a Mac
    python3 tests/shard.py --run MODULE... --jobs 3
                                          run just those modules
    python3 tests/shard.py --should-rerun JOBS.json ATTEMPT
                                          exit 0 when the run's only failures are runners not acquired
    python3 tests/shard.py --watch-rerun REPO SHA EVENT
                                          wait for the Tests, Acceptance and Wall diff runs of SHA and rerun
                                          their lost runners
                                          (.github/workflows/rerun.yml)
    python3 tests/shard.py --merge-times LOG...
                                          write the times a run printed into shard-times.json

`python3 -m unittest discover -s tests` still runs everything. Standard library only.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import threading
import time
import traceback
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIMES = HERE / "shard-times.json"
# What `unittest discover` loads with its default pattern, test*.py.
MODULE = re.compile(r"test\w*\.py$")
# The line a run prints for each module, and --merge-times reads back.
TIME_LINE = re.compile(r"shard-time (\w+) (\d+(?:\.\d+)?)")


# Which test modules a changed file runs on a branch pull request. A path ending in "/" is a
# folder. A source file also runs the modules named for its stem: x.py runs test_x and test_x_*.
# A changed test module runs itself. Any other changed file runs the full suite, so a file the
# map does not know fails closed. Release pull requests and main always run the full suite.
TOUCH_MAP = {
    # The wall check: a change to it runs every module that tests a wall, not only test_check*.
    "template/System/tools/check.py": ["test_walls_cases", "test_staged_paths", "test_pathspec_commit", "test_decide",
                                       "test_zones", "test_allow_ledger", "test_merge_hooks", "test_check_history",
                                       "test_check_concise", "test_wall_runs", "test_wall_common", "test_refusals", "test_zone_files",
                                       "test_update_zone_files", "test_zone_file_commits", "test_zone_file_app",
                                       "test_wall_paths", "test_zone_paths"],
    "install.py": ["test_merge_hooks"],
    # The history mover (#502) and the guard behind "compact the meetings" (#479).
    "template/System/tools/history.py": ["test_history", "test_history_workspace", "test_nurture_history",
                                         "test_check_history", "test_briefing"],
    "template/System/skills/meetings/compact.py": ["test_meetings_compact"],
    "tests/walls/cases.md": ["test_walls_cases"],
    "extras/status/questions_panel.py": ["test_questions_panel", "test_decisions", "test_question_transaction",
                                         "test_status", "test_page_action", "test_context_card"],
    "extras/status/finding_queue.py": ["test_finding_queue", "test_context_card", "test_decisions", "test_page_action", "test_walls_page"],
    "update.py": ["test_update", "test_merge_hooks", "test_update_telegram", "test_update_logins"],
    "extras/status/page_action.py": ["test_page_action", "test_finding_queue", "test_operations", "test_walls_page", "test_notes",
                                     "test_failure_words", "test_failures_plain", "test_page_route", "test_settings_actions", "test_settings_ui",
                                     "test_new_session"],
    "template/System/skills/intake/intake.py": ["test_intake", "test_notes", "test_notes_process", "test_inbox_run", "test_reading"],
    "template/System/skills/intake/process_notes.py": ["test_notes_process"],
    "template/System/skills/intake/reference/unattended.md": ["test_reading"],
    "extras/jobs/fetch_job.py": ["test_fetch_job", "test_jobs"],
    "extras/jobs/launchd/garrick.gr-fetch.plist": ["test_fetch_job", "test_jobs"],
    "extras/jobs/launchd/garrick.gr-sessions.plist": ["test_jobs"],
    "extras/jobs/launchers/": ["test_job_launchers", "test_update_logins"],
    "extras/jobs/launchd/": ["test_job_launchers", "test_update", "test_update_logins"],
    "extras/jobs/notes_job.py": ["test_notes_process", "test_jobs"],
    "extras/status/ask.py": ["test_ask", "test_ask_default", "test_failures_plain"],
    "extras/status/app/AppAskSupport.swift": ["test_ask_default", "test_failures_plain", "test_failure_words"],
    "extras/status/app/Garrick.swift": ["test_failures_plain", "test_failure_words"],
    "extras/status/channels.py": ["test_channels", "test_status", "test_page_action", "test_operations"],
    "extras/status/engine.py": ["test_channels", "test_ask", "test_ask_agent", "test_ask_default"],
    "extras/jobs/headless-settings.json": ["test_ask_default", "test_jobs"],
    "extras/status/engine_guard.py": ["test_channels"],
    "extras/status/inbox_run.py": ["test_inbox_run", "test_page_action", "test_decisions"],
    "extras/status/inbox_guard.py": ["test_inbox_run"],
    "extras/status/engine_cmd.py": ["test_channels"],
    "extras/status/hold.py": ["test_channels"],
    "extras/status/hold_tools.py": ["test_channels"],
    "extras/status/channel_state.py": ["test_channels", "test_telegram"],
    "extras/status/exchanges.py": ["test_telegram"],
    "extras/status/dispatcher.py": ["test_telegram"],
    "extras/status/telegram_delivery.py": ["test_telegram", "test_phone_notice"],
    "tests/test_phone_notice.py": ["test_phone_notice"],
    "extras/fetch/telegram_receiver.py": ["test_telegram", "test_update_telegram"],
    "extras/status/status.py": ["test_status", "test_shared_state", "test_finding_queue", "test_context_card", "test_status_finder",
                                "test_status_graph_flat", "test_status_graph_ignored",
                                "test_status_more", "test_status_work", "test_needs_you_rows", "test_settings_ui",
                                "test_new_session", "test_view_model", "test_usage_counts"],
    "template/System/tools/view.py": ["test_view_model", "test_status", "test_status_more", "test_status_work",
                                      "test_todo_skips", "test_outbox", "test_context_card", "test_needs_you_rows",
                                      "test_inbox_run", "test_knowledge_skill", "test_status_graph_ignored", "test_status_graph_flat"],
    "template/System/tools/view_todo.py": ["test_view_model", "test_todo_skips", "test_status"],
    "tests/old_status_reads_0770.py": ["test_view_model"],
    "template/System/tools/usage.py": ["test_usage_report"],
    "extras/status/usage_counts.py": ["test_usage_counts"],
    "extras/status/settings_guard.py": ["test_settings_ui", "test_settings_actions"],
    "extras/status/agents_working.py": ["test_agents_working", "test_phone_notice"],
    "extras/status/app/": ["test_shared_state", "test_status_finder", "test_status_graph_flat", "test_status_more", "test_new_session"],
    "tests/shard.py": ["test_shard"],
    "tests/acceptance/": ["test_acceptance", "test_app_check"],
    "tests/shard-times.json": ["test_shard"],
    "docs/": ["test_docs", "test_docs_limits"],
    "template/System/skills/": ["test_skills", "test_docs"],
    # A skill split into references (#941): each wall rule once, in the file its request loads (#1046), and each phrase leads to a file. Its readers too.
    "template/System/skills/meetings/": ["test_skills", "test_docs", "test_skill_split", "test_meetings", "test_autonomy",
                                         "test_onboarding", "test_recall_results", "test_work_in"],
    "template/System/skills/todo/SKILL.md": ["test_skills", "test_docs", "test_skill_split", "test_todo", "test_autonomy",
                                             "test_morning_brief"],
    "template/System/skills/todo/reference/": ["test_skills", "test_docs", "test_skill_split", "test_todo", "test_autonomy",
                                               "test_morning_brief"],
    "template/System/skills/intake/SKILL.md": ["test_skills", "test_docs", "test_skill_split", "test_names", "test_autonomy",
                                               "test_inbox_run", "test_rules_map", "test_reading", "test_install"],
    "template/System/skills/intake/reference/": ["test_skills", "test_docs", "test_skill_split", "test_names", "test_autonomy",
                                                 "test_inbox_run"],
    "tests/test_skill_split.py": ["test_skill_split"],
    "tests/old_todo_1050.py": ["test_wrap_tool"],
    "tests/walls/": ["test_walls_cases"],
    # The concept check (#654) and the pages it reads.
    "tests/concept_gate.py": ["test_concept_gate"],
    "names_move.py": ["test_names"],
    "tests/test_names.py": ["test_names"],
    # The memory index and the parked pointers (#664).
    "extras/hooks/parked_hint.py": ["test_parked_hint"],
    "tests/test_parked_hint.py": ["test_parked_hint"],
    "tests/test_memory_pointer.py": ["test_memory_pointer", "test_memory_budget"],
    "tests/test_memory_budget.py": ["test_memory_budget"],
    "template/System/skills/threads/reference/lifecycle.md": ["test_memory_pointer"],
    "docs/concepts.md": ["test_concept_gate"],
    "docs/decisions/": ["test_concept_gate"],
    "extras/hooks/read_guard.py": ["test_read_guard", "test_connector_guard", "test_decisions", "test_zone_guard", "test_settings_actions", "test_settings_ui"],
    "tests/read_guard_case.py": ["test_read_guard", "test_connector_guard", "test_decisions"],
    "tests/test_band_app.py": ["test_band_app"],
    "tests/test_jobs_note.py": ["test_jobs_note"],
}
# nurture-0780 (#661): a held history move retries instead of asking.
for _key in ("template/System/tools/history.py", "extras/status/finding_queue.py", "template/System/tools/nurture.py",
             "extras/jobs/nurture_sweep.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_history_hold"]
# nurture-0780 (#662): wall findings that look like an old note template.
for _key in ("template/System/tools/check.py", "template/System/tools/nurture.py", "extras/status/finding_queue.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_template_hint"]
# guard-0790 (#670, #671, #672): the guard hooks, found as the assistants name them.
for _key, _mods in (("extras/status/settings_guard.py", ["test_guard_hooks", "test_hook_path"]),
                    ("extras/hooks/read_guard.py", ["test_guard_hooks", "test_hook_path"]),
                    ("extras/status/page_action.py", ["test_guard_hooks"]),
                    ("update.py", ["test_guard_update", "test_hook_path"]),
                    ("docs/context.md", ["test_start_small"]),
                    ("README.md", ["test_start_small", "test_docs", "test_docs_limits", "test_using_the_app", "test_wrap"]),
                    ("template/System/tools/check.py", ["test_start_small"]),
                    ("template/System/tools/garrick_lib.py", ["test_start_small"]),
                    ("template/System/tools/history.py", ["test_start_small"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods
# docs-0830 (#709, #710): the retired-claims check reads every current page.
for _key in ("README.md", "install.py", "docs/", "docs/assets/adoption-ladder.html"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_retired_claims"]
for _key in ("docs/", "docs/using-the-app.md", "extras/status/guide.py", "install.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_using_the_app"]
# settings-0790 (#650): Settings' data has a reader in the core.
for _key, _mods in (("template/System/tools/view_settings.py", ["test_view_settings", "test_view_model", "test_status", "test_settings_ui"]),
                    ("tests/test_view_settings.py", ["test_view_settings"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods
for _key in ("extras/status/page_action.py", "update.py", "template/System/tools/machine.py", "template/System/tools/operations.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_band_app"]
for _key in ("extras/status/page_action.py", "template/System/tools/view_status.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_jobs_note"]
TOUCH_MAP["extras/status/app/AppWork.swift"] = ["test_app_snapshot", "test_app_live", "test_app_check"]
TOUCH_MAP["extras/status/app/AppNeeds.swift"] = ["test_app_snapshot", "test_app_live", "test_app_check"]
TOUCH_MAP["extras/status/app/AppScan.swift"] = ["test_app_snapshot", "test_app_live", "test_app_check", "test_live"]
for _key in ("template/System/tools/view.py", "extras/status/status.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_view_settings"]
# settings-0790 (#673, #674, #675): Settings as one grid, the read guard's list, plain words.
for _key in ("extras/status/status.py", "extras/status/settings_guard.py", "extras/status/settings_readguard.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_read_guard_list"]
for _key in ("extras/hooks/read_guard.py", "tests/read_guard_case.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_read_guard_list"]
TOUCH_MAP["tests/test_read_guard_list.py"] = ["test_read_guard_list"]
# app-01160 (#1070): the services Garrick knows by name, and the one question about one it does not.
for _key in ("template/System/tools/known_services.py", "template/System/tools/check.py", "extras/status/settings_guard.py", "extras/status/page_action.py",
             "extras/status/app/AppSettingsViews.swift", "tests/test_known_services.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_known_services"]
# #1072: Settings saves one row and says which value differs from Garrick's default.
for _key in ("template/System/tools/view_settings.py", "template/System/tools/fade.py", "template/System/tools/notifications.py", "extras/status/prefs.py",
             "extras/status/page_action.py", "extras/status/channels.py", "tests/test_settings_rows.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_settings_rows"]
# guard-01160: ordinary work under On.
for _key in ("extras/hooks/read_guard.py", "tests/read_guard_case.py", "template/System/skills/recall/SKILL.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_read_guard_ordinary"]
TOUCH_MAP["tests/test_read_guard_ordinary.py"] = ["test_read_guard_ordinary"]
# fixes-0800 (#685): the guard hooks check, and its fourth copy of the hook path reader.
for _key in ("template/System/tools/check.py", "extras/status/settings_guard.py", "extras/hooks/zone_guard.py",
             "extras/hooks/read_guard.py", "tests/test_guard_hooks_check.py", "update.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_guard_hooks_check"]
TOUCH_MAP["template/System/tools/check.py"] = TOUCH_MAP["template/System/tools/check.py"] + ["test_hook_path"]

# mornings-0800 (#686): one morning brief across the zones, from the band's ranking, sent by the todo sweep.
for _key, _mods in (("template/System/tools/next_up.py", ["test_morning_brief"]),
                    ("template/System/tools/notifications.py", ["test_morning_brief"]),
                    ("extras/jobs/todo_sweep.py", ["test_morning_brief", "test_todo"]),
                    ("install.py", ["test_morning_brief"]),
                    ("tests/test_next_up.py", ["test_morning_brief"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods
# tools-0820 (#702): the remote access manifest is held against the declared verbs and the shipped skills.
for _key in ("extras/remote/manifest.json", "extras/remote/tools/manifest.py", "template/System/tools/operations.py",
             "docs/extras/remote-access.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_manifest"]
# ops-0840 (#716): the commit record is settled from git, and every committing verb is held to it.
for _key in ("extras/status/page_action.py", "template/System/tools/operations.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_op_record", "test_op_record_perform", "test_op_record_scaffold"]
TOUCH_MAP["template/System/tools/scaffold.py"] = TOUCH_MAP.get("template/System/tools/scaffold.py", []) + ["test_op_record_scaffold"]
# fixes-0850 (#722): a git lock is waited out and gets its own words.
for _key in ("extras/status/page_action.py", "template/System/tools/operations.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_git_lock"]
# reload-0860: the app cases, and the switch the app takes for them.
for _key in ("extras/status/app/Garrick.swift", "extras/status/app/make-app.sh", "tools/app_check.py", "tools/app_compare.py", "tools/app_snapshot.py",
             "tests/test_app_check.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_check"]
# pending-0890 (#759): make-app.sh's fallback SDK, and the update's words for a failed rebuild.
for _key in ("extras/status/app/make-app.sh", "tests/test_make_app_sdk.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_make_app_sdk"]
TOUCH_MAP["update.py"] = TOUCH_MAP.get("update.py", []) + ["test_make_app_sdk"]
# pending-0890 (P1): what is in flight is the app's; the page draws from its snapshot.
# test_work_snapshot ran the page's WORK_JS and retired with it (0.98.0, P7l; tests/retired_gates.json).
TOUCH_MAP["extras/status/app/AppActions.swift"] = TOUCH_MAP.get("extras/status/app/AppActions.swift", []) + ["test_app_check"]
for _key in ("extras/status/app/AppActions.swift", "tests/test_app_actions.py", "tests/app_actions_harness/Stub.swift", "tests/app_actions_harness/main.swift"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_actions"]
# gates-0880: the snapshot of the app's menu and panel, and the window's least width.
for _key in ("tools/app_snapshot.py", "tools/app_check.py", "tests/test_app_snapshot.py", "extras/status/app/AppSnapshot.swift",
             "extras/status/app/AppDrive.swift", "extras/status/app/StatusApp.swift"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_snapshot"]
# overview-0901 (#780): the Overview as one surface, and the lists off in a normal launch.
for _key in ("tools/app_check.py", "tools/app_seed_overview.py", "extras/status/app/AppDrive.swift", "install.py", "tests/test_overview_surface.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_overview_surface"]
# overview-0910 (N4): the head the app draws.
for _key in ("extras/status/app/AppHead.swift", "extras/status/app/AppTodo.swift", "extras/status/app/AppBridge.swift", "extras/status/app/AppMainMenu.swift",
             "extras/status/status.py", "tools/app_check.py", "tests/test_overview_head.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_overview_head"]
# overview-0910 (N1): the Overview the app draws whole.
for _key in ("extras/status/app/AppOverview.swift", "extras/status/app/AppDriveOverview.swift", "extras/status/app/AppWork.swift", "extras/status/app/AppTodo.swift",
             "extras/status/app/AppBridge.swift", "extras/status/app/AppNeeds.swift", "extras/status/app/AppThreads.swift", "tools/app_check.py", "tests/test_overview_native.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_overview_native"]
# threads-0912: the source pins of the Threads card, its row's button and menu, and the zone fold.
for _key in ("extras/status/app/AppThreads.swift", "extras/status/app/AppWork.swift", "extras/status/app/AppDialogs.swift", "extras/status/app/AppDriveWork.swift",
             "extras/status/status.py", "tools/app_check_work.py", "tools/app_check_threads.py", "tests/test_work_rows.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_work_rows"]
# overview-0910 (N2): where the cards sit is the app's own.
for _key in ("extras/status/app/AppOverview.swift", "extras/status/app/AppWork.swift", "extras/status/app/AppPage.swift", "tools/app_check.py", "tests/test_overview_layout.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_overview_layout"]
# overview-0910 (E1): the graph card and its switch.
for _key in ("extras/status/app/AppExplore.swift", "extras/status/app/AppOverview.swift", "extras/status/app/AppDriveOverview.swift", "extras/status/app/AppHead.swift",
             "extras/status/app/AppPage.swift", "extras/status/app/AppBridge.swift", "extras/status/app/AppShared.swift", "extras/status/prefs.py",
             "extras/status/page_action.py", "extras/status/status.py", "template/System/tools/operations.py", "tools/app_check.py", "tests/test_graph_place.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_graph_place"]
# overview-0910 (release review): what the review's fixes hold.
for _key in ("extras/status/app/AppTodo.swift", "extras/status/app/AppHead.swift", "extras/status/app/AppOverview.swift", "extras/status/app/AppWork.swift",
             "tests/test_overview_review.py", "docs/extras/status-page.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_overview_review"]
# daily-01110 (D1, #931): the home server's sign of life, its reader, and who says it.
for _key in ("template/System/tools/server_sign.py", "template/System/tools/machine.py", "template/System/tools/check.py", "template/System/tools/notifications.py",
             "template/System/tools/finding_kinds.py", "extras/jobs/job.py", "extras/status/duties.py", "extras/status/status_rows.py",
             "extras/status/live.py", "tests/test_server_sign.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_server_sign"]
# daily-01110 (D2, #760): a value that changed keeps the earlier one with its date.
for _key in ("template/System/tools/correct.py", "template/System/tools/check.py", "template/System/tools/finding_kinds.py",
             "template/System/skills/threads/reference/correct.md", "tests/test_changed_fact.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_changed_fact"]
TOUCH_MAP["tools/app_check_server.py"] = ["test_app_check", "test_app_snapshot"]
TOUCH_MAP["tools/app_check_less.py"] = ["test_app_check", "test_app_snapshot"]
# app-01170 (#1082): a thread's next step in the app.
TOUCH_MAP["tools/app_check_next.py"] = ["test_app_check", "test_app_snapshot"]
# app-01170 (#1085): the number on the Dock icon.
TOUCH_MAP["tools/app_check_badge.py"] = ["test_app_check", "test_app_snapshot"]
TOUCH_MAP["extras/status/app/AppBadge.swift"] = ["test_app_check", "test_app_snapshot", "test_settings_native"]
# app-01180 (#1090): what macOS allows the icon and the notices.
TOUCH_MAP["extras/status/app/AppPermission.swift"] = ["test_app_check", "test_app_snapshot", "test_settings_native", "test_status_more"]
TOUCH_MAP["tools/app_check_turns.py"] = ["test_app_check", "test_app_snapshot"]
# overview-0910 (E2): which pages join two hubs of the graph.
for _key in ("extras/status/status.py", "tests/test_graph_joins.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_graph_joins"]
# overview-0910 (E4): a zone's graph is readable.
for _key in ("extras/status/status.py", "template/System/tools/view.py", "tests/test_graph_readable.py", "tests/test_status_graph_flat.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_graph_readable"]
# todo-0890 (T3): Explore's card is probed in a headless shell, render.Browser (first_paint.py retired in 0.98.0, P7l).
for _key in ("tools/render.py",):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_explore_card"]
# todo-0890 (T1): the app's own Todo tab and tab row, and the production-identity hold.
for _key in ("extras/status/app/AppTodo.swift", "extras/status/app/AppDrive.swift", "extras/status/app/AppBridge.swift", "extras/status/status.py",
             "extras/status/page_action.py", "tests/test_todo_identity.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_todo_identity"]
# todo-0912 (D1, #805): the Todo tab's Threaded view as one list.
for _key in ("extras/status/app/AppTodo.swift", "extras/status/app/AppDriveTodo.swift", "extras/status/app/AppDrive.swift", "tools/app_check_todo.py", "tools/app_check.py",
             "tests/test_todo_threaded.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_todo_threaded"]
for _key in ("extras/status/app/AppTodo.swift", "extras/status/app/AppActions.swift"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_actions", "test_app_check", "test_app_snapshot"]
# look-0940 (T1, #851): the Todo cases are counted by the two pins of the case list.
TOUCH_MAP["tools/app_check_todo.py"] = TOUCH_MAP.get("tools/app_check_todo.py", []) + ["test_app_check", "test_app_snapshot"]
# 0.113.0 (#1048): the scripted first day. It pays for a model; the module holds that nothing runs it by itself.
for _key in ("tests/acceptance/first_day.py", "tests/acceptance/first_day.sb", "tests/test_first_day.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_first_day"]
# callers-0980 (P7l): the page gates that retired, each named with its replacement.
for _key in ("tests/retired_gates.json", "tests/test_retired_gates.py", "tests/shard.py", "tests/shard-times.json", "tools/settings_controls.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_retired_gates"]
# status-0931 (T4, #842): the control list of the Settings window; against the last tag's window since 0.98.0 (P7l).
for _key in ("tools/settings_controls.py", "tests/test_settings_controls.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_settings_controls"]
# dialogs-0900 (D1): the dialogs the app draws, and the production-identity hold for their requests.
for _key in ("extras/status/app/AppDialogs.swift", "extras/status/app/AppBridge.swift", "extras/status/app/AppDrive.swift", "extras/status/status.py",
             "tests/test_dialogs_native.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_dialogs_native"]
for _key in ("extras/status/app/AppDialogs.swift", "extras/status/page_action.py", "tests/test_dialogs_identity.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_dialogs_identity"]
# swift-0870 (S1): the app is one file for each concern, named in extras/status/app/sources.txt. Each file maps to the
# modules Garrick.swift maps to, as the list itself and the helper that joins the files for the tests that read them.
_APP_DIR = Path(__file__).resolve().parent.parent / "extras" / "status" / "app"
_APP_MODS = list(TOUCH_MAP["extras/status/app/Garrick.swift"])
try:
    _APP_FILES = [n.strip() for n in (_APP_DIR / "sources.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
except OSError:
    _APP_FILES = []
for _name in _APP_FILES + ["sources.txt"]:
    _key = "extras/status/app/" + _name
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + [m for m in _APP_MODS if m not in TOUCH_MAP.get(_key, [])]
TOUCH_MAP["tests/app_source.py"] = list(_APP_MODS)
for _name in _APP_FILES + ["sources.txt"]:        # gates-0880: the snapshot test reads the files that draw the rows and their words
    TOUCH_MAP["extras/status/app/" + _name] = TOUCH_MAP.get("extras/status/app/" + _name, []) + ["test_app_snapshot"]
for _name in _APP_FILES + ["sources.txt"]:        # client-0880: the app's side of the read helper reads AppLive.swift and the files that call it
    TOUCH_MAP["extras/status/app/" + _name] = TOUCH_MAP.get("extras/status/app/" + _name, []) + ["test_app_live"]
for _key in ("tests/test_app_live.py", "extras/status/live.py", "tests/live_case.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_live"]
# links-0890 (#747): the links that open Obsidian, found by check.py, rewritten by nurture, offered once by the update.
for _key in ("template/System/tools/check.py", "template/System/tools/nurture.py", "update.py", "tests/test_obsidian_links.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_obsidian_links"]
# explore card (#791, #797): the Explore page in the Overview's card.
for _key in ("extras/status/status.py", "extras/status/app/AppExplore.swift", "tests/test_explore_card.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_explore_card"]
# Modules no mapped path reaches: they check the whole repository, so only the full suite runs them.
# extras-0980 (#872): one manifest per extra, its loader, the check's extras region, the generated page and Settings' extras rows.
for _key in ("template/System/tools/extra_manifest.py", "tools/extras_page.py", "docs/extras/index.md", "tests/test_extra_manifest.py",
             "extras/status/live.py", "template/System/skills/setup/SKILL.md",
             *("extras/%s/extra.json" % _n for _n in ("cmux", "fetch", "hooks", "jobs", "mods", "remote", "status"))):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_extra_manifest"]
for _key in ("template/System/tools/check.py", "template/System/tools/extra_manifest.py", "tests/test_check_extras.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_check_extras"]

# 0.108.0 (recover-01080, #932): the offer at "open X" reads what recall_sessions.py parses and writes through scaffold.py; its step is in open.md.
for _key in ("template/System/tools/recover.py", "template/System/tools/recall_sessions.py", "template/System/tools/scaffold.py",
             "template/System/tools/wrap_lock.py", "template/System/skills/threads/reference/open.md", "tests/recover_fixture.py",
             "tests/old_recall_sessions_01070.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_recover"]
# recall-01090 (#1007): the commands of a Codex script in a session's copy, and what the walls read of them.
for _key in ("template/System/tools/recall_sessions.py", "template/System/tools/recover.py", "tests/recover_fixture.py",
             "tests/test_codex_scripts.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_codex_scripts"]
# recall-01090 (#932): the hook after a compaction, which reads with recover.py and is told of in the threads and setup skills.
for _key in ("template/System/tools/notifications.py", "template/System/tools/recover.py", "template/System/skills/threads/reference/checkpoint.md",
             "tests/recover_fixture.py", "tests/test_compaction.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_compaction"]
for _key in ("update.py", "tests/test_update_compaction.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_compaction"]
# updater-01190 (0.119.0): a program that loads parts of itself waits for them in an update.
for _key in ("update.py", "tests/test_update.py", "tests/shared_install.py", "tests/test_update_parts.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_parts"]
for _key in ("update.py", "install.py", "tests/test_update.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_download"]

# finder-01140 (#1055): the Finder menu on files, its rules and words in Python and in Swift, and each row of the cmux table with a file.
for _key in ("extras/status/app/GarrickShared.swift", "extras/status/app/GarrickFinder.swift", "extras/status/app/StatusApp.swift", "extras/status/app/AppOpen.swift",
             "extras/status/page_action.py", "extras/cmux/desk.py", "template/System/tools/operations.py", "tests/test_cmux.py", "tests/test_finder_files.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_finder_files"]
for _key in ("extras/status/app/GarrickShared.swift", "extras/status/page_action.py", "tests/test_finder_files.py", "tests/test_finder_files_swift.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_finder_files_swift"]
TOUCH_MAP["tools/app_check_finder.py"] = ["test_app_check", "test_app_snapshot"]
# install-01150 (#1065): the script a person pastes, the harness that keeps a run of it in, and the tool that fills the released copy.
for _key in ("install.sh", "tests/install_sh_case.py", "tests/test_install_sh.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_install_sh"]
for _key in ("install.sh", "tools/release_script.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_release_script"]
# lock-01180 (#1089): a wrap and the app's actions take turns in a zone.
for _key in ("template/System/tools/wrap.py", "template/System/tools/wrap_lock.py", "template/System/tools/next_step.py", "extras/status/page_action.py",
             "extras/status/outbox.py", "tests/test_wrap_tool.py", "tests/test_wrap_app_lock.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_wrap_app_lock"]
TOUCH_MAP["extras/status/page_action.py"] += ["test_your_work", "test_work_files"]
# todo-01170 (#1082): whose line a link names, the mark of a thread's next step, and each program that writes or reads one.
_NEXT = ("test_owners", "test_next_step", "test_next_verbs", "test_next_wrap", "test_next_asked", "test_next_review", "test_next_sweep", "test_next_rename", "test_next_holds")
for _key in ("template/System/tools/next_step.py", "template/System/tools/work.py", "template/System/skills/todo/todo.py", "tests/test_owners.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + [*_NEXT, "test_todo", "test_page_action", "test_wrap_tool", "test_view_model"]
for _key, _mods in (("template/System/tools/garrick_lib.py", ["test_owners", "test_next_step"]), ("template/System/tools/check.py", ["test_owners", "test_next_review"]),
                    ("template/System/tools/view_work.py", ["test_owners", "test_next_step", "test_next_verbs"]), ("template/System/tools/view_todo.py", ["test_owners", "test_next_step"]),
                    ("template/System/tools/wrap.py", ["test_next_wrap"]), ("template/System/tools/scaffold.py", ["test_next_rename"]), ("template/System/tools/operations.py", ["test_next_verbs"]),
                    ("template/System/skills/intake/process_notes.py", ["test_next_notes"]), ("template/System/skills/intake/intake.py", ["test_next_notes"]),
                    ("template/System/tools/briefing.py", ["test_owners"]), ("template/System/tools/next_up.py", ["test_owners"]),
                    ("extras/status/todo_lines.py", ["test_next_step", "test_next_verbs"]), ("extras/status/page_action.py", ["test_next_verbs"]),
                    ("extras/status/outbox.py", ["test_next_verbs"]), ("extras/status/status_reads.py", ["test_owners"]),
                    ("extras/status/ask_scope.py", ["test_owners", "test_next_asked"]), ("extras/status/ask_tools.py", ["test_next_asked"]),
                    ("extras/jobs/whats_open.py", ["test_next_asked"]), ("extras/jobs/todo_sweep.py", ["test_next_sweep", "test_next_review"]),
                    *(("tests/%s.py" % _m, [_m]) for _m in (*_NEXT, "test_next_notes"))):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods

FULL_ONLY = {
    "test_autonomy", "test_check_conventions", "test_check_rules", "test_cleanroom",
    "test_cleanroom_worktree", "test_demo", "test_example", "test_git_env", "test_install",
    "test_jobs", "test_onboarding", "test_rules_map", "test_setup",
    "test_layout", "test_layout_control", "test_needs_card_buttons",
    "test_party_flags", "test_checkpoint", "test_cmux", "test_cmux_sidebar", "test_decide", "test_executor",
    "test_fetch", "test_knowledge_skill", "test_lib", "test_meetings", "test_memory_canary",
    "test_mod", "test_nested_checkout", "test_open_sections",
    "test_pathspec_commit", "test_reading", "test_refusals",
    "test_staged_paths", "test_walls_cases", "test_wiki_answers", "test_wrap",
}
# The modules that need macOS (C2, #943): a full run gives these to the macOS jobs and every other module to the Linux shards.
# Found by running all of them on ubuntu and comparing test and skip counts with a macOS run. A module belongs here when it
# skips or branches on Linux (the Swift compiler, the app, launchd, CoreServices, a disk that does not tell capitals apart) or
# fails there (file birth time, bytes a Mac's disk refuses, wall and channel tests that answer differently).
MACOS_ONLY = {
    "test_install_sh",      # install-01150 (#1065): install.sh is for a Mac, and runs inside macOS's sandbox
    "test_finder_files_swift",      # finder-01140 (#1055): GarrickShared.swift compiled alone
    "test_live_quiet",      # live-01130 (#1047): file events through CoreServices, as test_live's
    "test_app_actions", "test_app_check", "test_app_live", "test_ask", "test_channels", "test_check_conventions",
    "test_dialogs_identity", "test_failure_words", "test_fake_cmux", "test_install", "test_live", "test_machine_guard",
    "test_make_app_sdk", "test_new_session", "test_nurture_mac", "test_page_action", "test_read_guard", "test_remote_app_agent",
    "test_remote_context", "test_remote_settings", "test_settings_destinations", "test_skills", "test_status",
    "test_status_finder", "test_status_graph_flat", "test_status_graph_ignored", "test_status_more", "test_todo_identity",
    "test_update", "test_wall_runs", "test_walls_cases", "test_wrap", "test_zone_guard",
}
# A module whose source names something of the Mac, and yet runs the same on Linux: the same tests, none more skipped.
# test_shard holds that a module with such a name is in one of the two, so a new one is a decision, not an accident.
RUNS_ON_LINUX = {
    "test_band_app",                  # sandbox-exec is asked for on a Mac only: the same tests run without it
    "test_install_app",
    "test_app_hash", "test_app_snapshot", "test_check_extras", "test_cmux_sidebar", "test_context_native", "test_contract_launchers",
    "test_contract_settings", "test_dialogs_native", "test_explore_card", "test_extra_manifest", "test_graph_place",
    "test_first_steps", "test_jobs", "test_machine_checks", "test_needs_card_buttons", "test_notifications", "test_server_sign", "test_outside_home", "test_outside_parts",
    "test_phone_notice",
    "test_update_telegram",
    "test_job_launchers",
    "test_update_logins",
    "test_overview_head", "test_overview_layout", "test_overview_native", "test_overview_surface", "test_release",
    "test_remote_address", "test_remote_launchagent", "test_remote_state", "test_settings_native", "test_setup",
    "test_shard", "test_shared_state", "test_shell_native", "test_status_native", "test_status_no_page",
    "test_status_readers", "test_status_work", "test_todo_threaded", "test_update_app", "test_update_remote",
    "test_wall_paths", "test_work_rows", "test_zone_files",
}
# What names the Mac in a module's source. A skip or a call that needs the Mac itself (NEEDS_MAC) admits no exception.
MAC_SIGNS = re.compile(
    r"""[Dd]arwin|\b(?:swiftc|xcrun|launchctl|pluginkit|lsregister|osascript|sw_vers|ioreg|codesign|ditto|plutil|AppKit|Quartz|CoreServices)\b|app_check|app_snapshot|make-app\.sh|/Applications/|["']defaults["' ]""")
NEEDS_MAC = re.compile(
    r"""skip\w*\([^\n]*(?:darwin|xcrun|swiftc)|which\(["'](?:xcrun|swiftc)["']\)|\[["'](?:/usr/bin/)?(?:xcrun|swiftc|launchctl|osascript|codesign)["'],""")
# A change here can break anything: the full suite runs.
ALWAYS_FULL = (".github/", "tests/fixtures.py")
ALWAYS_FULL_NAMES = {"garrick_lib.py"}
RUNNER_LOST = "not acquired by runner"
# GitHub's note on a job it cancels because a newer push took over the concurrency group.
SUPERSEDED = "canceling since a higher priority"
# A lost runner is rerun on attempts 1 to 3, so a run has at most four attempts.
RERUNS = 3
# The workflows whose runs one watcher follows (C5, 0.105.0), and the polls after which one with no run did not start.
WATCHED = ("tests.yml", "acceptance.yml", "wall-diff.yml")
ABSENT_AFTER = 10
# The jobs of tests.yml that run no tests.
NOT_TEST_JOBS = {"Plan", "Tests", "Rerun a lost runner"}
# viewmodel-0810 (#650): the jobs folder and the launchd agents have a reader in the core.
for _key, _mods in (("template/System/tools/view_jobs.py", ["test_view_rest", "test_view_model", "test_status", "test_status_more", "test_jobs"]),
                    ("tests/test_view_rest.py", ["test_view_rest"]),
                    ("tests/old_status_reads_0800.py", ["test_view_rest"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods
for _key in ("template/System/tools/view.py", "extras/status/status.py", "docs/architecture.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_view_rest"]
TOUCH_MAP["extras/status/workspace_find.py"] = ["test_view_rest", "test_status", "test_status_finder"]
TOUCH_MAP["template/System/tools/view_app.py"] = ["test_view_rest", "test_view_model", "test_status", "test_status_more", "test_status_work",
                                                 "test_context_card", "test_inbox_run", "test_finding_queue"]

# core-0820 (#701): the remote caller and the durable record of a note, a reworded line and a retired one.
for _key in ("extras/status/page_action.py", "template/System/tools/operations.py", "extras/status/outbox.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_caller", "test_remote_verb", "test_remote_record"]
# duties-0931 (D1): the owners of the page build's three duties, and the read helper that runs them when the app asks.
for _key in ("extras/status/duties.py", "tests/test_duties.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_duties", "test_live", "test_live_crash", "test_live_packaging"]
for _key in ("extras/status/live.py", "extras/status/outbox.py", "template/System/tools/release.py", "template/System/tools/check.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_duties"]
# duties-0940 (D1): the app's two requests for the duties are pinned in test_duties by the source of AppLive.swift and AppPage.swift.
for _key in ("extras/status/app/AppLive.swift", "extras/status/app/AppPage.swift"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_duties"]
# remote-0820 (#695, #696, #697, #698): remote access, an extra with its own runtime. A change to the extra runs the core modules that
# read it on the Python macOS ships; the extra's own tests need its runtime and have a job of their own (tests.yml, "Remote access extra").
TOUCH_MAP["extras/remote/"] = ["test_remote_state", "test_remote_runtime", "test_remote_address", "test_remote_imports", "test_remote_context",
                               "test_remote_settings", "test_remote_notice", "test_remote_launchagent", "test_remote_refresh", "test_remote_logs", "test_remote_checkpoint_shape"]
for _key in ("extras/status/settings_remote.py", "template/System/tools/view_settings.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_settings", "test_remote_imports", "test_remote_refresh"]
# files-01100 (F1, F2, F3): what is in a file from a chat, checked by a process that needs no SDK.
TOUCH_MAP["extras/remote/"] = TOUCH_MAP["extras/remote/"] + ["test_remote_file_check"]
# remote-0990 (R1, R2, #896, #897): the address with /mcp and the owner's name for a connection, in the extra and in the window's own words.
TOUCH_MAP["extras/remote/"] = TOUCH_MAP["extras/remote/"] + ["test_remote_names", "test_remote_verb"]
TOUCH_MAP["tests/test_remote_names.py"] = TOUCH_MAP.get("tests/test_remote_names.py", []) + ["test_remote_names", "test_remote_verb"]
TOUCH_MAP["extras/status/app/AppSettingsViews.swift"] = TOUCH_MAP.get("extras/status/app/AppSettingsViews.swift", []) + ["test_remote_names", "test_remote_address"]
# remote-01000 (Z1, Z2, #908): the words for several walled zones, in the docs and in the window.
for _key in ("docs/extras/remote-access.md", "extras/status/app/AppSettingsViews.swift", "extras/status/settings_remote.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_notice"]
# remote-0931 (R4, #839): the docs give the operator command, and a test pins it.
TOUCH_MAP["docs/extras/remote-access.md"] = TOUCH_MAP.get("docs/extras/remote-access.md", []) + ["test_remote_address", "test_remote_logs"]
TOUCH_MAP["extras/status/page_action.py"] = TOUCH_MAP.get("extras/status/page_action.py", []) + ["test_remote_refresh"]
TOUCH_MAP["extras/status/app/AppBridge.swift"] = TOUCH_MAP.get("extras/status/app/AppBridge.swift", []) + ["test_remote_refresh"]       # the waiting read is a read (#827)
for _key in ("extras/status/status.py",):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_settings"]
# remote-0950 (R4, #848): Garrick.app registers remote access's launch agent; the Swift half is compiled with a fake Service Management.
TOUCH_MAP["extras/remote/"] = TOUCH_MAP["extras/remote/"] + ["test_remote_app_agent"]
for _key in ("extras/status/app/AppRemoteAgent.swift", "extras/status/app/sources.txt", "tests/test_remote_app_agent.py",
             "extras/status/app/Garrick.swift", "extras/status/app/make-app.sh"):     # M5: the two patches at the cut
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_remote_app_agent"]
# remote-0950 (R1, R5): the four cases of its own block in the Settings cases, counted by the two pins of the case list.
for _key in ("tests/test_remote_checkpoint_shape.py", "tests/test_remote_logs.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + [_key.rsplit("/", 1)[1][:-3]]
# life-0850 (#724): what a rename or a move would write, asked of the function the change writes with.
for _key in ("template/System/tools/scaffold.py", "tests/test_scaffold_plan.py", "tests/test_scaffold_manage.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_scaffold_plan"]
# core-0860 (C5): the plan made again under the lock, just before a rename or a move writes.
for _key in ("template/System/tools/scaffold.py", "extras/status/page_action.py", "template/System/tools/operations.py",
             "tests/test_scaffold_expect_plan.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_scaffold_expect_plan"]
# core-0860 (N3): a lock met inside scaffold.py or wrap.py says the lock sentence and no path.
for _key in ("template/System/tools/scaffold.py", "template/System/tools/wrap.py", "template/System/tools/operations.py",
             "extras/status/page_action.py", "tests/test_lock_in_tools.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_lock_in_tools"]
# core-0860 (N5, the cleanup reset): a lock while making a project or a thread leaves nothing behind and nothing staged.
for _key in ("extras/status/page_action.py", "tests/test_commit_new_lock.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_commit_new_lock"]
# core-0860 (S6): the App's receipts hold the whole commit id; undo takes an id, not a name.
for _key in ("extras/status/page_action.py", "template/System/tools/scaffold.py", "tests/test_receipt_ids.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_receipt_ids"]
# readers-0870 (D1, #650): the menu's and the Todo tab's readers in the core, held to the page's own facts.
for _key in ("template/System/tools/view_menu.py", "template/System/tools/view_todo.py", "template/System/tools/view.py",
             "extras/status/status.py", "tests/contract_fixtures.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_contract_menu", "test_contract_todo"]
# lists-0900 (L1, 0.90.0): the readers of Overview's lists, held to the page's own rows.
for _key, _mods in (("template/System/tools/view_work.py", ["test_contract_work"]), ("template/System/tools/view_sessions.py", ["test_contract_sessions", "test_contract_work"]),
                    ("template/System/tools/view_launchers.py", ["test_contract_launchers"]), ("template/System/tools/view_inbox.py", ["test_contract_inbox", "test_contract_waiting"]),
                    ("template/System/tools/view_waiting.py", ["test_contract_waiting"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods + ["test_live", "test_live_crash"]
for _key in ("template/System/tools/view.py", "extras/status/status.py", "extras/status/live.py", "tests/contract_fixtures.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_contract_work", "test_contract_sessions", "test_contract_launchers", "test_contract_inbox", "test_contract_waiting"]
# questions-0920 (C1, #811): the Context queue's questions as one document, held to the page's own queue.
for _key in ("template/System/tools/nurture.py", "template/System/tools/view_context.py", "extras/status/finding_queue.py",
             "extras/status/status_reads.py", "extras/status/page_action.py", "extras/status/app/AppContext.swift",
             "tests/test_context_states.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_context_states"]
for _key, _mods in (("template/System/tools/view_context.py", ["test_contract_context", "test_live", "test_live_crash"]),
                    ("tests/test_contract_context.py", ["test_contract_context"]), ("tests/context_seeds.py", ["test_contract_context"]),
                    ("extras/status/finding_queue.py", ["test_contract_context"]), ("extras/status/live.py", ["test_contract_context"]),
                    ("template/System/tools/view.py", ["test_contract_context"]), ("extras/status/status.py", ["test_contract_context"]),
                    ("tests/test_finding_queue.py", ["test_contract_context"]), ("extras/status/page_action.py", ["test_contract_context"])):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + _mods
# context-0920 (C2, #811): the Context queue the app draws, held to the page's own markup, and the page's own queue hidden beside it.
for _key in ("extras/status/app/AppContext.swift", "extras/status/app/AppDriveContext.swift", "extras/status/app/AppActions.swift", "extras/status/app/AppTodo.swift",
             "extras/status/app/AppBridge.swift", "extras/status/app/AppLive.swift", "extras/status/app/AppPage.swift", "extras/status/app/AppDialogs.swift",
             "extras/status/app/sources.txt", "extras/status/status.py", "extras/status/finding_queue.py", "tools/app_check_context.py", "tools/app_check.py",
             "tests/context_seeds.py", "tests/test_context_native.py", "docs/extras/status-page.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_context_native"]
for _key in ("extras/status/app/AppContext.swift", "extras/status/app/AppDriveContext.swift", "tools/app_check_context.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_check"]
# context-01070 (#970): the table of kinds, and the closed line under the questions.
for _key in ("template/System/tools/finding_kinds.py", "template/System/tools/nurture.py", "extras/status/finding_queue.py", "template/System/tools/view_context.py",
             "template/System/tools/check.py", "tests/test_finding_kinds.py", "tests/test_context_closed_line.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_finding_kinds", "test_context_closed_line"]
TOUCH_MAP["template/System/tools/finding_kinds.py"] += ["test_finding_queue", "test_nurture", "test_contract_context"]
TOUCH_MAP["extras/status/app/AppContextClosed.swift"] = ["test_context_native", "test_app_check"]
TOUCH_MAP["extras/status/app/AppContextDrafts.swift"] = ["test_context_native", "test_app_check"]      # revise-01090 (#994)
# context-01070 (#970): the nightly tidy step, with what it is listed and undone by, and its setting.
for _key in ("extras/jobs/tidy.py", "extras/jobs/agent.py", "extras/status/finding_queue.py", "template/System/tools/finding_kinds.py", "template/System/tools/check.py",
             "extras/status/page_action.py", "extras/status/prefs.py", "template/System/tools/view_settings.py", "tests/test_night_tidy.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_night_tidy"]
TOUCH_MAP["extras/jobs/tidy.py"] += ["test_jobs", "test_public_surface"]
# context-0990 (C1, C3, #900): the groups the queue draws, and a wall finding checked again.
TOUCH_MAP["extras/status/app/AppContextGroups.swift"] = TOUCH_MAP.get("extras/status/app/AppContextGroups.swift", []) + ["test_context_native", "test_app_check"]
TOUCH_MAP["extras/status/finding_queue.py"] = TOUCH_MAP.get("extras/status/finding_queue.py", []) + ["test_walls_page"]
# settings-native-0930 (S3, S4): Settings drawn by the app, held to the page's own markup and the app's source.
for _key in ("extras/status/app/AppSettings.swift", "extras/status/app/AppSettingsViews.swift", "extras/status/app/AppDriveSettings.swift", "extras/status/app/AppLive.swift",
             "extras/status/app/AppBridge.swift", "extras/status/app/AppPreferences.swift", "extras/status/app/AppHead.swift", "extras/status/app/AppMainMenu.swift",
             "extras/status/app/AppPage.swift", "extras/status/app/StatusApp.swift", "extras/status/app/AppDialogs.swift", "extras/status/app/sources.txt",
             "extras/status/status.py", "tools/app_check_settings.py", "tools/app_check.py", "tests/test_settings_native.py", "docs/extras/status-page.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_settings_native"]
for _key in ("extras/status/app/AppSettings.swift", "extras/status/app/AppSettingsViews.swift", "extras/status/app/AppDriveSettings.swift", "tools/app_check_settings.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_check"]
# status-0931 (T1): the Status document held to the page's own Status tab.
for _key in ("template/System/tools/view_status.py", "template/System/tools/view.py", "extras/status/status.py", "extras/status/live.py", "tests/test_contract_status.py",
             "tests/test_view_status.py", "tests/test_view_rest.py", "tests/fake_cmux.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_contract_status"]
# status-0931 (T2): Status drawn by the app, held to the page's own tab and the app's source.
for _key in ("extras/status/app/AppStatus.swift", "extras/status/app/AppDriveStatus.swift", "extras/status/app/AppTodo.swift", "extras/status/app/AppLive.swift",
             "extras/status/app/AppBridge.swift", "extras/status/app/AppPage.swift", "extras/status/app/AppActions.swift", "extras/status/app/AppDialogs.swift",
             "extras/status/app/sources.txt", "extras/status/status.py", "tools/app_check_status.py", "tools/app_check.py", "tests/test_status_native.py",
             "docs/extras/status-page.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_status_native"]
for _key in ("extras/status/app/AppStatus.swift", "extras/status/app/AppDriveStatus.swift", "tools/app_check_status.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_check"]
# look-0940 (T2, #846): the Status cases are counted by the pin of the case list.
TOUCH_MAP["tools/app_check_status.py"] = TOUCH_MAP.get("tools/app_check_status.py", []) + ["test_app_snapshot"]
# helper-0880 (H1, #650): the read helper, at its pipes, and the readers it calls.
for _key in ("extras/status/live.py", "tests/live_case.py", "tests/live_audit_runner.py", "template/System/tools/view_menu.py",
             "template/System/tools/view_todo.py", "template/System/tools/view_jobs.py", "template/System/tools/view_app.py",
             "template/System/tools/view.py", "tests/contract_fixtures.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live", "test_live_crash"]
for _key in ("extras/status/live.py", "install.py", "update.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live_packaging"]
# check-01070 (A4, #938): the helper reads less for each change, and its documents say the same.
for _key in ("extras/status/live.py", "extras/status/status_reads.py", "extras/status/status_rows.py", "template/System/tools/view.py",
             "template/System/tools/garrick_lib.py", "tests/live_case.py", "tests/test_live_waiting.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live_less"]
# live-01130 (D9, D10, #1047): what starts a build, and the pause after an expensive one.
for _key in ("extras/status/live.py", "tests/live_case.py", "tests/test_live_quiet.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live_quiet"]

# client-0880 (C1, #650): the one rule for a late job and the Status warning, held to the page's own answer.
for _key in ("template/System/tools/view_status.py", "tests/test_view_status.py", "template/System/tools/view.py",
             "template/System/tools/view_menu.py", "extras/status/status.py", "extras/status/live.py", "tests/test_view_rest.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_view_status"]
for _key in ("template/System/tools/view_status.py", "template/System/tools/view_jobs.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_view_rest", "test_status", "test_status_more", "test_contract_menu", "test_live", "test_live_crash"]

# core-0880 (B3): the tests that build the page get a fake cmux, so none reaches an installed one.
TOUCH_MAP["tests/fake_cmux.py"] = [
    "test_fake_cmux", "test_agents_working", "test_context_card", "test_contract_menu", "test_effort",
    "test_finding_queue", "test_needs_you_rows", "test_notifications",
    "test_questions_panel", "test_release",
    "test_shared_state", "test_status", "test_status_graph_ignored",
    "test_status_more", "test_status_work", "test_usage_counts",
    "test_view_model", "test_view_rest", "test_work_reader", "test_your_work"]

# settings-0930 (S4, #830): a role change refused while remote access is on or paused, as the reply the app's toast reads.
for _key in ("extras/status/page_action.py", "extras/status/settings_remote.py", "tests/test_role_refusal.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_role_refusal"]

# settings-0930 (S1): the settings document, held to the page's own dialog, and served by the helper only to an app that names it.
for _key in ("template/System/tools/view_settings.py", "extras/status/live.py", "extras/status/status.py", "extras/status/prefs.py",
             "template/System/tools/view.py", "tests/test_contract_settings.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_contract_settings"]

# settings-0930 (S2): every control of Settings, held at the file or service its action verb saves to.
for _key in ("extras/status/page_action.py", "extras/status/channels.py", "extras/status/settings_guard.py", "extras/status/prefs.py",
             "extras/remote/settings_actions.py", "extras/cmux/desk.py", "template/System/tools/notifications.py", "template/System/tools/fade.py",
             "template/System/tools/machine.py", "tests/test_settings_destinations.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_settings_destinations"]


# shell-0950 (0.95.0, P1 to P5): the app's data without the page. The helper's new documents are held against the page's own; the app's
# sources and the cases of tools/app_check_shell.py are held by test_shell_native, and the case count by test_app_check and test_app_snapshot.
for _key in ("extras/status/live.py", "extras/status/status.py", "extras/status/outbox.py", "template/System/tools/machine.py", "tests/test_live_tabs.py", "tests/live_case.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live_tabs"]
for _key in ("extras/status/app/AppTodo.swift", "extras/status/app/AppLive.swift", "extras/status/app/StatusApp.swift", "tools/app_check.py",
             "extras/status/app/AppNeeds.swift", "extras/status/app/AppWork.swift", "extras/status/app/AppStatus.swift",
             "extras/status/app/AppManage.swift", "extras/status/app/AppDialogs.swift", "extras/status/app/AppHead.swift",
             "extras/status/app/AppSettings.swift", "extras/status/app/AppSettingsViews.swift", "extras/status/app/AppAsk.swift",
             "extras/status/app/AppInbox.swift", "extras/status/app/AppExplore.swift", "extras/status/app/AppPage.swift",
             "extras/status/app/AppGuide.swift", "extras/status/app/AppNotice.swift", "extras/status/app/AppMainMenu.swift", "extras/status/app/sources.txt",
             "tools/app_check_shell.py", "tests/test_shell_native.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_shell_native"]
TOUCH_MAP["tools/app_check_shell.py"] = TOUCH_MAP.get("tools/app_check_shell.py", []) + ["test_app_check", "test_app_snapshot"]
# 0.95.0 fix round: modules the touched run missed, mapped from the files that broke them in CI.
TOUCH_MAP["extras/status/app/AppAsk.swift"] = TOUCH_MAP.get("extras/status/app/AppAsk.swift", []) + ["test_layout_control"]      # Ask's layout opens the app's dialog
TOUCH_MAP["extras/status/app/AppWork.swift"] = TOUCH_MAP.get("extras/status/app/AppWork.swift", []) + ["test_inbox_run"]         # the helper's inbox row runs the inbox
for _key in ("extras/remote/agent/garrick.remote.plist", "extras/remote/agent/"):                                                # every shipped plist
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_status"]
TOUCH_MAP["tests/test_live_tabs.py"] = TOUCH_MAP.get("tests/test_live_tabs.py", []) + ["test_fake_cmux"]                           # a module that builds the page
for _key in ("extras/status/guide.py", "tests/test_guide_page.py"):        # P4: the Guide's own page
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_guide_page"]
TOUCH_MAP["extras/status/guide.py"] = TOUCH_MAP.get("extras/status/guide.py", []) + ["test_machine_docs", "test_status_readers", "test_contract_todo"]      # they read its contents
TOUCH_MAP["extras/status/app/AppOpen.swift"] = TOUCH_MAP.get("extras/status/app/AppOpen.swift", []) + ["test_duties"]      # L7: a build for an app gone keeps the check's result
for _key in ("install.py", "update.py", "extras/cmux/garrick-sidebar.js", "template/System/tools/check.py"):   # 0.96.0 I1 to I5: the parts outside
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_outside_parts"]
TOUCH_MAP["extras/mods/README.md"] = TOUCH_MAP.get("extras/mods/README.md", []) + ["test_docs", "test_wrap", "test_mod"]   # the band's README
# 0.96.0 (shell-0960, P6a): Waiting on you now whole from the helper, by the page's own code
for _key in ("extras/status/live.py", "extras/status/status.py", "template/System/tools/view_waiting.py", "tests/live_case.py", "tests/test_live_waiting.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_live_waiting"]
# 0.96.0 (shell-0960, P6f): Explore's own page from a writer of its own
for _key in ("extras/status/explore.py", "extras/status/status.py", "extras/status/live.py", "tests/live_case.py", "tests/test_explore_writer.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_explore_writer"]
# 0.96.0 H1: no test or example build reaches the parts outside the workspace
for _key in ("install.py", "update.py", "examples/demo/build.py", "examples/example-work/build.py", "tests/test_outside_parts.py",
             "tests/test_outside_home.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_outside_home"]
# 0.100.0 (update-01000, U2): a running remote access service after an update.
for _key in ("update.py", "extras/remote/settings_actions.py", "extras/remote/launchagent.py", "extras/remote/state.py", "tests/test_update.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_remote"]
for _key in ("update.py", "extras/status/app/make-app.sh", "extras/status/app/AppRestart.swift", "tests/test_update.py"):      # 0.100.0 U1: the app that runs
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_app"]
TOUCH_MAP["tools/app_check_update.py"] = TOUCH_MAP.get("tools/app_check_update.py", []) + ["test_app_check", "test_app_snapshot"]
# 0.97.0 (T1): one install per module, copied for each test.
TOUCH_MAP["tests/shared_install.py"] = TOUCH_MAP.get("tests/shared_install.py", []) + ["test_update", "test_shared_install", "test_split",
                                                                                    "test_names", "test_guard_update"]
# L2: app_check.py's --swift-cache is tested in test_status_finder.
TOUCH_MAP["tools/app_check.py"] = TOUCH_MAP.get("tools/app_check.py", []) + ["test_status_finder"]
# The modules that take test_update's Case run when it changes.
TOUCH_MAP["tests/test_update.py"] = TOUCH_MAP.get("tests/test_update.py", []) + ["test_update", "test_split", "test_names", "test_guard_update"]
# 0.97.0 (shell-0970): the app with no page. Its cases (tools/app_check_nopage.py) are counted by test_app_check and test_app_snapshot; the
# Context card's lower part in the helper's document is held against the page's card by test_context_lower.
TOUCH_MAP["tools/app_check_nopage.py"] = TOUCH_MAP.get("tools/app_check_nopage.py", []) + ["test_app_check", "test_app_snapshot", "test_shell_native"]
for _key in ("extras/status/finding_queue.py", "extras/status/status.py", "extras/status/questions_panel.py", "template/System/tools/view_context.py",
             "tests/test_context_lower.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_context_lower"]
# 0.97.0 (shell-0970, P7e): the table of the cases taken out with the page, which the pins in test_app_check and test_app_snapshot read.
TOUCH_MAP["tools/app_check_retired.py"] = TOUCH_MAP.get("tools/app_check_retired.py", []) + ["test_app_check", "test_app_snapshot"]
# 0.98.0 (recall-0980, G1): the Recall test's fixture and baseline, and the Base its module borrows.
TOUCH_MAP["tests/recall_eval/"] = TOUCH_MAP.get("tests/recall_eval/", []) + ["test_recall_eval"]
TOUCH_MAP["tests/test_recall.py"] = TOUCH_MAP.get("tests/test_recall.py", []) + ["test_recall_eval", "test_recall_walls", "test_recall_results"]
# 0.98.0 (recall-0980, G2): the skills' lines on what a search returns are held by test_recall_results.
for _key in ("template/System/skills/recall/SKILL.md", "template/System/skills/meetings/SKILL.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_recall_results"]
# 0.100.0 (recall-01000, L1): the wall cases' last table is run by test_recall_walls.
for _key in ("tests/walls/cases.md", "template/System/tools/walls-cases.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_recall_walls"]
TOUCH_MAP["tests/test_recall.py"] += ["test_recall_links"]
# Related notes use the same memory setting in the app and on the command line.
for _key in ("template/System/skills/threads/reference/open.md", "template/System/tools/recall.py", "template/System/tools/fade.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_recall_eval"]
# 0.98.0 (rests-0980): the cases of the confirmation's Low findings (A1 to A3), counted by test_app_check and test_app_snapshot.
TOUCH_MAP["tools/app_check_rests.py"] = TOUCH_MAP.get("tools/app_check_rests.py", []) + ["test_app_check", "test_app_snapshot"]
# 0.98.0 (builder-0980, P7i): the readers out of the page builder. status.py runs each of them in its own namespace, and live.py and
# explore.py load them: a change to one runs what a change to any of the three runs, and the readers' own test.
for _key in ("extras/status/status.py", "extras/status/live.py", "extras/status/explore.py", "extras/status/app/make-app.sh", "tests/live_case.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_status_readers"]
for _key in ("extras/status/status_reads.py", "extras/status/status_rows.py", "extras/status/context_lines.py", "extras/status/explore_page.py",
             "extras/status/mark.py"):
    TOUCH_MAP[_key] = sorted(set(TOUCH_MAP.get(_key, [])) | set(TOUCH_MAP["extras/status/status.py"]) | set(TOUCH_MAP["extras/status/live.py"])
                             | set(TOUCH_MAP["extras/status/explore.py"]))

# 0.98.0 (builder-0980, P7j): no build writes status.html; status.py is the entry that runs the duties and Explore's writer.
for _key in ("extras/status/status.py", "extras/status/duties.py", "extras/status/explore.py", "extras/status/status_reads.py",
             "template/System/tools/garrick_lib.py", "tests/live_case.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_status_no_page"]

# 0.99.0 (app-0990): the cases of the app branch, counted by test_app_check and test_app_snapshot.
TOUCH_MAP["tools/app_check_threads099.py"] = TOUCH_MAP.get("tools/app_check_threads099.py", []) + ["test_app_check", "test_app_snapshot"]
TOUCH_MAP["extras/status/app/AppNotice.swift"] = TOUCH_MAP.get("extras/status/app/AppNotice.swift", []) + ["test_cmux", "test_failures_plain", "test_failure_words"]      # the message that stays says page_action's rows


# 0.103.0 (core-01030, S1): where the public names are (#873). It adds a module to a run and maps no file by itself, so a file with
# nothing else in TOUCH_MAP still runs the full suite.
for _key in ("install.py", "update.py", "extras/jobs/agent.py"):     # #1042: Ask's own copy of the two files
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_ask_default"]
for _key in ("install.py", "tests/test_install_app.py", "tools/app_check.py", "tools/app_seed_overview.py", "examples/"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_install_app"]      # #1044: the guard on every caller
PUBLIC_SURFACE = ("template/System/tools/", "template/System/skills/", "extras/", "install.py", "update.py", "update_jobs.py", "update_walls.py", "docs/updating.md",
                  "tests/public_surface.json")
# app-01040 (#933): the hash of the app's sources, and what an install and an update record of it.
for _key in ("template/System/tools/app_hash.py", "tests/test_app_hash.py", "extras/status/app/make-app.sh", "install.py", "update.py",
             "extras/remote/agent/garrick.remote.plist", "extras/remote/agent/garrick-remote", "extras/status/app/AppBehind.swift",
             "extras/status/app/AppNotice.swift"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_app_hash"]
TOUCH_MAP["extras/status/app/make-app.sh"] = TOUCH_MAP.get("extras/status/app/make-app.sh", []) + ["test_status"]   # its plist writer
TOUCH_MAP["template/System/tools/app_hash.py"] = TOUCH_MAP.get("template/System/tools/app_hash.py", []) + ["test_make_app_sdk"]
TOUCH_MAP["tests/public_surface.json"] = TOUCH_MAP.get("tests/public_surface.json", []) + ["test_public_surface"]

# revise-01090 (N1, #994): a note's draft copy: what may be copied, edited and replaced, in one module that four files read.
for _key in ("extras/status/note_copies.py", "extras/status/page_action.py", "extras/status/live.py", "template/System/tools/view_context.py", "tests/test_note_copies.py", "tests/test_page_action.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_note_copies"]
TOUCH_MAP["extras/status/note_copies.py"] += ["test_page_action"]

# docs-01050 (D3, #957): the architecture page's internals, with the JSON examples two modules read.
for _key in ("docs/decisions/internals/architecture.md",):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_view_model", "test_view_rest", "test_wrap", "test_docs"]

# docs-01050 (D4, #957): the failures the App can show, on a page of their own, which two modules hold to page_action.py.
TOUCH_MAP["docs/when-something-fails.md"] = TOUCH_MAP.get("docs/when-something-fails.md", []) + ["test_failure_words", "test_failures_plain", "test_docs"]

# docs-01050 (D1, #958): the safety page is held to outside_parts().
for _key in ("docs/try-it-safely.md", "docs/", "install.py", "tests/test_safety_page.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_safety_page"]

# docs-01050 (D5, #959): the first steps card, from the view model and the verb to the words the Guide repeats.
for _key in ("template/System/tools/view.py", "template/System/tools/operations.py", "extras/status/page_action.py", "extras/status/live.py",
             "extras/status/app/AppOverview.swift", "docs/first-session.md", "tests/test_first_steps.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_first_steps"]

# 0.105.0 (ci-01050, #954): the Mac's own runner, its scripts and its page.
TOUCH_MAP["tools/ci-runner/"] = ["test_shard", "test_docs"]

# 0.120.0 (app-01200, C1): the Context tab's rows, and the line of a finding it could not read.
for _key in ("extras/status/finding_queue.py", "extras/status/app/AppContext.swift", "tests/test_context_rows.py", "tests/context_seeds.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_context_rows"]

# 0.120.0 (app-01200, U1): what an update that did not finish exits with, and its readers.
for _key in ("update.py", "extras/status/page_updates.py", "template/System/tools/release.py", "tests/test_update_finished.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_finished"]
for _key in ("update.py", "tests/test_update_stopped.py", "tests/test_update_parts.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_update_stopped"]

# 0.120.0 (app-01200, A1): the line of an old release, and the documents that carry its day.
for _key in ("template/System/tools/view_settings.py", "template/System/tools/view_status.py", "extras/status/app/AppSettingsViews.swift",
             "extras/status/app/AppStatus.swift",
             "tools/app_check_settings.py", "tools/app_check_status.py", "tests/test_old_release.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_old_release"]

# 0.107.0 (jobs-01070-notes, #976): notes by mail, against the real intake skill.
for _key in ("extras/fetch/notes_mail.py", "tests/test_notes_mail.py", "template/System/skills/intake/intake.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_notes_mail"]

# 0.108.0 (G1, #957): the App page, split by screen. Each page is read by the tests that read the old one.
for _page in ("overview", "todo", "context", "status", "ask", "explore", "settings", "menu-bar", "setup", "actions"):
    TOUCH_MAP["docs/app/%s.md" % _page] = ["test_guide_page", "test_using_the_app", "test_wrap", "test_status_no_page"]
for _page, _mods in (("overview", ["test_overview_review", "test_shell_native", "test_status_more", "test_layout"]), ("context", ["test_context_native"]),
                     ("status", ["test_status_native"]), ("settings", ["test_settings_native"]), ("actions", ["test_page_action"])):
    TOUCH_MAP["docs/app/%s.md" % _page] += _mods
TOUCH_MAP["docs/decisions/internals/app.md"] = TOUCH_MAP["docs/decisions/"] + ["test_status_no_page"]


# 0.108.0 (G2, #957): the everyday pages.
for _key in ("docs/everyday/", "docs/use/", "docs/map.md", "docs/architecture/solution.png", "docs/first-session.md"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_guide_page", "test_using_the_app"]
TOUCH_MAP["docs/first-session-in-detail.md"] = ["test_guide_page", "test_using_the_app", "test_docs"]
TOUCH_MAP["extras/status/guide.py"] += ["test_update"]
# 0.115.0 (docs-01150, #1066): the front pages' length, the Guide's order in docs/README.md, and every old address of a docs page.
for _key in ("README.md", "docs/", "extras/status/guide.py", "extras/status/app/AppOverview.swift",
             "template/System/skills/setup/SKILL.md", "install.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_docs_places"]
# skills-01130 (#1041): the wrap's and the checkpoint's request file, which the tool reads and removes.
for _key in ("template/System/tools/wrap.py", "template/System/tools/wrap_lock.py", "template/System/tools/scaffold.py",
             "template/System/skills/threads/SKILL.md", "template/System/skills/threads/reference/", "tests/test_request_file.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_request_file"]
for _key in ("install.py", "template/System/skills/threads/", "template/System/skills/meetings/", "template/System/skills/intake/",
             "template/System/skills/todo/", "tests/test_taught_commands.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_taught_commands"]
# skills-01130 (#1046): the wrap, the checkpoint, close for the day and an action, each in a file of its own.
TOUCH_MAP["template/System/skills/threads/reference/"] += ["test_wrap", "test_compaction", "test_memory_pointer"]
# docs-01160 (#1067): the five long pages in short ones, the index, the lists written from the code, and the changelog in two files.
TOUCH_MAP["docs/reference/"] = ["test_reference", "test_docs", "test_docs_places", "test_docs_limits", "test_guide_page", "test_using_the_app", "test_wrap",
                                "test_status_no_page", "test_retired_claims", "test_walls_page", "test_safety_page"]
for _page, _mods in (("projects", ["test_layout"]), ("nurture", ["test_nurture"]), ("allow-once", ["test_page_route"]), ("check", ["test_wall_paths"]),
                     ("read-guard-rules", ["test_connector_guard"]), ("app-cards", ["test_layout"]),
                     ("app-window", ["test_overview_review", "test_shell_native"]), ("app-launchers", ["test_status_more"]),
                     ("jobs-nightly", ["test_nurture"]), ("remote-setup", ["test_remote_address", "test_remote_context"]),
                     ("remote-reach", ["test_remote_context", "test_remote_verb"]), ("remote-actions", ["test_remote_context", "test_remote_manifest", "test_page_action"]),
                     ("remote-privacy", ["test_remote_logs", "test_remote_notice"])):
    TOUCH_MAP["docs/reference/%s.md" % _page] = _mods
for _key in ("docs/", "extras/status/guide.py", "extras/remote/manifest.json", "template/System/tools/check.py", "template/System/tools/finding_kinds.py",
             "template/AGENTS.md", "template/System/skills/update/", "install.py", "update.py"):
    TOUCH_MAP[_key] = TOUCH_MAP.get(_key, []) + ["test_reference"]
TOUCH_MAP["tools/reference_lists.py"] = ["test_reference"]
TOUCH_MAP["CHANGELOG-older.md"] = ["test_reference", "test_docs", "test_docs_places"]
TOUCH_MAP["CHANGELOG.md"] = TOUCH_MAP.get("CHANGELOG.md", []) + ["test_reference"]
# updater-01190 (0.119.0): the parts of update.py itself. What runs for it runs for them, and the tests that read them as text.
for _key in ("update_jobs.py", "update_walls.py"):
    TOUCH_MAP[_key] = TOUCH_MAP["update.py"] + ["test_names", "test_split", "test_morning_brief", "test_release", "test_needs_you_rows", "test_status",
                                                 "test_update_zone_files"]

# actions-01190 (S2): the parts of page_action.py. A part runs what page_action.py runs, and the modules that read it as text.
TOUCH_MAP["extras/status/page_action.py"] += ["test_page_parts", "test_question_transaction"]
for _key in ("extras/status/page_updates.py", "extras/status/page_walls.py", "extras/status/page_files.py"):
    TOUCH_MAP[_key] = list(TOUCH_MAP["extras/status/page_action.py"]) + ["test_release", "test_settings_destinations", "test_git_lock",
                                                                                     "test_update_zone_files"]
for _key in ("extras/status/page_action.py", "extras/status/page_walls.py", "extras/status/questions_panel.py"):
    TOUCH_MAP[_key] = TOUCH_MAP[_key] + ["test_zone_file_app"]
TOUCH_MAP["tests/page_source.py"] = ["test_page_parts", "test_page_action", "test_release", "test_settings_destinations", "test_walls_page"]

# S3 (0.119.0): the checks that are not the wall check, in a file that check.py loads.
TOUCH_MAP["template/System/tools/check.py"] = TOUCH_MAP["template/System/tools/check.py"] + [
    "test_check_more", "test_skills", "test_decisions", "test_machine_checks", "test_nurture"]
TOUCH_MAP["template/System/tools/check_more.py"] = TOUCH_MAP["template/System/tools/check.py"]
TOUCH_MAP["tests/test_check_more.py"] = ["test_check_more"]

# The size limits of the longest files (0.119.0): a branch that makes one longer hears it from its own run.
for _key in ("tests/test_file_sizes.py", "extras/status/page_action.py", "template/System/tools/check.py", "template/System/tools/garrick_lib.py",
             "update.py", "template/System/tools/check_more.py", "template/System/tools/nurture.py", "extras/status/ask.py",
             "template/System/tools/scaffold.py", "template/System/tools/recall.py", "extras/status/finding_queue.py",
             "extras/status/app/AppSettingsViews.swift", "extras/status/status_reads.py",
             "template/System/tools/recover.py", "template/System/tools/fade.py"):
    TOUCH_MAP[_key] = list(TOUCH_MAP.get(_key, [])) + ["test_file_sizes"]


def touched(files, names=None):
    """The modules to run for the changed files, sorted; or None for the full suite."""
    names = modules() if names is None else list(names)
    run = set()
    for f in files:
        f = f.strip()
        if not f:
            continue
        base = f.rsplit("/", 1)[-1]
        if f.startswith(ALWAYS_FULL) or base in ALWAYS_FULL_NAMES:
            return None
        known = False
        if f.startswith("tests/") and f.count("/") == 1 and MODULE.match(base):
            run.add(base[:-3])
            known = True
        stem = base[:-3] if base.endswith(".py") else None
        if stem and not f.startswith("tests/"):
            for n in names:
                if n == f"test_{stem}" or n.startswith(f"test_{stem}_"):
                    run.add(n)
                    known = True
        for key, mods in TOUCH_MAP.items():
            if f == key or (key.endswith("/") and f.startswith(key)):
                run.update(mods)
                known = True
        if not known:
            return None
        if f.startswith(PUBLIC_SURFACE):
            run.add("test_public_surface")      # a renamed command or key is told on the branch, not at the release
    return sorted(n for n in run if n in names)


def changed_files(base, head):
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...{head}"], cwd=HERE.parent,
                         stdout=subprocess.PIPE, text=True, check=True).stdout
    return out.split("\n")


def lost(job):
    """True when this job never got a runner: GitHub's message says so and no step of it ran."""
    message = str(job.get("message", "")).lower()
    return RUNNER_LOST in message and SUPERSEDED not in message and not job.get("steps")


def should_rerun(jobs, attempt):
    """True when the run's failures are all runners that were not acquired, on attempt 1, 2 or 3.

    jobs is the "jobs" list of the API's run-jobs answer, each with a "message" made of its
    check-run annotations. A job that never got a runner ends "cancelled", with no step. A test
    failure is never rerun, and nothing is rerun when in doubt.
    """
    if not 1 <= int(attempt) <= RERUNS:
        return False
    # The plan, the gate and the old rerun job fail only because a test job did: they say nothing
    # of why, so they are left out, and the test jobs alone decide.
    failed = [j for j in jobs if j.get("conclusion") in ("failure", "timed_out", "cancelled")
              and j.get("name") not in NOT_TEST_JOBS]
    return bool(failed) and all(lost(j) for j in failed)


def gh(*args):
    return subprocess.run(["gh", *args], stdout=subprocess.PIPE, text=True, check=True).stdout


def run_jobs(repo, run, api):
    """The jobs of the run's latest attempt, each failed one with its annotations as "message"."""
    jobs = json.loads(api("api", f"/repos/{repo}/actions/runs/{run}/jobs?per_page=100"))["jobs"]
    for job in jobs:
        if job.get("conclusion") in ("failure", "timed_out", "cancelled"):
            notes = json.loads(api("api", f"/repos/{repo}/check-runs/{job['id']}/annotations"))
            job["message"] = " ".join(str(n.get("message", "")) for n in notes)
    return jobs


def watch(repo, sha, event, api=gh, sleep=time.sleep, polls=320, say=print, branch=None):
    """Wait for the runs of this commit and event in each of WATCHED, and rerun one while only runners are lost.

    A job cannot rerun its own run (GitHub: "This workflow is already running"), so this runs in
    a workflow of its own. It stops watching a run that ended any way but "failure" (a newer push or a
    person cancelled it), one with a failure that is not a lost runner (a job the runner's check refused
    ran a step, so it is one), one with RERUNS reruns behind it, and a workflow that has no run after
    ABSENT_AFTER polls: Wall diff starts only for its paths. Each poll is a minute.
    """
    handled, waiting, started, errors, result = {}, list(WATCHED), set(), 0, 0
    # The branch too: two pull requests can have the same head commit, and each watcher follows its own runs.
    of_branch = f"&branch={urllib.parse.quote(branch, safe='')}" if branch else ""
    for poll in range(polls):
        try:
            for workflow in list(waiting):
                runs = json.loads(api("api", f"/repos/{repo}/actions/workflows/{workflow}/runs"
                                      f"?head_sha={sha}&event={event}{of_branch}&per_page=1"))["workflow_runs"]
                if not runs:
                    if workflow not in started and poll >= ABSENT_AFTER:
                        say(f"{workflow} did not start for this commit.")
                        waiting.remove(workflow)
                    continue
                started.add(workflow)
                run = runs[0]
                if run["status"] != "completed" or run["run_attempt"] <= handled.get(workflow, 0):
                    continue
                if run["conclusion"] != "failure":
                    say(f"{workflow} ended {run['conclusion']}: nothing to rerun.")
                    waiting.remove(workflow)
                    continue
                attempt = run["run_attempt"]
                jobs = run_jobs(repo, run["id"], api)
                handled[workflow] = attempt        # only once its jobs were read: an error there is tried again
                if not should_rerun(jobs, attempt):
                    say(f"{workflow} attempt {attempt} is not rerun: a failure is not a lost runner, "
                        f"or it had {RERUNS} reruns.")
                    waiting.remove(workflow)
                    continue
                say(f"{workflow} attempt {attempt} lost its runners only: rerun {attempt} of {RERUNS}.")
                try:
                    api("run", "rerun", str(run["id"]), "--failed", "-R", repo)
                except subprocess.CalledProcessError as error:
                    # A fork's token only reads, so GitHub refuses (403): this run is done with; the others are not.
                    say(f"GitHub refused the rerun of {workflow} ({error}).")
                    waiting.remove(workflow)
                    result = 1
            errors = 0
        except (subprocess.CalledProcessError, ValueError, KeyError) as error:
            errors += 1
            say(f"GitHub did not answer ({error}).")
            if errors >= 5:
                return 1
        if not waiting:
            return result
        sleep(60)
    say("Gave up waiting for the runs.")
    return result


def modules(folder=HERE):
    """The test modules unittest discover runs from this folder, by name."""
    return sorted(p.stem for p in folder.iterdir() if p.is_file() and MODULE.match(p.name))


def load_times(path=TIMES):
    try:
        return {name: float(sec) for name, sec in json.loads(path.read_text()).items()}
    except FileNotFoundError:
        return {}


def plan(names, times, count):
    """Deal the names into count shards, balanced by times; each name in one shard.

    Timed names go slowest first, each to the lightest shard. A name with no time
    then goes to the lightest shard too, counted at the median time, so that
    several new modules spread out rather than pile into one shard.
    """
    shards = [[] for _ in range(count)]
    load = [0.0] * count
    timed = sorted((n for n in names if n in times), key=lambda n: (-times[n], n))
    untimed = sorted(n for n in names if n not in times)
    guess = statistics.median([times[n] for n in timed]) if timed else 1.0
    for name in timed + untimed:
        lightest = min(range(count), key=lambda i: (load[i], i))
        shards[lightest].append(name)
        load[lightest] += times.get(name, guess)
    return [sorted(s) for s in shards]


def untimed(names, times):
    """The names with no recorded time, sorted."""
    return sorted(n for n in names if n not in times)


def order(names, times):
    """The order a shard starts its modules in: those with no recorded time first, then slowest first.

    A module with no time is new or was never measured, and may be the slowest of all: started
    last, it would run alone at the end of the job (S1, 0.97.0).
    """
    timed = sorted((n for n in names if n in times), key=lambda n: (-times[n], n))
    return untimed(names, times) + timed


def say_untimed(names, times, stream=None):
    missing = untimed(names, times)
    if missing:
        noun = "module has" if len(missing) == 1 else "modules have"
        print(f"{len(missing)} {noun} no recorded time in {TIMES.name}, so start first: {', '.join(missing)}",
              file=stream or sys.stdout, flush=True)
    return missing


def on_os(names, os=None):
    """The names a macOS job runs (os "macos"), a Linux shard runs (os "linux"), or all of them."""
    if os is None:
        return list(names)
    return [n for n in names if (n in MACOS_ONLY) == (os == "macos")]


def branch_matrix(picked):
    """The jobs of a branch pull request, as tests.yml's matrix: one, on Linux. The modules that need a Mac
    wait for the release pull request (left_for_release names them), so the job is there with no module to
    run too, and the run ends with a result. None when nothing was picked, so that the run falls back to
    the full suite."""
    if not picked:
        return None
    return {"include": [{"os": "linux", "label": "Linux", "runner": "ubuntu-24.04",
                         "modules": " ".join(on_os(picked, "linux"))}]}


# What the remote access extra's job tests: a change here is one the branch leaves for the release pull request.
REMOTE_PATHS = re.compile(r"(extras/remote/|extras/status/page_(?:action|updates|walls|files)\.py|extras/status/ask_tools\.py|"
                          r"template/System/tools/operations\.py|template/System/tools/scaffold\.py)")


def left_for_release(files, names=None):
    """The run summary of a branch pull request: what needs a Mac and so runs on the release pull request."""
    files = [f.strip() for f in files if f.strip()]
    names = modules() if names is None else list(names)
    picked = touched(files, names)
    mac = sorted(MACOS_ONLY.intersection(names if picked is None else picked))
    lines = []
    if mac:
        every = " (every one: the branch runs the whole suite)" if picked is None else ""
        lines.append("- macOS modules%s: %s" % (every, ", ".join(mac)))
    if any(f.endswith(".swift") or f.startswith("extras/status/app/") for f in files):
        lines.append("- the Swift type-check of the Mac app")
    if any(REMOTE_PATHS.match(f) for f in files):
        lines.append("- the remote access extra's job")
    head = "### Left for the release pull request\n\nThese need a Mac, and a branch pull request runs none:\n"
    return head + "\n".join(lines) if lines else "Nothing this branch touches needs a Mac."


def shard(spec, names=None, times=None, os=None):
    """The module names in shard spec, written "2/4": the second of four, of os's modules."""
    index, count = parse(spec)
    names = on_os(modules() if names is None else names, os)
    times = load_times() if times is None else times
    return plan(names, times, count)[index - 1]


def parse(spec):
    match = re.fullmatch(r"(\d+)/(\d+)", spec)
    if not match or not 1 <= int(match.group(1)) <= int(match.group(2)):
        raise argparse.ArgumentTypeError(f"a shard is written K/N, such as 2/4, not {spec!r}")
    return int(match.group(1)), int(match.group(2))


class Timed:
    """The shard's modules, each run as a suite of its own and timed, fixtures included."""

    def __init__(self, names):
        self.names = names
        self.times = {}

    def __call__(self, result):
        loader = unittest.TestLoader()
        for name in self.names:
            start = time.perf_counter()
            try:
                suite = loader.loadTestsFromName(name)
            except Exception:
                suite = unittest.TestSuite([failed_import(name, traceback.format_exc())])
            suite(result)
            self.times[name] = time.perf_counter() - start
        return result


def failed_import(name, text):
    def load():
        raise ImportError(f"{name} did not load:\n{text}")
    return unittest.FunctionTestCase(load, description=name)


def run(names, times=None):
    """Run the modules one after another in this process, those with no time first."""
    sys.path.insert(0, str(HERE))
    times = load_times() if times is None else times
    say_untimed(names, times)
    timed = Timed(order(names, times))
    result = unittest.TextTestRunner().run(timed)
    print_times(timed.times)
    return result.wasSuccessful()


def run_parallel(names, jobs, times):
    """Run the modules jobs at a time, each in a process of its own, slowest first.

    Each module's output is printed whole when it ends, so two never interleave.
    """
    lock = threading.Lock()
    took, failed, ran = {}, [], []

    def one(name):
        start = time.perf_counter()
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--only", name],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace")
        took[name] = time.perf_counter() - start
        with lock:
            print(f"\n=== {name}: {'ok' if proc.returncode == 0 else 'FAILED'} in {took[name]:.1f}s", flush=True)
            print(proc.stdout.rstrip(), flush=True)
            ran.extend(int(n) for n in re.findall(r"^\S+ (\d+) tests? in ", proc.stdout, re.MULTILINE))
            if proc.returncode:
                failed.append(name)

    say_untimed(names, times)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(one, order(names, times)))
    print_times(took)
    print(f"\nRan {sum(ran)} tests in {len(names)} modules, {jobs} at a time.")
    if failed:
        print(f"FAILED: {', '.join(sorted(failed))}")
    else:
        print("OK")
    return not failed


def print_times(times):
    print("\nModule times, slowest first (python3 tests/shard.py --merge-times reads these):")
    for name, sec in sorted(times.items(), key=lambda kv: -kv[1]):
        print(f"shard-time {name} {sec:.1f}")


def merge_times(logs, path=TIMES, names=None):
    """Take each module's time from the logs, the longest where it appears twice.

    A module the logs do not mention keeps its time; one no longer on disk loses it.
    """
    seen = {}
    for log in logs:
        for name, sec in TIME_LINE.findall(Path(log).read_text(errors="replace")):
            seen[name] = max(seen.get(name, 0.0), float(sec))
    names = set(modules() if names is None else names)
    times = {n: t for n, t in {**load_times(path), **seen}.items() if n in names}
    path.write_text(json.dumps({n: round(times[n], 1) for n in sorted(times)}, indent=2) + "\n")
    return seen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("shard", nargs="?", help="K/N: run shard K of N")
    parser.add_argument("--list", action="store_true", help="name the shard's modules, run nothing")
    parser.add_argument("--jobs", type=int, default=1, metavar="N",
                        help="run N modules at a time, each in a process of its own")
    parser.add_argument("--os", choices=("linux", "macos"),
                        help="only the modules that job's system runs (MACOS_ONLY), for a shard or a touched list")
    parser.add_argument("--touched", nargs="*", metavar="FILE", help="the modules these changed files run")
    parser.add_argument("--touched-from", nargs=2, metavar=("BASE", "HEAD"),
                        help="the modules the files changed from BASE to HEAD run")
    parser.add_argument("--branch-matrix", nargs=2, metavar=("BASE", "HEAD"),
                        help="the jobs of a branch pull request, as JSON; exit 1 to run the full suite")
    parser.add_argument("--left-for-release", nargs=2, metavar=("BASE", "HEAD"),
                        help="what a branch pull request leaves for the release pull request, as markdown")
    parser.add_argument("--should-rerun", nargs=2, metavar=("JOBS_JSON", "ATTEMPT"),
                        help="exit 0 when every failed job is a runner not acquired, on attempts 1 to 3")
    parser.add_argument("--watch-rerun", nargs=3, metavar=("REPO", "SHA", "EVENT"),
                        help="wait for the Tests, Acceptance and Wall diff runs of SHA and rerun their lost runners")
    parser.add_argument("--branch", help="with --watch-rerun: the head branch whose runs are followed")
    parser.add_argument("--run", nargs="+", metavar="MODULE",
                        help="run just these modules, --jobs at a time (a branch pull request)")
    parser.add_argument("--only", nargs="+", metavar="MODULE", help=argparse.SUPPRESS)
    parser.add_argument("--merge-times", nargs="+", metavar="LOG",
                        help="read the times a run printed into shard-times.json")
    args = parser.parse_args(argv)
    if args.touched is not None or args.touched_from:
        files = args.touched if args.touched is not None else changed_files(*args.touched_from)
        picked = touched(files)
        print("ALL" if picked is None else "\n".join(on_os(picked, args.os)))
        return 0
    if args.branch_matrix:
        picked = touched(changed_files(*args.branch_matrix))
        matrix = None if picked is None else branch_matrix(picked)
        if matrix is None:
            return 1
        print(json.dumps(matrix, separators=(",", ":")))
        return 0
    if args.left_for_release:
        print(left_for_release(changed_files(*args.left_for_release)))
        return 0
    if args.should_rerun:
        jobs = json.loads(Path(args.should_rerun[0]).read_text())
        return 0 if should_rerun(jobs, args.should_rerun[1]) else 1
    if args.watch_rerun:
        return watch(*args.watch_rerun, branch=args.branch)
    if args.merge_times:
        seen = merge_times(args.merge_times)
        print(f"{len(seen)} module times read into {TIMES.name}.")
        return 0
    if args.run:
        if args.jobs > 1:
            return 0 if run_parallel(args.run, args.jobs, load_times()) else 1
        return 0 if run(args.run) else 1
    if args.only:
        sys.path.insert(0, str(HERE))
        result = unittest.TextTestRunner().run(Timed(args.only))
        return 0 if result.wasSuccessful() else 1
    if not args.shard:
        parser.error("name a shard, such as 2/4")
    try:
        names = shard(args.shard, os=args.os)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    if args.list:
        say_untimed(names, load_times(), sys.stderr)
        print("\n".join(names))
        return 0
    if args.jobs > 1:
        return 0 if run_parallel(names, args.jobs, load_times()) else 1
    return 0 if run(names) else 1


if __name__ == "__main__":
    sys.exit(main())
