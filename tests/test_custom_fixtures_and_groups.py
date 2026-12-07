"""Tests for custom DMX fixture profiles (RGB w/o dimmer + Strobe/Sound) and Groups panel."""

import os
import tempfile
import unittest
from pathlib import Path

from core.artnet import ArtNetEngine
from core.show_model import PatchedFixture, Show, load_show, save_show


class CustomFixturesAndGroupsTests(unittest.TestCase):
    def test_custom_rgb_no_dimmer_plus_strobe_and_sound_dmx(self) -> None:
        custom_profile = {
            "id": "par_rgb_strobe_sound_5ch",
            "name": "RGB + Strobe + Sound (5ch)",
            "footprint": 5,
            "virtual_dimmer": True,
            "channels": [
                {"offset": 0, "role": "red", "label": "Red", "default": 0},
                {"offset": 1, "role": "green", "label": "Green", "default": 0},
                {"offset": 2, "role": "blue", "label": "Blue", "default": 0},
                {"offset": 3, "role": "strobe", "label": "Strobe", "default": 0},
                {"offset": 4, "role": "sound_mode", "label": "Sound Mode", "default": 0},
            ],
        }

        show = Show()
        show.custom_profiles.append(custom_profile)
        show.patch = [
            PatchedFixture(
                channel_num=1,
                label="Dance Floor Par",
                profile_id="par_rgb_strobe_sound_5ch",
                universe=0,
                dmx_address=10,
            )
        ]

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "custom.cueshow"
            save_show(show, p)
            loaded = load_show(p)

        artnet = ArtNetEngine(enable_socket=False)
        artnet.configure_from_show(loaded)
        artnet.trigger_light_cue(
            "c1",
            {
                "1": {
                    "dimmer": 128,
                    "rgbwauv": [255, 100, 0],
                    "raw_channels": {"3": 180, "4": 220},
                }
            },
            fade_time_ms=0,
            now_ns=1_000_000_000,
        )
        artnet.evaluate_frame(now_ns=1_000_000_000)
        dmx = artnet.get_universe_snapshot(0)

        # Addr 10..14 -> indices 9..13
        # RGB scaled by virtual dimmer (~128/255), Strobe & Sound Mode unscaled!
        self.assertEqual(dmx[9], 128)
        self.assertEqual(dmx[10], 50)
        self.assertEqual(dmx[11], 0)
        self.assertEqual(dmx[12], 180)
        self.assertEqual(dmx[13], 220)

        # Dimmer-only panic fades RGB to 0 while keeping Strobe/Sound untouched
        artnet.panic_fade(duration_ms=100, now_ns=2_000_000_000)
        artnet.evaluate_frame(now_ns=2_200_000_000)
        black = artnet.get_universe_snapshot(0)
        self.assertEqual((black[9], black[10], black[11]), (0, 0, 0))
        self.assertEqual((black[12], black[13]), (180, 220))

    def test_fixture_editor_dialog_extra_sliders_and_groups_panel_ui(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ui.light_inspector import FixtureProfileEditorDialog
        from ui.main_window import ShowCueMainWindow

        _app = QApplication.instance() or QApplication([])

        dlg = FixtureProfileEditorDialog()
        dlg.name_edit.setText("Party Bar 5ch")
        # Default template is RGB (No Dimmer - 3ch); switch to RGB + Strobe + Sound Mode (5ch)
        idx = dlg.template_combo.findText("RGB + Strobe + Sound Mode (5ch)")
        dlg.template_combo.setCurrentIndex(idx)
        dlg._apply_template()
        prof = dlg.build_profile()
        self.assertEqual(prof["footprint"], 5)
        self.assertTrue(prof["virtual_dimmer"])
        self.assertEqual([c["role"] for c in prof["channels"]], ["red", "green", "blue", "strobe", "sound_mode"])

        win = ShowCueMainWindow(safe_mode=True, start_artnet=False)
        li = win.light_inspector
        li._artnet.register_profile(prof, persist=False)
        li._refresh_profile_combo(select_id=prof["id"])
        li._add_patched_fixture()

        # Select newly added fixture (last row) -> extra sliders for Ch+4 Strobe and Ch+5 Sound Mode appear
        last_row = li.patch_table.rowCount() - 1
        li.patch_table.selectRow(last_row)
        self.assertIn(3, li._extra_sliders)
        self.assertIn(4, li._extra_sliders)

        # Assign new fixture to existing group, verify member list updates, then remove
        li.groups_list.setCurrentRow(0)
        before_count = li.group_members_list.count()
        li._assign_selected_to_group()
        self.assertEqual(li.group_members_list.count(), before_count + 1)

        li.group_members_list.setCurrentRow(li.group_members_list.count() - 1)
        li._remove_member_from_group()
        self.assertEqual(li.group_members_list.count(), before_count)

        li._select_group_fixtures()
        self.assertGreaterEqual(len(li._selected_channels), 1)
        win.close()


if __name__ == "__main__":
    unittest.main()
