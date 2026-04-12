#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_ssh.sh [--host HOST]
  server_ssh.sh [--host HOST] [--sudo] --cmd 'command'
EOF
}

host=""
remote_command=""
privilege_mode="plain"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    --cmd)
      remote_command="${2:-}"
      shift 2
      ;;
    --sudo)
      privilege_mode="sudo"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      remote_command="$*"
      break
      ;;
    *)
      printf 'Unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

host="$(server_resolve_host "$host")"
server_print_target "$host"

if [[ -z "$remote_command" ]]; then
  server_open_shell "$host"
fi

server_run_remote "$host" "$privilege_mode" "$remote_command"
