"""Deterministic checks for OMR `omr-2d-layers` reusable toolkit (`omr_2d_kit.py`).

Run: python3 -m unittest discover -s tests -p 'test_2d_layers_kit.py' -v
Requires Pillow, numpy, scipy, and ffmpeg/ffprobe for MP4 faststart check.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT_DIR = REPO_ROOT / ".opencode" / "skills" / "omr-2d-layers" / "scripts"
sys.path.insert(0, str(KIT_DIR))

import omr_2d_kit as kit  # noqa: E402


class TestOmr2DLayersKit(unittest.TestCase):
    def test_chroma_key_excess_clears_interior_closed_loops(self):
        # White ring with a CLOSED pure-green interior hole (simulating bicycle spokes / between legs)
        img = Image.new("RGB", (80, 80), (0, 255, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([10, 10, 70, 70], fill=(245, 240, 230), outline=(90, 84, 78), width=3)
        d.ellipse([28, 28, 52, 52], fill=(0, 255, 0))

        keyed = kit.chroma_key_excess(img, mode="green")
        arr = np.array(keyed)
        # Exterior corner transparent
        self.assertEqual(arr[0, 0, 3], 0)
        # Interior closed hole ALSO transparent (boundary flood-fill would fail here!)
        self.assertEqual(arr[40, 40, 3], 0)
        # Solid ring opaque
        self.assertEqual(arr[18, 40, 3], 255)

        # Magenta mode for green foliage/frogs
        m_img = Image.new("RGB", (64, 64), (255, 0, 255))
        dm = ImageDraw.Draw(m_img)
        dm.rectangle([16, 16, 48, 48], fill=(120, 145, 95))
        m_keyed = np.array(kit.chroma_key_excess(m_img, mode="magenta"))
        self.assertEqual(m_keyed[0, 0, 3], 0)
        self.assertEqual(m_keyed[32, 32, 3], 255)

    def test_slice_sprite_sheet_and_anatomical_width(self):
        with tempfile.TemporaryDirectory(prefix="omr-2d-slice-") as tmp:
            sheet = Image.new("RGB", (200, 200), (255, 0, 255))
            d = ImageDraw.Draw(sheet)
            # 2x2 grid with equal-width heads (40 px) and varying heights
            d.rectangle([30, 30, 69, 85], fill=(110, 130, 80))
            d.rectangle([130, 20, 169, 85], fill=(110, 130, 80))
            d.rectangle([30, 140, 69, 185], fill=(110, 130, 80))
            d.rectangle([130, 115, 169, 185], fill=(110, 130, 80))
            sheet_p = Path(tmp) / "sheet.png"
            sheet.save(sheet_p)

            frames = kit.slice_sprite_sheet(sheet_p, cols=2, rows=2, mode="magenta", out_dir=Path(tmp) / "out", prefix="frog")
            self.assertEqual(len(frames), 4)
            sizes = {f.size for f in frames}
            self.assertEqual(len(sizes), 1)
            widths = [kit.measure_anatomical_width(f, band_y_ratio=0.25) for f in frames]
            self.assertTrue(all(abs(w - 40) <= 2 for w in widths), f"unexpected widths: {widths}")

    def test_seamless_eddy_field_and_rigid_armor_wind(self):
        eddy = kit.build_seamless_eddy_field(256, 64, seed=303, sigma_x=24.0, sigma_y=18.0)
        # Cyclic wrap across x=0 and x=width-1 must have no sharp discontinuity!
        seam_diff = float(np.mean(np.abs(eddy[:, 0] - eddy[:, -1])))
        interior_diff = float(np.mean(np.abs(eddy[:, 128] - eddy[:, 127])))
        self.assertLess(seam_diff, interior_diff * 2.5 + 0.01)

        # Horizontal warp with 0px rigid armor on lower half must leave armored pixels bit-exact!
        arr = np.zeros((64, 64, 4), dtype=np.uint8)
        arr[:, :, 3] = 255
        arr[:, 20:44, 0] = 200
        dx = np.zeros((64, 64), dtype=np.float32)
        dx[:32, :] = 4.0  # upper crown bends; lower trunk/architecture locked at 0px
        warped = kit.warp_horizontal_only(arr, dx)
        np.testing.assert_array_equal(warped[32:, :, :], arr[32:, :, :])
        self.assertFalse(np.array_equal(warped[:32, :, :], arr[:32, :, :]))

    def test_cantilever_plant_root_remains_anchored(self):
        arr = np.zeros((60, 40, 4), dtype=np.uint8)
        arr[5:, 18:22, :] = [100, 125, 80, 255]
        bent = np.array(kit.bend_standalone_plant(arr, shift_px=6.0, power=1.75))
        # Bottom root row has zero shift relative to center; top tip shifted right
        root_x = float(np.mean(np.where(bent[-1, :, 3] > 128)[0]))
        tip_x = float(np.mean(np.where(bent[6, :, 3] > 128)[0]))
        self.assertGreater(tip_x - root_x, 4.0)

    def test_layer1_layer2_layer4_and_dof_primitives(self):
        matte = kit.build_textured_matte(64, seed=55)
        a = Image.new("RGBA", (40, 40), (200, 80, 60, 255))
        b = Image.new("RGBA", (40, 40), (60, 120, 180, 255))
        mid = kit.blend_luma_matte(a, b, 0.5, matte)
        self.assertEqual(mid.size, (40, 40))

        smeared = kit.directional_smear(a, vx=12.0, vy=-4.0, strength=0.3, copies=3)
        self.assertGreater(smeared.width, a.width)

        self.assertAlmostEqual(kit.posterize_time(0.27, 10.0), 0.2)
        sx, sy = kit.anticipation_overshoot(0.05)
        self.assertAlmostEqual(sx * sx * sy, 1.0, places=3)

        boil = kit.CharacterBoilEngine(max_size=128, n_states=4, seed=11)
        b_out = boil.apply(a, state_idx=1, amp_px=0.4)
        self.assertEqual(b_out.size, a.size)

        grain = kit.StaticPaperGrain(64, 64, opacity=0.024, seed=7)
        rgb = np.full((64, 64, 3), 230, dtype=np.uint8)
        g1, g2 = grain.apply(rgb), grain.apply(rgb)
        np.testing.assert_array_equal(g1, g2)  # strictly static 0 Hz!

        # Vertical DOF softens top while keeping bottom crisp
        bg = Image.new("RGBA", (128, 128), (120, 140, 100, 255))
        d = ImageDraw.Draw(bg)
        d.line([(0, 20), (127, 20)], fill=(255, 255, 255, 255), width=2)
        d.line([(0, 110), (127, 110)], fill=(255, 255, 255, 255), width=2)
        dof = np.array(kit.apply_vertical_dof(bg, strength=1.0, focus_y=80.0, fade_span=40.0))
        self.assertEqual(dof[110, 64, 0], 255)  # bottom stays sharp
        self.assertLess(dof[20, 64, 0], 245)   # top blurred

    def test_parallax_25d_depth_speeds_haze_and_rack_focus(self):
        # Overscan opaque background (160x100 for 128x72 output) + distinct mid & fg dots
        bg = Image.new("RGBA", (160, 100), (80, 110, 70, 255))
        ImageDraw.Draw(bg).rectangle([76, 46, 84, 54], fill=(220, 200, 140, 255))

        mid = Image.new("RGBA", (128, 72), (0, 0, 0, 0))
        ImageDraw.Draw(mid).rectangle([60, 32, 68, 40], fill=(200, 60, 50, 255))

        fg = Image.new("RGBA", (128, 72), (0, 0, 0, 0))
        ImageDraw.Draw(fg).rectangle([60, 14, 68, 22], fill=(40, 90, 210, 255))

        layers = [
            kit.ParallaxLayer(bg, depth=0.5, haze_alpha=0.25, haze_rgb=(240, 240, 240)),
            kit.ParallaxLayer(mid, depth=1.0),
            kit.ParallaxLayer(fg, depth=1.5),
        ]

        # Pan right by +10px -> fg shifts left by -15px, mid by -10px, bg by -5px!
        comp = np.array(
            kit.composite_parallax_25d(
                layers,
                out_size=(128, 72),
                cam_pan_x=10.0,
                cam_zoom=1.0,
                focus_depth=1.0,
                dof_strength=2.4,
            )
        )
        # Overscan background keeps full opacity across entire frame
        self.assertEqual(int(comp[..., 3].min()), 255)
        # Atmospheric haze lightened far bg green/blue toward 240
        self.assertGreater(int(comp[65, 5, 0]), 110)

        # Measure horizontal centroids of red mid dot (y=36) and blue fg dot (y=18)
        mid_xs = np.where((comp[36, :, 0] > 170) & (comp[36, :, 2] < 90))[0]
        fg_xs = np.where((comp[18, :, 2] > 130) & (comp[18, :, 0] < 130))[0]
        self.assertGreater(len(mid_xs), 0)
        self.assertGreater(len(fg_xs), 0)
        mid_cx = float(np.mean(mid_xs))
        fg_cx = float(np.mean(fg_xs))
        # Center started at x=64; mid moved ~ -10px (-> ~54), fg moved ~ -15px (-> ~49)
        self.assertAlmostEqual(mid_cx, 54.0, delta=1.5)
        self.assertAlmostEqual(fg_cx, 49.0, delta=1.8)
        self.assertLess(fg_cx, mid_cx - 3.0)

        # Rack-focus check: mid (depth=1.0 == focus_depth) keeps crisp left edge (x=mid_cx-6 is clean bg),
        # bg yellow dot shifted only -5px to x~59 (so x=mid_cx+6 hits the shifted bg dot!),
        # and fg (|1.5-1.0|*2.4 = 1.2px blur) produces soft optical bokeh extending outside its original 9px edge!
        self.assertEqual(int(comp[36, int(round(mid_cx)), 0]), 200)
        self.assertLess(int(comp[36, int(round(mid_cx)) - 6, 0]), 135)
        self.assertGreater(int(comp[36, 59, 0]), 190)  # far bg dot at x=64-5=59!
        self.assertGreater(int(comp[18, int(round(fg_cx)) + 5, 2]), 130)

        # Subpixel 0.5px pan produces a smooth non-zero difference vs 0.0px
        c0 = np.array(kit.composite_parallax_25d([kit.ParallaxLayer(fg, depth=1.2)], (128, 72), cam_pan_x=0.0))
        c_sub = np.array(kit.composite_parallax_25d([kit.ParallaxLayer(fg, depth=1.2)], (128, 72), cam_pan_x=0.5))
        self.assertFalse(np.array_equal(c0, c_sub))

    def test_contact_sheet_and_faststart_mp4_roundtrip(self):
        if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
            self.skipTest("ffmpeg/ffprobe not installed")
        with tempfile.TemporaryDirectory(prefix="omr-2d-mp4-") as tmp:
            frames = [(f"f{i}", Image.new("RGBA", (160, 90), (243, 239, 228, 255))) for i in range(6)]
            sheet = kit.save_contact_sheet(frames, Path(tmp) / "preview.png", cols=3, thumb_size=(160, 90))
            with Image.open(sheet) as sh_im:
                self.assertEqual(sh_im.size, (480, 180))

            mp4 = Path(tmp) / "clip.mp4"
            cmd = kit.encode_mp4_cmd(mp4, width=160, height=90, fps=24, wav_path=None)
            self.assertIn("+faststart", cmd)
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                raw = np.full((90, 160, 3), 200, dtype=np.uint8).tobytes()
                for _ in range(12):
                    proc.stdin.write(raw)
                proc.stdin.close()
                stderr_out = proc.stderr.read().decode(errors="replace")
                self.assertEqual(proc.wait(), 0, stderr_out)
            # Verify moov atom precedes mdat (faststart) and clean decode!
            blob = mp4.read_bytes()
            self.assertLess(blob.index(b"moov"), blob.index(b"mdat"))
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(mp4), "-f", "null", "-"], check=True)


if __name__ == "__main__":
    unittest.main()
