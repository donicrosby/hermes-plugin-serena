#!/usr/bin/env bash
# The package gate: the catalog check on the repository root, the same one the
# plugin catalog's CI runs. Needs `hermes` on PATH (the Hermes CLI); never skips:
# without it, fails and says why. Fails on a nonzero exit or on a diagnostic line.
set -u

root="$(cd "$(dirname "$0")/.." && pwd)"

if ! command -v hermes >/dev/null 2>&1; then
  echo "plugin: FAIL (hermes not found; run this gate where the Hermes CLI is installed)" >&2
  exit 1
fi

out="$(hermes plugins validate "$root" 2>&1)"
rc=$?
printf '%s\n' "$out" | grep -v '^$' | tail -n 12

if [ "$rc" -ne 0 ]; then
  echo "plugin: FAIL (hermes plugins validate exited $rc)" >&2
  exit 1
fi
if printf '%s\n' "$out" | grep -qiE 'warn|error|fail|refus|invalid|cannot|missing'; then
  echo "plugin: FAIL (a diagnostic line in the output)" >&2
  exit 1
fi
echo "plugin: OK"
