#!/usr/bin/env bash
#
# Bring up the environment-provided stack for the 26-winter System Integration
# Tests on Linux.  The test package itself starts no product component
# this helper only prepares venvs/config and starts/stops the
# five processes documented in e2e/system-integration/README.md.
#
# Usage:
#   export PROJECTS_ROOT="$HOME/openan"          # optional: only when the
#                                                # checkouts are not detected
#   ./start_sit_stack.sh configure               # one-time: venvs + stack config
#   ./start_sit_stack.sh start                   # Mock LLM -> registry -> center
#                                                # -> samples -> mockagent
#   ./start_sit_stack.sh status
#   ./start_sit_stack.sh test smoke              # smoke | full | all | collect
#   ./start_sit_stack.sh logs
#   ./start_sit_stack.sh stop
#
# Expected layout under PROJECTS_ROOT:
#   registry-center/  orchestration-center/  openan-demo/
#
set -Eeuo pipefail

# ---------------------------------------------------------------------------
# User configuration (override any of these through the environment)
# ---------------------------------------------------------------------------
# This repository (integration-test).  Auto-detected from this script's path;
# override if the script is copied outside the repository.
INTEGRATION_ROOT="${INTEGRATION_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"

# Root that contains the sibling checkouts registry-center, orchestration-center
# and openan-demo.  When unset, the first of these that holds them wins: the
# parent of this repository (side-by-side clones), $HOME, $HOME/openan.
if [[ -z "${PROJECTS_ROOT:-}" ]]; then
  for candidate in "$(dirname "$INTEGRATION_ROOT")" "$HOME" "$HOME/openan"; do
    if [[ -d "$candidate/registry-center" && -d "$candidate/orchestration-center" ]]; then
      PROJECTS_ROOT="$candidate"
      break
    fi
  done
  PROJECTS_ROOT="${PROJECTS_ROOT:-$HOME/openan}"
fi

REGISTRY_DIR="${REGISTRY_DIR:-$PROJECTS_ROOT/registry-center}"
CENTER_DIR="${CENTER_DIR:-$PROJECTS_ROOT/orchestration-center}"
DEMO_DIR="${DEMO_DIR:-$PROJECTS_ROOT/openan-demo/mockagent}"
SIT_AGENTS_DIR="${SIT_AGENTS_DIR:-$PROJECTS_ROOT/sit-agents}"

# Python interpreter spec understood by `uv venv --python`.
PYTHON_SPEC="${PYTHON_SPEC:-3.12}"

# Endpoints.  All loopback: the sample/mockagent cards advertise 127.0.0.1.
MOCK_LLM_HOST="${MOCK_LLM_HOST:-127.0.0.1}"
MOCK_LLM_PORT="${MOCK_LLM_PORT:-9100}"
REGISTRY_PORT="${REGISTRY_PORT:-5000}"
CENTER_PORT="${CENTER_PORT:-5001}"
GATEWAY_PORT="${GATEWAY_PORT:-9300}"

# Mockagent instances used by S4/S5.
MOCK_AGENTS="${MOCK_AGENTS:-service-assurance-stub,fault-diagnosis-stub,livestream-stub,wireless-domain-stub,energy-saving-stub}"

# Center file-mode admin account (plaintext here; hashed into server.conf).
ORCH_ADMIN_USER="${ORCH_ADMIN_USER:-admin}"
ORCH_ADMIN_PASSWORD="${ORCH_ADMIN_PASSWORD:-Admin@12345}"

# Password for the generated sample-agent TLS private key.  It is written to
# etc/ssl/cert_pwd and read by the service, so it is configuration, not a
# secret you have to remember.  Override it if your policy requires another.
CERT_PASSWORD="${CERT_PASSWORD:-OpenAN@2026}"

# mock | real  (selects the Mock LLM cases or the three real-LLM variants)
SIT_LLM_MODE="${SIT_LLM_MODE:-mock}"

# Logs, pid files and the shared mockagent agent directory.
RUN_DIR="${RUN_DIR:-$PROJECTS_ROOT/.sit-run}"
LOG_DIR="$RUN_DIR/logs"
PID_DIR="$RUN_DIR/pids"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
log()  { printf '\033[1;34m[SIT]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[SIT]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[SIT]\033[0m %s\n' "$*" >&2; exit 1; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing command: $1 (install it first)"
}

port_busy() {
  local port="$1"
  [[ -n "$port" && "$port" != "0" ]] || return 1
  (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null || return 1
  exec 3<&- 2>/dev/null || true
  exec 3>&- 2>/dev/null || true
  return 0
}

# set_conf FILE KEY VALUE: replace KEY=... in a key=value file, append if absent.
set_conf() {
  local file="$1" key="$2" value="$3" tmp
  mkdir -p "$(dirname "$file")"
  [[ -f "$file" ]] || : >"$file"
  tmp="$(mktemp)"
  awk -v k="$key" -v v="$value" '
    { line=$0; t=tolower(line); sub(/^[ \t]+/, "", t); kk=tolower(k)
      if (!done && index(t, kk "=") == 1) { print k "=" v; done=1; next }
      print line }
    END { if (!done) print k "=" v }
  ' "$file" >"$tmp"
  mv "$tmp" "$file"
}

get_conf() {
  local file="$1" key="$2"
  [[ -f "$file" ]] || return 0
  awk -v k="$key" '
    { t=tolower($0); sub(/^[ \t]+/, "", t); kk=tolower(k)
      if (index(t, kk "=") == 1) { sub("^[^=]*=", "", t); print t; exit } }
  ' "$file"
}

ensure_venv() {
  # ensure_venv DIR REQUIREMENTS [VENV_NAME]
  local dir="$1" req="$2" venv="${3:-.venv}" stamp
  [[ -d "$dir" ]] || die "checkout not found: $dir (set PROJECTS_ROOT)"
  stamp="$dir/$venv/.sit-installed"
  if [[ ! -x "$dir/$venv/bin/python" ]]; then
    log "creating $dir/$venv"
    ( cd "$dir" && uv venv --python "$PYTHON_SPEC" "$venv" )
  fi
  if [[ ! -f "$stamp" || "$req" -nt "$stamp" ]]; then
    log "installing $req into $dir/$venv"
    ( cd "$dir" && uv pip install --python "$venv/bin/python" -r "$req" )
    : >"$stamp"
  fi
}

http_code() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$1" 2>/dev/null || echo 000
}

wait_http() {
  # wait_http NAME URL TIMEOUT  (any HTTP answer proves the listener is up)
  local name="$1" url="$2" timeout="${3:-60}" i code
  for ((i = 0; i < timeout; i++)); do
    code="$(http_code "$url")"
    if [[ "$code" != "000" ]]; then
      log "$name is up ($url -> HTTP $code)"
      return 0
    fi
    sleep 1
  done
  warn "$name did not answer $url within ${timeout}s; see $LOG_DIR/$name.log"
  return 1
}

wait_health() {
  # wait_health NAME URL TIMEOUT  (requires HTTP 2xx)
  local name="$1" url="$2" timeout="${3:-60}" i
  for ((i = 0; i < timeout; i++)); do
    if curl -fsS --max-time 2 "$url" >/dev/null 2>&1; then
      log "$name is healthy ($url)"
      return 0
    fi
    sleep 1
  done
  warn "$name is not healthy at $url after ${timeout}s; see $LOG_DIR/$name.log"
  return 1
}

wait_registry_card() {
  local name="$1" timeout="${2:-180}" i body
  for ((i = 0; i < timeout; i++)); do
    body="$(curl -s --max-time 3 "http://127.0.0.1:$REGISTRY_PORT/rest/v1/registry-center/agent-cards" 2>/dev/null || true)"
    if [[ "$body" == *"$name"* ]]; then
      log "registry card visible: $name"
      return 0
    fi
    sleep 1
  done
  warn "registry card '$name' not visible after ${timeout}s; S1/S2 may skip"
  return 1
}

start_one() {
  # start_one NAME WORKDIR PORT COMMAND...
  local name="$1" workdir="$2" port="$3"
  shift 3
  mkdir -p "$LOG_DIR" "$PID_DIR"
  if [[ -f "$PID_DIR/$name.pid" ]]; then
    local old
    old="$(cat "$PID_DIR/$name.pid" 2>/dev/null || true)"
    if [[ -n "$old" ]] && kill -0 "$old" 2>/dev/null; then
      log "$name already running (pid $old)"
      return 0
    fi
    rm -f "$PID_DIR/$name.pid"
  fi
  if port_busy "$port"; then
    die "port $port is already in use; is another $name running? (stop it or change the port)"
  fi
  log "starting $name on :$port  (log: $LOG_DIR/$name.log)"
  (
    cd "$workdir"
    nohup "$@" >"$LOG_DIR/$name.log" 2>&1 &
    echo $! >"$PID_DIR/$name.pid"
  )
  sleep 1
}

# ---------------------------------------------------------------------------
# One-time configuration
# ---------------------------------------------------------------------------
configure_registry() {
  local conf="$REGISTRY_DIR/etc/conf/server.conf"
  local example="$REGISTRY_DIR/etc/conf/server.conf.example"
  if [[ ! -f "$conf" ]]; then
    if [[ -f "$example" ]]; then
      cp "$example" "$conf"
    else
      : >"$conf"
    fi
  fi
  if [[ ! -f "$conf.sit.bak" ]]; then
    cp "$conf" "$conf.sit.bak"
  fi
  set_conf "$conf" IP 127.0.0.1
  set_conf "$conf" PORT "$REGISTRY_PORT"
  set_conf "$conf" enable_https false
  set_conf "$conf" verify_client false
  # The SIT lab stack is headerless HTTP: disable outgoing signing and incoming
  # signature checks, approval, and owner isolation (otherwise registration,
  # deregistration and card discovery fail closed without a verified identity).
  set_conf "$conf" registry.sign.enabled false
  set_conf "$conf" signature_validation_enabled false
  set_conf "$conf" agent_approval_enabled false
  set_conf "$conf" owner.isolation.enabled false
  set_conf "$conf" registry.public.base_url "http://127.0.0.1:$REGISTRY_PORT"

  local persistence="$REGISTRY_DIR/etc/conf/persistence.conf"
  if [[ ! -f "$persistence" ]]; then
    printf 'persistence.mode=file\n' >"$persistence"
  fi
  mkdir -p "$REGISTRY_DIR/data" "$REGISTRY_DIR/log"
}

center_password_hash() {
  local py="$CENTER_DIR/.venv/bin/python" hash
  hash="$("$py" - "$ORCH_ADMIN_PASSWORD" <<'PY' 2>/dev/null || true
import sys
from common.util.password_hash import FILE_HASH_PREFIX, hash_password
print(FILE_HASH_PREFIX + hash_password(sys.argv[1]))
PY
)"
  if [[ -z "$hash" ]]; then
    # Older releases used a bare SHA-256 value.
    hash="$("$py" - "$ORCH_ADMIN_PASSWORD" <<'PY'
import hashlib, sys
print(hashlib.sha256(sys.argv[1].encode()).hexdigest())
PY
)"
  fi
  printf '%s\n' "$hash"
}

configure_center() {
  local conf="$CENTER_DIR/etc/conf/server.conf"
  local example="$CENTER_DIR/etc/conf/server.conf.example"
  if [[ ! -f "$conf" ]]; then
    if [[ -f "$example" ]]; then
      cp "$example" "$conf"
    else
      : >"$conf"
    fi
  fi
  if [[ ! -f "$conf.sit.bak" ]]; then
    cp "$conf" "$conf.sit.bak"
  fi

  local models="$CENTER_DIR/etc/config/models.yaml"
  if [[ ! -f "$models" ]]; then
    mkdir -p "$(dirname "$models")"
    cat >"$models" <<EOF
models:
  chat:
    provider: openai_compatible
    model: mock
    url: http://127.0.0.1:$MOCK_LLM_PORT/v1/chat/completions
    api_key_env: LLM_CHAT_API_KEY
    timeout: 300
    verify_ssl: false
EOF
  elif grep -q 'provider.example' "$models" 2>/dev/null; then
    cp "$models" "$models.sit.bak"
    cat >"$models" <<EOF
models:
  chat:
    provider: openai_compatible
    model: mock
    url: http://127.0.0.1:$MOCK_LLM_PORT/v1/chat/completions
    api_key_env: LLM_CHAT_API_KEY
    timeout: 300
    verify_ssl: false
EOF
  else
    warn "leaving existing $models unchanged; verify the chat url/verify_ssl point at the Mock LLM"
  fi

  local env="$CENTER_DIR/.env"
  if [[ ! -f "$env" ]]; then
    if [[ -f "$CENTER_DIR/.env.example" ]]; then
      cp "$CENTER_DIR/.env.example" "$env"
    else
      : >"$env"
    fi
  fi
  if [[ ! -f "$env.sit.bak" ]]; then
    cp "$env" "$env.sit.bak"
  fi

  local hash
  hash="$(center_password_hash)"
  set_conf "$conf" ip 127.0.0.1
  set_conf "$conf" port "$CENTER_PORT"
  set_conf "$conf" enable_https false
  set_conf "$conf" verify_client false
  set_conf "$conf" client_verify_server false
  set_conf "$conf" access_password "$hash"
  set_conf "$conf" agent_registry_url "http://127.0.0.1:$REGISTRY_PORT"
  set_conf "$conf" persistence_mode file
  set_conf "$conf" deployment_mode single

  set_conf "$env" LLM_CHAT_API_KEY mock-key
  set_conf "$env" A2AT_LLM_PROVIDER openai
  set_conf "$env" A2AT_LLM_MODEL mock
  set_conf "$env" A2AT_LLM_API_KEY mock-key
  set_conf "$env" A2AT_LLM_BASE_URL "http://127.0.0.1:$MOCK_LLM_PORT/v1"
  set_conf "$env" A2AT_LANGUAGE zh-CN
  set_conf "$env" HOST_ORCHESTRATION_URL "http://127.0.0.1:$CENTER_PORT"
  set_conf "$env" HOST_ORCHESTRATION_USERNAME "$ORCH_ADMIN_USER"
  set_conf "$env" HOST_ORCHESTRATION_PASSWORD "$ORCH_ADMIN_PASSWORD"
  set_conf "$env" REGISTRY_ACCESS_TOKEN ""
  mkdir -p "$CENTER_DIR/data"

  # The sample cards are HTTPS; generate their self-signed certificate once.
  # generate_selfsign_cert.py prompts on /dev/tty for the key password; call its
  # API instead so `configure` stays non-interactive.  The password is stored in
  # etc/ssl/cert_pwd, which the service reads at start-up.
  if [[ ! -f "$CENTER_DIR/etc/ssl/server.cer" ]]; then
    if [[ -e "$CENTER_DIR/etc/ssl/server_RSA.cer" || -e "$CENTER_DIR/etc/ssl/server_key_RSA.pem" ]]; then
      warn "incomplete certificate bundle in $CENTER_DIR/etc/ssl (raw files exist but server.cer does not); remove the partial files and rerun configure"
    else
      log "generating self-signed certificate for the sample agents"
      (
        cd "$CENTER_DIR"
        .venv/bin/python - "$CERT_PASSWORD" <<'PY'
import sys
from generate_selfsign_cert import (
    _deployment_names,
    _require_new_paths,
    _write_deploy_files,
    generate_self_signed_cert,
)

cert_dir = "etc/ssl"
password = sys.argv[1]
names = ["server_RSA.cer", "server_key_RSA.pem"] + _deployment_names("serverAuth", True)
try:
    _require_new_paths([f"{cert_dir}/{name}" for name in names])
except FileExistsError as exc:
    print(f"certificate generation skipped: {exc}")
    sys.exit(2)
if not generate_self_signed_cert(cert_dir, "serverAuth", password):
    sys.exit(1)
for path in _write_deploy_files(cert_dir, password, plain_key=True, cert_usage="serverAuth"):
    print(path)
PY
      ) || warn "generate_selfsign_cert failed (exit $?); the HTTPS sample agents may not start"
    fi
  elif [[ ! -f "$CENTER_DIR/etc/ssl/server_key.pem" || ! -f "$CENTER_DIR/etc/ssl/cert_pwd" || ! -f "$CENTER_DIR/etc/ssl/trust.cer" ]]; then
    warn "server.cer exists but the TLS bundle is incomplete (need server_key.pem, cert_pwd, trust.cer); regenerate into a clean etc/ssl"
  fi
}

configure_mockagent_agents() {
  [[ -d "$DEMO_DIR/agents" ]] || return 0
  mkdir -p "$SIT_AGENTS_DIR"
  if [[ -z "$(ls -A "$SIT_AGENTS_DIR" 2>/dev/null || true)" ]]; then
    cp -r "$DEMO_DIR/agents/." "$SIT_AGENTS_DIR/"
  fi
  local stub="$INTEGRATION_ROOT/e2e/system-integration/fixtures/mockagent_agents/energy-saving-stub/agent.json"
  if [[ -f "$stub" ]]; then
    mkdir -p "$SIT_AGENTS_DIR/energy-saving-stub"
    cp "$stub" "$SIT_AGENTS_DIR/energy-saving-stub/agent.json"
  fi
}

configure_e2e_env() {
  local env="$INTEGRATION_ROOT/e2e/.env"
  if [[ ! -f "$env" ]]; then
    cp "$INTEGRATION_ROOT/e2e/.env.template" "$env"
  fi
  set_conf "$env" REGISTRY_CENTER_URL "http://127.0.0.1:$REGISTRY_PORT"
  set_conf "$env" REGISTRY_ACCESS_TOKEN ""
  set_conf "$env" REGISTRY_VERIFY_TLS false
  set_conf "$env" ORCHESTRATION_CENTER_URL "http://127.0.0.1:$CENTER_PORT"
  set_conf "$env" ORCH_ACCESS_PASSWORD "$ORCH_ADMIN_PASSWORD"
  set_conf "$env" MOCK_LLM_URL "http://127.0.0.1:$MOCK_LLM_PORT"
  set_conf "$env" SIT_LLM_MODE "$SIT_LLM_MODE"
  set_conf "$env" AGENTS_VERIFY_TLS false
  set_conf "$env" MOCKAGENT_GATEWAY_URL "http://127.0.0.1:$GATEWAY_PORT"
  set_conf "$env" EVIDENCE_DIR evidence
}

do_configure() {
  need_cmd uv
  [[ -d "$INTEGRATION_ROOT/e2e/system-integration" ]] || die "run this script from the integration-test checkout"

  log "PROJECTS_ROOT=$PROJECTS_ROOT"
  log "INTEGRATION_ROOT=$INTEGRATION_ROOT"

  ensure_venv "$INTEGRATION_ROOT/e2e/system-integration" \
    "$INTEGRATION_ROOT/e2e/system-integration/requirements.txt" .venv-mock
  ensure_venv "$INTEGRATION_ROOT" \
    "$INTEGRATION_ROOT/e2e/system-integration/requirements.txt" .venv-sit
  ensure_venv "$REGISTRY_DIR" "$REGISTRY_DIR/requirements.txt"
  ensure_venv "$CENTER_DIR" "$CENTER_DIR/requirements.txt"

  log "configuring registry-center (HTTP lab profile, signing/approval/ownership off)"
  configure_registry
  log "configuring orchestration-center (HTTP, file mode, Mock LLM)"
  configure_center
  log "configuring e2e/.env"
  configure_e2e_env
  configure_mockagent_agents

  log "configuration complete"
  log "files changed:"
  printf '  %s\n' \
    "$REGISTRY_DIR/etc/conf/server.conf" \
    "$REGISTRY_DIR/etc/conf/persistence.conf" \
    "$CENTER_DIR/etc/conf/server.conf" \
    "$CENTER_DIR/etc/config/models.yaml" \
    "$CENTER_DIR/.env" \
    "$INTEGRATION_ROOT/e2e/.env"
  warn "backups: *.sit.bak next to the files this script rewrote"
}

# ---------------------------------------------------------------------------
# Start / stop / status
# ---------------------------------------------------------------------------
do_start() {
  need_cmd uv
  need_cmd curl
  [[ -d "$REGISTRY_DIR" ]] || die "REGISTRY_DIR not found: $REGISTRY_DIR (set PROJECTS_ROOT)"
  [[ -d "$CENTER_DIR" ]] || die "CENTER_DIR not found: $CENTER_DIR (set PROJECTS_ROOT)"
  [[ -f "$INTEGRATION_ROOT/e2e/.env" ]] || die "e2e/.env missing; run: $0 configure"
  [[ -f "$REGISTRY_DIR/etc/conf/server.conf" ]] || die "registry server.conf missing; run: $0 configure"
  [[ -f "$CENTER_DIR/etc/conf/server.conf" ]] || die "center server.conf missing; run: $0 configure"
  [[ -f "$CENTER_DIR/.env" ]] || die "center .env missing; run: $0 configure"

  # 1. Mock LLM (components read their LLM config at start-up)
  ensure_venv "$INTEGRATION_ROOT/e2e/system-integration" \
    "$INTEGRATION_ROOT/e2e/system-integration/requirements.txt" .venv-mock
  start_one mock-llm "$INTEGRATION_ROOT/e2e/system-integration" "$MOCK_LLM_PORT" \
    .venv-mock/bin/python -m utils.mock_llm --host "$MOCK_LLM_HOST" --port "$MOCK_LLM_PORT"
  wait_health mock-llm "http://$MOCK_LLM_HOST:$MOCK_LLM_PORT/_control/health" 30 \
    || die "Mock LLM failed to start; see $LOG_DIR/mock-llm.log"

  # 2. Registry Center
  ensure_venv "$REGISTRY_DIR" "$REGISTRY_DIR/requirements.txt"
  start_one registry "$REGISTRY_DIR" "$REGISTRY_PORT" .venv/bin/python -m agent_registry.start
  wait_http registry "http://127.0.0.1:$REGISTRY_PORT/rest/v1/registry-center/agent-cards" 90 \
    || die "registry-center failed to start; see $LOG_DIR/registry.log"

  # 3. Orchestration Center backend
  ensure_venv "$CENTER_DIR" "$CENTER_DIR/requirements.txt"
  start_one center "$CENTER_DIR" "$CENTER_PORT" .venv/bin/python -m orchestrate.start
  wait_http center "http://127.0.0.1:$CENTER_PORT/" 120 \
    || die "orchestration-center backend failed to start; see $LOG_DIR/center.log"

  # 4. Sample Host Agent + SPN workers (started from the center checkout)
  start_one samples "$CENTER_DIR" 0 .venv/bin/python -m samples.start_agents_server
  wait_registry_card "Host Agent" 180 || true

  # 5. mockagent gateway + card registration (S4/S5)
  if [[ -d "$DEMO_DIR" ]]; then
    ( cd "$DEMO_DIR" && uv sync ) || warn "uv sync failed in $DEMO_DIR"
    configure_mockagent_agents
    start_one mockagent "$DEMO_DIR" "$GATEWAY_PORT" \
      env MOCK_AGENT_AGENTS_DIR="$SIT_AGENTS_DIR" \
          MOCK_AGENT_REGISTRY_URL="http://127.0.0.1:$REGISTRY_PORT" \
          MOCK_AGENT_LLM_API_KEY="mock-key" \
      uv run python -m mockagent_engine.gateway --port "$GATEWAY_PORT" --agents "$MOCK_AGENTS"
    wait_health mockagent "http://127.0.0.1:$GATEWAY_PORT/health" 120 || true
    ( cd "$DEMO_DIR" && env MOCK_AGENT_AGENTS_DIR="$SIT_AGENTS_DIR" \
        uv run python tools/register_mockagents.py \
          --registry-url "http://127.0.0.1:$REGISTRY_PORT" --agents-dir "$SIT_AGENTS_DIR" ) \
      || warn "register_mockagents.py failed; S4/S5 may skip"
  else
    warn "openan-demo not found at $DEMO_DIR; S4/S5 will skip"
  fi

  cat <<EOF

Stack is up.  Logs:   $LOG_DIR
                  status: ./start_sit_stack.sh status
                  tests:  ./start_sit_stack.sh test smoke
                          ./start_sit_stack.sh test full
                          ./start_sit_stack.sh test all
                          ./start_sit_stack.sh test collect

  Stop:           ./start_sit_stack.sh stop
EOF
}

do_stop() {
  local names=(mockagent samples center registry mock-llm)
  local name pidfile pid i
  for name in "${names[@]}"; do
    pidfile="$PID_DIR/$name.pid"
    [[ -f "$pidfile" ]] || continue
    pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      log "stopping $name (pid $pid)"
      pkill -TERM -P "$pid" 2>/dev/null || true
      kill -TERM "$pid" 2>/dev/null || true
      for ((i = 0; i < 10; i++)); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
      done
      if kill -0 "$pid" 2>/dev/null; then
        pkill -KILL -P "$pid" 2>/dev/null || true
        kill -KILL "$pid" 2>/dev/null || true
      fi
    fi
    rm -f "$pidfile"
  done
  log "stopped"
}

do_status() {
  local name pidfile pid
  printf '%-12s %-8s %s\n' "SERVICE" "PORT" "STATE"
  for name in mock-llm registry center samples mockagent; do
    case "$name" in
      mock-llm) port="$MOCK_LLM_PORT" ;;
      registry) port="$REGISTRY_PORT" ;;
      center) port="$CENTER_PORT" ;;
      samples) port=8904 ;;
      mockagent) port="$GATEWAY_PORT" ;;
    esac
    pidfile="$PID_DIR/$name.pid"
    pid=""
    [[ -f "$pidfile" ]] && pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      printf '%-12s %-8s %s\n' "$name" "$port" "running (pid $pid)"
    else
      printf '%-12s %-8s %s\n' "$name" "$port" "stopped"
    fi
  done
}

do_test() {
  local target="${1:-smoke}"
  [[ -x "$INTEGRATION_ROOT/.venv-sit/bin/python" ]] \
    || die "test venv missing; run: $0 configure"
  if [[ ! -f "$INTEGRATION_ROOT/e2e/.env" ]]; then
    die "e2e/.env missing; run: $0 configure"
  fi
  cd "$INTEGRATION_ROOT/e2e"
  case "$target" in
    smoke)   exec ../.venv-sit/bin/python -m pytest system-integration/ -m smoke -v ;;
    full)    exec ../.venv-sit/bin/python -m pytest system-integration/ -m "not slow" -v ;;
    all)     exec ../.venv-sit/bin/python -m pytest system-integration/ -v ;;
    collect) exec ../.venv-sit/bin/python -m pytest system-integration/ --collect-only -q ;;
    *) die "unknown test target: $target (smoke|full|all|collect)" ;;
  esac
}

usage() {
  cat <<EOF
Usage: $(basename "$0") <command> [args]

Commands:
  configure           create venvs, write stack/e2e config, prepare mockagent agents
  start               start Mock LLM, registry, center, samples, mockagent
  stop                stop everything recorded in $PID_DIR
  status              show process state
  logs                tail all service logs
  test [target]       run the SIT suite from e2e/: smoke (default), full, all, collect

PROJECTS_ROOT is detected when it is unset: the parent directory of this
repository, then \$HOME, then \$HOME/openan - the first one that holds the
sibling checkouts.  Set it yourself only when they live elsewhere:
  export PROJECTS_ROOT="\$HOME/openan"
  ./start_sit_stack.sh configure
  ./start_sit_stack.sh start
  ./start_sit_stack.sh test smoke
EOF
}

# ---------------------------------------------------------------------------
main() {
  local cmd="${1:-start}"
  shift || true
  case "$cmd" in
    configure|setup) do_configure ;;
    start)           do_start ;;
    stop)            do_stop ;;
    status)          do_status ;;
    logs)            mkdir -p "$LOG_DIR"; tail -n 50 -F "$LOG_DIR"/*.log ;;
    test)            do_test "${1:-smoke}" ;;
    -h|--help|help)  usage ;;
    *)               usage; exit 2 ;;
  esac
}

main "$@"