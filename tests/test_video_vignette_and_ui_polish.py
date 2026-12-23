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
        win._add_cue("light")
        win._add_cue("light")
        c0 = win.engine.show.cues[0]
        c1 = win.engine.show.cues[1]
        c0.duration_ms = 2000
        c1.duration_ms = 2000
        win.engine.set_standby(c0.id)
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
        self.assertTrue(win.stage_window is not None and win.stage_window.isVisible())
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

    def test_subdivided_nxm_mesh_warping_has_no_tears(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtWidgets import QApplication
        from core.show_model import ImageCue
        from media.video_gl import subdivide_grid_axis

        _app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "solid.png"
            src_img = QImage(128, 72, QImage.Format_RGBA8888)
            src_img.fill(QColor("#50C878"))
            src_img.save(str(png))

            surf = ProjectionSurface()
            surf.control_points = subdivide_grid_axis(surf.control_points, 3, 3)
            # Push interior point strongly toward upper-right to create non-planar / concave cells
            surf.control_points[1][1]["x"] = 0.72
            surf.control_points[1][1]["y"] = 0.28
            surf.control_points[0][1]["y"] = 0.14

            cue = ImageCue(number="1", name="WarpImg", file_path=str(png), surface_id=surf.id)
            show = Show(surfaces=[surf], cues=[cue])
            mgr = VideoStageManager(show)
            mgr.configure(show, project_root=tmp)
            self.assertTrue(mgr.start_image_cue(cue))

            canvas = QImage(320, 180, QImage.Format_RGBA8888)
            p = QPainter(canvas)
            paint_surfaces_onto_qpainter(p, QRectF(canvas.rect()), show, mgr, include_audition=True)
            p.end()

            # Check multiple interior pixels around shifted centroid (no torn black quads)
            for px, py in ((160, 90), (220, 52), (100, 120), (240, 130)):
                col = canvas.pixelColor(px, py)
                self.assertGreater(col.green(), 150, f"Tear/hole detected at ({px},{py}): {col.name()}")

    def test_video_image_crossfade_layer_order_transforms_crop_and_ui(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QApplication
        from core.show_model import ImageCue
        from media.video_gl import transform_layer_image
        from ui.surface_editor import SurfaceEditorWidget

        _app = QApplication.instance() or QApplication([])
        img = QImage(100, 100, QImage.Format_RGBA8888)
        img.fill(QColor("#FF4040"))

        # Crop left 30% & translate right 20%
        cropped = transform_layer_image(img, crop_left=0.30, translate_x=0.20)
        self.assertEqual(cropped.pixelColor(10, 50).alpha(), 0)
        self.assertGreater(cropped.pixelColor(70, 50).red(), 200)

        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "bg.png"
            p2 = Path(tmp) / "fg.png"
            img.save(str(p1))
            img.save(str(p2))

            c1 = ImageCue(number="1", name="BG", file_path=str(p1), z_order=0, opacity=1.0)
            c2 = ImageCue(number="2", name="FG", file_path=str(p2), z_order=5, fade_in_ms=500, opacity=0.8)
            c_low = ImageCue(number="3", name="Under", file_path=str(p1), z_order=-2)
            show = Show(cues=[c1, c2, c_low])
            mgr = VideoStageManager(show)
            mgr.configure(show, project_root=tmp)

            mgr.start_image_cue(c1)
            mgr.start_image_cue(c_low)
            mgr.start_image_cue(c2)  # fades c1 out while c2 fades in; z_order sorts -2, 0, 5
            layers = mgr.snapshot_layers()
            self.assertEqual([l.cue_id for l in layers], [c_low.id, c1.id, c2.id])
            self.assertIsNotNone(mgr._layers[c1.id].active_fade)
            self.assertTrue(mgr._layers[c1.id].active_fade.stop_when_done)
            self.assertAlmostEqual(mgr._layers[c2.id].current_opacity, 0.0, places=3)

            # Fast-forward past 500ms crossfade
            mgr._layers[c1.id].active_fade.start_ns -= 600_000_000
            mgr._layers[c2.id].active_fade.start_ns -= 600_000_000
            mgr.tick()
            self.assertNotIn(c1.id, mgr._layers)
            self.assertAlmostEqual(mgr._layers[c2.id].current_opacity, 0.8, places=2)

            # UI SurfaceEditor controls test
            ed = SurfaceEditorWidget(mgr)
            ed.bind_show(show, project_root=Path(tmp))
            ed.bind_cue(c2)
            self.assertEqual(len(ed._vig_labels), 9)  # 9 distinct individually-labeled vignette sliders

            ed.opacity_slider.setValue(65)
            self.assertAlmostEqual(c2.opacity, 0.65, places=2)
            ed.fade_in_edit.setText("12.5")
            ed.fade_in_edit.editingFinished.emit()
            self.assertEqual(c2.fade_in_ms, 12500)
            ed.fade_out_edit.setText("2.5")
            ed.fade_out_edit.editingFinished.emit()
            self.assertEqual(c2.fade_out_ms, 2500)
            self.assertLessEqual(ed.vig_size_sl.maximum(), 100)
            self.assertLessEqual(ed.vig_width_sl.maximum(), 100)
            ed.z_order_spin.setValue(7)
            self.assertEqual(c2.z_order, 7)
            ed.lock_ratio_chk.setChecked(True)
            ed.scale_x_sl.setValue(150)
            self.assertEqual(ed.scale_y_sl.value(), 150)
            ed.lock_ratio_chk.setChecked(False)
            ed.scale_y_sl.setValue(80)
            self.assertAlmostEqual(c2.scale_x, 1.5, places=2)
            self.assertAlmostEqual(c2.scale_y, 0.8, places=2)
            ed.trans_x_sl.setValue(25)
            ed.trans_y_sl.setValue(-15)
            self.assertAlmostEqual(c2.translate_x, 0.25, places=2)
            self.assertAlmostEqual(c2.translate_y, -0.15, places=2)
            ed.rotate_sl.setValue(45)
            ed.flip_h_chk.setChecked(True)
            ed.crop_top_sl.setValue(12)
            ed.crop_right_sl.setValue(18)
            self.assertEqual(c2.rotation_deg, 45.0)
            self.assertTrue(c2.flip_h)
            self.assertAlmostEqual(c2.crop_top, 0.12, places=2)
            self.assertAlmostEqual(c2.crop_right, 0.18, places=2)

    def test_stage_auto_close_cursor_bundle_export_and_light_popout(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import zipfile
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QApplication
        from core.show_model import ImageCue, LightCue
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)

        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "stage_test.png"
            img = QImage(32, 32, QImage.Format_RGBA8888)
            img.fill(QColor("#50C878"))
            img.save(str(png))

            ic = ImageCue(number="80", name="AutoHide", file_path=str(png), duration_ms=100, fade_out_ms=50)
            win.engine.show.cues.insert(0, ic)
            win.cue_model.refresh_all()
            win.engine.set_standby(ic.id)
            win.cue_table.selectRow(0)
            win.engine.show.settings.go_debounce_ms = 0
            win._trigger_go()
            self.assertIsNotNone(win.stage_window)
            self.assertEqual(win.stage_window.cursor().shape(), Qt.BlankCursor)
            self.assertTrue(win.stage_window is not None and win.stage_window.isVisible())

            # Complete visual cue -> StageOutputWindow hides automatically
            win.engine.stop_cue(ic.id)
            self.assertFalse(win.stage_window is not None and win.stage_window.isVisible())

            # Firing visual cue then double-Esc panic (hard_blackout) ALSO exits fullscreen & hides StageOutputWindow
            win.engine.set_standby(ic.id)
            win.cue_table.selectRow(0)
            win._trigger_go()
            self.assertTrue(win.stage_window is not None and win.stage_window.isVisible())
            win.engine.panic()
            win.engine.panic()
            self.assertFalse(win.stage_window is not None and win.stage_window.isVisible())

            # Offline ImageCue renders inside StagePreviewWidget (even when not playing live)
            win.surface_editor.bind_cue(ic)
            self.assertIsNotNone(win.surface_editor.preview_widget._preview_image)

            # Test CueEngine.tick() auto fade_out_ms (FadeCurve import & execution)
            t_clk = 1_000_000_000
            ic_fo = ImageCue(number="82", name="AutoFadeOut", file_path=str(png), duration_ms=100, fade_out_ms=40)
            win.engine.show.cues.insert(0, ic_fo)
            win.cue_model.refresh_all()
            win.engine._clock_ns = lambda: t_clk
            win.engine.trigger_out_of_band(ic_fo.id)
            t_clk += 70 * 1_000_000
            win.engine.tick(t_clk)
            self.assertTrue(win.engine.get_runtime(ic_fo.id).fade_out_started)
            self.assertIsNotNone(win.video._layers[ic_fo.id].active_fade)
            win.engine.stop_cue(ic_fo.id)

            # Export show bundle includes .cueshow + media file
            bundle_zip = Path(tmp) / "portable.zip"
            copied = win.export_show_bundle(bundle_zip)
            self.assertGreaterEqual(copied, 1)
            with zipfile.ZipFile(bundle_zip, "r") as zf:
                names = zf.namelist()
                self.assertTrue(any(n.endswith(".cueshow") for n in names))
                self.assertTrue(any(n == "media/stage_test.png" for n in names))

        # External Light Fixtures & Groups window + Update Cue + Export
        lc = LightCue(number="81", name="LX")
        win.light_inspector.bind_cue(lc)
        win.light_inspector._open_fixtures_groups_window()
        self.assertIsNotNone(win.light_inspector._popout_dlg)
        self.assertTrue(win.light_inspector._popout_dlg.isVisible())
        win.light_inspector._dimmer_slider.setValue(200)
        self.assertTrue(win.light_inspector.update_current_cue_from_controls())
        win.light_inspector._popout_dlg.close()
        win.close()

    def test_alpha_image_rotation_aspect_and_proxy_cache_path(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QApplication
        from media.video_gl import proxy_video_path, transform_layer_image

        _app = QApplication.instance() or QApplication([])
        # Square opaque red box on transparent alpha canvas rotated 45 deg inside 16:9 target_aspect
        img = QImage(200, 200, QImage.Format_RGBA8888)
        img.fill(QColor(0, 0, 0, 0))
        for y in range(60, 140):
            for x in range(60, 140):
                img.setPixelColor(x, y, QColor(255, 0, 0, 255))

        out = transform_layer_image(img, rotation_deg=45.0, target_aspect=16.0 / 9.0)
        self.assertAlmostEqual(out.width() / out.height(), 16.0 / 9.0, delta=0.05)

        # Measure bounding box of opaque pixels in rotated 16:9 canvas: width ~= height (not 16:9 stretched)
        xs = [x for y in range(out.height()) for x in range(out.width()) if out.pixelColor(x, y).alpha() > 128]
        ys = [y for y in range(out.height()) for x in range(out.width()) if out.pixelColor(x, y).alpha() > 128]
        bw = max(xs) - min(xs)
        bh = max(ys) - min(ys)
        self.assertAlmostEqual(bw / max(1, bh), 1.0, delta=0.12)

        with tempfile.TemporaryDirectory() as tmp:
            px = proxy_video_path(Path(tmp) / "clip.mov", project_root=tmp)
            self.assertIn(".showcue_cache", str(px))
            self.assertTrue(str(px).endswith("_proxy.mp4"))

    def test_oversized_image_probe_resize_and_half_opacity_no_crisscross(self) -> None:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        from core.show_model import ImageCue, ProjectionSurface, Show
        from media.transcoder import exceeds_1080p, probe_media, resize_image_file
        from media.video_gl import VideoStageManager, paint_surfaces_onto_qpainter

        with tempfile.TemporaryDirectory() as tmp:
            big_p = Path(tmp) / "4k.png"
            big_img = QImage(3840, 2160, QImage.Format_RGBA8888)
            big_img.fill(QColor(200, 100, 50, 255))
            self.assertTrue(big_img.save(str(big_p)))

            probe = probe_media(big_p)
            self.assertEqual((probe.width, probe.height), (3840, 2160))
            self.assertTrue(exceeds_1080p(probe.width, probe.height))
            self.assertFalse(exceeds_1080p(1920, 1080))

            ok, out_p, _msg = resize_image_file(big_p, project_root=tmp, max_size=(1280, 720))
            self.assertTrue(ok)
            self.assertIsNotNone(out_p)
            out_probe = probe_media(out_p)
            self.assertEqual((out_probe.width, out_probe.height), (1280, 720))

        # Warped surface at 50% opacity must render uniformly without dark crisscrossing seams
        with tempfile.TemporaryDirectory() as tmp2:
            flat_p = Path(tmp2) / "flat.png"
            flat = QImage(200, 200, QImage.Format_RGBA8888)
            flat.fill(QColor(255, 255, 255, 255))
            self.assertTrue(flat.save(str(flat_p)))

            show = Show()
            surf = ProjectionSurface(id="s1", name="Main")
            surf.control_points[0][0]["x"] = 0.02  # force non-rectangular warp mesh path
            show.surfaces = [surf]
            cue = ImageCue(number="1", name="Img", file_path=str(flat_p), surface_id="s1", opacity=0.5)
            show.cues = [cue]

            mgr = VideoStageManager(show=show)
            self.assertTrue(mgr.start_image_cue(cue))

            canvas = QImage(200, 200, QImage.Format_RGBA8888)
            canvas.fill(QColor(0, 0, 0, 255))
            p = QPainter(canvas)
            paint_surfaces_onto_qpainter(p, QRectF(0, 0, 200, 200), show, mgr)
            p.end()

            # Interior pixels should all be ~127-128 (no double-blended ~191 or dark seam lines)
            samples = [canvas.pixelColor(x, y).red() for x in range(40, 160, 10) for y in range(40, 160, 10)]
            self.assertTrue(all(120 <= v <= 135 for v in samples), f"Unexpected seam variance: {set(samples)}")


if __name__ == "__main__":
    unittest.main()
