"""Tests for video preview frames, output display picker, test card, vignettes, screen blend, cue highlight, and resolution transcode."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from core.show_model import ProjectionSurface, Show, VideoCue
from media.transcoder import build_h264_transcode_command, probe_media, transcode_to_h264
from media.video_gl import (
    BLEND_MODES,
    VIGNETTE_STYLES,
    VideoStageManager,
    generate_test_pattern_image,
    paint_surfaces_onto_qpainter,
    render_vignette_mask,
)


class VideoVignetteAndUIPolishTests(unittest.TestCase):
    def test_test_pattern_image_and_all_vignette_styles(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        _app = QApplication.instance() or QApplication([])

        card = generate_test_pattern_image("Stage Scrim", 1, width=640, height=360)
        self.assertEqual(card.width(), 640)
        self.assertEqual(card.height(), 360)
        # Verify SMPTE color bar strip is painted (non-uniform pixels)
        self.assertNotEqual(card.pixelColor(10, 10), card.pixelColor(320, 300))

        for style in VIGNETTE_STYLES:
            mask = render_vignette_mask(
                {
                    "enabled": True,
                    "style": style,
                    "size": 0.75,
                    "width_scale": 1.1,
                    "height_scale": 0.9,
                    "sides": {"left": 0.2, "right": 0.2, "top": 0.15, "bottom": 0.15},
                    "depth": 0.8,
                    "softness": 0.3,
                },
                width=128,
                height=72,
            )
            self.assertEqual(mask.width(), 128)
            # Center should be transparent (alpha near 0), corner darkened (~0.8 * 255)
            self.assertLess(mask.pixelColor(64, 36).alpha(), 15)
            self.assertGreater(mask.pixelColor(1, 1).alpha(), 150)

    def test_screen_blend_mode_and_distinct_cue_highlighting(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, QUrl
        from PySide6.QtGui import QDropEvent, QImage, QPainter
        from PySide6.QtWidgets import QApplication
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        self.assertIn("screen", BLEND_MODES)

        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        self.assertGreaterEqual(win.stage_display_combo.count(), 1)
        self.assertGreaterEqual(win.surface_editor.blend_combo.findText("screen"), 0)

        # Distinct highlighting: standby vs running vs paused
        c0 = win.engine.show.cues[0]
        c1 = win.engine.show.cues[1]
        bg_standby = win.cue_model.data(win.cue_model.index(0, 1), Qt.BackgroundRole)
        win.engine.go()
        bg_running = win.cue_model.data(win.cue_model.index(0, 1), Qt.BackgroundRole)
        bg_next_standby = win.cue_model.data(win.cue_model.index(1, 1), Qt.BackgroundRole)
        self.assertNotEqual(bg_standby.name(), bg_running.name())
        self.assertNotEqual(bg_running.name(), bg_next_standby.name())

        # Render test pattern + screen blend + vignette cleanly
        surf = win.engine.show.surfaces[0]
        surf.vignette["enabled"] = True
        win.video.set_test_pattern(True)
        canvas = QImage(320, 180, QImage.Format_RGBA8888)
        p = QPainter(canvas)
        paint_surfaces_onto_qpainter(p, QRectF(canvas.rect()), win.engine.show, win.video, include_audition=True)
        p.end()

        # Drag-and-drop replace on Select Video button
        with tempfile.TemporaryDirectory() as tmp:
            vc = VideoCue(number="99", name="OldVid", file_path="old.mp4")
            win.engine.show.cues.append(vc)
            win.surface_editor.bind_cue(vc)
            new_mp4 = Path(tmp) / "replacement.mp4"
            new_mp4.write_bytes(b"")
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(new_mp4))])
            ev = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
            win.surface_editor.browse_video_btn.dropEvent(ev)
            self.assertIn("replacement.mp4", vc.file_path or "")

        win.close()

    def test_video_preview_frame_and_resolution_reencode(self) -> None:
        cmd = build_h264_transcode_command("/tmp/in.mov", "/tmp/out.mp4", resolution=(1280, 720), crf=20, deinterlace=True)
        self.assertIn("yadif,scale=1280:720:force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2", cmd)
        self.assertIn("20", cmd)

        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            self.skipTest("ffmpeg not installed on host")

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        _app = QApplication.instance() or QApplication([])

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "clip.mp4"
            subprocess.run(
                [ffmpeg_bin, "-y", "-f", "lavfi", "-i", "testsrc=duration=0.4:size=640x360:rate=15", str(src)],
                capture_output=True,
                check=False,
            )
            if not src.exists():
                self.skipTest("Could not synthesize test clip")

            # Verify VideoStageManager seeds real frame image (not filename placeholder)
            vc = VideoCue(number="1", name="Clip", file_path=str(src))
            mgr = VideoStageManager(Show(cues=[vc]))
            mgr.start_video_cue(vc)
            layers = mgr.snapshot_layers()
            self.assertEqual(len(layers), 1)
            self.assertIsNotNone(layers[0].image)
            self.assertEqual(layers[0].image.width(), 640)
            mgr.stop_cue(vc.id)

            # Verify resolution re-encode produces 1280x720 H.264
            ok, out_p, _msg = transcode_to_h264(src, project_root=tmp, resolution=(1280, 720), crf=20)
            self.assertTrue(ok)
            self.assertIsNotNone(out_p)
            probe = probe_media(out_p)
            self.assertEqual(probe.codec, "h264")
            self.assertEqual((probe.width, probe.height), (1280, 720))

    def test_single_display_stage_output_auto_opens_on_visual_cue_and_uses_paintgl(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from core.show_model import TextCue
        from media.video_gl import StageOutputWindow
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        self.assertIn("paintGL", StageOutputWindow.__dict__)

        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win.engine.show.settings.go_debounce_ms = 0
        # Compact 2-row toolbar keeps minimum window width reasonable (not extra wide)
        self.assertLessEqual(win.minimumSizeHint().width(), 1200)
        # On 1-screen headless/laptop setup, surface display_index clamps to 0 and Windowed mode is offered
        self.assertEqual(win.surface_editor.current_display_index(), 0)
        self.assertEqual(win.stage_mode_combo.count(), 2)

        # Firing a visual cue with display_mode='fullscreen' overrides to Fullscreen cleanly
        tc = TextCue(number="10", name="Stage Title", text_content="HELLO", display_mode="fullscreen")
        win.engine.show.cues.insert(0, tc)
        win.cue_model.refresh_all()
        win.engine.set_standby(tc.id)
        win.cue_table.selectRow(0)
        win._trigger_go()
        self.assertTrue(win.stage_btn.isChecked())
        self.assertEqual(win.stage_mode_combo.currentText(), "Fullscreen")
        self.assertIsNotNone(win.stage_window)
        self.assertTrue(win.stage_window.isVisible())
        self.assertEqual(win.stage_window.display_index, 0)

        # Per-cue display_mode='windowed' switches back to Windowed when fired
        tc2 = TextCue(number="11", name="Windowed Title", text_content="WIN", display_mode="windowed")
        win.engine.show.cues.insert(0, tc2)
        win.cue_model.refresh_all()
        win.engine.set_standby(tc2.id)
        win.cue_table.selectRow(0)
        win._trigger_go()
        self.assertEqual(win.stage_mode_combo.currentText(), "Windowed")
        win.close()


if __name__ == "__main__":
    unittest.main()
