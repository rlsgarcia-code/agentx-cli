#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./server_lib.sh
source "${SCRIPT_DIR}/server_lib.sh"

usage() {
  cat <<'EOF'
Usage:
  server_network.sh [--host HOST]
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

WIFI_HINT_IP=$(printf '%q' "$SERVER_PLUGIN_WIFI_HINT_IP")
ETHERNET_HINT_IP=$(printf '%q' "$SERVER_PLUGIN_ETHERNET_HINT_IP")
THUNDERBOLT_HINT_IP=$(printf '%q' "$SERVER_PLUGIN_THUNDERBOLT_HINT_IP")

get_ipv4s() {
  local iface="\$1"
  ip -o -4 addr show dev "\$iface" 2>/dev/null | awk '{print \$4}' | paste -sd',' - || true
}

get_state() {
  local iface="\$1"
  ip -o link show dev "\$iface" 2>/dev/null | awk '{print \$9}' || true
}

find_wireless_iface() {
  local path iface
  for path in /sys/class/net/*; do
    iface="\${path##*/}"
    if [[ -d "\$path/wireless" ]]; then
      printf '%s\n' "\$iface"
      return 0
    fi
  done
}

find_iface_by_exact_ip() {
  local target_ip="\$1"
  ip -o -4 addr show | awk -v target="\$target_ip/" '\$4 ~ "^" target { print \$2; exit }'
}

find_iface_by_prefix() {
  local prefix="\$1"
  ip -o -4 addr show | awk -v prefix="\$prefix" 'index(\$4, prefix) == 1 { print \$2; exit }'
}

print_row() {
  local role="\$1"
  local iface="\$2"
  local state ipv4s

  if [[ -z "\$iface" ]]; then
    printf '%-12s %-18s %-10s %s\n' "\$role" "-" "missing" "-"
    return 0
  fi

  state="\$(get_state "\$iface")"
  ipv4s="\$(get_ipv4s "\$iface")"
  printf '%-12s %-18s %-10s %s\n' "\$role" "\$iface" "\${state:-unknown}" "\${ipv4s:--}"
}

wifi_iface="\$(find_iface_by_exact_ip "\$WIFI_HINT_IP" || true)"
if [[ -z "\$wifi_iface" ]]; then
  wifi_iface="\$(find_wireless_iface || true)"
fi
if [[ -z "\$wifi_iface" ]]; then
  wifi_iface="\$(find_iface_by_prefix '192.168.0.' || true)"
fi

ethernet_iface="\$(find_iface_by_exact_ip "\$ETHERNET_HINT_IP" || true)"
if [[ -z "\$ethernet_iface" ]]; then
  ethernet_iface="\$(find_iface_by_prefix '10.10.10.' || true)"
fi

thunderbolt_iface="\$(find_iface_by_exact_ip "\$THUNDERBOLT_HINT_IP" || true)"
if [[ -z "\$thunderbolt_iface" ]]; then
  thunderbolt_iface="\$(find_iface_by_prefix '169.254.' || true)"
fi
if [[ -z "\$thunderbolt_iface" ]]; then
  thunderbolt_iface="\$(ip -o link show | awk -F': ' '/thunderbolt/ { print \$2; exit }' || true)"
fi

printf '%-12s %-18s %-10s %s\n' 'role' 'iface' 'state' 'ipv4'
printf '%-12s %-18s %-10s %s\n' '------------' '------------------' '----------' '------------------------------'
print_row 'wifi' "\$wifi_iface"
print_row 'ethernet' "\$ethernet_iface"
print_row 'thunderbolt' "\$thunderbolt_iface"
EOF
)"

server_run_remote "$host" plain "$remote_command"
