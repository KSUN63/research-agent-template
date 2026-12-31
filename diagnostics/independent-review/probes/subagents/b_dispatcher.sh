#!/bin/sh
# Probe B. Usage: sh b_dispatcher.sh <generated project>
# Runs b_dispatcher_probe.py with the helpers of the project's own tests/test_tickets.py.
set -eu
project=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
PYTHONPATH="$here:$project/tests:$project/tools" \
  uv run --no-project --python 3.12 --with pytest \
  pytest -s -q -W ignore -p no:cacheprovider -c /dev/null --rootdir "$here" b_dispatcher_probe.py
