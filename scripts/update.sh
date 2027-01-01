#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSION_FILE="$ROOT_DIR/VERSION"
CURRENT_VER="$(cat "$VERSION_FILE" 2>/dev/null || echo "0.0.0")"

usage() {
  cat <<EOF
Usage: ./scripts/update.sh [OPTIONS]
  --check     Check GitHub for latest release without modifying files
  --yes       Skip interactive confirmation (still creates backup)
  --version   Print installed version
  --help      Show this help message
EOF
}

MODE="interactive"
for arg in "$@"; do
  case "$arg" in
    --check) MODE="check" ;;
    --yes) MODE="yes" ;;
    --version) echo "$CURRENT_VER"; exit 0 ;;
    --help) usage; exit 0 ;;
    *) echo "Unknown option: $arg"; usage; exit 1 ;;
  esac
done

echo "Installed Version: $CURRENT_VER"
LATEST_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" "https://api.github.com/repos/Uiop098/code-with-ai/releases/latest" 2>/dev/null || true)"
if [ -z "$LATEST_JSON" ]; then
  echo "Unable to reach GitHub Releases API (offline or no releases published)."
  exit 1
fi

LATEST_VER="$(echo "$LATEST_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('tag_name','').lstrip('v'))")"
echo "Latest Version:    ${LATEST_VER:-unknown}"

if [ "$MODE" = "check" ]; then
  exit 0
fi

if [ "$CURRENT_VER" = "$LATEST_VER" ] || [ -z "$LATEST_VER" ]; then
  echo "Already up to date."
  exit 0
fi

if [ "$MODE" != "yes" ]; then
  read -r -p "Update from $CURRENT_VER to $LATEST_VER? [y/N] " ans
  [[ "$ans" =~ ^[Yy]$ ]] || { echo "Cancelled."; exit 0; }
fi

echo "Creating backup before update..."
tar --exclude='.git' --exclude='__pycache__' -czf "/tmp/code-with-ai-preupdate-$(date +%s).tar.gz" -C "$(dirname "$ROOT_DIR")" "$(basename "$ROOT_DIR")"
echo "Backup created. Run 'git pull --ff-only origin master' to apply verified release."
