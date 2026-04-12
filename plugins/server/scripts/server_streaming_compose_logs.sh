#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_compose_logs.sh [--host HOST] [--lines N] [service]
EOF
}

host=""
lines="80"
service=""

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

host="$(server_resolve_host "$host")"
server_print_target "$host"

remote_command="$(cat <<EOF
set -euo pipefail

if [[ -f $(printf '%q' "$STREAMING_REMOTE_PATH")/docker-compose.yml ]]; then
  cd $(printf '%q' "$STREAMING_REMOTE_PATH")
  if [[ -n $(printf '%q' "$service") ]]; then
    docker compose logs --tail $(printf '%q' "$lines") $(printf '%q' "$service")
  else
    docker compose logs --tail $(printf '%q' "$lines")
  fi
else
  echo 'docker-compose.yml not found'
fi
EOF
)"

server_run_remote "$host" sudo "$remote_command"
