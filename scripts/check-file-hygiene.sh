#!/usr/bin/env bash
# File hygiene: no trailing whitespace, no carriage returns, a final newline.
# Takes file names (pre-commit passes them); prints one line per defect and
# exits 1 if any is found.
set -u

status=0
for f in "$@"; do
  [ -f "$f" ] || continue
  if grep -n -E '[[:blank:]]+$' "$f" | head -3 | grep -q .; then
    grep -n -E '[[:blank:]]+$' "$f" | head -3 | sed "s|^|trailing whitespace: $f:|"
    status=1
  fi
  if grep -q $'\r' "$f"; then
    echo "carriage return: $f"
    status=1
  fi
  if [ -s "$f" ] && [ -n "$(tail -c1 "$f")" ]; then
    echo "no final newline: $f"
    status=1
  fi
done
exit "$status"
