"""Ordinary work under On: what the read guard lets through although a word in it names a folder over several zones, and
everything beside it that stays refused.

TABLE is the list, a row for each command: its verdict on v0.115.0, its verdict now, and what allows a change. Every row runs as
Claude Code sends it and in each form Codex uses. To hold the first column against that release, copy this file and
read_guard_case.py into its tests/ folder and run them there with GARRICK_GUARD_TABLE=v0.115.0.

    cd tests && python3 -m unittest test_read_guard_ordinary
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import unittest
from unittest import mock

from read_guard_case import GUARD, REPO, SENTENCE, GuardCase, put

ALLOW, DENY = "allow", "deny"
CD, GIT, LIST, RECALL, AFTER = "a folder", "git", "a listing", "Recall", "judged from that folder"
OLD = os.environ.get("GARRICK_GUARD_TABLE") == "v0.115.0"

# {r} is the workspace, {l} a link in the session's project that leads to the workspace. The session is a project's.
TABLE = [
    # -- the folder itself
    ("cd {r}", DENY, ALLOW, CD),
    ("cd {r}/", DENY, ALLOW, CD),
    ("cd '{r}'", DENY, ALLOW, CD),
    ("cd ../../..", DENY, ALLOW, CD),
    ("cd {r}/Zones", DENY, ALLOW, CD),
    ("cd {r}/Wikis", DENY, ALLOW, CD),
    ("cd {r}/Wikis/Meetings/wiki", DENY, ALLOW, CD),
    ("cd {r}/Zones/Personal", DENY, ALLOW, CD),
    ("cd {l}", DENY, ALLOW, CD),
    ("cd {r} && cd Zones/Work/Acme && pwd", DENY, ALLOW, CD),
    ("cd {r}/Zones/Work", ALLOW, ALLOW, ""),
    ("cd Threads && ls", ALLOW, ALLOW, ""),
    # -- git, by what it prints
    ("cd {r} && git status", DENY, ALLOW, GIT),
    ("cd {r}; git status --short", DENY, ALLOW, GIT),
    ("cd {r}\ngit status --porcelain", DENY, ALLOW, GIT),
    ("git -C {r} status", DENY, ALLOW, GIT),
    ("cd {r} && git status 2>&1 | head -20", DENY, ALLOW, GIT),
    ("cd {r} && git status 2>/dev/null", DENY, ALLOW, GIT),
    ("cd {r} && git add -- System/rules.md && git commit -m \"Rules: one more\"", DENY, ALLOW, GIT),
    ("cd {r} && git add -A && git commit -qm 'Rules' && git push origin main", DENY, ALLOW, GIT),
    ("cd {r} && git commit -m \"$(cat <<'EOF'\nRules: one more (short)\n\nCo-Authored-By: Jo <jo@home.example>\nEOF\n)\"", DENY, ALLOW, GIT),
    ("git -C {r} pull --ff-only", DENY, ALLOW, GIT),
    ("cd {r} && git fetch --all --prune", DENY, ALLOW, GIT),
    ("git -C {r}/Wikis push", DENY, ALLOW, GIT),
    ("git -C {r}/Wikis fetch origin", DENY, ALLOW, GIT),
    ("cd {r} && git -C Wikis add -- Knowledge/raw/standard.* Knowledge/wiki/standard.md", DENY, ALLOW, GIT),
    ("cd {r} && git -C Wikis add -- Meetings/wiki/acme-kickoff.md", DENY, ALLOW, GIT),
    ("cd {r} && git -C Zones/Work log --since=midnight --name-only --format='%h %s' -- Acme/", DENY, ALLOW, AFTER),
    ("cd {r} && git -C \"Zones/Work\" status --porcelain --untracked-files=all -- \"Acme/\"", DENY, ALLOW, AFTER),
    ("cd {r} && git -C Zones/Work add -- Todo.md && git -C Zones/Work commit -m 'Work: a line'", DENY, ALLOW, AFTER),
    ("git -C .. status", ALLOW, ALLOW, ""),
    ("git -C ../.. status", DENY, ALLOW, GIT),
    ("git add Acme.md && git commit -m 'Acme: a note'", ALLOW, ALLOW, ""),
    # git that prints names or content, or can be made to
    ("cd {r} && git push -u origin main && git fetch origin", DENY, ALLOW, GIT),
    # a word git does not know as a remote is a folder to it, and it takes that folder's files in
    ("cd {r} && git pull --rebase Wikis", DENY, DENY, ""),
    ("git -C {r} pull -q --rebase Wikis", DENY, DENY, ""),
    ("cd {r} && git pull wikis", DENY, DENY, ""),
    ("cd {r} && git fetch Wikis", DENY, DENY, ""),
    ("cd {r} && git push Wikis main", DENY, DENY, ""),
    ("cd {r} && git fetch -- Wikis", DENY, DENY, ""),
    ("cd {r} && git fetch -q Zones", DENY, DENY, ""),
    ("cd {r}/Zones && git pull --rebase Personal", DENY, DENY, ""),
    ("cd {r} && git pull .", DENY, DENY, ""),
    ("cd {r} && git pull ./Wikis", DENY, DENY, ""),
    ("cd {r} && git pull upstream", DENY, DENY, ""),
    ("cd {r} && git fetch host:Wikis", DENY, DENY, ""),
    ("cd {r} && git fetch ext::sh", DENY, DENY, ""),
    ("cd {r} && git fetch file://{r}/Wikis", DENY, DENY, ""),
    ("cd {r} && git -C Wikis push Meetings", DENY, DENY, ""),
    ("cd {r} && git -C Zones/Work fetch Acme", DENY, DENY, ""),
    ("cd {r} && git log", DENY, DENY, ""),
    ("cd {r} && git log -1 --stat", DENY, DENY, ""),
    ("cd {r} && git show", DENY, DENY, ""),
    ("cd {r} && git diff", DENY, DENY, ""),
    ("cd {r} && git grep price", DENY, DENY, ""),
    ("cd {r} && git ls-files", DENY, DENY, ""),
    ("cd {r} && git stash list -p", DENY, DENY, ""),
    ("cd {r} && git blame System/rules.md", DENY, DENY, ""),
    ("cd {r} && git", DENY, DENY, ""),
    ("cd {r} && git status -v", DENY, DENY, ""),
    ("cd {r} && git status -uall", DENY, DENY, ""),
    ("cd {r} && git status --untracked-files=all", DENY, DENY, ""),
    ("cd {r} && git status --ignored", DENY, DENY, ""),
    ("cd {r} && git status Zones", DENY, DENY, ""),
    ("cd {r} && git add -v .", DENY, DENY, ""),
    ("cd {r} && git add -n .", DENY, DENY, ""),
    ("cd {r} && git add -p", DENY, DENY, ""),
    ("cd {r} && git add -i", DENY, DENY, ""),
    ("cd {r} && git add --pathspec-from-file=Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r} && git add Zones/Personal/*/*", DENY, DENY, ""),
    ("cd {r} && git add System/*/../../Zones/Personal/*", DENY, DENY, ""),
    ("cd {r} && git -C System add Zones/Personal/Birch/*", DENY, DENY, ""),
    ("cd {r} && git add ':(glob)**/*.md'", DENY, DENY, ""),
    ("cd {r} && git commit", DENY, DENY, ""),
    ("cd {r} && git commit -v -m x", DENY, DENY, ""),
    ("cd {r} && git commit --dry-run -m x", DENY, DENY, ""),
    ("cd {r} && git commit -F Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r} && git commit -F System/rules.md", DENY, DENY, ""),
    ("cd {r} && git commit -t System/rules.md -m x", DENY, DENY, ""),
    ("cd {r} && git commit --amend -m x", DENY, DENY, ""),
    ("cd {r} && git commit -C HEAD", DENY, DENY, ""),
    ("cd {r} && git commit -m \"$(cat Zones/Personal/Birch/Birch.md)\"", DENY, DENY, ""),
    ("cd {r} && git commit -m \"$(cat <<EOF\n$(cat Zones/Personal/Birch/Birch.md)\nEOF\n)\"", DENY, DENY, ""),
    ("cd {r} && git commit -m \"$(cat <<'EOF'\nx)\" ; grep -rn x . ; echo \"\nEOF\n)\"", DENY, DENY, ""),
    ("cd {r} && git commit -m \"$(cat <<'EOF'\nx\nEOF\ngrep -rn x .\nEOF\n)\"", DENY, DENY, ""),
    ("cd {r} && git push /tmp/elsewhere main", DENY, DENY, ""),
    ("cd {r} && git push --receive-pack='grep -rn x .' origin", DENY, DENY, ""),
    ("cd {r} && git fetch --upload-pack='grep -rn x .' origin", DENY, DENY, ""),
    ("cd {r} && git -c alias.x='!grep -rn x .' x", DENY, DENY, ""),
    ("cd {r} && git -c core.pager='grep -rn x .' status", DENY, DENY, ""),
    ("cd {r} && git -c core.fsmonitor='cat Zones/Personal/Birch/Birch.md' status", DENY, DENY, ""),
    ("cd {r} && git --exec-path=. status", DENY, DENY, ""),
    ("git --git-dir={r}/Zones/Personal/.git --work-tree={r} status", DENY, DENY, ""),
    ("cd {r} && git --work-tree=Zones/Personal status", DENY, DENY, ""),
    ("cd {r} && GIT_DIR=Zones/Personal/.git git status", DENY, DENY, ""),
    # the wikis' repository: these print the names of its files
    ("git -C {r}/Wikis status", DENY, DENY, ""),
    ("git -C {r}/Wikis/Meetings status", DENY, DENY, ""),
    ("cd {r}/Wikis && git status", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings && git status --short", DENY, DENY, ""),
    ("git -C {r}/Wikis commit -m x", DENY, DENY, ""),
    ("git -C {r}/Wikis commit -q -m x", DENY, DENY, ""),
    ("git -C {r}/Wikis pull", DENY, DENY, ""),
    ("git -C {r}/Wikis pull -q --ff-only", DENY, DENY, ""),
    ("git -C {r}/Wikis log -1", DENY, DENY, ""),
    ("git -C {r}/Wikis add .", DENY, DENY, ""),
    ("git -C {r}/Wikis add -A", DENY, DENY, ""),
    ("git -C {r}/Wikis add Meetings", DENY, DENY, ""),
    ("git -C {r}/Wikis add 'Meetings/wiki/*'", DENY, DENY, ""),
    ("git -C {r}/Wikis add -- Meetings/wiki/birch-pricing.md", DENY, DENY, ""),
    ("cd {r} && git -C Wikis/Knowledge status", DENY, DENY, ""),
    # another walled zone's repository
    ("git -C {r}/Zones/Personal status", DENY, DENY, ""),
    ("git -C {r}/Zones/Personal add x.md", DENY, DENY, ""),
    ("git -C {r}/Zones/Personal commit -m x", DENY, DENY, ""),
    ("cd {r}/Zones/Personal && git push", DENY, DENY, ""),
    ("cd {r} && git -C Zones -C Personal status", DENY, DENY, ""),
    ("cd {r} && git -C Zones/Work diff --no-index /dev/null ../Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r} && git -C Zones/Work diff /dev/null ../Personal/Birch/Birch.md", DENY, DENY, ""),
    # -- a listing of a top folder
    ("ls {r}", DENY, ALLOW, LIST),
    ("ls {r}/Zones", DENY, ALLOW, LIST),
    ("ls {r}/Wikis", DENY, ALLOW, LIST),
    ("ls ../../..", DENY, ALLOW, LIST),
    ("ls -la {r} {r}/Zones", DENY, ALLOW, LIST),
    ("ls {l}/", DENY, ALLOW, LIST),
    ("cd {r} && ls", DENY, ALLOW, LIST),
    ("cd {r} && ls Zones Wikis", DENY, ALLOW, LIST),
    ("cd {r} && ls .", DENY, ALLOW, LIST),
    ("cd {r}/Zones && ls -1", DENY, ALLOW, LIST),
    ("cd {r} && ls Zones/Work/Acme", DENY, ALLOW, AFTER),
    ("ls Threads", ALLOW, ALLOW, ""),
    ("ls {r}/Wikis/Knowledge", ALLOW, ALLOW, ""),
    ("ls -R {r}", DENY, DENY, ""),
    ("ls -laR {r}/Zones", DENY, DENY, ""),
    ("ls --recursive {r}", DENY, DENY, ""),
    ("ls {r} -R", DENY, DENY, ""),
    ("ls {r}/*", DENY, DENY, ""),
    ("ls {r}/Zones/*", DENY, DENY, ""),
    ("ls -d {r}/Zones/*/", DENY, DENY, ""),
    ("ls {r}/Zones/Personal", DENY, DENY, ""),
    ("ls {r}/Wikis {r}/Wikis/Meetings", DENY, DENY, ""),
    ("ls {r}/Wikis/Meetings", DENY, DENY, ""),
    ("ls {r}/Wikis/Meetings/raw/inbox", DENY, DENY, ""),
    ("cd {r} && ls -R", DENY, DENY, ""),
    ("cd {r} && ls *", DENY, DENY, ""),
    ("cd {r} && ls Zones/{{Work,Personal}}", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings && ls", DENY, DENY, ""),
    ("cd {r}/Wikis && ls Meetings", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki && ls -l", DENY, DENY, ""),
    ("cd {r}/Zones/Personal && ls", DENY, DENY, ""),
    ("cd {r}/Zones/Personal/Birch && ls .", DENY, DENY, ""),
    ("tree {r}", DENY, DENY, ""),
    ("find {r} -maxdepth 1", DENY, DENY, ""),
    ("du -a {r}", DENY, DENY, ""),
    # -- after a cd: a search, a wildcard, a file behind a wall
    ("cd {r} && grep -rn x", DENY, DENY, ""),
    ("cd {r} && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && grep -rn x Zones/Work ..", DENY, DENY, ""),
    ("cd {r} && grep -rn x -f Zones/Work/Todo.md .", DENY, DENY, ""),
    ("cd {r} && rg x", DENY, DENY, ""),
    ("cd {r} && rg x .", DENY, DENY, ""),
    ("cd {r} && true | rg x", DENY, DENY, ""),
    ("cd {r} && true | grep -r x", DENY, DENY, ""),
    ("cd {r} && find . -name '*x*'", DENY, DENY, ""),
    ("cd {r} && cat */*/*.md", DENY, DENY, ""),
    ("cd {r} && cat Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r} && cat Zones/Work/../Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r}/Wikis; cat Meetings/wiki/birch-pricing.md", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki && cat birch-pricing.md", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki && head -5 index.md", DENY, DENY, ""),
    ("cd {r}/Zones/Personal/Birch && cat Birch.md", DENY, DENY, ""),
    ("cd {r}/Zones/Personal/Birch && cat < Birch.md", DENY, DENY, ""),
    ("cd {r} && tail -n 5 < Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {l} && grep -rn x .", DENY, DENY, ""),
    ("cd {l} && cat Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {l}/Zones/Personal && ls", DENY, DENY, ""),
    ("cd {r} && cd .. && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && cat Zones/Work/Acme/Acme.md", DENY, ALLOW, AFTER),
    ("cd {r} && grep -rn price Zones/Work/Acme", DENY, ALLOW, AFTER),
    ("cd {r} && head -20 System/rules.md | grep -n rule", DENY, ALLOW, AFTER),
    # every way to put one command after another, or inside one
    ("cd {r}; grep -rn x .", DENY, DENY, ""),
    ("cd {r}\ngrep -rn x .", DENY, DENY, ""),
    ("cd {r} || grep -rn x .", DENY, DENY, ""),
    ("cd {r} | grep -rn x .", DENY, DENY, ""),
    ("cd {r} & grep -rn x .", DENY, DENY, ""),
    ("cd {r} && git status; grep -rn x .", DENY, DENY, ""),
    ("cd {r} && git status | xargs cat", DENY, DENY, ""),
    ("cd {r} && git status && cat Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("ls {r}; cat {r}/Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("ls {r} | xargs -I% ls {r}/%", DENY, DENY, ""),
    ("(cd {r} && grep -rn x .)", DENY, DENY, ""),
    ("{{ cd {r}; grep -rn x .; }}", DENY, DENY, ""),
    ("pushd {r} && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && cd Zones/Work/Acme && cd - && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && cd && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && cd \"$X\" && ls", DENY, DENY, ""),
    ("CDPATH={r} cd Zones && ls", DENY, DENY, ""),
    ("cd {r} && cd Zones && cd Personal && ls", DENY, DENY, ""),
    ("cd {r} && false && cd Zones/Work/Acme; grep -rn x .", DENY, DENY, ""),
    ("cd {r} && git status && cd Zones/Work/Acme; grep -rn x .", DENY, DENY, ""),
    ("cd {r}; true || cd Zones/Work/Acme; grep -rn x .", DENY, DENY, ""),
    ("cd {r} || true || cd System && cat Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r}; true || cd Zones/Work/Acme && grep -rn x .", DENY, DENY, ""),
    ("cd {r}; true || cd Zones/Work/Acme && true && grep -rn x .", DENY, DENY, ""),
    # a cd that fails in the shell, though the path without its `..` is there
    ("cd {r}/Zones/Personal/Birch ; cd {r}/Zones/Work/Acme/nothere/.. ; cat Birch.md", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki ; cd {r}/Zones/Work/Acme/nothere/.. ; ls", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki\ncd {r}/Zones/Work/Acme/nothere/..\ncat birch-pricing.md", DENY, DENY, ""),
    ("cd {r} ; cd {r}/Zones/Work/Acme/nothere/.. ; grep -rn Birch .", DENY, DENY, ""),
    ("cd {r} ; cd {r}/Zones/Work/Acme/Acme.md/.. ; grep -rn x .", DENY, DENY, ""),
    ("cd {r}/Zones/Work/nothere/.. && git status", ALLOW, ALLOW, ""),
    ("cd {r}/System/nothere/../.. && ls", ALLOW, ALLOW, ""),      # a cd to nothing: the ls never runs
    ("cd {r} && cd System/nothere/../.. && ls", DENY, DENY, ""),
    ("cd {r} && cd System/rules.md/../.. && ls", DENY, DENY, ""),
    # after `;` or a new line a cd is never taken to have worked, whatever it leads to
    ("cd {r}/Zones/Personal/Birch ; cd {r}/Zones/Work/Acme ; cat Birch.md", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki\ncd {r}/Zones/Work/Acme\nls", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings/wiki && cd {r}/Zones/Work/Acme && ls", DENY, ALLOW, AFTER),
    ("cd {r}/Zones/Personal/Birch ; cd {r} ; cat System/rules.md ; head -3 Birch.md", DENY, DENY, ""),
    ("cd {r} && cd Zones/Work/Nowhere; ls -l; grep -rn x .", DENY, DENY, ""),
    ("cd {r} && cd Zones/Work/Acme | true; grep -rn x .", DENY, DENY, ""),
    ("for d in Zones Wikis; do cd {r}/$d; ls; done", ALLOW, ALLOW, ""),      # unread, as every word with a variable is
    ("for d in Zones Wikis; do cd {r}; ls $d; done", DENY, DENY, ""),
    ("while cd {r}; do grep -rn x .; done", DENY, DENY, ""),
    ("if cd {r}; then grep -rn x .; fi", DENY, DENY, ""),
    ("env -C {r} grep -rn x .", DENY, DENY, ""),
    ("command cd {r} && grep -rn x .", DENY, DENY, ""),
    ("builtin cd {r} && grep -rn x .", DENY, DENY, ""),
    ("cd {r} && eval 'grep -rn x .'", DENY, DENY, ""),
    ("cd {r} && bash -c 'grep -rn x .'", DENY, DENY, ""),
    ("cd {r} && python3 -c \"print(open('Zones/Personal/Birch/Birch.md').read())\"", DENY, DENY, ""),
    ("cd {r} && echo $(grep -rn x .)", DENY, DENY, ""),
    ("cd {r} && echo `grep -rn x .`", DENY, DENY, ""),
    ("cd {r} && echo \"$(grep -rn x .)\"", DENY, DENY, ""),
    ("cd {r} && echo *", DENY, DENY, ""),
    ("cd {r} && cat <<EOF\n$(grep -rn x .)\nEOF", DENY, DENY, ""),
    ("cd {r} && cat <(grep -rn x .)", DENY, DENY, ""),
    ("cd {r} && git status > Zones/Work/Acme/out.md", DENY, DENY, ""),
    ("cd {r} && make", DENY, DENY, ""),
    ("cd {r} && tar cf - .", DENY, DENY, ""),
    ("cd {r} && awk 1 System/rules.md", DENY, DENY, ""),
    ("cd {r} && ./ls", DENY, DENY, ""),
    ("cd {r} && ! ls", DENY, DENY, ""),
    ("cd {r} && ls # {r}", DENY, DENY, ""),
    ("cd {r} && cat 'unbalanced", ALLOW, ALLOW, ""),      # unread, as every unbalanced quote is
    # with no path in it, from where the call is made
    ("cd .. && cd .. && cd .. && grep -rn x .", ALLOW, DENY, ""),
    ("cd .. && cd .. && cd Personal && cat Todo.md", ALLOW, DENY, ""),
    # -- Recall, and Garrick's own tools
    ("cd {r} && python3 System/tools/recall.py search price", DENY, ALLOW, RECALL),
    ("cd {r} && python3 System/tools/recall.py search \"the price\" --after 2026-06-01 --limit 5", DENY, ALLOW, RECALL),
    ("cd {r} && python3 System/tools/recall.py search 'retry flag' --sessions --raw --pack 4000 | head -40", DENY, ALLOW, RECALL),
    ("cd \"{r}\" && python3 \"System/tools/recall.py\" search \"Zones/Personal\" --wiki=Meetings", DENY, ALLOW, RECALL),
    ("cd {r}; python3 System/tools/recall.py search price", DENY, ALLOW, RECALL),
    ("cd {r}\npython3 System/tools/recall.py search price", DENY, ALLOW, RECALL),
    ("cd {r}/Wikis/Meetings; cd {r}; python3 System/tools/recall.py search price", DENY, DENY, ""),
    ("cd {r}; python3 {r}/System/tools/recall.py search price", DENY, ALLOW, RECALL),
    ("cd {r} && python3 {r}/System/tools/recall.py search price", DENY, ALLOW, RECALL),
    ("python3 ../../../System/tools/recall.py search price", ALLOW, ALLOW, ""),
    ("python3 {r}/System/tools/recall.py search \"the price\" --sessions", ALLOW, ALLOW, ""),
    ("python3 {r}/System/tools/recall.py search \"{r}/Zones\"", DENY, ALLOW, RECALL),
    ("cd {r} && python3 System/tools/recall.py search price && grep -rn price .", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/recall.py search price | xargs cat", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/recall.py search *", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/recall.py --root . search price", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/recall.py search price --root .", DENY, DENY, ""),
    ("cd {r} && python3 -i System/tools/recall.py search price", DENY, DENY, ""),
    ("cd {r} && CLAUDE_PROJECT_DIR={r} python3 System/tools/recall.py search price", DENY, DENY, ""),
    ("cd {r} && python3 Zones/Work/Acme/recall.py search price", DENY, DENY, ""),
    ("cd {r} && python3 System/planted/recall.py search price", DENY, DENY, ""),
    ("cd {r}/Zones/Personal && python3 ../../System/tools/recall.py search price", DENY, DENY, ""),
    ("cd {r}/Wikis/Meetings && python3 ../../System/tools/recall.py search price", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/check.py", DENY, ALLOW, AFTER),
    ("cd {r} && python3 System/tools/scaffold.py checkpoint --read --zone Work --project Acme --thread Kickoff", DENY, ALLOW, AFTER),
    ("cd {r} && python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Kickoff/.wrap-1.json", DENY, ALLOW, AFTER),
    ("cd {r} && python3 System/tools/wrap.py < Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/check.py Zones", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/scaffold.py checkpoint --read --zone Personal --project Birch", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/fade.py list --wiki Meetings", DENY, DENY, ""),
    ("cd {r} && python3 System/tools/x.py --file=Zones/Personal/Birch/Birch.md", DENY, DENY, ""),
]


def repository(folder):
    """The least that git takes for a repository."""
    put(folder / ".git/HEAD", "ref: refs/heads/main\n")
    (folder / ".git/objects").mkdir()
    (folder / ".git/refs").mkdir()


def load_guard():
    spec = importlib.util.spec_from_file_location("read_guard_for_the_table", str(GUARD))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Case(GuardCase):
    """Runs the guard in this process, a few hundred calls to a test: the hook around it is test_read_guard's."""

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        super().setUp()
        self.settings(**{"read-guard": "enforce"})
        for folder in ("", "Wikis", "Zones/Work", "Zones/Personal"):
            repository(self.root / folder)
        self.link = self.acme / "all"
        self.link.symlink_to(self.root)
        put(self.root / "Zones/Personal/Todo.md", "# Todo\n")
        put(self.acme / "recall.py")
        (self.root / "System/planted").mkdir()
        (self.root / "System/planted/recall.py").symlink_to(self.acme / "recall.py")
        put(self.root / "Wikis/Meetings/raw/inbox/a-call.txt", "x\n")

    def ask(self, given, home=None, cwd=None, tool="Bash", marker=True, **event):
        """(verdict, reason) of one call."""
        home = home or self.acme
        event = dict({"session_id": self.session, "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd or home),
                      "tool_input": given if isinstance(given, dict) else {"command": given}}, **event)
        with mock.patch.dict(os.environ, self.env(home if marker else None), clear=True):
            reply = self.guard.handle(event)
        return (ALLOW, "") if reply is None else self.decision(reply)

    def fill(self, command):
        return command.format(r=self.root, l=self.link)


class TestTable(Case):
    def rows(self):
        for command, before, now, why in TABLE:
            yield self.fill(command), before if OLD else now, why

    def test_every_row_as_claude_code_sends_it_from_a_project(self):
        for command, verdict, _ in self.rows():
            with self.subTest(command=command):
                self.assertEqual(verdict, self.ask(command)[0])

    def test_every_row_in_each_of_codexs_forms(self):
        for command, verdict, _ in self.rows():
            for tool, given in (("Bash", {"command": command}), ("exec_command", {"cmd": command}),
                                ("shell", {"command": ["bash", "-lc", command]})):
                with self.subTest(command=command, tool=tool):
                    self.assertEqual(verdict, self.ask(given, tool=tool, marker=False)[0])

    def test_every_row_that_names_the_workspace_from_the_zones_own_folder(self):
        for (raw, *_), (command, verdict, _) in zip(TABLE, self.rows()):
            if "{r}" in raw:
                with self.subTest(command=command):
                    self.assertEqual(verdict, self.ask(command, home=self.root / "Zones/Work")[0])

    def test_a_row_opens_only_for_a_reason_written_beside_it(self):
        for command, before, now, why in TABLE:
            with self.subTest(command=command):
                self.assertEqual((before, now) == (DENY, ALLOW), bool(why))

    @unittest.skipIf(OLD, "about this release")
    def test_a_refusal_is_the_wall_sentence_and_names_nothing(self):
        for command, verdict, _ in self.rows():
            if verdict == DENY:
                with self.subTest(command=command):
                    self.assertIn(self.ask(command)[1], (SENTENCE, SENTENCE + " " + self.guard.SEARCH_POINTER))


@unittest.skipIf(OLD, "about this release")
class TestOtherSessions(Case):
    def test_a_session_opened_in_a_wiki(self):
        home = self.root / "Wikis/Meetings"
        for command, verdict in (("cd {r} && git status", ALLOW), ("ls {r}/Zones", ALLOW), ("ls ..", ALLOW), ("ls wiki", ALLOW),
                                 ("cd {r}/Wikis && ls Meetings/wiki", ALLOW), ("cd {r} && ls Zones/Work", DENY),
                                 ("cd {r} && grep -rn x .", DENY), ("cd {r}/Wikis && git log", DENY),
                                 ("cd {r}/Zones/Work && cat Todo.md", DENY)):
            with self.subTest(command=command):
                self.assertEqual(verdict, self.ask(self.fill(command), home=home)[0])

    def test_a_session_opened_in_a_folder_over_several_zones_is_judged_there_as_before(self):
        home = self.root / "Wikis"
        for command, verdict in (("ls", ALLOW), ("make", ALLOW), ("git log", ALLOW), ("grep -rn x .", ALLOW),
                                 ("cd {r} && ls", ALLOW), ("cd {r}/Wikis && grep -rn x .", DENY), ("cat Meetings/wiki/acme-kickoff.md", DENY)):
            with self.subTest(command=command):
                self.assertEqual(verdict, self.ask(self.fill(command), home=home)[0])

    def test_a_session_at_the_root_reads_everything(self):
        for command in ("grep -rn x .", "cat Zones/Personal/Birch/Birch.md", "cd Wikis/Meetings && ls"):
            self.assertEqual(ALLOW, self.ask(command, home=self.root)[0])


@unittest.skipIf(OLD, "about this release")
class TestTheFolderStays(Case):
    """Claude Code keeps the folder a `cd` led to for the next call, whose event has it as its `cwd`."""

    NO_PATH = ("grep -rn x", "grep -rn x .", "rg x", "ls -R", "find . -name x", "find .", "git grep x", "git log", "git log -p", "cat *",
               "tar cf - .", "python3 -c 'print(1)'", "echo $(cat index.md)", "(ls -R)", "bash -c 'grep -rn x .'", "make")

    def after_cd(self, folder, command, **more):
        self.start(self.acme)
        self.assertEqual(ALLOW, self.ask("cd %s" % folder)[0])
        return self.ask(command, cwd=folder, **more)[0]

    def test_a_search_with_no_path_in_the_next_call_is_judged_by_the_folder(self):
        for folder in ("", "Zones", "Wikis", "Wikis/Meetings", "Wikis/Meetings/wiki", "Zones/Personal", "Zones/Personal/Birch"):
            for command in self.NO_PATH:
                with self.subTest(folder=folder, command=command):
                    self.assertEqual(DENY, self.after_cd(self.root / folder, command))

    def test_a_bare_name_behind_a_wall_in_the_next_call_is_refused(self):
        self.assertEqual(DENY, self.after_cd(self.root / "Zones/Personal/Birch", "cat Birch.md"))
        self.assertEqual(DENY, self.after_cd(self.root / "Wikis/Meetings/wiki", "cat birch-pricing.md"))
        self.assertEqual(DENY, self.after_cd(self.root / "Wikis/Meetings", "ls"))
        self.assertEqual(DENY, self.after_cd(self.root / "Zones/Personal", "ls"))

    def test_ordinary_work_in_the_next_call_goes_ahead(self):
        for command in ("ls", "ls Zones", "git status", "cat System/rules.md", "cat Zones/Work/Acme/Acme.md", "cd Zones/Work/Acme",
                        "python3 System/tools/recall.py search price", "python3 System/tools/check.py", "grep -rn x Zones/Work/Acme"):
            with self.subTest(command=command):
                self.assertEqual(ALLOW, self.after_cd(self.root, command))

    def test_back_in_the_sessions_own_places_nothing_is_new(self):
        for folder in (self.acme, self.root / "Zones/Work", self.root / "Wikis/Knowledge", self.root / "System", self.root.parent):
            for command in ("grep -rn x .", "make", "cat *", "git log", "find . -name x"):
                with self.subTest(folder=folder, command=command):
                    self.assertEqual(ALLOW, self.ask(command, cwd=folder)[0])

    def test_with_no_marker_a_recorded_session_is_held_the_same_way(self):
        self.start(self.acme)
        self.assertEqual(DENY, self.ask("grep -rn x .", cwd=self.root, marker=False)[0])


@unittest.skipIf(OLD, "about this release")
class TestModes(Case):
    def test_watch_lets_all_through_and_notes_only_what_on_would_stop(self):
        self.settings(**{"read-guard": "warn"})
        for command in ("cd {r} && git status", "ls {r}/Zones", "cd {r} && grep -rn x .", "cat {r}/Zones/Personal/Birch/Birch.md"):
            self.assertEqual(ALLOW, self.ask(self.fill(command))[0])
        self.assertEqual([ALLOW, ALLOW, DENY, DENY], [l["decision"] for l in self.log_lines()])

    def test_a_command_that_passes_leaves_the_line_it_left_before_with_no_refusal(self):
        self.ask("cd %s && git status" % self.root)
        self.ask("ls %s/Wikis" % self.root)
        lines = self.log_lines()
        self.assertEqual([ALLOW, ALLOW], [l["decision"] for l in lines])
        for line in lines:
            self.assertLessEqual(set(line), {"t", "tool", "decision", "zone", "id", "project", "session", "file", "part"})

    def test_ask_me_asks_for_a_wall_and_never_for_a_folder_over_several_zones(self):
        self.settings(**{"read-guard": "enforce", "read-guard-cross-zone": "ask"})
        self.assertEqual("ask", self.ask("cat {r}/Zones/Personal/Birch/Birch.md".format(r=self.root))[0])
        self.assertEqual("ask", self.ask("cat Birch.md", cwd=self.birch)[0])
        self.assertEqual(DENY, self.ask("grep -rn x .", cwd=self.root)[0])
        self.assertEqual(ALLOW, self.ask("cd %s && ls" % self.root)[0])

    def test_a_scheduled_job_is_never_refused(self):
        self.extra_env = {"GARRICK_HEADLESS": "1"}
        self.assertEqual(ALLOW, self.ask("grep -rn x .", cwd=self.root)[0])

    def test_the_guards_own_folder_stays_closed(self):
        put(self.state / "read-guard.log", "x\n")
        for command in ("cd %s && ls" % self.state, "cd %s && ls && cat read-guard.log" % self.state,
                        "cd {0} && cd {1} && cat {2}/read-guard.log".format(self.root, self.state.parent, self.state.name),
                        "cd {0} && grep -rn x {1}".format(self.root, self.state.parent)):
            with self.subTest(command=command):
                self.assertEqual(DENY, self.ask(command)[0])

    def test_codexs_own_folder_for_a_command_is_not_guessed_at(self):
        self.assertEqual(DENY, self.ask({"cmd": "ls %s" % self.root, "workdir": str(self.root / "Wikis/Meetings")},
                                        tool="exec_command", marker=False)[0])

    def test_a_list_of_words_is_one_command(self):
        for given, verdict in ((["ls", str(self.root)], ALLOW), (["git", "-C", str(self.root), "status"], ALLOW),
                               (["ls", "-R", str(self.root)], DENY), (["ls", str(self.root), "&&", "grep", "-r", "x"], DENY),
                               (["ls", str(self.root) + "/*"], DENY)):
            with self.subTest(given=given):
                self.assertEqual(verdict, self.ask({"command": given}, tool="shell", marker=False)[0])

    def test_a_remote_whose_name_is_a_folder_is_refused(self):
        for place, name, command in ((self.root, "origin", "cd {r} && git pull origin main"), (self.root, "origin", "cd {r} && git fetch"),
                                     (self.root, "origin.git", "cd {r} && git -C System fetch origin"),
                                     (self.root / "System", "origin", "cd {r} && git -C System fetch origin"),
                                     (self.root / "Zones/Work", "origin", "cd {r} && git -C Zones/Work/Acme push origin main")):
            command = command.format(r=self.root)
            with self.subTest(place=place, name=name):
                self.assertEqual(ALLOW, self.ask(command)[0])
                (place / name).mkdir()
                self.assertEqual(DENY, self.ask(command)[0])
                (place / name).rmdir()

    def test_git_in_a_zone_with_no_repository_of_its_own_is_the_workspaces(self):
        wide = ("cd {r} && git -C Zones/Ventures/Cedar status --ignored -uall", "cd {r} && git -C Zones/Ventures log --stat",
                "cd {r} && git -C Zones/Ventures/Cedar diff")
        for command in wide:
            self.assertEqual(DENY, self.ask(self.fill(command))[0], command)
        self.assertEqual(ALLOW, self.ask(self.fill("cd {r} && git -C Zones/Ventures status"))[0])
        put(self.root / "Zones/Ventures/.git", "gitdir: ../Personal/.git\n")      # a pointer to another repository
        for command in wide:
            self.assertEqual(DENY, self.ask(self.fill(command))[0], command)
        (self.root / "Zones/Ventures/.git").unlink()
        (self.root / "Zones/Ventures/.git").mkdir()                                # git passes over an empty one
        for command in wide:
            self.assertEqual(DENY, self.ask(self.fill(command))[0], command)
        (self.root / "Zones/Ventures/.git").rmdir()
        repository(self.root / "Zones/Ventures")
        for command in wide:
            self.assertEqual(ALLOW, self.ask(self.fill(command))[0], command)

    def test_the_refusal_of_a_search_leads_to_a_form_that_passes(self):
        reason = self.ask("cd %s && grep -rn x ." % self.root)[1]
        self.assertTrue(reason.startswith(SENTENCE))
        for words in ("recall.py search", "the project's folder", "System/tools", "no cd"):
            self.assertIn(words, reason)
        self.assertEqual(ALLOW, self.ask("python3 ../../../System/tools/recall.py search x")[0])

    def test_a_repository_below_the_top_folder_that_is_none_of_garricks_is_not_known(self):
        (self.root / "Code/.git").mkdir(parents=True)
        self.assertEqual(DENY, self.ask("cd %s && git -C Code status" % self.root)[0])


# What a project's session runs through a day, as the skills and rules write it: from the project's own folder, or from the
# workspace's top folder after a `cd`. `<...>` is filled in as an assistant would.
SESSION = {
    "open": ["git status", "ls Threads", "cat Acme.md", "cat ../Todo.md", "ls {r}", "ls {r}/Zones", "ls {r}/Wikis",
             "cd {r} && cat System/rules.md System/context.md", "cd {r} && cat Zones/Work/AGENTS.md",
             "cd {r} && python3 System/tools/recover.py offer --zone Work --project Acme --thread Kickoff",
             "python3 ../../../System/tools/recall.py related \"Zones/Work/Acme/Threads/Kickoff/Kickoff.md\" --on-open"],
    "work": ["cd {r} && python3 System/status/page_action.py todo-add --zone Work --text \"Send the terms\"",
             "cat {r}/Wikis/Meetings/wiki/acme-kickoff.md", "grep -rn price {r}/Wikis/Knowledge",
             "python3 ../../../System/tools/recall.py search \"invoice export retry\""],
    "wrap": ["git -C \"{r}/Zones/Work\" status --porcelain --untracked-files=all -- \"Acme/\"",
             "cd {r} && git -C \"Zones/Work\" status --porcelain --untracked-files=all -- \"Acme/\"",
             "cd {r} && git -C \"Zones/Work\" log --since=midnight --name-only --format='%h %s' -- \"Acme/\"",
             "cd {r} && python3 System/tools/scaffold.py checkpoint --read --zone Work --project Acme --thread Kickoff",
             "cd {r} && python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Kickoff/.wrap-ab12cd34.json"],
    "commit": ["cd {r} && git -C \"Zones/Work\" add -- \"Acme/Sources/a.md\" && git -C \"Zones/Work\" commit -m \"Acme: terms received\"",
               "cd {r} && git status --porcelain", "git -C {r} add -- System/context.md", "git -C {r} commit -m \"Birch added as a party (birch)\"",
               "cd {r} && git push"],
}


@unittest.skipIf(OLD, "about this release")
class TestOrdinaryWork(Case):
    def setUp(self):
        super().setUp()
        put(self.root / "System/status/page_action.py")
        put(self.acme / "Threads/Kickoff/.wrap-ab12cd34.json", "{}")

    def test_a_projects_day_is_not_refused(self):
        for moment, commands in SESSION.items():
            for command in commands:
                with self.subTest(moment=moment, command=command):
                    self.assertEqual(ALLOW, self.ask(self.fill(command))[0])

    def test_a_recall_search_passes_as_every_skill_writes_it(self):
        """Each `recall.py search` line of the skills, the rules and the tool's own refusal, from the project and from the top."""
        found = set()
        for folder in (REPO / "template/System/skills", REPO / "template/System"):
            for path in folder.rglob("*.md"):
                found |= set(re.findall(r"^\s*(python3 \S*System/tools/recall\.py search [^\n`#]+?)\s*$", path.read_text(encoding="utf-8"), re.M))
        self.assertGreaterEqual(len(found), 5)
        for command in sorted(found):
            for given in (command, "cd %s && %s" % (self.root, command.replace("../../../", "")),
                          command.replace("../../../", str(self.root) + "/")):
                with self.subTest(command=given):
                    self.assertEqual(ALLOW, self.ask(given)[0])

    def test_the_tool_commands_of_the_skills_pass_from_the_top_folder(self):
        """Every whole `python3 System/...` line in a code block of the skills, filled in for this project."""
        fills = {"<Zone>": "Work", "<Project>": "Acme", "<Thread>": "Kickoff"}
        seen = 0
        for path in sorted((REPO / "template/System/skills").rglob("*.md")):
            for command in re.findall(r"^\s*(python3 System/(?:tools|skills)/\S+\.py[^\n`#|]*)$", path.read_text(encoding="utf-8"), re.M):
                for old, new in fills.items():
                    command = command.replace(old, new)
                if re.search(r"[\[<>\\]|\.\.\.|Meetings", command) or not (REPO / "template" / command.split()[1]).is_file():
                    continue                 # a form with choices in it, or one that works on the Meetings pages
                seen += 1
                with self.subTest(command=command):
                    self.assertEqual(ALLOW, self.ask("cd %s && %s" % (self.root, command))[0])
        self.assertGreater(seen, 5)


if __name__ == "__main__":
    unittest.main()
