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
        last_check_passed=true
        report OK "$label"
    else
        last_check_passed=false
        report "$severity" "$label" "$fix"
    fi
}

make_check() { "$make_cmd" -s --no-print-directory "PYTHON=$python_cmd" "$1"; }

python_or_current_venv_ready() {
    make_check _check-python || make_check _server/ready
}

data_missing=()
data_ready() {
    local path
    data_missing=()
    for path in server/input server/output data/voices; do
        [[ -d $path ]] || data_missing+=("$path/")
    done
    [[ -f server/.ignorelist.json ]] || data_missing+=("server/.ignorelist.json")
    ((${#data_missing[@]} == 0))
}

print_data_details() {
    local path
    for path in "${data_missing[@]}"; do
        printf '    missing canonical path: %s\n' "$path"
    done
}

voices_writable() {
    [[ -z $(find "$voices_dir" -exec sh -c 'for path; do [ -w "$path" ] || { echo "$path"; exit; }; done' sh {} + 2>/dev/null) ]]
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
        0) report WARN "$1 (:$2) is in use" "Inspect project processes with make processes. Stop them with make processes/stop, a detached stack with make stop, or the Docker stack with make docker/stop." ;;
        1) report OK "$1 (:$2) is free" ;;
        2) report SKIP "$1 (:$2): no listener tool" "Run $install lsof to check ports." ;;
    esac
}

sidecar_port() {
    sidecar_port_passed=false
    port_status "$2"
    case $? in
        0)
            sidecar_port_passed=true
            report OK "$1: listener on :$2"
            ;;
        1) report WARN "$1: not listening on :$2" "If needed, run make $3$python_arg." ;;
        2) report SKIP "$1 (:$2): no listener tool" "Run $install lsof to check ports." ;;
    esac
}

env_file_value() {
    local name=$1 line value=
    if [[ -n ${!name:-} ]]; then
        printf '%s' "${!name}"
        return
    fi
    [[ -r .env ]] || return 0
    while IFS= read -r line || [[ -n $line ]]; do
        if [[ $line =~ ^[[:space:]]*(export[[:space:]]+)?${name}[[:space:]]*= ]]; then
            value=${line#*=}
            value=${value%%#*}
            value=${value%"${value##*[![:space:]]}"}
            value=${value#"${value%%[![:space:]]*}"}
            value=${value%\"}
            value=${value#\"}
            value=${value%\'}
            value=${value#\'}
        fi
    done < .env
    printf '%s' "$value"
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

feature() {
    printf '    [%s] %s: %s\n' "$1" "$2" "$3"
}

probe_service() {
    local url_var=$1 port=$2 hint=$3
    if [[ $mode == docker ]]; then url_var=DOCKER_$url_var; fi
    if [[ -n $(env_file_value "$url_var") ]]; then
        state=$warn detail="not checked; $url_var points to a configured server"
        return
    fi
    probe_listener "$port" "$hint"
}

probe_listener() {
    local port=$1 hint=$2
    port_status "$port"
    case $? in
        0)
            if [[ $mode == docker && $platform == Linux ]]; then
                state=$warn detail="listening on :$port, but container access is not checked; it must listen beyond 127.0.0.1"
            else
                state=$ok detail="listening on :$port"
            fi
            ;;
        1) state=$warn detail=$hint ;;
        2) state=$warn detail="not checked; no tool to inspect :$port" ;;
    esac
}

sidecar_override() {
    local url_var=$1 port=$2 mode=$3 url host
    if [[ $mode == docker ]]; then
        url_var=DOCKER_$url_var
        host=host.docker.internal
    else
        host=localhost
    fi
    url=$(env_file_value "$url_var")
    url=${url%/}
    [[ -n $url && $url != "http://$host:$port/v1" ]] || return 1
    [[ $mode != local || $url != "http://127.0.0.1:$port/v1" ]] || return 1
    printf '%s\n' "$url_var"
}

report_sidecar_overrides() {
    local label=$1 local_override=$2 docker_override=$3
    if [[ -n $local_override ]]; then
        report WARN "$label: configured endpoint for local API ($local_override)" 'Endpoint not checked.'
    fi
    if [[ -n $docker_override ]]; then
        report WARN "$label: configured endpoint for Docker ($docker_override)" 'Endpoint not checked.'
    fi
}

probe_sidecar() {
    local url_var=$1 port=$2 target=$3 hint override
    if override=$(sidecar_override "$url_var" "$port" "$mode"); then
        state=$warn detail="not checked; $override points to a configured server"
        return
    fi
    if [[ $mlx_platform_ok != true ]]; then
        state=$skip detail='the MLX sidecar needs an arm64 shell on Apple Silicon macOS'
        return
    fi
    hint="run make $target$python_arg"
    if [[ $mlx_venv_ok != true ]]; then
        hint="run make sidecar/setup$python_arg, then make $target$python_arg"
    fi
    probe_listener "$port" "$hint"
}

model_feature() {
    local label=$1 provider=$2
    if [[ $state != "$skip" ]]; then
        if [[ $mode_ready != true ]]; then
            state=$fail detail='blocked with this launch mode'
        elif [[ $provider == any && $selected_provider == none ]]; then
            if [[ $state == "$ok" ]]; then
                state=$skip detail='available; set LLM_PROVIDER to enable it'
            else
                detail+='; also set LLM_PROVIDER'
            fi
        elif [[ $state == "$ok" && $provider != any && $selected_provider != "$provider" ]]; then
            state=$skip detail="available; set LLM_PROVIDER=$provider to use it"
        fi
    fi
    feature "$state" "$label" "$detail"
}

summarize_features() {
    local mode=$1 mode_ready=$2 state detail
    if [[ $mode_ready != true ]]; then
        feature "$fail" 'Word-frequency mining' 'blocked with this launch mode'
    elif [[ -n $startup_blocker ]]; then
        feature "$fail" 'Word-frequency mining' "$startup_blocker"
    else
        feature "$ok" 'Word-frequency mining' 'ready'
    fi

    probe_service ANKI_SERVER_URL 8765 'open Anki with AnkiConnect installed'
    if [[ $mode_ready != true ]]; then
        state=$fail detail='blocked with this launch mode'
    fi
    feature "$state" 'Anki cards' "$detail"

    if [[ $openrouter_key_ok == true ]]; then
        state=$ok detail='API key is set'
    else
        state=$warn detail='set OPENROUTER_API_KEY in .env'
    fi
    model_feature 'OpenRouter chat' openrouter
    probe_service OLLAMA_SERVER_URL 11434 'start Ollama (ollama serve)'
    model_feature 'Ollama chat' ollama
    probe_sidecar LLM_SERVER_URL 8080 sidecar/run
    model_feature 'MLX chat' mlx
    probe_sidecar TTS_SERVER_URL 8081 tts-sidecar/run
    model_feature 'TTS voice generation and cloning' any
}

if [[ $platform == Darwin ]]; then
    install='brew install'
    docker_start='Run open -a Docker if using Docker Desktop.'
else
    install='sudo apt install'
    docker_start='Start Docker (Docker Engine: sudo systemctl start docker).'
fi
printf 'Core prerequisites (both launch modes)\n'
printf 'Docker Compose runs MongoDB for both modes; Git LFS supplies the word dictionaries.\n'
check FAIL 'Git' "Run $install git." git --version
git_ok=$last_check_passed
check FAIL 'Git LFS' "Run $install git-lfs, then git lfs install." git lfs version
git_lfs_ok=$last_check_passed
check FAIL 'Git LFS dictionaries' 'Run git lfs install && git lfs pull.' archives_ready
dictionaries_ok=$last_check_passed

compose_ready=false
docker_action=
if ! command -v docker >/dev/null 2>&1; then
    docker_action='Install Docker Engine or Docker Desktop and start it.'
    report FAIL 'Docker CLI is missing' "$docker_action"
elif ! compose_version=$(docker compose version --short 2>/dev/null) ||
    [[ ! $compose_version =~ ^v?([0-9]+)\.([0-9]+) ]] ||
    (( BASH_REMATCH[1] < 2 || (BASH_REMATCH[1] == 2 && BASH_REMATCH[2] < 24) )); then
    docker_action='Update the Docker Compose plugin or Docker Desktop, then run docker compose version.'
    report FAIL 'Docker Compose 2.24+ is required' "$docker_action"
elif ! docker info >/dev/null 2>&1; then
    docker_action=$docker_start
    report FAIL 'Docker daemon is not reachable' "$docker_action"
else
    report OK "Docker and Compose ($compose_version)"
    if mongo_id=$(docker compose ps -q mongodb 2>/dev/null); then
        compose_ready=true
    else
        docker_action='Run docker compose ps mongodb to see the Compose project error.'
        report FAIL 'Compose project status unavailable' "$docker_action"
    fi
fi
core_failures=$failures

printf '\nDocker mode (make docker/run)\n'
printf 'Runs the bundled UI, API, and MongoDB. Python, Node.js, and FFmpeg are bundled; no local installs are needed.\n'

printf '\nLocal dev mode (make dev)\n'
printf 'Runs the API and Vite on your host for hot reload, with MongoDB in Docker.\n'
check FAIL 'Python 3.13 (API)' 'Install Python 3.13 (macOS: brew install python@3.13) or run make doctor PYTHON=/path/to/python3.13. Not needed while the server venv is already current.' python_or_current_venv_ready
python_ok=$last_check_passed
check FAIL 'Node.js 24+ and npm (Vite)' 'Run nvm install 24 (or brew install node@24 and add it to PATH).' make_check _check-node
node_ok=$last_check_passed
check FAIL 'FFmpeg (media processing)' "Run $install ffmpeg." make_check _check-tools
ffmpeg_ok=$last_check_passed
if data_ready; then
    data_ok=true
    report OK 'Canonical shared data paths'
else
    data_ok=false
    report FAIL 'Canonical shared data paths' "Run make setup$python_arg. It creates missing root data paths and never moves or overwrites existing files."
    print_data_details
fi
check FAIL 'Server venv is current with requirements.txt' "Run make server/setup$python_arg." make_check _server/ready
server_deps_ok=$last_check_passed
check FAIL 'Client dependencies are current with the lockfile' 'Run make client/setup.' make_check _client/ready
client_deps_ok=$last_check_passed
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
    openrouter_key_ok=true
    report OK 'OpenRouter (LLM_PROVIDER=openrouter): API key is set' 'Set OPENROUTER_MODEL to an available model for hosted chat.'
else
    openrouter_key_ok=false
    report WARN 'OpenRouter (LLM_PROVIDER=openrouter): API key is not set' 'Put OPENROUTER_API_KEY in .env and set OPENROUTER_MODEL to an available model for hosted chat.'
fi
printf 'Ollama (LLM_PROVIDER=ollama): start Ollama locally and run ollama pull qwen3:8b, or set OLLAMA_MODEL to a model you have.\n'
port_status 11434
ollama_port_status=$?
case $ollama_port_status in
    0) report OK 'Ollama: listener on the default port :11434' 'Check that the model you want is installed with ollama list.' ;;
    1) report WARN 'Ollama: no listener on the default port :11434' 'Start the local Ollama app or run ollama serve; for a different server, see README.' ;;
    2) report SKIP 'Ollama: no listener tool' "Run $install lsof to check ports." ;;
esac
mlx_platform_ok=false
mlx_venv_ok=false
mlx_chat_listening=false
local_chat_override=$(sidecar_override LLM_SERVER_URL 8080 local)
docker_chat_override=$(sidecar_override LLM_SERVER_URL 8080 docker)
local_audio_override=$(sidecar_override TTS_SERVER_URL 8081 local)
docker_audio_override=$(sidecar_override TTS_SERVER_URL 8081 docker)
mlx_chat_uses_default=true
mlx_audio_uses_default=true
if [[ -n $local_chat_override && -n $docker_chat_override ]]; then
    mlx_chat_uses_default=false
fi
if [[ -n $local_audio_override && -n $docker_audio_override ]]; then
    mlx_audio_uses_default=false
fi
report_sidecar_overrides 'MLX chat' "$local_chat_override" "$docker_chat_override"
if [[ $mlx_chat_uses_default == true ]]; then
    printf 'MLX (LLM_PROVIDER=mlx): for a launch mode using the default URL, run make sidecar/setup%s and make sidecar/run%s on Apple Silicon macOS.\n' "$python_arg" "$python_arg"
fi
if [[ $platform == Darwin && $arch == arm64 ]]; then
    mlx_platform_ok=true
    report OK 'Apple Silicon macOS (arm64 shell)'
    if [[ $mlx_chat_uses_default == true || $mlx_audio_uses_default == true ]]; then
        check WARN 'MLX venv is current with requirements-mlx.txt' "Run make sidecar/setup$python_arg." make_check _sidecar/ready
        mlx_venv_ok=$last_check_passed
    fi
    if [[ $mlx_chat_uses_default == true ]]; then
        sidecar_port 'MLX chat' 8080 sidecar/run
        mlx_chat_listening=$sidecar_port_passed
    fi
elif [[ $platform == Darwin && $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]]; then
    if [[ $mlx_chat_uses_default == true ]]; then
        report WARN 'Apple Silicon detected; shell is not arm64' "To run the sidecar here, run arch -arm64 zsh, then make doctor$python_arg."
    fi
elif [[ $mlx_chat_uses_default == true ]]; then
    report SKIP 'Apple Silicon MLX chat is not available on this platform'
fi

printf '\nTTS voice cloning (optional)\n'
printf 'Requires an app launch with any provider other than none and a reachable MLX audio sidecar.\n'
mlx_audio_listening=false
report_sidecar_overrides 'MLX audio' "$local_audio_override" "$docker_audio_override"
if [[ $mlx_audio_uses_default == true ]]; then
    printf 'For a launch mode using the default URL, run make sidecar/setup%s on Apple Silicon macOS, then make tts-sidecar/run%s on :8081.\n' "$python_arg" "$python_arg"
    if [[ $mlx_platform_ok == true ]]; then
        sidecar_port 'MLX audio' 8081 tts-sidecar/run
        mlx_audio_listening=$sidecar_port_passed
    else
        report SKIP 'Apple Silicon MLX audio is not available in this shell'
    fi
fi
voices_dir=${TTS_VOICES_DIR:-data/voices}
if [[ -d $voices_dir ]]; then
    check WARN "Voice profiles in $voices_dir are writable by $(id -un)" "Saving or importing voices needs write access; run sudo chown -R $(id -u):$(id -g) $voices_dir (a container may have written it as root)." voices_writable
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
if [[ -f .env ]]; then
    report OK '.env is present for persistent overrides (optional)'
else
    report WARN '.env is not present (optional)' 'Run cp -n .env.example .env if you need overrides; otherwise use the defaults.'
fi

configured_provider=$(env_file_value LLM_PROVIDER)

printf '\nSetup actions\n'
printf '\nMinimal run setup\n'
printf 'The dependency actions below are for local `make dev`; Docker mode needs only the core prerequisites and canonical data paths.\n'
if (( core_failures == 0 )) &&
    [[ $python_ok == true && $node_ok == true && $ffmpeg_ok == true &&
       $data_ok == true && $server_deps_ok == true && $client_deps_ok == true ]]; then
    printf 'No missing minimal setup actions. Run `make dev%s` for local development or `make docker/run` for Docker.\n' "$python_arg"
else
    if [[ $git_ok != true ]]; then
        printf '  Missing: Git.\n'
        printf '    Fix: run `%s git`.\n' "$install"
    fi
    if [[ $git_lfs_ok != true ]]; then
        printf '  Missing: Git LFS.\n'
        printf '    Fix: run `%s git-lfs`, then `git lfs install`.\n' "$install"
    fi
    if [[ $dictionaries_ok != true ]]; then
        printf '  Missing: dictionary archives are absent or still Git LFS pointers.\n'
        printf '    Fix: from the checkout, run `git lfs install && git lfs pull`.\n'
    fi
    if [[ -n $docker_action ]]; then
        printf '  Missing: Docker Compose cannot run MongoDB or the Docker app.\n'
        printf '    Fix: %s\n' "$docker_action"
    fi
    if [[ $python_ok != true ]]; then
        printf '  Missing: Python 3.13 for the local API.\n'
        printf '    Fix: install Python 3.13 (macOS: `brew install python@3.13`).\n'
        printf '    PYTHON is a Make variable. If python3.13 is not on PATH, put it on the Make command line:\n'
        printf '      make setup PYTHON=/path/to/python3.13\n'
        printf '    You may also export PYTHON in your shell. `.env` supplies it only when you use direnv.\n'
    fi
    if [[ $node_ok != true ]]; then
        printf '  Missing: Node.js 24+ and npm for the Vite UI.\n'
        printf '    Fix: run `nvm install 24` (or install node@24 with Homebrew and add it to PATH).\n'
    fi
    if [[ $ffmpeg_ok != true ]]; then
        printf '  Missing: FFmpeg for media processing.\n'
        printf '    Fix: run `%s ffmpeg`.\n' "$install"
    fi
    if [[ $data_ok != true ]]; then
        printf '  Missing: canonical shared data setup is incomplete.\n'
        printf '    Fix: run `make setup%s`.\n' "$python_arg"
        printf '    It creates server/input/, server/output/, data/voices/ and server/.ignorelist.json; it never moves or overwrites existing files.\n'
    fi
    if [[ $server_deps_ok != true || $client_deps_ok != true ]]; then
        printf '  Missing: server and/or client dependencies.\n'
        printf '    Fix: run `make setup%s` after the host tools above are available.\n' "$python_arg"
    fi
    printf '  Ordered fix:\n'
    printf '    1. Complete the missing host tool actions above.\n'
    printf '    2. Run `make setup%s` to prepare canonical data paths and local dependencies.\n' "$python_arg"
    printf '    3. Rerun `make doctor%s`.\n' "$python_arg"
    printf '    4. Launch with `make dev%s` or `make docker/run`.\n' "$python_arg"
fi

printf '\nFeature setup\n'
printf 'Environment variables below go in the gitignored `.env` file at the checkout root unless a step says otherwise.\n'

printf '\nOpenRouter chat\n'
if [[ $openrouter_key_ok == true ]]; then
    printf '  Detected: OPENROUTER_API_KEY is set. The key value is not shown.\n'
else
    printf '  Missing now: OPENROUTER_API_KEY.\n'
fi
printf '  To enable:\n'
printf '    1. Add or update these lines in `.env`:\n'
printf '       LLM_PROVIDER=openrouter\n'
printf '       OPENROUTER_API_KEY=<your OpenRouter key>\n'
printf '       OPENROUTER_MODEL=<an available model>\n'
printf '    2. Set OPENROUTER_BASE_URL in `.env` only to override https://openrouter.ai/api/v1.\n'
printf '    3. Restart with `make dev` or `make docker/run`.\n'

printf '\nOllama chat\n'
case $ollama_port_status in
    0) printf '  Detected: Ollama is listening on :11434.\n' ;;
    1) printf '  Missing now: Ollama is not listening on :11434.\n' ;;
    2) printf '  Missing now: no tool is available to check whether Ollama is listening.\n' ;;
esac
printf '  To enable:\n'
printf '    1. Start the Ollama app or run `ollama serve`.\n'
printf '    2. Run `ollama pull qwen3:8b`, or pull another model you want.\n'
printf '    3. Add or update these lines in `.env`:\n'
printf '       LLM_PROVIDER=ollama\n'
printf '       OLLAMA_MODEL=qwen3:8b\n'
printf '    4. Set OLLAMA_SERVER_URL in `.env` only if local Ollama is not at http://localhost:11434/v1; use DOCKER_OLLAMA_SERVER_URL for Docker.\n'
printf '    5. Restart with `make dev` or `make docker/run`.\n'

printf '\nMLX chat\n'
if [[ -n $local_chat_override || -n $docker_chat_override ]]; then
    printf '  Use the configured endpoint for its launch mode; no local chat sidecar is needed in that mode.\n'
    printf '  Set LLM_PROVIDER=mlx and match LLM_MODEL_NAME to the model served by that endpoint.\n'
    printf '  Restart the app, then check /api/llm/status.\n'
fi
if [[ $mlx_chat_uses_default == true ]]; then
    if [[ $mlx_platform_ok != true ]]; then
        printf '  Missing now: an arm64 Apple Silicon shell.\n'
    elif [[ $mlx_venv_ok != true ]]; then
        printf '  Missing now: the MLX virtual environment is absent or stale.\n'
    elif [[ $mlx_chat_listening != true ]]; then
        printf '  Missing now: the MLX chat sidecar is not listening on :8080.\n'
    else
        printf '  Detected: the MLX chat sidecar is listening on :8080.\n'
    fi
    printf '  To enable on Apple Silicon macOS:\n'
    printf '    1. Run `make sidecar/setup%s` if the MLX environment is absent or stale.\n' "$python_arg"
    printf '    2. Run `make sidecar/run%s` and keep that terminal open.\n' "$python_arg"
    printf '    3. Add or update these lines in `.env`:\n'
    printf '       LLM_PROVIDER=mlx\n'
    printf '       LLM_MODEL_NAME=mlx-community/Qwen3.5-9B-MLX-4bit\n'
    printf '    4. Change LLM_MODEL_NAME in `.env` if you want another MLX model.\n'
    printf '    5. Set LLM_SERVER_URL in `.env` for a custom sidecar endpoint; use DOCKER_LLM_SERVER_URL for Docker.\n'
    printf '    6. Restart the app with `make dev%s` or `make docker/run`.\n' "$python_arg"
fi

printf '\nTTS voice cloning\n'
if [[ -n $local_audio_override || -n $docker_audio_override ]]; then
    printf '  Use the configured endpoint for its launch mode; no local audio sidecar is needed in that mode.\n'
    printf '  For remote voice cloning, sync the WAVs to the sidecar host and set TTS_REFERENCE_ROOT or DOCKER_TTS_REFERENCE_ROOT for the launch mode.\n'
fi
if [[ $mlx_audio_uses_default == true ]]; then
    if [[ $mlx_audio_listening != true ]]; then
        printf '  Missing now: the MLX audio sidecar is not listening on :8081.\n'
    else
        printf '  Detected: the MLX audio sidecar is listening on :8081.\n'
    fi
fi
if [[ -z $configured_provider || $configured_provider == none ]]; then
    printf '  Missing now: LLM_PROVIDER is unset or `none`, so the TTS and Chat APIs are disabled.\n'
fi
printf '  To enable:\n'
printf '    1. Choose any chat provider other than `none` and set it in `.env`, for example `LLM_PROVIDER=openrouter` or `LLM_PROVIDER=mlx`.\n'
if [[ $mlx_audio_uses_default == false ]]; then
    printf '    2. Restart the app, then check /api/speech/status.\n'
else
    printf '    2. Run `make sidecar/setup%s` if the shared MLX environment is absent or stale.\n' "$python_arg"
    printf '    3. Run `make tts-sidecar/run%s` and keep that terminal open.\n' "$python_arg"
    printf '    4. Set TTS_SERVER_URL in `.env` for a custom sidecar endpoint; use DOCKER_TTS_SERVER_URL for Docker.\n'
    printf '    5. Set TTS_VOICES_DIR in `.env` only if voice profiles live somewhere other than data/voices/.\n'
    printf '    6. Restart the app with `make dev%s` or `make docker/run`.\n' "$python_arg"
fi

selected_provider=$(printf '%s' "${configured_provider:-none}" | tr '[:upper:]' '[:lower:]')
startup_blocker=
case $selected_provider in
    none | mlx | ollama) ;;
    openrouter)
        if [[ $openrouter_key_ok != true ]]; then
            startup_blocker='the API will not start until OPENROUTER_API_KEY is set, or use LLM_PROVIDER=none'
        fi
        ;;
    *) startup_blocker='the API will not start; LLM_PROVIDER must be none, mlx, ollama, or openrouter' ;;
esac

printf '\nSummary (%d required failures, %d advisories)\n' "$failures" "$warnings"
printf '[%s] works now  [%s] needs action  [%s] blocked  [%s] off or unavailable\n' "$ok" "$warn" "$fail" "$skip"
printf 'Selected LLM_PROVIDER: %s\n' "$selected_provider"
if (( core_failures )); then
    printf '[%s] Docker mode: blocked. Fix the core prerequisites above.\n' "$fail"
    summarize_features docker false
else
    printf '[%s] Docker mode: ready. Run make docker/run.\n' "$ok"
    summarize_features docker true
fi
if (( failures )); then
    printf '[%s] Local dev mode: blocked. Fix the required checks above, then rerun make doctor%s.\n' "$fail" "$python_arg"
    summarize_features local false
    exit 1
fi
printf '[%s] Local dev mode: ready. Run make dev%s.\n' "$ok" "$python_arg"
summarize_features local true
