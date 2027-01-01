#!/usr/bin/env python3
"""Physics-intent & column-role inference engine for origin-sci-local (v1.7.0).

Pure Python stdlib (uses sibling data_adapter.py when given a file path):
1. Jointly analyzes table headers, numeric distribution fingerprints (range, sign,
   dynamic range max/min, monotonicity, paired y=x residual, piecewise kinks),
   and optional natural-language intent hints.
2. Classifies into 8 core physical scenes (+ general_scientific fallback):
   - band_pdos
   - dft_defect_formation
   - phonon_dispersion_phdos
   - mlip_parity
   - neb_pathway
   - arrhenius_transport
   - device_iv_transfer
   - md_rdf
3. Assigns every column an explicit semantic role (inspired by EditaPlot):
   x_domain | truth_anchor | primary_hero | baseline_peer | uncertainty_or_fit | reference_or_dropped
4. Emits a structured 4-line Physical Intent Brief, recommended template/theme/layout,
   axis/range suggestions, and anti-mechanical plotting warnings.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

LOCAL_ROOT = Path(__file__).resolve().parent.parent
SCENES_PATH = LOCAL_ROOT / "styles" / "physics_scenes.json"

_REF_COL_RE = re.compile(
    r"^(?:vbm\s*0?|ef\s*0?|e_?f|fermi|zero(?:_line)?|baseline|ref_?line|y\s*=\s*x|ideal\s*y\s*=\s*x|diagonal|identity|p90(?:_?ref)?|g\s*=\s*1|kguide\d*)$",
    re.IGNORECASE,
)
_DROP_AUX_COL_RE = re.compile(
    r"^(?:id|idx|index|frame|image_?idx|config_?id|weight|sample_?weight|split|tag|note|comment)$",
    re.IGNORECASE,
)


def is_aux_drop_column(hdr: str, all_headers: Sequence[str] = (), scene_id: str = "") -> bool:
    h_s = (hdr or "").strip()
    if not _DROP_AUX_COL_RE.match(h_s):
        return False
    if h_s.lower() == "id":
        if scene_id == "device_iv_transfer":
            return False
        if any(re.match(r"^(?:v_?[gdsb]|i_?[gsb]|gate|drain|source)(?:$|[_\s\-(])", str(oh).strip(), re.IGNORECASE) for oh in all_headers if str(oh).strip() != h_s):
            return False
    return True
_TRUTH_COL_RE = re.compile(
    r"(?:^|[_\s\-()\.])(?:dft|aimd|exp|experiment|experimental|truth|ground_?truth|reference|hse06|pbe|ccsd|qmc)(?:$|[_\s\-()\.\d])",
    re.IGNORECASE,
)
_UNC_FIT_COL_RE = re.compile(
    r"(?:(?:^|[_\s\-])(?:std|sd|err|error|sigma|ci|ci95|sem|upper|lower|lo|hi|fit|fitted|arrhenius|pchip|spline|smooth|resid|residual)(?:$|[_\s\-]))",
    re.IGNORECASE,
)
_HERO_COL_RE = re.compile(
    r"(?:^|[_\s\-()\.])(?:our|ours|proposed|hero|envelope|hull|convex_?hull|defect|v_?o|vo|hf[\s_-]*5d|dpa[\s_-]*3|les|soft_?mode)(?:$|[_\s\-()\.\d])",
    re.IGNORECASE,
)


def load_physics_scenes() -> Dict[str, Any]:
    with SCENES_PATH.open("r", encoding="utf-8-sig") as fh:
        return json.load(fh).get("scenes") or {}


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        fv = float(val)
        return fv if math.isfinite(fv) else None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "none", "null", "na", "n/a", "--"}:
        return None
    try:
        fv = float(s)
        return fv if math.isfinite(fv) else None
    except ValueError:
        return None


def _extract_unit(header: str) -> str:
    m = re.search(r"\(([^()]{1,24})\)", header or "")
    return m.group(1).strip() if m else ""


def _column_numeric_stats(values: Sequence[Any]) -> Dict[str, Any]:
    nums = [v for v in (_to_float(x) for x in values) if v is not None]
    if not nums:
        return {"numeric_count": 0, "is_numeric": False}
    vmin = min(nums)
    vmax = max(nums)
    pos = [v for v in nums if v > 0.0]
    neg = [v for v in nums if v < 0.0]
    pos_min = min(pos) if pos else None
    abs_nz = [abs(v) for v in nums if abs(v) > 0.0]
    abs_dyn_ratio = (max(abs_nz) / min(abs_nz)) if len(abs_nz) >= 2 and min(abs_nz) > 0.0 else None
    dyn_ratio = (vmax / pos_min) if (pos_min is not None and pos_min > 0.0 and vmax > 0.0) else abs_dyn_ratio
    is_mono_inc = len(nums) >= 2 and all(nums[i + 1] >= nums[i] - 1e-12 for i in range(len(nums) - 1))
    is_mono_dec = len(nums) >= 2 and all(nums[i + 1] <= nums[i] + 1e-12 for i in range(len(nums) - 1))
    return {
        "numeric_count": len(nums),
        "is_numeric": True,
        "min": round(vmin, 6),
        "max": round(vmax, 6),
        "has_negative": len(neg) > 0,
        "min_negative": round(min(neg), 6) if neg else None,
        "positive_min": pos_min,
        "dynamic_range_ratio": dyn_ratio,
        "monotonic": "increasing" if is_mono_inc else ("decreasing" if is_mono_dec else "non_monotonic"),
    }


def _paired_identity_metrics(xs: Sequence[float], ys: Sequence[float]) -> Optional[Dict[str, float]]:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    x_s = list(xs[:n])
    y_s = list(ys[:n])
    mean_x = sum(x_s) / n
    ss_tot = sum((a - mean_x) ** 2 for a in x_s)
    if ss_tot <= 1e-18:
        return None
    ss_res = sum((b - a) ** 2 for a, b in zip(x_s, y_s))
    r2_id = 1.0 - ss_res / ss_tot
    span_x = max(x_s) - min(x_s)
    span_y = max(y_s) - min(y_s)
    mae = sum(abs(b - a) for a, b in zip(x_s, y_s)) / n
    rmse = math.sqrt(ss_res / n)
    return {
        "r2_identity": round(r2_id, 4),
        "span_ratio": round(span_y / max(span_x, 1e-12), 4),
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
    }


def _count_piecewise_lower_hull_kinks(xs: Sequence[float], ys_list: List[Sequence[float]]) -> int:
    """Count charge-state winner switches along the lower envelope of multiple series."""
    if len(xs) < 3 or len(ys_list) < 2:
        return 0
    winners: List[int] = []
    for i in range(len(xs)):
        vals = [(ys[i], idx) for idx, ys in enumerate(ys_list) if i < len(ys)]
        if vals:
            winners.append(min(vals, key=lambda t: t[0])[1])
    kinks = 0
    for i in range(1, len(winners)):
        if winners[i] != winners[i - 1]:
            kinks += 1
    return kinks


def _score_scenes(
    headers: List[str],
    col_stats: List[Dict[str, Any]],
    col_nums: List[List[float]],
    intent_hint: str,
    format_detected: str,
    table_rows: Optional[List[List[Any]]] = None,
) -> Tuple[str, float, List[str], Dict[str, Any]]:
    h_low = [h.strip().lower() for h in headers]
    h_join = " | ".join(h_low)
    hint_low = (intent_hint or "").strip().lower()
    combined = f"{h_join} || {hint_low}"

    scores: Dict[str, float] = {
        "band_pdos": 0.0,
        "dft_defect_formation": 0.0,
        "phonon_dispersion_phdos": 0.0,
        "mlip_parity": 0.0,
        "neb_pathway": 0.0,
        "arrhenius_transport": 0.0,
        "device_iv_transfer": 0.0,
        "md_rdf": 0.0,
        "paired_dumbbell_delta": 0.0,
        "ablation_forest_ci": 0.0,
        "f4p_categorical_benchmark": 0.0,
        "f4p_composition_breakdown": 0.0,
        "f4p_radar_profile": 0.0,
        "matrix_correlation_heatmap": 0.0,
        "distribution_raincloud_violin": 0.0,
        "multidim_bubble_pareto": 0.0,
        "catalysis_free_energy_or_volcano": 0.0,
    }
    reasons: Dict[str, List[str]] = {k: [] for k in scores}
    extra: Dict[str, Any] = {}

    x_hdr = h_low[0] if h_low else ""
    y_hdrs = h_low[1:] if len(h_low) > 1 else []
    x_st = col_stats[0] if col_stats else {}

    # 1. Phonon dispersion + PhDOS
    if any(tok in combined for tok in ("phonon", "phdos", "声子", "虚频", "软模", "thz", "cm^-1", "cm-1")):
        scores["phonon_dispersion_phdos"] += 4.5
        reasons["phonon_dispersion_phdos"].append("Header/intent matches phonon frequency or PhDOS keywords.")
    if any(tok in combined for tok in ("thz", "cm^-1", "cm-1")) and any(st.get("has_negative") for st in col_stats[1:]):
        scores["phonon_dispersion_phdos"] += 2.5
        reasons["phonon_dispersion_phdos"].append("Detected negative frequency values (imaginary/soft modes).")

    # 1b. Auto-detect k + VB/CB/*_up/*_dn band table without prompt keywords
    if x_st.get("is_numeric") and x_hdr in ("k", "k_dist", "kpath", "k_path", "k (1/a)", "q"):
        if sum(1 for yh in y_hdrs if re.search(r"(?:^|[_\s\-])(vb\d*|cb\d*|band\d*|eig\d*|up|dn|down)(?:$|[_\s\-])", yh)) >= 2:
            scores["band_pdos"] += 5.2
            reasons["band_pdos"].append("Numeric k-axis paired with VB/CB or spin-polarized band columns.")

    # 2. Electronic Band + PDOS
    if any(tok in combined for tok in ("pdos", "tdos", "dos", "band_structure", "band structure", "k-path", "k_path", "kpath", "能带", "态密度", "o 2p", "hf 5d")):
        scores["band_pdos"] += 4.0
        reasons["band_pdos"].append("Header/intent matches electronic band / DOS / orbital PDOS.")
    if any(tok in x_hdr for tok in ("k_path", "k-path", "kpath", "k_dist", "e - e_vbm", "e-e_vbm", "e_f", "dos")):
        if any(tok in combined for tok in ("dos", "pdos", "band", "vbm", "2p", "5d", "3d", "能带", "态密度")):
            scores["band_pdos"] += 2.5
            reasons["band_pdos"].append(f"Primary axis '{headers[0]}' matches electronic structure coordinate.")
    if scores["phonon_dispersion_phdos"] >= 4.5:
        scores["band_pdos"] -= 2.0  # Phonon takes precedence over electronic band when THz/phonon is explicit

    # 3. Charged defect formation energy E_f(q, E_F)
    if any(tok in combined for tok in ("formation energy", "defect formation", "e_f(", "ef(q", "形成能", "电荷态", "转变能级", "transition level", "vo2+", "vo+", "vo0", "vo²⁺", "vo⁺", "vo⁰", "q=+2", "q=+1", "q=0")):
        scores["dft_defect_formation"] += 4.5
        reasons["dft_defect_formation"].append("Header/intent matches charged defect formation energy E_f(q, E_F).")
    if ("e_f" in x_hdr or "fermi" in x_hdr or "vbm" in x_hdr) and len(col_nums) >= 3:
        kinks = _count_piecewise_lower_hull_kinks(col_nums[0], col_nums[1:])
        if kinks >= 1:
            scores["dft_defect_formation"] += 3.0
            reasons["dft_defect_formation"].append(f"Detected {kinks} lower-envelope charge-state transition kink(s) along E_F.")
            extra["defect_transition_kinks"] = kinks
        if x_st.get("is_numeric") and -0.2 <= float(x_st.get("min", -1.0)) <= 0.2 and 0.5 <= float(x_st.get("max", 0.0)) <= 10.0:
            extra["inferred_band_gap_ev"] = round(float(x_st["max"]), 3)

    # 4. MLIP vs DFT Parity
    if any(tok in combined for tok in ("parity", "对角", "predicted vs", "mlip vs dft", "dft vs mlip", "y=x")):
        scores["mlip_parity"] += 4.5
        reasons["mlip_parity"].append("Header/intent explicitly requests DFT vs MLIP parity validation.")
    if len(col_nums) >= 2 and col_nums[0] and col_nums[1]:
        x_has_ref = bool(_TRUTH_COL_RE.search(headers[0])) or "true" in x_hdr or "ref" in x_hdr
        y_has_pred = any(
            tok in yh for yh in y_hdrs for tok in ("mlip", "mlp", "pred", "dpa", "mace", "nep", "chgnet", "deepmd", "nequip", "mattersim", "orb", "model", "nn", "u8", "u9", "baseline")
        )
        pm = _paired_identity_metrics(col_nums[0], col_nums[1])
        if pm is not None:
            extra["parity_metrics"] = pm
        if x_has_ref and y_has_pred:
            scores["mlip_parity"] += 4.0
            reasons["mlip_parity"].append(f"Paired reference X ('{headers[0]}') vs predicted Y columns detected.")
        if pm is not None and pm["r2_identity"] >= 0.85 and 0.7 <= pm["span_ratio"] <= 1.35:
            if x_has_ref or y_has_pred or _extract_unit(headers[0]) == _extract_unit(headers[1]):
                scores["mlip_parity"] += 2.0
                reasons["mlip_parity"].append(f"Strong y=x identity correlation (R2_id={pm['r2_identity']}, MAE={pm['mae']}).")

    # 4b. Detect regular 2D Cartesian (X, Y, Z) long-format grid before 1D pathway rules
    is_long_2d_grid = False
    if len(headers) == 3 and len(col_nums) == 3 and all(len(cn) >= 6 for cn in col_nums) and len(col_nums[0]) == len(col_nums[1]) == len(col_nums[2]):
        ux = sorted(set(round(v, 8) for v in col_nums[0]))
        uy = sorted(set(round(v, 8) for v in col_nums[1]))
        pairs_xy = set((round(a, 8), round(b, 8)) for a, b in zip(col_nums[0], col_nums[1]))
        if len(ux) >= 2 and len(uy) >= 2 and len(pairs_xy) == len(col_nums[0]) and len(ux) * len(uy) == len(col_nums[0]):
            is_long_2d_grid = True
            extra["is_long_2d_grid"] = True
            extra["force_mode"] = "matrix_heatmap"
            scores["matrix_correlation_heatmap"] += 6.8
            reasons["matrix_correlation_heatmap"].append(f"Detected {len(ux)}x{len(uy)} regular 2D (X, Y, Z) grid table; auto-pivoting to 2D heatmap.")

    # 5. NEB / Migration pathway (requires vasp_neb OR non-grid numeric X coordinate, never categorical or 2D grid rows)
    if not is_long_2d_grid and (format_detected == "vasp_neb" or (x_st.get("is_numeric", True) and any(tok in combined for tok in ("neb", "reaction coord", "reaction_coord", "migration", "barrier", "saddle", "势垒", "迁移", "过渡态", "mep")))):
        scores["neb_pathway"] += 5.0
        reasons["neb_pathway"].append("Detected VASP NEB format or reaction-coordinate migration barrier keywords.")
    if x_st.get("is_numeric") and -0.05 <= float(x_st.get("min", -1.0)) <= 0.05 and 0.95 <= float(x_st.get("max", 0.0)) <= 1.05:
        if any("energy" in yh or "e (" in yh or "barrier" in yh for yh in y_hdrs):
            scores["neb_pathway"] += 1.5
            reasons["neb_pathway"].append("Normalized [0, 1] reaction coordinate paired with energy columns.")

    # 6. Arrhenius thermal transport
    if any(tok in combined for tok in ("arrhenius", "1000/t", "1/t", "inv_t", "diffusiv", "conductivity", "扩散", "电导", "阿伦尼乌斯", "激活能")):
        scores["arrhenius_transport"] += 4.5
        reasons["arrhenius_transport"].append("Header/intent matches Arrhenius 1000/T transport/diffusivity.")
    if any(tok in x_hdr for tok in ("1000/t", "1/t", "inv_t", "k^-1", "k-1")):
        scores["arrhenius_transport"] += 2.5
        reasons["arrhenius_transport"].append(f"Inverse-temperature X axis ('{headers[0]}') detected.")
    for st in col_stats[1:]:
        dr = st.get("dynamic_range_ratio")
        if dr is not None and dr >= 100.0 and scores["arrhenius_transport"] > 0:
            scores["arrhenius_transport"] += 1.5
            reasons["arrhenius_transport"].append(f"Y observable spans {dr:.1e}x dynamic range (requires log10).")
            break

    # 7. Semiconductor device I_DS-V_GS / I_DS-V_DS
    has_gate = any(tok in x_hdr for tok in ("v_gs", "vgs", "v_g", "vg", "gate", "v_ds", "vds", "v_d", "vd", "drain"))
    has_curr = any(
        any(tok in yh for tok in ("i_ds", "ids", "i_d", "id (", "drain current", "current", "g_m", "gm"))
        or bool(re.search(r"(?:^|[_\s\-])(id\d*|ids\d*|ig\d*|is\d*)(?:$|[_\s\-(])", yh))
        for yh in y_hdrs
    )
    if any(tok in combined for tok in ("transfer", "subthreshold", "mosfet", "fet", "i_ds", "ids", "v_gs", "vgs", "转移特性", "亚阈值", "器件")):
        scores["device_iv_transfer"] += 4.5
        reasons["device_iv_transfer"].append("Header/intent matches semiconductor I-V transfer/output characteristics.")
    if has_gate and has_curr:
        scores["device_iv_transfer"] += 3.8
        reasons["device_iv_transfer"].append("Gate/drain voltage X paired with drain-current/transconductance Y.")
    max_curr_dr = max(
        (float(st["dynamic_range_ratio"]) for st in col_stats[1:] if st.get("dynamic_range_ratio") is not None),
        default=1.0,
    )
    if max_curr_dr >= 1e3 and scores["device_iv_transfer"] > 0:
        scores["device_iv_transfer"] += 2.0
        reasons["device_iv_transfer"].append(f"Current spans >=10^3 dynamic range ({max_curr_dr:.1e}x); log10 Y required for subthreshold region.")
        extra["max_current_dynamic_range"] = max_curr_dr

    # 8. MD RDF g(r)
    has_gr_pat = bool(re.search(r"\bg(?:_[a-z0-9\-]+)?\s*\(\s*r\s*\)", combined))
    if format_detected == "lammps_rdf" or has_gr_pat or any(tok in combined for tok in ("rdf", "g(r)", "g_1(r)", "pair correlation", "radial distribution", "径向分布")):
        scores["md_rdf"] += 5.0
        reasons["md_rdf"].append("Detected LAMMPS RDF format or g(r) pair-correlation keywords.")
    if x_hdr in ("r", "r (a)", "r (å)", "r(a)", "r(å)", "distance", "pair distance") and (has_gr_pat or any("g(" in yh or "rdf" in yh for yh in y_hdrs)):
        scores["md_rdf"] += 2.5
        reasons["md_rdf"].append("Pair distance r paired with g(r) intensity.")

    # 9-17. Extended Cross-Science & figures4papers Statistical/Benchmark Scenes (v1.10.1 Adversarial-Hardened)
    n_cols = len(headers)
    n_rows = len(table_rows) if table_rows is not None else max((len(x) for x in col_nums), default=0)
    col0_is_cat = bool(n_cols >= 2 and col_stats and not col_stats[0].get("is_numeric", True) and n_rows >= 2)
    num_idxs = [i for i in range(1 if col0_is_cat else 0, min(n_cols, len(col_stats))) if col_stats[i].get("is_numeric")]
    cat_vals_col0 = [str(r[0]).strip() for r in (table_rows or []) if r and str(r[0]).strip()] if col0_is_cat else []
    uniq_col0 = set(cat_vals_col0)
    has_repeated_groups = bool(col0_is_cat and len(cat_vals_col0) >= 6 and 2 <= len(uniq_col0) <= len(cat_vals_col0) // 2)

    # 9. Ablation / Heterogeneity / Event-Study 95% CI Forest Plot (figures4papers statistical rule)
    if any(tok in combined for tok in ("forest", "heterogeneity", "event study", "event-study", "coefficient plot", "95% ci", "odds ratio", "hazard ratio", "异质性", "回归系数", "事件研究", "动态效应", "森林图", "置信区间", "did")):
        scores["ablation_forest_ci"] += 5.2
        reasons["ablation_forest_ci"].append("Intent/headers match coefficient / event-study / 95% CI plot (figures4papers rule).")
    has_ci_lh = any(re.search(r"(?:^|[_\s\-])(ci_?lo(?:w)?|lower|lo_?95|min_?ci)(?:$|[_\s\-])", h) for h in h_low) and any(
        re.search(r"(?:^|[_\s\-])(ci_?hi(?:gh)?|upper|hi_?95|max_?ci)(?:$|[_\s\-])", h) for h in h_low
    )
    has_est_se = any(re.search(r"(?:^|[_\s\-])(est|estimate|coef|beta|effect|bias)(?:$|[_\s\-])", h) for h in h_low) and any(
        re.search(r"(?:^|[_\s\-])(se|sd|std|err|error|ci|ci95)(?:$|[_\s\-])", h) for h in h_low
    )
    if (col0_is_cat or any(k in x_hdr for k in ("event_time", "rel_time", "period", "lag", "lead"))) and (has_ci_lh or has_est_se):
        scores["ablation_forest_ci"] += 5.8
        reasons["ablation_forest_ci"].append("Rows paired with point estimate + CI/SE interval columns.")

    # 10. Volcano & Free-Energy Step Diagram (zero-jargon structural detection!)
    has_volcano_cols = any(k in h_join for k in ("log2fc", "logfc", "fold_change", "foldchange")) and any(
        k in h_join for k in ("pval", "p_val", "pvalue", "padj", "p_adj", "fdr", "qval", "neg_log10_p")
    )
    has_step_intermediates = bool(
        col0_is_cat
        and (
            sum(1 for cv in cat_vals_col0 if ("*" in cv or "(g)" in cv.lower() or cv.upper() in ("IS", "TS", "FS", "IM1", "IM2"))) >= 2
            or any(tok in x_hdr for tok in ("reaction coord", "step", "intermediate", "pathway", "state", "反应坐标", "中间态", "台阶"))
        )
        and any(tok in combined for tok in ("ev", "energy", "gibbs", "dg", "台阶", "自由能", "中间态", "reaction"))
    )
    if has_volcano_cols:
        scores["catalysis_free_energy_or_volcano"] += 6.8
        extra["force_mode"] = "volcano_plot"
        reasons["catalysis_free_energy_or_volcano"].append("Detected log2FC + p-value/FDR volcano table structure.")
    if has_step_intermediates or any(tok in combined for tok in ("free energy", "gibbs", "energy step", "volcano", "sabatier", "自由能", "台阶图", "决速步", "火山图")):
        scores["catalysis_free_energy_or_volcano"] += 6.2 if has_step_intermediates else 5.2
        if has_step_intermediates:
            extra["force_mode"] = "free_energy_diagram"
        reasons["catalysis_free_energy_or_volcano"].append("Detected discrete reaction intermediates / free-energy step or volcano intent.")

    # 11. Statistical Distribution: Long-format repeated groups OR Wide-format replicate samples
    is_sample_id_col0 = bool(
        col0_is_cat
        and n_rows >= 5
        and (
            any(k in x_hdr for k in ("sample", "rep", "replicate", "seed", "trial", "run", "fold", "device", "dev_id", "chip", "die", "wafer", "cell", "样本", "器件", "芯片"))
            or all(re.match(r"^(?:s|rep|r|run|id|sample|d|dev|device|chip|die|cell)[_\-]?\d+$", cv.lower()) for cv in cat_vals_col0[:6])
        )
    )
    if has_repeated_groups:
        scores["distribution_raincloud_violin"] += 6.4
        reasons["distribution_raincloud_violin"].append(f"Long-format replicate table ({len(cat_vals_col0)} rows across {len(uniq_col0)} repeated groups).")
    if is_sample_id_col0 and (len(num_idxs) >= 2) and (n_rows >= 6 or any(k in combined for k in ("分布", "distribution", "violin", "box", "spread", "波动"))):
        scores["distribution_raincloud_violin"] += 6.0
        reasons["distribution_raincloud_violin"].append(f"Wide-format replicate sample rows ({n_rows} samples x {len(num_idxs)} groups).")
    if any(tok in combined for tok in ("violin", "raincloud", "boxplot", "box_jitter", "小提琴", "雨云图", "箱线图", "样本分布", "误差分布")):
        scores["distribution_raincloud_violin"] += 5.4
        reasons["distribution_raincloud_violin"].append("Intent matches group distribution violin/raincloud/box-jitter plot.")

    # 12. 4D Bubble & Pareto Frontier: detect heterogeneous cost + score + size columns WITHOUT requiring bubble keyword!
    has_cost_col = any(re.search(r"(latency|time|ms\b|s/step|flops|gflops|tflops|cost|price|energy_cost|delay|延迟|耗时|算力)", h) for h in h_low)
    has_score_col = any(re.search(r"(acc|accuracy|f1|auroc|auc|bleu|rouge|score|perf|mae|rmse|pct|精度|准确率|得分)", h) for h in h_low)
    has_size_col = any(re.search(r"(param|params|size|mem|memory|vram|mb\b|gb\b|weight|参数量|体积|显存)", h) for h in h_low)
    if col0_is_cat and len(num_idxs) in (3, 4) and has_cost_col and has_score_col and has_size_col:
        scores["multidim_bubble_pareto"] += 6.5
        reasons["multidim_bubble_pareto"].append("Categorical models with heterogeneous (Cost/Latency, Score/Accuracy, Size/Params) columns -> 4D Pareto Bubble.")
    if any(tok in combined for tok in ("bubble", "pareto", "4d scatter", "气泡图", "帕累托", "精度延迟", "算力权衡")):
        scores["multidim_bubble_pareto"] += 5.4
        reasons["multidim_bubble_pareto"].append("Intent matches 4D performance-cost-size bubble / Pareto frontier.")

    # 13. Radar Multi-Metric Capability Profile (recognizes natural 多维度/综合能力/全面对比 + >=4 dimensions)
    has_multidim_phrase = any(tok in combined for tok in ("radar", "spider", "雷达图", "蛛网图", "多维", "综合能力", "能力画像", "全面对比", "各维度", "multi-dimension", "holistic", "capability profile"))
    if any(tok in combined for tok in ("radar", "spider", "雷达图", "蛛网图")):
        scores["f4p_radar_profile"] += 5.8
        reasons["f4p_radar_profile"].append("Explicit radar/spider capability profile requested.")
    elif col0_is_cat and has_multidim_phrase and (n_rows >= 4 or len(num_idxs) >= 4):
        scores["f4p_radar_profile"] += 5.4
        reasons["f4p_radar_profile"].append("Multi-dimensional capability table (>=4 dimensions) with holistic/multi-dim comparison intent.")
    elif (
        col0_is_cat
        and 4 <= n_rows <= 10
        and len(num_idxs) >= 2
        and not has_repeated_groups
        and not is_sample_id_col0
        and sum(
            1
            for cv in cat_vals_col0
            if any(
                kw in cv.lower()
                for kw in (
                    "acc", "speed", "fps", "mem", "robust", "energy", "efficien", "precis",
                    "recall", "f1", "latenc", "through", "qualit", "safet", "stabil", "generaliz",
                    "scalab", "cost", "精度", "速度", "显存", "鲁棒", "能耗", "效率", "稳定", "泛化",
                )
            )
        ) >= 3
    ):
        scores["f4p_radar_profile"] += 5.1
        reasons["f4p_radar_profile"].append("Detected >=4 orthogonal capability/evaluation spokes across multiple models -> Radar profile.")

    # 14. Paired Before/After or DFT-vs-Model Error Cancellation Dumbbell
    if any(tok in combined for tok in ("dumbbell", "before after", "before/after", "error cancellation", "paired delta", "哑铃图", "前后对比", "配对差值", "误差抵消", "误差拆解")):
        scores["paired_dumbbell_delta"] += 5.2
        reasons["paired_dumbbell_delta"].append("Intent/headers match paired before/after or error-cancellation dumbbell plot.")
    if col0_is_cat and not has_repeated_groups and not is_sample_id_col0 and not has_step_intermediates and not has_volcano_cols and len(num_idxs) == 2 and not (has_ci_lh or has_est_se) and 2 <= n_rows <= 25:
        h1, h2 = h_low[num_idxs[0]], h_low[num_idxs[1]]
        paired_kw = any(k in f"{h1} {h2}" for k in ("before", "after", "dft", "model", "apparent", "baseline", "ours", "proposed", "pre", "post", "init", "final"))
        scores["paired_dumbbell_delta"] += 4.6 if paired_kw else 3.6
        reasons["paired_dumbbell_delta"].append(f"Categorical items ({n_rows}) with 2 paired state columns ({headers[num_idxs[0]]!r} vs {headers[num_idxs[1]]!r}).")

    # 15. Composition Breakdown (100% / Stacked Bar)
    if any(tok in combined for tok in ("composition", "100% stacked", "stacked bar", "proportion", "breakdown", "构成图", "占比", "组分分解", "堆叠柱")):
        scores["f4p_composition_breakdown"] += 4.8
        reasons["f4p_composition_breakdown"].append("Intent/headers match part-to-whole composition breakdown.")
    if col0_is_cat and not has_repeated_groups and len(num_idxs) >= 2 and table_rows:
        r_sums = []
        non_neg = True
        for r in table_rows:
            vs = [_to_float(r[ci]) for ci in num_idxs if ci < len(r)]
            if len(vs) == len(num_idxs) and all(v is not None for v in vs):
                fvs = [float(v) for v in vs if v is not None]
                if any(v < -1e-6 for v in fvs):
                    non_neg = False
                r_sums.append(sum(fvs))
        if non_neg and len(r_sums) >= 2 and (all(97.5 <= s <= 102.5 for s in r_sums) or all(0.975 <= s <= 1.025 for s in r_sums)):
            scores["f4p_composition_breakdown"] += 5.6
            reasons["f4p_composition_breakdown"].append("Categorical row sums equal 100% / 1.0 across non-negative component columns.")

    # 16. 2D Matrix / Correlation / Confusion / Attention Heatmap
    if any(tok in combined for tok in ("heatmap", "confusion matrix", "correlation matrix", "attention matrix", "error matrix", "热图", "热力图", "混淆矩阵", "相关性矩阵", "注意力矩阵", "误差矩阵")):
        scores["matrix_correlation_heatmap"] += 5.4
        reasons["matrix_correlation_heatmap"].append("Intent/headers match 2D matrix/correlation/confusion heatmap.")
    if col0_is_cat and len(num_idxs) >= 3 and n_rows == len(num_idxs) and table_rows:
        rl = [str(r[0]).strip().lower() for r in table_rows if r]
        cl = [h_low[i] for i in num_idxs]
        if rl == cl:
            scores["matrix_correlation_heatmap"] += 5.8
            reasons["matrix_correlation_heatmap"].append(f"Symmetric {n_rows}x{n_rows} labeled matrix detected.")

    # 17. Categorical Multi-Method Quantitative Benchmark Bar
    if any(tok in combined for tok in ("grouped bar", "bar chart", "benchmark", "sota", "ablation bar", "对比柱状图", "柱状图", "多方法对比", "基准测试")):
        scores["f4p_categorical_benchmark"] += 4.2
        reasons["f4p_categorical_benchmark"].append("Intent/headers match figures4papers quantitative grouped bar benchmark.")
    if (
        col0_is_cat
        and len(num_idxs) >= 3
        and not (has_ci_lh or has_est_se or has_volcano_cols or has_step_intermediates or has_repeated_groups or is_sample_id_col0)
        and not (has_cost_col and has_score_col and has_size_col)
        and 2 <= n_rows <= 30
    ):
        scores["f4p_categorical_benchmark"] += 3.9
        reasons["f4p_categorical_benchmark"].append(f"Categorical table ({n_rows} categories x {len(num_idxs)} series) matches grouped benchmark comparison.")

    # 18. Spectroscopy & Diffraction: XPS (reversed Binding Energy) & Multi-Sample XRD/Raman/FTIR Waterfall
    is_xps_be = any(k in x_hdr for k in ("binding energy", "binding_energy", "be (ev)", "be_ev", "e_b")) or any(
        k in combined for k in ("xps", "shirley", "tougaard", "core level", "core-level", "hf4f", "hf 4f", "o1s", "o 1s", "si2p", "结合能", "分峰")
    )
    is_xrd_vib = any(k in x_hdr for k in ("2theta", "2-theta", "two_theta", "2θ", "raman shift", "wavenumber")) or any(
        k in combined for k in ("xrd", "diffraction", "raman", "ftir", "衍射", "拉曼", "红外")
    )
    if x_st.get("is_numeric") and is_xps_be:
        scores.setdefault("xps_raman_xrd_spectra", 0.0)
        reasons.setdefault("xps_raman_xrd_spectra", [])
        scores["xps_raman_xrd_spectra"] += 6.6
        extra["spectra_subtype"] = "xps"
        reasons["xps_raman_xrd_spectra"].append("XPS Binding Energy spectrum detected (enforcing reversed high-to-low eV X axis and peak/envelope styling).")
    elif x_st.get("is_numeric") and is_xrd_vib:
        scores.setdefault("xps_raman_xrd_spectra", 0.0)
        reasons.setdefault("xps_raman_xrd_spectra", [])
        scores["xps_raman_xrd_spectra"] += 6.3
        extra["spectra_subtype"] = "waterfall" if len(num_idxs) >= 3 else "single_spectrum"
        reasons["xps_raman_xrd_spectra"].append("XRD / Raman / FTIR spectrum table detected (auto-stacking multi-sample curves when >=2 traces).")

    # 19. EIS Nyquist Impedance (-Z'' vs Z', even when col 0 is Frequency!)
    z_re_i = next((i for i, h in enumerate(h_low) if any(k in h for k in ("z_real", "zreal", "z_re", "re(z)", "z' (", "z'(")) or re.search(r"(?:^|[_\s])z'(?:$|[_\s(])", h)), None)
    z_im_i = next((i for i, h in enumerate(h_low) if any(k in h for k in ("z_imag", "zimag", "z_im", "im(z)", "z''", "-z''"))), None)
    if (z_re_i is not None and z_im_i is not None and z_re_i != z_im_i) or any(k in combined for k in ("nyquist", "阻抗半圆")):
        scores.setdefault("eis_nyquist_impedance", 0.0)
        reasons.setdefault("eis_nyquist_impedance", [])
        scores["eis_nyquist_impedance"] += 6.7
        if z_re_i is not None and z_im_i is not None:
            extra["z_real_idx"] = z_re_i
            extra["z_imag_idx"] = z_im_i
        reasons["eis_nyquist_impedance"].append("Detected paired Z_real and Z_imag impedance columns -> 1:1 isometric EIS Nyquist plot.")

    # 20. Ferroelectric P-E / Dielectric C-V / Memristor Closed Hysteresis Loop
    if col_nums and len(col_nums[0]) >= 7 and len(col_nums) >= 2 and x_st.get("is_numeric"):
        xs0 = col_nums[0]
        x_span0 = max(xs0) - min(xs0)
        dxs = [xs0[i + 1] - xs0[i] for i in range(len(xs0) - 1) if abs(xs0[i + 1] - xs0[i]) > 1e-9]
        reversals = sum(1 for i in range(len(dxs) - 1) if dxs[i] * dxs[i + 1] < 0)
        crosses_zero = (min(xs0) < -0.15 * x_span0) and (max(xs0) > 0.15 * x_span0)
        has_fe_hdr = any(k in combined for k in ("hysteresis", "ferroelectric", "uc/cm", "μc/cm", "mv/cm", "kv/cm", "polar", "p-e", "c-v", "铁电", "回滞", "电滞", "极化"))
        if x_span0 > 0 and reversals >= 2 and crosses_zero and (has_fe_hdr or abs(xs0[-1] - xs0[0]) <= 0.25 * x_span0):
            scores.setdefault("ferroelectric_cv_hysteresis", 0.0)
            reasons.setdefault("ferroelectric_cv_hysteresis", [])
            scores["ferroelectric_cv_hysteresis"] += 6.6 if has_fe_hdr else 5.4
            extra["loop_reversals"] = reversals
            reasons["ferroelectric_cv_hysteresis"].append(f"Detected bidirectional cyclic sweep ({reversals} direction reversals crossing zero) -> closed hysteresis loop.")

    best_scene = max(scores, key=lambda k: scores[k])
    best_score = scores[best_scene]
    if best_score < 3.0:
        return "general_scientific", 0.45, ["No domain-specific physical signature exceeded threshold; falling back to general_scientific."], extra
    conf = round(min(0.99, 0.55 + 0.07 * best_score), 2)
    return best_scene, conf, reasons[best_scene], extra


def classify_column_roles(
    headers: List[str],
    col_stats: List[Dict[str, Any]],
    scene_id: str,
) -> List[Dict[str, Any]]:
    """Classify each column into an explicit scientific plotting role."""
    roles: List[Dict[str, Any]] = []
    x_assigned = False
    hero_assigned = False

    for idx, hdr in enumerate(headers):
        h_clean = hdr.strip()
        h_low = h_clean.lower()
        st = col_stats[idx] if idx < len(col_stats) else {"is_numeric": False}
        unit = _extract_unit(h_clean)

        if is_aux_drop_column(h_clean, headers, scene_id):
            role = "reference_or_dropped"
            action = "Auxiliary index/metadata column: keep out of plot."
        elif not x_assigned:
            role = "x_domain"
            x_assigned = True
            action = "Bind as primary X axis (or shared Energy Y axis for vertical PDOS)."
        elif _REF_COL_RE.match(h_clean):
            role = "reference_or_dropped"
            action = "Draw as dashed guide with meta.skip_legend=true, or keep out of plot."
        elif _UNC_FIT_COL_RE.search(h_clean):
            role = "uncertainty_or_fit"
            action = "Bind as y_err band or smooth markerless fit line (do not mix with raw symbols)."
        elif _TRUTH_COL_RE.search(h_clean) and scene_id not in ("band_pdos", "dft_defect_formation"):
            role = "truth_anchor"
            action = "Lock to pure black #000000 open-circle reference anchor."
        elif (not hero_assigned) and (
            _HERO_COL_RE.search(h_clean)
            or (scene_id == "dft_defect_formation" and any(t in h_low for t in ("env", "hull", "min")))
            or (scene_id == "mlip_parity" and idx == 1)
        ):
            role = "primary_hero"
            hero_assigned = True
            action = "Render as foreground physical hero with bold stroke / high-contrast accent color."
        else:
            role = "baseline_peer"
            action = "Render as comparison peer / secondary orbital / metastable charge state."

        roles.append({
            "column": h_clean,
            "index": idx,
            "role": role,
            "unit_hint": unit,
            "plot_action": action,
            "stats": {
                k: st.get(k)
                for k in ("numeric_count", "min", "max", "has_negative", "dynamic_range_ratio", "monotonic")
                if k in st
            },
        })

    # Promote first baseline_peer to primary_hero if no explicit hero was matched
    if not hero_assigned:
        for item in roles:
            if item["role"] == "baseline_peer":
                item["role"] = "primary_hero"
                item["plot_action"] = "Promoted to primary foreground observable (no explicit hero column name)."
                break

    return roles


def analyze_physics_intent(
    source: Optional[Union[Path, str, List[str]]] = None,
    *,
    rows: Optional[List[List[Any]]] = None,
    intent_hint: str = "",
    journal: str = "nature",
    sheet: Optional[str] = None,
) -> Dict[str, Any]:
    """Infer physical scene, column semantic roles, 52-mode/figures4papers matches, and 4-line Physical Intent Brief."""
    format_detected = "in_memory"
    source_label = "<query_only>" if source is None else "<in_memory>"
    if source is None:
        headers = []
        table_rows = list(rows or [])
    elif isinstance(source, (Path, str)) and str(source).strip():
        if str(LOCAL_ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
        import data_adapter  # type: ignore

        ing = data_adapter.ingest_table(Path(source), sheet=sheet)
        headers = list(ing["headers"])
        table_rows = list(ing["rows"])
        format_detected = str(ing.get("format") or "csv")
        source_label = str(ing.get("source") or source)
    else:
        headers = [str(h) for h in source]
        table_rows = list(rows or [])

    col_values: List[List[Any]] = [[] for _ in headers]
    for r in table_rows:
        for ci in range(len(headers)):
            if ci < len(r):
                col_values[ci].append(r[ci])
    col_stats = [_column_numeric_stats(vals) for vals in col_values]
    col_nums = [[v for v in (_to_float(x) for x in vals) if v is not None] for vals in col_values]

    scene_id, confidence, evidence, extra = _score_scenes(
        headers, col_stats, col_nums, intent_hint, format_detected, table_rows=table_rows
    )
    scenes = load_physics_scenes()
    scene_spec = scenes.get(scene_id) or scenes["general_scientific"]
    col_roles = classify_column_roles(headers, col_stats, scene_id)

    hero_cols = [c["column"] for c in col_roles if c["role"] == "primary_hero"]
    truth_cols = [c["column"] for c in col_roles if c["role"] == "truth_anchor"]
    ref_cols = [c["column"] for c in col_roles if c["role"] == "reference_or_dropped"]

    axis_suggestions: Dict[str, Any] = {}
    anti_warnings: List[str] = list(scene_spec.get("anti_patterns") or [])

    if scene_id == "dft_defect_formation":
        eg = extra.get("inferred_band_gap_ev")
        if eg is not None:
            axis_suggestions["x_limits"] = [0.0, eg]
            axis_suggestions["band_gap_ev"] = eg
        if not any("env" in c["column"].lower() or "hull" in c["column"].lower() for c in col_roles):
            anti_warnings.append("No explicit Envelope/Convex Hull column detected: compute thermodynamic lower envelope and demote metastable charge-state extensions to dashed lines.")
    elif scene_id == "phonon_dispersion_phdos":
        neg_mins = [st["min_negative"] for st in col_stats[1:] if st.get("min_negative") is not None]
        if neg_mins:
            lo_neg = min(neg_mins)
            axis_suggestions["y_min_preserve_imaginary"] = round(lo_neg * 1.15 - 0.1, 2)
            anti_warnings.append(f"Detected imaginary phonon modes down to {lo_neg:g}; keep Y axis lower limit <= {axis_suggestions['y_min_preserve_imaginary']} and highlight soft-mode region.")
    elif scene_id == "mlip_parity":
        all_xy = [v for nums in col_nums[:2] for v in nums]
        if all_xy:
            lo, hi = min(all_xy), max(all_xy)
            pad = max(1e-6, 0.04 * (hi - lo))
            sym = [round(lo - pad, 4), round(hi + pad, 4)]
            axis_suggestions["symmetric_xy_limits"] = sym
            axis_suggestions["equal_aspect_1_to_1"] = True
        if extra.get("parity_metrics"):
            axis_suggestions["computed_parity_metrics"] = extra["parity_metrics"]
    elif scene_id == "arrhenius_transport":
        axis_suggestions["y_scale"] = "log10"
        axis_suggestions["separate_obs_and_fit"] = True
    elif scene_id == "device_iv_transfer":
        if extra.get("max_current_dynamic_range", 1.0) >= 1e3:
            axis_suggestions["y1_scale"] = "log10"
            axis_suggestions["dual_y_optional_linear"] = True
    elif scene_id == "md_rdf" and col_nums and len(col_nums) >= 2:
        nz = [x for x, y in zip(col_nums[0], col_nums[1]) if y > 0.02]
        if nz and min(nz) > 0.6:
            axis_suggestions["x_min_trim_dead_zone"] = round(max(0.0, min(nz) - 0.3), 2)

    if str(LOCAL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(LOCAL_ROOT / "scripts"))
    import semantic_catalog  # type: ignore

    if scene_id in ("band_pdos", "phonon_dispersion_phdos"):
        bd_info = semantic_catalog.detect_band_discontinuities_and_spin(headers, col_nums)
        if bd_info.get("break_before_rows"):
            axis_suggestions["break_before_rows"] = bd_info["break_before_rows"]
        if bd_info.get("spin_polarized"):
            axis_suggestions["spin_polarized"] = True
            axis_suggestions["spin_up_cols"] = bd_info.get("spin_up_cols", [])
            axis_suggestions["spin_down_cols"] = bd_info.get("spin_down_cols", [])
    elif scene_id == "f4p_categorical_benchmark":
        flat_vals = [v for nums in col_nums[1:] for v in nums]
        if len(flat_vals) >= 4 and min(flat_vals) > 0:
            vmin_b, vmax_b = min(flat_vals), max(flat_vals)
            if vmin_b > 0.55 * vmax_b and (vmax_b - vmin_b) > 1e-6:
                span_b = vmax_b - vmin_b
                axis_suggestions["focused_y_limits"] = [round(max(0.0, vmin_b - 0.35 * span_b), 3), round(vmax_b + 0.18 * span_b, 3)]

    if extra.get("is_long_2d_grid"):
        axis_suggestions["is_long_2d_grid"] = True
    if scene_id == "xps_raman_xrd_spectra":
        sub_sp = extra.get("spectra_subtype") or "single_spectrum"
        axis_suggestions["spectra_subtype"] = sub_sp
        if sub_sp == "xps":
            axis_suggestions["x_reverse"] = True
    elif scene_id == "eis_nyquist_impedance":
        if "z_real_idx" in extra and "z_imag_idx" in extra:
            axis_suggestions["z_real_idx"] = int(extra["z_real_idx"])
            axis_suggestions["z_imag_idx"] = int(extra["z_imag_idx"])
        axis_suggestions["equal_aspect"] = True
    elif scene_id == "ferroelectric_cv_hysteresis":
        axis_suggestions["preserve_sweep_order"] = True
        axis_suggestions["zero_crosshair"] = True

    catalog_matches = semantic_catalog.match_semantic_catalog(
        intent_hint,
        headers=headers,
        col_stats=col_stats,
        col_nums=col_nums,
        rows=table_rows,
        top_k=5,
    )
    rec_mode = str(extra.get("force_mode") or scene_spec.get("recommended_mode") or (catalog_matches[0]["mode"] if catalog_matches else "chart_grammar"))
    if scene_id == "catalysis_free_energy_or_volcano" and (extra.get("force_mode") == "volcano_plot" or (catalog_matches and catalog_matches[0]["mode"] == "volcano_plot")):
        rec_mode = "volcano_plot"
    elif scene_id == "general_scientific" and catalog_matches and catalog_matches[0]["confidence"] >= 0.72:
        rec_mode = catalog_matches[0]["mode"]
        confidence = max(confidence, float(catalog_matches[0]["confidence"]))
    f4p_arch = next((m["figures4papers_archetype"] for m in catalog_matches if m.get("figures4papers_archetype")), None)

    hero_desc = ", ".join(hero_cols) if hero_cols else (headers[1] if len(headers) > 1 else "主观测量")
    if truth_cols:
        hero_desc += f"（基准真值锚点：{', '.join(truth_cols)}）"
    ref_desc = (
        f"检测到辅助/参考列 {', '.join(ref_cols)}，一律设 meta.skip_legend=true 或不绘制；"
        if ref_cols else ""
    ) + str(scene_spec.get("ref_boundary_rule") or "")

    brief = {
        "physical_hero": f"{scene_spec.get('label_zh')} — 核心主角：{hero_desc}",
        "domain_schema": str(scene_spec.get("domain_schema") or ""),
        "range_focus": str(scene_spec.get("range_focus_rule") or ""),
        "ref_boundary": ref_desc,
    }
    brief_lines = [
        f"1. 物理主角（Physical Hero）：{brief['physical_hero']}",
        f"2. 学科标准范式（Domain Schema）：{brief['domain_schema']}",
        f"3. 量程聚焦策略（Range Focus）：{brief['range_focus']}",
        f"4. 参考线图例边界（Ref Boundary）：{brief['ref_boundary']}",
    ]

    return {
        "status": "ok",
        "source": source_label,
        "format": format_detected,
        "journal": journal,
        "scene_id": scene_id,
        "scene_label_zh": scene_spec.get("label_zh"),
        "confidence": confidence,
        "evidence": evidence,
        "recommended_mode": rec_mode,
        "figures4papers_archetype": f4p_arch,
        "recommended_templates": list(scene_spec.get("recommended_templates") or []),
        "recommended_theme": scene_spec.get("recommended_theme"),
        "recommended_layout": scene_spec.get("recommended_layout", "1x1"),
        "guardrail_codes": list(scene_spec.get("guardrail_codes") or []),
        "column_roles": col_roles,
        "axis_and_range_suggestions": axis_suggestions,
        "axis_suggestions": axis_suggestions,
        "semantic_catalog_matches": catalog_matches,
        "physical_intent_brief": brief,
        "physical_intent_brief_lines": brief_lines,
        "anti_mechanical_warnings": anti_warnings,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Infer physical plotting scene, column roles, and 4-line Physical Intent Brief.")
    parser.add_argument("input", nargs="?", default=None, type=Path, help="Optional input scientific data file (CSV/Excel/VASP/LAMMPS)")
    parser.add_argument("--intent", default="", help="Optional natural-language plotting intent hint")
    parser.add_argument("--journal", default="nature", help="Target journal style hint")
    parser.add_argument("--sheet", default=None, help="Optional Excel sheet name")
    args = parser.parse_args()
    try:
        res = analyze_physics_intent(args.input, intent_hint=args.intent, journal=args.journal, sheet=args.sheet)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except FileNotFoundError as exc:
        print(json.dumps({"status": "error", "error_code": "DATA_FILE_NOT_FOUND", "path": str(args.input), "message": str(exc)}, ensure_ascii=False, indent=2))
        return 10
    except Exception as exc:
        print(json.dumps({"status": "error", "error_code": "INTENT_ANALYSIS_FAILED", "path": str(args.input), "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    sys.exit(main())
