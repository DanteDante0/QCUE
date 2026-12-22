"""Customizable grid of clickable cue trigger cards for the inspector."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.show_model import BaseCue, Show


class _AssignCardDialog(QDialog):
    """Dialog to assign a cue number and optional custom label to a card."""

    def __init__(
        self,
        cues: list[BaseCue],
        current_number: str = "",
        current_label: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Assign Card to Cue")
        self.setMinimumWidth(320)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cue_combo = QComboBox()
        self.cue_combo.setEditable(True)
        self.cue_combo.addItem("", "")
        for cue in cues:
            num = str(cue.number or "").strip()
            if not num:
                continue
            display = f"Q{num} — {cue.name}" if cue.name else f"Q{num}"
            self.cue_combo.addItem(display, num)

        if current_number:
            idx = self.cue_combo.findData(current_number)
            if idx >= 0:
                self.cue_combo.setCurrentIndex(idx)
            else:
                self.cue_combo.setEditText(current_number)

        self.label_edit = QLineEdit(current_label)
        self.label_edit.setPlaceholderText("Optional custom label")

        form.addRow("Cue Number:", self.cue_combo)
        form.addRow("Label:", self.label_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        clear_btn = buttons.addButton("Clear", QDialogButtonBox.DestructiveRole)
        clear_btn.clicked.connect(self._clear_and_accept)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._cleared = False

    def _clear_and_accept(self) -> None:
        self._cleared = True
        self.accept()

    def result_values(self) -> tuple[str, str]:
        if self._cleared:
            return "", ""
        idx = self.cue_combo.currentIndex()
        data = self.cue_combo.itemData(idx)
        text = self.cue_combo.currentText().strip()
        if data and (text == self.cue_combo.itemText(idx) or not text):
            cue_number = str(data).strip()
        else:
            cue_number = text.lstrip("Qq").split("—", 1)[0].strip()
        return cue_number, self.label_edit.text().strip()


class CardsInspectorWidget(QWidget):
    """Inspector tab with a customizable grid of clickable cue trigger cards."""

    modified = Signal()

    def __init__(
        self,
        on_trigger_cue: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._show: Show | None = None
        self._on_trigger_cue = on_trigger_cue
        self._buttons: dict[tuple[int, int], QPushButton] = {}
        self._labels: dict[tuple[int, int], QLabel] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # Toolbar
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Rows:"))
        self.rows_spin = QSpinBox()
        self.rows_spin.setRange(1, 8)
        self.rows_spin.setValue(3)
        self.rows_spin.valueChanged.connect(self._on_grid_size_changed)
        bar.addWidget(self.rows_spin)

        bar.addWidget(QLabel("Cols:"))
        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(1, 10)
        self.cols_spin.setValue(4)
        self.cols_spin.valueChanged.connect(self._on_grid_size_changed)
        bar.addWidget(self.cols_spin)

        self.edit_mode_btn = QPushButton("Edit Mode")
        self.edit_mode_btn.setCheckable(True)
        self.edit_mode_btn.setToolTip(
            "When enabled, clicking a card edits its cue assignment instead of firing it."
        )
        bar.addWidget(self.edit_mode_btn)

        bar.addStretch(1)

        self.status_label = QLabel("Click a card to trigger its cue. Right-click to assign.")
        self.status_label.setStyleSheet("color: #9aa0a6; font-size: 11px;")
        bar.addWidget(self.status_label)
        root.addLayout(bar)

        # Scrollable grid
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(4, 4, 4, 4)
        self.grid_layout.setSpacing(8)
        self.scroll.setWidget(self.grid_container)
        root.addWidget(self.scroll, 1)

        self._rebuild_grid()

    def bind_show(self, show: Show) -> None:
        self._show = show
        cfg = show.cards_grid if isinstance(show.cards_grid, dict) else {}
        rows = max(1, min(8, int(cfg.get("rows", 3))))
        cols = max(1, min(10, int(cfg.get("cols", 4))))
        self.rows_spin.blockSignals(True)
        self.cols_spin.blockSignals(True)
        self.rows_spin.setValue(rows)
        self.cols_spin.setValue(cols)
        self.rows_spin.blockSignals(False)
        self.cols_spin.blockSignals(False)
        self._rebuild_grid()

    def refresh(self) -> None:
        for (r, c), btn in self._buttons.items():
            self._update_button_display(btn, r, c)

    def _slot_map(self) -> dict[tuple[int, int], dict]:
        if not self._show or not isinstance(self._show.cards_grid, dict):
            return {}
        out: dict[tuple[int, int], dict] = {}
        for slot in self._show.cards_grid.get("slots", []):
            try:
                key = (int(slot["row"]), int(slot["col"]))
                out[key] = slot
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def _set_slot(self, row: int, col: int, cue_number: str, label: str = "") -> None:
        if not self._show:
            return
        if not isinstance(self._show.cards_grid, dict):
            self._show.cards_grid = {
                "rows": self.rows_spin.value(),
                "cols": self.cols_spin.value(),
                "slots": [],
            }
        slots = [
            s
            for s in self._show.cards_grid.get("slots", [])
            if not (int(s.get("row", -1)) == row and int(s.get("col", -1)) == col)
        ]
        if cue_number:
            slots.append(
                {"row": row, "col": col, "cue_number": cue_number, "label": label}
            )
        self._show.cards_grid["slots"] = slots
        self.modified.emit()

    def _find_cue_by_number(self, number: str) -> BaseCue | None:
        if not self._show or not number:
            return None
        target = str(number).strip()
        for cue in self._show.cues:
            if str(cue.number or "").strip() == target:
                return cue
        return None

    def _on_grid_size_changed(self) -> None:
        if self._show is not None:
            if not isinstance(self._show.cards_grid, dict):
                self._show.cards_grid = {"rows": 3, "cols": 4, "slots": []}
            self._show.cards_grid["rows"] = self.rows_spin.value()
            self._show.cards_grid["cols"] = self.cols_spin.value()
            self.modified.emit()
        self._rebuild_grid()

    def _rebuild_grid(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._buttons.clear()
        self._labels.clear()

        for r in range(8):
            self.grid_layout.setRowStretch(r, 0)
        for c in range(10):
            self.grid_layout.setColumnStretch(c, 0)

        rows = self.rows_spin.value()
        cols = self.cols_spin.value()
        for r in range(rows):
            self.grid_layout.setRowStretch(r, 1)
            for c in range(cols):
                self.grid_layout.setColumnStretch(c, 1)
                btn = QPushButton()
                btn.setMinimumSize(96, 56)
                btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
                btn.setContextMenuPolicy(Qt.CustomContextMenu)
                btn.clicked.connect(lambda _checked=False, rr=r, cc=c: self._on_card_clicked(rr, cc))
                btn.customContextMenuRequested.connect(
                    lambda pos, rr=r, cc=c, b=btn: self._on_card_context_menu(b, pos, rr, cc)
                )

                btn_layout = QVBoxLayout(btn)
                btn_layout.setContentsMargins(8, 6, 8, 6)
                lbl = QLabel()
                lbl.setAlignment(Qt.AlignCenter)
                lbl.setWordWrap(True)
                lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                btn_layout.addWidget(lbl)

                self._buttons[(r, c)] = btn
                self._labels[(r, c)] = lbl
                self._update_button_display(btn, r, c)
                self.grid_layout.addWidget(btn, r, c)

    def _update_button_display(self, btn: QPushButton, row: int, col: int) -> None:
        lbl = self._labels.get((row, col))
        slot = self._slot_map().get((row, col))
        if not slot or not slot.get("cue_number"):
            if lbl is not None:
                lbl.setText("+ Assign")
                lbl.setStyleSheet("color: #707880; background: transparent; border: none;")
            btn.setStyleSheet(
                "QPushButton { background-color: #23262b; "
                "border: 1px dashed #3d424a; border-radius: 6px; padding: 4px; }"
                "QPushButton:hover { border-color: #5b8cff; }"
            )
            return

        num = str(slot["cue_number"]).strip()
        custom_label = str(slot.get("label", "")).strip()
        cue = self._find_cue_by_number(num)
        title = custom_label or (cue.name if cue else "Missing Cue")
        if lbl is not None:
            lbl.setText(f"Q{num}\n{title}")
        if cue is not None:
            if lbl is not None:
                lbl.setStyleSheet(
                    "color: #e8eef8; font-weight: 600; background: transparent; border: none;"
                )
            btn.setStyleSheet(
                "QPushButton { background-color: #2c3545; "
                "border: 1px solid #4c6ea8; border-radius: 6px; padding: 4px; }"
                "QPushButton:hover { background-color: #36445c; border-color: #6f98df; }"
                "QPushButton:pressed { background-color: #46618c; }"
            )
        else:
            if lbl is not None:
                lbl.setStyleSheet("color: #f0b0b0; background: transparent; border: none;")
            btn.setStyleSheet(
                "QPushButton { background-color: #3a2626; "
                "border: 1px solid #8c4646; border-radius: 6px; padding: 4px; }"
                "QPushButton:hover { background-color: #4a2e2e; }"
            )

    def _on_card_clicked(self, row: int, col: int) -> None:
        slot = self._slot_map().get((row, col))
        cue_number = str(slot.get("cue_number", "")).strip() if slot else ""
        if self.edit_mode_btn.isChecked() or not cue_number:
            self._assign_card(row, col)
            return

        cue = self._find_cue_by_number(cue_number)
        if cue is None:
            self.status_label.setText(f"Cue {cue_number} not found.")
            return
        if self._on_trigger_cue is not None:
            self._on_trigger_cue(cue.id)
        self.status_label.setText(f"Triggered Q{cue.number} {cue.name}".strip())

    def _on_card_context_menu(self, btn: QPushButton, pos, row: int, col: int) -> None:
        menu = QMenu(btn)
        assign_action = menu.addAction("Assign Cue…")
        clear_action = menu.addAction("Clear Card")
        chosen = menu.exec(btn.mapToGlobal(pos))
        if chosen is assign_action:
            self._assign_card(row, col)
        elif chosen is clear_action:
            self._set_slot(row, col, "", "")
            self._update_button_display(btn, row, col)

    def _assign_card(self, row: int, col: int) -> None:
        if not self._show:
            return
        slot = self._slot_map().get((row, col)) or {}
        dlg = _AssignCardDialog(
            self._show.cues,
            current_number=str(slot.get("cue_number", "")),
            current_label=str(slot.get("label", "")),
            parent=self,
        )
        if dlg.exec() == QDialog.Accepted:
            num, label = dlg.result_values()
            self._set_slot(row, col, num, label)
            btn = self._buttons.get((row, col))
            if btn is not None:
                self._update_button_display(btn, row, col)
