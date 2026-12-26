#!/usr/bin/env bash

set -euo pipefail

mkdir -p input output data/voices
if [[ ! -e .ignorelist.json && ! -L .ignorelist.json ]]; then
    printf '[]\n' >.ignorelist.json
fi
