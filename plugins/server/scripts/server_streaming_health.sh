#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_health.sh [--host HOST]
EOF
}

host=""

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

echo '== systemd =='
systemctl is-active $(printf '%q' "$STREAMING_SERVICE") || true
systemctl show -p ActiveState -p SubState -p MainPID $(printf '%q' "$STREAMING_SERVICE") || true
echo
echo '== compose =='
if [[ -f $(printf '%q' "$STREAMING_REMOTE_PATH")/docker-compose.yml ]]; then
  cd $(printf '%q' "$STREAMING_REMOTE_PATH")
  docker compose ps || true
else
  echo 'docker-compose.yml not found'
fi
echo
echo '== http health =='
if [[ -n $(printf '%q' "$STREAMING_HEALTH_URL") ]]; then
  curl -fsS -m 5 $(printf '%q' "$STREAMING_HEALTH_URL") || true
else
  echo 'STREAMING_HEALTH_URL not configured'
fi
EOF
)"

server_run_remote "$host" sudo "$remote_command"
