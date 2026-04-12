#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_fs_find.sh [--host HOST] <base> <pattern>
EOF
}

host=""
base=""
pattern=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      host="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      if [[ -z "$base" ]]; then
        base="$1"
      elif [[ -z "$pattern" ]]; then
        pattern="$1"
      else
        printf 'Unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$base" || -z "$pattern" ]]; then
  usage >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"
server_run_remote "$host" plain "find $(printf '%q' "$base") -name $(printf '%q' "$pattern") | sed -n '1,200p'"
