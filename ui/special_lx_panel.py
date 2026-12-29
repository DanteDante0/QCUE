"""Special LX inspector tab: independent toggleable lighting cues (ignore GO/Stop/Panic)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.engine import CueEngine
from core.show_model import Show, SpecialLxCue


class SpecialLxPanelWidget(QWidget):
    """Compact Special LX cue list with Name, Duration (ms), Hotkey, Fixtures, and live Status."""

    show_modified = Signal()
    add_to_card_requested = Signal(str)  # special_lx cue_id

    def __init__(self, engine: CueEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._show: Show | None = None
        self._locked: bool = False
        self._syncing: bool = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(0)

        card = QFrame()
        card.setObjectName("SpecialLxCard")
        card.setMinimumWidth(460)
        card.setStyleSheet(
            "QFrame#SpecialLxCard { "
            "background-color: #161B18; "
            "border: 1px solid #2C3A32; "
            "border-radius: 8px; "
            "}"
        )
        root = QVBoxLayout(card)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        hint = QLabel(
            "Independent lighting overlays (house lights, work lights, specials). "
            "Right-click fixtures or groups in Lighting to create or update a Special LX. "
            "Ignores GO, Stop, and Panic."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #93A599; font-size: 11px; border: none; background: transparent;")
        root.addWidget(hint)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.toggle_btn = QPushButton("Toggle ON / OFF")
        self.toggle_btn.setToolTip("Toggle selected Special LX ON or OFF (fades over its Duration)")
        self.card_btn = QPushButton("Add to Card")
        self.card_btn.setToolTip("Assign selected Special LX to the next empty Card slot")
        self.remove_btn = QPushButton("- Remove")
        self.remove_btn.setToolTip("Delete selected Special LX")
        bar.addWidget(self.toggle_btn)
        bar.addWidget(self.card_btn)
        bar.addWidget(self.remove_btn)
        bar.addStretch(1)
        root.addLayout(bar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Duration (ms)", "Hotkey", "Fixtures", "Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Fixed)
        hdr.resizeSection(1, 95)
        hdr.setSectionResizeMode(2, QHeaderView.Fixed)
        hdr.resizeSection(2, 75)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr.resizeSection(3, 68)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        hdr.resizeSection(4, 88)
        root.addWidget(self.table, 1)

        outer.addStretch(1)
        outer.addWidget(card, 1)
        outer.addStretch(1)

        self.toggle_btn.clicked.connect(self._toggle_selected)
        self.card_btn.clicked.connect(self._add_selected_to_card)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.cellDoubleClicked.connect(self._on_double_clicked)
        self.table.customContextMenuRequested.connect(self._on_context_menu)

    def bind_show(self, show: Show) -> None:
        self._show = show
        self.refresh()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.remove_btn.setEnabled(not self._locked)
        self.card_btn.setEnabled(not self._locked)
        self.table.setEditTriggers(
            QAbstractItemView.NoEditTriggers
            if self._locked
            else (QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        )

    def _selected_special(self) -> SpecialLxCue | None:
        if self._show is None:
            return None
        r = self.table.currentRow()
        if 0 <= r < len(self._show.special_lx_cues):
            return self._show.special_lx_cues[r]
        return None

    def refresh(self) -> None:
        if self._show is None:
            return
        cur_id = None
        sel = self._selected_special()
        if sel is not None:
            cur_id = sel.id
        self._syncing = True
        self.table.blockSignals(True)
        try:
            items = self._show.special_lx_cues
            self.table.setRowCount(len(items))
            sel_row = -1
            for r, sp in enumerate(items):
                name_it = QTableWidgetItem(sp.name)
                name_it.setData(Qt.UserRole, sp.id)
                dur_it = QTableWidgetItem(str(int(sp.duration_ms)))
                dur_it.setTextAlignment(Qt.AlignCenter)
                hk_it = QTableWidgetItem(str(getattr(sp, "hotkey", "") or ""))
                hk_it.setTextAlignment(Qt.AlignCenter)
                hk_it.setToolTip("Key or combo (e.g. H, F5, Ctrl+1) to toggle this Special LX when armed")
                fx_it = QTableWidgetItem(f"{len(sp.fixture_states)} fx")
                fx_it.setTextAlignment(Qt.AlignCenter)
                fx_it.setFlags(fx_it.flags() & ~Qt.ItemIsEditable)
                active = self._engine.is_special_lx_active(sp.id)
                st_it = QTableWidgetItem("● ACTIVE" if active else "OFF")
                st_it.setTextAlignment(Qt.AlignCenter)
                st_it.setFlags(st_it.flags() & ~Qt.ItemIsEditable)
                if active:
                    st_it.setForeground(QColor("#FBBF24"))
                    st_it.setBackground(QColor("#4A320C"))
                else:
                    st_it.setForeground(QColor("#7D8A82"))
                self.table.setItem(r, 0, name_it)
                self.table.setItem(r, 1, dur_it)
                self.table.setItem(r, 2, hk_it)
                self.table.setItem(r, 3, fx_it)
                self.table.setItem(r, 4, st_it)
                if sp.id == cur_id:
                    sel_row = r
            if sel_row >= 0:
                self.table.selectRow(sel_row)
        finally:
            self.table.blockSignals(False)
            self._syncing = False

    def refresh_status_only(self) -> None:
        if self._show is None:
            return
        self.table.blockSignals(True)
        try:
            for r, sp in enumerate(self._show.special_lx_cues):
                if r >= self.table.rowCount():
                    break
                st_it = self.table.item(r, 4)
                if st_it is None:
                    continue
                active = self._engine.is_special_lx_active(sp.id)
                want = "● ACTIVE" if active else "OFF"
                if st_it.text() != want:
                    st_it.setText(want)
                    if active:
                        st_it.setForeground(QColor("#FBBF24"))
                        st_it.setBackground(QColor("#4A320C"))
                    else:
                        st_it.setForeground(QColor("#7D8A82"))
                        st_it.setBackground(QColor(0, 0, 0, 0))
        finally:
            self.table.blockSignals(False)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing or self._show is None or self._locked:
            return
        r = item.row()
        c = item.column()
        if not (0 <= r < len(self._show.special_lx_cues)):
            return
        sp = self._show.special_lx_cues[r]
        changed = False
        self.table.blockSignals(True)
        try:
            if c == 0:
                new_name = item.text().strip() or "Special LX"
                if new_name != sp.name:
                    sp.name = new_name
                    changed = True
                item.setText(sp.name)
            elif c == 1:
                try:
                    new_dur = max(0, min(60000, int(item.text().strip())))
                except ValueError:
                    new_dur = int(sp.duration_ms)
                if new_dur != sp.duration_ms:
                    sp.duration_ms = new_dur
                    changed = True
                item.setText(str(sp.duration_ms))
            elif c == 2:
                new_hk = item.text().strip()
                old_hk = str(getattr(sp, "hotkey", "") or "")
                if new_hk != old_hk:
                    sp.hotkey = new_hk
                    changed = True
                item.setText(new_hk)
        finally:
            self.table.blockSignals(False)
        if changed:
            if self._engine._artnet is not None:
                self._engine._artnet.update_special_lx_live(sp)
            self.show_modified.emit()

    def _on_double_clicked(self, row: int, col: int) -> None:
        if col in (0, 1, 2):
            return
        if self._show is not None and 0 <= row < len(self._show.special_lx_cues):
            self._engine.toggle_special_lx(self._show.special_lx_cues[row].id)
            self.refresh_status_only()

    def _toggle_selected(self) -> None:
        sp = self._selected_special()
        if sp is not None:
            self._engine.toggle_special_lx(sp.id)
            self.refresh_status_only()

    def _add_selected_to_card(self) -> None:
        sp = self._selected_special()
        if sp is not None and not self._locked:
            self.add_to_card_requested.emit(sp.id)

    def _remove_selected(self) -> None:
        if self._show is None or self._locked:
            return
        r = self.table.currentRow()
        if not (0 <= r < len(self._show.special_lx_cues)):
            return
        sp = self._show.special_lx_cues.pop(r)
        self._engine.stop_special_lx(sp.id)
        self.refresh()
        self.show_modified.emit()

    def _on_context_menu(self, pos) -> None:
        idx = self.table.indexAt(pos)
        if not idx.isValid() or self._show is None:
            return
        self.table.selectRow(idx.row())
        sp = self._selected_special()
        if sp is None:
            return
        active = self._engine.is_special_lx_active(sp.id)
        menu = QMenu(self)
        act_tog = menu.addAction("Turn OFF" if active else "Turn ON")
        act_card = menu.addAction("Add to Card")
        act_card.setEnabled(not self._locked)
        menu.addSeparator()
        act_rem = menu.addAction("Remove Special LX")
        act_rem.setEnabled(not self._locked)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_tog:
            self._toggle_selected()
        elif chosen == act_card:
            self._add_selected_to_card()
        elif chosen == act_rem:
            self._remove_selected()
