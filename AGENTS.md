# Garrick

Instructions for any assistant working on this repository. This is the source of Garrick, not a Garrick workspace: `template/` is what an installer copies onto a user's machine, and everything else supports it.

## Layout

| Path | Holds |
|---|---|
| `template/` | The workspace a user gets. Copied, then filled in by the installer |
| `template/System/rules.md` | How an assistant behaves in an installed workspace. Garrick's only copy; a workspace's own rules go in `System/rules.local.md`, which the installer starts from `template/System/rules.local.md` and never lists or updates |
| `template/System/context.md` | Who the user is and who they deal with. Filled in at install |
| `template/System/templates/` | The zone, project and thread templates. The installer makes one copy of `zone/` per zone the user names; `System/tools/scaffold.py` fills all three later |
| `template/System/tools/` | `scaffold.py`, `check.py` and the library they share, `garrick_lib.py`; `check_more.py`, the checks that are not the wall check, which `check.py` loads for a full check and never for a commit; `correct.py`, which stops a wrong value everywhere it was written; `recover.py`, which offers at "open X" a checkpoint from a session that ended with no wrap; `example.py`, which puts the worked example away and brings it back; `release.py`, the one tool that reaches the network, only when asked or switched on; `notifications.py`, every notice Garrick sends, to this Mac; `server_sign.py`, the home server's sign of life and what a laptop copy says when it stops; `discover.py`, which proposes the pieces of work in a folder the user keeps, from names and dates alone, and `extract.py`, which takes the text out of their Office files; neither writes in that folder |
| `template/System/skills/` | Skills, one folder each. The installer links them for every assistant |
| `template/Wikis/` | The two memories: `Meetings/` and `Knowledge/` |
| `install.py` | The installer. `examples/acme.json` is a complete fictional config |
| `install.sh` | What a person pastes into Terminal: it has Apple's tools installed, downloads `garrick.zip`, checks it and runs `install.py`. The copy here names no release; *Releasing* says how the published one is made. **Never run it to try it**: `tests/install_sh_case.py` runs it where it can reach nothing of this Mac |
| `update.py` | `install.py --update`: brings an installed workspace up to this Garrick. It runs one wall step first, when the Zones table has no Walled column: it diffs the installed check and this Garrick's, installs nothing until a yes, then rewrites the tables. Runs from the newer download, never from the workspace; `System/tools/release.py update` downloads a release and runs it. Updates the extras a workspace has copied in, too. Two parts of it are files beside it, in the download only: `update_jobs.py`, the scheduled jobs, and `update_walls.py`, the wall step |
| `split.py` | `install.py --update --split`: moves a workspace's own text out of Garrick's instruction files, `System/rules.md` and each `AGENTS.md`, into the local file beside each (`rules.local.md`, `AGENTS.local.md`), and puts Garrick's back as shipped |
| `release-hashes.json` | The fingerprint of every file each tagged release shipped, and each release's zone template, so an update knows a file still as an older Garrick wrote it, and the digest of each release's whole tree, so it knows an older copy of Garrick it set aside is still as shipped. *Releasing* has the step that rewrites it; a test fails until the result is committed |
| `VERSION` | Which commit a download is: git fills in its lines when GitHub serves a ZIP (`export-subst`). The installer copies the answer into the workspace's `System/garrick-version.json` |
| `examples/demo/` | The demo workspace. `build.py` installs it and replays a month of invented work from `content/` |
| `examples/example-work/` | The worked example: one person's ordinary work, a zone of its own with a shared drive beside it. `build.py` builds it with dates relative to today, into a new workspace or one already installed; `install.py --example` adds it, and `System/tools/example.py` archives and restores it |
| `extras/` | Optional tools outside core: the mail fetcher, scheduled jobs, and the status page with its Mac app. None is installed except the status page, which the installer puts in place; `EXTRAS` in `install.py` says where each goes in a workspace |
| `docs/` | The user documentation. `docs/README.md` is its front page, `docs/extras/` covers the extras |
| `presentation/` | The introduction deck, one HTML file |
| `tools/` | Development tools for this repository. Not shipped. `render.py` takes look-check screenshots of an HTML page, at several widths and themes, with a headless shell |
| `tests/` | `python3 -m unittest discover -s tests`. CI runs it on `main` and on `release-*` pull requests in four Linux shards per Python, plus one macOS job per Python for the modules in `MACOS_ONLY` (`tests/shard.py`) and one for the remote access extra. A branch pull request runs on Linux only, so no macOS runner is waited for: the modules its files touch (`TOUCH_MAP`) on the system Python, or the Linux shards when it touches a file that needs the whole suite, and the run's summary names what was left for the release pull request. A release pull request's macOS jobs, and a push to `main`'s, run on the maintainer's own Mac when the repository variable `MAC_RUNNER` names its label, and on `macos-latest` when it is empty (`tools/ci-runner/`: hosted macOS runners can be hours away). `.github/workflows/rerun.yml` reruns a job of Tests, Acceptance or Wall diff that got no runner, up to three times; `python3 tests/shard.py 2/4 --jobs 3` runs one shard as CI does, by the times in `tests/shard-times.json` |

## Placeholders

- `{{UPPER_CASE}}` is filled by a script. The installer fills `{{ZONE}}` in `template/System/templates/zone/`, once per zone. `System/tools/scaffold.py` fills `{{ZONE}}`, `{{PROJECT}}`, `{{THREAD}}`, `{{PARTY}}` and `{{DATE}}` in `template/System/templates/` when a project or a thread is started, and `{{ZONE}}` for a zone added later.
- `<angle brackets>` are filled by the user, or by their assistant on their behalf.

Never leave a third kind. A file no script can finish and the user cannot recognise as theirs to fill is a broken install.

## Releasing

With the notes for the new version written in `CHANGELOG.md` (installed as `System/garrick-changelog.md`; it holds the last 20 releases, and the older ones are in `CHANGELOG-older.md`, which is not installed) and the work on `main`, review what the release carries before you tag it: `git diff v<last>..main`, read for correctness and for any way past the wall check. A release adds code nobody has read as a whole, and 0.45.0 shipped a way past the wall check that a review of the next two releases found. A finding goes to an issue, or, when it is a way past the wall check, to a private advisory as `SECURITY.md` says, and is fixed before the tag.

A change to how the wall check reads a token is released only when `python3 tests/wall_diff.py <last tag>` shows no row going from refused to passed. That diff is the gate for the token reading: no round of review can reach a fixed edge. A form the last release also lets through is a factor for the next release, not a blocker. CI runs it on a pull request that changes `check.py` or `garrick_lib.py` (`.github/workflows/wall-diff.yml`), and `tests/walls/forms/` keeps the reviewers' cases.

Before the tag, refresh the shard times from the release pull request's last full CI run, so every module has a time and the shards stay level: save each shard job's log (`gh run view <run> --log --job <job> > shard-<job>.log`, one per test job of both Pythons, Linux shards and macOS jobs), then run `python3 tests/shard.py --merge-times shard-*.log` and commit `tests/shard-times.json`. A module with no time runs first in its shard, counted at the median, and each shard says how many it has.

Then, from a clone:

```sh
git tag -a v0.25.0 -m "Garrick 0.25.0"
python3 update.py --release-hashes
git add release-hashes.json
git commit -m "Release hashes for 0.25.0"
git archive --format=zip --prefix=garrick/ -o /tmp/garrick.zip v0.25.0
python3 tools/release_script.py 0.25.0 /tmp/garrick.zip /tmp/install.sh     # the version, the zip's SHA-256 and its size, filled in
python3 tests/acceptance/run.py --candidate /tmp/garrick.zip --script /tmp/install.sh --report /tmp/acceptance.md --strict   # stops on a failed or skipped step
git push origin main v0.25.0
gh release create v0.25.0 /tmp/garrick.zip /tmp/install.sh --title "Garrick 0.25.0" --notes-file <release-notes.md>
```

Put the version in place of `v0.25.0` throughout. `--release-hashes` reads the clone's tags, so it runs once the tag exists, and the commit it produces lands after the tag, on `main`; a test fails until that commit is made.

A release has two assets, `garrick.zip` and `install.sh`, and both go up in the one `gh release create`, which publishes only when both are there. After it, download both from the tag's address and from `releases/latest/download/`, and compare them with the files you uploaded.

`install.sh` is what the install page has people paste, and it downloads the zip of its own release by the tag:

- **Made by `tools/release_script.py`** from the copy inside the zip, never by hand. It fills in the version, the zip's SHA-256 and its size in whole megabytes, and refuses a placeholder that is not there exactly once. `--check` says whether a script and a zip belong together.
- **A zip made again needs an `install.sh` made again**: a zip with another SHA-256 beside the old script stops every install.
- **The SHA-256 finds a damaged download.** It protects from nobody who can change the release, since both files come from the same place, and no page may claim more.

`garrick.zip` is the asset for people who read the files first, and the one `install.sh` downloads. Three things about it are fixed:

- **Built from the tag**, not the working tree, so git substitutes `VERSION`'s `$Format:%h$` through `export-subst` and a workspace installed from it stamps the release's commit.
- **`--prefix=garrick/`**, so the download unpacks into a folder called `garrick`, the one the beginner pages tell people to `cd` into.
- **Named `garrick.zip`**, because the docs send people to `https://github.com/iamvenuti/garrick/releases/latest/download/garrick.zip`, which GitHub resolves by asset name. `latest` follows the newest release, so a release published without the asset breaks that link for everyone.

To add a missing file to a release already published, `gh release upload v0.25.0 /tmp/garrick.zip /tmp/install.sh`, or drag it onto the release page. `tests/test_docs.py` holds the asset name and the folder against what the docs tell people to download.

## Rules for this repository

- **Clean room.** Nothing here comes from a real workspace. Examples use invented parties only (Acme Corp, Birch & Co, and people invented to go with them). No real person, company, client, rate or document, ever, in a file or a commit message. The one exception is the maintainer's own name: it stands in `LICENSE`, in the deck's byline and in commit metadata, and as the handle in the repository's address.
- **Harness-neutral.** Nothing in `template/` depends on one assistant. The entry point is `AGENTS.md`. The only per-assistant pieces are the skill links the installer makes (`.claude/skills`, `.agents/skills`); keep it that way.
- **Fixed three levels.** Zone, project, thread. Do not add a configurable depth: the voice grammar depends on it.
- **A rule a machine can check gets a check** in the same commit, once the checker exists.
- **A test never reads this Mac.** A test that asserts what the page offers, or what a launcher says, builds its own app bundles and sets its own card fields. Anything that consults the machine passes on one and fails on another.
- **Look checks use `tools/render.py`.** Take screenshots of a page with `python3 tools/render.py PAGE --out DIR --width 390 1280 --theme light dark`. Never start the installed Chrome, or any browser app, for this: it bounces in the user's Dock and leaves crash dumps. With no headless shell installed, the helper says how to install one. A look check of the Mac app takes its snapshots at the window's tested smallest width and at 1280 (`python3 tools/app_check.py --width-shots DIR`), in the scratch app only.
- **Voice is a design constraint, not a feature.** Any name, prompt or reply format added here has to work when spoken and when heard.
