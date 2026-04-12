#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "== Network focus =="
"${SCRIPT_DIR}/server_network.sh" "$@"

echo
echo "== Streaming service =="
"${SCRIPT_DIR}/server_systemctl.sh" "$@" status
