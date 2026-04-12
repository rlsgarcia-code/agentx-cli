#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_net_summary.sh [--host HOST]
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

echo "== Network focus =="
"${SCRIPT_DIR}/server_network.sh" --host "$host"

echo
server_print_target "$host"

remote_command="$(cat <<'EOF'
set -euo pipefail

echo '== Routes =='
ip route || true
echo
echo '== DNS =='
if command -v resolvectl >/dev/null 2>&1; then
  resolvectl status 2>/dev/null | sed -n '1,80p' || true
else
  cat /etc/resolv.conf 2>/dev/null || true
fi
echo
echo '== Reachability =='
ip route get 1.1.1.1 2>/dev/null || true
echo
ping -c 1 -W 2 1.1.1.1 2>/dev/null || true
EOF
)"

server_run_remote "$host" plain "$remote_command"
