#!/usr/bin/env bash
# Publish the exact SHA that passed the real required Site smoke tests.
set -euo pipefail
files=(data/live-bgs.json data/live-bgs-boards.json)
if git diff --quiet -- "${files[@]}"; then
  echo "No BGS snapshot changes to publish."
  exit 0
fi

git config user.name "mongrels-bgs-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -- "${files[@]}"
git commit -m "chore: refresh BGS data"
git fetch origin main
git rebase origin/main || { git rebase --abort || true; echo "::error::BGS snapshot rebase conflict; refusing to overwrite newer data."; exit 1; }

# Verify the rebased snapshot pair before creating the candidate. Compare with
# current main, not the checkout at the start of the retrieval.
python scripts/validate_bgs_snapshots.py --baseline origin/main
candidate="automation/bgs-snapshot-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
sha="$(git rev-parse HEAD)"
base="$(git rev-parse origin/main)"
changed="$(git diff --name-only "$base" "$sha")"
expected="$(printf '%s\n' "${files[@]}" | sort)"
if [[ "$(printf '%s\n' "$changed" | sort)" != "$expected" ]]; then
  echo "::error::BGS publication candidate must modify exactly the two snapshot files."
  exit 1
fi
git push origin "$sha:refs/heads/$candidate"
cleanup() {
  git push origin --delete "$candidate" >/dev/null 2>&1 || echo "::warning::Could not remove temporary BGS candidate branch."
}
trap cleanup EXIT

# GITHUB_TOKEN pushes do not normally trigger Actions. Explicit dispatch is
# supported, and runs the same smoke job required by protected main.
gh workflow run site-smoke-tests.yml --repo "$GITHUB_REPOSITORY" --ref "$candidate"
passed=false
for attempt in $(seq 1 60); do
  run="$(gh run list --repo "$GITHUB_REPOSITORY" --workflow site-smoke-tests.yml \
    --branch "$candidate" --commit "$sha" --event workflow_dispatch --limit 5 \
    --json headSha,status,conclusion,url | jq -c --arg sha "$sha" '[.[] | select(.headSha == $sha)] | first // empty')"
  if [[ -n "$run" ]] && [[ "$(jq -r .status <<< "$run")" == "completed" ]]; then
    echo "BGS smoke validation: $(jq -r .url <<< "$run")"
    if [[ "$(jq -r .conclusion <<< "$run")" != "success" ]]; then
      echo "::error::BGS candidate failed required smoke validation; main unchanged."
      exit 1
    fi
    passed=true
    break
  fi
  sleep 10
done
if [[ "$passed" != true ]]; then
  echo "::error::BGS candidate validation did not complete within ten minutes; main unchanged."
  exit 1
fi

# Never rebase or force-push after validation. If main moved, the exact SHA is
# no longer based on current main and the next refresh can try again safely.
git fetch origin main
if [[ "$(git rev-parse origin/main)" != "$base" ]]; then
  echo "::error::Main advanced during BGS validation; refusing an untested rebase. Next refresh will retry."
  exit 1
fi
git push origin "$sha:refs/heads/main"
echo "Published validated BGS snapshot commit $sha."
