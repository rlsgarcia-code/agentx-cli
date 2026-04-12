#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_streaming_diag.sh [--host HOST] [--lines N]
EOF
}

host=""
lines="80"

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
      printf 'Unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

host="$(server_resolve_host "$host")"
server_print_target "$host"

echo
echo "== Local streaming snapshot =="
if [[ -d "$STREAMING_LOCAL_PATH" ]]; then
  printf 'path: %s\n' "$STREAMING_LOCAL_PATH"
  if [[ -d "$STREAMING_LOCAL_PATH/.git" ]]; then
    git -C "$STREAMING_LOCAL_PATH" status -sb || true
    git -C "$STREAMING_LOCAL_PATH" rev-parse --short HEAD || true
  else
    echo "local path is not a git checkout"
  fi
else
  echo "local path not found: $STREAMING_LOCAL_PATH"
fi

echo
echo "== Remote streaming snapshot =="
remote_command="$(cat <<EOF
set -euo pipefail

echo 'service properties:'
systemctl show -p FragmentPath -p UnitFileState -p ActiveState -p SubState $(printf '%q' "$STREAMING_SERVICE") || true
echo
echo 'service status:'
systemctl status --no-pager --full $(printf '%q' "$STREAMING_SERVICE") || true
echo
echo 'unit file:'
systemctl cat $(printf '%q' "$STREAMING_SERVICE") || true
echo
echo 'recent journal:'
journalctl -u $(printf '%q' "$STREAMING_SERVICE") -n $(printf '%q' "$lines") -e --no-pager || true
echo
echo 'docker compose ps:'
if [[ -f $(printf '%q' "$STREAMING_REMOTE_PATH")/docker-compose.yml ]]; then
  cd $(printf '%q' "$STREAMING_REMOTE_PATH")
  docker compose ps || true
else
  echo 'docker-compose.yml not found'
fi
echo
echo 'disk usage:'
df -h / $(printf '%q' "$STREAMING_DATA_ROOT") 2>/dev/null || df -h / || true
echo
echo 'deploy log tail:'
tail -n $(printf '%q' "$lines") $(printf '%q' "$STREAMING_DATA_ROOT")/logs/deploy.log 2>/dev/null || echo 'deploy log not found'
echo
echo 'remote git:'
if [[ -d $(printf '%q' "$STREAMING_REMOTE_PATH")/.git ]]; then
  git -C $(printf '%q' "$STREAMING_REMOTE_PATH") status -sb || true
  git -C $(printf '%q' "$STREAMING_REMOTE_PATH") rev-parse --short HEAD || true
else
  echo 'remote path is not a git checkout'
fi
EOF
)"
server_run_remote "$host" sudo "$remote_command"

echo
echo "== Key file fingerprints =="
for rel_path in docker-compose.yml Caddyfile start_robflix.sh README.md web/app.py; do
  local_sha="missing"
  remote_sha="missing"
  verdict="diff"

  if [[ -f "$STREAMING_LOCAL_PATH/$rel_path" ]]; then
    local_sha="$(shasum -a 256 "$STREAMING_LOCAL_PATH/$rel_path" | awk '{print $1}')"
  fi

  remote_sha="$(
    server_run_remote "$host" plain \
      "if [[ -f $(printf '%q' "$STREAMING_REMOTE_PATH")/$(printf '%q' "$rel_path") ]]; then sha256sum $(printf '%q' "$STREAMING_REMOTE_PATH")/$(printf '%q' "$rel_path") | awk '{print \\\$1}'; else echo missing; fi" \
      | tail -n 1
  )"

  if [[ "$local_sha" == "$remote_sha" ]]; then
    verdict="match"
  fi

  printf '%-22s local=%s remote=%s [%s]\n' "$rel_path" "$local_sha" "$remote_sha" "$verdict"
done
