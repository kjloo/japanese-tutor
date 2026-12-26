#!/usr/bin/env bash

set -euo pipefail
shopt -s nullglob dotglob

status=0

report_conflict() {
    printf 'Conflict: both %s and %s exist. Move the files you want to keep into %s, remove the empty legacy copy, then rerun make setup. Nothing was overwritten.\n' \
        "$1" "$2" "$3" >&2
}

remove_legacy_link() {
    local legacy=$1
    if [[ -L $legacy ]]; then
        rm "$legacy"
    fi
}

merge_legacy_dir() {
    local name=$1 canonical=$2 legacy="server/$1"
    local target item base destination
    local items=()
    local conflicts=()
    local duplicates=()

    remove_legacy_link "$legacy"

    if [[ -L $canonical ]]; then
        target=$(readlink "$canonical")
        if [[ $target == "server/$name" || $target == "./server/$name" ]]; then
            rm "$canonical"
            if [[ -d $legacy && ! -L $legacy ]]; then
                mv "$legacy" "$canonical"
                return 0
            fi
        fi
    fi

    [[ -d $legacy && ! -L $legacy ]] || return 0

    if [[ ! -e $canonical && ! -L $canonical ]]; then
        mv "$legacy" "$canonical"
        return 0
    fi
    if [[ ! -d $canonical ]]; then
        report_conflict "$canonical" "$legacy" "$canonical"
        return 1
    fi

    items=("$legacy"/*)
    for item in "${items[@]}"; do
        base=${item##*/}
        destination="$canonical/$base"
        if [[ -e $destination || -L $destination ]]; then
            if [[ -f $destination && -f $item ]] && cmp -s "$destination" "$item"; then
                duplicates+=("$item")
            elif [[ -d $destination && -d $item ]] && diff -qr "$destination" "$item" >/dev/null 2>&1; then
                duplicates+=("$item")
            else
                conflicts+=("$destination|$item")
            fi
        fi
    done
    if ((${#conflicts[@]})); then
        for item in "${conflicts[@]}"; do
            report_conflict "${item%%|*}" "${item##*|}" "$canonical"
        done
        return 1
    fi

    for item in "${duplicates[@]}"; do
        rm -rf "$item"
    done
    for item in "${items[@]}"; do
        [[ -e $item || -L $item ]] || continue
        mv "$item" "$canonical/"
    done
    rmdir "$legacy"
}

migrate_ignorelist() {
    local canonical=.ignorelist.json legacy=server/.ignorelist.json target

    remove_legacy_link "$legacy"
    if [[ -L $canonical ]]; then
        target=$(readlink "$canonical")
        if [[ $target == "server/.ignorelist.json" || $target == "./server/.ignorelist.json" ]]; then
            rm "$canonical"
            if [[ -f $legacy && ! -L $legacy ]]; then
                mv "$legacy" "$canonical"
            fi
        fi
    fi

    if [[ -f $legacy && ! -L $legacy ]]; then
        if [[ ! -e $canonical && ! -L $canonical ]]; then
            mv "$legacy" "$canonical"
        elif cmp -s "$canonical" "$legacy"; then
            rm "$legacy"
        else
            report_conflict "$canonical" "$legacy" "$canonical"
            return 1
        fi
    fi

    if [[ ! -e $canonical && ! -L $canonical ]]; then
        printf '[]\n' >"$canonical"
    fi
}

migrate_output_layout() {
    local output=output item base destination
    local sources=()
    local destinations=()
    local conflicts=()

    [[ -d $output ]] || return 0

    for item in "$output"/*.mp3; do
        sources+=("$item")
        destinations+=("$output/tts/${item##*/}")
    done
    for item in "$output"/*; do
        [[ -d $item ]] || continue
        base=${item##*/}
        [[ $base == mine || $base == tts ]] && continue
        sources+=("$item")
        destinations+=("$output/mine/$base")
    done

    for index in "${!sources[@]}"; do
        destination=${destinations[$index]}
        if [[ -e $destination || -L $destination ]]; then
            conflicts+=("${sources[$index]}|$destination")
        fi
    done
    if ((${#conflicts[@]})); then
        for item in "${conflicts[@]}"; do
            destination=${item##*|}
            report_conflict "${item%%|*}" "$destination" "${destination%/*}"
        done
        return 1
    fi

    ((${#sources[@]})) || return 0
    mkdir -p "$output/mine" "$output/tts"
    for index in "${!sources[@]}"; do
        mv "${sources[$index]}" "${destinations[$index]}"
    done
}

mkdir -p data/voices
merge_legacy_dir input input || status=1
merge_legacy_dir output output || status=1
merge_legacy_dir dictionaries dictionaries || status=1
mkdir -p input output
migrate_ignorelist || status=1
migrate_output_layout || status=1

exit "$status"
