"""Searchable, non-modal in-app Help Guide dialog for QCue and QCue LX."""

from __future__ import annotations

import html as html_lib
import re
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.help_content import get_help_topics

_STYLE_BLOCK = """
<style>
  body {
    color: #DCE5DF;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 13px;
    line-height: 1.5;
  }
  h2 {
    color: #50C878;
    font-size: 18px;
    margin-top: 2px;
    margin-bottom: 10px;
    border-bottom: 1px solid #2A362E;
    padding-bottom: 6px;
  }
  h3 {
    color: #9ED9B3;
    font-size: 14px;
    margin-top: 14px;
    margin-bottom: 6px;
  }
  p, li { color: #D4DDD7; margin-bottom: 4px; }
  ul, ol { margin-top: 4px; margin-bottom: 8px; }
  code {
    background-color: #1F2622;
    color: #FFE4A3;
    padding: 1px 4px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
  }
  .tip {
    background-color: #17271D;
    border-left: 3px solid #50C878;
    padding: 8px 10px;
    margin: 10px 0;
  }
  .note {
    color: #9EB0A4;
    font-size: 12px;
    margin-top: 10px;
  }
  table.shortcuts {
    border-collapse: collapse;
    width: 100%;
    margin-top: 8px;
  }
  table.shortcuts th {
    background-color: #1D2420;
    color: #9ED9B3;
    text-align: left;
    padding: 6px 10px;
    border: 1px solid #2F3B33;
  }
  table.shortcuts td {
    padding: 5px 10px;
    border: 1px solid #263029;
  }
  mark {
    background-color: #6B4D0E;
    color: #FFF4CC;
  }
</style>
"""


def _strip_tags(raw_html: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_html)
    return html_lib.unescape(re.sub(r"\s+", " ", txt)).strip()


def _highlight_html(raw_html: str, query: str) -> str:
    q = query.strip()
    if not q:
        return raw_html
    pattern = re.compile(re.escape(q), re.IGNORECASE)
    parts = re.split(r"(<[^>]+>)", raw_html)
    for i in range(0, len(parts), 2):
        parts[i] = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", parts[i])
    return "".join(parts)


class HelpDialog(QDialog):
    """Non-modal, searchable offline Help Guide covering all app features & shortcuts."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        include_media: bool = True,
        app_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._app_name = app_name or ("QCue" if include_media else "QCue LX")
        self._topics: list[dict[str, Any]] = get_help_topics(
            include_media=include_media, app_name=self._app_name
        )
        self._visible_topics: list[dict[str, Any]] = []
        self._topic_items: dict[str, QTreeWidgetItem] = {}

        self.setWindowTitle(f"{self._app_name} — Help Guide")
        self.resize(880, 620)
        self.setMinimumSize(640, 440)
        self.setModal(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Top search bar
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search help topics, controls, or shortcuts…")
        self.search_edit.setClearButtonEnabled(True)
        self.match_lbl = QLabel("")
        self.match_lbl.setStyleSheet("color: #8EA395; font-size: 11px;")
        top_row.addWidget(self.search_edit, 1)
        top_row.addWidget(self.match_lbl)
        root.addLayout(top_row)

        # Main split: Topic Tree | Formatted Guide
        splitter = QSplitter(Qt.Horizontal)
        self.topic_tree = QTreeWidget()
        self.topic_tree.setHeaderHidden(True)
        self.topic_tree.setMinimumWidth(220)
        self.topic_tree.setMaximumWidth(340)
        self.topic_tree.setStyleSheet(
            "QTreeWidget { background-color: #121614; border: 1px solid #2A352E; border-radius: 4px; }"
            "QTreeWidget::item { padding: 4px 6px; }"
            "QTreeWidget::item:selected { background-color: #1E462C; color: #E4FFEC; }"
        )

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(True)
        self.viewer.setStyleSheet(
            "QTextBrowser { background-color: #101412; border: 1px solid #2A352E; "
            "border-radius: 4px; padding: 10px 14px; }"
        )

        splitter.addWidget(self.topic_tree)
        splitter.addWidget(self.viewer)
        splitter.setSizes([255, 605])
        root.addWidget(splitter, 1)

        # Bottom navigation bar
        nav_row = QHBoxLayout()
        self.prev_btn = QPushButton("← Previous")
        self.next_btn = QPushButton("Next →")
        self.close_btn = QPushButton("Close")
        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.next_btn)
        nav_row.addStretch(1)
        nav_row.addWidget(self.close_btn)
        root.addLayout(nav_row)

        # Signals
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.topic_tree.currentItemChanged.connect(self._on_tree_item_changed)
        self.prev_btn.clicked.connect(lambda: self._step_topic(-1))
        self.next_btn.clicked.connect(lambda: self._step_topic(1))
        self.close_btn.clicked.connect(self.close)

        self._rebuild_tree("")

    def select_topic(self, topic_id: str) -> bool:
        """Select and display a specific topic by ID."""
        item = self._topic_items.get(topic_id)
        if item is None:
            self.search_edit.clear()
            item = self._topic_items.get(topic_id)
        if item is None:
            return False
        self.topic_tree.setCurrentItem(item)
        self.topic_tree.scrollToItem(item)
        return True

    def _on_search_changed(self, text: str) -> None:
        self._rebuild_tree(text)

    def _rebuild_tree(self, query: str) -> None:
        q = query.strip().lower()
        cur_item = self.topic_tree.currentItem()
        prev_id = str(cur_item.data(0, Qt.UserRole) or "") if cur_item is not None else ""

        self.topic_tree.blockSignals(True)
        self.topic_tree.clear()
        self._topic_items.clear()
        self._visible_topics = []

        cat_items: dict[str, QTreeWidgetItem] = {}
        first_match: QTreeWidgetItem | None = None
        for t in self._topics:
            if q:
                haystack = f"{t['category']} {t['title']} {t.get('keywords', '')} {_strip_tags(t['html'])}".lower()
                if not all(tok in haystack for tok in q.split()):
                    continue
            self._visible_topics.append(t)
            cat = t["category"]
            parent_item = cat_items.get(cat)
            if parent_item is None:
                parent_item = QTreeWidgetItem([cat])
                font = parent_item.font(0)
                font.setBold(True)
                parent_item.setFont(0, font)
                parent_item.setFlags(parent_item.flags() & ~Qt.ItemIsSelectable)
                self.topic_tree.addTopLevelItem(parent_item)
                cat_items[cat] = parent_item
            child = QTreeWidgetItem([t["title"]])
            child.setData(0, Qt.UserRole, t["id"])
            parent_item.addChild(child)
            self._topic_items[t["id"]] = child
            if first_match is None:
                first_match = child

        self.topic_tree.expandAll()
        self.topic_tree.blockSignals(False)

        total = len(self._topics)
        shown = len(self._visible_topics)
        self.match_lbl.setText(f"{shown} of {total} topics" if q else f"{total} topics")

        target = self._topic_items.get(prev_id) or first_match
        if target is not None:
            self.topic_tree.setCurrentItem(target)
            self._render_topic(str(target.data(0, Qt.UserRole) or ""), query)
        else:
            self.viewer.setHtml(
                f"{_STYLE_BLOCK}<body><h2>No matching topics</h2>"
                f"<p>No help entries matched <code>{html_lib.escape(query)}</code>. Try a different keyword.</p></body>"
            )
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)

    def _on_tree_item_changed(self, current: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        tid = str(current.data(0, Qt.UserRole) or "")
        if tid:
            self._render_topic(tid, self.search_edit.text())

    def _render_topic(self, topic_id: str, query: str) -> None:
        idx = next((i for i, t in enumerate(self._visible_topics) if t["id"] == topic_id), -1)
        if idx < 0:
            return
        t = self._visible_topics[idx]
        body = _highlight_html(t["html"], query)
        self.viewer.setHtml(f"{_STYLE_BLOCK}<body>{body}</body>")
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(idx < len(self._visible_topics) - 1)

    def _step_topic(self, delta: int) -> None:
        cur_item = self.topic_tree.currentItem()
        cur_id = str(cur_item.data(0, Qt.UserRole) or "") if cur_item is not None else ""
        idx = next((i for i, t in enumerate(self._visible_topics) if t["id"] == cur_id), -1)
        nxt_idx = idx + delta
        if 0 <= nxt_idx < len(self._visible_topics):
            nxt_item = self._topic_items.get(self._visible_topics[nxt_idx]["id"])
            if nxt_item is not None:
                self.topic_tree.setCurrentItem(nxt_item)
                self.topic_tree.scrollToItem(nxt_item)
