#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_fs_tail.sh [--host HOST] [--lines N] <path>
EOF
}

host=""
lines="80"
path=""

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
      if [[ -z "$path" ]]; then
        path="$1"
        shift
      else
        printf 'Unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$path" ]]; then
  usage >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"

remote_command="if [[ -d $(printf '%q' "$path") ]]; then echo 'path is a directory'; exit 1; fi; tail -n $(printf '%q' "$lines") $(printf '%q' "$path")"
server_run_remote "$host" plain "$remote_command"
