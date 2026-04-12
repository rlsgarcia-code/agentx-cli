#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_net_curl.sh [--host HOST] <url>
EOF
}

host=""
url=""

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
      if [[ -z "$url" ]]; then
        url="$1"
        shift
      else
        printf 'Unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$url" ]]; then
  usage >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"
server_run_remote "$host" plain "curl -i -fsS -m 10 $(printf '%q' "$url")"
