#!/usr/bin/env bash
# Merge one local feature branch into develop, then remove its worktree,
# delete that local branch, and prune stale remote-tracking refs.
# Steps run in order. The first failure stops the script.
set -euo pipefail

SLUG="${1:?usage: worktree-finish.sh <slug>}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

on_err() {
  local status=$?
  echo "worktree-finish: stopped (exit ${status}). Check this step before running anything else." >&2
  exit "$status"
}
trap on_err ERR

fail() {
  echo "worktree-finish: $*" >&2
  echo "worktree-finish: stopped. Check this step before running anything else." >&2
  exit 1
}

case "$ROOT" in
  */.worktrees/"$SLUG")
    fail "run this from the main repo on develop, not from .worktrees/${SLUG}"
    ;;
esac

CURRENT="$(git rev-parse --abbrev-ref HEAD)"
if [[ "$CURRENT" != "develop" ]]; then
  fail "current branch is ${CURRENT}, expected develop. Check out develop, then rerun."
fi

BRANCH=""
EXTRA=""
for br in "cursor/${SLUG}" "codex/${SLUG}" "tool/${SLUG}" "feature/${SLUG}" "fix/${SLUG}"; do
  if git show-ref --verify --quiet "refs/heads/${br}"; then
    if [[ -z "$BRANCH" ]]; then
      BRANCH="$br"
    else
      EXTRA="${EXTRA} ${br}"
    fi
  fi
done

if [[ -z "$BRANCH" ]]; then
  fail "no local branch for ${SLUG} (cursor/, codex/, tool/, feature/, or fix/)."
fi
if [[ -n "$EXTRA" ]]; then
  fail "more than one local branch for ${SLUG}: ${BRANCH}${EXTRA}. Keep one, then rerun."
fi

echo "worktree-finish: 1/4 merge ${BRANCH} into develop"
git merge --no-edit "$BRANCH"

WT="${ROOT}/.worktrees/${SLUG}"
if [[ ! -d "$WT" ]]; then
  fail "worktree directory missing: .worktrees/${SLUG}"
fi

echo "worktree-finish: 2/4 remove worktree .worktrees/${SLUG}"
git worktree remove "$WT"

echo "worktree-finish: 3/4 delete local branch ${BRANCH}"
# Branches created from origin/develop track that remote. git branch -d then
# refuses until the remote has the commits, but the push happens after this
# script. Drop the upstream so -d only checks that the branch is in HEAD.
if git rev-parse --abbrev-ref "${BRANCH}@{upstream}" >/dev/null 2>&1; then
  git branch --unset-upstream "$BRANCH"
fi
git branch -d "$BRANCH"

echo "worktree-finish: 4/4 prune stale remote-tracking branches"
git fetch -p

echo "worktree-finish: done (${SLUG})"
