#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TZ="${TZ:-Asia/Shanghai}"
FRONT_DIR="${ROOT_DIR}/sageye-front"
BACKEND_DIR="${ROOT_DIR}/sageye-backend"
PORT="${PORT:-3081}"
API_PORT="${API_PORT:-2731}"
HOST="${HOST:-0.0.0.0}"
# Nginx 模式下 API 仅监听本机；Flask 回退模式可对外暴露
API_HOST="${API_HOST:-}"
USE_NGINX="${USE_NGINX:-auto}"
FRONT_PID_FILE="${ROOT_DIR}/.sageye-front.pid"
BACKEND_PID_FILE="${ROOT_DIR}/.sageye-backend.pid"
NGINX_PID_FILE="${ROOT_DIR}/logs/nginx.pid"
NGINX_CONF_TEMPLATE="${ROOT_DIR}/deploy/nginx.sagsense.conf.template"
NGINX_CONF_RUNTIME="${ROOT_DIR}/deploy/nginx.runtime.conf"
LOG_DIR="${ROOT_DIR}/logs"
FRONT_LOG="${LOG_DIR}/sageye-front.log"
BACKEND_LOG="${LOG_DIR}/sageye-backend.log"
CAPTURES_DIR="${ROOT_DIR}/captures"
DATA_DIR="${ROOT_DIR}/data"
NODE_BIN="${NODE_BIN:-}"
NPM_BIN="${NPM_BIN:-}"
PYTHON_BIN="${PYTHON_BIN:-}"
NGINX_BIN="${NGINX_BIN:-}"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

resolve_use_nginx() {
  case "${USE_NGINX}" in
    true|1|yes|on)
      USE_NGINX=true
      ;;
    false|0|no|off)
      USE_NGINX=false
      ;;
    auto|"")
      if command -v "${NGINX_BIN:-nginx}" >/dev/null 2>&1; then
        USE_NGINX=true
      else
        USE_NGINX=false
      fi
      ;;
    *)
      log "ERROR: invalid USE_NGINX=${USE_NGINX} (use auto|true|false)"
      exit 1
      ;;
  esac
}

resolve_api_host() {
  if [[ -n "${API_HOST}" ]]; then
    return
  fi
  if [[ "${USE_NGINX}" == "true" ]]; then
    API_HOST="127.0.0.1"
  else
    API_HOST="0.0.0.0"
  fi
}

stop_pid_file() {
  local pid_file="$1"
  if [[ -f "${pid_file}" ]]; then
    local old_pid
    old_pid="$(cat "${pid_file}")"
    if kill -0 "${old_pid}" 2>/dev/null; then
      log "Stopping process (PID ${old_pid})..."
      kill "${old_pid}" || true
      sleep 1
    fi
    rm -f "${pid_file}"
  fi
}

stop_nginx() {
  if [[ -f "${NGINX_CONF_RUNTIME}" ]] && command -v "${NGINX_BIN}" >/dev/null 2>&1; then
    "${NGINX_BIN}" -s quit -c "${NGINX_CONF_RUNTIME}" >/dev/null 2>&1 || true
    sleep 1
  fi
  if [[ -f "${NGINX_PID_FILE}" ]]; then
    local nginx_pid
    nginx_pid="$(cat "${NGINX_PID_FILE}")"
    if kill -0 "${nginx_pid}" 2>/dev/null; then
      log "Stopping Nginx (PID ${nginx_pid})..."
      kill "${nginx_pid}" || true
      sleep 1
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

stop_existing() {
  stop_nginx
  stop_pid_file "${BACKEND_PID_FILE}"
  stop_pid_file "${FRONT_PID_FILE}"
  stop_port "${API_PORT}"
  stop_port "${PORT}"
}

setup_node_env() {
  local candidate

  for candidate in "${NODE_BIN}" /usr/bin/node /usr/local/bin/node; do
    [[ -n "${candidate}" && -x "${candidate}" ]] || continue
    NODE_BIN="${candidate}"
    break
  done

  if [[ -z "${NODE_BIN}" ]]; then
    NODE_BIN="$(command -v node || true)"
  fi

  if [[ -z "${NODE_BIN}" ]]; then
    log "ERROR: Node.js not found."
    exit 1
  fi

  NPM_BIN="${NPM_BIN:-$(dirname "${NODE_BIN}")/npm}"
  if [[ ! -x "${NPM_BIN}" ]]; then
    NPM_BIN="$(command -v npm || true)"
  fi

  if [[ -z "${NPM_BIN}" ]]; then
    log "ERROR: npm not found."
    exit 1
  fi

  export PATH="$(dirname "${NODE_BIN}"):${PATH}"
  hash -r 2>/dev/null || true
  log "Using Node.js $("${NODE_BIN}" -v) (${NODE_BIN})"
}

setup_python_env() {
  local candidate selected=""

  for candidate in "${PYTHON_BIN}" /usr/local/bin/python3 /usr/bin/python3; do
    [[ -n "${candidate}" && -x "${candidate}" ]] || continue
    if "${candidate}" -m pip --version >/dev/null 2>&1; then
      selected="${candidate}"
      break
    fi
  done

  if [[ -z "${selected}" ]]; then
    log "ERROR: No python3 with pip found. Install pip or set PYTHON_BIN."
    exit 1
  fi

  PYTHON_BIN="${selected}"
  log "Using Python $("${PYTHON_BIN}" --version 2>&1) (${PYTHON_BIN})"

  # log "Installing Python dependencies..."
  # "${PYTHON_BIN}" -m pip install -q --break-system-packages -r "${FRONT_DIR}/requirements.txt"
  # "${PYTHON_BIN}" -m pip install -q --break-system-packages -r "${BACKEND_DIR}/requirements.txt"
}

setup_nginx_env() {
  if [[ "${USE_NGINX}" != "true" ]]; then
    return
  fi

  NGINX_BIN="${NGINX_BIN:-$(command -v nginx || true)}"
  if [[ -z "${NGINX_BIN}" || ! -x "${NGINX_BIN}" ]]; then
    log "ERROR: USE_NGINX=true but nginx not found. Install nginx or set USE_NGINX=false."
    exit 1
  fi
  log "Using Nginx ($("${NGINX_BIN}" -v 2>&1) (${NGINX_BIN}))"
}

check_node_version() {
  local node_major
  node_major="$("${NODE_BIN}" -p "process.versions.node.split('.')[0]")"

  if (( node_major < 18 )); then
    log "ERROR: Node.js $("${NODE_BIN}" -v) is too old. Requires Node.js 18+."
    exit 1
  fi
}

prepare_runtime_dirs() {
  mkdir -p "${LOG_DIR}" "${CAPTURES_DIR}" "${DATA_DIR}"
}

build_frontend() {
  log "Building frontend..."
  cd "${FRONT_DIR}"

  if [[ ! -d node_modules ]]; then
    log "Installing npm dependencies..."
    "${NPM_BIN}" install
  fi

  "${NPM_BIN}" run build
}

render_nginx_config() {
  sed \
    -e "s|@ROOT_DIR@|${ROOT_DIR}|g" \
    -e "s|@HOST@|${HOST}|g" \
    -e "s|@PORT@|${PORT}|g" \
    -e "s|@API_PORT@|${API_PORT}|g" \
    "${NGINX_CONF_TEMPLATE}" > "${NGINX_CONF_RUNTIME}"
}

start_backend() {
  log "Starting backend API on ${API_HOST}:${API_PORT}..."
  cd "${BACKEND_DIR}"
  mkdir -p "${LOG_DIR}"

  export API_HOST API_PORT
  export USE_MOCK_INFERENCE="${USE_MOCK_INFERENCE:-true}"
  nohup "${PYTHON_BIN}" app.py >> "${BACKEND_LOG}" 2>&1 &
  echo $! > "${BACKEND_PID_FILE}"

  sleep 2
  if ! kill -0 "$(cat "${BACKEND_PID_FILE}")" 2>/dev/null; then
    log "ERROR: backend failed to start. Check log: ${BACKEND_LOG}"
    tail -n 20 "${BACKEND_LOG}" || true
    exit 1
  fi

  log "Backend started. PID: $(cat "${BACKEND_PID_FILE}")"
  log "API (internal): http://${API_HOST}:${API_PORT}/api/health"
  log "Log: ${BACKEND_LOG}"
  log "PLC log: ${LOG_DIR}/sageye-plc.log"
}

start_nginx() {
  log "Starting Nginx on ${HOST}:${PORT} (images direct + API proxy)..."
  render_nginx_config

  if ! "${NGINX_BIN}" -t -c "${NGINX_CONF_RUNTIME}" >> "${LOG_DIR}/nginx-test.log" 2>&1; then
    log "ERROR: Nginx config test failed. Check ${LOG_DIR}/nginx-test.log"
    cat "${LOG_DIR}/nginx-test.log" || true
    exit 1
  fi

  "${NGINX_BIN}" -c "${NGINX_CONF_RUNTIME}"

  sleep 1
  if [[ ! -f "${NGINX_PID_FILE}" ]] || ! kill -0 "$(cat "${NGINX_PID_FILE}")" 2>/dev/null; then
    log "ERROR: Nginx failed to start. Check ${LOG_DIR}/nginx-error.log"
    tail -n 20 "${LOG_DIR}/nginx-error.log" || true
    exit 1
  fi

  log "Nginx started. PID: $(cat "${NGINX_PID_FILE}")"
  log "Web UI: http://127.0.0.1:${PORT}"
  log "Images: http://127.0.0.1:${PORT}/api/images/<filename> (direct from ${CAPTURES_DIR})"
  log "Config: ${NGINX_CONF_RUNTIME}"
}

start_frontend() {
  log "Starting Flask frontend proxy on ${HOST}:${PORT} (USE_NGINX=false fallback)..."
  cd "${FRONT_DIR}"
  mkdir -p "${LOG_DIR}"

  export PORT HOST API_BASE="http://127.0.0.1:${API_PORT}"
  nohup "${PYTHON_BIN}" server.py >> "${FRONT_LOG}" 2>&1 &
  echo $! > "${FRONT_PID_FILE}"

  sleep 1
  if ! kill -0 "$(cat "${FRONT_PID_FILE}")" 2>/dev/null; then
    log "ERROR: frontend failed to start. Check log: ${FRONT_LOG}"
    tail -n 20 "${FRONT_LOG}" || true
    exit 1
  fi

  log "Frontend started. PID: $(cat "${FRONT_PID_FILE}")"
  log "URL: http://127.0.0.1:${PORT}"
  log "Log: ${FRONT_LOG}"
}

start_web() {
  if [[ "${USE_NGINX}" == "true" ]]; then
    start_nginx
  else
    start_frontend
  fi
}

main() {
  log "SagSense startup"

  if [[ ! -d "${FRONT_DIR}" ]]; then
    log "ERROR: frontend directory not found: ${FRONT_DIR}"
    exit 1
  fi

  if [[ ! -d "${BACKEND_DIR}" ]]; then
    log "ERROR: backend directory not found: ${BACKEND_DIR}"
    exit 1
  fi

  if [[ ! -f "${NGINX_CONF_TEMPLATE}" ]]; then
    log "ERROR: Nginx template not found: ${NGINX_CONF_TEMPLATE}"
    exit 1
  fi

  resolve_use_nginx
  resolve_api_host
  setup_node_env
  check_node_version
  setup_python_env
  setup_nginx_env
  prepare_runtime_dirs
  stop_existing
  build_frontend
  start_backend
  start_web

  if [[ "${USE_NGINX}" == "true" ]]; then
    log "All services started (Nginx + FastAPI)."
  else
    log "All services started (Flask + FastAPI)."
  fi
}

main "$@"
