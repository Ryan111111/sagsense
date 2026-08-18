#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

main() {
  log "SagSense test mode startup"
  log "PLC trigger: DB2.DBX5.6 | Real cameras + YOLO TRT inference"

  export USE_MOCK_INFERENCE=false
  export USE_PSEUDO_STREAM=false
  export USE_MOCK_CAMERA=false
  export USE_MOCK_PLC=false

  export PLC_MODE=s7
  export PLC_HOST="${PLC_HOST:-192.168.2.1}"
  export PLC_RACK="${PLC_RACK:-0}"
  export PLC_SLOT="${PLC_SLOT:-1}"
  export PLC_DB_NUMBER="${PLC_DB_NUMBER:-2}"
  export PLC_CONNECTION_TYPE="${PLC_CONNECTION_TYPE:-3}"
  export PLC_HEARTBEAT_ENABLED="${PLC_HEARTBEAT_ENABLED:-false}"
  export PLC_STATUS_LOG_INTERVAL_SEC="${PLC_STATUS_LOG_INTERVAL_SEC:-1.0}"
  export PLC_TEST_MODE=true
  export PLC_TEST_VESSEL_BYTE="${PLC_TEST_VESSEL_BYTE:-5}"
  export PLC_TEST_VESSEL_BIT="${PLC_TEST_VESSEL_BIT:-6}"

  export DETECTION_WORKER_ENABLED=true
  export PIPELINE_MODEL_PATH="${PIPELINE_MODEL_PATH:-${ROOT_DIR}/models/model.engine}"
  export MVS_MVIMPORT_PATH="${MVS_MVIMPORT_PATH:-/opt/MVS/Samples/64/Python/MvImport}"
  export MVCAM_COMMON_RUNENV="${MVCAM_COMMON_RUNENV:-/opt/MVS/lib}"
  export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-/opt/MVS/lib/64}"

  export CAMERA_CAPTURE_DIR="${CAMERA_CAPTURE_DIR:-${ROOT_DIR}/captures}"
  export DATA_DIR="${DATA_DIR:-${ROOT_DIR}/data}"
  export DATABASE_PATH="${DATABASE_PATH:-${ROOT_DIR}/data/sagsense.db}"
  export PORT="${PORT:-3081}"
  export API_PORT="${API_PORT:-2731}"

  exec "${ROOT_DIR}/start.sh" "$@"
}

main "$@"
