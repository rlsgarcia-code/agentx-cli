#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_systemctl.sh [--host HOST] [--lines N] [action] [unit]
EOF
}

host=""
lines="120"
action="status"
unit=""
action_set="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    --lines)
      lines="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      if [[ "$action_set" == "0" ]]; then
        action="$1"
        action_set="1"
      elif [[ -z "$unit" ]]; then
        unit="$1"
      else
        printf 'Unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 1
      fi
      shift
      ;;
  esac
done

host="$(server_resolve_host "$host")"
server_print_target "$host"

if [[ -z "$unit" ]]; then
  unit="$STREAMING_SERVICE"
fi

case "$action" in
  status)
    remote_command="systemctl status --no-pager --full ${unit}"
    ;;
  start)
    remote_command="systemctl start ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  stop)
    remote_command="systemctl stop ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  restart)
    remote_command="systemctl restart ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  reload)
    remote_command="systemctl reload ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  enable)
    remote_command="systemctl enable ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  disable)
    remote_command="systemctl disable ${unit} && systemctl status --no-pager --full ${unit}"
    ;;
  logs)
    remote_command="journalctl -u ${unit} -n ${lines} -e --no-pager"
    ;;
  cat)
    remote_command="systemctl cat ${unit}"
    ;;
  show)
    remote_command="systemctl show -p FragmentPath -p UnitFileState -p ActiveState -p SubState ${unit}"
    ;;
  list-failed)
    remote_command="systemctl --failed --no-pager --full"
    ;;
  list-running)
    remote_command="systemctl list-units --type=service --state=running --no-pager --full"
    ;;
  daemon-reload)
    remote_command="systemctl daemon-reload && systemctl status --no-pager --full ${unit}"
    ;;
  *)
    printf 'Unknown action: %s\n' "$action" >&2
    usage >&2
    exit 1
    ;;
esac

server_run_remote "$host" sudo "$remote_command"
