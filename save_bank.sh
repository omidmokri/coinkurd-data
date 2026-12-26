#!/bin/bash
# Author: Omid Dabbaghchi Mokri
# Puts ./bank on the branch "bank" as one single commit. The branch has no history on purpose: the files change every few
# hours and can always be made again from the source, and a history of them would fill the repository.
set -euo pipefail
test -f bank/index.json
rm -rf out && mkdir out && cp -r bank out/bank && cd out
git init -q -b bank .
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A
git commit -q -m "chore: open candle bank $(date -u +'%Y-%m-%d %H:%M UTC')"
for i in 1 2 3; do
  git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" bank:bank && exit 0
  sleep $((i * 10))
done
exit 1
