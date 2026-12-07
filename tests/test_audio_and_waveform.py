"""Tests for Waveform .showcue_cache/ .peaks, GStreamer dynamic bypass, FadeCue, and Devamp."""

import math
import os
import stat
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from core.show_model import AudioCue, FadeCurve
from media.audio_engine import (
    AudioEngine,
    build_gst_pipeline_string,
    db_to_linear,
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
        self.assertNotIn("audiomixer", minimal)
        self.assertNotIn("equalizer-nbands", minimal)
        self.assertNotIn("freeverb", minimal)

        cue.fx["hpf"]["enabled"] = True
        cue.fx["eq_bands"][0]["enabled"] = True
        cue.fx["eq_bands"][0]["gain_db"] = 3.0
        cue.fx["compressor"]["enabled"] = True
        cue.fx["delay"]["enabled"] = True
        cue.fx["reverb"]["enabled"] = True
        full = build_gst_pipeline_string(cue, "/tmp/tone.wav")
        self.assertIn("audiocheblimit name=cue_hpf", full)
        self.assertIn("equalizer-nbands num-bands=5 name=cue_eq", full)
        self.assertIn("audiodynamic name=cue_comp", full)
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


if __name__ == "__main__":
    unittest.main()
