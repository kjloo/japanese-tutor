#!/usr/bin/env bash

set -euo pipefail

mkdir -p server/input server/output data/voices
if [[ ! -e .ignorelist.json && ! -L .ignorelist.json ]]; then
    printf '[]\n' >.ignorelist.json
fi
