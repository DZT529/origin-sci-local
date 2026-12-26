#!/usr/bin/env python3
"""In-session OriginPro .opju hygiene & polish helper (zero extra COM round-trips).

Runs right before `op.save(...)` inside the active Origin session:
1. Deletes empty default `Book1` (0 rows, unplotted) to save window quota on window-limited editions
   (e.g., Learning Edition 12-window cap).
2. Populates clean per-panel Column Long Names, Units (X vs Y separated properly), and Comments on
   plotted data workbooks (supporting both single-panel and multi-panel 2x2/grid projects).
3. Adds a native `GraphTitle` text object at top-center (using native page-dot coordinates) if the
   graph has no title object yet and the config provides a title.
4. Ensures both data workbooks and graphs are visible and tiled (`win -s T`) so opening `.opju`
   shows BOTH data tables and graphs.
5. Writes the polish summary (including `total_windows` and `learning_edition_safe_12win`) to
   `SCIORIGIN_POLISH_REPORT_FILE` when set so `parallel_runner.py` / `mcp/server.py` can surface it.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from sci_typography import format_origin_richtext
except Exception:
    def format_origin_richtext(text: str) -> str:
        return str(text or "")


def _sanitize_lt_str(text: str) -> str:
    r"""Sanitize dynamic text for LabTalk string literals while preserving Origin Rich Text escapes (, \i, \g, \+, \-)."""
    s = str(text or "").replace("\x00", "")
    s = s.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return s.replace('"', "'").strip()


def _norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _load_cfg(cfg_path: Optional[Path]) -> Dict[str, Any]:
    if cfg_path is None or not cfg_path.is_file():
        return {}
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _extract_project_meta(cfg: Dict[str, Any]) -> Dict[str, Any]:
    title = str(cfg.get("title") or "").strip()
    journal_spec = str(cfg.get("journal_spec") or "").strip()
    panel_list: List[Dict[str, str]] = []
    panel_by_key: Dict[str, Dict[str, str]] = {}

    panels = cfg.get("panels")
    if isinstance(panels, list):
        for idx, p in enumerate(panels):
            if not isinstance(p, dict):
                continue
            pid = str(p.get("panel_id") or f"panel_{idx + 1}").strip()
            ptitle = str(p.get("title") or "").strip()
            xa = p.get("x_axis") if isinstance(p.get("x_axis"), dict) else {}
            ya = p.get("y1_axis") if isinstance(p.get("y1_axis"), dict) else {}
            y2a = p.get("y2_axis") if isinstance(p.get("y2_axis"), dict) else {}
            item = {
                "panel_id": pid,
                "panel_title": ptitle,
                "x_label": str(xa.get("label") or "").strip(),
                "x_unit": str(xa.get("unit") or "").strip(),
                "x_rich_label": str(xa.get("origin_rich_label") or "").strip(),
                "y_label": str(ya.get("label") or "").strip(),
                "y_unit": str(ya.get("unit") or "").strip(),
                "y_rich_label": str(ya.get("origin_rich_label") or "").strip(),
                "y2_label": str(y2a.get("label") or "").strip(),
                "y2_unit": str(y2a.get("unit") or "").strip(),
            }
            panel_list.append(item)
            nk = _norm_key(pid)
            if nk:
                panel_by_key[nk] = item

    first_panel = panel_list[0] if panel_list else {
        "panel_id": "",
        "panel_title": "",
        "x_label": str(cfg.get("x_label") or "").strip(),
        "x_unit": "",
        "x_rich_label": "",
        "y_label": str(cfg.get("y_label") or "").strip(),
        "y_unit": "",
        "y_rich_label": "",
        "y2_label": str(cfg.get("y2_label") or "").strip(),
        "y2_unit": "",
    }
    # For multi-panel figures, prefer top-level project title; for single-panel, panel_title or title
    if len(panel_list) > 1:
        display_title = title.replace("_", " ") if title else first_panel["panel_title"]
    else:
        display_title = first_panel["panel_title"] or title.replace("_", " ")

    so = cfg.get("style_overrides") if isinstance(cfg.get("style_overrides"), dict) else {}
    leg_so = so.get("legend") if isinstance(so.get("legend"), dict) else {}
    axes_so = so.get("axes") if isinstance(so.get("axes"), dict) else {}
    legend_box = bool(leg_so.get("box", False))
    axes_frame = str(axes_so.get("frame") or "").strip().lower()
    return {
        "title": title,
        "display_title": display_title,
        "mode": str(cfg.get("mode") or "").strip(),
        "journal_spec": journal_spec,
        "output_dir": str(cfg.get("output_dir") or "").strip(),
        "subtle_grid": bool(cfg.get("subtle_grid", False)),
        "soft_ink": bool(cfg.get("soft_ink", False)),
        "style_architecture": str(cfg.get("style_architecture") or "").strip(),
        "legend_box": legend_box,
        "axes_frame": axes_frame,
        "canvas_aspect": str(cfg.get("canvas_aspect") or "standard").strip().lower(),
        "hide_title": bool(cfg.get("hide_title", False)),
        "semi_callout_lines": list(cfg.get("semi_callout_lines") or []),
        "semi_legend_lines": list(cfg.get("semi_legend_lines") or []),
        "semi_legend_pos": str(cfg.get("semi_legend_pos") or "").strip(),
        "axis_inc": dict(cfg.get("axis_inc") or {}),
        "highlight_bands": list(cfg.get("highlight_bands") or (panels[0].get("highlight_bands") if isinstance(panels, list) and panels and isinstance(panels[0], dict) else []) or []),
        "callouts": list(cfg.get("callouts") or (panels[0].get("callouts") if isinstance(panels, list) and panels and isinstance(panels[0], dict) else []) or []),
        "panels": panel_list,
        "panel_by_key": panel_by_key,
        "default_panel": first_panel,
    }


def _format_semi_axis_title(label: str, unit: str = "", bold: bool = True) -> str:
    """Format an axis title from JSON config into Origin rich text: bold, italic physics variables, upright subscripts, Greek mu."""
    s = str(label or "").strip()
    u = str(unit or "").strip()
    if u and (f"({u})" not in s) and (u not in s):
        s = f"{s} ({u})"
    if not s:
        return ""
    # Replace ASCII micro units with Origin Greek mu (\g(m))
    s = s.replace("uA/um", "\\g(m)A/\\g(m)m")
    s = s.replace("(uA)", "(\\g(m)A)").replace("(um)", "(\\g(m)m)")
    s = re.sub(r"\buA\b", r"\\g(m)A", s)
    s = re.sub(r"\bum\b", r"\\g(m)m", s)
    # Format single-letter physics quantities with subscript: V_GS -> \i(V)\-(GS), I_ds -> \i(I)\-(ds)
    s = re.sub(r"(?<![A-Za-z\\])([VIRTEJCGg])_([A-Za-z0-9]+)\b", r"\\i(\1)\\-(\2)", s)
    # Apply chemical/formula formatting for any remaining known tokens (e.g. HfO2 -> HfO\-(2))
    s = s.replace("HfO2", "HfO\\-(2)")
    if bold and not s.startswith("\\b("):
        s = f"\\b({s})"
    return s


def _polish_axis_title_obj(
    op: Any,
    gl: Any,
    obj_name: str,
    fsize: float,
    bold: bool = True,
    rgb: Tuple[int, int, int] = (0, 0, 0),
    font_name: str = "Arial",
    explicit_label: str = "",
    explicit_unit: str = "",
    layer_idx_1based: int = 1,
) -> None:
    """Force bold rich-text (from config label, NEVER expanding %(?X)/%(?Y) column names), proper Greek mu, larger font size, and color on XB / YL / YR."""
    try:
        gl.activate()
    except Exception:
        pass
    r, g, b = rgb
    txt_cmd = ""
    if explicit_label:
        fixed = _format_semi_axis_title(explicit_label, explicit_unit, bold=bold)
        if fixed:
            fixed_esc = fixed.replace('"', "'")
            txt_cmd = f'{obj_name}.text$ = "{fixed_esc}"; '
    gl.lt_exec(
        f'if (exist({obj_name}, 16)) {{ '
        f'{txt_cmd}'
        f'{obj_name}.font = font("{font_name}"); '
        f'{obj_name}.fsize = {fsize}; '
        f'{obj_name}.bold = {1 if bold else 0}; '
        f'{obj_name}.color = color({r}, {g}, {b}); '
        f'}};'
    )


def _match_panel_for_sheet(sheet_name: str, sheet_idx: int, meta: Dict[str, Any]) -> Dict[str, str]:
    sn = _norm_key(sheet_name)
    for pk, pmeta in (meta.get("panel_by_key") or {}).items():
        if pk and sn.startswith(pk):
            return pmeta
    panels = meta.get("panels") or []
    if 0 <= sheet_idx < len(panels):
        return panels[sheet_idx]
    return meta["default_panel"]


def _is_x_column(wks: Any, c_idx: int, cur_l: str) -> bool:
    try:
        axes = str(wks.cols_axis() or "")
        if c_idx < len(axes):
            return axes[c_idx].upper() == "X"
    except Exception:
        pass
    if cur_l.upper().endswith("_X") or cur_l.lower() in {"x", "category", "reaction coordinate"}:
        return True
    return False


def _write_report(report: Dict[str, Any]) -> None:
    report_path = os.environ.get("SCIORIGIN_POLISH_REPORT_FILE")
    if not report_path:
        return
    try:
        p = Path(report_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def polish_live_project(op: Any, cfg_path: Optional[Path] = None, save_path: Optional[Path] = None) -> Dict[str, Any]:
    """Polish currently open Origin project in-memory right before op.save()."""
    cfg_data = _load_cfg(cfg_path)
    meta = _extract_project_meta(cfg_data)
    deleted_empty: List[str] = []
    updated_cols = 0
    non_empty_books: List[str] = []
    polished_sheets: List[str] = []
    graph_names: List[str] = []
    added_titles: List[str] = []

    try:
        app = getattr(getattr(op, "po", None), "_app", None)
        if app is None:
            res = {"polished": False, "reason": "no_app"}
            _write_report(res)
            return res

        # 1. Inspect workbooks: remove empty default Book1, backfill per-panel Units & Comments
        wb_names: List[str] = []
        try:
            for i in range(app.WorksheetPages.Count):
                wb_names.append(app.WorksheetPages(i).Name)
        except Exception:
            pass

        global_sheet_idx = 0
        for wb_name in wb_names:
            try:
                wb = op.find_book("w", wb_name)
                if wb is None:
                    continue
                total_rows = 0
                for wks in wb:
                    try:
                        total_rows += int(wks.rows)
                    except Exception:
                        pass
                if total_rows == 0 and wb_name.lower() == "book1" and len(wb_names) > 1:
                    op.lt_exec(f'win -c "{wb_name}";')
                    deleted_empty.append(wb_name)
                    continue

                if total_rows > 0:
                    non_empty_books.append(wb_name)
                    for wks in wb:
                        sname = str(getattr(wks, "name", "") or f"sheet_{global_sheet_idx}")
                        pmeta = _match_panel_for_sheet(sname, global_sheet_idx, meta)
                        global_sheet_idx += 1
                        polished_sheets.append(f"{wb_name}!{sname}")

                        ncols = int(getattr(wks, "cols", 0) or 0)
                        y_col_seen = 0
                        for c_idx in range(ncols):
                            try:
                                cur_l = str(wks.get_label(c_idx, "L") or "").strip()
                                cur_u = str(wks.get_label(c_idx, "U") or "").strip()
                                cur_c = str(wks.get_label(c_idx, "C") or "").strip()
                                is_x = _is_x_column(wks, c_idx, cur_l)
                                if is_x:
                                    # Extract series name from programmatic "<Series>_X" and sync Long Name with X axis title
                                    series_hint = cur_l[:-2].strip() if cur_l.endswith("_X") else (cur_c or cur_l)
                                    if pmeta["x_label"]:
                                        wks.set_label(c_idx, pmeta["x_label"], "L")
                                        updated_cols += 1
                                    if pmeta["x_unit"]:
                                        wks.set_label(c_idx, pmeta["x_unit"], "U")
                                        updated_cols += 1
                                    if series_hint and series_hint != pmeta["x_label"]:
                                        wks.set_label(c_idx, series_hint, "C")
                                        updated_cols += 1
                                else:
                                    use_y2 = bool(pmeta.get("y2_label")) and y_col_seen >= 1
                                    y_col_seen += 1
                                    eff_yl = pmeta["y2_label"] if use_y2 else pmeta["y_label"]
                                    eff_yu = pmeta["y2_unit"] if use_y2 else pmeta["y_unit"]
                                    # Sync Y Long Name with Y1/Y2 axis title and place series name cleanly into Comments
                                    series_hint = cur_l if (cur_l and cur_l != eff_yl) else cur_c
                                    if eff_yl:
                                        wks.set_label(c_idx, eff_yl, "L")
                                        updated_cols += 1
                                    if eff_yu:
                                        wks.set_label(c_idx, eff_yu, "U")
                                        updated_cols += 1
                                    if series_hint:
                                        wks.set_label(c_idx, series_hint, "C")
                                        updated_cols += 1
                            except Exception:
                                pass
                        try:
                            wks.lt_exec("wks.colwidth = 16;")
                        except Exception:
                            pass
            except Exception:
                pass

        # 2. Collect graphs, purge empty 0-plot default graphs (e.g. blank Graph2), and add GraphTitle if needed
        def _count_graph_plots(gp_obj: Any) -> int:
            if gp_obj is None:
                return 0
            total = 0
            try:
                for layer in gp_obj:
                    n_p = 0
                    try:
                        n_p = len(layer.plot_list())
                    except Exception:
                        pass
                    try:
                        n_c = int(layer.obj.DataPlots.Count)
                        if n_c > n_p:
                            n_p = n_c
                    except Exception:
                        pass
                    total += n_p
            except Exception:
                pass
            return total

        raw_graph_names: List[str] = []
        try:
            for i in range(app.GraphPages.Count):
                raw_graph_names.append(app.GraphPages(i).Name)
        except Exception:
            pass

        graph_plot_counts: Dict[str, int] = {}
        for gn in raw_graph_names:
            try:
                graph_plot_counts[gn] = _count_graph_plots(op.find_graph(gn))
            except Exception:
                graph_plot_counts[gn] = 0

        has_non_empty_graph = any(cnt > 0 for cnt in graph_plot_counts.values())
        for gn in raw_graph_names:
            if has_non_empty_graph and graph_plot_counts.get(gn, 0) == 0:
                try:
                    op.lt_exec(f'win -c "{gn}";')
                    deleted_empty.append(gn)
                    continue
                except Exception:
                    pass
            graph_names.append(gn)

        if meta["display_title"] and graph_names:
            title_txt = meta["display_title"].replace('"', "'")
            is_multi_panel = len(meta.get("panels") or []) > 1
            for gname in graph_names:
                try:
                    gp = op.find_graph(gname)
                    layer_count = len(gp) if gp is not None else 0
                except Exception:
                    gp = None
                    layer_count = 0
                try:
                    has_existing = int(
                        app.LT_evaluate(
                            f'exist({gname}!GraphTitle, 16) + exist({gname}!PnlTitle1, 16) + exist({gname}!GridTag1, 16)'
                        )
                    )
                except Exception:
                    has_existing = 0

                # Always ensure Graph Page Long Name reflects the human-readable title
                try:
                    op.lt_exec(f'win -a "{gname}"; page.longname$ = "{title_txt}";')
                except Exception:
                    pass

                # Chart grammar already owns visible titles in the exported graph.
                if meta["mode"] != "chart_grammar" and not is_multi_panel and layer_count == 1 and not has_existing and not meta.get("hide_title", False):
                    try:
                        gl = gp[0]
                        if gl is not None:
                            rich_title = format_origin_richtext(title_txt).replace('"', "'")
                            fsize = 17 if meta["journal_spec"] == "presentation_4_3" else 10
                            ink_cmd = "GraphTitle.color = color(31, 36, 43); " if meta.get("soft_ink") else ""
                            gl.lt_exec(
                                f'label -s -n GraphTitle "\\b({rich_title})"; '
                                f'GraphTitle.fsize = {fsize}; '
                                f'GraphTitle.font = font("Arial"); '
                                f'{ink_cmd}'
                                f'GraphTitle.attach = 1; '
                                f'GraphTitle.anchor = 1; '
                                f'GraphTitle.left = page.width * 0.50 - GraphTitle.width * 0.5; '
                                f'GraphTitle.top = page.height * 0.0180;'
                            )
                            added_titles.append(gname)
                    except Exception:
                        pass

        # 2b. Optional subtle dashed background grid (applied to all layers in single or multi-panel graphs)
        if meta.get("subtle_grid") and graph_names:
            for gname in graph_names:
                try:
                    gp = op.find_graph(gname)
                    if gp is not None:
                        for gl in gp:
                            try:
                                gl.lt_exec(
                                    "layer.x.grid.show = 1; "
                                    "layer.x.grid.majorColor = color(220, 225, 232); "
                                    "layer.x.grid.majorWidth = 0.6; "
                                    "layer.x.grid.majorStyle = 2; "
                                    "layer.y.grid.show = 1; "
                                    "layer.y.grid.majorColor = color(220, 225, 232); "
                                    "layer.y.grid.majorWidth = 0.6; "
                                    "layer.y.grid.majorStyle = 2;"
                                )
                            except Exception:
                                pass
                except Exception:
                    pass

        # 2c. Optional soft charcoal editorial ink (#1F242B) applied to all layers
        if meta.get("soft_ink") and graph_names:
            for gname in graph_names:
                try:
                    gp = op.find_graph(gname)
                    if gp is not None:
                        for gl in gp:
                            try:
                                gl.lt_exec(
                                    "layer.x.color = color(31, 36, 43); "
                                    "layer.y.color = color(31, 36, 43); "
                                    "layer.x.label.color = color(31, 36, 43); "
                                    "layer.y.label.color = color(31, 36, 43); "
                                    "if (exist(xb, 16)) { xb.color = color(31, 36, 43); }; "
                                    "if (exist(yl, 16)) { yl.color = color(31, 36, 43); };"
                                )
                            except Exception:
                                pass
                except Exception:
                    pass

        # 2d. Structural Style Architecture Engine (100% pure-white publication backgrounds; frameless legends; 6 distinct top-journal designs)
        arch = str(meta.get("style_architecture") or "").strip()
        arch_applied = ""
        is_ppt = (meta.get("journal_spec") == "presentation_4_3")
        is_horiz = str(meta.get("mode") or "").lower() in ("dumbbell_slope_plot", "forest_ci", "forest_ci_plot")
        leg_fs = 19.0 if is_ppt else (8.5 if is_horiz else 9.5)
        title_fs = 18 if is_ppt else 10
        arch_lw_open = "1.8" if is_ppt else "0.85"
        arch_lw_serif = "1.8" if is_ppt else "0.9"
        arch_bold = 1 if is_ppt else 0
        if arch and graph_names:
            for gname in graph_names:
                try:
                    gp = op.find_graph(gname)
                    if gp is None:
                        continue
                    op.lt_exec(f'win -a "{gname}"; page.color = color(255, 255, 255);')
                    if arch == "nature_editorial_open":
                        lw_ed = "1.4" if is_ppt else "0.9"
                        leg_ed = "18.0" if is_ppt else "7.5"
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.frame = 0; "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x2.showAxes = 0; layer.y2.showAxes = 0; "
                                "layer.x.color = color(34, 34, 34); layer.y.color = color(34, 34, 34); "
                                f"layer.x.thickness = {lw_ed}; layer.y.thickness = {lw_ed}; "
                                "layer.x.ticks = 1; layer.y.ticks = 1; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                + ("" if is_ppt else "if (layer.x.label.fsize < 7.5) { layer.x.label.fsize = 7.5; }; if (layer.y.label.fsize < 7.5) { layer.y.label.fsize = 7.5; }; ") +
                                "layer.x.label.color = color(51, 65, 85); layer.y.label.color = color(51, 65, 85); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(30, 41, 59); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(30, 41, 59); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {leg_ed}; Legend.linespace = 85; Legend.color = color(30, 41, 59); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(15, 23, 42); }};"
                            )
                        arch_applied = arch
                    elif arch == "cell_joule_editorial":
                        lw_cj = "1.55" if is_ppt else "0.9"
                        leg_cj = "18.0" if is_ppt else "7.6"
                        grid_cj = (
                            "layer.x.grid.show = 1; layer.x.grid.majorColor = color(230, 234, 240); "
                            "layer.x.grid.majorStyle = 0; layer.x.grid.majorWidth = 0.5; layer.y.grid.show = 0; "
                            if is_horiz else
                            "layer.x.grid.show = 0; layer.y.grid.show = 1; layer.y.grid.majorColor = color(230, 234, 240); "
                            "layer.y.grid.majorStyle = 0; layer.y.grid.majorWidth = 0.5; "
                        )
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.frame = 0; "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x2.showAxes = 0; layer.y2.showAxes = 0; "
                                "layer.x.color = color(38, 45, 56); layer.y.color = color(38, 45, 56); "
                                f"layer.x.thickness = {lw_cj}; layer.y.thickness = {lw_cj}; "
                                "layer.x.ticks = 1; layer.y.ticks = 1; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                + grid_cj +
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                + ("" if is_ppt else "if (layer.x.label.fsize < 7.5) { layer.x.label.fsize = 7.5; }; if (layer.y.label.fsize < 7.5) { layer.y.label.fsize = 7.5; }; ") +
                                "layer.x.label.color = color(51, 65, 85); layer.y.label.color = color(51, 65, 85); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(30, 41, 59); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(30, 41, 59); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {leg_cj}; Legend.linespace = 88; Legend.color = color(30, 41, 59); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(15, 23, 42); }};"
                            )
                        arch_applied = arch
                    elif arch in ("nature_open_minimal", "nature_direct_label"):
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.frame = 0; "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(31, 36, 43); layer.y.color = color(31, 36, 43); "
                                f"layer.x.thickness = {arch_lw_open}; layer.y.thickness = {arch_lw_open}; "
                                "layer.x.ticks = 1; layer.y.ticks = 1; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                f"layer.x.label.bold = {arch_bold}; layer.y.label.bold = {arch_bold}; "
                                "layer.x.label.color = color(31, 36, 43); layer.y.label.color = color(31, 36, 43); "
                                f"if (exist(xb, 16)) {{ xb.font = font(\"Arial\"); xb.bold = {arch_bold}; xb.color = color(31, 36, 43); }}; "
                                f"if (exist(yl, 16)) {{ yl.font = font(\"Arial\"); yl.bold = {arch_bold}; yl.color = color(31, 36, 43); }}; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.bold = {arch_bold}; Legend.fsize = {leg_fs}; Legend.linespace = 82; Legend.color = color(31, 36, 43); Legend.background = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(31, 36, 43); }};"
                            )
                        arch_applied = arch
                    elif arch in ("science_crisp_box", "science_jewel_box"):
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                "layer.x.color = color(24, 28, 34); layer.y.color = color(24, 28, 34); "
                                f"layer.x.thickness = {arch_lw_open}; layer.y.thickness = {arch_lw_open}; "
                                "layer.x.ticks = 2; layer.y.ticks = 2; "
                                "layer.x2.ticks = 2; layer.y2.ticks = 2; "
                                "layer.x.minorTicks = 2; layer.y.minorTicks = 2; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                f"layer.x.label.bold = {arch_bold}; layer.y.label.bold = {arch_bold}; "
                                f"if (exist(xb, 16)) {{ xb.font = font(\"Arial\"); xb.bold = {arch_bold}; }}; "
                                f"if (exist(yl, 16)) {{ yl.font = font(\"Arial\"); yl.bold = {arch_bold}; }}; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.bold = {arch_bold}; Legend.fsize = {leg_fs}; Legend.linespace = 82; Legend.background = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; }};"
                            )
                        arch_applied = arch
                    elif arch == "aps_prl_serif":
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                f"layer.x.thickness = {arch_lw_serif}; layer.y.thickness = {arch_lw_serif}; "
                                "layer.x.ticks = 2; layer.y.ticks = 2; "
                                "layer.x2.ticks = 2; layer.y2.ticks = 2; "
                                "layer.x.minorTicks = 2; layer.y.minorTicks = 2; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Times New Roman\"); layer.y.label.font = font(\"Times New Roman\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "if (exist(xb, 16)) { xb.font = font(\"Times New Roman\"); xb.bold = 0; }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Times New Roman\"); yl.bold = 0; }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Times New Roman\"); Legend.bold = {arch_bold}; Legend.fsize = {leg_fs}; Legend.linespace = 82; Legend.background = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Times New Roman\"); GraphTitle.fsize = {title_fs}; }};"
                            )
                        arch_applied = arch
                    elif arch == "cell_lancet_tufte":
                        # Tufte / Cell / Lancet magazine editorial: pure white, bottom spine ONLY (no left/top/right spine), ultra-light horizontal guide lines, frameless legend
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 0; "
                                "layer.x.color = color(58, 66, 76); "
                                "layer.x.thickness = 0.9; "
                                "layer.x.ticks = 1; layer.y.ticks = 0; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                "layer.x.grid.show = 0; "
                                "layer.y.grid.show = 1; layer.y.grid.majorColor = color(226, 230, 236); "
                                "layer.y.grid.majorStyle = 0; layer.y.grid.majorWidth = 0.55; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "layer.x.label.color = color(58, 66, 76); layer.y.label.color = color(86, 94, 106); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.bold = 0; xb.color = color(38, 44, 52); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.bold = 0; yl.color = color(38, 44, 52); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.bold = {arch_bold}; Legend.fsize = {leg_fs}; Legend.linespace = 82; Legend.color = color(38, 44, 52); Legend.background = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(31, 36, 43); }};"
                            )
                        arch_applied = arch
                    elif arch in ("adv_mater_editorial", "nature_energy_clean", "cell_hgrid_clean", "editorial_economist", "seaborn_modern_grid"):
                        # Pure white + clean open-L + ultra-light grid (vertical for horizontal charts, horizontal otherwise) + 100% frameless legend
                        lw = "1.8" if is_ppt else ("1.0" if arch == "adv_mater_editorial" else "0.85")
                        grid_cmd = (
                            "layer.x.grid.show = 1; layer.x.grid.majorColor = color(230, 234, 240); "
                            "layer.x.grid.majorStyle = 0; layer.x.grid.majorWidth = 0.5; "
                            "layer.y.grid.show = 0; "
                            if is_horiz
                            else
                            "layer.x.grid.show = 0; "
                            "layer.y.grid.show = 1; layer.y.grid.majorColor = color(230, 234, 240); "
                            "layer.y.grid.majorStyle = 0; layer.y.grid.majorWidth = 0.5; "
                        )
                        for gl in gp:
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.frame = 0; "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(42, 48, 56); layer.y.color = color(42, 48, 56); "
                                f"layer.x.thickness = {lw}; layer.y.thickness = {lw}; "
                                "layer.x.ticks = 1; layer.y.ticks = 1; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                + grid_cmd +
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "layer.x.label.color = color(42, 48, 56); layer.y.label.color = color(42, 48, 56); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.bold = 0; xb.color = color(42, 48, 56); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.bold = 0; yl.color = color(42, 48, 56); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.bold = {arch_bold}; Legend.fsize = {leg_fs}; Legend.linespace = 82; Legend.color = color(42, 48, 56); Legend.background = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(42, 48, 56); }};"
                            )
                        arch_applied = arch
                    elif arch in ("semi_ref1_ieee_compact", "semi_ref2_nature_elec", "semi_iedm_vlsi_bench", "semi_apl_jap_clean"):
                        is_dual_y = (not is_multi_panel) and (len(gp) > 1)
                        ax_inc = meta.get("axis_inc") or {}
                        ax_title_fs = 23.0 if is_ppt else 13.5
                        tk_fs = 19.0 if is_ppt else 11.0
                        semi_leg_fs = 17.5 if is_ppt else 9.5
                        semi_title_fs = 18.0 if is_ppt else 11.5
                        if arch == "semi_ref1_ieee_compact":
                            lw = "2.0" if is_ppt else "1.05"
                            tk_code = 2
                            tk_y2_code = 10
                            tk_top = 0
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                            leg_bold = 0
                        elif arch == "semi_ref2_nature_elec":
                            lw = "2.0" if is_ppt else "1.45"
                            tk_code = 1
                            tk_y2_code = 5
                            tk_top = 0
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                            leg_bold = 1
                        elif arch == "semi_iedm_vlsi_bench":
                            lw = "2.0" if is_ppt else "1.25"
                            tk_code = 5
                            tk_y2_code = 5
                            tk_top = 5
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                            leg_bold = 0
                        else:
                            lw = "2.0" if is_ppt else "1.0"
                            tk_code = 5
                            tk_y2_code = 5
                            tk_top = 5
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                            leg_bold = 0

                        r, g, b = ink_rgb
                        grid_cmd = (
                            "layer.x.grid.show = 1; layer.x.grid.majorColor = color(216, 220, 226); "
                            "layer.x.grid.majorStyle = 2; layer.x.grid.majorWidth = 0.5; "
                            "layer.y.grid.show = 1; layer.y.grid.majorColor = color(216, 220, 226); "
                            "layer.y.grid.majorStyle = 2; layer.y.grid.majorWidth = 0.5; "
                            if show_grid else
                            "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                        )
                        semi_leg_pos = str(meta.get("semi_legend_pos") or "").strip().lower()
                        if is_dual_y:
                            if semi_leg_pos == "above_top_right":
                                dual_geom = "layer.unit = 1; layer.left = 17; layer.width = 58; layer.top = 21; layer.height = 60; "
                            else:
                                dual_geom = "layer.unit = 1; layer.left = 17; layer.width = 58; layer.top = 12; layer.height = 68; "
                        elif is_horiz:
                            dual_geom = ""
                        else:
                            dual_geom = "layer.unit = 1; layer.left = 17.5; layer.top = 5.0; layer.width = 77.5; layer.height = 71.5; " if is_ppt else "layer.unit = 1; layer.left = 18; layer.width = 74; layer.top = 13; layer.height = 67; "
                        inc_x_cmd = f"layer.x.inc = {ax_inc['x']}; " if "x" in ax_inc else ""
                        inc_y_cmd = f"layer.y.inc = {ax_inc['y']}; " if "y" in ax_inc else ""
                        inc_y2_cmd = f"layer.y.inc = {ax_inc['y2']}; " if "y2" in ax_inc else ""
                        p_meta = meta.get("default_panel") or {}

                        for li, gl in enumerate(gp):
                            is_overlay = is_dual_y and (li > 0)
                            op.lt_exec(f"page.active = {li + 1};")
                            if is_overlay:
                                gl.lt_exec(
                                    dual_geom +
                                    f"layer.y.color = color({r}, {g}, {b}); layer.y2.color = color({r}, {g}, {b}); "
                                    f"layer.y.thickness = {lw}; layer.y2.thickness = {lw}; "
                                    f"layer.y.ticks = 0; layer.y2.ticks = {tk_y2_code}; "
                                    "layer.y2.minorTicks = 8; "
                                    "layer.y2.label.font = font(\"Arial\"); layer.y2.label.bold = 1; "
                                    f"layer.y2.label.fsize = {tk_fs}; layer.y2.label.color = color({r}, {g}, {b}); "
                                    "layer.y2.label.numFormat = 2; "
                                    + inc_y2_cmd
                                )
                                _polish_axis_title_obj(
                                    op, gl, "yr", ax_title_fs, bold=True, rgb=ink_rgb, font_name="Arial",
                                    explicit_label=p_meta.get("y2_label", ""), explicit_unit=p_meta.get("y2_unit", ""),
                                    layer_idx_1based=li + 1,
                                )
                                # Ensure yr stays cleanly inside right margin without clipping
                                gl.lt_exec(f"page.active = {li + 1}; if (exist(yr, 16)) {{ yr.color = color({r}, {g}, {b}); yr.left = page.width * 0.90; }};")
                            else:
                                gl.lt_exec(
                                    "layer.color = color(255, 255, 255); "
                                    + dual_geom +
                                    "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                    f"layer.x.color = color({r}, {g}, {b}); layer.y.color = color({r}, {g}, {b}); "
                                    f"layer.x.thickness = {lw}; layer.y.thickness = {lw}; "
                                    f"layer.x.ticks = {tk_code}; layer.y.ticks = {tk_code}; "
                                    f"layer.x2.ticks = {tk_top}; layer.y2.ticks = {0 if is_dual_y else tk_top}; "
                                    + grid_cmd +
                                    "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                    "layer.x.label.bold = 1; layer.y.label.bold = 1; "
                                    f"layer.x.label.fsize = {tk_fs}; layer.y.label.fsize = {tk_fs}; "
                                    f"layer.x.label.color = color({r}, {g}, {b}); layer.y.label.color = color({r}, {g}, {b}); "
                                    "layer.x.label.rotate = 0; "
                                    + inc_x_cmd + inc_y_cmd +
                                    f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.bold = {leg_bold}; Legend.fsize = {semi_leg_fs}; Legend.linespace = 85; Legend.color = color({r}, {g}, {b}); Legend.background = 0; }}; "
                                    f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {semi_title_fs}; GraphTitle.color = color({r}, {g}, {b}); }};"
                                )
                                _polish_axis_title_obj(
                                    op, gl, "xb", ax_title_fs, bold=True, rgb=ink_rgb, font_name="Arial",
                                    explicit_label=p_meta.get("x_label", ""), explicit_unit=p_meta.get("x_unit", ""),
                                    layer_idx_1based=li + 1,
                                )
                                _polish_axis_title_obj(
                                    op, gl, "yl", ax_title_fs, bold=True, rgb=ink_rgb, font_name="Arial",
                                    explicit_label=p_meta.get("y_label", ""), explicit_unit=p_meta.get("y_unit", ""),
                                    layer_idx_1based=li + 1,
                                )

                                # Optional custom native Origin frameless Legend (uses \l(1), \l(1.2), \l(2.2) real plot symbols — ZERO raw escape text!)
                                semi_leg_lines = meta.get("semi_legend_lines") or []
                                if semi_leg_lines:
                                    joined_leg = "%(CRLF)".join(str(x).replace('"', "'") for x in semi_leg_lines)
                                    leg_fsize_use = 12.5 if is_ppt else 9.0
                                    if semi_leg_pos == "above_top_right":
                                        leg_left = "page.width * 0.46"
                                        leg_top = "page.height * 0.015"
                                        leg_fsize_use = 11.5 if is_ppt else 8.0
                                    elif semi_leg_pos == "inside_top_right":
                                        leg_left = "page.width * 0.56"
                                        leg_top = "page.height * 0.16"
                                    else:
                                        leg_left = "page.width * 0.20" if is_dual_y else "page.width * 0.21"
                                        leg_top = "page.height * 0.16"
                                    gl.lt_exec(
                                        f'if (exist(Legend, 16)) {{ label -r Legend; }}; '
                                        f'if (exist(SemiLeg, 16)) {{ label -r SemiLeg; }}; '
                                        f'label -s -n SemiLeg "{joined_leg}"; '
                                        f'SemiLeg.font = font("Arial"); '
                                        f'SemiLeg.bold = {leg_bold}; '
                                        f'SemiLeg.fsize = {leg_fsize_use}; '
                                        f'SemiLeg.linespace = 82; '
                                        f'SemiLeg.color = color({r}, {g}, {b}); '
                                        f'SemiLeg.background = 0; '
                                        f'SemiLeg.attach = 1; '
                                        f'SemiLeg.anchor = 1; '
                                        f'SemiLeg.left = {leg_left}; '
                                        f'SemiLeg.top = {leg_top};'
                                    )
                                    if semi_leg_pos == "above_top_right":
                                        gl.lt_exec(
                                            f'if (exist(GraphTitle, 16)) {{ '
                                            f'GraphTitle.left = page.width * 0.17; '
                                            f'GraphTitle.top = page.height * 0.08; '
                                            f'}};'
                                        )

                                # Optional clean plain-text frameless callout (e.g. Ref 2b family sweep — NEVER uses invalid \c(#RRGGBB) or nested \b())
                                callout_lines = meta.get("semi_callout_lines") or []
                                if callout_lines:
                                    rich_lines = []
                                    for ln in callout_lines:
                                        t = str(ln.get("text") if isinstance(ln, dict) else ln).replace('"', "'")
                                        t = t.replace("\u25b3", "\\g(D)").replace("\u25cb", "o").replace("\u2014", "--")
                                        rich_lines.append(t)
                                    joined = "%(CRLF)".join(rich_lines)
                                    left_frac = 0.21 if is_dual_y else 0.21
                                    gl.lt_exec(
                                        f'if (exist(SemiNote, 16)) {{ label -r SemiNote; }}; '
                                        f'label -s -n SemiNote "{joined}"; '
                                        f'SemiNote.font = font("Arial"); '
                                        f'SemiNote.bold = 1; '
                                        f'SemiNote.fsize = {semi_leg_fs}; '
                                        f'SemiNote.color = color({r}, {g}, {b}); '
                                        f'SemiNote.linespace = 90; '
                                        f'SemiNote.background = 0; '
                                        f'SemiNote.attach = 1; '
                                        f'SemiNote.anchor = 1; '
                                        f'SemiNote.left = page.width * {left_frac}; '
                                        f'SemiNote.top = page.height * 0.16;'
                                    )
                        op.lt_exec("page.active = 1;")
                        arch_applied = arch
                except Exception:
                    pass

        # 2c-bis. Enforce frameless legend, open_l frame, expanded single-panel PPT plot area, and rich axis labels
        legend_polished = False
        is_ppt_page = str(meta.get("journal_spec") or "").lower().startswith("presentation")
        axes_frame = str(meta.get("axes_frame") or "").strip().lower()
        panels_meta = meta.get("panels") or []
        is_multi_panel = len(panels_meta) > 1
        first_p = panels_meta[0] if (len(panels_meta) == 1 and isinstance(panels_meta[0], dict)) else {}
        cfg_y_lbl = str(first_p.get("y_label") or "").strip()
        cfg_y_unit = str(first_p.get("y_unit") or "").strip()
        cfg_y_rich = str(first_p.get("y_rich_label") or "").strip()
        cfg_x_rich = str(first_p.get("x_rich_label") or "").strip()
        full_y_title = f"{cfg_y_lbl} ({cfg_y_unit})" if (cfg_y_lbl and cfg_y_unit and f"({cfg_y_unit})" not in cfg_y_lbl) else cfg_y_lbl
        if graph_names:
            for gname in graph_names:
                try:
                    gp = op.find_graph(gname)
                    if gp is not None:
                        for li, gl in enumerate(gp):
                            try:
                                if not meta.get("legend_box", False):
                                    gl.lt_exec("if (exist(Legend, 16)) { Legend.background = 0; Legend.frame = 0; };")
                                    legend_polished = True
                                # Enforce harmonized visual skeleton (2.2pt crisp black frame, unified Legend fsize, pure black bold ink)
                                # Note: Origin 2025b LabTalk text objects (xb/yl/Legend) do NOT support .bold; bolding requires \b(...) markup.
                                is_dual_y_graph = (not is_multi_panel) and (len(gp) == 2)
                                _editorial_archs = {
                                    "aps_prl_serif", "nature_editorial_open", "cell_joule_editorial",
                                    "nature_open_minimal", "nature_direct_label", "science_crisp_box",
                                    "science_jewel_box", "cell_lancet_tufte", "adv_mater_editorial",
                                    "nature_energy_clean", "cell_hgrid_clean", "editorial_economist", "seaborn_modern_grid",
                                }
                                _hgrid_archs = {
                                    "cell_joule_editorial", "cell_lancet_tufte", "adv_mater_editorial",
                                    "nature_energy_clean", "cell_hgrid_clean", "editorial_economist", "seaborn_modern_grid",
                                }
                                if arch not in _editorial_archs and not meta.get("soft_ink"):
                                    # Visual Weight Guard: frame (1.8pt PPT / 1.0pt journal) stays slimmer than data curves (3.4pt / 1.8pt)
                                    frame_lw = "1.8" if is_ppt_page else "1.0"
                                    uni_leg_fs = "19.0" if is_ppt_page else "9.5"
                                    if is_dual_y_graph and li == 1:
                                        # Preserve right-Y color on overlay layer; only harmonize thickness
                                        gl.lt_exec(
                                            f"layer.y2.thickness = {frame_lw}; "
                                            "layer.y2.label.bold = 1;"
                                        )
                                    else:
                                        gl.lt_exec(
                                            f"layer.x.thickness = {frame_lw}; layer.y.thickness = {frame_lw}; "
                                            f"layer.x2.thickness = {frame_lw}; layer.y2.thickness = {frame_lw}; "
                                            "layer.x.color = color(0, 0, 0); layer.y.color = color(0, 0, 0); "
                                            "layer.x2.color = color(0, 0, 0); layer.y2.color = color(0, 0, 0); "
                                            "layer.x.label.bold = 1; layer.y.label.bold = 1; "
                                            "layer.x.label.color = color(0, 0, 0); layer.y.label.color = color(0, 0, 0); "
                                            "if (exist(xb, 16)) { xb.color = color(0, 0, 0); }; "
                                            "if (exist(yl, 16)) { yl.color = color(0, 0, 0); }; "
                                            f"if (exist(Legend, 16)) {{ Legend.color = color(0, 0, 0); Legend.fsize = {uni_leg_fs}; }};"
                                        )
                                    # Symmetric dual-Y color binding: match left Y axis (ticks + spine + title) to y1 curve color
                                    if is_dual_y_graph and li == 0:
                                        try:
                                            y1_hex = ""
                                            for _p in (cfg_data.get("panels") or []):
                                                for _ly in (_p.get("layers") or []):
                                                    if str(_ly.get("y_axis") or "y1").lower() == "y1":
                                                        _ss = _ly.get("series") or []
                                                        if _ss and _ss[0].get("color"):
                                                            y1_hex = str(_ss[0]["color"]).strip().lstrip("#")
                                                            break
                                            if len(y1_hex) == 6:
                                                r1, g1, b1 = int(y1_hex[0:2], 16), int(y1_hex[2:4], 16), int(y1_hex[4:6], 16)
                                                gl.lt_exec(
                                                    f"layer.y.color = color({r1}, {g1}, {b1}); "
                                                    f"layer.y.label.color = color({r1}, {g1}, {b1}); "
                                                    f"if (exist(yl, 16)) {{ yl.color = color({r1}, {g1}, {b1}); }};"
                                                )
                                            # Ensure X axis title retains unit on dual-Y graphs (e.g. Temperature (K))
                                            _xp = (cfg_data.get("panels") or [{}])[0].get("x_axis") or {}
                                            _xl, _xu = str(_xp.get("label") or "").strip(), str(_xp.get("unit") or "").strip()
                                            if _xl and _xu and f"({_xu})" not in _xl:
                                                _full_x = f"{_xl} ({_xu})".replace('"', "'")
                                                gl.lt_exec(f'if (exist(xb, 16)) {{ xb.text$ = "\\b({_full_x})"; }};')
                                        except Exception:
                                            pass
                                    legend_polished = True
                                # Always ensure zero background grid unless user explicitly sets subtle_grid=True or uses a horizontal-guide editorial architecture
                                if not meta.get("subtle_grid") and arch not in _hgrid_archs:
                                    gl.lt_exec("layer.x.grid.show = 0; layer.y.grid.show = 0;")
                                if meta.get("hide_title", False):
                                    gl.lt_exec("if (exist(GraphTitle, 16)) { del GraphTitle; };")
                                    legend_polished = True
                                mode_lc = str(meta.get("mode") or "").lower()
                                if mode_lc == "matrix_heatmap":
                                    # Keep clean right clearance so colorbar title never crowds tick numbers
                                    gl.lt_exec("if (exist(SPECTRUM1, 16)) { SPECTRUM1.fsize = 12; SPECTRUM1.title.fsize = 14; };")
                                    legend_polished = True
                                elif mode_lc == "dumbbell_slope_plot":
                                    # Bolden dumbbell connector lines for crisp publication visibility
                                    gl.lt_exec("loop(ii, 1, 12) { set %(%H, ii) -w 1800; };")
                                    legend_polished = True
                                if axes_frame == "open_l":
                                    gl.lt_exec("layer.frame = 0; layer.x.showAxes = 1; layer.y.showAxes = 1; layer.x2.ticks = 0; layer.y2.ticks = 0;")
                                    legend_polished = True
                                # Native wide_2x1 hero page geometry (matches physical font size of 3x 4:3 subpanels below in hero_top_1x3)
                                canvas_aspect = str(meta.get("canvas_aspect") or "standard").strip().lower()
                                if li == 0 and canvas_aspect == "wide_2x1" and len(gp) == 1 and (not is_multi_panel):
                                    op.lt_exec(f'win -a "{gname}"; page.width = page.width * 2.15; page.height = page.height * 0.92;')
                                    gl.lt_exec("layer.unit = 1; layer.left = 15.0; layer.top = 6.0; layer.width = 81.5; layer.height = 70.0; if (exist(yl, 16)) { yl.left = page.width * 0.045; };")
                                    legend_polished = True
                                # Expand single-panel PPT plot area from ~38% to ~57% using Origin % of page (layer.unit = 1)
                                elif li == 0 and is_ppt_page and len(gp) == 1 and (not is_multi_panel) and (not arch_applied.startswith("semi_")) and str(meta.get("mode") or "").lower() not in ("matrix_heatmap", "dumbbell_slope_plot", "forest_ci", "forest_ci_plot"):
                                    gl.lt_exec("layer.unit = 1; layer.left = 17.5; layer.top = 5.0; layer.width = 77.5; layer.height = 71.5;")
                                    legend_polished = True
                                if li == 0 and len(gp) == 1:
                                    if cfg_y_rich:
                                        yr_esc = cfg_y_rich.replace('"', "'")
                                        gl.lt_exec(f'if (exist(yl, 16)) {{ yl.text$ = "{yr_esc}"; }};')
                                        legend_polished = True
                                    elif full_y_title and ("_" not in full_y_title) and ("^" not in full_y_title):
                                        yt_esc = full_y_title.replace('"', "'")
                                        gl.lt_exec(f'if (exist(yl, 16)) {{ yl.text$ = "{yt_esc}"; }};')
                                        legend_polished = True
                                    if cfg_x_rich:
                                        xr_esc = cfg_x_rich.replace('"', "'")
                                        gl.lt_exec(f'if (exist(xb, 16)) {{ xb.text$ = "{xr_esc}"; }};')
                                        legend_polished = True
                                # Apply native Origin \b(...) bold markup to xb, yl, and Legend on all non-serif themes
                                if arch != "aps_prl_serif":
                                    try:
                                        gl.activate()
                                        for obj_nm in ("xb", "yl"):
                                            cur_t = str(op.get_lt_str(f"{obj_nm}.text$") or "").strip()
                                            if cur_t and not cur_t.startswith("\\b("):
                                                esc_t = cur_t.replace('"', "'")
                                                gl.lt_exec(f'if (exist({obj_nm}, 16)) {{ {obj_nm}.text$ = "\\b({esc_t})"; }};')
                                                legend_polished = True
                                        cur_leg = str(op.get_lt_str("Legend.text$") or "")
                                        if cur_leg and arch not in ("nature_editorial_open", "cell_joule_editorial", "nature_open_minimal", "science_crisp_box"):
                                            import re as _re
                                            if "%(" in cur_leg and "@C" not in cur_leg:
                                                cur_leg = _re.sub(r"%\((\d+)\)", r"%(\1,@C)", cur_leg)
                                            # Wrap each legend entry's text after \l(...) in \b(...) if not already bolded
                                            def _bold_leg_token(m):
                                                prefix, body = m.group(1), m.group(2)
                                                if body.startswith("\\b("):
                                                    return m.group(0)
                                                return f"{prefix}\\b({body})"
                                            new_leg = _re.sub(r"(\\l\([^)]+\)\s+)([^\r\n\\]+(?:\\[^l][^\r\n]*)*)", _bold_leg_token, cur_leg)
                                            # Also handle 2-column legends with multiple \l(...) per line cleanly
                                            new_leg = _re.sub(r"(\\l\([^)]+\)\s+)([^\r\n\t\\]+)", _bold_leg_token, cur_leg)
                                            if new_leg != cur_leg:
                                                # Use Origin LabTalk string with %(CRLF) for multi-line legend
                                                lines_l = [ln.replace('"', "'") for ln in new_leg.replace("\r\n", "\n").split("\n")]
                                                lt_expr = ' + char(13)$ + char(10)$ + '.join(f'"{ln}"' for ln in lines_l)
                                                gl.lt_exec(f'if (exist(Legend, 16)) {{ Legend.text$ = {lt_expr}; }};')
                                                legend_polished = True
                                    except Exception:
                                        pass
                            except Exception:
                                pass
                except Exception:
                    pass
        # 2d. Editorial storytelling annotations: native LabTalk highlight_bands & callouts (supports single & multi-panel layers)
        bands_applied = 0
        callouts_applied = 0
        layer_ann_specs: List[Tuple[int, List[Any], List[Any]]] = []
        raw_panels_ann = cfg_data.get("panels") if isinstance(cfg_data.get("panels"), list) else []
        top_bands = list(cfg_data.get("highlight_bands") or [])
        top_callouts = list(cfg_data.get("callouts") or [])
        if raw_panels_ann:
            for p_idx, p_obj in enumerate(raw_panels_ann):
                p_b = list(p_obj.get("highlight_bands") or []) if isinstance(p_obj, dict) else []
                p_c = list(p_obj.get("callouts") or []) if isinstance(p_obj, dict) else []
                if p_idx == 0:
                    p_b = top_bands + p_b
                    p_c = top_callouts + p_c
                if p_b or p_c:
                    layer_ann_specs.append((p_idx, p_b, p_c))
        elif top_bands or top_callouts:
            layer_ann_specs.append((0, top_bands, top_callouts))

        if layer_ann_specs and graph_names:
            try:
                gp_ann = op.find_graph(graph_names[0])
                if gp_ann is not None and len(gp_ann) >= 1:
                    for lyr_idx, h_bands, c_outs in layer_ann_specs:
                        if lyr_idx >= len(gp_ann):
                            continue
                        gl_ann = gp_ann[lyr_idx]
                        gl_ann.activate()
                        is_ppt_ann = ("presentation" in str(meta.get("journal_spec") or "").lower())
                        base_j_fs = 7.6
                        if not is_ppt_ann:
                            try:
                                _tk_fs = float(app.LT_evaluate("layer.x.label.fsize") or 0.0)
                                if _tk_fs >= 7.5:
                                    base_j_fs = max(7.6, round(_tk_fs, 2))
                            except Exception:
                                base_j_fs = 7.6
                        def _hex_to_rgb_ann(hx: str, default_rgb: Tuple[int, int, int]) -> Tuple[int, int, int]:
                            s = str(hx or "").strip().lstrip("#")
                            if len(s) == 6:
                                try:
                                    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
                                except Exception:
                                    pass
                            return default_rgb

                        for bi, hb in enumerate(h_bands, start=1):
                            if not isinstance(hb, dict):
                                continue
                            axis_kind = str(hb.get("axis") or "").strip().lower()
                            rng = hb.get("range") if isinstance(hb.get("range"), (list, tuple)) and len(hb.get("range")) == 2 else None
                            is_y_band = False
                            b_lo: Optional[float] = None
                            b_hi: Optional[float] = None
                            try:
                                if "x_min" in hb and "x_max" in hb:
                                    b_lo, b_hi = float(hb["x_min"]), float(hb["x_max"])
                                elif "x0" in hb and "x1" in hb:
                                    b_lo, b_hi = float(hb["x0"]), float(hb["x1"])
                                elif "y_min" in hb and "y_max" in hb:
                                    b_lo, b_hi = float(hb["y_min"]), float(hb["y_max"])
                                    is_y_band = True
                                elif "y0" in hb and "y1" in hb:
                                    b_lo, b_hi = float(hb["y0"]), float(hb["y1"])
                                    is_y_band = True
                                elif rng is not None:
                                    b_lo, b_hi = float(rng[0]), float(rng[1])
                                    is_y_band = (axis_kind == "y")
                            except Exception:
                                continue
                            if b_lo is None or b_hi is None:
                                continue
                            v1, v2 = (b_lo, b_hi) if b_lo <= b_hi else (b_hi, b_lo)
                            try:
                                r, g, b = _hex_to_rgb_ann(str(hb.get("color") or "#DBEAFE"), (219, 234, 254))
                                if "transparency" in hb:
                                    transp = max(0, min(100, int(hb["transparency"])))
                                elif "alpha" in hb:
                                    transp = max(0, min(100, int(round((1.0 - float(hb["alpha"])) * 100.0))))
                                else:
                                    transp = 72
                                obj_n = f"HBand{lyr_idx + 1}_{bi}"
                                if is_y_band:
                                    draw_cmd = (
                                        f'double _xlo = layer.x.from; double _xhi = layer.x.to; '
                                        f'draw -n {obj_n} -r _xlo {v1} _xhi {v2}; '
                                    )
                                else:
                                    draw_cmd = (
                                        f'double _ylo = layer.y.from; double _yhi = layer.y.to; '
                                        f'draw -n {obj_n} -r {v1} _ylo {v2} _yhi; '
                                    )
                                gl_ann.lt_exec(
                                    draw_cmd
                                    + f'{obj_n}.attach = 2; '
                                    + f'{obj_n}.border = 0; '
                                    + f'{obj_n}.color = color({r},{g},{b}); '
                                    + f'{obj_n}.transparency = {transp}; '
                                    + f'{obj_n}.back = 1;'
                                )
                                lbl_esc = _sanitize_lt_str(hb.get("label") or "")
                                if lbl_esc:
                                    yfrac = float(hb.get("label_y_frac", 0.93))
                                    fsz = float(hb.get("fsize", 14.0 if is_ppt_ann else base_j_fs))
                                    ln_obj = f"HBandLbl{lyr_idx + 1}_{bi}"
                                    if is_y_band:
                                        pos_cmd = (
                                            f'double _xm = layer.x.from + (layer.x.to - layer.x.from) * {yfrac}; '
                                            f'double _yl = ({v1} + {v2}) / 2.0; '
                                        )
                                    else:
                                        pos_cmd = (
                                            f'double _xm = ({v1} + {v2}) / 2.0; '
                                            f'double _yl = layer.y.from + (layer.y.to - layer.y.from) * {yfrac}; '
                                        )
                                    gl_ann.lt_exec(
                                        pos_cmd
                                        + f'label -s -n {ln_obj} "{lbl_esc}"; '
                                        + f'{ln_obj}.attach = 2; {ln_obj}.x = _xm; {ln_obj}.y = _yl; '
                                        + f'{ln_obj}.font = font("Arial"); {ln_obj}.fsize = {fsz}; '
                                        + f'{ln_obj}.color = color(55,65,81); {ln_obj}.background = 0; {ln_obj}.frame = 0;'
                                    )
                                bands_applied += 1
                                legend_polished = True
                            except Exception:
                                pass

                        for ci, co in enumerate(c_outs, start=1):
                            if not isinstance(co, dict):
                                continue
                            txt_esc = _sanitize_lt_str(co.get("text") or "")
                            if not txt_esc or "x" not in co or "y" not in co:
                                continue
                            try:
                                cx = float(co["x"])
                                cy = float(co["y"])
                                r, g, b = _hex_to_rgb_ann(str(co.get("color") or "#1F2937"), (31, 41, 55))
                                fsz = float(co.get("fsize", co.get("font_size", 15.0 if is_ppt_ann else base_j_fs)))
                                use_box = bool(co.get("box", True))
                                co_obj = f"Callout{lyr_idx + 1}_{ci}"
                                bg_cmd = f'{co_obj}.background = 1; {co_obj}.frame = 1;' if use_box else f'{co_obj}.background = 0; {co_obj}.frame = 0;'
                                gl_ann.lt_exec(
                                    f'label -s -n {co_obj} "{txt_esc}"; '
                                    f'{co_obj}.attach = 2; {co_obj}.x = {cx}; {co_obj}.y = {cy}; '
                                    f'{co_obj}.font = font("Arial"); {co_obj}.fsize = {fsz}; '
                                    f'{co_obj}.color = color({r},{g},{b}); {bg_cmd}'
                                )
                                callouts_applied += 1
                                legend_polished = True
                            except Exception:
                                pass
            except Exception:
                pass

        # 3. Unhide & tile data workbooks + graphs so opening .opju shows BOTH
        primary_graph = graph_names[0] if graph_names else ""
        for nm in non_empty_books + graph_names:
            try:
                op.lt_exec(f'win -s N "{nm}";')
            except Exception:
                pass
        try:
            op.lt_exec("win -s T;")
            if graph_names:
                # Activate the primary graph by (plot_count, layer_count) so empty graphs never win
                best_key = (-1, -1)
                for gn in graph_names:
                    try:
                        gobj = op.find_graph(gn)
                        lc = len(gobj) if gobj is not None else 0
                        pc = graph_plot_counts.get(gn, _count_graph_plots(gobj))
                    except Exception:
                        lc, pc = 0, 0
                    if (pc, lc) > best_key:
                        best_key = (pc, lc)
                        primary_graph = gn
                op.lt_exec(f'win -a "{primary_graph}";')
        except Exception:
            pass

        # 3b. WYSIWYG re-export: when structural style/grid/ink/legend modified the graph AFTER upstream export,
        # re-export primary_graph over the already-exported PNG/TIF + _qa_previews so exported rasters match .opju!
        reexported_files: List[str] = []
        if primary_graph and (arch_applied or meta.get("subtle_grid") or meta.get("soft_ink") or legend_polished):
            search_dirs: List[Path] = []
            expected_stem = save_path.stem.lower() if save_path is not None else ""
            if save_path is not None and save_path.parent.is_dir():
                # Upstream commits from transactional _staging dir; never touch already-committed sibling files outside _staging
                search_dirs.append(save_path.parent)
            else:
                out_dir_str = meta.get("output_dir") or (str(cfg_path.parent) if cfg_path is not None else "")
                if out_dir_str and Path(out_dir_str).is_dir():
                    search_dirs.append(Path(out_dir_str))
            def _matches_current_fig(fp: Path) -> bool:
                if "_panel_" in fp.stem or fp.stem.endswith(".tmp"):
                    return False
                if not expected_stem:
                    return True
                st = fp.stem.lower()
                return st == expected_stem or st.startswith(expected_stem)
            gp_primary = op.find_graph(primary_graph)
            if gp_primary is not None and search_dirs:
                op.lt_exec(f'win -a "{primary_graph}";')
                for target_dir in search_dirs:
                    candidates: List[Path] = []
                    for ext in ("*.png", "*.tif", "*.tiff"):
                        for f in sorted(target_dir.glob(ext)):
                            if _matches_current_fig(f):
                                candidates.append(f)
                    for raster_p in candidates:
                        if raster_p.stem.endswith(".tmp"):
                            continue
                        tmp_raster = raster_p.with_name(f"{raster_p.stem}.tmp{raster_p.suffix}")
                        try:
                            ext_l = raster_p.suffix.lower()
                            fmt = "png" if ext_l == ".png" else "tif"
                            # Read original width/height/DPI from upstream export so journal_spec width_mm & DPI stay exact
                            orig_w, orig_h, orig_dpi = 2102, 0, (600, 600)
                            try:
                                from PIL import Image  # type: ignore
                                with Image.open(raster_p) as oim:
                                    orig_w, orig_h = oim.size
                                    d = oim.info.get("dpi")
                                    if isinstance(d, (tuple, list)) and len(d) >= 2 and d[0] and d[1]:
                                        orig_dpi = (float(d[0]), float(d[1]))
                            except Exception:
                                pass
                            is_wide_canvas = str(meta.get("canvas_aspect") or "standard").strip().lower() == "wide_2x1"
                            export_w = int(round(orig_w * 2.15)) if is_wide_canvas else int(orig_w)
                            gp_primary.save_fig(str(tmp_raster), type=fmt, width=export_w)
                            if not tmp_raster.is_file() or tmp_raster.stat().st_size <= 256:
                                tmp_raster.unlink(missing_ok=True)
                                continue
                            # Preserve original DPI, exact page width px, and LZW compression before atomic replace
                            try:
                                from PIL import Image  # type: ignore
                                with Image.open(tmp_raster) as nim:
                                    im = nim.convert("RGB")
                                if im.size[0] < 16 or im.size[1] < 16:
                                    tmp_raster.unlink(missing_ok=True)
                                    continue
                                if (not is_wide_canvas) and orig_w > 0 and orig_h > 0 and abs(im.size[0] - orig_w) > 2:
                                    im = im.resize((orig_w, orig_h), Image.Resampling.LANCZOS)
                                if fmt == "tif":
                                    im.save(tmp_raster, compression="tiff_lzw", dpi=orig_dpi)
                                else:
                                    im.save(tmp_raster, dpi=orig_dpi)
                            except Exception:
                                pass
                            if tmp_raster.is_file() and tmp_raster.stat().st_size > 256:
                                os.replace(str(tmp_raster), str(raster_p))
                                reexported_files.append(str(raster_p))
                        except Exception:
                            pass
                        finally:
                            try:
                                tmp_raster.unlink(missing_ok=True)
                            except Exception:
                                pass
                    # Also re-export vector PDFs (Page crop tr.margin:=2) so journal PDFs match polished .opju/.tif 100%
                    if not is_wide_canvas:
                        for pdf_p in sorted(target_dir.glob("*.pdf")):
                            if not _matches_current_fig(pdf_p):
                                continue
                            tmp_pdf = pdf_p.with_name(f"{pdf_p.stem}.tmp.pdf")
                            orig_pdf_w_mm = 0.0
                            try:
                                try:
                                    import pymupdf as _fitz  # type: ignore
                                except ImportError:
                                    import fitz as _fitz  # type: ignore
                                _doc0 = _fitz.open(str(pdf_p))
                                if len(_doc0) > 0:
                                    orig_pdf_w_mm = float(_doc0[0].rect.width) * 25.4 / 72.0
                                _doc0.close()
                            except Exception:
                                orig_pdf_w_mm = 0.0
                            try:
                                pdf_dir_lt = str(tmp_pdf.parent.resolve())
                                op.lt_exec(
                                    f'win -a "{primary_graph}"; '
                                    f'expGraph type:=pdf path:="{pdf_dir_lt}" filename:="{tmp_pdf.name}" overwrite:=1 tr.margin:=2;'
                                )
                                if tmp_pdf.is_file() and tmp_pdf.stat().st_size > 512:
                                    with tmp_pdf.open("rb") as _pf:
                                        is_valid_pdf = _pf.read(5) == b"%PDF-"
                                    width_ok = True
                                    if is_valid_pdf and orig_pdf_w_mm > 0.0:
                                        try:
                                            _doc1 = _fitz.open(str(tmp_pdf))
                                            new_w_mm = float(_doc1[0].rect.width) * 25.4 / 72.0 if len(_doc1) > 0 else 0.0
                                            _doc1.close()
                                            width_ok = abs(new_w_mm - orig_pdf_w_mm) <= 1.5
                                        except Exception:
                                            width_ok = True
                                    if is_valid_pdf and width_ok:
                                        os.replace(str(tmp_pdf), str(pdf_p))
                                        reexported_files.append(str(pdf_p))
                            except Exception:
                                pass
                            finally:
                                try:
                                    tmp_pdf.unlink(missing_ok=True)
                                except Exception:
                                    pass
                    prev_dir = target_dir / "_qa_previews"
                    if reexported_files and prev_dir.is_dir():
                        try:
                            from PIL import Image  # type: ignore
                            src_im = Image.open(reexported_files[-1]).convert("RGB")
                            src_im.thumbnail((960, 960), Image.Resampling.LANCZOS)
                            for jp in prev_dir.glob("*_preview.jpg"):
                                if "_panel_" not in jp.stem:
                                    src_im.save(jp, quality=88)
                        except Exception:
                            pass

        # 4. Compute total window count (important for Learning Edition 12-window limit)
        mat_count = 0
        note_count = 0
        try:
            mat_count = int(app.MatrixPages.Count)
        except Exception:
            pass
        try:
            note_count = int(app.Notes.Count)
        except Exception:
            pass
        total_windows = len(non_empty_books) + len(graph_names) + mat_count + note_count

        res = {
            "polished": True,
            "deleted_empty_books": deleted_empty,
            "non_empty_workbooks": non_empty_books,
            "polished_sheets": polished_sheets,
            "graphs": graph_names,
            "added_titles": added_titles,
            "updated_column_labels": updated_cols,
            "style_architecture": arch_applied,
            "reexported_files": reexported_files,
            "annotations_applied": {"highlight_bands": bands_applied, "callouts": callouts_applied},
            "total_windows": total_windows,
            "learning_edition_safe_12win": total_windows <= 12,
        }
        _write_report(res)
        return res
    except Exception as exc:
        res = {"polished": False, "error": str(exc)}
        _write_report(res)
        return res
