"""Tests for cue list drag-and-drop row reordering, unique cue numbers/names, and optional auto-numbering."""

import os
import tempfile
import unittest
from pathlib import Path

from core.show_model import MemoCue, Show


class CueListRulesAndReorderTests(unittest.TestCase):
    def test_unique_number_name_and_unnumbered_mode(self) -> None:
        show = Show()
        c1 = MemoCue(number="1", name="Opening")
        c2 = MemoCue(number="2", name="Blackout")
        show.cues = [c1, c2]

        self.assertTrue(show.is_number_taken("1", exclude_id=c2.id))
        self.assertFalse(show.is_number_taken("1", exclude_id=c1.id))
        self.assertTrue(show.is_name_taken("opening", exclude_id=c2.id))

        # Blank numbers are always allowed on multiple unnumbered cues
        self.assertFalse(show.is_number_taken("", exclude_id=c2.id))

        # Auto-disambiguate duplicate names
        self.assertEqual(show.unique_cue_name("Opening"), "Opening (2)")

        # Disabling auto_number_cues returns "" for next_cue_number
        show.settings.auto_number_cues = False
        self.assertEqual(show.next_cue_number(), "")

    def test_drag_reorder_flags_internal_drop_and_edit_validation(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QMimeData, QPointF, Qt
        from PySide6.QtGui import QDropEvent, QImage
        from PySide6.QtWidgets import QApplication
        from ui.cue_table import COL_NAME, COL_NUMBER, CueTableView
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])
        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        win._add_cue("wait")

        # Verify drag & drop flags exist when unlocked
        idx = win.cue_model.index(0, COL_NAME)
        flags = win.cue_model.flags(idx)
        self.assertTrue(bool(flags & Qt.ItemIsDragEnabled))
        self.assertTrue(bool(flags & Qt.ItemIsDropEnabled))

        # Disable auto-numbering and drop two identically-named files
        win.auto_num_chk.setChecked(False)
        self.assertFalse(win.engine.show.settings.auto_number_cues)

        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "slide.png"
            QImage(16, 16, QImage.Format_RGBA8888).save(str(p1))
            sub = Path(tmp) / "sub"
            sub.mkdir()
            p2 = sub / "slide.png"
            QImage(16, 16, QImage.Format_RGBA8888).save(str(p2))

            win.import_dropped_files([str(p1), str(p2)])
            c_a, c_b = win.engine.show.cues[-2], win.engine.show.cues[-1]
            self.assertEqual(c_a.number, "")
            self.assertEqual(c_b.number, "")
            self.assertEqual(c_a.name, "slide")
            self.assertEqual(c_b.name, "slide (2)")

        # Duplicate number & duplicate name inline edits are rejected
        orig_num = win.engine.show.cues[1].number
        win.cue_model.setData(win.cue_model.index(1, COL_NUMBER), win.engine.show.cues[0].number, Qt.EditRole)
        self.assertEqual(win.engine.show.cues[1].number, orig_num)

        orig_name = win.engine.show.cues[1].name
        win.cue_model.setData(win.cue_model.index(1, COL_NAME), win.engine.show.cues[0].name, Qt.EditRole)
        self.assertEqual(win.engine.show.cues[1].name, orig_name)

        # Internal drag-drop row 0 -> bottom moves cue 0 cleanly & undo restores
        first_id = win.engine.show.cues[0].id
        mime = QMimeData()
        mime.setData(CueTableView.INTERNAL_ROW_MIME, b"0")
        drop_ev = QDropEvent(QPointF(10, 500), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
        win.cue_table.dropEvent(drop_ev)
        self.assertEqual(win.engine.show.cues[-1].id, first_id)

        win.undo_stack.undo()
        self.assertEqual(win.engine.show.cues[0].id, first_id)

        win.close()


if __name__ == "__main__":
    unittest.main()
