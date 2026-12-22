# QCue

QCue is a cross-platform live show control application built with Python, PySide6, GStreamer, and Art-Net DMX. It runs on **macOS (Intel & Apple Silicon)**, **Windows**, and **Linux Mint** for cue-based audio playback, video/image/text projection mapping, and theatrical lighting control.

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
- **Cards Inspector Tab**:
  - Customizable square card grid (adjustable rows/columns) with auto-shrinking, word-wrapped labels and per-card color picking (saved in `.cueshow`).
  - Click a card to trigger its linked cue immediately (including opening Stage Output for Video/Image/Text cues).
  - Toggle **Edit Mode** to assign cues, edit labels/colors, or drag-and-drop cards to rearrange them. Full undo/redo support.
- **Local-Network Web Remote**:
  - Built-in browser remote (`http://<local-ip>:7777`) with an inline-editable port selector in the status bar (default `7777`, saved per show).
  - Features **GO**, **Pause / Resume**, and **Stop** controls, a default **Cue List** view, and a collapsible square **Cards** view matching desktop card colors.
  - Debounced disconnect detection (1-second polls, 3 failed attempts) with a full-screen offline warning overlay and no queued/replayed triggers on reconnect.
- **Show Management & Safety**:
  - Saved Shows manager on launch with root-folder autoscanning.
  - Unsaved-changes exit confirmation prompt (**Save & Exit**, **Exit Without Saving**, **Cancel**).
  - Timeline & Playlist Group cues, OSC cues, Start/Stop/Load/Goto/Wait/Memo cues, undo/redo stack, preflight checker, Show Lock, Audition mode, and smooth/hard **Stop** blackout (`Esc`).

## OS Compatibility & Build Files

Each standalone build script must be run on its target OS/architecture (PyInstaller does not cross-compile).

| OS | Launcher | Build File | Underlying Script | Icon | Output |
| --- | --- | --- | --- | --- | --- |
| **macOS 12+ (Intel & Apple Silicon)** | `Start QCue MacOS.command` | `Build QCue.command` | `scripts/build_mac_app.sh` | `QCue pixel tears icon.icns` | `dist/QCue.app` |
| **Windows** | `Start QCue Windows.bat` | `Build QCue Windows.bat` | `scripts/build_win_app.bat` | `QCue pixel tears icon.ico` | `dist\QCue\QCue.exe` |
| **Linux Mint** | `Start ShowCue Linux.desktop` | `Build QCue Linux.sh` | `scripts/build_linux_app.sh` | `QCue pixel tears icon.png` | `dist/QCue/QCue` (+ `QCue.desktop`) |

## Quick Start (macOS 12+ Intel / Apple Silicon)

1. Copy or clone this repository to your Mac:
   ```bash
   git clone https://github.com/DanteDante0/QCUE.git
   ```
2. If macOS blocks the `.command` launchers on first run, run the whitelist command from [scripts/macOS_whitelist_command.txt](scripts/macOS_whitelist_command.txt):
   ```bash
   xattr -cr "Start QCue MacOS.command" "Build QCue.command" scripts/setup_mac.sh scripts/start_mac.sh scripts/build_mac_app.sh && chmod +x "Start QCue MacOS.command" "Build QCue.command" scripts/setup_mac.sh scripts/start_mac.sh scripts/build_mac_app.sh
   ```
3. Double-click **`Start QCue MacOS.command`**. On the first run it will automatically:
   - Check for and install **Homebrew** if missing
   - Run `scripts/setup_mac.sh` to install `python@3.12`, `gstreamer`, `pygobject3`, `ffmpeg`, create `.venv`, and install `requirements.txt`
   - Launch QCue via `scripts/start_mac.sh`

After first-time setup, QCue runs fully offline.

### Building a Standalone Offline `.app`

Double-click **`Build QCue.command`** (or run `./scripts/build_mac_app.sh`) on the target Mac architecture. It uses PyInstaller to bundle Python, Qt, `fixtures/`, GStreamer plugins, GI typelibs, and `QCue pixel tears icon.icns` into `dist/QCue.app`.

- Build on an **Intel Mac** for Intel Macs, or on an **Apple Silicon Mac** for Apple Silicon Macs.
- If copied to another Mac of the same architecture and blocked by Gatekeeper, run `xattr -cr QCue.app` once.

## Quick Start (Windows)

- Double-click **`Start QCue Windows.bat`** to set up (via `scripts/setup_win.bat`) and launch QCue.
- Double-click **`Build QCue Windows.bat`** (or run `scripts\build_win_app.bat`) to build `dist\QCue\QCue.exe` with `QCue pixel tears icon.ico`.

## Quick Start (Linux Mint)

```bash
chmod +x scripts/setup.sh scripts/start.sh "Build QCue Linux.sh" scripts/build_linux_app.sh
./scripts/setup.sh
./scripts/start.sh
```

To build a standalone binary, double-click **`Build QCue Linux.sh`** (or run `./scripts/build_linux_app.sh`), which outputs `dist/QCue/QCue` along with `QCue.desktop` using `QCue pixel tears icon.png`.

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
