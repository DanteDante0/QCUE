"""QLab-style Group Cue Inspector supporting Timeline (simultaneous + offsets) and Playlist modes."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.show_model import GroupCue, GroupMode, Show, normalize_group_mode
from ui.slider_utils import make_toggle_button


class GroupInspectorWidget(QWidget):
    """Tab 5: Configure QLab-style Group Cues (Timeline & Playlist), child offsets, and nesting."""

    group_modified = Signal()
    ungroup_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._show: Show | None = None
        self._group: GroupCue | None = None
        self._updating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # Row 1: Mode selector + Playlist loop + Expanded + Ungroup
        top = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Timeline (Fire All Together)", GroupMode.TIMELINE.value)
        self.mode_combo.addItem("Playlist (Play Sequentially)", GroupMode.PLAYLIST.value)
        self.mode_combo.addItem("Start First & Enter Group", GroupMode.FIRE_FIRST_AND_ENTER.value)

        self.playlist_loop_chk = make_toggle_button(
            "Loop Playlist",
            "Wrap back to the first armed child after the last child completes.",
        )
        self.expanded_chk = make_toggle_button("Expanded")
        self.ungroup_btn = QPushButton("Ungroup")
        self.summary_lbl = QLabel("Select a Group Cue")
        self.summary_lbl.setStyleSheet("color: #9EB3A6;")

        top.addWidget(QLabel("Group Mode:"))
        top.addWidget(self.mode_combo)
        top.addWidget(self.playlist_loop_chk)
        top.addWidget(self.expanded_chk)
        top.addWidget(self.ungroup_btn)
        top.addSpacing(8)
        top.addWidget(self.summary_lbl, 1)
        root.addLayout(top)

        # Row 2: Child cues & Timeline Offset / Sequence table
        self.child_table = QTableWidget(0, 5)
        self.child_table.setHorizontalHeaderLabels(
            ["#", "Child Cue", "Offset / Pre-Wait", "Duration", "Timeline / Flow"]
        )
        self.child_table.verticalHeader().setVisible(False)
        self.child_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.child_table.setSelectionMode(QAbstractItemView.SingleSelection)
        hdr = self.child_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.Stretch)
        root.addWidget(self.child_table, 1)

        # Row 3: Add / Reorder / Remove children
        bot = QHBoxLayout()
        self.candidate_combo = QComboBox()
        self.candidate_combo.setMinimumWidth(180)
        self.add_child_btn = QPushButton("+ Add to Group")
        self.move_up_btn = QPushButton("↑ Up")
        self.move_down_btn = QPushButton("↓ Down")
        self.remove_child_btn = QPushButton("Remove Child")

        for w in (
            QLabel("Cue:"),
            self.candidate_combo,
            self.add_child_btn,
            self.move_up_btn,
            self.move_down_btn,
            self.remove_child_btn,
        ):
            bot.addWidget(w)
        bot.addStretch(1)
        root.addLayout(bot)

        # Signals
        self.mode_combo.currentIndexChanged.connect(self._on_mode_or_flags_changed)
        self.playlist_loop_chk.toggled.connect(self._on_mode_or_flags_changed)
        self.expanded_chk.toggled.connect(self._on_mode_or_flags_changed)
        self.ungroup_btn.clicked.connect(lambda: self._group and self.ungroup_requested.emit(self._group.id))
        self.add_child_btn.clicked.connect(self._on_add_child)
        self.move_up_btn.clicked.connect(lambda: self._move_selected_child(-1))
        self.move_down_btn.clicked.connect(lambda: self._move_selected_child(1))
        self.remove_child_btn.clicked.connect(self._on_remove_child)

    def bind_show(self, show: Show) -> None:
        self._show = show
        if self._group is not None and show.get_cue(self._group.id) is None:
            self._group = None
        self._rebuild_ui()

    def bind_cue(self, group: GroupCue | None) -> None:
        self._group = group
        self._rebuild_ui()

    def _rebuild_ui(self) -> None:
        self._updating = True
        try:
            has_group = self._group is not None and self._show is not None
            for w in (
                self.mode_combo,
                self.expanded_chk,
                self.ungroup_btn,
                self.child_table,
                self.candidate_combo,
                self.add_child_btn,
                self.move_up_btn,
                self.move_down_btn,
                self.remove_child_btn,
            ):
                w.setEnabled(has_group)

            if not has_group or self._group is None or self._show is None:
                self.playlist_loop_chk.setEnabled(False)
                self.child_table.setRowCount(0)
                self.candidate_combo.clear()
                self.summary_lbl.setText("Select a Group Cue to edit Timeline / Playlist settings")
                return

            mode = normalize_group_mode(self._group.mode)
            idx = self.mode_combo.findData(mode)
            if idx >= 0:
                self.mode_combo.setCurrentIndex(idx)
            self.playlist_loop_chk.setChecked(bool(self._group.playlist_loop))
            self.playlist_loop_chk.setEnabled(mode == GroupMode.PLAYLIST.value)
            self.expanded_chk.setChecked(bool(self._group.expanded))

            total_ms = max(1, self._show.group_effective_duration_ms(self._group))
            self.summary_lbl.setText(
                f"{mode.upper()} | {len(self._group.children)} cue(s) | Span: {total_ms / 1000.0:.2f}s"
            )

            # Populate child rows
            self._group.children = [cid for cid in self._group.children if self._show.get_cue(cid) is not None]
            self.child_table.setRowCount(len(self._group.children))
            cum_ms = 0
            for row, cid in enumerate(self._group.children):
                child = self._show.get_cue(cid)
                if child is None:
                    continue
                self.child_table.setItem(row, 0, QTableWidgetItem(f"{row + 1} ({child.number or '-'})"))
                self.child_table.setItem(row, 1, QTableWidgetItem(f"[{child.type.upper()}] {child.name}"))

                offset_spin = QSpinBox()
                offset_spin.setRange(0, 3600000)
                offset_spin.setSingleStep(100)
                offset_spin.setSuffix(" ms")
                offset_spin.setValue(int(child.pre_wait_ms))
                offset_spin.valueChanged.connect(lambda val, c=child: self._on_child_prewait_changed(c.id, val))
                self.child_table.setCellWidget(row, 2, offset_spin)

                self.child_table.setItem(row, 3, QTableWidgetItem(f"{child.duration_ms / 1000.0:.2f}s"))

                if mode == GroupMode.TIMELINE.value:
                    t0 = child.pre_wait_ms / 1000.0
                    t1 = (child.pre_wait_ms + child.duration_ms) / 1000.0
                    flow_txt = f"Starts @ {t0:.2f}s -> Ends @ {t1:.2f}s"
                elif mode == GroupMode.PLAYLIST.value:
                    t0 = cum_ms / 1000.0
                    span = child.pre_wait_ms + child.duration_ms + child.post_wait_ms
                    cum_ms += span
                    flow_txt = f"Track #{row + 1} @ {t0:.2f}s (Auto-Next)"
                else:
                    flow_txt = "Start First" if row == 0 else "Standby Next"
                self.child_table.setItem(row, 4, QTableWidgetItem(flow_txt))

            # Candidate cues that can be added to this group (not itself, not another group, not already child of a group)
            self.candidate_combo.clear()
            for c in self._show.cues:
                if c.id == self._group.id or isinstance(c, GroupCue):
                    continue
                if self._show.parent_group_of(c.id) is not None:
                    continue
                self.candidate_combo.addItem(f"{c.number or '-'}: {c.name} [{c.type}]", c.id)
            self.add_child_btn.setEnabled(self.candidate_combo.count() > 0)
        finally:
            self._updating = False

    def _on_mode_or_flags_changed(self) -> None:
        if self._updating or self._group is None:
            return
        self._group.mode = str(self.mode_combo.currentData() or GroupMode.TIMELINE.value)
        self._group.playlist_loop = self.playlist_loop_chk.isChecked()
        self._group.expanded = self.expanded_chk.isChecked()
        self._rebuild_ui()
        self.group_modified.emit()

    def _on_child_prewait_changed(self, child_id: str, value_ms: int) -> None:
        if self._updating or self._show is None:
            return
        child = self._show.get_cue(child_id)
        if child is not None:
            child.pre_wait_ms = int(value_ms)
            self._rebuild_ui()
            self.group_modified.emit()

    def _on_add_child(self) -> None:
        if self._group is None or self._show is None:
            return
        cid = self.candidate_combo.currentData()
        if cid and cid not in self._group.children:
            self._group.children.append(str(cid))
            self._group.expanded = True
            self._sync_children_order_after_group()
            self._rebuild_ui()
            self.group_modified.emit()

    def _move_selected_child(self, delta: int) -> None:
        if self._group is None:
            return
        row = self.child_table.currentRow()
        if row < 0 or row >= len(self._group.children):
            return
        dest = max(0, min(len(self._group.children) - 1, row + delta))
        if dest == row:
            return
        cid = self._group.children.pop(row)
        self._group.children.insert(dest, cid)
        self._sync_children_order_after_group()
        self._rebuild_ui()
        self.child_table.selectRow(dest)
        self.group_modified.emit()

    def _on_remove_child(self) -> None:
        if self._group is None:
            return
        row = self.child_table.currentRow()
        if 0 <= row < len(self._group.children):
            self._group.children.pop(row)
            self._rebuild_ui()
            self.group_modified.emit()

    def _sync_children_order_after_group(self) -> None:
        """Keep Group children contiguous immediately following GroupCue in show.cues."""
        if self._show is None or self._group is None:
            return
        child_set = set(self._group.children)
        extracted = {c.id: c for c in self._show.cues if c.id in child_set}
        remaining = [c for c in self._show.cues if c.id not in child_set]
        g_idx = next((i for i, c in enumerate(remaining) if c.id == self._group.id), -1)
        if g_idx < 0:
            return
        ordered_children = [extracted[cid] for cid in self._group.children if cid in extracted]
        self._show.cues = remaining[: g_idx + 1] + ordered_children + remaining[g_idx + 1 :]
