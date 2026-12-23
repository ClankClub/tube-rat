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

# Someone may have pushed while the poll ran. If the state is not saved, the
# next run posts the same videos again.
for _ in 1 2 3; do
  git push origin HEAD:main && exit 0
  git pull --rebase origin main
done
echo "could not save $state_path" >&2
exit 1
