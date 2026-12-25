#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-all}"
case "$TARGET" in
  bot|watch|awake|all) ;;
  *)
    echo "Usage: $0 [bot|watch|awake|all]" >&2
    exit 2
    ;;
esac

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
POETRY_BIN="$(command -v poetry || true)"
if [ -z "$POETRY_BIN" ]; then
  echo "Poetry not found in PATH" >&2
  exit 1
fi
PLIST_DIR="$HOME/Library/LaunchAgents"
mkdir -p "$PLIST_DIR"

install_service() {
  local template_path="$1"
  local plist_path="$2"

  python3 - "$PROJECT_DIR" "$POETRY_BIN" "$plist_path" "$template_path" <<'PY'
import os
import sys

project_dir, poetry_bin, output, template_path = sys.argv[1:]
template = open(template_path).read()
template = (
    template.replace("__PROJECT_DIR__", project_dir)
    .replace("__POETRY_BIN__", poetry_bin)
    .replace("__PATH__", os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"))
)
with open(output, "w") as handle:
    handle.write(template)
PY

  launchctl unload "$plist_path" 2>/dev/null || true
  launchctl load -w "$plist_path"
  echo "Installed and started $plist_path"
}

if [ "$TARGET" = "bot" ] || [ "$TARGET" = "all" ]; then
  PLIST_PATH="$PLIST_DIR/com.isaac.freelancer-bot.plist"
  install_service "$PROJECT_DIR/scripts/com.isaac.freelancer-bot.plist.template" "$PLIST_PATH"
fi

if [ "$TARGET" = "watch" ] || [ "$TARGET" = "all" ]; then
  PLIST_PATH="$PLIST_DIR/com.isaac.freelancer-bot.watch.plist"
  install_service "$PROJECT_DIR/scripts/com.isaac.freelancer-bot.watch.plist.template" "$PLIST_PATH"
fi

if [ "$TARGET" = "awake" ] || [ "$TARGET" = "all" ]; then
  PLIST_PATH="$PLIST_DIR/com.isaac.caffeinate.plist"
  install_service "$PROJECT_DIR/scripts/com.isaac.caffeinate.plist.template" "$PLIST_PATH"
fi

echo "Logs: $PROJECT_DIR/launchd.out.log, $PROJECT_DIR/launchd.err.log, $PROJECT_DIR/launchd.watch.out.log, $PROJECT_DIR/launchd.watch.err.log"
echo "Stop bot: launchctl unload -w $PLIST_DIR/com.isaac.freelancer-bot.plist"
echo "Stop watcher: launchctl unload -w $PLIST_DIR/com.isaac.freelancer-bot.watch.plist"
echo "Stop keep-awake: launchctl unload -w $PLIST_DIR/com.isaac.caffeinate.plist"
