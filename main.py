#!/usr/bin/env python3
"""ShowCue application entry point."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import traceback

# Suppress non-fatal GStreamer plugin-scan WARN spam (e.g. vaapiblend global alpha)
os.environ.setdefault("GST_DEBUG", "1")

from PySide6.QtWidgets import QApplication, QMessageBox

from ui.main_window import ShowCueMainWindow
from ui.theme import BOOTH_QSS


def read_version() -> str:
    """Read semantic version from VERSION file."""
    ver_file = Path(__file__).resolve().parent / "VERSION"
    if ver_file.exists():
        return ver_file.read_text(encoding="utf-8").strip()
    return "0.1.0"


def install_excepthook() -> None:
    """Install crash-safe exception hook so live shows surface errors cleanly."""

    def _hook(exc_type, exc_value, exc_tb) -> None:
        formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        sys.stderr.write(formatted)
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(None, "ShowCue Error", formatted)

    sys.excepthook = _hook


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ShowCue Theatrical Show Control System")
    parser.add_argument("--show", type=str, default=None, help="Path to .cueshow project file")
    parser.add_argument("--safe-mode", action="store_true", help="Disable hardware sockets & GPU hooks")
    parser.add_argument("--version", action="store_true", help="Print ShowCue version and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.version:
        print(f"ShowCue {read_version()}")
        return 0

    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setApplicationName("ShowCue")
    app.setApplicationVersion(read_version())
    app.setStyleSheet(BOOTH_QSS)
    install_excepthook()

    win = ShowCueMainWindow(show_path=args.show, safe_mode=args.safe_mode)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
