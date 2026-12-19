# QCue

QCue is a cross-platform live show control application built with Python, PySide6, GStreamer, and Art-Net DMX. It runs on **macOS (Intel & Apple Silicon)** and **Linux Mint** for cue-based audio playback, video/image/text projection mapping, and theatrical lighting control.

## Features

- **Audio Cues**: Waveform viewer, start/end trimming, pitch/speed control, looping & devamp slices, EQ/compressor/delay/filter DSP, per-cue main and aux bus sends, real-time routing, and per-output latency delay compensation.
- **Video, Image & Text Cues**: Multi-point projection mapping (with zoom/pan outside the canvas perimeter), global transform/crop & color filters (sepia, colorize with live preview, invert, B&W, brightness, contrast, gamma, gain), per-cue bypass toggle, and vignette masking.
- **Lighting & Art-Net DMX (40 Hz)**:
  - Fixture patching with custom fixture profiles, universe/DMX addressing, and CSV/JSON patch export/import.
  - Fixture Groups with 1-click checkable membership and individual fixture selection directly from the Groups tab.
  - HSV color wheel, 24-slot favorite colors (`+ Fav`, right-click to clear), dimmer/RGBWAUV/extra channel sliders with numeric `%` or `0–255` entry, and 16-bit pan/tilt 2D Stage Pad with editable moving head presets.
  - **Record Cue** & **Update Cue** directly from the Lighting panel.
- **Chase Library & Effects**:
  - Persistent `ChasePreset` library saved with the show (`+ New`, `- Del`, `Target:` selector, and `Default` pin toggle).
  - Step builder with per-step channel editor (`Step Channels:`), `0 ms`–`60000 ms` step duration (set `0 ms` for nonstop crossfading), configurable crossfade time, live **`▶ Preview Chase`** / **`■ Stop Chase`**, and live slider feedback.
  - Quick **`+ Chase Step`** button next to `● Record Cue` with visual confirmation so you can build looks from any tab without switching panels.
  - Smooth DMX handoff when a `LightCue` triggers while a chase is running.
- **Fade Cues**:
  - No separate Fade tab—select a `FadeCue` and adjust all target parameters directly in the **`Audio`** or **`Video`** tabs (opacity, zoom/scale, position, rotation, crop, color FX, gain, pan, and bus sends).
  - **`Stop Target When Fade Completes`** toggle lives in the **`Basics`** tab.
  - `0 ms` duration fades execute and complete instantly; faded image/text opacity and transforms persist after the fade finishes.
- **Show Management & Safety**:
  - Saved Shows manager on launch with root-folder autoscanning.
  - Timeline & Playlist Group cues, OSC cues, Start/Stop/Load/Goto/Wait/Memo cues, undo/redo stack, preflight checker, Show Lock, Audition mode, and smooth/hard Panic blackout.

## Quick Start (macOS 12+ Intel / Apple Silicon)

1. Copy or clone this repository to your Mac:
   ```bash
   git clone https://github.com/DanteDante0/QCUE.git
   ```
2. If macOS blocks the `.command` launchers on first run, run the whitelist command from [macOS_whitelist_command.txt](macOS_whitelist_command.txt):
   ```bash
   xattr -cr "Start QCue.command" "Build QCue.command" setup_mac.sh start_mac.sh build_mac_app.sh && chmod +x "Start QCue.command" "Build QCue.command" setup_mac.sh start_mac.sh build_mac_app.sh
   ```
3. Double-click **`Start QCue.command`**. On the first run it will automatically:
   - Check for and install **Homebrew** if missing
   - Run `setup_mac.sh` to install `python@3.12`, `gstreamer`, `pygobject3`, `ffmpeg`, create `.venv`, and install `requirements.txt`
   - Launch QCue via `start_mac.sh`

After first-time setup, QCue runs fully offline.

### Building a Standalone Offline `.app`

Double-click **`Build QCue.command`** (or run `./build_mac_app.sh`) on the target Mac architecture. It uses PyInstaller to bundle Python, Qt, `fixtures/`, GStreamer plugins, and GI typelibs into `dist/QCue.app`.

- Build on an **Intel Mac** for Intel Macs, or on an **Apple Silicon Mac** for Apple Silicon Macs.
- If copied to another Mac of the same architecture and blocked by Gatekeeper, run `xattr -cr QCue.app` once.

## Quick Start (Linux Mint)

```bash
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Space` | GO (fire standby cue) |
| `Esc` | Panic (fade out; double-tap for hard blackout) |
| `L` | Load selected cue |
| `P` | Pause / Resume selected cue |
| `S` | Stop selected cue |
| `V` | Preview selected cue |
| `C` | Cycle Follow Mode |
| `G` / `Ctrl+F` | Jump to cue |
| `Ctrl+S` (`Cmd+S` on macOS) | Save show |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo |
| `Ctrl+G` | Group selected cues (Timeline) |
| `Ctrl+B` | Toggle Blackout |
| `Ctrl+L` | Toggle Show Lock |
| `Ctrl+O` / `F11` | Toggle Stage Output window |

## Project Structure

- `main.py` — Application entry point
- `core/` — Show data model (`show_model.py`), Cue Engine (`engine.py`), Art-Net DMX engine (`artnet.py`), OSC/MIDI, preflight checker
- `media/` — GStreamer audio engine (`audio_engine.py`), OpenGL/Qt video stage & mapping (`video_gl.py`), waveform generator
- `ui/` — Main booth window (`main_window.py`), Lighting & Chase inspector (`light_inspector.py`), Audio inspector (`waveform_widget.py`), Video/Surface editor (`surface_editor.py`), Cue table, Group inspector, theme
- `fixtures/` — Built-in and custom DMX fixture profiles (`profiles.json`)
- `tests/` — Unit test suite

## Running Tests

```bash
.venv/bin/python3 -m unittest tests/test_engine.py tests/test_artnet.py tests/test_custom_fixtures_and_groups.py tests/test_show_model.py tests/test_preflight_and_ui.py -v
```
