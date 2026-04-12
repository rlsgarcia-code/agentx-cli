#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_proc_top.sh [--host HOST] [--limit N]
EOF
}

host=""
limit="10"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    --limit)
      limit="${2:-}"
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

echo '== Top CPU =='
ps -eo pid,ppid,user,%cpu,%mem,stat,etime,comm,args --sort=-%cpu | sed -n '1,$(printf '%q' "$((limit + 1))")p'
echo
echo '== Top Memory =='
ps -eo pid,ppid,user,%cpu,%mem,stat,etime,comm,args --sort=-%mem | sed -n '1,$(printf '%q' "$((limit + 1))")p'
EOF
)"

server_run_remote "$host" plain "$remote_command"
