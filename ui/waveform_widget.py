"""5-layer QPainter WaveformWidget + Audio & 5-Band DSP Inspector (Tab 2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.show_model import AudioCue, Show, make_relative_media_path, resolve_media_path
from media.audio_engine import AudioEngine, interpolate_volume_db
from media.waveform import WaveformData, extract_peaks_async


class WaveformWidget(QWidget):
    """5-layer QPainter waveform: ruler, emerald peaks, trim mask, devamp slices, cubic volume curve."""

    volume_points_changed = Signal()
    trim_changed = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(170)
        self._cue: AudioCue | None = None
        self._waveform: WaveformData | None = None
        self._playhead_ms: float = 0.0
        self._drag_dot_idx: int | None = None
        self._drag_trim: str | None = None  # "start" | "end"

    def set_cue(self, cue: AudioCue | None, waveform: WaveformData | None) -> None:
        self._cue = cue
        self._waveform = waveform
        self._playhead_ms = float(cue.start_time_ms) if cue else 0.0
        self.update()

    def set_waveform(self, waveform: WaveformData) -> None:
        self._waveform = waveform
        self.update()

    def set_playhead_ms(self, pos_ms: float) -> None:
        self._playhead_ms = max(0.0, pos_ms)
        self.update()

    def _duration_ms(self) -> int:
        if self._waveform and self._waveform.duration_ms > 0:
            return self._waveform.duration_ms
        if self._cue and self._cue.duration_ms > 0:
            return self._cue.duration_ms
        return 10000

    def _ms_to_x(self, ms: float) -> float:
        dur = max(1, self._duration_ms())
        return (ms / dur) * max(1, self.width())

    def _x_to_ms(self, x: float) -> int:
        dur = max(1, self._duration_ms())
        frac = max(0.0, min(1.0, x / max(1, self.width())))
        return int(round(frac * dur))

    def _db_to_y(self, db: float) -> float:
        # Map [+12 dB .. -60 dB] -> [12 px .. height-12 px]
        clamped = max(-60.0, min(12.0, db))
        norm = (12.0 - clamped) / 72.0
        return 14.0 + norm * max(10.0, self.height() - 28.0)

    def _y_to_db(self, y: float) -> float:
        h = max(10.0, self.height() - 28.0)
        norm = max(0.0, min(1.0, (y - 14.0) / h))
        return round(12.0 - norm * 72.0, 1)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.fillRect(self.rect(), QColor("#040605"))

        dur = self._duration_ms()

        # Layer 1: Subtle grid markings & millisecond ruler
        painter.setPen(QPen(QColor("#141C17"), 1))
        for step in range(1, 10):
            gx = int((step / 10.0) * w)
            painter.drawLine(gx, 0, gx, h)
            painter.setPen(QPen(QColor("#4D5E53"), 1))
            painter.drawText(gx + 3, 12, f"{(dur * step / 10000.0):.1f}s")
            painter.setPen(QPen(QColor("#141C17"), 1))

        # Layer 2: Dual min/max peak amplitude bars in muted emerald (#1E5631)
        mid_y = h / 2.0
        if self._waveform is not None and self._waveform.bins > 0:
            painter.setPen(QPen(QColor("#1E5631"), 1))
            bins = self._waveform.bins
            amp_h = (h - 24) / 2.0
            for px in range(w):
                b_idx = min(bins - 1, int((px / max(1, w)) * bins))
                y_top = mid_y - float(self._waveform.maxs[b_idx]) * amp_h
                y_bot = mid_y - float(self._waveform.mins[b_idx]) * amp_h
                painter.drawLine(px, int(y_top), px, int(y_bot))

        if self._cue is None:
            return

        # Layer 3: Semi-transparent dark overlay outside Start/End trim flags
        start_x = self._ms_to_x(self._cue.start_time_ms)
        end_ms = self._cue.end_time_ms if self._cue.end_time_ms > 0 else dur
        end_x = self._ms_to_x(end_ms)
        shade = QColor(0, 0, 0, 155)
        if start_x > 0:
            painter.fillRect(0, 0, int(start_x), h, shade)
        if end_x < w:
            painter.fillRect(int(end_x), 0, int(w - end_x), h, shade)
        painter.setPen(QPen(QColor("#50C878"), 2))
        painter.drawLine(int(start_x), 0, int(start_x), h)
        painter.setPen(QPen(QColor("#FF3B30"), 2))
        painter.drawLine(int(end_x), 0, int(end_x), h)

        # Layer 4: Vertical devamp slice markers with label flags
        for sl in self._cue.slices:
            sx = int(self._ms_to_x(float(sl.get("time_ms", 0))))
            painter.setPen(QPen(QColor("#E5A00D"), 1.5, Qt.DashLine))
            painter.drawLine(sx, 0, sx, h)
            painter.fillRect(sx, 14, 52, 16, QColor("#6B4C11"))
            painter.setPen(QPen(QColor("#E6ECE8"), 1))
            painter.drawText(sx + 3, 26, str(sl.get("label", "Slice"))[:7])

        # Layer 5: Anti-aliased volume curve with draggable control dots & 60Hz playhead
        pts = sorted(self._cue.volume_points, key=lambda p: float(p.get("time_ms", 0)))
        if pts:
            path = QPainterPath()
            steps = max(40, w // 4)
            for i in range(steps + 1):
                ms = (i / steps) * dur
                x = self._ms_to_x(ms)
                y = self._db_to_y(interpolate_volume_db(pts, ms))
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(QColor("#50C878"), 2))
            painter.drawPath(path)

            for p in pts:
                dx = self._ms_to_x(float(p.get("time_ms", 0)))
                dy = self._db_to_y(float(p.get("db_value", 0.0)))
                painter.setBrush(QColor("#50C878"))
                painter.setPen(QPen(QColor("#000000"), 1.5))
                painter.drawEllipse(QPointF(dx, dy), 5, 5)

        play_x = int(self._ms_to_x(self._playhead_ms))
        painter.setPen(QPen(QColor("#E6ECE8"), 2))
        painter.drawLine(play_x, 0, play_x, h)

    def mousePressEvent(self, event) -> None:
        if self._cue is None:
            return
        pos = event.position()
        dur = self._duration_ms()
        start_x = self._ms_to_x(self._cue.start_time_ms)
        end_x = self._ms_to_x(self._cue.end_time_ms if self._cue.end_time_ms > 0 else dur)

        if abs(pos.x() - start_x) < 7:
            self._drag_trim = "start"
            return
        if abs(pos.x() - end_x) < 7:
            self._drag_trim = "end"
            return

        for idx, pt in enumerate(self._cue.volume_points):
            px = self._ms_to_x(float(pt.get("time_ms", 0)))
            py = self._db_to_y(float(pt.get("db_value", 0.0)))
            if abs(pos.x() - px) <= 8 and abs(pos.y() - py) <= 8:
                if event.button() == Qt.RightButton and len(self._cue.volume_points) > 1:
                    self._cue.volume_points.pop(idx)
                    self.volume_points_changed.emit()
                    self.update()
                    return
                self._drag_dot_idx = idx
                return

        if event.button() == Qt.LeftButton:
            self._cue.volume_points.append(
                {
                    "time_ms": self._x_to_ms(pos.x()),
                    "db_value": self._y_to_db(pos.y()),
                    "curve": "s_curve",
                }
            )
            self._cue.volume_points.sort(key=lambda p: p["time_ms"])
            self.volume_points_changed.emit()
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._cue is None:
            return
        pos = event.position()
        ms = self._x_to_ms(pos.x())
        if self._drag_trim == "start":
            self._cue.start_time_ms = max(0, ms)
            self.trim_changed.emit(self._cue.start_time_ms, self._cue.end_time_ms)
            self.update()
        elif self._drag_trim == "end":
            self._cue.end_time_ms = max(self._cue.start_time_ms + 50, ms)
            self.trim_changed.emit(self._cue.start_time_ms, self._cue.end_time_ms)
            self.update()
        elif self._drag_dot_idx is not None and 0 <= self._drag_dot_idx < len(self._cue.volume_points):
            self._cue.volume_points[self._drag_dot_idx]["time_ms"] = ms
            self._cue.volume_points[self._drag_dot_idx]["db_value"] = self._y_to_db(pos.y())
            self.volume_points_changed.emit()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_dot_idx = None
        self._drag_trim = None


class AudioInspectorWidget(QWidget):
    """Tab 2: Waveform view, media picker, bus routing, pitch/rate, and 5-band EQ/DSP."""

    cue_modified = Signal()

    def __init__(self, audio_engine: AudioEngine, parent=None) -> None:
        super().__init__(parent)
        self._audio = audio_engine
        self._show: Show | None = None
        self._project_root: Path | None = None
        self._cue: AudioCue | None = None
        self._updating = False

        root = QHBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        left = QVBoxLayout()
        top_bar = QHBoxLayout()
        self.browse_btn = QPushButton("Load Audio File...")
        self.bus_combo = QComboBox()
        self.rate_spin = QDoubleSpinBox()
        self.rate_spin.setRange(0.25, 4.0)
        self.rate_spin.setSingleStep(0.05)
        self.rate_spin.setValue(1.0)
        self.preserve_pitch_chk = QCheckBox("Preserve Pitch")
        self.loop_chk = QCheckBox("Loop")
        self.add_slice_btn = QPushButton("+ Slice @ Playhead")

        top_bar.addWidget(self.browse_btn)
        top_bar.addWidget(QLabel("Bus:"))
        top_bar.addWidget(self.bus_combo)
        top_bar.addWidget(QLabel("Rate:"))
        top_bar.addWidget(self.rate_spin)
        top_bar.addWidget(self.preserve_pitch_chk)
        top_bar.addWidget(self.loop_chk)
        top_bar.addWidget(self.add_slice_btn)
        top_bar.addStretch(1)
        left.addLayout(top_bar)

        self.waveform = WaveformWidget()
        left.addWidget(self.waveform, 1)
        root.addLayout(left, 3)

        # Right: 5-Band EQ + HPF/LPF/Comp/Delay/Reverb toggles
        dsp_box = QGroupBox("5-Band EQ & DSP")
        dsp_layout = QVBoxLayout(dsp_box)
        eq_row = QHBoxLayout()
        self._eq_sliders: list[QSlider] = []
        self._eq_chks: list[QCheckBox] = []
        for label in ("100Hz", "350Hz", "1kHz", "3.5k", "10k"):
            col = QVBoxLayout()
            chk = QCheckBox(label)
            sl = QSlider(Qt.Vertical)
            sl.setRange(-18, 18)
            sl.setValue(0)
            col.addWidget(chk)
            col.addWidget(sl, 1)
            eq_row.addLayout(col)
            self._eq_chks.append(chk)
            self._eq_sliders.append(sl)
        dsp_layout.addLayout(eq_row, 1)

        fx_form = QFormLayout()
        self.hpf_chk = QCheckBox("HPF 35Hz")
        self.lpf_chk = QCheckBox("LPF 12kHz")
        self.comp_chk = QCheckBox("Compressor (-12dB)")
        self.delay_chk = QCheckBox("Delay (250ms)")
        self.reverb_chk = QCheckBox("Reverb")
        fx_form.addRow(self.hpf_chk, self.lpf_chk)
        fx_form.addRow(self.comp_chk, self.delay_chk)
        fx_form.addRow(self.reverb_chk)
        dsp_layout.addLayout(fx_form)
        root.addWidget(dsp_box, 2)

        self.browse_btn.clicked.connect(self._browse_file)
        self.bus_combo.currentTextChanged.connect(self._apply_settings)
        self.rate_spin.valueChanged.connect(self._apply_settings)
        self.preserve_pitch_chk.toggled.connect(self._apply_settings)
        self.loop_chk.toggled.connect(self._apply_settings)
        self.add_slice_btn.clicked.connect(self._add_slice_at_playhead)
        self.waveform.volume_points_changed.connect(self._on_volume_edited)
        self.waveform.trim_changed.connect(lambda _s, _e: self.cue_modified.emit())
        for chk in (*self._eq_chks, self.hpf_chk, self.lpf_chk, self.comp_chk, self.delay_chk, self.reverb_chk):
            chk.toggled.connect(self._apply_settings)
        for sl in self._eq_sliders:
            sl.valueChanged.connect(self._apply_settings)

    def bind_show(self, show: Show, project_root: Path | None = None) -> None:
        self._show = show
        self._project_root = project_root
        self.bus_combo.clear()
        self.bus_combo.addItems(list(show.settings.audio_buses.keys()))

    def bind_cue(self, cue: AudioCue | None) -> None:
        self._cue = cue
        self._updating = True
        try:
            if cue is None:
                self.waveform.set_cue(None, None)
                return
            idx = self.bus_combo.findText(cue.output_bus)
            if idx >= 0:
                self.bus_combo.setCurrentIndex(idx)
            self.rate_spin.setValue(cue.playback_rate)
            self.preserve_pitch_chk.setChecked(cue.preserve_pitch)
            self.loop_chk.setChecked(cue.loop_enabled)
            fx = cue.fx or {}
            self.hpf_chk.setChecked(bool((fx.get("hpf") or {}).get("enabled", False)))
            self.lpf_chk.setChecked(bool((fx.get("lpf") or {}).get("enabled", False)))
            self.comp_chk.setChecked(bool((fx.get("compressor") or {}).get("enabled", False)))
            self.delay_chk.setChecked(bool((fx.get("delay") or {}).get("enabled", False)))
            self.reverb_chk.setChecked(bool((fx.get("reverb") or {}).get("enabled", False)))
            for i, band in enumerate((fx.get("eq_bands") or [])[:5]):
                self._eq_chks[i].setChecked(bool(band.get("enabled", False)))
                self._eq_sliders[i].setValue(int(round(float(band.get("gain_db", 0.0)))))

            self.waveform.set_cue(cue, None)
            resolved = resolve_media_path(cue.file_path, self._project_root)
            if resolved and resolved.exists():
                extract_peaks_async(
                    resolved,
                    callback=lambda wf, c=cue: self._on_peaks_ready(c, wf),
                    project_root=self._project_root,
                )
        finally:
            self._updating = False

    def _on_peaks_ready(self, cue: AudioCue, wf: WaveformData) -> None:
        if self._cue is cue:
            if cue.duration_ms == 0 and wf.duration_ms > 0:
                cue.duration_ms = wf.duration_ms
                cue.end_time_ms = wf.duration_ms
            self.waveform.set_waveform(wf)

    def _browse_file(self) -> None:
        if self._cue is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Audio File", "", "Audio (*.wav *.mp3 *.flac *.ogg *.m4a *.aac)"
        )
        if path:
            if self._project_root:
                self._cue.file_path = make_relative_media_path(path, self._project_root)
            else:
                self._cue.file_path = path
            self._cue.name = Path(path).stem
            self.bind_cue(self._cue)
            self.cue_modified.emit()

    def _add_slice_at_playhead(self) -> None:
        if self._cue is None:
            return
        ms = int(self.waveform._playhead_ms)
        self._cue.slices.append({"time_ms": ms, "label": f"S{len(self._cue.slices) + 1}", "loop": True})
        self.waveform.update()
        self.cue_modified.emit()

    def _on_volume_edited(self) -> None:
        if self._cue:
            self._audio.update_live_envelope(self._cue.id)
            self.cue_modified.emit()

    def _apply_settings(self) -> None:
        if self._updating or self._cue is None:
            return
        self._cue.output_bus = self.bus_combo.currentText() or "Main L/R"
        self._cue.playback_rate = self.rate_spin.value()
        self._cue.preserve_pitch = self.preserve_pitch_chk.isChecked()
        self._cue.loop_enabled = self.loop_chk.isChecked()
        fx = self._cue.fx
        fx["hpf"]["enabled"] = self.hpf_chk.isChecked()
        fx["lpf"]["enabled"] = self.lpf_chk.isChecked()
        fx["compressor"]["enabled"] = self.comp_chk.isChecked()
        fx["delay"]["enabled"] = self.delay_chk.isChecked()
        fx["reverb"]["enabled"] = self.reverb_chk.isChecked()
        for i in range(5):
            fx["eq_bands"][i]["enabled"] = self._eq_chks[i].isChecked()
            fx["eq_bands"][i]["gain_db"] = float(self._eq_sliders[i].value())
        self.cue_modified.emit()
