# Changelog

All notable changes to ShowCue are documented in this file.

## [0.1.0] - 2026-12-06 (Milestone 1)
### Added
- Project bootstrap (`setup.sh`, `start.sh`, `Start ShowCue.desktop`, `package.sh`) and semantic version tracking (`VERSION`, `CHANGELOG.md`).
- Complete `.cueshow` v1.0 JSON schema and dataclasses (`core/show_model.py`) covering `AudioCue`, `VideoCue`, `TextCue`, `LightCue`, `GroupCue`, `StartCue`, `FadeCue`, `DevampCue`, `LoadCue`, `StopCue`, `GotoCue`, `WaitCue`, and `MemoCue`.
- Fixture personalities (`fixtures/profiles.json`) for 1ch dimmers, 3ch RGB pars (virtual dimmer), 6ch/7ch RGBAWUV pars, and 8ch 16-bit moving heads.
- 40 Hz multi-universe Art-Net DMX engine (`core/artnet.py`) with 530-byte ArtDmx UDP packets, HTP/LTP merging, virtual dimmers, S-curve fades, Grand Master, Locate override, and dimmer-only Panic fades.
- Deterministic Cue Engine (`core/engine.py`) with `time.monotonic_ns()` timing, Arming & Skip Truth Table, GO debounce (`go_debounce_ms`), LRU preload cap, `PAUSED` (`P`) and Preview/Audition (`V`) states, and double-Escape hard blackout.
- Pre-show Preflight validator (`core/preflight.py`).
- Zero-glare Booth Dark UI (`ui/theme.py`, `ui/main_window.py`, `ui/cue_table.py`, `ui/light_inspector.py`) with `QUndoStack`, Active Cues sidebar, `SPACEBAR ARMED` focus safety, instant fixture patcher, HSV wheel, 2D Stage Pad, and `Ctrl+S` / `.cueshow.autosave` persistence.
