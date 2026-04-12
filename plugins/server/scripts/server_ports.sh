#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_ports.sh [--host HOST] [--port N] [--process NAME]
EOF
}

host=""
port_filter=""
process_filter=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    --port)
      port_filter="${2:-}"
      shift 2
      ;;
    --process)
      process_filter="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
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

remote_command="$(cat <<EOF
set -euo pipefail

output="\$(ss -tulpn 2>/dev/null || netstat -tulpn 2>/dev/null || true)"
if [[ -n $(printf '%q' "$port_filter") ]]; then
  output="\$(printf '%s\n' "\$output" | grep -E '[:.]'$(printf '%q' "$port_filter")'([[:space:]]|\$)' || true)"
fi
if [[ -n $(printf '%q' "$process_filter") ]]; then
  output="\$(printf '%s\n' "\$output" | grep -i $(printf '%q' "$process_filter") || true)"
fi
printf '%s\n' "\${output:-no listening sockets matched}"
EOF
)"

server_run_remote "$host" sudo "$remote_command"
