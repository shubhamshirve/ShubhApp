#!/usr/bin/env bash
# =============================================================================
# eBill — Server Reboot Auto-Start & Latest Image Loader
# =============================================================================
# Automatically starts the eBill stack on server boot/restart, pulls the latest
# pre-built Docker images, recreates containers cleanly, and verifies health.
#
# Install for automatic startup on server reboot (run once on VPS):
#   sudo bash vps-restart.sh --install
#
# Manual execution (start / update to latest image & restart):
#   sudo bash vps-restart.sh
#   # or, after chmod +x vps-restart.sh:
#   sudo ./vps-restart.sh
#
# Options:
#   --install            Enable Docker on boot and install systemd/cron auto-start
#   --uninstall          Remove the systemd/cron auto-start configuration
#   --dir <path>         Path to eBill deployment directory (default: auto-detect)
#   --compose <file>     Compose file name (default: docker-compose.prod.yml)
#   --env-file <file>    Env file path (default: .env.production, else .env)
#   --no-pull            Skip pulling latest images (start existing local images)
#   --require-pull       Abort if image pull fails (default: fallback to cached)
#   --status             Show current container and auto-start service status
#   -h, --help           Show this help message
# =============================================================================

set -euo pipefail

# ── Colors (disabled cleanly when non-interactive / redirected) ───────────────
if [ -t 1 ]; then
  RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
  BLUE='\033[0;34m'; NC='\033[0m'
else
  RED=''; GREEN=''; YELLOW=''; BLUE=''; NC=''
fi

# ── Defaults ──────────────────────────────────────────────────────────────────
SCRIPT_SOURCE="${BASH_SOURCE[0]}"
while [ -L "$SCRIPT_SOURCE" ]; do
  SCRIPT_DIR_TMP="$(cd -P "$(dirname "$SCRIPT_SOURCE")" && pwd)"
  SCRIPT_SOURCE="$(readlink "$SCRIPT_SOURCE")"
  [[ "$SCRIPT_SOURCE" != /* ]] && SCRIPT_SOURCE="$SCRIPT_DIR_TMP/$SCRIPT_SOURCE"
done
SCRIPT_DIR="$(cd -P "$(dirname "$SCRIPT_SOURCE")" && pwd)"

ACTION="start"
CUSTOM_DIR="${APP_DIR:-}"
CUSTOM_COMPOSE="${COMPOSE_FILE:-}"
CUSTOM_ENV="${ENV_FILE:-}"
DO_PULL=true
REQUIRE_PULL=false
SERVICE_NAME="ebill-autostart"
SYSTEMD_UNIT="/etc/systemd/system/${SERVICE_NAME}.service"

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_FILE="/var/log/ebill-restart.log"
if ! touch "$LOG_FILE" 2>/dev/null; then
  LOG_FILE="${SCRIPT_DIR}/ebill-restart.log"
  touch "$LOG_FILE" 2>/dev/null || LOG_FILE="/dev/null"
fi

log_line() {
  local level="$1"
  shift
  local ts
  ts="$(date '+%Y-%m-%d %H:%M:%S')"
  printf '%s [%s] %s\n' "$ts" "$level" "$*" >> "$LOG_FILE" 2>/dev/null || true
}

info()  { echo -e "${GREEN}[✓]${NC} $1"; log_line "INFO" "$1"; }
warn()  { echo -e "${YELLOW}[!]${NC} $1"; log_line "WARN" "$1"; }
step()  { echo -e "${BLUE}[→]${NC} $1"; log_line "STEP" "$1"; }
error() { echo -e "${RED}[✗]${NC} $1" >&2; log_line "ERROR" "$1"; exit 1; }

usage() {
  sed -n '2,26p' "$SCRIPT_SOURCE" | sed 's/^# \{0,1\}//'
}

# ── Argument Parsing ──────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --install)
      ACTION="install"
      shift
      ;;
    --uninstall)
      ACTION="uninstall"
      shift
      ;;
    --status)
      ACTION="status"
      shift
      ;;
    --dir)
      [[ $# -lt 2 ]] && error "--dir requires a directory path"
      CUSTOM_DIR="$2"
      shift 2
      ;;
    --compose)
      [[ $# -lt 2 ]] && error "--compose requires a file path"
      CUSTOM_COMPOSE="$2"
      shift 2
      ;;
    --env-file)
      [[ $# -lt 2 ]] && error "--env-file requires a file path"
      CUSTOM_ENV="$2"
      shift 2
      ;;
    --no-pull)
      DO_PULL=false
      shift
      ;;
    --require-pull)
      REQUIRE_PULL=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      error "Unknown option: $1 (run with --help for usage)"
      ;;
  esac
done

# ── Resolve Deployment Directory, Compose File & Env File ─────────────────────
resolve_app_dir() {
  if [ -n "$CUSTOM_DIR" ]; then
    [ -d "$CUSTOM_DIR" ] || error "Specified deployment directory does not exist: $CUSTOM_DIR"
    echo "$(cd "$CUSTOM_DIR" && pwd)"
    return
  fi

  local candidate
  for candidate in "$SCRIPT_DIR" "/root/ebill" "/root/ShubhApp" "/opt/ebill"; do
    if [ -f "$candidate/docker-compose.prod.yml" ] || [ -f "$candidate/docker-compose.ghcr.yml" ]; then
      echo "$candidate"
      return
    fi
  done

  error "Could not locate docker-compose.prod.yml or docker-compose.ghcr.yml. Pass --dir <path>."
}

resolve_compose_file() {
  local dir="$1"
  if [ -n "$CUSTOM_COMPOSE" ]; then
    if [ -f "$CUSTOM_COMPOSE" ]; then
      echo "$CUSTOM_COMPOSE"
      return
    elif [ -f "$dir/$CUSTOM_COMPOSE" ]; then
      echo "$dir/$CUSTOM_COMPOSE"
      return
    fi
    error "Compose file not found: $CUSTOM_COMPOSE"
  fi

  if [ -f "$dir/docker-compose.prod.yml" ]; then
    echo "$dir/docker-compose.prod.yml"
  elif [ -f "$dir/docker-compose.ghcr.yml" ]; then
    echo "$dir/docker-compose.ghcr.yml"
  else
    error "No docker-compose.prod.yml or docker-compose.ghcr.yml found in $dir"
  fi
}

resolve_env_file() {
  local dir="$1"
  if [ -n "$CUSTOM_ENV" ]; then
    if [ -s "$CUSTOM_ENV" ]; then
      echo "$CUSTOM_ENV"
      return
    elif [ -s "$dir/$CUSTOM_ENV" ]; then
      echo "$dir/$CUSTOM_ENV"
      return
    fi
    error "Env file not found or empty: $CUSTOM_ENV"
  fi

  if [ -s "$dir/.env.production" ]; then
    echo "$dir/.env.production"
  elif [ -s "$dir/.env" ]; then
    echo "$dir/.env"
  else
    error "No non-empty .env.production or .env found in $dir"
  fi
}

detect_compose_cmd() {
  if docker compose version &>/dev/null; then
    COMPOSE_BIN=("docker" "compose")
  elif command -v docker-compose &>/dev/null; then
    COMPOSE_BIN=("docker-compose")
  else
    error "Neither 'docker compose' plugin nor 'docker-compose' was found."
  fi
}

wait_for_docker() {
  local max_wait=60
  local elapsed=0

  if ! command -v docker &>/dev/null; then
    error "Docker CLI is not installed."
  fi

  if docker info &>/dev/null; then
    info "Docker daemon is running."
    return 0
  fi

  step "Docker daemon is not ready yet — starting/waiting..."
  if command -v systemctl &>/dev/null && [ -d /run/systemd/system ]; then
    systemctl start docker 2>/dev/null || true
  elif command -v service &>/dev/null; then
    service docker start 2>/dev/null || true
  fi

  while ! docker info &>/dev/null; do
    if [ "$elapsed" -ge "$max_wait" ]; then
      error "Timed out after ${max_wait}s waiting for Docker daemon."
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  info "Docker daemon is ready (waited ${elapsed}s)."
}

wait_for_network() {
  local max_wait=30
  local elapsed=0

  # Quick check for DNS/connectivity before attempting image pull on cold boot
  while ! getent hosts registry-1.docker.io &>/dev/null && ! getent hosts ghcr.io &>/dev/null; do
    if [ "$elapsed" -ge "$max_wait" ]; then
      warn "Network/DNS still unavailable after ${max_wait}s."
      return 1
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  return 0
}

# ── Install / Uninstall / Status Actions ──────────────────────────────────────
install_autostart() {
  [[ $EUID -eq 0 ]] || error "Please run --install as root: sudo bash $SCRIPT_SOURCE --install"

  local app_dir compose_file env_file script_abs
  app_dir="$(resolve_app_dir)"
  compose_file="$(resolve_compose_file "$app_dir")"
  env_file="$(resolve_env_file "$app_dir")"
  script_abs="$(cd -P "$(dirname "$SCRIPT_SOURCE")" && pwd)/$(basename "$SCRIPT_SOURCE")"

  chmod +x "$script_abs"
  info "Marked executable: $script_abs"

  if command -v systemctl &>/dev/null && [ -d /run/systemd/system ]; then
    step "Enabling Docker service on boot..."
    systemctl enable docker >/dev/null 2>&1 || warn "Could not enable docker.service automatically."

    step "Installing systemd service: $SYSTEMD_UNIT"
    cat > "$SYSTEMD_UNIT" << EOF
[Unit]
Description=eBill App Auto-Start & Latest Image Updater
Documentation=file://${script_abs}
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${app_dir}
ExecStart=/usr/bin/env bash ${script_abs} --dir ${app_dir} --compose ${compose_file} --env-file ${env_file}
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=600

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable "${SERVICE_NAME}.service"
    info "Systemd auto-start installed and enabled (${SERVICE_NAME}.service)."
    echo ""
    echo "  Verify service status : sudo systemctl status ${SERVICE_NAME}.service"
    echo "  Run manually right now: sudo bash ${script_abs}"
    echo "  View boot logs        : sudo journalctl -u ${SERVICE_NAME}.service -b"
  else
    step "systemd not active; configuring root @reboot cron job..."
    local cron_line="@reboot /usr/bin/env bash ${script_abs} --dir ${app_dir} --compose ${compose_file} --env-file ${env_file} >> /var/log/ebill-restart.log 2>&1"
    (crontab -l 2>/dev/null | grep -vF "$script_abs" ; echo "$cron_line") | crontab -
    info "Added @reboot cron entry for ${script_abs}"
  fi
}

uninstall_autostart() {
  [[ $EUID -eq 0 ]] || error "Please run --uninstall as root: sudo bash $SCRIPT_SOURCE --uninstall"

  if command -v systemctl &>/dev/null && [ -f "$SYSTEMD_UNIT" ]; then
    systemctl disable "${SERVICE_NAME}.service" 2>/dev/null || true
    rm -f "$SYSTEMD_UNIT"
    systemctl daemon-reload 2>/dev/null || true
    info "Removed systemd unit: $SYSTEMD_UNIT"
  fi

  if command -v crontab &>/dev/null; then
    local script_abs
    script_abs="$(cd -P "$(dirname "$SCRIPT_SOURCE")" && pwd)/$(basename "$SCRIPT_SOURCE")"
    if crontab -l 2>/dev/null | grep -qF "$script_abs"; then
      crontab -l 2>/dev/null | grep -vF "$script_abs" | crontab -
      info "Removed @reboot cron entry."
    fi
  fi
}

show_status() {
  local app_dir compose_file env_file
  app_dir="$(resolve_app_dir)"
  compose_file="$(resolve_compose_file "$app_dir")"
  env_file="$(resolve_env_file "$app_dir")"

  wait_for_docker
  detect_compose_cmd

  echo ""
  info "Deployment dir : $app_dir"
  info "Compose file   : $compose_file"
  info "Env file       : $env_file"
  echo ""

  if command -v systemctl &>/dev/null && [ -d /run/systemd/system ]; then
    echo "── Boot Service Status ──"
    systemctl is-enabled "${SERVICE_NAME}.service" &>/dev/null \
      && info "${SERVICE_NAME}.service is ENABLED on boot" \
      || warn "${SERVICE_NAME}.service is NOT installed/enabled (run: sudo bash $SCRIPT_SOURCE --install)"
    echo ""
  fi

  echo "── Containers ──"
  cd "$app_dir"
  "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" ps
}

# ── Main Startup Flow ─────────────────────────────────────────────────────────
start_app() {
  local app_dir compose_file env_file
  app_dir="$(resolve_app_dir)"
  compose_file="$(resolve_compose_file "$app_dir")"
  env_file="$(resolve_env_file "$app_dir")"

  step "Starting eBill auto-restart sequence..."
  info "Directory    : $app_dir"
  info "Compose file : $compose_file"
  info "Env file     : $env_file"

  cd "$app_dir"
  mkdir -p "$app_dir/dbbackups" "$app_dir/www/e-bill.in"

  wait_for_docker
  detect_compose_cmd

  if [ "$DO_PULL" = true ]; then
    if wait_for_network; then
      step "Pulling latest Docker images..."
      if "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" pull; then
        info "Latest Docker images pulled successfully."
      else
        if [ "$REQUIRE_PULL" = true ]; then
          error "Failed to pull latest Docker images (--require-pull is set)."
        else
          warn "Image pull failed (registry unreachable or auth issue); continuing with local cached images."
        fi
      fi
    else
      if [ "$REQUIRE_PULL" = true ]; then
        error "Network unavailable; cannot pull latest Docker images (--require-pull is set)."
      else
        warn "Skipping image pull due to offline network; starting existing local images."
      fi
    fi
  else
    warn "Skipping image pull (--no-pull specified)."
  fi

  step "Starting / recreating containers with latest loaded images..."
  if ! "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" up -d --remove-orphans; then
    warn "docker compose up failed — printing recent backend/mongodb logs..."
    "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" logs --tail=40 backend || true
    "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" logs --tail=20 mongodb || true
    error "Failed to start eBill containers."
  fi

  step "Waiting for backend health check..."
  local health_wait=0
  local health_timeout=90
  local backend_id
  backend_id="$("${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" ps -q backend 2>/dev/null || true)"

  if [ -n "$backend_id" ]; then
    while [ "$health_wait" -lt "$health_timeout" ]; do
      local status
      status="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$backend_id" 2>/dev/null || echo "unknown")"
      case "$status" in
        healthy)
          info "Backend container is healthy."
          break
          ;;
        running)
          info "Backend container is running."
          break
          ;;
        unhealthy)
          "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" logs --tail=40 backend || true
          error "Backend container reported unhealthy."
          ;;
        exited|dead)
          "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" logs --tail=40 backend || true
          error "Backend container exited unexpectedly (status: $status)."
          ;;
      esac
      sleep 3
      health_wait=$((health_wait + 3))
    done

    if [ "$health_wait" -ge "$health_timeout" ]; then
      warn "Backend health check did not report healthy within ${health_timeout}s; check 'docker compose ps' and logs."
    fi
  fi

  step "Cleaning up unused dangling Docker images..."
  docker image prune -f >/dev/null 2>&1 || true

  echo ""
  info "eBill stack is up!"
  "${COMPOSE_BIN[@]}" -f "$compose_file" --env-file "$env_file" ps
}

case "$ACTION" in
  install)   install_autostart ;;
  uninstall) uninstall_autostart ;;
  status)    show_status ;;
  start)     start_app ;;
esac
