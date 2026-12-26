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


def _trim_whitespace(im: Image.Image, pad_px: int = 8, white_thresh: int = 248) -> Image.Image:
    rgb = im.convert("RGB")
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


def _detect_plot_box(im: Image.Image) -> Optional[Tuple[int, int, int, int]]:
    """Detect the inner black axes frame (left, top, right, bottom) in pixel coords."""
    arr = np.asarray(im.convert("RGB"))
    dark = np.all(arr < 80, axis=2)
    h, w = dark.shape
    row_frac = dark.mean(axis=1)
    col_frac = dark.mean(axis=0)
    h_rows = np.where(row_frac >= 0.45)[0]
    v_cols = np.where(col_frac >= 0.40)[0]
    if len(h_rows) < 2 or len(v_cols) < 2:
        return None
    top, bottom = int(h_rows.min()), int(h_rows.max())
    left, right = int(v_cols.min()), int(v_cols.max())
    if (bottom - top) < int(h * 0.35) or (right - left) < int(w * 0.35):
        return None
    return (left, top, right, bottom)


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
    })

    # Place right stack (b, c)
    rx_cell = margin_px + left_cell_w + gutter_x_px
    ry = margin_px + (content_h - right_total_h) // 2
    for idx, rim, bt, bb in right_imgs:
        rx = rx_cell + tag_col_w
        canvas.paste(rim, (rx, ry))
        tag_t = _format_tag(idx, tag_style)
        draw.text((rx_cell + 2, max(margin_px, ry + bt - int(round(tag_px * 0.15)))), tag_t, fill=(0, 0, 0), font=font)
        placements.append({
            "index": idx, "tag": tag_t, "source": str(panel_paths[idx].resolve()),
            "box_px": [rx, ry, rx + rim.width, ry + rim.height], "plot_frame_y_px": [ry + bt, ry + bb], "size_px": [rim.width, rim.height],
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

    if layout == "hero_left_1x2" and len(loaded) >= 2:
        canvas, placements = _compose_hero_left_1x2(
            loaded, boxes, panel_paths, canvas_w, margin_px, gutter_x_px, gutter_y_px, tag_col_w, tag_px, tag_style, font
        )
        layout_label = "hero_left_1x2"
    else:
        row_specs = _layout_row_specs(len(loaded), layout)
        scaled_rows: List[List[Tuple[int, Image.Image, int, int, int, int]]] = []  # (idx, im, bt, bb, cell_x, cell_w)
        row_meta: List[Tuple[int, int]] = []  # (row_total_h, max_above_box)

        cursor = 0
        for row_idx, ncols in enumerate(row_specs):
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
                })
            y_cursor += rh + gutter_y_px
        layout_label = layout if layout != "auto" else "+".join(str(x) for x in row_specs)

    out_png = out_png.resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_png), format="PNG", dpi=(dpi, dpi))

    pdf_written: Optional[str] = None
    if out_pdf is not None:
        out_pdf = out_pdf.resolve()
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(str(out_pdf), format="PDF", resolution=float(dpi))
        pdf_written = str(out_pdf)

    arr = np.asarray(canvas)
    edge_ink = {
        "top": int(np.sum(np.any(arr[:2, :, :] < 245, axis=2))),
        "bottom": int(np.sum(np.any(arr[-2:, :, :] < 245, axis=2))),
        "left": int(np.sum(np.any(arr[:, :2, :] < 245, axis=2))),
        "right": int(np.sum(np.any(arr[:, -2:, :] < 245, axis=2))),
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
        "panels": placements,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble independent Origin PNG panels into a Nature/Science 183mm composite figure (PNG + PDF).")
    parser.add_argument("--panels", type=Path, nargs="+", required=True, help="Ordered panel PNG paths (a, b, c, d...)")
    parser.add_argument("--out-png", type=Path, required=True, help="Output composite PNG path")
    parser.add_argument("--out-pdf", type=Path, default=None, help="Optional output composite PDF path")
    parser.add_argument(
        "--layout",
        choices=["auto", "1x2", "1x3", "2x2", "2x3", "3x2", "hero_left_1x2", "hero_top_1x2", "hero_top_1x3", "mosaic_2plus3"],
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
