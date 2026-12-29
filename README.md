# QCue

QCue is a cross-platform live show control application built with Python, PySide6, GStreamer, and Art-Net DMX. It runs on **macOS (Intel & Apple Silicon)**, **Windows**, and **Linux Mint** for cue-based audio playback, video/image/text projection mapping, and theatrical lighting control.

## Screenshots

### Main Booth Window (Audio Waveform & EQ)
![QCue Main Window](docs/screenshots/qcue-main.png)

### Web Remote (Cue List & Cards)
![QCue Web Remote](docs/screenshots/qcue-web-remote.jpg)

## Features

- **Audio Cues**: Waveform viewer, start/end trimming, pitch/speed control, looping & devamp slices, EQ/compressor/delay/filter DSP (with right-click reset to defaults on EQ bands, width, and HPF/LPF at `150 Hz` / `6000 Hz`, clamped to GStreamer's `[-24, +12]` dB range), per-cue main and aux bus sends in the **`Routing`** tab, and per-output latency delay compensation (adjusting delay time auto-enables the toggle).
- **Video, Image & Text Cues**: Multi-point projection mapping (inline surface renaming, integrated output display & Fullscreen/Windowed mode, aspect-locked `16:9`/display-matched mesh canvas with zoom/pan outside the perimeter, automatic Stage Output window for **Test Pattern**), compacted **Cue** / **Transform** / **Filters** sub-tabs, global transform/crop & color filters (with individual `0–100%` blend sliders for B&W, Sepia, Invert, and Colorize both globally and per-cue), per-cue bypass toggle, and vignette masking.
- **Lighting & Art-Net DMX (40 Hz)**:
  - Bundled library of **29 fixture profiles** (`fixtures/profiles.json`) covering mainstream LED pars, bars, bi-color panels, blinders, strobes, hazers, and moving heads (wash/spot/beam), with a **searchable profile picker** (recently used profiles pinned to the top) and **Edit / Save as New Profile** editor.
  - Clean empty patch on new shows with a proactive **`Load patch from show:`** bar to import fixtures, groups, and custom profiles from existing `.cueshow` files; plus CSV/JSON patch export/import.
  - Smart **auto-addressing** (finds the first free contiguous DMX block automatically on profile/universe changes, load, add, or remove), **batch fixture patching** (`×1`–`×99`), narrower universe/address fields, and `Enter` in **Fixture Label** triggers **`+ Add Fixture`**.
  - Fixture Groups with 1-click checkable membership and individual fixture selection directly from the Groups tab.
  - HSV color wheel with **21-slot (3×7) persistent favorite colors** underneath (click any empty slot to save the current color; right-click to add to Joystick mappings or clear in place without shifting other slots), expanded full-width dimmer/RGBWAUV/extra channel sliders with non-elided clickable labels and numeric `%` or `0–255` entry.
  - 16-bit pan/tilt **2D Stage Pad** with compact **`50`-step `Pan`/`Tilt`** spinboxes (`0–65535`), persistent **`Home`** button (recalled on bootup; right-click to recall or reset) + **`Reset`** button, **`Invert H (Pan)` / `Invert V (Tilt)` / `Joystick`** toggle buttons, and a **4-column scrollable grid of per-fixture Position Palettes** (green = saved for selected fixtures, amber = unassigned with click-to-save & `Cmd+Z` undo, batch recall for groups).
  - **Record Cue** & **Update Cue** directly from the Lighting panel (`Duration` drives the transition fade time; triggering a Light/Chase cue clears stale manual live overrides so cuelist transitions always play back cleanly).
- **Followspot / Joystick Control (`Lighting → Joystick`)**:
  - Multi-slot controller support via `pygame-ce` (USB/Bluetooth Xbox, DualSense, etc.) with bundled profiles (`fixtures/joystick_profiles.json`), **Auto-Link** to moving heads, calibration (`Travel Speed`, mandatory `Ease In/Out`, `Deadzone`, `Curve`, soft Pan/Tilt limits), and auto-detecting `[0, 1]` / `[-1, 1]` analog trigger dimmer control.
  - **Explicit input isolation** per slot: `Unassigned (None)`, `Web Remote Only`, or a specific local controller (no silent overlap or cross-talk across spots).
  - Cue-level **`Joystick`** toggle on the 2D Stage Pad (disarming waits until an off-cue's fade duration finishes) plus sticky **Joystick Override** lock with live status badge showing the overridden slot name (`● OVERRIDE: <Spot>`).
  - **Button Mappings** table (`Input` | `Parameter / Utility` | `Mode` | `Value` | `Press` | `Time` | `Color` on Web Remote profile) supporting `Value` vs live `Slider` ride mode, **`Trigger` / `Hold` / `Toggle`** behavior (dimmer and color targets default to `Toggle` at `255`), **timed fade-in/fade-out** (`0.00–30.00 s`, safe under rapid repeated taps), **Hot Strobe**, **Color/Gobo steps**, and **live press-glow** (green = mapped, amber = double-mapped).
  - **Web Remote Custom Buttons profile** (`web_remote_custom`): auto-applies when selected (with **`Cmd+Z` undo**), auto-selects **Web Remote** as the controller, displays numbered buttons (`1–8` default, expandable with `+ Add Mapping`), and adds a per-button color picker column shown beside the Web Remote joystick pad.
- **Special LX (Independent Lighting Overlays)**:
  - Dedicated **`Special LX`** tab (compact centered card) for toggleable house lights, work lights, or specials that **ignore GO, Stop, and Panic** and **persist across regular Light Cue changes**.
  - Right-click fixtures or groups in **`Lighting`** to create or update a Special LX with only the selected fixtures and their current parameters.
  - Inline editable **`Name`**, **`Duration (ms)`**, and **`Hotkey`** columns (plus fixture count and live **`● ACTIVE` / `OFF`** status); multiple Specials stack independently.
  - Active Specials appear in the **Active / Running Cues** sidebar in amber with an **`×`** manual override button, and link cleanly to **Cards** and **Web Remote** cards.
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
  - Customizable responsive card grid (up to **8 rows × 6 columns**) that expands to fill available space, with auto-shrinking, word-wrapped labels, per-card color picking (saved in `.cueshow`), and **smart reflow** when shrinking rows/columns (original placement restores automatically when expanding back).
  - Click a card to trigger its linked cue immediately (including opening Stage Output for Video/Image/Text cues).
  - Toggle **Edit Mode** to assign cues, edit labels/colors, or drag-and-drop cards to rearrange them. Includes right-click **`Add to Card` / `Add Selected to Card(s)`** from the cuelist (auto-filling empty slots and auto-numbering unnumbered cues as `C1`, `C2`, …), **`Clear All`** with confirmation, and full undo/redo support.
- **OSC Inspector & Console Library**:
  - Two-card **OSC** tab (**OSC Cue** + **OSC Patches**) with **`New Patch` / `Add` / `Update` / `Remove`** workflow and `Esc` cancel support (overrides Panic shortcut while typing).
  - Bundled offline library (`core/osc_profiles.json`) with **21 mainstream console & VJ presets**: Behringer X32/M32 & Wing, Midas PRO, Yamaha Rivage & CL/QL/TF, DiGiCo SD/Quantum, PreSonus StudioLive, Allen & Heath SQ/dLive/Avantis, REAPER, ETC Eos, grandMA3, ChamSys MagicQ, QLab 5, Resolume Arena/Avenue, TouchDesigner, MadMapper, Millumin, VDMX, Isadora, ArKaos GrandVJ, and Generic OSC.
  - Console-filtered command templates (auto-recalled on reload, including wildcard matching like `/ch/05/mix/fader`), live **dB / % → OSC argument slider**, discrete preset dropdown (e.g. Mute/Unmute), and plain-English inline helper tips on every template.
- **Local-Network Web Remote**:
  - Built-in browser remote (`http://<local-ip>:7777`) with a **click-to-copy** address and inline-editable port selector in the status bar (default `7777`, saved per show).
  - Features a collapsible **Transport** panel (**GO `[Space]`**, **Pause / Resume `[P]`**, and **Stop `[Esc]`**), a collapsible **Next Cue** prompter panel (single-line auto-fit **`Q# Cue Name`** matched to cue color with **`⛶ Full Screen`** mode for performers), live **elapsed / remaining** cue timers, per-cue **`×`** fade-out stop buttons (using `Stop Fade Duration`), **row coloring** synced from QCue, collapsible/expandable **Group Cues**, scroll-position preservation across refreshes, a collapsible responsive **Cards** view matching desktop card colors (up to `8×6`), a collapsible **Mapping** panel with live mesh vertex dragging (full out-of-frame range, wheel/pinch zoom `0.25x–4.0x`, pan, `Reset Mesh`) and a synced **Test Pattern** toggle, and a collapsible **Followspot / Joystick** panel (touch thumbstick + absolute pad, side-by-side **Custom Buttons** 2×4+ card with live Toggle/Hold indicators, **Invert H / Invert V** synced both ways with Joystick Setup, opt-in **`Gamepad: Off`** toggle to prevent browser Gamepad API cross-talk with desktop controllers, `HOLD STROBE`, `OVERRIDE`, `Fine`/`Fast`, `Park`/`Home`, `Spot Dim`, `Zoom`, Color/Gobo chips; defaults to `Unassigned (None)` and greys out disabled or local-only slots).
  - **Access Control (`Access` tab)**: optional **Require PIN** authentication with per-user PINs, `HttpOnly; SameSite=Strict` sessions, CSRF protection, and a live Web Remote access log.
  - Drag the left **`⠿` handle** on any panel header (**Transport**, **Cue List**, **Cards**, **Mapping**, **Followspot / Joystick**) to reorder sections; both panel order and expanded/collapsed state persist automatically across app restarts via `QSettings`.
  - Debounced disconnect detection (1-second polls, 3 failed attempts) with a full-screen offline warning overlay and no queued/replayed triggers on reconnect.
- **Show Management & Safety**:
  - Unified single-row transport bar with tall **`GO` / `STOP`** buttons (live amber **`Safety On (Xs)`** countdown during double-tap debounce, up to `9999 ms`).
  - Two-card **Basics** inspector tab with **per-row background coloring** (8 swatches + `Custom…` + `Clear`) and **multi-select batch editing** for Armed, Skip when disarmed, Row Color, Pre-Wait, Duration, Post-Wait, Follow Mode, and Fade Stop Target.
  - Saved Shows manager on launch with root-folder autoscanning.
  - Combined **Exit QCue** dialog handling both unsaved changes (**Save & Exit**, **Exit Without Saving**, **Cancel**) and active non-zero lighting channels (optional **Zero out all lights before exiting** with **Keep Pan/Tilt positions** toggle).
  - Collapsible/expandable **Timeline & Playlist Group cues** with flexible drag-and-drop anywhere inside or outside a group (full undo/redo).
  - Active / Running Cues sidebar with per-cue **`×`** fade-out stop buttons (using `Stop Fade Duration`) and **`Pause / Resume All`**.
  - Persistent cue-table column widths (`QSettings`), live **`All Systems OK`** / preflight checker (including broken Card link validation), Show Lock, Audition mode, `V` preview restart, and smooth/hard **Stop** blackout (`Esc`).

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
| `Esc` | Panic (fade out; double-tap behavior configurable via **Double-Esc Lights** in Settings — `Ignore lights` by default or `Blackout lights`) |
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
- `core/` — Show data model (`show_model.py`), Cue Engine (`engine.py`), Art-Net DMX engine (`artnet.py`), OSC/MIDI, OSC console library (`osc_profiles.json`), Web Remote (`web_remote.py`), preflight checker (`preflight.py`)
- `media/` — GStreamer audio engine (`audio_engine.py`), OpenGL/Qt video stage & mapping (`video_gl.py`), waveform generator
- `ui/` — Main booth window (`main_window.py`), Lighting & Chase inspector (`light_inspector.py`), Audio inspector (`waveform_widget.py`), Video/Surface editor (`surface_editor.py`), Cue table, Group inspector, theme
- `fixtures/` — Built-in and custom DMX fixture profiles (`profiles.json`)
- `tests/` — Unit test suite

## Running Tests

```bash
.venv/bin/python3 -m unittest tests/test_engine.py tests/test_artnet.py tests/test_custom_fixtures_and_groups.py tests/test_show_model.py tests/test_preflight_and_ui.py tests/test_joystick_followspot.py -v
```

## License

Copyright (C) 2026 Dante (`DanteDante0`).

**QCue** is free, open-source software released under the **[GNU General Public License v3.0 (GPL-3.0)](LICENSE)**. You are free to use, study, share, and modify it under the terms of GPL-3.0; any distributed forks or derivative works must remain open-source under GPL-3.0 with appropriate credit.

This software is provided **"AS IS"**, without warranty of any kind. Forks or redistributed modified versions should use a distinct name and icon rather than **QCue**.
