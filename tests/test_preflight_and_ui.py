"""Tests for pre-show Preflight validator and headless Qt booth UI."""

import os
import tempfile
import unittest
from pathlib import Path

from core.preflight import run_preflight, summarize_issues
from core.show_model import AudioCue, Show, StartCue, VideoCue, create_default_show


class PreflightTests(unittest.TestCase):
    def test_preflight_detects_missing_media_and_hevc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hevc = root / "bad.hevc"
            hevc.write_bytes(b"0000")
            show = Show()
            show.settings.artnet_interface_ip = "not_an_ip"
            show.cues = [
                AudioCue(number="1", name="Missing", file_path="missing.wav"),
                VideoCue(number="2", name="HEVC", file_path="bad.hevc"),
                StartCue(number="3", name="Broken Target", target_cue_id="does-not-exist"),
            ]
            issues = run_preflight(show, project_root=root, available_display_count=1, probe_codecs=False)
            err, warn, _info = summarize_issues(issues)
            self.assertEqual(err, 4)
            self.assertEqual(warn, 1)  # default surface display_index=1 with 1 screen

    def test_qt_booth_ui_smoke(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ui.main_window import ShowCueMainWindow
        from ui.theme import BOOTH_QSS

        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(BOOTH_QSS)
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win.show()

        # Verify default show loaded, undo add cue, show lock, P/V/GO/Panic actions
        initial_count = len(win.engine.show.cues)
        win._add_cue("light")
        self.assertEqual(len(win.engine.show.cues), initial_count + 1)
        win.undo_stack.undo()
        self.assertEqual(len(win.engine.show.cues), initial_count)

        win._set_show_locked(True)
        win._add_cue("memo")
        self.assertEqual(len(win.engine.show.cues), initial_count)
        win._set_show_locked(False)

        win._trigger_go()
        win._pause_selected()
        win._preview_selected()
        win._on_escape_pressed()
        win.close()


if __name__ == "__main__":
    unittest.main()
