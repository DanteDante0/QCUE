# Changelog

All notable changes to ShowCue are documented in this file.

## [1.0.0] - 2026-12-06 (Full Release: Milestones 1–4)
### Added
- **Milestone 2 (Audio DSP & Waveform UI):** `media/waveform.py` with FFmpeg + WAV peak extraction into project-local `.showcue_cache/` `.peaks` sidecars; `media/audio_engine.py` with dynamic GStreamer DSP bypass, `audio/x-raw,format=F32LE` caps negotiation, GLib-to-Qt `set_sync_handler()` bridge, logical bus routing, and 50 Hz envelopes; `ui/waveform_widget.py` with 5-layer QPainter waveform and 5-band EQ/DSP controls.
- **Milestone 3 (OpenGL Video Mapping & TextCue):** `media/video_gl.py` with VA-API (`vah264dec`/`vaapih264dec`) + PBO `appsink` fallback, 3×3 projective homography for 2×2 corner-pinning, `subdivide_grid_axis` N×M mesh subdivision, offscreen `TextCue` QImage rasterizer, frameless `StageOutputWindow`, and 20 fps operator preview; `ui/surface_editor.py` interactive mesh & TextCue editor.
- **Milestone 4 (Control Cues, OSC/MIDI & Packaging):** `core/osc_midi.py` thread-safe UDP OSC & MIDI/MSC listener; full `FadeCue`, `DevampCue`, and `playlist_sequential` `GroupCue` execution in `core/engine.py`; Show Settings dialog and full 4-tab UI wiring in `ui/main_window.py`.
- **Installer Fix:** Added `libxcb-cursor0` and `-o DPkg::Lock::Timeout=120` to `setup.sh` for Linux Mint X11 (`PySide6>=6.5` xcb plugin compatibility).

## [0.1.0] - 2026-12-06 (Milestone 1)
### Added
- Initial project bootstrap, `.cueshow` v1.0 schema, 40 Hz multi-universe Art-Net DMX engine, `CueEngine`, `core/preflight.py`, and Zero-Glare Booth UI.
