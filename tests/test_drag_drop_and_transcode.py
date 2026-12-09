"""Tests for desktop drag-and-drop import, ImageCue, codec compatibility probe, and H.264 re-encode."""

import math
import os
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from core.show_model import ImageCue, Show, load_show, save_show
from media.transcoder import (
    build_h264_transcode_command,
    classify_media_extension,
    evaluate_video_compatibility,
    probe_media,
    transcode_to_h264,
)
from media.video_gl import VideoStageManager


def _write_wav(path: Path) -> None:
    sr = 8000
    n = 1600
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        samples = [int(8000 * math.sin(2 * math.pi * 440 * i / sr)) for i in range(n)]
        wf.writeframes(struct.pack(f"<{n}h", *samples))


class DragDropAndTranscodeTests(unittest.TestCase):
    def test_codec_compatibility_rules_and_ffmpeg_cmd(self) -> None:
        self.assertTrue(evaluate_video_compatibility("h264", "yuv420p", ".mp4")[0])
        self.assertTrue(evaluate_video_compatibility("hap", "rgba", ".mov")[0])

        # Incompatible on 2012 Ivy Bridge HD 4000
        self.assertFalse(evaluate_video_compatibility("hevc", "yuv420p", ".mp4")[0])
        self.assertFalse(evaluate_video_compatibility("vp9", "yuv420p", ".webm")[0])
        self.assertFalse(evaluate_video_compatibility("av1", "yuv420p", ".mp4")[0])
        self.assertFalse(evaluate_video_compatibility("h264", "yuv420p10le", ".mp4")[0])

        cmd = build_h264_transcode_command("/tmp/in.mkv", "/tmp/out_h264.mp4")
        self.assertIn("libx264", cmd)
        self.assertIn("yuv420p", cmd)
        self.assertIn("high", cmd)
        self.assertIn("+faststart", cmd)

        self.assertEqual(classify_media_extension("clip.MP4"), "video")
        self.assertEqual(classify_media_extension("cue.WAV"), "audio")
        self.assertEqual(classify_media_extension("backdrop.PNG"), "image")
        self.assertIsNone(classify_media_extension("notes.txt"))

    def test_image_cue_roundtrip_and_stage_rendering(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QApplication

        _app = QApplication.instance() or QApplication([])

        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "logo.png"
            qimg = QImage(64, 64, QImage.Format_RGBA8888)
            qimg.fill(QColor("#50C878"))
            qimg.save(str(img_path))

            cue = ImageCue(number="1", name="Logo", file_path="logo.png")
            show = Show(cues=[cue])
            p = Path(tmp) / "show.cueshow"
            save_show(show, p)
            loaded = load_show(p)
            self.assertEqual(loaded.cues[0].type, "image")

            mgr = VideoStageManager(loaded)
            mgr.configure(loaded, project_root=tmp)
            self.assertTrue(mgr.start_image_cue(loaded.cues[0]))
            self.assertEqual(len(mgr.snapshot_layers()), 1)

    def test_cue_table_external_drop_and_lock_guard(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PySide6.QtGui import QDropEvent, QImage
        from PySide6.QtWidgets import QApplication
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)

        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "thunder.wav"
            _write_wav(wav)
            png = Path(tmp) / "scrim.png"
            QImage(32, 32, QImage.Format_RGBA8888).save(str(png))
            mp4 = Path(tmp) / "backdrop.mp4"
            mp4.write_bytes(b"")  # Extension-compatible dummy mp4

            before = len(win.engine.show.cues)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(wav)), QUrl.fromLocalFile(str(png)), QUrl.fromLocalFile(str(mp4))])
            drop_ev = QDropEvent(
                QPointF(10, 500),
                Qt.CopyAction,
                mime,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            win.cue_table.dropEvent(drop_ev)

            self.assertEqual(len(win.engine.show.cues), before + 3)
            types = [c.type for c in win.engine.show.cues[-3:]]
            self.assertEqual(types, ["audio", "image", "video"])

            # Verify dropping on row 0 inserts at the start
            mime_row0 = QMimeData()
            mime_row0.setUrls([QUrl.fromLocalFile(str(png))])
            win.cue_table.dropEvent(
                QDropEvent(QPointF(10, 10), Qt.CopyAction, mime_row0, Qt.LeftButton, Qt.NoModifier)
            )
            self.assertEqual(win.engine.show.cues[0].type, "image")
            win.undo_stack.undo()  # undo row-0 drop

            # Verify undo removes dropped cue cleanly
            win.undo_stack.undo()
            self.assertEqual(len(win.engine.show.cues), before + 2)

            # Verify Show Lock blocks drops
            win._set_show_locked(True)
            win.cue_table.dropEvent(drop_ev)
            self.assertEqual(len(win.engine.show.cues), before + 2)

            # Verify reorder command works when unlocked
            win._set_show_locked(False)
            win._add_cue("wait")
            first_id = win.engine.show.cues[0].id
            win._on_move_cue_requested(0, 2)
            self.assertEqual(win.engine.show.cues[2].id, first_id)

        win.close()

    def test_optional_real_ffmpeg_transcode(self) -> None:
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            self.skipTest("ffmpeg not installed on host")
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            # Generate a tiny 0.2s testsrc clip and transcode via transcode_to_h264
            src = Path(tmp) / "test_src.webm"
            subprocess.run(
                [ffmpeg_bin, "-y", "-f", "lavfi", "-i", "testsrc=duration=0.2:size=160x120:rate=10", str(src)],
                capture_output=True,
                check=False,
            )
            if not src.exists():
                self.skipTest("Could not synthesize testsrc webm")
            ok, out_path, _msg = transcode_to_h264(src, project_root=tmp)
            self.assertTrue(ok)
            self.assertIsNotNone(out_path)
            self.assertTrue(out_path.exists())
            probe = probe_media(out_path)
            self.assertTrue(probe.compatible)
            self.assertEqual(probe.codec, "h264")


if __name__ == "__main__":
    unittest.main()
