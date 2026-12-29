"""Web Remote Access & User Manager inspector tab (PIN auth + live access log)."""

from __future__ import annotations

from typing import Any
import uuid

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.show_model import Show
from ui.slider_utils import make_toggle_button


class AccessPanelWidget(QWidget):
    """Manage Web Remote PIN protection, named users, and view the live access log."""

    show_modified = Signal()

    def __init__(self, web_remote: Any = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._show: Show | None = None
        self._web_remote = web_remote
        self._locked: bool = False
        self._syncing: bool = False

        root = QHBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        # Left card: PIN toggle + Users table
        users_card = QFrame()
        users_card.setObjectName("AccessUsersCard")
        users_card.setStyleSheet(
            "QFrame#AccessUsersCard { background-color: #161B18; border: 1px solid #2C3A32; border-radius: 8px; }"
        )
        ul = QVBoxLayout(users_card)
        ul.setContentsMargins(10, 10, 10, 10)
        ul.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_lbl = QLabel("Web Remote Users & PIN")
        hdr_lbl.setStyleSheet("color: #E6ECE8; font-weight: 700; border: none; background: transparent;")
        self.pin_enabled_btn = make_toggle_button("Require PIN")
        self.pin_enabled_btn.setToolTip(
            "When enabled, Web Remote clients must enter a user's PIN to connect and trigger cues."
        )
        self.pin_enabled_btn.toggled.connect(self._on_pin_toggled)
        hdr_row.addWidget(hdr_lbl, 1)
        hdr_row.addWidget(self.pin_enabled_btn, 0)
        ul.addLayout(hdr_row)

        hint = QLabel(
            "Add one or more users with individual PINs. Sessions are remembered in the browser "
            "until you remove the user or they sign out."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #93A599; font-size: 11px; border: none; background: transparent;")
        ul.addWidget(hint)

        bar = QHBoxLayout()
        self.add_user_btn = QPushButton("+ Add User")
        self.remove_user_btn = QPushButton("- Remove")
        self.add_user_btn.clicked.connect(self._add_user)
        self.remove_user_btn.clicked.connect(self._remove_selected_user)
        bar.addWidget(self.add_user_btn)
        bar.addWidget(self.remove_user_btn)
        bar.addStretch(1)
        ul.addLayout(bar)

        self.users_table = QTableWidget(0, 2)
        self.users_table.setHorizontalHeaderLabels(["User Name", "PIN"])
        self.users_table.verticalHeader().setVisible(False)
        self.users_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.users_table.setSelectionMode(QAbstractItemView.SingleSelection)
        uh = self.users_table.horizontalHeader()
        uh.setSectionResizeMode(0, QHeaderView.Stretch)
        uh.setSectionResizeMode(1, QHeaderView.Fixed)
        uh.resizeSection(1, 130)
        self.users_table.itemChanged.connect(self._on_user_item_changed)
        ul.addWidget(self.users_table, 1)

        root.addWidget(users_card, 1)

        # Right card: Access Log
        log_card = QFrame()
        log_card.setObjectName("AccessLogCard")
        log_card.setStyleSheet(
            "QFrame#AccessLogCard { background-color: #161B18; border: 1px solid #2C3A32; border-radius: 8px; }"
        )
        ll = QVBoxLayout(log_card)
        ll.setContentsMargins(10, 10, 10, 10)
        ll.setSpacing(6)

        lhdr = QHBoxLayout()
        llbl = QLabel("Web Remote Access Log")
        llbl.setStyleSheet("color: #E6ECE8; font-weight: 700; border: none; background: transparent;")
        self.refresh_log_btn = QPushButton("Refresh")
        self.clear_log_btn = QPushButton("Clear Log")
        self.refresh_log_btn.clicked.connect(self.refresh_log)
        self.clear_log_btn.clicked.connect(self._clear_log)
        lhdr.addWidget(llbl, 1)
        lhdr.addWidget(self.refresh_log_btn)
        lhdr.addWidget(self.clear_log_btn)
        ll.addLayout(lhdr)

        self.log_table = QTableWidget(0, 4)
        self.log_table.setHorizontalHeaderLabels(["Time", "User", "IP", "Action"])
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.log_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lh = self.log_table.horizontalHeader()
        lh.setSectionResizeMode(0, QHeaderView.Fixed)
        lh.resizeSection(0, 82)
        lh.setSectionResizeMode(1, QHeaderView.Fixed)
        lh.resizeSection(1, 110)
        lh.setSectionResizeMode(2, QHeaderView.Fixed)
        lh.resizeSection(2, 115)
        lh.setSectionResizeMode(3, QHeaderView.Stretch)
        ll.addWidget(self.log_table, 1)

        root.addWidget(log_card, 1)

    def bind_show(self, show: Show) -> None:
        self._show = show
        self.refresh()

    def set_web_remote(self, web_remote: Any) -> None:
        self._web_remote = web_remote
        self.refresh_log()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.pin_enabled_btn.setEnabled(not self._locked)
        self.add_user_btn.setEnabled(not self._locked)
        self.remove_user_btn.setEnabled(not self._locked)
        self.clear_log_btn.setEnabled(not self._locked)
        self.users_table.setEditTriggers(
            QAbstractItemView.NoEditTriggers
            if self._locked
            else (QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        )

    def refresh(self) -> None:
        if self._show is None:
            return
        self._syncing = True
        self.pin_enabled_btn.blockSignals(True)
        self.users_table.blockSignals(True)
        try:
            self.pin_enabled_btn.setChecked(bool(getattr(self._show.settings, "web_remote_pin_enabled", False)))
            users = list(getattr(self._show.settings, "web_remote_users", []) or [])
            self.users_table.setRowCount(len(users))
            for r, u in enumerate(users):
                if not isinstance(u, dict):
                    continue
                n_it = QTableWidgetItem(str(u.get("name", "User")))
                n_it.setData(Qt.UserRole, str(u.get("id", "")))
                p_it = QTableWidgetItem(str(u.get("pin", "")))
                p_it.setTextAlignment(Qt.AlignCenter)
                self.users_table.setItem(r, 0, n_it)
                self.users_table.setItem(r, 1, p_it)
        finally:
            self.pin_enabled_btn.blockSignals(False)
            self.users_table.blockSignals(False)
            self._syncing = False
        self.refresh_log()

    def refresh_log(self) -> None:
        entries: list[dict[str, str]] = []
        if self._web_remote is not None and hasattr(self._web_remote, "get_access_log"):
            entries = self._web_remote.get_access_log()
        self.log_table.setRowCount(len(entries))
        for r, entry in enumerate(entries):
            self.log_table.setItem(r, 0, QTableWidgetItem(str(entry.get("time", ""))))
            self.log_table.setItem(r, 1, QTableWidgetItem(str(entry.get("user", ""))))
            self.log_table.setItem(r, 2, QTableWidgetItem(str(entry.get("ip", ""))))
            self.log_table.setItem(r, 3, QTableWidgetItem(str(entry.get("action", ""))))

    def _on_pin_toggled(self, checked: bool) -> None:
        if self._syncing or self._show is None or self._locked:
            return
        self._show.settings.web_remote_pin_enabled = bool(checked)
        self.show_modified.emit()

    def _add_user(self) -> None:
        if self._show is None or self._locked:
            return
        users = getattr(self._show.settings, "web_remote_users", None)
        if not isinstance(users, list):
            users = []
            self._show.settings.web_remote_users = users
        n = len(users) + 1
        uid = uuid.uuid4().hex[:8]
        # Simple unique 4-digit default PIN
        existing_pins = {str(u.get("pin", "")) for u in users if isinstance(u, dict)}
        pin_val = 1000 + n
        while str(pin_val) in existing_pins:
            pin_val += 1
        users.append({"id": uid, "name": f"Operator {n}", "pin": str(pin_val)})
        self.refresh()
        self.users_table.selectRow(len(users) - 1)
        self.show_modified.emit()

    def _remove_selected_user(self) -> None:
        if self._show is None or self._locked:
            return
        r = self.users_table.currentRow()
        users = getattr(self._show.settings, "web_remote_users", [])
        if not (0 <= r < len(users)):
            return
        removed = users.pop(r)
        if isinstance(removed, dict) and removed.get("id") and self._web_remote is not None:
            if hasattr(self._web_remote, "revoke_user_sessions"):
                self._web_remote.revoke_user_sessions(str(removed["id"]))
        self.refresh()
        self.show_modified.emit()

    def _on_user_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing or self._show is None or self._locked:
            return
        r = item.row()
        c = item.column()
        users = getattr(self._show.settings, "web_remote_users", [])
        if not (0 <= r < len(users)) or not isinstance(users[r], dict):
            return
        u = users[r]
        changed = False
        self.users_table.blockSignals(True)
        try:
            if c == 0:
                val = item.text().strip() or "User"
                if val != u.get("name"):
                    u["name"] = val
                    changed = True
                item.setText(val)
            elif c == 1:
                val = item.text().strip()
                if val != u.get("pin"):
                    u["pin"] = val
                    changed = True
                    if self._web_remote is not None and hasattr(self._web_remote, "revoke_user_sessions"):
                        self._web_remote.revoke_user_sessions(str(u.get("id", "")))
                item.setText(val)
        finally:
            self.users_table.blockSignals(False)
        if changed:
            self.show_modified.emit()

    def _clear_log(self) -> None:
        if self._locked or self._web_remote is None:
            return
        if hasattr(self._web_remote, "clear_access_log"):
            self._web_remote.clear_access_log()
        self.refresh_log()
