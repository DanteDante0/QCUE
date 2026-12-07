"""Tests for 3x3 projective homography, N x M mesh subdivision, TextCue rasterization, and VideoStageManager."""

import os
import unittest

import numpy as np

from core.show_model import ProjectionSurface, Show, TextCue, default_control_points
from media.video_gl import (
    VideoStageManager,
    build_mesh_geometry,
    build_video_gst_pipeline,
    compute_homography_matrix,
    interpolate_opacity,
    project_point,
    rasterize_text_cue,
    subdivide_grid_axis,
)


class VideoAndTextTests(unittest.TestCase):
    def test_subdivide_grid_preserves_corners(self) -> None:
        base = default_control_points(2, 2)
        base[0][0]["x"] = 0.1
        base[1][1]["x"] = 0.9
        sub = subdivide_grid_axis(base, 4, 4)
        self.assertEqual(len(sub), 4)
        self.assertEqual(len(sub[0]), 4)
        self.assertAlmostEqual(sub[0][0]["x"], 0.1)
        self.assertAlmostEqual(sub[3][3]["x"], 0.9)

    def test_3x3_projective_homography_keystone(self) -> None:
        src = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
        dst = [(0.1, 0.05), (0.85, 0.15), (0.0, 1.0), (1.0, 0.95)]
        H = compute_homography_matrix(src, dst)
        for (u, v), (tx, ty) in zip(src, dst):
            px, py, q = project_point(H, u, v)
            self.assertAlmostEqual(px, tx, places=5)
            self.assertAlmostEqual(py, ty, places=5)
            self.assertGreater(q, 0.0)

        surf = ProjectionSurface(
            control_points=[
                [{"x": 0.1, "y": 0.05, "u": 0.0, "v": 0.0}, {"x": 0.85, "y": 0.15, "u": 1.0, "v": 0.0}],
                [{"x": 0.0, "y": 1.0, "u": 0.0, "v": 1.0}, {"x": 1.0, "y": 0.95, "u": 1.0, "v": 1.0}],
            ]
        )
        verts, indices = build_mesh_geometry(surf)
        self.assertEqual(verts.shape, (4, 5))
        self.assertEqual(list(indices), [0, 2, 1, 1, 2, 3])
        # Verify non-unit projective q component exists for trapezoidal warp
        self.assertFalse(np.allclose(verts[:, 4], 1.0))

    def test_text_cue_rasterization_and_fade(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        _app = QApplication.instance() or QApplication([])
        cue = TextCue(number="1.2", text_content="{show_name} - Cue {cue_number}")
        img = rasterize_text_cue(cue, show_name="The Tempest", width=640, height=360)
        self.assertEqual(img.width(), 640)
        self.assertEqual(img.height(), 360)

        self.assertAlmostEqual(interpolate_opacity(cue.opacity_points, 500.0, 1.0), 0.5, places=2)

        mgr = VideoStageManager(Show(show_name="The Tempest"))
        mgr.start_text_cue(cue)
        self.assertEqual(len(mgr.snapshot_layers()), 1)
        self.assertTrue(mgr.start_fade(cue.id, target_opacity=0.0, duration_ms=100, stop_when_done=True))
        layer = mgr._layers[cue.id]
        layer.active_fade.start_ns -= 200_000_000
        mgr.tick()
        self.assertEqual(len(mgr.snapshot_layers()), 0)

        p_str = build_video_gst_pipeline("/tmp/movie.mp4")
        self.assertIn("decodebin name=dec ! video/x-raw ! queue", p_str)
        self.assertIn("emit-signals=false", p_str)


if __name__ == "__main__":
    unittest.main()
