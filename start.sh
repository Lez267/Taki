#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if [[ "${1:-}" == "--probar-voces" ]]; then
  exec .venv/bin/python probar_voces.py
fi

exec .venv/bin/python -m taki.app "$@"
