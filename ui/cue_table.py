"""High-performance Cue Table model, custom status/color delegates, and focus safety."""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import (
    QAbstractTableModel,
    QMimeData,
    QModelIndex,
    QRect,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QDrag, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from core.engine import CueEngine
from core.show_model import BaseCue, CueState, Show
from media.transcoder import classify_media_extension


COL_ARMED = 0
COL_NUMBER = 1
COL_NAME = 2
COL_NOTES = 3
COL_TARGET = 4
COL_PRE_WAIT = 5
COL_DURATION = 6
COL_POST_WAIT = 7
COL_FOLLOW = 8
COL_HOTKEY = 9
COL_STATUS = 10

COLUMNS = [
    "Armed",
    "Cue #",
    "Name",
    "Notes",
    "Target / Path",
    "Pre-Wait",
    "Duration",
    "Post-Wait",
    "Follow",
    "Hotkey",
    "Status",
]


def _fmt_ms(ms: int) -> str:
    if ms <= 0:
        return "0.0s"
    return f"{ms / 1000.0:.2f}s"


class CueTableModel(QAbstractTableModel):
    """Qt table model wrapping Show.cues and CueEngine live runtime states."""

    cue_edited = Signal(str, str, object, object)  # cue_id, field, old_val, new_val

    def __init__(self, engine: CueEngine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._locked = False

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)

    def refresh_all(self) -> None:
        self.beginResetModel()
        self.endResetModel()

    def refresh_cue(self, cue_id: str) -> None:
        idx = self._engine.show.cue_index(cue_id)
        if idx >= 0:
            top_left = self.index(idx, 0)
            bottom_right = self.index(idx, len(COLUMNS) - 1)
            self.dataChanged.emit(top_left, bottom_right)

    def refresh_status_column(self) -> None:
        rows = len(self._engine.show.cues)
        if rows > 0:
            self.dataChanged.emit(
                self.index(0, COL_STATUS),
                self.index(rows - 1, COL_STATUS),
            )

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._engine.show.cues)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section]
        return None

    def cue_at(self, row: int) -> BaseCue | None:
        cues = self._engine.show.cues
        if 0 <= row < len(cues):
            return cues[row]
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.ItemIsDropEnabled if not self._locked else Qt.NoItemFlags
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self._locked:
            return base
        base |= Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled
        col = index.column()
        if col == COL_ARMED:
            return base | Qt.ItemIsUserCheckable
        if col in (COL_NUMBER, COL_NAME, COL_NOTES, COL_HOTKEY):
            return base | Qt.ItemIsEditable
        return base

    def supportedDropActions(self) -> Qt.DropActions:
        return Qt.CopyAction | Qt.MoveAction

    def mimeTypes(self) -> list[str]:
        return [CueTableView.INTERNAL_ROW_MIME, "text/uri-list"]

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        cue = self.cue_at(index.row())
        if cue is None:
            return None
        col = index.column()
        rt = self._engine.get_runtime(cue.id)
        is_standby = cue.id == self._engine.standby_cue_id

        if role == Qt.UserRole:
            return cue

        if role == Qt.CheckStateRole and col == COL_ARMED:
            return Qt.Checked if cue.armed else Qt.Unchecked

        if role == Qt.BackgroundRole:
            if rt.state == CueState.RUNNING:
                return QColor("#174D2B")
            if rt.state == CueState.PAUSED:
                return QColor("#4A3508")
            if is_standby:
                return QColor("#10243D")
            return None

        if role == Qt.ForegroundRole:
            if not cue.armed:
                return QColor("#5D6B62")
            if rt.state == CueState.ERROR:
                return QColor("#FF3B30")
            if rt.state == CueState.RUNNING:
                return QColor("#50C878")
            if rt.state == CueState.PAUSED:
                return QColor("#FFD166")
            return QColor("#E6ECE8")

        if role == Qt.FontRole:
            if rt.state in (CueState.RUNNING, CueState.PAUSED):
                f = QFont()
                f.setBold(True)
                return f
            return None

        if role == Qt.DisplayRole or role == Qt.EditRole:
            if col == COL_NUMBER:
                return cue.number
            if col == COL_NAME:
                return cue.name
            if col == COL_NOTES:
                return cue.notes
            if col == COL_TARGET:
                if cue.file_path:
                    return cue.file_path
                if cue.target_cue_id:
                    tgt = self._engine.show.get_cue(cue.target_cue_id)
                    return f"-> {tgt.number}: {tgt.name}" if tgt else f"-> {cue.target_cue_id[:8]}"
                return cue.type.upper()
            if col == COL_PRE_WAIT:
                return _fmt_ms(cue.pre_wait_ms)
            if col == COL_DURATION:
                return _fmt_ms(cue.duration_ms)
            if col == COL_POST_WAIT:
                return _fmt_ms(cue.post_wait_ms)
            if col == COL_FOLLOW:
                return cue.follow_mode
            if col == COL_HOTKEY:
                return cue.hotkey or ""
            if col == COL_STATUS:
                return rt.state.value
        return None

    def setData(self, index: QModelIndex, value, role: int = Qt.EditRole) -> bool:
        if self._locked or not index.isValid():
            return False
        cue = self.cue_at(index.row())
        if cue is None:
            return False
        col = index.column()
        if col == COL_ARMED and role == Qt.CheckStateRole:
            new_val = Qt.CheckState(value) == Qt.Checked
            if cue.armed != new_val:
                self.cue_edited.emit(cue.id, "armed", cue.armed, new_val)
            return True
        if role == Qt.EditRole:
            text = str(value).strip()
            field_map = {
                COL_NUMBER: "number",
                COL_NAME: "name",
                COL_NOTES: "notes",
                COL_HOTKEY: "hotkey",
            }
            field_name = field_map.get(col)
            if field_name:
                old_val = getattr(cue, field_name)
                new_val = (text or None) if field_name == "hotkey" else text
                if old_val != new_val:
                    self.cue_edited.emit(cue.id, field_name, old_val, new_val)
                return True
        return False


class CueRowDelegate(QStyledItemDelegate):
    """Paints cue color indicator bars, standby playhead markers, and live status progress."""

    def __init__(self, engine: CueEngine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        super().paint(painter, option, index)
        cue: BaseCue | None = index.data(Qt.UserRole)
        if cue is None:
            return

        col = index.column()
        rt = self._engine.get_runtime(cue.id)

        # Distinct selected outline vs playing/paused fill
        if option.state & QStyle.State_Selected:
            painter.save()
            painter.setPen(QPen(QColor("#4DA3FF"), 1.5))
            painter.drawLine(option.rect.left(), option.rect.top(), option.rect.right(), option.rect.top())
            painter.drawLine(option.rect.left(), option.rect.bottom(), option.rect.right(), option.rect.bottom())
            painter.restore()

        if col == COL_ARMED:
            # Left color tag stripe + running/standby marker
            bar_color = "#50C878" if rt.state == CueState.RUNNING else (cue.color or "#3A3A3C")
            bar_rect = QRect(option.rect.left(), option.rect.top() + 1, 5, option.rect.height() - 2)
            painter.fillRect(bar_rect, QColor(bar_color))
            if cue.id == self._engine.standby_cue_id:
                painter.save()
                painter.setPen(QPen(QColor("#4DA3FF"), 2))
                x = option.rect.left() + 7
                cy = option.rect.center().y()
                painter.drawLine(x, cy - 4, x + 5, cy)
                painter.drawLine(x + 5, cy, x, cy + 4)
                painter.restore()

        elif col == COL_STATUS:
            if rt.state in (CueState.RUNNING, CueState.PAUSED) and cue.duration_ms > 0:
                now = time.monotonic_ns()
                pct = min(1.0, rt.elapsed_ms(now) / max(1, cue.duration_ms))
                bar_w = int((option.rect.width() - 8) * pct)
                bar_rect = QRect(option.rect.left() + 4, option.rect.bottom() - 5, bar_w, 3)
                color = "#E5A00D" if rt.state == CueState.PAUSED else "#50C878"
                painter.fillRect(bar_rect, QColor(color))


class CueTableView(QTableView):
    """Cue list view with external file drag-and-drop, row reorder, and strict focus-return."""

    editor_active_changed = Signal(bool)
    move_cue_requested = Signal(int, int)
    files_dropped = Signal(list, int)  # list[str], target_row

    INTERNAL_ROW_MIME = "application/x-showcue-row"

    def __init__(self, engine: CueEngine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._locked = False
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(28)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.setItemDelegate(CueRowDelegate(engine, self))

        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDropIndicatorShown(True)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragDropOverwriteMode(False)
        self.setDragDropMode(QAbstractItemView.DragDrop)

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.setAcceptDrops(not self._locked)
        self.viewport().setAcceptDrops(not self._locked)
        self.setDragEnabled(not self._locked)

    def startDrag(self, supported_actions) -> None:
        if self._locked:
            return
        idx = self.currentIndex()
        if not idx.isValid():
            selected = self.selectionModel().selectedRows() if self.selectionModel() else []
            if not selected:
                return
            idx = selected[0]
        mime = QMimeData()
        mime.setData(self.INTERNAL_ROW_MIME, str(idx.row()).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def dragEnterEvent(self, event) -> None:
        if self._locked:
            event.ignore()
            return
        mime = event.mimeData()
        if mime.hasFormat(self.INTERNAL_ROW_MIME) or self._extract_supported_urls(mime):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._locked:
            event.ignore()
            return
        mime = event.mimeData()
        if mime.hasFormat(self.INTERNAL_ROW_MIME) or self._extract_supported_urls(mime):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        if self._locked:
            event.ignore()
            return
        mime = event.mimeData()
        target_idx = self.indexAt(event.position().toPoint())
        target_row = target_idx.row() if target_idx.isValid() else self.model().rowCount()

        if mime.hasFormat(self.INTERNAL_ROW_MIME):
            try:
                from_row = int(bytes(mime.data(self.INTERNAL_ROW_MIME)).decode("utf-8"))
            except ValueError:
                event.ignore()
                return
            if 0 <= from_row < self.model().rowCount() and from_row != target_row:
                self.move_cue_requested.emit(from_row, target_row)
            event.acceptProposedAction()
            return

        paths = self._extract_supported_urls(mime)
        if paths:
            self.files_dropped.emit(paths, target_row)
            event.acceptProposedAction()
            return
        event.ignore()

    def _extract_supported_urls(self, mime: QMimeData) -> list[str]:
        if not mime.hasUrls():
            return []
        accepted: list[str] = []
        for url in mime.urls():
            if url.isLocalFile():
                local = url.toLocalFile()
                if classify_media_extension(local) is not None:
                    accepted.append(local)
        return accepted

    def edit(self, index: QModelIndex, trigger: QAbstractItemView.EditTrigger, event) -> bool:
        started = super().edit(index, trigger, event)
        if started:
            self.editor_active_changed.emit(True)
        return started

    def closeEditor(self, editor, hint) -> None:
        super().closeEditor(editor, hint)
        self.editor_active_changed.emit(False)
        self.setFocus(Qt.OtherFocusReason)
