#!/bin/bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VERSION="$(tr -d '[:space:]' < VERSION)"
OUT_DIR="$SCRIPT_DIR/dist"
ARCHIVE_NAME="ShowCue-v${VERSION}.zip"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

mkdir -p "$OUT_DIR"
mkdir -p "$STAGE_ROOT/showcue"

# Prevent macOS AppleDouble (._*) metadata files inside the Linux Mint archive
export COPYFILE_DISABLE=1

rsync -a \
    --exclude='.git' \
    --exclude='.venv' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='.showcue_cache' \
    --exclude='*.autosave' \
    --exclude='dist' \
    --exclude='.DS_Store' \
    --exclude='._*' \
    "$SCRIPT_DIR/" "$STAGE_ROOT/showcue/"

(
    cd "$STAGE_ROOT"
    rm -f "$OUT_DIR/$ARCHIVE_NAME"
    zip -r -q "$OUT_DIR/$ARCHIVE_NAME" "showcue" -x '*/._*' '*/.DS_Store'
)

echo "Created $OUT_DIR/$ARCHIVE_NAME"
