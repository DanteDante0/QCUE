"""OpenGL multi-point video projection mapping, 3x3 homography, VA-API/decodebin decoder, Vignette, and Test Card."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from core.artnet import smoothstep
from core.show_model import (
    FadeCurve,
    ImageCue,
    ProjectionSurface,
    Show,
    TextCue,
    VideoCue,
    default_vignette,
    resolve_media_path,
)

try:
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst  # type: ignore

    Gst.init(None)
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


VIGNETTE_STYLES = ("radial_ellipse", "rounded_rect", "linear_sides", "soft_oval")
BLEND_MODES = ("normal", "screen", "additive", "multiply")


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
    return np.array(
        [
            [h_vec[0], h_vec[1], h_vec[2]],
            [h_vec[3], h_vec[4], h_vec[5]],
            [h_vec[6], h_vec[7], 1.0],
        ],
        dtype=np.float64,
    )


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


def generate_test_pattern_image(
    surface_name: str = "Main Surface",
    display_index: int = 1,
    width: int = 1280,
    height: int = 720,
) -> QImage:
    """Generate a high-precision theatrical projector alignment & color-bar test image."""
    img = QImage(width, height, QImage.Format_RGBA8888)
    img.fill(QColor("#111513"))

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    # 16x9 alignment grid
    cols, rows = 16, 9
    p.setPen(QPen(QColor("#26352B"), 1))
    for c in range(cols + 1):
        x = int((c / cols) * (width - 1))
        p.drawLine(x, 0, x, height)
    for r in range(rows + 1):
        y = int((r / rows) * (height - 1))
        p.drawLine(0, y, width, y)

    # Outer border + diagonals for keystone verification
    p.setPen(QPen(QColor("#50C878"), 4))
    p.drawRect(2, 2, width - 4, height - 4)
    p.setPen(QPen(QColor("#2E7D4B"), 2))
    p.drawLine(0, 0, width, height)
    p.drawLine(width, 0, 0, height)

    # Corner registration reticles
    p.setPen(QPen(QColor("#FF3B30"), 3))
    for cx, cy in ((36, 36), (width - 36, 36), (36, height - 36), (width - 36, height - 36)):
        p.drawEllipse(QPointF(cx, cy), 18, 18)
        p.drawLine(cx - 24, cy, cx + 24, cy)
        p.drawLine(cx, cy - 24, cx, cy + 24)

    # Center geometry circle & crosshair (detects aspect distortion immediately)
    radius = min(width, height) * 0.28
    center = QPointF(width / 2.0, height / 2.0)
    p.setPen(QPen(QColor("#E6ECE8"), 3))
    p.drawEllipse(center, radius, radius)
    p.drawLine(int(center.x() - radius - 20), int(center.y()), int(center.x() + radius + 20), int(center.y()))
    p.drawLine(int(center.x()), int(center.y() - radius - 20), int(center.x()), int(center.y() + radius + 20))

    # SMPTE-style color bar strip near bottom
    bar_colors = ["#FFFFFF", "#FFE600", "#00E5FF", "#00E676", "#FF00E5", "#FF1744", "#2979FF"]
    bar_w = (width * 0.56) / len(bar_colors)
    bar_x0 = width * 0.22
    bar_y0 = height * 0.78
    bar_h = height * 0.11
    for idx, hex_c in enumerate(bar_colors):
        p.fillRect(QRectF(bar_x0 + idx * bar_w, bar_y0, bar_w + 1, bar_h), QColor(hex_c))

    # Center surface badge
    badge = QRectF(width * 0.28, height * 0.43, width * 0.44, height * 0.14)
    p.fillRect(badge, QColor(0, 0, 0, 200))
    p.setPen(QPen(QColor("#50C878"), 2))
    p.drawRect(badge)
    p.setFont(QFont("DejaVu Sans", 22, QFont.Bold))
    p.setPen(QColor("#E6ECE8"))
    p.drawText(badge, Qt.AlignCenter, f"{surface_name}\n{width}x{height}  |  Display {display_index}")

    p.end()
    return img


def render_vignette_mask(
    vignette: dict[str, Any],
    width: int = 256,
    height: int = 144,
) -> QImage:
    """Build a vectorized black RGBA vignette overlay mask from surface vignette settings."""
    cfg = dict(default_vignette())
    if vignette:
        cfg.update(vignette)

    style = str(cfg.get("style", "radial_ellipse"))
    size = max(0.05, min(1.5, float(cfg.get("size", 0.82))))
    w_scale = max(0.15, min(2.0, float(cfg.get("width_scale", 1.0))))
    h_scale = max(0.15, min(2.0, float(cfg.get("height_scale", 1.0))))
    depth = max(0.0, min(1.0, float(cfg.get("depth", 0.85))))
    softness = max(0.01, min(1.0, float(cfg.get("softness", 0.35))))
    sides = cfg.get("sides") or {}
    s_left = max(0.0, min(0.8, float(sides.get("left", 0.15))))
    s_right = max(0.0, min(0.8, float(sides.get("right", 0.15))))
    s_top = max(0.0, min(0.8, float(sides.get("top", 0.15))))
    s_bot = max(0.0, min(0.8, float(sides.get("bottom", 0.15))))

    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]

    # Asymmetric center shifted slightly by opposing side weights
    cx = 0.5 + (s_left - s_right) * 0.25
    cy = 0.5 + (s_top - s_bot) * 0.25
    rx = max(0.05, 0.5 * size * w_scale)
    ry = max(0.05, 0.5 * size * h_scale)

    dx = np.abs(xs - cx) / rx
    dy = np.abs(ys - cy) / ry

    if style == "rounded_rect":
        # Rounded rectangle SDF normalized around 1.0 boundary
        edge_dist = np.maximum(dx, dy)
        corner_dist = np.sqrt(np.maximum(0.0, dx - 0.7) ** 2 + np.maximum(0.0, dy - 0.7) ** 2) + 0.7
        d = np.where((dx > 0.7) & (dy > 0.7), corner_dist, edge_dist)
        t = np.clip((d - (1.0 - softness)) / max(0.01, softness), 0.0, 1.0)
        alpha = t * t * (3.0 - 2.0 * t)
    elif style == "linear_sides":
        al = np.clip((s_left * w_scale - xs) / max(0.02, softness * 0.5), 0.0, 1.0) if s_left > 0 else 0.0
        ar = np.clip((xs - (1.0 - s_right * w_scale)) / max(0.02, softness * 0.5), 0.0, 1.0) if s_right > 0 else 0.0
        at = np.clip((s_top * h_scale - ys) / max(0.02, softness * 0.5), 0.0, 1.0) if s_top > 0 else 0.0
        ab = np.clip((ys - (1.0 - s_bot * h_scale)) / max(0.02, softness * 0.5), 0.0, 1.0) if s_bot > 0 else 0.0
        alpha = 1.0 - (1.0 - al) * (1.0 - ar) * (1.0 - at) * (1.0 - ab)
        # Also apply overall size aperture if shrunk below 1.0
        if size < 0.99:
            d = np.maximum(dx, dy)
            t = np.clip((d - (1.0 - softness)) / max(0.01, softness), 0.0, 1.0)
            alpha = np.maximum(alpha, t * t * (3.0 - 2.0 * t))
    elif style == "soft_oval":
        d = np.sqrt(dx * dx + dy * dy)
        t = np.clip((d - (1.0 - softness * 1.25)) / max(0.02, softness * 1.25), 0.0, 1.0)
        alpha = np.power(t, 1.5)
    else:  # radial_ellipse
        d = np.sqrt(dx * dx + dy * dy)
        t = np.clip((d - (1.0 - softness)) / max(0.01, softness), 0.0, 1.0)
        alpha = t * t * (3.0 - 2.0 * t)

    # Add per-side border bias for non-linear styles as well
    if style != "linear_sides":
        side_edge = np.zeros((height, width), dtype=np.float32)
        if s_left > 0.01:
            side_edge = np.maximum(side_edge, np.clip((s_left - xs) / max(0.02, s_left), 0.0, 1.0))
        if s_right > 0.01:
            side_edge = np.maximum(side_edge, np.clip((xs - (1.0 - s_right)) / max(0.02, s_right), 0.0, 1.0))
        if s_top > 0.01:
            side_edge = np.maximum(side_edge, np.clip((s_top - ys) / max(0.02, s_top), 0.0, 1.0))
        if s_bot > 0.01:
            side_edge = np.maximum(side_edge, np.clip((ys - (1.0 - s_bot)) / max(0.02, s_bot), 0.0, 1.0))
        alpha = np.maximum(alpha, side_edge * 0.85)

    alpha_u8 = np.clip(alpha * depth * 255.0, 0.0, 255.0).astype(np.uint8)
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[:, :, 3] = alpha_u8
    return QImage(rgba.data, width, height, width * 4, QImage.Format_RGBA8888).copy()


def build_video_gst_pipeline(media_path: str | Path, deinterlace: bool = False) -> str:
    """Build VA-API-capable decodebin pipeline isolating video/x-raw pads into RGBA appsink."""
    escaped = str(media_path).replace('"', '\\"')
    deint = " ! deinterlace" if deinterlace else ""
    return (
        f'filesrc location="{escaped}" ! decodebin name=dec ! video/x-raw ! queue max-size-buffers=4 ! videoconvert{deint} '
        "! video/x-raw,format=RGBA ! appsink name=vsink emit-signals=false max-buffers=2 drop=true sync=true"
    )


def _create_video_gst_pipeline(media_path: Path, deinterlace: bool = False) -> tuple[Any, Any]:
    """Construct a Gst.Pipeline that safely links ONLY video/ pads and drops audio/ pads."""
    pipeline = Gst.Pipeline.new(None)
    src = Gst.ElementFactory.make("filesrc", None)
    src.set_property("location", str(media_path))
    dec = Gst.ElementFactory.make("decodebin", "dec")
    queue = Gst.ElementFactory.make("queue", None)
    queue.set_property("max-size-buffers", 4)
    vconv = Gst.ElementFactory.make("videoconvert", None)
    capsfilter = Gst.ElementFactory.make("capsfilter", None)
    capsfilter.set_property("caps", Gst.Caps.from_string("video/x-raw,format=RGBA"))
    vsink = Gst.ElementFactory.make("appsink", "vsink")
    vsink.set_property("emit-signals", False)
    vsink.set_property("max-buffers", 2)
    vsink.set_property("drop", True)
    vsink.set_property("sync", True)

    elements = [src, dec, queue, vconv]
    deint_el = None
    if deinterlace:
        deint_el = Gst.ElementFactory.make("deinterlace", None)
        if deint_el is not None:
            elements.append(deint_el)
    elements.extend([capsfilter, vsink])

    for el in elements:
        pipeline.add(el)

    src.link(dec)
    if deint_el is not None:
        queue.link(deint_el)
        deint_el.link(vconv)
    else:
        queue.link(vconv)
    vconv.link(capsfilter)
    capsfilter.link(vsink)

    def _on_pad_added(_decodebin, pad) -> None:
        caps = pad.get_current_caps() or pad.query_caps(None)
        if not caps or caps.get_size() == 0:
            return
        name = caps.get_structure(0).get_name()
        if name.startswith("video/"):
            sink_pad = queue.get_static_pad("sink")
            if sink_pad and not sink_pad.is_linked():
                pad.link(sink_pad)

    dec.connect("pad-added", _on_pad_added)
    return pipeline, vsink


def extract_video_thumbnail(media_path: Path) -> QImage | None:
    """Decode a single preview frame via ffmpeg so VideoCues render immediately on start/load."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or not media_path.exists():
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-ss",
                "0.2",
                "-i",
                str(media_path),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "-",
            ],
            capture_output=True,
            timeout=3.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            img = QImage.fromData(proc.stdout, "PNG")
            if not img.isNull():
                return img.convertToFormat(QImage.Format_RGBA8888)
    except (subprocess.SubprocessError, OSError):
        pass
    return None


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
    kind: str  # "video" | "image" | "text"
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
    vsink: Any = None
    active_fade: _VideoFade | None = None


class VideoStageManager:
    """Manages active VideoCue/ImageCue/TextCue layers, opacity fades, and stage output state."""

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
        self._vignette_cache: dict[str, tuple[str, QImage]] = {}
        self._test_card_cache: dict[str, tuple[str, QImage]] = {}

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

    def get_vignette_mask(self, surface: ProjectionSurface) -> QImage | None:
        v = surface.vignette or {}
        if not v.get("enabled"):
            return None
        sig = repr(sorted(v.items()))
        cached = self._vignette_cache.get(surface.id)
        if cached and cached[0] == sig:
            return cached[1]
        mask = render_vignette_mask(v)
        self._vignette_cache[surface.id] = (sig, mask)
        return mask

    def get_test_card(self, surface: ProjectionSurface) -> QImage:
        sig = f"{surface.name}|{surface.display_index}"
        cached = self._test_card_cache.get(surface.id)
        if cached and cached[0] == sig:
            return cached[1]
        card = generate_test_pattern_image(surface.name, surface.display_index)
        self._test_card_cache[surface.id] = (sig, card)
        return card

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
        thumb = extract_video_thumbnail(resolved) if (resolved and resolved.exists()) else None
        self.stop_cue(cue.id)

        pipeline = None
        vsink = None
        if GST_AVAILABLE and resolved and resolved.exists():
            try:
                pipeline, vsink = _create_video_gst_pipeline(resolved, deinterlace=cue.deinterlace)
                pipeline.set_state(Gst.State.PLAYING)
            except Exception:
                pipeline = None
                vsink = None

        with self._lock:
            self._panic_active = False
            self._master_opacity = 1.0
            self._layers[cue.id] = _ActiveVisualLayer(
                cue_id=cue.id,
                kind="video",
                surface_id=cue.surface_id,
                blend_mode=cue.blend_mode,
                base_opacity=cue.opacity,
                current_opacity=cue.opacity,
                started_ns=time.monotonic_ns(),
                audition=audition,
                image=thumb,
                cue_ref=cue,
                pipeline=pipeline,
                vsink=vsink,
            )
        return True

    def _pull_sample_to_qimage(self, sample: Any) -> QImage | None:
        if sample is None:
            return None
        buf = sample.get_buffer()
        caps = sample.get_caps()
        if not caps or caps.get_size() == 0:
            return None
        s = caps.get_structure(0)
        w = s.get_value("width")
        h = s.get_value("height")
        ok, map_info = buf.map(Gst.MapFlags.READ)
        if ok:
            try:
                return QImage(map_info.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
            finally:
                buf.unmap(map_info)
        return None

    def pause_cue(self, cue_id: str) -> None:
        pipeline = None
        with self._lock:
            layer = self._layers.get(cue_id)
            if layer and not layer.paused:
                layer.paused = True
                layer.paused_elapsed_ns = max(0, time.monotonic_ns() - layer.started_ns)
                pipeline = layer.pipeline
        if pipeline is not None and GST_AVAILABLE:
            pipeline.set_state(Gst.State.PAUSED)

    def resume_cue(self, cue_id: str) -> None:
        pipeline = None
        with self._lock:
            layer = self._layers.get(cue_id)
            if layer and layer.paused:
                layer.started_ns = time.monotonic_ns() - layer.paused_elapsed_ns
                layer.paused = False
                pipeline = layer.pipeline
        if pipeline is not None and GST_AVAILABLE:
            pipeline.set_state(Gst.State.PLAYING)

    def stop_cue(self, cue_id: str) -> None:
        with self._lock:
            layer = self._layers.pop(cue_id, None)
        # Teardown GStreamer outside self._lock to prevent streaming-thread deadlock/crash
        if layer and layer.pipeline is not None and GST_AVAILABLE:
            try:
                layer.pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass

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
        video_poll_targets: list[tuple[str, Any, Any]] = []
        eos_cues: list[str] = []

        with self._lock:
            if self._panic_active:
                elapsed = (now - self._panic_start_ns) / 1_000_000.0
                if elapsed >= self._panic_duration_ms:
                    hard = True
                else:
                    hard = False
                    self._master_opacity = max(0.0, 1.0 - smoothstep(elapsed / max(1, self._panic_duration_ms)))
            else:
                hard = False

            for cid, layer in list(self._layers.items()):
                if layer.paused:
                    continue
                if layer.kind == "video" and layer.pipeline is not None and GST_AVAILABLE:
                    video_poll_targets.append((cid, layer.pipeline, layer.vsink))

                pos_ms = (now - layer.started_ns) / 1_000_000.0
                if layer.active_fade is not None:
                    f = layer.active_fade
                    p = 1.0 if f.duration_ms <= 0 else min(1.0, ((now - f.start_ns) / 1_000_000.0) / f.duration_ms)
                    eased = smoothstep(p) if f.curve == FadeCurve.S_CURVE.value else p
                    layer.current_opacity = f.start_opacity + (f.target_opacity - f.start_opacity) * eased
                    if p >= 1.0:
                        layer.active_fade = None
                        if f.stop_when_done:
                            eos_cues.append(cid)
                            continue
                elif layer.kind in ("text", "image") and isinstance(layer.cue_ref, (TextCue, ImageCue)):
                    layer.current_opacity = interpolate_opacity(
                        layer.cue_ref.opacity_points, pos_ms, layer.base_opacity
                    )

        if hard:
            self.hard_blackout()
            return

        # Poll GStreamer frames and EOS/ERROR outside self._lock
        for cid, pipeline, vsink in video_poll_targets:
            if vsink is not None:
                sample = vsink.emit("try-pull-sample", 0)
                if sample is not None:
                    img = self._pull_sample_to_qimage(sample)
                    if img is not None:
                        with self._lock:
                            layer = self._layers.get(cid)
                            if layer:
                                layer.image = img
            bus = pipeline.get_bus()
            if bus is not None:
                msg = bus.pop_filtered(Gst.MessageType.EOS | Gst.MessageType.ERROR)
                if msg is not None:
                    eos_cues.append(cid)

        for cid in eos_cues:
            self.stop_cue(cid)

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


def _draw_image_warped_to_surface(
    painter: QPainter,
    rect: QRectF,
    surf: ProjectionSurface,
    img: QImage,
) -> None:
    """Draw img mapped cleanly onto surf's warped 2x2 or N x M control point grid."""
    grid = surf.control_points
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    if rows < 2 or cols < 2:
        return

    iw, ih = float(img.width()), float(img.height())
    for r in range(rows - 1):
        for c in range(cols - 1):
            p00, p01 = grid[r][c], grid[r][c + 1]
            p10, p11 = grid[r + 1][c], grid[r + 1][c + 1]

            src_poly = QPolygonF(
                [
                    QPointF(p00["u"] * iw, p00["v"] * ih),
                    QPointF(p01["u"] * iw, p01["v"] * ih),
                    QPointF(p11["u"] * iw, p11["v"] * ih),
                    QPointF(p10["u"] * iw, p10["v"] * ih),
                ]
            )
            dst_poly = QPolygonF(
                [
                    QPointF(rect.left() + p00["x"] * rect.width(), rect.top() + p00["y"] * rect.height()),
                    QPointF(rect.left() + p01["x"] * rect.width(), rect.top() + p01["y"] * rect.height()),
                    QPointF(rect.left() + p11["x"] * rect.width(), rect.top() + p11["y"] * rect.height()),
                    QPointF(rect.left() + p10["x"] * rect.width(), rect.top() + p10["y"] * rect.height()),
                ]
            )
            xform = QTransform()
            if QTransform.quadToQuad(src_poly, dst_poly, xform):
                painter.save()
                painter.setTransform(xform, True)
                painter.drawImage(
                    QRectF(
                        p00["u"] * iw,
                        p00["v"] * ih,
                        max(1.0, (p01["u"] - p00["u"]) * iw),
                        max(1.0, (p10["v"] - p00["v"]) * ih),
                    ),
                    img,
                    QRectF(
                        p00["u"] * iw,
                        p00["v"] * ih,
                        max(1.0, (p01["u"] - p00["u"]) * iw),
                        max(1.0, (p10["v"] - p00["v"]) * ih),
                    ),
                )
                painter.restore()


def paint_surfaces_onto_qpainter(
    painter: QPainter,
    rect: QRectF,
    show: Show | None,
    manager: VideoStageManager,
    include_audition: bool = False,
    target_display_index: int | None = None,
) -> None:
    """Render warped Video/Image/Text layers, Test Pattern image, and surface Vignettes."""
    painter.fillRect(rect, QColor("#000000"))
    if show is None:
        return

    surface_map = {s.id: s for s in show.surfaces}

    # Test pattern image underneath or over empty surfaces when enabled
    if manager.test_pattern:
        for surf in show.surfaces:
            if target_display_index is not None and surf.display_index != target_display_index:
                continue
            card = manager.get_test_card(surf)
            _draw_image_warped_to_surface(painter, rect, surf, card)

    for layer in manager.snapshot_layers(include_audition=include_audition):
        surf = surface_map.get(layer.surface_id)
        if surf is None:
            continue
        if target_display_index is not None and surf.display_index != target_display_index:
            continue
        op = manager.effective_opacity(layer)
        if op <= 0.001:
            continue
        painter.save()
        painter.setOpacity(op)
        if layer.blend_mode == "screen":
            painter.setCompositionMode(QPainter.CompositionMode_Screen)
        elif layer.blend_mode == "additive":
            painter.setCompositionMode(QPainter.CompositionMode_Plus)
        elif layer.blend_mode == "multiply":
            painter.setCompositionMode(QPainter.CompositionMode_Multiply)

        if layer.image is not None:
            _draw_image_warped_to_surface(painter, rect, surf, layer.image)
        else:
            xs = [pt["x"] for row in surf.control_points for pt in row]
            ys = [pt["y"] for row in surf.control_points for pt in row]
            target_rect = QRectF(
                rect.left() + min(xs) * rect.width(),
                rect.top() + min(ys) * rect.height(),
                max(10.0, (max(xs) - min(xs)) * rect.width()),
                max(10.0, (max(ys) - min(ys)) * rect.height()),
            )
            painter.fillRect(target_rect, QColor("#1E5631"))
            painter.setPen(QColor("#E6ECE8"))
            painter.drawText(target_rect, Qt.AlignCenter, f"VIDEO: {layer.cue_ref.name}")
        painter.restore()

    # Apply surface vignette masks over each surface
    for surf in show.surfaces:
        if target_display_index is not None and surf.display_index != target_display_index:
            continue
        mask = manager.get_vignette_mask(surf)
        if mask is not None:
            _draw_image_warped_to_surface(painter, rect, surf, mask)


class StageOutputWindow(QOpenGLWidget):
    """Stage Output OpenGL window (Fullscreen on projector or floating Windowed on 1-display setups)."""

    def __init__(
        self,
        show: Show,
        manager: VideoStageManager,
        display_index: int = 0,
        fullscreen: bool = True,
    ) -> None:
        flags = (
            (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            if fullscreen
            else Qt.Window
        )
        super().__init__(None, flags)
        self._show = show
        self._manager = manager
        self._display_index = display_index
        self._fullscreen = fullscreen
        self.setWindowTitle("ShowCue Stage Output (Press Ctrl+O or F11 to hide)")
        self.position_on_display(display_index, fullscreen=fullscreen)

    @property
    def display_index(self) -> int:
        return self._display_index

    def position_on_display(self, display_index: int, fullscreen: bool | None = None) -> None:
        if fullscreen is not None:
            self._fullscreen = fullscreen
        screens = QGuiApplication.screens()
        if screens:
            self._display_index = max(0, min(int(display_index), len(screens) - 1))
            target_screen = screens[self._display_index]
        else:
            self._display_index = 0
            target_screen = None

        flags = (
            (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            if self._fullscreen
            else Qt.Window
        )
        if self.windowFlags() != flags:
            was_visible = self.isVisible()
            self.setWindowFlags(flags)
            if was_visible:
                self.show()

        if target_screen is not None:
            geom = target_screen.geometry()
            if self.windowHandle() is not None:
                self.windowHandle().setScreen(target_screen)
            if self._fullscreen:
                self.setGeometry(geom)
            else:
                w = min(800, max(480, geom.width() // 2))
                h = int(w * 9 / 16)
                self.setGeometry(geom.right() - w - 24, geom.top() + 48, w, h)

    def set_show(self, show: Show) -> None:
        self._show = show

    def paintGL(self) -> None:
        """Render warped surfaces inside QOpenGLWidget's active GL framebuffer."""
        painter = QPainter(self)
        paint_surfaces_onto_qpainter(
            painter,
            QRectF(self.rect()),
            self._show,
            self._manager,
            include_audition=False,
            target_display_index=None,
        )
        painter.end()


class StagePreviewWidget(QWidget):
    """Operator thumbnail preview reusing VideoStageManager state (zero extra decode)."""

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
