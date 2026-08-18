#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-3081}"
API_PORT="${API_PORT:-2731}"
FRONT_PID_FILE="${ROOT_DIR}/.sageye-front.pid"
BACKEND_PID_FILE="${ROOT_DIR}/.sageye-backend.pid"
MOCK_PLC_PID_FILE="${ROOT_DIR}/.mock-plc.pid"
NGINX_PID_FILE="${ROOT_DIR}/logs/nginx.pid"
NGINX_CONF_RUNTIME="${ROOT_DIR}/deploy/nginx.runtime.conf"
NGINX_BIN="${NGINX_BIN:-$(command -v nginx 2>/dev/null || true)}"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

stop_pid_file() {
  local pid_file="$1"
  local label="$2"
  if [[ ! -f "${pid_file}" ]]; then
    return
  fi
  local old_pid
  old_pid="$(cat "${pid_file}")"
  if kill -0 "${old_pid}" 2>/dev/null; then
    log "Stopping ${label} (PID ${old_pid})..."
    kill "${old_pid}" 2>/dev/null || true
    sleep 1
    if kill -0 "${old_pid}" 2>/dev/null; then
      log "Force stopping ${label} (PID ${old_pid})..."
      kill -9 "${old_pid}" 2>/dev/null || true
      sleep 1
    fi
  fi
  rm -f "${pid_file}"
}

stop_nginx() {
  if [[ -f "${NGINX_CONF_RUNTIME}" && -n "${NGINX_BIN}" && -x "${NGINX_BIN}" ]]; then
    "${NGINX_BIN}" -s quit -c "${NGINX_CONF_RUNTIME}" >/dev/null 2>&1 || true
    sleep 1
  fi
  if [[ -f "${NGINX_PID_FILE}" ]]; then
    local nginx_pid
    nginx_pid="$(cat "${NGINX_PID_FILE}")"
    if kill -0 "${nginx_pid}" 2>/dev/null; then
      log "Stopping Nginx (PID ${nginx_pid})..."
      kill "${nginx_pid}" 2>/dev/null || true
      sleep 1
      if kill -0 "${nginx_pid}" 2>/dev/null; then
        kill -9 "${nginx_pid}" 2>/dev/null || true
        sleep 1
      fi
    fi
    rm -f "${NGINX_PID_FILE}"
  fi
}

stop_port() {
  local port="$1"
  if command -v fuser >/dev/null 2>&1; then
    fuser -k "${port}/tcp" >/dev/null 2>&1 || true
  fi
}

port_in_use() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -tln "( sport = :${port} )" 2>/dev/null | grep -q ":${port}"
    return $?
  fi
  if command -v fuser >/dev/null 2>&1; then
    fuser "${port}/tcp" >/dev/null 2>&1
    return $?
  fi
  return 1
}

main() {
  log "SagSense shutdown"

  stop_nginx
  stop_pid_file "${MOCK_PLC_PID_FILE}" "Mock PLC simulator"
  stop_pid_file "${BACKEND_PID_FILE}" "Backend"
  stop_pid_file "${FRONT_PID_FILE}" "Frontend"
  stop_port "${API_PORT}"
  stop_port "${PORT}"

  if port_in_use "${API_PORT}"; then
    log "WARNING: port ${API_PORT} still in use"
  else
    log "Port ${API_PORT} is free"
  fi

  if port_in_use "${PORT}"; then
    log "WARNING: port ${PORT} still in use"
  else
    log "Port ${PORT} is free"
  fi

  log "All services stopped"
}

main "$@"
