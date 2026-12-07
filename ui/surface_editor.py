"""Interactive N x M projection surface mesh editor, VideoCue, and TextCue inspector (Tab 3)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.show_model import (
    ImageCue,
    ProjectionSurface,
    Show,
    TextCue,
    VideoCue,
    make_relative_media_path,
)
from media.video_gl import StagePreviewWidget, VideoStageManager, subdivide_grid_axis


class MeshCanvas(QWidget):
    """Interactive draggable N x M vertex mesh editor."""

    mesh_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 170)
        self._surface: ProjectionSurface | None = None
        self._drag_rc: tuple[int, int] | None = None

    def set_surface(self, surface: ProjectionSurface | None) -> None:
        self._surface = surface
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(10, 10, -10, -10)
        painter.fillRect(self.rect(), QColor("#040605"))
        painter.setPen(QPen(QColor("#1F2A22"), 1))
        painter.drawRect(rect)
        if self._surface is None:
            return

        grid = self._surface.control_points
        painter.setPen(QPen(QColor("#1E5631"), 1.5))
        for r in range(len(grid)):
            for c in range(len(grid[r])):
                p = grid[r][c]
                px = rect.left() + p["x"] * rect.width()
                py = rect.top() + p["y"] * rect.height()
                if c + 1 < len(grid[r]):
                    pn = grid[r][c + 1]
                    painter.drawLine(
                        int(px),
                        int(py),
                        int(rect.left() + pn["x"] * rect.width()),
                        int(rect.top() + pn["y"] * rect.height()),
                    )
                if r + 1 < len(grid):
                    pb = grid[r + 1][c]
                    painter.drawLine(
                        int(px),
                        int(py),
                        int(rect.left() + pb["x"] * rect.width()),
                        int(rect.top() + pb["y"] * rect.height()),
                    )

        for r in range(len(grid)):
            for c in range(len(grid[r])):
                p = grid[r][c]
                px = rect.left() + p["x"] * rect.width()
                py = rect.top() + p["y"] * rect.height()
                painter.setBrush(QBrush(QColor("#50C878")))
                painter.setPen(QPen(QColor("#000000"), 1.5))
                painter.drawEllipse(QPointF(px, py), 6, 6)

    def mousePressEvent(self, event) -> None:
        if self._surface is None:
            return
        rect = self.rect().adjusted(10, 10, -10, -10)
        pos = event.position()
        for r, row in enumerate(self._surface.control_points):
            for c, pt in enumerate(row):
                px = rect.left() + pt["x"] * rect.width()
                py = rect.top() + pt["y"] * rect.height()
                if abs(pos.x() - px) <= 10 and abs(pos.y() - py) <= 10:
                    self._drag_rc = (r, c)
                    return

    def mouseMoveEvent(self, event) -> None:
        if self._surface is None or self._drag_rc is None:
            return
        rect = self.rect().adjusted(10, 10, -10, -10)
        pos = event.position()
        nx = max(0.0, min(1.0, (pos.x() - rect.left()) / max(1.0, rect.width())))
        ny = max(0.0, min(1.0, (pos.y() - rect.top()) / max(1.0, rect.height())))
        r, c = self._drag_rc
        self._surface.control_points[r][c]["x"] = round(nx, 4)
        self._surface.control_points[r][c]["y"] = round(ny, 4)
        self.mesh_changed.emit()
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_rc = None


class SurfaceEditorWidget(QWidget):
    """Tab 3: N x M surface mapper, edge blending, operator preview, Video/Image/TextCue editor."""

    show_modified = Signal()
    reencode_requested = Signal(object)  # VideoCue
    video_file_chosen = Signal(object, str)  # VideoCue, chosen_path

    def __init__(self, stage_manager: VideoStageManager, parent=None) -> None:
        super().__init__(parent)
        self._manager = stage_manager
        self._show: Show | None = None
        self._project_root: Path | None = None
        self._cue: VideoCue | ImageCue | TextCue | None = None
        self._updating = False

        root = QHBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        # Left: Mesh editor + Subdivision + Edge Blend + Test Grid
        mesh_box = QGroupBox("N x M Projection Surface Mapper")
        mesh_layout = QVBoxLayout(mesh_box)

        surf_top = QHBoxLayout()
        self.surface_combo = QComboBox()
        self.display_spin = QSpinBox()
        self.display_spin.setRange(0, 8)
        self.display_spin.setPrefix("Disp ")
        self.add_row_btn = QPushButton("+ Row")
        self.add_col_btn = QPushButton("+ Col")
        self.reset_mesh_btn = QPushButton("Reset 2x2")
        self.test_grid_chk = QCheckBox("Test Grid")

        for w in (
            self.surface_combo,
            self.display_spin,
            self.add_row_btn,
            self.add_col_btn,
            self.reset_mesh_btn,
            self.test_grid_chk,
        ):
            surf_top.addWidget(w)
        mesh_layout.addLayout(surf_top)

        self.mesh_canvas = MeshCanvas()
        mesh_layout.addWidget(self.mesh_canvas, 1)

        blend_row = QHBoxLayout()
        self.blend_spins: dict[str, QDoubleSpinBox] = {}
        for side in ("left", "right", "top", "bottom"):
            sp = QDoubleSpinBox()
            sp.setRange(0.0, 0.5)
            sp.setSingleStep(0.02)
            sp.setPrefix(f"{side[0].upper()}: ")
            self.blend_spins[side] = sp
            blend_row.addWidget(sp)
        mesh_layout.addLayout(blend_row)
        root.addWidget(mesh_box, 3)

        # Middle: Live Stage Preview Thumbnail
        prev_box = QGroupBox("Stage Output Preview")
        prev_layout = QVBoxLayout(prev_box)
        self.preview_widget = StagePreviewWidget(stage_manager)
        prev_layout.addWidget(self.preview_widget, 1)
        root.addWidget(prev_box, 2)

        # Right: VideoCue / ImageCue / TextCue Properties
        cue_box = QGroupBox("Video / Image / Text Cue Properties")
        cue_layout = QFormLayout(cue_box)
        self.browse_video_btn = QPushButton("Select Video / Image...")
        self.reencode_btn = QPushButton("Re-encode Video to H.264 MP4...")
        self.opacity_spin = QDoubleSpinBox()
        self.opacity_spin.setRange(0.0, 1.0)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.setValue(1.0)
        self.blend_combo = QComboBox()
        self.blend_combo.addItems(["normal", "additive", "multiply"])
        self.text_edit = QPlainTextEdit()
        self.text_edit.setMaximumHeight(72)
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(12, 240)
        self.font_size_spin.setValue(64)
        self.text_color_edit = QLineEdit("#FFFFFFFF")
        self.align_combo = QComboBox()
        self.align_combo.addItems(["center", "left", "right"])

        cue_layout.addRow(self.browse_video_btn)
        cue_layout.addRow(self.reencode_btn)
        cue_layout.addRow("Opacity:", self.opacity_spin)
        cue_layout.addRow("Blend Mode:", self.blend_combo)
        cue_layout.addRow("Text Content:", self.text_edit)
        cue_layout.addRow("Font Pt / Color:", self.font_size_spin)
        cue_layout.addRow("Hex RGBA:", self.text_color_edit)
        cue_layout.addRow("Alignment:", self.align_combo)
        root.addWidget(cue_box, 2)

        # Signals
        self.surface_combo.currentIndexChanged.connect(self._on_surface_selected)
        self.display_spin.valueChanged.connect(self._on_surface_props_changed)
        self.add_row_btn.clicked.connect(lambda: self._subdivide(1, 0))
        self.add_col_btn.clicked.connect(lambda: self._subdivide(0, 1))
        self.reset_mesh_btn.clicked.connect(self._reset_2x2)
        self.test_grid_chk.toggled.connect(self._manager.set_test_pattern)
        self.mesh_canvas.mesh_changed.connect(self.show_modified.emit)
        for sp in self.blend_spins.values():
            sp.valueChanged.connect(self._on_surface_props_changed)
        self.browse_video_btn.clicked.connect(self._browse_video)
        self.reencode_btn.clicked.connect(self._request_reencode)
        self.opacity_spin.valueChanged.connect(self._on_cue_props_changed)
        self.blend_combo.currentTextChanged.connect(self._on_cue_props_changed)
        self.text_edit.textChanged.connect(self._on_cue_props_changed)
        self.font_size_spin.valueChanged.connect(self._on_cue_props_changed)
        self.text_color_edit.editingFinished.connect(self._on_cue_props_changed)
        self.align_combo.currentTextChanged.connect(self._on_cue_props_changed)

    def bind_show(self, show: Show, project_root: Path | None = None) -> None:
        self._show = show
        self._project_root = project_root
        self.preview_widget.set_show(show)
        self.surface_combo.clear()
        for s in show.surfaces:
            self.surface_combo.addItem(f"{s.name} ({s.grid_rows}x{s.grid_cols})", s.id)
        self._on_surface_selected()

    def bind_cue(self, cue: VideoCue | ImageCue | TextCue | None) -> None:
        self._cue = cue
        self._updating = True
        try:
            is_video = isinstance(cue, VideoCue)
            is_image = isinstance(cue, ImageCue)
            is_text = isinstance(cue, TextCue)
            self.browse_video_btn.setEnabled(is_video or is_image)
            self.browse_video_btn.setText("Select Image..." if is_image else "Select Video (H.264 / HAP)...")
            self.reencode_btn.setEnabled(is_video and bool(cue and cue.file_path))
            self.text_edit.setEnabled(is_text)
            self.font_size_spin.setEnabled(is_text)
            self.text_color_edit.setEnabled(is_text)
            self.align_combo.setEnabled(is_text)
            if cue is None:
                return
            s_idx = self.surface_combo.findData(cue.surface_id)
            if s_idx >= 0:
                self.surface_combo.setCurrentIndex(s_idx)
            self.opacity_spin.setValue(cue.opacity)
            self.blend_combo.setCurrentText(cue.blend_mode)
            if is_text:
                self.text_edit.setPlainText(cue.text_content)
                self.font_size_spin.setValue(cue.font_size_pt)
                self.text_color_edit.setText(cue.text_color)
                self.align_combo.setCurrentText(cue.alignment)
        finally:
            self._updating = False

    def _current_surface(self) -> ProjectionSurface | None:
        if self._show is None:
            return None
        sid = self.surface_combo.currentData()
        return next((s for s in self._show.surfaces if s.id == sid), None)

    def _on_surface_selected(self) -> None:
        surf = self._current_surface()
        self.mesh_canvas.set_surface(surf)
        if surf is None:
            return
        self._updating = True
        try:
            self.display_spin.setValue(surf.display_index)
            for side, sp in self.blend_spins.items():
                sp.setValue(float(surf.edge_blend.get(side, 0.0)))
        finally:
            self._updating = False

    def _on_surface_props_changed(self) -> None:
        if self._updating:
            return
        surf = self._current_surface()
        if surf is None:
            return
        surf.display_index = self.display_spin.value()
        for side, sp in self.blend_spins.items():
            surf.edge_blend[side] = sp.value()
        self.show_modified.emit()

    def _subdivide(self, dr: int, dc: int) -> None:
        surf = self._current_surface()
        if surf is None:
            return
        surf.grid_rows = max(2, surf.grid_rows + dr)
        surf.grid_cols = max(2, surf.grid_cols + dc)
        surf.control_points = subdivide_grid_axis(surf.control_points, surf.grid_rows, surf.grid_cols)
        self.mesh_canvas.update()
        self.show_modified.emit()

    def _reset_2x2(self) -> None:
        surf = self._current_surface()
        if surf is None:
            return
        surf.grid_rows = 2
        surf.grid_cols = 2
        surf.control_points = [
            [{"x": 0.0, "y": 0.0, "u": 0.0, "v": 0.0}, {"x": 1.0, "y": 0.0, "u": 1.0, "v": 0.0}],
            [{"x": 0.0, "y": 1.0, "u": 0.0, "v": 1.0}, {"x": 1.0, "y": 1.0, "u": 1.0, "v": 1.0}],
        ]
        self.mesh_canvas.update()
        self.show_modified.emit()

    def _browse_video(self) -> None:
        if isinstance(self._cue, ImageCue):
            path, _ = QFileDialog.getOpenFileName(
                self, "Select Image File", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"
            )
            if path:
                if self._project_root:
                    self._cue.file_path = make_relative_media_path(path, self._project_root)
                else:
                    self._cue.file_path = path
                self._cue.name = Path(path).stem
                self.show_modified.emit()
            return

        if not isinstance(self._cue, VideoCue):
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", "", "Video (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.hevc *.h265)"
        )
        if path:
            self.video_file_chosen.emit(self._cue, path)

    def _request_reencode(self) -> None:
        if isinstance(self._cue, VideoCue):
            self.reencode_requested.emit(self._cue)

    def _on_cue_props_changed(self) -> None:
        if self._updating or self._cue is None:
            return
        sid = self.surface_combo.currentData()
        if sid:
            self._cue.surface_id = sid
        self._cue.opacity = self.opacity_spin.value()
        self._cue.blend_mode = self.blend_combo.currentText()
        if isinstance(self._cue, TextCue):
            self._cue.text_content = self.text_edit.toPlainText()
            self._cue.font_size_pt = self.font_size_spin.value()
            self._cue.text_color = self.text_color_edit.text().strip() or "#FFFFFFFF"
            self._cue.alignment = self.align_combo.currentText()
        self.show_modified.emit()
