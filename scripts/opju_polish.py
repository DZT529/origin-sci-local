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
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from sci_typography import format_origin_richtext
except Exception:
    def format_origin_richtext(text: str) -> str:
        return str(text or "")


_POLISHED_GRAPHS: Dict[Tuple[int, str], Dict[str, Any]] = {}
_OC_LOADED_APPS: set[int] = set()

_ORIGIN_C_HELPERS_SRC = r"""#include <Origin.h>

static void _sciorigin_set_int_node(TreeNode& tnParent, LPCSTR lpcszTag, int nVal)
{
    if(!tnParent.IsValid()) return;
    TreeNode tn = tnParent.GetNode(lpcszTag);
    if(tn.IsValid())
        tn.nVal = nVal;
}

int sciorigin_local_set_layer_frame(string strGraph, int nLayer0, int nOpenL, int nDualPrimary)
{
    GraphPage gp(strGraph);
    if(!gp.IsValid()) return 0;
    if(nLayer0 < 0) return 0;
    GraphLayer gl = gp.Layers(nLayer0);
    if(!gl.IsValid()) return 0;

    Tree tr;
    tr = gl.GetFormat(FPB_ALL, FOB_ALL, TRUE, TRUE);
    TreeNode tnDisp = tr.Root.GetNode("Display");
    _sciorigin_set_int_node(tnDisp, "ShowFrame", 0);

    TreeNode tnAxes = tr.Root.GetNode("Axes");
    TreeNode tnX = tnAxes.GetNode("X");
    TreeNode tnY = tnAxes.GetNode("Y");
    TreeNode tnTop = tnX.GetNode("Ticks").GetNode("TopTicks");
    TreeNode tnRight = tnY.GetNode("Ticks").GetNode("RightTicks");
    if(nOpenL)
    {
        _sciorigin_set_int_node(tnTop, "Show", 0);
        _sciorigin_set_int_node(tnTop, "LineShow", 0);
        _sciorigin_set_int_node(tnRight, "Show", 0);
        _sciorigin_set_int_node(tnRight, "LineShow", 0);
    }
    else
    {
        _sciorigin_set_int_node(tnTop, "LineShow", 1);
        _sciorigin_set_int_node(tnRight, "LineShow", nDualPrimary ? 0 : 1);
        if(nDualPrimary)
            _sciorigin_set_int_node(tnRight, "Show", 0);
    }
    if(0 == gl.UpdateThemeIDs(tr.Root))
    {
        if(gl.ApplyFormat(tr, TRUE, TRUE))
            return 1;
    }
    return 0;
}

int sciorigin_local_add_band(string strGraph, int nLayer0, string strName, double dLeftPct, double dTopPct, double dWidthPct, double dHeightPct, int nR, int nG, int nB, int nTransp)
{
    GraphPage gp(strGraph);
    if(!gp.IsValid()) return 0;
    if(nLayer0 < 0) return 0;
    GraphLayer gl = gp.Layers(nLayer0);
    if(!gl.IsValid()) return 0;

    GraphObject go = gl.GraphObjects(strName);
    if(!go.IsValid())
        go = gl.CreateGraphObject(GROT_RECT, strName);
    if(!go.IsValid()) return 0;

    int nOCol = 16777216 + (nB & 255) * 65536 + (nG & 255) * 256 + (nR & 255);
    Tree tr;
    tr = go.GetFormat(FPB_ALL, FOB_ALL, TRUE, TRUE);
    tr.Root.Dimension.Units.nVal = 6;
    tr.Root.Dimension.Attachment.nVal = 0;
    tr.Root.Dimension.Left.dVal = dLeftPct;
    tr.Root.Dimension.Top.dVal = dTopPct;
    tr.Root.Dimension.Width.dVal = dWidthPct;
    tr.Root.Dimension.Height.dVal = dHeightPct;
    tr.Root.Fill.Color.nVal = nOCol;
    tr.Root.Fill.Pattern.Style.nVal = 0;
    tr.Root.Fill.Transparency.nVal = nTransp;
    tr.Root.Border.Color.nVal = -4;
    tr.Root.Border.Width.dVal = 0;
    tr.Root.BehindData.nVal = 1;
    tr.Root.Transparency.nVal = nTransp;
    tr.Root.FillOnlyAlpha.nVal = 1;
    tr.Root.Clip.nVal = 1;
    if(0 == go.UpdateThemeIDs(tr.Root))
    {
        if(go.ApplyFormat(tr, TRUE, TRUE))
            return 1;
    }
    return 0;
}

int sciorigin_local_style_callout(string strGraph, int nLayer0, string strName, int nBox, int nBorderR, int nBorderG, int nBorderB, int nFillR, int nFillG, int nFillB, int nHAlign)
{
    GraphPage gp(strGraph);
    if(!gp.IsValid()) return 0;
    if(nLayer0 < 0) return 0;
    GraphLayer gl = gp.Layers(nLayer0);
    if(!gl.IsValid()) return 0;
    GraphObject go = gl.GraphObjects(strName);
    if(!go.IsValid()) return 0;

    int nBCol = 16777216 + (nBorderB & 255) * 65536 + (nBorderG & 255) * 256 + (nBorderR & 255);
    int nFCol = 16777216 + (nFillB & 255) * 65536 + (nFillG & 255) * 256 + (nFillR & 255);
    Tree tr;
    tr = go.GetFormat(FPB_ALL, FOB_ALL, TRUE, TRUE);
    tr.Root.Alignment.Horizontal.nVal = nHAlign;
    tr.Root.Alignment.Vertical.nVal = 1;
    if(nBox)
    {
        double dPadX = (nBox == 2) ? 8 : 30;
        double dPadY = (nBox == 2) ? 6 : 20;
        tr.Root.Background.Dimension.Unit.nVal = 1;
        tr.Root.Background.Dimension.Left.dVal = dPadX;
        tr.Root.Background.Dimension.Top.dVal = dPadY;
        tr.Root.Background.Dimension.Right.dVal = dPadX;
        tr.Root.Background.Dimension.Bottom.dVal = dPadY;
        tr.Root.Background.Border.Color.nVal = (nBox == 2) ? -4 : nBCol;
        tr.Root.Background.Border.Style.nVal = 0;
        tr.Root.Background.Border.Width.dVal = (nBox == 2) ? 0 : 0.65;
        tr.Root.Background.Fill.Color.nVal = nFCol;
        tr.Root.Background.Fill.Pattern.Style.nVal = 0;
        tr.Root.Transparency.nVal = (nBox == 2) ? 0 : 8;
        tr.Root.FillOnlyAlpha.nVal = 1;
    }
    if(0 == go.UpdateThemeIDs(tr.Root))
    {
        if(go.ApplyFormat(tr, TRUE, TRUE))
            return 1;
    }
    return 0;
}

int sciorigin_local_harmonize_dataplot_labels(string strGraph, int nLayer0, int nBold)
{
    GraphPage gp(strGraph);
    if(!gp.IsValid()) return 0;
    if(nLayer0 < 0) return 0;
    GraphLayer gl = gp.Layers(nLayer0);
    if(!gl.IsValid()) return 0;

    int nFace = 0;
    GraphObject goRef = gl.GraphObjects("xb");
    if(!goRef.IsValid()) goRef = gl.GraphObjects("yl");
    if(goRef.IsValid())
    {
        Tree trRef;
        trRef = goRef.GetFormat(FPB_ALL, FOB_ALL, TRUE, TRUE);
        TreeNode tnRefFont = trRef.Root.GetNode("Font");
        if(tnRefFont.IsValid() && tnRefFont.GetNode("Face").IsValid())
            nFace = tnRefFont.GetNode("Face").nVal;
    }
    if(nFace == 0) return 0;

    int nFixed = 0;
    foreach(DataPlot dp in gl.DataPlots)
    {
        Tree trDp;
        trDp = dp.GetFormat(FPB_ALL, FOB_ALL, TRUE, TRUE);
        BOOL bChanged = FALSE;
        TreeNode tnFace = trDp.Root.GetNode("Face");
        if(tnFace.IsValid() && tnFace.nVal != 0 && tnFace.nVal != nFace)
        {
            tnFace.nVal = nFace;
            TreeNode tnBold = trDp.Root.GetNode("Bold");
            if(tnBold.IsValid()) tnBold.nVal = nBold;
            bChanged = TRUE;
        }
        TreeNode tnLbl = trDp.Root.GetNode("Label");
        if(tnLbl.IsValid())
        {
            TreeNode tnLF = tnLbl.GetNode("Face");
            if(tnLF.IsValid() && tnLF.nVal != 0 && tnLF.nVal != nFace)
            {
                tnLF.nVal = nFace;
                TreeNode tnLB = tnLbl.GetNode("Bold");
                if(tnLB.IsValid()) tnLB.nVal = nBold;
                bChanged = TRUE;
            }
        }
        if(bChanged && 0 == dp.UpdateThemeIDs(trDp.Root))
        {
            if(dp.ApplyFormat(trDp, TRUE, TRUE))
                nFixed++;
        }
    }
    return nFixed;
}
"""


def reset_session_state() -> None:
    """Clear per-project polished-graph cache whenever Origin starts a fresh project (op.new)."""
    _POLISHED_GRAPHS.clear()


def invalidate_graph_cache(op: Any, gname: str) -> None:
    """Clear cached polish state for a specific graph name when a fresh page is rendered on a warm session."""
    if not gname:
        return
    app = getattr(getattr(op, "po", None), "_app", None)
    if app is not None:
        _POLISHED_GRAPHS.pop((id(app), str(gname)), None)


def _ensure_origin_c_helpers(app: Any) -> bool:
    app_id = id(app)
    if app_id in _OC_LOADED_APPS:
        return True
    try:
        tmp_dir = Path(os.environ.get("TEMP") or tempfile.gettempdir())
        tmp_dir.mkdir(parents=True, exist_ok=True)
        oc_file = tmp_dir / f"sciorigin_local_oc_{os.getpid()}.c"
        if not oc_file.is_file() or oc_file.read_text(encoding="utf-8") != _ORIGIN_C_HELPERS_SRC:
            oc_file.write_text(_ORIGIN_C_HELPERS_SRC, encoding="utf-8")
        # Origin's Windows run.LoadOC validator requires native backslash separators (forward slashes return rc=3)
        oc_path_lt = str(oc_file.resolve()).replace('"', "'")
        rc = float(app.LT_evaluate(f'run.LoadOC("{oc_path_lt}", 16)'))
        if math.isfinite(rc) and int(round(rc)) == 0:
            _OC_LOADED_APPS.add(app_id)
            return True
    except Exception:
        pass
    return False


def _apply_oc_layer_frame(app: Any, gname: str, layer_idx0: int, *, open_l: bool, dual_primary: bool = False) -> bool:
    if not _ensure_origin_c_helpers(app):
        return False
    try:
        gn_esc = _sanitize_lt_str(gname)
        rc = float(
            app.LT_evaluate(
                f'sciorigin_local_set_layer_frame("{gn_esc}", {int(layer_idx0)}, {1 if open_l else 0}, {1 if dual_primary else 0})'
            )
        )
        return math.isfinite(rc) and int(round(rc)) == 1
    except Exception:
        return False


def _axis_frac(val: float, a_from: float, a_to: float, is_log: bool = False) -> float:
    if is_log and val > 0.0 and a_from > 0.0 and a_to > 0.0:
        denom = math.log10(a_to) - math.log10(a_from)
        if abs(denom) > 1e-12:
            return max(0.0, min(1.0, (math.log10(val) - math.log10(a_from)) / denom))
    denom = a_to - a_from
    if abs(denom) > 1e-12:
        return max(0.0, min(1.0, (val - a_from) / denom))
    return 0.0


def _frac_to_axis(frac: float, a_from: float, a_to: float, is_log: bool = False) -> float:
    f = max(0.0, min(1.0, float(frac)))
    if is_log and a_from > 0.0 and a_to > 0.0:
        la = math.log10(a_from)
        lb = math.log10(a_to)
        return 10.0 ** (la + f * (lb - la))
    return a_from + f * (a_to - a_from)


def _axis_frac_raw(val: float, a_from: float, a_to: float, is_log: bool = False) -> float:
    if is_log and val > 0.0 and a_from > 0.0 and a_to > 0.0:
        denom = math.log10(a_to) - math.log10(a_from)
        if abs(denom) > 1e-12:
            return (math.log10(val) - math.log10(a_from)) / denom
    denom = a_to - a_from
    if abs(denom) > 1e-12:
        return (val - a_from) / denom
    return 0.0


def _frac_to_axis_raw(frac: float, a_from: float, a_to: float, is_log: bool = False) -> float:
    f = float(frac)
    if is_log and a_from > 0.0 and a_to > 0.0:
        la = math.log10(a_from)
        lb = math.log10(a_to)
        return 10.0 ** (la + f * (lb - la))
    return a_from + f * (a_to - a_from)


_REF_LEGEND_PAT = re.compile(
    r"^(?:vbm\s*0?|ef\s*0?|e[_\s-]?f|fermi(?:\s+level)?|zero[_\s-]*line|ref(?:erence)?[_\s-]*line|baseline|k[_\s-]*guide\d*|p90\s*ref)$",
    re.I,
)


def _strip_origin_markup(text: str) -> str:
    s = str(text or "")
    for _ in range(3):
        s_new = re.sub(r"\\[A-Za-z+-]+\(([^()]*)\)", r"\1", s)
        if s_new == s:
            break
        s = s_new
    return re.sub(r"\s+", " ", s).strip()


def _sanitize_legend_text(cur_leg: str, skip_names: Optional[set[str]] = None) -> str:
    """Remove reference/baseline or meta.skip_legend entries from Origin Legend.text$."""
    if not cur_leg:
        return cur_leg
    skip_norm = {str(n).strip().lower() for n in (skip_names or set()) if str(n).strip()}
    lines = cur_leg.replace("\r\n", "\n").split("\n")
    kept_lines: List[str] = []
    for ln in lines:
        # Handle multi-column tab-separated or single-entry legend lines
        parts = ln.split("\t") if "\t" in ln else [ln]
        kept_parts: List[str] = []
        for part in parts:
            m = re.match(r"^\s*(\\l\([^)]+\)\s*)(.*)$", part)
            if not m:
                if part.strip():
                    kept_parts.append(part)
                continue
            label_vis = _strip_origin_markup(m.group(2)).strip()
            lbl_low = label_vis.lower()
            if lbl_low in skip_norm or _REF_LEGEND_PAT.match(label_vis):
                continue
            kept_parts.append(part)
        if kept_parts:
            kept_lines.append("\t".join(kept_parts))
    return "\n".join(kept_lines)


def _normalize_k_tick_lbl(label: str) -> str:
    s = str(label or "").strip()
    if s in ("G", "g", "Gamma", "GAMMA", "gamma", "Γ", "γ"):
        return "\\g(G)"
    return format_origin_richtext(s)


def _apply_panel_major_steps(
    app: Any,
    gl: Any,
    p_cfg: Dict[str, Any],
    *,
    is_dual_overlay: bool = False,
    op: Any = None,
    gname: str = "",
    layer_idx0: int = 0,
) -> bool:
    """Honor explicit quantitative linear major_step on X/Y1/Y2 axes and un-tilt <=6 clean X ticks."""
    if not isinstance(p_cfg, dict):
        return False
    applied = False
    x_cfg = p_cfg.get("x_axis") if isinstance(p_cfg.get("x_axis"), dict) else {}
    k_ticks_cfg = x_cfg.get("k_ticks")
    if isinstance(k_ticks_cfg, list) and k_ticks_cfg and not is_dual_overlay:
        try:
            kt_pairs = []
            for item in k_ticks_cfg:
                if isinstance(item, dict) and "pos" in item and "label" in item:
                    kt_pairs.append((float(item["pos"]), _normalize_k_tick_lbl(str(item["label"]))))
            if kt_pairs:
                kt_pairs.sort(key=lambda kv: kv[0])
                kt_pos = [kv[0] for kv in kt_pairs]
                kt_lbls = [kv[1] for kv in kt_pairs]
                gl.lt_exec(f"layer.x.from = {kt_pos[0]:g}; layer.x.to = {kt_pos[-1]:g}; layer.x.minorTicks = 0; layer.x.showMinorTicks = 0; layer.x.label.rotate = 0;")
                if op is not None and gname:
                    import origin_compat as _oc_kt  # type: ignore
                    wb_kt = None
                    for _wi in range(int(app.WorksheetPages.Count)):
                        _cand = op.find_book("w", app.WorksheetPages(_wi).Name)
                        if _cand is not None:
                            wb_kt = _cand
                            break
                    if wb_kt is not None:
                        sh_nm = f"XTkL{int(layer_idx0) + 1}"
                        wks_kt = None
                        for _ws in wb_kt:
                            if str(getattr(_ws, "name", "")).lower() == sh_nm.lower():
                                wks_kt = _ws
                                break
                        if wks_kt is None:
                            wks_kt = wb_kt.add_sheet(sh_nm)
                        wks_kt.cols = 2
                        wks_kt.from_list(0, kt_pos, lname="MajorTicks", axis="N")
                        wks_kt.from_list(1, kt_lbls, lname="TickLabels", axis="N")
                        _oc_kt.set_axis_ticks_dataset(
                            op, gname, int(layer_idx0), axis="x", dataset_range=f"[{wb_kt.name}]{wks_kt.name}!A"
                        )
                        gl.activate()
                        gl.lt_exec(
                            "layer.x.showLabels = 0; layer.x.minorTicks = 0; layer.x.showMinorTicks = 0;"
                        )
                        _yf_kt = float(app.LT_evaluate("layer.y.from"))
                        _yt_kt = float(app.LT_evaluate("layer.y.to"))
                        _y_lbl_pos = _yf_kt - 0.068 * (_yt_kt - _yf_kt)
                        _y_pt_kt = float(app.LT_evaluate("layer.y.label.pt") or 10.0)
                        if not (6.0 <= _y_pt_kt <= 24.0):
                            _y_pt_kt = 10.0
                        for _ki, (_kpos, _klbl) in enumerate(zip(kt_pos, kt_lbls), start=1):
                            _kl_esc = _sanitize_lt_str(_klbl)
                            gl.lt_exec(
                                f"if (exist(KTick{_ki}, 16)) {{ label -r KTick{_ki}; }}; "
                                f'label -n KTick{_ki} _; KTick{_ki}.text$ = "{_kl_esc}"; '
                                f"KTick{_ki}.attach = 2; KTick{_ki}.x = {_kpos:g}; KTick{_ki}.y = {_y_lbl_pos:.4f}; "
                                f'KTick{_ki}.fsize = {_y_pt_kt:.2f}; KTick{_ki}.font = font("Arial"); KTick{_ki}.color = color(31, 36, 43);'
                            )
                if bool(x_cfg.get("k_tick_guides", True)):
                    lo_k, hi_k = kt_pos[0], kt_pos[-1]
                    for gi, gpos in enumerate(kt_pos, start=1):
                        if lo_k + 1e-6 < gpos < hi_k - 1e-6:
                            gl.lt_exec(
                                f"if (exist(KGuide{gi}, 16)) {{ label -r KGuide{gi}; }}; "
                                f"draw -n KGuide{gi} -l -v {gpos:g}; "
                                f"KGuide{gi}.color = color(148, 163, 184); KGuide{gi}.lineType = 2; KGuide{gi}.width = 0.7;"
                            )
                applied = True
        except Exception:
            pass
    x_ms_raw = x_cfg.get("major_step", x_cfg.get("tick_step", x_cfg.get("step")))
    if (
        x_ms_raw is not None
        and str(x_cfg.get("scale") or "linear").strip().lower() not in ("log", "log10")
        and str(x_cfg.get("axis_kind") or "quantitative").strip().lower() != "categorical"
        and not x_cfg.get("categories")
    ):
        try:
            x_ms = float(x_ms_raw)
            xf = float(app.LT_evaluate("layer.x.from"))
            xt = float(app.LT_evaluate("layer.x.to"))
            lo_x, hi_x = min(xf, xt), max(xf, xt)
            if math.isfinite(x_ms) and x_ms > 0.0 and math.isfinite(lo_x) and math.isfinite(hi_x) and hi_x > lo_x:
                qx = lo_x / x_ms
                kx = round(qx) if abs(qx - round(qx)) <= 1e-7 else math.ceil(qx)
                ft_x = round(kx * x_ms, 10)
                n_tx = int(math.floor(((hi_x - ft_x) / x_ms) + 1e-7)) + 1 if ft_x <= (hi_x + 1e-9) else 0
                cmd_x = f"layer.x.inc = {x_ms:g}; "
                if ft_x <= hi_x + 1e-9:
                    cmd_x += f"layer.x.firstTick = {ft_x:g}; "
                rot_pol = (x_cfg.get("tick_policy") or {}).get("rotation") if isinstance(x_cfg.get("tick_policy"), dict) else None
                if (not is_dual_overlay) and 1 <= n_tx <= 6 and rot_pol is None:
                    cmd_x += "layer.x.label.rotate = 0; "
                gl.lt_exec(cmd_x)
                applied = True
        except Exception:
            pass

    y_key = "y2_axis" if is_dual_overlay else "y1_axis"
    y_cfg = p_cfg.get(y_key) if isinstance(p_cfg.get(y_key), dict) else {}
    y_ms_raw = y_cfg.get("major_step", y_cfg.get("tick_step", y_cfg.get("step")))
    if (
        y_ms_raw is not None
        and str(y_cfg.get("scale") or "linear").strip().lower() not in ("log", "log10")
        and str(y_cfg.get("axis_kind") or "quantitative").strip().lower() != "categorical"
        and not y_cfg.get("categories")
    ):
        try:
            y_ms = float(y_ms_raw)
            yf = float(app.LT_evaluate("layer.y2.from" if is_dual_overlay else "layer.y.from"))
            yt = float(app.LT_evaluate("layer.y2.to" if is_dual_overlay else "layer.y.to"))
            lo_y, hi_y = min(yf, yt), max(yf, yt)
            if math.isfinite(y_ms) and y_ms > 0.0 and math.isfinite(lo_y) and math.isfinite(hi_y) and hi_y > lo_y:
                qy = lo_y / y_ms
                ky = round(qy) if abs(qy - round(qy)) <= 1e-7 else math.ceil(qy)
                ft_y = round(ky * y_ms, 10)
                if is_dual_overlay:
                    cmd_y = f"layer.y.inc = {y_ms:g}; layer.y2.inc = {y_ms:g}; "
                    if ft_y <= hi_y + 1e-9:
                        cmd_y += f"layer.y.firstTick = {ft_y:g}; layer.y2.firstTick = {ft_y:g}; "
                else:
                    cmd_y = f"layer.y.inc = {y_ms:g}; "
                    if ft_y <= hi_y + 1e-9:
                        cmd_y += f"layer.y.firstTick = {ft_y:g}; "
                gl.lt_exec(cmd_y)
                applied = True
        except Exception:
            pass
    # Extract sorted unique positive X data values to detect dyadic (x2) step-halving sequences on sub-decade log axes
    dyadic_xs: List[float] = []
    try:
        xs_uniq = sorted({
            float(xv)
            for ly_it in (p_cfg.get("layers") or []) if isinstance(ly_it, dict)
            for s_it in (ly_it.get("series") or []) if isinstance(s_it, dict)
            for xv in (s_it.get("x") or [])
            if isinstance(xv, (int, float)) and float(xv) > 0
        })
        if 3 <= len(xs_uniq) <= 6 and all(1.92 <= (xs_uniq[k + 1] / xs_uniq[k]) <= 2.08 for k in range(len(xs_uniq) - 1)):
            dyadic_xs = xs_uniq
    except Exception:
        dyadic_xs = []
    # Sub-decade log-axis tick safeguard: prevent Origin from spawning 15+ colliding sub-decade tick labels
    for ax_tok, ax_is_overlay in (("x", False), ("y", False), ("y2", True)):
        if ax_is_overlay and not is_dual_overlay:
            continue
        if (not ax_is_overlay) and is_dual_overlay:
            continue
        try:
            ax_type = int(round(float(app.LT_evaluate(f"layer.{ax_tok}.type") or 1.0)))
            if ax_type == 2:
                af = float(app.LT_evaluate(f"layer.{ax_tok}.from"))
                at = float(app.LT_evaluate(f"layer.{ax_tok}.to"))
                lo_a, hi_a = min(af, at), max(af, at)
                if math.isfinite(lo_a) and math.isfinite(hi_a) and lo_a > 0.0 and hi_a > lo_a:
                    decades = math.log10(hi_a / lo_a)
                    if decades < 1.35:
                        if ax_tok == "x" and dyadic_xs:
                            dyadic_x0 = dyadic_xs[0]
                            gl.lt_exec(
                                f"layer.x.firstTick = {dyadic_x0:g}; layer.x.inc = 0.30103; layer.x.minorTicks = 0; "
                                "layer.x.showMinorTicks = 0; layer.x.label.numFormat = 1; layer.x.label.rotate = 0;"
                            )
                            if op is not None and gname:
                                try:
                                    import origin_compat as _oc_tk  # type: ignore
                                    wb_tk = None
                                    for _wi in range(int(app.WorksheetPages.Count)):
                                        _cand = op.find_book("w", app.WorksheetPages(_wi).Name)
                                        if _cand is not None:
                                            wb_tk = _cand
                                            break
                                    if wb_tk is not None:
                                        sh_nm = f"XTkL{int(layer_idx0) + 1}"
                                        wks_tk = None
                                        for _ws in wb_tk:
                                            if str(getattr(_ws, "name", "")).lower() == sh_nm.lower():
                                                wks_tk = _ws
                                                break
                                        if wks_tk is None:
                                            wks_tk = wb_tk.add_sheet(sh_nm)
                                        tk_vals = [int(round(v)) if abs(v - round(v)) < 1e-7 else round(v, 8) for v in dyadic_xs]
                                        wks_tk.cols = 1
                                        wks_tk.from_list(0, tk_vals, lname="MajorTicks", axis="N")
                                        _oc_tk.set_axis_ticks_dataset(
                                            op, gname, int(layer_idx0), axis="x", dataset_range=f"[{wb_tk.name}]{wks_tk.name}!A"
                                        )
                                        gl.activate()
                                        gl.lt_exec("layer.x.minorTicks = 0; layer.x.showMinorTicks = 0; layer.x.label.numFormat = 1; layer.x.label.rotate = 0;")
                                except Exception:
                                    pass
                        else:
                            gl.lt_exec(f"layer.{ax_tok}.inc = 1; layer.{ax_tok}.minorTicks = 0;")
                        applied = True
        except Exception:
            pass
    return applied


def _harmonize_axis_tick_label_pt(app: Any, gl: Any) -> bool:
    """Guard against categorical X tick-label point-size over-compensation (>1.25x peer Y axis)."""
    try:
        x_pt = float(app.LT_evaluate("layer.x.label.pt"))
        y_pt = float(app.LT_evaluate("layer.y.label.pt"))
        if math.isfinite(x_pt) and math.isfinite(y_pt) and 4.5 <= y_pt <= 30.0 and x_pt > y_pt * 1.25:
            gl.lt_exec(f"layer.x.label.pt = {y_pt:.4f};")
            return True
    except Exception:
        pass
    return False


def compute_square_layer_box(
    page_w: float,
    page_h: float,
    *,
    height_pct: float = 68.0,
    top_pct: float = 11.0,
) -> Tuple[float, float, float, float]:
    """Compute (left_pct, top_pct, width_pct, height_pct) in Origin layer.unit=1 (% of page)
    so the inner plot box is a strict physical 1:1 square (width_mm == height_mm)."""
    pw = float(page_w) if page_w and page_w > 0 else 89.0
    ph = float(page_h) if page_h and page_h > 0 else 67.0
    h_pct = max(30.0, min(80.0, float(height_pct)))
    w_pct = round(h_pct * (ph / pw), 3)
    if w_pct > 76.0:
        w_pct = 76.0
        h_pct = round(w_pct * (pw / ph), 3)
    left_pct = round(max(20.0, (100.0 - w_pct) * 0.52), 2)
    if left_pct + w_pct > 95.0:
        left_pct = round(max(16.0, 95.0 - w_pct), 2)
    return (left_pct, round(float(top_pct), 2), w_pct, round(h_pct, 3))


def _query_layer_and_obj_page_pct(
    op: Any,
    app: Any,
    gp: Any,
    gl: Any,
    layer_idx0: int,
    obj_name: str,
) -> Optional[Tuple[Tuple[float, float, float, float], Tuple[float, float, float, float], float, float]]:
    """Return ((ll_pct, lt_pct, lw_pct, lh_pct), (ol_pct, ot_pct, ow_pct, oh_pct), pw_lu, ph_lu) without mutating layer.unit."""
    try:
        gl.activate()
        gl.lt_exec("doc -uw;")
        pw = float(app.LT_evaluate("page.width"))
        ph = float(app.LT_evaluate("page.height"))
        if not (math.isfinite(pw) and math.isfinite(ph) and pw > 0.0 and ph > 0.0):
            return None
        l_rect: Optional[Tuple[float, float, float, float]] = None
        o_rect: Optional[Tuple[float, float, float, float]] = None
        try:
            import origin_builder as _ob  # type: ignore
            lr = _ob._query_layer_rect_page_pct(op, gp, int(layer_idx0) + 1, {}, (20.0, 12.0, 72.0, 68.0))
            if lr and len(lr) >= 4:
                l_rect = (float(lr[0]), float(lr[1]), float(lr[2]), float(lr[3]))
            or_pct = _ob._query_grobj_lt_bbox_page_pct(op, gp, int(layer_idx0) + 1, obj_name, refresh=True)
            if or_pct and len(or_pct) == 4:
                o_rect = (float(or_pct[0]), float(or_pct[1]), float(or_pct[2]), float(or_pct[3]))
        except Exception:
            pass
        if l_rect is None:
            u = int(round(float(app.LT_evaluate("layer.unit") or 1.0)))
            ll = float(app.LT_evaluate("layer.left"))
            lt = float(app.LT_evaluate("layer.top"))
            lw = float(app.LT_evaluate("layer.width"))
            lh = float(app.LT_evaluate("layer.height"))
            pw_in = max(0.5, float(getattr(getattr(gp, "obj", None), "Width", 3.504) or 3.504))
            ph_in = max(0.5, float(getattr(getattr(gp, "obj", None), "Height", 2.628) or 2.628))
            if u == 2:
                l_rect = ((ll / pw_in) * 100.0, (lt / ph_in) * 100.0, (lw / pw_in) * 100.0, (lh / ph_in) * 100.0)
            elif u == 3:
                l_rect = ((ll / (pw_in * 2.54)) * 100.0, (lt / (ph_in * 2.54)) * 100.0, (lw / (pw_in * 2.54)) * 100.0, (lh / (ph_in * 2.54)) * 100.0)
            elif u == 4:
                l_rect = ((ll / (pw_in * 25.4)) * 100.0, (lt / (ph_in * 25.4)) * 100.0, (lw / (pw_in * 25.4)) * 100.0, (lh / (ph_in * 25.4)) * 100.0)
            else:
                l_rect = (ll, lt, lw, lh)
        if int(round(float(app.LT_evaluate(f"exist({obj_name}, 16)") or 0.0))) == 0:
            return None
        if o_rect is None:
            ol_lu = float(app.LT_evaluate(f"{obj_name}.left"))
            ot_lu = float(app.LT_evaluate(f"{obj_name}.top"))
            ow_lu = float(app.LT_evaluate(f"{obj_name}.width"))
            oh_lu = float(app.LT_evaluate(f"{obj_name}.height"))
            if not all(math.isfinite(v) for v in (ol_lu, ot_lu, ow_lu, oh_lu)) or ow_lu <= 0.0 or oh_lu <= 0.0:
                return None
            o_rect = ((ol_lu / pw) * 100.0, (ot_lu / ph) * 100.0, (ow_lu / pw) * 100.0, (oh_lu / ph) * 100.0)
        ll_p, lt_p, lw_p, lh_p = l_rect
        ol_p, ot_p, ow_p, oh_p = o_rect
        if not all(math.isfinite(v) for v in (ll_p, lt_p, lw_p, lh_p, ol_p, ot_p, ow_p, oh_p)):
            return None
        if lw_p <= 5.0 or lh_p <= 5.0 or ow_p <= 0.0 or oh_p <= 0.0:
            return None
        return ((ll_p, lt_p, lw_p, lh_p), (ol_p, ot_p, ow_p, oh_p), pw, ph)
    except Exception:
        return None


def _is_layer_fixed_scale(app: Any) -> Tuple[bool, float]:
    """Return `(is_fixed, factor)` for the currently active Origin GraphLayer."""
    try:
        fix_v = float(app.LT_evaluate("layer.fixed"))
        is_fix = math.isfinite(fix_v) and int(round(fix_v)) == 1
    except Exception:
        return (False, 1.0)
    if not is_fix:
        return (False, 1.0)
    try:
        fac_v = float(app.LT_evaluate("layer.factor"))
        fac = fac_v if (math.isfinite(fac_v) and fac_v > 0.0) else 1.0
    except Exception:
        fac = 1.0
    return (True, fac)


def _resolve_layer_leg_fsize(
    app: Any,
    logical_fs: float,
    cfg_pt: float,
    is_ppt: bool,
) -> float:
    """Compute Legend.fsize respecting `layer.fixed == 1` (true physical points) vs legacy unscaled layers."""
    is_fix, fac = _is_layer_fixed_scale(app)
    if is_ppt:
        if is_fix:
            true_pt = max(14.0, float(cfg_pt) if cfg_pt > 0.0 else 16.5)
            return round(true_pt / max(0.1, fac), 2)
        try:
            x_pt = float(app.LT_evaluate("layer.x.label.pt") or 0.0)
        except Exception:
            x_pt = 0.0
        if math.isfinite(x_pt) and x_pt >= 19.0:
            return round(min(26.5, max(23.0, x_pt * 0.94)), 1)
        return 23.5
    if is_fix:
        true_pt = max(7.0, float(cfg_pt) if cfg_pt > 0.0 else 7.2)
        return round(true_pt / max(0.1, fac), 2)
    return round(float(logical_fs), 1)


def _resolve_layer_title_fsize(app: Any, is_ppt: bool, default_fs: float = 10.0) -> float:
    """Compute layer-attached GraphTitle.fsize so PPT fixed=0 layers keep title > axis title > ticks > legend."""
    if not is_ppt:
        return float(default_fs)
    is_fix, fac = _is_layer_fixed_scale(app)
    if is_fix:
        return round(19.5 / max(0.1, fac), 1)
    try:
        x_pt = float(app.LT_evaluate("layer.x.label.pt") or 0.0)
    except Exception:
        x_pt = 0.0
    if math.isfinite(x_pt) and x_pt >= 19.0:
        return round(min(32.0, max(26.0, x_pt * 1.15)), 1)
    return 28.0


def _build_fixed_scale_lock_lt(
    op: Any,
    app: Any,
    gp: Any,
    *,
    is_ppt: bool = False,
) -> str:
    """Convert unscaled layer `.pt`/`.fsize` to true physical points and lock `layer.fixed=1; layer.factor=1;`."""
    if is_ppt:
        return ""
    is_fix, _ = _is_layer_fixed_scale(app)
    if is_fix:
        return ""
    try:
        import origin_builder as _ob_lk  # type: ignore
        import origin_project_io as _opio_lk  # type: ignore
        import origin_theme as _ot_lk  # type: ignore

        try:
            _fac_b = float(app.LT_evaluate("layer.factor"))
            if not math.isfinite(_fac_b) or _fac_b <= 0.0:
                _fac_b = 1.0
        except Exception:
            _fac_b = 1.0
        _pw_in, _ph_in, _, _, _ = _opio_lk._page_dimensions_inches(gp)
        _lr_b = _ob_lk._query_layer_rect_page_pct(op, gp, 1, {}, (20.55, 12.18, 72.5, 68.5))
        _sc_b = _ot_lk.compute_origin_layer_scale(
            max(0.35, _pw_in * (float(_lr_b[2]) / 100.0)),
            max(0.35, _ph_in * (float(_lr_b[3]) / 100.0)),
            _pw_in,
            _ph_in,
        ) * _fac_b
    except Exception:
        _sc_b = 0.78
    _cmds: List[str] = ["layer.fixed = 1; layer.factor = 1;"]
    for _prop in ("layer.x.label.pt", "layer.y.label.pt"):
        try:
            _rv = float(app.LT_evaluate(_prop))
            if math.isfinite(_rv) and _rv > 0.0:
                _cmds.append(f"{_prop} = {round(max(7.2, _rv * _sc_b), 2)};")
        except Exception:
            pass
    for _go, _gfl in (("xb", 8.0), ("yl", 8.0), ("Legend", 7.2)):
        try:
            if float(app.LT_evaluate(f"exist({_go}, 16)")) > 0:
                _gv = float(app.LT_evaluate(f"{_go}.fsize"))
                if math.isfinite(_gv) and _gv > 0.0:
                    _cmds.append(f"{_go}.fsize = {round(max(_gfl, _gv * _sc_b), 2)};")
        except Exception:
            pass
    return " ".join(_cmds) + " "


def _reclamp_legend_in_frame(
    op: Any,
    app: Any,
    gp: Any,
    gl: Any,
    layer_idx0: int,
    *,
    is_ppt: bool = False,
    legend_style: str = "",
    allow_whiteout: bool = True,
) -> bool:
    """Keep interior Legend strictly inside the active layer frame after Legend.fsize scaling."""
    leg_st_lc = str(legend_style or "").strip().lower()
    if leg_st_lc in ("shared_band", "above_frame", "outside_right", "page_upper_right", "none"):
        return False
    measured = _query_layer_and_obj_page_pct(op, app, gp, gl, layer_idx0, "Legend")
    if measured is None:
        return False
    (ll_p, lt_p, lw_p, lh_p), (ol_p, ot_p, ow_p, oh_p), pw, ph = measured
    cx_p = ol_p + 0.5 * ow_p
    cy_p = ot_p + 0.5 * oh_p
    # Only clamp interior legends (skip external header/page legends deliberately placed above the frame)
    if not ((ll_p - 9.0) <= cx_p <= (ll_p + lw_p + 9.0) and (lt_p - 1.0) <= cy_p <= (lt_p + lh_p + 3.0)):
        return False
    pad_x = 1.45 if lw_p >= 45.0 else 1.15
    pad_y = 1.35
    changed = False
    is_fix_lg, fac_lg = _is_layer_fixed_scale(app)
    leg_floor_fs = round(7.0 / max(0.1, fac_lg), 2) if is_fix_lg else 8.3
    # If a horizontal multi-column legend slightly overflows a narrow Dual-Y frame, step fsize down gently
    if (not is_ppt) and ow_p > (lw_p - 2.0 * pad_x):
        try:
            cur_fs = float(app.LT_evaluate("Legend.fsize") or leg_floor_fs)
            if cur_fs > leg_floor_fs:
                scale_need = max(leg_floor_fs, round(cur_fs * ((lw_p - 2.0 * pad_x) / max(ow_p, 1.0)), 2))
                gl.lt_exec(f"Legend.fsize = {scale_need};")
                measured2 = _query_layer_and_obj_page_pct(op, app, gp, gl, layer_idx0, "Legend")
                if measured2 is not None:
                    (ll_p, lt_p, lw_p, lh_p), (ol_p, ot_p, ow_p, oh_p), pw, ph = measured2
                    changed = True
        except Exception:
            pass
    # Upstream v9.7.4 parity (abbdf7f): OriginPro Legend.width under-reports \l(...) line-swatch width
    # by ~25% on right-anchored vertical legends; reserve extra right padding so labels never graze border.
    r_pad_eff = pad_x + min(2.4, 0.28 * ow_p)
    is_right_leg = leg_st_lc in (
        "interior_upper_right", "upper_right", "corner_upper_right",
        "interior_lower_right", "lower_right", "corner_lower_right",
    ) or (not leg_st_lc and cx_p > (ll_p + 0.62 * lw_p))
    min_l = ll_p + pad_x
    max_l = ll_p + lw_p - (r_pad_eff if is_right_leg else pad_x) - ow_p
    min_t = lt_p + pad_y
    max_t = lt_p + lh_p - pad_y - oh_p
    tgt_l = ol_p
    tgt_t = ot_p
    if leg_st_lc in ("interior_upper_left", "upper_left", "corner_upper_left"):
        tgt_l, tgt_t = min_l, min_t
    elif leg_st_lc in ("interior_upper_right", "upper_right", "corner_upper_right"):
        tgt_l, tgt_t = max_l, min_t
    elif leg_st_lc in ("interior_lower_left", "lower_left", "corner_lower_left"):
        tgt_l, tgt_t = min_l, max_t
    elif leg_st_lc in ("interior_lower_right", "lower_right", "corner_lower_right"):
        tgt_l, tgt_t = max_l, max_t
    new_l = max(min_l, min(max_l, tgt_l)) if max_l >= min_l else (ll_p + 0.5 * (lw_p - ow_p))
    new_t = max(min_t, min(max_t, tgt_t)) if max_t >= min_t else ot_p
    if allow_whiteout:
        try:
            _bg_cur = int(round(float(app.LT_evaluate("Legend.background"))))
            _bx_cur = int(round(float(app.LT_evaluate("Legend.box"))))
            if _bg_cur == 0 and _bx_cur == 0:
                gl.lt_exec("Legend.background = 4;")
                changed = True
        except Exception:
            pass
    if abs(new_l - ol_p) > 0.15 or abs(new_t - ot_p) > 0.15:
        left_lu = (new_l / 100.0) * pw
        top_lu = (new_t / 100.0) * ph
        gl.lt_exec(f"Legend.attach = 1; Legend.left = {left_lu:.2f}; Legend.top = {top_lu:.2f};")
        changed = True
    return changed


def _sanitize_lt_str(text: str) -> str:
    r"""Sanitize dynamic text for LabTalk string literals while preserving Origin Rich Text escapes (\b, \i, \g, \+, \-)."""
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
                "y2_rich_label": str(y2a.get("origin_rich_label") or "").strip(),
                "y1_color": str(ya.get("color") or "").strip(),
                "y2_color": str(y2a.get("color") or "").strip(),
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
        "y2_rich_label": "",
        "y1_color": "",
        "y2_color": "",
    }
    # For multi-panel figures, prefer top-level project title; for single-panel, panel_title or title
    if len(panel_list) > 1:
        display_title = title.replace("_", " ") if title else first_panel["panel_title"]
    else:
        display_title = first_panel["panel_title"] or title.replace("_", " ")

    so = cfg.get("style_overrides") if isinstance(cfg.get("style_overrides"), dict) else {}
    sp_dict = cfg.get("style_preset") if isinstance(cfg.get("style_preset"), dict) else {}
    leg_so = so.get("legend") if isinstance(so.get("legend"), dict) else {}
    axes_so = so.get("axes") if isinstance(so.get("axes"), dict) else {}
    typo_so = so.get("typography") if isinstance(so.get("typography"), dict) else {}
    legend_box = bool(leg_so.get("box", False))
    axes_frame = str(axes_so.get("frame") or "").strip().lower()
    cfg_ink_color = str(axes_so.get("ink_color") or so.get("ink_color") or sp_dict.get("ink_color") or "").strip()
    cfg_has_grid = bool(so.get("grid_x") or so.get("grid_y") or axes_so.get("grid_x") or axes_so.get("grid_y") or sp_dict.get("grid_x") or sp_dict.get("grid_y"))
    return {
        "title": title,
        "display_title": display_title,
        "mode": str(cfg.get("mode") or "").strip(),
        "journal_spec": journal_spec,
        "output_dir": str(cfg.get("output_dir") or "").strip(),
        "subtle_grid": bool(cfg.get("subtle_grid", False)),
        "soft_ink": bool(cfg.get("soft_ink", False)),
        "cfg_ink_color": cfg_ink_color,
        "cfg_has_grid": cfg_has_grid,
        "style_architecture": str(cfg.get("style_architecture") or "").strip(),
        "legend_box": legend_box,
        "axes_frame": axes_frame,
        "tick_direction": str(axes_so.get("tick_direction") or "in").strip().lower(),
        "minor_ticks_linear": int(axes_so.get("minor_ticks_linear", 0) or 0),
        "box_lw_pt": float(axes_so.get("box_lw_pt") or 0.0),
        "cfg_legend_pt": float(typo_so.get("legend_pt") or 0.0),
        "cfg_font_weight": str(
            typo_so.get("font_weight")
            or sp_dict.get("font_weight")
            or ("normal" if str(cfg.get("mode") or "").strip().lower() == "band_structure" else "")
            or "bold"
        ).strip().lower(),
        "cfg_font_weight_explicit": bool(typo_so.get("font_weight") or sp_dict.get("font_weight")),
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


def polish_live_project(
    op: Any,
    cfg_path: Optional[Path] = None,
    save_path: Optional[Path] = None,
    *,
    stage: str = "before_save",
    target_graph: str = "",
    cfg_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Polish currently open Origin project at stage='before_export' (graph styling & annotations) and/or 'before_save' (workbook hygiene & window tiling)."""
    cfg_data = cfg_override if (isinstance(cfg_override, dict) and cfg_override) else _load_cfg(cfg_path)
    _top_mode_lc = str(cfg_data.get("mode") or "").strip().lower()
    if _top_mode_lc in ("compose_figure", "compose", "render_template", "update_existing"):
        res_nw = {"polished": False, "skipped_native_workflow": _top_mode_lc, "stage": stage}
        _write_report(res_nw)
        return res_nw
    meta = _extract_project_meta(cfg_data)
    deleted_empty: List[str] = []
    updated_cols = 0
    non_empty_books: List[str] = []
    polished_sheets: List[str] = []
    graph_names: List[str] = []
    added_titles: List[str] = []
    is_before_export = (stage == "before_export")

    try:
        app = getattr(getattr(op, "po", None), "_app", None)
        if app is None:
            res = {"polished": False, "reason": "no_app"}
            _write_report(res)
            return res
        app_key = id(app)

        # 1. Inspect workbooks on before_save: remove empty default Book1, backfill per-panel Units & Comments
        # (Deferred past before_export so %(lay.plot) legend macros never expand to overwritten Y Long Names during export.)
        wb_names: List[str] = []
        if not is_before_export:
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
                        if sname.lower().startswith(("xtk", "ytk", "dblbl", "lollbl", "bublbl", "repdots")):
                            continue
                        pmeta = _match_panel_for_sheet(sname, global_sheet_idx, meta)
                        global_sheet_idx += 1
                        polished_sheets.append(f"{wb_name}!{sname}")

                        ncols = int(getattr(wks, "cols", 0) or 0)
                        y_col_seen = 0
                        for c_idx in range(ncols):
                            try:
                                cur_l = str(wks.get_label(c_idx, "L") or "").strip()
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
            if (not is_before_export) and has_non_empty_graph and graph_plot_counts.get(gn, 0) == 0:
                try:
                    op.lt_exec(f'win -c "{gn}";')
                    deleted_empty.append(gn)
                    continue
                except Exception:
                    pass
            graph_names.append(gn)

        if not is_before_export and graph_names:
            # Ensure Legend %(k) / %(lay.k) macros point to @C after Step 1 moved series names into Comments
            for gn in graph_names:
                try:
                    gp_mc = op.find_graph(gn)
                    if gp_mc is not None:
                        for gl_mc in gp_mc:
                            gl_mc.activate()
                            cur_ltxt = str(op.get_lt_str("Legend.text$") or "")
                            if "%(" in cur_ltxt and "@C" not in cur_ltxt:
                                fixed_ltxt = re.sub(r"%\((\d+(?:\.\d+)?)\)", r"%(\1,@C)", cur_ltxt)
                                if fixed_ltxt != cur_ltxt:
                                    lines_mc = [ln.replace('"', "'") for ln in fixed_ltxt.replace("\r\n", "\n").split("\n")]
                                    lt_mc = ' + char(13)$ + char(10)$ + '.join(f'"{ln}"' for ln in lines_mc)
                                    gl_mc.lt_exec(f"if (exist(Legend, 16)) {{ Legend.text$ = {lt_mc}; }};")
                except Exception:
                    pass

        if target_graph:
            graphs_to_style = [gn for gn in graph_names if gn == target_graph and (app_key, gn) not in _POLISHED_GRAPHS]
        else:
            graphs_to_style = [gn for gn in graph_names if (app_key, gn) not in _POLISHED_GRAPHS]

        if meta["display_title"] and graphs_to_style:
            title_txt = meta["display_title"].replace('"', "'")
            is_multi_panel = len(meta.get("panels") or []) > 1
            for gname in graphs_to_style:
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
                # In journal print mode, subpanels keep titles in page.longname$ (and captions) rather than cluttering top canvas unless show_title=True.
                want_canvas_title = (meta["journal_spec"] == "presentation_4_3" or bool(cfg_data.get("show_title", False))) and not meta.get("hide_title", False)
                if meta["mode"] != "chart_grammar" and not is_multi_panel and layer_count == 1 and not has_existing and want_canvas_title:
                    try:
                        gl = gp[0]
                        if gl is not None:
                            try:
                                gl.activate()
                            except Exception:
                                pass
                            rich_title = format_origin_richtext(title_txt).replace('"', "'")
                            fsize = _resolve_layer_title_fsize(app, meta["journal_spec"] == "presentation_4_3", 10.0)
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
        if meta.get("subtle_grid") and graphs_to_style:
            for gname in graphs_to_style:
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
        if meta.get("soft_ink") and graphs_to_style:
            for gname in graphs_to_style:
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
        is_horiz = str(meta.get("mode") or "").lower() in ("dumbbell_slope_plot", "forest_ci", "forest_ci_plot", "forest_ablation_plot")
        cfg_leg_arch = float(meta.get("cfg_legend_pt") or 0.0)
        # Origin logical Legend.fsize scales by ~0.864 on 89 mm single-column PDF export (8.8 logical -> ~7.60 pt physical >= 7.0 pt floor)
        leg_fs = 18.0 if is_ppt else max(8.8, cfg_leg_arch * 1.24 if cfg_leg_arch > 0 else 8.8)
        title_fs = 18 if is_ppt else 10
        arch_lw_open = "1.65" if is_ppt else "0.88"
        arch_lw_box = "1.75" if is_ppt else "0.95"
        arch_lw_serif = "1.8" if is_ppt else "0.95"
        arch_bold = 1 if is_ppt else 0
        _open_l_archs = {
            "nature_editorial_open", "cell_joule_editorial", "nature_open_minimal",
            "nature_direct_label", "adv_mater_editorial", "nature_energy_clean",
            "cell_hgrid_clean", "editorial_economist", "seaborn_modern_grid",
        }
        if arch and graphs_to_style:
            for gname in graphs_to_style:
                try:
                    gp = op.find_graph(gname)
                    if gp is None:
                        continue
                    is_mp_arch = len(meta.get("panels") or []) > 1
                    is_dualy_arch = (not is_mp_arch) and (len(gp) == 2)
                    op.lt_exec(f'win -a "{gname}"; page.color = color(255, 255, 255);')
                    if is_ppt and len(gp) > 0:
                        try:
                            gp[0].activate()
                            title_fs = _resolve_layer_title_fsize(app, True, 18.0)
                        except Exception:
                            title_fs = 28.0
                    if arch == "nature_editorial_open":
                        lw_ed = "1.4" if is_ppt else "0.9"
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _is_fix_a, _ = _is_layer_fixed_scale(app)
                            _tk_fl_a = "7.0" if _is_fix_a else "7.4"
                            _tk_th_a = "6.95" if _is_fix_a else "7.3"
                            leg_ed = f"{_resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)}"
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(34, 34, 34); layer.y.color = color(34, 34, 34); "
                                f"layer.x.thickness = {lw_ed}; layer.y.thickness = {lw_ed}; "
                                "if (layer.x.minorTicks >= 4) { layer.x.ticks = 10; } else { layer.x.minorTicks = 0; layer.x.ticks = 2; }; "
                                "if (layer.y.minorTicks >= 4) { layer.y.ticks = 10; } else { layer.y.minorTicks = 0; layer.y.ticks = 2; }; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                + ("" if is_ppt else f"if (layer.x.label.pt < {_tk_th_a}) {{ layer.x.label.pt = {_tk_fl_a}; }}; if (layer.y.label.pt < {_tk_th_a}) {{ layer.y.label.pt = {_tk_fl_a}; }}; ") +
                                "layer.x.label.color = color(51, 65, 85); layer.y.label.color = color(51, 65, 85); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(30, 41, 59); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(30, 41, 59); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {leg_ed}; Legend.linespace = 85; Legend.color = color(30, 41, 59); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(15, 23, 42); }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=(not (is_dualy_arch and li_a == 1)))
                        arch_applied = arch
                    elif arch == "cell_joule_editorial":
                        lw_cj = "1.55" if is_ppt else "0.9"
                        grid_cj = (
                            "layer.x.grid.show = 1; layer.x.grid.majorColor = color(230, 234, 240); "
                            "layer.x.grid.majorStyle = 0; layer.x.grid.majorWidth = 0.5; layer.y.grid.show = 0; "
                            if is_horiz else
                            "layer.x.grid.show = 0; layer.y.grid.show = 1; layer.y.grid.majorColor = color(230, 234, 240); "
                            "layer.y.grid.majorStyle = 0; layer.y.grid.majorWidth = 0.5; "
                        )
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _is_fix_a, _ = _is_layer_fixed_scale(app)
                            _tk_fl_a = "7.0" if _is_fix_a else "7.4"
                            _tk_th_a = "6.95" if _is_fix_a else "7.3"
                            leg_cj = f"{_resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)}"
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(38, 45, 56); layer.y.color = color(38, 45, 56); "
                                f"layer.x.thickness = {lw_cj}; layer.y.thickness = {lw_cj}; "
                                "if (layer.x.minorTicks >= 4) { layer.x.ticks = 10; } else { layer.x.minorTicks = 0; layer.x.ticks = 2; }; "
                                "if (layer.y.minorTicks >= 4) { layer.y.ticks = 10; } else { layer.y.minorTicks = 0; layer.y.ticks = 2; }; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                + grid_cj +
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                + ("" if is_ppt else f"if (layer.x.label.pt < {_tk_th_a}) {{ layer.x.label.pt = {_tk_fl_a}; }}; if (layer.y.label.pt < {_tk_th_a}) {{ layer.y.label.pt = {_tk_fl_a}; }}; ") +
                                "layer.x.label.color = color(51, 65, 85); layer.y.label.color = color(51, 65, 85); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(30, 41, 59); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(30, 41, 59); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {leg_cj}; Legend.linespace = 88; Legend.color = color(30, 41, 59); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(15, 23, 42); }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=(not (is_dualy_arch and li_a == 1)))
                        arch_applied = arch
                    elif arch in ("nature_open_minimal", "nature_direct_label"):
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _leg_a = _resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(31, 36, 43); layer.y.color = color(31, 36, 43); "
                                f"layer.x.thickness = {arch_lw_open}; layer.y.thickness = {arch_lw_open}; "
                                "if (layer.x.minorTicks >= 4) { layer.x.ticks = 10; } else { layer.x.minorTicks = 0; layer.x.ticks = 2; }; "
                                "if (layer.y.minorTicks >= 4) { layer.y.ticks = 10; } else { layer.y.minorTicks = 0; layer.y.ticks = 2; }; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                f"layer.x.label.bold = {arch_bold}; layer.y.label.bold = {arch_bold}; "
                                "layer.x.label.color = color(31, 36, 43); layer.y.label.color = color(31, 36, 43); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(31, 36, 43); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(31, 36, 43); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {_leg_a}; Legend.linespace = 85; Legend.color = color(31, 36, 43); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(31, 36, 43); }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=(not (is_dualy_arch and li_a == 1)))
                        arch_applied = arch
                    elif arch in ("science_crisp_box", "science_jewel_box"):
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _leg_a = _resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)
                            y2_tk_sc = "0" if (is_dualy_arch and li_a == 0) else "5"
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                "layer.x.color = color(24, 28, 34); layer.y.color = color(24, 28, 34); "
                                "layer.x2.color = color(24, 28, 34); layer.y2.color = color(24, 28, 34); "
                                f"layer.x.thickness = {arch_lw_box}; layer.y.thickness = {arch_lw_box}; "
                                f"layer.x2.thickness = {arch_lw_box}; layer.y2.thickness = {arch_lw_box}; "
                                "if (layer.x.minorTicks < 4) { layer.x.minorTicks = 1; }; "
                                "if (layer.y.minorTicks < 4) { layer.y.minorTicks = 1; }; "
                                "layer.x.ticks = 5; layer.y.ticks = 5; "
                                f"layer.x2.ticks = 5; layer.y2.ticks = {y2_tk_sc}; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                f"layer.x.label.bold = {arch_bold}; layer.y.label.bold = {arch_bold}; "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {_leg_a}; Legend.linespace = 85; Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=False, dual_primary=(is_dualy_arch and li_a == 0))
                        arch_applied = arch
                    elif arch == "aps_prl_serif":
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _leg_a = _resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)
                            y2_tk_aps = "0" if (is_dualy_arch and li_a == 0) else "5"
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                f"layer.x.thickness = {arch_lw_serif}; layer.y.thickness = {arch_lw_serif}; "
                                f"layer.x2.thickness = {arch_lw_serif}; layer.y2.thickness = {arch_lw_serif}; "
                                "if (layer.x.minorTicks < 4) { layer.x.minorTicks = 1; }; "
                                "if (layer.y.minorTicks < 4) { layer.y.minorTicks = 1; }; "
                                "layer.x.ticks = 5; layer.y.ticks = 5; "
                                f"layer.x2.ticks = 5; layer.y2.ticks = {y2_tk_aps}; "
                                "layer.x.grid.show = 0; layer.y.grid.show = 0; "
                                "layer.x.label.font = font(\"Times New Roman\"); layer.y.label.font = font(\"Times New Roman\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "if (exist(xb, 16)) { xb.font = font(\"Times New Roman\"); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Times New Roman\"); }; "
                                "if (exist(yr, 16)) { yr.font = font(\"Times New Roman\"); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Times New Roman\"); Legend.fsize = {_leg_a}; Legend.linespace = 85; Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Times New Roman\"); GraphTitle.fsize = {title_fs}; }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=False, dual_primary=(is_dualy_arch and li_a == 0))
                        arch_applied = arch
                    elif arch == "cell_lancet_tufte":
                        # Tufte / Cell / Lancet magazine editorial: pure white, bottom spine ONLY (no left/top/right spine), ultra-light horizontal guide lines, frameless legend
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _leg_a = _resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 0; "
                                "layer.x.color = color(58, 66, 76); "
                                "layer.x.thickness = 0.9; "
                                "layer.x.ticks = 2; layer.y.ticks = 0; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                "layer.x.minorTicks = 0; layer.y.minorTicks = 0; "
                                "layer.x.grid.show = 0; "
                                "layer.y.grid.show = 1; layer.y.grid.majorColor = color(226, 230, 236); "
                                "layer.y.grid.majorStyle = 0; layer.y.grid.majorWidth = 0.55; "
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "layer.x.label.color = color(58, 66, 76); layer.y.label.color = color(86, 94, 106); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(38, 44, 52); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(38, 44, 52); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {_leg_a}; Legend.linespace = 85; Legend.color = color(38, 44, 52); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(31, 36, 43); }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=True)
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
                        for li_a, gl in enumerate(gp):
                            gl.activate()
                            _leg_a = _resolve_layer_leg_fsize(app, leg_fs, cfg_leg_arch, is_ppt)
                            gl.lt_exec(
                                "layer.color = color(255, 255, 255); "
                                "layer.x.showAxes = 1; layer.y.showAxes = 1; "
                                "layer.x.color = color(42, 48, 56); layer.y.color = color(42, 48, 56); "
                                f"layer.x.thickness = {lw}; layer.y.thickness = {lw}; "
                                "if (layer.x.minorTicks >= 4) { layer.x.ticks = 10; } else { layer.x.minorTicks = 0; layer.x.ticks = 2; }; "
                                "if (layer.y.minorTicks >= 4) { layer.y.ticks = 10; } else { layer.y.minorTicks = 0; layer.y.ticks = 2; }; "
                                "layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                + grid_cmd +
                                "layer.x.label.font = font(\"Arial\"); layer.y.label.font = font(\"Arial\"); "
                                "layer.x.label.bold = 0; layer.y.label.bold = 0; "
                                "layer.x.label.color = color(42, 48, 56); layer.y.label.color = color(42, 48, 56); "
                                "if (exist(xb, 16)) { xb.font = font(\"Arial\"); xb.color = color(42, 48, 56); }; "
                                "if (exist(yl, 16)) { yl.font = font(\"Arial\"); yl.color = color(42, 48, 56); }; "
                                f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {_leg_a}; Legend.linespace = 85; Legend.color = color(42, 48, 56); Legend.background = 0; Legend.frame = 0; }}; "
                                f"if (exist(GraphTitle, 16)) {{ GraphTitle.font = font(\"Arial\"); GraphTitle.fsize = {title_fs}; GraphTitle.color = color(42, 48, 56); }};"
                            )
                            _apply_oc_layer_frame(app, gname, li_a, open_l=(not (is_dualy_arch and li_a == 1)))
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
                        elif arch == "semi_ref2_nature_elec":
                            lw = "2.0" if is_ppt else "1.45"
                            tk_code = 1
                            tk_y2_code = 5
                            tk_top = 0
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                        elif arch == "semi_iedm_vlsi_bench":
                            lw = "2.0" if is_ppt else "1.25"
                            tk_code = 5
                            tk_y2_code = 5
                            tk_top = 5
                            show_grid = False
                            ink_rgb = (0, 0, 0)
                        else:
                            lw = "2.0" if is_ppt else "1.0"
                            tk_code = 5
                            tk_y2_code = 5
                            tk_top = 5
                            show_grid = False
                            ink_rgb = (0, 0, 0)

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
                                    f"layer.y2.label.pt = {tk_fs}; layer.y2.label.color = color({r}, {g}, {b}); "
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
                                    f"layer.x.label.pt = {tk_fs}; layer.y.label.pt = {tk_fs}; "
                                    f"layer.x.label.color = color({r}, {g}, {b}); layer.y.label.color = color({r}, {g}, {b}); "
                                    "layer.x.label.rotate = 0; "
                                    + inc_x_cmd + inc_y_cmd +
                                    f"if (exist(Legend, 16)) {{ Legend.font = font(\"Arial\"); Legend.fsize = {semi_leg_fs}; Legend.linespace = 85; Legend.color = color({r}, {g}, {b}); Legend.background = 0; }}; "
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
                                            'if (exist(GraphTitle, 16)) { '
                                            'GraphTitle.left = page.width * 0.17; '
                                            'GraphTitle.top = page.height * 0.08; '
                                            '};'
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
        cfg_y2_rich = str(first_p.get("y2_rich_label") or "").strip()
        full_y_title = f"{cfg_y_lbl} ({cfg_y_unit})" if (cfg_y_lbl and cfg_y_unit and f"({cfg_y_unit})" not in cfg_y_lbl) else cfg_y_lbl
        _skip_skeleton_for_native_band = (
            str(meta.get("mode") or "").strip().lower() == "band_structure"
            and not arch
            and not meta.get("subtle_grid")
            and not meta.get("soft_ink")
        )
        if graphs_to_style and not _skip_skeleton_for_native_band:
            for gname in graphs_to_style:
                try:
                    gp = op.find_graph(gname)
                    if gp is not None:
                        _mode_gp = str(meta.get("mode") or "").strip().lower()
                        _non_dual_2l = {"band_structure", "parity_residual_plot", "bode_nyquist", "forest_ablation_plot"}
                        _sep_2l = False
                        if len(gp) == 2 and (not is_multi_panel) and _mode_gp not in _non_dual_2l:
                            try:
                                import origin_builder as _ob_2l  # type: ignore
                                _r1_2l = _ob_2l._query_layer_rect_page_pct(op, gp, 1, {}, (20.0, 12.0, 62.0, 62.0))
                                _r2_2l = _ob_2l._query_layer_rect_page_pct(op, gp, 2, {}, (20.0, 12.0, 62.0, 62.0))
                                if abs(float(_r1_2l[0]) - float(_r2_2l[0])) > 12.0 or abs(float(_r1_2l[1]) - float(_r2_2l[1])) > 12.0:
                                    _sep_2l = True
                            except Exception:
                                pass
                        _is_mp_gp = is_multi_panel or (len(gp) >= 2 and (_mode_gp in _non_dual_2l or _sep_2l))
                        _up_sp: Dict[str, Any] = {}
                        try:
                            import origin_builder as _ob_sp  # type: ignore
                            _cand_sp = _ob_sp.get_active_spec()
                            if isinstance(_cand_sp, dict):
                                _up_sp = _cand_sp
                        except Exception:
                            pass
                        _has_up_grid = bool(_up_sp.get("grid_x") or _up_sp.get("grid_y") or meta.get("cfg_has_grid"))
                        if not meta.get("cfg_font_weight_explicit") and str(_up_sp.get("font_weight") or "").strip().lower() == "normal":
                            meta["cfg_font_weight"] = "normal"
                        _raw_ink_hx = str(meta.get("cfg_ink_color") or _up_sp.get("ink_color") or "").strip().lstrip("#")
                        _ink_rgb = (0, 0, 0)
                        if len(_raw_ink_hx) == 6:
                            try:
                                _ink_rgb = (int(_raw_ink_hx[0:2], 16), int(_raw_ink_hx[2:4], 16), int(_raw_ink_hx[4:6], 16))
                            except Exception:
                                _ink_rgb = (0, 0, 0)
                        for li, gl in enumerate(gp):
                            try:
                                if not meta.get("legend_box", False):
                                    gl.lt_exec("if (exist(Legend, 16)) { Legend.background = 0; Legend.frame = 0; };")
                                    legend_polished = True
                                # Enforce harmonized visual skeleton (crisp frame, accurate inward/outward tick bitmasks, unified Legend fsize)
                                # Note: Origin 2025b LabTalk text objects (xb/yl/Legend) do NOT support .bold; bolding requires \b(...) markup.
                                is_dual_y_graph = (not _is_mp_gp) and (len(gp) == 2)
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
                                # On horizontal-guide or v9.7.4 modern CS grid styles, apply borderless white mask behind Legend
                                if (not meta.get("legend_box", False)) and (arch in _hgrid_archs or meta.get("subtle_grid") or _has_up_grid) and _ensure_origin_c_helpers(app):
                                    try:
                                        if int(round(float(app.LT_evaluate("exist(Legend, 16)") or 0.0))) != 0:
                                            app.LT_evaluate(
                                                f'sciorigin_local_style_callout("{_sanitize_lt_str(gname)}", {li}, "Legend", 2, 255, 255, 255, 255, 255, 255, 0)'
                                            )
                                    except Exception:
                                        pass
                                if arch not in _editorial_archs and not meta.get("soft_ink"):
                                    # Visual Weight Guard: frame (1.8pt PPT / 1.0pt journal) stays slimmer than data curves (3.4pt / 1.8pt)
                                    cfg_box_lw = float(meta.get("box_lw_pt") or 0.0)
                                    frame_lw = f"{cfg_box_lw:.2f}" if cfg_box_lw > 0 else ("1.8" if is_ppt_page else "1.05")
                                    cfg_leg_pt = float(meta.get("cfg_legend_pt") or 0.0)
                                    _base_uni_lg = max(8.8, cfg_leg_pt * 1.24) if cfg_leg_pt > 0 else 8.8
                                    uni_leg_fs = f"{_resolve_layer_leg_fsize(app, _base_uni_lg, cfg_leg_pt, is_ppt_page)}"
                                    is_out_tk = (meta.get("tick_direction") == "out")
                                    minor_cnt = max(0, int(meta.get("minor_ticks_linear") or 0))
                                    tk_major_only = "2" if is_out_tk else "1"
                                    tk_with_minor = "10" if is_out_tk else "5"
                                    tk_dir_code = tk_with_minor if minor_cnt > 0 else tk_major_only
                                    tk_bold_code = "0" if meta.get("cfg_font_weight") == "normal" else "1"
                                    if is_dual_y_graph and li == 1:
                                        # Preserve right-Y color on overlay layer; harmonize thickness and inward/outward tick direction
                                        gl.lt_exec(
                                            f"layer.y2.thickness = {frame_lw}; "
                                            f"if (layer.y2.minorTicks >= 4) {{ layer.y2.ticks = {tk_with_minor}; }} else {{ layer.y2.minorTicks = {minor_cnt}; layer.y2.ticks = {tk_dir_code}; }}; "
                                            f"layer.y2.label.bold = {tk_bold_code};"
                                        )
                                    else:
                                        _ik_c = f"color({_ink_rgb[0]}, {_ink_rgb[1]}, {_ink_rgb[2]})"
                                        _is_band_k_lyr = (_mode_gp == "band_structure" and li == 0)
                                        box_axes_cmd = (
                                            "layer.x.showAxes = 1; layer.y.showAxes = 1; layer.x2.ticks = 0; layer.y2.ticks = 0; "
                                            if axes_frame == "open_l" else
                                            "layer.x.showAxes = 3; layer.y.showAxes = 3; "
                                            f"layer.x2.ticks = {'0' if (is_dual_y_graph or _is_band_k_lyr) else tk_dir_code}; layer.y2.ticks = {'0' if is_dual_y_graph else tk_dir_code}; "
                                        )
                                        _x_tk_cmd = "" if _is_band_k_lyr else f"if (layer.x.minorTicks >= 4) {{ layer.x.ticks = {tk_with_minor}; }} else {{ layer.x.minorTicks = {minor_cnt}; layer.x.ticks = {tk_dir_code}; }}; "
                                        gl.lt_exec(
                                            box_axes_cmd +
                                            _x_tk_cmd +
                                            f"if (layer.y.minorTicks >= 4) {{ layer.y.ticks = {tk_with_minor}; }} else {{ layer.y.minorTicks = {minor_cnt}; layer.y.ticks = {tk_dir_code}; }}; "
                                            f"layer.x.thickness = {frame_lw}; layer.y.thickness = {frame_lw}; "
                                            f"layer.x2.thickness = {frame_lw}; layer.y2.thickness = {frame_lw}; "
                                            f"layer.x.color = {_ik_c}; layer.y.color = {_ik_c}; "
                                            f"layer.x2.color = {_ik_c}; layer.y2.color = {_ik_c}; "
                                            f"layer.x.label.bold = {tk_bold_code}; layer.y.label.bold = {tk_bold_code}; "
                                            f"layer.x.label.color = {_ik_c}; layer.y.label.color = {_ik_c}; "
                                            f"if (exist(xb, 16)) {{ xb.color = {_ik_c}; }}; "
                                            f"if (exist(yl, 16)) {{ yl.color = {_ik_c}; }}; "
                                            f"if (exist(Legend, 16)) {{ Legend.color = {_ik_c}; Legend.fsize = {uni_leg_fs}; }};"
                                        )
                                        if _ink_rgb == (0, 0, 0):
                                            _apply_oc_layer_frame(
                                                app, gname, li,
                                                open_l=(axes_frame == "open_l"),
                                                dual_primary=is_dual_y_graph,
                                            )
                                    legend_polished = True

                                # Honor explicit quantitative major_step on X/Y1/Y2 axes across all templates & architectures
                                raw_p_list = cfg_data.get("panels") if isinstance(cfg_data.get("panels"), list) else []
                                p_cfg_step = (
                                    raw_p_list[0]
                                    if (is_dual_y_graph and len(raw_p_list) == 1 and isinstance(raw_p_list[0], dict))
                                    else (raw_p_list[li] if (li < len(raw_p_list) and isinstance(raw_p_list[li], dict)) else {})
                                )
                                if _apply_panel_major_steps(
                                    app, gl, p_cfg_step, is_dual_overlay=(is_dual_y_graph and li == 1),
                                    op=op, gname=gname, layer_idx0=li,
                                ):
                                    legend_polished = True
                                if (not (is_dual_y_graph and li == 1)) and _harmonize_axis_tick_label_pt(app, gl):
                                    legend_polished = True

                                # Symmetric Dual-Y color & unit binding across ALL themes (left Y1 <-> y1 curve/axis, right Y2 <-> y2 curve/axis)
                                if is_dual_y_graph and not arch_applied.startswith("semi_"):
                                    try:
                                        if li == 0:
                                            y1_hex = str(first_p.get("y1_color") or "").strip().lstrip("#")
                                            if len(y1_hex) != 6:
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
                                            _xp = (cfg_data.get("panels") or [{}])[0].get("x_axis") or {}
                                            _xl, _xu = str(_xp.get("label") or "").strip(), str(_xp.get("unit") or "").strip()
                                            if not cfg_x_rich and _xl and _xu and f"({_xu})" not in _xl:
                                                _full_x = f"{_xl} ({_xu})".replace('"', "'")
                                                _xb_txt = _full_x if arch == "aps_prl_serif" else f"\\b({_full_x})"
                                                gl.lt_exec(f'if (exist(xb, 16)) {{ xb.text$ = "{_xb_txt}"; }};')
                                        elif li == 1:
                                            y2_hex = str(first_p.get("y2_color") or "").strip().lstrip("#")
                                            if len(y2_hex) != 6:
                                                for _p in (cfg_data.get("panels") or []):
                                                    for _ly in (_p.get("layers") or []):
                                                        if str(_ly.get("y_axis") or "").lower() == "y2":
                                                            _ss = _ly.get("series") or []
                                                            if _ss and _ss[0].get("color"):
                                                                y2_hex = str(_ss[0]["color"]).strip().lstrip("#")
                                                                break
                                            if len(y2_hex) == 6:
                                                r2, g2, b2 = int(y2_hex[0:2], 16), int(y2_hex[2:4], 16), int(y2_hex[4:6], 16)
                                                gl.lt_exec(
                                                    f"layer.y2.color = color({r2}, {g2}, {b2}); "
                                                    f"layer.y2.label.color = color({r2}, {g2}, {b2}); "
                                                    f"if (exist(yr, 16)) {{ yr.color = color({r2}, {g2}, {b2}); }};"
                                                )
                                            if cfg_y2_rich:
                                                y2r_esc = cfg_y2_rich.replace('"', "'")
                                                gl.lt_exec(f'if (exist(yr, 16)) {{ yr.text$ = "{y2r_esc}"; }};')
                                    except Exception:
                                        pass

                                # Ensure zero background grid unless subtle_grid, horizontal-guide arch, band_structure k-dividers, or v9.7.4 grid_x/grid_y is active
                                if not meta.get("subtle_grid") and not _has_up_grid and _mode_gp != "band_structure" and arch not in _hgrid_archs:
                                    gl.lt_exec("layer.x.grid.show = 0; layer.y.grid.show = 0;")
                                if meta.get("hide_title", False):
                                    gl.lt_exec(
                                        "if (exist(GraphTitle, 16)) { label -r GraphTitle; }; "
                                        "if (exist(PnlTitle1, 16)) { label -r PnlTitle1; };"
                                    )
                                    legend_polished = True
                                mode_lc = str(meta.get("mode") or "").lower()
                                if mode_lc == "matrix_heatmap":
                                    # Keep clean right clearance so colorbar title never crowds tick numbers or triggers ERR_VISUAL_COLORBAR_CLIP on fixed=1 journal pages
                                    _fix_hm, _fac_hm = _is_layer_fixed_scale(app)
                                    if is_ppt_page:
                                        _sp_fs, _sp_tfs = 12.0, 14.0
                                    elif _fix_hm:
                                        _sp_fs, _sp_tfs = round(7.4 / max(0.1, _fac_hm), 2), round(8.5 / max(0.1, _fac_hm), 2)
                                    else:
                                        _sp_fs, _sp_tfs = 9.5, 10.8
                                    gl.lt_exec(f"if (exist(SPECTRUM1, 16)) {{ SPECTRUM1.fsize = {_sp_fs}; SPECTRUM1.title.fsize = {_sp_tfs}; }};")
                                    legend_polished = True
                                elif mode_lc == "dumbbell_slope_plot":
                                    # Bolden dumbbell connector lines for crisp publication visibility
                                    gl.lt_exec("loop(ii, 1, 12) { set %(%H, ii) -w 1800; };")
                                    legend_polished = True
                                if axes_frame == "open_l":
                                    gl.lt_exec("layer.x.showAxes = 1; layer.y.showAxes = 1; layer.x2.ticks = 0; layer.y2.ticks = 0;")
                                    _apply_oc_layer_frame(app, gname, li, open_l=(not (is_dual_y_graph and li == 1)))
                                    legend_polished = True
                                # Native wide_2x1 hero page geometry (matches physical font size of 3x 4:3 subpanels below in hero_top_1x3)
                                canvas_aspect = str(meta.get("canvas_aspect") or "standard").strip().lower()
                                _p_geom_cfg = p_cfg_step if isinstance(p_cfg_step, dict) else {}
                                _y1_geom_cfg = _p_geom_cfg.get("y1_axis") if isinstance(_p_geom_cfg.get("y1_axis"), dict) else {}
                                _y1_is_log_geom = str(_y1_geom_cfg.get("scale") or "").strip().lower() == "log10"
                                if li == 0 and canvas_aspect == "dos_narrow" and len(gp) == 1 and (not is_multi_panel):
                                    if is_ppt_page:
                                        gl.lt_exec("layer.unit = 1; layer.left = 10.0; layer.width = 48.0; layer.x.label.pt = 13.5; if (exist(xb, 16)) { xb.fsize = 15.0; }; if (exist(Legend, 16)) { Legend.fsize = 12.5; };")
                                    else:
                                        _dos_fixed_lt = _build_fixed_scale_lock_lt(op, app, gp, is_ppt=False)
                                        gl.lt_exec("layer.unit = 1; layer.left = 10.0; layer.width = 48.0; " + _dos_fixed_lt + "doc -uw;")
                                    legend_polished = True
                                elif li == 0 and canvas_aspect == "square_1x1" and len(gp) == 1 and (not is_multi_panel):
                                    try:
                                        _pw_sq = float(app.LT_evaluate("page.width"))
                                        _ph_sq = float(app.LT_evaluate("page.height"))
                                    except Exception:
                                        _pw_sq, _ph_sq = 89.0, 67.0
                                    _sq_l, _sq_t, _sq_w, _sq_h = compute_square_layer_box(
                                        _pw_sq,
                                        _ph_sq,
                                        height_pct=68.0 if is_ppt_page else 62.0,
                                        top_pct=10.5 if is_ppt_page else 11.8,
                                    )
                                    _sq_fixed_lt = _build_fixed_scale_lock_lt(op, app, gp, is_ppt=is_ppt_page)
                                    gl.lt_exec(
                                        f"layer.unit = 1; layer.left = {_sq_l}; layer.top = {_sq_t}; "
                                        f"layer.width = {_sq_w}; layer.height = {_sq_h}; " + _sq_fixed_lt + "doc -uw;"
                                    )
                                    legend_polished = True
                                elif li == 0 and canvas_aspect == "wide_2x1" and len(gp) == 1 and (not is_multi_panel):
                                    _wide_fixed_lt = _build_fixed_scale_lock_lt(op, app, gp, is_ppt=is_ppt_page)
                                    op.lt_exec(f'win -a "{gname}"; page.width = page.width * 2.15; page.height = page.height * 0.92;')
                                    try:
                                        import origin_builder as _ob_wd  # type: ignore
                                        import origin_project_io as _opio_wd  # type: ignore

                                        _pw_w_in, _ph_w_in, _, _, _ = _opio_wd._page_dimensions_inches(gp)
                                        if hasattr(_ob_wd, "_PAGE_TARGET_INCHES") and isinstance(_ob_wd._PAGE_TARGET_INCHES, dict):
                                            _ob_wd._PAGE_TARGET_INCHES[gname] = (_pw_w_in, _ph_w_in)
                                    except Exception:
                                        pass
                                    gl.activate()
                                    gl.lt_exec("layer.unit = 1; layer.left = 15.0; layer.top = 6.0; layer.width = 81.5; layer.height = 70.0; " + _wide_fixed_lt + "if (exist(yl, 16)) { yl.left = page.width * 0.045; }; doc -uw;")
                                    legend_polished = True
                                # Expand legacy non-chart_grammar single-panel PPT plot area without disturbing chart_grammar overlay coordinates
                                elif li == 0 and is_ppt_page and mode_lc != "chart_grammar" and len(gp) == 1 and (not is_multi_panel) and (not arch_applied.startswith("semi_")) and mode_lc not in ("matrix_heatmap", "dumbbell_slope_plot", "forest_ci", "forest_ci_plot", "forest_ablation_plot"):
                                    gl.lt_exec("layer.unit = 1; layer.left = 17.5; layer.top = 5.0; layer.width = 77.5; layer.height = 71.5;")
                                    legend_polished = True
                                elif li == 0 and _y1_is_log_geom and canvas_aspect == "standard" and len(gp) == 1 and (not is_multi_panel) and (not is_ppt_page):
                                    # Extra left clearance for wide scientific-notation log10 tick labels (10^-9 .. 10^-3) so YL never bridges ticks
                                    gl.lt_exec("layer.unit = 1; layer.left = 22.5; layer.width = 70.5; if (exist(yl, 16)) { yl.left = page.width * 0.038; };")
                                    legend_polished = True
                                elif li == 0 and _y1_is_log_geom and canvas_aspect == "standard" and is_dual_y_graph and (not is_ppt_page):
                                    # Synchronize extra left clearance across both Dual-Y layers for wide log10 Y1 tick labels
                                    try:
                                        import origin_builder as _ob_dy  # type: ignore
                                        _lr_d = _ob_dy._query_layer_rect_page_pct(op, gp, 1, {}, (20.55, 12.18, 61.65, 61.64))
                                        _ll_d, _lt_d, _lw_d, _lh_d = float(_lr_d[0]), float(_lr_d[1]), float(_lr_d[2]), float(_lr_d[3])
                                    except Exception:
                                        _ll_d, _lt_d, _lw_d, _lh_d = 20.55, 12.18, 61.65, 61.64
                                    _new_ll_d = max(22.5, _ll_d)
                                    _new_lw_d = round(max(50.0, (_ll_d + _lw_d) - _new_ll_d - 0.4), 3)
                                    for _gl_d in gp:
                                        _gl_d.activate()
                                        _gl_d.lt_exec(
                                            f"layer.unit = 1; layer.left = {_new_ll_d:.3f}; layer.top = {_lt_d:.3f}; "
                                            f"layer.width = {_new_lw_d:.3f}; layer.height = {_lh_d:.3f};"
                                        )
                                    gl.activate()
                                    gl.lt_exec("if (exist(yl, 16)) { yl.left = page.width * 0.034; };")
                                    legend_polished = True
                                if li == 0 and (not is_multi_panel) and len(gp) in (1, 2):
                                    if cfg_y_rich:
                                        yr_esc = format_origin_richtext(cfg_y_rich).replace('"', "'")
                                        gl.lt_exec(f'if (exist(yl, 16)) {{ yl.text$ = "{yr_esc}"; }};')
                                        legend_polished = True
                                    elif full_y_title and ("_" not in full_y_title) and ("^" not in full_y_title):
                                        yt_esc = format_origin_richtext(full_y_title).replace('"', "'")
                                        gl.lt_exec(f'if (exist(yl, 16)) {{ yl.text$ = "{yt_esc}"; }};')
                                        legend_polished = True
                                    if cfg_x_rich:
                                        xr_esc = format_origin_richtext(cfg_x_rich).replace('"', "'")
                                        gl.lt_exec(f'if (exist(xb, 16)) {{ xb.text$ = "{xr_esc}"; }};')
                                        legend_polished = True
                                # Apply native Origin \b(...) bold markup to xb/yl/yr on all non-serif themes (and Legend in PPT/bold mode)
                                if arch != "aps_prl_serif":
                                    try:
                                        gl.activate()
                                        # v1.6.0: Coupled right-panel Y-axis label/title hiding + TDOS fill_area
                                        try:
                                            _p_v16 = p_cfg_step if isinstance(p_cfg_step, dict) else {}
                                            _y1_v16 = _p_v16.get("y1_axis") if isinstance(_p_v16.get("y1_axis"), dict) else {}
                                            if _y1_v16.get("hide_labels"):
                                                gl.lt_exec("layer.y.showLabels = 0;")
                                                legend_polished = True
                                            if _y1_v16.get("hide_title"):
                                                gl.lt_exec("if (exist(yl, 16)) { label -r yl; };")
                                                legend_polished = True
                                            _f_cursor = 1
                                            for _ly_f in (_p_v16.get("layers") or []):
                                                if not isinstance(_ly_f, dict):
                                                    continue
                                                _mk_f = str(_ly_f.get("mark") or "").lower()
                                                for _s_f in (_ly_f.get("series") or []):
                                                    if not isinstance(_s_f, dict):
                                                        continue
                                                    _fa = _s_f.get("fill_area")
                                                    if _fa:
                                                        _fc = "#CBD5E1"
                                                        _ft = 55
                                                        _fdir = "left"
                                                        if isinstance(_fa, dict):
                                                            _fc = str(_fa.get("color") or _fc)
                                                            _ft = max(0, min(100, int(_fa.get("transparency", _ft))))
                                                            _fdir = str(_fa.get("direction") or _fdir).lower()
                                                        _hx_f = _fc.strip().lstrip("#")
                                                        if len(_hx_f) == 6:
                                                            _rf, _gf, _bf = int(_hx_f[0:2], 16), int(_hx_f[2:4], 16), int(_hx_f[4:6], 16)
                                                            _pf_mode = 2 if _fdir == "left" else 1
                                                            gl.lt_exec(
                                                                f"range __rf = !{_f_cursor}; "
                                                                f"set __rf -pf {_pf_mode}; "
                                                                f"set __rf -pfb color({_rf},{_gf},{_bf}); set __rf -pft {_ft};"
                                                            )
                                                            legend_polished = True
                                                    _f_cursor += 2 if (bool(_s_f.get("y_err")) and _mk_f in ("line_scatter", "scatter")) else 1
                                        except Exception:
                                            pass
                                        # Harmonize error-bar whiskers to match parent series color & slim 0.66pt stroke
                                        try:
                                            p_err_src = p_cfg_step if isinstance(p_cfg_step, dict) else {}
                                            plot_cursor = 1
                                            for _ly_e in (p_err_src.get("layers") or []):
                                                if not isinstance(_ly_e, dict):
                                                    continue
                                                _mk_e = str(_ly_e.get("mark") or "").lower()
                                                for _s_e in (_ly_e.get("series") or []):
                                                    if not isinstance(_s_e, dict):
                                                        continue
                                                    _has_ye = bool(_s_e.get("y_err")) and _mk_e in ("line_scatter", "scatter")
                                                    if _has_ye:
                                                        _err_idx = plot_cursor + 1
                                                        _hx_e = str(_s_e.get("color") or "").strip().lstrip("#")
                                                        if len(_hx_e) == 6:
                                                            _re, _ge, _be = int(_hx_e[0:2], 16), int(_hx_e[2:4], 16), int(_hx_e[4:6], 16)
                                                            gl.lt_exec(f"range __re = !{_err_idx}; set __re -c color({_re},{_ge},{_be}); set __re -w 330;")
                                                        plot_cursor += 2
                                                    else:
                                                        plot_cursor += 1
                                        except Exception:
                                            pass
                                        want_bold_axis = (meta.get("cfg_font_weight") == "bold" and arch not in _open_l_archs) or (
                                            is_ppt_page and meta.get("cfg_font_weight") != "normal" and arch not in _open_l_archs
                                        )
                                        # Harmonize DataPlot XYL label overlays (e.g. dumbbell +delta labels) from Times New Roman to Arial via Origin C (avoiding PyOrigin Theme C-API)
                                        try:
                                            if _ensure_origin_c_helpers(app):
                                                app.LT_evaluate(
                                                    f'sciorigin_local_harmonize_dataplot_labels("{_sanitize_lt_str(gname)}", {int(li)}, {1 if want_bold_axis else 0})'
                                                )
                                        except Exception:
                                            pass
                                        _is_fix_ax, _fac_ax = _is_layer_fixed_scale(app)
                                        _ax_fl_th = round(7.95 / max(0.1, _fac_ax), 2) if _is_fix_ax else 9.6
                                        _ax_fl_tg = round(8.0 / max(0.1, _fac_ax), 2) if _is_fix_ax else 10.0
                                        ax_objs = ("yr",) if (is_dual_y_graph and li == 1) else ("xb", "yl")
                                        for obj_nm in ax_objs:
                                            cur_t = str(op.get_lt_str(f"{obj_nm}.text$") or "").strip()
                                            if cur_t:
                                                rt_t = format_origin_richtext(cur_t)
                                                esc_t = rt_t.replace('"', "'")
                                                if want_bold_axis and not esc_t.startswith("\\b("):
                                                    esc_t = f"\\b({esc_t})"
                                                elif (not want_bold_axis) and esc_t.startswith("\\b(") and esc_t.endswith(")"):
                                                    inner_t = esc_t[3:-1]
                                                    if inner_t.count("(") == inner_t.count(")"):
                                                        esc_t = inner_t
                                                fs_guard = ""
                                                if is_ppt_page and not _is_fix_ax:
                                                    try:
                                                        _x_lbl_pt = float(app.LT_evaluate("layer.x.label.pt") or 0.0)
                                                    except Exception:
                                                        _x_lbl_pt = 0.0
                                                    if math.isfinite(_x_lbl_pt) and _x_lbl_pt >= 18.0:
                                                        fs_guard = f"if ({obj_nm}.fsize > {round(_x_lbl_pt * 1.12, 2)}) {{ {obj_nm}.fsize = {round(_x_lbl_pt * 1.08, 1)}; }}; "
                                                elif not is_ppt_page:
                                                    fs_guard = f"if ({obj_nm}.fsize < {_ax_fl_th}) {{ {obj_nm}.fsize = {_ax_fl_tg}; }}; "
                                                if esc_t != cur_t or fs_guard:
                                                    gl.lt_exec(f'if (exist({obj_nm}, 16)) {{ {obj_nm}.text$ = "{esc_t}"; {fs_guard}}};')
                                                    legend_polished = True
                                        # Prevent premature Y-axis title auto-shrink so X and Y axis titles share identical pt size across subpanels
                                        if not is_ppt_page and not (is_dual_y_graph and li == 1):
                                            try:
                                                xb_fs_cur = float(app.LT_evaluate("xb.fsize") or 0.0)
                                                yl_fs_cur = float(app.LT_evaluate("yl.fsize") or 0.0)
                                                if xb_fs_cur >= _ax_fl_tg and 0.0 < yl_fs_cur < (xb_fs_cur - 0.15):
                                                    yl_vis = re.sub(r"\\[A-Za-z+-]+\(([^()]*)\)", r"\1", str(op.get_lt_str("yl.text$") or ""))
                                                    if len(yl_vis) <= 30:
                                                        gl.lt_exec(f"yl.fsize = {xb_fs_cur:.2f};")
                                                    elif len(yl_vis) <= 38:
                                                        gl.lt_exec(f"if (yl.fsize < {xb_fs_cur * 0.90:.2f}) {{ yl.fsize = {xb_fs_cur * 0.90:.2f}; }};")
                                            except Exception:
                                                pass
                                        cur_leg = str(op.get_lt_str("Legend.text$") or "")
                                        want_bold_leg = (meta.get("cfg_font_weight") == "bold" and arch not in _open_l_archs and arch != "science_crisp_box") or (
                                            is_ppt_page and meta.get("cfg_font_weight") != "normal" and arch not in _open_l_archs and arch != "science_crisp_box"
                                        )
                                        if cur_leg and want_bold_leg:
                                            import re as _re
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
                                _p_leg_style = str(
                                    (p_cfg_step.get("legend_style") if isinstance(p_cfg_step, dict) else "")
                                    or cfg_data.get("legend_style")
                                    or ""
                                ).strip().lower()
                                if cfg_data.get("show_legend") is False or _p_leg_style == "none":
                                    gl.lt_exec("if (exist(Legend, 16)) { label -r Legend; };")
                                    legend_polished = True
                                elif _p_leg_style == "interior_gap_right":
                                    try:
                                        _xf_g = float(app.LT_evaluate("layer.x.from"))
                                        _xt_g = float(app.LT_evaluate("layer.x.to"))
                                        _yf_g = float(app.LT_evaluate("layer.y.from"))
                                        _yt_g = float(app.LT_evaluate("layer.y.to"))
                                        _gx = _xf_g + 0.58 * (_xt_g - _xf_g)
                                        _gy = _yf_g + 0.40 * (_yt_g - _yf_g)
                                        gl.lt_exec(f"if (exist(Legend, 16)) {{ Legend.attach = 2; Legend.x = {_gx:.4f}; Legend.y = {_gy:.4f}; }};")
                                        legend_polished = True
                                    except Exception:
                                        pass
                                elif _p_leg_style in ("shared_band", "above_frame") and li == 0 and (not is_multi_panel):
                                    _meas_sb = _query_layer_and_obj_page_pct(op, app, gp, gl, 0, "Legend")
                                    if _meas_sb is not None:
                                        (_ll_sb, _lt_sb, _lw_sb, _lh_sb), (_ol_sb, _ot_sb, _ow_sb, _oh_sb), _pw_sb, _ph_sb = _meas_sb
                                        _need_lt_sb = max(15.5 if is_ppt_page else 19.5, round(1.8 + _oh_sb + 2.6, 2))
                                        if _lt_sb < _need_lt_sb - 0.25:
                                            _bot_sb = _lt_sb + _lh_sb
                                            _new_lh_sb = round(max(42.0, _bot_sb - _need_lt_sb), 3)
                                            for _gl_sb in (gp if is_dual_y_graph else (gl,)):
                                                _gl_sb.activate()
                                                _gl_sb.lt_exec(
                                                    f"layer.unit = 1; layer.left = {_ll_sb:.3f}; layer.top = {_need_lt_sb:.3f}; "
                                                    f"layer.width = {_lw_sb:.3f}; layer.height = {_new_lh_sb:.3f};"
                                                )
                                            gl.activate()
                                            _lt_sb, _lh_sb = _need_lt_sb, _new_lh_sb
                                        _leg_l_sb = max(1.8, min(98.2 - _ow_sb, _ll_sb + 0.5 * (_lw_sb - _ow_sb)))
                                        _leg_t_sb = max(1.6, min(max(1.6, _lt_sb - _oh_sb - 2.0), round(0.5 * (_lt_sb - _oh_sb), 2)))
                                        gl.lt_exec(
                                            f"Legend.attach = 1; Legend.left = {(_leg_l_sb / 100.0) * _pw_sb:.2f}; "
                                            f"Legend.top = {(_leg_t_sb / 100.0) * _ph_sb:.2f};"
                                        )
                                        legend_polished = True
                                _pure_xy_modes = ("", "chart_grammar", "dual_y_combo", "curve_with_inset", "xy_fit_and_band", "parity_residual_plot", "roc_pr_curve", "volcano_plot")
                                _pure_xy_marks = ("", "line", "line_only", "lines", "scatter", "line_scatter", "line_symbol", "step", "step_line")
                                _has_fill_or_bar = (mode_lc not in _pure_xy_modes) or any(
                                    str((_ly_c or {}).get("mark") or "").strip().lower() not in _pure_xy_marks
                                    or any(bool((_s_c or {}).get("fill_area") or (_s_c or {}).get("fill_to_baseline")) for _s_c in ((_ly_c or {}).get("series") or []))
                                    for _ly_c in ((_p_geom_cfg.get("layers") if isinstance(_p_geom_cfg, dict) else None) or [])
                                )
                                _allow_wo_lg = (arch not in _hgrid_archs) and (not bool(meta.get("subtle_grid"))) and (not _has_up_grid) and (mode_lc != "band_structure") and (not _has_fill_or_bar)
                                if _reclamp_legend_in_frame(op, app, gp, gl, li, is_ppt=is_ppt_page, legend_style=_p_leg_style, allow_whiteout=_allow_wo_lg):
                                    legend_polished = True
                            except Exception:
                                pass
                except Exception:
                    pass
        # 2d-ann. Editorial storytelling annotations: Origin C GROT_RECT highlight_bands & padded callouts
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

        if layer_ann_specs and graphs_to_style:
            try:
                ann_gname = graphs_to_style[0]
                gp_ann = op.find_graph(ann_gname)
                if gp_ann is not None and len(gp_ann) >= 1:
                    oc_ready = _ensure_origin_c_helpers(app)
                    gn_ann_esc = _sanitize_lt_str(ann_gname)
                    for lyr_idx, h_bands, c_outs in layer_ann_specs:
                        if lyr_idx >= len(gp_ann):
                            continue
                        gl_ann = gp_ann[lyr_idx]
                        gl_ann.activate()
                        is_ppt_ann = ("presentation" in str(meta.get("journal_spec") or "").lower())
                        ann_font_name = "Times New Roman" if arch == "aps_prl_serif" else "Arial"
                        # Logical fsize 9.2 exports at ~7.46 pt physical on unshielded boxed callouts and ~7.95 pt on shielded labels (>= 7.0 pt floor)
                        base_j_fs = 9.2
                        try:
                            x_from_a = float(app.LT_evaluate("layer.x.from"))
                            x_to_a = float(app.LT_evaluate("layer.x.to"))
                            y_from_a = float(app.LT_evaluate("layer.y.from"))
                            y_to_a = float(app.LT_evaluate("layer.y.to"))
                            x_log_a = int(round(float(app.LT_evaluate("layer.x.type") or 1.0))) == 2
                            y_log_a = int(round(float(app.LT_evaluate("layer.y.type") or 1.0))) == 2
                        except Exception:
                            x_from_a, x_to_a, y_from_a, y_to_a = 0.0, 1.0, 0.0, 1.0
                            x_log_a = y_log_a = False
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
                                lbl_raw = str(hb.get("label") or "").strip()
                                yfrac_pre = float(hb.get("label_y_frac", 0.92))
                                # Auto-ensure top headroom above curves inside a labeled X-band so band label never kisses peak data
                                # (never mutate layer.y.to when y1_axis.limits is explicitly locked, to avoid ERR_RENDER_AXIS_LIMITS)
                                p_src_chk = raw_panels_ann[lyr_idx] if (lyr_idx < len(raw_panels_ann) and isinstance(raw_panels_ann[lyr_idx], dict)) else {}
                                _y1_lim_chk = (p_src_chk.get("y1_axis") or {}).get("limits") if isinstance(p_src_chk.get("y1_axis"), dict) else None
                                _has_explicit_ylim = isinstance(_y1_lim_chk, list) and len(_y1_lim_chk) == 2
                                if (not is_y_band) and (not _has_explicit_ylim) and lbl_raw and (not y_log_a) and yfrac_pre >= 0.80 and (y_to_a > y_from_a):
                                    band_ys: List[float] = []
                                    p_src = raw_panels_ann[lyr_idx] if (lyr_idx < len(raw_panels_ann) and isinstance(raw_panels_ann[lyr_idx], dict)) else {}
                                    for _ly_b in (p_src.get("layers") or []):
                                        if not isinstance(_ly_b, dict) or str(_ly_b.get("y_axis") or "y1").lower() == "y2":
                                            continue
                                        for _s_b in (_ly_b.get("series") or []):
                                            if not isinstance(_s_b, dict):
                                                continue
                                            for _xb_v, _yb_v in zip(_s_b.get("x") or [], _s_b.get("y") or []):
                                                if isinstance(_xb_v, (int, float)) and isinstance(_yb_v, (int, float)):
                                                    if (v1 - 0.03 * abs(x_to_a - x_from_a)) <= float(_xb_v) <= (v2 + 0.03 * abs(x_to_a - x_from_a)):
                                                        band_ys.append(float(_yb_v))
                                    if band_ys:
                                        peak_in_band = max(band_ys)
                                        cur_span = y_to_a - y_from_a
                                        need_to = y_from_a + (peak_in_band - y_from_a) / max(0.30, (yfrac_pre - 0.085))
                                        if need_to > y_to_a + 1e-6:
                                            y_to_a = round(max(need_to, peak_in_band + 0.21 * cur_span), 4)
                                            gl_ann.lt_exec(f"layer.y.to = {y_to_a};")
                                r, g, b = _hex_to_rgb_ann(str(hb.get("color") or "#DBEAFE"), (219, 234, 254))
                                if "transparency" in hb:
                                    transp = max(0, min(100, int(hb["transparency"])))
                                elif "alpha" in hb:
                                    transp = max(0, min(100, int(round((1.0 - float(hb["alpha"])) * 100.0))))
                                else:
                                    transp = 72
                                obj_n = f"HBand{lyr_idx + 1}_{bi}"
                                band_ok = False
                                if oc_ready:
                                    if is_y_band:
                                        f1 = 1.0 - _axis_frac(v1, y_from_a, y_to_a, is_log=y_log_a)
                                        f2 = 1.0 - _axis_frac(v2, y_from_a, y_to_a, is_log=y_log_a)
                                        left_p, width_p = 0.3, 99.4
                                        top_p = round(min(f1, f2) * 100.0, 3)
                                        height_p = round(max(0.5, abs(f2 - f1) * 100.0), 3)
                                    else:
                                        f1 = _axis_frac(v1, x_from_a, x_to_a, is_log=x_log_a)
                                        f2 = _axis_frac(v2, x_from_a, x_to_a, is_log=x_log_a)
                                        left_p = round(min(f1, f2) * 100.0, 3)
                                        width_p = round(max(0.5, abs(f2 - f1) * 100.0), 3)
                                        top_p, height_p = 0.3, 99.4
                                    rc_b = float(
                                        app.LT_evaluate(
                                            f'sciorigin_local_add_band("{gn_ann_esc}", {lyr_idx}, "{obj_n}", {left_p}, {top_p}, {width_p}, {height_p}, {r}, {g}, {b}, {transp})'
                                        )
                                    )
                                    band_ok = math.isfinite(rc_b) and int(round(rc_b)) == 1
                                if not band_ok:
                                    continue
                                lbl_esc = _sanitize_lt_str(format_origin_richtext(hb.get("label") or ""))
                                if lbl_esc:
                                    yfrac = float(hb.get("label_y_frac", 0.92))
                                    fsz = float(hb.get("fsize", 14.0 if is_ppt_ann else base_j_fs))
                                    ln_obj = f"HBandLbl{lyr_idx + 1}_{bi}"
                                    if is_y_band:
                                        xfrac_yb = float(hb.get("label_x_frac", 0.78))
                                        vc1 = max(min(y_from_a, y_to_a), min(max(y_from_a, y_to_a), v1))
                                        vc2 = max(min(y_from_a, y_to_a), min(max(y_from_a, y_to_a), v2))
                                        xm_val = x_from_a + (x_to_a - x_from_a) * xfrac_yb
                                        yl_val = 0.5 * (vc1 + vc2)
                                        pos_cmd = (
                                            f'double _xm = layer.x.from + (layer.x.to - layer.x.from) * {xfrac_yb}; '
                                            f'double _yl = ({vc1} + {vc2}) / 2.0; '
                                        )
                                    else:
                                        xm_val = 0.5 * (v1 + v2)
                                        yl_val = y_from_a + (y_to_a - y_from_a) * yfrac
                                        pos_cmd = (
                                            f'double _xm = ({v1} + {v2}) / 2.0; '
                                            f'double _yl = layer.y.from + (layer.y.to - layer.y.from) * {yfrac}; '
                                        )
                                    gl_ann.lt_exec(
                                        pos_cmd
                                        + f'if (exist({ln_obj}, 16)) {{ label -r {ln_obj}; }}; '
                                        + f'label -s -n {ln_obj} "{lbl_esc}"; '
                                        + f'{ln_obj}.attach = 2; {ln_obj}.x = _xm; {ln_obj}.y = _yl; '
                                        + f'{ln_obj}.font = font("{ann_font_name}"); {ln_obj}.fsize = {fsz}; '
                                        + f'{ln_obj}.color = color(55,65,81); {ln_obj}.background = 0; {ln_obj}.frame = 0;'
                                    )
                                    if oc_ready:
                                        app.LT_evaluate(
                                            f'sciorigin_local_style_callout("{gn_ann_esc}", {lyr_idx}, "{ln_obj}", 0, 0, 0, 0, 255, 255, 255, 0)'
                                        )
                                    meas_hb = _query_layer_and_obj_page_pct(op, app, gp_ann, gl_ann, lyr_idx, ln_obj)
                                    if meas_hb is not None:
                                        (ll_b, lt_b, lw_b, lh_b), (ol_b, ot_b, ow_b, oh_b), _, _ = meas_hb
                                        raw_xf_b = _axis_frac_raw(xm_val, x_from_a, x_to_a, is_log=x_log_a)
                                        raw_yf_b = _axis_frac_raw(yl_val, y_from_a, y_to_a, is_log=y_log_a)
                                        tgt_lb = (ll_b + _axis_frac(xm_val, x_from_a, x_to_a, is_log=x_log_a) * lw_b) - 0.5 * ow_b
                                        tgt_tb = (lt_b + (1.0 - _axis_frac(yl_val, y_from_a, y_to_a, is_log=y_log_a)) * lh_b) - 0.5 * oh_b
                                        pad_bx = max(2.4, 0.045 * lw_b) if is_y_band else max(1.0, 0.025 * lw_b)
                                        pad_by = max(1.2, 0.03 * lh_b)
                                        cl_b = max(ll_b + pad_bx, min(ll_b + lw_b - pad_bx - ow_b, tgt_lb))
                                        ct_b = max(lt_b + pad_by, min(lt_b + lh_b - pad_by - oh_b, tgt_tb))
                                        if abs(cl_b - ol_b) > 0.10 or abs(ct_b - ot_b) > 0.10:
                                            xf_b = raw_xf_b + (cl_b - ol_b) / lw_b
                                            yf_b = raw_yf_b - (ct_b - ot_b) / lh_b
                                            nx_b = _frac_to_axis_raw(xf_b, x_from_a, x_to_a, is_log=x_log_a)
                                            ny_b = _frac_to_axis_raw(yf_b, y_from_a, y_to_a, is_log=y_log_a)
                                            gl_ann.lt_exec(f"{ln_obj}.x = {nx_b}; {ln_obj}.y = {ny_b};")
                                bands_applied += 1
                                legend_polished = True
                            except Exception:
                                pass

                        for ci, co in enumerate(c_outs, start=1):
                            if not isinstance(co, dict):
                                continue
                            txt_esc = _sanitize_lt_str(format_origin_richtext(co.get("text") or ""))
                            if not txt_esc or "x" not in co or "y" not in co:
                                continue
                            try:
                                cx = float(co["x"])
                                cy = float(co["y"])
                                r, g, b = _hex_to_rgb_ann(str(co.get("color") or "#1F2937"), (31, 41, 55))
                                raw_co_fs = co.get("fsize", co.get("font_size"))
                                if raw_co_fs is not None:
                                    fsz = float(raw_co_fs)
                                    if not is_ppt_ann and fsz < 8.8:
                                        fsz = max(8.9, round(fsz * 1.24, 2))
                                else:
                                    fsz = 15.0 if is_ppt_ann else base_j_fs
                                use_box = bool(co.get("box", True))
                                align_str = str(co.get("align") or "auto").strip().lower()
                                if align_str == "left":
                                    h_align_code = 0
                                elif align_str == "right":
                                    h_align_code = 2
                                elif align_str == "center":
                                    h_align_code = 1
                                else:
                                    x_frac_co = _axis_frac(cx, x_from_a, x_to_a, is_log=x_log_a)
                                    h_align_code = 0 if x_frac_co <= 0.30 else (2 if x_frac_co >= 0.75 else 1)
                                co_obj = f"Callout{lyr_idx + 1}_{ci}"
                                bg_cmd = f'{co_obj}.background = 1; {co_obj}.frame = 1;' if use_box else f'{co_obj}.background = 0; {co_obj}.frame = 0;'
                                gl_ann.lt_exec(
                                    f'if (exist({co_obj}, 16)) {{ label -r {co_obj}; }}; '
                                    f'label -s -n {co_obj} "{txt_esc}"; '
                                    f'{co_obj}.attach = 2; {co_obj}.x = {cx}; {co_obj}.y = {cy}; '
                                    f'{co_obj}.font = font("{ann_font_name}"); {co_obj}.fsize = {fsz}; '
                                    f'{co_obj}.color = color({r},{g},{b}); {bg_cmd}'
                                )
                                if oc_ready:
                                    br, bg_c, bb = _hex_to_rgb_ann(str(co.get("border_color") or "#94A3B8"), (148, 163, 184))
                                    fr, fg_c, fb = _hex_to_rgb_ann(str(co.get("fill_color") or "#FFFFFF"), (255, 255, 255))
                                    app.LT_evaluate(
                                        f'sciorigin_local_style_callout("{gn_ann_esc}", {lyr_idx}, "{co_obj}", {1 if use_box else 0}, {br}, {bg_c}, {bb}, {fr}, {fg_c}, {fb}, 0)'
                                    )
                                # Translate left/center/right anchor differentially (independent of Origin .anchor) and clamp inside layer spines
                                meas_co = _query_layer_and_obj_page_pct(op, app, gp_ann, gl_ann, lyr_idx, co_obj)
                                if meas_co is not None:
                                    (ll_c, lt_c, lw_c, lh_c), (ol_c, ot_c, ow_c, oh_c), _, _ = meas_co
                                    raw_xf_c = _axis_frac_raw(cx, x_from_a, x_to_a, is_log=x_log_a)
                                    raw_yf_c = _axis_frac_raw(cy, y_from_a, y_to_a, is_log=y_log_a)
                                    anch_xp = ll_c + _axis_frac(cx, x_from_a, x_to_a, is_log=x_log_a) * lw_c
                                    anch_yp = lt_c + (1.0 - _axis_frac(cy, y_from_a, y_to_a, is_log=y_log_a)) * lh_c
                                    tgt_l = anch_xp if h_align_code == 0 else ((anch_xp - ow_c) if h_align_code == 2 else (anch_xp - 0.5 * ow_c))
                                    tgt_t = anch_yp - 0.5 * oh_c
                                    pad_cx = max(1.25, 0.036 * lw_c)
                                    pad_cy = max(1.25, 0.038 * lh_c)
                                    max_cl = ll_c + lw_c - pad_cx - ow_c
                                    cl_c = max(ll_c + pad_cx, min(max_cl, tgt_l)) if max_cl >= (ll_c + pad_cx) else (ll_c + 0.5 * (lw_c - ow_c))
                                    max_ct = lt_c + lh_c - pad_cy - oh_c
                                    ct_c = max(lt_c + pad_cy, min(max_ct, tgt_t)) if max_ct >= (lt_c + pad_cy) else (lt_c + 0.5 * (lh_c - oh_c))
                                    if abs(cl_c - ol_c) > 0.12 or abs(ct_c - ot_c) > 0.12:
                                        xf_c = raw_xf_c + (cl_c - ol_c) / lw_c
                                        yf_c = raw_yf_c - (ct_c - ot_c) / lh_c
                                        nx_c = _frac_to_axis_raw(xf_c, x_from_a, x_to_a, is_log=x_log_a)
                                        ny_c = _frac_to_axis_raw(yf_c, y_from_a, y_to_a, is_log=y_log_a)
                                        gl_ann.lt_exec(f"{co_obj}.x = {nx_c}; {co_obj}.y = {ny_c};")
                                callouts_applied += 1
                                legend_polished = True
                            except Exception:
                                pass
            except Exception:
                pass

        for gn_st in graphs_to_style:
            try:
                op.lt_exec(f'win -a "{_sanitize_lt_str(gn_st)}"; doc -uw;')
            except Exception:
                pass
            _POLISHED_GRAPHS[(app_key, gn_st)] = {
                "arch": arch_applied,
                "bands": bands_applied,
                "callouts": callouts_applied,
                "legend_polished": legend_polished,
            }

        # Merge cached before_export polish stats into cumulative report for before_save
        for gn_all in graph_names:
            prev_st = _POLISHED_GRAPHS.get((app_key, gn_all))
            if prev_st and gn_all not in graphs_to_style:
                if not arch_applied and prev_st.get("arch"):
                    arch_applied = str(prev_st["arch"])
                bands_applied += int(prev_st.get("bands", 0))
                callouts_applied += int(prev_st.get("callouts", 0))

        if is_before_export:
            res_pre = {
                "polished": True,
                "stage": "before_export",
                "graphs": graphs_to_style,
                "style_architecture": arch_applied,
                "annotations_applied": {"highlight_bands": bands_applied, "callouts": callouts_applied},
            }
            _write_report(res_pre)
            return res_pre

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
        primary_modified_now = (primary_graph in graphs_to_style) and bool(arch_applied or meta.get("subtle_grid") or meta.get("soft_ink") or legend_polished)
        if primary_graph and primary_modified_now:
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
                    raster_reexports = [rf for rf in reexported_files if Path(rf).suffix.lower() in (".png", ".tif", ".tiff")]
                    if raster_reexports and prev_dir.is_dir():
                        try:
                            from PIL import Image  # type: ignore
                            src_im = Image.open(raster_reexports[-1]).convert("RGB")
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
