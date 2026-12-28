#!/usr/bin/env bash

set -euo pipefail

mkdir -p server/input server/output data/voices
if [[ ! -e server/.ignorelist.json && ! -L server/.ignorelist.json ]]; then
    if [[ -f .ignorelist.json ]]; then
        cp .ignorelist.json server/.ignorelist.json
    else
        printf '[]\n' >server/.ignorelist.json
    fi
fi
