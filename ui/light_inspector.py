"""Lighting inspector: Single-row instant patcher, HSV wheel, RGBWAUV sliders, 2D Stage Pad, Grand Master."""

from __future__ import annotations

import math
from typing import Any

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.artnet import ArtNetEngine, hsv_to_rgbwauv
from core.show_model import FixtureGroup, LightCue, PatchedFixture, Show


class HSVColorWheel(QWidget):
    """Interactive circular HSV color wheel decomposing hues into RGBWAUV values."""

    color_picked = Signal(float, float)  # hue_deg (0-360), sat (0-1)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(140, 140)
        self.setMaximumSize(180, 180)
        self._hue = 0.0
        self._sat = 0.0

    def set_hs(self, hue_deg: float, sat: float) -> None:
        self._hue = hue_deg % 360.0
        self._sat = max(0.0, min(1.0, sat))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 10
        radius = side / 2.0
        center = QPointF(self.width() / 2.0, self.height() / 2.0)

        conical = QConicalGradient(center, 0.0)
        for step in range(7):
            frac = step / 6.0
            conical.setColorAt(frac, QColor.fromHsvF(frac % 1.0, 1.0, 1.0))
        painter.setBrush(QBrush(conical))
        painter.setPen(QPen(QColor("#1F2A22"), 2))
        painter.drawEllipse(center, radius, radius)

        radial = QRadialGradient(center, radius)
        radial.setColorAt(0.0, QColor(255, 255, 255, 255))
        radial.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(radial))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, radius, radius)

        angle = math.radians(self._hue)
        px = center.x() + math.cos(angle) * self._sat * radius
        py = center.y() - math.sin(angle) * self._sat * radius
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#000000"), 3))
        painter.drawEllipse(QPointF(px, py), 6, 6)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
        painter.drawEllipse(QPointF(px, py), 6, 6)

    def mousePressEvent(self, event) -> None:
        self._pick_at(event.position())

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            self._pick_at(event.position())

    def _pick_at(self, pos: QPointF) -> None:
        side = min(self.width(), self.height()) - 10
        radius = max(1.0, side / 2.0)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        dx = pos.x() - cx
        dy = cy - pos.y()
        dist = math.hypot(dx, dy)
        sat = min(1.0, dist / radius)
        hue = (math.degrees(math.atan2(dy, dx)) + 360.0) % 360.0
        self.set_hs(hue, sat)
        self.color_picked.emit(hue, sat)


class StagePad2D(QWidget):
    """2D XY Stage Pad translating position into 16-bit Pan/Tilt DMX values."""

    position_changed = Signal(int, int)  # pan_16bit, tilt_16bit

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(150, 140)
        self._pan = 32768
        self._tilt = 16384

    def set_pan_tilt(self, pan_16bit: int, tilt_16bit: int) -> None:
        self._pan = max(0, min(65535, int(pan_16bit)))
        self._tilt = max(0, min(65535, int(tilt_16bit)))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(4, 4, -4, -4)
        painter.fillRect(rect, QColor("#060907"))
        painter.setPen(QPen(QColor("#1F2A22"), 1))
        painter.drawRect(rect)

        # Crosshair grid
        cx = rect.center().x()
        cy = rect.center().y()
        painter.drawLine(rect.left(), cy, rect.right(), cy)
        painter.drawLine(cx, rect.top(), cx, rect.bottom())

        px = rect.left() + (self._pan / 65535.0) * rect.width()
        py = rect.top() + (self._tilt / 65535.0) * rect.height()
        painter.setPen(QPen(QColor("#50C878"), 2))
        painter.setBrush(QBrush(QColor("#1E5631")))
        painter.drawEllipse(QPointF(px, py), 7, 7)

    def mousePressEvent(self, event) -> None:
        self._update_from_pos(event.position())

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            self._update_from_pos(event.position())

    def _update_from_pos(self, pos: QPointF) -> None:
        rect = self.rect().adjusted(4, 4, -4, -4)
        nx = max(0.0, min(1.0, (pos.x() - rect.left()) / max(1.0, rect.width())))
        ny = max(0.0, min(1.0, (pos.y() - rect.top()) / max(1.0, rect.height())))
        pan = int(round(nx * 65535))
        tilt = int(round(ny * 65535))
        self.set_pan_tilt(pan, tilt)
        self.position_changed.emit(pan, tilt)


class LightInspectorWidget(QWidget):
    """Tab 4: Single-row instant patcher, fixture groups, HSV wheel, RGBWAUV, and Stage Pad."""

    show_modified = Signal()

    def __init__(self, artnet: ArtNetEngine, parent=None) -> None:
        super().__init__(parent)
        self._artnet = artnet
        self._show: Show | None = None
        self._cue: LightCue | None = None
        self._selected_channels: list[int] = []
        self._updating_ui = False
        self._locked = False

        root = QHBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        # Left column: Single-row Instant Patcher + Patch Table + Groups + Grand Master
        left_box = QGroupBox("Fixture Patch & Groups")
        left_layout = QVBoxLayout(left_box)

        patch_row = QHBoxLayout()
        self.profile_combo = QComboBox()
        for pid, pdata in self._artnet.profiles.items():
            self.profile_combo.addItem(pdata.get("name", pid), pid)
        self.uni_spin = QSpinBox()
        self.uni_spin.setRange(0, 15)
        self.uni_spin.setPrefix("U")
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(1, 512)
        self.addr_spin.setPrefix("DMX ")
        self.next_free_btn = QPushButton("Next Free")
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("Fixture Label")
        self.add_patch_btn = QPushButton("Add")
        self.remove_patch_btn = QPushButton("Remove")

        patch_row.addWidget(self.profile_combo, 2)
        patch_row.addWidget(self.uni_spin)
        patch_row.addWidget(self.addr_spin)
        patch_row.addWidget(self.next_free_btn)
        patch_row.addWidget(self.label_edit, 2)
        patch_row.addWidget(self.add_patch_btn)
        patch_row.addWidget(self.remove_patch_btn)
        left_layout.addLayout(patch_row)

        self.patch_table = QTableWidget(0, 5)
        self.patch_table.setHorizontalHeaderLabels(["Ch", "Label", "Profile", "Univ", "DMX"])
        self.patch_table.verticalHeader().setVisible(False)
        self.patch_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.patch_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.patch_table.setSelectionMode(QTableWidget.ExtendedSelection)
        left_layout.addWidget(self.patch_table, 1)

        ctrl_row = QHBoxLayout()
        self.group_combo = QComboBox()
        self.group_select_btn = QPushButton("Select Group")
        self.locate_btn = QPushButton("Locate / Highlight")
        self.locate_btn.setCheckable(True)
        self.gm_label = QLabel("Grand Master: 100%")
        self.gm_slider = QSlider(Qt.Horizontal)
        self.gm_slider.setRange(0, 100)
        self.gm_slider.setValue(100)
        ctrl_row.addWidget(QLabel("Group:"))
        ctrl_row.addWidget(self.group_combo)
        ctrl_row.addWidget(self.group_select_btn)
        ctrl_row.addWidget(self.locate_btn)
        ctrl_row.addWidget(self.gm_label)
        ctrl_row.addWidget(self.gm_slider, 1)
        left_layout.addLayout(ctrl_row)

        root.addWidget(left_box, 3)

        # Middle column: Fade Settings + Dimmer + HSV Wheel + RGBWAUV sliders
        mid_box = QGroupBox("Dimmer & Color (RGBWAUV)")
        mid_layout = QHBoxLayout(mid_box)

        wheel_col = QVBoxLayout()
        self.hsv_wheel = HSVColorWheel()
        wheel_col.addWidget(self.hsv_wheel, alignment=Qt.AlignCenter)

        fade_form = QFormLayout()
        self.fade_ms_spin = QSpinBox()
        self.fade_ms_spin.setRange(0, 60000)
        self.fade_ms_spin.setSingleStep(250)
        self.fade_ms_spin.setSuffix(" ms")
        self.curve_combo = QComboBox()
        self.curve_combo.addItems(["s_curve", "linear"])
        fade_form.addRow("Fade:", self.fade_ms_spin)
        fade_form.addRow("Curve:", self.curve_combo)
        wheel_col.addLayout(fade_form)
        mid_layout.addLayout(wheel_col)

        sliders_col = QFormLayout()
        self._dimmer_slider = self._make_dmx_slider()
        self._rgbwauv_sliders: list[QSlider] = []
        sliders_col.addRow("Dimmer", self._dimmer_slider)
        for label in ("Red", "Green", "Blue", "White", "Amber", "UV"):
            s = self._make_dmx_slider()
            self._rgbwauv_sliders.append(s)
            sliders_col.addRow(label, s)
        mid_layout.addLayout(sliders_col, 1)

        root.addWidget(mid_box, 3)

        # Right column: 2D Stage Pad Mover & Zone Presets
        right_box = QGroupBox("2D Stage Pad (16-bit Pan/Tilt)")
        right_layout = QVBoxLayout(right_box)
        self.stage_pad = StagePad2D()
        right_layout.addWidget(self.stage_pad, 1)
        self.pan_tilt_label = QLabel("Pan: 32768 | Tilt: 16384")
        right_layout.addWidget(self.pan_tilt_label)
        self.zone_row = QHBoxLayout()
        right_layout.addLayout(self.zone_row)
        root.addWidget(right_box, 2)

        # Wire signals
        self.next_free_btn.clicked.connect(self._compute_next_free_address)
        self.add_patch_btn.clicked.connect(self._add_patched_fixture)
        self.remove_patch_btn.clicked.connect(self._remove_selected_fixtures)
        self.patch_table.itemSelectionChanged.connect(self._on_patch_selection_changed)
        self.group_select_btn.clicked.connect(self._select_group_fixtures)
        self.locate_btn.toggled.connect(self._on_locate_toggled)
        self.gm_slider.valueChanged.connect(self._on_grand_master_changed)
        self.fade_ms_spin.valueChanged.connect(self._on_fade_changed)
        self.curve_combo.currentTextChanged.connect(self._on_fade_changed)
        self.hsv_wheel.color_picked.connect(self._on_hsv_picked)
        self._dimmer_slider.valueChanged.connect(self._on_slider_edited)
        for s in self._rgbwauv_sliders:
            s.valueChanged.connect(self._on_slider_edited)
        self.stage_pad.position_changed.connect(self._on_stage_pad_moved)

    def _make_dmx_slider(self) -> QSlider:
        s = QSlider(Qt.Horizontal)
        s.setRange(0, 255)
        return s

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        for w in (
            self.add_patch_btn,
            self.remove_patch_btn,
            self.fade_ms_spin,
            self.curve_combo,
        ):
            w.setEnabled(not locked)

    def bind_show(self, show: Show) -> None:
        self._show = show
        self._refresh_patch_table()
        self._refresh_groups()
        self._refresh_zones()
        self._compute_next_free_address()

    def bind_cue(self, cue: LightCue | None) -> None:
        self._cue = cue
        self._updating_ui = True
        try:
            if cue is not None:
                self.fade_ms_spin.setValue(cue.fade_time_ms)
                idx = self.curve_combo.findText(cue.fade_curve)
                if idx >= 0:
                    self.curve_combo.setCurrentIndex(idx)
            self._load_selected_fixture_into_controls()
        finally:
            self._updating_ui = False

    def _refresh_patch_table(self) -> None:
        if self._show is None:
            return
        self.patch_table.setRowCount(len(self._show.patch))
        for r, fx in enumerate(self._show.patch):
            self.patch_table.setItem(r, 0, QTableWidgetItem(str(fx.channel_num)))
            self.patch_table.setItem(r, 1, QTableWidgetItem(fx.label))
            self.patch_table.setItem(r, 2, QTableWidgetItem(fx.profile_id))
            self.patch_table.setItem(r, 3, QTableWidgetItem(str(fx.universe)))
            self.patch_table.setItem(r, 4, QTableWidgetItem(str(fx.dmx_address)))
        if self._show.patch and not self._selected_channels:
            self.patch_table.selectRow(0)

    def _refresh_groups(self) -> None:
        self.group_combo.clear()
        if self._show is None:
            return
        for grp in self._show.fixture_groups:
            self.group_combo.addItem(f"{grp.name} ({len(grp.channel_nums)})", grp.id)

    def _refresh_zones(self) -> None:
        while self.zone_row.count():
            item = self.zone_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if self._show is None:
            return
        for zone in self._show.zones:
            btn = QPushButton(zone.name)
            btn.clicked.connect(
                lambda _checked=False, p=zone.pan_16bit, t=zone.tilt_16bit, zid=zone.id: self._apply_zone(p, t, zid)
            )
            self.zone_row.addWidget(btn)

    def _compute_next_free_address(self) -> None:
        if self._show is None:
            return
        uni = self.uni_spin.value()
        highest_end = 1
        for fx in self._show.patch:
            if fx.universe == uni:
                footprint = int(self._artnet.profiles.get(fx.profile_id, {}).get("footprint", 1))
                highest_end = max(highest_end, fx.dmx_address + footprint)
        self.addr_spin.setValue(min(512, highest_end))

    def _add_patched_fixture(self) -> None:
        if self._show is None or self._locked:
            return
        pid = self.profile_combo.currentData()
        uni = self.uni_spin.value()
        addr = self.addr_spin.value()
        next_ch = max((fx.channel_num for fx in self._show.patch), default=0) + 1
        label = self.label_edit.text().strip() or f"Fixture {next_ch}"
        self._show.patch.append(
            PatchedFixture(channel_num=next_ch, label=label, profile_id=pid, universe=uni, dmx_address=addr)
        )
        self.label_edit.clear()
        self._artnet.configure_from_show(self._show)
        self._refresh_patch_table()
        self._compute_next_free_address()
        self.show_modified.emit()

    def _remove_selected_fixtures(self) -> None:
        if self._show is None or self._locked:
            return
        rows = sorted({idx.row() for idx in self.patch_table.selectedIndexes()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self._show.patch):
                self._show.patch.pop(r)
        self._artnet.configure_from_show(self._show)
        self._refresh_patch_table()
        self.show_modified.emit()

    def _on_patch_selection_changed(self) -> None:
        if self._show is None:
            return
        rows = sorted({idx.row() for idx in self.patch_table.selectedIndexes()})
        self._selected_channels = [
            self._show.patch[r].channel_num for r in rows if 0 <= r < len(self._show.patch)
        ]
        self._load_selected_fixture_into_controls()
        if self.locate_btn.isChecked():
            self._artnet.set_locate_channels(set(self._selected_channels))

    def _select_group_fixtures(self) -> None:
        if self._show is None:
            return
        gid = self.group_combo.currentData()
        grp = next((g for g in self._show.fixture_groups if g.id == gid), None)
        if grp is None:
            return
        self.patch_table.clearSelection()
        for r, fx in enumerate(self._show.patch):
            if fx.channel_num in grp.channel_nums:
                self.patch_table.selectRow(r)

    def _on_locate_toggled(self, checked: bool) -> None:
        if checked:
            self._artnet.set_locate_channels(set(self._selected_channels))
        else:
            self._artnet.set_locate_channels(set())

    def _on_grand_master_changed(self, value: int) -> None:
        self.gm_label.setText(f"Grand Master: {value}%")
        self._artnet.set_grand_master(value / 100.0)

    def _on_fade_changed(self) -> None:
        if self._updating_ui or self._cue is None or self._locked:
            return
        self._cue.fade_time_ms = self.fade_ms_spin.value()
        self._cue.duration_ms = self._cue.fade_time_ms
        self._cue.fade_curve = self.curve_combo.currentText()
        self.show_modified.emit()

    def _load_selected_fixture_into_controls(self) -> None:
        if self._cue is None or not self._selected_channels:
            return
        ch_key = str(self._selected_channels[0])
        st = self._cue.fixture_states.get(ch_key, {})
        self._updating_ui = True
        try:
            self._dimmer_slider.setValue(int(st.get("dimmer", 0) or 0))
            rgb = list(st.get("rgbwauv") or [])
            while len(rgb) < 6:
                rgb.append(0)
            for idx, s in enumerate(self._rgbwauv_sliders):
                s.setValue(max(0, min(255, int(rgb[idx]))))
            pan = st.get("pan_16bit")
            tilt = st.get("tilt_16bit")
            if pan is not None and tilt is not None:
                self.stage_pad.set_pan_tilt(pan, tilt)
                self.pan_tilt_label.setText(f"Pan: {pan} | Tilt: {tilt}")
        finally:
            self._updating_ui = False

    def _on_hsv_picked(self, hue_deg: float, sat: float) -> None:
        rgbwauv = hsv_to_rgbwauv(hue_deg, sat, 1.0)
        self._updating_ui = True
        try:
            for idx, val in enumerate(rgbwauv):
                self._rgbwauv_sliders[idx].setValue(val)
        finally:
            self._updating_ui = False
        self._commit_controls_to_cue_and_live()

    def _on_slider_edited(self) -> None:
        if self._updating_ui:
            return
        self._commit_controls_to_cue_and_live()

    def _on_stage_pad_moved(self, pan: int, tilt: int) -> None:
        self.pan_tilt_label.setText(f"Pan: {pan} | Tilt: {tilt}")
        if self._updating_ui:
            return
        self._commit_controls_to_cue_and_live(pan_tilt=(pan, tilt))

    def _apply_zone(self, pan: int, tilt: int, zone_id: str) -> None:
        self.stage_pad.set_pan_tilt(pan, tilt)
        self.pan_tilt_label.setText(f"Pan: {pan} | Tilt: {tilt}")
        self._commit_controls_to_cue_and_live(pan_tilt=(pan, tilt), zone_id=zone_id)

    def _commit_controls_to_cue_and_live(
        self,
        pan_tilt: tuple[int, int] | None = None,
        zone_id: str | None = None,
    ) -> None:
        dimmer = self._dimmer_slider.value()
        rgbwauv = [s.value() for s in self._rgbwauv_sliders]
        for ch_num in self._selected_channels:
            ch_key = str(ch_num)
            existing = dict(self._cue.fixture_states.get(ch_key, {})) if self._cue else {}
            existing["dimmer"] = dimmer
            existing["rgbwauv"] = rgbwauv
            if pan_tilt is not None:
                existing["pan_16bit"] = pan_tilt[0]
                existing["tilt_16bit"] = pan_tilt[1]
            if zone_id is not None:
                existing["zone_id"] = zone_id
            existing.setdefault("raw_channels", {})
            if self._cue is not None and not self._locked:
                self._cue.fixture_states[ch_key] = existing
            self._artnet.set_live_override(ch_num, existing)
        if self._cue is not None and not self._locked:
            self.show_modified.emit()
