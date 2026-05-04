#!/usr/bin/env bash
set -euo pipefail

REPO="${1:-https://github.com/yuevthins/xhs-down-ai-cli}"
DEST="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

git clone --depth 1 "$REPO" "$TMP/repo"
mkdir -p "$DEST"
rm -rf "$DEST/xhs-down"
cp -R "$TMP/repo/skills/xhs-down" "$DEST/xhs-down"

echo "Installed xhs-down to $DEST/xhs-down"
echo "Restart Claude Code to load the skill."
