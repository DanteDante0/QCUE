#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

if command -v brew >/dev/null 2>&1; then
    BREW_PREFIX="$(brew --prefix)"
elif [ -d "/opt/homebrew" ]; then
    BREW_PREFIX="/opt/homebrew"
else
    BREW_PREFIX="/usr/local"
fi

# Ensure Homebrew GStreamer plugins, GI typelibs, and shared dylibs are discoverable
if [ -d "${BREW_PREFIX}/lib" ]; then
    export DYLD_FALLBACK_LIBRARY_PATH="${BREW_PREFIX}/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi
if [ -d "${BREW_PREFIX}/lib/girepository-1.0" ]; then
    export GI_TYPELIB_PATH="${BREW_PREFIX}/lib/girepository-1.0${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
fi
if [ -d "${BREW_PREFIX}/lib/gstreamer-1.0" ]; then
    export GST_PLUGIN_PATH="${BREW_PREFIX}/lib/gstreamer-1.0${GST_PLUGIN_PATH:+:$GST_PLUGIN_PATH}"
fi

if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
fi

export GST_DEBUG=1
export PYTHONUNBUFFERED=1
exec python3 main.py "$@" 2> >(grep -vE '^objc\[[0-9]+\]: Class .* implemented in both .*/lib(gtk|gdk)-3\.0\.dylib .*libgtk-4\.1\.dylib' >&2)
