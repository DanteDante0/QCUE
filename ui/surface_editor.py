"""Interactive N x M projection surface mesh editor, Output Display picker, Vignette, and Video/Image/TextCue."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPainter, QPen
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
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.show_model import (
    ImageCue,
    ProjectionSurface,
    Show,
    TextCue,
    VideoCue,
    default_vignette,
    make_relative_media_path,
)
from media.transcoder import classify_media_extension
from media.video_gl import (
    BLEND_MODES,
    VIGNETTE_STYLES,
    StagePreviewWidget,
    VideoStageManager,
    subdivide_grid_axis,
)


class MediaDropButton(QPushButton):
    """Button that also accepts dragged video/image files to replace cue media."""

    file_dropped = Signal(str)

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.setAcceptDrops(True)
        self.setToolTip("Click to browse or drag & drop a video/image file here to replace.")

    def dragEnterEvent(self, event) -> None:
        if self._extract_path(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._extract_path(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        path = self._extract_path(event.mimeData())
        if path:
            self.file_dropped.emit(path)
            event.acceptProposedAction()
            return
        event.ignore()

    def _extract_path(self, mime) -> str | None:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile():
                p = url.toLocalFile()
                if classify_media_extension(p) in ("video", "image"):
                    return p
        return None


class MeshCanvas(QWidget):
    """Interactive draggable N x M vertex mesh editor."""

    mesh_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(200, 120)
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
    """Tab 3: N x M surface mapper, output display picker, Vignette editor, preview, Video/Image/Text."""

    show_modified = Signal()
    reencode_requested = Signal(object)  # VideoCue
    video_file_chosen = Signal(object, str)  # VideoCue, chosen_path
    image_file_chosen = Signal(object, str)  # ImageCue, chosen_path
    output_display_changed = Signal(int)  # display_index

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

        # Left: Sub-tabbed Surface Mapper (Mesh & Output | Vignette)
        left_tabs = QTabWidget()

        mesh_tab = QWidget()
        mesh_layout = QVBoxLayout(mesh_tab)
        mesh_layout.setContentsMargins(4, 4, 4, 4)

        surf_top1 = QHBoxLayout()
        surf_top2 = QHBoxLayout()
        self.surface_combo = QComboBox()
        self.surface_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.surface_combo.setMinimumContentsLength(10)
        self.display_combo = QComboBox()
        self.display_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.display_combo.setMinimumContentsLength(10)
        self.refresh_disp_btn = QPushButton("↻")
        self.refresh_disp_btn.setMaximumWidth(28)
        self.refresh_disp_btn.setToolTip("Refresh connected displays")
        self.add_row_btn = QPushButton("+ Row")
        self.add_col_btn = QPushButton("+ Col")
        self.reset_mesh_btn = QPushButton("Reset 2x2")
        self.test_grid_chk = QCheckBox("Test Pattern")

        for w in (self.surface_combo, QLabel("Out:"), self.display_combo, self.refresh_disp_btn):
            surf_top1.addWidget(w)
        surf_top1.addStretch(1)
        for w in (self.add_row_btn, self.add_col_btn, self.reset_mesh_btn, self.test_grid_chk):
            surf_top2.addWidget(w)
        surf_top2.addStretch(1)
        mesh_layout.addLayout(surf_top1)
        mesh_layout.addLayout(surf_top2)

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
        left_tabs.addTab(mesh_tab, "Surface Mesh & Output")

        # Vignette sub-tab
        vig_tab = QWidget()
        vig_layout = QFormLayout(vig_tab)
        self.vig_enable_chk = QCheckBox("Enable Vignette Mask")
        self.vig_style_combo = QComboBox()
        self.vig_style_combo.addItems(list(VIGNETTE_STYLES))
        self.vig_size_sl = self._make_pct_slider(10, 150, 82)
        self.vig_width_sl = self._make_pct_slider(20, 180, 100)
        self.vig_height_sl = self._make_pct_slider(20, 180, 100)
        self.vig_depth_sl = self._make_pct_slider(0, 100, 85)
        self.vig_soft_sl = self._make_pct_slider(1, 100, 35)
        self.vig_left_sl = self._make_pct_slider(0, 60, 15)
        self.vig_right_sl = self._make_pct_slider(0, 60, 15)
        self.vig_top_sl = self._make_pct_slider(0, 60, 15)
        self.vig_bot_sl = self._make_pct_slider(0, 60, 15)

        vig_layout.addRow(self.vig_enable_chk, self.vig_style_combo)
        vig_layout.addRow("Size / Length / Height:", self._hbox(self.vig_size_sl, self.vig_width_sl, self.vig_height_sl))
        vig_layout.addRow("Depth / Softness:", self._hbox(self.vig_depth_sl, self.vig_soft_sl))
        vig_layout.addRow("Sides (L / R):", self._hbox(self.vig_left_sl, self.vig_right_sl))
        vig_layout.addRow("Sides (T / B):", self._hbox(self.vig_top_sl, self.vig_bot_sl))
        left_tabs.addTab(vig_tab, "Vignette")

        root.addWidget(left_tabs, 3)

        # Middle: Live Stage Preview Thumbnail
        prev_box = QGroupBox("Stage Output Preview")
        prev_layout = QVBoxLayout(prev_box)
        self.preview_widget = StagePreviewWidget(stage_manager)
        self.preview_widget.setMinimumSize(180, 110)
        prev_layout.addWidget(self.preview_widget, 1)
        root.addWidget(prev_box, 2)

        # Right: VideoCue / ImageCue / TextCue Properties
        cue_box = QGroupBox("Video / Image / Text Cue Properties")
        cue_layout = QFormLayout(cue_box)
        self.browse_video_btn = MediaDropButton("Select / Drop Video or Image...")
        self.reencode_btn = QPushButton("Re-encode Video (H.264 / Resolution)...")
        self.opacity_spin = QDoubleSpinBox()
        self.opacity_spin.setRange(0.0, 1.0)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.setValue(1.0)
        self.blend_combo = QComboBox()
        self.blend_combo.addItems(list(BLEND_MODES))
        self.display_mode_combo = QComboBox()
        self.display_mode_combo.addItem("Follow Toolbar", "auto")
        self.display_mode_combo.addItem("Windowed (Main Display)", "windowed")
        self.display_mode_combo.addItem("Fullscreen", "fullscreen")
        self.text_edit = QPlainTextEdit()
        self.text_edit.setMaximumHeight(68)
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
        cue_layout.addRow("Output Mode:", self.display_mode_combo)
        cue_layout.addRow("Text Content:", self.text_edit)
        cue_layout.addRow("Font Pt / Color:", self._hbox(self.font_size_spin, self.text_color_edit))
        cue_layout.addRow("Alignment:", self.align_combo)
        root.addWidget(cue_box, 2)

        # Signals
        self.surface_combo.currentIndexChanged.connect(self._on_surface_selected)
        self.display_combo.currentIndexChanged.connect(self._on_display_combo_changed)
        self.refresh_disp_btn.clicked.connect(self.refresh_displays)
        self.add_row_btn.clicked.connect(lambda: self._subdivide(1, 0))
        self.add_col_btn.clicked.connect(lambda: self._subdivide(0, 1))
        self.reset_mesh_btn.clicked.connect(self._reset_2x2)
        self.test_grid_chk.toggled.connect(self._manager.set_test_pattern)
        self.mesh_canvas.mesh_changed.connect(self.show_modified.emit)
        for sp in self.blend_spins.values():
            sp.valueChanged.connect(self._on_surface_props_changed)

        self.vig_enable_chk.toggled.connect(self._on_vignette_changed)
        self.vig_style_combo.currentTextChanged.connect(self._on_vignette_changed)
        for sl in (
            self.vig_size_sl,
            self.vig_width_sl,
            self.vig_height_sl,
            self.vig_depth_sl,
            self.vig_soft_sl,
            self.vig_left_sl,
            self.vig_right_sl,
            self.vig_top_sl,
            self.vig_bot_sl,
        ):
            sl.valueChanged.connect(self._on_vignette_changed)

        self.browse_video_btn.clicked.connect(self._browse_video)
        self.browse_video_btn.file_dropped.connect(self._on_media_dropped_on_button)
        self.reencode_btn.clicked.connect(self._request_reencode)
        self.opacity_spin.valueChanged.connect(self._on_cue_props_changed)
        self.blend_combo.currentTextChanged.connect(self._on_cue_props_changed)
        self.display_mode_combo.currentIndexChanged.connect(self._on_cue_props_changed)
        self.text_edit.textChanged.connect(self._on_cue_props_changed)
        self.font_size_spin.valueChanged.connect(self._on_cue_props_changed)
        self.text_color_edit.editingFinished.connect(self._on_cue_props_changed)
        self.align_combo.currentTextChanged.connect(self._on_cue_props_changed)

        self.refresh_displays()

    def _make_pct_slider(self, lo: int, hi: int, val: int) -> QSlider:
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        return s

    def _hbox(self, *widgets) -> QWidget:
        w = QWidget()
        l = QHBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        for item in widgets:
            l.addWidget(item, 1)
        return w

    def refresh_displays(self) -> None:
        prev = self.display_combo.currentData()
        self.display_combo.blockSignals(True)
        self.display_combo.clear()
        screens = QGuiApplication.screens()
        if not screens:
            self.display_combo.addItem("Display 0 (Default)", 0)
        else:
            for idx, scr in enumerate(screens):
                g = scr.geometry()
                self.display_combo.addItem(f"Disp {idx}: {scr.name()} ({g.width()}x{g.height()})", idx)
        if prev is not None:
            i = self.display_combo.findData(prev)
            if i >= 0:
                self.display_combo.setCurrentIndex(i)
        self.display_combo.blockSignals(False)

    def current_display_index(self) -> int:
        val = self.display_combo.currentData()
        return int(val) if val is not None else 0

    def bind_show(self, show: Show, project_root: Path | None = None) -> None:
        self._show = show
        self._project_root = project_root
        self.preview_widget.set_show(show)
        self.refresh_displays()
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
            self.browse_video_btn.setText(
                "Select / Drop Image..." if is_image else "Select / Drop Video (Replace)..."
            )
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
            dm_idx = self.display_mode_combo.findData(getattr(cue, "display_mode", "auto"))
            self.display_mode_combo.setCurrentIndex(max(0, dm_idx))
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
            screens_count = self.display_combo.count()
            if screens_count > 0 and surf.display_index >= screens_count:
                surf.display_index = 0
            d_idx = self.display_combo.findData(surf.display_index)
            if d_idx >= 0:
                self.display_combo.setCurrentIndex(d_idx)
            for side, sp in self.blend_spins.items():
                sp.setValue(float(surf.edge_blend.get(side, 0.0)))

            v = dict(default_vignette())
            v.update(surf.vignette or {})
            sides = v.get("sides") or {}
            self.vig_enable_chk.setChecked(bool(v.get("enabled", False)))
            self.vig_style_combo.setCurrentText(str(v.get("style", "radial_ellipse")))
            self.vig_size_sl.setValue(int(round(float(v.get("size", 0.82)) * 100)))
            self.vig_width_sl.setValue(int(round(float(v.get("width_scale", 1.0)) * 100)))
            self.vig_height_sl.setValue(int(round(float(v.get("height_scale", 1.0)) * 100)))
            self.vig_depth_sl.setValue(int(round(float(v.get("depth", 0.85)) * 100)))
            self.vig_soft_sl.setValue(int(round(float(v.get("softness", 0.35)) * 100)))
            self.vig_left_sl.setValue(int(round(float(sides.get("left", 0.15)) * 100)))
            self.vig_right_sl.setValue(int(round(float(sides.get("right", 0.15)) * 100)))
            self.vig_top_sl.setValue(int(round(float(sides.get("top", 0.15)) * 100)))
            self.vig_bot_sl.setValue(int(round(float(sides.get("bottom", 0.15)) * 100)))
        finally:
            self._updating = False

    def _on_display_combo_changed(self) -> None:
        if self._updating:
            return
        surf = self._current_surface()
        idx = self.current_display_index()
        if surf is not None:
            surf.display_index = idx
            self.show_modified.emit()
        self.output_display_changed.emit(idx)

    def _on_surface_props_changed(self) -> None:
        if self._updating:
            return
        surf = self._current_surface()
        if surf is None:
            return
        surf.display_index = self.current_display_index()
        for side, sp in self.blend_spins.items():
            surf.edge_blend[side] = sp.value()
        self.show_modified.emit()

    def _on_vignette_changed(self) -> None:
        if self._updating:
            return
        surf = self._current_surface()
        if surf is None:
            return
        surf.vignette = {
            "enabled": self.vig_enable_chk.isChecked(),
            "style": self.vig_style_combo.currentText(),
            "size": self.vig_size_sl.value() / 100.0,
            "width_scale": self.vig_width_sl.value() / 100.0,
            "height_scale": self.vig_height_sl.value() / 100.0,
            "depth": self.vig_depth_sl.value() / 100.0,
            "softness": self.vig_soft_sl.value() / 100.0,
            "sides": {
                "left": self.vig_left_sl.value() / 100.0,
                "right": self.vig_right_sl.value() / 100.0,
                "top": self.vig_top_sl.value() / 100.0,
                "bottom": self.vig_bot_sl.value() / 100.0,
            },
        }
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
                self._apply_image_path(self._cue, path)
            return

        if not isinstance(self._cue, VideoCue):
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", "", "Video (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.hevc *.h265)"
        )
        if path:
            self.video_file_chosen.emit(self._cue, path)

    def _on_media_dropped_on_button(self, path_str: str) -> None:
        kind = classify_media_extension(path_str)
        if isinstance(self._cue, ImageCue) and kind == "image":
            self._apply_image_path(self._cue, path_str)
        elif isinstance(self._cue, VideoCue) and kind == "video":
            self.video_file_chosen.emit(self._cue, path_str)

    def _apply_image_path(self, cue: ImageCue, path_str: str) -> None:
        if self._project_root:
            cue.file_path = make_relative_media_path(path_str, self._project_root)
        else:
            cue.file_path = path_str
        cue.name = Path(path_str).stem
        self.image_file_chosen.emit(cue, path_str)
        self.show_modified.emit()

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
        self._cue.display_mode = str(self.display_mode_combo.currentData() or "auto")
        if isinstance(self._cue, TextCue):
            self._cue.text_content = self.text_edit.toPlainText()
            self._cue.font_size_pt = self.font_size_spin.value()
            self._cue.text_color = self.text_color_edit.text().strip() or "#FFFFFFFF"
            self._cue.alignment = self.align_combo.currentText()
        self.show_modified.emit()
