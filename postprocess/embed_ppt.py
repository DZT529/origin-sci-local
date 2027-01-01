#!/usr/bin/env python3
"""Standalone PowerPoint OLE embedder for OriginPro .opju projects.

Capture Origin's native OLE stream and preview in an isolated Origin session, then
assemble the deck with python-pptx without calling PowerPoint or WPS automation.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import local_guard  # noqa: E402

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
SLIDE_W_PT = SLIDE_W_IN * 72.0   # 959.98 pt
SLIDE_H_PT = SLIDE_H_IN * 72.0   # 540.0 pt
DEFAULT_GRAPH_ASPECT = 4.0 / 3.0


def _list_ppt_pids() -> set[int]:
    try:
        import psutil  # type: ignore
        return {
            p.pid
            for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() in ("powerpnt.exe", "wpp.exe")
        }
    except Exception:
        return set()

def _fit_box(
    left: float,
    top: float,
    box_w: float,
    box_h: float,
    aspect: float = DEFAULT_GRAPH_ASPECT,
    v_align: float = 0.5,
) -> Tuple[float, float, float, float]:
    if box_w / box_h > aspect:
        h = box_h
        w = h * aspect
    else:
        w = box_w
        h = w / aspect
    return (left + (box_w - w) / 2.0, top + (box_h - h) * v_align, w, h)


def _tokenize_sci_caption(text: str) -> List[Tuple[str, bool, int]]:
    """Convert scientific shorthand into (text, italic, baseline_shift) runs for native PowerPoint typography."""
    # Normalize common HfO2 / DFT / MLIP shorthands into explicit markup tokens (most-specific first)
    s = re.sub(r"\b(\d+)x(\d+)x(\d+)\b", r"\1×\2×\3", text)
    s = re.sub(r"\b(\d+)x(\d+)\b", r"\1×\2", s)
    s = re.sub(r"\b([mtoc])-HfO2\b", r"\\i(\1)-HfO_{2}", s)
    s = re.sub(r"\bHfO2\b", r"HfO_{2}", s)
    s = re.sub(r"\b(?:V_O\^2\+|Vo2\+)", r"\\i(V)_{O}^{2+}", s)
    s = re.sub(r"\b(?:V_O\^\+|Vo\+)", r"\\i(V)_{O}^{+}", s)
    s = re.sub(r"\b(?:V_O\^0|Vo0)\b", r"\\i(V)_{O}^{0}", s)
    s = re.sub(r"\b(?:V_O|Vo)\b", r"\\i(V)_{O}", s)
    s = re.sub(r"\bE_VBM\b", r"\\i(E)_{VBM}", s)
    s = re.sub(r"\bE_CBM\b", r"\\i(E)_{CBM}", s)
    s = re.sub(r"\bE_F\b", r"\\i(E)_{F}", s)
    s = re.sub(r"\bE_f\b", r"\\i(E)_{f}", s)
    s = re.sub(r"\bE_a\b", r"\\i(E)_{a}", s)
    s = re.sub(r"\bE_g\b", r"\\i(E)_{g}", s)
    s = re.sub(r"\bg\(r\)", r"\\i(g)(\\i(r))", s)
    s = re.sub(r"\bR\^2\b", r"\\i(R)^{2}", s)

    pattern = re.compile(r"\\i\(([^)]+)\)|_\{([^}]+)\}|\^\{([^}]+)\}")
    runs: List[Tuple[str, bool, int]] = []
    pos = 0
    for m in pattern.finditer(s):
        if m.start() > pos:
            runs.append((s[pos : m.start()], False, 0))
        if m.group(1) is not None:
            runs.append((m.group(1), True, 0))
        elif m.group(2) is not None:
            runs.append((m.group(2), False, -25000))
        elif m.group(3) is not None:
            runs.append((m.group(3), False, 30000))
        pos = m.end()
    if pos < len(s):
        runs.append((s[pos:], False, 0))
    return runs or [(text, False, 0)]


def _extract_theme_signature(cfg_path: Optional[Path]) -> Optional[Dict[str, str]]:
    if cfg_path is None:
        return None
    try:
        p = Path(cfg_path)
        if not p.is_file():
            return None
        cfg = json.loads(p.read_text(encoding="utf-8-sig"))
        so = cfg.get("style_overrides") or {}
        typo = so.get("typography") or {}
        axes = so.get("axes") or {}
        return {
            "theme": str(cfg.get("theme") or ""),
            "style_preset": str(cfg.get("style_preset") or ""),
            "font_family": str(typo.get("font_family") or ""),
            "axes_frame": str(axes.get("frame") or ""),
            "tick_direction": str(axes.get("tick_direction") or ""),
            "journal_spec": str(cfg.get("journal_spec") or ""),
        }
    except Exception:
        return None

def _add_pptx_textbox(
    slide: Any,
    text: str,
    left_pt: float,
    top_pt: float,
    width_pt: float,
    height_pt: float,
    font_pt: float = 20.0,
    bold: bool = True,
    v_anchor: str = "top",
) -> None:
    from pptx.dml.color import RGBColor  # type: ignore
    from pptx.enum.text import MSO_ANCHOR  # type: ignore
    from pptx.util import Pt  # type: ignore

    tb = slide.shapes.add_textbox(Pt(left_pt), Pt(top_pt), Pt(width_pt), Pt(height_pt))
    tf = tb.text_frame
    tf.word_wrap = True
    if v_anchor == "bottom":
        tf.vertical_anchor = MSO_ANCHOR.BOTTOM
    elif v_anchor == "middle":
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Pt(4)
    tf.margin_right = Pt(4)
    tf.margin_top = Pt(1)
    tf.margin_bottom = Pt(1)
    p = tf.paragraphs[0]
    p.text = ""
    for chunk, is_italic, baseline in _tokenize_sci_caption(text):
        r = p.add_run()
        r.text = chunk
        r.font.name = "Arial"
        r.font.size = Pt(font_pt)
        r.font.bold = bold
        r.font.italic = is_italic
        r.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)
        if baseline != 0:
            r._r.get_or_add_rPr().set("baseline", str(baseline))

def _sanitize_pptx_ooxml(pptx_path: Path) -> Dict[str, int]:
    """Post-COM OOXML hygiene pass: fix duplicate shape id='0' and empty hlinkClick r:id='' without touching OLEs."""
    fixed_ids = 0
    fixed_links = 0
    ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    tmp_zip = pptx_path.with_suffix(".sanitized.tmp.pptx")
    with zipfile.ZipFile(pptx_path, "r") as zin, zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename.startswith("ppt/slides/slide") and info.filename.endswith(".xml"):
                try:
                    root = ET.fromstring(data)
                    # Collect all existing positive shape IDs
                    used_ids: set[int] = set()
                    cnvprs = list(root.iter(f"{{{ns_p}}}cNvPr"))
                    for el in cnvprs:
                        try:
                            val = int(el.attrib.get("id", "0"))
                            if val > 0:
                                used_ids.add(val)
                        except Exception:
                            pass
                    next_id = max(used_ids, default=1) + 1
                    seen_ids: set[int] = set()
                    changed = False
                    for el in cnvprs:
                        try:
                            val = int(el.attrib.get("id", "0"))
                        except Exception:
                            val = 0
                        if val <= 0 or val in seen_ids:
                            while next_id in used_ids or next_id in seen_ids:
                                next_id += 1
                            el.set("id", str(next_id))
                            seen_ids.add(next_id)
                            used_ids.add(next_id)
                            next_id += 1
                            fixed_ids += 1
                            changed = True
                        else:
                            seen_ids.add(val)

                    # Remove empty r:id="" on a:hlinkClick emitted by PowerPoint COM AddOLEObject
                    for hl in root.iter(f"{{{ns_a}}}hlinkClick"):
                        rid_key = f"{{{ns_r}}}id"
                        if rid_key in hl.attrib and hl.attrib[rid_key] == "":
                            del hl.attrib[rid_key]
                            fixed_links += 1
                            changed = True

                    if changed:
                        data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                except Exception:
                    pass
            zout.writestr(info, data)
    shutil.move(str(tmp_zip), str(pptx_path))
    return {"fixed_shape_ids": fixed_ids, "fixed_empty_hlinks": fixed_links}


def _audit_layout_geometry(pptx_path: Path, min_caption_pt: float = 12.0) -> Dict[str, Any]:
    import pptx  # type: ignore

    prs = pptx.Presentation(str(pptx_path))
    sw = float(prs.slide_width.pt)
    sh = float(prs.slide_height.pt)
    issues: List[Dict[str, Any]] = []
    shape_count = 0
    caption_shape_count = 0
    ole_shape_count = 0
    image_shape_count = 0
    for slide_no, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            shape_count += 1
            if shape.shape_type == 7:
                ole_shape_count += 1
            elif shape.shape_type == 13:
                image_shape_count += 1
            if getattr(shape, "has_text_frame", False) and shape.text.strip():
                caption_shape_count += 1
            left, top = float(shape.left.pt), float(shape.top.pt)
            right, bottom = left + float(shape.width.pt), top + float(shape.height.pt)
            if left < -1 or top < -1 or right > sw + 1 or bottom > sh + 1:
                issues.append({"slide": slide_no, "type": "out_of_bounds", "shape": shape.shape_type, "box_pt": [round(left, 1), round(top, 1), round(right, 1), round(bottom, 1)]})
            if getattr(shape, "has_text_frame", False):
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.text.strip() and run.font.size is not None and float(run.font.size.pt) < min_caption_pt:
                            issues.append({"slide": slide_no, "type": "caption_below_floor", "text": run.text[:60], "size_pt": round(float(run.font.size.pt), 1)})
    return {"status": "ok" if not issues else "error", "slide_count": len(prs.slides), "shape_count": shape_count, "caption_shape_count": caption_shape_count, "ole_shape_count": ole_shape_count, "image_shape_count": image_shape_count, "slide_size_pt": [round(sw, 1), round(sh, 1)], "issues": issues[:50]}


def _add_pptx_accent_bar(slide: Any, left_pt: float, top_pt: float, width_pt: float, height_pt: float = 1.5) -> None:
    from pptx.dml.color import RGBColor  # type: ignore
    from pptx.enum.shapes import MSO_SHAPE  # type: ignore
    from pptx.util import Pt  # type: ignore

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(left_pt), Pt(top_pt), Pt(width_pt), Pt(height_pt))
    bar.fill.solid()
    bar.fill.fore_color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    bar.line.fill.background()


def _format_panel_caption(tag_char: str, disp: str, tag_style: str = "nature") -> str:
    if tag_style == "science":
        return f"{tag_char.upper()}  {disp}" if disp else tag_char.upper()
    if tag_style == "paren":
        return f"({tag_char}) {disp}" if disp else f"({tag_char})"
    return f"{tag_char}  {disp}" if disp else tag_char


def _prepare_deck_and_tasks(
    jobs: List[Tuple[Path, Path, str, Optional[Path]]],
    pptx_path: Path,
    slide_mode: str,
    deck_title: str,
    caption_pt: float = 14.0,
    append: bool = False,
    tag_style: str = "nature",
) -> Tuple[int, List[Dict[str, Any]]]:
    import pptx  # type: ignore
    from pptx.util import Inches  # type: ignore

    pptx_path.parent.mkdir(parents=True, exist_ok=True)
    if append and pptx_path.is_file():
        prs = pptx.Presentation(str(pptx_path))
        sw = float(prs.slide_width.pt)
        sh = float(prs.slide_height.pt)
    else:
        prs = pptx.Presentation()
        prs.slide_width = Inches(SLIDE_W_IN)
        prs.slide_height = Inches(SLIDE_H_IN)
        sw = SLIDE_W_PT
        sh = SLIDE_H_PT

    blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]
    tasks: List[Dict[str, Any]] = []
    panel_tags = "abcdefghijklmnopqrstuvwxyz"

    def _is_image_file(p: Path) -> bool:
        return p.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")

    def _place_panel_or_queue(
        s: Any,
        slide_idx: int,
        layout_name: str,
        ro_p: Path,
        src_p: Path,
        disp: str,
        left: float,
        top: float,
        width: float,
        height: float,
        cfg_p: Optional[Path] = None,
        caption_text: str = "",
        cap_pt: float = 14.0,
        cap_h: float = 20.0,
        cap_gap: float = 2.0,
        cap_max_w: Optional[float] = None,
        v_align: float = 0.5,
        header_floor: float = 34.0,
    ) -> Tuple[float, float]:
        from pptx.util import Pt  # type: ignore
        if _is_image_file(src_p):
            from PIL import Image  # type: ignore
            with Image.open(src_p) as im:
                aspect = im.width / im.height
            bx, t, w, h = _fit_box(left, top, width, height, aspect=aspect, v_align=v_align)
            s.shapes.add_picture(str(src_p.resolve()), Pt(bx), Pt(t), width=Pt(w), height=Pt(h))
            if caption_text:
                _add_pptx_textbox(
                    s,
                    caption_text,
                    bx,
                    max(header_floor, t - cap_h - cap_gap),
                    cap_max_w or w,
                    cap_h,
                    font_pt=cap_pt,
                    bold=True,
                )
        else:
            bx, t, w, h = _fit_box(left, top, width, height, v_align=v_align)
            tasks.append({
                "slide_index": slide_idx,
                "layout": layout_name,
                "ro_opju": str(ro_p.resolve()),
                "source_opju": src_p.name,
                "label": disp,
                "config_path": str(cfg_p) if cfg_p is not None else "",
                "slot_left": left,
                "slot_top": top,
                "slot_w": width,
                "slot_h": height,
                "v_align": v_align,
                "header_floor": header_floor,
                "caption_text": caption_text,
                "caption_pt": cap_pt,
                "cap_h": cap_h,
                "cap_gap": cap_gap,
                "cap_max_w": cap_max_w,
            })
        return bx, t

    grid_slide_indices: List[int] = []
    if slide_mode == "grid_1x3":
        # Compact 1x3 equal-width widescreen row: identical scale factor & visual font size across all 3 panels.
        n_slides = (len(jobs) + 2) // 3
        eff_cap_pt = max(12.0, min(caption_pt, 13.5))
        for gs_i in range(n_slides):
            s = prs.slides.add_slide(blank_layout)
            hdr = deck_title if n_slides == 1 else f"{deck_title} ({gs_i + 1}/{n_slides})"
            _add_pptx_textbox(s, hdr, 20.0, 12.0, sw - 40.0, 30.0, font_pt=20.0, bold=True)
            _add_pptx_accent_bar(s, 20.0, 44.0, sw - 40.0, 1.5)
            slide_idx = len(prs.slides)
            chunk = jobs[gs_i * 3 : gs_i * 3 + 3]
            margin_x = 12.0
            header_h = 52.0
            bottom_m = 16.0
            gap_x = 8.0
            cap_h = 26.0
            cap_gap = 2.0
            col_w = (sw - 2 * margin_x - 2 * gap_x) / 3.0
            cell_h = sh - header_h - bottom_m
            for local_i, (ro_p, src_p, disp, cfg_p) in enumerate(chunk):
                cx = margin_x + local_i * (col_w + gap_x)
                cy = header_h
                tag = panel_tags[(gs_i * 3 + local_i) % len(panel_tags)]
                _place_panel_or_queue(
                    s,
                    slide_idx,
                    "grid_1x3",
                    ro_p,
                    src_p,
                    disp,
                    cx,
                    cy + cap_h + cap_gap,
                    col_w,
                    cell_h - cap_h - cap_gap,
                    cfg_p=cfg_p,
                    caption_text=_format_panel_caption(tag, disp, tag_style),
                    cap_pt=eff_cap_pt,
                    cap_h=cap_h,
                    cap_gap=cap_gap,
                    cap_max_w=col_w,
                    v_align=0.42,
                    header_floor=header_h,
                )

    if slide_mode == "hero_left_1x2":
        # Tightened 1-hero + 2-support layout with captions anchored directly to actual placed OLE bounds.
        n_slides = (len(jobs) + 2) // 3
        for gs_i in range(n_slides):
            s = prs.slides.add_slide(blank_layout)
            hdr = deck_title if n_slides == 1 else f"{deck_title} ({gs_i + 1}/{n_slides})"
            _add_pptx_textbox(s, hdr, 20.0, 10.0, sw - 40.0, 28.0, font_pt=20.0, bold=True)
            _add_pptx_accent_bar(s, 20.0, 40.0, sw - 40.0, 1.5)
            slide_idx = len(prs.slides)
            chunk = jobs[gs_i * 3 : gs_i * 3 + 3]
            margin_x = 20.0
            header_h = 46.0
            bottom_m = 10.0
            gap_x = 12.0
            gap_y = 8.0
            cap_h = 20.0
            cap_gap = 2.0
            usable_w = sw - 2 * margin_x - gap_x
            usable_h = sh - header_h - bottom_m
            left_w = usable_w * 0.54
            right_w = usable_w - left_w
            right_h = (usable_h - gap_y) / 2.0
            slots = [
                (margin_x, header_h, left_w, usable_h),
                (margin_x + left_w + gap_x, header_h, right_w, right_h),
                (margin_x + left_w + gap_x, header_h + right_h + gap_y, right_w, right_h),
            ]
            for local_i, (ro_p, src_p, disp, cfg_p) in enumerate(chunk):
                cx, cy, cw, ch = slots[local_i]
                tag = panel_tags[(gs_i * 3 + local_i) % len(panel_tags)]
                _place_panel_or_queue(
                    s,
                    slide_idx,
                    slide_mode,
                    ro_p,
                    src_p,
                    disp,
                    cx,
                    cy + cap_h + cap_gap,
                    cw,
                    ch - cap_h - cap_gap,
                    cfg_p=cfg_p,
                    caption_text=_format_panel_caption(tag, disp, tag_style),
                    cap_pt=caption_pt,
                    cap_h=cap_h,
                    cap_gap=cap_gap,
                    cap_max_w=cw,
                    v_align=0.45 if local_i == 0 else 0.5,
                    header_floor=cy,
                )

    if slide_mode == "hero_top_2x1":
        # The upper plot needs more height than the lower plots to be the visual focal point.
        n_slides = (len(jobs) + 2) // 3
        for gs_i in range(n_slides):
            s = prs.slides.add_slide(blank_layout)
            hdr = deck_title if n_slides == 1 else f"{deck_title} ({gs_i + 1}/{n_slides})"
            _add_pptx_textbox(s, hdr, 32.0, 15.0, sw - 64.0, 28.0, font_pt=20.0, bold=True)
            slide_idx = len(prs.slides)
            chunk = jobs[gs_i * 3 : gs_i * 3 + 3]
            margin_x = 32.0
            header_h = 46.0
            gap_x = 24.0
            gap_y = 12.0
            cap_h = 22.0
            cap_gap = 2.0
            usable_w = sw - 2 * margin_x
            usable_h = sh - header_h - 18.0 - gap_y
            top_h = usable_h * 0.55
            bot_h = usable_h - top_h
            bot_w = (usable_w * 0.72 - gap_x) / 2.0
            bot_left = (sw - 2 * bot_w - gap_x) / 2.0
            slots = [
                (margin_x, header_h, usable_w, top_h),
                (bot_left, header_h + top_h + gap_y, bot_w, bot_h),
                (bot_left + bot_w + gap_x, header_h + top_h + gap_y, bot_w, bot_h),
            ]
            for local_i, (ro_p, src_p, disp, cfg_p) in enumerate(chunk):
                cx, cy, cw, ch = slots[local_i]
                tag = panel_tags[(gs_i * 3 + local_i) % len(panel_tags)]
                _place_panel_or_queue(
                    s,
                    slide_idx,
                    slide_mode,
                    ro_p,
                    src_p,
                    disp,
                    cx,
                    cy + cap_h + cap_gap,
                    cw,
                    ch - cap_h - cap_gap,
                    cfg_p=cfg_p,
                    caption_text=_format_panel_caption(tag, disp, tag_style),
                    cap_pt=caption_pt,
                    cap_h=cap_h,
                    cap_gap=cap_gap,
                    cap_max_w=cw,
                    header_floor=cy,
                )

    if slide_mode == "grid_1x2":
        n_grid_slides = (len(jobs) + 1) // 2
        for gs_i in range(n_grid_slides):
            s = prs.slides.add_slide(blank_layout)
            hdr = deck_title if n_grid_slides == 1 else f"{deck_title} ({gs_i + 1}/{n_grid_slides})"
            _add_pptx_textbox(s, hdr, 28.0, 10.0, sw - 56.0, 32.0, font_pt=20.0, bold=True)
            _add_pptx_accent_bar(s, 28.0, 44.0, sw - 56.0, 1.5)
            grid_slide_indices.append(len(prs.slides))

        for idx, (ro_p, src_p, disp, cfg_p) in enumerate(jobs):
            slide_idx = grid_slide_indices[idx // 2]
            s = prs.slides[slide_idx - 1]
            col = idx % 2
            margin_x = 28.0
            header_h = 56.0
            gap_x = 20.0
            cap_h = 24.0
            cap_gap = 4.0
            cell_w = (sw - 2 * margin_x - gap_x) / 2.0
            cell_h = sh - header_h - 24.0
            cell_left = margin_x + col * (cell_w + gap_x)
            cell_top = header_h

            tag = panel_tags[idx % len(panel_tags)]
            _place_panel_or_queue(
                s,
                slide_idx,
                "grid_1x2",
                ro_p,
                src_p,
                disp,
                cell_left,
                cell_top + cap_h + cap_gap,
                cell_w,
                cell_h - cap_h - cap_gap,
                cfg_p=cfg_p,
                caption_text=_format_panel_caption(tag, disp, tag_style),
                cap_pt=caption_pt,
                cap_h=cap_h,
                cap_gap=cap_gap,
                cap_max_w=cell_w,
                header_floor=cell_top,
            )

    if slide_mode in ("grid_2x2", "both"):
        n_grid_slides = (len(jobs) + 3) // 4
        for gs_i in range(n_grid_slides):
            s = prs.slides.add_slide(blank_layout)
            hdr = deck_title if n_grid_slides == 1 else f"{deck_title} ({gs_i + 1}/{n_grid_slides})"
            _add_pptx_textbox(s, hdr, 20.0, 8.0, sw - 40.0, 26.0, font_pt=19.0, bold=True)
            _add_pptx_accent_bar(s, 20.0, 36.0, sw - 40.0, 1.5)
            grid_slide_indices.append(len(prs.slides))

        header_h = 40.0
        bottom_m = 6.0
        gap_y = 6.0
        gap_x = 18.0
        cap_h = 18.0
        cap_gap = 1.5
        cell_h = (sh - header_h - bottom_m - gap_y) / 2.0
        plot_h = cell_h - cap_h - cap_gap
        max_col_w = (sw - 40.0 - gap_x) / 2.0
        plot_w = min(max_col_w, plot_h * DEFAULT_GRAPH_ASPECT)
        block_w = 2.0 * plot_w + gap_x
        margin_x = max(20.0, (sw - block_w) / 2.0)

        for idx, (ro_p, src_p, disp, cfg_p) in enumerate(jobs):
            slide_idx = grid_slide_indices[idx // 4]
            s = prs.slides[slide_idx - 1]
            cell_idx = idx % 4
            col = cell_idx % 2
            row = cell_idx // 2
            cell_left = margin_x + col * (plot_w + gap_x)
            cell_top = header_h + row * (cell_h + gap_y)

            tag = panel_tags[idx % len(panel_tags)]
            _place_panel_or_queue(
                s,
                slide_idx,
                "grid_2x2",
                ro_p,
                src_p,
                disp,
                cell_left,
                cell_top + cap_h + cap_gap,
                plot_w,
                plot_h,
                cfg_p=cfg_p,
                caption_text=_format_panel_caption(tag, disp, tag_style),
                cap_pt=caption_pt,
                cap_h=cap_h,
                cap_gap=cap_gap,
                cap_max_w=plot_w + 16.0,
                header_floor=cell_top,
            )
    if slide_mode in ("one_per_slide", "both"):
        for ro_p, src_p, disp, cfg_p in jobs:
            s = prs.slides.add_slide(blank_layout)
            _add_pptx_textbox(s, disp, 36.0, 12.0, sw - 72.0, 34.0, font_pt=22.0, bold=True)
            _add_pptx_accent_bar(s, 36.0, 48.0, sw - 72.0, 1.5)
            slide_idx = len(prs.slides)
            _place_panel_or_queue(s, slide_idx, "one_per_slide", ro_p, src_p, disp, 36.0, 60.0, sw - 72.0, sh - 80.0, cfg_p=cfg_p)

    prs.save(str(pptx_path.resolve()))
    return len(prs.slides), tasks

def _capture_origin_graphs(jobs: List[Dict[str, Any]], visible: bool) -> None:
    import winreg

    import olefile
    import win32clipboard as clipboard
    import win32gui
    import win32process
    import worker_bootstrap
    from origin_builder import origin_session

    for hive, path, keys in (
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Clipboard", ("EnableCloudClipboard", "CloudClipboardAutomaticUpload")),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Windows\System", ("AllowCrossDeviceClipboard",)),
    ):
        try:
            with winreg.OpenKey(hive, path) as settings:
                for key in keys:
                    try:
                        enabled, _ = winreg.QueryValueEx(settings, key)
                    except FileNotFoundError:
                        continue
                    if enabled:
                        raise RuntimeError("Disable clipboard sync before capturing native Origin OLE")
        except FileNotFoundError:
            pass

    from contextlib import contextmanager as _cm
    import win32event as _w32ev

    @_cm
    def _clipboard_ole_mutex(wait_ms: int = 20000):
        m = _w32ev.CreateMutex(None, False, r"Global\OriginSciLocal_ClipboardOLE")
        try:
            w = _w32ev.WaitForSingleObject(m, wait_ms)
            if w not in (_w32ev.WAIT_OBJECT_0, _w32ev.WAIT_ABANDONED):
                raise RuntimeError("Timed out waiting for Global\\OriginSciLocal_ClipboardOLE mutex")
            try:
                yield
            finally:
                _w32ev.ReleaseMutex(m)
        finally:
            m.Close()

    print("[embed_ppt] starting isolated Origin session", file=sys.stderr, flush=True)
    worker_bootstrap._install_multi_instance_patch()
    embed_source = clipboard.RegisterClipboardFormat("Embed Source")
    window = win32gui.CreateWindow("STATIC", "Origin OLE capture", 0, 0, 0, 0, 0, 0, 0, 0, None)
    try:
        with origin_session() as op:
            pid, _ = op.po._sciorigin_owned_process
            if visible:
                op.set_show(True)
            for job in jobs:
                source = job["path"]
                print(f"[embed_ppt] Origin PID {pid}: {job['name']}", file=sys.stderr, flush=True)
                if not op.open(source, readonly=True):
                    raise RuntimeError(f"Could not open {source}")
                pages = list(op.pages("g"))
                if not pages:
                    raise RuntimeError(f"No graph in {source}")
                if job["graph"]:
                    graph = next((g for g in pages if g.name.casefold() == job["graph"].casefold()), None)
                    if graph is None:
                        raise RuntimeError(f"Graph {job['graph']} not found in {source}")
                else:
                    def _graph_rank(g: Any) -> Tuple[int, int]:
                        plots = 0
                        try:
                            for lyr in g:
                                n_p = 0
                                try:
                                    n_p = len(lyr.plot_list())
                                except Exception:
                                    pass
                                try:
                                    n_c = int(lyr.obj.DataPlots.Count)
                                    if n_c > n_p:
                                        n_p = n_c
                                except Exception:
                                    pass
                                plots += n_p
                        except Exception:
                            pass
                        return (plots, len(g))
                    graph = max(pages, key=_graph_rank)
                    if _graph_rank(graph)[0] == 0:
                        raise RuntimeError(f"All graphs in {source} have 0 plots (refusing to embed blank graph)")
                graph.activate()
                save_path = str(Path(job["stem"]).with_suffix(".png"))
                graph.save_fig(save_path, type="png", width=1200)
                page_w = 0.0
                page_h = 0.0
                try:
                    page_w = float(op.lt_float("page.width"))
                    page_h = float(op.lt_float("page.height"))
                except Exception:
                    page_w = 0.0
                    page_h = 0.0
                Path(job["stem"]).with_suffix(".meta.json").write_text(
                    json.dumps({"page_width": page_w, "page_height": page_h}),
                    encoding="utf-8",
                )

                def _open_clipboard_retry(hwnd: Any, attempts: int = 20, delay_s: float = 0.05) -> None:
                    last_exc: Optional[Exception] = None
                    for _ in range(attempts):
                        try:
                            clipboard.OpenClipboard(hwnd)
                            return
                        except Exception as exc:
                            last_exc = exc
                            time.sleep(delay_s)
                    if last_exc is not None:
                        raise last_exc

                with _clipboard_ole_mutex():
                    snapshot = {}
                    # Only snapshot known HGLOBAL clipboard formats; GDI handles (CF_BITMAP=2, CF_ENHMETAFILE=14, etc.)
                    # cause native 0xc0000374 heap corruption if passed to GetGlobalMemory().
                    _SAFE_HGLOBAL_FMTS = {1, 7, 8, 13, 15, 17}
                    _open_clipboard_retry(window)
                    try:
                        fmt = 0
                        while fmt := clipboard.EnumClipboardFormats(fmt):
                            if fmt not in _SAFE_HGLOBAL_FMTS:
                                continue
                            try:
                                handle = clipboard.GetClipboardDataHandle(fmt)
                                if handle:
                                    snapshot[fmt] = clipboard.GetGlobalMemory(handle)
                            except Exception:
                                pass
                        clipboard.GetClipboardSequenceNumber()
                    finally:
                        clipboard.CloseClipboard()
                    copy_error = None
                    try:
                        graph.copy_page("OLE")
                    except Exception as exc:
                        copy_error = exc
                    _open_clipboard_retry(window)
                    try:
                        owner = clipboard.GetClipboardOwner()
                        if not owner or win32process.GetWindowThreadProcessId(owner)[1] != pid:
                            raise RuntimeError("Origin Copy Page did not own the clipboard") from copy_error
                        try:
                            if copy_error is not None:
                                raise copy_error
                            payload = clipboard.GetGlobalMemory(clipboard.GetClipboardDataHandle(embed_source))
                        finally:
                            clipboard.EmptyClipboard()
                            for fmt, data in snapshot.items():
                                try:
                                    clipboard.SetClipboardData(fmt, data)
                                except Exception:
                                    pass
                    finally:
                        clipboard.CloseClipboard()
                with olefile.OleFileIO(payload) as compound:
                    if compound.root.clsid != "64CC80B2-4FA1-4F7B-9D6F-1BFACF5715DC" or compound.openstream("Contents").read(5) != b"CPYUA":
                        raise RuntimeError(f"Origin did not produce a native graph object for {source}")
                Path(job["stem"]).with_suffix(".bin").write_bytes(payload)
    finally:
        win32gui.DestroyWindow(window)


def embed_opjus_to_pptx(
    opju_paths: List[Path],
    pptx_path: Path,
    graphs: List[str],
    slide_mode: str = "one_per_slide",
    deck_title: str = "OriginSci Figure Overview",
    visible: bool = False,
    dry_run: bool = False,
    batch_size: int = 2,
    caption_pt: float = 14.0,
    labels: Optional[List[str]] = None,
    append: bool = False,
    config_paths: Optional[List[Optional[Path]]] = None,
    tag_style: str = "nature",
    allow_watermark: bool = False,
) -> Dict[str, Any]:
    missing = [str(p) for p in opju_paths if not p.is_file()]
    if not opju_paths or missing:
        return {"status": "error", "error_code": "OPJU_NOT_FOUND", "missing": missing}

    if not allow_watermark:
        watermarked = []
        for p_chk in opju_paths:
            if p_chk.suffix.lower() in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
                wm_info = local_guard.detect_origin_demo_watermark(p_chk)
                if wm_info.get("has_watermark"):
                    watermarked.append(wm_info)
        if watermarked:
            return {
                "status": "error",
                "error_code": "ORIGIN_DEMO_WATERMARK_DETECTED",
                "message": "Blocked embedding image(s) containing tiled #00FFFF Origin Evaluation/Demo watermark. Re-export with activated OriginPro or pass --allow-watermark.",
                "watermarked_files": watermarked,
            }

    method = "Origin Copy Page OLE + python-pptx"
    if dry_run:
        return {"status": "ok", "mode": "dry_run", "opjus": [str(p) for p in opju_paths],
                "pptx": str(pptx_path), "graphs": graphs, "slide_mode": slide_mode,
                "embed_method": method, "batch_size": batch_size, "read_only_copy": True}

    import pptx
    import vesta_bridge
    from PIL import Image
    from pptx.util import Pt

    started = time.monotonic()
    step = max(1, batch_size)
    pptx_path = pptx_path.resolve()
    pptx_path.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with tempfile.TemporaryDirectory(prefix=".origin-pptx-", dir=pptx_path.parent, ignore_cleanup_errors=True) as work:
        work_dir = Path(work)
        staged = work_dir / pptx_path.name
        if append and pptx_path.is_file():
            shutil.copy2(pptx_path, staged)
        jobs = []
        captures = {}
        for index, source in enumerate(opju_paths):
            name = labels[index].strip() if labels and index < len(labels) and labels[index].strip() else source.stem.replace("_", " ")
            cfg_p = config_paths[index] if config_paths and index < len(config_paths) else None
            item = source.resolve()
            if source.suffix.lower() in (".opju", ".opj"):
                item = work_dir / f"source_{index}{source.suffix}"
                shutil.copy2(source, item)
                captures[str(item)] = {"path": str(item), "name": source.name,
                                       "stem": str(work_dir / f"graph_{index}"),
                                       "graph": graphs[index] if index < len(graphs) else ""}
            jobs.append((item, source, name, cfg_p))
        slide_count, tasks = _prepare_deck_and_tasks(jobs, staged, slide_mode, deck_title, caption_pt=caption_pt, append=append, tag_style=tag_style)
        prs = pptx.Presentation(str(staged))
        previous_ole = sum(shape.shape_type == 7 for slide in prs.slides for shape in slide.shapes)
        queue = list(captures.values())
        for start in range(0, len(queue), step):
            chunk = queue[start:start + step]
            request = work_dir / "capture.json"
            request.write_text(json.dumps({"jobs": chunk, "visible": visible}), encoding="utf-8")
            pid_file = work_dir / "origin_owner.pid"
            pid_file.unlink(missing_ok=True)
            before_pids = set(local_guard.list_embedding_origin_pids())
            env = {**os.environ, "SCIORIGIN_WORKER_PID_FILE": str(pid_file), "TEMP": work, "TMP": work, "PYTHONUTF8": "1"}
            timeout = 30 + 20 * len(chunk)
            try:
                capture = subprocess.run([sys.executable, "-X", "faulthandler", "-B", str(Path(__file__).resolve()), "--capture-origin", str(request)],
                                         env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                claim = local_guard.read_pid_claim(pid_file)
                if claim and claim.get("pid"):
                    local_guard.reap_claimed_pid(int(claim["pid"]), expected_create_time=claim.get("create_time"), grace_s=0.3)
                unclaimed = set(local_guard.list_embedding_origin_pids()) - before_pids
                detail = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", errors="replace").strip() if exc.stderr else "")
                return {"status": "error", "error_code": "OLE_CAPTURE_TIMEOUT", "timeout_s": timeout,
                        "files": [job["name"] for job in chunk], "detail": detail,
                        "cleanup": local_guard.cleanup_new_embedding_pids(before_pids, owned_pids=unclaimed)}
            if capture.returncode:
                if capture.returncode == 2 and capture.stdout.strip():
                    try:
                        failure = json.loads(capture.stdout)
                    except Exception:
                        failure = {"status": "error", "error_code": "OLE_CAPTURE_FAILED", "returncode": capture.returncode, "detail": capture.stdout.strip()}
                else:
                    failure = {"status": "error", "error_code": "OLE_CAPTURE_FAILED", "returncode": capture.returncode,
                               "detail": capture.stderr.strip() or capture.stdout.strip()}
                claim = local_guard.read_pid_claim(pid_file)
                if claim and claim.get("pid"):
                    local_guard.reap_claimed_pid(int(claim["pid"]), expected_create_time=claim.get("create_time"), grace_s=0.4)
                unclaimed = set(local_guard.list_embedding_origin_pids()) - before_pids
                if unclaimed:
                    failure["cleanup"] = local_guard.cleanup_new_embedding_pids(before_pids, owned_pids=unclaimed)
                return {**failure, "files": [job["name"] for job in chunk]}
        per_slide_panels: Dict[int, List[Dict[str, Any]]] = {}
        for item in tasks:
            stem = Path(captures[item["ro_opju"]]["stem"])
            preview = stem.with_suffix(".png")
            meta_file = stem.with_suffix(".meta.json")
            meta_info: Dict[str, Any] = {}
            if meta_file.is_file():
                try:
                    meta_info = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    meta_info = {}
            with Image.open(preview) as im:
                preview_w_px, preview_h_px = im.width, im.height
                aspect = preview_w_px / preview_h_px
            left, top, width, height = _fit_box(
                item["slot_left"],
                item["slot_top"],
                item["slot_w"],
                item["slot_h"],
                aspect=aspect,
                v_align=float(item.get("v_align", 0.5)),
            )
            slide = prs.slides[item["slide_index"] - 1]
            graphic = slide.shapes.add_ole_object(io.BytesIO(stem.with_suffix(".bin").read_bytes()), "Origin95.Graph",
                                                  Pt(left), Pt(top), Pt(width), Pt(height), icon_file=str(preview),
                                                  icon_width=Pt(width), icon_height=Pt(height))
            del graphic.element.xpath(".//p:oleObj")[0].attrib["showAsIcon"]
            graphic.name = item["label"]
            cap_text = str(item.get("caption_text") or "").strip()
            if cap_text:
                cap_h = float(item.get("cap_h", 20.0))
                cap_gap = float(item.get("cap_gap", 2.0))
                cap_top = max(float(item.get("header_floor", 34.0)), top - cap_h - cap_gap)
                cap_w = min(float(item.get("cap_max_w") or width), max(60.0, float(prs.slide_width.pt) - left - 8.0))
                _add_pptx_textbox(
                    slide,
                    cap_text,
                    left,
                    cap_top,
                    cap_w,
                    cap_h,
                    font_pt=float(item.get("caption_pt", caption_pt)),
                    bold=True,
                    v_anchor="bottom",
                )
            native_page_w = float(meta_info.get("page_width") or 0.0)
            scale_ref = native_page_w if native_page_w > 0.0 else float(preview_w_px)
            scale_factor = width / scale_ref if scale_ref > 0.0 else 0.0
            theme_sig = _extract_theme_signature(Path(item["config_path"])) if item.get("config_path") else None
            rec = {
                "source_opju": item["source_opju"],
                "label": item["label"],
                "layout": item["layout"],
                "slide_index": item["slide_index"],
                "ole_prog_id": "Origin95.Graph",
                "width_pt": round(width, 1),
                "height_pt": round(height, 1),
                "native_width_px": int(preview_w_px),
                "native_page_width": round(native_page_w, 3) if native_page_w > 0.0 else None,
                "scale_factor": round(scale_factor, 5),
                "theme_signature": theme_sig,
            }
            records.append(rec)
            per_slide_panels.setdefault(int(item["slide_index"]), []).append(rec)

        consistency_warnings: List[Dict[str, Any]] = []
        slide_consistency: List[Dict[str, Any]] = []
        for s_idx, panels_on_slide in sorted(per_slide_panels.items()):
            distinct_themes = []
            seen_theme_keys = set()
            for p_rec in panels_on_slide:
                sig = p_rec.get("theme_signature")
                if not sig:
                    continue
                t_key = (sig.get("style_preset", ""), sig.get("font_family", ""), sig.get("tick_direction", ""))
                if t_key not in seen_theme_keys:
                    seen_theme_keys.add(t_key)
                    distinct_themes.append({
                        "style_preset": t_key[0],
                        "font_family": t_key[1],
                        "tick_direction": t_key[2],
                    })
            if len(distinct_themes) > 1:
                consistency_warnings.append({
                    "code": "MIXED_SLIDE_THEME",
                    "slide": s_idx,
                    "themes": distinct_themes,
                    "message": "Multiple plotting themes/font styles mixed on the same slide; unify to a single theme (e.g. dft_mlip_nature, nature_editorial_open, or cell_joule_editorial).",
                })
            scales = [float(p_rec["scale_factor"]) for p_rec in panels_on_slide if float(p_rec.get("scale_factor") or 0.0) > 0.0]
            scale_ratio = (max(scales) / min(scales)) if len(scales) >= 2 and min(scales) > 0.0 else 1.0
            if len(scales) >= 2 and scale_ratio > 1.15:
                widths = [float(p_rec["width_pt"]) for p_rec in panels_on_slide]
                consistency_warnings.append({
                    "code": "MIXED_OLE_SCALE_FACTOR",
                    "slide": s_idx,
                    "scale_ratio": round(scale_ratio, 3),
                    "min_width_pt": round(min(widths), 1),
                    "max_width_pt": round(max(widths), 1),
                    "message": "OLE panels on this slide are scaled by >15% different factors, causing inconsistent visual font sizes; use equal-slot grid_1x3/grid_2x2 or match native canvas sizes.",
                })
            slide_consistency.append({
                "slide": s_idx,
                "panel_count": len(panels_on_slide),
                "distinct_theme_count": len(distinct_themes),
                "scale_ratio": round(scale_ratio, 3),
            })
        consistency_audit = {
            "status": "ok" if not consistency_warnings else "warning",
            "warning_count": len(consistency_warnings),
            "warnings": consistency_warnings,
            "slides": slide_consistency,
        }

        prs.save(str(staged))
        ooxml = _sanitize_pptx_ooxml(staged)
        eff_min_cap = min(12.0, caption_pt) if slide_mode == "grid_1x3" else max(12.0, caption_pt)
        layout_audit = _audit_layout_geometry(staged, min_caption_pt=eff_min_cap)
        expected_ole = previous_ole + len(tasks)
        if layout_audit["status"] != "ok" or layout_audit["ole_shape_count"] != expected_ole:
            return {"status": "error", "error_code": "PPTX_LAYOUT_AUDIT_FAILED", "expected_ole_count": expected_ole,
                    "layout_audit": layout_audit, "consistency_audit": consistency_audit}
        pptx_audit = vesta_bridge.audit_pptx_file(staged)
        # A same-volume move from the private work directory keeps its restrictive Windows ACL.
        publish = pptx_path.with_name(f".origin-publish-{uuid.uuid4().hex}.tmp")
        target = publish.open("xb")
        try:
            with target, staged.open("rb") as source:
                shutil.copyfileobj(source, target)
            publish.replace(pptx_path)
        finally:
            publish.unlink(missing_ok=True)
        if "file" in pptx_audit.get("audit", {}):
            pptx_audit["audit"]["file"] = str(pptx_path)

    return {"status": "ok", "pptx": str(pptx_path), "slide_mode": slide_mode, "slide_count": slide_count,
            "embedded_count": len(records), "embed_method": method, "batch_size": step,
            "batch_count": (len(queue) + step - 1) // step, "elapsed_s": round(time.monotonic() - started, 2),
            "ooxml_sanitize": ooxml, "layout_audit": layout_audit, "consistency_audit": consistency_audit,
            "embedded": records, "pptx_audit": pptx_audit}


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    if sys.argv[1:2] == ["--capture-origin"]:
        request = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        try:
            _capture_origin_graphs(request["jobs"], request["visible"])
        except local_guard.OriginStartError as exc:
            print(json.dumps(exc.result, ensure_ascii=False), flush=True)
            return 2
        return 0
    parser = argparse.ArgumentParser(description="Embed Origin .opju graphs into PowerPoint as editable OLE objects.")
    parser.add_argument("--opju", type=Path, nargs="*", default=[])
    parser.add_argument("--manifest", type=Path, default=None, help="Read verified PASS .opju paths from run_manifest.json")
    parser.add_argument("--pptx", type=Path, required=True)
    parser.add_argument("--graphs", nargs="*", default=[])
    parser.add_argument("--labels", nargs="*", default=[], help="Optional custom panel captions matching --opju order")
    parser.add_argument("--slide-mode", choices=["one_per_slide", "grid_1x2", "grid_1x3", "grid_2x2", "hero_left_1x2", "hero_top_2x1", "both"], default="one_per_slide")
    parser.add_argument("--deck-title", default="OriginSci Figure Overview")
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--caption-pt", type=float, default=14.0)
    parser.add_argument("--tag-style", choices=["nature", "science", "paren"], default="nature")
    parser.add_argument("--visible", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--append", action="store_true", help="Append slides to existing PPTX instead of overwriting")
    parser.add_argument("--allow-watermark", dest="allow_watermark", action="store_true", help="Allow embedding PNGs even if Origin Demo #00FFFF watermark is detected")
    args = parser.parse_args()

    opju_list: List[Path] = list(args.opju or [])
    labels_list: List[str] = list(args.labels or [])
    config_list: List[Optional[Path]] = [None] * len(opju_list)
    if args.manifest is not None:
        mf_res = local_guard.extract_pass_opjus_from_manifest(args.manifest)
        if mf_res.get("status") != "ok":
            print(json.dumps(mf_res, ensure_ascii=False, indent=2))
            return 2
        opju_list.extend(Path(p) for p in mf_res["opjus"])
        for cfg_s in (mf_res.get("configs") or []):
            config_list.append(Path(cfg_s) if cfg_s else None)
        if not labels_list:
            labels_list = list(mf_res.get("labels") or [])
    if not opju_list:
        print(json.dumps({"status": "error", "error_code": "NO_OPJU_INPUTS", "message": "Provide --opju or --manifest."}, ensure_ascii=False, indent=2))
        return 2

    before_procs = local_guard.list_automation_processes()
    res = embed_opjus_to_pptx(
        opju_paths=opju_list, pptx_path=args.pptx, graphs=args.graphs, slide_mode=args.slide_mode,
        deck_title=args.deck_title, visible=args.visible, dry_run=args.dry_run, batch_size=args.batch_size,
        caption_pt=args.caption_pt, labels=labels_list, append=args.append, config_paths=config_list, tag_style=args.tag_style, allow_watermark=args.allow_watermark,
    )
    after_procs = local_guard.list_automation_processes()
    leaked_origin = sorted(set(after_procs["origin_embedding_pids"]) - set(before_procs["origin_embedding_pids"]))
    leaked_ppt = sorted(set(after_procs["ppt_pids"]) - set(before_procs["ppt_pids"]))
    res["process_leak_audit"] = {
        "leaked_origin_embedding_pids": leaked_origin,
        "leaked_ppt_pids": leaked_ppt,
        "ok": (len(leaked_origin) == 0 and len(leaked_ppt) == 0),
    }
    if not res["process_leak_audit"]["ok"]:
        res["status"] = "error"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "ok" else 2

if __name__ == "__main__":
    sys.exit(main())
