#!/usr/bin/env bash

set -euo pipefail

action=${1:-list}
if [[ $action != list && $action != stop ]]; then
    printf 'Usage: %s [list|stop]\n' "$0" >&2
    exit 2
fi

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." 2>/dev/null && pwd -P)
project_marker=japanese-tutor
kill_cmd=${PROCESS_KILL_CMD:-}
if [[ -z $kill_cmd ]]; then
    if [[ -x /bin/kill ]]; then
        kill_cmd=/bin/kill
    else
        kill_cmd=kill
    fi
fi

is_project_text() {
    local exact_project_path_regex="/${project_marker}([/[:space:]]|$)"
    local worktree_path_regex="/${project_marker}-[^/[:space:]]+/"
    [[ $1 == *"$root"* || $1 =~ $exact_project_path_regex || $1 =~ $worktree_path_regex ]]
}

is_project_name() {
    [[ $1 == "$project_marker" || $1 == "$project_marker"-* ]]
}

is_project_cwd() {
    local cwd=$1 dir base parent
    [[ -n $cwd ]] || return 1
    [[ $cwd == "$root" || $cwd == "$root"/* ]] && return 0
    dir=$cwd
    while [[ -n $dir && $dir != / && $dir != . ]]; do
        base=${dir##*/}
        [[ $base == "$project_marker" || $base == "$project_marker"-* ]] && return 0
        parent=${dir%/*}
        [[ $parent != "$dir" ]] || break
        dir=$parent
    done
    return 1
}

classify_process() {
    local args=$1
    if [[ $args == *mlx_lm.server* ]]; then
        printf 'MLX chat sidecar'
    elif [[ $args == *mlx_audio.server* ]]; then
        printf 'MLX audio sidecar'
    elif [[ $args == *uvicorn* && $args == *app.main:app* ]]; then
        printf 'API server'
    elif [[ $args == *vite* ]]; then
        printf 'Vite dev server'
    elif [[ $args == *ffmpeg* ]]; then
        printf 'FFmpeg media process'
    else
        return 1
    fi
}

process_port() {
    local kind=$1 args=$2
    if [[ $args =~ --port[[:space:]]+([0-9]+) ]]; then
        printf ':%s' "${BASH_REMATCH[1]}"
    elif [[ $args =~ -p[[:space:]]+([0-9]+) ]]; then
        printf ':%s' "${BASH_REMATCH[1]}"
    else
        case $kind in
            'API server') printf ':8000' ;;
            'Vite dev server') printf ':5173' ;;
            'MLX chat sidecar') printf ':8080' ;;
            'MLX audio sidecar') printf ':8081' ;;
        esac
    fi
}

process_cwd() {
    local pid=$1
    if [[ -e /proc/$pid/cwd ]]; then
        readlink "/proc/$pid/cwd" 2>/dev/null
        return
    fi
    command -v lsof >/dev/null 2>&1 || return 1
    lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1
}

checkout_from_cwd() {
    local cwd=$1 dir base parent
    [[ -n $cwd ]] || return 1
    if [[ $cwd == "$root" || $cwd == "$root"/* ]]; then
        printf '%s' "$root"
        return
    fi
    dir=$cwd
    while [[ -n $dir && $dir != / && $dir != . ]]; do
        base=${dir##*/}
        if [[ $base == "$project_marker" || $base == "$project_marker"-* ]]; then
            printf '%s' "$dir"
            return
        fi
        parent=${dir%/*}
        [[ $parent != "$dir" ]] || break
        dir=$parent
    done
    printf '%s' "$cwd"
}

local_rows=()
while read -r pid args; do
    [[ $pid =~ ^[0-9]+$ ]] || continue
    [[ -n ${args:-} ]] || continue
    kind=$(classify_process "$args") || continue
    cwd=$(process_cwd "$pid" 2>/dev/null || true)
    if is_project_text "$args" || is_project_cwd "$cwd"; then
        checkout=$(checkout_from_cwd "$cwd" 2>/dev/null || true)
        port=$(process_port "$kind" "$args")
        local_rows+=("$pid|$kind|$port|$checkout|$args")
    fi
done < <(ps -eo pid=,args= 2>/dev/null)

docker_rows=()
if command -v docker >/dev/null 2>&1; then
    while IFS='|' read -r id name image status ports; do
        [[ -n ${id:-} ]] || continue
        labels=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}|{{index .Config.Labels "com.docker.compose.service"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id" 2>/dev/null) || continue
        IFS='|' read -r compose_project compose_service compose_workdir <<<"$labels"
        if ! is_project_text "$compose_workdir $name" && ! is_project_name "$compose_project"; then
            continue
        fi
        if [[ $compose_service == mongodb || $image == mongo:* ]]; then
            kind=MongoDB
        elif [[ $compose_service == japanese-freq ]]; then
            kind='Docker app'
        else
            kind='Docker Compose service'
        fi
        docker_rows+=("$id|$name|$kind|$compose_service|$image|$status|$ports|$compose_workdir")
    done < <(docker ps --format '{{.ID}}|{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}' 2>/dev/null)
fi

print_processes() {
    if ((${#local_rows[@]} == 0 && ${#docker_rows[@]} == 0)); then
        printf 'No project processes found.\n'
        return
    fi

    if ((${#local_rows[@]})); then
        printf 'Local processes\n'
        for row in "${local_rows[@]}"; do
            IFS='|' read -r pid kind port checkout args <<<"$row"
            printf '  %s (PID %s%s)\n' "$kind" "$pid" "${port:+ on $port}"
            [[ -n $checkout ]] && printf '    checkout: %s\n' "$checkout"
            printf '    command: %s\n' "$args"
        done
    fi

    if ((${#docker_rows[@]})); then
        ((${#local_rows[@]})) && printf '\n'
        printf 'Docker containers\n'
        for row in "${docker_rows[@]}"; do
            IFS='|' read -r id name kind service image status ports workdir <<<"$row"
            printf '  %s (%s)\n' "$kind" "$name"
            printf '    service: %s; image: %s; status: %s' "$service" "$image" "$status"
            [[ -n $ports ]] && printf '; ports: %s' "$ports"
            printf '\n'
            printf '    checkout: %s\n' "$workdir"
        done
    fi
}

if [[ $action == list ]]; then
    print_processes
    exit 0
fi

stopped_local=0
failed_local=0
for row in "${local_rows[@]}"; do
    IFS='|' read -r pid kind port checkout args <<<"$row"
    if "$kill_cmd" -TERM "$pid" >/dev/null 2>&1; then
        ((stopped_local += 1))
    else
        ((failed_local += 1))
        printf 'Could not stop %s (PID %s).\n' "$kind" "$pid" >&2
    fi
done

stopped_docker=0
failed_docker=0
for row in "${docker_rows[@]}"; do
    IFS='|' read -r id name kind service image status ports workdir <<<"$row"
    if docker stop -t 5 "$id" >/dev/null 2>&1; then
        ((stopped_docker += 1))
    else
        ((failed_docker += 1))
        printf 'Could not stop Docker container %s.\n' "$name" >&2
    fi
done

if ((stopped_local == 0 && stopped_docker == 0 && failed_local == 0 && failed_docker == 0)); then
    printf 'No project processes found.\n'
else
    printf 'Stopped %d local process(es) and %d Docker container(s).\n' "$stopped_local" "$stopped_docker"
fi

((failed_local == 0 && failed_docker == 0))
