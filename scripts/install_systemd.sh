#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-all}"
case "$TARGET" in
  bot|watch|all) ;;
  *)
    echo "Usage: sudo $0 [bot|watch|all]" >&2
    exit 2
    ;;
esac

if [ "$(id -u)" -ne 0 ]; then
  echo "Run this script with sudo: sudo $0 $TARGET" >&2
  exit 1
fi

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
POETRY_BIN="$(command -v poetry || true)"
if [ -z "$POETRY_BIN" ] && [ -n "${SUDO_USER:-}" ]; then
  for candidate in "/home/$SUDO_USER/.local/bin/poetry" "/usr/local/bin/poetry"; do
    if [ -x "$candidate" ]; then
      POETRY_BIN="$candidate"
      break
    fi
  done
fi
if [ -z "$POETRY_BIN" ]; then
  echo "Poetry not found in PATH" >&2
  exit 1
fi

if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ]; then
  SERVICE_USER="$SUDO_USER"
else
  SERVICE_USER="$(stat -c '%U' "$PROJECT_DIR")"
fi
if [ "$SERVICE_USER" = "root" ]; then
  echo "Refusing to run the bot as root. Run from a non-root project owner or with sudo." >&2
  exit 1
fi
SERVICE_GROUP="$(id -gn "$SERVICE_USER")"

if [ ! -f "$PROJECT_DIR/.env" ]; then
  echo "Warning: $PROJECT_DIR/.env not found; services will start without configuration." >&2
fi

UNIT_DIR="/etc/systemd/system"

install_unit() {
  local template_path="$1"
  local unit_path="$2"

  python3 - "$PROJECT_DIR" "$POETRY_BIN" "$SERVICE_USER" "$SERVICE_GROUP" "$unit_path" "$template_path" <<'PY'
import sys

project_dir, poetry_bin, user, group, output, template_path = sys.argv[1:]
with open(template_path, encoding="utf-8") as handle:
    content = handle.read()
content = (
    content.replace("__PROJECT_DIR__", project_dir)
    .replace("__POETRY_BIN__", poetry_bin)
    .replace("__USER__", user)
    .replace("__GROUP__", group)
)
with open(output, "w", encoding="utf-8") as handle:
    handle.write(content)
PY
  chmod 644 "$unit_path"
}

if [ "$TARGET" = "bot" ] || [ "$TARGET" = "all" ]; then
  install_unit \
    "$PROJECT_DIR/scripts/systemd/freelancer-bot.service.template" \
    "$UNIT_DIR/freelancer-bot.service"
fi

if [ "$TARGET" = "watch" ] || [ "$TARGET" = "all" ]; then
  install_unit \
    "$PROJECT_DIR/scripts/systemd/freelancer-bot-watch.service.template" \
    "$UNIT_DIR/freelancer-bot-watch.service"
fi

systemctl daemon-reload
if [ "$TARGET" = "bot" ] || [ "$TARGET" = "all" ]; then
  systemctl enable --now freelancer-bot.service
fi
if [ "$TARGET" = "watch" ] || [ "$TARGET" = "all" ]; then
  systemctl enable --now freelancer-bot-watch.service
fi

echo "Installed as user $SERVICE_USER with poetry at $POETRY_BIN"
echo "Status:  systemctl status freelancer-bot freelancer-bot-watch"
echo "Logs:    journalctl -u freelancer-bot -f  /  journalctl -u freelancer-bot-watch -f"
echo "Stop:    sudo systemctl disable --now freelancer-bot freelancer-bot-watch"
