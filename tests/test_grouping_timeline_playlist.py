"""Tests for QLab-style GroupCue Timeline & Playlist modes, standby skip, nesting, and UI."""

import os
import unittest

from core.engine import CueEngine
from core.show_model import CueState, GroupCue, GroupMode, MemoCue, Show


class _FakeClock:
    def __init__(self, start_ns: int = 10_000_000_000) -> None:
        self.now = start_ns

    def __call__(self) -> int:
        return self.now

    def advance_ms(self, ms: int) -> None:
        self.now += int(ms * 1_000_000)


class GroupingTimelinePlaylistTests(unittest.TestCase):
    def test_timeline_group_offsets_completion_stop_and_standby_skip(self) -> None:
        clk = _FakeClock()
        c1 = MemoCue(number="1a", name="TL Child 1", pre_wait_ms=0, duration_ms=100)
        c2 = MemoCue(number="1b", name="TL Child 2", pre_wait_ms=80, duration_ms=100)
        grp = GroupCue(
            number="1",
            name="Act 1 Timeline",
            mode=GroupMode.TIMELINE.value,
            children=[c1.id, c2.id],
        )
        after = MemoCue(number="2", name="After Group", duration_ms=50)
        show = Show(cues=[grp, c1, c2, after])
        eng = CueEngine(show, clock_ns=clk)

        self.assertEqual(show.group_effective_duration_ms(grp), 180)
        self.assertEqual(eng.standby_cue_id, grp.id)

        fired = eng.go()
        self.assertEqual(fired, grp.id)
        self.assertEqual(eng.get_state(grp.id), CueState.RUNNING)
        self.assertEqual(eng.get_state(c1.id), CueState.RUNNING)
        self.assertEqual(eng.get_state(c2.id), CueState.PRE_WAIT)
        # Standby skips nested children and advances to cue after the Group
        self.assertEqual(eng.standby_cue_id, after.id)

        clk.advance_ms(90)
        eng.tick()
        self.assertEqual(eng.get_state(c2.id), CueState.RUNNING)

        clk.advance_ms(120)
        eng.tick()
        self.assertEqual(eng.get_state(c1.id), CueState.LOADED)
        self.assertEqual(eng.get_state(c2.id), CueState.LOADED)
        self.assertEqual(eng.get_state(grp.id), CueState.LOADED)

        # Stopping a running Timeline Group stops active children and auto-loads them ready to re-fire
        eng.trigger_out_of_band(grp.id)
        self.assertEqual(eng.get_state(c1.id), CueState.RUNNING)
        eng.stop_cue(grp.id)
        self.assertEqual(eng.get_state(grp.id), CueState.LOADED)
        self.assertEqual(eng.get_state(c1.id), CueState.LOADED)
        self.assertEqual(eng.get_state(c2.id), CueState.LOADED)

    def test_playlist_group_sequential_and_loop(self) -> None:
        clk = _FakeClock()
        p1 = MemoCue(number="10a", name="Track 1", duration_ms=60)
        p2 = MemoCue(number="10b", name="Track 2", duration_ms=60)
        grp = GroupCue(
            number="10",
            name="Preshow Playlist",
            mode=GroupMode.PLAYLIST.value,
            playlist_loop=True,
            children=[p1.id, p2.id],
        )
        show = Show(cues=[grp, p1, p2])
        eng = CueEngine(show, clock_ns=clk)

        self.assertEqual(show.group_effective_duration_ms(grp), 120)
        eng.go()
        self.assertEqual(eng.get_state(p1.id), CueState.RUNNING)
        self.assertEqual(eng.get_state(p2.id), CueState.UNLOADED)

        clk.advance_ms(70)
        eng.tick()
        self.assertEqual(eng.get_state(p1.id), CueState.LOADED)
        self.assertEqual(eng.get_state(p2.id), CueState.RUNNING)

        # Looping Playlist wraps back to Track 1 automatically
        clk.advance_ms(70)
        eng.tick()
        self.assertEqual(eng.get_state(p2.id), CueState.LOADED)
        self.assertEqual(eng.get_state(p1.id), CueState.RUNNING)

    def test_cue_table_grouping_collapse_and_group_inspector_ui(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QItemSelectionModel
        from PySide6.QtWidgets import QApplication
        from ui.cue_table import COL_NAME, COL_TARGET
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win._add_cue("wait")
        win._add_cue("wait")

        orig_rows = win.cue_model.rowCount()
        self.assertGreaterEqual(orig_rows, 2)
        c0_id = win.cue_model.cue_at(0).id
        c1_id = win.cue_model.cue_at(1).id

        sel = win.cue_table.selectionModel()
        sel.clearSelection()
        sel.select(win.cue_model.index(0, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        sel.select(win.cue_model.index(1, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)

        win._group_selected_cues(GroupMode.TIMELINE.value)
        grp = win.cue_model.cue_at(0)
        self.assertIsInstance(grp, GroupCue)
        self.assertEqual(grp.children, [c0_id, c1_id])
        self.assertEqual(win.cue_model.rowCount(), orig_rows + 1)
        self.assertEqual(win.cue_model.indent_at(1), 1)
        self.assertEqual(win.cue_model.indent_at(2), 1)
        self.assertIn("TIMELINE", str(win.cue_model.data(win.cue_model.index(0, COL_TARGET))))
        self.assertIn("▾", str(win.cue_model.data(win.cue_model.index(0, COL_NAME))))

        # Collapse hides nested child cues
        win._toggle_group_expanded(grp.id)
        self.assertFalse(grp.expanded)
        self.assertEqual(win.cue_model.rowCount(), orig_rows - 1)
        self.assertIn("▸", str(win.cue_model.data(win.cue_model.index(0, COL_NAME))))

        # Expand restores child cues and GroupInspector switches to Playlist + Loop
        win._toggle_group_expanded(grp.id)
        self.assertEqual(win.cue_model.rowCount(), orig_rows + 1)

        pl_idx = win.group_inspector.mode_combo.findData(GroupMode.PLAYLIST.value)
        win.group_inspector.mode_combo.setCurrentIndex(pl_idx)
        win.group_inspector.playlist_loop_chk.setChecked(True)
        self.assertEqual(grp.mode, GroupMode.PLAYLIST.value)
        self.assertTrue(grp.playlist_loop)
        self.assertIn("PLAYLIST", str(win.cue_model.data(win.cue_model.index(0, COL_TARGET))))

        # Ungroup dissolves GroupCue and leaves children at top-level
        win._ungroup_group_id(grp.id)
        self.assertIsNone(win.engine.show.get_cue(grp.id))
        self.assertEqual(win.cue_model.rowCount(), orig_rows)
        self.assertLessEqual(win.minimumSizeHint().width(), 1200)
        win.close()

    def test_drop_into_group_multi_delete_undo_and_cycle_follow_hotkey(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QItemSelectionModel
        from PySide6.QtWidgets import QApplication
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win._add_cue("wait")
        win._add_cue("wait")

        # Create empty GroupCue and drop cue 0 inside it
        grp = GroupCue(number="90", name="DropTarget")
        win.engine.show.cues.append(grp)
        win.cue_model.refresh_all()
        moved_id = win.cue_model.cue_at(0).id
        win._on_drop_into_group(0, grp.id)
        self.assertIn(moved_id, grp.children)
        win.undo_stack.undo()
        self.assertNotIn(moved_id, grp.children)

        # Cycle follow mode ('C' hotkey) and undo
        win.cue_table.selectRow(0)
        c0 = win.cue_model.cue_at(0)
        orig_follow = c0.follow_mode
        win._cycle_follow_selected()
        self.assertNotEqual(c0.follow_mode, orig_follow)
        win.undo_stack.undo()
        self.assertEqual(c0.follow_mode, orig_follow)

        # Multi-select Delete + Ctrl+Z undo restores all deleted cues
        before_count = len(win.engine.show.cues)
        sel = win.cue_table.selectionModel()
        sel.clearSelection()
        sel.select(win.cue_model.index(0, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        sel.select(win.cue_model.index(1, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        win._delete_selected()
        self.assertEqual(len(win.engine.show.cues), before_count - 2)
        win.undo_stack.undo()
        self.assertEqual(len(win.engine.show.cues), before_count)
        win.close()


if __name__ == "__main__":
    unittest.main()
