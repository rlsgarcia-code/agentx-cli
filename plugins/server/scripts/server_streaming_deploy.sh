#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_deploy.sh [--host HOST] --confirm
EOF
}

host=""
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
      printf 'Unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "$confirmed" != "1" ]]; then
  echo 'deployment requires --confirm' >&2
  exit 1
fi

if [[ -z "${STREAMING_DEPLOY_COMMAND:-}" ]]; then
  echo 'STREAMING_DEPLOY_COMMAND is not configured' >&2
  exit 1
fi

host="$(server_resolve_host "$host")"
server_print_target "$host"

server_run_remote "$host" plain "$STREAMING_DEPLOY_COMMAND"

echo
echo "== Post-deploy service status =="
"${SCRIPT_DIR}/server_systemctl.sh" --host "$host" status "$STREAMING_SERVICE"

echo
echo "== Post-deploy compose ps =="
"${SCRIPT_DIR}/server_streaming_compose_ps.sh" --host "$host"
