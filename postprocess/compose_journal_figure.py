#!/usr/bin/env python3
"""Nature / Science 183mm (or 89mm) multi-panel journal composite figure builder.

Supports 9 publication layouts distilled from Nature, Science, Nature Materials,
Nature Communications, and Science Advances:
- Regular grids: `1x2`, `1x3`, `2x2`, `2x3`, `3x2`
- Asymmetric hero/mosaic layouts:
  * `hero_left_1x2`: Left wide hero (a, 56% width) + Right 2 stacked (b, c) — Nature Materials Fig. 2 style
  * `hero_top_1x2`: Top full-width hero (a) + Bottom 2 equal (b, c)
  * `hero_top_1x3`: Top full-width hero (a) + Bottom 3 equal (b, c, d) — Science Advances Fig. 3 style
  * `mosaic_2plus3`: Top 2 equal (a, b) + Bottom 3 equal (c, d, e) — Nature 5-panel style

Features:
- Pure white zero-grid background, physical 183mm (double-col) or 89mm (single-col) PNG + PDF
- Flush-left bold panel tags: `nature` (`a b c d`), `science` (`A B C D`), or `paren` (`(a) (b)`)
- Exact black plot-box detection so every panel in a row aligns its top AND bottom axis spines (0 px drift)
- Uniform scale across equal-slot rows so visual font sizes match across heterogeneous panels
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load_arial_bold(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\ARIALBD.TTF",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
    ]
    for c in candidates:
        if Path(c).is_file():
            try:
                return ImageFont.truetype(c, size=max(10, int(size_px)))
            except Exception:
                pass
    return ImageFont.load_default()


def _strip_page_border_rim(rgb: Image.Image, white_thresh: int = 248) -> Image.Image:
    """Remove thin 1-2 px Origin page-export border lines along any perimeter side so subpanels sit seamlessly on pure white."""
    arr = np.asarray(rgb)
    h, w, _ = arr.shape
    if h < 48 or w < 48:
        return rgb
    cleaned = arr.copy()
    changed = False
    rim_th = max(white_thresh, 253)
    # If inner moat (3..8 px) is >=96% pure white while outer 0..2 px rim contains uniform border ink, whiten that 2-px rim
    if (np.min(arr[3:8, 6 : w - 6], axis=2) >= white_thresh).mean() >= 0.96 and np.any(arr[0:2, :] < rim_th):
        cleaned[0:2, :] = 255
        changed = True
    if (np.min(arr[h - 8 : h - 3, 6 : w - 6], axis=2) >= white_thresh).mean() >= 0.96 and np.any(arr[h - 2 : h, :] < rim_th):
        cleaned[h - 2 : h, :] = 255
        changed = True
    if (np.min(arr[6 : h - 6, 3:8], axis=2) >= white_thresh).mean() >= 0.96 and np.any(arr[:, 0:2] < rim_th):
        cleaned[:, 0:2] = 255
        changed = True
    if (np.min(arr[6 : h - 6, w - 8 : w - 3], axis=2) >= white_thresh).mean() >= 0.96 and np.any(arr[:, w - 2 : w] < rim_th):
        cleaned[:, w - 2 : w] = 255
        changed = True
    return Image.fromarray(cleaned) if changed else rgb


def _trim_whitespace(im: Image.Image, pad_px: int = 8, white_thresh: int = 248) -> Image.Image:
    rgb = _strip_page_border_rim(im.convert("RGB"), white_thresh=white_thresh)
    arr = np.asarray(rgb)
    mask = np.any(arr < white_thresh, axis=2)
    ys, xs = np.where(mask)
    if len(xs) == 0 or len(ys) == 0:
        return rgb
    x0 = max(0, int(xs.min()) - pad_px)
    y0 = max(0, int(ys.min()) - pad_px)
    x1 = min(rgb.width, int(xs.max()) + 1 + pad_px)
    y1 = min(rgb.height, int(ys.max()) + 1 + pad_px)
    return rgb.crop((x0, y0, x1, y1))


EXPECTED_LAYOUT_PANELS: Dict[str, int] = {
    "1x2": 2,
    "band_dos": 2,
    "1x3": 3,
    "2x2": 4,
    "2x3": 6,
    "3x2": 6,
    "hero_left_1x2": 3,
    "hero_top_1x2": 3,
    "hero_top_1x3": 4,
    "mosaic_2plus3": 5,
}


def _longest_true_span(mask_1d: np.ndarray) -> Optional[Tuple[int, int]]:
    """Find start & end indices of the longest nearly-contiguous True run (bridging <=3 px gaps)."""
    idx = np.where(mask_1d)[0]
    if len(idx) < 8:
        return None
    best_s = cur_s = int(idx[0])
    best_e = prev = int(idx[0])
    for v in idx[1:]:
        iv = int(v)
        if iv - prev <= 4:
            prev = iv
        else:
            if (prev - cur_s) > (best_e - best_s):
                best_s, best_e = cur_s, prev
            cur_s = prev = iv
    if (prev - cur_s) > (best_e - best_s):
        best_s, best_e = cur_s, prev
    return (best_s, best_e)


def _detect_plot_box(im: Image.Image) -> Optional[Tuple[int, int, int, int]]:
    """Detect inner axes frame (left, top, right, bottom) via contiguous spine runs across closed-box, Open-L, and colored Dual-Y themes."""
    arr = np.asarray(im.convert("RGB"))
    h, w, _ = arr.shape
    if h < 32 or w < 32:
        return None
    # Include black, charcoal editorial ink, AND saturated Dual-Y colored spines while excluding light grids/bands (#E6EAF0 / #DBEAFE)
    spine_ink = np.min(arr, axis=2) < 150
    min_h_run = max(16, int(w * 0.40))
    min_v_run = max(16, int(h * 0.38))

    h_spines: List[Tuple[int, int, int]] = []
    for r in range(h):
        if int(spine_ink[r, :].sum()) < min_h_run:
            continue
        sp = _longest_true_span(spine_ink[r, :])
        if sp is not None and (sp[1] - sp[0]) >= min_h_run:
            if float(spine_ink[r, sp[0] : sp[1] + 1].mean()) >= 0.88:
                h_spines.append((r, sp[0], sp[1]))

    v_spines: List[Tuple[int, int, int]] = []
    for c in range(w):
        if int(spine_ink[:, c].sum()) < min_v_run:
            continue
        sp = _longest_true_span(spine_ink[:, c])
        if sp is not None and (sp[1] - sp[0]) >= min_v_run:
            if float(spine_ink[sp[0] : sp[1] + 1, c].mean()) >= 0.88:
                v_spines.append((c, sp[0], sp[1]))

    # Primary: anchor on bottom X spine + left Y spine meeting at the bottom-left origin corner (works identically for 4-sided, Open-L, and Dual-Y)
    bot_candidates = [s for s in h_spines if s[0] > int(h * 0.45)]
    left_candidates = [s for s in v_spines if s[0] < int(w * 0.45)]
    if bot_candidates and left_candidates:
        r_bot, h_left, h_right = bot_candidates[-1]
        # Pick the left vertical spine whose bottom end meets r_bot (within outward-tick allowance <= 16 px)
        matching_left = [s for s in left_candidates if abs(s[2] - r_bot) <= 16 and abs(s[0] - h_left) <= 16]
        c_left, v_top, v_bot = (matching_left[0] if matching_left else left_candidates[0])
        top = int(v_top)
        # Reunite collinear upper vertical spine segment along c_left if a label/marker interrupted the Y-axis mid-way
        if top > 12:
            upper_col = spine_ink[:top, c_left]
            u_span = _longest_true_span(upper_col)
            if u_span is not None and (u_span[1] - u_span[0]) >= 8:
                if float(spine_ink[u_span[0] : u_span[1] + 1, c_left].mean()) >= 0.80:
                    top = int(u_span[0])
        top_h = [s for s in h_spines if s[0] < top and abs(s[1] - c_left) <= 10 and abs(s[2] - h_right) <= 16]
        if top_h:
            top = min(top, int(top_h[0][0]))
        bottom = int(r_bot)
        left = int(c_left)
        right_candidates = [s for s in v_spines if s[0] > int(w * 0.55) and abs(s[2] - r_bot) <= 16]
        right = int(right_candidates[-1][0]) if right_candidates else int(h_right)
        if (bottom - top) >= int(h * 0.35) and (right - left) >= int(w * 0.35):
            return (left, top, right, bottom)

    # Fallback for bottom-spine-only Tufte plots (no left vertical spine, multiple horizontal guide lines)
    if len(h_spines) >= 2:
        top, bottom = int(h_spines[0][0]), int(h_spines[-1][0])
        left, right = int(h_spines[-1][1]), int(h_spines[-1][2])
        if (bottom - top) >= int(h * 0.35) and (right - left) >= int(w * 0.35):
            return (left, top, right, bottom)
    return None


def _format_tag(idx: int, tag_style: str) -> str:
    letters = "abcdefghijklmnopqrstuvwxyz"
    ch = letters[idx % len(letters)]
    if tag_style == "science":
        return ch.upper()
    if tag_style == "paren":
        return f"({ch})"
    return ch


def _layout_row_specs(n: int, layout: str) -> List[int]:
    """Return panel count per row for row-based layouts."""
    if layout == "1x2":
        return [2]
    if layout == "1x3":
        return [3]
    if layout == "2x2":
        return [2, 2]
    if layout == "2x3":
        return [3, 3]
    if layout == "3x2":
        return [2, 2, 2]
    if layout == "hero_top_1x2":
        return [1, 2]
    if layout == "hero_top_1x3":
        return [1, 3]
    if layout == "mosaic_2plus3":
        return [2, 3]
    # auto
    if n <= 2:
        return [max(1, n)]
    if n == 3:
        return [3]
    if n == 4:
        return [2, 2]
    if n == 5:
        return [2, 3]
    if n == 6:
        return [3, 3]
    rows = []
    rem = n
    while rem > 0:
        rows.append(min(3, rem))
        rem -= min(3, rem)
    return rows


def _compose_band_dos(
    loaded: List[Image.Image],
    boxes: List[Optional[Tuple[int, int, int, int]]],
    panel_paths: List[Path],
    canvas_w: int,
    margin_px: int,
    gutter_x_px: int,
    tag_col_w: int,
    tag_px: int,
    tag_style: str,
    font: ImageFont.ImageFont,
    px_per_mm: float,
) -> Tuple[Image.Image, List[Dict[str, Any]]]:
    """Asymmetric shared-Y Band (left) + PDOS (right) layout with tight gutter & 0-px top/bottom frame alignment."""
    img_l, img_r = loaded[0], loaded[1]
    bl, br = boxes[0], boxes[1]
    fl_top, fl_bot = (bl[1], bl[3]) if bl is not None else (0, img_l.height)
    fr_top, fr_bot = (br[1], br[3]) if br is not None else (0, img_r.height)
    fh_l = max(1, fl_bot - fl_top)
    fh_r = max(1, fr_bot - fr_top)

    tight_gx = min(gutter_x_px, max(4, int(round(1.6 * px_per_mm))))
    avail_w = canvas_w - 2 * margin_px - tag_col_w - tight_gx

    eff_wl = img_l.width / float(fh_l)
    eff_wr = img_r.width / float(fh_r)
    frame_h = avail_w / max(1e-6, (eff_wl + eff_wr))
    s_l = frame_h / float(fh_l)
    s_r = frame_h / float(fh_r)

    w_l = max(32, int(round(img_l.width * s_l)))
    h_l = max(32, int(round(img_l.height * s_l)))
    w_r = max(32, int(round(img_r.width * s_r)))
    h_r = max(32, int(round(img_r.height * s_r)))
    if w_l + w_r > avail_w:
        w_r = max(32, avail_w - w_l)

    rl = img_l.resize((w_l, h_l), Image.Resampling.LANCZOS)
    rr = img_r.resize((w_r, h_r), Image.Resampling.LANCZOS)

    top_l = int(round(fl_top * s_l))
    bot_l = int(round(fl_bot * s_l))
    top_r = int(round(fr_top * s_r))
    bot_r = int(round(fr_bot * s_r))

    max_above = max(top_l, top_r, int(round(tag_px * 0.35)))
    max_below = max(h_l - top_l, h_r - top_r)
    canvas_h = 2 * margin_px + max_above + max_below

    canvas = Image.new("RGB", (canvas_w, max(10, canvas_h)), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    aligned_box_top_y = margin_px + max_above
    x_l = margin_px + tag_col_w
    y_l = aligned_box_top_y - top_l
    x_r = x_l + w_l + tight_gx
    y_r = aligned_box_top_y - top_r

    canvas.paste(rl, (x_l, y_l))
    canvas.paste(rr, (x_r, y_r))

    tag_y = max(margin_px, aligned_box_top_y - int(round(tag_px * 0.15)))
    draw.text((margin_px + 2, tag_y), _format_tag(0, tag_style), fill=(0, 0, 0), font=font)
    draw.text((x_r + 2, max(2, tag_y - int(round(tag_px * 0.85)))), _format_tag(1, tag_style), fill=(0, 0, 0), font=font)

    placements = [
        {
            "index": 0,
            "tag": _format_tag(0, tag_style),
            "source": str(panel_paths[0].resolve()),
            "box_px": [x_l, y_l, x_l + w_l, y_l + h_l],
            "plot_frame_y_px": [y_l + top_l, y_l + bot_l],
            "size_px": [w_l, h_l],
            "row": 0,
            "scale": round(s_l, 4),
        },
        {
            "index": 1,
            "tag": _format_tag(1, tag_style),
            "source": str(panel_paths[1].resolve()),
            "box_px": [x_r, y_r, x_r + w_r, y_r + h_r],
            "plot_frame_y_px": [y_r + top_r, y_r + bot_r],
            "size_px": [w_r, h_r],
            "row": 0,
            "scale": round(s_r, 4),
        },
    ]
    return canvas, placements


def _compose_hero_left_1x2(
    loaded: List[Image.Image],
    boxes: List[Optional[Tuple[int, int, int, int]]],
    panel_paths: List[Path],
    canvas_w: int,
    margin_px: int,
    gutter_x_px: int,
    gutter_y_px: int,
    tag_col_w: int,
    tag_px: int,
    tag_style: str,
    font: Any,
) -> Tuple[Image.Image, List[Dict[str, Any]]]:
    """Left hero (a, 56% width) + Right 2 stacked (b, c, 44% width), balanced vertically."""
    usable_w = canvas_w - 2 * margin_px - gutter_x_px
    left_cell_w = int(round(usable_w * 0.56))
    right_cell_w = usable_w - left_cell_w
    left_slot_w = max(64, left_cell_w - tag_col_w)
    right_slot_w = max(64, right_cell_w - tag_col_w)

    # Scale right-column panels (indices 1, 2) to fill right_slot_w
    right_imgs: List[Tuple[int, Image.Image, int, int]] = []
    for idx in (1, 2):
        if idx >= len(loaded):
            continue
        im = loaded[idx]
        sc = right_slot_w / max(1, im.width)
        tw = max(32, int(round(im.width * sc)))
        th = max(32, int(round(im.height * sc)))
        b = boxes[idx]
        bt = int(round(b[1] * sc)) if b is not None else 0
        bb = int(round(b[3] * sc)) if b is not None else th
        right_imgs.append((idx, im.resize((tw, th), Image.Resampling.LANCZOS), bt, bb))

    right_total_h = sum(x[1].height for x in right_imgs) + max(0, len(right_imgs) - 1) * gutter_y_px

    # Scale left hero (index 0) to fit within (left_slot_w, right_total_h) preserving aspect ratio
    im0 = loaded[0]
    sc0 = min(left_slot_w / max(1, im0.width), right_total_h / max(1, im0.height))
    tw0 = max(32, int(round(im0.width * sc0)))
    th0 = max(32, int(round(im0.height * sc0)))
    res0 = im0.resize((tw0, th0), Image.Resampling.LANCZOS)
    b0 = boxes[0]
    bt0 = int(round(b0[1] * sc0)) if b0 is not None else 0
    bb0 = int(round(b0[3] * sc0)) if b0 is not None else th0

    content_h = max(right_total_h, th0)
    canvas_h = 2 * margin_px + content_h
    canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    placements: List[Dict[str, Any]] = []

    # Place hero (a) vertically centered on the left
    y0 = margin_px + (content_h - th0) // 2
    x0 = margin_px + tag_col_w + (left_slot_w - tw0) // 2
    canvas.paste(res0, (x0, y0))
    tag0 = _format_tag(0, tag_style)
    draw.text((margin_px + 2, max(margin_px, y0 + bt0 - int(round(tag_px * 0.15)))), tag0, fill=(0, 0, 0), font=font)
    placements.append({
        "index": 0, "tag": tag0, "source": str(panel_paths[0].resolve()),
        "box_px": [x0, y0, x0 + tw0, y0 + th0], "plot_frame_y_px": [y0 + bt0, y0 + bb0], "size_px": [tw0, th0],
        "row": 0, "scale": round(float(sc0), 4),
    })

    # Place right stack (b, c)
    rx_cell = margin_px + left_cell_w + gutter_x_px
    ry = margin_px + (content_h - right_total_h) // 2
    for r_sub, (idx, rim, bt, bb) in enumerate(right_imgs, start=1):
        rx = rx_cell + tag_col_w
        canvas.paste(rim, (rx, ry))
        tag_t = _format_tag(idx, tag_style)
        draw.text((rx_cell + 2, max(margin_px, ry + bt - int(round(tag_px * 0.15)))), tag_t, fill=(0, 0, 0), font=font)
        sc_r = rim.width / max(1, loaded[idx].width)
        placements.append({
            "index": idx, "tag": tag_t, "source": str(panel_paths[idx].resolve()),
            "box_px": [rx, ry, rx + rim.width, ry + rim.height], "plot_frame_y_px": [ry + bt, ry + bb], "size_px": [rim.width, rim.height],
            "row": r_sub, "scale": round(float(sc_r), 4),
        })
        ry += rim.height + gutter_y_px

    return canvas, placements


def compose_journal_figure(
    panel_paths: List[Path],
    out_png: Path,
    out_pdf: Optional[Path] = None,
    layout: str = "auto",
    width_mm: float = 183.0,
    dpi: int = 300,
    tag_style: str = "nature",
    tag_pt: float = 10.5,
    margin_mm: float = 2.5,
    gutter_x_mm: float = 4.5,
    gutter_y_mm: float = 5.0,
    trim_panels: bool = True,
) -> Dict[str, Any]:
    missing = [str(p) for p in panel_paths if not p.is_file()]
    if not panel_paths or missing:
        return {"status": "error", "error_code": "PANEL_NOT_FOUND", "missing": missing}
    if layout in EXPECTED_LAYOUT_PANELS and len(panel_paths) != EXPECTED_LAYOUT_PANELS[layout]:
        return {
            "status": "error",
            "error_code": "PANEL_COUNT_MISMATCH",
            "layout": layout,
            "expected_panels": EXPECTED_LAYOUT_PANELS[layout],
            "actual_panels": len(panel_paths),
            "message": f"Layout '{layout}' requires {EXPECTED_LAYOUT_PANELS[layout]} panel(s), got {len(panel_paths)}. Use --layout auto or match panel count.",
        }

    px_per_mm = dpi / 25.4
    canvas_w = int(round(width_mm * px_per_mm))
    margin_px = max(6, int(round(margin_mm * px_per_mm)))
    gutter_x_px = max(8, int(round(gutter_x_mm * px_per_mm)))
    gutter_y_px = max(8, int(round(gutter_y_mm * px_per_mm)))

    tag_px = max(16, int(round(tag_pt * dpi / 72.0)))
    font = _load_arial_bold(tag_px)
    tag_col_w = int(round(tag_px * (1.55 if tag_style == "paren" else 1.05)))

    loaded: List[Image.Image] = []
    boxes: List[Optional[Tuple[int, int, int, int]]] = []
    for p in panel_paths:
        with Image.open(p) as raw:
            im = _trim_whitespace(raw, pad_px=max(4, int(round(0.6 * px_per_mm)))) if trim_panels else raw.convert("RGB")
            loaded.append(im)
            boxes.append(_detect_plot_box(im))

    if layout == "band_dos" and len(loaded) == 2:
        canvas, placements = _compose_band_dos(
            loaded, boxes, panel_paths, canvas_w, margin_px, gutter_x_px, tag_col_w, tag_px, tag_style, font, px_per_mm
        )
        layout_label = "band_dos"
    elif layout == "hero_left_1x2" and len(loaded) >= 2:
        canvas, placements = _compose_hero_left_1x2(
            loaded, boxes, panel_paths, canvas_w, margin_px, gutter_x_px, gutter_y_px, tag_col_w, tag_px, tag_style, font
        )
        layout_label = "hero_left_1x2"
    else:
        row_specs = _layout_row_specs(len(loaded), layout)
        scaled_rows: List[List[Tuple[int, Image.Image, int, int, int, int]]] = []  # (idx, im, bt, bb, cell_x, cell_w)
        row_meta: List[Tuple[int, int]] = []  # (row_total_h, max_above_box)

        cursor = 0
        for _row_idx, ncols in enumerate(row_specs):
            indices = [cursor + c for c in range(ncols) if (cursor + c) < len(loaded)]
            cursor += ncols
            if not indices:
                continue

            # For a single-panel top hero row (hero_top_1x2 / hero_top_1x3), cap hero height so it stays proportional (~55-62% of width)
            cell_w = (canvas_w - 2 * margin_px - (ncols - 1) * gutter_x_px) // ncols
            img_slot_w = max(64, cell_w - tag_col_w)
            is_hero_row = (ncols == 1 and len(row_specs) > 1)
            max_hero_h = int(round(canvas_w * 0.46)) if is_hero_row else 10**9

            init_scales = [min(img_slot_w / max(1, loaded[i].width), max_hero_h / max(1, loaded[i].height)) for i in indices]
            row_boxes = [boxes[i] for i in indices]
            if len(indices) >= 2 and all(b is not None for b in row_boxes):
                target_box_h = min((row_boxes[k][3] - row_boxes[k][1]) * init_scales[k] for k in range(len(indices)))
                scales = [
                    min(init_scales[k], target_box_h / max(1, row_boxes[k][3] - row_boxes[k][1]))
                    for k in range(len(indices))
                ]
            else:
                scales = init_scales

            row_items: List[Tuple[int, Image.Image, int, int, int, int]] = []
            max_above = 0
            max_below = 0
            for k, idx in enumerate(indices):
                sc = scales[k]
                im = loaded[idx]
                tw = max(32, int(round(im.width * sc)))
                th = max(32, int(round(im.height * sc)))
                resized = im.resize((tw, th), Image.Resampling.LANCZOS)
                b = boxes[idx]
                bt = int(round(b[1] * sc)) if b is not None else 0
                bb = int(round(b[3] * sc)) if b is not None else th
                max_above = max(max_above, bt)
                max_below = max(max_below, th - bt)
                cell_x = margin_px + k * (cell_w + gutter_x_px)
                row_items.append((idx, resized, bt, bb, cell_x, cell_w))

            scaled_rows.append(row_items)
            row_meta.append((max_above + max_below, max_above))

        canvas_h = 2 * margin_px + sum(rh for rh, _ in row_meta) + max(0, len(row_meta) - 1) * gutter_y_px
        canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
        draw = ImageDraw.Draw(canvas)
        placements = []

        y_cursor = margin_px
        for r, row_items in enumerate(scaled_rows):
            rh, max_above = row_meta[r]
            aligned_box_top_y = y_cursor + max_above
            is_single = (len(row_items) == 1)
            for idx, im, bt, bb, cell_x, cell_w in row_items:
                if is_single:
                    # Center wide hero panel nicely inside full width with tag flush-left at canvas margin
                    img_x = cell_x + tag_col_w + max(0, (cell_w - tag_col_w - im.width) // 2)
                else:
                    img_x = cell_x + tag_col_w
                img_y = aligned_box_top_y - bt
                canvas.paste(im, (img_x, img_y))

                tag_text = _format_tag(idx, tag_style)
                tag_x = cell_x + 2
                tag_y = max(y_cursor, aligned_box_top_y - int(round(tag_px * 0.15)))
                draw.text((tag_x, tag_y), tag_text, fill=(0, 0, 0), font=font)

                placements.append({
                    "index": idx, "tag": tag_text, "source": str(panel_paths[idx].resolve()),
                    "box_px": [img_x, img_y, img_x + im.width, img_y + im.height],
                    "plot_frame_y_px": [img_y + bt, img_y + bb],
                    "size_px": [im.width, im.height],
                    "row": r,
                    "scale": round(float(im.width / max(1, loaded[idx].width)), 4),
                })
            y_cursor += rh + gutter_y_px
        layout_label = layout if layout != "auto" else "+".join(str(x) for x in row_specs)

    out_png = out_png.resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_png = out_png.with_name(f"{out_png.stem}.tmp{out_png.suffix}")
    try:
        canvas.save(str(tmp_png), format="PNG", dpi=(dpi, dpi))
        os.replace(str(tmp_png), str(out_png))
    finally:
        tmp_png.unlink(missing_ok=True)

    pdf_written: Optional[str] = None
    if out_pdf is not None:
        out_pdf = out_pdf.resolve()
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        tmp_pdf = out_pdf.with_name(f"{out_pdf.stem}.tmp{out_pdf.suffix}")
        try:
            canvas.save(str(tmp_pdf), format="PDF", resolution=float(dpi))
            os.replace(str(tmp_pdf), str(out_pdf))
            pdf_written = str(out_pdf)
        finally:
            tmp_pdf.unlink(missing_ok=True)

    arr = np.asarray(canvas)
    edge_ink = {
        "top": int(np.sum(np.any(arr[:2, :, :] < 245, axis=2))),
        "bottom": int(np.sum(np.any(arr[-2:, :, :] < 245, axis=2))),
        "left": int(np.sum(np.any(arr[:, :2, :] < 245, axis=2))),
        "right": int(np.sum(np.any(arr[:, -2:, :] < 245, axis=2))),
    }
    # Quantitative composite visual QA: verify horizontal spine alignment & uniform font scaling per multi-panel row
    by_row: Dict[int, List[Dict[str, Any]]] = {}
    for pl in placements:
        by_row.setdefault(int(pl.get("row", 0)), []).append(pl)
    max_spine_drift_px = 0
    max_scale_disparity_pct = 0.0
    qa_warnings: List[str] = []
    for r_id, r_pls in sorted(by_row.items()):
        if len(r_pls) < 2:
            continue
        tops = [int(p["plot_frame_y_px"][0]) for p in r_pls]
        bots = [int(p["plot_frame_y_px"][1]) for p in r_pls]
        drift = max(max(tops) - min(tops), max(bots) - min(bots))
        max_spine_drift_px = max(max_spine_drift_px, drift)
        scs = [float(p.get("scale", 1.0)) for p in r_pls if float(p.get("scale", 0.0)) > 0]
        if len(scs) >= 2:
            disp = round(100.0 * (max(scs) - min(scs)) / max(scs), 1)
            max_scale_disparity_pct = max(max_scale_disparity_pct, disp)
            if disp > 28.0:
                qa_warnings.append(f"Row {r_id} panel scale disparity is {disp}% (>28%); unify panel aspect ratios for uniform font pt.")
    visual_qa = {
        "ok": (sum(edge_ink.values()) == 0 and max_spine_drift_px <= 2),
        "max_row_spine_drift_px": max_spine_drift_px,
        "max_row_scale_disparity_pct": max_scale_disparity_pct,
        "edge_clip_total_px": int(sum(edge_ink.values())),
        "warnings": qa_warnings,
    }
    height_mm = round(canvas.height / px_per_mm, 1)
    return {
        "status": "ok" if sum(edge_ink.values()) == 0 else "warning",
        "out_png": str(out_png),
        "out_pdf": pdf_written,
        "layout": layout_label,
        "tag_style": tag_style,
        "width_mm": width_mm,
        "height_mm": height_mm,
        "dpi": dpi,
        "size_px": [canvas.width, canvas.height],
        "edge_ink_px": edge_ink,
        "visual_qa": visual_qa,
        "panels": placements,
    }


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="Assemble independent Origin PNG panels into a Nature/Science 183mm composite figure (PNG + PDF).")
    parser.add_argument("--panels", type=Path, nargs="+", required=True, help="Ordered panel PNG paths (a, b, c, d...)")
    parser.add_argument("--out-png", type=Path, required=True, help="Output composite PNG path")
    parser.add_argument("--out-pdf", type=Path, default=None, help="Optional output composite PDF path")
    parser.add_argument(
        "--layout",
        choices=["auto", "1x2", "band_dos", "1x3", "2x2", "2x3", "3x2", "hero_left_1x2", "hero_top_1x2", "hero_top_1x3", "mosaic_2plus3"],
        default="auto",
    )
    parser.add_argument("--width-mm", type=float, default=183.0, help="Physical print width in mm (183=Nature double-col, 89=single-col)")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--tag-style", choices=["nature", "science", "paren"], default="nature")
    parser.add_argument("--tag-pt", type=float, default=10.5)
    parser.add_argument("--margin-mm", type=float, default=2.5)
    parser.add_argument("--gutter-x-mm", type=float, default=4.5)
    parser.add_argument("--gutter-y-mm", type=float, default=5.0)
    parser.add_argument("--no-trim", action="store_true")
    args = parser.parse_args()

    res = compose_journal_figure(
        panel_paths=args.panels,
        out_png=args.out_png,
        out_pdf=args.out_pdf,
        layout=args.layout,
        width_mm=args.width_mm,
        dpi=args.dpi,
        tag_style=args.tag_style,
        tag_pt=args.tag_pt,
        margin_mm=args.margin_mm,
        gutter_x_mm=args.gutter_x_mm,
        gutter_y_mm=args.gutter_y_mm,
        trim_panels=not args.no_trim,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") in ("ok", "warning") else 2


if __name__ == "__main__":
    sys.exit(main())
