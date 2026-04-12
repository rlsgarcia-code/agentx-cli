#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_compose_pull.sh [--host HOST] [service] --confirm
EOF
}

host=""
service=""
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
      if [[ -z "$service" ]]; then
        service="$1"
        shift
      else
        printf 'Unexpected argument: %s\n' "$1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ "$confirmed" != "1" ]]; then
  echo 'compose pull requires --confirm' >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"

remote_command="$(cat <<EOF
set -euo pipefail
cd $(printf '%q' "$STREAMING_REMOTE_PATH")
if [[ -n $(printf '%q' "$service") ]]; then
  docker compose pull $(printf '%q' "$service")
else
  docker compose pull
fi
EOF
)"

server_run_remote "$host" sudo "$remote_command"
