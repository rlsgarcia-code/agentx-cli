#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_fs_backup.sh [--host HOST] <path> --confirm
EOF
}

host=""
path=""
confirmed="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    --confirm)
      confirmed="1"
      shift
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

if [[ -z "$path" || "$confirmed" != "1" ]]; then
  usage >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"

remote_command="$(cat <<EOF
set -euo pipefail
target=$(printf '%q' "$path")
stamp=\$(date +%Y%m%d-%H%M%S)
backup="\${target}.bak.\${stamp}"
cp -a "\$target" "\$backup"
printf 'backup: %s -> %s\n' "\$target" "\$backup"
EOF
)"

server_run_remote "$host" sudo "$remote_command"
