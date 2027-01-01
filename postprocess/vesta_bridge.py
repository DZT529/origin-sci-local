#!/usr/bin/env python3
"""Lightweight bridge connecting origin-sci-local to local VESTA + scientific-ppt-illustration.

Tries VESTA CLI (via scientific-ppt-illustration/scripts/vesta_si.py) first; if VESTA is unavailable
or running in a headless session without an interactive OpenGL window, falls back cleanly to a
publication-grade 300 DPI pure-white 3D ball-and-stick crystal renderer (ASE + Matplotlib) using
the exact HfO2 semantic palette from styles/vesta_hfo2_profile.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from PIL import Image

LOCAL_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = LOCAL_ROOT / "styles" / "vesta_hfo2_profile.json"
_VB_DLL_HANDLES: list[Any] = []

if os.name == "nt":
    _py_root = Path(sys.executable).resolve().parent if sys.executable and Path(sys.executable).is_file() else None
    if _py_root is not None:
        _bins = [str(d) for d in (_py_root, _py_root / "Library" / "bin", _py_root / "Library" / "mingw-w64" / "bin", _py_root / "DLLs") if d.is_dir()]
        for _b in _bins:
            if hasattr(os, "add_dll_directory"):
                try:
                    _VB_DLL_HANDLES.append(os.add_dll_directory(_b))
                except Exception:
                    pass
        if _bins:
            os.environ["PATH"] = os.pathsep.join(_bins + [os.environ.get("PATH", "")])


def _det3(m) -> float:
    """BLAS-free analytic 3x3 determinant (immune to Windows Conda MKL/LAPACK delay-load 0xc06d007f)."""
    return float(
        m[0, 0] * (m[1, 1] * m[2, 2] - m[1, 2] * m[2, 1])
        - m[0, 1] * (m[1, 0] * m[2, 2] - m[1, 2] * m[2, 0])
        + m[0, 2] * (m[1, 0] * m[2, 1] - m[1, 1] * m[2, 0])
    )


def _inv3(m):
    """BLAS-free analytic 3x3 matrix inverse."""
    import numpy as np  # type: ignore
    d = _det3(m)
    if abs(d) < 1e-15:
        raise ValueError("Singular 3x3 unit-cell matrix")
    adj = np.array([
        [
            (m[1, 1] * m[2, 2] - m[1, 2] * m[2, 1]),
            -(m[0, 1] * m[2, 2] - m[0, 2] * m[2, 1]),
            (m[0, 1] * m[1, 2] - m[0, 2] * m[1, 1]),
        ],
        [
            -(m[1, 0] * m[2, 2] - m[1, 2] * m[2, 0]),
            (m[0, 0] * m[2, 2] - m[0, 2] * m[2, 0]),
            -(m[0, 0] * m[1, 2] - m[0, 2] * m[1, 0]),
        ],
        [
            (m[1, 0] * m[2, 1] - m[1, 1] * m[2, 0]),
            -(m[0, 0] * m[2, 1] - m[0, 1] * m[2, 0]),
            (m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0]),
        ],
    ], dtype=float)
    return adj / d


def _matmul3(a, b):
    """BLAS-free (..., 3) x (3, 3) matrix product via pure elementwise broadcasting."""
    import numpy as np  # type: ignore
    a_arr = np.asarray(a, dtype=float)
    b_arr = np.asarray(b, dtype=float)
    if a_arr.ndim == 1:
        return (a_arr[:, None] * b_arr).sum(axis=0)
    return (a_arr[:, :, None] * b_arr[None, :, :]).sum(axis=1)


def _norm3(v, axis=None):
    """BLAS-free Euclidean norm."""
    import numpy as np  # type: ignore
    sq = np.sum(np.square(v), axis=axis)
    return float(np.sqrt(sq)) if axis is None else np.sqrt(sq)


def load_profile() -> Dict[str, Any]:
    if PROFILE_PATH.is_file():
        return json.loads(PROFILE_PATH.read_text(encoding="utf-8-sig"))
    return {
        "vesta_exe": r"D:\qk\VESTA-win-x64\VESTA.exe",
        "ref_toolkit_dir": r"D:\ref_repos\scientific-ppt-illustration\scientific-ppt-illustration",
        "defaults": {
            "width_angstrom": 18,
            "scale": 3,
            "rotate_zx": [12, -76],
            "hide_axes": True,
            "element_colors": {"Hf": "#3B6EA5", "O": "#D94E4E"},
        },
    }


def _read_poscar_pure(path: Path):
    """Pure-NumPy POSCAR reader supporting both VASP 5 (element symbols) and VASP 4 (counts-only)."""
    import numpy as np  # type: ignore
    raw_lines = path.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
    if not raw_lines:
        raise ValueError(f"Empty POSCAR/CONTCAR file: {path}")
    # Line 0 is always the comment line (even when blank); preserve it so line indices never shift.
    lines = [raw_lines[0].strip()] + [ln.strip() for ln in raw_lines[1:] if ln.strip()]
    if len(lines) < 8:
        raise ValueError(f"Invalid POSCAR/CONTCAR file (too few lines): {path}")
    raw_scale = float(lines[1].split()[0])
    cell = np.array([[float(x) for x in lines[i].split()[:3]] for i in (2, 3, 4)], dtype=float)
    if raw_scale < 0:
        vol = abs(_det3(cell))
        eff_scale = (abs(raw_scale) / max(vol, 1e-12)) ** (1.0 / 3.0)
    else:
        eff_scale = raw_scale
    cell = cell * eff_scale
    tok5 = lines[5].split()
    if all(t.isdigit() for t in tok5):
        # VASP 4 format: line 5 has atom counts directly; infer element hints from comment line or default Hf/O
        counts = [int(x) for x in tok5]
        hdr_toks = [t for t in lines[0].split() if t.isalpha() and len(t) <= 3]
        if len(hdr_toks) == len(counts):
            els = hdr_toks
        else:
            defaults = ["Hf", "O", "Zr", "Si", "Ti", "N"]
            els = [defaults[i] if i < len(defaults) else f"El{i+1}" for i in range(len(counts))]
        idx = 6
    else:
        els = tok5
        counts = [int(x) for x in lines[6].split()]
        idx = 7
    if lines[idx].lower().startswith("s"):  # Selective dynamics
        idx += 1
    coord_mode = lines[idx].lower()
    idx += 1
    total = sum(counts)
    raw = np.array([[float(x) for x in lines[idx + k].split()[:3]] for k in range(total)], dtype=float)
    pos = _matmul3(raw, cell) if coord_mode.startswith("d") else (raw * eff_scale)
    syms = []
    for e, c in zip(els, counts):
        syms.extend([e] * c)
    return cell, pos, syms


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.strip().lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (71, 85, 105)


def _make_shaded_sphere(radius_px: int, base_rgb: tuple[int, int, int]) -> "Image.Image":
    """Generate a VESTA-style Phong-shaded RGBA sphere sprite with specular highlight."""
    import numpy as np  # type: ignore
    from PIL import Image  # type: ignore

    r = max(4, int(radius_px))
    sz = 2 * r + 3
    y, x = np.ogrid[-r - 1 : r + 2, -r - 1 : r + 2]
    nx = x.astype(np.float32) / float(r)
    ny = y.astype(np.float32) / float(r)
    d2 = nx * nx + ny * ny
    inside = d2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))

    # Key light from upper-left-front
    lx, ly, lz = -0.42, -0.45, 0.79
    diff = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    # Half-vector for Blinn-Phong specular highlight
    hx, hy, hz = lx, ly, lz + 1.0
    hn = float(np.sqrt(hx * hx + hy * hy + hz * hz))
    hx, hy, hz = hx / hn, hy / hn, hz / hn
    spec = np.power(np.clip(nx * hx + ny * hy + nz * hz, 0.0, 1.0), 26.0) * 0.55

    ambient = 0.28
    shade = ambient + 0.78 * diff
    # Dark rim outline for publication contrast
    rim = (d2 > 0.86) & inside

    rgba = np.zeros((sz, sz, 4), dtype=np.uint8)
    for c_idx, c_val in enumerate(base_rgb):
        col = np.clip(c_val * shade + 255.0 * spec, 0.0, 255.0)
        col = np.where(rim, col * 0.42, col)
        rgba[:, :, c_idx] = np.where(inside, col, 0).astype(np.uint8)

    # Smooth anti-aliased edge
    dist = np.sqrt(d2)
    alpha = np.clip((1.02 - dist) / 0.06, 0.0, 1.0) * 255.0
    rgba[:, :, 3] = alpha.astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _detect_oxygen_vacancy_site(cell, pos, syms):
    """Detect oxygen vacancy centroid in HfO2 supercell via PBC under-coordinated Hf atoms (CN < 7)."""
    import numpy as np  # type: ignore

    hf_idx = [i for i, s in enumerate(syms) if s == "Hf"]
    o_idx = [i for i, s in enumerate(syms) if s == "O"]
    if not hf_idx or not o_idx or len(o_idx) >= 2 * len(hf_idx):
        return None, []
    inv_cell = _inv3(cell)
    frac = _matmul3(pos, inv_cell)
    under = []
    for i in hf_idx:
        df = frac[o_idx] - frac[i]
        df -= np.round(df)
        dists = _norm3(_matmul3(df, cell), axis=1)
        if int(np.sum(dists <= 2.45)) < 7:
            under.append(i)
    if len(under) < 3 or len(under) > 6:
        return None, []
    ref = frac[under[0]]
    dfs = frac[under] - ref
    dfs -= np.round(dfs)
    vo_frac = (ref + dfs.mean(axis=0)) % 1.0
    vo_cart = _matmul3(vo_frac, cell)
    return vo_cart, under


def _make_vacancy_halo(radius_px: int) -> "Image.Image":
    """Translucent golden-amber glowing halo sphere with dashed ring for an oxygen vacancy site."""
    import numpy as np  # type: ignore
    from PIL import Image  # type: ignore

    r = max(10, int(radius_px))
    sz = 2 * r + 7
    y, x = np.ogrid[-r - 3 : r + 4, -r - 3 : r + 4]
    dist = np.sqrt(x * x + y * y) / float(r)
    angle = np.arctan2(y, x)

    rgba = np.zeros((sz, sz, 4), dtype=np.uint8)
    inside = dist <= 1.0
    # Warm golden-amber translucent fill
    glow = np.clip(1.0 - 0.55 * dist, 0.0, 1.0)
    rgba[:, :, 0] = np.where(inside, 245, 0).astype(np.uint8)
    rgba[:, :, 1] = np.where(inside, 166, 0).astype(np.uint8)
    rgba[:, :, 2] = np.where(inside, 35, 0).astype(np.uint8)
    fill_a = np.where(inside, glow * 145.0, 0.0)

    # Crisp dashed outer ring
    ring = (dist >= 0.84) & (dist <= 1.04)
    dash = (np.sin(angle * 10.0) >= 0.0)
    ring_dash = ring & dash
    rgba[:, :, 0] = np.where(ring_dash, 217, rgba[:, :, 0]).astype(np.uint8)
    rgba[:, :, 1] = np.where(ring_dash, 119, rgba[:, :, 1]).astype(np.uint8)
    rgba[:, :, 2] = np.where(ring_dash, 6, rgba[:, :, 2]).astype(np.uint8)
    alpha = np.where(ring_dash, 245.0, fill_a)
    rgba[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _render_ase_3d_fallback(
    structure_path: Path,
    out_png: Path,
    element_colors: Dict[str, str],
    title: str = "",
) -> Path:
    """Publication-grade 300 DPI pure-white 3D ball-and-stick crystal render (pure NumPy + Pillow, VESTA-style shading)."""
    import numpy as np  # type: ignore
    from PIL import Image, ImageDraw, ImageFont  # type: ignore

    cell, pos, syms = _read_poscar_pure(structure_path)
    vo_cart, vo_hf_neighbors = _detect_oxygen_vacancy_site(cell, pos, syms)

    # 2x supersampled canvas for crisp anti-aliased output (final 1680x1620 -> 300 DPI)
    W, H = 3360, 3240
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    # Rotation matrix (elev=18 deg, azim=34 deg)
    elev = np.deg2rad(18.0)
    azim = np.deg2rad(34.0)
    Rz = np.array([
        [np.cos(azim), -np.sin(azim), 0.0],
        [np.sin(azim),  np.cos(azim), 0.0],
        [0.0,           0.0,          1.0],
    ])
    Rx = np.array([
        [1.0, 0.0,          0.0],
        [0.0, np.cos(elev), -np.sin(elev)],
        [0.0, np.sin(elev),  np.cos(elev)],
    ])
    R = _matmul3(Rx, Rz)

    # Center on unit-cell midpoint
    a, b, c = cell[0], cell[1], cell[2]
    cell_center = 0.5 * (a + b + c)
    corners = np.array([
        np.zeros(3), a, b, c, a + b, a + c, b + c, a + b + c
    ])
    corners_rot = _matmul3(corners - cell_center, R.T)
    pos_rot = _matmul3(pos - cell_center, R.T)
    vo_rot = _matmul3(vo_cart - cell_center, R.T) if vo_cart is not None else None

    all_xy = np.vstack([corners_rot[:, :2], pos_rot[:, :2]])
    span_x = float(np.ptp(all_xy[:, 0]))
    span_y = float(np.ptp(all_xy[:, 1]))
    span = max(span_x, span_y, 1.0)
    scale = (min(W, H - 280) * 0.80) / span
    cx, cy = W * 0.5, (H - 180) * 0.5

    def proj(pt3: np.ndarray) -> tuple[float, float, float]:
        return (cx + float(pt3[0]) * scale, cy - float(pt3[1]) * scale, float(pt3[2]))

    def draw_dashed_line(x0, y0, x1, y1, fill, width, seg_len=28.0):
        dist = float(np.hypot(x1 - x0, y1 - y0))
        steps = max(4, int(dist / seg_len))
        for s in range(0, steps, 2):
            t0 = s / steps
            t1 = min(1.0, (s + 1) / steps)
            draw.line(
                [(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                 (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)],
                fill=fill,
                width=width,
            )

    # Draw dashed unit-cell wireframe
    edges = [
        (0, 1), (0, 2), (0, 3),
        (1, 4), (1, 5), (2, 4), (2, 6),
        (3, 5), (3, 6), (4, 7), (5, 7), (6, 7),
    ]
    for i, j in edges:
        x0, y0, _ = proj(corners_rot[i])
        x1, y1, _ = proj(corners_rot[j])
        draw_dashed_line(x0, y0, x1, y1, fill=(148, 163, 184, 195), width=4, seg_len=28.0)

    # Collect depth-sorted drawables: bonds + atoms + vacancy halo
    drawables: list[tuple[float, str, Any]] = []
    n_atoms = len(syms)
    for i in range(n_atoms):
        for j in range(i + 1, n_atoms):
            if syms[i] != syms[j]:
                d = _norm3(pos[j] - pos[i])
                if d <= 2.38:
                    p0 = proj(pos_rot[i])
                    p1 = proj(pos_rot[j])
                    z_mid = 0.5 * (p0[2] + p1[2]) - 0.15
                    drawables.append((z_mid, "bond", (p0, p1)))

    # Dashed amber coordination lines from Vo site to its 4 nearest Hf atoms (if non-wrapped)
    vo_proj = None
    if vo_rot is not None:
        vo_proj = proj(vo_rot)
        for nb_i in vo_hf_neighbors:
            if _norm3(pos[nb_i] - vo_cart) <= 2.85:
                p_nb = proj(pos_rot[nb_i])
                z_mid = 0.5 * (vo_proj[2] + p_nb[2]) - 0.10
                drawables.append((z_mid, "vo_bond", (vo_proj, p_nb)))
        drawables.append((vo_proj[2] + 0.05, "vacancy", vo_proj))

    # Pre-render shaded sphere sprites
    radii_px = {"Hf": int(max(24, round(0.46 * scale))), "O": int(max(16, round(0.31 * scale)))}
    sprites = {}
    counts: Dict[str, int] = {}
    for s in syms:
        counts[s] = counts.get(s, 0) + 1
    for el in counts:
        rgb = _hex_to_rgb(element_colors.get(el, "#475569"))
        sprites[el] = _make_shaded_sphere(radii_px.get(el, 22), rgb)
    vo_sprite = _make_vacancy_halo(int(max(34, round(0.56 * scale)))) if vo_rot is not None else None

    for i in range(n_atoms):
        p = proj(pos_rot[i])
        drawables.append((p[2], "atom", (p, syms[i])))

    # Painter's algorithm: back (low z) to front (high z)
    drawables.sort(key=lambda item: item[0])
    for _z, kind, payload in drawables:
        if kind == "bond":
            p0, p1 = payload
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(160, 174, 192, 230), width=11)
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(226, 232, 240, 210), width=4)
        elif kind == "vo_bond":
            p0, p1 = payload
            draw_dashed_line(p0[0], p0[1], p1[0], p1[1], fill=(217, 119, 6, 235), width=9, seg_len=24.0)
        elif kind == "vacancy" and vo_sprite is not None:
            sw, sh = vo_sprite.size
            img.alpha_composite(vo_sprite, (int(round(payload[0] - sw / 2)), int(round(payload[1] - sh / 2))))
        else:
            p, el = payload
            sp = sprites[el]
            sw, sh = sp.size
            img.alpha_composite(sp, (int(round(p[0] - sw / 2)), int(round(p[1] - sh / 2))))

    # Load Arial bold / bold-italic fonts
    font_bold = None
    font_bi = None
    for fp in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if Path(fp).is_file():
            font_bold = ImageFont.truetype(fp, 72)
            font_small = ImageFont.truetype(fp, 54)
            font_sub = ImageFont.truetype(fp, 44)
            break
    for fp in (r"C:\Windows\Fonts\arialbi.ttf", r"C:\Windows\Fonts\ariali.ttf"):
        if Path(fp).is_file():
            font_bi = ImageFont.truetype(fp, 72)
            break
    if font_bold is None:
        font_bold = ImageFont.load_default()
        font_small = font_bold
        font_sub = font_bold
    if font_bi is None:
        font_bi = font_bold

    def _measure_vo_glyph(suffix: str = "") -> tuple[int, int, int, int]:
        w_v = draw.textbbox((0, 0), "V", font=font_bi)[2]
        w_o = draw.textbbox((0, 0), "O", font=font_sub)[2]
        w_sup = draw.textbbox((0, 0), "2+", font=font_sub)[2]
        w_suf = draw.textbbox((0, 0), suffix, font=font_bold)[2] if suffix else 0
        core = w_v + max(w_o, w_sup) + 6
        return core + w_suf, w_v, w_o, w_sup

    def _draw_vo_glyph(x0: float, y0: float, fill_rgba: tuple[int, int, int, int], suffix: str = "") -> None:
        _tot, w_v, w_o, w_sup = _measure_vo_glyph(suffix)
        draw.text((x0, y0), "V", fill=fill_rgba, font=font_bi)
        draw.text((x0 + w_v - 2, y0 + 36), "O", fill=fill_rgba, font=font_sub)
        draw.text((x0 + w_v + 2, y0 - 8), "2+", fill=fill_rgba, font=font_sub)
        if suffix:
            draw.text((x0 + w_v + max(w_o, w_sup) + 6, y0), suffix, fill=fill_rgba, font=font_bold)

    # Callout pointer for Vo2+ site (tight pill fitted to exact glyph width)
    if vo_proj is not None:
        vx, vy = vo_proj[0], vo_proj[1]
        vo_w, _, _, _ = _measure_vo_glyph("")
        pad_x = 24
        pill_w = vo_w + 2 * pad_x
        pill_h = 104
        tx = max(210.0, vx - 540.0)
        ty = max(200.0, vy - 450.0)
        draw.line([(vx - 44, vy - 44), (tx + pill_w - 22, ty + pill_h - 14)], fill=(180, 83, 9, 240), width=7)
        draw.rounded_rectangle(
            [tx, ty, tx + pill_w, ty + pill_h],
            radius=20,
            fill=(255, 251, 235, 240),
            outline=(217, 119, 6, 235),
            width=5,
        )
        _draw_vo_glyph(tx + pad_x, ty + 14, (180, 83, 9, 255))

    # Crystallographic orientation triad (a, b, c) in bottom-left corner
    ox, oy = 290.0, H - 410.0
    triad_len = 165.0
    axes_spec = [
        ("a", a / max(_norm3(a), 1e-6), (220, 38, 38, 255)),
        ("b", b / max(_norm3(b), 1e-6), (22, 163, 74, 255)),
        ("c", c / max(_norm3(c), 1e-6), (37, 99, 235, 255)),
    ]
    for ax_name, vec, col in axes_spec:
        vr = _matmul3(vec, R.T)
        ex, ey = ox + float(vr[0]) * triad_len, oy - float(vr[1]) * triad_len
        draw.line([(ox, oy), (ex, ey)], fill=col, width=9)
        draw.ellipse([ex - 11, ey - 11, ex + 11, ey + 11], fill=col)
        lx = ex + (24 if ex >= ox else -46)
        ly = ey + (-36 if ey <= oy else 10)
        draw.text((lx, ly), ax_name, fill=col, font=font_small)

    # Frameless Arial bold legend at bottom center (with true italic V + sub O + sup 2+)
    legend_els = [el for el in ("Hf", "O") if el in counts] + [el for el in counts if el not in ("Hf", "O")]
    items = [(el, f"{el} ({counts[el]})") for el in legend_els]
    if vo_rot is not None:
        items.append(("Vo", " (1)"))

    item_widths = []
    for el, txt in items:
        if el == "Vo":
            tw, _, _, _ = _measure_vo_glyph(txt)
            item_widths.append(88 + tw)
        else:
            bbox = draw.textbbox((0, 0), txt, font=font_bold)
            item_widths.append(88 + (bbox[2] - bbox[0]))
    gap = 115
    total_w = sum(item_widths) + gap * max(0, len(items) - 1)
    x_cur = (W - total_w) * 0.5
    y_leg = H - 150
    for (el, txt), iw in zip(items, item_widths):
        if el == "Vo":
            mini = _make_vacancy_halo(30)
            img.alpha_composite(mini, (int(round(x_cur)), int(round(y_leg - mini.size[1] / 2))))
            _draw_vo_glyph(x_cur + 84, y_leg - 38, (15, 23, 42, 255), suffix=txt)
        else:
            mini = _make_shaded_sphere(30, _hex_to_rgb(element_colors.get(el, "#475569")))
            img.alpha_composite(mini, (int(round(x_cur)), int(round(y_leg - mini.size[1] / 2))))
            draw.text((x_cur + 84, y_leg - 38), txt, fill=(15, 23, 42, 255), font=font_bold)
        x_cur += iw + gap

    # Downsample 2x with Lanczos for crisp 300 DPI publication quality
    final_img = img.convert("RGB").resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_png = out_png.with_name(f"{out_png.stem}.tmp{out_png.suffix}")
    try:
        final_img.save(str(tmp_png), format="PNG", dpi=(300, 300))
        os.replace(str(tmp_png), str(out_png))
    finally:
        tmp_png.unlink(missing_ok=True)
    return out_png


def render_structure_png(
    structure_path: Path,
    out_dir: Path,
    label: str = "Structure",
    width_angstrom: Optional[float] = None,
    scale: Optional[int] = None,
    rotate_zx: Optional[list[float]] = None,
    allow_fallback: bool = True,
) -> Dict[str, Any]:
    """Render a POSCAR/CONTCAR/.vasp/.cif into a pure-white publication PNG."""
    if not Path(structure_path).is_file():
        return {
            "status": "error",
            "error_code": "STRUCTURE_NOT_FOUND",
            "message": f"Structure file not found: {structure_path}",
            "path": str(structure_path),
        }
    prof = load_profile()
    vesta_exe = Path(prof["vesta_exe"])
    toolkit = Path(prof["ref_toolkit_dir"])
    vesta_si = toolkit / "scripts" / "vesta_si.py"
    defs = prof.get("defaults") or {}
    el_colors = defs.get("element_colors", {"Hf": "#3B6EA5", "O": "#D94E4E"})

    out_dir.mkdir(parents=True, exist_ok=True)
    canonical_png = out_dir / f"{structure_path.stem}_crystal3d.png"
    src_dir = out_dir / "_vesta_src"
    src_dir.mkdir(parents=True, exist_ok=True)

    if structure_path.suffix.lower() == ".cif":
        try:
            from ase.io import read as ase_read, write as ase_write  # type: ignore
        except ImportError:
            return {
                "status": "error",
                "error_code": "CIF_REQUIRES_ASE",
                "message": "Reading .cif requires 'ase' package; convert to POSCAR/.vasp (pure NumPy supported) or `pip install ase`.",
                "path": str(structure_path),
            }
        atoms = ase_read(str(structure_path))
        vasp_name = structure_path.stem + ".vasp"
        ase_write(str(src_dir / vasp_name), atoms, format="vasp", direct=True, sort=True)
    else:
        vasp_name = structure_path.name
        if structure_path.resolve() != (src_dir / vasp_name).resolve():
            shutil.copy2(structure_path, src_dir / vasp_name)

    # Attempt VESTA first when installed
    vesta_err = ""
    if vesta_exe.is_file() and vesta_si.is_file():
        job = {
            "vesta": str(vesta_exe),
            "source": str(src_dir),
            "width_angstrom": width_angstrom if width_angstrom is not None else defs.get("width_angstrom", 18),
            "scale": scale if scale is not None else defs.get("scale", 3),
            "rotate_zx": rotate_zx if rotate_zx is not None else defs.get("rotate_zx", [12, -76]),
            "hide_axes": bool(defs.get("hide_axes", True)),
            "element_colors": el_colors,
            "columns": 1,
            "pages": [{"figure": "F1", "caption": label, "panels": [{"file": vasp_name, "label": label}]}],
        }
        job_path = out_dir / "vesta_job.json"
        job_path.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
        render_dir = out_dir / "vesta_out"
        try:
            proc = subprocess.run(
                [sys.executable, "-B", str(vesta_si), str(job_path), str(render_dir), "--renderer", "direct", "--width-px", "1800"],
                capture_output=True, text=True, timeout=60,
            )
            pngs = sorted(render_dir.rglob("*.png"))
            model_pngs = [p for p in pngs if "page" not in p.stem.lower() and p.stat().st_size > 1000]
            vesta_files = sorted(render_dir.rglob("*.vesta"))
            if proc.returncode == 0 and model_pngs:
                tmp_out = canonical_png.with_name(f"{canonical_png.stem}.tmp{canonical_png.suffix}")
                try:
                    shutil.copy2(model_pngs[0], tmp_out)
                    os.replace(str(tmp_out), str(canonical_png))
                finally:
                    tmp_out.unlink(missing_ok=True)
                return {
                    "status": "ok",
                    "renderer": "vesta_cli",
                    "model_png": str(canonical_png),
                    "vesta_project": str(vesta_files[0]) if vesta_files else "",
                }
            vesta_err = (proc.stderr or proc.stdout or f"rc={proc.returncode}")[-300:]
        except Exception as exc:
            vesta_err = str(exc)

    if allow_fallback:
        _render_ase_3d_fallback(src_dir / vasp_name, canonical_png, el_colors, title=label)
        return {
            "status": "ok",
            "renderer": "ase_matplotlib_3d_fallback",
            "vesta_note": f"VESTA headless unavailable ({vesta_err.strip()}); used 300 DPI pure-white ASE 3D renderer",
            "model_png": str(canonical_png),
            "vasp_source": str(src_dir / vasp_name),
        }
    return {"status": "error", "error": vesta_err}


def audit_pptx_file(pptx_path: Path) -> Dict[str, Any]:
    """Run scientific-ppt-illustration's audit_pptx.py on a generated PPTX."""
    prof = load_profile()
    audit_py = Path(prof["ref_toolkit_dir"]) / "scripts" / "audit_pptx.py"
    if not audit_py.is_file():
        return {"status": "skipped", "reason": "audit_pptx.py not found"}
    proc = subprocess.run([sys.executable, "-s", "-B", str(audit_py), str(pptx_path)], capture_output=True, text=True, timeout=45)
    out_txt = (proc.stdout or "").strip()
    try:
        parsed = json.loads(out_txt)
    except Exception:
        parsed = {"raw_stdout": out_txt[-800:], "raw_stderr": (proc.stderr or "")[-400:]}
    return {"status": "ok" if proc.returncode == 0 else "warn", "returncode": proc.returncode, "audit": parsed}


def main() -> int:
    parser = argparse.ArgumentParser(description="Bridge local VESTA + audit_pptx for origin-sci-local.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ren = sub.add_parser("render-vesta")
    p_ren.add_argument("structure", type=Path)
    p_ren.add_argument("out_dir", type=Path)
    p_ren.add_argument("--label", default="m-HfO2 (2x2x2, 1 Vo2+)")
    p_ren.add_argument("--width-angstrom", type=float, default=None)
    p_ren.add_argument("--scale", type=int, default=None)

    p_aud = sub.add_parser("audit-pptx")
    p_aud.add_argument("pptx", type=Path)

    args = parser.parse_args()
    if args.cmd == "render-vesta":
        res = render_structure_png(args.structure, args.out_dir, label=args.label, width_angstrom=args.width_angstrom, scale=args.scale)
    else:
        res = audit_pptx_file(args.pptx)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
