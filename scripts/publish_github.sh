#!/usr/bin/env bash
# Create the public GitHub repository and push the current tree.
#
# This is a deliberate, one-time external action: it publishes the code under the
# account `gh` is signed in as. Run it only after the repository contents have been
# reviewed.
#
#   ./scripts/publish_github.sh shelfready
#
set -euo pipefail

REPO_NAME="${1:-shelfready}"
VISIBILITY="${2:---public}"

if ! command -v gh >/dev/null 2>&1; then
  echo "gh CLI is required (https://cli.github.com)" >&2
  exit 1
fi

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "Not a git repository. Run: git init && git add -A && git commit -m 'ShelfReady 1.0'" >&2
  exit 1
fi

echo "About to create ${VISIBILITY} repository '${REPO_NAME}' and push $(git rev-parse --abbrev-ref HEAD)."
echo "Repository: $(git remote -v | head -1 || true)"
read -r -p "Continue? [y/N] " answer
case "${answer}" in
  y|Y) ;;
  *) echo "Aborted."; exit 1 ;;
esac

gh repo create "${REPO_NAME}" "${VISIBILITY}" --source=. --remote=origin --push \
  --description "ShelfReady — multi-market food label compliance agent and MCP server"

gh repo view "${REPO_NAME}" --web >/dev/null 2>&1 || true
echo "Done. Add the repository URL to submission.md, wellknown/agent-card.json and the slides."
