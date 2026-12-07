"""OpenGL multi-point video projection mapping, 3x3 homography, VA-API/PBO decoder, and TextCue."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import threading
import time
from typing import Any

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from core.artnet import smoothstep
from core.show_model import FadeCurve, ImageCue, ProjectionSurface, Show, TextCue, VideoCue, resolve_media_path

try:
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst  # type: ignore

    GST_AVAILABLE = True
except (ImportError, ValueError):
    Gst = None  # type: ignore
    GST_AVAILABLE = False

try:
    from OpenGL import GL  # type: ignore

    OPENGL_AVAILABLE = True
except ImportError:
    GL = None  # type: ignore
    OPENGL_AVAILABLE = False


def sample_bilinear(
    control_points: list[list[dict[str, float]]],
    u_ratio: float,
    v_ratio: float,
) -> dict[str, float]:
    """Bilinearly interpolate {x, y, u, v} across an existing N x M control point grid."""
    rows = len(control_points)
    cols = len(control_points[0]) if rows else 0
    if rows == 0 or cols == 0:
        return {"x": u_ratio, "y": v_ratio, "u": u_ratio, "v": v_ratio}

    r_pos = max(0.0, min(rows - 1.0, v_ratio * (rows - 1)))
    c_pos = max(0.0, min(cols - 1.0, u_ratio * (cols - 1)))
    r0 = int(r_pos)
    c0 = int(c_pos)
    r1 = min(rows - 1, r0 + 1)
    c1 = min(cols - 1, c0 + 1)
    dr = r_pos - r0
    dc = c_pos - c0

    p00 = control_points[r0][c0]
    p01 = control_points[r0][c1]
    p10 = control_points[r1][c0]
    p11 = control_points[r1][c1]

    out: dict[str, float] = {}
    for key in ("x", "y", "u", "v"):
        top = p00[key] * (1.0 - dc) + p01[key] * dc
        bot = p10[key] * (1.0 - dc) + p11[key] * dc
        out[key] = float(top * (1.0 - dr) + bot * dr)
    return out


def subdivide_grid_axis(
    control_points: list[list[dict[str, float]]],
    new_rows: int,
    new_cols: int,
) -> list[list[dict[str, float]]]:
    """Subdivide an N x M control mesh while preserving existing warping."""
    new_rows = max(2, int(new_rows))
    new_cols = max(2, int(new_cols))
    new_grid: list[list[dict[str, float]]] = []
    for r in range(new_rows):
        v_ratio = r / (new_rows - 1)
        row: list[dict[str, float]] = []
        for c in range(new_cols):
            u_ratio = c / (new_cols - 1)
            row.append(sample_bilinear(control_points, u_ratio, v_ratio))
        new_grid.append(row)
    return new_grid


def compute_homography_matrix(
    src_quad: list[tuple[float, float]],
    dst_quad: list[tuple[float, float]],
) -> np.ndarray:
    """Solve 3x3 projective homography mapping src_quad (u,v) -> dst_quad (x,y)."""
    a_rows: list[list[float]] = []
    b_vals: list[float] = []
    for (u, v), (x, y) in zip(src_quad, dst_quad):
        a_rows.append([u, v, 1.0, 0.0, 0.0, 0.0, -x * u, -x * v])
        b_vals.append(x)
        a_rows.append([0.0, 0.0, 0.0, u, v, 1.0, -y * u, -y * v])
        b_vals.append(y)
    A = np.array(a_rows, dtype=np.float64)
    b = np.array(b_vals, dtype=np.float64)
    h_vec = np.linalg.solve(A, b)
    H = np.array(
        [
            [h_vec[0], h_vec[1], h_vec[2]],
            [h_vec[3], h_vec[4], h_vec[5]],
            [h_vec[6], h_vec[7], 1.0],
        ],
        dtype=np.float64,
    )
    return H


def project_point(H: np.ndarray, u: float, v: float) -> tuple[float, float, float]:
    """Transform (u, v) by 3x3 homography H, returning (x, y, q) with projective w=q."""
    vec = H @ np.array([u, v, 1.0], dtype=np.float64)
    q = float(vec[2]) if abs(vec[2]) > 1e-8 else 1e-8
    return float(vec[0] / q), float(vec[1] / q), q


def build_mesh_geometry(surface: ProjectionSurface) -> tuple[np.ndarray, np.ndarray]:
    """Build interleaved float32 (x_ndc, y_ndc, u, v, q) vertices and uint32 triangle indices."""
    grid = surface.control_points
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    if rows < 2 or cols < 2:
        return np.zeros((0, 5), dtype=np.float32), np.zeros(0, dtype=np.uint32)

    homography: np.ndarray | None = None
    if rows == 2 and cols == 2:
        src = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
        dst = [
            (grid[0][0]["x"], grid[0][0]["y"]),
            (grid[0][1]["x"], grid[0][1]["y"]),
            (grid[1][0]["x"], grid[1][0]["y"]),
            (grid[1][1]["x"], grid[1][1]["y"]),
        ]
        try:
            homography = compute_homography_matrix(src, dst)
        except np.linalg.LinAlgError:
            homography = None

    verts: list[list[float]] = []
    for r in range(rows):
        for c in range(cols):
            pt = grid[r][c]
            x_ndc = pt["x"] * 2.0 - 1.0
            y_ndc = 1.0 - pt["y"] * 2.0
            q = 1.0
            if homography is not None:
                px, py, q = project_point(homography, pt["u"], pt["v"])
                x_ndc = px * 2.0 - 1.0
                y_ndc = 1.0 - py * 2.0
            verts.append([x_ndc, y_ndc, pt["u"] * q, pt["v"] * q, q])

    indices: list[int] = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            i0 = r * cols + c
            i1 = i0 + 1
            i2 = (r + 1) * cols + c
            i3 = i2 + 1
            indices.extend([i0, i2, i1, i1, i2, i3])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def interpolate_opacity(
    opacity_points: list[dict[str, Any]],
    pos_ms: float,
    base_opacity: float = 1.0,
) -> float:
    """Evaluate keyframed opacity [0.0..1.0] along opacity_points."""
    if not opacity_points:
        return max(0.0, min(1.0, base_opacity))
    pts = sorted(opacity_points, key=lambda p: float(p.get("time_ms", 0)))
    if pos_ms <= float(pts[0].get("time_ms", 0)):
        return max(0.0, min(1.0, float(pts[0].get("opacity", base_opacity)) * base_opacity))
    if pos_ms >= float(pts[-1].get("time_ms", 0)):
        return max(0.0, min(1.0, float(pts[-1].get("opacity", base_opacity)) * base_opacity))

    for i in range(len(pts) - 1):
        t0 = float(pts[i].get("time_ms", 0))
        t1 = float(pts[i + 1].get("time_ms", 0))
        if t0 <= pos_ms <= t1:
            o0 = float(pts[i].get("opacity", 1.0))
            o1 = float(pts[i + 1].get("opacity", 1.0))
            p = 1.0 if t1 <= t0 else (pos_ms - t0) / (t1 - t0)
            if pts[i + 1].get("curve") == FadeCurve.S_CURVE.value:
                p = smoothstep(p)
            return max(0.0, min(1.0, (o0 + (o1 - o0) * p) * base_opacity))
    return max(0.0, min(1.0, base_opacity))


def _text_cue_signature(cue: TextCue, show_name: str) -> str:
    payload = (
        f"{cue.text_content}|{cue.font_family}|{cue.font_size_pt}|{cue.font_bold}|"
        f"{cue.font_italic}|{cue.text_color}|{cue.bg_color}|{cue.outline_color}|"
        f"{cue.outline_width_px}|{cue.alignment}|{cue.padding_px}|{cue.number}|{show_name}"
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def rasterize_text_cue(
    cue: TextCue,
    show_name: str = "ShowCue",
    width: int = 1280,
    height: int = 720,
) -> QImage:
    """Render live anti-aliased multi-line TextCue typography onto an RGBA QImage."""
    img = QImage(width, height, QImage.Format_RGBA8888)
    bg = QColor(cue.bg_color or "#00000000")
    img.fill(bg)

    rendered_text = (
        cue.text_content.replace("{show_name}", show_name)
        .replace("{cue_number}", cue.number or "")
    )
    lines = rendered_text.splitlines() or [""]

    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)

    font = QFont(cue.font_family or "DejaVu Sans", max(8, int(cue.font_size_pt)))
    font.setBold(bool(cue.font_bold))
    font.setItalic(bool(cue.font_italic))
    painter.setFont(font)

    fm = QFontMetricsF(font)
    line_h = fm.lineSpacing()
    total_h = line_h * len(lines)
    pad = max(0, int(cue.padding_px))
    start_y = max(float(pad) + fm.ascent(), (height - total_h) / 2.0 + fm.ascent())

    fill_color = QColor(cue.text_color or "#FFFFFFFF")
    outline_color = QColor(cue.outline_color) if cue.outline_color else None
    outline_w = max(0, int(cue.outline_width_px))

    for i, line in enumerate(lines):
        line_w = fm.horizontalAdvance(line)
        if cue.alignment == "left":
            x = float(pad)
        elif cue.alignment == "right":
            x = max(float(pad), width - pad - line_w)
        else:
            x = (width - line_w) / 2.0
        y = start_y + i * line_h

        path = QPainterPath()
        path.addText(x, y, font, line)
        if outline_color and outline_w > 0:
            painter.setPen(QPen(outline_color, outline_w * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill_color)
        painter.drawPath(path)

    painter.end()
    return img


def build_video_gst_pipeline(media_path: str | Path, deinterlace: bool = False) -> str:
    """Build VA-API hardware decode pipeline with PBO appsink fallback."""
    escaped = str(media_path).replace('"', '\\"')
    deint = " ! deinterlace" if deinterlace else ""
    if GST_AVAILABLE:
        if Gst.ElementFactory.find("vah264dec"):
            return (
                f'filesrc location="{escaped}" ! qtdemux ! h264parse ! vah264dec{deint} '
                "! vapostproc ! video/x-raw,format=RGBA ! appsink name=vsink emit-signals=true max-buffers=2 drop=true"
            )
        if Gst.ElementFactory.find("vaapih264dec"):
            return (
                f'filesrc location="{escaped}" ! qtdemux ! h264parse ! vaapih264dec{deint} '
                "! vaapipostproc ! video/x-raw,format=RGBA ! appsink name=vsink emit-signals=true max-buffers=2 drop=true"
            )
    return (
        f'filesrc location="{escaped}" ! decodebin ! videoconvert{deint} '
        "! video/x-raw,format=RGBA ! appsink name=vsink emit-signals=true max-buffers=2 drop=true"
    )


@dataclass
class _VideoFade:
    start_ns: int
    duration_ms: int
    curve: str
    start_opacity: float
    target_opacity: float
    stop_when_done: bool = False


@dataclass
class _ActiveVisualLayer:
    cue_id: str
    kind: str  # "video" | "text"
    surface_id: str
    blend_mode: str
    base_opacity: float
    current_opacity: float
    started_ns: int
    paused: bool = False
    paused_elapsed_ns: int = 0
    audition: bool = False
    image: QImage | None = None
    text_sig: str = ""
    cue_ref: Any = None
    pipeline: Any = None
    active_fade: _VideoFade | None = None


class VideoStageManager:
    """Manages active VideoCue/TextCue layers, opacity fades, and stage output state."""

    def __init__(self, show: Show | None = None) -> None:
        self._show = show
        self._project_root: Path | None = None
        self._layers: dict[str, _ActiveVisualLayer] = {}
        self._lock = threading.RLock()
        self._stage_blackout = False
        self._test_pattern = False
        self._panic_active = False
        self._panic_start_ns = 0
        self._panic_duration_ms = 1500
        self._master_opacity = 1.0

    def configure(self, show: Show, project_root: str | Path | None = None) -> None:
        with self._lock:
            self._show = show
            self._project_root = Path(project_root) if project_root else None

    @property
    def test_pattern(self) -> bool:
        return self._test_pattern

    def set_test_pattern(self, enabled: bool) -> None:
        with self._lock:
            self._test_pattern = bool(enabled)

    def set_stage_blackout(self, enabled: bool) -> None:
        with self._lock:
            self._stage_blackout = bool(enabled)

    def start_text_cue(self, cue: TextCue, audition: bool = False) -> None:
        show_name = self._show.show_name if self._show else "ShowCue"
        sig = _text_cue_signature(cue, show_name)
        with self._lock:
            self._panic_active = False
            self._master_opacity = 1.0
            existing = self._layers.get(cue.id)
            if existing and existing.text_sig == sig and existing.image is not None:
                img = existing.image
            else:
                img = rasterize_text_cue(cue, show_name=show_name)
            op = interpolate_opacity(cue.opacity_points, 0.0, cue.opacity)
            self._layers[cue.id] = _ActiveVisualLayer(
                cue_id=cue.id,
                kind="text",
                surface_id=cue.surface_id,
                blend_mode=cue.blend_mode,
                base_opacity=cue.opacity,
                current_opacity=op,
                started_ns=time.monotonic_ns(),
                audition=audition,
                image=img,
                text_sig=sig,
                cue_ref=cue,
            )

    def start_image_cue(self, cue: ImageCue, audition: bool = False) -> bool:
        resolved = resolve_media_path(cue.file_path, self._project_root)
        img: QImage | None = None
        if resolved and resolved.exists():
            loaded = QImage(str(resolved))
            if not loaded.isNull():
                img = loaded.convertToFormat(QImage.Format_RGBA8888)
        op = interpolate_opacity(cue.opacity_points, 0.0, cue.opacity)
        with self._lock:
            self._panic_active = False
            self._master_opacity = 1.0
            self._layers[cue.id] = _ActiveVisualLayer(
                cue_id=cue.id,
                kind="image",
                surface_id=cue.surface_id,
                blend_mode=cue.blend_mode,
                base_opacity=cue.opacity,
                current_opacity=op,
                started_ns=time.monotonic_ns(),
                audition=audition,
                image=img,
                cue_ref=cue,
            )
        return img is not None

    def start_video_cue(self, cue: VideoCue, audition: bool = False) -> bool:
        resolved = resolve_media_path(cue.file_path, self._project_root)
        with self._lock:
            self._panic_active = False
            self._master_opacity = 1.0
            pipeline = None
            if GST_AVAILABLE and resolved and resolved.exists():
                try:
                    p_str = build_video_gst_pipeline(resolved, deinterlace=cue.deinterlace)
                    pipeline = Gst.parse_launch(p_str)
                    sink = pipeline.get_by_name("vsink")
                    if sink is not None:
                        sink.connect("new-sample", self._on_new_video_sample, cue.id)
                    pipeline.set_state(Gst.State.PLAYING)
                except Exception:
                    pipeline = None

            self._layers[cue.id] = _ActiveVisualLayer(
                cue_id=cue.id,
                kind="video",
                surface_id=cue.surface_id,
                blend_mode=cue.blend_mode,
                base_opacity=cue.opacity,
                current_opacity=cue.opacity,
                started_ns=time.monotonic_ns(),
                audition=audition,
                cue_ref=cue,
                pipeline=pipeline,
            )
        return True

    def _on_new_video_sample(self, sink, cue_id: str):
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK
        buf = sample.get_buffer()
        caps = sample.get_caps()
        s = caps.get_structure(0)
        w = s.get_value("width")
        h = s.get_value("height")
        ok, map_info = buf.map(Gst.MapFlags.READ)
        if ok:
            try:
                img = QImage(map_info.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
                with self._lock:
                    layer = self._layers.get(cue_id)
                    if layer:
                        layer.image = img
            finally:
                buf.unmap(map_info)
        return Gst.FlowReturn.OK

    def pause_cue(self, cue_id: str) -> None:
        with self._lock:
            layer = self._layers.get(cue_id)
            if layer and not layer.paused:
                layer.paused = True
                layer.paused_elapsed_ns = max(0, time.monotonic_ns() - layer.started_ns)
                if layer.pipeline is not None and GST_AVAILABLE:
                    layer.pipeline.set_state(Gst.State.PAUSED)

    def resume_cue(self, cue_id: str) -> None:
        with self._lock:
            layer = self._layers.get(cue_id)
            if layer and layer.paused:
                layer.started_ns = time.monotonic_ns() - layer.paused_elapsed_ns
                layer.paused = False
                if layer.pipeline is not None and GST_AVAILABLE:
                    layer.pipeline.set_state(Gst.State.PLAYING)

    def stop_cue(self, cue_id: str) -> None:
        with self._lock:
            layer = self._layers.pop(cue_id, None)
            if layer and layer.pipeline is not None and GST_AVAILABLE:
                layer.pipeline.set_state(Gst.State.NULL)

    def start_fade(
        self,
        cue_id: str,
        target_opacity: float,
        duration_ms: int,
        curve: str = FadeCurve.S_CURVE.value,
        stop_when_done: bool = False,
    ) -> bool:
        with self._lock:
            layer = self._layers.get(cue_id)
            if not layer:
                return False
            layer.active_fade = _VideoFade(
                start_ns=time.monotonic_ns(),
                duration_ms=max(0, int(duration_ms)),
                curve=curve,
                start_opacity=layer.current_opacity,
                target_opacity=max(0.0, min(1.0, float(target_opacity))),
                stop_when_done=stop_when_done,
            )
            return True

    def panic_fade(self, duration_ms: int = 1500) -> None:
        with self._lock:
            if duration_ms <= 0:
                self.hard_blackout()
                return
            self._panic_active = True
            self._panic_start_ns = time.monotonic_ns()
            self._panic_duration_ms = int(duration_ms)

    def hard_blackout(self) -> None:
        with self._lock:
            self._panic_active = False
            self._master_opacity = 0.0
            for cid in list(self._layers.keys()):
                self.stop_cue(cid)

    def tick(self, now_ns: int | None = None) -> None:
        now = time.monotonic_ns() if now_ns is None else now_ns
        with self._lock:
            if self._panic_active:
                elapsed = (now - self._panic_start_ns) / 1_000_000.0
                if elapsed >= self._panic_duration_ms:
                    self.hard_blackout()
                    return
                self._master_opacity = max(0.0, 1.0 - smoothstep(elapsed / max(1, self._panic_duration_ms)))

            for cid, layer in list(self._layers.items()):
                if layer.paused:
                    continue
                pos_ms = (now - layer.started_ns) / 1_000_000.0
                if layer.active_fade is not None:
                    f = layer.active_fade
                    p = 1.0 if f.duration_ms <= 0 else min(1.0, ((now - f.start_ns) / 1_000_000.0) / f.duration_ms)
                    eased = smoothstep(p) if f.curve == FadeCurve.S_CURVE.value else p
                    layer.current_opacity = f.start_opacity + (f.target_opacity - f.start_opacity) * eased
                    if p >= 1.0:
                        layer.active_fade = None
                        if f.stop_when_done:
                            self.stop_cue(cid)
                            continue
                elif layer.kind in ("text", "image") and isinstance(layer.cue_ref, (TextCue, ImageCue)):
                    layer.current_opacity = interpolate_opacity(
                        layer.cue_ref.opacity_points, pos_ms, layer.base_opacity
                    )

    def snapshot_layers(self, include_audition: bool = False) -> list[_ActiveVisualLayer]:
        with self._lock:
            if self._stage_blackout and not include_audition:
                return []
            return [
                layer
                for layer in self._layers.values()
                if include_audition or not layer.audition
            ]

    def effective_opacity(self, layer: _ActiveVisualLayer) -> float:
        return max(0.0, min(1.0, layer.current_opacity * self._master_opacity))


def paint_surfaces_onto_qpainter(
    painter: QPainter,
    rect: QRectF,
    show: Show | None,
    manager: VideoStageManager,
    include_audition: bool = False,
) -> None:
    """Render mapped surfaces, active Video/Text layers, and optional Test Pattern onto a QPainter."""
    painter.fillRect(rect, QColor("#000000"))
    if show is None:
        return

    surface_map = {s.id: s for s in show.surfaces}
    for layer in manager.snapshot_layers(include_audition=include_audition):
        surf = surface_map.get(layer.surface_id)
        if surf is None:
            continue
        op = manager.effective_opacity(layer)
        if op <= 0.001:
            continue
        painter.save()
        painter.setOpacity(op)
        if layer.blend_mode == "additive":
            painter.setCompositionMode(QPainter.CompositionMode_Plus)
        elif layer.blend_mode == "multiply":
            painter.setCompositionMode(QPainter.CompositionMode_Multiply)

        xs = [pt["x"] for row in surf.control_points for pt in row]
        ys = [pt["y"] for row in surf.control_points for pt in row]
        target_rect = QRectF(
            rect.left() + min(xs) * rect.width(),
            rect.top() + min(ys) * rect.height(),
            max(10.0, (max(xs) - min(xs)) * rect.width()),
            max(10.0, (max(ys) - min(ys)) * rect.height()),
        )
        if layer.image is not None:
            painter.drawImage(target_rect, layer.image)
        else:
            painter.fillRect(target_rect, QColor("#1E5631"))
            painter.setPen(QColor("#E6ECE8"))
            painter.drawText(target_rect, Qt.AlignCenter, f"VIDEO: {layer.cue_ref.name}")
        painter.restore()

    if manager.test_pattern:
        painter.save()
        for surf in show.surfaces:
            grid = surf.control_points
            painter.setPen(QPen(QColor("#50C878"), 2))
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
            p0 = grid[0][0]
            painter.drawText(
                int(rect.left() + p0["x"] * rect.width() + 8),
                int(rect.top() + p0["y"] * rect.height() + 20),
                f"TEST GRID: {surf.name} (Display {surf.display_index})",
            )
        painter.restore()


class StageOutputWindow(QOpenGLWidget):
    """Frameless fullscreen Stage Output locked to external projector display geometry."""

    def __init__(self, show: Show, manager: VideoStageManager, display_index: int = 1) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self._show = show
        self._manager = manager
        self._display_index = display_index
        self.setWindowTitle("ShowCue Stage Output")
        self.position_on_display(display_index)

    def position_on_display(self, display_index: int) -> None:
        self._display_index = display_index
        screens = QGuiApplication.screens()
        if 0 <= display_index < len(screens):
            self.setGeometry(screens[display_index].geometry())
        elif screens:
            self.setGeometry(screens[-1].geometry())

    def set_show(self, show: Show) -> None:
        self._show = show

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        paint_surfaces_onto_qpainter(
            painter, QRectF(self.rect()), self._show, self._manager, include_audition=False
        )
        painter.end()


class StagePreviewWidget(QWidget):
    """Operator thumbnail preview reusing VideoStageManager state at ~20fps (zero extra decode)."""

    def __init__(self, manager: VideoStageManager, parent=None) -> None:
        super().__init__(parent)
        self._manager = manager
        self._show: Show | None = None
        self.setMinimumSize(240, 135)

    def set_show(self, show: Show) -> None:
        self._show = show

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        paint_surfaces_onto_qpainter(
            painter, QRectF(self.rect()), self._show, self._manager, include_audition=True
        )
        painter.setPen(QPen(QColor("#1F2A22"), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()
