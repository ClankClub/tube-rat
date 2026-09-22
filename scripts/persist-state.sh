#!/usr/bin/env bash
set -euo pipefail

state_path="${1:-data/state.json}"

if [ ! -f "$state_path" ]; then
  exit 0
fi

git add -f -- "$state_path"

if git diff --cached --quiet -- "$state_path"; then
  exit 0
fi

git config user.name "tube-rat[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "chore: update Tube Rat state"
git push origin HEAD:main
