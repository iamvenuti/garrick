#!/bin/bash
# Installs Garrick on a Mac. https://github.com/iamvenuti/garrick
#
#   /bin/bash -c "$(curl -fsSL https://github.com/iamvenuti/garrick/releases/latest/download/install.sh)"
#
# It says what it will do and waits for Return. Then, in this order:
#   1. if this Mac has no git or Python, it asks Apple's installer for them and waits;
#   2. it downloads one release of Garrick into a temporary folder and compares its SHA-256;
#   3. it runs install.py from there, which asks its own questions.
# It never uses sudo, changes no shell profile, and removes the temporary folder however it ends.
# Options go to install.py, after a name: ...install.sh)" garrick --target ~/Elsewhere
#
# All of it is one function, called on the last line, so half a download runs nothing.

garrick_install() {
  # Filled in for each release by tools/release_script.py. The copy in the repository has none of the three.
  version='{{VERSION}}'
  sha256='{{SHA256}}'
  megabytes='{{MEGABYTES}}'

  # What it uses of macOS. The tests replace these lines, and no other.
  curl=/usr/bin/curl
  xcode_select=/usr/bin/xcode-select
  git=/usr/bin/git
  python=/usr/bin/python3
  apple_tools=/Library/Developer/CommandLineTools
  wait_seconds=1800
  poll_seconds=5

  releases=https://github.com/iamvenuti/garrick/releases
  command="/bin/bash -c \"\$(curl -fsSL $releases/latest/download/install.sh)\""
  temporary=''
  step=start

  say() { printf '%s\n' "$@"; }
  stop() { { say '' "$@"; } >&2; exit 1; }

  # Every way out goes through here, Control-C and a closed window included.
  ended() {
    code=$?
    trap '' INT TERM HUP
    [ -z "$temporary" ] || /bin/rm -rf "$temporary"
    exit "$code"
  }
  stopped() {
    { say ''
      case $step in
        start) say 'Stopped. Nothing was changed on this Mac.' ;;
        tools) say 'Stopped. Garrick is not installed.' \
                   "If Apple's window is still open, it goes on by itself. When it is done, run the same command again:" "  $command" ;;
        download) say 'Stopped. Garrick is not installed, and the download was removed.' ;;
        install) not_finished ;;
      esac; } >&2
    exit "$1"
  }

  # What is at the workspace's place: nothing, workspace, part (of a workspace) or files (somebody's own).
  look() {
    found=nothing
    if [ -f "$place/AGENTS.md" ] && [ -d "$place/System" ]; then
      found=part
      [ ! -f "$place/System/garrick-version.json" ] || found=workspace
    elif [ -d "$place" ]; then
      for each in "$place"/* "$place"/.[!.]* "$place"/..?*; do
        [ -e "$each" ] || [ -L "$each" ] || continue
        [ "${each##*/}" = .DS_Store ] || found=files
      done
    elif [ -e "$place" ] || [ -L "$place" ]; then
      found=files
    fi
  }
  a_part() {
    say "$shown holds part of a Garrick workspace: an install there has not finished." \
        'If another install is running, let it finish. If none is, and nothing in the folder is yours,' \
        'move it to the Trash and run the same command again.'
  }
  place_is_free() {
    look
    case $found in
      workspace) stop "$shown is already a Garrick workspace, so nothing was installed." \
                      'To bring it up to date, ask your assistant to "update Garrick".' ;;
      part) stop "$(a_part)" ;;
      files) [ -n "$force" ] || stop "$shown is there already and is not an empty folder, so nothing was installed." \
                      'To put Garrick in another folder, name it:' "  $command garrick --target ~/Garrick-workspace" ;;
    esac
  }
  not_finished() {
    look
    case $found in
      workspace) say "The install in $shown did not finish. The folder may lack the checks that hold the walls before a commit." \
                     'If nothing in it is yours yet, move it to the Trash and run the same command again.' \
                     'If something is, ask your assistant to run this in that folder:' \
                     '  python3 System/tools/check.py --install-hooks' ;;
      part) a_part ;;
      *) say "Garrick is not installed in $shown. To start again, run the same command. If you chose another folder, look there first." ;;
    esac
  }

  # /usr/bin/git and /usr/bin/python3 are there on every Mac, and open Apple's window where the tools are
  # missing. So look for the tools themselves first, and call the two only when they are there.
  tools_there() {
    folder=$("$xcode_select" -p 2>/dev/null) || return 1
    [ -x "$folder/usr/bin/git" ] && [ -x "$folder/usr/bin/python3" ] && return 0
    [ "$folder" != "$apple_tools" ] && [ -x "$apple_tools/usr/bin/git" ] && [ -x "$apple_tools/usr/bin/python3" ] &&
      stop "Apple's tools are installed, but this Mac is set to look for them in $folder, where they are not." \
           'Whoever manages this Mac can correct that with: sudo xcode-select --reset' 'Then run the same command again.'
    return 1
  }
  # 69 is their code for a licence of Xcode that nobody agreed to: no use waiting for that.
  tools_answer() {
    for tool in "$git" "$python"; do
      "$tool" --version >/dev/null 2>&1 </dev/null || [ $? = 69 ] || return 1
    done
  }

  trap ended EXIT
  trap 'stopped 130' INT
  trap 'stopped 143' TERM
  trap 'stopped 129' HUP

  # The workspace's place, read from the options as install.py reads them. The rest is install.py's.
  case $0 in --*) set -- "$0" "$@" ;; esac       # the name before the options was left out
  [ -n "${HOME:-}" ] || stop 'This session has no home folder, so there is no place for Garrick.'
  place=$HOME/Garrick
  force=''
  next=''
  for word in "$@"; do
    case $word in                 # every word: install.py starts an update wherever --update stands
      --u*|--a*) stop 'This command only installs Garrick. For a workspace you have, ask your assistant to "update Garrick".' ;;
    esac
    if [ -n "$next" ]; then place=$word; next=''; continue; fi
    case $word in
      --t*=*) place=${word#*=} ;;
      --t*) next=yes ;;
      --f*) force=yes ;;
    esac
  done
  case $place in
    '') place=$HOME/Garrick ;;
    '~') place=$HOME ;;
    '~/'*) place=$HOME/${place#??} ;;
  esac
  shown=$place
  case $place in "$HOME"/*) shown="~/${place#"$HOME"/}" ;; esac

  place_is_free
  [ "$(/usr/bin/uname -s)" = Darwin ] || stop 'This command installs Garrick on a Mac, and this is not one.'
  [ "$(/usr/bin/id -u)" != 0 ] || stop 'Run this command as yourself, without sudo: Garrick belongs in your own home folder.'
  { [ -t 0 ] && [ -t 1 ]; } || stop 'Garrick asks before it installs, so it needs a Terminal window. Open Terminal and paste this whole line:' "  $command"
  named=yes
  case $version in *[!0-9.]*) named='' ;; [0-9]*.[0-9]*.[0-9]*) ;; *) named='' ;; esac
  case $sha256 in *[!0-9a-f]*) named='' ;; esac
  case $megabytes in ''|*[!0-9]*) named='' ;; esac
  { [ -n "$named" ] && [ "${#sha256}" = 64 ]; } ||
    stop 'This copy of install.sh names no release. The one that does is at' "  $releases/latest/download/install.sh"

  missing=''
  tools_there || missing=yes
  say '' "This installs Garrick $version on this Mac. When you press Return, it will:" ''
  [ -z "$missing" ] ||
    say "  - ask Apple's installer for the command line tools, git and Python, which this Mac does not have;"
  say "  - download Garrick from github.com/iamvenuti/garrick, about $megabytes MB, into a temporary folder that it removes at the end;" \
      "  - run Garrick's installer, which puts your workspace in $shown and the Garrick app in ~/Applications;" \
      "  - if Claude Code or cmux is on this Mac, add Garrick's band or sidebar to its settings, and keep a copy of" \
      '    Garrick in ~/Library/Application Support/Garrick.' '' \
      'It does not use sudo, and it sends nothing about you or this Mac.' ''
  while IFS= read -r -t 1 typed; do :; done      # a Return typed or pasted before the question is no answer to it
  printf 'Press Return to go on, or Control-C to stop. '
  IFS= read -r typed || typed=end
  [ -z "$typed" ] || stop 'Stopped. Nothing was changed on this Mac.'

  if [ -n "$missing" ]; then
    step=tools
    say '' "Apple's window asks whether to install the command line developer tools." \
        'Press Install, not Get Xcode, and agree to the licence. It takes 5 to 15 minutes, and this waits for it.' '' \
        '  - No window, or you closed it? Press Control-C here and run the same command again.' \
        '  - It says you may not install software, or that the software is not available? On a Mac that your employer' \
        "    manages, ask the IT team for Apple's Command Line Tools." ''
    "$xcode_select" --install </dev/null
    waited=0
    until tools_there && tools_answer; do
      [ "$waited" -lt "$wait_seconds" ] ||
        stop "Apple's tools are not there after $((wait_seconds / 60)) minutes, so Garrick is not installed. When they are, run the same command again:" "  $command"
      /bin/sleep "$poll_seconds"
      waited=$((waited + poll_seconds))
      printf .
    done
    say '' "Apple's tools are there."
  fi
  answer=$("$git" --version 2>&1 </dev/null) ||
    stop 'git does not work on this Mac yet. It says:' "  $answer" \
         "If that is about Xcode's licence, open Xcode once and agree to it. Then run the same command again."
  "$python" -c 'import sys; sys.exit(sys.version_info < (3, 9))' </dev/null ||
    stop "Garrick needs Python 3.9 or later from Apple's tools, and $python is older or does not work." \
         'Install the newest Command Line Tools in System Settings, General, Software Update. Then run the same command again.'

  step=download
  place_is_free
  temporary=$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}/garrick-install.XXXXXX") ||
    stop 'No temporary folder could be made: look at the free space on this Mac. Garrick is not installed.'
  say '' "Downloading Garrick $version."
  tries=1
  until "$curl" --fail --location --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 20 \
                --speed-limit 1000 --speed-time 30 --max-time 1800 --progress-bar --show-error \
                --output "$temporary/garrick.zip" "$releases/download/v$version/garrick.zip"; do
    error=$?
    [ "$error" != 23 ] || stop 'The download could not be saved: look at the free space on this Mac. Garrick is not installed.'
    [ "$tries" -lt 3 ] ||
      stop "Garrick could not be downloaded (curl's error $error), so it is not installed. Look at the internet connection, then run the same command again."
    tries=$((tries + 1))
    /bin/sleep 2
  done
  answer=$(/usr/bin/shasum -a 256 <"$temporary/garrick.zip")
  [ "${answer%% *}" = "$sha256" ] ||
    stop 'The download is not the file this command expects, so it was removed and Garrick is not installed.' \
         'Run the same command again. If it says this twice, do not go on: tell us at' '  https://github.com/iamvenuti/garrick/issues'
  /usr/bin/unzip -q "$temporary/garrick.zip" -d "$temporary" </dev/null ||
    stop 'The download could not be unpacked: look at the free space on this Mac. Garrick is not installed.'

  step=install
  while IFS= read -r -t 1 typed; do :; done
  say ''
  "$python" "$temporary/garrick/install.py" "$@"
  result=$?
  [ "$result" = 0 ] || { say ''; not_finished; } >&2
  exit "$result"
}

{ garrick_install "$@"; }
