#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
POETRY_BIN="$(command -v poetry || true)"
if [ -z "$POETRY_BIN" ]; then
  echo "Poetry not found in PATH" >&2
  exit 1
fi
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$PLIST_DIR/com.isaac.freelancer-bot.plist"
mkdir -p "$PLIST_DIR"

python3 - "$PROJECT_DIR" "$POETRY_BIN" "$PLIST_PATH" <<'PY'
import os
import sys
project_dir, poetry_bin, output = sys.argv[1:]
template = open(os.path.join(project_dir, "scripts", "com.isaac.freelancer-bot.plist.template")).read()
template = (
    template.replace("__PROJECT_DIR__", project_dir)
    .replace("__POETRY_BIN__", poetry_bin)
    .replace("__PATH__", os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"))
)
with open(output, "w") as handle:
    handle.write(template)
PY

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load -w "$PLIST_PATH"
echo "Installed and started $PLIST_PATH"
echo "Logs: $PROJECT_DIR/launchd.out.log and launchd.err.log"
echo "Stop with: launchctl unload -w $PLIST_PATH"
