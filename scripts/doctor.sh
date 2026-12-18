#!/usr/bin/env bash

make_cmd=$1
python_cmd=$2
python_arg=
if [[ $python_cmd != python3.13 ]]; then
    printf -v python_arg ' %q' "PYTHON=$python_cmd"
fi
platform=$(uname -s)
arch=$(uname -m)
failures=0
warnings=0
first_failure=

if [[ -t 1 && ! ${NO_COLOR+x} && ${TERM:-dumb} != dumb ]]; then
    ok='✓' warn='!' fail='✗' skip='-'
else
    ok=OK warn=WARN fail=FAIL skip=SKIP
fi

report() {
    local status=$1 label=$2 next=${3:-}
    case "$status" in
        FAIL)
            ((failures += 1))
            first_failure=${first_failure:-$next}
            status=$fail
            ;;
        WARN)
            ((warnings += 1))
            status=$warn
            ;;
        OK) status=$ok ;;
        SKIP) status=$skip ;;
    esac
    printf '[%s] %s' "$status" "$label"
    if [[ -n $next ]]; then printf ' - %s' "$next"; fi
    printf '\n'
}

check() {
    local severity=$1 label=$2 fix=$3
    shift 3
    if "$@" >/dev/null 2>&1; then
        report OK "$label"
    else
        report "$severity" "$label" "$fix"
    fi
}

make_check() { "$make_cmd" -s --no-print-directory "PYTHON=$python_cmd" "$1"; }

data_ready() {
    local path
    [[ -d input && -d output && -d data/voices && -f .ignorelist.json ]] || return 1
    for path in input output dictionaries .ignorelist.json; do
        [[ "server/$path" -ef "$path" ]] || return 1
    done
}

voices_writable() {
    [[ -z $(find "$voices_dir" -exec sh -c 'for path; do [ -w "$path" ] || { echo "$path"; exit; }; done' sh {} + 2>/dev/null) ]]
}

legacy_imported() {
    [[ -f $voices_dir/voices.json && ! $legacy_dataset -nt $voices_dir/voices.json ]]
}

archives_ready() {
    [[ $(head -c 2 dictionaries/unidic-3.10.zip) == PK &&
       $(head -c 2 dictionaries/jmdict_english.zip) == PK ]]
}

port_status() {
    local port=$1 listeners
    if command -v ss >/dev/null 2>&1 &&
        listeners=$(ss -H -ltn "sport = :$port" 2>/dev/null); then
        [[ -n $listeners ]]
    elif command -v lsof >/dev/null 2>&1; then
        lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
    else
        return 2
    fi
}

app_port() {
    port_status "$2"
    case $? in
        0) report WARN "$1 (:$2) is in use" "If not already running the app, inspect with ${port_command}$2 or run make stop for a detached stack." ;;
        1) report OK "$1 (:$2) is free" ;;
        2) report SKIP "$1 (:$2): no listener tool" "Run $install lsof to check ports." ;;
    esac
}

sidecar_port() {
    port_status "$2"
    case $? in
        0) report OK "$1: listener on :$2" ;;
        1) report WARN "$1: not listening on :$2" "If needed, run make $3$python_arg." ;;
        2) report SKIP "$1 (:$2): no listener tool" "Run $install lsof to check ports." ;;
    esac
}

if [[ $platform == Darwin ]]; then
    install='brew install'
    docker_start='Run open -a Docker if using Docker Desktop.'
else
    install='sudo apt install'
    docker_start='Start Docker (Docker Engine: sudo systemctl start docker).'
fi
port_command="lsof -nP -iTCP:"
if command -v ss >/dev/null 2>&1; then port_command="ss -ltn sport = :"; fi

printf 'Tooling\n'
check FAIL 'Git' "Run $install git." git --version
check FAIL 'Git LFS' "Run $install git-lfs, then git lfs install." git lfs version
if ! command -v direnv >/dev/null 2>&1; then
    report WARN 'direnv (optional) is not installed' "Run $install direnv, enable the shell hook, then run direnv allow."
elif ! direnv status 2>/dev/null | grep -Eq '^Found RC allowed (true|0)$'; then
    report WARN 'direnv (optional) has not approved .envrc' 'Run direnv allow from the checkout.'
elif [[ ${DIRENV_DIR:-} != "-$PWD" ]]; then
    report WARN 'direnv (optional) has not loaded .envrc' 'Add eval "$(direnv hook bash)" (or use zsh) to your shell startup file, then open a new shell.'
else
    report OK 'direnv hook and .envrc'
fi
check FAIL 'Python 3.13' 'Install Python 3.13 (macOS: brew install python@3.13) or run make doctor PYTHON=/path/to/python3.13.' make_check check-python
check FAIL 'Node.js 24+ and npm' 'Run nvm install 24 (or brew install node@24 and add it to PATH), then make doctor.' make_check check-node
check FAIL 'FFmpeg' "Run $install ffmpeg." command -v ffmpeg

docker_ready=false
compose_version=$(docker compose version --short 2>/dev/null)
if ! command -v docker >/dev/null 2>&1; then
    report FAIL 'Docker CLI is missing' 'Install Docker Engine or Docker Desktop, start it, then run make doctor.'
elif [[ ! $compose_version =~ ^v?([0-9]+)\.([0-9]+) ]] ||
    (( BASH_REMATCH[1] < 2 || (BASH_REMATCH[1] == 2 && BASH_REMATCH[2] < 24) )); then
    report FAIL 'Docker Compose 2.24+ is required' 'Update the Docker Compose plugin or Docker Desktop, then run docker compose version.'
elif ! docker info >/dev/null 2>&1; then
    report FAIL 'Docker daemon is not reachable' "$docker_start"
else
    docker_ready=true
    report OK "Docker and Compose ($compose_version)"
fi

printf '\nProject\n'
check FAIL 'Git LFS dictionaries' 'Run git lfs install && git lfs pull.' archives_ready
check FAIL 'Shared data directories and server links' "Run make server/prepare$python_arg. If it reports conflicting media directories, follow its instructions." data_ready
voices_dir=${TTS_VOICES_DIR:-data/voices}
legacy_dataset=my_dataset/train.jsonl
if [[ -d $voices_dir ]]; then
    check WARN "Voice profiles in $voices_dir are writable by $(id -un)" "Run sudo chown -R $(id -u):$(id -g) $voices_dir (a container may have written it as root)." voices_writable
fi
if [[ -f $legacy_dataset ]]; then
    check WARN "Legacy $legacy_dataset is imported into $voices_dir" "Run make voices/import$python_arg (it never changes my_dataset/)." legacy_imported
fi
check FAIL 'Server venv is current with requirements.txt' "Run make server/setup$python_arg." make_check server/ready
check FAIL 'Client dependencies are current with the lockfile' 'Run make client/setup.' make_check client/ready
check WARN '.env is present (optional)' 'Run cp -n .env.example .env if you need overrides; otherwise use the defaults.' test -f .env

printf '\nServices\n'
if ! "$docker_ready"; then
    report SKIP 'MongoDB: Docker is not ready' 'Fix Docker above, then run make infra/up.'
elif ! mongo_id=$(docker compose ps -q mongodb 2>/dev/null); then
    report FAIL 'MongoDB: Compose status unavailable' 'Run docker compose ps mongodb to see the error.'
elif [[ -z $mongo_id ]]; then
    report WARN 'MongoDB is not running' "Run make infra/up to start MongoDB, or make dev$python_arg for the stack."
elif [[ $(docker inspect --format '{{.State.Health.Status}}' "$mongo_id" 2>/dev/null) == healthy ]]; then
    report OK 'MongoDB is running and healthy'
else
    report WARN 'MongoDB is not healthy yet' 'Run docker compose logs mongodb, then make infra/up.'
fi
app_port 'API port' 8000
app_port 'Vite port' 5173

printf '\nMac-native (optional MLX sidecars)\n'
if [[ $platform == Darwin && $arch == arm64 ]]; then
    report OK 'Apple Silicon macOS (arm64 shell)'
    check WARN 'MLX venv is current with requirements-mlx.txt' "Run make sidecar/setup$python_arg." make_check sidecar/ready
    sidecar_port 'MLX chat' 8080 sidecar/run
    sidecar_port 'MLX audio' 8081 tts-sidecar/run
elif [[ $platform == Darwin && $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]]; then
    report WARN 'Apple Silicon detected; shell is not arm64' "Run arch -arm64 zsh, then make doctor$python_arg."
else
    report SKIP 'Apple Silicon MLX venv and sidecars: N/A on this platform'
fi

issues=$((failures + warnings))
issue_label=issues
if (( issues == 1 )); then issue_label=issue; fi
printf '\n%d %s found (%d required, %d advisory).\n' "$issues" "$issue_label" "$failures" "$warnings"
if (( failures )); then
    printf 'Next: %s Then rerun make doctor%s.\n' "$first_failure" "$python_arg"
    exit 1
fi
if (( warnings )); then
    printf 'Next: make dev%s when ready; review the advisory steps above.\n' "$python_arg"
else
    printf 'Next: make dev%s (or keep using your running stack).\n' "$python_arg"
fi
