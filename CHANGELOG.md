# Changelog

All notable changes to ShowCue are documented in this file.

## [1.2.0] - 2026-12-06
### Added
- **Desktop Drag-and-Drop & Row Reorder (`ui/cue_table.py`, `ui/main_window.py`):** Dragging audio (`.wav`, `.mp3`, `.flac`, `.ogg`, `.m4a`, `.aac`), video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`, `.hevc`), or image (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tif`) files straight from the Desktop/file manager onto the Cue Table creates undoable cues at the drop position (automatically generating `.peaks` caches for audio and storing relative paths when saved). Internal drag-and-drop reorders cues (disabled under `Show Lock`).
- **`ImageCue` Support (`core/show_model.py`, `media/video_gl.py`, `ui/surface_editor.py`):** Static image cues map directly onto any `ProjectionSurface` (N×M warp mesh) with `FadeCue` opacity and blend-mode support without GStreamer overhead.
- **Hardware Codec Guard & FFmpeg H.264 Re-encoder (`media/transcoder.py`):** Probes video files via `ffprobe` for 2012 Mac mini (Intel HD 4000 VA-API) compatibility—flagging H.265/HEVC, VP9, AV1, and 10-bit H.264—and offers one-click background re-encoding to 8-bit `yuv420p` H.264 MP4 (`libx264` High@L4.1) on drop, file browse, or via the Video Surfaces inspector.

## [1.1.0] - 2026-12-06
### Added
- **Custom Fixture Profile Editor (`ui/light_inspector.py`, `core/artnet.py`):** Create/edit custom DMX fixture personalities with channel-by-channel assignment (`dimmer`, `red`, `green`, `blue`, `white`, `amber`, `uv`, `strobe`, `shutter`, `sound_mode`, `auto_mode`, `program_speed`, `color_macro`, `gobo`, `prism`, `focus`, `zoom`, 16-bit pan/tilt, `control_reset`, `raw`), quick starter templates, software Virtual Dimmer toggle for RGB fixtures without hardware dimmers, and `.cueshow` `custom_profiles` portability.
- **Dynamic Effect / Custom Channel Sliders:** Selecting any fixture automatically renders live `0–255` DMX sliders for Strobe, Sound Mode, Auto Mode, Gobo, and custom channels in the Lighting Inspector.
- **Intuitive Fixture Groups Panel:** Dedicated Group List + Assigned Fixtures view (`+ Group`, `Rename`, `Delete`, `+ Assign Selected`, `- Remove`, `Select Group in Patch`) plus a `Groups` column in the Patch table.

## [1.0.0] - 2026-12-06 (Full Release: Milestones 1–4)
### Added
- **Milestone 2 (Audio DSP & Waveform UI):** `media/waveform.py` with FFmpeg + WAV peak extraction into project-local `.showcue_cache/` `.peaks` sidecars; `media/audio_engine.py` with dynamic GStreamer DSP bypass, `audio/x-raw,format=F32LE` caps negotiation, GLib-to-Qt `set_sync_handler()` bridge, logical bus routing, and 50 Hz envelopes; `ui/waveform_widget.py` with 5-layer QPainter waveform and 5-band EQ/DSP controls.
- **Milestone 3 (OpenGL Video Mapping & TextCue):** `media/video_gl.py` with VA-API (`vah264dec`/`vaapih264dec`) + PBO `appsink` fallback, 3×3 projective homography for 2×2 corner-pinning, `subdivide_grid_axis` N×M mesh subdivision, offscreen `TextCue` QImage rasterizer, frameless `StageOutputWindow`, and 20 fps operator preview; `ui/surface_editor.py` interactive mesh & TextCue editor.
- **Milestone 4 (Control Cues, OSC/MIDI & Packaging):** `core/osc_midi.py` thread-safe UDP OSC & MIDI/MSC listener; full `FadeCue`, `DevampCue`, and `playlist_sequential` `GroupCue` execution in `core/engine.py`; Show Settings dialog and full 4-tab UI wiring in `ui/main_window.py`.
- **Installer Fix:** Added `libxcb-cursor0` and `-o DPkg::Lock::Timeout=120` to `setup.sh` for Linux Mint X11 (`PySide6>=6.5` xcb plugin compatibility).

## [0.1.0] - 2026-12-06 (Milestone 1)
### Added
- Initial project bootstrap, `.cueshow` v1.0 schema, 40 Hz multi-universe Art-Net DMX engine, `CueEngine`, `core/preflight.py`, and Zero-Glare Booth UI.
