#!/usr/bin/env bash
# Installs launchd agents: Feishu bridge (monitor) + admin web console (co-start).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# launchd 不要用 pyenv shims，用真实解释器路径
PYTHON="${PYTHON:-$(python3 -c 'import sys; print(sys.executable)' 2>/dev/null || command -v python3)}"
WORKSPACE="${WORKSPACE:-$HOME/Code/MyWikiTools}"
HOME_DIR="${HOME}"
ADMIN_PORT="${ADMIN_PORT:-8787}"
BRIDGE_LABEL="com.fnotify.bridge"
ADMIN_LABEL="com.fnotify.admin"
AGENTS_DIR="$HOME_DIR/Library/LaunchAgents"
BRIDGE_PLIST="$AGENTS_DIR/$BRIDGE_LABEL.plist"
ADMIN_PLIST="$AGENTS_DIR/$ADMIN_LABEL.plist"
BRIDGE_TEMPLATE="$REPO_ROOT/scripts/com.fnotify.bridge.plist.template"
ADMIN_TEMPLATE="$REPO_ROOT/scripts/com.fnotify.admin.plist.template"
ENV_FILE="$HOME_DIR/.config/fnotify/bridge.env"
EXAMPLE="$HOME_DIR/.config/fnotify/bridge.env.example"

mkdir -p "$HOME_DIR/.config/fnotify/logs" "$AGENTS_DIR"

if [[ ! -f "$ENV_FILE" ]] && [[ -n "${HTTP_PROXY:-}${HTTPS_PROXY:-}" ]]; then
  {
    echo "# launchd 不会继承终端代理；Codex 连 OpenAI 需要与你在终端里一致"
    [[ -n "${HTTP_PROXY:-}" ]] && echo "HTTP_PROXY=${HTTP_PROXY}"
    [[ -n "${HTTPS_PROXY:-}" ]] && echo "HTTPS_PROXY=${HTTPS_PROXY}"
    [[ -n "${ALL_PROXY:-}" ]] && echo "ALL_PROXY=${ALL_PROXY}"
    echo "NO_PROXY=${NO_PROXY:-localhost,127.0.0.1,192.168.0.0/16,10.0.0.0/8}"
  } >"$ENV_FILE"
  echo "Wrote $ENV_FILE from current shell proxy."
fi

if [[ ! -f "$EXAMPLE" ]]; then
  cat >"$EXAMPLE" <<'EOF'
# Copy to bridge.env and restart daemon: launchctl kickstart -k gui/$(id -u)/com.fnotify.bridge
HTTP_PROXY=http://127.0.0.1:7890
HTTPS_PROXY=http://127.0.0.1:7890
ALL_PROXY=socks5://127.0.0.1:7890
NO_PROXY=localhost,127.0.0.1,192.168.0.0/16,10.0.0.0/8
EOF
fi

EXTRA_ENV_PLIST=""
if [[ -f "$ENV_FILE" ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%%#*}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    val="${val#"${val%%[![:space:]]*}"}"
    [[ -z "$key" ]] && continue
    val="${val//&/&amp;}"
    val="${val//</&lt;}"
    val="${val//>/&gt;}"
    EXTRA_ENV_PLIST+="    <key>${key}</key>
    <string>${val}</string>
"
  done <"$ENV_FILE"
fi

install_plist() {
  local template="$1"
  local dest="$2"
  local label="$3"
  local tmp
  tmp="$(mktemp)"
  sed \
    -e "s|@PYTHON@|$PYTHON|g" \
    -e "s|@WORKSPACE@|$WORKSPACE|g" \
    -e "s|@PYTHONPATH@|$REPO_ROOT/src|g" \
    -e "s|@HOME@|$HOME_DIR|g" \
    -e "s|@ADMIN_PORT@|$ADMIN_PORT|g" \
    "$template" >"$tmp"
  python3 - "$tmp" "$dest" "$EXTRA_ENV_PLIST" <<'PY'
import sys
from pathlib import Path

src, dst, extra = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
text = src.read_text(encoding="utf-8")
text = text.replace("@EXTRA_ENV_PLIST@", extra)
dst.write_text(text, encoding="utf-8")
PY
  rm -f "$tmp"
  local domain="gui/$(id -u)"
  local target="$domain/$label"
  launchctl bootout "$target" 2>/dev/null || true
  if ! launchctl print "$target" &>/dev/null; then
    launchctl bootstrap "$domain" "$dest"
  fi
  launchctl enable "$target" 2>/dev/null || true
  launchctl kickstart -k "$target" 2>/dev/null || launchctl start "$label" 2>/dev/null || true
}

if ! "$PYTHON" -c "import feishu_notify" 2>/dev/null; then
  echo "提示：请先 pip install -e '$REPO_ROOT[admin]'（admin 与 bridge 同机 Python 包）" >&2
fi

install_plist "$BRIDGE_TEMPLATE" "$BRIDGE_PLIST" "$BRIDGE_LABEL"
install_plist "$ADMIN_TEMPLATE" "$ADMIN_PLIST" "$ADMIN_LABEL"

echo "Installed monitor stack:"
echo "  Bridge: $BRIDGE_PLIST (KeepAlive)"
echo "  Admin:  $ADMIN_PLIST → http://127.0.0.1:${ADMIN_PORT}/admin/"
echo "Logs: ~/.config/fnotify/logs/bridge-daemon.log"
echo "      ~/.config/fnotify/logs/admin-daemon.log"
echo "Proxy env: ${ENV_FILE} (edit + kickstart bridge to apply)"
echo "Dev auto-reload (terminal): $REPO_ROOT/scripts/bridge-watch-reload.sh"
echo "Stop all: launchctl bootout gui/\$(id -u)/$BRIDGE_LABEL; launchctl bootout gui/\$(id -u)/$ADMIN_LABEL"
echo "Restart:  launchctl kickstart -k gui/\$(id -u)/$BRIDGE_LABEL; launchctl kickstart -k gui/\$(id -u)/$ADMIN_LABEL"