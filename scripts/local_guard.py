#!/usr/bin/env python3
"""Local guardrails and workflow helpers for OriginSci:
1. Pre-flight config validation + optional --fix auto-repair (journal vs PPT preset, font floors, exact-case whitelist).
2. Preset scaffolding (init-preset) for Nature/ACS/Cell/PPT configs.
3. Manifest expansion (expand-manifest) for --manifest batch.json pre-validation & post-audit.
4. Post-export audit (audit-pdf & post-audit) via PyMuPDF (non-empty .opju/.pdf, physical mm width/height, fonts, min pt).
5. Health & safe Origin -Embedding PID snapshot/cleanup (never touches user's interactive desktop Origin sessions).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

LOCAL_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = LOCAL_ROOT / "styles" / "local_rules.json"
PRESETS_PATH = LOCAL_ROOT / "presets" / "local_journal_presets.json"
LOCAL_CONFIG_PATH = LOCAL_ROOT / "env" / "local_config.json"
SCHEMA_PATH_POSIX = (LOCAL_ROOT / "schemas" / "figure_config.schema.json").as_posix()
os.environ.setdefault("PYTHONNOUSERSITE", "1")
SKILL_VERSION = "1.11.0"
SHARED_STATE_DIR = Path(os.path.expanduser("~")) / ".origin_sci_local"
SHARED_YIELD_FILE = SHARED_STATE_DIR / "com.yield"


def load_local_env_config() -> Dict[str, Any]:
    if LOCAL_CONFIG_PATH.is_file():
        try:
            return json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def resolve_python_exe() -> str:
    env_py = os.environ.get("SCIORIGIN_PYTHON", "").strip()
    if env_py and Path(env_py).is_file():
        return env_py
    cfg_py = str(load_local_env_config().get("python_exe") or "").strip()
    if cfg_py and Path(cfg_py).is_file():
        return cfg_py
    default_py = r"D:\conda-envs\hfo2-plot\python.exe"
    if Path(default_py).is_file():
        return default_py
    return sys.executable or "python"


_DLL_DIR_HANDLES: List[Any] = []


def bootstrap_conda_dll_paths() -> None:
    """Prepend Conda Library\\bin to PATH and hold add_dll_directory handles to prevent Windows 0xc06d007f BLAS/MKL crashes."""
    if os.name != "nt":
        return
    roots: List[Path] = []
    for cand in (sys.executable, resolve_python_exe()):
        if cand:
            p = Path(cand)
            if p.is_file():
                rp = p.resolve().parent
                if rp not in roots:
                    roots.append(rp)
    extra_dirs: List[str] = []
    seen: Set[str] = set()
    for r in roots:
        for sub in (r, r / "Library" / "bin", r / "Library" / "mingw-w64" / "bin", r / "Library" / "usr" / "bin", r / "Scripts", r / "DLLs"):
            if sub.is_dir():
                s = str(sub)
                sl = s.lower()
                if sl not in seen:
                    seen.add(sl)
                    extra_dirs.append(s)
                    if hasattr(os, "add_dll_directory"):
                        try:
                            _DLL_DIR_HANDLES.append(os.add_dll_directory(s))
                        except Exception:
                            pass
    if extra_dirs:
        cur_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.pathsep.join(extra_dirs + ([cur_path] if cur_path else []))


bootstrap_conda_dll_paths()

UPSTREAM_WIDTH_MM: Dict[str, float] = {
    "nature_single_89mm": 89.0,
    "nature_double_183mm": 183.0,
    "science_single_55mm": 55.0,
    "science_double_184mm": 184.0,
    "cell_single_85mm": 85.0,
    "cell_double_174mm": 174.0,
    "acs_single_3.25in": 82.55,
    "ieee_single_3.5in": 88.9,
}

SKIP_STRING_KEYS = {
    "$schema", "output_dir", "input_file", "data", "data_path", "data_file", "csv_path",
    "file", "style_preset", "style_architecture", "color_lock", "color_lock_file", "color_lock_applied",
    "theme", "palette", "journal_spec", "canvas_aspect",
    "mode", "panel_id", "coupled_y_group", "table_key", "formats", "crop", "compression",
    "color", "marker_style", "line_style", "legend_style", "mark", "axis",
    "layout_backend", "align_mode", "align", "scale_elements",
    "source_opju", "source_image", "output_opju_name", "layout_name", "graph_name",
    "kind", "fit_mode", "anchor", "backend", "book", "sheet", "source", "strategy",
    "formula_policy", "rescale", "missing", "clipping", "render_path", "reference_image",
    "energy_reference", "divider_style", "fermi_line_style", "k_col", "energy_col", "dos_file",
    "panel_mode", "preset_file", "subtype", "template_override", "share_x_with", "share_y_with",
    "coord", "which", "axis_kind", "scale", "variant", "locale",
}


def normalize_compose_layout_dict(cfg: Dict[str, Any]) -> List[str]:
    """Normalize legacy grid layout keys (`nrows`/`ncols` -> `rows`/`cols`) for upstream `compose_figure`."""
    notes: List[str] = []
    if not isinstance(cfg, dict):
        return notes
    lay = cfg.get("layout")
    if isinstance(lay, dict) and str(lay.get("type") or "grid").strip().lower() == "grid":
        if "nrows" in lay:
            nr_v = lay.pop("nrows")
            if "rows" not in lay:
                lay["rows"] = nr_v
            notes.append(f"layout.nrows -> layout.rows={lay.get('rows')}")
        if "ncols" in lay:
            nc_v = lay.pop("ncols")
            if "cols" not in lay:
                lay["cols"] = nc_v
            notes.append(f"layout.ncols -> layout.cols={lay.get('cols')}")
    return notes


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_json(path: Path, data: Dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _iter_strings(obj: Any, prefix: str = "") -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in SKIP_STRING_KEYS:
                continue
            out.extend(_iter_strings(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_iter_strings(v, f"{prefix}[{i}]"))
    elif isinstance(obj, str):
        out.append((prefix, obj))
    return out


def _iter_font_fields(obj: Any, prefix: str = "") -> List[Tuple[str, str, float]]:
    out: List[Tuple[str, str, float]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and any(tok in k.lower() for tok in ("font_size", "fontsize", "_pt")):
                if any(tok in k.lower() for tok in ("axis_title", "title_font", "tick", "legend", "callout", "panel_tag", "label_font")):
                    out.append((p, k.lower(), float(v)))
            else:
                out.extend(_iter_font_fields(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_iter_font_fields(v, f"{prefix}[{i}]"))
    return out


def _fix_obj_recursive(
    obj: Any,
    whitelist: List[str],
    min_axis: float,
    min_tick: float,
    min_legend: float,
    changes: List[str],
    prefix: str = "",
) -> Any:
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            p = f"{prefix}.{k}" if prefix else str(k)
            if k in SKIP_STRING_KEYS:
                continue
            if isinstance(v, str):
                new_v = v
                for canonical in whitelist:
                    pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(canonical)}(?![A-Za-z0-9])", re.IGNORECASE)
                    new_v = pat.sub(canonical, new_v)
                if new_v != v:
                    obj[k] = new_v
                    changes.append(f"case: {p} '{v}' -> '{new_v}'")
            elif isinstance(v, (int, float)) and not isinstance(v, bool) and any(tok in k.lower() for tok in ("font_size", "fontsize", "_pt")):
                kl = k.lower()
                if ("axis_title" in kl or "title_font" in kl) and float(v) < min_axis:
                    obj[k] = min_axis
                    changes.append(f"font: {p} {v} -> {min_axis} pt")
                elif "tick" in kl and float(v) < min_tick:
                    obj[k] = min_tick
                    changes.append(f"font: {p} {v} -> {min_tick} pt")
                elif "legend" in kl and float(v) < min_legend:
                    obj[k] = min_legend
                    changes.append(f"font: {p} {v} -> {min_legend} pt")
            else:
                _fix_obj_recursive(v, whitelist, min_axis, min_tick, min_legend, changes, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = f"{prefix}[{i}]"
            if isinstance(v, str):
                new_v = v
                for canonical in whitelist:
                    pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(canonical)}(?![A-Za-z0-9])", re.IGNORECASE)
                    new_v = pat.sub(canonical, new_v)
                if new_v != v:
                    obj[i] = new_v
                    changes.append(f"case: {p} '{v}' -> '{new_v}'")
            else:
                _fix_obj_recursive(v, whitelist, min_axis, min_tick, min_legend, changes, p)
    return obj


def validate_config(
    config_path: Path,
    target: str = "auto",
    fix: bool = False,
    default_journal_spec: str = "nature_double_183mm",
) -> Dict[str, Any]:
    rules = _load_json(RULES_PATH)
    cfg = _load_json(config_path)

    raw_mode = str(cfg.get("mode") or "").strip().lower()
    is_compose_cfg = raw_mode in ("compose_figure", "compose") or (not raw_mode and isinstance(cfg.get("canvas"), dict) and isinstance(cfg.get("layout"), dict))
    is_native_proj_cfg = raw_mode in ("render_template", "update_existing")
    valid_journal_crops = {"page", "tight_in_page"}

    journal_spec = str(cfg.get("journal_spec") or "").strip()
    export_cfg = cfg.get("export") if isinstance(cfg.get("export"), dict) else {}
    formats = [str(f).lower() for f in (export_cfg.get("formats") or [])]

    eff_target = target
    if eff_target == "auto":
        if "pdf" in formats or "tif" in formats or "tiff" in formats or "eps" in formats:
            eff_target = "journal"
        elif journal_spec == "presentation_4_3":
            eff_target = "ppt"
        else:
            eff_target = "journal"

    floors = rules.get("journal_font_floors_pt") or {}
    min_axis = float(floors.get("axis_title_pt", 8.0)) if eff_target == "journal" else 14.0
    min_tick = float(floors.get("tick_label_pt", 7.0)) if eff_target == "journal" else 12.0
    min_legend = float(floors.get("legend_pt", 7.0)) if eff_target == "journal" else 12.0
    forbidden = set(rules.get("forbidden_journal_specs") or ["presentation_4_3"])
    whitelist = list(rules.get("case_whitelist") or [])

    applied_fixes: List[str] = []
    if fix:
        fixed = copy.deepcopy(cfg)
        if is_compose_cfg and str(fixed.get("mode") or "").strip().lower() != "compose_figure":
            old_m = fixed.get("mode")
            fixed["mode"] = "compose_figure"
            applied_fixes.append(f"mode: '{old_m}' -> 'compose_figure'")
        if eff_target == "journal":
            if (not is_compose_cfg) and (not is_native_proj_cfg):
                if not journal_spec or journal_spec in forbidden:
                    fixed["journal_spec"] = default_journal_spec
                    applied_fixes.append(f"journal_spec: '{journal_spec}' -> '{default_journal_spec}'")
            elif is_compose_cfg and journal_spec in forbidden:
                fixed["journal_spec"] = default_journal_spec
                applied_fixes.append(f"journal_spec: '{journal_spec}' -> '{default_journal_spec}'")
            if not is_native_proj_cfg:
                exp = fixed.setdefault("export", {})
                if isinstance(exp, dict) and str(exp.get("crop") or "").strip() not in valid_journal_crops:
                    old_crop = exp.get("crop")
                    exp["crop"] = "page"
                    applied_fixes.append(f"export.crop: '{old_crop}' -> 'page'")
        if is_compose_cfg:
            applied_fixes.extend(normalize_compose_layout_dict(fixed))
        _fix_obj_recursive(fixed, whitelist, min_axis, min_tick, min_legend, applied_fixes)
        if applied_fixes:
            bak_path = config_path.with_suffix(config_path.suffix + ".bak")
            shutil.copy2(config_path, bak_path)
            _save_json(config_path, fixed)
            cfg = fixed
            raw_mode = str(cfg.get("mode") or "").strip().lower()
            journal_spec = str(cfg.get("journal_spec") or "").strip()
            export_cfg = cfg.get("export") if isinstance(cfg.get("export"), dict) else {}

    blocking: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    if eff_target == "journal":
        if is_compose_cfg:
            canvas_d = cfg.get("canvas") if isinstance(cfg.get("canvas"), dict) else {}
            cw_mm = canvas_d.get("width_mm")
            has_cw = isinstance(cw_mm, (int, float)) and not isinstance(cw_mm, bool) and 40.0 <= float(cw_mm) <= 350.0
            if not journal_spec and not has_cw:
                blocking.append({
                    "code": "LOCAL_MISSING_COMPOSE_WIDTH",
                    "message": "compose_figure requires either canvas.width_mm (40..350 mm) or explicit journal_spec.",
                })
            elif journal_spec in forbidden:
                blocking.append({
                    "code": "LOCAL_FORBIDDEN_PRESENTATION_SPEC",
                    "message": f"journal_spec='{journal_spec}' is a presentation preset and cannot be used for journal submission figures.",
                })
            lay_chk = cfg.get("layout") if isinstance(cfg.get("layout"), dict) else {}
            if str(lay_chk.get("type") or "grid").strip().lower() == "grid" and ("nrows" in lay_chk or "ncols" in lay_chk):
                warnings.append({
                    "code": "COMPOSE_GRID_LEGACY_KEYS",
                    "message": "compose_figure grid layout uses 'rows'/'cols' (not 'nrows'/'ncols'); run validate --fix or let run adapt automatically.",
                })
        elif not is_native_proj_cfg:
            if not journal_spec:
                blocking.append({
                    "code": "LOCAL_MISSING_JOURNAL_SPEC",
                    "message": "Journal target requires explicit journal_spec (e.g., nature_single_89mm, nature_double_183mm, acs_single_3.25in, cell_single_85mm).",
                })
            elif journal_spec in forbidden:
                blocking.append({
                    "code": "LOCAL_FORBIDDEN_PRESENTATION_SPEC",
                    "message": f"journal_spec='{journal_spec}' is a presentation preset and cannot be used for journal submission figures.",
                })
        crop = str(export_cfg.get("crop") or "").strip()
        if crop and crop not in valid_journal_crops:
            warnings.append({
                "code": "LOCAL_CROP_NOT_PAGE",
                "message": f"export.crop='{crop}' may alter physical column width; set export.crop='page' or 'tight_in_page' for journal submission.",
            })

    for path_key, key_l, val in _iter_font_fields(cfg):
        if "axis_title" in key_l or "title_font" in key_l:
            if val < min_axis:
                blocking.append({
                    "code": "LOCAL_FONT_TOO_SMALL",
                    "message": f"{path_key}={val} pt is below {eff_target} axis title floor ({min_axis} pt).",
                })
        elif "tick" in key_l:
            if val < min_tick:
                blocking.append({
                    "code": "LOCAL_FONT_TOO_SMALL",
                    "message": f"{path_key}={val} pt is below {eff_target} tick label floor ({min_tick} pt).",
                })
        elif "legend" in key_l:
            if val < min_legend:
                blocking.append({
                    "code": "LOCAL_FONT_TOO_SMALL",
                    "message": f"{path_key}={val} pt is below {eff_target} legend floor ({min_legend} pt).",
                })

    for path_key, text in _iter_strings(cfg):
        for canonical in whitelist:
            pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(canonical)}(?![A-Za-z0-9])", re.IGNORECASE)
            for m in pattern.finditer(text):
                found = m.group(0)
                if found != canonical:
                    blocking.append({
                        "code": "LOCAL_CASE_MISMATCH",
                        "message": f"{path_key} has '{found}' instead of exact-case '{canonical}' (in: {text!r}).",
                    })

    # Non-blocking DFT / MLIP physical-unit sanity checks (unwrap inline_chart_grammar panels on compose_figure)
    raw_panels_top = cfg.get("panels") if isinstance(cfg.get("panels"), list) else []
    if is_compose_cfg:
        panels = []
        for _cp_item in raw_panels_top:
            if isinstance(_cp_item, dict) and str(_cp_item.get("kind") or "").strip().lower() == "inline_chart_grammar":
                _in_spec = _cp_item.get("spec")
                if isinstance(_in_spec, dict) and isinstance(_in_spec.get("panels"), list):
                    panels.extend(_in_spec["panels"])
    elif is_native_proj_cfg:
        panels = []
    else:
        panels = raw_panels_top
    for p_idx, panel in enumerate(panels):
        if not isinstance(panel, dict):
            continue
        p_id = str(panel.get("panel_id") or f"panel_{p_idx}")
        p_title = str(panel.get("title") or "").lower()
        x_ax = panel.get("x_axis") if isinstance(panel.get("x_axis"), dict) else {}
        y1_ax = panel.get("y1_axis") if isinstance(panel.get("y1_axis"), dict) else {}
        y2_ax = panel.get("y2_axis") if isinstance(panel.get("y2_axis"), dict) else {}
        y1_lbl = str(y1_ax.get("label") or "").lower()
        y1_unit = str(y1_ax.get("unit") or "").strip()
        x_unit = str(x_ax.get("unit") or "").strip()

        if "force" in y1_lbl and y1_unit.lower() in ("ev", "mev"):
            warnings.append({
                "code": "DFT_MLIP_FORCE_UNIT_SANITY",
                "message": f"{p_id}.y1_axis has force label {y1_ax.get('label')!r} with energy unit {y1_unit!r}; expected meV/Å or eV/Å.",
            })
        if ("parity" in p_id.lower() or "parity" in p_title) and x_unit and y1_unit and x_unit.lower() != y1_unit.lower():
            warnings.append({
                "code": "MLIP_PARITY_UNIT_MISMATCH",
                "message": f"{p_id} parity plot has mismatched X unit ({x_unit!r}) vs Y1 unit ({y1_unit!r}).",
            })
        if "arrhenius" in p_title or "arrhenius" in p_id.lower():
            y1_scale = str(y1_ax.get("scale") or "linear").lower()
            if y1_scale != "log10" and "log" not in y1_lbl and "ln" not in y1_lbl:
                warnings.append({
                    "code": "MD_ARRHENIUS_LOG_SCALE",
                    "message": f"{p_id} Arrhenius plot uses linear Y scale without log10/ln label; consider y1_axis.scale='log10'.",
                })

        # Inspect series values for log10 non-positive blocking error, force unit magnitude, and CDF bounds
        xs_all: List[float] = []
        ys_y1: List[float] = []
        ys_y2: List[float] = []
        for lyr in (panel.get("layers") or []):
            if not isinstance(lyr, dict):
                continue
            is_y2_lyr = str(lyr.get("y_axis") or "y1").strip().lower() == "y2"
            for ser in (lyr.get("series") or []):
                if not isinstance(ser, dict):
                    continue
                is_y2_ser = is_y2_lyr or (str(ser.get("y_axis") or "").strip().lower() == "y2")
                target_ys = ys_y2 if is_y2_ser else ys_y1
                for v in (ser.get("x") or []):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        xs_all.append(float(v))
                for v in (ser.get("y") or []):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        target_ys.append(float(v))
        ys_all = ys_y1 + ys_y2
        x_scale = str(x_ax.get("scale") or "linear").lower()
        y1_scale = str(y1_ax.get("scale") or "linear").lower()
        y2_scale = str(y2_ax.get("scale") or "linear").lower()
        if x_scale == "log10" and any(v <= 0.0 for v in xs_all):
            blocking.append({
                "code": "LOCAL_LOG10_NONPOSITIVE",
                "message": f"{p_id}.x_axis uses log10 scale but contains non-positive X values (min={min(xs_all)}).",
            })
        if y1_scale == "log10" and any(v <= 0.0 for v in ys_y1):
            blocking.append({
                "code": "LOCAL_LOG10_NONPOSITIVE",
                "message": f"{p_id}.y1_axis uses log10 scale but contains non-positive Y values (min={min(ys_y1)}).",
            })
        if y2_scale == "log10" and any(v <= 0.0 for v in ys_y2):
            blocking.append({
                "code": "LOCAL_LOG10_NONPOSITIVE",
                "message": f"{p_id}.y2_axis uses log10 scale but contains non-positive Y2 values (min={min(ys_y2)}).",
            })
        if "force" in y1_lbl and y1_unit.lower() in ("ev/a", "ev/å") and ys_y1 and max(abs(v) for v in ys_y1) > 5.0:
            warnings.append({
                "code": "DFT_MLIP_FORCE_MAGNITUDE_UNIT",
                "message": f"{p_id}.y1_axis is labeled {y1_unit!r} but values reach {max(ys_y1):.2f}; check if data is actually in meV/Å.",
            })
        if ("cdf" in p_id.lower() or "cumulative" in y1_lbl) and y1_unit == "%" and ys_all and (min(ys_all) < -1.0 or max(ys_all) > 105.0):
            warnings.append({
                "code": "MLIP_CDF_RANGE_SANITY",
                "message": f"{p_id} CDF values [{min(ys_all):.1f}, {max(ys_all):.1f}] exceed [0, 100]%.",
            })

    # v1.6.0 Deterministic Physics Guardrails (Band k-ticks, Ref-line legend leak, In-gap DOS focus, Coupled Y-axis)
    _ref_line_re = re.compile(
        r"^(?:vbm\s*0?|ef\s*0?|e[_\s-]?f|fermi(?:\s+level)?|zero[_\s-]*line|ref(?:erence)?[_\s-]*line|baseline|k[_\s-]*guide\d*)$",
        re.I,
    )
    _bare_gamma_set = {"G", "g", "Gamma", "GAMMA", "gamma", "Γ", "γ"}
    physics_fixed = False
    coupled_groups: Dict[str, List[Tuple[str, Any, Any]]] = {}
    band_panels_y: List[Tuple[str, Any, Any]] = []
    dos_panels_y: List[Tuple[str, Any, Any]] = []

    for idx_p, panel in enumerate(panels):
        if not isinstance(panel, dict):
            continue
        p_id = str(panel.get("panel_id") or f"panel_{idx_p}")
        p_title = str(panel.get("title") or cfg.get("title") or "")
        x_ax = panel.get("x_axis") if isinstance(panel.get("x_axis"), dict) else {}
        y1_ax = panel.get("y1_axis") if isinstance(panel.get("y1_axis"), dict) else {}
        x_lbl = str(x_ax.get("label") or "")
        y1_lbl = str(y1_ax.get("label") or "")

        # 1. BAND_NUMERIC_KPATH_AXIS
        is_band_panel = (
            "band" in p_id.lower()
            or "band structure" in p_title.lower()
            or "k-path" in x_lbl.lower()
            or "k path" in x_lbl.lower()
        )
        k_ticks = x_ax.get("k_ticks")
        has_v974_custom_ticks = (
            isinstance(x_ax.get("tick_positions"), list) and len(x_ax.get("tick_positions") or []) >= 2
            and isinstance(x_ax.get("tick_labels"), list) and len(x_ax.get("tick_labels") or []) == len(x_ax.get("tick_positions") or [])
        )
        if is_band_panel:
            band_panels_y.append((p_id, y1_ax.get("limits"), y1_ax.get("major_step")))
            if not ((isinstance(k_ticks, list) and len(k_ticks) >= 2) or has_v974_custom_ticks):
                if "k-path" in x_lbl.lower() or "k path" in x_lbl.lower() or "|" in x_lbl:
                    blocking.append({
                        "code": "BAND_NUMERIC_KPATH_AXIS",
                        "message": f"{p_id}.x_axis puts k-path symbols in axis title ({x_lbl!r}) without structured x_axis.k_ticks; bind high-symmetry positions/labels via x_axis.k_ticks instead.",
                    })
            else:
                bad_g = [kt for kt in k_ticks if isinstance(kt, dict) and str(kt.get("label") or "").strip() in _bare_gamma_set]
                if bad_g:
                    if fix:
                        for kt in bad_g:
                            kt["label"] = "\\g(G)"
                        physics_fixed = True
                        applied_fixes.append(f"{p_id}.x_axis.k_ticks: escaped {len(bad_g)} bare Gamma label(s) to \\g(G)")
                    else:
                        blocking.append({
                            "code": "BAND_NUMERIC_KPATH_AXIS",
                            "message": f"{p_id}.x_axis.k_ticks contains unescaped bare Gamma label(s); use '\\g(G)' or run validate --fix.",
                        })

        # 2. LEGEND_REFERENCE_LINE_LEAK
        if cfg.get("show_legend", True):
            for lyr in (panel.get("layers") or []):
                if not isinstance(lyr, dict):
                    continue
                for ser in (lyr.get("series") or []):
                    if not isinstance(ser, dict):
                        continue
                    sname = str(ser.get("name") or "").strip()
                    smeta = ser.get("meta") if isinstance(ser.get("meta"), dict) else {}
                    if sname and _ref_line_re.match(sname) and not smeta.get("skip_legend"):
                        if fix:
                            ser.setdefault("meta", {})["skip_legend"] = True
                            physics_fixed = True
                            applied_fixes.append(f"{p_id}: set meta.skip_legend=True on reference series {sname!r}")
                        else:
                            blocking.append({
                                "code": "LEGEND_REFERENCE_LINE_LEAK",
                                "message": f"{p_id}: reference/baseline series {sname!r} will leak into legend; set meta.skip_legend=True or run validate --fix.",
                            })

        # 3. DOS_INGAP_FEATURE_SQUASHED (vertical Energy-on-Y DOS panels)
        is_vert_dos = ("dos" in x_lbl.lower() and ("energy" in y1_lbl.lower() or "vbm" in y1_lbl.lower() or "e_f" in y1_lbl.lower())) or (
            "pdos" in p_id.lower() and "dos" in x_lbl.lower()
        )
        if is_vert_dos:
            dos_panels_y.append((p_id, y1_ax.get("limits"), y1_ax.get("major_step")))
            dos_pairs: List[Tuple[float, float]] = []
            for lyr in (panel.get("layers") or []):
                if not isinstance(lyr, dict):
                    continue
                for ser in (lyr.get("series") or []):
                    if not isinstance(ser, dict):
                        continue
                    smeta = ser.get("meta") if isinstance(ser.get("meta"), dict) else {}
                    if smeta.get("skip_legend") or _ref_line_re.match(str(ser.get("name") or "").strip()):
                        continue
                    for xv, yv in zip(ser.get("x") or [], ser.get("y") or []):
                        if isinstance(xv, (int, float)) and isinstance(yv, (int, float)):
                            dos_pairs.append((float(xv), float(yv)))
            if dos_pairs:
                x_lims = x_ax.get("limits")
                if isinstance(x_lims, list) and len(x_lims) == 2 and isinstance(x_lims[1], (int, float)) and float(x_lims[1]) > 0:
                    eff_xmax = float(x_lims[1])
                else:
                    eff_xmax = max((xv for xv, _ in dos_pairs), default=0.0)
                ingap_xs = [xv for xv, yv in dos_pairs if 0.35 <= yv <= 3.65 and xv > 0.0]
                if eff_xmax > 0.0 and ingap_xs:
                    ingap_peak = max(ingap_xs)
                    if 0.0 < ingap_peak < 0.15 * eff_xmax:
                        rec_xmax = round(max(ingap_peak * 2.2, 5.0), 1)
                        if fix:
                            x_ax["limits"] = [0.0, rec_xmax]
                            physics_fixed = True
                            applied_fixes.append(f"{p_id}.x_axis.limits: focused DOS x_max from {eff_xmax:g} to {rec_xmax:g} for in-gap peak ({ingap_peak:.2f})")
                        else:
                            blocking.append({
                                "code": "DOS_INGAP_FEATURE_SQUASHED",
                                "message": f"{p_id}: in-gap DOS peak ({ingap_peak:.2f}) occupies <15% of X range ({eff_xmax:g}); set x_axis.limits=[0.0, {rec_xmax:g}] or run validate --fix.",
                            })

        # 4. COUPLED_Y_AXIS_MISMATCH tracking
        cg = str(panel.get("coupled_y_group") or "").strip()
        if cg:
            coupled_groups.setdefault(cg, []).append((p_id, y1_ax.get("limits"), y1_ax.get("major_step")))

        peer_lims = cfg.get("coupled_peer_y_limits")
        if isinstance(peer_lims, list) and len(peer_lims) == 2 and isinstance(y1_ax.get("limits"), list) and len(y1_ax["limits"]) == 2:
            if abs(float(y1_ax["limits"][0]) - float(peer_lims[0])) > 1e-6 or abs(float(y1_ax["limits"][1]) - float(peer_lims[1])) > 1e-6:
                blocking.append({
                    "code": "COUPLED_Y_AXIS_MISMATCH",
                    "message": f"{p_id}.y1_axis.limits {y1_ax['limits']} does not match coupled_peer_y_limits {peer_lims}.",
                })

        # 5. DEFECT_EF_OUTSIDE_BANDGAP (v1.7.0)
        is_defect_panel = (
            "defect" in p_id.lower()
            or "defect" in p_title.lower()
            or ("formation" in y1_lbl.lower() and ("e_f" in x_lbl.lower() or "fermi" in x_lbl.lower() or "vbm" in x_lbl.lower()))
        )
        if is_defect_panel:
            band_gap_ev = panel.get("band_gap_ev") if isinstance(panel.get("band_gap_ev"), (int, float)) else cfg.get("band_gap_ev")
            x_lims_def = x_ax.get("limits")
            def_series = [
                ser
                for lyr in (panel.get("layers") or [])
                if isinstance(lyr, dict)
                for ser in (lyr.get("series") or [])
                if isinstance(ser, dict)
            ]
            all_def_xs = [float(xv) for ser in def_series for xv in (ser.get("x") or []) if isinstance(xv, (int, float))]
            ef_issues: List[str] = []
            if isinstance(band_gap_ev, (int, float)) and float(band_gap_ev) > 0:
                eg_val = float(band_gap_ev)
                if not (isinstance(x_lims_def, list) and len(x_lims_def) == 2):
                    ef_issues.append(f"missing x_axis.limits for band_gap_ev={eg_val:g}")
                else:
                    if float(x_lims_def[0]) < -0.25 or float(x_lims_def[1]) > eg_val + 0.25:
                        ef_issues.append(f"x_axis.limits {x_lims_def} extends outside [0, {eg_val:g}] eV bandgap")
            elif isinstance(x_lims_def, list) and len(x_lims_def) == 2 and float(x_lims_def[0]) < -0.25:
                ef_issues.append(f"x_axis.limits {x_lims_def} starts below VBM (0 eV)")

            env_sers = [s for s in def_series if any(k in str(s.get("name") or "").lower() for k in ("envelope", "hull", "lower"))]
            charge_sers = [s for s in def_series if s not in env_sers and not (isinstance(s.get("meta"), dict) and s["meta"].get("skip_legend"))]
            solid_charges = [s for s in charge_sers if str(s.get("line_style") or "solid").lower() == "solid"]
            if len(charge_sers) >= 2 and env_sers and solid_charges:
                ef_issues.append("metastable charge-state extensions use solid lines alongside Envelope (should be dashed/dotted)")
            if ef_issues:
                if fix:
                    if isinstance(band_gap_ev, (int, float)) and float(band_gap_ev) > 0:
                        x_ax["limits"] = [0.0, round(float(band_gap_ev), 3)]
                    elif all_def_xs:
                        x_ax["limits"] = [0.0, round(max(all_def_xs), 3)]
                    if env_sers and solid_charges:
                        for sc in solid_charges:
                            sc["line_style"] = "dash"
                    physics_fixed = True
                    applied_fixes.append(f"{p_id}: clamped defect E_F axis to bandgap and demoted metastable charge states to dashed")
                else:
                    blocking.append({
                        "code": "DEFECT_EF_OUTSIDE_BANDGAP",
                        "message": f"{p_id}: {'; '.join(ef_issues)}. Set x_axis.limits=[0, E_g] and dashed metastable extensions, or run validate --fix.",
                    })

        # 6. PHONON_IMAGINARY_MODE_CLIPPED (v1.7.0)
        y1_unit = str(y1_ax.get("unit") or "")
        is_phonon_panel = (
            "phonon" in p_id.lower()
            or "phonon" in p_title.lower()
            or "phdos" in p_id.lower()
            or "phdos" in p_title.lower()
            or ("frequency" in y1_lbl.lower() and ("thz" in y1_unit.lower() or "cm" in y1_unit.lower() or "thz" in y1_lbl.lower()))
        )
        if is_phonon_panel:
            ph_ys = [
                float(yv)
                for lyr in (panel.get("layers") or [])
                if isinstance(lyr, dict)
                for ser in (lyr.get("series") or [])
                if isinstance(ser, dict)
                and not (isinstance(ser.get("meta"), dict) and ser["meta"].get("skip_legend"))
                for yv in (ser.get("y") or [])
                if isinstance(yv, (int, float))
            ]
            y1_lims_ph = y1_ax.get("limits")
            if ph_ys and min(ph_ys) < -0.05 and isinstance(y1_lims_ph, list) and len(y1_lims_ph) == 2 and float(y1_lims_ph[0]) >= 0.0:
                min_y = min(ph_ys)
                new_lo = round(min_y - max(0.3, abs(min_y) * 0.15), 2)
                if fix:
                    y1_ax["limits"] = [new_lo, y1_lims_ph[1]]
                    physics_fixed = True
                    applied_fixes.append(f"{p_id}.y1_axis.limits[0]: extended from {y1_lims_ph[0]} to {new_lo} to preserve imaginary phonon modes (min={min_y:.2f})")
                else:
                    blocking.append({
                        "code": "PHONON_IMAGINARY_MODE_CLIPPED",
                        "message": f"{p_id}: phonon data has imaginary/negative frequencies down to {min_y:.2f}, but y1_axis.limits[0]={y1_lims_ph[0]} clips them; lower Y min to <= {new_lo} or run validate --fix.",
                    })

        # 7. PARITY_ASYMMETRIC_AXES (v1.7.0)
        parity_ref_re = re.compile(r"^(?:ideal\s+)?y\s*=\s*x$|^diagonal$|^identity$", re.IGNORECASE)
        panel_all_series = [
            ser
            for lyr in (panel.get("layers") or [])
            if isinstance(lyr, dict)
            for ser in (lyr.get("series") or [])
            if isinstance(ser, dict)
        ]
        parity_diag_sers = [s for s in panel_all_series if parity_ref_re.match(str(s.get("name") or "").strip())]
        is_parity_panel = ("parity" in p_id.lower() or "parity" in p_title.lower() or bool(parity_diag_sers))
        if is_parity_panel:
            x_lims_p = x_ax.get("limits")
            y_lims_p = y1_ax.get("limits")
            x_step_p = x_ax.get("major_step")
            y_step_p = y1_ax.get("major_step")
            parity_issues: List[str] = []
            lim_mismatch = False
            if isinstance(x_lims_p, list) and len(x_lims_p) == 2 and isinstance(y_lims_p, list) and len(y_lims_p) == 2:
                if abs(float(x_lims_p[0]) - float(y_lims_p[0])) > 1e-6 or abs(float(x_lims_p[1]) - float(y_lims_p[1])) > 1e-6:
                    lim_mismatch = True
                    parity_issues.append(f"X limits {x_lims_p} != Y limits {y_lims_p}")
            elif (isinstance(x_lims_p, list) and len(x_lims_p) == 2) != (isinstance(y_lims_p, list) and len(y_lims_p) == 2):
                lim_mismatch = True
                parity_issues.append("only one of X/Y axis limits is set on parity plot")
            step_mismatch = (
                x_step_p is not None and y_step_p is not None and abs(float(x_step_p) - float(y_step_p)) > 1e-6
            ) or ((x_step_p is not None) != (y_step_p is not None))
            if step_mismatch:
                parity_issues.append(f"X major_step ({x_step_p}) != Y major_step ({y_step_p})")
            leaked_diag = [
                s for s in parity_diag_sers
                if cfg.get("show_legend", True) and not (isinstance(s.get("meta"), dict) and s["meta"].get("skip_legend"))
            ]
            if leaked_diag:
                parity_issues.append("y=x diagonal reference series missing meta.skip_legend=True")
            if parity_issues:
                if fix:
                    if lim_mismatch:
                        if isinstance(x_lims_p, list) and len(x_lims_p) == 2 and isinstance(y_lims_p, list) and len(y_lims_p) == 2:
                            uni = [min(float(x_lims_p[0]), float(y_lims_p[0])), max(float(x_lims_p[1]), float(y_lims_p[1]))]
                        else:
                            uni = list(x_lims_p) if (isinstance(x_lims_p, list) and len(x_lims_p) == 2) else list(y_lims_p)
                        x_ax["limits"] = list(uni)
                        y1_ax["limits"] = list(uni)
                    if step_mismatch:
                        sync_step = x_step_p if x_step_p is not None else y_step_p
                        x_ax["major_step"] = sync_step
                        y1_ax["major_step"] = sync_step
                    for s in leaked_diag:
                        s.setdefault("meta", {})["skip_legend"] = True
                    physics_fixed = True
                    applied_fixes.append(f"{p_id}: unified symmetric parity X/Y limits & major_step and hid y=x from legend")
                else:
                    blocking.append({
                        "code": "PARITY_ASYMMETRIC_AXES",
                        "message": f"{p_id}: {'; '.join(parity_issues)}. Unify X/Y limits & steps and set meta.skip_legend=True on y=x, or run validate --fix.",
                    })

        # 8. ARRHENIUS_LINEAR_Y_OR_ZIGZAG (v1.7.0)
        is_arrhenius_panel = (
            "arrhenius" in p_id.lower()
            or "arrhenius" in p_title.lower()
            or "1000/t" in x_lbl.lower()
            or "1000 / t" in x_lbl.lower()
            or "1/t" in x_lbl.lower()
        )
        if is_arrhenius_panel:
            y_is_prelogged = any(tok in y1_lbl.lower() for tok in ("ln(", "log10(", "log(", "ln "))
            arr_issues: List[str] = []
            need_log = (not y_is_prelogged) and (str(y1_ax.get("scale") or "linear").lower() != "log10")
            if need_log:
                arr_issues.append("y1_axis.scale is not 'log10' for Arrhenius 1000/T observable")
            fit_sers = [
                s for s in panel_all_series
                if any(tok in str(s.get("name") or "").lower() for tok in ("fit", "arrhenius", "reg"))
            ]
            obs_sers = [
                s for s in panel_all_series
                if s not in fit_sers and not (isinstance(s.get("meta"), dict) and s["meta"].get("skip_legend"))
            ]
            bad_fit_markers = [s for s in fit_sers if str(s.get("marker_style") or "none").lower() not in ("", "none")]
            bad_obs_zigzag = [
                s for s in obs_sers
                if fit_sers
                and str(s.get("line_style") or "").lower() not in ("", "none")
                and str(s.get("marker_style") or "none").lower() not in ("", "none")
            ]
            if bad_fit_markers:
                arr_issues.append("explicit Arrhenius fit series should not draw discrete markers")
            if bad_obs_zigzag:
                arr_issues.append("discrete Arrhenius data points mixed with zigzag connecting lines alongside fit curve")
            if arr_issues:
                if fix:
                    if need_log:
                        y1_ax["scale"] = "log10"
                    for s in bad_fit_markers:
                        s["marker_style"] = "none"
                    for s in bad_obs_zigzag:
                        s["line_style"] = "none"
                    physics_fixed = True
                    applied_fixes.append(f"{p_id}: enforced Arrhenius log10 Y axis and separated scatter observations from markerless fit line")
                else:
                    blocking.append({
                        "code": "ARRHENIUS_LINEAR_Y_OR_ZIGZAG",
                        "message": f"{p_id}: {'; '.join(arr_issues)}. Use y1_axis.scale='log10', markerless fit line, and scatter-only observations, or run validate --fix.",
                    })

        # 9. DEVICE_SUBTHRESHOLD_SQUASHED (v1.7.0)
        is_device_transfer = (
            any(tok in p_id.lower() or tok in p_title.lower() or tok in x_lbl.lower() for tok in ("transfer", "subthreshold", "v_gs", "vgs", "v_g"))
            and any(tok in y1_lbl.lower() for tok in ("i_d", "ids", "drain", "current"))
        )
        if is_device_transfer:
            y1_pos_vals = [
                float(yv)
                for lyr in (panel.get("layers") or [])
                if isinstance(lyr, dict) and str(lyr.get("y_axis") or "y1").lower() != "y2"
                for ser in (lyr.get("series") or [])
                if isinstance(ser, dict)
                for yv in (ser.get("y") or [])
                if isinstance(yv, (int, float)) and float(yv) > 0.0
            ]
            if len(y1_pos_vals) >= 2 and (max(y1_pos_vals) / min(y1_pos_vals)) >= 1e3:
                y_is_prelogged_dev = any(tok in y1_lbl.lower() for tok in ("log10(", "log(", "ln("))
                if (not y_is_prelogged_dev) and str(y1_ax.get("scale") or "linear").lower() != "log10":
                    dr_val = max(y1_pos_vals) / min(y1_pos_vals)
                    if fix:
                        y1_ax["scale"] = "log10"
                        physics_fixed = True
                        applied_fixes.append(f"{p_id}.y1_axis.scale: switched to 'log10' for transfer current spanning {dr_val:.1e}x")
                    else:
                        blocking.append({
                            "code": "DEVICE_SUBTHRESHOLD_SQUASHED",
                            "message": f"{p_id}: transfer current spans {dr_val:.1e}x (>=1e3) on linear Y1, squashing the subthreshold region; set y1_axis.scale='log10' or run validate --fix.",
                        })

    # Native v9.7.4 mode=='band_structure' physics guardrails
    if raw_mode == "band_structure":
        kp_d = cfg.get("k_path") if isinstance(cfg.get("k_path"), dict) else {}
        tp_l = kp_d.get("tick_positions")
        tl_l = kp_d.get("tick_labels")
        if isinstance(tp_l, list) and isinstance(tl_l, list) and len(tp_l) != len(tl_l):
            blocking.append({
                "code": "BAND_KPATH_TICK_MISMATCH",
                "message": f"band_structure k_path.tick_positions (len={len(tp_l)}) != tick_labels (len={len(tl_l)}).",
            })
        yl_bs = cfg.get("y_limits")
        eref_bs = str(cfg.get("energy_reference") or "fermi_relative").strip().lower()
        if bool(cfg.get("fermi_line", False)) and eref_bs in ("fermi_relative", "fermi", "vbm") and isinstance(yl_bs, list) and len(yl_bs) == 2:
            try:
                if not (float(yl_bs[0]) <= 0.0 <= float(yl_bs[1])):
                    blocking.append({
                        "code": "BAND_FERMI_OUTSIDE_YLIMITS",
                        "message": f"band_structure fermi_line=true with energy_reference={eref_bs!r}, but y_limits={yl_bs} excludes 0.0 eV.",
                    })
            except Exception:
                pass

    if band_panels_y and dos_panels_y and "band_pdos_y" not in coupled_groups:
        coupled_groups["_implicit_band_dos"] = band_panels_y + dos_panels_y

    for cg_name, members in coupled_groups.items():
        if len(members) < 2:
            continue
        ref_id, ref_lim, ref_step = members[0]
        for m_id, m_lim, m_step in members[1:]:
            lim_bad = (
                not (isinstance(ref_lim, list) and isinstance(m_lim, list) and len(ref_lim) == 2 and len(m_lim) == 2)
                or abs(float(ref_lim[0]) - float(m_lim[0])) > 1e-6
                or abs(float(ref_lim[1]) - float(m_lim[1])) > 1e-6
            )
            step_bad = (ref_step is not None and m_step is not None and abs(float(ref_step) - float(m_step)) > 1e-6)
            if lim_bad or step_bad:
                blocking.append({
                    "code": "COUPLED_Y_AXIS_MISMATCH",
                    "message": f"Coupled group {cg_name!r}: {ref_id} (limits={ref_lim}, step={ref_step}) != {m_id} (limits={m_lim}, step={m_step}).",
                })

    if physics_fixed:
        _save_json(config_path, cfg)

    # Validate highlight_bands and callouts structure before Origin COM starts
    all_bands = list(cfg.get("highlight_bands") or [])
    all_callouts = list(cfg.get("callouts") or [])
    for panel in panels:
        if isinstance(panel, dict):
            all_bands.extend(panel.get("highlight_bands") or [])
            all_callouts.extend(panel.get("callouts") or [])
    for bi, hb in enumerate(all_bands):
        if not isinstance(hb, dict):
            blocking.append({"code": "LOCAL_INVALID_HIGHLIGHT_BAND", "message": f"highlight_bands[{bi}] must be an object."})
            continue
        has_x = ("x_min" in hb and "x_max" in hb) or ("x0" in hb and "x1" in hb)
        has_y = ("y_min" in hb and "y_max" in hb) or ("y0" in hb and "y1" in hb)
        has_rng = isinstance(hb.get("range"), (list, tuple)) and len(hb.get("range")) == 2
        if not (has_x or has_y or has_rng):
            blocking.append({
                "code": "LOCAL_INVALID_HIGHLIGHT_BAND",
                "message": f"highlight_bands[{bi}] requires x_min/x_max, x0/x1, y_min/y_max, or range:[min, max].",
            })
    for ci, co in enumerate(all_callouts):
        if not isinstance(co, dict) or not str(co.get("text") or "").strip() or "x" not in co or "y" not in co:
            blocking.append({
                "code": "LOCAL_INVALID_CALLOUT",
                "message": f"callouts[{ci}] requires non-empty 'text' and numeric 'x', 'y' coordinates.",
            })

    if str(cfg.get("mode") or "") == "band_structure" and str(cfg.get("energy_reference") or "") == "fermi":
        if fix:
            cfg["energy_reference"] = "fermi_relative"
            _save_json(config_path, cfg)
            applied_fixes.append("band_structure.energy_reference: normalized 'fermi' -> 'fermi_relative' for upstream contract")
        else:
            blocking.append({
                "code": "BAND_INVALID_ENERGY_REFERENCE",
                "message": "band_structure energy_reference='fermi' is rejected upstream; use 'fermi_relative', 'absolute', or 'as_provided' (or run validate --fix).",
            })

    for idx_xps, pnl_xps in enumerate(panels):
        if not isinstance(pnl_xps, dict):
            continue
        xa_xps = pnl_xps.get("x_axis") if isinstance(pnl_xps.get("x_axis"), dict) else {}
        xl_xps = str(xa_xps.get("label") or "").lower()
        xu_xps = str(xa_xps.get("unit") or "").lower()
        pt_xps = f"{pnl_xps.get('panel_id', '')} {pnl_xps.get('title', '')} {cfg.get('title', '')}".lower()
        is_xps_be_panel = ("binding energy" in xl_xps or xl_xps in ("be", "e_b")) or ("xps" in pt_xps and ("ev" in xu_xps or "energy" in xl_xps))
        if is_xps_be_panel and not (bool(xa_xps.get("invert")) and bool(xa_xps.get("reverse"))):
            if fix:
                xa_xps["invert"] = True
                xa_xps["reverse"] = True
                pnl_xps["x_axis"] = xa_xps
                _save_json(config_path, cfg)
                applied_fixes.append(f"panel[{idx_xps}].x_axis.reverse: set True for XPS Binding Energy convention (high -> low eV)")
            else:
                blocking.append({
                    "code": "XPS_BE_NOT_REVERSED",
                    "message": f"XPS Binding Energy panel[{idx_xps}] must reverse X axis (high -> low eV); set x_axis.reverse=true or run validate --fix.",
                })

    if str(cfg.get("mode") or "chart_grammar") == "chart_grammar" and isinstance(cfg.get("panels"), list) and cfg["panels"]:
        has_ext_file = bool(cfg.get("input_file") or cfg.get("data_path") or cfg.get("data_file"))
        if not has_ext_file:
            total_pts = 0
            for pnl_chk in cfg["panels"]:
                if not isinstance(pnl_chk, dict):
                    continue
                if pnl_chk.get("csv") or pnl_chk.get("input_file") or pnl_chk.get("data_file"):
                    total_pts += 1
                    continue
                for lyr_chk in (pnl_chk.get("layers") or []):
                    if not isinstance(lyr_chk, dict):
                        continue
                    for s_chk in (lyr_chk.get("series") or []):
                        if isinstance(s_chk, dict):
                            total_pts += len(s_chk.get("y") or s_chk.get("values") or s_chk.get("matrix_z") or [])
            if total_pts == 0:
                blocking.append({
                    "code": "EMPTY_PLOTTED_DATA",
                    "message": "chart_grammar config contains 0 plotted data points across all panels/layers (check categorical X vs numeric extraction).",
                })

    mode_for_up = str(cfg.get("mode") or "chart_grammar").strip().lower()
    if not blocking and mode_for_up not in ("compose_figure", "compose", "render_template", "update_existing"):
        up_dir_cand = LOCAL_ROOT.parent / "origin-sci-pipeline" / "scripts"
        if up_dir_cand.is_dir():
            tmp_up_p: Optional[Path] = None
            try:
                if str(up_dir_cand) not in sys.path:
                    sys.path.insert(0, str(up_dir_cand))
                import run_pipeline as _up_rp  # type: ignore
                adapted_up, _ = adapt_config_for_target(copy.deepcopy(cfg), eff_target if eff_target in ("journal", "ppt") else "journal", source_config_path=config_path)
                fd_u, tmp_s = tempfile.mkstemp(prefix=".upval_", suffix=".json", dir=str(config_path.resolve().parent))
                os.close(fd_u)
                tmp_up_p = Path(tmp_s)
                _save_json(tmp_up_p, adapted_up)
                up_v = _up_rp.cmd_validate_config(tmp_up_p)
                if isinstance(up_v, dict) and up_v.get("status") == "error":
                    blocking.append({
                        "code": str(up_v.get("error_code") or "UPSTREAM_CONFIG_VALIDATION"),
                        "message": str(up_v.get("message") or "Upstream origin-sci-pipeline rejected config."),
                    })
            except Exception:
                pass
            finally:
                if tmp_up_p is not None and tmp_up_p.exists():
                    try:
                        tmp_up_p.unlink()
                    except Exception:
                        pass

    return {
        "status": "ok" if not blocking else "error",
        "config": str(config_path),
        "target": eff_target,
        "journal_spec": journal_spec or None,
        "applied_fixes": applied_fixes,
        "blocking_errors": blocking,
        "warnings": warnings,
    }


def adapt_config_for_target(
    cfg: Dict[str, Any],
    target: str,
    source_config_path: Optional[Path] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Compile an in-memory target-adapted config when a journal JSON is run with --target ppt (or vice versa), without mutating the source JSON."""
    if target not in ("journal", "ppt") or not isinstance(cfg, dict):
        return cfg, False
    mode_lc = str(cfg.get("mode") or "").strip().lower()
    pre_changed = False
    if mode_lc in ("", "chart_grammar") and isinstance(cfg.get("layout"), dict):
        lay_cg = cfg["layout"]
        needs_lay_norm = (
            "type" not in lay_cg
            or any(k in lay_cg for k in ("align_mode", "gap_x_mm", "gap_y_mm", "uniform_cols", "uniform_rows"))
            or (lay_cg.get("align") not in (None, "plot_area"))
        )
        if needs_lay_norm:
            cfg = copy.deepcopy(cfg)
            nl = cfg["layout"]
            nl.setdefault("type", "grid")
            if "align_mode" in nl:
                nl.pop("align_mode", None)
                nl.setdefault("align", "plot_area")
            if nl.get("align") not in (None, "plot_area"):
                nl["align"] = "plot_area"
            gx = nl.pop("gap_x_mm", None)
            gy = nl.pop("gap_y_mm", None)
            if (gx is not None or gy is not None) and "gap_mm" not in nl:
                g_col = float(gx) if gx is not None else float(gy)
                g_row = float(gy) if gy is not None else float(gx)
                nl["gap_mm"] = [g_row, g_col]
            nl.pop("uniform_cols", None)
            nl.pop("uniform_rows", None)
            pre_changed = True
    if mode_lc in ("compose_figure", "compose", "render_template", "update_existing"):
        # Native Origin LayoutPage / template workflows enforce strict top-level key whitelists (no style_overrides/$schema injection)
        lay_raw = cfg.get("layout") if isinstance(cfg.get("layout"), dict) else {}
        has_legacy_grid = ("nrows" in lay_raw or "ncols" in lay_raw)
        if "$schema" in cfg or mode_lc == "compose" or has_legacy_grid:
            cleaned = copy.deepcopy(cfg)
            cleaned.pop("$schema", None)
            if mode_lc == "compose":
                cleaned["mode"] = "compose_figure"
            normalize_compose_layout_dict(cleaned)
            if source_config_path is not None:
                base_dir = source_config_path.resolve().parent
                raw_od = str(cleaned.get("output_dir") or "").strip()
                if raw_od and not Path(raw_od).is_absolute():
                    cleaned["output_dir"] = str((base_dir / raw_od).resolve())
                for _p_it in (cleaned.get("panels") or []):
                    if isinstance(_p_it, dict):
                        for _pk in ("source_opju", "source_image"):
                            _pv = _p_it.get(_pk)
                            if isinstance(_pv, str) and _pv.strip() and not Path(_pv).is_absolute() and (base_dir / _pv).exists():
                                _p_it[_pk] = str((base_dir / _pv).resolve())
            return cleaned, True
        return cfg, False
    cur_spec = str(cfg.get("journal_spec") or "").strip()
    is_currently_ppt = (cur_spec == "presentation_4_3")
    if (target == "ppt" and is_currently_ppt) or (target == "journal" and not is_currently_ppt and bool(cur_spec)):
        return cfg, pre_changed

    if str(LOCAL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
    import chart_templates  # type: ignore

    adapted = copy.deepcopy(cfg)
    theme_meta = chart_templates.resolve_theme_meta(theme_name=str(adapted.get("theme") or "").strip() or None)
    prof_name = str(theme_meta.get("refined_profile") or "device_crisp")
    adapted["style_overrides"] = chart_templates._refined_profile_overrides(prof_name, target)

    if target == "ppt":
        adapted["journal_spec"] = "presentation_4_3"
        exp = adapted.setdefault("export", {})
        if isinstance(exp, dict):
            fmts = [str(f).lower() for f in (exp.get("formats") or ["png"])]
            if "png" not in fmts:
                fmts.insert(0, "png")
            exp["formats"] = fmts
            exp["dpi"] = 300
            exp["build_opju"] = True
    else:
        is_multi = int(adapted.get("ncols") or 1) > 1 or int(adapted.get("nrows") or 1) > 1
        adapted["journal_spec"] = "nature_double_183mm" if is_multi else "nature_single_89mm"
        exp = adapted.setdefault("export", {})
        if isinstance(exp, dict):
            exp["formats"] = ["pdf", "tif", "png"]
            exp["dpi"] = 600
            exp["crop"] = "page"
            exp["build_opju"] = True

    adapted = chart_templates._enforce_visual_weight_floor(adapted, target)

    if source_config_path is not None:
        base_dir = source_config_path.resolve().parent
        raw_out = str(adapted.get("output_dir") or f"./out_{source_config_path.stem}")
        out_p = Path(raw_out)
        if not out_p.is_absolute():
            out_p = (base_dir / out_p).resolve()
        suffix = f"_{target}"
        if not out_p.name.endswith(suffix):
            out_p = out_p.with_name(f"{out_p.name}{suffix}")
        adapted["output_dir"] = str(out_p)

        def _absolutize_paths(node: Any) -> None:
            if isinstance(node, dict):
                for k, v in list(node.items()):
                    if k in ("data", "data_path", "data_file", "input_file", "csv_path", "file", "color_lock_file") and isinstance(v, str) and v.strip():
                        cand = Path(v.strip())
                        if not cand.is_absolute() and (base_dir / cand).exists():
                            node[k] = str((base_dir / cand).resolve())
                    else:
                        _absolutize_paths(v)
            elif isinstance(node, list):
                for item in node:
                    _absolutize_paths(item)

        _absolutize_paths(adapted)

    return adapted, True


def init_preset(
    preset_name: str,
    out_path: Path,
    title: Optional[str] = None,
    target: str = "journal",
    output_dir: Optional[str] = None,
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
    data_path: Optional[Path] = None,
    sheet: Optional[str] = None,
    x_col: Optional[str] = None,
    y_cols: Optional[List[str]] = None,
    aspect: str = "standard",
    color_lock: Any = False,
    intent_hint: str = "",
    journal: str = "nature",
) -> Dict[str, Any]:
    presets = _load_json(PRESETS_PATH)

    # 1. Check dedicated scientific chart templates (tpl_*) or auto intent compiler
    if str(LOCAL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
    import chart_templates  # type: ignore

    available_themes = chart_templates.load_themes()
    if theme_name and theme_name.strip() and theme_name.strip() not in available_themes:
        return {
            "status": "error",
            "error_code": "UNKNOWN_THEME",
            "requested_theme": theme_name.strip(),
            "default_theme": chart_templates.get_default_theme_name(),
            "available_themes": sorted(available_themes.keys()),
        }

    if preset_name.strip().lower() == "auto":
        if not data_path:
            return {
                "status": "error",
                "error_code": "AUTO_REQUIRES_DATA",
                "message": "init-preset auto requires --data <file> to run physics_intent analysis.",
            }
        eff_target = target if target in ("journal", "ppt") else "journal"
        cfg, plan = chart_templates.build_auto_intent_config(
            data_path,
            target=eff_target,
            title=title,
            theme_name=theme_name,
            style_preset=style_preset,
            palette_name=palette_name,
            output_dir=output_dir,
            sheet=sheet,
            x_col=x_col,
            y_cols=y_cols,
            intent_hint=intent_hint,
            journal=journal,
            aspect=aspect,
            color_lock=color_lock,
        )
        _auto_rules = _load_json(RULES_PATH)
        _auto_fl = _auto_rules.get("journal_font_floors_pt") or {}
        _fix_obj_recursive(
            cfg,
            list(_auto_rules.get("case_whitelist") or []),
            float(_auto_fl.get("axis_title_pt", 8.0)) if eff_target == "journal" else 14.0,
            float(_auto_fl.get("tick_label_pt", 7.0)) if eff_target == "journal" else 12.0,
            float(_auto_fl.get("legend_pt", 7.0)) if eff_target == "journal" else 12.0,
            [],
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _save_json(out_path, cfg)
        res_auto: Dict[str, Any] = {
            "status": "ok",
            "preset": "auto",
            "scene_id": plan.get("scene_id"),
            "scene_confidence": plan.get("confidence"),
            "target": eff_target,
            "theme": cfg.get("theme"),
            "style_preset": cfg.get("style_preset"),
            "canvas_aspect": cfg.get("canvas_aspect", "standard"),
            "output_config": str(out_path.resolve()),
            "column_roles": plan.get("column_roles"),
            "physical_intent_brief_lines": plan.get("physical_intent_brief_lines"),
        }
        if cfg.get("color_lock_applied"):
            res_auto["color_lock_applied"] = cfg["color_lock_applied"]
        return res_auto

    t_key, eff_style, pal_key, colors = chart_templates.resolve_theme(
        theme_name=theme_name,
        style_preset=style_preset,
        palette_name=palette_name,
    )

    if preset_name in chart_templates.TEMPLATE_CATALOG:
        eff_target = target if target in ("journal", "ppt") else "journal"
        cfg = chart_templates.build_template_config(
            preset_name,
            target=eff_target,
            title=title,
            colors=colors,
            theme_name=theme_name,
            style_preset=style_preset,
            palette_name=palette_name,
            output_dir=output_dir,
            data_path=data_path,
            sheet=sheet,
            x_col=x_col,
            y_cols=y_cols,
            color_lock=color_lock,
        )
        if aspect and aspect != "standard":
            cfg["canvas_aspect"] = aspect
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _save_json(out_path, cfg)
        res_out: Dict[str, Any] = {
            "status": "ok",
            "preset": preset_name,
            "kind": "chart_template",
            "target": eff_target,
            "theme": t_key,
            "style_preset": eff_style,
            "palette": pal_key,
            "output": str(out_path.resolve()),
        }
        if data_path is not None:
            res_out["data_source"] = str(Path(data_path).resolve())
        return res_out

    all_presets = {**(presets.get("journal_presets") or {}), **(presets.get("ppt_presets") or {})}
    if preset_name not in all_presets:
        return {
            "status": "error",
            "error_code": "UNKNOWN_PRESET",
            "available_size_presets": sorted(all_presets.keys()),
            "available_chart_templates": sorted(chart_templates.TEMPLATE_CATALOG.keys()),
        }
    spec = all_presets[preset_name]
    is_grid = "double" in preset_name or "2x2" in preset_name

    default_title = re.sub(r"(?i)hfo2", "HfO2", preset_name)
    c0 = colors[0]
    c1 = colors[3] if len(colors) > 3 else colors[-1]
    c2 = colors[1] if len(colors) > 1 else colors[0]
    c3 = colors[2] if len(colors) > 2 else colors[-1]

    panel_a = {
        "panel_id": "panel_a",
        "title": "H07 NEB Barrier" if is_grid else (title or f"Figure_{default_title}").replace("_", " "),
        "x_axis": {"label": "Reaction coordinate", "unit": "norm."},
        "y1_axis": {"label": "Relative energy", "unit": "eV"},
        "legend_style": "interior_top",
        "layers": [
            {
                "mark": "line_scatter",
                "series": [
                    {
                        "name": "DFT",
                        "x": [0.0, 0.5, 1.0],
                        "y": [0.0, 0.85, 0.19],
                        "color": c0,
                        "marker_style": "circle_solid",
                        "line_style": "solid",
                    },
                    {
                        "name": "DPA-3",
                        "x": [0.0, 0.5, 1.0],
                        "y": [0.0, 0.81, 0.17],
                        "color": c1,
                        "marker_style": "square_solid",
                        "line_style": "dash",
                    },
                ],
            }
        ],
    }

    panels_list: List[Dict[str, Any]] = [panel_a]
    if is_grid:
        panels_list.extend([
            {
                "panel_id": "panel_b",
                "title": "H10 NEB Barrier",
                "x_axis": {"label": "Reaction coordinate", "unit": "norm."},
                "y1_axis": {"label": "Barrier height", "unit": "eV"},
                "legend_style": "interior_top",
                "layers": [
                    {
                        "mark": "line_scatter",
                        "series": [
                            {"name": "DFT", "x": [0.0, 0.5, 1.0], "y": [0.0, 1.12, 0.24], "color": c0, "marker_style": "circle_solid", "line_style": "solid"},
                            {"name": "MACE", "x": [0.0, 0.5, 1.0], "y": [0.0, 1.08, 0.22], "color": c2, "marker_style": "triangle_solid", "line_style": "dash"},
                        ],
                    }
                ],
            },
            {
                "panel_id": "panel_c",
                "title": "Force Error vs Temp",
                "x_axis": {"label": "Temperature", "unit": "K"},
                "y1_axis": {"label": "Force RMSE", "unit": "meV/A"},
                "legend_style": "interior_top",
                "layers": [
                    {
                        "mark": "line_scatter",
                        "series": [
                            {"name": "DPA-3", "x": [300.0, 600.0, 900.0], "y": [18.5, 24.1, 31.4], "color": c1, "marker_style": "square_solid", "line_style": "solid"},
                            {"name": "NEP4", "x": [300.0, 600.0, 900.0], "y": [22.0, 29.8, 38.2], "color": c3, "marker_style": "diamond_solid", "line_style": "dash"},
                        ],
                    }
                ],
            },
            {
                "panel_id": "panel_d",
                "title": "KMC Diffusivity",
                "x_axis": {"label": "Inverse temperature", "unit": "1000/K"},
                "y1_axis": {"label": "log10(Diffusivity)", "unit": "cm^2/s"},
                "legend_style": "interior_top",
                "layers": [
                    {
                        "mark": "line_scatter",
                        "series": [
                            {"name": "H07", "x": [1.0, 1.5, 2.0], "y": [-6.92, -8.35, -9.74], "color": c0, "marker_style": "circle_solid", "line_style": "solid"},
                            {"name": "H10", "x": [1.0, 1.5, 2.0], "y": [-7.08, -8.68, -10.19], "color": c2, "marker_style": "triangle_solid", "line_style": "dash"},
                        ],
                    }
                ],
            },
        ])

    cfg: Dict[str, Any] = {
        "$schema": SCHEMA_PATH_POSIX,
        "mode": "chart_grammar",
        "title": title or f"Figure_{default_title}",
        "output_dir": str(output_dir) if output_dir else f"./out_{preset_name}",
        "style_preset": "style_machine_learning",
        "journal_spec": spec["upstream_journal_spec"],
        "nrows": 2 if is_grid else 1,
        "ncols": 2 if is_grid else 1,
        "show_legend": True,
        "panels": panels_list,
        "export": {
            "formats": spec.get("formats", ["pdf", "tif"]),
            "dpi": spec.get("dpi_line_art", 600),
            "compression": "lzw",
            "crop": spec.get("crop", "page"),
            "build_opju": True,
        },
    }
    if "default_gap_mm" in spec:
        cfg["layout"] = {"type": "grid", "gap_mm": spec["default_gap_mm"]}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    _save_json(out_path, cfg)
    return {
        "status": "ok",
        "preset": preset_name,
        "target": spec["target"],
        "output": str(out_path.resolve()),
    }


def audit_pdf(
    pdf_path: Path,
    expected_width_mm: Optional[float] = None,
    expected_height_mm: Optional[float] = None,
    tolerance_mm: float = 1.5,
    min_font_pt: float = 7.0,
) -> Dict[str, Any]:
    if not pdf_path.is_file():
        return {"status": "error", "error_code": "PDF_NOT_FOUND", "path": str(pdf_path)}
    size_bytes = pdf_path.stat().st_size
    if size_bytes <= 0:
        return {"status": "error", "error_code": "PDF_EMPTY", "path": str(pdf_path)}

    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    pages_report: List[Dict[str, Any]] = []
    blocking: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    all_fonts: Set[str] = set()
    global_min_pt: Optional[float] = None
    small_spans: List[Dict[str, Any]] = []

    try:
        for idx, page in enumerate(doc):
            w_mm = round(page.rect.width * 25.4 / 72.0, 2)
            h_mm = round(page.rect.height * 25.4 / 72.0, 2)
            page_fonts = [f[3] for f in page.get_fonts(full=True) if len(f) > 3 and f[3]]

            p_min: Optional[float] = None
            text_dict = page.get_text("dict")
            simsun_ctrl_count = 0
            for _blk in text_dict.get("blocks", []):
                for _ln in _blk.get("lines", []):
                    for _sp in _ln.get("spans", []):
                        _t = str(_sp.get("text") or "").strip()
                        if _t and "simsun" in str(_sp.get("font") or "").lower() and all(ord(ch) < 32 or ch.isspace() for ch in _t):
                            simsun_ctrl_count += 1
            raw_page_spans: List[Tuple[float, str, Any, int, Any, float, int]] = []
            base_page_spans: List[Tuple[float, Tuple[float, float, float, float]]] = []
            active_span_fonts: Set[str] = set()
            for block in text_dict.get("blocks", []):
                for line in block.get("lines", []):
                    line_spans = line.get("spans", [])
                    line_max_sz = max(
                        (float(s.get("size", 0.0)) for s in line_spans if str(s.get("text") or "").strip()),
                        default=0.0,
                    )
                    for span in line_spans:
                        txt = str(span.get("text") or "").strip()
                        if not txt:
                            continue
                        sz = round(float(span.get("size", 0.0)), 2)
                        if sz <= 0:
                            continue
                        s_font_nm = str(span.get("font") or "")
                        s_col = int(span.get("color", 0) or 0)
                        c_min = min((s_col >> 16) & 255, (s_col >> 8) & 255, s_col & 255)
                        # Skip Origin Learning/Evaluation tiled background watermark stamps (SimSun unmapped CID control glyphs)
                        if (
                            "simsun" in s_font_nm.lower()
                            and all(ord(ch) < 32 or ch.isspace() for ch in txt)
                            and (c_min >= 110 or simsun_ctrl_count >= 12)
                        ):
                            continue
                        if s_font_nm:
                            active_span_fonts.add(s_font_nm)
                        bb = span.get("bbox")
                        bb_t = (float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])) if (isinstance(bb, (list, tuple)) and len(bb) == 4) else None
                        raw_page_spans.append((sz, txt, s_font_nm, int(span.get("flags", 0)), bb_t, line_max_sz, len(line_spans)))
                        if sz >= (min_font_pt - 0.08) and bb_t is not None:
                            base_page_spans.append((sz, bb_t))

            for pf in page_fonts:
                if "simsun" in pf.lower() and not any("simsun" in af.lower() for af in active_span_fonts):
                    continue
                all_fonts.add(pf)

            for sz, txt, s_font, s_flags, bb_t, line_max_sz, n_lspans in raw_page_spans:
                is_super_flag = bool(s_flags & 1)
                clean_len = len(txt.replace(" ", ""))
                is_inline_script = (
                    clean_len <= 6
                    and n_lspans > 1
                    and line_max_sz >= (min_font_pt - 0.08)
                    and (0.45 * min_font_pt) <= sz <= (0.92 * line_max_sz)
                )
                is_neighbor_script = False
                if not (is_super_flag or is_inline_script) and clean_len <= 6 and (0.45 * min_font_pt) <= sz < (min_font_pt - 0.08) and bb_t is not None:
                    sx0, sy0, sx1, sy1 = bb_t
                    for bsz, (bx0, by0, bx1, by1) in base_page_spans:
                        if (0.50 * bsz) <= sz <= (0.88 * bsz):
                            dx_gap = max(0.0, max(bx0 - sx1, sx0 - bx1))
                            dy_gap = max(0.0, max(by0 - sy1, sy0 - by1))
                            if dx_gap <= 2.6 * bsz and dy_gap <= 1.2 * bsz:
                                is_neighbor_script = True
                                break
                if is_super_flag or is_inline_script or is_neighbor_script:
                    continue
                if p_min is None or sz < p_min:
                    p_min = sz
                if global_min_pt is None or sz < global_min_pt:
                    global_min_pt = sz
                if sz < (min_font_pt - 0.08):
                    small_spans.append({
                        "page": idx + 1,
                        "size_pt": sz,
                        "font": s_font,
                        "text": txt[:60],
                    })

            if expected_width_mm is not None and abs(w_mm - expected_width_mm) > tolerance_mm:
                blocking.append({
                    "code": "PDF_WIDTH_MISMATCH",
                    "message": f"Page {idx+1} width {w_mm} mm != expected {expected_width_mm} mm (±{tolerance_mm} mm).",
                })
            if expected_height_mm is not None and abs(h_mm - expected_height_mm) > tolerance_mm:
                blocking.append({
                    "code": "PDF_HEIGHT_MISMATCH",
                    "message": f"Page {idx+1} height {h_mm} mm != expected {expected_height_mm} mm (±{tolerance_mm} mm).",
                })

            pages_report.append({
                "page": idx + 1,
                "width_mm": w_mm,
                "height_mm": h_mm,
                "min_font_pt": p_min,
                "font_count": len(page_fonts),
            })
    finally:
        doc.close()

    if small_spans:
        blocking.append({
            "code": "PDF_FONT_BELOW_FLOOR",
            "message": f"Found {len(small_spans)} text span(s) smaller than {min_font_pt} pt (min={global_min_pt} pt).",
        })

    non_standard_fonts = [
        fn for fn in sorted(all_fonts)
        if not any(ok in fn.lower() for ok in ("arial", "helvetica", "symbol", "cambria", "times"))
    ]
    if non_standard_fonts:
        warnings.append({
            "code": "PDF_NON_STANDARD_FONT",
            "message": f"Non-standard fonts detected: {non_standard_fonts}",
        })

    return {
        "status": "ok" if not blocking else "error",
        "path": str(pdf_path),
        "size_bytes": size_bytes,
        "pages": pages_report,
        "fonts": sorted(all_fonts),
        "min_font_pt": global_min_pt,
        "small_spans_sample": small_spans[:10],
        "blocking_errors": blocking,
        "warnings": warnings,
    }


def detect_origin_demo_watermark(image_path: Path) -> Dict[str, Any]:
    """Detect tiled Origin Evaluation/Demo pure-cyan (#00FFFF) watermark stamps across >=3 quadrants of a raster image."""
    p = Path(image_path)
    if not p.is_file() or p.stat().st_size <= 0:
        return {"status": "error", "has_watermark": False, "path": str(p)}
    import numpy as np  # type: ignore
    from PIL import Image  # type: ignore

    with Image.open(p) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        arr = np.asarray(rgb, dtype=np.int16)
    total_px = max(1, w * h)
    cyan_mask = (arr[:, :, 0] <= 12) & (arr[:, :, 1] >= 242) & (arr[:, :, 2] >= 242)
    cyan_px = int(np.sum(cyan_mask))
    cyan_pct = round(100.0 * cyan_px / total_px, 3)
    mx, my = max(1, w // 2), max(1, h // 2)
    q_counts = [
        int(np.sum(cyan_mask[:my, :mx])),
        int(np.sum(cyan_mask[:my, mx:])),
        int(np.sum(cyan_mask[my:, :mx])),
        int(np.sum(cyan_mask[my:, mx:])),
    ]
    min_q = max(80, int(total_px * 0.0004))
    quads_hit = sum(1 for qc in q_counts if qc >= min_q)
    b_cyan = int(np.sum(cyan_mask[:8, :])) + int(np.sum(cyan_mask[-8:, :])) + int(np.sum(cyan_mask[8:-8, :8])) + int(np.sum(cyan_mask[8:-8, -8:]))
    has_wm = cyan_px >= max(1200, int(total_px * 0.004)) and cyan_pct <= 18.0 and (quads_hit >= 3 or b_cyan >= 20)
    return {
        "status": "ok",
        "path": str(p),
        "has_watermark": bool(has_wm),
        "cyan_demo_px": cyan_px,
        "cyan_demo_pct": cyan_pct,
        "quadrants_hit": quads_hit,
        "quadrant_pixels": q_counts,
    }


def audit_png_edge_clip(
    png_path: Path,
    band_px: int = 2,
    diff_thresh: int = 28,
    min_ink_px: int = 3,
) -> Dict[str, Any]:
    """Quantitative visual inspection for exported PNGs: 4-edge clipping gate, blank-render detection, breathing-room margins, occupancy ratio, and aesthetic score."""
    if not png_path.is_file():
        return {"status": "error", "error_code": "PNG_NOT_FOUND", "path": str(png_path)}
    size_bytes = png_path.stat().st_size
    if size_bytes <= 0:
        return {"status": "error", "error_code": "PNG_EMPTY", "path": str(png_path)}

    import numpy as np  # type: ignore
    from PIL import Image  # type: ignore

    with Image.open(png_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        arr = np.asarray(rgb, dtype=np.int16)

    if w < 16 or h < 16:
        return {"status": "error", "error_code": "PNG_TOO_SMALL", "path": str(png_path), "size_px": [w, h]}

    corners = np.concatenate([
        arr[:4, :4].reshape(-1, 3),
        arr[:4, -4:].reshape(-1, 3),
        arr[-4:, :4].reshape(-1, 3),
        arr[-4:, -4:].reshape(-1, 3),
    ], axis=0)
    bg = np.median(corners, axis=0)

    fg_mask = np.max(np.abs(arr - bg), axis=-1) > diff_thresh
    total_px = max(1, w * h)
    cyan_mask = (arr[:, :, 0] <= 12) & (arr[:, :, 1] >= 242) & (arr[:, :, 2] >= 242)
    cyan_demo_px = int(np.sum(cyan_mask))
    cyan_demo_pct = round(100.0 * cyan_demo_px / total_px, 2)
    mx_q, my_q = max(1, w // 2), max(1, h // 2)
    q_min_px = max(80, int(total_px * 0.0004))
    quads_wm = sum(
        1 for qm in (cyan_mask[:my_q, :mx_q], cyan_mask[:my_q, mx_q:], cyan_mask[my_q:, :mx_q], cyan_mask[my_q:, mx_q:])
        if int(np.sum(qm)) >= q_min_px
    )
    b_wm_px = int(np.sum(cyan_mask[:8, :])) + int(np.sum(cyan_mask[-8:, :])) + int(np.sum(cyan_mask[8:-8, :8])) + int(np.sum(cyan_mask[8:-8, -8:]))
    has_demo_wm = cyan_demo_px >= max(1200, int(total_px * 0.004)) and cyan_demo_pct <= 18.0 and (quads_wm >= 3 or b_wm_px >= 20)
    eff_fg_mask = (fg_mask & ~cyan_mask) if has_demo_wm else fg_mask
    t_band = eff_fg_mask[:band_px, :]
    l_band = eff_fg_mask[:, :band_px]
    b_band = eff_fg_mask[-band_px:, :]
    r_band = eff_fg_mask[:, -band_px:]
    top_ink_px = int(np.sum(t_band))
    left_ink_px = int(np.sum(l_band))
    bottom_ink_px = int(np.sum(b_band))
    right_ink_px = int(np.sum(r_band))

    fg_count = int(np.sum(eff_fg_mask))
    ink_density_pct = round(100.0 * fg_count / total_px, 2)
    ys, xs = np.where(eff_fg_mask)
    if len(xs) > 0 and len(ys) > 0:
        x0, x1 = int(xs.min()), int(xs.max())
        y0, y1 = int(ys.min()), int(ys.max())
        bbox_px = [x0, y0, x1 + 1, y1 + 1]
        margins_pct = {
            "left": round(100.0 * x0 / w, 2),
            "top": round(100.0 * y0 / h, 2),
            "right": round(100.0 * (w - 1 - x1) / w, 2),
            "bottom": round(100.0 * (h - 1 - y1) / h, 2),
        }
        occupancy_pct = round(100.0 * ((x1 - x0 + 1) * (y1 - y0 + 1)) / total_px, 2)
    else:
        bbox_px = [0, 0, 0, 0]
        margins_pct = {"left": 100.0, "top": 100.0, "right": 100.0, "bottom": 100.0}
        occupancy_pct = 0.0

    blocking: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    if fg_count < max(24, int(total_px * 0.0025)):
        blocking.append({
            "code": "PNG_NEARLY_BLANK",
            "message": f"Rendered image {png_path.name} has near-zero foreground ink ({ink_density_pct}%); check column bindings or axis limits.",
        })
    if top_ink_px >= min_ink_px:
        blocking.append({
            "code": "PNG_EDGE_CLIPPED_TOP",
            "message": f"Detected {top_ink_px} foreground pixel(s) in top {band_px}px band of {png_path.name}.",
        })
    if left_ink_px >= min_ink_px:
        blocking.append({
            "code": "PNG_EDGE_CLIPPED_LEFT",
            "message": f"Detected {left_ink_px} foreground pixel(s) in left {band_px}px band of {png_path.name}.",
        })
    if bottom_ink_px >= min_ink_px:
        blocking.append({
            "code": "PNG_EDGE_CLIPPED_BOTTOM",
            "message": f"Detected {bottom_ink_px} foreground pixel(s) in bottom {band_px}px band of {png_path.name}.",
        })
    if right_ink_px >= min_ink_px:
        blocking.append({
            "code": "PNG_EDGE_CLIPPED_RIGHT",
            "message": f"Detected {right_ink_px} foreground pixel(s) in right {band_px}px band of {png_path.name}.",
        })

    if occupancy_pct > 0.0 and occupancy_pct < 32.0:
        warnings.append({
            "code": "PNG_EXCESSIVE_WHITESPACE",
            "message": f"Plot occupies only {occupancy_pct}% of canvas area; consider tighter crop or larger layer proportions.",
        })
    min_margin = min(margins_pct.values())
    if not blocking and min_margin < 1.0:
        warnings.append({
            "code": "PNG_TIGHT_BREATHING_ROOM",
            "message": f"Minimum outer margin is tight ({min_margin}% < 1.0%); check long axis titles.",
        })
    if ink_density_pct > 42.0:
        warnings.append({
            "code": "PNG_HIGH_INK_CLUTTER",
            "message": f"High foreground ink density ({ink_density_pct}% > 42%); reduce marker density or background clutter.",
        })
    if has_demo_wm:
        warnings.append({
            "code": "ORIGIN_DEMO_WATERMARK_DETECTED",
            "message": (
                f"Detected {cyan_demo_px} pure-cyan (#00FFFF) pixels ({cyan_demo_pct}% of canvas) in {png_path.name}, "
                "characteristic of Origin Evaluation/Demo mode tiled 'd e m o' watermark. Check active COM Origin64.exe license activation."
            ),
        })

    score = 100.0
    if blocking:
        score -= 45.0 * len(blocking)
    if occupancy_pct < 32.0:
        score -= 15.0
    elif occupancy_pct > 97.5:
        score -= 10.0
    if ink_density_pct > 42.0:
        score -= 12.0
    if min_margin < 1.0:
        score -= 8.0
    if has_demo_wm:
        score -= 25.0
    aesthetic_score = round(max(0.0, min(100.0, score)), 1)

    return {
        "status": "ok" if not blocking else "error",
        "path": str(png_path),
        "size_bytes": size_bytes,
        "size_px": [w, h],
        "band_px": band_px,
        "cyan_demo_px": cyan_demo_px,
        "top_ink_px": top_ink_px,
        "left_ink_px": left_ink_px,
        "bottom_ink_px": bottom_ink_px,
        "right_ink_px": right_ink_px,
        "visual_quality": {
            "content_bbox_px": bbox_px,
            "margins_pct": margins_pct,
            "canvas_occupancy_pct": occupancy_pct,
            "ink_density_pct": ink_density_pct,
            "aspect_ratio": round(w / max(1, h), 3),
            "aesthetic_score": aesthetic_score,
        },
        "blocking_errors": blocking,
        "warnings": warnings,
    }


def post_audit_configs(
    config_paths: List[Path],
    min_font_pt: float = 7.0,
    run_started_epoch: Optional[float] = None,
) -> Dict[str, Any]:
    reports: List[Dict[str, Any]] = []
    overall_ok = True
    for cfg_path in config_paths:
        cfg = _load_json(cfg_path)
        raw_out = cfg.get("output_dir")
        out_dir = Path(raw_out) if raw_out else cfg_path.parent
        if not out_dir.is_absolute():
            out_dir = (cfg_path.parent / out_dir).resolve()

        spec_id = str(cfg.get("journal_spec") or "").strip()
        exp_w = UPSTREAM_WIDTH_MM.get(spec_id)
        if exp_w is None and isinstance(cfg.get("canvas"), dict):
            _cw_aud = cfg["canvas"].get("width_mm")
            if isinstance(_cw_aud, (int, float)) and not isinstance(_cw_aud, bool) and float(_cw_aud) > 0:
                exp_w = float(_cw_aud)
        opjus = sorted(out_dir.glob("*.opju")) if out_dir.is_dir() else []
        pdfs = sorted(out_dir.glob("*.pdf")) if out_dir.is_dir() else []
        pngs = sorted(out_dir.glob("*.png")) if out_dir.is_dir() else []
        tifs = sorted([*out_dir.glob("*.tif"), *out_dir.glob("*.tiff")]) if out_dir.is_dir() else []
        raw_title = str(cfg.get("title") or "").strip()
        title_slug = re.sub(r"[^a-z0-9]+", "", raw_title.lower())
        if title_slug and len(opjus) > 1:
            matched_opjus = [p for p in opjus if title_slug in re.sub(r"[^a-z0-9]+", "", p.stem.lower())]
            if matched_opjus: opjus = matched_opjus
        if title_slug and len(pdfs) > 1:
            matched_pdfs = [p for p in pdfs if title_slug in re.sub(r"[^a-z0-9]+", "", p.stem.lower())]
            if matched_pdfs: pdfs = matched_pdfs
        if title_slug and len(pngs) > 1:
            matched_pngs = [p for p in pngs if title_slug in re.sub(r"[^a-z0-9]+", "", p.stem.lower())]
            if matched_pngs: pngs = matched_pngs
        if title_slug and len(tifs) > 1:
            matched_tifs = [p for p in tifs if title_slug in re.sub(r"[^a-z0-9]+", "", p.stem.lower())]
            if matched_tifs: tifs = matched_tifs
        if run_started_epoch is not None:
            cutoff = float(run_started_epoch) - 2.0
            opjus = [p for p in opjus if p.stat().st_mtime >= cutoff]
            pdfs = [p for p in pdfs if p.stat().st_mtime >= cutoff]
            pngs = [p for p in pngs if p.stat().st_mtime >= cutoff]
            tifs = [p for p in tifs if p.stat().st_mtime >= cutoff]

        opju_checks = [{"path": str(p), "size_bytes": p.stat().st_size, "ok": p.stat().st_size > 0} for p in opjus]
        tif_checks = [{"path": str(p), "size_bytes": p.stat().st_size, "ok": p.stat().st_size > 0} for p in tifs]
        pdf_checks = [audit_pdf(p, expected_width_mm=exp_w, min_font_pt=min_font_pt) for p in pdfs]
        png_checks = [audit_png_edge_clip(p) for p in (pngs if pngs else tifs)]
        artifact_paths = {
            "opju": [str(p) for p in opjus],
            "pdf": [str(p) for p in pdfs],
            "png": [str(p) for p in pngs],
            "tif": [str(p) for p in tifs],
        }
        has_expected_artifacts = bool(opjus or pdfs or pngs or tifs)

        item_ok = (
            bool(out_dir.is_dir())
            and has_expected_artifacts
            and all(x["ok"] for x in opju_checks)
            and all(x["ok"] for x in tif_checks)
            and all(x["status"] == "ok" for x in pdf_checks)
            and all(x["status"] == "ok" for x in png_checks)
        )
        if not item_ok:
            overall_ok = False
        reports.append({
            "config": str(cfg_path),
            "output_dir": str(out_dir),
            "journal_spec": spec_id or None,
            "expected_width_mm": exp_w,
            "artifact_paths": artifact_paths,
            "opju_files": opju_checks,
            "pdf_audits": pdf_checks,
            "png_audits": png_checks,
            "ok": item_ok,
        })
    return {"status": "ok" if overall_ok else "error", "audited_count": len(reports), "items": reports}


def expand_manifest(manifest_path: Path) -> List[str]:
    data = _load_json(manifest_path)
    raw_list = data.get("configs") or []
    out: List[str] = []
    for item in raw_list:
        raw_path = item.get("path") if isinstance(item, dict) else item
        if not raw_path:
            continue
        p = Path(str(raw_path))
        if not p.is_absolute():
            p = (manifest_path.parent / p).resolve()
        out.append(str(p))
    return out


def list_origin_processes() -> Dict[str, List[int]]:
    """Split running Origin*.exe PIDs into interactive desktop vs -embedding COM hosts."""
    interactive: List[int] = []
    embedding: List[int] = []
    try:
        import psutil  # type: ignore

        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            name = (proc.info.get("name") or "").lower()
            if not name.startswith("origin"):
                continue
            cmdline = [str(a).lower() for a in (proc.info.get("cmdline") or [])]
            if any(a == "-embedding" for a in cmdline[1:]):
                embedding.append(int(proc.info["pid"]))
            else:
                interactive.append(int(proc.info["pid"]))
        return {"interactive_pids": sorted(set(interactive)), "embedding_pids": sorted(set(embedding))}
    except Exception:
        pass

    ps_cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name LIKE 'Origin%'\" | "
        "ForEach-Object { \"$($_.ProcessId)|$([string]$_.CommandLine)\" }"
    )
    res = subprocess.run(["pwsh", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if "|" not in line:
            continue
        pid_s, cmd = line.split("|", 1)
        if not pid_s.strip().isdigit():
            continue
        pid = int(pid_s.strip())
        if re.search(r"(?i)(^|\s)-embedding(\s|$)", cmd):
            embedding.append(pid)
        else:
            interactive.append(pid)
    return {"interactive_pids": sorted(set(interactive)), "embedding_pids": sorted(set(embedding))}


class OriginStartError(RuntimeError):
    def __init__(self, code: str, error: str, **details: Any) -> None:
        super().__init__(error)
        self.result = {"status": "error", "error_code": code, "error": error, **details}


def signal_origin_lock_yield() -> None:
    """Touch a user-global yield marker so an idle MCP worker in an isolated TEMP dir yields immediately."""
    try:
        SHARED_STATE_DIR.mkdir(parents=True, exist_ok=True)
        now_ns = time.time_ns()
        SHARED_YIELD_FILE.write_text(str(now_ns), encoding="utf-8")
        os.utime(SHARED_YIELD_FILE, ns=(now_ns, now_ns))
    except Exception:
        pass


def get_origin_lock_yield_mtime_ns() -> int:
    try:
        return int(SHARED_YIELD_FILE.stat().st_mtime_ns)
    except Exception:
        return 0


@contextmanager
def origin_automation_slot(wait_ms: Optional[int] = None):
    import win32event
    from pywintypes import error as Win32Error

    if wait_ms is None:
        env_wait = os.environ.get("SCIORIGIN_LOCK_WAIT_MS", "").strip()
        if env_wait.isdigit():
            wait_ms = int(env_wait)
        else:
            wait_ms = int(load_local_env_config().get("com_lock_wait_ms", 20000))

    # A Windows mutex spans both skill copies, CLI parallel_runner, and MCP persistent worker.
    try:
        mutex = win32event.CreateMutex(None, False, r"Global\SciOriginLocalAutomation")
    except Win32Error as exc:
        raise OriginStartError("ORIGIN_GATE_UNAVAILABLE", f"Cannot open the shared Origin automation lock: {exc}") from exc
    try:
        wait = win32event.WaitForSingleObject(mutex, 0)
        if wait == win32event.WAIT_TIMEOUT and int(wait_ms) > 0:
            signal_origin_lock_yield()
            wait = win32event.WaitForSingleObject(mutex, max(0, int(wait_ms)))
        if wait == win32event.WAIT_TIMEOUT:
            raise OriginStartError("ORIGIN_AUTOMATION_BUSY", f"Another OriginSci Local worker held the automation slot beyond {wait_ms}ms.",
                                   **list_origin_processes())
        if wait not in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED):
            raise OriginStartError("ORIGIN_GATE_UNAVAILABLE", f"Cannot acquire the shared Origin automation lock ({wait}).")
        try:
            yield
        finally:
            win32event.ReleaseMutex(mutex)
    finally:
        mutex.Close()


def require_origin_capacity() -> None:
    import psutil
    import win32ts
    from pywintypes import error as Win32Error

    try:
        current_session = win32ts.ProcessIdToSessionId(os.getpid())
        processes = win32ts.WTSEnumerateProcesses(None)
    except Win32Error as exc:
        raise OriginStartError("ORIGIN_GATE_UNAVAILABLE", f"Cannot enumerate Windows Origin sessions: {exc}") from exc

    instances = []
    for session_id, pid, name, _ in processes:
        if name.lower() not in ("origin64.exe", "origin.exe"):
            continue
        try:
            args = psutil.Process(pid).cmdline()[1:]
            kind = "embedding" if any(arg.lower() in ("-embedding", "/embedding") for arg in args) else "interactive"
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            kind = "unknown"
        instances.append({"pid": pid, "session_id": session_id, "kind": kind})

    # Local budget: one automatic session plus room for one desktop instance.
    # Existing COM hosts or Origin in another Windows session block activation.
    if len(instances) > 1 or any(p["kind"] != "interactive" or p["session_id"] != current_session for p in instances):
        raise OriginStartError(
            "ORIGIN_CAPACITY_BLOCKED",
            f"Origin automation blocked before launch: {len(instances)} Origin process(es) visible. "
            "At most one existing interactive Origin process in this Windows session is allowed.",
            windows_session_id=current_session,
            origin_instances=instances,
        )


@contextmanager
def origin_com_init_lock(timeout_ms: int = 30000):
    """Serialize COM CoCreateInstance + PID snapshot so concurrent tasks never misattribute an -Embedding PID."""
    import win32event
    from pywintypes import error as Win32Error

    try:
        mutex = win32event.CreateMutex(None, False, r"Global\OriginSciLocal_COM_Init")
    except Win32Error as exc:
        raise OriginStartError("ORIGIN_GATE_UNAVAILABLE", f"Cannot open COM init lock: {exc}") from exc
    try:
        wait = win32event.WaitForSingleObject(mutex, int(timeout_ms))
        if wait == win32event.WAIT_TIMEOUT:
            raise OriginStartError("ORIGIN_COM_INIT_TIMEOUT", f"Timed out waiting {timeout_ms}ms for Global\\OriginSciLocal_COM_Init.")
        if wait not in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED):
            raise OriginStartError("ORIGIN_GATE_UNAVAILABLE", f"Cannot acquire COM init lock ({wait}).")
        try:
            yield
        finally:
            win32event.ReleaseMutex(mutex)
    finally:
        mutex.Close()


def get_process_create_time(pid: int) -> Optional[float]:
    try:
        import psutil  # type: ignore
        return float(psutil.Process(int(pid)).create_time())
    except Exception:
        return None


def write_pid_claim(
    claim_file: Path,
    pid: int,
    nonce: str = "",
    create_time: Optional[float] = None,
) -> Dict[str, Any]:
    ct = create_time if create_time is not None else get_process_create_time(pid)
    record = {
        "pid": int(pid),
        "create_time": ct,
        "nonce": str(nonce or ""),
        "recorded_at": time.time(),
    }
    claim_file.parent.mkdir(parents=True, exist_ok=True)
    claim_file.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return record


def read_pid_claim(claim_file: Path) -> Optional[Dict[str, Any]]:
    try:
        if not claim_file.is_file():
            return None
        txt = claim_file.read_text(encoding="utf-8").strip()
        if not txt:
            return None
        if txt.isdigit():
            return {"pid": int(txt), "create_time": None, "nonce": ""}
        data = json.loads(txt)
        if isinstance(data, dict) and str(data.get("pid", "")).isdigit():
            return {
                "pid": int(data["pid"]),
                "create_time": float(data["create_time"]) if data.get("create_time") is not None else None,
                "nonce": str(data.get("nonce") or ""),
            }
    except Exception:
        pass
    return None


def verify_claimed_origin_pid(pid: int, expected_create_time: Optional[float] = None) -> bool:
    """Two-factor verification: PID must be a live Origin -Embedding process matching expected_create_time."""
    try:
        import psutil  # type: ignore
        proc = psutil.Process(int(pid))
        name = (proc.name() or "").lower()
        if not name.startswith("origin"):
            return False
        cmdline = [str(a).lower() for a in (proc.cmdline() or [])]
        if not any(a in ("-embedding", "/embedding") for a in cmdline[1:]):
            return False
        if expected_create_time is not None:
            actual_ct = float(proc.create_time())
            if abs(actual_ct - float(expected_create_time)) > 2.5:
                return False
        return True
    except Exception:
        return False


def reap_claimed_pid(
    pid: int,
    expected_create_time: Optional[float] = None,
    grace_s: float = 1.5,
) -> Dict[str, Any]:
    """Safely reap a single claimed Origin -Embedding PID after two-factor (PID, create_time) verification."""
    deadline = time.monotonic() + max(0.0, float(grace_s))
    while time.monotonic() < deadline:
        if not verify_claimed_origin_pid(pid, expected_create_time):
            return {"pid": pid, "status": "exited_cleanly"}
        time.sleep(0.2)
    if not verify_claimed_origin_pid(pid, expected_create_time):
        return {"pid": pid, "status": "exited_cleanly"}
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=True,
        )
        return {"pid": pid, "status": "reaped"}
    except Exception as exc:
        return {"pid": pid, "status": "error", "error": str(exc)}


def list_ppt_pids() -> List[int]:
    try:
        import psutil  # type: ignore
        return sorted({
            int(p.pid)
            for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() in ("powerpnt.exe", "wpp.exe")
        })
    except Exception:
        return []


def list_automation_processes() -> Dict[str, List[int]]:
    procs = list_origin_processes()
    return {
        "origin_interactive_pids": procs["interactive_pids"],
        "origin_embedding_pids": procs["embedding_pids"],
        "ppt_pids": list_ppt_pids(),
    }


def extract_pass_opjus_from_manifest(manifest_path: Path, allow_partial: bool = False) -> Dict[str, Any]:
    """Read verified PASS .opju paths and labels from a run_manifest.json without scanning directories."""
    if not manifest_path.is_file():
        return {"status": "error", "error_code": "MANIFEST_NOT_FOUND", "path": str(manifest_path)}
    data = _load_json(manifest_path)
    artifacts = data.get("artifacts") or []
    opjus: List[Path] = []
    labels: List[str] = []
    configs: List[str] = []
    failed: List[str] = []
    for item in artifacts:
        cfg_s = str(item.get("config") or "")
        run_ok = str(item.get("run_status") or "").lower() == "ok"
        audit_ok = bool(item.get("ok", run_ok))
        if not (run_ok and audit_ok):
            failed.append(cfg_s or "<unknown>")
            if not allow_partial:
                continue
        opju_candidates: List[str] = []
        run_res = item.get("run_result") or {}
        if run_res.get("opju"):
            opju_candidates.append(str(run_res["opju"]))
        for p_str in ((item.get("artifact_paths") or {}).get("opju") or []):
            if str(p_str) not in opju_candidates:
                opju_candidates.append(str(p_str))
        chosen = None
        for cand in opju_candidates:
            cp = Path(cand)
            if cp.is_file() and cp.stat().st_size > 0:
                chosen = cp.resolve()
                break
        if chosen is None:
            failed.append(cfg_s or "<missing_opju>")
            continue
        opjus.append(chosen)
        title = str(run_res.get("title") or chosen.stem).strip()
        labels.append(title)
        configs.append(cfg_s)
    if failed and not allow_partial:
        return {
            "status": "error",
            "error_code": "MANIFEST_HAS_FAILED_ITEMS",
            "manifest": str(manifest_path.resolve()),
            "failed_configs": failed,
        }
    if not opjus:
        return {
            "status": "error",
            "error_code": "MANIFEST_NO_PASS_OPJU",
            "manifest": str(manifest_path.resolve()),
        }
    return {
        "status": "ok",
        "manifest": str(manifest_path.resolve()),
        "opjus": [str(p) for p in opjus],
        "labels": labels,
        "configs": configs,
    }


def preflight_check() -> Dict[str, Any]:
    """Verify required Python dependencies (pandas, pptx, win32com, PIL, psutil) before running automation."""
    required = {
        "pandas": "pandas",
        "pptx": "pptx",
        "win32com": "win32com.client",
        "PIL": "PIL.Image",
        "psutil": "psutil",
    }
    missing: List[Dict[str, str]] = []
    for name, mod in required.items():
        try:
            __import__(mod)
        except Exception as exc:
            missing.append({"module": name, "error": str(exc)})
    procs = list_automation_processes()
    ok = len(missing) == 0
    return {
        "status": "ok" if ok else "error",
        "error_code": None if ok else "PREFLIGHT_MISSING_DEPS",
        "python_exe": sys.executable,
        "recommended_python": resolve_python_exe(),
        "missing": missing,
        "processes": procs,
    }


def list_embedding_origin_pids() -> List[int]:
    return list_origin_processes()["embedding_pids"]


def cleanup_new_embedding_pids(
    before_pids: Set[int],
    grace_s: float = 1.5,
    owned_pids: Optional[Set[int]] = None,
) -> Dict[str, Any]:
    deadline = time.monotonic() + max(0.0, float(grace_s))
    current = set(list_embedding_origin_pids())
    candidate_pids = set(owned_pids or ())
    leaked = sorted((current - before_pids) & candidate_pids)
    while leaked and time.monotonic() < deadline:
        time.sleep(0.25)
        current = set(list_embedding_origin_pids())
        leaked = sorted((current - before_pids) & candidate_pids)
    killed: List[int] = []
    failed: List[Dict[str, Any]] = []
    for pid in leaked:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
            killed.append(pid)
        except Exception as exc:
            failed.append({"pid": pid, "error": str(exc)})
    if killed:
        time.sleep(0.3)
    remaining = sorted(set(list_embedding_origin_pids()) - before_pids)
    return {
        "before_embedding_pids": sorted(before_pids),
        "leaked_embedding_pids": remaining,
        "killed_pids": killed,
        "failed": failed,
    }


def discover_installed_origins() -> List[Dict[str, Any]]:
    """Detect all locally installed Origin64.exe versions (e.g., Origin 2025 vs Origin 2026) and active COM server."""
    ps_cmd = r'''
$active = $null
try {
    $clsid = (Get-ItemProperty 'Registry::HKEY_CLASSES_ROOT\Origin.Application\CLSID' -ErrorAction SilentlyContinue).'(default)'
    if ($clsid) {
        $active = (Get-ItemProperty "Registry::HKEY_CLASSES_ROOT\CLSID\$clsid\LocalServer32" -ErrorAction SilentlyContinue).'(default)'
    }
} catch {}
$found = @()
foreach ($root in @('D:\', 'C:\Program Files\OriginLab', 'C:\Program Files (x86)\OriginLab')) {
    if (-not (Test-Path $root)) { continue }
    Get-ChildItem $root -Directory -Filter '*origin*' -ErrorAction SilentlyContinue | ForEach-Object {
        Get-ChildItem $_.FullName -Filter 'Origin64.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue | ForEach-Object {
            $found += [ordered]@{
                exe = $_.FullName
                version = $_.VersionInfo.FileVersion
                is_active_com = ($active -and $active.ToLower().Contains($_.FullName.ToLower()))
            }
        }
    }
}
[ordered]@{ active_com = $active; installations = $found } | ConvertTo-Json -Depth 4
'''
    res = subprocess.run(["pwsh", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
    try:
        data = json.loads(res.stdout)
        insts = data.get("installations") or []
        if isinstance(insts, dict):
            insts = [insts]
        return insts
    except Exception:
        return []


def _check_directory_junction(link_dir: Path, expected_target: Path) -> Tuple[bool, bool]:
    if not link_dir.exists():
        return False, False
    try:
        attrs = os.lstat(str(link_dir)).st_file_attributes
        is_reparse = bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        resolved_same = (Path(os.path.realpath(str(link_dir))).resolve() == expected_target.resolve())
        return is_reparse, (is_reparse and resolved_same)
    except Exception:
        return False, False


def health_check() -> Dict[str, Any]:
    procs = list_origin_processes()
    insts = discover_installed_origins()
    magpie_dir = LOCAL_ROOT.resolve()
    home_dir = Path(os.path.expanduser("~"))
    claude_dir = home_dir / ".claude" / "skills" / "origin-sci-local"
    is_junction, junction_ok = _check_directory_junction(claude_dir, magpie_dir)
    agent_mirrors: Dict[str, Dict[str, Any]] = {}
    for ag_name, rel_parts in (
        ("claude", (".claude", "skills", "origin-sci-local")),
        ("codex", (".codex", "skills", "origin-sci-local")),
        ("agents", (".agents", "skills", "origin-sci-local")),
        ("gemini", (".gemini", "config", "skills", "origin-sci-local")),
    ):
        m_dir = home_dir.joinpath(*rel_parts)
        ij, jok = _check_directory_junction(m_dir, magpie_dir)
        agent_mirrors[ag_name] = {"exists": m_dir.is_dir(), "is_junction": ij, "target_ok": jok}
    upstream_candidates = [
        LOCAL_ROOT.parent / "origin-sci-pipeline" / "scripts",
        home_dir.joinpath(".config", "magpie", "library", "skills", "origin-sci-pipeline", "scripts"),
        home_dir.joinpath(".claude", "skills", "origin-sci-pipeline", "scripts"),
        home_dir.joinpath(".codex", "skills", "origin-sci-pipeline", "scripts"),
    ]
    upstream_ok = any((cand / "run_pipeline.py").is_file() for cand in upstream_candidates)
    upstream_version: Optional[str] = None
    for cand in upstream_candidates:
        init_py = cand / "__init__.py"
        if init_py.is_file():
            try:
                m_ver = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init_py.read_text(encoding="utf-8"))
                if m_ver:
                    upstream_version = m_ver.group(1).strip()
                    break
            except Exception:
                pass
    notes: List[str] = []
    if claude_dir.exists() and not junction_ok:
        notes.append(
            f"{claude_dir} is a separate directory copy rather than a Junction to {magpie_dir}. "
            "Run `invoke_local.ps1 sync-junction` to unify them and prevent file drift."
        )
    if len(insts) > 1:
        active_list = [i["exe"] for i in insts if i.get("is_active_com")]
        notes.append(
            f"Detected {len(insts)} Origin installations; COM currently bound to {active_list or 'unknown'}. "
            "If one edition has a 12-window limit (e.g. Learning Edition), switch COM to your full-window Origin via elevated `Origin64.exe /regserver`."
        )
    if procs["interactive_pids"]:
        notes.append(
            f"Detected {len(procs['interactive_pids'])} interactive desktop Origin session(s); "
            "automation will NOT touch them, but close them before verifying PPT OLE double-click activation."
        )
    if procs["embedding_pids"]:
        notes.append(f"Detected {len(procs['embedding_pids'])} active/lingering -Embedding COM Origin process(es).")
    return {
        "status": "ok",
        "version": SKILL_VERSION,
        "python_exe": resolve_python_exe(),
        "upstream_pipeline_ok": upstream_ok,
        "upstream_pipeline_version": upstream_version,
        "installed_origins": insts,
        "origin_processes": procs,
        "magpie_local_exists": magpie_dir.is_dir(),
        "claude_local_exists": claude_dir.is_dir(),
        "claude_is_junction": is_junction,
        "claude_junction_target_ok": junction_ok,
        "agent_mirrors": agent_mirrors,
        "notes": notes,
    }


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="OriginSci Local Guardrails")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("config", type=Path)
    p_val.add_argument("--target", choices=["auto", "journal", "ppt"], default="auto")
    p_val.add_argument("--fix", action="store_true")
    p_val.add_argument("--default-journal-spec", default="nature_double_183mm")

    p_init = sub.add_parser("init-preset")
    p_init.add_argument("preset", nargs="?", default=None)
    p_init.add_argument("-o", "--out", "--output", dest="output", type=Path, default=None)
    p_init.add_argument("--title", default=None)
    p_init.add_argument("--target", choices=["journal", "ppt"], default="journal")
    p_init.add_argument("--theme", default=None)
    p_init.add_argument("--aspect", choices=["standard", "wide_2x1", "dos_narrow", "square_1x1"], default="standard")
    p_init.add_argument("--style-preset", default=None)
    p_init.add_argument("--palette", default=None)
    p_init.add_argument("--data", type=Path, default=None)
    p_init.add_argument("--intent", default="", help="Optional physics intent hint used by 'init-preset auto --data <file>'")
    p_init.add_argument("--journal", default="nature", help="Target journal style hint for 'init-preset auto'")
    p_init.add_argument("--sheet", default=None)
    p_init.add_argument("--x-col", default=None)
    p_init.add_argument("--y-cols", nargs="+", default=None)
    p_init.add_argument("--output-dir", default=None)
    p_init.add_argument("--color-lock", nargs="?", const="default", default=None, help="Lock entity colors across figures (built-in default or path to JSON map)")
    p_init.add_argument("--list", action="store_true", dest="list_all")

    p_pdf = sub.add_parser("audit-pdf")
    p_pdf.add_argument("pdf", type=Path)
    p_pdf.add_argument("--width-mm", type=float, default=None)
    p_pdf.add_argument("--height-mm", type=float, default=None)
    p_pdf.add_argument("--tolerance-mm", type=float, default=1.5)
    p_pdf.add_argument("--min-font-pt", type=float, default=7.0)

    p_post = sub.add_parser("post-audit")
    p_post.add_argument("configs", nargs="+", type=Path)
    p_post.add_argument("--min-font-pt", type=float, default=7.0)
    p_post.add_argument("--run-started-epoch", type=float, default=None)

    p_man = sub.add_parser("expand-manifest")
    p_man.add_argument("manifest", type=Path)

    sub.add_parser("health")
    sub.add_parser("preflight")
    sub.add_parser("snapshot-pids")

    p_png = sub.add_parser("audit-png")
    p_png.add_argument("png", type=Path)
    p_png.add_argument("--band-px", type=int, default=2)

    p_clean = sub.add_parser("cleanup-pids")
    p_clean.add_argument("--before", default="")

    p_rec = sub.add_parser("recommend-style")
    p_rec.add_argument("--scenario", default=None)
    p_rec.add_argument("--data-type", default=None)
    p_rec.add_argument("--n-series", type=int, default=4)
    p_rec.add_argument("--has-truth", action="store_true")
    p_rec.add_argument("--has-hero", action="store_true")
    p_rec.add_argument("--journal", default="nature")
    p_rec.add_argument("--grayscale-safe", action="store_true")
    p_rec.add_argument("--target", choices=["journal", "ppt"], default="journal")
    p_rec.add_argument("--list", action="store_true", dest="list_scenarios")

    p_pal = sub.add_parser("audit-palette")
    p_pal.add_argument("--palette", default=None)
    p_pal.add_argument("--colors", nargs="+", default=None)
    p_pal.add_argument("--n-series", type=int, default=None)
    p_pal.add_argument("--background", default="#FFFFFF")

    p_intent = sub.add_parser("inspect-intent")
    p_intent.add_argument("input", nargs="?", default=None, type=Path)
    p_intent.add_argument("--intent", default="")
    p_intent.add_argument("--journal", default="nature")
    p_intent.add_argument("--sheet", default=None)

    p_auto = sub.add_parser("auto-plot")
    p_auto.add_argument("data", nargs="*", type=Path, help="One or more input raw data files (CSV/TSV/DAT/Excel/Keithley/VASP/LAMMPS)")
    p_auto.add_argument("--data", dest="data_opt", nargs="+", type=Path, default=None, help="Optional flag alias for input raw data file(s)")
    p_auto.add_argument("--merge", choices=("auto", "overlay", "multipanel"), default="auto", help="Multi-file fusion mode when >=2 files are given")
    p_auto.add_argument("--out-dir", "-o", dest="out_dir", default=None, help="Output build directory")
    p_auto.add_argument("--config-out", dest="config_out", type=Path, default=None, help="Optional explicit path for compiled JSON config")
    p_auto.add_argument("--target", choices=("journal", "ppt"), default="journal")
    p_auto.add_argument("--title", default=None)
    p_auto.add_argument("--intent", default="")
    p_auto.add_argument("--journal", default="nature")
    p_auto.add_argument("--theme", default=None)
    p_auto.add_argument("--style-preset", dest="style_preset", default=None)
    p_auto.add_argument("--palette", default=None)
    p_auto.add_argument("--sheet", default=None)
    p_auto.add_argument("--x-col", dest="x_col", default=None)
    p_auto.add_argument("--y-cols", dest="y_cols", nargs="+", default=None)
    p_auto.add_argument("--aspect", choices=("standard", "wide_2x1", "dos_narrow", "square_1x1"), default="standard")
    p_auto.add_argument("--color-lock", dest="color_lock", nargs="?", const="true", default=None)
    p_auto.add_argument("--dry-run", dest="dry_run", action="store_true", help="Compile and validate without launching Origin")
    p_auto.add_argument("--skip-origin", dest="skip_origin", action="store_true", help="Render high-DPI offline preview + Source_Data.xlsx via upstream engine without launching Origin COM")

    args = parser.parse_args()
    if args.cmd == "validate":
        res = validate_config(args.config, target=args.target, fix=args.fix, default_journal_spec=args.default_journal_spec)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "init-preset":
        if args.list_all or not args.preset or str(args.preset).lower() == "list":
            presets = _load_json(PRESETS_PATH)
            if str(LOCAL_ROOT / "scripts") not in sys.path:
                sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
            import chart_templates  # type: ignore
            import semantic_catalog  # type: ignore
            uni_cat = semantic_catalog.load_unified_catalog()
            print(json.dumps({
                "status": "ok",
                "skill_version": SKILL_VERSION,
                "default_theme": chart_templates.get_default_theme_name(),
                "chart_templates": chart_templates.TEMPLATE_CATALOG,
                "upstream_native_modes_count": uni_cat["upstream_modes_count"],
                "upstream_native_modes": uni_cat["upstream_modes"],
                "upstream_style_presets": uni_cat["upstream_style_presets"],
                "figures4papers_archetypes": uni_cat["figures4papers_archetypes"],
                "themes": chart_templates.load_themes(),
                "palettes": {k: {"label": v.get("label"), "colors": v.get("colors")} for k, v in chart_templates.load_palettes().items()},
                "journal_size_presets": sorted((presets.get("journal_presets") or {}).keys()),
                "ppt_size_presets": sorted((presets.get("ppt_presets") or {}).keys()),
            }, ensure_ascii=False, indent=2))
            return 0
        if args.output is None:
            print(json.dumps({"status": "error", "error_code": "MISSING_OUTPUT", "message": "Provide --out <path.json>."}, ensure_ascii=False))
            return 2
        res = init_preset(
            args.preset,
            args.output,
            title=args.title,
            target=args.target,
            output_dir=args.output_dir,
            theme_name=args.theme,
            style_preset=args.style_preset,
            palette_name=args.palette,
            data_path=args.data,
            sheet=args.sheet,
            x_col=args.x_col,
            y_cols=args.y_cols,
            aspect=getattr(args, "aspect", "standard"),
            color_lock=getattr(args, "color_lock", None),
            intent_hint=getattr(args, "intent", ""),
            journal=getattr(args, "journal", "nature"),
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "audit-pdf":
        res = audit_pdf(
            args.pdf,
            expected_width_mm=args.width_mm,
            expected_height_mm=args.height_mm,
            tolerance_mm=args.tolerance_mm,
            min_font_pt=args.min_font_pt,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "post-audit":
        res = post_audit_configs(
            args.configs,
            min_font_pt=args.min_font_pt,
            run_started_epoch=args.run_started_epoch,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "expand-manifest":
        for p in expand_manifest(args.manifest):
            print(p)
        return 0
    if args.cmd == "health":
        print(json.dumps(health_check(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "preflight":
        res = preflight_check()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "audit-png":
        res = audit_png_edge_clip(args.png, band_px=args.band_px)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] == "ok" else 2
    if args.cmd == "snapshot-pids":
        print(",".join(str(p) for p in list_embedding_origin_pids()))
        return 0
    if args.cmd == "cleanup-pids":
        before = {int(x) for x in args.before.split(",") if x.strip().isdigit()}
        print(json.dumps(cleanup_new_embedding_pids(before), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "recommend-style":
        if str(LOCAL_ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
        import style_advisor  # type: ignore
        if args.list_scenarios:
            print(json.dumps(style_advisor.list_scenarios(), ensure_ascii=False, indent=2))
            return 0
        res = style_advisor.recommend_style(
            scenario=args.scenario,
            data_type=args.data_type,
            n_series=args.n_series,
            has_truth=args.has_truth,
            has_hero=args.has_hero,
            journal=args.journal,
            grayscale_safe=args.grayscale_safe,
            target=args.target,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "audit-palette":
        if str(LOCAL_ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
        import style_advisor  # type: ignore
        cols = list(args.colors or [])
        if args.palette and not cols:
            pal_data = _load_json(LOCAL_ROOT / "styles" / "palettes.json").get("palettes") or {}
            if args.palette not in pal_data:
                print(json.dumps({"status": "error", "error_code": "UNKNOWN_PALETTE", "available": sorted(pal_data.keys())}, ensure_ascii=False, indent=2))
                return 2
            cols = list(pal_data[args.palette].get("colors") or [])
        if not cols:
            print(json.dumps({"status": "error", "error_code": "NO_COLORS", "message": "Provide --palette <name> or --colors #HEX ..."}, ensure_ascii=False))
            return 2
        res = style_advisor.screen_palette(cols, background=args.background, n_series=args.n_series)
        print(json.dumps({"status": "ok", **res}, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "inspect-intent":
        if str(LOCAL_ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
        import physics_intent  # type: ignore
        if args.input is not None and not args.input.is_file():
            print(json.dumps({"status": "error", "error_code": "FILE_NOT_FOUND", "path": str(args.input)}, ensure_ascii=False, indent=2))
            return 10
        res = physics_intent.analyze_physics_intent(
            args.input,
            intent_hint=args.intent,
            journal=args.journal,
            sheet=args.sheet,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "auto-plot":
        raw_files: List[Path] = [*(args.data or []), *(args.data_opt or [])]
        if not raw_files:
            print(json.dumps({"status": "error", "error_code": "NO_INPUT_DATA", "message": "Provide at least one input data file to auto-plot."}, ensure_ascii=False, indent=2))
            return 10
        missing_f = [str(p) for p in raw_files if not p.is_file()]
        if missing_f:
            print(json.dumps({"status": "error", "error_code": "FILE_NOT_FOUND", "path": missing_f[0], "missing": missing_f}, ensure_ascii=False, indent=2))
            return 10
        first_f = raw_files[0].resolve()
        stem_tag = first_f.stem if len(raw_files) == 1 else f"{first_f.stem}_plus{len(raw_files) - 1}"
        out_dir_p = Path(args.out_dir).resolve() if args.out_dir else (first_f.parent / f"out_{stem_tag}")
        out_dir_p.mkdir(parents=True, exist_ok=True)
        cfg_p = args.config_out.resolve() if args.config_out else (out_dir_p / f"{stem_tag}_auto.json")
        cl_val: Any = False
        if args.color_lock is not None:
            cl_val = True if str(args.color_lock).lower() in ("true", "1", "yes", "") else str(args.color_lock)
        if len(raw_files) == 1:
            init_res = init_preset(
                "auto",
                cfg_p,
                title=args.title,
                target=args.target,
                output_dir=str(out_dir_p),
                theme_name=args.theme,
                style_preset=args.style_preset,
                palette_name=args.palette,
                data_path=first_f,
                sheet=args.sheet,
                x_col=args.x_col,
                y_cols=args.y_cols,
                aspect=args.aspect,
                color_lock=cl_val,
                intent_hint=args.intent,
                journal=args.journal,
            )
            if init_res.get("status") != "ok":
                print(json.dumps(init_res, ensure_ascii=False, indent=2))
                return 10
        else:
            if str(LOCAL_ROOT / "scripts") not in sys.path:
                sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
            import chart_templates  # type: ignore
            mf_cfg, mf_plan = chart_templates.build_multifile_auto_config(
                [p.resolve() for p in raw_files],
                merge_mode=args.merge,
                title=args.title,
                target=args.target,
                output_dir=str(out_dir_p),
                theme_name=args.theme,
                style_preset=args.style_preset,
                palette_name=args.palette,
                aspect=args.aspect,
                color_lock=cl_val,
                intent_hint=args.intent,
                journal=args.journal,
            )
            _save_json(cfg_p, mf_cfg)
            init_res = {
                "status": "ok",
                "scene_id": mf_plan.get("scene_id"),
                "scene_confidence": mf_plan.get("confidence"),
                "theme": mf_cfg.get("theme"),
                "multifile_merge_mode": mf_plan.get("multifile_merge_mode"),
                "source_files": mf_plan.get("source_files"),
                "physical_intent_brief_lines": mf_plan.get("physical_intent_brief_lines", []),
            }
        val_res = validate_config(cfg_p, target=args.target, fix=True)
        compiled_cfg = _load_json(cfg_p)
        payload_ap: Dict[str, Any] = {
            "status": val_res["status"],
            "execution_stage": "dry_run_validated" if args.dry_run else "rendered",
            "input_count": len(raw_files),
            "multifile_merge_mode": init_res.get("multifile_merge_mode"),
            "scene_id": init_res.get("scene_id"),
            "scene_confidence": init_res.get("scene_confidence"),
            "compiled_mode": compiled_cfg.get("mode"),
            "theme": init_res.get("theme"),
            "target": args.target,
            "config_path": str(cfg_p),
            "output_dir": str(out_dir_p),
            "physical_intent_brief_lines": init_res.get("physical_intent_brief_lines", []),
            "validation": val_res,
        }
        if val_res["status"] != "ok":
            print(json.dumps(payload_ap, ensure_ascii=False, indent=2))
            return 10
        if args.dry_run:
            print(json.dumps(payload_ap, ensure_ascii=False, indent=2))
            return 0
        if getattr(args, "skip_origin", False):
            bootstrap_conda_dll_paths()
            up_rp_py = LOCAL_ROOT.parent / "origin-sci-pipeline" / "scripts" / "run_pipeline.py"
            adapted_so, chg_so = adapt_config_for_target(_load_json(cfg_p), args.target, source_config_path=cfg_p)
            run_cfg_so = (out_dir_p / f"{cfg_p.stem}_adapted.json") if chg_so else cfg_p
            if chg_so:
                _save_json(run_cfg_so, adapted_so)
            proc_so = subprocess.run(
                [resolve_python_exe(), "-s", "-B", str(up_rp_py), "run", str(run_cfg_so), "--skip-origin", "--overwrite"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=dict(os.environ),
            )
            payload_ap["execution_stage"] = "offline_preview_rendered"
            payload_ap["status"] = "ok" if proc_so.returncode == 0 else "error"
            try:
                payload_ap["offline_result"] = json.loads(proc_so.stdout)
            except Exception:
                payload_ap["runner_stderr"] = (proc_so.stderr or proc_so.stdout)[-1000:]
            print(json.dumps(payload_ap, ensure_ascii=False, indent=2))
            return 0 if payload_ap["status"] == "ok" else 2
        mf_p = out_dir_p / "run_manifest.json"
        runner_py = LOCAL_ROOT / "scripts" / "parallel_runner.py"
        proc = subprocess.run(
            [resolve_python_exe(), "-s", "-B", str(runner_py), "--target", args.target, "--fix", "--quiet", "--manifest-out", str(mf_p), str(cfg_p)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if mf_p.is_file():
            mf_obj = _load_json(mf_p)
            payload_ap["run_manifest"] = mf_obj
            arts = mf_obj.get("artifacts") or []
            payload_ap["status"] = "ok" if (proc.returncode == 0 and arts and arts[0].get("ok")) else "error"
        else:
            payload_ap["status"] = "error"
            payload_ap["runner_stderr"] = proc.stderr[-1000:]
        print(json.dumps(payload_ap, ensure_ascii=False, indent=2))
        return 0 if payload_ap["status"] == "ok" else 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
