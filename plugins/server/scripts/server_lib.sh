#!/usr/bin/env bash

set -euo pipefail

: "${SERVER_PLUGIN_USER:=alien}"
: "${SERVER_PLUGIN_PORT:=22}"
: "${SERVER_PLUGIN_CONNECT_TIMEOUT:=3}"
: "${SERVER_PLUGIN_STRICT_HOST_KEY:=accept-new}"
: "${SERVER_PLUGIN_HOSTS:=192.168.0.110,10.10.10.2,169.254.54.16}"
: "${SERVER_PLUGIN_WIFI_HINT_IP:=192.168.0.110}"
: "${SERVER_PLUGIN_ETHERNET_HINT_IP:=10.10.10.2}"
: "${SERVER_PLUGIN_THUNDERBOLT_HINT_IP:=169.254.54.16}"
: "${STREAMING_SERVICE:=robflix}"
: "${STREAMING_LOCAL_PATH:=/tmp/robflix}"
: "${STREAMING_REMOTE_PATH:=/opt/apps/robflix}"
: "${STREAMING_DATA_ROOT:=/srv/robflix}"

server_list_hosts() {
  printf '%s\n' "$SERVER_PLUGIN_HOSTS" | tr ',' '\n' | sed 's/^ *//; s/ *$//'
}

server_first_host() {
  server_list_hosts | sed -n '1p'
}

server_probe_host() {
  local host="$1"

  if ! command -v nc >/dev/null 2>&1; then
    return 1
  fi

  nc -z -w "$SERVER_PLUGIN_CONNECT_TIMEOUT" "$host" "$SERVER_PLUGIN_PORT" >/dev/null 2>&1
}

server_select_host() {
  local host

  while IFS= read -r host; do
    if [[ -n "$host" ]] && server_probe_host "$host"; then
      printf '%s\n' "$host"
      return 0
    fi
  done < <(server_list_hosts)

  server_first_host
}

server_resolve_host() {
  local explicit_host="${1:-}"

  if [[ -n "$explicit_host" ]]; then
    printf '%s\n' "$explicit_host"
    return 0
  fi

  server_select_host
}

server_print_target() {
  local host="$1"
  printf 'Target: %s@%s\n' "$SERVER_PLUGIN_USER" "$host"
}

server_ssh_base_args() {
  printf '%s\n' \
    "-o" "StrictHostKeyChecking=${SERVER_PLUGIN_STRICT_HOST_KEY}" \
    "-o" "ConnectTimeout=${SERVER_PLUGIN_CONNECT_TIMEOUT}" \
    "-p" "${SERVER_PLUGIN_PORT}"
}

server_open_shell() {
  local host="$1"

  # shellcheck disable=SC2046
  exec ssh $(server_ssh_base_args) "${SERVER_PLUGIN_USER}@${host}"
}

server_run_remote() {
  local host="$1"
  local privilege_mode="$2"
  local remote_command="$3"
  local wrapped_command

  if [[ "$privilege_mode" == "sudo" ]]; then
    wrapped_command="sudo bash -lc $(printf '%q' "$remote_command")"
    # shellcheck disable=SC2046
    ssh -tt $(server_ssh_base_args) "${SERVER_PLUGIN_USER}@${host}" "$wrapped_command"
  else
    wrapped_command="bash -lc $(printf '%q' "$remote_command")"
    # shellcheck disable=SC2046
    ssh $(server_ssh_base_args) "${SERVER_PLUGIN_USER}@${host}" "$wrapped_command"
  fi
}
