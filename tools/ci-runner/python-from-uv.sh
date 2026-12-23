#!/bin/bash
# python-from-uv.sh <version>: Python on the Mac's own runner (#954), where actions/setup-python cannot install.
# uv (astral-sh/setup-uv puts it on PATH) installs the interpreter under UV_PYTHON_INSTALL_DIR, which job-env.sh sets
# inside RUNNER_TEMP; its bin folder goes on GITHUB_PATH, and `python` there is that interpreter.
set -euo pipefail
version=${1:?a Python version, such as 3.13}
: "${GITHUB_PATH:?}" "${UV_PYTHON_INSTALL_DIR:?}"
uv python install --no-bin "$version"
found=$(uv python find --managed-python "$version")
bin=$(dirname "$found")
[ -x "$bin/python" ] || ln -s "$(basename "$found")" "$bin/python"
got=$("$bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
[ "$got" = "$version" ] || { echo "python in $bin is $got, not $version."; exit 1; }
echo "$bin" >> "$GITHUB_PATH"
echo "python $got from $bin"
