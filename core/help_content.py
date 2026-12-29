"""Structured offline help documentation topics for QCue and QCue LX."""

from __future__ import annotations

from typing import Any


def get_help_topics(include_media: bool = True, app_name: str | None = None) -> list[dict[str, Any]]:
    """Return categorized help topics for the in-app Help Guide.

    Each topic dict has keys:
      - id: stable slug
      - category: sidebar group name
      - title: topic heading
      - keywords: space-separated search terms
      - html: rich HTML body (safe subset supported by QTextBrowser)
    """
    name = app_name or ("QCue" if include_media else "QCue LX")
    port = "7777" if include_media else "7774"

    topics: list[dict[str, Any]] = [
        # ── Getting Started ──────────────────────────────────────────────
        {
            "id": "getting_started",
            "category": "Getting Started",
            "title": f"Welcome to {name}",
            "keywords": "start intro overview new show open save cueshow launch quick start",
            "html": f"""
<h2>Welcome to {name}</h2>
<p>{name} is a live show control desk for cue-based theatrical productions. Use this guide while building or running a show — it stays open as a floating window so you can keep working.</p>
<div class="tip"><b>Tip:</b> Press <b>F1</b> anytime to open or focus this Help Guide. Use the search box on the left to jump straight to any feature, control, or shortcut.</div>
<h3>Basic Show Workflow</h3>
<ol>
  <li><b>Create or open a show</b> via <b>File → Show Manager…</b> or <b>Open Show…</b>. Shows are saved as <code>.cueshow</code> JSON files.</li>
  <li><b>Patch your fixtures</b> in <b>Lighting → Patch Fixtures</b> (or import an existing patch from another show via the <i>Load patch from show</i> bar).</li>
  <li><b>Build looks &amp; cues</b> using the inspector tabs (<b>Lighting</b>, <b>Chases</b>, <b>OSC</b>, <b>Cards</b>{', <b>Audio</b>, <b>Video</b>' if include_media else ''}).</li>
  <li><b>Organize &amp; time cues</b> in the cuelist and <b>Basics</b> tab (Pre-Wait, Duration, Post-Wait, Follow mode, Row Color, Hotkeys).</li>
  <li><b>Run the show</b> with <b>GO [Space]</b>, <b>Pause [P]</b>, <b>Stop [Esc]</b>, <b>Cards</b>, or the browser <b>Web Remote</b> (<code>http://&lt;local-ip&gt;:{port}</code>).</li>
</ol>
""",
        },
        {
            "id": "interop",
            "category": "Getting Started",
            "title": "Show Files & QCue / LX Interoperability",
            "keywords": "cueshow json import export lx compatibility save as backup",
            "html": """
<h2>Show Files &amp; Interoperability</h2>
<p>Both <b>QCue</b> (full multimedia) and <b>QCue LX</b> (lights-only) share the exact same <code>.cueshow</code> file format.</p>
<ul>
  <li><b>QCue LX → QCue:</b> Opens directly out of the box so you can add audio, video, image, text, or fade cues on top of an existing lighting show.</li>
  <li><b>QCue → QCue LX:</b> Non-lighting cues (<code>audio</code>, <code>video</code>, <code>image</code>, <code>text</code>, <code>fade</code>, <code>devamp</code>) are automatically omitted with a status-bar notice. Use <b>File → Save Show As…</b> so you don't overwrite your original multimedia file.</li>
  <li><b>Isolated settings:</b> Both apps use separate preferences, bundle names, and default Web Remote ports (<code>7777</code> for QCue, <code>7774</code> for QCue LX), so both can run side-by-side on the same computer.</li>
</ul>
""",
        },
        # ── Transport & Cue List ─────────────────────────────────────────
        {
            "id": "transport_safety",
            "category": "Transport & Cue List",
            "title": "GO, Stop, Pause & Safety Debounce",
            "keywords": "go space stop esc panic blackout pause resume debounce safety armed lock",
            "html": """
<h2>Transport &amp; Show Safety</h2>
<ul>
  <li><b>GO [Space]:</b> Fires the standby (highlighted) cue and advances standby to the next armed cue. Respects the <i>Spacebar Armed</i> indicator — when you're typing in a text field, the toolbar switches to <b>TEXT INPUT</b> so Spacebar types spaces instead of firing cues.</li>
  <li><b>Safety On (Debounce):</b> Prevents accidental double-taps of <b>GO</b>. Configure the cooldown window (up to <code>9999 ms</code>) in <b>File → Show Settings…</b>.</li>
  <li><b>STOP / Panic [Esc]:</b> First press smoothly fades out all active cues. Double-tap <b>Esc</b> (&lt;500 ms) hard-stops playback; configure <b>Double-Esc Lights</b> in <b>File → Show Settings…</b> to either <i>Ignore lights (default)</i> or <i>Blackout lights</i>.</li>
  <li><b>Pause [P]:</b> Pauses or resumes the selected cue.</li>
  <li><b>Load [L] / Preview [V]:</b> Load readies a cue without firing; Preview restarts the selected cue for quick rehearsal checks.</li>
  <li><b>Show Lock [Cmd+L / Ctrl+L]:</b> Locks editing controls (including <b>Special LX</b>, <b>Cards</b>, <b>Access</b>, <b>Auto-Number</b>, <b>Web Remote Port</b>, and <b>Show Settings</b>) during a live performance while keeping playback, card/special triggers, and transport active.</li>
  <li><b>Clicker / Alt Key Bindings:</b> In <b>File → Show Settings…</b>, click the <b>GO</b>, <b>STOP</b>, <b>Prev Cue</b>, or <b>Next Cue</b> capture fields and press any key or presenter clicker button to bind it (clear with <b>×</b> or <b>Backspace</b>).</li>
  <li><b>Audition:</b> Runs cues locally without outputting live DMX to the rig.</li>
</ul>
""",
        },
        {
            "id": "cuelist_editing",
            "category": "Transport & Cue List",
            "title": "Cue List, Basics Tab & Multi-Select Editing",
            "keywords": "cue list basics row color armed skip pre-wait duration post-wait follow hotkey auto number",
            "html": """
<h2>Cue List &amp; Basics Tab</h2>
<p>The cuelist displays cue numbers, names, notes, targets, timing, follow behavior, hotkeys, and live status.</p>
<ul>
  <li><b>Cue Numbers &amp; Auto-#:</b> Click <b>Auto-#</b> in the toolbar to renumber cues cleanly. Right-clicking cues to add them to Cards auto-assigns <code>C1</code>, <code>C2</code>, … if they don't have a number yet.</li>
  <li><b>Row Coloring:</b> Assign a background color in the <b>Basics</b> tab (8 quick swatches, <i>Custom…</i>, or <i>Clear</i>). Row colors sync automatically to the <b>Web Remote</b> and newly created <b>Cards</b>.</li>
  <li><b>Multi-Select Batch Editing:</b> Select multiple cues in the cuelist to batch-edit <i>Armed</i>, <i>Skip when disarmed</i>, <i>Row Color</i>, <i>Pre-Wait</i>, <i>Duration</i>, <i>Post-Wait</i>, and <i>Follow Mode</i> all at once.</li>
  <li><b>Follow Modes:</b> <i>none</i> (wait for GO), <i>auto-continue</i> (fire next cue immediately when this cue starts), or <i>auto-follow</i> (fire next cue after this cue completes).</li>
  <li><b>Hotkeys:</b> Assign a single key in <b>Basics</b> to fire a cue out-of-band whenever Spacebar is armed.</li>
</ul>
""",
        },
        {
            "id": "groups_timeline_playlist",
            "category": "Transport & Cue List",
            "title": "Group Cues (Timeline & Playlist)",
            "keywords": "group cue timeline playlist collapse expand drag drop reorder ctrl+g",
            "html": """
<h2>Group Cues</h2>
<p>Select one or more cues and press <b>Ctrl+G</b> (or use <b>+ Add Cue → Group</b>) to bundle them into a collapsible Group Cue.</p>
<ul>
  <li><b>Timeline mode:</b> Starts child cues together on a shared clock (great for simultaneous light + sound + video moments).</li>
  <li><b>Playlist mode:</b> Steps through child cues sequentially.</li>
  <li><b>Collapse / Expand:</b> Click the arrow toggle on any Group row to tidy up the cuelist; the same collapsible groups sync to the Web Remote.</li>
  <li><b>Flexible Drag &amp; Drop:</b> Drag cues freely inside, outside, or between groups with full Undo/Redo support.</li>
</ul>
""",
        },
        {
            "id": "active_sidebar",
            "category": "Transport & Cue List",
            "title": "Active / Running Cues Sidebar",
            "keywords": "active running cues sidebar stop fade pause resume all",
            "html": """
<h2>Active / Running Cues Sidebar</h2>
<p>The sidebar next to the cuelist lists every cue currently in <i>Pre-Wait</i>, <i>Running</i>, <i>Paused</i>, or <i>Post-Wait</i>.</p>
<ul>
  <li><b>Per-Cue Stop (×):</b> Click the <b>×</b> button to smoothly fade out just that cue using its configured <i>Stop Fade Duration</i>.</li>
  <li><b>Pause / Resume All:</b> Quickly hold or resume all running cues simultaneously.</li>
</ul>
""",
        },
        # ── Lighting & DMX ───────────────────────────────────────────────
        {
            "id": "lighting_patch",
            "category": "Lighting & DMX",
            "title": "Patch Fixtures & Full Art-Net 4 Universes",
            "keywords": "patch fixtures dmx address universe art-net 0 32767 batch auto address import export",
            "html": """
<h2>Patch Fixtures (40 Hz Art-Net DMX)</h2>
<p>Open <b>Lighting → Patch Fixtures</b> to add, edit, or organize your DMX rig.</p>
<ul>
  <li><b>Searchable Profile Picker:</b> Type to filter the bundled 29 fixture profiles (pars, bars, bi-color panels, blinders, strobes, hazers, moving heads). Recently used profiles automatically pin to the top.</li>
  <li><b>Full Art-Net 4 Universe Range:</b> Supports universes <b><code>0–32767</code></b> in both the <b>U</b> spinbox and inline table editing.</li>
  <li><b>Smart Auto-Addressing &amp; Batch Patch:</b> Changing profile or universe automatically picks the next free contiguous DMX address. Set <b>×1–×99</b> to patch multiple identical fixtures at once — when <b>qty &gt; 1</b>, a spacing dialog prompts for an optional blank-channel gap with a live address preview.</li>
  <li><b>Quick Add:</b> Type a name in <b>Fixture Label</b> and press <b>Enter</b> to trigger <b>+ Add Fixture</b> immediately.</li>
  <li><b>Inline Editing:</b> Edit <i>Label</i>, <i>Univ</i>, and <i>DMX</i> right in the table. <b>Double-click a fixture's Profile cell</b> to open the Profile Editor for that fixture.</li>
  <li><b>Import / Export:</b> Use the <i>Load patch from show</i> bar on empty shows to pull fixtures, groups, and custom profiles from another <code>.cueshow</code> file, or export/import CSV &amp; JSON.</li>
</ul>
""",
        },
        {
            "id": "fixture_profiles",
            "category": "Lighting & DMX",
            "title": "Fixture Profile Editor",
            "keywords": "profile editor custom fixture channels role offset default save as new",
            "html": """
<h2>Fixture Profile Editor</h2>
<p>Click <b>Edit</b> next to the profile dropdown — or <b>double-click any fixture's Profile cell</b> in the Patch table — to view or customize a fixture's DMX channel map.</p>
<ul>
  <li><b>Channels &amp; Roles:</b> Each row maps a DMX offset to a role (<i>dimmer</i>, <i>red</i>, <i>green</i>, <i>blue</i>, <i>white</i>, <i>amber</i>, <i>uv</i>, <i>pan_coarse</i>/<i>fine</i>, <i>tilt_coarse</i>/<i>fine</i>, <i>strobe</i>, <i>gobo</i>, <i>zoom</i>, <i>focus</i>, <i>raw</i>, etc.), label, and default value.</li>
  <li><b>Save as New Profile:</b> Inside the editor, save a modified profile under a new name/ID to build custom fixture variants without overwriting the bundled library.</li>
  <li><b>Starter Templates:</b> Create new profiles quickly from common channel layouts (RGB, RGBW, dimmer, moving head, etc.).</li>
</ul>
""",
        },
        {
            "id": "fixture_groups",
            "category": "Lighting & DMX",
            "title": "Fixture Groups & Membership",
            "keywords": "fixture groups membership checkbox select group create rename delete",
            "html": """
<h2>Fixture Groups</h2>
<p>In <b>Lighting → Fixture Groups</b>, group fixtures together so you can select and control washes, truss lines, or movers in one click.</p>
<ul>
  <li><b>Groups List (left):</b> Use <b>+</b>, <b>Ren</b>, and <b>Del</b> to manage groups. Clicking a group selects all its fixtures in the patch table for immediate adjustment.</li>
  <li><b>Membership (right):</b> Every patched fixture is shown as <code>Label (Ch # • U#.# • Profile, #ch)</code>. Check/uncheck boxes to add or remove members instantly; click a row to select that single fixture.</li>
  <li><b>Quick Group Bar:</b> On the <b>Patch Fixtures</b> tab, you can also add/remove selected fixtures to/from any group without switching tabs.</li>
</ul>
""",
        },
        {
            "id": "dimmer_color_wheel",
            "category": "Lighting & DMX",
            "title": "Dimmer, Color Wheel & Favorite Colors",
            "keywords": "dimmer color wheel hsv rgbwauv sliders favorites right click match color reset",
            "html": """
<h2>Dimmer, Color &amp; Effects</h2>
<ul>
  <li><b>HSV Color Wheel:</b> Drag inside the wheel to blend hue/saturation across RGBWAUV channels automatically.</li>
  <li><b>21-Slot Favorite Colors:</b> Underneath the wheel is a 3×7 swatch grid saved per show. Click an empty slot to save the current color; click a filled slot to apply it. <b>Right-click</b> a filled swatch to <i>Add to Joystick Mapping</i>, <i>Clear</i>, or <i>Clear All</i>.</li>
  <li><b>Sliders &amp; Numeric Entry:</b> Adjust Dimmer, Red–UV, and any extra fixture channels (Strobe, Gobo, Zoom, Focus, Macros). Right-click a slider to reset it to its default value.</li>
  <li><b>Clickable Parameter Labels:</b> Clicking any slider label extracts its parameter &amp; current value straight into the active <b>Joystick → Button Mappings</b> row.</li>
  <li><b>Match Color Toggle:</b> When enabled inside the <b>Record Cue</b> button, recording a Light Cue tints its cuelist row color to match the current color wheel color.</li>
</ul>
""",
        },
        {
            "id": "stage_pad_2d",
            "category": "Lighting & DMX",
            "title": "2D Stage Pad (Pan / Tilt, Home & Invert)",
            "keywords": "2d stage pad pan tilt 16-bit home reset invert h invert v joystick preset position palette amber green",
            "html": """
<h2>2D Stage Pad (16-bit Pan / Tilt)</h2>
<p>Controls moving-head fixtures with coarse/fine 16-bit precision (<code>0–65535</code>).</p>
<ul>
  <li><b>Drag, Scroll, or Type:</b> Drag the puck inside the pad for fast aiming, scroll the <b>Pan</b> / <b>Tilt</b> fields in steps of <code>50</code>, or type exact coordinates.</li>
  <li><b>Home &amp; Reset Buttons:</b> Click <b>Home</b> to save the current position as the boot-up home position (right-click to recall or reset default). Click <b>Reset</b> to move the selected fixture(s) back to the saved Home position.</li>
  <li><b>Invert H / Invert V Toggles:</b> Flip horizontal (Pan) or vertical (Tilt) pad direction to match fixture hanging orientation.</li>
  <li><b>Joystick Toggle:</b> Arms Followspot Joystick control when the selected Light Cue triggers. Turning it <b>Off</b> hands control back to the cue (after any fade duration finishes).</li>
  <li><b>Per-Fixture Position Palettes:</b> Displayed in a compact 4-column scrollable grid using <b>+ Preset</b>, <b>Update</b>, <b>Rename</b>, and <b>Remove</b>. Each preset stores individual coordinates per fixture (with global fallback for older shows). Selecting a group recalls each fixture's own saved position.</li>
  <li><b>Color States &amp; Click-to-Save:</b> A <b>green</b> border means the preset is saved for all selected fixture(s). When selected but missing one or more fixture positions, the border turns <b>amber</b> — clicking it saves the unassigned fixture(s)' current Pan/Tilt into the preset (undoable with <code>Cmd+Z</code> / <code>Ctrl+Z</code>; disabled under Show Lock).</li>
</ul>
""",
        },
        {
            "id": "record_locate_gm",
            "category": "Lighting & DMX",
            "title": "Recording, Updating, Locate & Grand Master",
            "keywords": "record cue update cue locate highlight grand master override htp ltp",
            "html": """
<h2>Record, Update, Locate &amp; Grand Master</h2>
<ul>
  <li><b>● Record Cue:</b> Captures the current look (including active Joystick aim and live overrides) into a new Light Cue using the default fade duration from <b>Show Settings</b>.</li>
  <li><b>Update Cue:</b> Commits your current slider/wheel/pad adjustments back into the selected Light Cue.</li>
  <li><b>Locate:</b> Toggle button on the <b>Patch Fixtures</b> tab that forces selected fixtures to full dimmer, open white, and centered pan/tilt so you can spot them quickly in the rig.</li>
  <li><b>Grand Master (0–100%):</b> Scales every patched fixture's <b>dimmer</b> channel across all universes (including active cues, chases, live overrides, and followspot overrides). Non-dimmer channels (pan/tilt, color on hardware-dimmer fixtures, strobe, gobo) are unaffected. Right-click the slider to reset to <code>100%</code>.</li>
  <li><b>HTP / LTP Mixing:</b> Dimmers mix <b>HTP</b> (Highest Takes Precedence); color, pan/tilt, and effects mix <b>LTP</b> (Latest Takes Precedence). Triggering a cue clears stale manual overrides so programmed transitions play cleanly.</li>
</ul>
""",
        },
        # ── Chases ───────────────────────────────────────────────────────
        {
            "id": "chases",
            "category": "Chases & Effects",
            "title": "Chase Library, Steps & Preview",
            "keywords": "chase step duration crossfade preview preset loop effect",
            "html": """
<h2>Chase Library &amp; Effects</h2>
<p>Open <b>Lighting → Chases</b> to build looping multi-step lighting effects (up to 100 steps per chase).</p>
<ul>
  <li><b>Quick Capture:</b> Use the <b>+ Chase Step</b> button next to <b>Record Cue</b> to snapshot your current lighting look as a new step from any tab.</li>
  <li><b>Timing:</b> Set <i>Step Duration</i> (<code>0–60000 ms</code>; use <code>0 ms</code> for nonstop crossfading) and <i>Crossfade</i> time + fade curve.</li>
  <li><b>Live Preview:</b> Click <b>▶ Preview Chase</b> / <b>■ Stop Chase</b> to audition the chase with live slider feedback.</li>
  <li><b>Persistent Library:</b> Save reusable chases as <code>ChasePreset</code> entries in your show file. Triggering a regular Light Cue hands DMX off smoothly from a running chase.</li>
</ul>
""",
        },
        # ── Special LX ───────────────────────────────────────────────────
        {
            "id": "special_lx",
            "category": "Lighting & Patch",
            "title": "Special LX (Independent Overlays)",
            "keywords": "special lx overlay house lights work lights toggle stack hotkey card active persist panic",
            "html": """
<h2>Special LX — Independent Lighting Overlays</h2>
<p><b>Special LX</b> cues are toggleable lighting overlays (such as house lights, work lights, or a podium special) that layer on top of your show without changing the active Light Cue.</p>
<ul>
  <li><b>Creating &amp; Updating:</b> Select one or more fixtures or groups in <b>Lighting</b>, set their parameters, then right-click and choose <b>Create Special LX from Selected…</b> or <b>Add / Update Existing Special LX</b>. Only the selected fixtures and their current values are captured.</li>
  <li><b>Special LX Tab:</b> Shown in a compact centered card with inline-editable <b>Name</b>, <b>Duration (ms)</b>, and <b>Hotkey</b> columns, plus fixture count and live <b>● ACTIVE / OFF</b> status. Double-click a row (outside the editable cells) or click <b>Toggle ON / OFF</b> to fade it in or out.</li>
  <li><b>Persistence &amp; Stacking:</b> Special LX cues are <b>not</b> triggered by <b>GO</b>, ignore <b>Stop</b> and <b>Panic [Esc]</b>, persist across regular Light Cue changes, and stack independently with each other.</li>
  <li><b>Hotkeys, Cards &amp; Web Remote:</b> Assign a per-cue <b>Hotkey</b> (e.g. <code>H</code>, <code>F5</code>, <code>Ctrl+1</code>) to toggle when armed, or click <b>Add to Card</b> (also in the right-click menu) to place it on a Card slot. Active Specials display an amber <b>● ACTIVE</b> indicator on both desktop Cards and the Web Remote.</li>
  <li><b>Manual Override:</b> Active Specials appear in amber in the <b>Active / Running Cues</b> sidebar with an <b>×</b> button to toggle them off directly.</li>
</ul>
""",
        },
        # ── Followspot / Joystick ────────────────────────────────────────
        {
            "id": "joystick_setup",
            "category": "Followspot / Joystick",
            "title": "Setup, Profiles & Input Isolation",
            "keywords": "joystick followspot xbox dualsense controller profile auto link web remote only unassigned",
            "html": """
<h2>Followspot / Joystick Setup</h2>
<p>Control moving heads as live followspots in <b>Lighting → Joystick</b> using USB/Bluetooth game controllers (via <code>pygame-ce</code>) or the Web Remote.</p>
<ul>
  <li><b>Explicit Input Sources:</b> Each Followspot slot uses exactly <b>one</b> isolated source — no accidental overlap or cross-talk across spots:
    <ul>
      <li><b>Unassigned (None):</b> Ignores all inputs (safe default).</li>
      <li><b>Web Remote Only:</b> Only accepts touch pad / browser HTML5 Gamepad input from the Web Remote.</li>
      <li><b>[0] Controller Name:</b> Only reads that specific local USB/Bluetooth controller.</li>
    </ul>
  </li>
  <li><b>Profiles &amp; Auto-Link:</b> Choose a bundled profile (Xbox, DualSense, Minimal) and click <b>Apply</b> (active when changed), or click <b>Auto-Link</b> to create slots for patched moving heads. Save custom setups with <b>Save As</b>.</li>
  <li><b>Enable &amp; Target:</b> Pin each slot to a single moving head or a Fixture Group. New slots auto-pick a free controller or stay Unassigned + disabled if none are free.</li>
</ul>
""",
        },
        {
            "id": "joystick_mappings",
            "category": "Followspot / Joystick",
            "title": "Button Mappings, Trigger/Hold/Toggle & Fade Time",
            "keywords": "button mapping learn input value slider trigger hold toggle time fade color preset none unassigned web remote custom buttons",
            "html": """
<h2>Button &amp; Trigger Mappings</h2>
<p>Each mapping row has <b>Input | Parameter / Utility | Mode | Value | Press | Time</b> (plus a <b>Color</b> swatch column on the <b>Web Remote Custom Buttons</b> profile).</p>
<ul>
  <li><b>Defaults &amp; Auto-Apply Profiles:</b> Selecting a different <b>Profile</b> applies it immediately (with <b>Cmd+Z / Ctrl+Z</b> undo). Bundled profiles list common buttons so press-glow works immediately, with <b>only <code>Joystick Override</code></b> pre-mapped. Every other button and every new <b>+ Add Mapping</b> row starts as <b>(None / Unassigned)</b>.</li>
  <li><b>Web Remote Custom Buttons Profile:</b> Automatically selects <b>Web Remote</b> as the controller, numbers buttons <b>1, 2, 3…</b> (8 default, expandable via <b>+ Add Mapping</b>), and adds a per-button color picker shown in a grid card beside the Web Remote joystick pad.</li>
  <li><b>Learn Input:</b> Click <b>Learn Input</b>, then press any button, trigger, stick axis, or D-Pad on the controller to capture it into the selected row.</li>
  <li><b>Click-to-Extract Parameters:</b> Click any slider label in <b>Dimmer, Color &amp; Effects</b> — or right-click a favorite color swatch — to drop its parameter &amp; current value straight into the mapping row.</li>
  <li><b>Mode (Value / Slider):</b> <i>Value</i> fires a fixed DMX value (`0–255` or RGB swatch). <i>Slider</i> rides a live inspector slider or analog controller axis.</li>
  <li><b>Press (Trigger / Hold / Toggle):</b> <i>Trigger</i> activates the parameter on press. <i>Hold</i> keeps it active only while held and restores the previous state (and UI slider) on release. <i>Toggle</i> applies the value on first press and restores the current light cue value on second press. Selecting a <b>dimmer</b> or <b>color</b> parameter defaults Press to <b>Toggle</b> and Value to <b>255</b>.</li>
  <li><b>Time (0.00–30.00 s):</b> Fades parameter changes gently or snaps at <code>0.00 s</code>. Rapidly tapping a <i>Hold</i> or <i>Toggle</i> button with fade time preserves the original baseline so levels never ratchet upward.</li>
</ul>
""",
        },
        {
            "id": "joystick_calibration",
            "category": "Followspot / Joystick",
            "title": "Calibration, Trigger Dimmer & Hot Strobe",
            "keywords": "calibration speed ease in out deadzone curve trigger dimmer lt rt soft limits hot strobe color gobo",
            "html": """
<h2>Calibration, Trigger Dimmer &amp; Hot Strobe</h2>
<ul>
  <li><b>Travel Speed &amp; Mandatory Ease In/Out:</b> Tune how fast the beam moves across stage; exponential smoothing always eases gently into and out of motion.</li>
  <li><b>Calibrate Zero &amp; Deadzone:</b> Click <b>Calibrate Zero</b> with sticks at rest to remove drift, and adjust <i>Deadzone</i> &amp; <i>Curve</i> for fine center control.</li>
  <li><b>Trigger Dimmer Axis:</b> Automatically supports both <code>[0.0..1.0]</code> and <code>[-1.0..1.0]</code> controller triggers (e.g. RT / R2) with fast-release snap-to-zero and no jump at rest.</li>
  <li><b>Soft Pan / Tilt Limits:</b> Constrain followspot travel to the stage area using <b>Set Min</b> / <b>Set Max</b> (click <b>Full</b> to reset).</li>
  <li><b>Colors, Gobos &amp; Hot Strobe:</b> Define step palettes for quick color/gobo cycling and configure momentary or toggle <b>Hot Strobe</b> (rate, open value, optional dimmer boost &amp; flash color).</li>
</ul>
""",
        },
        {
            "id": "joystick_override",
            "category": "Followspot / Joystick",
            "title": "Cue Arming, Override Lock & Live Press-Glow",
            "keywords": "override lock cue arm status badge press glow double mapped green amber",
            "html": """
<h2>Override Lock &amp; Press-Glow</h2>
<ul>
  <li><b>Cue-Level Arming:</b> Toggle <b>Joystick</b> on the 2D Stage Pad per Light Cue. When a cue with Joystick <i>Off</i> runs with a duration &gt; 0, Joystick stays active until that cue's fade duration finishes so the beam transitions smoothly.</li>
  <li><b>Sticky Joystick Override:</b> Pressing your mapped <b>Override</b> button (or clicking <b>OVERRIDE</b> in the panel/Web Remote) locks Joystick control even when cues disarm it. The bottom status bar displays <b>● OVERRIDE: &lt;Spot Name&gt;</b> — click it to jump right to the Joystick tab.</li>
  <li><b>Live Press-Glow:</b> While the <b>Button Mappings</b> tab is open, pressing any controller button lights up its input box live (even while disarmed):
    <ul>
      <li><b style="color:#50C878;">Green glow:</b> Mapped once.</li>
      <li><b style="color:#FBBF24;">Amber glow:</b> Double-mapped (2+ rows share that input).</li>
    </ul>
  </li>
</ul>
""",
        },
        # ── OSC & MIDI ───────────────────────────────────────────────────
        {
            "id": "osc_library",
            "category": "OSC & MIDI",
            "title": "OSC Console Library & Templates",
            "keywords": "osc midi patch console library x32 m32 wing eos ma3 resolume qlab reaper template",
            "html": """
<h2>OSC Patches &amp; Console Library</h2>
<p>Open the <b>OSC</b> tab to send OSC commands to audio mixers, lighting consoles, or VJ/media servers.</p>
<ul>
  <li><b>21 Built-In Console Presets:</b> Behringer X32/M32 &amp; Wing, Midas PRO, Yamaha Rivage &amp; CL/QL/TF, DiGiCo SD/Quantum, PreSonus StudioLive, Allen &amp; Heath SQ/dLive/Avantis, REAPER, ETC Eos, grandMA3, ChamSys MagicQ, QLab 5, Resolume, TouchDesigner, MadMapper, Millumin, VDMX, Isadora, ArKaos GrandVJ, and Generic OSC.</li>
  <li><b>Filtered Templates &amp; Live Slider:</b> Choose a console patch to browse command templates with inline tips and a live dB/% → argument slider (plus discrete dropdowns like Mute/Unmute).</li>
  <li><b>Patch CRUD:</b> Use <b>New Patch / Add / Update / Remove</b> to manage IP addresses and UDP ports. Press <b>Esc</b> to cancel editing without triggering Panic.</li>
</ul>
""",
        },
        {
            "id": "osc_midi_triggers",
            "category": "OSC & MIDI",
            "title": "Incoming OSC / MIDI Triggers",
            "keywords": "incoming osc midi trigger remote control port",
            "html": """
<h2>Incoming OSC &amp; MIDI Triggers</h2>
<p>External controllers, stream decks, and consoles can trigger cues or transport actions over OSC or MIDI.</p>
<ul>
  <li>Configure listen ports and MIDI devices in <b>File → Show Settings…</b>.</li>
  <li>Incoming events are drained on every engine tick for low-latency live triggering.</li>
</ul>
""",
        },
        # ── Cards & Web Remote ───────────────────────────────────────────
        {
            "id": "cards",
            "category": "Cards & Web Remote",
            "title": "Trigger Cards Inspector",
            "keywords": "cards grid button edit mode add to card clear all color undo redo",
            "html": """
<h2>Cards Inspector</h2>
<p>Cards provide a touch-friendly grid (up to <b>8 rows × 6 columns</b>) for instant, out-of-band cue triggering.</p>
<ul>
  <li><b>Run Mode:</b> Click any card to fire its linked cue immediately.</li>
  <li><b>Edit Mode:</b> Toggle Edit Mode to assign cues, pick custom card colors, edit labels, or drag-and-drop cards to rearrange them.</li>
  <li><b>Right-Click from Cuelist:</b> Right-click one or more cues → <b>Add to Card(s)</b> to auto-fill empty slots (auto-numbering unnumbered cues as <code>C1</code>, <code>C2</code>, … and inheriting cue row colors).</li>
  <li><b>Smart Reflow:</b> Shrinking the grid dimensions preserves hidden cards and restores them automatically if you expand the grid back.</li>
  <li><b>Clear All:</b> Removes all card assignments after a confirmation prompt (with Undo/Redo support).</li>
</ul>
""",
        },
        {
            "id": "web_remote",
            "category": "Cards & Web Remote",
            "title": "Web Remote Panels & Controls",
            "keywords": "web remote browser phone tablet ipad port transport cue list cards drag reorder",
            "html": f"""
<h2>Local-Network Web Remote</h2>
<p>Control your show from any phone, tablet, or laptop on the same LAN at <code>http://&lt;local-ip&gt;:{port}</code> (click the URL in the bottom status bar to copy it; edit the port right beside it).</p>
<ul>
  <li><b>Draggable, Collapsible Panels:</b> Grab the left <b>⠿</b> handle on any panel header (<b>Transport</b>, <b>Next Cue</b>, <b>Cue List</b>, <b>Cards</b>{', <b>Mapping</b>' if include_media else ''}, <b>Followspot / Joystick</b>) to reorder them. Both order and expanded/collapsed states save automatically across restarts.</li>
  <li><b>Transport Panel:</b> Big touch-friendly <b>GO [Space]</b>, <b>Pause [P]</b>, and <b>Stop [Esc]</b> buttons.</li>
  <li><b>Next Cue Prompter:</b> Displays the selected/standby cue as a single-line auto-fitting <b>Q# Cue Name</b> matched to the cue's color. Tap <b>⛶ Full Screen</b> (or press <b>Esc</b> to exit) for a full-screen performer view.</li>
  <li><b>Cue List &amp; Cards:</b> Synced row colors, collapsible groups, live elapsed/remaining timers, per-cue <b>×</b> fade-out stop buttons, and scroll-position preservation across refreshes.</li>
  <li><b>Disconnect Guard:</b> If connection drops, an offline warning overlay blocks triggers so commands are never accidentally queued and replayed on reconnect.</li>
</ul>
""",
        },
        {
            "id": "web_remote_joystick",
            "category": "Cards & Web Remote",
            "title": "Web Remote Followspot / Touch & Raspberry Pi",
            "keywords": "web remote followspot joystick touch pad raspberry pi gamepad browser unassigned",
            "html": """
<h2>Web Remote Followspot / Joystick</h2>
<p>Run a wireless tablet or headless Raspberry Pi followspot operator directly from a browser.</p>
<ul>
  <li><b>Safe Defaults:</b> New Web Remote sessions start on <b>Unassigned (None)</b>. Only Followspot slots explicitly set to <b>Web Remote Only</b> in the desktop app are selectable; disabled and local-controller slots are greyed out.</li>
  <li><b>Touch Controls:</b> Multi-touch relative thumbstick (or switch to <i>Absolute</i> stage pad), side-by-side <b>Custom Buttons</b> card (2×4 default, auto-scales as you add more, with glowing emerald Toggle and amber Hold indicators), <b>Invert H / Invert V</b> toggles synced both ways with Joystick Setup, momentary <b>HOLD STROBE</b>, <b>OVERRIDE</b>, <b>Fine 0.25x / Fast 2x</b>, <b>Park / Home</b>, <b>Spot Dim</b> slider, <b>Zoom +/-</b>, and synced Color/Gobo chips.</li>
  <li><b>HTML5 Gamepad Support (Opt-In):</b> Click <b>Gamepad: Off</b> to enable forwarding a USB/Bluetooth controller attached to the remote browser device (e.g. Raspberry Pi running Chromium). It defaults to <b>Off</b> to prevent overlapping desktop Spot controllers.</li>
</ul>
""",
        },
        {
            "id": "web_remote_access",
            "category": "Cards & Web Remote",
            "title": "Web Remote PIN & Access Control",
            "keywords": "access pin login user manager security log csrf session",
            "html": """
<h2>Web Remote Access Control (<code>Access</code> Tab)</h2>
<p>Protect your Web Remote on shared venue Wi-Fi from the <b>Access</b> tab.</p>
<ul>
  <li><b>Require PIN:</b> Enable to require browser operators to sign in before viewing or controlling the show.</li>
  <li><b>User Manager:</b> Add or remove named operator PINs; removing a user immediately revokes their active session.</li>
  <li><b>Live Access Log:</b> Displays timestamped sign-in, sign-out, and failed-attempt entries with client IP addresses.</li>
</ul>
""",
        },
    ]

    # ── Full QCue Media Topics ───────────────────────────────────────────
    if include_media:
        topics.extend(
            [
                {
                    "id": "audio_cues",
                    "category": "Audio",
                    "title": "Audio Cues, Waveform, EQ & Routing",
                    "keywords": "audio waveform trim pitch speed loop devamp slice eq compressor delay reverb hpf lpf routing bus",
                    "html": """
<h2>Audio Cues (GStreamer)</h2>
<ul>
  <li><b>Waveform Viewer:</b> Trim start/end points, scrub playback, and configure fade-in / fade-out curves.</li>
  <li><b>Speed, Pitch &amp; Loop:</b> Adjust playback rate with optional pitch preservation, loop audio cues, or add devamp slices.</li>
  <li><b>DSP Chain:</b> 5-band parametric EQ, width, HPF (default <code>150 Hz</code>), LPF (default <code>6000 Hz</code>), compressor, delay, and reverb (clamped to GStreamer's <code>[-24, +12] dB</code> range). Right-click EQ bands or filters to reset to defaults.</li>
  <li><b>Routing Tab:</b> Send each cue to main and aux audio buses with per-output latency delay compensation.</li>
</ul>
""",
                },
                {
                    "id": "video_cues",
                    "category": "Video & Mapping",
                    "title": "Video, Image & Text Cues",
                    "keywords": "video image text cue transform crop filters opacity bw sepia invert colorize vignette stage output",
                    "html": """
<h2>Video, Image &amp; Text Cues</h2>
<ul>
  <li><b>Stage Output Window:</b> Press <b>Ctrl+O</b> or <b>F11</b> to toggle the output window (Windowed or Fullscreen on your chosen display).</li>
  <li><b>Cue / Transform / Filters Tabs:</b> Adjust position, scale, rotation, crop, opacity, vignette masking, and per-cue bypass.</li>
  <li><b>Color Filters:</b> Blend individual <code>0–100%</code> sliders for B&amp;W, Sepia, Invert, and Colorize — globally or per cue.</li>
</ul>
""",
                },
                {
                    "id": "projection_mapping",
                    "category": "Video & Mapping",
                    "title": "Projection Mapping & Test Pattern",
                    "keywords": "mapping surface mesh vertex warp test pattern zoom pan reset mesh web remote",
                    "html": """
<h2>Projection Mapping</h2>
<ul>
  <li><b>Mesh Editor:</b> Drag corner or interior grid vertices to warp video onto physical screens or scenery. Zoom and pan freely outside the frame bounds.</li>
  <li><b>Test Pattern:</b> Toggling Test Pattern automatically opens the Stage Output window so you can align projectors quickly.</li>
  <li><b>Remote Mapping:</b> Use the <b>Mapping</b> panel in the Web Remote to drag vertices from a tablet/phone right in front of the projection surface (supports wheel/pinch zoom <code>0.25x–4.0x</code>, pan, fine <code>±</code> buttons, <i>Reset Dot</i>, and <i>Reset Mesh</i>).</li>
</ul>
""",
                },
                {
                    "id": "fade_cues",
                    "category": "Video & Mapping",
                    "title": "Fade Cues (Audio & Video)",
                    "keywords": "fade cue opacity zoom position rotation gain pan bus stop target",
                    "html": """
<h2>Fade Cues</h2>
<p>There is no separate Fade tab — select a Fade Cue and adjust target parameters directly in the <b>Audio</b> or <b>Video</b> tabs (gain, pan, bus sends, opacity, scale, position, rotation, crop, and color FX).</p>
<ul>
  <li><b>Stop Target When Fade Completes:</b> Toggle in the <b>Basics</b> tab.</li>
  <li><b>0 ms Fades:</b> Execute and complete instantaneously.</li>
</ul>
""",
                },
            ]
        )

    # ── Safety, Settings & Shortcuts ─────────────────────────────────────
    topics.extend(
        [
            {
                "id": "settings_defaults",
                "category": "Safety, Settings & Shortcuts",
                "title": "Settings & Default Values",
                "keywords": "settings defaults light cue duration follow mode art-net ip port debounce save",
                "html": """
<h2>Show Settings</h2>
<p>Open <b>File → Show Settings…</b> to configure show-wide defaults and network options.</p>
<ul>
  <li><b>Default Light Cue Duration:</b> Applied automatically when recording a new Light Cue or adding one via <b>+ Add Cue → Light</b>.</li>
  <li><b>Default Follow Mode:</b> Applied to new cues (including Group cues).</li>
  <li><b>GO Debounce:</b> Safety cooldown to prevent accidental double-GO taps.</li>
  <li><b>Art-Net / OSC / MIDI / Web Remote:</b> Configure target broadcast IP, ports, and enabled protocols.</li>
  <li><b>Save:</b> Applies and saves all changes immediately.</li>
</ul>
""",
            },
            {
                "id": "preflight_exit",
                "category": "Safety, Settings & Shortcuts",
                "title": "Preflight Checker & Safe Exit Prompt",
                "keywords": "preflight all systems ok warning error exit close zero out lights pan tilt",
                "html": f"""
<h2>Preflight Checker &amp; Exit Prompt</h2>
<ul>
  <li><b>✓ All Systems OK:</b> Click the preflight badge in the bottom status bar for a full show check (Art-Net configuration, missing cue targets, broken Card links{', missing media &amp; codecs' if include_media else ''}).</li>
  <li><b>Combined Exit Prompt:</b> When closing the app with unsaved changes or active non-zero lighting channels, a single dialog lets you <i>Save &amp; Exit</i>, <i>Exit Without Saving</i>, or <i>Cancel</i>, plus an optional <b>Zero out all lights</b> toggle (with <b>Keep Pan/Tilt positions</b>).</li>
</ul>
""",
            },
            {
                "id": "keyboard_shortcuts",
                "category": "Safety, Settings & Shortcuts",
                "title": "Keyboard Shortcuts",
                "keywords": "shortcuts hotkeys keys f1 space esc pause stop load preview undo redo save blackout lock",
                "html": f"""
<h2>Keyboard Shortcuts</h2>
<table class="shortcuts">
  <tr><th>Shortcut</th><th>Action</th></tr>
  <tr><td><code>F1</code></td><td>Open Help Guide</td></tr>
  <tr><td><code>Space</code></td><td>GO (fire standby cue)</td></tr>
  <tr><td><code>Esc</code></td><td>Panic fade-out (double-tap for hard blackout)</td></tr>
  <tr><td><code>L</code></td><td>Load selected cue</td></tr>
  <tr><td><code>P</code></td><td>Pause / Resume selected cue</td></tr>
  <tr><td><code>S</code></td><td>Stop selected cue</td></tr>
  <tr><td><code>V</code></td><td>Preview selected cue</td></tr>
  <tr><td><code>C</code></td><td>Cycle Follow Mode</td></tr>
  <tr><td><code>G</code> / <code>Cmd+F</code> (<code>Ctrl+F</code>)</td><td>Jump to cue</td></tr>
  <tr><td><code>Cmd+S</code> (<code>Ctrl+S</code>)</td><td>Save show</td></tr>
  <tr><td><code>Cmd+Z</code> / <code>Cmd+Shift+Z</code> (<code>Ctrl+Y</code>)</td><td>Undo / Redo</td></tr>
  <tr><td><code>Cmd+G</code> (<code>Ctrl+G</code>)</td><td>Group selected cues</td></tr>
  <tr><td><code>Cmd+B</code> (<code>Ctrl+B</code>)</td><td>Toggle Blackout</td></tr>
  <tr><td><code>Cmd+L</code> (<code>Ctrl+L</code>)</td><td>Toggle Show Lock</td></tr>
  {'<tr><td><code>Cmd+O</code> (<code>Ctrl+O</code>) / <code>F11</code></td><td>Toggle Stage Output window</td></tr>' if include_media else ''}
  <tr><td><code>Alt+Up</code> / <code>Alt+Down</code></td><td>Nudge selected cue row up / down</td></tr>
</table>
<p class="note"><b>Tip:</b> Single-letter shortcuts automatically pause whenever you are typing inside a text box (the toolbar shows <b>TEXT INPUT</b>).</p>
""",
            },
        ]
    )

    return topics
