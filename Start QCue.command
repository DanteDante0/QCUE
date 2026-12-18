#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Running setup_mac.sh first..."
    ./setup_mac.sh
fi

exec ./start_mac.sh "$@"
