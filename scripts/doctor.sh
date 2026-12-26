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
        0) report WARN "$1 (:$2) is in use" "If not already running the app, inspect with ${port_command}$2. Stop a detached stack with make stop, or the Docker stack with make docker/stop." ;;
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

openrouter_key_present() {
    [[ -n ${OPENROUTER_API_KEY:-} ]] && return 0
    [[ -r .env ]] || return 1
    awk '
        sub(/^[[:space:]]*(export[[:space:]]+)?OPENROUTER_API_KEY[[:space:]]*=[[:space:]]*/, "") {
            sub(/[[:space:]]+#.*/, "")
            sub(/[[:space:]]+$/, "")
            present = ($0 != "" && $0 !~ /^#|^""$|^\047\047$/)
        }
        END { exit !present }
    ' .env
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

printf 'Core prerequisites (both launch modes)\n'
printf 'Docker Compose runs MongoDB for both modes; Git LFS supplies the word dictionaries.\n'
check FAIL 'Git' "Run $install git." git --version
check FAIL 'Git LFS' "Run $install git-lfs, then git lfs install." git lfs version
check FAIL 'Git LFS dictionaries' 'Run git lfs install && git lfs pull.' archives_ready

compose_ready=false
if ! command -v docker >/dev/null 2>&1; then
    report FAIL 'Docker CLI is missing' 'Install Docker Engine or Docker Desktop and start it.'
elif ! compose_version=$(docker compose version --short 2>/dev/null) ||
    [[ ! $compose_version =~ ^v?([0-9]+)\.([0-9]+) ]] ||
    (( BASH_REMATCH[1] < 2 || (BASH_REMATCH[1] == 2 && BASH_REMATCH[2] < 24) )); then
    report FAIL 'Docker Compose 2.24+ is required' 'Update the Docker Compose plugin or Docker Desktop, then run docker compose version.'
elif ! docker info >/dev/null 2>&1; then
    report FAIL 'Docker daemon is not reachable' "$docker_start"
else
    report OK "Docker and Compose ($compose_version)"
    if mongo_id=$(docker compose ps -q mongodb 2>/dev/null); then
        compose_ready=true
    else
        report FAIL 'Compose project status unavailable' 'Run docker compose ps mongodb to see the error.'
    fi
fi
core_failures=$failures

printf '\nDocker mode (make docker/run)\n'
printf 'Runs the bundled UI, API, and MongoDB. Python, Node.js, and FFmpeg are bundled; no local installs are needed.\n'

printf '\nLocal dev mode (make dev)\n'
printf 'Runs the API and Vite on your host for hot reload, with MongoDB in Docker.\n'
check FAIL 'Python 3.13 (API)' 'Install Python 3.13 (macOS: brew install python@3.13) or run make doctor PYTHON=/path/to/python3.13.' make_check _check-python
check FAIL 'Node.js 24+ and npm (Vite)' 'Run nvm install 24 (or brew install node@24 and add it to PATH).' make_check _check-node
check FAIL 'FFmpeg (media processing)' "Run $install ffmpeg." make_check _check-tools
check FAIL 'Shared data directories and server links' "Run make setup$python_arg. If it reports conflicting media directories, follow its instructions." data_ready
check FAIL 'Server venv is current with requirements.txt' "Run make server/setup$python_arg." make_check _server/ready
check FAIL 'Client dependencies are current with the lockfile' 'Run make client/setup.' make_check _client/ready
if ! "$compose_ready"; then
    report SKIP 'MongoDB: Compose is not ready' 'Fix Docker or Compose above.'
elif [[ -z $mongo_id ]]; then
    report WARN 'MongoDB is not running' 'Both launch commands start it; run make infra/up for MongoDB only.'
elif [[ $(docker inspect --format '{{.State.Health.Status}}' "$mongo_id" 2>/dev/null) == healthy ]]; then
    report OK 'MongoDB is running and healthy'
else
    report WARN 'MongoDB is not healthy yet' 'Run docker compose logs mongodb, then make infra/up.'
fi
app_port 'API port' 8000
app_port 'Vite port' 5173

printf '\nLLM chat (optional)\n'
printf 'Word frequency only: LLM_PROVIDER=none is the default when no provider is configured.\n'
printf 'To enable chat, set LLM_PROVIDER in .env or pass it to make dev or make docker/run.\n'
if openrouter_key_present; then
    report OK 'OpenRouter (LLM_PROVIDER=openrouter): API key is set' 'Set OPENROUTER_MODEL to an available model for hosted chat.'
else
    report WARN 'OpenRouter (LLM_PROVIDER=openrouter): API key is not set' 'Put OPENROUTER_API_KEY in .env and set OPENROUTER_MODEL to an available model for hosted chat.'
fi
printf 'Ollama (LLM_PROVIDER=ollama): start Ollama locally and run ollama pull qwen3:8b, or set OLLAMA_MODEL to a model you have.\n'
port_status 11434
case $? in
    0) report OK 'Ollama: listener on the default port :11434' 'Check that the model you want is installed with ollama list.' ;;
    1) report WARN 'Ollama: no listener on the default port :11434' 'Start the local Ollama app or run ollama serve; for a different server, see README.' ;;
    2) report SKIP 'Ollama: no listener tool' "Run $install lsof to check ports." ;;
esac
printf 'MLX (LLM_PROVIDER=mlx): run make sidecar/setup%s and make sidecar/run%s on Apple Silicon macOS.\n' "$python_arg" "$python_arg"
if [[ $platform == Darwin && $arch == arm64 ]]; then
    report OK 'Apple Silicon macOS (arm64 shell)'
    check WARN 'MLX venv is current with requirements-mlx.txt' "Run make sidecar/setup$python_arg." make_check _sidecar/ready
    sidecar_port 'MLX chat' 8080 sidecar/run
elif [[ $platform == Darwin && $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]]; then
    report WARN 'Apple Silicon detected; shell is not arm64' "Run arch -arm64 zsh, then make doctor$python_arg."
else
    report SKIP 'Apple Silicon MLX chat is not available on this platform'
fi

printf '\nTTS voice cloning (optional)\n'
printf 'Requires an app launch with any provider other than none and the MLX audio sidecar on Apple Silicon macOS.\n'
printf 'Run make sidecar/setup%s for the shared MLX venv, then make tts-sidecar/run%s on :8081.\n' "$python_arg" "$python_arg"
if [[ $platform == Darwin && $arch == arm64 ]]; then
    sidecar_port 'MLX audio' 8081 tts-sidecar/run
else
    report SKIP 'Apple Silicon MLX audio is not available in this shell'
fi
voices_dir=${TTS_VOICES_DIR:-data/voices}
legacy_dataset=my_dataset/train.jsonl
if [[ -d $voices_dir ]]; then
    check WARN "Voice profiles in $voices_dir are writable by $(id -un)" "Saving or importing voices needs write access; run sudo chown -R $(id -u):$(id -g) $voices_dir (a container may have written it as root)." voices_writable
fi
if [[ -f $legacy_dataset ]]; then
    check WARN "Legacy $legacy_dataset is imported into $voices_dir" "To clone these voices, run make voices/import$python_arg (it never changes my_dataset/)." legacy_imported
fi

printf '\nDeveloper conveniences (optional)\n'
if ! command -v direnv >/dev/null 2>&1; then
    report WARN 'direnv (optional) is not installed' "Run $install direnv, enable the shell hook, then run direnv allow to load .env and activate the project venv."
elif ! direnv status 2>/dev/null | grep -Eq '^Found RC allowed (true|0)$'; then
    report WARN 'direnv (optional) has not approved .envrc' 'Run direnv allow to load .env and activate the project venv.'
elif [[ ${DIRENV_DIR:-} != "-$PWD" ]]; then
    report WARN 'direnv (optional) has not loaded .envrc' 'Add eval "$(direnv hook bash)" (or use zsh) to your shell startup file, then open a new shell.'
else
    report OK 'direnv hook and .envrc'
fi
check WARN '.env is present (optional)' 'Run cp -n .env.example .env if you need overrides; otherwise use the defaults.' test -f .env

printf '\nSummary (%d required failures, %d advisories)\n' "$failures" "$warnings"
if (( core_failures )); then
    printf '[%s] Docker mode: blocked. Fix the core prerequisites above.\n' "$fail"
else
    printf '[%s] Docker mode: ready. Run make docker/run.\n' "$ok"
fi
if (( failures )); then
    printf '[%s] Local dev mode: blocked. Fix the required checks above, then rerun make doctor%s.\n' "$fail" "$python_arg"
    exit 1
fi
printf '[%s] Local dev mode: ready. Run make dev%s.\n' "$ok" "$python_arg"
