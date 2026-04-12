#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_config_diff.sh [--host HOST]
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

tmp_dir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmp_dir"
}
trap cleanup EXIT

for rel_path in docker-compose.yml Caddyfile start_robflix.sh README.md web/app.py; do
  local_file="$STREAMING_LOCAL_PATH/$rel_path"
  remote_file="$tmp_dir/$(echo "$rel_path" | tr '/' '_').remote"

  echo "== $rel_path =="

  if [[ ! -f "$local_file" ]]; then
    echo "local file missing: $local_file"
    echo
    continue
  fi

  if ! server_run_remote "$host" plain "cat $(printf '%q' "$STREAMING_REMOTE_PATH")/$(printf '%q' "$rel_path")" >"$remote_file" 2>/dev/null; then
    echo "remote file missing or unreadable: $STREAMING_REMOTE_PATH/$rel_path"
    echo
    continue
  fi

  if diff -u "$local_file" "$remote_file" >/tmp/server_streaming_diff.$$ 2>&1; then
    echo "match"
  else
    sed -n '1,220p' /tmp/server_streaming_diff.$$
  fi
  rm -f /tmp/server_streaming_diff.$$
  echo
done
