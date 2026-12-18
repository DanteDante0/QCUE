"""Shared UI slider helpers (right-click reset to default value)."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QPushButton, QSlider


class _RightClickResetFilter(QObject):
    def __init__(self, slider: QSlider, default_value: int) -> None:
        super().__init__(slider)
        self._slider = slider
        self._default = int(default_value)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._slider and event.type() == QEvent.MouseButtonPress:
            if event.button() == Qt.RightButton and self._slider.isEnabled():
                self._slider.setValue(self._default)
                return True
        return super().eventFilter(obj, event)


def enable_right_click_reset(slider: QSlider, default_value: int) -> QSlider:
    """Install a right-click-to-default filter on any QSlider."""
    flt = _RightClickResetFilter(slider, default_value)
    slider.installEventFilter(flt)
    slider._right_click_reset_filter = flt  # keep reference alive
    return slider


def make_toggle_button(text: str, tooltip: str = "") -> QPushButton:
    """Create a checkable interactive text button (replaces QCheckBox across the booth UI)."""
    btn = QPushButton(text)
    btn.setCheckable(True)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn
