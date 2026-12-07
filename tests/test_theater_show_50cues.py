"""Milestone 4 integration test: 50-cue automated theater show, OSC/MIDI, GroupCue, and full 4-tab UI."""

import os
import tempfile
import unittest
import wave
import struct
import math
from pathlib import Path

from core.artnet import ArtNetEngine
from core.engine import CueEngine
from core.osc_midi import OscMidiBridge
from core.show_model import (
    AudioCue,
    CueState,
    DevampCue,
    FadeCue,
    FollowMode,
    GotoCue,
    GroupCue,
    GroupMode,
    LightCue,
    MemoCue,
    PatchedFixture,
    Show,
    StartCue,
    StopCue,
    TextCue,
    VideoCue,
    WaitCue,
)
from media.audio_engine import AudioEngine
from media.video_gl import VideoStageManager


class FakeClock:
    def __init__(self, start_ns: int = 100_000_000_000) -> None:
        self.now = start_ns

    def __call__(self) -> int:
        return self.now

    def advance_ms(self, ms: int) -> None:
        self.now += ms * 1_000_000


def _make_wav(path: Path) -> None:
    sr = 8000
    n = 4000
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        samples = [int(8000 * math.sin(2 * math.pi * 330 * i / sr)) for i in range(n)]
        wf.writeframes(struct.pack(f"<{n}h", *samples))


class TheaterShow50CueTests(unittest.TestCase):
    def test_50_cue_automated_show_and_osc_midi(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        _app = QApplication.instance() or QApplication([])
        clk = FakeClock()

        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "cue_fx.wav"
            _make_wav(wav)

            show = Show(show_name="50-Cue Stress Test")
            show.settings.go_debounce_ms = 0
            show.patch = [
                PatchedFixture(channel_num=1, label="Front", profile_id="dimmer_1ch", universe=0, dmx_address=1),
                PatchedFixture(channel_num=2, label="Wash", profile_id="rgb_par_3ch", universe=0, dmx_address=2),
                PatchedFixture(channel_num=3, label="Mover", profile_id="mover_8ch", universe=0, dmx_address=10),
            ]

            cues = []
            # Build 50 varied cues mixing audio, video, text, light, wait, memo, fade, start, group
            for i in range(1, 51):
                mod = i % 5
                if mod == 1:
                    cues.append(
                        AudioCue(
                            number=str(i),
                            name=f"SFX {i}",
                            file_path="cue_fx.wav",
                            duration_ms=200,
                            osc_trigger=f"/custom/sfx/{i}",
                            midi_trigger={"channel": 0, "note": 60} if i == 1 else None,
                        )
                    )
                elif mod == 2:
                    cues.append(
                        LightCue(
                            number=str(i),
                            name=f"LX {i}",
                            fade_time_ms=100,
                            duration_ms=100,
                            fixture_states={
                                "1": {"dimmer": (i * 5) % 255},
                                "2": {"dimmer": 255, "rgbwauv": [20, 120, 255]},
                                "3": {"dimmer": 200, "pan_16bit": 32768, "tilt_16bit": 16384},
                            },
                        )
                    )
                elif mod == 3:
                    cues.append(TextCue(number=str(i), name=f"Title {i}", text_content=f"Scene {i}", duration_ms=150))
                elif mod == 4:
                    cues.append(VideoCue(number=str(i), name=f"Proj {i}", file_path="missing_ok_in_mock.mp4", duration_ms=150))
                else:
                    cues.append(WaitCue(number=str(i), name=f"Wait {i}", duration_ms=50))

            show.cues = cues
            self.assertEqual(len(show.cues), 50)

            artnet = ArtNetEngine(enable_socket=False)
            artnet.configure_from_show(show)
            audio = AudioEngine(show)
            audio.configure(show, project_root=tmp)
            video = VideoStageManager(show)
            video.configure(show, project_root=tmp)
            eng = CueEngine(show=show, artnet=artnet, audio=audio, video=video, clock_ns=clk)

            # Fire all 50 cues sequentially via GO + tick
            for _ in range(50):
                eng.go()
                clk.advance_ms(60)
                eng.tick()
                artnet.evaluate_frame(clk())

            # Test OSC & MIDI bridge triggers
            bridge = OscMidiBridge()
            bridge.inject_osc("/custom/sfx/1")
            bridge.inject_midi({"type": "note_on", "channel": 0, "note": 60, "velocity": 100})
            processed = bridge.drain_into_engine(eng)
            self.assertEqual(processed, 2)

            # Test GroupCue playlist_sequential
            g_a = MemoCue(number="51a", duration_ms=50)
            g_b = MemoCue(number="51b", duration_ms=50)
            grp = GroupCue(
                number="51",
                name="Playlist",
                mode=GroupMode.PLAYLIST_SEQUENTIAL.value,
                children=[g_a.id, g_b.id],
            )
            show.cues.extend([g_a, g_b, grp])
            eng.trigger_out_of_band(grp.id)
            self.assertEqual(eng.get_state(g_a.id), CueState.RUNNING)
            clk.advance_ms(60)
            eng.tick()
            self.assertEqual(eng.get_state(g_a.id), CueState.COMPLETED)
            self.assertEqual(eng.get_state(g_b.id), CueState.RUNNING)

            # Panic under load -> smooth fade -> double Escape hard blackout
            self.assertEqual(eng.panic(), "fade_out")
            clk.advance_ms(200)
            self.assertEqual(eng.panic(), "hard_blackout")
            u0 = artnet.get_universe_snapshot(0)
            self.assertEqual(u0[0], 0)
            self.assertEqual((u0[9] << 8) | u0[10], 32768)  # Mover pan stayed parked!

    def test_full_4tab_ui_smoke(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ui.main_window import ShowCueMainWindow
        from ui.theme import BOOTH_QSS

        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(BOOTH_QSS)
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win.show()

        for ctype in ("audio", "video", "text", "light", "fade", "devamp", "group"):
            win._add_cue(ctype)
        self.assertGreaterEqual(len(win.engine.show.cues), 9)

        # Switch across all 4 inspector tabs cleanly
        for tab_idx in range(4):
            win.inspector_tabs.setCurrentIndex(tab_idx)
        win._on_tick()
        win.close()


if __name__ == "__main__":
    unittest.main()
