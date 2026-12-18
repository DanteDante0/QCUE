"""Tests for Waveform .showcue_cache/ .peaks, GStreamer dynamic bypass, FadeCue, and Devamp."""

import math
import os
import stat
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from core.show_model import AudioCue, FadeCurve, Show
from media.audio_engine import (
    AudioEngine,
    build_gst_pipeline_string,
    db_to_linear,
    discover_audio_output_devices,
    interpolate_pan,
    interpolate_volume_db,
)
from media.waveform import extract_peaks, peaks_cache_path


def _write_test_wav(path: Path, freq_hz: float = 440.0, duration_s: float = 0.5, sr: int = 8000) -> None:
    n = int(duration_s * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        samples = [
            int(16000 * math.sin(2.0 * math.pi * freq_hz * (i / sr)))
            for i in range(n)
        ]
        wf.writeframes(struct.pack(f"<{n}h", *samples))


class AudioAndWaveformTests(unittest.TestCase):
    def test_peaks_cache_in_project_dir_even_on_readonly_media(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media_dir = root / "ro_media"
            media_dir.mkdir()
            wav_path = media_dir / "tone.wav"
            _write_test_wav(wav_path)
            os.chmod(wav_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            os.chmod(media_dir, stat.S_IRUSR | stat.S_IXUSR)
            try:
                wf = extract_peaks(wav_path, project_root=root, target_bins=128)
                cache = peaks_cache_path(wav_path, project_root=root)
                self.assertTrue(cache.exists())
                self.assertIn(".showcue_cache", str(cache))
                self.assertGreater(wf.duration_ms, 400)
                self.assertGreater(float(wf.maxs.max()), 0.3)
            finally:
                os.chmod(media_dir, stat.S_IRWXU)
                os.chmod(wav_path, stat.S_IRWXU)

    def test_dynamic_dsp_bypass_pipeline_string(self) -> None:
        cue = AudioCue(name="Bypass Test", file_path="tone.wav")
        minimal = build_gst_pipeline_string(cue, "/tmp/tone.wav")
        self.assertIn("audio/x-raw,format=F32LE", minimal)
        from media.audio_engine import GST_AVAILABLE, Gst
        if not GST_AVAILABLE or Gst.ElementFactory.find("pitch"):
            self.assertIn("pitch name=cue_pitch", minimal)  # always present for real-time speed changes
        self.assertIn("equalizer-nbands num-bands=5 name=cue_eq", minimal)
        self.assertIn("identity name=cue_limiter", minimal)
        self.assertIn("volume name=cue_comp_gain volume=1.0000", minimal)
        self.assertNotIn("audiomixer", minimal)
        self.assertIn("audioecho name=cue_delay max-delay=2000000000 delay=1000000 intensity=0.000 feedback=0.000", minimal)
        self.assertIn("freeverb name=cue_reverb room-size=0.500 damping=0.500 level=0.000", minimal)

        cue.fx["hpf"]["enabled"] = True
        cue.fx["eq_bands"][0]["enabled"] = True
        cue.fx["eq_bands"][0]["gain_db"] = 3.0
        cue.fx["compressor"]["enabled"] = True
        cue.fx["compressor"]["makeup_db"] = 12.0
        cue.fx["delay"]["enabled"] = True
        cue.fx["reverb"]["enabled"] = True
        full = build_gst_pipeline_string(cue, "/tmp/tone.wav")
        self.assertIn("audiocheblimit name=cue_hpf", full)
        self.assertIn("equalizer-nbands num-bands=5 name=cue_eq", full)
        self.assertIn("identity name=cue_limiter", full)
        self.assertIn("volume name=cue_comp_gain volume=3.9811", full)
        self.assertIn("audioecho name=cue_delay", full)
        self.assertIn("freeverb name=cue_reverb", full)

    def test_volume_interpolation_fade_and_devamp(self) -> None:
        pts = [
            {"time_ms": 0, "db_value": 0.0, "curve": "linear"},
            {"time_ms": 1000, "db_value": -12.0, "curve": "s_curve"},
        ]
        self.assertAlmostEqual(interpolate_volume_db(pts, 500.0), -6.0, places=2)
        self.assertAlmostEqual(db_to_linear(-60.0), 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "loop.wav"
            _write_test_wav(wav, duration_s=1.0)
            cue = AudioCue(
                name="Vamp",
                file_path="loop.wav",
                duration_ms=2000,
                loop_enabled=True,
                loop_count=-1,
                slices=[{"time_ms": 400, "label": "Exit", "loop": True}],
            )
            eng = AudioEngine()
            from core.show_model import Show

            show = Show(cues=[cue])
            eng.configure(show, project_root=tmp)
            self.assertTrue(eng.start_cue(cue))
            self.assertTrue(eng.start_fade(cue.id, target_db=-24.0, duration_ms=100, curve=FadeCurve.LINEAR.value))
            self.assertTrue(eng.arm_devamp(cue.id))
            # Advance fake monotonic time past 400ms slice boundary
            h = eng._handles[cue.id]
            h.started_ns -= 500_000_000
            exited = eng.tick_50hz()
            self.assertIn(cue.id, exited)

    def test_playback_rate_tempo_vs_pitch_and_finite_loops(self) -> None:
        from media.audio_engine import GST_AVAILABLE, Gst
        has_pitch = (not GST_AVAILABLE) or bool(Gst.ElementFactory.find("pitch"))

        # preserve_pitch=True -> tempo=1.5000, rate=1.0000
        cue_tp = AudioCue(name="Speed Keep Pitch", file_path="tone.wav", playback_rate=1.5, preserve_pitch=True)
        s_tp = build_gst_pipeline_string(cue_tp, "/tmp/tone.wav")
        if has_pitch:
            self.assertIn("tempo=1.5000", s_tp)
            self.assertIn("rate=1.0000", s_tp)
            self.assertIn("pitch=1.0000", s_tp)

        # preserve_pitch=False -> rate=1.5000, tempo=1.0000, pitch=1.0000 (varispeed)
        cue_vs = AudioCue(name="Varispeed", file_path="tone.wav", playback_rate=1.5, preserve_pitch=False)
        s_vs = build_gst_pipeline_string(cue_vs, "/tmp/tone.wav")
        if has_pitch:
            self.assertIn("rate=1.5000", s_vs)
            self.assertIn("tempo=1.0000", s_vs)
            self.assertIn("pitch=1.0000", s_vs)

        # Finite loop count (loop_count=2) vs infinite (-1)
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "short.wav"
            _write_test_wav(wav, duration_s=0.2)
            cue_loop = AudioCue(
                name="FiniteLoop",
                file_path="short.wav",
                duration_ms=200,
                end_time_ms=200,
                loop_enabled=True,
                loop_count=2,
            )
            from core.show_model import Show

            eos_calls: list[str] = []
            eng = AudioEngine(Show(cues=[cue_loop]))
            eng.configure(Show(cues=[cue_loop]), project_root=tmp)
            eng.set_callbacks(on_eos=lambda cid: eos_calls.append(cid))
            eng.start_cue(cue_loop)
            h = eng._handles[cue_loop.id]
            for _ in range(2):
                h.started_ns -= 250_000_000
                eng.tick_50hz()
                self.assertEqual(h.state, "PLAYING")
            h.started_ns -= 250_000_000
            eng.tick_50hz()
            self.assertEqual(h.state, "STOPPED")
            self.assertEqual(eos_calls, [cue_loop.id])

            # Scrubbing / seek_ms updates paused_pos_ms
            eng.start_cue(cue_loop)
            eng.seek_ms(cue_loop.id, 125.0)
            self.assertAlmostEqual(eng.query_position_ms(cue_loop.id), 125.0, delta=25.0)

    def test_parametric_eq_big_trim_handles_and_scrub_mode(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import AudioInspectorWidget, evaluate_eq_response_db

        _app = QApplication.instance() or QApplication([])
        cue = AudioCue(name="EQ UI", file_path="tone.wav", duration_ms=10000, end_time_ms=10000)
        cue.fx["eq_bands"][2]["enabled"] = True
        cue.fx["eq_bands"][2]["freq_hz"] = 1000.0
        cue.fx["eq_bands"][2]["gain_db"] = 9.0
        cue.fx["hpf"]["enabled"] = True
        cue.fx["hpf"]["freq_hz"] = 100.0

        self.assertGreater(evaluate_eq_response_db(cue.fx, 1000.0), 8.0)
        self.assertLess(evaluate_eq_response_db(cue.fx, 25.0), -10.0)

        eng = AudioEngine()
        insp = AudioInspectorWidget(eng)
        insp.resize(900, 320)
        insp.bind_cue(cue)

        # Verify big trim handles have usable dimensions (>=16x22)
        sr, er = insp.waveform.trim_handle_rects()
        self.assertGreaterEqual(sr.width(), 16)
        self.assertGreaterEqual(sr.height(), 22)
        self.assertGreaterEqual(er.width(), 16)

        # In default mode (edit_vol_chk unchecked), clicking middle of waveform scrubs without adding volume dots
        dots_before = len(cue.volume_points)
        scrub_hits: list[float] = []
        insp.waveform.scrub_requested.connect(lambda ms: scrub_hits.append(ms))
        mid = QPointF(insp.waveform.width() * 0.5, insp.waveform.height() * 0.5)
        ev = QMouseEvent(QMouseEvent.MouseButtonPress, mid, mid, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        insp.waveform.mousePressEvent(ev)
        self.assertEqual(len(cue.volume_points), dots_before)
        self.assertEqual(len(scrub_hits), 1)

        # Enabling Edit Volume Dots allows adding a volume dot on click
        insp.edit_vol_chk.setChecked(True)
        insp.waveform.mousePressEvent(ev)
        self.assertEqual(len(cue.volume_points), dots_before + 1)

        # Loop Infinite vs finite count sync
        insp.loop_chk.setChecked(True)
        insp.loop_inf_chk.setChecked(False)
        insp.loop_count_spin.setValue(4)
        self.assertEqual(cue.loop_count, 4)
        insp.loop_inf_chk.setChecked(True)
        self.assertEqual(cue.loop_count, -1)

        # Verify dedicated audio effect tabs (HPF/LPF integrated directly inside EQ tab + Sends & Routing)
        tab_names = [insp.dsp_tabs.tabText(i) for i in range(insp.dsp_tabs.count())]
        self.assertEqual(tab_names, ["EQ", "Pitch", "Comp", "Delay", "Reverb", "Sends & Routing"])
        self.assertTrue(insp.dsp_tabs.widget(0).isAncestorOf(insp.hpf_chk))
        self.assertTrue(insp.dsp_tabs.widget(0).isAncestorOf(insp.lpf_chk))

    def test_pan_interpolation_pipeline_and_yellow_pan_dots(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import AudioInspectorWidget

        _app = QApplication.instance() or QApplication([])
        cue = AudioCue(
            name="PanCue",
            file_path="/tmp/test.wav",
            duration_ms=4000,
            end_time_ms=4000,
            pan_points=[{"time_ms": 0, "pan": -1.0}, {"time_ms": 4000, "pan": 1.0}],
        )
        self.assertAlmostEqual(interpolate_pan(cue.pan_points, 0.0), -1.0)
        self.assertAlmostEqual(interpolate_pan(cue.pan_points, 2000.0), 0.0)
        self.assertAlmostEqual(interpolate_pan(cue.pan_points, 4000.0), 1.0)

        pstr = build_gst_pipeline_string(cue, "/tmp/test.wav")
        self.assertIn("audiopanorama name=cue_pan", pstr)

        insp = AudioInspectorWidget(AudioEngine())
        insp.resize(900, 320)
        insp.bind_cue(cue)

        insp.edit_vol_chk.setChecked(True)
        insp.edit_pan_chk.setChecked(True)
        self.assertFalse(insp.edit_vol_chk.isChecked())
        self.assertTrue(insp.waveform._edit_pan_mode)

        pan_before = len(cue.pan_points)
        top_pt = QPointF(insp.waveform.width() * 0.25, 16.0)
        ev = QMouseEvent(QMouseEvent.MouseButtonPress, top_pt, top_pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        insp.waveform.mousePressEvent(ev)
        self.assertEqual(len(cue.pan_points), pan_before + 1)
        self.assertGreater(cue.pan_points[1]["pan"], 0.8)

    def test_mix_sends_tee_pipeline_and_output_device_routing_panel(self) -> None:
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import AudioInspectorWidget

        _app = QApplication.instance() or QApplication([])
        devs = discover_audio_output_devices()
        self.assertGreaterEqual(len(devs), 1)
        self.assertEqual(devs[0][0], "default")

        show = Show()
        self.assertEqual(list(show.settings.audio_buses.keys()), ["Main L/R"])
        show.settings.audio_buses["Stage Monitor"] = "default"
        show.settings.audio_buses["Aux 1 (USB/HP)"] = "alsa_output.usb-headset"
        cue = AudioCue(
            name="RoutedCue",
            file_path="/tmp/test.wav",
            output_bus="Main L/R",
            mix_sends=[{"bus": "Aux 1 (USB/HP)", "enabled": True, "gain_db": -6.0}],
        )
        show.cues.append(cue)

        pstr = build_gst_pipeline_string(cue, "/tmp/test.wav", bus_devices=show.settings.audio_buses)
        self.assertIn("tee name=cue_tee", pstr)
        self.assertIn("volume name=cue_send_0", pstr)

        from unittest.mock import MagicMock, patch
        import media.audio_engine as ae

        fake_gst = MagicMock()
        fake_gst.ElementFactory.find.return_value = object()
        with patch.object(ae, "GST_AVAILABLE", True), patch.object(ae, "Gst", fake_gst, create=True):
            pw_str = build_gst_pipeline_string(cue, "/tmp/test.wav", bus_devices=show.settings.audio_buses)
            self.assertIn('pulsesink device="alsa_output.usb-headset"', pw_str)
            self.assertIn("audio/x-raw ! audioconvert ! audioresample ! audio/x-raw,format=F32LE,channels=2", pw_str)

        insp = AudioInspectorWidget(AudioEngine(show))
        insp.bind_show(show)
        insp.bind_cue(cue)
        self.assertIn("Aux 1 (USB/HP)", insp._send_rows)
        self.assertIn("Aux 1 (USB/HP)", insp._bus_device_combos)

        chk, slider, lbl = insp._send_rows["Aux 1 (USB/HP)"]
        self.assertTrue(chk.isChecked())
        slider.setValue(3)
        self.assertEqual(lbl.text(), "+3 dB")
        aux_entries = [s for s in cue.mix_sends if s["bus"] == "Aux 1 (USB/HP)"]
        self.assertEqual(aux_entries[0]["gain_db"], 3.0)

        combo = insp._bus_device_combos["Stage Monitor"]
        combo.addItem("USB Mixer 1", "usb-mixer-1")
        idx = combo.findData("usb-mixer-1")
        combo.setCurrentIndex(idx)
        self.assertEqual(show.settings.audio_buses["Stage Monitor"], "usb-mixer-1")

    def test_scrub_before_play_preserves_offset_without_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "pre_scrub.wav"
            _write_test_wav(wav, duration_s=1.0)
            cue = AudioCue(name="PreScrub", file_path="pre_scrub.wav", duration_ms=1000, end_time_ms=1000)
            from core.show_model import Show

            show = Show(cues=[cue])
            eng = AudioEngine(show)
            eng.configure(show, project_root=tmp)

            # Scrub BEFORE playing or loading (never touches un-prerolled GStreamer seek)
            eng.seek_ms(cue.id, 450.0)
            self.assertEqual(eng._handles[cue.id].pending_seek_ms, 450.0)
            self.assertTrue(eng.start_cue(cue))
            self.assertIsNone(eng._handles[cue.id].pending_seek_ms)
            self.assertGreaterEqual(eng.query_position_ms(cue.id), 440.0)

    def test_dot_labels_and_unselectable_trim_handles_in_edit_modes(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import (
            AudioInspectorWidget,
            format_pan_dot_label,
            format_volume_dot_label,
        )

        self.assertEqual(format_volume_dot_label(-6.5), "-6.5 dB")
        self.assertEqual(format_volume_dot_label(0.0), "+0.0 dB")
        self.assertEqual(format_pan_dot_label(0.0), "0% C")
        self.assertEqual(format_pan_dot_label(-0.5), "50% L")
        self.assertEqual(format_pan_dot_label(1.0), "100% R")

        _app = QApplication.instance() or QApplication([])
        cue = AudioCue(
            name="EdgeDots",
            file_path="/tmp/test.wav",
            start_time_ms=0,
            end_time_ms=4000,
            duration_ms=4000,
            volume_points=[
                {"time_ms": 0, "db_value": 0.0, "curve": "linear"},
                {"time_ms": 4000, "db_value": -3.0, "curve": "linear"},
            ],
            pan_points=[
                {"time_ms": 0, "pan": -0.5, "curve": "linear"},
                {"time_ms": 4000, "pan": 0.5, "curve": "linear"},
            ],
        )
        insp = AudioInspectorWidget(AudioEngine())
        insp.resize(900, 320)
        insp.waveform.resize(400, 200)
        insp.bind_cue(cue)

        wf = insp.waveform
        # Normally x=0 hits the start trim handle
        self.assertEqual(wf._hit_trim_handle(QPointF(2.0, wf._db_to_y(0.0))), "start")

        # In Edit Volume Dots mode, start/end trim handles are unselectable so edge dots move cleanly
        insp.edit_vol_chk.setChecked(True)
        self.assertIsNone(wf._hit_trim_handle(QPointF(2.0, wf._db_to_y(0.0))))
        edge_pos = QPointF(0.0, wf._db_to_y(0.0))
        dest_pos = QPointF(80.0, wf._db_to_y(-12.0))
        wf.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, edge_pos, edge_pos, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        wf.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, dest_pos, dest_pos, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        wf.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, dest_pos, dest_pos, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertEqual(cue.start_time_ms, 0)
        self.assertGreater(cue.volume_points[0]["time_ms"], 500)
        self.assertLess(cue.volume_points[0]["db_value"], -8.0)

        # In Edit Pan Dots mode, end trim handle at x=w is unselectable so last pan dot moves cleanly
        insp.edit_pan_chk.setChecked(True)
        end_pos = QPointF(float(wf.width()), wf._pan_to_y(0.5))
        pan_dest = QPointF(float(wf.width() - 80), wf._pan_to_y(-0.8))
        self.assertIsNone(wf._hit_trim_handle(end_pos))
        wf.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, end_pos, end_pos, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        wf.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, pan_dest, pan_dest, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        wf.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, pan_dest, pan_dest, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertEqual(cue.end_time_ms, 4000)
        self.assertLess(cue.pan_points[-1]["time_ms"], 3500)
        self.assertLess(cue.pan_points[-1]["pan"], -0.4)

    def test_crossfade_loop_engine_overlap_and_inspector_controls(self) -> None:
        from PySide6.QtWidgets import QApplication
        from media.audio_engine import compute_loop_crossfade_gain
        from ui.waveform_widget import AudioInspectorWidget

        self.assertAlmostEqual(compute_loop_crossfade_gain(0.0, 0.0, 1000.0, 200.0, fade_in_ms=200.0), 0.0, places=3)
        self.assertAlmostEqual(compute_loop_crossfade_gain(200.0, 0.0, 1000.0, 200.0, fade_in_ms=200.0), 1.0, places=3)
        self.assertAlmostEqual(compute_loop_crossfade_gain(1000.0, 0.0, 1000.0, 200.0, is_outgoing_tail=True), 0.0, places=3)

        _app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "xfade.wav"
            _write_test_wav(wav, duration_s=1.0)
            cue = AudioCue(
                name="XfadeCue",
                file_path="xfade.wav",
                duration_ms=1000,
                start_time_ms=0,
                end_time_ms=1000,
                loop_enabled=True,
                loop_count=1,
                loop_crossfade_enabled=True,
                loop_crossfade_ms=250,
            )
            show = Show(cues=[cue])
            eng = AudioEngine(show)
            eng.configure(show, project_root=tmp)

            insp = AudioInspectorWidget(eng)
            insp.bind_show(show, project_root=Path(tmp))
            insp.bind_cue(cue)
            self.assertTrue(insp.loop_xfade_chk.isChecked())
            self.assertEqual(insp.loop_xfade_spin.value(), 250)
            insp.loop_xfade_spin.setValue(200)
            self.assertEqual(cue.loop_crossfade_ms, 200)

            t0 = 1_000_000_000_000
            self.assertTrue(eng.start_cue(cue, _now_ns=t0))
            # At 850ms (>= 1000 - 200), overlapping tail retires to _xfade_tails & new voice fades in
            eng.tick_50hz(t0 + 850 * 1_000_000)
            self.assertEqual(len(eng._xfade_tails), 1)
            self.assertEqual(eng._handles[cue.id].loops_completed, 1)
            self.assertEqual(eng._handles[cue.id].xfade_fadein_ms, 200.0)
            # At +200ms later (1050ms total), tail crossed end_ms and disposed cleanly
            eng.tick_50hz(t0 + 1050 * 1_000_000)
            self.assertEqual(len(eng._xfade_tails), 0)
            self.assertAlmostEqual(eng._handles[cue.id].xfade_gain, 1.0, places=3)

    def test_video_waveform_zoom_rightclick_unity_and_toggle_buttons(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication, QPushButton
        from core.show_model import VideoCue
        from ui.waveform_widget import AudioInspectorWidget

        _app = QApplication.instance() or QApplication([])
        vc = VideoCue(
            name="VidAudio",
            file_path="/tmp/video.mp4",
            duration_ms=10000,
            volume_points=[{"time_ms": 2000, "db_value": -18.0, "curve": "linear"}],
        )
        insp = AudioInspectorWidget(AudioEngine())
        insp.resize(900, 320)
        insp.waveform.resize(400, 200)
        insp.bind_cue(vc)

        # Toggle controls are interactive QPushButtons, not QCheckBoxes
        self.assertIsInstance(insp.loop_chk, QPushButton)
        self.assertIsInstance(insp.edit_vol_chk, QPushButton)
        self.assertTrue(insp.edit_vol_chk.isCheckable())

        # Zoom in / out / fit updates zoom factor and horizontal scrollbar
        insp.zoom_in_btn.click()
        self.assertGreater(insp.waveform._zoom, 1.2)
        self.assertTrue(insp.zoom_scroll.isEnabled())
        insp.zoom_fit_btn.click()
        self.assertAlmostEqual(insp.waveform._zoom, 1.0, places=2)
        self.assertFalse(insp.zoom_scroll.isEnabled())

        # Right-clicking the ONLY volume dot resets it back home to unity (0.0 dB)
        insp.edit_vol_chk.setChecked(True)
        dot_pos = QPointF(insp.waveform._ms_to_x(2000), insp.waveform._db_to_y(-18.0))
        ev = QMouseEvent(QMouseEvent.MouseButtonPress, dot_pos, dot_pos, Qt.RightButton, Qt.RightButton, Qt.NoModifier)
        insp.waveform.mousePressEvent(ev)
        self.assertEqual(len(vc.volume_points), 1)
        self.assertEqual(vc.volume_points[0]["db_value"], 0.0)

        # Middle-mouse drag pans zoomed waveform & right-click resets sliders to defaults
        insp.waveform.set_zoom(4.0, anchor_ms=5000.0)
        start_before = insp.waveform._view_start_ms
        p0 = QPointF(200.0, 100.0)
        p1 = QPointF(100.0, 100.0)
        insp.waveform.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, p0, p0, Qt.MiddleButton, Qt.MiddleButton, Qt.NoModifier))
        insp.waveform.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, p1, p1, Qt.NoButton, Qt.MiddleButton, Qt.NoModifier))
        insp.waveform.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, p1, p1, Qt.MiddleButton, Qt.NoButton, Qt.NoModifier))
        self.assertGreater(insp.waveform._view_start_ms, start_before)

        ac = AudioCue(name="PitchResetAudio", file_path="/tmp/test.wav")
        insp.bind_cue(ac)
        insp.pitch_slider.setValue(55)
        self.assertEqual(insp.pitch_slider.value(), 55)
        sp = QPointF(5.0, 5.0)
        from PySide6.QtWidgets import QApplication as _QApp
        _QApp.sendEvent(insp.pitch_slider, QMouseEvent(QMouseEvent.MouseButtonPress, sp, sp, Qt.RightButton, Qt.RightButton, Qt.NoModifier))
        self.assertEqual(insp.pitch_slider.value(), 0)

    def test_eq_enable_toggle_draggable_hpf_lpf_dots_and_comp_makeup(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import AudioInspectorWidget, evaluate_eq_response_db

        _app = QApplication.instance() or QApplication([])
        cue = AudioCue(name="EQComp", file_path="/tmp/test.wav")
        cue.fx["eq_bands"][2]["enabled"] = True
        cue.fx["eq_bands"][2]["freq_hz"] = 1000.0
        cue.fx["eq_bands"][2]["gain_db"] = 9.0

        insp = AudioInspectorWidget(AudioEngine())
        insp.resize(900, 340)
        insp.eq_widget.resize(320, 160)
        insp.bind_cue(cue)

        # EQ Enable toggle disables/enables 5-band EQ curve cleanly
        self.assertTrue(insp.eq_enable_btn.isChecked())
        self.assertGreater(evaluate_eq_response_db(cue.fx, 1000.0), 8.0)
        insp.eq_enable_btn.setChecked(False)
        self.assertFalse(cue.fx["eq_enabled"])
        self.assertAlmostEqual(evaluate_eq_response_db(cue.fx, 1000.0), 0.0)
        insp.eq_enable_btn.setChecked(True)

        # Enabling HPF & LPF creates draggable dots on the EQ graph adjusting freq + slope
        insp.hpf_chk.setChecked(True)
        insp.lpf_chk.setChecked(True)
        hx = insp.eq_widget._freq_to_x(float(cue.fx["hpf"]["freq_hz"]))
        hy = insp.eq_widget._slope_to_y(float(cue.fx["hpf"]["slope_db"]))
        h_start = QPointF(hx, hy)
        h_dest = QPointF(insp.eq_widget._freq_to_x(250.0), insp.eq_widget._slope_to_y(24.0))
        insp.eq_widget.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, h_start, h_start, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        insp.eq_widget.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, h_dest, h_dest, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        insp.eq_widget.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, h_dest, h_dest, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertGreater(cue.fx["hpf"]["freq_hz"], 150.0)
        self.assertGreater(cue.fx["hpf"]["slope_db"], 18.0)

        # True Peak Limiter Max Amplitude & Input Boost
        insp.comp_chk.setChecked(True)
        insp.comp_ceiling_slider.setValue(-15)
        insp.comp_makeup_slider.setValue(14)
        self.assertAlmostEqual(cue.fx["compressor"]["ceiling_db"], -1.5)
        self.assertEqual(cue.fx["compressor"]["makeup_db"], 14.0)
        self.assertEqual(insp.comp_makeup_lbl.text(), "+14 dB")

    def test_peak_limiter_curve_ceiling_boost_and_gst_pipeline(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        from ui.waveform_widget import AudioInspectorWidget, evaluate_limiter_transfer_db

        _app = QApplication.instance() or QApplication([])
        cue = AudioCue(name="PeakLim", file_path="/tmp/test.wav", duration_ms=5000, end_time_ms=5000)
        cue.fx["compressor"]["enabled"] = True
        cue.fx["compressor"]["ceiling_db"] = -1.5
        cue.fx["compressor"]["makeup_db"] = 10.0

        # Transfer curve boosts quiet input by Input Boost and clamps hot peaks at Max Amplitude ceiling_db (down to -80 dB)
        self.assertAlmostEqual(evaluate_limiter_transfer_db(cue.fx["compressor"], -40.0), -30.0)
        self.assertLessEqual(evaluate_limiter_transfer_db(cue.fx["compressor"], 0.0), -1.5)
        self.assertAlmostEqual(evaluate_limiter_transfer_db({"enabled": True, "ceiling_db": -80.0, "makeup_db": 0.0}, -10.0), -80.0)

        pstr = build_gst_pipeline_string(cue, "/tmp/test.wav")
        self.assertIn("volume name=cue_comp_gain", pstr)
        self.assertIn("identity name=cue_limiter", pstr)
        # Delay and Reverb are always included (bypassed when disabled, with max-delay=2s preallocated)
        self.assertIn("audioecho name=cue_delay max-delay=2000000000", pstr)
        self.assertIn("freeverb name=cue_reverb", pstr)
        self.assertLess(pstr.index("cue_comp_gain"), pstr.index("cue_limiter"))

        insp = AudioInspectorWidget(AudioEngine())
        insp.resize(900, 340)
        insp.comp_curve.resize(260, 120)
        insp.bind_cue(cue)

        # Dragging DynamicsCurveWidget updates both ceiling_db and makeup_db (Input Boost)
        dest = QPointF(insp.comp_curve._db_to_x(-15.0), insp.comp_curve._db_to_y(-3.0))
        insp.comp_curve.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, dest, dest, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        insp.comp_curve.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, dest, dest, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        insp.comp_curve.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, dest, dest, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertAlmostEqual(cue.fx["compressor"]["ceiling_db"], -3.0, delta=0.6)
        self.assertAlmostEqual(cue.fx["compressor"]["makeup_db"], 12.0, delta=1.5)

    def test_vertical_gain_slider_xfade_fade_in_out_and_playback_rate_duration(self) -> None:
        from PySide6.QtWidgets import QApplication
        from core.engine import CueEngine
        from core.show_model import CueState, FollowMode, LightCue, Show, effective_cue_duration_ms
        from ui.waveform_widget import AudioInspectorWidget

        _app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "tone.wav"
            _write_test_wav(wav, duration_s=1.0)
            cue = AudioCue(
                number="1",
                name="SpeedGainFade",
                file_path=str(wav),
                duration_ms=1000,
                end_time_ms=1000,
                playback_rate=2.0,
                follow_mode=FollowMode.AUTO_FOLLOW.value,
            )
            nxt = LightCue(number="2", name="NextAfterSpeed", duration_ms=500)
            show = Show(cues=[cue, nxt])

            # 1. effective_cue_duration_ms compensates for playback_rate=2.0 -> 500ms
            self.assertEqual(effective_cue_duration_ms(cue), 500)

            eng = CueEngine(show)
            t_ns = 1_000_000_000
            eng._clock_ns = lambda: t_ns
            eng.trigger_out_of_band(cue.id)
            self.assertEqual(eng.get_state(cue.id), CueState.RUNNING)
            t_ns += 520 * 1_000_000
            eng.tick(t_ns)
            self.assertEqual(eng.get_state(cue.id), CueState.LOADED)
            self.assertEqual(eng.get_state(nxt.id), CueState.RUNNING)
            eng.stop_cue(nxt.id)

            # 2. Vertical gain slider (-55..+24) works in tandem with volume_points & Xfade acts as Fade In/Out
            aud_eng = AudioEngine(show)
            aud_eng.configure(show, project_root=tmp)
            insp = AudioInspectorWidget(aud_eng)
            insp.bind_cue(cue)

            insp.gain_slider.setValue(-12)
            self.assertEqual(insp.gain_spin.value(), -12)
            self.assertAlmostEqual(cue.gain_db, -12.0)
            insp.gain_spin.setValue(18)
            self.assertEqual(insp.gain_slider.value(), 18)
            self.assertAlmostEqual(cue.gain_db, 18.0)

            # Xfade with Loop OFF sets basic Fade In & Fade Out
            insp.loop_chk.setChecked(False)
            insp.loop_xfade_spin.setValue(400)
            insp.loop_xfade_chk.setChecked(True)
            self.assertEqual(cue.fade_in_ms, 400)
            self.assertEqual(cue.fade_out_ms, 400)

            # AudioEngine combines cue.gain_db + volume_points & applies fade_env
            cue.volume_points = [{"time_ms": 0, "db_value": -6.0, "curve": "linear"}]
            aud_eng.start_cue(cue, _now_ns=1_000_000_000)
            h = aud_eng._handles[cue.id]
            self.assertAlmostEqual(h.current_db, 12.0)  # +18 dB gain_db + -6 dB dot
            aud_eng.tick_50hz(now_ns=1_000_000_000)
            self.assertAlmostEqual(h.fade_env, 0.0, places=2)
            aud_eng.tick_50hz(now_ns=1_000_000_000 + 200 * 1_000_000)  # 400ms at 2x = 200ms wall-clock
            self.assertAlmostEqual(h.fade_env, 1.0, places=2)
            aud_eng.stop_cue(cue.id)

    def test_panic_resets_loaded_active_timers_and_video_audio_dsp(self) -> None:
        from PySide6.QtWidgets import QApplication
        from core.show_model import CueState, VideoCue
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        vc = VideoCue(number="77", name="VeryLongVideoCueTitleForSidebar", file_path="/tmp/vid.mp4", duration_ms=10000)
        win.engine.show.cues.insert(0, vc)
        win.cue_model.refresh_all()

        # VideoCue bound to AudioInspectorWidget enables full DSP tabs & FX
        win.audio_inspector.bind_cue(vc)
        self.assertTrue(win.audio_inspector.dsp_tabs.isEnabled())
        self.assertTrue(win.audio_inspector.bus_combo.isEnabled())

        # Active Cues sidebar displays cue number, ellipsised short name, and elapsed/remaining timers
        t_ns = 1_000_000_000
        win.engine._clock_ns = lambda: t_ns
        win.engine.trigger_out_of_band(vc.id)
        self.assertEqual(win.engine.get_state(vc.id), CueState.RUNNING)
        self.assertIn(vc.id, win.audio._handles)  # VideoCue audio routed through AudioEngine
        t_ns += 3000 * 1_000_000
        win._refresh_active_sidebar()
        self.assertEqual(win.active_list.count(), 1)
        txt = win.active_list.item(0).text()
        self.assertIn("77", txt)
        self.assertIn("…", txt)
        self.assertIn("00:03 / -00:07", txt)

        # Panic resets running cue straight back to LOADED while detaching audio fade-out into _panic_tails
        win.engine.panic()
        self.assertEqual(win.engine.get_state(vc.id), CueState.LOADED)
        self.assertEqual(len(win.audio._panic_tails), 1)
        # Starting a new cue during the 1500ms panic fade leaves the old cue fading out independently
        ac2 = AudioCue(number="78", name="NextDuringPanic", file_path="/tmp/other.wav", duration_ms=5000, playback_rate=2.0)
        win.engine.show.cues.insert(0, ac2)
        win.engine.trigger_out_of_band(ac2.id)
        self.assertEqual(len(win.audio._panic_tails), 1)
        self.assertAlmostEqual(win.audio._handles[ac2.id].fade_env, 1.0)
        # Playhead position scales by playback_rate (2.0x)
        h2 = win.audio._handles[ac2.id]
        pos_fast = win.audio._handle_pos_ms(h2, now_ns=h2.started_ns + 500 * 1_000_000)
        self.assertAlmostEqual(pos_fast, 1000.0, delta=5.0)
        win.engine.hard_blackout()
        self.assertEqual(len(win.audio._panic_tails), 0)
        win.close()

    def test_end_of_chain_limiter_mm_ss_ms_scrub_sync_fades_and_slice_repeats(self) -> None:
        from PySide6.QtWidgets import QApplication
        from core.show_model import CueState
        from ui.cue_table import _fmt_ms
        from ui.main_window import ShowCueMainWindow
        from ui.waveform_widget import format_mm_ss_ms

        _app = QApplication.instance() or QApplication([])
        # 1. MM:SS:MS formatting
        self.assertEqual(_fmt_ms(83450), "01:23:450")
        self.assertEqual(format_mm_ss_ms(5025), "00:05:025")

        # 2. End-of-chain True Peak Limiter comes AFTER cue_vol2
        cue = AudioCue(number="10", name="LimChain", file_path="/tmp/test.wav", duration_ms=10000, end_time_ms=10000)
        cue.fx["compressor"]["enabled"] = True
        pstr = build_gst_pipeline_string(cue, "/tmp/test.wav")
        self.assertGreater(pstr.index("cue_comp_gain"), pstr.index("cue_vol2"))
        self.assertGreater(pstr.index("cue_limiter"), pstr.index("cue_comp_gain"))

        # 3. Trimmed Fade-In starts at fade_env=0.0 & Fade-Out reaches 0.0 before end_time_ms
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "trim.wav"
            _write_test_wav(wav, duration_s=1.0)
            tc = AudioCue(
                number="11",
                name="TrimFade",
                file_path=str(wav),
                start_time_ms=200,
                end_time_ms=800,
                duration_ms=1000,
                fade_in_ms=200,
                fade_out_ms=200,
            )
            ae = AudioEngine()
            ae.configure(Show(cues=[tc]), project_root=tmp)
            ae.start_cue(tc, _now_ns=1_000_000_000)
            self.assertAlmostEqual(ae._handles[tc.id].fade_env, 0.0)
            ae.tick_50hz(now_ns=1_000_000_000 + 590 * 1_000_000)  # pos = 790ms (within 25ms of 800ms end)
            self.assertAlmostEqual(ae._handles[tc.id].fade_env, 0.0)
            ae.stop_cue(tc.id)

            # 4. Slice split model: 2 dividers -> 3 parts; S1 repeats 2x, S2=0 skips straight to S3
            sc = AudioCue(
                number="12",
                name="SliceRepeats",
                file_path=str(wav),
                start_time_ms=0,
                end_time_ms=1000,
                duration_ms=1000,
                slice_head_repeat=2,
                slices=[
                    {"time_ms": 200, "label": "S2", "repeat": 0},
                    {"time_ms": 500, "label": "S3", "repeat": 1},
                ],
            )
            ae2 = AudioEngine(Show(cues=[sc]))
            ae2.configure(Show(cues=[sc]), project_root=tmp)
            ae2.start_cue(sc, _now_ns=1_000_000_000)
            h_sc = ae2._handles[sc.id]
            # Crossing 200ms (end of S1) -> S1 loops back to 0ms once (count 1 < 2)
            ae2.tick_50hz(now_ns=1_000_000_000 + 210 * 1_000_000)
            self.assertEqual(h_sc.slice_counts.get(0), 1)
            # Second pass enters S2 (200..500) which has repeat=0 -> skips straight to S3 (>= 500ms)
            h_sc.last_slice_pos_ms = 210.0
            ae2.tick_50hz(now_ns=h_sc.started_ns + 220 * 1_000_000)
            self.assertGreaterEqual(ae2._handle_pos_ms(h_sc), 500.0)
            ae2.stop_cue(sc.id)

        # 5. Scrubbing at 2.0x speed updates CueEngine & Active Cues timer; end of list clears selection
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        fast = AudioCue(number="13", name="FastScrub", file_path="/tmp/f.wav", duration_ms=10000, end_time_ms=10000, playback_rate=2.0)
        win.engine.show.cues.clear()
        win.engine.show.cues.append(fast)
        win.cue_model.refresh_all()
        t_ns = 2_000_000_000
        win.engine._clock_ns = lambda: t_ns
        win.engine.set_standby(fast.id)
        win.engine.go()
        win.engine.seek_cue(fast.id, 6000.0)  # 6000ms at 2.0x = 3000ms elapsed wall-clock, 2000ms remaining
        win._refresh_active_sidebar()
        self.assertIn("00:03 / -00:02", win.active_list.item(0).text())
        # Completing last cue clears standby_cue_id and cue_table selection
        t_ns += 2100 * 1_000_000
        win.engine.tick(t_ns)
        self.assertEqual(win.engine.get_state(fast.id), CueState.LOADED)
        self.assertIsNone(win.engine.standby_cue_id)
        self.assertEqual(len(win.cue_table.selectionModel().selectedRows()), 0)
        # Clicking the last cue row immediately re-arms standby_cue_id without clicking another row first
        win._on_table_clicked(win.cue_model.index(0, 0))
        self.assertEqual(win.engine.standby_cue_id, fast.id)

        # 6. P pause works via eventFilter even when standby moved to next cue
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QKeyEvent, QMouseEvent

        second = AudioCue(number="14", name="SecondCue", file_path="/tmp/s.wav", duration_ms=5000)
        win.engine.show.cues.append(second)
        win.cue_model.refresh_all()
        win.engine.set_standby(fast.id)
        win.engine.go()  # fast is RUNNING, standby moved to second
        win.cue_table.setFocus()
        _app.processEvents()
        p_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_P, Qt.NoModifier, "p")
        self.assertTrue(win.eventFilter(win.cue_table, p_ev))
        self.assertEqual(win.engine.get_state(fast.id), CueState.PAUSED)
        win.engine.hard_blackout()

        # 7. Close slices stagger vertically (no overlapping rects) & can be dragged
        win.audio_inspector.waveform.resize(400, 180)
        fast.slices = [{"time_ms": 2000, "label": "S2", "repeat": 1}, {"time_ms": 2100, "label": "S3", "repeat": 1}]
        win.audio_inspector.bind_cue(fast)
        win.audio_inspector.waveform.grab()  # triggers paintEvent to compute staggered _slice_flag_rects
        rects = [r for _, r in win.audio_inspector.waveform._slice_flag_rects]
        self.assertEqual(len(rects), 3)
        self.assertFalse(rects[0].intersects(rects[1]))
        self.assertFalse(rects[1].intersects(rects[2]))
        # Drag slice divider 0 from x(2000ms) to x(4000ms)
        sx0 = win.audio_inspector.waveform._ms_to_x(2000)
        sx1 = win.audio_inspector.waveform._ms_to_x(4000)
        win.audio_inspector.waveform.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(sx0, 80), QPointF(sx0, 80), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        win.audio_inspector.waveform.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(sx1, 80), QPointF(sx1, 80), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        win.audio_inspector.waveform.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(sx1, 80), QPointF(sx1, 80), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertGreater(fast.slices[0]["time_ms"], 3000)

        # 8. update_live_envelope preserves cue.gain_db & waveform supports 512x zoom + 48000 bins
        from media.waveform import DEFAULT_BINS
        from ui.cue_table import COL_ARMED, COL_NUMBER, COLUMNS

        self.assertEqual(DEFAULT_BINS, 48000)
        win.audio_inspector.waveform.set_zoom(400.0)
        self.assertAlmostEqual(win.audio_inspector.waveform._zoom, 400.0)
        fast.gain_db = -24.0
        fast.volume_points = [{"time_ms": 0, "db_value": 0.0, "curve": "linear"}]
        win.audio.start_cue(fast, _now_ns=1_000_000_000)
        win.audio.update_live_envelope(fast.id)
        self.assertAlmostEqual(win.audio._handles[fast.id].current_db, -24.0)
        win.audio.stop_cue(fast.id)

        # 9. QCue branding, narrow Armed/Cue# columns, Basics Armed + MM:SS:MS, and Show Lock toast
        self.assertTrue(win.windowTitle().startswith("QCue"))
        self.assertEqual(COLUMNS[COL_ARMED], "")
        self.assertLessEqual(win.cue_table.columnWidth(COL_ARMED), 36)
        self.assertEqual(win.cue_table.columnWidth(COL_NUMBER), 64)
        self.assertEqual(win.cue_model.data(win.cue_model.index(0, COL_NUMBER), Qt.TextAlignmentRole), int(Qt.AlignCenter))
        self.assertEqual(win.audio_inspector.loop_count_spin.maximum(), 99)

        win.cue_table.selectRow(0)
        win._sync_inspector_to_cue(fast)
        win.b_armed.setChecked(False)
        self.assertFalse(fast.armed)
        win.b_armed.setChecked(True)
        self.assertTrue(fast.armed)
        win.b_dur.setText("01:23:450")
        self._apply_res = win._apply_basics_to_selected()
        self.assertEqual(fast.duration_ms, 83450)

        # Bidirectional Basics <-> Cue List mirroring (including separate Hotkey & OSC)
        win.b_hotkey.setText("9")
        win.b_hotkey.editingFinished.emit()
        self.assertEqual(fast.hotkey, "9")
        win._on_cue_field_edited(fast.id, "hotkey", "9", "7")
        self.assertEqual(win.b_hotkey.text(), "7")

        # External Start/End MM:SS:MS editors in Audio tab
        win.audio_inspector.bind_cue(fast)
        win.audio_inspector.start_time_edit.setText("00:01:500")
        win.audio_inspector.start_time_edit.editingFinished.emit()
        win.audio_inspector.end_time_edit.setText("00:08:250")
        win.audio_inspector.end_time_edit.editingFinished.emit()
        self.assertEqual(fast.start_time_ms, 1500)
        self.assertEqual(fast.end_time_ms, 8250)

        # Selecting an item from any QComboBox dropdown keeps/returns SPACEBAR ARMED
        win.b_follow.setFocus()
        win.b_follow.activated.emit(1)
        self.assertTrue(win._is_spacebar_armed())

        # Show Lock blocks edits inside inspector_tabs and triggers _lock_toast
        win.lock_btn.setChecked(True)
        click_ev = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(10, 10), QPointF(10, 10), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        self.assertTrue(win.eventFilter(win.audio_inspector.comp_chk, click_ev))
        self.assertFalse(win._lock_toast.isHidden())
        self.assertTrue(win._lock_toast_timer.isActive())
        win.lock_btn.setChecked(False)

        # 10. Isolated Armed checkbox click, Copy/Paste cues, Interactive cues, & Drag-to-Retarget
        from core.show_model import FadeCue, GotoCue, LoadCue, StartCue, StopCue, WaitCue

        win.cue_table.selectRow(0)
        win._copy_selected_cues()
        win._paste_copied_cues()
        self.assertEqual(len(win.engine.show.cues), 3)
        c0, c1 = win.engine.show.cues[0], win.engine.show.cues[1]
        c0_armed_before = c0.armed
        c1_armed_before = c1.armed
        # Clicking COL_ARMED on row 1 toggles ONLY row 1 without affecting row 0
        idx1 = win.cue_model.index(1, COL_ARMED)
        win.cue_table.model().setData(idx1, Qt.Unchecked.value if c1_armed_before else Qt.Checked.value, Qt.CheckStateRole)
        self.assertEqual(c0.armed, c0_armed_before)
        self.assertEqual(c1.armed, not c1_armed_before)

        # Adding interactive cue auto-targets selected cue, and _on_retarget_cue retargets cleanly
        win.cue_table.selectRow(0)
        win._add_cue("fade")
        fc = win.engine.show.cues[-1]
        self.assertIsInstance(fc, FadeCue)
        self.assertEqual(fc.target_cue_id, c0.id)
        win._on_retarget_cue(fc.id, c1.id)
        self.assertEqual(fc.target_cue_id, c1.id)

        # Test all interactive cues: StartCue, FadeCue (default fade), StopCue, LoadCue, GotoCue, WaitCue
        c1.armed = True
        sc = StartCue(number="91", name="StartTarget", target_cue_id=c1.id)
        lc = LoadCue(number="92", name="LoadTarget", target_cue_id=c1.id)
        stc = StopCue(number="93", name="StopTarget", target_cue_id=c1.id)
        gc = GotoCue(number="94", name="GotoTarget", target_cue_id=c0.id)
        wc = WaitCue(number="95", name="WaitShort", duration_ms=10)
        win.engine.show.cues.extend([sc, lc, stc, gc, wc])
        win.engine.trigger_out_of_band(sc.id)
        self.assertEqual(win.engine.get_state(c1.id), CueState.RUNNING)
        win.engine.trigger_out_of_band(fc.id)
        self.assertIsNotNone(win.audio._handles[c1.id].active_fade)
        # FadeCue holds target_db after completion (never reverts to 0 dB)
        win.audio._handles[c1.id].active_fade.start_ns -= 5000 * 1_000_000
        win.audio.tick_50hz()
        self.assertAlmostEqual(win.audio._handles[c1.id].current_db, -60.0)
        win.audio.tick_50hz()
        self.assertAlmostEqual(win.audio._handles[c1.id].current_db, -60.0)
        # FadeCue inspector edits audio_volume_db, video_opacity, and stop_target_when_done
        win.cue_table.selectRow(win.cue_model.row_for_cue(fc.id))
        win._sync_inspector_to_cue(fc)
        win.f_audio_chk.setChecked(True)
        win.f_audio_db.setValue(-18.0)
        win.f_video_chk.setChecked(True)
        win.f_video_op.setValue(35)
        win.f_stop_chk.setChecked(True)
        self.assertAlmostEqual(fc.audio_volume_db, -18.0)
        self.assertAlmostEqual(fc.video_opacity, 0.35)
        self.assertTrue(fc.stop_target_when_done)

        # FadeCue targeting a GroupCue fades all child elements inside the group
        from core.show_model import GroupCue

        grp_f = GroupCue(number="96", name="FadeGrp", children=[c0.id, c1.id])
        fc_grp = FadeCue(number="97", name="FadeGrpTarget", target_cue_id=grp_f.id, audio_volume_db=-30.0, fade_duration_ms=500)
        win.engine.show.cues.extend([grp_f, fc_grp])
        win.engine.trigger_out_of_band(c0.id)
        win.engine.trigger_out_of_band(c1.id)
        win.engine.trigger_out_of_band(fc_grp.id)
        self.assertIsNotNone(win.audio._handles[c0.id].active_fade)
        self.assertIsNotNone(win.audio._handles[c1.id].active_fade)

        # Quick hide/show Inspector toggle button & Default Presets in ShowSettings
        win.toggle_inspector_btn.setChecked(True)
        self.assertTrue(win._inspector_frame.isHidden())
        win.toggle_inspector_btn.setChecked(False)
        self.assertFalse(win._inspector_frame.isHidden())

        win.engine.show.settings.default_fade_ms = 2750
        win.engine.show.settings.default_audio_gain_db = -9.0
        win._add_cue("fade")
        self.assertEqual(win.engine.show.cues[-1].fade_duration_ms, 2750)
        win._add_cue("audio")
        self.assertAlmostEqual(win.engine.show.cues[-1].gain_db, -9.0)

        # Non-modal ShowSettingsDialog, per-cue-type follow defaults, OSC Patches, & OscCue UDP send
        import socket
        from core.show_model import OscCue

        win._open_settings_dialog()
        self.assertFalse(win._settings_dlg.isModal())
        win._settings_dlg.follow_by_type_combos["osc"].setCurrentText("auto_follow")
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(0.5)
        osc_port = sock.getsockname()[1]
        win._settings_dlg.osc_p_name.setText("QLab")
        win._settings_dlg.osc_p_host.setText("127.0.0.1")
        win._settings_dlg.osc_p_port.setValue(osc_port)
        win._settings_dlg._add_osc_patch()
        win._settings_dlg.audition_audio_combo.setCurrentText("alsa_output.usb_headphones")
        win._settings_dlg.audition_video_combo.setCurrentIndex(1 if win._settings_dlg.audition_video_combo.count() > 1 else 0)
        win._settings_dlg.apply()
        win._settings_dlg.close()
        self.assertEqual(win.engine.show.settings.audition_audio_device, "alsa_output.usb_headphones")
        from media.audio_engine import GST_AVAILABLE, _sink_fragment
        frag = _sink_fragment(win.engine.show.settings.audition_audio_device, audition=True)
        if GST_AVAILABLE:
            self.assertIn("alsa_output.usb_headphones", frag)
        else:
            self.assertEqual(frag, "autoaudiosink")

        win._add_cue("osc")
        oc = win.engine.show.cues[-1]
        self.assertIsInstance(oc, OscCue)
        self.assertEqual(oc.follow_mode, "auto_follow")
        win._sync_inspector_to_cue(oc)
        win.o_patch_combo.setCurrentText("QLab")
        win.o_addr_edit.setText("/cue/99/start")
        win.o_addr_edit.editingFinished.emit()
        win.o_args_edit.setText("42")
        win.o_args_edit.editingFinished.emit()
        win.engine.trigger_out_of_band(oc.id)
        pkt, _ = sock.recvfrom(1024)
        sock.close()
        self.assertIn(b"/cue/99/start", pkt)
        win.engine.trigger_out_of_band(stc.id)
        self.assertEqual(win.engine.get_state(c1.id), CueState.LOADED)
        win.engine.trigger_out_of_band(lc.id)
        self.assertEqual(win.engine.get_state(c1.id), CueState.LOADED)
        win.engine.trigger_out_of_band(gc.id)
        self.assertEqual(win.engine.standby_cue_id, c0.id)
        win.engine.trigger_out_of_band(wc.id)
        self.assertEqual(win.engine.get_state(wc.id), CueState.RUNNING)
        win.engine.hard_blackout()
        win.close()


if __name__ == "__main__":
    unittest.main()
