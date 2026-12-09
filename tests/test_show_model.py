"""Tests for .cueshow v1.0 schema serialization and media path resolution."""

import tempfile
import unittest
from pathlib import Path

from core.show_model import (
    AudioCue,
    DevampCue,
    FadeCue,
    GotoCue,
    GroupCue,
    LightCue,
    LoadCue,
    MemoCue,
    StartCue,
    StopCue,
    TextCue,
    VideoCue,
    WaitCue,
    autosave_path,
    create_default_show,
    load_show,
    make_relative_media_path,
    resolve_media_path,
    save_show,
)


class ShowModelTests(unittest.TestCase):
    def test_roundtrip_all_cue_types(self) -> None:
        show = create_default_show()
        self.assertEqual(show.cues, [])
        show.cues.extend(
            [
                LightCue(number="1", name="Warm Preset", duration_ms=2000),
                LightCue(number="2", name="Blue Wash", duration_ms=1500),
            ]
        )
        show.cues.extend(
            [
                AudioCue(number="3", name="Thunder", file_path="audio/thunder.wav"),
                VideoCue(number="4", name="Backdrop", file_path="video/sky.mp4"),
                TextCue(number="5", name="Title", text_content="ACT I"),
                GroupCue(number="6", name="Scene 1 Group", children=[show.cues[0].id]),
                StartCue(number="7", name="Retrigger", target_cue_id=show.cues[0].id),
                FadeCue(number="8", name="Fade Audio", target_cue_id=show.cues[0].id, audio_volume_db=-60.0),
                DevampCue(number="9", name="Exit Vamp", target_cue_id=show.cues[0].id),
                LoadCue(number="10", name="Prearm", target_cue_id=show.cues[1].id),
                StopCue(number="11", name="Stop", target_cue_id=show.cues[0].id),
                GotoCue(number="12", name="Loop Back", target_cue_id=show.cues[0].id),
                WaitCue(number="13", name="Beat", duration_ms=500),
                MemoCue(number="14", name="SM Note", notes="Standby actors"),
            ]
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.cueshow"
            save_show(show, path)
            loaded = load_show(path)

        self.assertEqual(loaded.schema_version, "1.0")
        self.assertEqual(loaded.settings.go_debounce_ms, 250)
        self.assertEqual(len(loaded.cues), len(show.cues))
        self.assertEqual([c.type for c in loaded.cues], [c.type for c in show.cues])
        self.assertEqual(autosave_path(path).name, "test.cueshow.autosave")

    def test_relative_media_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "media" / "cue1.wav"
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b"RIFF")
            rel = make_relative_media_path(audio, root)
            self.assertEqual(rel, "media/cue1.wav")
            self.assertEqual(resolve_media_path(rel, root), audio.resolve())


if __name__ == "__main__":
    unittest.main()
