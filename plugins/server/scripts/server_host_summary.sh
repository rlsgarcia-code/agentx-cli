#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_host_summary.sh [--host HOST]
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

remote_command="$(cat <<'EOF'
set -euo pipefail

echo '== Host identity =='
hostname || true
hostnamectl 2>/dev/null || uname -a
echo
echo '== Uptime and load =='
uptime
echo
echo '== Boot time =='
who -b 2>/dev/null || uptime -s 2>/dev/null || true
echo
echo '== Memory =='
free -h 2>/dev/null || cat /proc/meminfo | sed -n '1,6p'
echo
echo '== Disk =='
df -h / /srv /var /tmp 2>/dev/null || df -h
echo
echo '== Failed units =='
systemctl --failed --no-pager --full 2>/dev/null || true
EOF
)"

server_run_remote "$host" plain "$remote_command"
