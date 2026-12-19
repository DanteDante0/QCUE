#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
fi

export LIBVA_DRIVER_NAME="${LIBVA_DRIVER_NAME:-i965}"
export GST_DEBUG=1
export PYTHONUNBUFFERED=1
exec python3 main.py "$@"
