# QCue — Bug Fix Learning Notes

A plain-English summary of bugs encountered while building **QCue**, why they happened, and how they were fixed.

---

## 1. Cue List & UI Interaction

### Armed Checkboxes Toggling Multiple Cues & Highlighting Glitches
- **The Bug:** Clicking the `Armed` checkbox on one cue would sometimes arm/disarm other previously selected cues, and random columns (especially `Status`) would lose or keep their highlight inconsistently.
- **Why It Happened:** Qt's default table view treats a click on a row as a selection/check event across the active selection, and our custom row painter was leaving Qt's built-in selection state enabled on top of our own background fill.
- **How It Was Fixed:** We intercepted left-clicks on the `Armed` column directly so they only toggle that exact row, painted a uniform full-row background across all columns, and forced the table viewport to repaint cleanly whenever selection or focus changes.

### Stale Highlights Lingering After Clicking Away
- **The Bug:** Clicking a cue highlighted it with a border, clicking away left it highlighted without a border, and clicking different cues left partial column highlights behind.
- **Why It Happened:** When the table lost focus or changed selection, Qt only repainted the individual cells it thought changed, leaving 1.5px border edges and old background colors behind in untouched cells.
- **How It Was Fixed:** Triggered a full `viewport().update()` on selection change, focus-in, and focus-out, and tightened the selection border pen to 1px so it stays inside the row.

### Spacebar Stopping Working After Using a Dropdown Menu
- **The Bug:** After picking an option from any dropdown menu (`QComboBox`), pressing Spacebar would no longer trigger `GO` even though the user wasn't typing in a text box.
- **Why It Happened:** Qt leaves keyboard focus on the dropdown widget after you pick an item, and our spacebar-arming check treated *any* focused widget outside the cue table as "unsafe for spacebar."
- **How It Was Fixed:** Non-editable dropdowns no longer block `SPACEBAR ARMED`, and picking an item from a dropdown automatically returns focus to the cue list.

### Pressing `Enter` Didn't Exit Text Boxes
- **The Bug:** After typing a value into a text or number box in the inspector, pressing `Enter` didn't return focus to the cue list, so Spacebar stayed disarmed.
- **Why It Happened:** Text boxes (`QLineEdit`, `QSpinBox`, `QDoubleSpinBox`) don't automatically give up focus on `Enter` unless you tell them to.
- **How It Was Fixed:** Added an event filter so pressing `Enter`/`Return` in any inspector input commits the edit, clears focus, and returns focus to the cue list.

### Show Lock Didn't Block Everything
- **The Bug:** Turning on `Show Lock` still allowed edits in several inspector tabs (levels, effects, cropping, etc.).
- **Why It Happened:** The lock flag was only checked in a few places (like cue table drag/drop) instead of every control.
- **How It Was Fixed:** Guarded all Cue Table and Inspector edits behind `show_locked` and popped up a small auto-hiding toast message whenever an edit is attempted while locked.

### Only `Hotkey` Was Editable by Double-Clicking in the Cue List
- **The Bug:** Double-clicking `Pre-Wait`, `Duration`, `Post-Wait`, or `Follow` in the cue list did nothing, and changes needed to stay in sync with the inspector.
- **Why It Happened:** Only `Cue #`, `Name`, `Notes`, and `Hotkey` were marked as editable in the table model's `flags()`.
- **How It Was Fixed:** Marked `Pre-Wait`, `Duration` (for non-group cues), `Post-Wait`, and `Follow` as editable, added a dropdown editor for `Follow`, parsed time strings into milliseconds, and synced edits straight to the inspector.

### Shared Hotkeys Only Triggered the First Cue
- **The Bug:** If two or more cues shared the same hotkey, pressing that key only fired the first cue in the list.
- **Why It Happened:** The hotkey loop had a `return True` right after triggering the first matching cue, exiting early.
- **How It Was Fixed:** Changed the loop to collect and trigger *all* matching cues before returning.

### Inspector Toggle Button Wasted a Full Row
- **The Bug:** The `Hide/Show Inspector` button stretched across its own full-width row above the bottom panel.
- **Why It Happened:** It was added directly to the main vertical layout instead of the top toolbar.
- **How It Was Fixed:** Moved it into the top transport toolbar row (`▾ Inspector` / `▸ Inspector`).

---

## 2. Fade Cues & Interactive Cues

### Fade Cue Reverted to Original Volume After Finishing
- **The Bug:** A `FadeCue` would fade an audio track down smoothly, but the instant the fade ended, the track jumped right back to its original volume.
- **Why It Happened:** The audio engine's 50 Hz update tick recalculated volume from the cue's saved `gain_db` and volume dots, overwriting the finished fade because nothing recorded the fade's final target level.
- **How It Was Fixed:** Stored a `fade_hold_db` on the active audio playback handle when a fade finishes, so the track holds its faded level until stopped or faded again.

### Fade Cue Parameters Reset Right After Editing Them
- **The Bug:** Changing settings in the `Fade Cue` inspector (target dB, opacity, duration, stop-when-done) caused them to immediately snap back to their old values.
- **Why It Happened:** Updating the cue model emitted a refresh that re-ran `_sync_inspector_to_cue()`, which overwrote the inspector widgets mid-edit before the new values finished saving.
- **How It Was Fixed:** Added a `_syncing_fade` guard flag while applying edits so the inspector doesn't overwrite itself during a user change.

### Fade Cue With "Stop When Complete" Left Progress Bars Running
- **The Bug:** When a `FadeCue` with `Stop Target When Done` finished, the audio/video stopped playing, but the targeted cue in the Cue List and Active Running Cues kept showing a running progress bar.
- **Why It Happened:** The audio and video backends stopped their own playback when the fade ended, but `CueEngine` itself was never told to mark the targeted cue (or group) as `STOPPED`.
- **How It Was Fixed:** Updated `CueEngine._complete_cue()` to call `stop_cue()` on the target when a `FadeCue` with `stop_target_when_done` finishes.

---

## 3. Audio Engine & Waveform

### Playhead Stopped ~100–125 ms Before the End of the Track
- **The Bug:** On the waveform graph, the playhead stopped slightly early (varying randomly around 100–125 ms before the end) instead of reaching the end marker.
- **Why It Happened:** The audio backend estimated position by subtracting the audio sink's buffer latency, and the UI stopped polling as soon as the track finished without snapping to the true end time.
- **How It Was Fixed:** Removed the artificial buffer-lag subtraction in position queries and snapped the playhead cleanly to `end_time_ms` when a cue completes naturally.

### Scrubbing at Fast/Slow Speeds Jumped to the Wrong Place
- **The Bug:** Clicking on the waveform while a track was set to `2x` or `0.5x` speed caused the playhead to jump to the wrong timestamp (or straight to the end at `2x`).
- **Why It Happened:** GStreamer's `pitch` element scales seek timestamps by `playback_rate` upstream, so passing an unscaled timestamp caused a double-multiplication.
- **How It Was Fixed:** Pre-divided the seek target by `playback_rate` before calling `seek_simple`, and synced `CueEngine`'s elapsed timer on seek.

### Peak Limiter Crashed or Boosted Volume Instead of Limiting
- **The Bug:** Turning on the True Peak Limiter either expanded peaks louder instead of clamping them, caused square-wave clipping distortion, or crashed with `Gst.Buffer` permission/attribute errors on PyGObject.
- **Why It Happened:** Initially the compression ratio was inverted (`20.0` instead of `0.02`), then instantaneous sample clipping caused harsh distortion, and PyGObject's `Gst.Buffer` didn't support `.make_writable()` or `.set_buffer()` in that probe context.
- **How It Was Fixed:** Built a smooth envelope-following NumPy peak limiter probe that edits writable buffers in-place (with a safe read-copy fallback when upstream buffers are read-only).

### Panic Fade-Out Got Cancelled If You Hit GO or Preview Right Away
- **The Bug:** Triggering a 1500 ms `Panic` fade-out and then immediately reloading or firing the same cue cancelled the fade-out or brought the panicked track back at full volume.
- **Why It Happened:** `Panic` kept fading the track under its original `cue_id`, so restarting that `cue_id` overwrote or stopped the fade-out handle.
- **How It Was Fixed:** Detached panicked audio and visual layers onto separate temporary tail IDs so they finish their 1500 ms fade-out independently.

---

## 4. Video, Images & Stage Rendering

### Dark Crisscrossing Artifact at 50% Opacity
- **The Bug:** Lowering a video or image cue's opacity to 50% caused a dark crisscrossing grid pattern across the entire image.
- **Why It Happened:** Warped surfaces are drawn as a grid of small triangles expanded by `0.6 px` at each edge to prevent cracks. At 100% opacity that overlap is invisible, but at 50% opacity every overlapping triangle edge gets blended twice, creating dark/bright X-seams across the image.
- **How It Was Fixed:** Added a direct single-rectangle draw path for unwarped surfaces, and for warped meshes at `<100%` opacity, rendered the mesh at full 100% opacity into an offscreen image first and then composited that single image at the target opacity.

### Rotated Alpha Images Looked Stretched
- **The Bug:** Rotating a transparent PNG on a 16:9 stage squashed/stretched it instead of keeping its proportions.
- **Why It Happened:** Rotation was applied in normalized texture space before accounting for the stage's 16:9 aspect ratio.
- **How It Was Fixed:** Applied rotation in aspect-corrected pixel space so rotated images keep their true geometry.

### Re-clicking the Last Cue After It Finished Didn't Re-Arm It
- **The Bug:** After the final cue in the list finished playing, clicking it again wouldn't arm it as standby for `GO`.
- **Why It Happened:** Clearing selection at the end of the show left Qt's `currentIndex()` on that row, so clicking it again didn't fire a "row changed" signal.
- **How It Was Fixed:** Cleared `currentIndex()` along with selection at the end of the list, and connected `clicked` directly so clicking any row always re-arms it.
