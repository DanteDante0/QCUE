# Changelog

All notable changes to QCue are documented in this file.

## [1.15.2] - 2026-12-09
### Fixed
- **Completed Panic Expiry (`core/engine.py`):** Added `_panic_deadline_ns` and cleared `_panic_restore_cues` on panic completion, `hard_blackout()`, and new cue triggers so pressing `` ` `` after a panic has finished does nothing.

## [1.15.1] - 2026-12-09
### Fixed
- **Audio Unpanic Handle Replacement (`media/audio_engine.py`):** `AudioEngine.cancel_panic()` now replaces any `LOADED`/`STOPPED` handle created by `CueEngine.panic() -> load_cue()` with the active `PLAYING` handle from `_panic_tails`, restoring audio playback and volume cleanly.

## [1.15.0] - 2026-12-09
### Added
- **Audition Audio Out & Video Out Settings (`core/show_model.py`, `media/audio_engine.py`, `media/video_gl.py`, `ui/main_window.py`):** Added `audition_audio_device` and `audition_video_display` to `ShowSettings` and `ShowSettingsDialog` (`General & Buses`), routing Audition Mode / Preview audio to the chosen audio device and visual previews to either `Operator Preview Only` or a dedicated `StageOutputWindow` (`include_audition=True`) on the selected display.

## [1.14.11] - 2026-12-09
### Fixed
- **Audio Unpanic Level Restoration (`media/audio_engine.py`):** Reset `h.fade_env = 1.0` and called `self._apply_handle_gain(h)` inside `AudioEngine.cancel_panic()` so unpanicked audio cues immediately return to their pre-panic volume instead of staying attenuated.

## [1.14.10] - 2026-12-09
### Fixed
- **Audio Unpanic `AttributeError` (`media/audio_engine.py`):** Fixed `h.cue_id` -> `h.cue.id` in `AudioEngine.cancel_panic()` so pressing `` ` `` to cancel Panic restores audio handles without raising `AttributeError`.

## [1.14.9] - 2026-12-09
### Fixed
- **Waveform `NameError: name 'np' is not defined` (`ui/waveform_widget.py`):** Added the missing `import numpy as np` in `ui/waveform_widget.py` so `WaveformWidget.paintEvent()` renders audio and video waveforms without crashing.

## [1.14.8] - 2026-12-09
### Fixed & Added
- **Cancel Panic with `` ` `` (`core/engine.py`, `core/artnet.py`, `media/audio_engine.py`, `media/video_gl.py`, `ui/main_window.py`):** Pressing `` ` `` (the key below `Esc`) cancels an active Panic fade-out and restores previously playing audio, video, and lighting cues to their pre-panic levels and intensity.
- **Video Audio Waveform Rendering (`media/waveform.py`, `ui/waveform_widget.py`):** Added `-vn -ar 16000` in FFmpeg peak extraction (`PEAKS_VERSION = 4`) so video files skip video decoding, and aggregated true min/max peaks across each pixel column (`b0..b1`) in `WaveformWidget.paintEvent` to eliminate splashy/missing-piece waveforms.
- **Fixture Controls Stuck When Selecting (`ui/light_inspector.py`, `core/artnet.py`):** Updated `_load_selected_fixture_into_controls()` to read `ArtNetEngine.get_live_override(ch_num)` (and reset defaults when unset) even when no `LightCue` is selected (`_cue is None`), preventing sliders and the color wheel from staying stuck across fixtures.
- **Create Group Button in Patch Panel (`ui/light_inspector.py`):** Added `New Group...` (`quick_new_grp_btn`) directly in the Patch Fixtures panel.
- **Trimmed Video Thumbnail Crash (`media/video_gl.py`):** Fixed `NameError: name 'extract_video_frame_at_ms' is not defined` in `start_video_cue()` by calling `extract_video_thumbnail(resolved, pos_sec=start_ms / 1000.0)`.

## [1.14.7] - 2026-12-09
### Fixed
- **Video Trim & Scrub Sync (`media/video_gl.py`, `core/engine.py`):** `VideoStageManager.start_video_cue()` now seeks to `cue.start_time_ms` and applies `cue.playback_rate` on start, and `CueEngine.seek_cue()` forwards seeks to `VideoStageManager.seek_ms()` so video picture stays in sync with trimmed and scrubbed audio.

## [1.14.6] - 2026-12-09
### Fixed & Added
- **Color Wheel Sync & Dimmer Hiding (`ui/light_inspector.py`):** Synced `hsv_wheel` from the selected fixture's RGB values (and on RGB slider edits), and hid/disabled `hsv_wheel` when only single-channel dimmers or non-color fixtures are selected.
- **Fixture Group Multi-Select & Color Wheel (`ui/light_inspector.py`):** Fixed `_select_group_fixtures()` to use `QItemSelectionModel.Select | QItemSelectionModel.Rows` (instead of `selectRow()` overwriting previous rows) and wired `groups_list.itemClicked` so selecting a group targets all fixtures in the group.
- **Reordered Profile Role Routing (`core/artnet.py`, `ui/light_inspector.py`):** Prioritized standard roles (`dimmer`, `color`, `pan`/`tilt`) over stale `raw_channels` offsets in `_extract_target_role_value()` and refreshed Art-Net + inspector controls after editing a fixture profile.
- **Theater Plot Export (CSV) & Patch Backup Export/Import (`ui/light_inspector.py`):** Added `Export Plot (CSV)...` (`export_patch_plot_csv()`), `Backup Patch (JSON)...` (`export_patch_and_groups()` with `custom_profiles`), and `Import Backup...` (`import_patch_and_groups()`).
- **Removed Prebuilt Light Cues (`core/show_model.py`):** `create_default_show()` now starts with an empty cue list instead of 2 prebuilt `LightCue`s.

## [1.14.5] - 2026-12-09
### Fixed & Added
- **Light Patch Label Persistence (`ui/light_inspector.py`):** Connected `patch_table.itemChanged` (with `blockSignals` during table refresh) so inline edits to fixture `Label`, `Univ`, and `DMX` persist in `Show.patch` when other instruments are removed.
- **Full Inspector & Patch Undo/Redo (`ui/main_window.py`):** Added `CueSnapshotCommand` and `ShowPatchSnapshotCommand` covering all inspector tabs (`Basics`, `Audio & DSP`, `Video Surfaces`, `Lighting & Patch`, `Group Cue`, `Fade Cue`, `OSC Cue`) and patch fixture add/remove/edit actions via `Ctrl+Z` / `Ctrl+Y`.
- **20-Action Autosave (`ui/main_window.py`):** Replaced timer-based autosave with an action counter (`AUTOSAVE_ACTION_INTERVAL = 20`) hooked to `undo_stack.indexChanged` that autosaves `.cueshow.autosave` every 20 actions.

## [1.14.4] - 2026-12-08
### Fixed & Improved
- **Inline Cue List Editing & Inspector Sync (`ui/cue_table.py`, `ui/main_window.py`):** Enabled double-click inline editing on `Pre-Wait`, `Duration` (for non-group cues), `Post-Wait`, and `Follow` (via dropdown `QComboBox`) in addition to `Cue #`, `Name`, `Notes`, and `Hotkey`. All inline edits push undoable commands and immediately sync to the inspector.
- **Multi-Cue Shared Hotkeys (`ui/main_window.py`):** Pressing a hotkey now triggers every armed cue assigned to that hotkey instead of stopping after the first match.

## [1.14.3] - 2026-12-08
### Improved
- **Inspector Toggle Placement (`ui/main_window.py`):** Moved the Quick Hide/Show Inspector toggle button (`▾ Inspector` / `▸ Inspector`) into the top toolbar row alongside the main transport controls instead of taking a full row above the splitter.

## [1.14.2] - 2026-12-08
### Fixed & Improved
- **144p Low-Bitrate Preview Proxies (`media/video_gl.py`):** Compressed preview proxies to `scale=-2:144` with `-crf 34`, `-b:v 120k`, `-maxrate 180k`, `-bufsize 240k`, and `-g 1` for tiny cache size and instant scrubbing.
- **>1080p Media Resize Prompt (`media/transcoder.py`, `ui/main_window.py`):** Added image dimension probing, `exceeds_1080p()`, `resize_image_file()`, and `ResizeMediaDialog` (offering 1080p / 720p / XGA / 480p presets) when adding oversized images or videos.
- **50% Opacity Crisscrossing Fix (`media/video_gl.py`):** Added a single-draw fast path for unwarped rectangular surfaces and an offscreen full-opacity buffer for warped meshes at `<100%` opacity so triangle overlap seams never double-blend.

## [1.14.1] - 2026-12-08
### Fixed
- **FadeCue Stop Target on Completion (`core/engine.py`):** Calling `stop_cue(cue.target_cue_id, auto_load=False)` in `_complete_cue` when a `FadeCue` with `stop_target_when_done` finishes, so the targeted cue and Active Running Cues clear their progress bars.
- **Cue Table Selection Highlighting (`ui/cue_table.py`):** Triggered `viewport().update()` on `selectionChanged`, `focusInEvent`, and `focusOutEvent`, and tightened the selection border pen to 1px so stale highlights and partial column artifacts no longer linger.

## [1.14.0] - 2026-12-08
### Added
- **Non-Modal Tabbed Show Settings (`ui/main_window.py`):** Made `ShowSettingsDialog` non-modal with `Apply` / `Ok` / `Cancel` so the cue list remains accessible while editing settings, organized into `General & Buses`, `Per-Cue Defaults`, and `OSC Patches` tabs.
- **Per-Cue-Type Follow & Parameter Defaults (`core/show_model.py`, `ui/main_window.py`):** Added `default_follow_by_type` so every cue type (`audio`, `video`, `image`, `text`, `light`, `group`, `fade`, `start`, `stop`, `load`, `goto`, `devamp`, `wait`, `osc`, `memo`) has its own configurable default follow mode.
- **OSC Cue & Destination Patches (`core/show_model.py`, `core/osc_midi.py`, `core/engine.py`, `ui/main_window.py`):** Added `OscCue`, `osc_patches` in `ShowSettings`, `send_osc_udp()`, `+ Cue → OSC Cue`, and the `OSC Cue` inspector tab.

## [1.13.0] - 2026-12-08
### Fixed & Added
- **FadeCue Parameter Persistence (`ui/main_window.py`):** Guarded `_apply_fade_inspector()` with `_syncing_fade` around `refresh_cue()` and auto-enabled `f_audio_chk`/`f_video_chk` when editing `f_audio_db`/`f_video_op` so parameters never reset.
- **Quick Hide/Show Inspector Arrow (`ui/main_window.py`):** Added `▾ Hide Inspector` / `▸ Show Inspector` toggle button above the bottom inspector panel.
- **Default Cue & App Presets (`core/show_model.py`, `ui/main_window.py`):** Added persisted default presets (`default_fade_ms`, `default_fade_curve`, `default_fade_audio_db`, `default_fade_video_opacity`, `default_fade_stop`, `default_audio_gain_db`, `default_follow_mode`, `default_light_fade_ms`) to `ShowSettings` & `ShowSettingsDialog`, applied automatically to new cues.

## [1.12.2] - 2026-12-08
### Added
- **FadeCue Group Targeting (`core/engine.py`):** `FadeCue` now recursively targets all audio and visual cues inside a `GroupCue` when aimed at a group.

## [1.12.1] - 2026-12-08
### Fixed & Added
- **FadeCue Level Hold (`media/audio_engine.py`):** Added `fade_hold_db` on `_AudioPipelineHandle` so completed `FadeCue`s hold their target dB level instead of reverting to the original volume on the next 50 Hz tick.
- **Per-Cue FadeCue Inspector (`ui/main_window.py`):** Added the `Fade Cue` inspector tab with per-cue `Fade Audio Level (dB)`, `Fade Video / Image Opacity (%)`, `Fade Duration`, `Fade Curve`, and `Stop Target Cue When Fade Completes`.

## [1.12.0] - 2026-12-08
### Fixed & Added
- **Isolated `Armed` Checkboxes & Uniform Row Highlight (`ui/cue_table.py`):** Intercepted `COL_ARMED` left-clicks directly in `CueTableView.mousePressEvent()` so toggling one cue never affects other selected cues, and cleared `QStyle.State_Selected` after painting our uniform full-row fill so all columns (including `Status`) highlight consistently.
- **Copy & Paste Cues (`ui/main_window.py`):** Added `Ctrl+C` / `Ctrl+V` cue duplication with fresh UUIDs, unique cue numbers, and unique cue names.
- **Interactive Cues, Auto-Targeting & Drag-to-Retarget (`core/engine.py`, `ui/cue_table.py`, `ui/main_window.py`):** Fixed `FadeCue` default fade-out and `VideoCue` audio fading, auto-targeted newly added interactive cues (`Fade`, `Start`, `Stop`, `Load`, `Goto`, `Devamp`) to the currently selected cue, and added drag-and-drop onto any target cue row with a green `"↳ Target this Cue"` visual guide.

## [1.11.3] - 2026-12-07
### Fixed & Polished
- **Cue List Columns, Checkboxes & Row Highlighting (`ui/cue_table.py`):** Widened `Cue #` to `64 px` with center alignment (`Qt.AlignCenter`), isolated `COL_ARMED` checkbox clicks via `CueRowDelegate.editorEvent()` so toggling one cue never affects other selected cues, and painted a uniform full-row selection fill across all columns.
- **Audio Tab Input Widths & Trim/Fade Row (`ui/waveform_widget.py`):** Compacted `loop_count_spin` (`x1..x99`, `56 px`), widened `Start`/`End` (`90 px`) and `Fade in`/`Fade out` (`58 px`) fields so `00:00:000` and `0.00` never truncate, and moved `Fade in (s):` / `Fade out (s):` onto the trim row with full labels.

## [1.11.2] - 2026-12-07
### Fixed & Added
- **Separate Hotkey / OSC & Live Bidirectional Basics <-> Cue List Sync (`ui/main_window.py`):** Separated `Hotkey:` and `OSC Trigger:` labels, added `Cue #:`, and wired live bidirectional mirroring so any edit in `Basics` updates the `Cue List` immediately and any `Cue List` edit updates `Basics`.
- **External Start & End Time Inputs (`ui/waveform_widget.py`):** Added `Start:` and `End:` `MM:SS:MS` textboxes above the waveform graph, synced bidirectionally with the drag trim handles.

## [1.11.1] - 2026-12-07
### Fixed
- **Spacebar Re-Arms After Dropdown Selection (`ui/main_window.py`):** Non-editable `QComboBox` dropdowns no longer block `SPACEBAR ARMED`, and selecting any dropdown item (`activated`) automatically returns focus to `cue_table`.

## [1.11.0] - 2026-12-07
### Fixed & Added
- **Rebranded to QCue (`main.py`, `package.sh`, `ui/main_window.py`):** Renamed application title, CLI `--version` output (`QCue 1.11.0`), and release archive (`QCue-v1.11.0.zip`).
- **Playhead Reaches Exact End & 512x High-Res Zoom (`media/audio_engine.py`, `media/waveform.py`, `ui/waveform_widget.py`, `ui/main_window.py`):** Removed sink-buffer position lag in `_handle_pos_ms()`, snapped playhead cleanly to `end_time_ms` on natural completion, raised `DEFAULT_BINS` to `48000` (`PEAKS_VERSION = 3`), and expanded waveform zoom to `512x`.
- **Compact Cue List & Basics Armed / `MM:SS:MS` Duration (`ui/cue_table.py`, `ui/main_window.py`):** Narrowed `Armed` (checkbox-only `28px`) and `Cue #` (`46px`) columns, added a mirrored `Armed` checkbox to the `Basics` tab, and formatted `Basics` Duration in `MM:SS:MS`.
- **Full Show Lock + Unintrusive Toast (`ui/main_window.py`):** Blocked all edits across Cue Table and all Inspector tabs (`Basics`, `Audio`, `Stage`, `Lights`, `Groups`) when `Show Lock` is active, popping up an unintrusive auto-hiding toast instead.

## [1.10.8] - 2026-12-07
### Fixed & Added
- **Limiter Probe Read-Only Buffer Fallback (`media/audio_engine.py`):** Added a `Gst.MapFlags.READ` -> NumPy copy -> `peer.chain(new_buf)` + `DROP` fallback in `_attach_limiter_probe()` whenever upstream passthrough buffers are read-only, so `Max Amplitude` (`-80..0 dB`) always limits audio cleanly.
- **Preserved `gain_db` During Slice/Dot Edits (`media/audio_engine.py`):** Updated `update_live_envelope()` to include `cue.gain_db` alongside `interpolate_volume_db()`, preventing full-volume glimpses when adjusting slices or dots on low-gain tracks.
- **High-Resolution Waveform & 128x Zoom (`media/waveform.py`, `ui/waveform_widget.py`):** Increased `DEFAULT_BINS` from `2000` to `12000` (with `PEAKS_VERSION = 2` cache refresh) and expanded `WaveformWidget.set_zoom()` from `16x` up to `128x`.

## [1.10.7] - 2026-12-07
### Fixed & Added
- **Limiter Probe In-Place `Gst.Buffer` Fix (`media/audio_engine.py`):** Removed `info.set_buffer()` (unsupported on PyGObject `PadProbeInfo`) and switched `_attach_limiter_probe()` to direct in-place `buf.map(READ | WRITE)` processing.
- **Reliable `P` Pause Shortcut (`ui/main_window.py`):** Handled `Qt.Key_P` directly in `eventFilter()` when `SPACEBAR ARMED` is active and updated `_pause_selected()` to pause/resume active running/paused cues even after `standby` has advanced to the next cue.
- **Staggered, Draggable, & Deletable Slice Markers (`ui/waveform_widget.py`):** Vertically staggered overlapping slice flags so every flag is cleanly clickable, added left-click drag to reposition slice dividers, and added a right-click context menu (`Edit Repeat...` / `Delete Slice`).

## [1.10.6] - 2026-12-07
### Fixed
- **Enter Applies & Exits Textboxes (`ui/main_window.py`):** Pressing `Enter`/`Return` in any `QLineEdit`, `QSpinBox`, or `QDoubleSpinBox` now commits the edited value, clears focus, and returns focus to the cue table (`SPACEBAR ARMED`).
- **Limiter Probe `Gst.Buffer` Safe Copy (`media/audio_engine.py`):** Replaced `buf.is_writable()`/`buf.copy()` with `buf.map(Gst.MapFlags.READ)` + `Gst.Buffer.new_wrapped(arr.tobytes())` in `_attach_limiter_probe()`, eliminating all `Gst.Buffer` attribute/permission crashes.
- **Slice Split Model & Double-Click Signal (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Implemented true `K` dividers -> `K+1` parts (`S1..SK+1`, where `slice_head_repeat` controls Part 1 and each divider controls the part following it, so setting `S2` to `0` skips from `S1` straight to `S3`) and fixed `mouseDoubleClickEvent` to emit `volume_points_changed`.

## [1.10.5] - 2026-12-07
### Fixed
- **Limiter Probe `Gst.Buffer` Crash (`media/audio_engine.py`):** Replaced `buf.make_writable()` (unavailable on PyGObject `Gst.Buffer`) with `buf if buf.is_writable() else buf.copy()` + `info.set_buffer()`, eliminating the `AttributeError` and segfault when enabling the True Peak Limiter.
- **Scrub Seek Position at Non-1x Speeds (`media/audio_engine.py`):** Pre-divided `seek_simple` target timestamps by `playback_rate` so GStreamer's `pitch` element (`tempo * rate` upstream seek scaling) lands on the exact waveform click position instead of jumping to the end at `2x`.
- **Re-clicking Last Cue After Completion (`ui/main_window.py`):** Cleared `currentIndex()` alongside `clearSelection()` at the end of the cuelist and connected `cue_table.clicked` to `_on_table_clicked()`, so clicking the final cue immediately re-arms `standby_cue_id` for replay.

## [1.10.4] - 2026-12-07
### Fixed & Added
- **End-of-Chain True Peak Limiter (`media/audio_engine.py`):** Moved `cue_comp_gain` (Input Boost) and `cue_limiter` (Max Amplitude) to the very end of the audio chain (post-EQ, Delay, Reverb, Gain, and Volume Dots) and ensured `buf.make_writable()` + peak safety clamp in `_attach_limiter_probe()`.
- **Scrubbing Sync at Non-1x Speeds & Active Cues Timer (`core/engine.py`, `ui/waveform_widget.py`, `ui/main_window.py`):** Added `CueEngine.seek_cue()` and synced `phase_start_ns` on start/scrub so scrubbing at `0.25x–4.0x` keeps `CueEngine` completion and Active Cues elapsed/remaining timers accurate.
- **Trimmed Fade-In / Fade-Out Accuracy (`media/audio_engine.py`):** Initialized `fade_env = 0.0` before `PLAYING` + `PAUSED` seek when `fade_in_ms > 0` (preventing a loud start pop) and used `smoothstep` reaching `0.0` 25 ms before `end_time_ms` for complete fade-outs.
- **End-of-Cuelist Selection Clear (`ui/main_window.py`):** Cleared `cue_table` selection when `standby_cue_id` is `None` so finished cues at the end of a playlist don't stay highlighted as ready.
- **`MM:SS:MS` Time Display (`ui/cue_table.py`, `ui/waveform_widget.py`):** Formatted cue durations and waveform playhead/duration overlays as `MM:SS:MS` (`00:00:000`).
- **Slice Repeat Counts (`media/audio_engine.py`, `ui/waveform_widget.py`):** Added per-slice `repeat` values (`0` = skip slice, `1` = play once default, `2+` = loop N times before continuing, empty/`None` = loop until devamped), editable via double-click on slice flags.

## [1.10.3] - 2026-12-07
### Fixed
- **Distortion-Free Envelope True Peak Limiter (`media/audio_engine.py`, `ui/waveform_widget.py`):** Replaced the instantaneous `audiodynamic` sample clipper with a smooth envelope-following NumPy peak limiter pad probe on `identity name=cue_limiter` (fast attack + smooth ~70 ms release) and expanded `Max Amplitude` down to `-80.0 dB` with zero square-wave distortion.
- **1500 ms Panic Fade Isolation (`media/audio_engine.py`, `media/video_gl.py`):** Detached active audio/visual layers into `_panic_tails` / `__panic_*` layers during `panic_fade()` so `load_cue()` resetting the cue to `Loaded` and triggering `GO` / `Preview` mid-fade never cancels the 1500 ms fade-out or revives the panicked track's volume.
- **Playhead Speed Compensation (`media/audio_engine.py`, `ui/main_window.py`):** Scaled `_handle_pos_ms()` and `VideoCue` playhead fallback by `playback_rate` so the waveform playhead tracks `0.25x–4.0x` playback speed accurately.

## [1.10.2] - 2026-12-07
### Fixed & Added
- **True Peak Limiter Compression Ratio (`media/audio_engine.py`):** Fixed `cue_limiter` (`audiodynamic`) `ratio` from `20.0` (which expanded overshoots) to `0.02` (50:1 downward brickwall limiting) when enabled and `1.0` when bypassed, so lowering `Max Amplitude` cleanly limits peaks without boosting volume.
- **Live Delay Buffer (`media/audio_engine.py`):** Pre-allocated `max-delay=2000000000` (2 s) on `audioecho name=cue_delay` so enabling Delay or changing Delay Time live mid-playback works immediately without restarting the track.
- **Green Gain Slider Handle (`ui/waveform_widget.py`):** Styled the vertical `gain_slider` handle and `gain_spin` up-button in bright `#50C878` green for clear visibility against the dark theme.
- **Panic Auto-Resets Cues to Loaded (`core/engine.py`):** `panic()` and `hard_blackout()` now call `load_cue()` on stopped cues so cues immediately return to `Loaded` state without needing to click away and back.
- **Active Cues Elapsed/Remaining Timers & Ellipsised Names (`ui/main_window.py`):** Updated `_refresh_active_sidebar()` to show cue number, ellipsised short cue name, and live `elapsed / -remaining` timers.
- **Video Audio Playback & Full DSP Effects (`core/show_model.py`, `core/engine.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Routed `VideoCue` audio through `AudioEngine` (silently ignoring silent video files) and enabled `dsp_tabs` + `bus_combo` for `VideoCue` so videos play audio with full EQ, Peak Limiter, Delay, Reverb, Gain, Volume Dots, and Pan Dots.

## [1.10.1] - 2026-12-07
### Fixed & Added
- **Live Audio DSP Bypass (`media/audio_engine.py`):** Always keep `cue_delay` (`audioecho`) and `cue_reverb` (`freeverb`) in the GStreamer pipeline and explicitly zero `intensity`/`feedback`/`level` in `update_live_dsp()` when toggled OFF, so toggling any audio effect OFF immediately silences it during playback.
- **Adobe Audition-Style True Peak Limiter (`media/audio_engine.py`, `ui/waveform_widget.py`):** Simplified the `Comp` tab to the two core True Peak Limiter controls (**Max Amplitude** `ceiling_db` and **Input Boost** `makeup_db`), placed `cue_comp_gain` before `cue_limiter` in GStreamer, and updated `DynamicsCurveWidget` to match.
- **Vertical Gain Slider (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Added a `-55 dB` to `+24 dB` (1 dB step) vertical `Gain` slider with type-in spinbox to the left of the waveform graph, working in tandem with volume dots (`gain_db + interpolate_volume_db(...)`) and dual-stage `cue_vol`/`cue_vol2` scaling.
- **Audio Crossfade as Basic Fade In / Fade Out (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Added `In(s)` / `Out(s)` fade controls and enabled `Xfade` when `Loop` is OFF to apply smooth equal-power Fade In and Fade Out envelopes.
- **Playback Speed Duration Compensation & Crash Fix (`core/show_model.py`, `core/engine.py`, `media/audio_engine.py`, `ui/cue_table.py`):** Added `effective_cue_duration_ms()` (scaling active span by `1 / playback_rate`) for `CueEngine.tick()`, follow cues, group durations, and cue table progress; rescaled `started_ns` on live speed changes; and removed streaming-thread `_on_eos`/`_on_error` callbacks from `_on_bus_sync` to prevent crashes at non-1x speeds.

## [1.10.0] - 2026-12-07
### Fixed & Added
- **Unstretched Alpha Image Rotation (`media/video_gl.py`):** `transform_layer_image()` now accepts `target_aspect` and pads non-matching source images into a transparent target-aspect canvas before rotation so rotating alpha PNGs inside `16:9` surfaces never stretches or skews proportions.
- **Auto-Reset Completed Cues to Loaded (`core/engine.py`):** `_complete_cue()` now calls `load_cue(cue.id)` on finished cues so completed cues immediately return to `Loaded` state for fast retesting during show setup.
- **Adobe Audition-Style Peak Limiter (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Replaced the basic compressor with `DynamicsCurveWidget` (interactive Input/Output transfer curve, draggable Threshold/Ceiling node, live Gain Reduction & Output meter, Attack ms slider, Makeup Boost, and true brickwall `audiodynamic name=cue_limiter` ceiling stage).
- **Reliable Cue Hotkey Triggers (`ui/main_window.py`):** Installed a window-level `eventFilter()` so assigned cue hotkeys (e.g. `9`) fire `trigger_out_of_band(..., source="hotkey")` reliably whenever `Spacebar Armed` is enabled and no text editor has focus.
- **Reworked Lighting Patch & Group Management (`ui/light_inspector.py`):** Split the left column into spacious `Patch Fixtures` (with quick `+ Add to Group` / `- Remove from Group` controls) and `Fixture Groups` tabs (with a 1-click checkable `group_checklist` to add or remove any fixture from the selected group).
- **Lag-Free Video Scrub Proxy Cache (`media/video_gl.py`):** Added `proxy_video_path()`, background 320p intra-only (`-g 1`) MP4 proxy generation in `.showcue_cache/`, and 40ms debounced async frame decoding in `StagePreviewWidget` for smooth, low-CPU stage preview scrubbing.

## [1.9.2] - 2026-12-07
### Fixed & Added
- **Panic Auto-Exits Fullscreen Stage Output (`media/video_gl.py`):** `VideoStageManager.hard_blackout()` now triggers `_on_visual_idle()` so single-Esc panic fade completion and double-Esc hard blackout automatically exit fullscreen and hide `StageOutputWindow` instead of leaving the main display black.
- **Live Parametric EQ, Draggable HPF/LPF Dots, & Compressor + Makeup Gain (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):**
  - Always include `cue_hpf`, `cue_lpf`, `cue_eq`, `cue_comp`, and `cue_comp_gain` in GStreamer audio pipelines (transparently bypassed when off) so toggling or adjusting EQ, HPF, LPF, or Compressor works live in real time.
  - Added an `EQ On` master enable/bypass button and draggable Cyan (`HPF`) and Orange (`LPF`) filter dots on `ParametricEQWidget` (horizontal = frequency, vertical = rolloff slope `6–36 dB/oct`).
  - Added a **Makeup Gain** (`0..+24 dB`) slider and extended Compressor ratio up to `20.0:1` to boost lower volumes cleanly into a hard threshold ceiling.
- **Bilinear Corner-Pin Surface Mapping (`media/video_gl.py`):** Subdivided `2x2` surfaces into a smooth `5x5` bilinear mesh in `_draw_image_warped_to_surface()` so dragging one corner never triggers projective `1/q` opposite-corner blowup or flipping.
- **Stage Preview Scrubbing & Offline Image Preview (`media/video_gl.py`, `ui/surface_editor.py`):** Added a `Scrub` slider under `Stage Output Preview` and live offline rendering of selected `ImageCue`, `TextCue`, and scrubbed `VideoCue` frames through all transforms, crops, vignettes, and surface warps.

## [1.9.1] - 2026-12-07
### Fixed & Improved
- **Fade-Out `FadeCurve` Crash (`core/engine.py`):** Imported `FadeCurve` into `core/engine.py` so timed `fade_out_ms` auto-fade in `CueEngine.tick()` runs cleanly without `NameError`.
- **Playhead Freeze During Live Edits (`ui/main_window.py`, `ui/waveform_widget.py`):** Replaced full table resets (`refresh_all()`) on audio/visual edits with per-row `refresh_cue()` so `cue_table.currentIndex()` stays intact, and drove waveform playhead updates from `audio_inspector.current_cue` during `_on_tick()`.
- **Armed Checkbox Overlap (`ui/cue_table.py`):** Moved the standby `▶` indicator to the right edge of `COL_ARMED` (with `58px` column width) so it never overlaps the Armed checkbox.
- **Middle-Mouse Wavegraph Pan (`ui/waveform_widget.py`):** Added middle-mouse click-hold-drag panning on zoomed waveforms (`1.0x–16.0x`), synced with `zoom_scroll`.
- **Right-Click Slider Reset (`ui/slider_utils.py`, `ui/waveform_widget.py`, `ui/surface_editor.py`, `ui/light_inspector.py`):** Right-clicking any slider across Audio DSP, Video/Vignette/Transform/Crop, and Lighting resets it to its default value.
- **Suppress `vaapiblend` Startup Warning (`start.sh`):** Updated `GST_DEBUG=1` in `start.sh` so GStreamer startup plugin-scan `WARN` logs stay silent.

## [1.9.0] - 2026-12-07
### Added & Fixed
- **Visual Drag-Drop Guide, Drop Into Group, Multi-Delete & Full Undo (`ui/cue_table.py`, `ui/main_window.py`):** Added a live blue insertion line during row drag-reordering, a `"↳ Drop inside Group"` highlight target when dragging onto a `GroupCue`, multi-row `Delete` / `Backspace`, and `QUndoCommand` support (`Ctrl+Z` / `Ctrl+Y`) across grouping, ungrouping, moving into groups, deleting, and cycling follow modes.
- **Reliable Spacebar-Armed Hotkeys + `C` Follow Cycle (`ui/main_window.py`):** Promoted `Space`, `P`, `L`, `S`, `V`, `C`, `G`, and `Delete` to `Qt.ApplicationShortcut` gated by `_is_spacebar_armed()` so hotkeys always fire when `SPACEBAR ARMED` is active; added `C` to cycle `follow_mode` (`none -> auto_continue -> auto_follow`).
- **Auto-Load on Stop & Stage Fullscreen Lifecycle (`core/engine.py`, `media/video_gl.py`, `ui/surface_editor.py`, `ui/main_window.py`):** Cues now auto-load (`LOADED`) when stopped; `StageOutputWindow` hides the cursor (`Qt.BlankCursor`) and automatically closes fullscreen when visual cues finish unless **`Blackout Disp`** is enabled; `StagePreviewWidget` now matches the output display aspect ratio instead of stretching square.
- **Audio Tab Enhancements (`ui/waveform_widget.py`, `ui/main_window.py`):** `VideoCue` audio waveforms now display in the `Audio & DSP` tab; added wavegraph zoom (`−`, `+`, `Fit`, scroll wheel, and horizontal scrollbar), interactive toggle buttons instead of checkboxes, single-dot right-click reset to unity (`0.0 dB`), and removed redundant dot hover tooltips.
- **Video/Image Fade Out & Textboxes (`core/show_model.py`, `core/engine.py`, `ui/surface_editor.py`):** Added `fade_out_ms` auto-fade timer before cue end, replaced crossfade sliders with `Fade In (s)` and `Fade Out (s)` textboxes, and constrained Vignette slider ranges (`Size/W/H <= 100%`, `Edges <= 50%`) to prevent direction reversal.
- **External Fixtures & Groups Window + Show Bundle Export (`ui/light_inspector.py`, `ui/main_window.py`):** Added `Pop-Out Fixtures & Groups` dialog with `Update Cue` and `Export Fixtures & Groups...`, added `File -> Export Show Bundle (.zip)...` to package `.cueshow` + all referenced media files, and set `GST_DEBUG=1` to suppress `vaapiblend` startup warnings.

## [1.8.1] - 2026-12-06
### Fixed
- **Audio Cue Crash (`gstpipewirepool` Segfault) & Startup ALSA/OSS Warnings (`media/audio_engine.py`):**
  - Replaced `pipewiresink` (which triggered `gstpipewirepool: acquire_buffer: queue empty` -> `SIGSEGV` on Linux) with `pulsesink` (`pulsesink device="..."` via `pipewire-pulse`, falling back to `pipewiresink` / `autoaudiosink`).
  - Removed streaming-thread `bus.set_sync_handler` callbacks in `AudioEngine` and switched to lock-free `bus.pop_filtered(EOS | ERROR)` polling in `tick_50hz()`, plus `set_state(NULL)` pipeline teardown outside `self._lock`.
  - Added `audio/x-raw ! audioconvert ! audioresample ! audio/x-raw,format=F32LE,channels=2` caps isolation after `decodebin` so mono/multi-channel tracks and embedded cover-art pads never trigger `video-info` errors or `audiopanorama` negotiation failures.
  - Prioritized `pactl -f json list sinks` before `Gst.DeviceMonitor` in `discover_audio_output_devices()` to eliminate startup `alsalib` / `ossdeviceprovider0` probe warnings.

## [1.8.0] - 2026-12-06
### Added & Fixed
- **Tear-Free N x M Projection Mesh Warping (`media/video_gl.py`, `ui/surface_editor.py`):** Replaced fragile `QTransform.quadToQuad` sub-cell drawing on subdivided meshes (`>2x2` rows/cols or concave quads) with a 4-triangle centroid fan exact affine solver plus 0.6px seam-sealing clipping paths so adding rows/columns and dragging any point around never tears or drops cells. Added Euclidean nearest-vertex picking and active handle highlight on `MeshCanvas`.
- **Easy Video & Image Crossfade (`core/show_model.py`, `media/video_gl.py`, `ui/surface_editor.py`):** Added `fade_in_ms` (`0.0–60.0s` slider + spinbox) on `VideoCue`, `ImageCue`, and `TextCue` so triggering a cue smoothly S-curve fades in while fading out prior layers on the same projection surface.
- **Opacity Slider, Layer Z-Order, 4-Way Crop, & Translation/Scale/Rotate/Flip (`core/show_model.py`, `media/video_gl.py`, `ui/surface_editor.py`):** Added an `Opacity` slider (`0–100%`), `Layer Order` (`z_order` stacking across concurrent images/videos), `Move X / Move Y` translation, proportional `Lock Aspect Ratio` or independent `Scale W / Scale H`, `Rotate` (`-180°..+180°`), `Flip H / Flip V`, and 4-sided `Crop Top / Bottom / Left / Right` (`0–48%`) with live stage preview/output updates.
- **Intuitive Vignette Controls (`ui/surface_editor.py`):** Separated Vignette settings so each parameter (`Size`, `Width`, `Height`, `Depth`, `Softness`, `Left/Right/Top/Bottom Edge`) has its own dedicated labeled slider row with percentage readout inside a scrollable panel.

## [1.7.0] - 2026-12-06
### Added & Fixed
- **Volume Dot `# dB` & Panning Dot `%` Readouts (`ui/waveform_widget.py`):** Added painted value pills and hover/drag tooltips on waveform keyframes showing exact `#.# dB` (`+0.0 dB`, `-6.5 dB`) for green volume dots and `%` left/center/right (`50% L`, `0% C`, `100% R`) for yellow panning dots.
- **Unselectable Playhead Trim Handles in Edit Modes (`ui/waveform_widget.py`):** Disabled Start/End trim handle selection and cursor overrides while `Edit Volume Dots` or `Edit Pan Dots` is enabled so edge dots at `0 ms` and end trim can be grabbed and moved freely.
- **Audio Crossfade Loop (`core/show_model.py`, `media/audio_engine.py`, `ui/waveform_widget.py`):** Added `loop_crossfade_enabled` and `loop_crossfade_ms` (`10–10000 ms` `Xfade` toggle & spinbox), equal-power (`sin`/`cos`) head/tail crossfade gain curve, and overlapping outgoing tail playback across loop boundaries.
- **QLab-Style Cue Grouping: Timeline & Playlist (`core/show_model.py`, `core/engine.py`, `ui/cue_table.py`, `ui/group_inspector.py`, `ui/main_window.py`):** Added expandable/collapsible hierarchical Group nesting in the Cue List, `Group Sel` (`Ctrl+G`) & context-menu grouping/ungrouping, a dedicated **Group Cue** inspector tab (`Timeline` simultaneous offsets vs `Playlist` sequential playback with optional `Loop Playlist`), child pre-wait Timeline offset editing, standby advancement past groups on GO, and cascading Group Stop/Pause control.

## [1.6.0] - 2026-12-06
### Added
- **Yellow Panning Dots & Stereo Pan Curve (`ui/waveform_widget.py`, `media/audio_engine.py`, `core/show_model.py`):** Added `pan_points` (`-1.0` Left to `+1.0` Right) rendered as a yellow (`#FFD166`) waveform overlay curve and draggable keyframes gated by an `Edit Pan Dots` toggle (mutually exclusive with `Edit Volume Dots` so default click/drag still scrubs cleanly) and automated live at 50 Hz via GStreamer `audiopanorama`.
- **Mix Sends & Output Device Patching (`ui/waveform_widget.py`, `media/audio_engine.py`, `core/show_model.py`):** Added a scrollable `Sends & Routing` tab inside the Audio DSP Inspector featuring per-cue **Mix Sends** (enable toggles and `-60..+12 dB` sliders routed post-FX via GStreamer `tee` + `volume` + `pipewiresink target-object=...`) and an **Output Device Patching** panel using `Gst.DeviceMonitor` (`Audio/Sink`) + `pactl` sink discovery with `Scan Devices`, `+ Bus`, and `- Bus` controls for USB headphones, external interfaces, and USB mixers.

## [1.5.3] - 2026-12-06
### Fixed & Improved
- **Video EOS Crash & Audio Pad Error (`media/video_gl.py`):** Replaced `new-sample` + `set_state(NULL)` lock inversion with lock-free `try-pull-sample` polling (`emit-signals=false`), explicit Python `decodebin` `pad-added` filtering (linking `video/` pads only and ignoring `audio/` pads), and `Gst.Bus` EOS/ERROR cleanup outside the mutex so short videos finish cleanly without crashing.
- **Real-Time Audio Speed Control (`media/audio_engine.py`):** Kept `pitch name=cue_pitch` in the GStreamer pipeline unconditionally (even when starting at `1.0x`) so changing playback `Speed` or `Pitch` updates running tracks live without stopping or reloading.
- **HPF & LPF Inside EQ Tab (`ui/waveform_widget.py`):** Integrated HPF and LPF toggles/cutoffs directly into the `EQ` tab beneath the live `ParametricEQWidget` curve (5 clean tabs: `EQ`, `Pitch`, `Comp`, `Delay`, `Reverb`).
- **Compact Window Width (`ui/main_window.py`, `ui/surface_editor.py`, `ui/waveform_widget.py`):** Split the Top Toolbar and Audio controls into 2 compact rows and constrained display combo sizing so the window fits comfortably without stretching extra wide.
- **Per-Cue Output Mode (`core/show_model.py`, `ui/surface_editor.py`, `ui/main_window.py`):** Added `display_mode` (`Follow Toolbar`, `Windowed (Main Display)`, `Fullscreen`) to `VideoCue`, `ImageCue`, and `TextCue` so cues can pre-select windowed or fullscreen output before firing.

## [1.5.2] - 2026-12-06
### Fixed
- **Main-Display Stage Output Rendering (`media/video_gl.py`, `ui/main_window.py`, `ui/surface_editor.py`):** Replaced `paintEvent()` with `paintGL()` on `StageOutputWindow(QOpenGLWidget)` so Qt6 OpenGL actually renders video/image/text layers into the active framebuffer instead of showing a blank window.
- **Single-Display Friendly Output (`ui/main_window.py`, `ui/surface_editor.py`):** Clamped `surface.display_index` to available screens (`Disp 0` when no external projector is attached), added a **Fullscreen / Windowed** stage mode selector (defaulting to floating `Windowed` on 1-display setups so it doesn't cover the cue list), added `Ctrl+O` / `F11` global toggle, and auto-opened `StageOutputWindow` when firing Video/Image/Text cues via `GO`.

## [1.5.1] - 2026-12-06
### Fixed
- **Audio Pre-Play Scrub Crash (`media/audio_engine.py`):** Guarded `seek_ms()` so scrubbing before playback stores `pending_seek_ms` safely and waits for GStreamer preroll (`get_state(200ms)`) on `start_cue()` instead of flushing an un-linked `decodebin` / `pipewiresink` buffer pool.
- **Dedicated Effect Tabs (`ui/waveform_widget.py`):** Split Audio DSP into 6 individual tabs (`EQ`, `Filters`, `Pitch`, `Comp`, `Delay`, `Reverb`).
- **Video Pipeline & VA-API Driver (`media/video_gl.py`, `start.sh`):** Filtered `decodebin ! video/x-raw ! queue` to prevent audio pads from reaching `videoconvert` (`gst_video_info_from_caps: wrong name 'audio/x-raw'`), and defaulted `LIBVA_DRIVER_NAME=i965` in `start.sh` for 2012 Ivy Bridge HD 4000.

## [1.5.0] - 2026-12-06
### Fixed & Added
- **Cue List Drag-to-Reorder (`ui/cue_table.py`, `ui/main_window.py`):** Added `Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled`, `supportedDropActions()`, `mimeTypes()`, and `viewport().setAcceptDrops(True)` on `CueTableModel` / `CueTableView` so dragging cues up/down in the cuelist works reliably (plus `Alt+Up` / `Alt+Down` keyboard reordering with `QUndoStack` support).
- **Unique Cue Numbers & Names (`core/show_model.py`, `ui/main_window.py`):** Enforced unique non-empty cue numbers and case-insensitive unique cue names across inline table edits, Basics tab edits, `+ Add Cue`, and desktop file drops (auto-disambiguating dropped files as `name (2)`, etc.).
- **Optional Auto-Numbering (`core/show_model.py`, `ui/main_window.py`):** Added an **`Auto-#`** toggle in the Top Toolbar (`ShowSettings.auto_number_cues`) so operators can turn off auto-numbering and create/drop multiple unnumbered (`""`) cues.

## [1.4.0] - 2026-12-06
### Added & Fixed
- **Live Video Frame Decoding & Preview (`media/video_gl.py`):** Switched video decode pipeline to `decodebin ! queue ! videoconvert ! video/x-raw,format=RGBA ! appsink` with `try-pull-sample` polling and immediate `ffmpeg` frame seeding so both Stage Output and Operator Preview display live video frames instead of filename placeholders.
- **Output Device Selector (`ui/main_window.py`, `ui/surface_editor.py`):** Added physical screen/projector pickers (`Out 0 / Out 1...`) in both the Top Toolbar and Video Surfaces tab with live `QScreen` binding and fullscreen Stage Output switching.
- **Calibration Test Card (`media/video_gl.py`):** Replaced the green outline text with a full 16×9 alignment grid, corner target reticles, center geometry circle, SMPTE color bars, and warped surface mapping.
- **Vignette System (`core/show_model.py`, `media/video_gl.py`, `ui/surface_editor.py`):** Added 4 vignette styles (`radial_ellipse`, `rounded_rect`, `linear_sides`, `soft_oval`) with adjustable size, length/width, height, depth, softness, and independent Left/Right/Top/Bottom side sliders.
- **`screen` Blend Mode (`media/video_gl.py`, `ui/surface_editor.py`):** Added `CompositionMode_Screen` alongside `normal`, `additive`, and `multiply`.
- **Distinct Cue Highlighting (`ui/theme.py`, `ui/cue_table.py`):** Separated **Selected/Standby** (cobalt `#1A365D` + `#4DA3FF` outline) from **Playing (`RUNNING`)** (forest emerald `#174D2B` + bold `#50C878` text) and **Paused** (amber `#4A3508` + bold `#FFD166`).
- **Drag-Drop Media Replace & Resolution Re-encode (`ui/surface_editor.py`, `media/transcoder.py`, `ui/main_window.py`):** Enabled drag-and-drop directly onto the `Select / Drop Video` button to replace cue media, and added `ReencodeOptionsDialog` with target resolution presets (`1080p`, `720p`, `XGA`, `480p`, or original), CRF quality, and deinterlace options.

## [1.3.0] - 2026-12-06
### Changed & Added
- **Interactive Parametric EQ Graph (`ui/waveform_widget.py`):** Replaced the tall 5-slider EQ stack with a compact 20 Hz–20 kHz logarithmic EQ curve editor (`ParametricEQWidget`) showing live combined HPF/5-band/LPF response, draggable frequency/gain nodes, mouse-wheel + slider bandwidth (Q) control, and double-click band toggle.
- **Big Trim Handles, Track Scrubbing & Gated Volume Editing (`ui/waveform_widget.py`, `media/audio_engine.py`):** Enlarged Start/End trim handles (`16×22 px` flag tabs with `14 px` grab zone), added click/drag playhead scrubbing (`AudioEngine.seek_ms`) by default, and gated volume-dot creation behind the `Edit Volume Dots` checkbox.
- **Playback Speed vs. Pitch Fix (`media/audio_engine.py`):** Fixed GStreamer `pitch` element property mapping (`tempo` for speed-preserving time-stretch vs. `rate` for varispeed) so `Speed` changes actual playback rate instead of pitch only, plus live `update_live_dsp()` updates.
- **Dialed Audio FX & Loop Count/Infinite (`ui/waveform_widget.py`):** Added full parameter sliders/spinboxes for Pitch (`-12..+12 st`), HPF/LPF cutoffs, Compressor (threshold/ratio), Delay (time/feedback/mix), and Reverb (room/damping/wet-dry), plus `∞ Inf` and finite `Count (1–999)` loop controls.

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
