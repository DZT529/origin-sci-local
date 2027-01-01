#!/usr/bin/env python3
"""Data-scenario style advisor & quantitative palette accessibility screener.

Pure Python (stdlib only):
1. Recommends theme, color palette, chart templates, and redundant visual encoding
   based on data scenario, series count, target journal, and grayscale/CVD needs.
2. Quantitatively screens any hex color list against background contrast (WCAG 2.1),
   grayscale luminance separation, and Machado (2009) severity-1 protanopia /
   deuteranopia color-vision-deficiency (CVD) separation in perceptual OKLab space.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LOCAL_ROOT = Path(__file__).resolve().parent.parent
SCENARIO_RULES_PATH = LOCAL_ROOT / "styles" / "scenario_rules.json"
THEMES_PATH = LOCAL_ROOT / "styles" / "themes.json"
PALETTES_PATH = LOCAL_ROOT / "styles" / "palettes.json"

# Machado, Oliveira, Fernandes (2009) severity=1.0 linear-RGB simulation matrices
_MACHADO_PROTAN = (
    (0.152286, 1.052583, -0.204868),
    (0.114503, 0.786281, 0.099216),
    (-0.003882, -0.048116, 1.051998),
)
_MACHADO_DEUTAN = (
    (0.367322, 0.860646, -0.227968),
    (0.280085, 0.672501, 0.047413),
    (-0.011820, 0.042940, 0.968881),
)


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _hex_to_srgb(h: str) -> Tuple[float, float, float]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {h!r}")
    return int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def _rel_luminance(rgb_lin: Tuple[float, float, float]) -> float:
    r, g, b = rgb_lin
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _wcag_contrast(h1: str, h2: str) -> float:
    l1 = _rel_luminance(tuple(_srgb_to_linear(c) for c in _hex_to_srgb(h1)))
    l2 = _rel_luminance(tuple(_srgb_to_linear(c) for c in _hex_to_srgb(h2)))
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _lin_rgb_to_oklab(r: float, g: float, b: float) -> Tuple[float, float, float]:
    lms_l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_ = math.copysign(abs(lms_l) ** (1.0 / 3.0), lms_l)
    m_ = math.copysign(abs(m) ** (1.0 / 3.0), m)
    s_ = math.copysign(abs(s) ** (1.0 / 3.0), s)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, a, b_


def _apply_matrix(
    rgb_lin: Tuple[float, float, float],
    mat: Tuple[Tuple[float, float, float], ...],
) -> Tuple[float, float, float]:
    r, g, b = rgb_lin
    return (
        _clamp01(mat[0][0] * r + mat[0][1] * g + mat[0][2] * b),
        _clamp01(mat[1][0] * r + mat[1][1] * g + mat[1][2] * b),
        _clamp01(mat[2][0] * r + mat[2][1] * g + mat[2][2] * b),
    )


def _oklab_dist100(c1: Tuple[float, float, float], c2: Tuple[float, float, float]) -> float:
    """Euclidean distance in OKLab scaled by 100 (approx comparable to Delta-E magnitude)."""
    return 100.0 * math.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2)


def screen_palette(
    colors: List[str],
    background: str = "#FFFFFF",
    n_series: Optional[int] = None,
) -> Dict[str, Any]:
    """Screen palette colors for background contrast, normal/CVD separation, and grayscale legibility."""
    used = [c.strip().upper() for c in colors if str(c).strip()]
    if n_series is not None and n_series > 0:
        used = used[:n_series]

    lin = [tuple(_srgb_to_linear(x) for x in _hex_to_srgb(c)) for c in used]
    ok_norm = [_lin_rgb_to_oklab(*rgb) for rgb in lin]
    ok_prot = [_lin_rgb_to_oklab(*_apply_matrix(rgb, _MACHADO_PROTAN)) for rgb in lin]
    ok_deut = [_lin_rgb_to_oklab(*_apply_matrix(rgb, _MACHADO_DEUTAN)) for rgb in lin]
    l_star = [100.0 * ok[0] for ok in ok_norm]

    contrasts = [{"color": c, "contrast_vs_bg": round(_wcag_contrast(c, background), 2)} for c in used]
    low_contrast = [x for x in contrasts if x["contrast_vs_bg"] < 3.0]

    min_norm = 999.0
    min_prot = 999.0
    min_deut = 999.0
    min_gray = 999.0
    cvd_risks: List[Dict[str, Any]] = []
    gray_risks: List[Dict[str, Any]] = []

    for i in range(len(used)):
        for j in range(i + 1, len(used)):
            d_norm = _oklab_dist100(ok_norm[i], ok_norm[j])
            d_prot = _oklab_dist100(ok_prot[i], ok_prot[j])
            d_deut = _oklab_dist100(ok_deut[i], ok_deut[j])
            d_gray = abs(l_star[i] - l_star[j])
            min_norm = min(min_norm, d_norm)
            min_prot = min(min_prot, d_prot)
            min_deut = min(min_deut, d_deut)
            min_gray = min(min_gray, d_gray)
            if min(d_prot, d_deut) < 6.5:
                cvd_risks.append({
                    "pair": [used[i], used[j]],
                    "protan_delta": round(d_prot, 1),
                    "deutan_delta": round(d_deut, 1),
                })
            if d_gray < 7.0:
                gray_risks.append({
                    "pair": [used[i], used[j]],
                    "gray_L_delta": round(d_gray, 1),
                })

    if len(used) < 2:
        min_norm = min_prot = min_deut = min_gray = 100.0

    warnings: List[str] = []
    if low_contrast:
        warnings.append(
            f"{len(low_contrast)} color(s) have WCAG contrast < 3.0 against {background}; avoid thin lines or add dark outline."
        )
    if cvd_risks:
        warnings.append(
            f"{len(cvd_risks)} pair(s) have tight protan/deutan separation (<6.5 OKLab*100); pair with distinct markers/line styles."
        )
    if gray_risks:
        warnings.append(
            f"{len(gray_risks)} pair(s) have close grayscale lightness (<7 L*); use distinct line styles (solid/dash/dot) for B&W print."
        )

    return {
        "background": background.upper(),
        "colors_checked": used,
        "min_bg_contrast": round(min((x["contrast_vs_bg"] for x in contrasts), default=21.0), 2),
        "min_normal_delta": round(min_norm, 1),
        "min_protan_delta": round(min_prot, 1),
        "min_deutan_delta": round(min_deut, 1),
        "min_grayscale_L_delta": round(min_gray, 1),
        "cvd_safe": len(cvd_risks) == 0,
        "grayscale_safe": len(gray_risks) == 0,
        "bg_contrast_ok": len(low_contrast) == 0,
        "low_contrast_colors": low_contrast,
        "cvd_risk_pairs": cvd_risks,
        "grayscale_risk_pairs": gray_risks,
        "warnings": warnings,
    }


def _resolve_palette_colors(theme_key: str, palette_key: str, themes: Dict[str, Any], palettes: Dict[str, Any]) -> List[str]:
    if palette_key in palettes:
        return list(palettes[palette_key].get("colors") or [])
    t_spec = themes.get(theme_key) or {}
    t_pal = t_spec.get("palette")
    if isinstance(t_pal, list):
        return list(t_pal)
    if isinstance(t_pal, str) and t_pal in palettes:
        return list(palettes[t_pal].get("colors") or [])
    return ["#000000", "#1F6F9F", "#D94E34", "#1B9E77", "#E69F00"]


def recommend_style(
    scenario: Optional[str] = None,
    data_type: Optional[str] = None,
    n_series: int = 4,
    has_truth: bool = False,
    has_hero: bool = False,
    journal: str = "nature",
    grayscale_safe: bool = False,
    target: str = "journal",
) -> Dict[str, Any]:
    rules = _load_json(SCENARIO_RULES_PATH)
    themes = (_load_json(THEMES_PATH).get("themes") or {})
    palettes = (_load_json(PALETTES_PATH).get("palettes") or {})
    scenarios = rules.get("scenarios") or {}
    journal_specs = rules.get("journal_layout_specs") or {}

    chosen_key = (scenario or "").strip().lower()
    if chosen_key not in scenarios:
        dt = (data_type or "").strip().lower()
        j_low = (journal or "nature").strip().lower()
        if grayscale_safe or j_low == "ieee":
            chosen_key = "grayscale_print"
        elif j_low in ("aps", "prl", "prb"):
            chosen_key = "physics_serif"
        elif j_low in ("joule", "cell", "matter", "chem", "nature_energy", "nat_energy") and dt not in ("diverging", "signed", "error_matrix", "heatmap", "sequential", "sweep", "continuous", "gradient", "dual_y", "coupled"):
            chosen_key = "energy_joule_editorial"
        elif j_low in ("science", "sci_adv", "science_advances", "aaas", "pnas") and dt not in ("diverging", "signed", "error_matrix", "heatmap", "sequential", "sweep", "continuous", "gradient", "dual_y", "coupled"):
            chosen_key = "science_flagship_box"
        elif j_low in ("nature_materials", "nat_mater", "adv_mater", "wiley", "nature_nanotech") and dt not in ("diverging", "signed", "error_matrix", "heatmap", "sequential", "sweep", "continuous", "gradient", "dual_y", "coupled"):
            chosen_key = "materials_multifig_airy"
        elif j_low in ("nmi", "nature_machine_intelligence", "nature machine intelligence", "neurips", "nips", "icml", "iclr", "cvpr", "eccv", "iccv", "acl", "emnlp", "aaai", "figures4papers", "f4p") and dt not in ("diverging", "signed", "error_matrix", "heatmap", "dual_y", "coupled"):
            chosen_key = "ablation_heterogeneity_f4p" if dt in ("ablation", "heterogeneity", "forest", "ci", "event_study") else "ai_ml_benchmark_f4p"
        elif j_low in ("nc", "nature_communications", "npj", "npj_compumats") and dt not in ("diverging", "signed", "error_matrix", "heatmap", "sequential", "sweep", "continuous", "gradient", "dual_y", "coupled"):
            chosen_key = "nc_npj_editorial"
        elif dt in ("diverging", "signed", "error_matrix", "heatmap"):
            chosen_key = "diverging_signed"
        elif dt in ("sequential", "sweep", "continuous", "gradient"):
            chosen_key = "sequential_sweep"
        elif dt in ("dual_y", "coupled"):
            chosen_key = "dual_y_coupled"
        elif has_hero or dt in ("hero", "ablation"):
            chosen_key = "hero_vs_baselines"
        elif has_truth or dt in ("truth_models", "dft_mlip", "benchmark_truth"):
            chosen_key = "truth_vs_models"
        else:
            chosen_key = "categorical_benchmark"

    sc = scenarios[chosen_key]
    theme_key = sc["recommended_theme"]
    palette_key = sc["recommended_palette"]

    # Adjust palette when user asks for strict grayscale/CVD or many series
    notes: List[str] = []
    if n_series > int(sc.get("max_recommended_series", 6)):
        notes.append(
            f"Requested {n_series} series exceeds ideal limit ({sc.get('max_recommended_series', 6)}); "
            "consider splitting into small multiples or switching to paul_tol_muted / hero_vs_baselines."
        )
        if chosen_key == "categorical_benchmark":
            palette_key = "paul_tol_muted"

    if grayscale_safe and chosen_key not in ("grayscale_print", "sequential_sweep"):
        notes.append("Grayscale-safe requested: enforce distinct line styles (solid/dash/dot) and marker shapes on every series.")

    dt_hint = (data_type or "").strip().lower()
    rec_templates = list(sc.get("recommended_templates", []))
    if dt_hint in ("band", "band_structure", "electronic_band", "band_dos", "band_pdos", "pdos", "dos_vertical"):
        rec_templates = ["tpl_dft_band", "tpl_dft_pdos_vertical"] + [
            t for t in rec_templates if t not in ("tpl_dft_band", "tpl_dft_pdos_vertical")
        ]
        notes.append(
            "Electronic structure paradigm: pair tpl_dft_band (k_ticks + symmetry guides) with "
            "tpl_dft_pdos_vertical (dos_narrow, hidden duplicate Y axis, focused in-gap X range) "
            "and assemble with compose --layout band_dos."
        )
    if dt_hint in ("mae_p90", "quantile_pair", "tail_risk", "dumbbell", "paired_delta"):
        rec_templates = ["tpl_dumbbell_delta"] + [t for t in rec_templates if t != "tpl_dumbbell_delta"]
        notes.append(
            "Data-form match: same-unit central-vs-tail pairs (e.g. MAE + P90) encode tail amplification "
            "more cleanly with sorted range-dumbbells (tpl_dumbbell_delta) than zero-anchored grouped bars."
        )

    colors = _resolve_palette_colors(theme_key, palette_key, themes, palettes)
    screen = screen_palette(colors, background="#FFFFFF", n_series=min(max(2, n_series), len(colors)))
    j_spec = journal_specs.get((journal or "nature").strip().lower(), journal_specs.get("nature", {}))
    tpl_first = (rec_templates or ["tpl_line_band"])[0]
    cmd = (
        f"pwsh -NoProfile -File $local init-preset {tpl_first} "
        f"--target {target} --theme {theme_key} --palette {palette_key} --out .\\fig_{chosen_key}.json"
    )

    return {
        "status": "ok",
        "scenario": chosen_key,
        "label_zh": sc.get("label_zh"),
        "when_to_use": sc.get("when_to_use"),
        "recommended_theme": theme_key,
        "recommended_palette": palette_key,
        "fallback_palettes": sc.get("fallback_palettes", []),
        "colors": colors[: max(2, min(n_series, len(colors)))],
        "recommended_templates": rec_templates,
        "encoding_rules": sc.get("encoding_rules", {}),
        "anti_patterns": sc.get("anti_patterns", []),
        "journal_layout_spec": j_spec,
        "palette_screen": screen,
        "notes": notes,
        "quick_command": cmd,
    }


def list_scenarios() -> Dict[str, Any]:
    rules = _load_json(SCENARIO_RULES_PATH)
    scenarios = rules.get("scenarios") or {}
    return {
        "status": "ok",
        "count": len(scenarios),
        "scenarios": {
            k: {
                "label_zh": v.get("label_zh"),
                "recommended_theme": v.get("recommended_theme"),
                "recommended_palette": v.get("recommended_palette"),
                "recommended_templates": v.get("recommended_templates"),
            }
            for k, v in scenarios.items()
        },
        "journal_layout_specs": rules.get("journal_layout_specs", {}),
        "entity_color_lock_defaults": rules.get("entity_color_lock_defaults", {}),
    }
