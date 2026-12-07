"""Tests for CueEngine state machine, Arming/Skip truth table, debounce, P/V hotkeys, and Panic."""

import unittest

from core.artnet import ArtNetEngine
from core.engine import CueEngine
from core.show_model import CueState, FollowMode, LightCue, MemoCue, Show


class FakeClock:
    def __init__(self, start_ns: int = 10_000_000_000) -> None:
        self.now = start_ns

    def __call__(self) -> int:
        return self.now

    def advance_ms(self, ms: int) -> None:
        self.now += ms * 1_000_000


class CueEngineTests(unittest.TestCase):
    def test_arming_skip_truth_table_and_debounce(self) -> None:
        clk = FakeClock()
        show = Show()
        show.settings.go_debounce_ms = 250
        c1 = MemoCue(number="1", name="Armed", armed=True)
        c2 = MemoCue(number="2", name="Disarmed Skip", armed=False, skip_if_disarmed=True)
        c3 = MemoCue(number="3", name="After Skip", armed=True)
        c4 = MemoCue(number="4", name="Safety Hold", armed=False, skip_if_disarmed=False)
        c5 = MemoCue(number="5", name="Final", armed=True)
        show.cues = [c1, c2, c3, c4, c5]

        eng = CueEngine(show=show, clock_ns=clk)
        self.assertEqual(eng.standby_cue_id, c1.id)

        # Debounce check: immediate second GO within 250ms is ignored
        self.assertEqual(eng.go(), c1.id)
        self.assertIsNone(eng.go())

        # Standby should have skipped c2 (armed=False, skip=True) and landed on c3
        self.assertEqual(eng.standby_cue_id, c3.id)

        clk.advance_ms(300)
        self.assertEqual(eng.go(), c3.id)
        # Standby parks on c4 (armed=False, skip=False) as safety hold
        self.assertEqual(eng.standby_cue_id, c4.id)

        # Firing GO on safety hold produces no output and steps standby to c5
        clk.advance_ms(300)
        self.assertIsNone(eng.go())
        self.assertEqual(eng.standby_cue_id, c5.id)

        # Hotkey on disarmed cue is ignored
        self.assertIsNone(eng.trigger_out_of_band(c4.id, source="hotkey"))

    def test_auto_follow_halts_on_safety_hold(self) -> None:
        clk = FakeClock()
        show = Show()
        c1 = MemoCue(number="1", duration_ms=100, follow_mode=FollowMode.AUTO_FOLLOW.value)
        c2 = MemoCue(number="2", armed=False, skip_if_disarmed=False)
        c3 = MemoCue(number="3", armed=True)
        show.cues = [c1, c2, c3]

        eng = CueEngine(show=show, clock_ns=clk)
        eng.go()
        clk.advance_ms(120)
        eng.tick()
        # Chain halts on c2 and parks standby there
        self.assertEqual(eng.standby_cue_id, c2.id)
        self.assertEqual(eng.get_state(c3.id), CueState.UNLOADED)

    def test_pause_preview_and_double_escape_panic(self) -> None:
        clk = FakeClock()
        artnet = ArtNetEngine(enable_socket=False)
        show = Show()
        lc = LightCue(
            number="1",
            name="Warm",
            fade_time_ms=1000,
            duration_ms=1000,
            fixture_states={"1": {"dimmer": 200}},
        )
        show.cues = [lc]
        artnet.configure_from_show(show)
        eng = CueEngine(show=show, artnet=artnet, clock_ns=clk)

        # Preview (V) runs locally in audition mode without writing to Art-Net
        eng.preview_cue(lc.id)
        self.assertEqual(eng.get_state(lc.id), CueState.RUNNING)
        self.assertTrue(eng.get_runtime(lc.id).audition)

        # Pause (P) and Resume (P)
        self.assertEqual(eng.pause_resume_cue(lc.id), CueState.PAUSED)
        self.assertEqual(eng.pause_resume_cue(lc.id), CueState.RUNNING)

        # Single Escape -> fade_out; double Escape within 500ms -> hard_blackout
        self.assertEqual(eng.panic(), "fade_out")
        clk.advance_ms(200)
        self.assertEqual(eng.panic(), "hard_blackout")


if __name__ == "__main__":
    unittest.main()
