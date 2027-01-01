#!/usr/bin/env python3
"""Scientific OriginPro chart template library for origin-sci-local.

Provides 27 publication-grade scientific plotting templates across Nature, Science, APS/PRL,
Cell/Joule, IEEE TED, Fabio Crameri, ggsci, SciencePlots, and pymatviz design systems,
supporting both `--target journal` (89mm print specs) and `--target ppt` (presentation specs).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

try:
    from sci_typography import format_origin_richtext, format_unicode_label
except Exception:
    def format_origin_richtext(text: str) -> str:
        return str(text or "")

    def format_unicode_label(text: str) -> str:
        return str(text or "")

LOCAL_ROOT = Path(__file__).resolve().parent.parent
PALETTES_PATH = LOCAL_ROOT / "styles" / "palettes.json"
THEMES_PATH = LOCAL_ROOT / "styles" / "themes.json"
DEFAULT_PALETTE_COLORS = ["#1F4E79", "#2E7D8A", "#C24D17", "#6B4C8C", "#4A7C59", "#B07D2B"]


def load_themes() -> Dict[str, Dict[str, Any]]:
    if THEMES_PATH.is_file():
        with THEMES_PATH.open("r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        th = data.get("themes")
        if isinstance(th, dict) and th:
            return th
    return {
        "dft_mlip_nature": {
            "label": "DFT & MLIP Nature Editorial [DEFAULT]",
            "style_preset": "style_arial_clean",
            "palette": "dft_mlip_semantic",
            "refined_profile": "nature_open_l",
            "soft_ink": True,
        }
    }


def get_default_theme_name() -> str:
    if THEMES_PATH.is_file():
        try:
            with THEMES_PATH.open("r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
            th = data.get("themes") or {}
            meta_def = str((data.get("_meta") or {}).get("default") or "").strip()
            if meta_def and meta_def in th:
                return meta_def
            if "dft_mlip_nature" in th:
                return "dft_mlip_nature"
            if th:
                return next(iter(th))
        except Exception:
            pass
    return "dft_mlip_nature"


REFINED_PROFILES: Dict[str, Dict[str, Dict[str, Any]]] = {
    "nature_editorial_open": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 22.0, "tick_label_pt": 18.5, "legend_pt": 18.0, "callout_pt": 15.5},
            "axes": {"frame": "open_l", "box_lw_pt": 1.4, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.4, "marker_size_pt": 10.5},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "open_l", "box_lw_pt": 0.9, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.85, "marker_size_pt": 5.6},
        },
    },
    "cell_joule_editorial": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 22.5, "tick_label_pt": 18.5, "legend_pt": 18.0, "callout_pt": 15.5},
            "axes": {"frame": "open_l", "box_lw_pt": 1.55, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.6, "marker_size_pt": 10.8},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "open_l", "box_lw_pt": 0.9, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.9, "marker_size_pt": 5.8},
        },
    },
    "nature_materials_airy": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 22.5, "tick_label_pt": 18.5, "legend_pt": 18.0, "callout_pt": 15.5},
            "axes": {"frame": "open_l", "box_lw_pt": 1.6, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.6, "marker_size_pt": 10.5},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "open_l", "box_lw_pt": 0.88, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.95, "marker_size_pt": 5.8},
        },
    },
    "science_aaas_grand": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 22.5, "tick_label_pt": 18.5, "legend_pt": 18.0, "callout_pt": 15.5},
            "axes": {"frame": "box", "box_lw_pt": 1.75, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.6, "marker_size_pt": 10.5},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "box", "box_lw_pt": 0.95, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.95, "marker_size_pt": 5.8},
        },
    },
    "nature_open_l": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "bold", "axis_title_pt": 23.0, "tick_label_pt": 19.0, "legend_pt": 17.5, "callout_pt": 16.0},
            "axes": {"frame": "open_l", "box_lw_pt": 2.0, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.5, "marker_size_pt": 9.0},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "open_l", "box_lw_pt": 1.0, "tick_direction": "out", "minor_ticks_linear": 0, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.85, "marker_size_pt": 5.6},
        },
    },
    "science_crisp_box": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "bold", "axis_title_pt": 23.0, "tick_label_pt": 19.0, "legend_pt": 17.5, "callout_pt": 16.0},
            "axes": {"frame": "box", "box_lw_pt": 2.0, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.5, "marker_size_pt": 9.0},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "box", "box_lw_pt": 1.0, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.85, "marker_size_pt": 5.6},
        },
    },
    "aps_physics_box": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "bold", "axis_title_pt": 23.0, "tick_label_pt": 19.0, "legend_pt": 17.5, "callout_pt": 16.0},
            "axes": {"frame": "box", "box_lw_pt": 2.0, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.5, "marker_size_pt": 9.0},
        },
        "journal": {
            "typography": {"font_family": "Times New Roman", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "box", "box_lw_pt": 1.0, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.8, "marker_size_pt": 5.5},
        },
    },
    "device_crisp": {
        "ppt": {
            "typography": {"font_family": "Arial", "font_weight": "bold", "axis_title_pt": 23.0, "tick_label_pt": 19.0, "legend_pt": 17.5, "callout_pt": 16.0},
            "axes": {"frame": "box", "box_lw_pt": 1.85, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 3.5, "marker_size_pt": 9.0},
        },
        "journal": {
            "typography": {"font_family": "Arial", "font_weight": "normal", "axis_title_pt": 8.5, "tick_label_pt": 7.4, "legend_pt": 7.2, "callout_pt": 7.0},
            "axes": {"frame": "box", "box_lw_pt": 1.05, "tick_direction": "in", "minor_ticks_linear": 1, "minor_ticks_log": 8},
            "legend": {"box": False},
            "plots": {"curve_lw_pt": 1.9, "marker_size_pt": 5.8},
        },
    },
}


def _refined_profile_overrides(profile_name: str, target: str) -> Dict[str, Any]:
    """Return canonical structured style_overrides for refined Nature / Science / APS / IEEE profiles."""
    prof = (profile_name or "device_crisp").strip().lower()
    spec = REFINED_PROFILES.get(prof, REFINED_PROFILES["device_crisp"])
    mode_key = "ppt" if target == "ppt" else "journal"
    return json.loads(json.dumps(spec[mode_key]))


def _refined_device_style_overrides(target: str) -> Dict[str, Any]:
    return _refined_profile_overrides("device_crisp", target)


def _deep_merge_dict(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_dict(out[k], v)
        else:
            out[k] = v
    return out


def resolve_theme_meta(
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
) -> Dict[str, Any]:
    themes = load_themes()
    raw_key = (theme_name or "").strip()
    t_key = raw_key
    # Honor _meta.default (dft_mlip_nature) whenever --theme is omitted (and no raw custom override is requested)
    if not t_key and not style_preset and not palette_name:
        t_key = get_default_theme_name()
    elif not t_key and (style_preset or palette_name):
        t_key = get_default_theme_name()

    style_overrides: Dict[str, Any] = {}
    refined_profile: Optional[str] = None
    subtle_grid = False
    soft_ink = False
    style_architecture: Optional[str] = None
    inline_colors: Optional[List[str]] = None

    if t_key and t_key in themes:
        t_obj = themes[t_key]
        eff_style = (style_preset or t_obj.get("style_preset") or "style_arial_clean").strip()
        raw_pal = t_obj.get("palette")
        if palette_name:
            eff_pal_name = palette_name.strip()
        elif isinstance(raw_pal, list) and raw_pal:
            eff_pal_name = f"theme:{t_key}"
            inline_colors = [str(c) for c in raw_pal]
        else:
            eff_pal_name = str(raw_pal or "dft_mlip_semantic").strip()
        if isinstance(t_obj.get("style_overrides"), dict):
            style_overrides = dict(t_obj["style_overrides"])
        if t_obj.get("refined_profile"):
            refined_profile = str(t_obj["refined_profile"]).strip()
        subtle_grid = bool(t_obj.get("subtle_grid", False))
        soft_ink = bool(t_obj.get("soft_ink", False))
        if t_obj.get("style_architecture"):
            style_architecture = str(t_obj["style_architecture"]).strip()
        if raw_key == "" and (style_preset or palette_name):
            t_key = f"{t_key}+custom"
    else:
        fallback_def = get_default_theme_name()
        t_obj = themes.get(fallback_def, {})
        t_key = "custom" if (style_preset or palette_name) else fallback_def
        eff_style = (style_preset or t_obj.get("style_preset") or "style_arial_clean").strip()
        eff_pal_name = (palette_name or (t_obj.get("palette") if isinstance(t_obj.get("palette"), str) else "dft_mlip_semantic")).strip()
        if not (style_preset or palette_name):
            refined_profile = str(t_obj.get("refined_profile") or "nature_open_l").strip()
            soft_ink = bool(t_obj.get("soft_ink", True))

    if inline_colors is not None:
        pal_key, colors = eff_pal_name, inline_colors
    else:
        pal_key, colors = resolve_palette(eff_pal_name)
    return {
        "theme": t_key,
        "style_preset": eff_style,
        "palette": pal_key,
        "colors": colors,
        "style_overrides": style_overrides,
        "refined_profile": refined_profile,
        "subtle_grid": subtle_grid,
        "soft_ink": soft_ink,
        "style_architecture": style_architecture,
    }


def resolve_theme(
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
) -> Tuple[str, str, str, List[str]]:
    meta = resolve_theme_meta(
        theme_name=theme_name,
        style_preset=style_preset,
        palette_name=palette_name,
    )
    return meta["theme"], meta["style_preset"], meta["palette"], meta["colors"]


def load_palettes() -> Dict[str, Dict[str, Any]]:
    if PALETTES_PATH.is_file():
        with PALETTES_PATH.open("r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        pals = data.get("palettes")
        if isinstance(pals, dict) and pals:
            return pals
    return {
        "academic_restrained": {
            "label": "Academic Restrained (Nature-inspired low-saturation)",
            "colors": list(DEFAULT_PALETTE_COLORS),
        }
    }


def resolve_palette(palette_name: Optional[str]) -> Tuple[str, List[str]]:
    pals = load_palettes()
    key = (palette_name or "academic_restrained").strip()
    if key in pals and isinstance(pals[key].get("colors"), list) and pals[key]["colors"]:
        return key, [str(c) for c in pals[key]["colors"]]
    fallback_key = "academic_restrained" if "academic_restrained" in pals else next(iter(pals))
    return fallback_key, [str(c) for c in pals[fallback_key].get("colors", DEFAULT_PALETTE_COLORS)]


_UNIT_PAREN_RE = re.compile(
    r"\s*\((?:eV|meV|eV/Å|meV/Å|eV/A|meV/A|eV/Å²|eV/A\^2|eV/atom|meV/atom|Å|A|nm|μm|um|cm|mm|K|°C|s|ms|ns|ps|fs|%|a\.u\.|norm\.|arb\.|cm\^?-?\d*(?:/s)?|V|mV|A|mA|μA|uA|GPa|MPa)\)\s*$",
    re.I,
)




def normalize_k_tick_label(label: str) -> str:
    """Escape bare Gamma high-symmetry labels (G/Gamma/Γ) to Origin Symbol \\g(G)."""
    s = str(label or "").strip()
    if s in ("G", "g", "Gamma", "GAMMA", "gamma", "Γ", "γ"):
        return "\\g(G)"
    return format_origin_richtext(s)


def _nice_ceil(val: float) -> float:
    import math as _m
    if not _m.isfinite(val) or val <= 0.0:
        return 10.0
    exp = _m.floor(_m.log10(val))
    base = 10.0 ** exp
    frac = val / base
    for step in (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if frac <= step + 1e-9:
            return round(step * base, 6)
    return round(10.0 * base, 6)


def compute_ingap_focused_dos_xmax(
    energies: List[float],
    tdos: List[float],
    gap_window: Tuple[float, float] = (0.35, 3.65),
) -> Tuple[float, bool]:
    """Compute a feature-focused DOS X upper limit when a mid-gap state is dwarfed by deep-band TDOS."""
    if not energies or not tdos:
        return 50.0, False
    max_all = max((float(d) for d in tdos if isinstance(d, (int, float))), default=0.0)
    if max_all <= 0.0:
        return 10.0, False
    lo_g, hi_g = min(gap_window), max(gap_window)
    ingap = [float(d) for e, d in zip(energies, tdos) if lo_g <= float(e) <= hi_g and float(d) > 0.0]
    if ingap:
        peak_gap = max(ingap)
        if 0.0 < peak_gap < 0.25 * max_all:
            return _nice_ceil(peak_gap * 2.2), True
    return _nice_ceil(max_all * 1.12), False


def _sanitize_series_name(name: str) -> str:
    """Sanitize series names for Origin Col('...') while preserving non-unit qualifiers (e.g. '0Vo (Bulk)' -> '0Vo Bulk')."""
    raw = str(name or "").strip()
    # Strip trailing physical unit parentheses like '(meV)', '(eV/Å)', '(K)'
    s = _UNIT_PAREN_RE.sub("", raw)
    # Keep non-unit parenthetical qualifiers like '(Bulk)' or '(O79)' without parentheses so Col('...') never breaks
    s = re.sub(r"\(([^)]+)\)", r" \1 ", s)
    s = s.replace("/", " ")
    # Avoid accidental Origin subscript rendering on identifier underscores like 'ev_02' -> 'ev-02'
    s = re.sub(r"(?<=[A-Za-z0-9])_(?=[A-Za-z0-9])", "-", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or "Series"


def _split_label_unit(header: str) -> Tuple[str, str]:
    h = str(header or "").strip()
    m = re.match(r"^(.*?)\s*[\(\[]([^\)\]]+)[\)\]]\s*$", h)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return h, ""


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null", "na", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def snap_axis_limits(lo: float, hi: float, major_step: float) -> Tuple[float, float]:
    """Snap quantitative linear axis [lo, hi] to clean multiples of 0.5 * major_step to prevent ragged spine stubs."""
    import math
    if not (math.isfinite(lo) and math.isfinite(hi) and math.isfinite(major_step)) or major_step <= 0 or hi <= lo:
        return (lo, hi)
    half = 0.5 * major_step
    q_lo = lo / half
    s_lo = round(round(q_lo) * half, 10) if abs(q_lo - round(q_lo)) <= 1e-6 else round(math.floor(q_lo + 1e-9) * half, 10)
    q_hi = hi / half
    s_hi = round(round(q_hi) * half, 10) if abs(q_hi - round(q_hi)) <= 1e-6 else round(math.ceil(q_hi - 1e-9) * half, 10)
    return (s_lo, s_hi)


def _pchip_interpolate(xs: List[float], ys: List[float], n_dense: int = 73) -> Tuple[List[float], List[float]]:
    """Shape-preserving monotone cubic Hermite (PCHIP) interpolation for NEB minimum-energy pathways (zero overshoot)."""
    n = len(xs)
    if n < 3 or len(ys) != n:
        return list(xs), list(ys)
    pairs = sorted(zip(xs, ys), key=lambda p: p[0])
    ux: List[float] = []
    uy: List[float] = []
    for xv, yv in pairs:
        if not ux or xv > ux[-1] + 1e-12:
            ux.append(float(xv))
            uy.append(float(yv))
    m = len(ux)
    if m < 3:
        return ux, uy
    h = [ux[i + 1] - ux[i] for i in range(m - 1)]
    delta = [(uy[i + 1] - uy[i]) / h[i] for i in range(m - 1)]
    d = [0.0] * m
    d[0] = delta[0]
    d[-1] = delta[-1]
    for i in range(1, m - 1):
        if delta[i - 1] * delta[i] > 0.0:
            w1 = 2.0 * h[i] + h[i - 1]
            w2 = h[i] + 2.0 * h[i - 1]
            d[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])
    out_x: List[float] = []
    out_y: List[float] = []
    x0, x1 = ux[0], ux[-1]
    for k in range(n_dense):
        xk = x0 + (x1 - x0) * (k / max(1, n_dense - 1))
        seg = m - 2
        for i in range(m - 1):
            if xk <= ux[i + 1]:
                seg = i
                break
        t = (xk - ux[seg]) / h[seg]
        t2, t3 = t * t, t * t * t
        yk = (2 * t3 - 3 * t2 + 1) * uy[seg] + (t3 - 2 * t2 + t) * h[seg] * d[seg] + (-2 * t3 + 3 * t2) * uy[seg + 1] + (t3 - t2) * h[seg] * d[seg + 1]
        out_x.append(round(xk, 5))
        out_y.append(round(yk, 5))
    return out_x, out_y


def load_table_from_file(data_path: Path, sheet: Optional[str] = None) -> Tuple[List[str], List[List[Any]]]:
    p = Path(data_path)
    if not p.is_file():
        raise FileNotFoundError(f"Data file not found: {p}")
    try:
        import data_adapter  # type: ignore
        res = data_adapter.ingest_table(p, sheet=sheet)
        headers = list(res.get("headers") or [])
        rows = list(res.get("rows") or [])
        if headers and rows:
            return headers, rows
    except Exception:
        pass
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(str(p), data_only=True, read_only=True)
        try:
            ws = wb[sheet] if (sheet and sheet in wb.sheetnames) else wb.active
            raw_rows = [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        raw_rows = []
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                with p.open("r", encoding=enc, newline="") as fh:
                    raw_rows = [row for row in csv.reader(fh) if any(str(c).strip() for c in row)]
                break
            except UnicodeDecodeError:
                continue
    if len(raw_rows) < 2:
        raise ValueError(f"Data file '{p.name}' must have a header row and at least 1 data row.")
    headers = [str(c).strip() if c is not None else f"Col{i+1}" for i, c in enumerate(raw_rows[0])]
    rows = raw_rows[1:]
    return headers, rows


def _pick_col_idx(headers: List[str], spec: Optional[str], default_idx: int) -> int:
    if spec is None:
        return default_idx
    s = str(spec).strip()
    if s.isdigit():
        idx = int(s)
        if 0 <= idx < len(headers):
            return idx
    for i, h in enumerate(headers):
        if h == s or h.lower() == s.lower():
            return i
    raise ValueError(f"Column '{spec}' not found in headers: {headers}")


def _apply_real_data(
    cfg: Dict[str, Any],
    template_name: str,
    headers: List[str],
    rows: List[List[Any]],
    pal: List[str],
    x_col: Optional[str] = None,
    y_cols: Optional[List[str]] = None,
) -> Dict[str, Any]:
    markers = ["circle_solid", "square_solid", "triangle_solid", "diamond_solid"]
    lines = ["solid", "dash", "dot", "dash_dot"]

    if template_name == "tpl_heatmap":
        mat_x = [str(h) for h in headers[1:]]
        mat_y = [str(r[0]) for r in rows if r and r[0] is not None]
        mat_z = [
            [(_to_float(r[j]) if j < len(r) else 0.0) or 0.0 for j in range(1, len(headers))]
            for r in rows
            if r and r[0] is not None
        ]
        all_z = [v for row in mat_z for v in row]
        max_abs = max((abs(v) for v in all_z), default=1.0) or 1.0
        cfg["z_limits"] = [round(-max_abs, 3), round(max_abs, 3)]
        cfg["series"] = [{"name": cfg.get("title") or "Heatmap", "matrix_x": mat_x, "matrix_y": mat_y, "matrix_z": mat_z}]
        return cfg

    if template_name == "tpl_box_jitter":
        y_indices = [_pick_col_idx(headers, yc, i) for i, yc in enumerate(y_cols)] if y_cols else list(range(len(headers)))
        series_list = []
        for si, ci in enumerate(y_indices):
            vals = [v for r in rows if ci < len(r) and (v := _to_float(r[ci])) is not None]
            if vals:
                series_list.append({"name": _sanitize_series_name(headers[ci]), "y": vals, "color": pal[si % len(pal)]})
        if series_list:
            cfg["panels"][0]["layers"][0]["series"] = series_list
        return cfg

    x_idx = _pick_col_idx(headers, x_col, 0)
    if y_cols:
        y_indices = [_pick_col_idx(headers, yc, 1) for yc in y_cols]
    else:
        y_indices = [i for i in range(len(headers)) if i != x_idx and not re.search(r"(_err$|^err_|_sd$|_std$)", headers[i], re.I)]

    x_lbl, x_unit = _split_label_unit(headers[x_idx])

    if template_name == "tpl_grouped_bar":
        panel = (cfg.get("panels") or [None])[0]
        if not isinstance(panel, dict):
            return cfg
        x_col_cells = [str(r[x_idx]).strip() for r in rows if x_idx < len(r) and str(r[x_idx]).strip()]
        x_is_categorical = any(_to_float(c) is None for c in x_col_cells) and bool(y_indices)
        series_list = []
        cats: List[str] = []
        pal_off = 1 if (len(pal) > 1 and str(pal[0]).lower() in ("#1a1a1a", "#111111", "#000000", "#222222")) else 0
        if x_is_categorical:
            is_replicate_cols = len(y_indices) >= 3 and all(
                re.match(r"^(?:rep|r|trial|run|sample)[-_ ]?\d+$", headers[ci].strip(), re.I)
                for ci in y_indices
            )
            if len(y_indices) >= 2 and not is_replicate_cols:
                # Multi-metric grouped bar chart: each numeric Y column is a grouped bar series across X categories
                valid_rows = [r for r in rows if x_idx < len(r) and str(r[x_idx]).strip()]
                cats = [format_unicode_label(_sanitize_series_name(str(r[x_idx]))) for r in valid_rows]
                for si, ci in enumerate(y_indices):
                    vals = [(_to_float(r[ci]) if ci < len(r) else None) for r in valid_rows]
                    clean_vals = [v if v is not None else 0.0 for v in vals]
                    if any(v is not None for v in vals):
                        sname = format_unicode_label(_sanitize_series_name(headers[ci]))
                        series_list.append({"name": sname, "y": clean_vals, "color": pal[(si + pal_off) % len(pal)]})
                panel["layers"][0]["mark"] = "bar_grouped_gradient"
                cfg["show_legend"] = True
                _, yu0 = _split_label_unit(headers[y_indices[0]])
                if yu0:
                    panel["y1_axis"]["unit"] = yu0.replace("meV/A", "meV/Å").replace("eV/A", "eV/Å")
            else:
                for ri, r in enumerate(rows):
                    if x_idx >= len(r) or not str(r[x_idx]).strip():
                        continue
                    vals = [v for ci in y_indices if ci < len(r) and (v := _to_float(r[ci])) is not None]
                    if vals:
                        cname = format_unicode_label(_sanitize_series_name(str(r[x_idx])))
                        cats.append(cname)
                        series_list.append({"name": cname, "y": vals, "color": pal[(ri + pal_off) % len(pal)]})
            if x_lbl:
                panel["x_axis"]["label"] = x_lbl
            if len(y_indices) == 1:
                yl, yu = _split_label_unit(headers[y_indices[0]])
                if yl:
                    panel["y1_axis"]["label"] = yl
                if yu:
                    panel["y1_axis"]["unit"] = yu.replace("meV/A", "meV/Å").replace("eV/A", "eV/Å")
        else:
            cols_use = y_indices if y_cols else list(range(len(headers)))
            for si, ci in enumerate(cols_use):
                vals = [v for r in rows if ci < len(r) and (v := _to_float(r[ci])) is not None]
                if vals:
                    cname = format_unicode_label(_sanitize_series_name(headers[ci]))
                    cats.append(cname)
                    series_list.append({"name": cname, "y": vals, "color": pal[(si + pal_off) % len(pal)]})
        if series_list:
            panel["x_axis"]["categories"] = cats
            panel["layers"][0]["categories"] = cats
            panel["layers"][0]["series"] = series_list
            flat_y = [v for s in series_list for v in s["y"]]
            if flat_y:
                lo_y = min(0.0, min(flat_y) * 1.15)
                hi_y = max(flat_y) * 1.22 if max(flat_y) > 0 else 1.0
                panel["y1_axis"]["limits"] = [round(lo_y, 4), round(hi_y, 4)]
        return cfg

    if template_name == "tpl_dumbbell_delta" and len(y_indices) >= 2:
        b_idx, a_idx = y_indices[0], y_indices[1]
        triples: List[Tuple[str, float, float]] = []
        for r in rows:
            if x_idx >= len(r) or b_idx >= len(r) or a_idx >= len(r):
                continue
            vb, va = _to_float(r[b_idx]), _to_float(r[a_idx])
            if vb is not None and va is not None:
                triples.append((format_unicode_label(str(r[x_idx])), vb, va))
        if triples:
            # When encoding central-vs-tail quantile pairs (e.g. MAE <= P90 across all rows), sort by central error descending so best model sits cleanly at bottom/top
            is_quantile_range = len(triples) >= 3 and all(t[2] >= t[1] for t in triples) and any(t[2] > t[1] for t in triples)
            if is_quantile_range:
                triples.sort(key=lambda t: t[1], reverse=True)
            cats = [t[0] for t in triples]
            xb = [t[1] for t in triples]
            xa = [t[2] for t in triples]
            cfg["categories"] = cats
            cfg["x_before"] = xb
            cfg["x_after"] = xa
            cfg["before_label"] = format_unicode_label(_sanitize_series_name(headers[b_idx]))
            cfg["after_label"] = format_unicode_label(_sanitize_series_name(headers[a_idx]))
            _, bu = _split_label_unit(headers[b_idx])
            bu = bu.replace("meV/A", "meV/Å").replace("eV/A", "eV/Å")
            if bu:
                base_xl = "Holdout error" if is_quantile_range else "Metric"
                cfg["x_label"] = f"{base_xl} ({bu})"
            if is_quantile_range:
                pal_off_d = 1 if (len(pal) > 2 and str(pal[0]).lower() in ("#1a1a1a", "#111111", "#000000", "#222222")) else 0
                cfg["before_color"] = pal[pal_off_d % len(pal)]
                cfg["after_color"] = pal[(pal_off_d + 1) % len(pal)]
        return cfg

    if template_name == "tpl_forest_ci" and len(y_indices) >= 3:
        est_i, lo_i, hi_i = y_indices[0], y_indices[1], y_indices[2]
        items = []
        for idx, r in enumerate(rows):
            if max(x_idx, est_i, lo_i, hi_i) >= len(r):
                continue
            ve, vlo, vhi = _to_float(r[est_i]), _to_float(r[lo_i]), _to_float(r[hi_i])
            if ve is not None and vlo is not None and vhi is not None:
                items.append({
                    "name": format_unicode_label(str(r[x_idx])),
                    "estimate": ve, "ci_low": vlo, "ci_high": vhi,
                    "color": pal[idx % len(pal)],
                })
        if items:
            cfg["items"] = items
        return cfg

    if template_name == "tpl_energy_pathway":
        steps = [format_unicode_label(str(r[x_idx])) for r in rows if x_idx < len(r)]
        pws = []
        for si, ci in enumerate(y_indices):
            vals = [(_to_float(r[ci]) if ci < len(r) else 0.0) or 0.0 for r in rows]
            pws.append({"name": format_unicode_label(_sanitize_series_name(headers[ci])), "steps": vals, "color": pal[si % len(pal)]})
        if steps and pws:
            cfg["step_labels"] = steps
            cfg["pathways"] = pws
        return cfg

    if template_name == "tpl_violin_dist":
        groups = []
        for si, ci in enumerate(y_indices):
            vals = [v for r in rows if ci < len(r) and (v := _to_float(r[ci])) is not None]
            if vals:
                groups.append({"name": format_unicode_label(_sanitize_series_name(headers[ci])), "values": vals, "color": pal[si % len(pal)]})
        if groups:
            cfg["groups"] = groups
        return cfg

    if template_name == "tpl_ridge_spectra":
        x_vals_all = [_to_float(r[x_idx]) if x_idx < len(r) else None for r in rows]
        curves = []
        for si, ci in enumerate(y_indices):
            xs, ys = [], []
            for r, xv in zip(rows, x_vals_all):
                if xv is None or ci >= len(r):
                    continue
                yv = _to_float(r[ci])
                if yv is not None:
                    xs.append(xv); ys.append(yv)
            if xs:
                curves.append({"name": format_unicode_label(_sanitize_series_name(headers[ci])), "x": xs, "y": ys, "color": pal[si % len(pal)]})
        if curves:
            cfg["curves"] = curves
            if x_lbl:
                cfg["x_label"] = format_origin_richtext(f"{x_lbl} ({x_unit})" if x_unit else x_lbl)
        return cfg

    if not cfg.get("panels"):
        return cfg

    panel = cfg["panels"][0]
    if x_lbl:
        panel["x_axis"] = {"label": x_lbl, "unit": x_unit}

    x_vals_all = [_to_float(r[x_idx]) if x_idx < len(r) else None for r in rows]

    if template_name == "tpl_dual_y" and len(y_indices) >= 2:
        y1_idx, y2_idx = y_indices[0], y_indices[1]
        y1_lbl, y1_unit = _split_label_unit(headers[y1_idx])
        y2_lbl, y2_unit = _split_label_unit(headers[y2_idx])
        pal_off = 1 if (len(pal) > 2 and str(pal[0]).lower() in ("#000000", "#111111", "#1a1a1a", "#222222")) else 0
        dy_c1 = pal[pal_off % len(pal)]
        dy_c2 = pal[(pal_off + 2) % len(pal)] if len(pal) > (pal_off + 2) else pal[(pal_off + 1) % len(pal)]
        panel["y1_axis"] = {"label": y1_lbl or "Y1", "unit": y1_unit, "color": dy_c1}
        panel["y2_axis"] = {"label": y2_lbl or "Y2", "unit": y2_unit, "color": dy_c2}
        xs1, ys1, xs2, ys2 = [], [], [], []
        for r, xv in zip(rows, x_vals_all):
            if xv is None:
                continue
            v1 = _to_float(r[y1_idx]) if y1_idx < len(r) else None
            v2 = _to_float(r[y2_idx]) if y2_idx < len(r) else None
            if v1 is not None:
                xs1.append(xv); ys1.append(v1)
            if v2 is not None:
                xs2.append(xv); ys2.append(v2)
        panel["layers"][0]["series"] = [{"name": _sanitize_series_name(headers[y1_idx]), "x": xs1, "y": ys1, "color": dy_c1, "marker_style": "circle_solid", "line_style": "solid"}]
        panel["layers"][1]["series"] = [{"name": _sanitize_series_name(headers[y2_idx]), "x": xs2, "y": ys2, "color": dy_c2, "marker_style": "square_solid", "line_style": "dash"}]
        if ys1:
            s1 = max(max(ys1) - min(ys1), 1e-3)
            panel["y1_axis"]["limits"] = [round(min(ys1) - 0.10 * s1, 4), round(max(ys1) + 0.25 * s1, 4)]
        if ys2:
            s2 = max(max(ys2) - min(ys2), 1e-3)
            panel["y2_axis"]["limits"] = [round(min(ys2) - 0.10 * s2, 4), round(max(ys2) + 0.25 * s2, 4)]
        return cfg

    if template_name == "tpl_line_band":
        err_map: Dict[int, int] = {}
        for yi in y_indices:
            base = headers[yi].lower()
            for j, h in enumerate(headers):
                hl = h.lower()
                if hl in (f"{base}_err", f"err_{base}", f"{base}_sd", f"{base}_std"):
                    err_map[yi] = j
                    break
        series_list = []
        for si, ci in enumerate(y_indices):
            xs, ys, es = [], [], []
            ei = err_map.get(ci)
            for r, xv in zip(rows, x_vals_all):
                if xv is None:
                    continue
                yv = _to_float(r[ci]) if ci < len(r) else None
                if yv is None:
                    continue
                ev = (_to_float(r[ei]) if (ei is not None and ei < len(r)) else None)
                xs.append(xv); ys.append(yv); es.append(ev if ev is not None else round(abs(yv) * 0.08, 4))
            if xs:
                s_entry: Dict[str, Any] = {
                    "name": _sanitize_series_name(headers[ci]),
                    "x": xs,
                    "y": ys,
                    "y_err": es,
                    "color": pal[si % len(pal)],
                    "meta": {"error_bar_type": "SD"},
                }
                if len(y_indices) >= 3:
                    s_entry["marker_style"] = markers[si % len(markers)]
                    s_entry["line_style"] = "solid"
                else:
                    s_entry["y_low"] = [round(yv - ev, 5) for yv, ev in zip(ys, es)]
                    s_entry["y_high"] = [round(yv + ev, 5) for yv, ev in zip(ys, es)]
                series_list.append(s_entry)
        if series_list:
            y_lbl, y_unit = _split_label_unit(headers[y_indices[0]])
            if y_lbl:
                lbl_with_sd = y_lbl if ("±" in y_lbl or "sd" in y_lbl.lower() or len(y_lbl) > 16) else f"{y_lbl} (mean ± SD)"
                panel["y1_axis"] = {"label": lbl_with_sd, "unit": y_unit}
            if len(series_list) >= 3:
                panel["layers"][0]["mark"] = "line_scatter"
                # Auto micro-dodge shared X coordinates across >=3 error-bar series to prevent overlapping barbed-wire error caps
                x_sets = [set(s["x"]) for s in series_list if s.get("x")]
                all_bx = [xv for s in series_list for xv in (s.get("x") or [])]
                if len(x_sets) >= 3 and all_bx and max(all_bx) > min(all_bx):
                    common_ratio = len(set.intersection(*x_sets)) / max(1, max(len(xs_i) for xs_i in x_sets))
                    if common_ratio >= 0.6:
                        x_span_b = max(all_bx) - min(all_bx)
                        k_s = len(series_list)
                        for si_d, s_d in enumerate(series_list):
                            dx = (si_d - (k_s - 1) / 2.0) * (0.010 * x_span_b)
                            s_d["x"] = [round(xv + dx, 5) for xv in s_d["x"]]
            panel["layers"][0]["series"] = series_list
        return cfg

    def _compute_parity_metrics(xs_v: List[float], ys_v: List[float]) -> Dict[str, float]:
        import math
        n = min(len(xs_v), len(ys_v))
        if n == 0:
            return {}
        errs = [abs(y - x) for x, y in zip(xs_v[:n], ys_v[:n])]
        mae = sum(errs) / n
        rmse = math.sqrt(sum((y - x) ** 2 for x, y in zip(xs_v[:n], ys_v[:n])) / n)
        errs_sorted = sorted(errs)
        p90_idx = min(n - 1, max(0, int(math.ceil(0.90 * n)) - 1))
        p90 = errs_sorted[p90_idx]
        mean_x = sum(xs_v[:n]) / n
        ss_tot = sum((x - mean_x) ** 2 for x in xs_v[:n])
        ss_res = sum((y - x) ** 2 for x, y in zip(xs_v[:n], ys_v[:n]))
        r2 = (1.0 - ss_res / ss_tot) if ss_tot > 1e-18 else 1.0
        return {
            "n": float(n),
            "mae": round(mae, 6),
            "rmse": round(rmse, 6),
            "p90": round(p90, 6),
            "r2": round(r2, 6),
        }

    # tpl_neb_barrier / tpl_parity_scatter / tpl_dft_* / tpl_mlip_* / tpl_md_rdf
    series_list = []
    all_xy: List[float] = []
    all_x: List[float] = []
    all_y: List[float] = []
    parity_metrics: Dict[str, Dict[str, float]] = {}
    mlip_only_tpl = template_name in ("tpl_parity_scatter", "tpl_mlip_learning_curve", "tpl_mlip_error_cdf")
    pal_offset = 1 if (mlip_only_tpl and len(pal) > 1 and str(pal[0]).lower() in ("#1a1a1a", "#111111", "#000000", "#222222")) else 0
    for si, ci in enumerate(y_indices):
        xs, ys = [], []
        for r, xv in zip(rows, x_vals_all):
            if xv is None:
                continue
            yv = _to_float(r[ci]) if ci < len(r) else None
            if yv is not None:
                xs.append(xv); ys.append(yv)
                all_xy.extend([xv, yv])
                all_x.append(xv)
                all_y.append(yv)
        if xs:
            sname = _sanitize_series_name(headers[ci])
            entry: Dict[str, Any] = {
                "name": sname,
                "x": xs,
                "y": ys,
                "color": pal[(si + pal_offset) % len(pal)],
                "marker_style": "none" if template_name in ("tpl_dft_dos", "tpl_dft_defect_formation", "tpl_mlip_error_cdf") else markers[si % len(markers)],
            }
            if template_name in ("tpl_neb_barrier", "tpl_dft_dos", "tpl_dft_defect_formation", "tpl_mlip_learning_curve", "tpl_mlip_error_cdf", "tpl_md_rdf"):
                entry["line_style"] = lines[si % len(lines)]
            if template_name == "tpl_neb_barrier" and re.search(r"\b(dft|ref|truth|bench)\b", sname, re.I):
                # Semantic DFT/Reference anchor in NEB profiles: charcoal ink + distinct open-circle or diamond marker
                entry["color"] = "#1A1A1A"
                entry["marker_style"] = "diamond_solid" if len(xs) <= 4 else "circle_open"
                entry["line_style"] = "none" if (len(xs) <= 4 and len(rows) >= 5) else "dash"
            if template_name == "tpl_parity_scatter":
                m = _compute_parity_metrics(xs, ys)
                if m:
                    parity_metrics[sname] = m
            series_list.append(entry)

    if series_list:
        y_lbl, y_unit = _split_label_unit(headers[y_indices[0]])
        y_unit = y_unit.replace("meV/A", "meV/Å").replace("eV/A", "eV/Å")
        if template_name in ("tpl_parity_scatter", "tpl_dft_dos", "tpl_dft_defect_formation", "tpl_mlip_learning_curve", "tpl_mlip_error_cdf", "tpl_md_rdf"):
            default_multi_ylabel = {
                "tpl_parity_scatter": "MLIP Rel. Energy",
                "tpl_mlip_learning_curve": "Force RMSE",
                "tpl_mlip_error_cdf": "Cumulative Fraction",
                "tpl_dft_defect_formation": "Formation Energy",
                "tpl_md_rdf": "g(r)",
            }
            eff_y_lbl = y_lbl if len(y_indices) == 1 else default_multi_ylabel.get(template_name, panel.get("y1_axis", {}).get("label") or y_lbl)
            panel["y1_axis"] = {"label": eff_y_lbl or y_lbl, "unit": y_unit}
            if template_name == "tpl_mlip_learning_curve":
                if all_x and min(all_x) > 0 and (max(all_x) / min(all_x)) >= 8.0:
                    panel["x_axis"]["scale"] = "log10"
                    panel["x_axis"]["limits"] = [round(min(all_x) * 0.75, 4), round(max(all_x) * 1.25, 4)]
                else:
                    panel["x_axis"].pop("scale", None)
                if all_y and min(all_y) > 0 and (max(all_y) / min(all_y)) >= 8.0:
                    panel["y1_axis"]["scale"] = "log10"
                else:
                    panel["y1_axis"].pop("scale", None)
                    if all_y:
                        y_span = max(all_y) - min(all_y)
                        panel["y1_axis"]["limits"] = [round(max(0.0, min(all_y) - max(y_span * 0.12, 5.0)), 2), round(max(all_y) + max(y_span * 0.12, 5.0), 2)]
        elif y_unit and template_name == "tpl_neb_barrier":
            panel["y1_axis"]["unit"] = y_unit

        if template_name == "tpl_parity_scatter":
            lo, hi = (min(all_xy), max(all_xy)) if all_xy else (0.0, 1.0)
            pad = (hi - lo) * 0.08 if hi > lo else 0.1
            lo_p, hi_p = round(lo - pad, 4), round(hi + pad, 4)
            panel["x_axis"]["limits"] = [lo_p, hi_p]
            panel["y1_axis"]["limits"] = [lo_p, hi_p]
            panel["layers"][0]["series"][0]["x"] = [lo_p, hi_p]
            panel["layers"][0]["series"][0]["y"] = [lo_p, hi_p]
            panel["layers"][0]["series"][0]["color"] = "#666666"
            panel["layers"][1]["series"] = series_list
            if parity_metrics:
                panel["metrics_summary"] = parity_metrics
        elif template_name == "tpl_dft_dos":
            x_lo, x_hi = (min(all_x), max(all_x)) if all_x else (-6.0, 6.0)
            y_lo, y_hi = (min(all_y), max(all_y)) if all_y else (-20.0, 20.0)
            y_pad = max(abs(y_lo), abs(y_hi)) * 0.08 or 1.0
            if y_lo >= 0.0:
                ef_lo = 0.0
                ef_hi = round(y_hi + y_pad, 4)
                panel["y1_axis"]["limits"] = [0.0, round(y_hi * 1.16, 2)]
            else:
                ef_lo = round(min(y_lo - y_pad, 0.0), 4)
                ef_hi = round(max(y_hi + y_pad, 0.0), 4)
            panel["x_axis"]["limits"] = [round(x_lo, 2), round(x_hi, 2)]
            panel["layers"][0]["series"][0]["y"] = [ef_lo, ef_hi]
            panel["layers"][0]["series"][1]["x"] = [round(x_lo, 4), round(x_hi, 4)]
            panel["layers"][1]["series"] = series_list
        elif template_name == "tpl_mlip_error_cdf":
            x_lo, x_hi = (min(all_x), max(all_x)) if all_x else (0.0, 100.0)
            panel["x_axis"]["limits"] = [0.0, round(x_hi * 1.05, 2)]
            panel["y1_axis"]["limits"] = [0.0, 105.0]
            panel["layers"][0]["series"][0]["x"] = [0.0, round(x_hi * 1.05, 2)]
            panel["layers"][1]["series"] = series_list
        elif template_name == "tpl_md_rdf":
            x_lo, x_hi = (min(all_x), max(all_x)) if all_x else (1.5, 6.0)
            panel["layers"][0]["series"][0]["x"] = [round(x_lo, 4), round(x_hi, 4)]
            panel["layers"][1]["series"] = series_list
            if len(panel["layers"]) > 2:
                panel["layers"] = panel["layers"][:2]
        else:
            has_true_sparse_neb_ref = (
                template_name == "tpl_neb_barrier"
                and len(panel.get("layers") or []) >= 2
                and len(rows) >= 6
                and any(
                    bool(re.search(r"\b(dft|ref|truth|bench)\b", str(s_chk.get("name") or ""), re.I))
                    and len(s_chk.get("x") or []) <= len(rows) - 2
                    for s_chk in series_list
                )
            )
            if has_true_sparse_neb_ref:
                # Preserve 2-layer NEB architecture: Layer 0 smooth PCHIP MEP curves + Layer 1 discrete nodes & hollow-circle DFT references
                mep_series: List[Dict[str, Any]] = []
                scatter_series: List[Dict[str, Any]] = []
                is_ppt_neb = str(cfg.get("journal_spec") or "").startswith("presentation")
                mk_node = 8.5 if is_ppt_neb else 4.8
                mk_ref = 11.0 if is_ppt_neb else 6.4
                for s_it in series_list:
                    sx = list(s_it.get("x") or [])
                    sy = list(s_it.get("y") or [])
                    is_ref_s = bool(re.search(r"\b(dft|ref|truth|bench)\b", str(s_it.get("name") or ""), re.I))
                    is_sparse_ref = is_ref_s and len(sx) <= len(rows) - 2
                    if is_sparse_ref:
                        scatter_series.append({
                            "name": s_it["name"],
                            "x": sx,
                            "y": sy,
                            "color": "#1A1A1A",
                            "marker_style": "circle_open",
                            "line_style": "none",
                            "marker_size_pt": mk_ref,
                        })
                    else:
                        if 5 <= len(sx) <= 25:
                            dense_x, dense_y = _pchip_interpolate(sx, sy, n_dense=73)
                        else:
                            dense_x, dense_y = sx, sy
                        c_use = "#1A1A1A" if is_ref_s else s_it["color"]
                        mep_it = dict(s_it)
                        mep_it["x"] = dense_x
                        mep_it["y"] = dense_y
                        mep_it["color"] = c_use
                        mep_it["marker_style"] = "none"
                        mep_series.append(mep_it)
                        scatter_series.append({
                            "name": f"{s_it['name']} nodes",
                            "x": sx,
                            "y": sy,
                            "color": c_use,
                            "marker_style": "circle_open" if is_ref_s else (s_it.get("marker_style") or "circle_solid"),
                            "line_style": "none",
                            "marker_size_pt": mk_node,
                            "meta": {"skip_legend": True},
                        })
                if mep_series:
                    panel["layers"][0]["series"] = mep_series
                    panel["layers"][1]["mark"] = "scatter"
                    panel["layers"][1]["series"] = scatter_series
                    panel["layers"] = panel["layers"][:2]
                else:
                    panel["layers"][0]["series"] = series_list
                    panel["layers"] = [panel["layers"][0]]
            else:
                panel["layers"][0]["series"] = series_list
                if len(panel["layers"]) > 1:
                    panel["layers"] = [panel["layers"][0]]
            if all_y and isinstance(panel.get("y1_axis"), dict):
                y_lo, y_hi = min(all_y), max(all_y)
                y_span = max(y_hi - y_lo, 1e-3)
                # Smart empty-corner legend placement: flip upper_left <-> upper_right if data peaks in the legend corner
                cur_leg = str(panel.get("legend_style") or "")
                if all_x and len(all_x) >= 3 and cur_leg in ("interior_upper_right", "interior_upper_left"):
                    x_mid = 0.5 * (min(all_x) + max(all_x))
                    left_ys = [yv for s_it in series_list for xv, yv in zip(s_it.get("x") or [], s_it.get("y") or []) if xv <= x_mid]
                    right_ys = [yv for s_it in series_list for xv, yv in zip(s_it.get("x") or [], s_it.get("y") or []) if xv >= x_mid]
                    if left_ys and right_ys:
                        l_peak, r_peak = max(left_ys), max(right_ys)
                        if cur_leg == "interior_upper_right" and (r_peak - l_peak) > 0.16 * y_span:
                            panel["legend_style"] = "interior_upper_left"
                        elif cur_leg == "interior_upper_left" and (l_peak - r_peak) > 0.16 * y_span:
                            panel["legend_style"] = "interior_upper_right"
                has_upper_leg = bool(cfg.get("show_legend", True)) and ("upper" in str(panel.get("legend_style") or "") or "top" in str(panel.get("legend_style") or ""))
                is_central_peak = False
                if all_x and max(all_x) > min(all_x):
                    x_lo_a, x_hi_a = min(all_x), max(all_x)
                    peak_xs = [xv for s_it in series_list for xv, yv in zip(s_it.get("x") or [], s_it.get("y") or []) if yv >= (y_hi - 0.05 * y_span)]
                    if peak_xs:
                        pk_norm = (sum(peak_xs) / len(peak_xs) - x_lo_a) / (x_hi_a - x_lo_a)
                        is_central_peak = 0.25 <= pk_norm <= 0.75
                top_pad = 0.42 if (has_upper_leg and is_central_peak) else (0.26 if has_upper_leg else 0.15)
                bot_lim = 0.0 if (y_lo == 0.0 and template_name not in ("tpl_neb_barrier", "tpl_dft_defect_formation")) else round(y_lo - 0.07 * y_span, 4)
                panel["y1_axis"]["limits"] = [bot_lim, round(y_hi + top_pad * y_span, 4)]
    return cfg
TEMPLATE_CATALOG: Dict[str, Dict[str, str]] = {
    "tpl_neb_barrier": {
        "name": "NEB Migration Barrier (Line + Scatter)",
        "mark": "line_scatter",
        "use_case": "Reaction / migration energy profiles comparing DFT vs MLIPs (DPA-3, MACE).",
    },
    "tpl_parity_scatter": {
        "name": "DFT vs MLIP Parity Scatter + y=x Diagonal",
        "mark": "scatter + line_scatter",
        "use_case": "Predicted vs reference energy/force parity plot with diagonal reference line.",
    },
    "tpl_grouped_bar": {
        "name": "Grouped Bar Comparison",
        "mark": "bar_grouped_gradient",
        "use_case": "Multi-model or multi-pathway metric comparison (barriers, RMSE, MAE).",
    },
    "tpl_dual_y": {
        "name": "Dual-Y Evolution Curve",
        "mark": "line_scatter (y1 + y2)",
        "use_case": "Two coupled observables vs temperature/time (e.g., Force RMSE + Diffusivity).",
    },
    "tpl_heatmap": {
        "name": "2D Matrix Heatmap (Diverging)",
        "mark": "matrix_heatmap",
        "use_case": "Signed error or 2D parameter grid with value labels and zero-centered diverging colorbar.",
    },
    "tpl_line_band": {
        "name": "Line with Uncertainty Band",
        "mark": "line_band",
        "use_case": "Mean curve with +/- std shaded uncertainty band (MD/KMC ensemble trajectories).",
    },
    "tpl_box_jitter": {
        "name": "Box + Jitter Distribution",
        "mark": "stat_box_jitter",
        "use_case": "Error or property distribution across models/conditions with individual data points.",
    },
    "tpl_device_dual_y": {
        "name": "IEEE TED / Nature Electronics Dual-Y Transfer & Calibration",
        "mark": "line + scatter(circle_open) on dual color-bound Y1/Y2",
        "use_case": "Semiconductor transfer (I_DS-V_GS log+linear) or coupled DFT/NEGF vs MLIP/TCAD model calibration with open-circle reference points and smooth solid model curves.",
    },
    "tpl_family_sweep": {
        "name": "Sequential Parameter-Sweep Output Family",
        "mark": "line + scatter(circle_open) sequential gradient",
        "use_case": "Multi-curve output characteristics (I_DS-V_DS) or bias/temperature/field sweep families with smooth cream-yellow to emerald gradient.",
    },
    "tpl_calib_multi": {
        "name": "Multi-Group Calibration (Solid Model + Open-Circle Reference + Subtle Grid)",
        "mark": "line + scatter(circle_open) paired by condition",
        "use_case": "3-condition model vs reference calibration (e.g., DFT vs MLIP or TCAD vs NEGF) with matching open circles, smooth curves, and clean dashed grid.",
    },
    "tpl_energy_pathway": {
        "name": "Nature Materials Stepped Energy Pathway Diagram",
        "mark": "free_energy_diagram (energy_step)",
        "use_case": "Stepped reaction or vacancy migration energy profile (IS -> TS1 -> Int -> TS2 -> FS) comparing charge states or catalysts.",
    },
    "tpl_violin_dist": {
        "name": "Nature / Science Violin + Inner Box Distribution",
        "mark": "stat_violin_raincloud (violin_box)",
        "use_case": "Full distribution comparison across MLIP models or experimental groups with kernel density violin and inner quartiles.",
    },
    "tpl_nature_hero_band": {
        "name": "Nature Hero Focus Curve + Shaded Uncertainty Band (Open L-Frame)",
        "mark": "line_band (vermilion hero vs muted slate baselines)",
        "use_case": "Signature Nature editorial style highlighting one hero model/condition in vermilion with shaded SD band against restrained charcoal/slate baselines.",
    },
    "tpl_arrhenius_fit": {
        "name": "Science / Nature Materials Arrhenius Log-Diffusion Fit",
        "mark": "line_scatter + scatter(circle_open) on log10 Y",
        "use_case": "Arrhenius diffusivity or conductivity vs 1000/T with open-circle MD/KMC/experiment data and sleek solid Arrhenius fit lines.",
    },
    "tpl_dumbbell_delta": {
        "name": "pymatviz / ggsci Paired Before-After Dumbbell Comparison",
        "mark": "dumbbell_slope_plot (dumbbell with delta labels)",
        "use_case": "Before-vs-after model upgrade or ablation error reduction across material splits (e.g. Short-range MLIP -> DPA-3 + LES).",
    },
    "tpl_forest_ci": {
        "name": "ggsci / NEJM Multi-Model 95% CI Forest Benchmark",
        "mark": "forest_ablation_plot (horizontal point + CI + null reference line)",
        "use_case": "Multi-model or ablation barrier/property bias with 95% confidence intervals against a zero-error DFT reference line.",
    },
    "tpl_ridge_spectra": {
        "name": "Fabio Crameri / pymatviz Stacked Ridgeline Density & Spectra",
        "mark": "ridge_joyplot (overlapping sequential ridgelines)",
        "use_case": "Stacked temperature- or composition-dependent DOS, XRD, or energy-distribution curves with perceptually uniform Crameri Batlow gradient.",
    },
    "tpl_multipanel_1x2": {
        "name": "Native 1x2 Publication Main Figure ((a) + (b))",
        "mark": "chart_grammar 1x2 multi-panel with native (a)/(b) tags",
        "use_case": "Two-panel side-by-side main figure in a single editable Origin GraphPage (e.g., NEB barrier + force/stress benchmark).",
    },
    "tpl_multipanel_2x2": {
        "name": "Native 2x2 Publication Main Figure ((a)(b)(c)(d))",
        "mark": "chart_grammar 2x2 multi-panel with native (a)-(d) tags",
        "use_case": "Four-panel main figure in a single editable Origin GraphPage combining NEB, parity, thermal evolution, and diffusivity.",
    },
    "tpl_dft_band": {
        "name": "Electronic Band Structure (High-Symmetry k-Ticks + Defect State)",
        "mark": "line_scatter",
        "use_case": r"DFT electronic band structure with custom k-point ticks (\g(G), X, S, Y, Z), vertical symmetry guides, and highlighted mid-gap defect state.",
    },
    "tpl_dft_pdos_vertical": {
        "name": "Vertical PDOS (Coupled Right Panel for Band+PDOS)",
        "mark": "line_scatter (filled TDOS + foreground PDOS)",
        "use_case": "Energy-on-Y PDOS panel with light-grey filled TDOS, high-contrast orbital PDOS, hidden duplicate Y axis, and in-gap focused X range.",
    },
    "tpl_dft_dos": {
        "name": "DFT Spin-Polarized Electronic DOS / PDOS (VASP)",
        "mark": "line_scatter + E_F=0 dashed reference",
        "use_case": "Spin-up/spin-down total and projected DOS (O 2p, Hf 5d, defect states) with Fermi-level reference line.",
    },
    "tpl_dft_defect_formation": {
        "name": "DFT Charged Defect Formation Energy vs Fermi Level",
        "mark": "line_scatter (piecewise charge states + envelope)",
        "use_case": "Charged oxygen vacancy formation energy E_f(Vo^q) vs E_F - E_VBM across q=+2, +1, 0 charge states.",
    },
    "tpl_mlip_learning_curve": {
        "name": "MLIP Active Learning / Training Convergence (Log-Log)",
        "mark": "line_scatter (log10 X & log10 Y)",
        "use_case": "Force RMSE or Energy MAE scaling vs training configurations or AL rounds (DPA-3+LES, MACE+QEq-SPD, NEP4).",
    },
    "tpl_mlip_error_cdf": {
        "name": "MLIP Cumulative Error Distribution (CDF + P90 Reference)",
        "mark": "line_scatter + P90 horizontal dashed threshold",
        "use_case": "Tail-error CDF comparison across MLIP models with explicit 90% (P90) reference line.",
    },
    "tpl_md_rdf": {
        "name": "AIMD vs MLMD Radial Distribution Function g(r)",
        "mark": "line_scatter (MLMD) + open-circle scatter (AIMD) + g=1 line",
        "use_case": "LAMMPS MLMD vs VASP AIMD structural pair-correlation g(r) validation for Hf-O / O-O / Hf-Hf pairs.",
    },
    "tpl_band_structure_pdos": {
        "name": "Native Electronic Band Structure + Coupled PDOS (Upstream v9.7.4)",
        "mark": "band_structure (non-uniform k-path ticks + VBM/CBM E_g + 1x2 shared-Y filled PDOS)",
        "use_case": "Single-config native OriginPro 1x2 electronic dispersion along high-symmetry k-path (Γ-X-M-Γ) with coupled orbital-resolved PDOS.",
    },
}

def _export_block(target: str) -> Dict[str, Any]:
    if target == "ppt":
        return {
            "formats": ["png"],
            "dpi": 300,
            "compression": "lzw",
            "crop": "tight_in_page",
            "build_opju": True,
        }
    return {
        "formats": ["pdf", "tif"],
        "dpi": 600,
        "compression": "lzw",
        "crop": "page",
        "build_opju": True,
    }


def _journal_spec(target: str) -> str:
    return "presentation_4_3" if target == "ppt" else "nature_single_89mm"


def _build_template_config_raw(
    template_name: str,
    *,
    target: str = "journal",
    title: Optional[str] = None,
    colors: Optional[List[str]] = None,
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
    style_overrides: Optional[Dict[str, Any]] = None,
    subtle_grid: Optional[bool] = None,
    output_dir: Optional[str] = None,
    data_path: Optional[Path] = None,
    sheet: Optional[str] = None,
    x_col: Optional[str] = None,
    y_cols: Optional[List[str]] = None,
    color_lock: Any = False,
) -> Dict[str, Any]:
    if template_name not in TEMPLATE_CATALOG:
        raise KeyError(template_name)

    t_meta = resolve_theme_meta(
        theme_name=theme_name,
        style_preset=style_preset,
        palette_name=palette_name,
    )
    pal = list(colors) if colors else list(t_meta["colors"])
    eff_pal_name = palette_name or t_meta["palette"]
    cfg = _build_skeleton_config(
        template_name,
        target=target,
        title=title,
        pal=pal,
        palette_name=eff_pal_name,
        output_dir=output_dir,
    )
    if str(cfg.get("mode") or "") != "band_structure":
        cfg["theme"] = t_meta["theme"]
    cfg["style_preset"] = t_meta["style_preset"]
    merged_overrides: Dict[str, Any] = {}
    if isinstance(cfg.get("style_overrides"), dict):
        merged_overrides = _deep_merge_dict(merged_overrides, cfg["style_overrides"])
    if t_meta.get("refined_profile"):
        merged_overrides = _deep_merge_dict(
            merged_overrides,
            _refined_profile_overrides(str(t_meta["refined_profile"]), target),
        )
    if isinstance(t_meta.get("style_overrides"), dict):
        merged_overrides = _deep_merge_dict(merged_overrides, t_meta["style_overrides"])
    if isinstance(style_overrides, dict):
        merged_overrides = _deep_merge_dict(merged_overrides, style_overrides)
    if target == "ppt" and "typography" not in merged_overrides:
        merged_overrides = _deep_merge_dict(_refined_profile_overrides("nature_open_l", "ppt"), merged_overrides)
    if merged_overrides:
        cfg["style_overrides"] = merged_overrides
    if subtle_grid is True or (subtle_grid is None and t_meta.get("subtle_grid")):
        cfg["subtle_grid"] = True
    if t_meta.get("soft_ink"):
        cfg["soft_ink"] = True
    if t_meta.get("style_architecture"):
        cfg["style_architecture"] = t_meta["style_architecture"]
    if data_path is not None:
        headers, rows = load_table_from_file(data_path, sheet=sheet)
        cfg = _apply_real_data(cfg, template_name, headers, rows, pal, x_col=x_col, y_cols=y_cols)
    if color_lock:
        cfg = apply_entity_color_lock(cfg, color_lock)
    # Normalize legacy axis step aliases ('tick_step' / 'step') to upstream chart_grammar 'major_step'
    for _pnl in (cfg.get("panels") or []):
        if isinstance(_pnl, dict):
            for _ak in ("x_axis", "y1_axis", "y2_axis"):
                _ax = _pnl.get(_ak)
                if isinstance(_ax, dict):
                    for _alias in ("tick_step", "step"):
                        if _alias in _ax and "major_step" not in _ax:
                            _ax["major_step"] = _ax.pop(_alias)
                        elif _alias in _ax:
                            _ax.pop(_alias, None)
    return cfg


def _build_skeleton_config(
    template_name: str,
    *,
    target: str,
    title: Optional[str],
    pal: List[str],
    palette_name: str = "academic_restrained",
    output_dir: Optional[str],
) -> Dict[str, Any]:
    c0, c1, c2 = pal[0], pal[1 % len(pal)], pal[2 % len(pal)]
    jspec = _journal_spec(target)
    exp = _export_block(target)
    out_dir = output_dir or f"./out_{template_name}"

    if template_name == "tpl_neb_barrier":
        import math
        t = title or "HfO2 NEB Migration Barrier"
        lw_m = 3.5 if target == "ppt" else 1.9
        mk_s = 10.5 if target == "ppt" else 6.0
        # Smooth physical asymmetric NEB barrier profile (65 spline-grade curve points + 9 discrete DFT image markers)
        xs_dense = [round(i / 64.0, 4) for i in range(65)]
        def _neb_curve(x: float, peak: float, end_e: float, shift: float = 0.0) -> float:
            bump = peak * (math.sin(math.pi * x) ** 2.2) * math.exp(-1.2 * ((x - 0.50 - shift) ** 2))
            tilt = end_e * (0.5 * (1.0 - math.cos(math.pi * x)))
            return round(bump + tilt, 4)
        xs_dft = [round(i / 8.0, 4) for i in range(9)]
        ys_dft = [_neb_curve(x, 1.12, 0.14, 0.0) for x in xs_dft]
        ys_dpa3 = [_neb_curve(x, 1.09, 0.13, -0.01) for x in xs_dense]
        ys_mace = [_neb_curve(x, 1.21, 0.16, 0.015) for x in xs_dense]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_neb",
                    "title": t,
                    "x_axis": {"label": "Reaction coordinate", "unit": "norm.", "limits": [-0.03, 1.03]},
                    "y1_axis": {"label": "Relative energy", "unit": "eV", "limits": [-0.06, 1.62]},
                    "legend_style": "interior_upper_right",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "DPA-3", "x": xs_dense, "y": ys_dpa3, "color": c1, "marker_style": "none", "line_style": "solid", "line_width_pt": lw_m},
                                {"name": "MACE", "x": xs_dense, "y": ys_mace, "color": c2, "marker_style": "none", "line_style": "dash", "line_width_pt": lw_m},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "series": [
                                {"name": "DFT", "x": xs_dft, "y": ys_dft, "color": c0, "marker_style": "circle_open", "line_style": "none", "marker_size_pt": mk_s},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_parity_scatter":
        t = title or "DFT vs DPA-3 Energy Parity"
        lw_ref = 2.2 if target == "ppt" else 1.2
        mk_p = 10.5 if target == "ppt" else 5.2
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "canvas_aspect": "square_1x1",
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_parity",
                    "title": t,
                    "x_axis": {"label": "DFT energy", "unit": "eV/atom", "limits": [-9.66, -8.94]},
                    "y1_axis": {"label": "MLIP energy", "unit": "eV/atom", "limits": [-9.66, -8.94]},
                    "legend_style": "interior_upper_left",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "Ideal y=x", "x": [-9.62, -8.98], "y": [-9.62, -8.98], "color": "#222222", "line_style": "dash", "line_width_pt": lw_ref, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "series": [
                                {"name": "H07", "x": [-9.55, -9.46, -9.38, -9.29, -9.18, -9.08], "y": [-9.54, -9.47, -9.37, -9.28, -9.19, -9.07], "color": c1, "marker_style": "circle_solid", "marker_size_pt": mk_p},
                                {"name": "H10", "x": [-9.52, -9.42, -9.33, -9.24, -9.14, -9.05], "y": [-9.50, -9.43, -9.31, -9.25, -9.12, -9.06], "color": c2, "marker_style": "square_solid", "marker_size_pt": mk_p},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_grouped_bar":
        t = title or "MLIP Force RMSE Comparison"
        bc1 = pal[1 % len(pal)] if len(pal) > 1 else c0
        bc2 = pal[2 % len(pal)] if len(pal) > 2 else c1
        bc3 = pal[3 % len(pal)] if len(pal) > 3 else c2
        bc4 = pal[4 % len(pal)] if len(pal) > 4 else bc1
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": False,
            "panels": [
                {
                    "panel_id": "panel_bar_dot",
                    "title": t,
                    "x_axis": {"label": "Potential model", "unit": "", "axis_kind": "categorical", "categories": ["DPA-3+LES", "MACE", "NEP4", "CHGNet"]},
                    "y1_axis": {"label": "Force RMSE (mean ± SD)", "unit": "meV/Å", "limits": [0.0, 52.0]},
                    "layers": [
                        {
                            "mark": "bar_dot_error",
                            "categories": ["DPA-3+LES", "MACE", "NEP4", "CHGNet"],
                            "series": [
                                {"name": "DPA-3+LES", "y": [15.1, 16.4, 17.8, 16.0, 18.2, 15.8], "color": bc1},
                                {"name": "MACE", "y": [20.5, 22.1, 24.0, 21.8, 23.4, 22.9], "color": bc2},
                                {"name": "NEP4", "y": [28.4, 30.2, 32.5, 29.8, 31.6, 33.1], "color": bc3},
                                {"name": "CHGNet", "y": [36.2, 39.0, 41.5, 38.4, 42.1, 40.0], "color": bc4},
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }
    if template_name == "tpl_dual_y":
        t = title or "MD Force Error and Diffusivity"
        pal_off = 1 if (len(pal) > 2 and str(pal[0]).lower() in ("#000000", "#111111", "#1a1a1a", "#222222")) else 0
        dy_c1 = pal[pal_off % len(pal)]
        dy_c2 = pal[(pal_off + 2) % len(pal)] if len(pal) > (pal_off + 2) else pal[(pal_off + 1) % len(pal)]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_dualy",
                    "title": t,
                    "x_axis": {"label": "Temperature", "unit": "K", "limits": [450, 1950], "major_step": 300},
                    "y1_axis": {"label": "Force RMSE", "unit": "meV/Å", "color": dy_c1, "limits": [12, 58]},
                    "y2_axis": {"label": "log10(D)", "unit": "cm^2/s", "color": dy_c2, "limits": [-12.3, -4.4], "origin_rich_label": "log\\-(10)(\\i(D)) (cm\\+(2)/s)"},
                    "legend_style": "interior_upper_left",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "y_axis": "y1",
                            "series": [
                                {"name": "Force RMSE", "x": [600, 900, 1200, 1500, 1800], "y": [19.5, 24.8, 31.2, 39.4, 48.1], "color": dy_c1, "marker_style": "circle_solid", "line_style": "solid"},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "y_axis": "y2",
                            "series": [
                                {"name": "Diffusivity", "x": [600, 900, 1200, 1500, 1800], "y": [-11.4, -9.2, -7.8, -6.7, -5.9], "color": dy_c2, "marker_style": "square_solid", "line_style": "dash"},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_heatmap":
        t = title or "HfO2 Signed Barrier Error Matrix"
        return {
            "mode": "matrix_heatmap",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "x_label": "Charge state",
            "y_label": "Vacancy configuration",
            "z_label": "Error (eV)",
            "color_scheme": "diverging_blue_white_red",
            "center_zero": True,
            "z_limits": [-0.25, 0.25],
            "show_value_labels": True,
            "value_format": ".2f",
            "series": [
                {
                    "name": "Signed barrier error (ML - DFT)",
                    "matrix_x": ["q = 0", "q = +1", "q = +2"],
                    "matrix_y": ["Isolated", "Adjacent", "Separated"],
                    "matrix_z": [
                        [-0.14, 0.05, 0.19],
                        [0.11, -0.07, 0.04],
                        [0.21, -0.16, -0.03],
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_line_band":
        t = title or "KMC Ensemble Migration Curve"
        lw_b = 3.3 if target == "ppt" else 1.8
        bc1 = pal[1 % len(pal)] if len(pal) > 1 else c0
        bc2 = pal[2 % len(pal)] if len(pal) > 2 else c1
        bc3 = pal[3 % len(pal)] if len(pal) > 3 else c2
        ts = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_band",
                    "title": t,
                    "x_axis": {"label": "Simulation time", "unit": "ns", "limits": [0.0, 10.2]},
                    "y1_axis": {"label": "MSD", "unit": "Å^2", "limits": [0.0, 10.8], "origin_rich_label": "MSD (Å\\+(2))"},
                    "legend_style": "interior_upper_left",
                    "layers": [
                        {
                            "mark": "line_band",
                            "series": [
                                {
                                    "name": "DPA-3 (Vo0)",
                                    "x": ts,
                                    "y": [0.0, 0.72, 1.50, 2.35, 3.22, 4.18, 5.15, 6.18, 7.20, 8.25, 9.30],
                                    "y_err": [0.0, 0.14, 0.24, 0.34, 0.42, 0.50, 0.58, 0.65, 0.72, 0.78, 0.85],
                                    "color": bc1,
                                    "line_width_pt": lw_b,
                                },
                                {
                                    "name": "MACE (Vo0)",
                                    "x": ts,
                                    "y": [0.0, 0.52, 1.08, 1.66, 2.28, 2.94, 3.60, 4.30, 5.02, 5.75, 6.50],
                                    "y_err": [0.0, 0.12, 0.20, 0.28, 0.34, 0.40, 0.46, 0.52, 0.58, 0.62, 0.68],
                                    "color": bc2,
                                    "line_width_pt": lw_b,
                                },
                                {
                                    "name": "NEP4 (Vo2+)",
                                    "x": ts,
                                    "y": [0.0, 0.28, 0.58, 0.90, 1.24, 1.60, 1.98, 2.38, 2.78, 3.20, 3.64],
                                    "y_err": [0.0, 0.08, 0.14, 0.19, 0.24, 0.28, 0.32, 0.36, 0.40, 0.44, 0.48],
                                    "color": bc3,
                                    "line_width_pt": lw_b,
                                },
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_device_dual_y":
        t = title or "Semiconductor Dual-Y Transfer Calibration"
        is_nelec = ("nelec" in palette_name.lower() or "olive" in palette_name.lower())
        lw_m = 1.9 if target == "ppt" else 1.2
        mk_s = 4.8 if target == "ppt" else 3.2
        ov = _refined_device_style_overrides(target)
        vgs_line = [-0.50 + i * 0.05 for i in range(25)]  # -0.50 to 0.70 V
        ids_model = [
            round(min(6.6e-6, (1.1e-10 * (10.0 ** ((v + 0.50) * 7.8))) / (1.0 + 1.65e-5 * (10.0 ** ((v + 0.50) * 7.8)))), 12)
            for v in vgs_line
        ]
        ref_idx = list(range(0, len(vgs_line), 2))
        vgs_ref = [vgs_line[i] for i in ref_idx]
        ids_ref = [round(ids_model[i] * (0.94 + 0.09 * ((i % 3) / 2.0)), 12) for i in ref_idx]

        if is_nelec:
            c_left = pal[0]   # #749E2A olive
            c_right = pal[1 % len(pal)]  # #008B8B teal
            c_ref = pal[2 % len(pal)] if len(pal) > 2 else "#111111"
            ids_uA_model = [round(val * 3.0e6, 5) for val in ids_model]
            ids_uA_ref = [round(val * 3.0e6, 5) for val in ids_ref]
            return {
                "mode": "chart_grammar",
                "title": t,
                "output_dir": out_dir,
                "style_preset": "style_semiconductor",
                "style_overrides": ov,
                "journal_spec": jspec,
                "nrows": 1,
                "ncols": 1,
                "show_legend": True,
                "panels": [
                    {
                        "panel_id": "panel_nelec_dual",
                        "title": t,
                        "x_axis": {"label": "Vgs", "unit": "V", "limits": [-0.60, 0.75], "major_step": 0.3, "origin_rich_label": "\\b(\\i(V)\\-(gs) (V))"},
                        "y1_axis": {"label": "Ids (linear)", "unit": "uA", "scale": "linear", "limits": [-1.0, 26.0], "color": c_left, "origin_rich_label": "\\b(\\i(I)\\-(ds) (\\g(m)A))"},
                        "y2_axis": {"label": "Ids (log)", "unit": "uA", "scale": "log10", "limits": [1e-5, 3e2], "color": c_right, "origin_rich_label": "\\b(\\i(I)\\-(ds) (\\g(m)A))"},
                        "legend_style": "interior_lower_right",
                        "layers": [
                            {
                                "mark": "line_scatter",
                                "y_axis": "y1",
                                "series": [
                                    {"name": "Model lin", "x": vgs_line, "y": ids_uA_model, "color": c_left, "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                                ],
                            },
                            {
                                "mark": "scatter",
                                "y_axis": "y1",
                                "series": [
                                    {"name": "Exp.", "x": vgs_ref, "y": ids_uA_ref, "color": c_ref, "line_style": "none", "marker_style": "circle_open", "marker_size_pt": mk_s},
                                ],
                            },
                            {
                                "mark": "line_scatter",
                                "y_axis": "y2",
                                "series": [
                                    {"name": "Model log", "x": vgs_line, "y": ids_uA_model, "color": c_right, "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                                ],
                            },
                            {
                                "mark": "scatter",
                                "y_axis": "y2",
                                "series": [
                                    {"name": "Exp. log", "x": vgs_ref, "y": ids_uA_ref, "color": c_ref, "line_style": "none", "marker_style": "circle_open", "marker_size_pt": mk_s, "meta": {"skip_legend": True}},
                                ],
                            },
                        ],
                    }
                ],
                "export": exp,
            }

        c_left = pal[0]   # #B22234 crimson
        c_right = pal[1 % len(pal)]  # #5A21B5 violet
        c_ref_log = "#1E293B" if c_left.upper() not in ("#1E293B", "#000000", "#111111") else "#475569"
        c_ref_lin = "#475569" if c_ref_log == "#1E293B" else "#64748B"
        ids_lin_model = [round(val * 1.0e6, 5) for val in ids_model]
        ids_lin_ref = [round(val * 1.0e6, 5) for val in ids_ref]
        if ids_lin_model:
            ids_lin_model[0] = 0.0
        if ids_lin_ref:
            ids_lin_ref[0] = 0.0
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": ov,
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_ted_dual",
                    "title": t,
                    "x_axis": {"label": "Vgs", "unit": "V", "limits": [-0.65, 0.75], "major_step": 0.3, "origin_rich_label": "\\b(\\i(V)\\-(GS) (V))"},
                    "y1_axis": {"label": "Ids (log)", "unit": "A/um", "scale": "log10", "limits": [1e-11, 1e-4], "color": c_left, "origin_rich_label": "\\b(\\i(I)\\-(DS) (A/\\g(m)m) (log))"},
                    "y2_axis": {"label": "Ids (linear)", "unit": "uA/um", "scale": "linear", "limits": [-0.35, 8.6], "color": c_right, "origin_rich_label": "\\b(\\i(I)\\-(DS) (\\g(m)A/\\g(m)m) (linear))"},
                    "legend_style": "interior_upper_left",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "y_axis": "y1",
                            "series": [
                                {"name": "TCAD", "x": vgs_line, "y": ids_model, "color": c_left, "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "y_axis": "y1",
                            "series": [
                                {"name": "NEGF", "x": vgs_ref, "y": ids_ref, "color": c_ref_log, "line_style": "none", "marker_style": "circle_open", "marker_size_pt": mk_s},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "y_axis": "y2",
                            "series": [
                                {"name": "TCAD lin", "x": vgs_line, "y": ids_lin_model, "color": c_right, "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "y_axis": "y2",
                            "series": [
                                {"name": "NEGF lin", "x": vgs_ref, "y": ids_lin_ref, "color": c_ref_lin, "line_style": "none", "marker_style": "circle_open", "marker_size_pt": mk_s, "meta": {"skip_legend": True}},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_family_sweep":
        t = title or "Output Characteristics Family (Vgs Sweep)"
        lw_m = 3.0 if target == "ppt" else 1.6
        mk_s = 8.0 if target == "ppt" else 4.2
        ov = _refined_device_style_overrides(target)
        vds = [round(i * 0.05, 3) for i in range(17)]
        vds_ref = vds[::2]
        vgs_levels = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
        line_series = []
        ref_series = []
        for idx, vg in enumerate(vgs_levels):
            col = pal[idx % len(pal)]
            sat = (vg - 0.12) ** 1.45 * 42.0
            ys_m = [round(sat * (1.0 - (2.71828 ** (-v / (0.18 + 0.35 * vg)))), 3) for v in vds]
            ys_r = [round(ys_m[k] * (0.97 + 0.05 * ((k + idx) % 2)), 3) for k in range(0, len(vds), 2)]
            line_series.append({
                "name": f"{vg:.1f}V",
                "x": vds,
                "y": ys_m,
                "color": col,
                "line_style": "solid",
                "line_width_pt": lw_m,
                "marker_style": "none",
            })
            ref_series.append({
                "name": f"Ref {vg:.1f}V",
                "x": vds_ref,
                "y": ys_r,
                "color": col,
                "line_style": "none",
                "marker_style": "circle_open",
                "marker_size_pt": mk_s,
                "meta": {"skip_legend": True},
            })
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": ov,
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_family",
                    "title": t,
                    "x_axis": {"label": "Vds", "unit": "V", "origin_rich_label": "\\i(V)\\-(DS) (V)"},
                    "y1_axis": {"label": "Ids", "unit": "uA/um", "limits": [0.0, 28.0], "origin_rich_label": "\\i(I)\\-(DS) (\\g(m)A/\\g(m)m)"},
                    "legend_style": "interior_top",
                    "layers": [
                        {"mark": "line_scatter", "series": line_series},
                        {"mark": "scatter", "series": ref_series},
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_calib_multi":
        t = title or "Multi-Condition Calibration (Solid Model + Open Ref)"
        lw_m = 1.9 if target == "ppt" else 1.2
        mk_s = 4.8 if target == "ppt" else 3.2
        ov = _refined_device_style_overrides(target)
        xs = [round(i * 0.05, 3) for i in range(21)]
        xs_ref = xs[::2]
        groups = [
            ("Vo⁰", 1.18, 0.14, pal[0]),
            ("Vo⁺", 0.96, 0.08, pal[1 % len(pal)]),
            ("Vo²⁺", 0.78, 0.04, pal[2 % len(pal)]),
        ]
        line_series = []
        ref_series = []
        for gname, peak, end_val, col in groups:
            ys_m = [
                round(peak * (2.71828 ** (-((x - 0.48) ** 2) / 0.065)) + end_val * x, 4)
                for x in xs
            ]
            ys_r = [
                round(ys_m[k] + (0.025 if (k % 4 == 0) else -0.018), 4)
                for k in range(0, len(xs), 2)
            ]
            line_series.append({
                "name": f"{gname} MLIP",
                "x": xs,
                "y": ys_m,
                "color": col,
                "line_style": "solid",
                "line_width_pt": lw_m,
                "marker_style": "none",
            })
            ref_series.append({
                "name": f"{gname} DFT",
                "x": xs_ref,
                "y": ys_r,
                "color": col,
                "line_style": "none",
                "marker_style": "circle_open",
                "marker_size_pt": mk_s,
                "meta": {"skip_legend": True},
            })
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "subtle_grid": True,
            "style_overrides": ov,
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_calib",
                    "title": t,
                    "x_axis": {"label": "Reaction coordinate", "unit": "norm.", "limits": [-0.04, 1.04]},
                    "y1_axis": {"label": "Relative energy", "unit": "eV", "limits": [-0.08, 1.55]},
                    "legend_style": "interior_upper_right",
                    "layers": [
                        {"mark": "line_scatter", "series": line_series},
                        {"mark": "scatter", "series": ref_series},
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_energy_pathway":
        t = title or "HfO2 Oxygen Vacancy Migration Pathway"
        return {
            "mode": "free_energy_diagram",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "step_labels": ["IS", "TS1", "Int", "TS2", "FS"],
            "y_label": "Relative energy (eV)",
            "pathways": [
                {"name": "Vo⁰", "steps": [0.00, 1.18, 0.34, 1.09, 0.14], "color": pal[1 % len(pal)]},
                {"name": "Vo⁺", "steps": [0.00, 0.96, 0.21, 0.88, 0.08], "color": pal[2 % len(pal)]},
                {"name": "Vo²⁺", "steps": [0.00, 0.78, 0.12, 0.71, 0.04], "color": pal[3 % len(pal)]},
            ],
            "export": exp,
        }

    if template_name == "tpl_violin_dist":
        t = title or "MLIP Force Error Distribution"
        return {
            "mode": "stat_violin_raincloud",
            "subtype": "violin_box",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "show_stats": False,
            "x_label": "Potential model",
            "y_label": "Force error (meV/Å)",
            "groups": [
                {"name": "DPA-3", "values": [12.4, 14.1, 15.0, 15.8, 16.5, 17.2, 18.0, 19.3, 21.1, 16.0, 14.8, 17.5], "color": pal[1 % len(pal)]},
                {"name": "MACE", "values": [16.2, 18.4, 19.8, 20.9, 21.5, 22.8, 24.1, 25.6, 27.4, 21.0, 19.1, 23.2], "color": pal[2 % len(pal)]},
                {"name": "NEP4", "values": [21.5, 24.0, 25.8, 27.4, 28.9, 30.2, 32.1, 34.5, 36.8, 29.5, 26.2, 31.4], "color": pal[3 % len(pal)]},
                {"name": "CHGNet", "values": [28.0, 31.2, 33.5, 35.1, 37.8, 39.4, 41.9, 44.2, 47.0, 36.4, 34.0, 40.1], "color": pal[4 % len(pal)]},
            ],
            "export": exp,
        }

    if template_name == "tpl_nature_hero_band":
        t = title or "Hero Model Trajectory vs Baselines"
        xs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_hero_band",
                    "title": t,
                    "x_axis": {"label": "Annealing time", "unit": "ns"},
                    "y1_axis": {"label": "MSD (mean +- SD)", "unit": "nm^2", "origin_rich_label": "\\b(MSD (nm\\+(2)))"},
                    "legend_style": "interior_upper_left",
                    "layers": [
                        {
                            "mark": "line_band",
                            "series": [
                                {
                                    "name": "DPA-3 + LES",
                                    "x": xs,
                                    "y": [0.0, 0.9, 1.9, 3.0, 4.2, 5.4, 6.6, 8.9, 11.2],
                                    "y_err": [0.0, 0.14, 0.22, 0.30, 0.38, 0.44, 0.50, 0.62, 0.72],
                                    "color": pal[0],
                                },
                                {
                                    "name": "Short-range MLIP",
                                    "x": xs,
                                    "y": [0.0, 0.6, 1.2, 1.8, 2.5, 3.2, 3.9, 5.3, 6.6],
                                    "y_err": [0.0, 0.12, 0.18, 0.24, 0.30, 0.35, 0.40, 0.48, 0.56],
                                    "color": pal[1 % len(pal)],
                                },
                                {
                                    "name": "Classical FF",
                                    "x": xs,
                                    "y": [0.0, 0.35, 0.7, 1.05, 1.4, 1.75, 2.1, 2.8, 3.5],
                                    "y_err": [0.0, 0.08, 0.12, 0.16, 0.20, 0.24, 0.28, 0.34, 0.40],
                                    "color": pal[2 % len(pal)],
                                },
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_arrhenius_fit":
        t = title or "Arrhenius Oxygen Vacancy Diffusivity"
        lw_m = 3.2 if target == "ppt" else 1.7
        mk_s = 9.5 if target == "ppt" else 5.5
        inv_t = [0.60, 0.75, 0.90, 1.05, 1.20, 1.35, 1.50]  # 1000/T (K^-1)
        # D(T) = D0 * exp(-Ea / (kB * T)), kB = 8.6173e-5 eV/K
        def _arrh(d0: float, ea: float, x_inv_t: float) -> float:
            import math
            return float(f"{d0 * math.exp(-ea * x_inv_t / 0.086173):.4e}")

        specs = [
            ("Vo +2 (0.78 eV)", 2.8e-3, 0.78, pal[0]),
            ("Vo +1 (0.96 eV)", 3.5e-3, 0.96, pal[1 % len(pal)]),
            ("Vo 0 (1.18 eV)", 4.2e-3, 1.18, pal[2 % len(pal)]),
        ]
        line_series = []
        ref_series = []
        for idx, (lbl, d0, ea, col) in enumerate(specs):
            ys_fit = [_arrh(d0, ea, x) for x in inv_t]
            ys_md = [float(f"{y * (0.86 + 0.28 * (((k + idx) % 3) / 2.0)):.4e}") for k, y in enumerate(ys_fit)]
            line_series.append({
                "name": _sanitize_series_name(lbl),
                "x": inv_t,
                "y": ys_fit,
                "color": col,
                "line_style": "solid",
                "line_width_pt": lw_m,
                "marker_style": "none",
            })
            ref_series.append({
                "name": f"MD {_sanitize_series_name(lbl)}",
                "x": inv_t,
                "y": ys_md,
                "color": col,
                "line_style": "none",
                "marker_style": "circle_open",
                "marker_size_pt": mk_s,
                "meta": {"skip_legend": True},
            })
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": _refined_profile_overrides("science_crisp_box", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_arrhenius",
                    "title": t,
                    "x_axis": {"label": "1000/T", "unit": "K^-1", "origin_rich_label": "1000/\\i(T) (K\\+(-1))"},
                    "y1_axis": {"label": "Diffusivity", "unit": "cm^2/s", "scale": "log10", "origin_rich_label": "\\i(D) (cm\\+(2)/s)"},
                    "legend_style": "interior_lower_left",
                    "layers": [
                        {"mark": "line_scatter", "series": line_series},
                        {"mark": "scatter", "series": ref_series},
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_dumbbell_delta":
        t = title or "HfO2 MLIP Upgrade Error Reduction"
        return {
            "mode": "dumbbell_slope_plot",
            "variant": "dumbbell",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "x_label": "Force RMSE (meV/Å)",
            "categories": ["Bulk HfO₂", "Neutral Vo⁰", "Charged Vo⁺", "Charged Vo²⁺", "NEB TS"],
            "x_before": [24.8, 33.5, 41.2, 46.8, 52.4],
            "x_after": [14.2, 19.6, 22.4, 24.1, 28.9],
            "before_label": "Short-range MLIP",
            "after_label": "DPA-3 + LES",
            "before_color": pal[2 % len(pal)] if len(pal) > 2 else pal[0],
            "after_color": pal[1 % len(pal)],
            "show_delta": True,
            "delta_format": "{:+.1f}",
            "marker_size_pt": 12.5 if target == "ppt" else 6.5,
            "export": exp,
        }

    if template_name == "tpl_forest_ci":
        t = title or "HfO2 Migration Barrier Bias vs DFT (95% CI)"
        return {
            "mode": "forest_ablation_plot",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "x_label": "Barrier error ML − DFT (eV)",
            "y_label": "",
            "null_value": 0.0,
            "items": [
                {"name": "DPA-3 + LES", "estimate": -0.015, "ci_low": -0.048, "ci_high": 0.018, "color": pal[1 % len(pal)]},
                {"name": "MACE-MP + QEq", "estimate": 0.032, "ci_low": -0.014, "ci_high": 0.078, "color": pal[2 % len(pal)]},
                {"name": "DPA-3 Short-range", "estimate": 0.088, "ci_low": 0.035, "ci_high": 0.141, "color": pal[3 % len(pal)]},
                {"name": "NEP4 Baseline", "estimate": 0.135, "ci_low": 0.072, "ci_high": 0.198, "color": pal[3 % len(pal)]},
                {"name": "Classical FF", "estimate": -0.185, "ci_low": -0.258, "ci_high": -0.112, "color": pal[4 % len(pal)]},
            ],
            "export": exp,
        }

    if template_name == "tpl_ridge_spectra":
        import math
        t = title or "Temperature-Dependent Vibrational DOS"
        xs = [round(i * 0.25, 2) for i in range(65)]  # 0 to 16 THz
        temps = [
            ("300 K", 5.8, 0.95, 11.4, 1.05, pal[0]),
            ("600 K", 5.6, 1.10, 11.1, 1.20, pal[1 % len(pal)]),
            ("900 K", 5.3, 1.28, 10.7, 1.38, pal[2 % len(pal)]),
            ("1200 K", 5.0, 1.48, 10.3, 1.58, pal[3 % len(pal)]),
            ("1500 K", 4.7, 1.70, 9.9, 1.80, pal[4 % len(pal)]),
        ]
        curves = []
        for lbl, m1, s1, m2, s2, col in temps:
            ys = [
                round(
                    0.95 * math.exp(-0.5 * ((x - m1) / s1) ** 2)
                    + 0.62 * math.exp(-0.5 * ((x - m2) / s2) ** 2),
                    4,
                )
                for x in xs
            ]
            curves.append({"name": lbl, "x": xs, "y": ys, "color": col})
        return {
            "mode": "ridge_joyplot",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": _refined_profile_overrides("science_crisp_box", target),
            "journal_spec": jspec,
            "x_label": "Frequency (THz)",
            "overlap": 0.42,
            "fill_alpha": 0.78,
            "curves": curves,
            "export": exp,
        }

    if template_name == "tpl_multipanel_1x2":
        t = title or "HfO2 MLIP Migration & Benchmark Overview"
        mp_spec = "presentation_4_3" if target == "ppt" else "nature_double_183mm"
        lw_m = 1.85 if target == "ppt" else 1.1
        mk_s = 4.6 if target == "ppt" else 2.8
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": mp_spec,
            "nrows": 1,
            "ncols": 2,
            "panel_tags": "top_left",
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_a_neb",
                    "row": 0,
                    "col": 0,
                    "title": "H07 NEB Profile",
                    "x_axis": {"label": "Coord.", "unit": "Å"},
                    "y1_axis": {"label": "Rel. energy", "unit": "eV"},
                    "legend_style": "interior_top",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "DFT", "x": [0.0, 0.5367, 1.0733, 1.5889, 2.1035], "y": [0.0619, 0.7404, 1.1201, 0.7338, 0.0], "color": pal[0], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "circle_open", "marker_size_pt": mk_s},
                                {"name": "MLIP", "x": [0.0, 0.5367, 1.0733, 1.5889, 2.1035], "y": [0.0584, 0.7434, 1.1374, 0.7467, 0.0], "color": pal[1 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "square_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                },
                {
                    "panel_id": "panel_b_bench",
                    "row": 0,
                    "col": 1,
                    "title": "M2-A Force RMSE",
                    "x_axis": {"label": "Model stage", "unit": ""},
                    "y1_axis": {"label": "Force RMSE", "unit": "meV/Å"},
                    "legend_style": "interior_top",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "MACE M2-A", "x": [1, 2, 3], "y": [314.6, 237.7, 101.9], "color": pal[0], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "circle_solid", "marker_size_pt": mk_s},
                                {"name": "DPA-3 Ref", "x": [1, 2, 3], "y": [185.0, 112.0, 66.0], "color": pal[2 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "triangle_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                },
            ],
            "export": exp,
        }

    if template_name == "tpl_multipanel_2x2":
        t = title or "HfO2 MLIP Comprehensive Evaluation"
        mp_spec = "presentation_4_3" if target == "ppt" else "nature_double_183mm"
        lw_m = 2.8 if target == "ppt" else 1.5
        mk_s = 4.2 if target == "ppt" else 2.6
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": _refined_profile_overrides("aps_physics_box", target),
            "journal_spec": mp_spec,
            "nrows": 2,
            "ncols": 2,
            "panel_tags": "top_left",
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_a_neb",
                    "row": 0,
                    "col": 0,
                    "title": "H07 NEB Barrier",
                    "x_axis": {"label": "Coord.", "unit": "Å"},
                    "y1_axis": {"label": "Rel. E", "unit": "eV"},
                    "legend_style": "interior_top",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "DFT", "x": [0.0, 0.5367, 1.0733, 1.5889, 2.1035], "y": [0.0619, 0.7404, 1.1201, 0.7338, 0.0], "color": pal[0], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "circle_open", "marker_size_pt": mk_s},
                                {"name": "MLIP", "x": [0.0, 0.5367, 1.0733, 1.5889, 2.1035], "y": [0.0584, 0.7434, 1.1374, 0.7467, 0.0], "color": pal[1 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "square_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                },
                {
                    "panel_id": "panel_b_parity",
                    "row": 0,
                    "col": 1,
                    "title": "H07 Parity",
                    "x_axis": {"label": "DFT E", "unit": "eV"},
                    "y1_axis": {"label": "MLIP E", "unit": "eV"},
                    "legend_style": "none",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "y = x", "x": [0.0, 1.2], "y": [0.0, 1.2], "color": "#555555", "line_style": "dash", "line_width_pt": 1.1, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "series": [
                                {"name": "H07", "x": [0.0, 0.0619, 0.7338, 0.7404, 1.1201], "y": [0.0, 0.0584, 0.7467, 0.7434, 1.1374], "color": pal[0], "marker_style": "circle_solid", "marker_size_pt": mk_s + 0.8},
                            ],
                        },
                    ],
                },
                {
                    "panel_id": "panel_c_force",
                    "row": 1,
                    "col": 0,
                    "title": "Force RMSE",
                    "x_axis": {"label": "Stage", "unit": ""},
                    "y1_axis": {"label": "Force RMSE", "unit": "meV/Å"},
                    "legend_style": "none",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "M2-A", "x": [1, 2, 3, 4], "y": [314.6, 237.7, 101.9, 66.0], "color": pal[2 % len(pal)], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "diamond_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                },
                {
                    "panel_id": "panel_d_stress",
                    "row": 1,
                    "col": 1,
                    "title": "Barrier MAE",
                    "x_axis": {"label": "Stage", "unit": ""},
                    "y1_axis": {"label": "Barrier MAE", "unit": "meV"},
                    "legend_style": "none",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "18-Barriers", "x": [1, 2, 3, 4], "y": [1328.6, 202.9, 175.3, 129.9], "color": pal[1 % len(pal)], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "triangle_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                },
            ],
            "export": exp,
        }
    if template_name == "tpl_dft_band":
        import math
        t = title or "m-HfO2 Oxygen-Vacancy Electronic Band Structure"
        lw_host = 1.4 if target == "ppt" else 0.85
        lw_hero = 2.8 if target == "ppt" else 1.75
        k_ticks = [
            {"pos": 0.0, "label": normalize_k_tick_label("G")},
            {"pos": 0.30, "label": "X"},
            {"pos": 0.60, "label": "S"},
            {"pos": 0.92, "label": "Y"},
            {"pos": 1.24, "label": normalize_k_tick_label("G")},
            {"pos": 1.54, "label": "Z"},
        ]
        ks = [round(i * 1.54 / 76.0, 4) for i in range(77)]
        host_col = "#3B6EA5"
        hero_col = "#D94E34"
        host_series = []
        vb_offsets = [-0.14, -0.32, -0.52, -0.72, -0.92, -1.12]
        for bi, off in enumerate(vb_offsets):
            ys_b = [round(min(0.0, off + 0.14 * math.cos(2.0 * math.pi * (k / 0.62) + bi * 0.55) - 0.04 * math.sin(4.1 * k)), 4) for k in ks]
            ser_b: Dict[str, Any] = {
                "name": "Host bands" if bi == 0 else f"VB_{bi + 1}",
                "x": ks,
                "y": ys_b,
                "color": host_col,
                "line_style": "solid",
                "line_width_pt": lw_host,
                "marker_style": "none",
            }
            if bi > 0:
                ser_b["meta"] = {"skip_legend": True}
            host_series.append(ser_b)
        cb_offsets = [4.16, 4.38, 4.62, 4.86, 5.08]
        for ci, off in enumerate(cb_offsets):
            ys_c = [round(off + 0.16 * math.sin(2.0 * math.pi * (k / 0.60) + ci * 0.7) + 0.06 * math.cos(3.3 * k), 4) for k in ks]
            host_series.append({
                "name": f"CB_{ci + 1}",
                "x": ks,
                "y": ys_c,
                "color": host_col,
                "line_style": "solid",
                "line_width_pt": lw_host,
                "marker_style": "none",
                "meta": {"skip_legend": True},
            })
        defect_ys = [round(2.65 + 0.025 * math.cos(2.0 * math.pi * (k / 0.92) - 0.4), 4) for k in ks]
        return {
            "mode": "chart_grammar",
            "title": t,
            "hide_title": True,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_materials_airy", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": False,
            "coupled_peer_y_limits": [-2.0, 6.0],
            "panels": [
                {
                    "panel_id": "panel_dft_band",
                    "coupled_y_group": "band_pdos_y",
                    "title": t,
                    "x_axis": {
                        "label": "",
                        "unit": "",
                        "limits": [0.0, 1.54],
                        "k_ticks": k_ticks,
                        "k_tick_guides": True,
                    },
                    "y1_axis": {
                        "label": "Energy, E - E_VBM",
                        "unit": "eV",
                        "origin_rich_label": "Energy, \\i(E) - \\i(E)\\-(VBM) (eV)",
                        "limits": [-2.0, 6.0],
                        "major_step": 2.0,
                    },
                    "legend_style": "none",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "VBM0", "x": [0.0, 1.54], "y": [0.0, 0.0], "color": "#64748B", "line_style": "dash", "line_width_pt": 0.9, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": host_series,
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "V_O mid-gap state", "x": ks, "y": defect_ys, "color": hero_col, "line_style": "solid", "line_width_pt": lw_hero, "marker_style": "none"},
                            ],
                        },
                    ],
                    "callouts": [
                        {"text": "V\\-(O) Hf 5\\i(d) state (2.65 eV)", "x": 0.77, "y": 3.28, "color": "#C2410C", "box": False},
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_dft_pdos_vertical":
        import math
        t = title or "m-HfO2 Oxygen-Vacancy Projected DOS"
        lw_tdos = 1.4 if target == "ppt" else 0.9
        lw_pdos = 2.2 if target == "ppt" else 1.35
        es = [round(-1.5 + i * 0.05, 3) for i in range(141)]  # -1.5 to 5.5 eV
        def _g(e: float, mu: float, sig: float, amp: float) -> float:
            return amp * math.exp(-0.5 * ((e - mu) / sig) ** 2)
        o2p = [
            round(
                _g(e, -1.15, 0.24, 72.0)
                + _g(e, -0.68, 0.22, 64.0)
                + _g(e, -0.25, 0.14, 24.0)
                + _g(e, 2.65, 0.075, 4.2)
                + _g(e, 4.65, 0.30, 8.5),
                3,
            )
            for e in es
        ]
        hf5d = [
            round(
                _g(e, -1.05, 0.28, 11.0)
                + _g(e, -0.55, 0.22, 9.0)
                + _g(e, 2.65, 0.07, 15.2)
                + _g(e, 4.45, 0.24, 34.0)
                + _g(e, 5.05, 0.28, 46.0),
                3,
            )
            for e in es
        ]
        tdos = [round(a + b + _g(e, -0.95, 0.32, 32.0) + _g(e, 4.85, 0.35, 16.0), 3) for e, a, b in zip(es, o2p, hf5d)]
        focused_xmax, _ = compute_ingap_focused_dos_xmax(es, tdos)
        x_step = 20.0 if focused_xmax >= 40.0 else 10.0
        return {
            "mode": "chart_grammar",
            "title": t,
            "hide_title": True,
            "canvas_aspect": "dos_narrow",
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_materials_airy", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "coupled_peer_y_limits": [-2.0, 6.0],
            "panels": [
                {
                    "panel_id": "panel_dft_pdos",
                    "coupled_y_group": "band_pdos_y",
                    "title": t,
                    "x_axis": {
                        "label": "DOS",
                        "unit": "states/eV",
                        "limits": [0.0, focused_xmax],
                        "major_step": x_step,
                    },
                    "y1_axis": {
                        "label": "Energy, E - E_VBM",
                        "unit": "eV",
                        "limits": [-2.0, 6.0],
                        "major_step": 2.0,
                        "hide_labels": True,
                        "hide_title": True,
                    },
                    "legend_style": "interior_gap_right",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "VBM0", "x": [0.0, focused_xmax], "y": [0.0, 0.0], "color": "#64748B", "line_style": "dash", "line_width_pt": 0.9, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {
                                    "name": "Total DOS",
                                    "x": [0.0] + tdos + [0.0],
                                    "y": [es[0]] + es + [es[-1]],
                                    "color": "#94A3B8",
                                    "line_style": "solid",
                                    "line_width_pt": lw_tdos,
                                    "marker_style": "none",
                                    "fill_area": {"color": "#CBD5E1", "transparency": 55, "direction": "left"},
                                },
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "O 2p", "x": o2p, "y": es, "color": "#1B9E77", "line_style": "solid", "line_width_pt": lw_pdos, "marker_style": "none"},
                                {"name": "Hf 5d", "x": hf5d, "y": es, "color": "#D94E34", "line_style": "solid", "line_width_pt": lw_pdos + 0.1, "marker_style": "none"},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_dft_dos":
        import math
        t = title or "m-HfO2 Spin-Polarized Electronic DOS (Vo2+)"
        lw_m = 1.75 if target == "ppt" else 1.05
        es = [round(-6.0 + i * 0.2, 2) for i in range(61)]  # -6.0 to +6.0 eV
        def _gauss(x: float, mu: float, sig: float, amp: float) -> float:
            return amp * math.exp(-0.5 * ((x - mu) / sig) ** 2)
        tdos_up = [round(_gauss(e, -3.4, 1.15, 18.5) + _gauss(e, -1.6, 0.75, 14.0) + _gauss(e, 3.6, 0.95, 16.0) + _gauss(e, 5.1, 0.85, 11.5), 3) for e in es]
        tdos_dn = [round(-v * 0.98, 3) for v in tdos_up]
        o2p_up = [round(_gauss(e, -3.4, 1.05, 13.8) + _gauss(e, -1.6, 0.70, 10.6) + _gauss(e, 3.8, 0.90, 3.2), 3) for e in es]
        hf5d_up = [round(_gauss(e, -3.2, 1.10, 3.8) + _gauss(e, 3.6, 0.85, 12.2) + _gauss(e, 5.1, 0.80, 9.4), 3) for e in es]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": _refined_profile_overrides("aps_physics_box", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_dft_dos",
                    "title": t,
                    "x_axis": {"label": "E - E_F", "unit": "eV", "origin_rich_label": "\\i(E) − \\i(E)\\-(F) (eV)"},
                    "y1_axis": {"label": "DOS", "unit": "states/eV", "limits": [-24.0, 36.0], "origin_rich_label": "DOS (states/eV)"},
                    "legend_style": "interior_top",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "E_F = 0", "x": [0.0, 0.0], "y": [-22.0, 22.0], "color": "#555555", "line_style": "dash", "line_width_pt": 1.8, "marker_style": "none", "meta": {"skip_legend": True}},
                                {"name": "Zero", "x": [es[0], es[-1]], "y": [0.0, 0.0], "color": "#888888", "line_style": "solid", "line_width_pt": 0.7, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "TDOS up", "x": es, "y": tdos_up, "color": pal[0], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "TDOS down", "x": es, "y": tdos_dn, "color": pal[0], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none", "meta": {"skip_legend": True}},
                                {"name": "O 2p", "x": es, "y": o2p_up, "color": pal[1 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "Hf 5d", "x": es, "y": hf5d_up, "color": pal[2 % len(pal)], "line_style": "dot", "line_width_pt": lw_m, "marker_style": "none"},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_dft_defect_formation":
        t = title or "m-HfO2 Oxygen Vacancy Formation Energy (HSE06)"
        lw_m = 1.9 if target == "ppt" else 1.25
        ef_grid = [0.0, 1.0, 2.0, 3.0, 3.8, 4.4, 5.0, 5.6]
        # E_f(q) = E_f(q, VBM) + q * E_F (O-poor illustrative slopes)
        q2_vals = [round(-1.20 + 2.0 * x, 3) for x in ef_grid]
        q1_vals = [round(2.15 + 1.0 * x, 3) for x in ef_grid]
        q0_vals = [round(6.10, 3) for _ in ef_grid]
        env_vals = [min(a, b, c) for a, b, c in zip(q2_vals, q1_vals, q0_vals)]
        return {
            "mode": "chart_grammar",
            "title": t,
            "band_gap_ev": 5.6,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_defect_ef",
                    "title": t,
                    "band_gap_ev": 5.6,
                    "x_axis": {"label": "E_F - E_VBM", "unit": "eV", "limits": [0.0, 5.6], "origin_rich_label": "\\i(E)\\-(F) − \\i(E)\\-(VBM) (eV)"},
                    "y1_axis": {"label": "Formation energy E_f", "unit": "eV", "limits": [-2.0, 13.5], "origin_rich_label": "Formation energy \\i(E)\\-(f) (eV)"},
                    "legend_style": "interior_upper_left",
                    "callouts": [
                        {"text": "(+2/+1) = 3.35 eV", "x": 3.10, "y": 2.4, "color": "#1E293B", "box": False},
                        {"text": "(+1/0) = 3.95 eV", "x": 3.10, "y": 0.6, "color": "#1E293B", "box": False},
                    ],
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "Envelope", "x": ef_grid, "y": env_vals, "color": pal[0], "line_style": "solid", "line_width_pt": lw_m + 0.5, "marker_style": "none"},
                                {"name": "Vo²⁺", "x": ef_grid, "y": q2_vals, "color": pal[1 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "Vo⁺", "x": ef_grid, "y": q1_vals, "color": pal[2 % len(pal)], "line_style": "dot", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "Vo⁰", "x": ef_grid, "y": q0_vals, "color": pal[3 % len(pal)], "line_style": "dash_dot", "line_width_pt": lw_m, "marker_style": "none"},
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_mlip_learning_curve":
        t = title or "HfO2 MLIP Active Learning Convergence"
        lw_m = 1.9 if target == "ppt" else 1.2
        mk_s = 5.0 if target == "ppt" else 3.4
        n_train = [200, 500, 1000, 2000, 4000, 8000]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "style_overrides": _refined_profile_overrides("science_crisp_box", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_learning_curve",
                    "title": t,
                    "x_axis": {"label": "Training configurations", "unit": "", "scale": "log10"},
                    "y1_axis": {"label": "Force RMSE", "unit": "meV/Å", "scale": "log10"},
                    "legend_style": "interior_upper_right",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "DPA-3 + LES", "x": n_train, "y": [142.0, 89.5, 58.4, 38.2, 26.5, 19.8], "color": pal[1 % len(pal)], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "circle_solid", "marker_size_pt": mk_s},
                                {"name": "MACE + QEq-SPD", "x": n_train, "y": [165.0, 104.2, 69.0, 45.8, 32.1, 24.4], "color": pal[2 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "square_solid", "marker_size_pt": mk_s},
                                {"name": "NEP4", "x": n_train, "y": [210.0, 138.0, 96.5, 68.4, 49.2, 37.8], "color": pal[3 % len(pal)], "line_style": "dot", "line_width_pt": lw_m, "marker_style": "triangle_solid", "marker_size_pt": mk_s},
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_mlip_error_cdf":
        t = title or "MLIP Force Error CDF (P90 Tail Diagnosis)"
        lw_m = 1.9 if target == "ppt" else 1.2
        err_grid = [0.0, 10.0, 20.0, 30.0, 40.0, 60.0, 80.0, 100.0, 140.0]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "style_overrides": _refined_profile_overrides("nature_open_l", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_error_cdf",
                    "title": t,
                    "x_axis": {"label": "Force error |F_MLIP - F_DFT|", "unit": "meV/Å", "origin_rich_label": "Force error |\\i(F)\\-(MLIP) − \\i(F)\\-(DFT)| (meV/Å)"},
                    "y1_axis": {"label": "Cumulative fraction", "unit": "%", "limits": [0.0, 102.0]},
                    "legend_style": "interior_lower_right",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "P90 ref", "x": [err_grid[0], err_grid[-1]], "y": [90.0, 90.0], "color": "#555555", "line_style": "dash", "line_width_pt": 1.0, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "DPA-3 + LES", "x": err_grid, "y": [0.0, 38.0, 69.5, 84.2, 91.8, 96.9, 98.8, 99.5, 100.0], "color": pal[1 % len(pal)], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "MACE + QEq-SPD", "x": err_grid, "y": [0.0, 31.0, 61.0, 77.5, 86.4, 94.1, 97.6, 99.0, 100.0], "color": pal[2 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "NEP4", "x": err_grid, "y": [0.0, 22.0, 47.5, 65.0, 76.2, 88.4, 94.2, 97.5, 99.6], "color": pal[3 % len(pal)], "line_style": "dot", "line_width_pt": lw_m, "marker_style": "none"},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_md_rdf":
        import math
        t = title or "m-HfO2 AIMD vs MLMD Radial Distribution Function"
        lw_m = 2.6 if target == "ppt" else 1.2
        mk_s = 7.5 if target == "ppt" else 2.8
        rs = [round(1.5 + i * 0.1, 2) for i in range(46)]  # 1.5 to 6.0 A
        def _rdf(r: float, p1: float, s1: float, a1: float, p2: float, s2: float, a2: float) -> float:
            base = 0.0 if r < p1 - 2.6 * s1 else 1.0 / (1.0 + math.exp(-(r - (p1 + 0.4)) * 3.0))
            return round(max(0.0, base + a1 * math.exp(-0.5 * ((r - p1) / s1) ** 2) + a2 * math.exp(-0.5 * ((r - p2) / s2) ** 2)), 3)
        hfo_ml = [_rdf(r, 2.12, 0.14, 4.6, 4.15, 0.28, 0.85) for r in rs]
        hfo_aimd = [round(hfo_ml[k] * (0.98 + 0.04 * ((k % 3) / 2.0)), 3) for k in range(0, len(rs), 2)]
        oo_ml = [_rdf(r, 2.68, 0.18, 2.1, 4.65, 0.34, 0.45) for r in rs]
        oo_aimd = [round(oo_ml[k] * (0.97 + 0.05 * ((k % 3) / 2.0)), 3) for k in range(0, len(rs), 2)]
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_semiconductor",
            "style_overrides": _refined_profile_overrides("aps_physics_box", target),
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": True,
            "panels": [
                {
                    "panel_id": "panel_md_rdf",
                    "title": t,
                    "x_axis": {"label": "Pair distance r", "unit": "Å", "origin_rich_label": "Pair distance \\i(r) (Å)"},
                    "y1_axis": {"label": "g(r)", "unit": "", "limits": [-0.15, 6.15], "origin_rich_label": "\\i(g)(\\i(r))"},
                    "legend_style": "interior_upper_right",
                    "layers": [
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "Bulk g=1", "x": [rs[0], rs[-1]], "y": [1.0, 1.0], "color": "#777777", "line_style": "dash", "line_width_pt": 1.2 if target == "ppt" else 0.9, "marker_style": "none", "meta": {"skip_legend": True}},
                            ],
                        },
                        {
                            "mark": "line_scatter",
                            "series": [
                                {"name": "Hf-O MLMD", "x": rs, "y": hfo_ml, "color": pal[1 % len(pal)], "line_style": "solid", "line_width_pt": lw_m, "marker_style": "none"},
                                {"name": "O-O MLMD", "x": rs, "y": oo_ml, "color": pal[2 % len(pal)], "line_style": "dash", "line_width_pt": lw_m, "marker_style": "none"},
                            ],
                        },
                        {
                            "mark": "scatter",
                            "series": [
                                {"name": "Hf-O AIMD", "x": rs[::2], "y": hfo_aimd, "color": "#181C22", "line_style": "none", "marker_style": "circle_open", "marker_size_pt": mk_s},
                                {"name": "O-O AIMD", "x": rs[::2], "y": oo_aimd, "color": "#5B6B7C", "line_style": "none", "marker_style": "square_open", "marker_size_pt": mk_s},
                            ],
                        },
                    ],
                }
            ],
            "export": exp,
        }

    if template_name == "tpl_band_structure_pdos":
        import math
        t = title or "m-HfO2 Electronic Band Structure and Orbital PDOS"
        k_pts = [round(i * 0.05, 4) for i in range(61)]
        vb1 = [round(-0.42 + 0.42 * math.cos(math.pi * k) - 0.08 * math.sin(math.pi * k), 4) for k in k_pts]
        vb1_max = max(vb1)
        vb1 = [round(v - vb1_max, 4) for v in vb1]
        vbm_r = vb1.index(0.0)
        vb2 = [round(v - 0.72 - 0.18 * math.cos(2.0 * math.pi * k), 4) for k, v in zip(k_pts, vb1)]
        vb3 = [round(-1.95 - 0.45 * math.cos(math.pi * k), 4) for k in k_pts]
        cb1_raw = [round(5.95 - 0.52 * math.cos(math.pi * (k - 1.0)) + 0.12 * math.cos(2.0 * math.pi * k), 4) for k in k_pts]
        cb1_min = min(cb1_raw)
        cb1 = [round(v - cb1_min + 5.68, 4) for v in cb1_raw]
        cbm_r = cb1.index(5.68)
        cb2 = [round(v + 0.64 + 0.16 * math.sin(math.pi * k), 4) for k, v in zip(k_pts, cb1)]
        e_grid = [round(-3.0 + i * 0.10, 3) for i in range(121)]
        dos_o2p, dos_hf5d, dos_tot = [], [], []
        for ev in e_grid:
            if 0.02 < ev < 5.66:
                o2p = hf5d = 0.0
            elif ev <= 0.02:
                w_taper = 1.0 if ev <= -0.08 else max(0.0, (0.02 - ev) / 0.10)
                o2p = round(w_taper * (2.35 * math.exp(-((ev + 0.65) / 0.58) ** 2) + 1.55 * math.exp(-((ev + 1.85) / 0.68) ** 2)), 4)
                hf5d = round(w_taper * (0.48 * math.exp(-((ev + 0.80) / 0.65) ** 2)), 4)
            else:
                w_taper = 1.0 if ev >= 5.76 else max(0.0, (ev - 5.66) / 0.10)
                hf5d = round(w_taper * (2.55 * math.exp(-((ev - 6.32) / 0.48) ** 2) + 1.25 * math.exp(-((ev - 7.05) / 0.42) ** 2)), 4)
                o2p = round(w_taper * (0.42 * math.exp(-((ev - 6.40) / 0.52) ** 2)), 4)
            dos_o2p.append(o2p); dos_hf5d.append(hf5d); dos_tot.append(round(o2p + hf5d, 4))
        return {
            "$schema": SCHEMA_PATH_POSIX,
            "mode": "band_structure",
            "title": t,
            "locale": "en",
            "output_dir": out_dir,
            "style_preset": "style_arial_clean",
            "journal_spec": "presentation_4_3" if target == "ppt" else "nature_double_183mm",
            "width_mm": 254.0 if target == "ppt" else 183.0,
            "height_mm": 190.5 if target == "ppt" else 96.0,
            "energy_reference": "fermi_relative",
            "energy_unit": "eV",
            "y_limits": [-3.0, 9.0],
            "y_major_step": 3.0,
            "k": k_pts,
            "k_path": {
                "tick_positions": [0.0, 1.0, 2.0, 3.0],
                "tick_labels": ["Γ", "X", "M", "Γ"],
                "dividers": True,
                "divider_color": "#94A3B8",
                "divider_style": "solid",
                "divider_lw_pt": 0.80,
            },
            "band_groups": [
                {"name": "HSE06", "color": pal[0], "line_style": "solid", "line_width_pt": 2.2 if target == "ppt" else 1.35, "bands": [vb3, vb2, vb1, cb1, cb2]},
            ],
            "fermi_line": True,
            "fermi_line_color": "#334155",
            "fermi_line_style": "dashed",
            "fermi_line_width_pt": 1.05,
            "gap": {
                "mode": "explicit",
                "vbm": {"group": 0, "band": 2, "row": vbm_r},
                "cbm": {"group": 0, "band": 3, "row": cbm_r},
                "color": "#0F766E",
                "label": "E_g = 5.68 eV",
                "font_size_pt": 14.0 if target == "ppt" else 8.8,
                "show_markers": True,
                "show_arrow": True,
            },
            "dos": {
                "energy": e_grid,
                "x_label": "PDOS",
                "x_unit": "states/eV",
                "x_limits": [0.0, 4.0],
                "x_major_step": 1.0,
                "legend_style": "auto",
                "series": [
                    {"name": "Total", "values": dos_tot, "color": "#1E293B", "line_width_pt": 1.45, "fill": False},
                    {"name": "O 2p", "values": dos_o2p, "color": pal[1 % len(pal)], "line_width_pt": 1.10, "fill": True, "fill_alpha": 0.26},
                    {"name": "Hf 5d", "values": dos_hf5d, "color": pal[2 % len(pal)], "line_width_pt": 1.10, "fill": True, "fill_alpha": 0.24},
                ],
            },
            "width_ratios": [2.05, 1.0],
            "dos_gap_mm": 4.5,
            "legend_style": "upper_left",
            "style_overrides": {
                "axes": {"frame": "box", "tick_direction": "in", "box_lw_pt": 1.20, "ink_color": "#1E293B"},
                "typography": {
                    "font_family": "Arial",
                    "font_weight": "normal",
                    "axis_title_pt": 18.0 if target == "ppt" else 8.2,
                    "tick_label_pt": 15.0 if target == "ppt" else 7.2,
                    "legend_pt": 14.0 if target == "ppt" else 7.2,
                    "callout_pt": 14.0 if target == "ppt" else 8.0,
                    "fixed_layer_scale": True,
                    "lock_legend_pt": True,
                },
            },
            "export": exp,
        }

    if template_name == "tpl_box_jitter":
        t = title or "Force Error Distribution"
        bc1 = pal[1 % len(pal)] if len(pal) > 1 else c0
        bc2 = pal[2 % len(pal)] if len(pal) > 2 else c1
        bc3 = pal[3 % len(pal)] if len(pal) > 3 else c2
        return {
            "mode": "chart_grammar",
            "title": t,
            "output_dir": out_dir,
            "style_preset": "style_machine_learning",
            "journal_spec": jspec,
            "nrows": 1,
            "ncols": 1,
            "show_legend": False,
            "panels": [
                {
                    "panel_id": "panel_dist",
                    "title": t,
                    "x_axis": {"label": "Potential model", "unit": ""},
                    "y1_axis": {"label": "Force error", "unit": "meV/Å"},
                    "layers": [
                        {
                            "mark": "stat_box_jitter",
                            "series": [
                                {"name": "DPA-3", "y": [14.2, 16.5, 18.1, 19.4, 21.0, 22.8, 25.1, 17.6], "color": bc1},
                                {"name": "MACE", "y": [17.8, 20.1, 22.4, 24.9, 27.3, 29.8, 32.0, 23.5], "color": bc2},
                                {"name": "NEP4", "y": [22.5, 26.0, 29.4, 33.1, 36.8, 41.2, 44.5, 31.0], "color": bc3},
                            ],
                        }
                    ],
                }
            ],
            "export": exp,
        }

    raise KeyError(f"Unhandled chart template: {template_name}")


def load_entity_color_lock(color_lock: Any) -> Dict[str, Dict[str, Any]]:
    """Load paper-wide entity->color/marker/line mapping from scenario_rules.json or a custom JSON file."""
    if not color_lock:
        return {}
    if isinstance(color_lock, dict):
        return dict(color_lock)
    if isinstance(color_lock, (str, Path)) and str(color_lock).strip().lower() not in ("1", "true", "default", "auto"):
        cp = Path(str(color_lock))
        if cp.is_file():
            raw_obj = json.loads(cp.read_text(encoding="utf-8-sig"))
            if isinstance(raw_obj, dict):
                if "entities" in raw_obj and isinstance(raw_obj["entities"], dict):
                    return raw_obj["entities"]
                return raw_obj
    rules_p = LOCAL_ROOT / "styles" / "scenario_rules.json"
    if rules_p.is_file():
        data = json.loads(rules_p.read_text(encoding="utf-8-sig"))
        ent = data.get("entity_color_lock_defaults")
        if isinstance(ent, dict):
            return ent
    return {}


def _match_locked_entity(series_name: str, lock_map: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    sn = str(series_name or "").strip().lower()
    if not sn:
        return None
    # Pass 1: exact canonical key or exact alias match
    for canon, spec in lock_map.items():
        if not isinstance(spec, dict):
            spec = {"color": str(spec)}
        aliases = [str(canon).lower()] + [str(a).lower() for a in (spec.get("aliases") or [])]
        if sn in aliases:
            return spec
    # Pass 2: token / substring match (longest alias first to avoid short prefix collisions)
    best: Tuple[int, Optional[Dict[str, Any]]] = (0, None)
    for canon, spec in lock_map.items():
        if not isinstance(spec, dict):
            spec = {"color": str(spec)}
        aliases = [str(canon).lower()] + [str(a).lower() for a in (spec.get("aliases") or [])]
        for al in aliases:
            if len(al) < 3 or len(al) <= best[0]:
                continue
            if len(al) <= 4:
                if re.search(rf"(?<![a-z0-9]){re.escape(al)}(?![a-z0-9])", sn):
                    best = (len(al), spec)
            elif al in sn:
                best = (len(al), spec)
    return best[1]


_REFERENCE_SERIES_NAMES = {"ideal y=x", "y = x", "y=x", "p90 ref", "bulk g=1", "e_f = 0", "zero"}


def apply_entity_color_lock(cfg: Dict[str, Any], color_lock: Any) -> Dict[str, Any]:
    """Lock series colors (and optional markers/lines) by entity name across Fig 1-SI."""
    lock_map = load_entity_color_lock(color_lock)
    if not lock_map or not isinstance(cfg, dict):
        return cfg
    locked_hits: Dict[str, str] = {}
    for panel in (cfg.get("panels") or []):
        if not isinstance(panel, dict):
            continue
        for lyr in (panel.get("layers") or []):
            if not isinstance(lyr, dict):
                continue
            for ser in (lyr.get("series") or []):
                if not isinstance(ser, dict):
                    continue
                if bool((ser.get("meta") or {}).get("skip_legend")):
                    continue
                nm = str(ser.get("name") or "")
                if nm.strip().lower() in _REFERENCE_SERIES_NAMES:
                    continue
                spec = _match_locked_entity(nm, lock_map)
                if not spec:
                    continue
                if spec.get("color"):
                    ser["color"] = str(spec["color"])
                    locked_hits[nm] = str(spec["color"])
                if spec.get("marker_style") and str(ser.get("marker_style") or "").lower() != "none":
                    ser["marker_style"] = str(spec["marker_style"])
                if spec.get("line_style") and str(ser.get("line_style") or "").lower() != "none" and str(spec["line_style"]).lower() != "none":
                    ser["line_style"] = str(spec["line_style"])
    for coll_key in ("series", "band_groups", "groups", "items", "pathways", "curves"):
        for entry in (cfg.get(coll_key) or []):
            if not isinstance(entry, dict):
                continue
            nm = str(entry.get("name") or "")
            spec = _match_locked_entity(nm, lock_map)
            if spec and spec.get("color"):
                entry["color"] = str(spec["color"])
                locked_hits[nm] = str(spec["color"])
    for lbl_k, col_k in (("before_label", "before_color"), ("after_label", "after_color")):
        lbl_val = str(cfg.get(lbl_k) or "").strip()
        if lbl_val:
            spec = _match_locked_entity(lbl_val, lock_map)
            if spec and spec.get("color"):
                cfg[col_k] = str(spec["color"])
                locked_hits[lbl_val] = str(spec["color"])
    if locked_hits:
        cfg["color_lock_applied"] = locked_hits
    return cfg


def _enforce_visual_weight_floor(cfg: Dict[str, Any], target: str) -> Dict[str, Any]:
    """Enforce harmonized curve line width and symbol size floors across all chart_grammar templates."""
    if not isinstance(cfg, dict) or cfg.get("mode") != "chart_grammar":
        return cfg
    is_ppt = (target == "ppt")
    min_lw = 3.4 if is_ppt else 1.8
    min_mk = 10.5 if is_ppt else 6.0
    for panel in (cfg.get("panels") or []):
        if not isinstance(panel, dict):
            continue
        for lyr in (panel.get("layers") or []):
            if not isinstance(lyr, dict):
                continue
            mark = str(lyr.get("mark") or "").lower()
            if mark in ("stat_box_jitter", "violin_plot", "bar_grouped_gradient", "bar_dot_error"):
                continue
            for ser in (lyr.get("series") or []):
                if not isinstance(ser, dict):
                    continue
                nm = str(ser.get("name") or "").lower()
                is_ref = bool((ser.get("meta") or {}).get("skip_legend")) or any(
                    tok in nm for tok in ("p90", "reference", "parity", "fermi", "y=x", "g(r)=1", "zero")
                )
                if is_ref:
                    continue
                ls = str(ser.get("line_style") or "solid").lower()
                if ls != "none":
                    cur_lw = float(ser.get("line_width_pt") or 0.0)
                    if cur_lw < min_lw:
                        ser["line_width_pt"] = min_lw
                ms = str(ser.get("marker_style") or "none").lower()
                if ms != "none":
                    cur_mk = float(ser.get("marker_size_pt") or ser.get("symbol_size") or 0.0)
                    if cur_mk < min_mk:
                        ser["marker_size_pt"] = min_mk
                        ser["symbol_size"] = min_mk
    return cfg


SCHEMA_PATH_POSIX = (LOCAL_ROOT / "schemas" / "figure_config.schema.json").as_posix()


def build_template_config(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    cfg = _build_template_config_raw(*args, **kwargs)
    target = str(kwargs.get("target") or (args[1] if len(args) > 1 else "journal"))
    cfg = _enforce_visual_weight_floor(cfg, target)
    if isinstance(cfg, dict):
        req_theme = str(kwargs.get("theme_name") or "").strip()
        if req_theme and "theme" not in cfg:
            cfg["theme"] = req_theme
        if "$schema" not in cfg:
            cfg = {"$schema": SCHEMA_PATH_POSIX, **cfg}
    return cfg


def _strip_unit_from_header(header: str) -> Tuple[str, str]:
    m = re.search(r"\(([^()]{1,24})\)\s*$", header or "")
    if m:
        lbl = (header[: m.start()] or "").strip(" _-")
        return (lbl or header.strip(), m.group(1).strip())
    return ((header or "").strip(), "")


def build_auto_intent_config(
    data_path: Path,
    *,
    target: str = "journal",
    title: Optional[str] = None,
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
    output_dir: Optional[str] = None,
    sheet: Optional[str] = None,
    x_col: Optional[str] = None,
    y_cols: Optional[List[str]] = None,
    intent_hint: str = "",
    journal: str = "nature",
    aspect: str = "standard",
    color_lock: Any = False,
    force_grammar: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Compile a physics-guardrail-clean figure config directly from raw data via physics_intent."""
    import sys

    if str(LOCAL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
    import data_adapter  # type: ignore
    import physics_intent  # type: ignore

    dp = Path(data_path)
    ing = data_adapter.ingest_table(dp, sheet=sheet)
    headers: List[str] = list(ing["headers"])
    rows: List[List[Any]] = list(ing["rows"])
    plan = physics_intent.analyze_physics_intent(
        headers,
        rows=rows,
        intent_hint=intent_hint,
        journal=journal,
        sheet=sheet,
    )
    scene_id = str(plan.get("scene_id") or "general_scientific")
    axis_sugg = plan.get("axis_suggestions") or plan.get("axis_and_range_suggestions") or {}
    col_roles = plan.get("column_roles") or []

    eff_theme = (theme_name or "").strip() or str(plan.get("recommended_theme") or get_default_theme_name())
    t_key, eff_style, _pal_key, pal = resolve_theme(
        theme_name=eff_theme,
        style_preset=style_preset,
        palette_name=palette_name,
    )
    if not pal:
        pal = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00"]

    eff_target = target if target in ("journal", "ppt") else "journal"
    jspec = "presentation_4_3" if eff_target == "ppt" else "nature_single_89mm"
    out_dir = output_dir or str((dp.parent / f"out_{dp.stem}").resolve())
    exp = {"formats": ["tif", "pdf"], "dpi": 300 if eff_target == "ppt" else 600, "crop": "page"}
    lw_hero = 3.2 if eff_target == "ppt" else 2.0
    lw_peer = 2.4 if eff_target == "ppt" else 1.5
    mk_sz = 10.5 if eff_target == "ppt" else 6.0

    # Resolve X column index
    x_idx = 0
    if x_col and x_col in headers:
        x_idx = headers.index(x_col)
    else:
        for cr in col_roles:
            if cr.get("role") == "x_domain" and int(cr.get("index", 0)) < len(headers):
                x_idx = int(cr["index"])
                break

    def _to_f(v: Any) -> Optional[float]:
        return physics_intent._to_float(v)

    def _extract_xy(yi: int, positive_y_only: bool = False) -> Tuple[List[float], List[float]]:
        xs_o: List[float] = []
        ys_o: List[float] = []
        for r in rows:
            if x_idx < len(r) and yi < len(r):
                xv = _to_f(r[x_idx])
                yv = _to_f(r[yi])
                if xv is not None and yv is not None:
                    if positive_y_only and yv <= 0.0:
                        continue
                    xs_o.append(xv)
                    ys_o.append(yv)
        return xs_o, ys_o

    # Determine Y columns & roles
    role_by_idx: Dict[int, str] = {int(cr["index"]): str(cr["role"]) for cr in col_roles if "index" in cr}
    selected_y_indices: List[int] = []
    if y_cols:
        for yc in y_cols:
            if yc in headers:
                yi = headers.index(yc)
                if yi != x_idx:
                    selected_y_indices.append(yi)
    else:
        for idx, hdr in enumerate(headers):
            if idx == x_idx:
                continue
            if physics_intent.is_aux_drop_column(hdr.strip(), headers, scene_id):
                continue
            selected_y_indices.append(idx)

    # v1.10.1: Complete native upstream domain-mode compiler + universal color_lock application
    def _ret_native(ncfg: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        if color_lock:
            ncfg = apply_entity_color_lock(ncfg, color_lock)
        return ncfg, plan

    rec_mode = str(plan.get("recommended_mode") or "chart_grammar")
    fig_title_early = title or f"{plan.get('scene_label_zh') or plan.get('scene_label') or dp.stem}"
    cat_col_vals: List[str] = []
    for r in rows:
        if x_idx < len(r) and str(r[x_idx]).strip():
            cat_col_vals.append(str(r[x_idx]).strip())
    x_is_categorical = len(cat_col_vals) >= 2 and all(_to_f(c) is None for c in cat_col_vals[: min(8, len(cat_col_vals))])

    def _extract_col_floats_aligned(ci: int) -> Tuple[List[str], List[float]]:
        cats_o: List[str] = []
        vals_o: List[float] = []
        for r in rows:
            if x_idx < len(r) and ci < len(r):
                c_txt = str(r[x_idx]).strip()
                fv = _to_f(r[ci])
                if c_txt and fv is not None:
                    cats_o.append(c_txt)
                    vals_o.append(float(fv))
        return cats_o, vals_o

    # A. Volcano Plot (log2FC + pval/FDR/neg_log10_p, categorical or numeric gene col)
    if not force_grammar and rec_mode == "volcano_plot" and len(headers) >= 2:
        fc_i = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("log2fc", "logfc", "fold_change", "foldchange"))), None)
        pv_i = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("pval", "p_val", "pvalue", "padj", "p_adj", "fdr", "qval"))), None)
        nlp_i = next((i for i, h in enumerate(headers) if "neg_log10" in h.lower() or "-log10" in h.lower()), None)
        if fc_i is not None and (pv_i is not None or nlp_i is not None):
            y_i = pv_i if pv_i is not None else nlp_i
            lbl_i = next((i for i in range(len(headers)) if i not in (fc_i, y_i)), None)
            fcs, yvs, genes = [], [], []
            for r_idx, r in enumerate(rows):
                if fc_i < len(r) and y_i is not None and y_i < len(r):
                    fv, yv = _to_f(r[fc_i]), _to_f(r[y_i])
                    if fv is not None and yv is not None:
                        fcs.append(float(fv))
                        yvs.append(float(yv))
                        genes.append(str(r[lbl_i]).strip() if (lbl_i is not None and lbl_i < len(r)) else f"P{r_idx+1}")
            if len(fcs) >= 3:
                cfg_v: Dict[str, Any] = {
                    "$schema": SCHEMA_PATH_POSIX,
                    "mode": "volcano_plot",
                    "title": fig_title_early,
                    "output_dir": out_dir,
                    "theme": t_key,
                    "style_preset": eff_style,
                    "journal_spec": jspec,
                    "genes": genes,
                    "log2fc": fcs,
                    "export": exp,
                }
                if pv_i is not None:
                    cfg_v["pval"] = yvs
                else:
                    cfg_v["neg_log10_p"] = yvs
                return _ret_native(cfg_v)

    # B. Free-Energy Step Diagram (categorical intermediates x >=1 pathways)
    if not force_grammar and x_is_categorical and (rec_mode == "free_energy_diagram" or scene_id == "catalysis_free_energy_or_volcano") and len(selected_y_indices) >= 1:
        steps_lbl = list(cat_col_vals)
        pws: List[Dict[str, Any]] = []
        for s_i, yi in enumerate(selected_y_indices):
            _, vs = _extract_col_floats_aligned(yi)
            if len(vs) == len(steps_lbl) and len(vs) >= 2:
                pws.append({"name": _sanitize_series_name(headers[yi]), "steps": vs, "color": pal[s_i % len(pal)]})
        if pws:
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "free_energy_diagram",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "step_labels": steps_lbl,
                "pathways": pws,
                "export": exp,
            })

    # C. Statistical Violin / Raincloud Distribution (BOTH long-format repeated groups AND wide-format sample rows!)
    if not force_grammar and (scene_id == "distribution_raincloud_violin" or rec_mode == "stat_violin_raincloud"):
        groups_out: List[Dict[str, Any]] = []
        y_lbl_v = "Value"
        if x_is_categorical and len(selected_y_indices) == 1 and len(set(cat_col_vals)) < len(cat_col_vals):
            # Long format: Group, Value
            yi = selected_y_indices[0]
            y_lbl_v = headers[yi].strip()
            grp_order: List[str] = []
            grp_vals: Dict[str, List[float]] = {}
            for r in rows:
                if x_idx < len(r) and yi < len(r):
                    gn = str(r[x_idx]).strip()
                    fv = _to_f(r[yi])
                    if gn and fv is not None:
                        if gn not in grp_vals:
                            grp_order.append(gn)
                            grp_vals[gn] = []
                        grp_vals[gn].append(float(fv))
            for gi, gn in enumerate(grp_order):
                if len(grp_vals[gn]) >= 2:
                    groups_out.append({"name": gn, "values": grp_vals[gn], "color": pal[gi % len(pal)]})
        elif len(selected_y_indices) >= 2:
            # Wide format: each numeric column is a group
            y_lbl_v = headers[selected_y_indices[0]].strip()
            for gi, yi in enumerate(selected_y_indices):
                vs = [float(v) for r in rows if yi < len(r) for v in (_to_f(r[yi]),) if v is not None]
                if len(vs) >= 3:
                    groups_out.append({"name": _sanitize_series_name(headers[yi]), "values": vs, "color": pal[gi % len(pal)]})
        if len(groups_out) >= 2:
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "stat_violin_raincloud",
                "subtype": "violin_box",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "y_label": y_lbl_v,
                "hide_ns": True,
                "groups": groups_out,
                "export": exp,
            })

    # D. 4D Bubble & Pareto Frontier (categorical models + Cost/Latency, Score/Accuracy, Size/Params)
    if not force_grammar and (scene_id == "multidim_bubble_pareto" or rec_mode == "bubble_4d_scatter") and len(selected_y_indices) >= 3:
        cost_i = next((yi for yi in selected_y_indices if re.search(r"(latency|time|ms\b|flops|gflops|cost|delay|延迟|耗时|算力)", headers[yi].lower())), selected_y_indices[0])
        score_i = next((yi for yi in selected_y_indices if yi != cost_i and re.search(r"(acc|accuracy|f1|auroc|auc|score|perf|mae|rmse|pct|精度|准确率|得分)", headers[yi].lower())), selected_y_indices[1])
        rem_is = [yi for yi in selected_y_indices if yi not in (cost_i, score_i)]
        size_i = rem_is[0]
        col_i = rem_is[1] if len(rem_is) > 1 else None
        bx, by, bsz, bcol, blbls = [], [], [], [], []
        for r_idx, r in enumerate(rows):
            if max(cost_i, score_i, size_i) < len(r):
                vx, vy, vsz = _to_f(r[cost_i]), _to_f(r[score_i]), _to_f(r[size_i])
                if vx is not None and vy is not None and vsz is not None:
                    bx.append(float(vx)); by.append(float(vy)); bsz.append(abs(float(vsz)))
                    blbls.append(str(r[x_idx]).strip() if x_is_categorical and x_idx < len(r) else f"M{r_idx+1}")
                    if col_i is not None and col_i < len(r) and _to_f(r[col_i]) is not None:
                        bcol.append(float(_to_f(r[col_i])))
        if len(bx) >= 3:
            cfg_bub: Dict[str, Any] = {
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "bubble_4d_scatter",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "x": bx,
                "y": by,
                "size": bsz,
                "labels": blbls,
                "x_label": headers[cost_i].strip(),
                "y_label": headers[score_i].strip(),
                "size_label": headers[size_i].strip(),
                "pareto_frontier": True,
                "export": exp,
            }
            if len(bcol) == len(bx):
                cfg_bub["color_value"] = bcol
                cfg_bub["c_label"] = headers[col_i].strip() if col_i is not None else ""
            return _ret_native(cfg_bub)

    # E. Ternary Simplex Diagram (3 numeric columns summing to 100% / 1.0)
    if not force_grammar and rec_mode == "ternary_diagram" and len(headers) >= 3:
        t_idxs = [i for i in range(len(headers)) if any(_to_f(r[i]) is not None for r in rows[:5] if i < len(r))][:3]
        if len(t_idxs) == 3:
            ta, tb, tc = [], [], []
            for r in rows:
                if max(t_idxs) < len(r):
                    va, vb, vc = _to_f(r[t_idxs[0]]), _to_f(r[t_idxs[1]]), _to_f(r[t_idxs[2]])
                    if va is not None and vb is not None and vc is not None:
                        ta.append(float(va)); tb.append(float(vb)); tc.append(float(vc))
            if len(ta) >= 2:
                return _ret_native({
                    "$schema": SCHEMA_PATH_POSIX,
                    "mode": "ternary_diagram",
                    "title": fig_title_early,
                    "output_dir": out_dir,
                    "theme": t_key,
                    "style_preset": eff_style,
                    "journal_spec": jspec,
                    "a_label": _sanitize_series_name(headers[t_idxs[0]]),
                    "b_label": _sanitize_series_name(headers[t_idxs[1]]),
                    "c_label": _sanitize_series_name(headers[t_idxs[2]]),
                    "series": [{"name": fig_title_early, "a": ta, "b": tb, "c": tc, "color": pal[0]}],
                    "export": exp,
                })

    # F. Native v9.7.4 Discontinuous / Spin-Polarized Band Structure
    if not force_grammar and not x_is_categorical and scene_id in ("band_pdos", "phonon_dispersion_phdos") and (axis_sugg.get("break_before_rows") or axis_sugg.get("spin_polarized")):
        ks_b: List[float] = []
        b_cols: Dict[int, List[float]] = {yi: [] for yi in selected_y_indices}
        for r in rows:
            if x_idx < len(r):
                kv = _to_f(r[x_idx])
                yvs_r = {yi: (_to_f(r[yi]) if yi < len(r) else None) for yi in selected_y_indices}
                if kv is not None and all(v is not None for v in yvs_r.values()):
                    ks_b.append(float(kv))
                    for yi, fv in yvs_r.items():
                        b_cols[yi].append(float(fv))
        if len(ks_b) >= 4 and b_cols:
            kp_dict: Dict[str, Any] = {"ticks": [ks_b[0], ks_b[-1]], "labels": [r"\g(G)", r"\g(G)"]}
            if axis_sugg.get("break_before_rows"):
                kp_dict["break_before_rows"] = axis_sugg["break_before_rows"]
            cfg_bs: Dict[str, Any] = {
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "band_structure",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "k": ks_b,
                "k_path": kp_dict,
                "energy_reference": "fermi_relative",
                "fermi_line": True,
                "export": exp,
            }
            up_set = set(axis_sugg.get("spin_up_cols") or [])
            dn_set = set(axis_sugg.get("spin_down_cols") or [])
            if up_set and dn_set:
                up_b = [b_cols[yi] for yi in selected_y_indices if headers[yi] in up_set]
                dn_b = [b_cols[yi] for yi in selected_y_indices if headers[yi] in dn_set]
                cfg_bs["band_groups"] = [
                    {"name": "Spin ↑", "bands": up_b, "color": "#1D4ED8", "line_style": "solid"},
                    {"name": "Spin ↓", "bands": dn_b, "color": "#DC2626", "line_style": "dash"},
                ]
            else:
                cfg_bs["bands"] = [b_cols[yi] for yi in selected_y_indices]
            return _ret_native(cfg_bs)

    # G. Paired Dumbbell (Before/After or DFT/Model)
    if not force_grammar and x_is_categorical and scene_id == "paired_dumbbell_delta" and len(selected_y_indices) >= 2:
        i_b, i_a = selected_y_indices[0], selected_y_indices[1]
        cats_d, xb_d, xa_d = [], [], []
        for r in rows:
            if x_idx < len(r) and i_b < len(r) and i_a < len(r):
                ct_s = str(r[x_idx]).strip()
                vb, va = _to_f(r[i_b]), _to_f(r[i_a])
                if ct_s and vb is not None and va is not None:
                    cats_d.append(ct_s); xb_d.append(float(vb)); xa_d.append(float(va))
        if len(cats_d) >= 2:
            xl_lbl, xl_u = _strip_unit_from_header(headers[i_a])
            if not xl_u:
                _, xl_u = _strip_unit_from_header(headers[i_b])
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "dumbbell_slope_plot",
                "variant": "dumbbell",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "style_architecture": "nature_editorial_open",
                "journal_spec": jspec,
                "categories": cats_d,
                "x_before": xb_d,
                "x_after": xa_d,
                "before_label": _sanitize_series_name(headers[i_b]),
                "after_label": _sanitize_series_name(headers[i_a]),
                "show_delta": True,
                "x_label": f"Difference / Value ({xl_u})" if xl_u else (xl_lbl or "Value"),
                "export": exp,
            })

    # H. Forest / Heterogeneity / DID Event-Study 95% CI Plot (supports BOTH categorical subsamples AND discrete event_time -3..+2!)
    if not force_grammar and scene_id == "ablation_forest_ci" and len(selected_y_indices) >= 2:
        est_i = selected_y_indices[0]
        lo_i: Optional[int] = None
        hi_i: Optional[int] = None
        se_i: Optional[int] = None
        for yi in selected_y_indices:
            hl = headers[yi].strip().lower()
            if any(k in hl for k in ("est", "coef", "beta", "effect", "bias", "mean")):
                est_i = yi
            elif any(k in hl for k in ("ci_lo", "cilo", "lower", "lo_95", "min_ci")):
                lo_i = yi
            elif any(k in hl for k in ("ci_hi", "cihi", "upper", "hi_95", "max_ci")):
                hi_i = yi
            elif any(k in hl for k in ("se", "sd", "std", "err")):
                se_i = yi
        items_f: List[Dict[str, Any]] = []
        for r_idx, r in enumerate(rows):
            if x_idx >= len(r) or est_i >= len(r):
                continue
            nm_f = str(r[x_idx]).strip()
            ev = _to_f(r[est_i])
            if not nm_f or ev is None:
                continue
            if lo_i is not None and hi_i is not None and lo_i < len(r) and hi_i < len(r):
                lv, hv = _to_f(r[lo_i]), _to_f(r[hi_i])
            elif se_i is not None and se_i < len(r) and _to_f(r[se_i]) is not None:
                sv = abs(float(_to_f(r[se_i])))
                lv, hv = float(ev) - 1.96 * sv, float(ev) + 1.96 * sv
            else:
                lv, hv = float(ev) - 0.1 * max(1.0, abs(float(ev))), float(ev) + 0.1 * max(1.0, abs(float(ev)))
            if lv is not None and hv is not None:
                lbl_disp = f"t = {nm_f}" if (not x_is_categorical and "time" in headers[x_idx].lower()) else nm_f
                items_f.append({"name": lbl_disp, "estimate": round(float(ev), 6), "ci_low": round(float(lv), 6), "ci_high": round(float(hv), 6), "color": pal[r_idx % len(pal)]})
        if len(items_f) >= 2:
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "forest_ablation_plot",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "style_architecture": "nature_editorial_open",
                "journal_spec": jspec,
                "x_label": headers[est_i].strip(),
                "y_label": "",
                "null_value": 0.0,
                "items": items_f,
                "export": exp,
            })

    # I. Multi-Spoke Radar Capability Profile
    if not force_grammar and x_is_categorical and scene_id == "f4p_radar_profile" and len(selected_y_indices) >= 2:
        if len(cat_col_vals) >= 3:
            spokes = list(cat_col_vals)
            ser_r = []
            for s_i, yi in enumerate(selected_y_indices):
                _, vs = _extract_col_floats_aligned(yi)
                if len(vs) == len(spokes):
                    ser_r.append({"name": _sanitize_series_name(headers[yi]), "y": vs, "color": pal[s_i % len(pal)]})
        else:
            spokes = [_sanitize_series_name(headers[yi]) for yi in selected_y_indices]
            ser_r = []
            for r_i, r in enumerate(rows):
                if x_idx < len(r):
                    vs = [_to_f(r[yi]) for yi in selected_y_indices if yi < len(r)]
                    if len(vs) == len(spokes) and all(v is not None for v in vs):
                        ser_r.append({"name": str(r[x_idx]).strip(), "y": [float(v) for v in vs if v is not None], "color": pal[r_i % len(pal)]})
        if len(spokes) >= 3 and ser_r:
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "polar_radar_plot",
                "subtype": "radar",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "categories": spokes,
                "series": ser_r,
                "export": exp,
            })

    # J0. Long-format 3-column (X, Y, Z) regular Cartesian grid -> auto-pivot to 2D matrix_heatmap
    if not force_grammar and axis_sugg.get("is_long_2d_grid") and len(headers) >= 3:
        triples_g = []
        for r in rows:
            if len(r) >= 3:
                vx, vy, vz = _to_f(r[0]), _to_f(r[1]), _to_f(r[2])
                if vx is not None and vy is not None and vz is not None:
                    triples_g.append((round(float(vx), 8), round(float(vy), 8), float(vz)))
        ux_g = sorted(set(t[0] for t in triples_g))
        uy_g = sorted(set(t[1] for t in triples_g))
        grid_map = {(t[0], t[1]): t[2] for t in triples_g}
        if len(ux_g) >= 2 and len(uy_g) >= 2 and len(grid_map) == len(ux_g) * len(uy_g):
            mat_zg = [[grid_map[(xv, yv)] for xv in ux_g] for yv in uy_g]
            has_neg_g = any(v < 0 for rw in mat_zg for v in rw) and any(v > 0 for rw in mat_zg for v in rw)
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "matrix_heatmap",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "x_label": headers[0].strip(),
                "y_label": headers[1].strip(),
                "z_label": headers[2].strip(),
                "center_zero": has_neg_g,
                "show_value_labels": len(ux_g) * len(uy_g) <= 49,
                "series": [{
                    "name": _sanitize_series_name(headers[2]),
                    "matrix_x": list(ux_g),
                    "matrix_y": list(uy_g),
                    "matrix_z": mat_zg,
                    "x_labels": [f"{v:g}" for v in ux_g],
                    "y_labels": [f"{v:g}" for v in uy_g],
                }],
                "export": exp,
            })

    # J. 2D Matrix / Correlation / Confusion Heatmap
    if not force_grammar and x_is_categorical and scene_id == "matrix_correlation_heatmap" and len(selected_y_indices) >= 2:
        y_lbls_m, mat_z = [], []
        x_lbls_m = [_sanitize_series_name(headers[yi]) for yi in selected_y_indices]
        for r in rows:
            if x_idx < len(r):
                vs = [_to_f(r[yi]) for yi in selected_y_indices if yi < len(r)]
                if len(vs) == len(selected_y_indices) and all(v is not None for v in vs):
                    y_lbls_m.append(str(r[x_idx]).strip())
                    mat_z.append([float(v) for v in vs if v is not None])
        if len(mat_z) >= 2:
            has_neg_m = any(v < 0 for row_z in mat_z for v in row_z) and any(v > 0 for row_z in mat_z for v in row_z)
            return _ret_native({
                "$schema": SCHEMA_PATH_POSIX,
                "mode": "matrix_heatmap",
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "journal_spec": jspec,
                "center_zero": has_neg_m,
                "show_value_labels": len(mat_z) * len(x_lbls_m) <= 64,
                "series": [{"name": fig_title_early, "matrix_x": list(range(1, len(x_lbls_m) + 1)), "matrix_y": list(range(1, len(y_lbls_m) + 1)), "matrix_z": mat_z, "x_labels": x_lbls_m, "y_labels": y_lbls_m}],
                "export": exp,
            })

    # K. Categorical Benchmark Grouped Bar & 100% Composition Breakdown
    if not force_grammar and x_is_categorical and len(selected_y_indices) >= 1:
        cats_b = list(cat_col_vals)
        ser_b: List[Dict[str, Any]] = []
        for s_i, yi in enumerate(selected_y_indices):
            _, vs_i = _extract_col_floats_aligned(yi)
            if len(vs_i) == len(cats_b):
                ser_b.append({"name": _sanitize_series_name(headers[yi]), "y": vs_i, "color": pal[s_i % len(pal)]})
        if ser_b:
            bar_mode = "bar_stacked_100pct" if (scene_id == "f4p_composition_breakdown" or rec_mode == "bar_stacked_100pct") else "bar_grouped_gradient"
            y_lbl_b, y_u_b = _strip_unit_from_header(headers[selected_y_indices[0]])
            cfg_bar: Dict[str, Any] = {
                "$schema": SCHEMA_PATH_POSIX,
                "mode": bar_mode,
                "title": fig_title_early,
                "output_dir": out_dir,
                "theme": t_key,
                "style_preset": eff_style,
                "style_architecture": "nature_editorial_open",
                "journal_spec": jspec,
                "categories": cats_b,
                "x_label": headers[x_idx].strip(),
                "y_label": "Proportion (%)" if bar_mode == "bar_stacked_100pct" else ((f"Value ({y_u_b})" if y_u_b else "Score") if len(ser_b) >= 2 else (f"{y_lbl_b} ({y_u_b})" if y_u_b else y_lbl_b)),
                "show_value_labels": bar_mode == "bar_grouped_gradient" and (len(cats_b) * len(ser_b) <= 16),
                "series": ser_b,
                "export": exp,
            }
            if bar_mode == "bar_grouped_gradient" and axis_sugg.get("focused_y_limits"):
                cfg_bar["y_limits"] = axis_sugg["focused_y_limits"]
            return _ret_native(cfg_bar)

    if scene_id == "eis_nyquist_impedance" and "z_real_idx" in axis_sugg and "z_imag_idx" in axis_sugg:
        zr_i = int(axis_sugg["z_real_idx"])
        zi_i = int(axis_sugg["z_imag_idx"])
        if 0 <= zr_i < len(headers) and 0 <= zi_i < len(headers):
            x_idx = zr_i
            selected_y_indices = [zi_i]

    positive_y = (scene_id == "arrhenius_transport")
    fold_abs_log_iv = (scene_id == "device_iv_transfer" and axis_sugg.get("y1_scale") == "log10")
    iv_folded_negative = False

    ref_series: List[Dict[str, Any]] = []
    main_series: List[Dict[str, Any]] = []
    scatter_series: List[Dict[str, Any]] = []
    peer_styles = ["dash", "dot", "dash_dot", "solid"]
    peer_markers = ["square_solid", "triangle_solid", "diamond_solid", "circle_solid"]
    non_black_pal = [c for c in pal if c.upper() not in ("#000000", "#111111", "#181C22")] or pal
    pal_cursor = 0
    peer_cursor = 0

    all_x: List[float] = []
    all_y: List[float] = []
    defect_charge_ys: List[Tuple[List[float], List[float]]] = []
    has_explicit_envelope = False

    for yi in selected_y_indices:
        hdr = headers[yi].strip()
        role = role_by_idx.get(yi, "baseline_peer")
        xs_c, ys_c = _extract_xy(yi, positive_y_only=positive_y)
        if fold_abs_log_iv and xs_c:
            if any(v < 0.0 for v in ys_c):
                iv_folded_negative = True
            pairs_iv = [(xv, abs(yv)) for xv, yv in zip(xs_c, ys_c) if abs(yv) > 0.0]
            xs_c = [p[0] for p in pairs_iv]
            ys_c = [p[1] for p in pairs_iv]
        elif scene_id == "eis_nyquist_impedance" and ys_c:
            med_im = sorted(ys_c)[len(ys_c) // 2]
            if med_im < 0.0 and not hdr.strip().startswith("-"):
                ys_c = [-yv for yv in ys_c]
        if not xs_c:
            continue
        all_x.extend(xs_c)
        all_y.extend(ys_c)

        if role == "reference_or_dropped":
            if physics_intent._REF_COL_RE.match(hdr):
                ref_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": "#64748B",
                    "line_style": "dash",
                    "line_width_pt": 1.1 if eff_target == "journal" else 1.8,
                    "marker_style": "none",
                    "meta": {"skip_legend": True},
                })
            continue

        if role == "uncertainty_or_fit":
            h_low = hdr.lower()
            is_err_col = any(tok in h_low for tok in ("std", "sd", "err", "sigma", "sem", "ci"))
            if is_err_col:
                # Attach as y_err to previous main series if length matches; otherwise skip noise column
                if main_series and len(main_series[-1].get("y") or []) == len(ys_c):
                    main_series[-1]["y_err"] = ys_c
                continue
            col = non_black_pal[pal_cursor % len(non_black_pal)]
            pal_cursor += 1
            main_series.append({
                "name": _sanitize_series_name(hdr),
                "x": xs_c,
                "y": ys_c,
                "color": col,
                "line_style": "solid",
                "line_width_pt": lw_hero,
                "marker_style": "none",
            })
            continue

        if scene_id == "mlip_parity":
            col = non_black_pal[pal_cursor % len(non_black_pal)]
            mk = peer_markers[pal_cursor % len(peer_markers)]
            pal_cursor += 1
            em = data_adapter.compute_error_metrics(xs_c, ys_c)
            s_nm = _sanitize_series_name(hdr)
            if em and "mae" in em and "rmse" in em:
                s_nm = f"{s_nm} (MAE={em['mae']:.3g}, RMSE={em['rmse']:.3g})"
            scatter_series.append({
                "name": s_nm,
                "x": xs_c,
                "y": ys_c,
                "color": col,
                "line_style": "none",
                "marker_style": mk,
                "marker_size_pt": mk_sz,
            })
            continue

        if scene_id == "xps_raman_xrd_spectra" and axis_sugg.get("spectra_subtype") == "xps":
            hl_xps = hdr.lower()
            if any(k in hl_xps for k in ("raw", "exp", "meas", "obs")):
                scatter_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": "#111111",
                    "line_style": "none",
                    "marker_style": "circle_open",
                    "marker_size_pt": mk_sz * 0.9,
                })
            elif any(k in hl_xps for k in ("shirley", "tougaard", "bg", "background")):
                ref_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": "#64748B",
                    "line_style": "dash",
                    "line_width_pt": lw_peer * 0.85,
                    "marker_style": "none",
                })
            elif any(k in hl_xps for k in ("fit", "envelope", "sum", "total")):
                main_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": "#B91C1C",
                    "line_style": "solid",
                    "line_width_pt": lw_hero * 1.15,
                    "marker_style": "none",
                })
            else:
                col = non_black_pal[pal_cursor % len(non_black_pal)]
                pal_cursor += 1
                main_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": col,
                    "line_style": "solid",
                    "line_width_pt": lw_peer,
                    "marker_style": "none",
                })
            continue

        if scene_id == "arrhenius_transport":
            col = "#000000" if role == "truth_anchor" else non_black_pal[pal_cursor % len(non_black_pal)]
            if role != "truth_anchor":
                pal_cursor += 1
            scatter_series.append({
                "name": _sanitize_series_name(hdr),
                "x": xs_c,
                "y": ys_c,
                "color": col,
                "line_style": "none",
                "marker_style": "circle_open",
                "marker_size_pt": mk_sz,
            })
            continue

        if scene_id == "dft_defect_formation":
            h_low = hdr.lower()
            if any(tok in h_low for tok in ("env", "hull", "min")):
                has_explicit_envelope = True
                main_series.insert(0, {
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": "#000000",
                    "line_style": "solid",
                    "line_width_pt": lw_hero + 0.4,
                    "marker_style": "none",
                })
            else:
                defect_charge_ys.append((xs_c, ys_c))
                col = non_black_pal[pal_cursor % len(non_black_pal)]
                ls = peer_styles[peer_cursor % 3]  # dash / dot / dash_dot for metastable branches
                pal_cursor += 1
                peer_cursor += 1
                main_series.append({
                    "name": _sanitize_series_name(hdr),
                    "x": xs_c,
                    "y": ys_c,
                    "color": col,
                    "line_style": ls,
                    "line_width_pt": lw_peer,
                    "marker_style": "none",
                })
            continue

        if role == "truth_anchor":
            scatter_series.append({
                "name": _sanitize_series_name(hdr),
                "x": xs_c,
                "y": ys_c,
                "color": "#000000",
                "line_style": "none",
                "marker_style": "circle_open",
                "marker_size_pt": mk_sz,
            })
        elif role == "primary_hero":
            col = non_black_pal[pal_cursor % len(non_black_pal)]
            pal_cursor += 1
            main_series.append({
                "name": _sanitize_series_name(hdr),
                "x": xs_c,
                "y": ys_c,
                "color": col,
                "line_style": "solid",
                "line_width_pt": lw_hero,
                "marker_style": "none",
            })
        else:
            col = non_black_pal[pal_cursor % len(non_black_pal)]
            ls = peer_styles[peer_cursor % len(peer_styles)]
            pal_cursor += 1
            peer_cursor += 1
            main_series.append({
                "name": _sanitize_series_name(hdr),
                "x": xs_c,
                "y": ys_c,
                "color": col,
                "line_style": ls,
                "line_width_pt": lw_peer,
                "marker_style": "none",
            })

    # Synthesize thermodynamic lower envelope if defect CSV lacked an explicit Envelope column
    if scene_id == "dft_defect_formation" and (not has_explicit_envelope) and len(defect_charge_ys) >= 2:
        ref_x = defect_charge_ys[0][0]
        if all(len(pair[0]) == len(ref_x) for pair in defect_charge_ys):
            env_y = [round(min(pair[1][i] for pair in defect_charge_ys), 4) for i in range(len(ref_x))]
            main_series.insert(0, {
                "name": "Envelope",
                "x": ref_x,
                "y": env_y,
                "color": "#000000",
                "line_style": "solid",
                "line_width_pt": lw_hero + 0.4,
                "marker_style": "none",
            })

    # Scene-specific axes, reference lines, highlights, and canvas_aspect
    x_lbl, x_unit = _strip_unit_from_header(headers[x_idx] if x_idx < len(headers) else "X")
    first_y_hdr = headers[selected_y_indices[0]] if selected_y_indices else "Y"
    y_lbl, y_unit = _strip_unit_from_header(first_y_hdr)
    if scene_id == "dft_defect_formation":
        y_lbl = "Formation energy E_f"
        y_unit = y_unit or "eV"
    elif scene_id == "neb_pathway" and len(selected_y_indices) >= 2:
        y_lbl = "Relative energy"
        y_unit = y_unit or "eV"
    elif scene_id == "arrhenius_transport":
        y_lbl = ("Diffusivity D" if "cm" in (y_unit or "").lower() else "Transport observable") if len(selected_y_indices) >= 2 else (y_lbl or "Diffusivity")
    elif scene_id == "device_iv_transfer":
        base_iv_lbl = "Drain current I_DS" if len(selected_y_indices) >= 2 else (y_lbl or "Drain current I_DS")
        y_lbl = "|I_DS|" if iv_folded_negative else base_iv_lbl
    elif scene_id == "ferroelectric_cv_hysteresis" and len(selected_y_indices) >= 2:
        y_lbl = "Polarization P" if "c/cm" in (y_unit or "").lower() else "Response"
    elif scene_id == "eis_nyquist_impedance":
        x_lbl = "Z'"
        x_unit = x_unit or "Ohm"
        y_lbl = "-Z''"
        y_unit = y_unit or x_unit or "Ohm"
    elif scene_id == "xps_raman_xrd_spectra":
        y_lbl = "Intensity"
        y_unit = "arb. units"
    elif scene_id == "mlip_parity" and len(selected_y_indices) >= 2:
        y_lbl = f"Predicted {x_lbl.replace('DFT', '').replace('_', ' ').strip() or 'Value'}"
    elif scene_id == "phonon_dispersion_phdos":
        y_lbl = "Frequency"
        y_unit = y_unit or "THz"

    x_axis: Dict[str, Any] = {"label": x_lbl, "unit": x_unit}
    y1_axis: Dict[str, Any] = {"label": y_lbl, "unit": y_unit}
    highlights: List[Dict[str, Any]] = []
    canvas_aspect = aspect if (aspect and aspect != "standard") else None
    extra_top: Dict[str, Any] = {}
    extra_panel: Dict[str, Any] = {}

    if scene_id == "dft_defect_formation":
        eg = float(axis_sugg.get("band_gap_ev") or (max(all_x) if all_x else 5.6))
        x_axis["limits"] = [0.0, round(eg, 3)]
        extra_top["band_gap_ev"] = round(eg, 3)
        extra_panel["band_gap_ev"] = round(eg, 3)
    elif scene_id == "phonon_dispersion_phdos":
        if axis_sugg.get("y_min_preserve_imaginary") is not None and all_y:
            y_lo = float(axis_sugg["y_min_preserve_imaginary"])
            y_hi = round(max(all_y) * 1.12 + 0.5, 2)
            y1_axis["limits"] = [y_lo, y_hi]
            highlights.append({
                "axis": "y",
                "y_min": y_lo,
                "y_max": 0.0,
                "color": "#FEE2E2",
                "transparency": 65,
                "label": "Imaginary",
            })
        if all_x:
            x_axis["k_ticks"] = [
                {"pos": round(min(all_x), 4), "label": "\\g(G)"},
                {"pos": round(max(all_x), 4), "label": "X"},
            ]
    elif scene_id == "mlip_parity":
        sym = axis_sugg.get("symmetric_xy_limits")
        if not sym and all_x and all_y:
            lo = min(min(all_x), min(all_y))
            hi = max(max(all_x), max(all_y))
            pad = max(1e-6, 0.05 * (hi - lo))
            sym = [round(lo - pad, 4), round(hi + pad, 4)]
        if sym:
            x_axis["limits"] = list(sym)
            y1_axis["limits"] = list(sym)
            if not any("y=x" in str(s.get("name", "")).lower() for s in ref_series):
                ref_series.append({
                    "name": "Ideal y=x",
                    "x": [sym[0], sym[1]],
                    "y": [sym[0], sym[1]],
                    "color": "#222222",
                    "line_style": "dash",
                    "line_width_pt": 1.2 if eff_target == "journal" else 2.2,
                    "marker_style": "none",
                    "meta": {"skip_legend": True},
                })
        canvas_aspect = canvas_aspect or "square_1x1"
    elif scene_id == "arrhenius_transport":
        y1_axis["scale"] = "log10"
    elif scene_id == "device_iv_transfer":
        if axis_sugg.get("y1_scale") == "log10":
            y1_axis["scale"] = "log10"
    elif scene_id == "md_rdf":
        if axis_sugg.get("x_min_trim_dead_zone") is not None and all_x:
            x_axis["limits"] = [float(axis_sugg["x_min_trim_dead_zone"]), round(max(all_x), 3)]
        if all_x and not any("g=1" in str(s.get("name", "")).lower() for s in ref_series):
            ref_series.append({
                "name": "Bulk g=1",
                "x": [min(all_x), max(all_x)],
                "y": [1.0, 1.0],
                "color": "#777777",
                "line_style": "dash",
                "line_width_pt": 0.9 if eff_target == "journal" else 1.4,
                "marker_style": "none",
                "meta": {"skip_legend": True},
            })
    elif scene_id == "xps_raman_xrd_spectra":
        if axis_sugg.get("x_reverse"):
            x_axis["invert"] = True
            x_axis["reverse"] = True
        elif axis_sugg.get("spectra_subtype") == "waterfall" and len(main_series) >= 2:
            spans_wf = [(max(s["y"]) - min(s["y"])) for s in main_series if s.get("y")]
            step_wf = max(spans_wf) * 1.12 if spans_wf and max(spans_wf) > 0 else 1.0
            all_y.clear()
            for k_wf, s_wf in enumerate(main_series):
                ys_raw = s_wf.get("y") or []
                if ys_raw:
                    y_base = min(ys_raw)
                    ys_off = [round((yv - y_base) + k_wf * step_wf, 6) for yv in ys_raw]
                    s_wf["y"] = ys_off
                    s_wf["line_style"] = "solid"
                    s_wf["marker_style"] = "none"
                    all_y.extend(ys_off)
            y1_axis["unit"] = "arb. units (offset)"
    elif scene_id == "eis_nyquist_impedance":
        canvas_aspect = canvas_aspect or "square_1x1"
        if all_x and all_y:
            lo_n = min(0.0, min(all_x), min(all_y))
            hi_n = round(max(max(all_x), max(all_y)) * 1.08, 4)
            x_axis["limits"] = [round(lo_n, 4), hi_n]
            y1_axis["limits"] = [round(lo_n, 4), hi_n]
        for s_nq in main_series:
            s_nq["marker_style"] = "circle_open" if s_nq.get("marker_style", "none") == "none" else s_nq["marker_style"]
            s_nq["marker_size_pt"] = mk_sz * 0.9
    elif scene_id == "ferroelectric_cv_hysteresis":
        canvas_aspect = canvas_aspect or "square_1x1"
        if all_x and all_y:
            xm_fe = round(max(abs(min(all_x)), abs(max(all_x))) * 1.08, 4)
            ym_fe = round(max(abs(min(all_y)), abs(max(all_y))) * 1.10, 4)
            if min(all_x) < 0 < max(all_x):
                x_axis["limits"] = [-xm_fe, xm_fe]
                ref_series.append({
                    "name": "Zero Field",
                    "x": [0.0, 0.0],
                    "y": [-ym_fe, ym_fe],
                    "color": "#94A3B8",
                    "line_style": "dash",
                    "line_width_pt": 0.8,
                    "marker_style": "none",
                    "meta": {"skip_legend": True},
                })
            if min(all_y) < 0 < max(all_y):
                y1_axis["limits"] = [-ym_fe, ym_fe]
                ref_series.append({
                    "name": "Zero Polarization",
                    "x": [-xm_fe, xm_fe],
                    "y": [0.0, 0.0],
                    "color": "#94A3B8",
                    "line_style": "dash",
                    "line_width_pt": 0.8,
                    "marker_style": "none",
                    "meta": {"skip_legend": True},
                })

    layers: List[Dict[str, Any]] = []
    if ref_series:
        layers.append({"mark": "line_scatter", "series": ref_series})
    if main_series:
        layers.append({"mark": "line_scatter", "series": main_series})
    if scatter_series:
        layers.append({"mark": "scatter", "series": scatter_series})

    # Smart empty-corner legend placement based on actual plotted series coordinates
    def _pick_auto_legend() -> str:
        if scene_id == "mlip_parity":
            return "interior_upper_left"
        plotted = main_series + scatter_series
        if not plotted or not all_x or not all_y:
            return "interior_upper_right"
        xlo, xhi = (x_axis.get("limits") or [min(all_x), max(all_x)])[:2]
        ylo, yhi = (y1_axis.get("limits") or [min(all_y), max(all_y)])[:2]
        dx = max(1e-12, float(xhi) - float(xlo))
        dy = max(1e-12, float(yhi) - float(ylo))
        is_log_y = (y1_axis.get("scale") == "log10")
        import math as _m
        if is_log_y:
            pos_y = [v for v in all_y if v > 0]
            if pos_y:
                ylo_l, yhi_l = _m.log10(min(pos_y)), _m.log10(max(pos_y))
                dy_l = max(1e-12, yhi_l - ylo_l)
            else:
                is_log_y = False
        corners = {
            "interior_upper_left": (0.0, 0.42, 0.58, 1.0),
            "interior_upper_right": (0.58, 1.0, 0.58, 1.0),
            "interior_lower_right": (0.58, 1.0, 0.0, 0.42),
            "interior_lower_left": (0.0, 0.42, 0.0, 0.42),
        }
        hits = {k: 0 for k in corners}
        for s in plotted:
            sxs, sys_v = s.get("x") or [], s.get("y") or []
            for xv, yv in zip(sxs, sys_v):
                xn = (float(xv) - float(xlo)) / dx
                if is_log_y and float(yv) > 0:
                    yn = (_m.log10(float(yv)) - ylo_l) / dy_l
                else:
                    yn = (float(yv) - float(ylo)) / dy
                for cname, (cx0, cx1, cy0, cy1) in corners.items():
                    if cx0 <= xn <= cx1 and cy0 <= yn <= cy1:
                        hits[cname] += 1
        return min(corners.keys(), key=lambda c: hits[c])

    fig_title = title or f"{plan.get('scene_label') or dp.stem}"
    panel_obj: Dict[str, Any] = {
        "panel_id": f"panel_{scene_id}",
        "title": fig_title,
        "x_axis": x_axis,
        "y1_axis": y1_axis,
        "legend_style": _pick_auto_legend(),
        "layers": layers,
        **extra_panel,
    }
    if highlights:
        panel_obj["highlight_bands"] = highlights

    cfg: Dict[str, Any] = {
        "$schema": SCHEMA_PATH_POSIX,
        "mode": "chart_grammar",
        "title": fig_title,
        "output_dir": out_dir,
        "theme": t_key,
        "style_preset": eff_style,
        "journal_spec": jspec,
        "nrows": 1,
        "ncols": 1,
        "show_legend": True,
        "panels": [panel_obj],
        "export": exp,
        **extra_top,
    }
    if canvas_aspect:
        cfg["canvas_aspect"] = canvas_aspect

    if color_lock:
        cfg = apply_entity_color_lock(cfg, color_lock)
    cfg = _enforce_visual_weight_floor(cfg, eff_target)
    return cfg, plan


def build_multifile_auto_config(
    data_paths: Sequence[Union[Path, str]],
    *,
    merge_mode: str = "auto",
    title: Optional[str] = None,
    target: str = "journal",
    output_dir: Optional[str] = None,
    theme_name: Optional[str] = None,
    style_preset: Optional[str] = None,
    palette_name: Optional[str] = None,
    aspect: str = "standard",
    color_lock: Any = False,
    intent_hint: str = "",
    journal: str = "nature",
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Compile >=2 raw scientific data files into either a unified comparative overlay/waterfall or a GridSpec multipanel figure."""
    import sys
    if str(LOCAL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
    import data_adapter  # type: ignore
    import physics_intent  # type: ignore

    paths = [Path(p).resolve() for p in data_paths]
    if len(paths) == 1:
        return build_auto_intent_config(
            paths[0],
            title=title,
            target=target,
            output_dir=output_dir,
            theme_name=theme_name,
            style_preset=style_preset,
            palette_name=palette_name,
            aspect=aspect,
            color_lock=color_lock,
            intent_hint=intent_hint,
            journal=journal,
        )

    ingested = [data_adapter.ingest_table(p) for p in paths]
    plans = [
        physics_intent.analyze_physics_intent(ing["headers"], rows=ing["rows"], intent_hint=intent_hint, journal=journal)
        for ing in ingested
    ]
    scenes_set = {str(pl.get("scene_id") or "general_scientific") for pl in plans}
    all_2col_numeric = all(
        ing["n_cols"] == 2
        and ing["n_rows"] >= 2
        and all(
            physics_intent._to_float(r[0]) is not None and physics_intent._to_float(r[1]) is not None
            for r in ing["rows"][:4]
            if len(r) >= 2
        )
        for ing in ingested
    )

    eff_merge = merge_mode if merge_mode in ("overlay", "multipanel") else ("overlay" if (len(scenes_set) == 1 and all_2col_numeric) else "multipanel")
    out_dir = output_dir or str((paths[0].parent / f"out_merged_{len(paths)}files").resolve())

    if eff_merge == "overlay":
        x_grids = []
        for ing in ingested:
            xg = []
            for r in ing["rows"]:
                if len(r) >= 2:
                    fv = physics_intent._to_float(r[0])
                    if fv is not None:
                        xg.append(round(float(fv), 8))
            x_grids.append(xg)
        if x_grids and all(xg == x_grids[0] and len(xg) == len(ingested[0]["rows"]) for xg in x_grids):
            merged_hdrs = [ingested[0]["headers"][0]] + [p.stem for p in paths]
            merged_rows = [
                [ingested[0]["rows"][r_i][0]] + [ing["rows"][r_i][1] for ing in ingested]
                for r_i in range(len(ingested[0]["rows"]))
            ]
            tmp_dir = Path(out_dir)
            tmp_dir.mkdir(parents=True, exist_ok=True)
            merged_csv = tmp_dir / "_merged_overlay_table.csv"
            with merged_csv.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(merged_hdrs)
                w.writerows(merged_rows)
            cfg, plan = build_auto_intent_config(
                merged_csv,
                title=title or " vs ".join(p.stem for p in paths[:4]),
                target=target,
                output_dir=out_dir,
                theme_name=theme_name,
                style_preset=style_preset,
                palette_name=palette_name,
                aspect=aspect,
                color_lock=color_lock,
                intent_hint=intent_hint,
                journal=journal,
            )
            plan["multifile_merge_mode"] = "overlay_aligned_table"
            plan["source_files"] = [str(p) for p in paths]
            return cfg, plan

        sub_cfgs = [
            build_auto_intent_config(
                p,
                target=target,
                output_dir=out_dir,
                theme_name=theme_name,
                style_preset=style_preset,
                palette_name=palette_name,
                aspect=aspect,
                intent_hint=intent_hint,
                journal=journal,
                force_grammar=True,
            )[0]
            for p in paths
        ]
        base_cfg = sub_cfgs[0]
        _, _, _, pal_ov = resolve_theme(theme_name=base_cfg.get("theme"), style_preset=style_preset, palette_name=palette_name)
        pal_ov = pal_ov or ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00"]
        merged_layers: List[Dict[str, Any]] = []
        c_idx = 0
        for f_p, scfg in zip(paths, sub_cfgs):
            p0 = (scfg.get("panels") or [{}])[0]
            non_ref_sers = [
                (lyr.get("mark", "line_scatter"), s)
                for lyr in (p0.get("layers") or [])
                for s in (lyr.get("series") or [])
                if not (isinstance(s.get("meta"), dict) and s["meta"].get("skip_legend"))
            ]
            for mk_nm, s in non_ref_sers:
                s_copy = dict(s)
                s_copy["name"] = f_p.stem if len(non_ref_sers) == 1 else f"{f_p.stem}: {s.get('name', '')}"
                s_copy["color"] = pal_ov[c_idx % len(pal_ov)]
                c_idx += 1
                merged_layers.append({"mark": mk_nm, "series": [s_copy]})
        base_cfg["title"] = title or " vs ".join(p.stem for p in paths[:4])
        base_cfg["panels"][0]["title"] = base_cfg["title"]
        base_cfg["panels"][0]["layers"] = merged_layers
        if color_lock:
            base_cfg = apply_entity_color_lock(base_cfg, color_lock)
        plan_ov = dict(plans[0])
        plan_ov["multifile_merge_mode"] = "overlay_heterogeneous_x"
        plan_ov["source_files"] = [str(p) for p in paths]
        return base_cfg, plan_ov

    n_p = len(paths)
    ncols = 2 if n_p in (2, 4) else (3 if n_p in (3, 5, 6) else min(3, n_p))
    nrows = (n_p + ncols - 1) // ncols
    panels_mp: List[Dict[str, Any]] = []
    sub_plans: List[Dict[str, Any]] = []
    base_first: Optional[Dict[str, Any]] = None
    for idx_f, p in enumerate(paths):
        scfg, splan = build_auto_intent_config(
            p,
            target=target,
            output_dir=out_dir,
            theme_name=theme_name,
            style_preset=style_preset,
            palette_name=palette_name,
            aspect=aspect,
            color_lock=color_lock,
            intent_hint=intent_hint,
            journal=journal,
            force_grammar=True,
        )
        if base_first is None:
            base_first = scfg
        sub_plans.append(splan)
        tag_ch = chr(ord("a") + idx_f)
        p0 = dict((scfg.get("panels") or [{}])[0])
        p0["panel_id"] = f"panel_{tag_ch}_{p.stem}"
        p0["title"] = f"({tag_ch}) {p.stem}"
        panels_mp.append(p0)
    assert base_first is not None
    mp_cfg = dict(base_first)
    mp_cfg["title"] = title or f"Multi-Panel Composite ({n_p} Panels)"
    mp_cfg["nrows"] = nrows
    mp_cfg["ncols"] = ncols
    mp_cfg["journal_spec"] = "presentation_16_9" if target == "ppt" else ("nature_double_183mm" if ncols >= 2 else "nature_single_89mm")
    mp_cfg["panels"] = panels_mp
    mp_plan = dict(sub_plans[0])
    mp_plan["multifile_merge_mode"] = "multipanel_grid"
    mp_plan["grid"] = [nrows, ncols]
    mp_plan["source_files"] = [str(p) for p in paths]
    mp_plan["panel_scenes"] = [sp.get("scene_id") for sp in sub_plans]
    return mp_cfg, mp_plan
