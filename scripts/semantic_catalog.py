#!/usr/bin/env python3
"""Unified Semantic Catalog & Matcher for origin-sci-local (v1.10.0).

Bridges three layers without modifying upstream files:
1. All 52 native OriginPro modes + 20 discipline style presets from upstream `origin-sci-pipeline`.
2. All 9 canonical publication figure archetypes & statistical guardrails from `ChenLiu-1996/figures4papers`.
3. All 27 local domain-guarded templates (`tpl_*`) and 18 physical/statistical scenes.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

LOCAL_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_CANDIDATES = (
    LOCAL_ROOT.parent / "origin-sci-pipeline",
    Path.home() / ".config" / "magpie" / "library" / "skills" / "origin-sci-pipeline",
)

FALLBACK_UPSTREAM_STYLES: List[str] = [
  "style_academic_acs_nature",
  "style_acs_single_column",
  "style_ai_classification",
  "style_arial_clean",
  "style_biomedicine",
  "style_chemical_engineering",
  "style_ecology",
  "style_electrochem",
  "style_environment",
  "style_geoscience",
  "style_machine_learning",
  "style_mechanics",
  "style_pharmacology",
  "style_photonics",
  "style_publication_minimal",
  "style_semiconductor",
  "style_spectroscopy"
]

FALLBACK_UPSTREAM_MODES: List[Dict[str, Any]] = [
  {
    "mode": "bar_grouped_gradient",
    "category": "Categorical_Comparison",
    "summary": "Single-group or multi-group vertical gradient column chart with SD error bars and bold same-hue top value labels.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "categories",
      "input_file",
      "sheet",
      "x_col",
      "y_label",
      "color_scheme",
      "show_value_labels",
      "value_format",
      "template_override"
    ]
  },
  {
    "mode": "bar_stacked",
    "category": "Categorical_Composition",
    "summary": "Absolute-sum stacked column chart with flat sandwich semantic bands and crisp 0.8pt white inter-band dividers.",
    "required_fields": [
      "mode",
      "output_dir",
      "stacks"
    ],
    "optional_fields": [
      "categories",
      "input_file",
      "sheet",
      "x_col",
      "y_label",
      "normalize_100",
      "show_ribbon_links"
    ]
  },
  {
    "mode": "bar_stacked_100pct",
    "category": "Categorical_Composition",
    "summary": "Row-normalized 100% percentage stacked column chart for XPS/Raman species evolution and polarization fraction analysis.",
    "required_fields": [
      "mode",
      "output_dir",
      "stacks"
    ],
    "optional_fields": [
      "categories",
      "input_file",
      "sheet",
      "x_col",
      "y_label",
      "show_ribbon_links"
    ]
  },
  {
    "mode": "dual_y_combo",
    "category": "Composite_Dual_Axis",
    "summary": "Single-panel dual-Y overlay (e.g. left-Y elemental at.% lines with 3D spheres + right-Y 100% functional-group stacked bars, or capacity + Coulombic efficiency) with full-height zero alignment and right-axis color binding.",
    "required_fields": [
      "mode",
      "output_dir",
      "left_y",
      "right_y"
    ],
    "optional_fields": [
      "categories",
      "x",
      "input_file",
      "sheet",
      "x_col",
      "align_zero",
      "guides"
    ]
  },
  {
    "mode": "curve_with_inset",
    "category": "XY_With_Embedded_Layer",
    "summary": "Main XY curve family with one or more zoom or sub-distribution insets, optional 1:1 square lock (equal_aspect), and main-panel zoom selection box.",
    "required_fields": [
      "mode",
      "output_dir",
      "series",
      "insets"
    ],
    "optional_fields": [
      "x_label",
      "y_label",
      "equal_aspect",
      "guides"
    ]
  },
  {
    "mode": "electrochem_kinetics",
    "category": "Electrochemical_Kinetics",
    "summary": "Unified electrochemical kinetics mode supporting subtypes: 'pulse_align' (zero-aligned short pulse + V0/Vslow spans), 'galvanostatic_dqdv' (Q-V + dQ/dV), and 'ragone' (double-log10 energy-power).",
    "required_fields": [
      "mode",
      "subtype",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "t_pulse_start",
      "span_annotations",
      "dqdv_series",
      "guides",
      "x_limits",
      "y_limits"
    ]
  },
  {
    "mode": "contour_pseudocolor_2d",
    "category": "Field_2D_Matrix",
    "summary": "2D continuous pseudocolor contour map (e.g. in-situ DRT gamma(tau), operando XRD/Raman) with pure-white zero background blue-red colormap and optional coupled 1D side_panel.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "matrix_x",
      "matrix_y",
      "matrix_z",
      "input_file",
      "sheet",
      "transpose",
      "log_x",
      "log_y",
      "z_label",
      "side_panel"
    ]
  },
  {
    "mode": "chart_grammar",
    "category": "Universal_MultiPanel_Overlay",
    "summary": "General declarative multi-panel GridSpec & arbitrary multi-layer overlay grammar.",
    "required_fields": [
      "mode",
      "output_dir",
      "panels"
    ],
    "optional_fields": [
      "nrows",
      "ncols",
      "width_ratios",
      "height_ratios",
      "width_mm",
      "height_mm"
    ]
  },
  {
    "mode": "xy_fit_and_band",
    "category": "XY_Regression_Band",
    "summary": "Scatter + regression fit curve (linear / power / poly2) with 95% confidence shaded band. Supports subtype='scatter_fit' (scatter + fit + CI annotation) or 'band_only' (multi-series mean lines + y_low/y_high half-transparent bands). R² and equation auto-annotated.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "x",
      "y",
      "model",
      "n_grid",
      "color",
      "band_alpha",
      "subtype",
      "series",
      "x_label",
      "y_label",
      "color_scheme"
    ]
  },
  {
    "mode": "bode_dual_panel",
    "category": "Electrochemistry_Impedance",
    "summary": "EIS Bode plot: 2-row 1-col dual-panel layout. Top panel: |Z| (Ohm) vs Frequency (Hz), log-log axes, X labels hidden, inward log major+minor ticks. Bottom panel: -Phase (deg.) vs Frequency (Hz), log-linear axes, X labels shown. Panels share X axis.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "color_scheme",
      "title"
    ]
  },
  {
    "mode": "stat_distribution",
    "category": "Statistical_Distribution",
    "summary": "Statistical distribution chart for parallel-sample group comparisons. Subtypes: 'box_jitter' (default, box + overlaid jitter dots), 'violin_box' (violin + box), 'half_violin' (half-violin). Each series carries raw parallel-sample y array; color from semantic palette.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "subtype",
      "x_label",
      "y_label",
      "color_scheme"
    ]
  },
  {
    "mode": "matrix_heatmap",
    "category": "Field_2D_Matrix",
    "summary": "2D matrix heatmap with optional per-cell value labels. series[0] carries matrix_x (column labels), matrix_y (row labels), matrix_z (2D float, rows × cols). Default colormap: diverging_blue_white_red with center_zero=True; alternative: pseudocolor_zero_white.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "color_scheme",
      "center_zero",
      "show_value_labels",
      "value_format",
      "x_label",
      "y_label"
    ]
  },
  {
    "mode": "stat_bar_dot_sig",
    "category": "Biomed_Statistical_Comparison",
    "summary": "Publication mean±SD/SEM column bars overlaid with jittered individual replicate dots and auto-computed omnibus/post-hoc significance brackets (*, **, ***, ****).",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "groups",
      "series",
      "error_bar",
      "paired",
      "control_group",
      "p_adjust",
      "pairs",
      "hide_ns",
      "max_brackets",
      "color_scheme",
      "y_label",
      "locale"
    ]
  },
  {
    "mode": "stat_violin_raincloud",
    "category": "Biomed_Statistical_Distribution",
    "summary": "Multi-group native OriginPro Violin + quartile box distribution with Okabe-Ito colorblind-safe palette and auto-computed significance brackets.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "groups",
      "series",
      "subtype",
      "color_scheme",
      "show_stats",
      "p_adjust",
      "control_group",
      "pairs",
      "hide_ns",
      "x_label",
      "y_label",
      "locale"
    ]
  },
  {
    "mode": "volcano_plot",
    "category": "Omics_Differential_Expression",
    "summary": "Differential expression / proteomics Volcano plot (log2FC vs -log10 p/FDR) partitioned into Down (#2B6CB0), NS (#B8C2CC), and Up (#D84B5C) with dashed cutoff lines and top-hit leader callouts.",
    "required_fields": [
      "mode",
      "output_dir",
      "log2fc"
    ],
    "optional_fields": [
      "pval",
      "neg_log10_p",
      "genes",
      "labels",
      "fc_cutoff",
      "p_cutoff",
      "top_n_labels",
      "highlight_genes",
      "x_label",
      "y_label",
      "locale"
    ]
  },
  {
    "mode": "forest_ablation_plot",
    "category": "Clinical_Meta_and_ML_Ablation",
    "summary": "Horizontal Forest / ML Ablation 95% confidence interval plot with inverted categorical Y axis (top-to-bottom), vertical null reference line, and formatted CI strings.",
    "required_fields": [
      "mode",
      "output_dir",
      "items"
    ],
    "optional_fields": [
      "null_value",
      "x_label",
      "y_label",
      "x_scale",
      "color_scheme",
      "value_format",
      "show_ci_text",
      "locale"
    ]
  },
  {
    "mode": "free_energy_diagram",
    "category": "Chemistry_Catalysis_Thermodynamics",
    "summary": "Multi-pathway DFT / electrocatalysis reaction free-energy step profile (ΔG vs reaction coordinate) with thick horizontal energy plateaus and dashed inter-step connectors.",
    "required_fields": [
      "mode",
      "output_dir",
      "pathways"
    ],
    "optional_fields": [
      "step_labels",
      "rds_highlight",
      "plateau_half_width",
      "color_scheme",
      "x_label",
      "y_label",
      "locale"
    ]
  },
  {
    "mode": "dose_response_4pl",
    "category": "Pharmacology_Biochemistry_Fitting",
    "summary": "Single- or multi-compound 4-parameter logistic (4PL) dose-response sigmoid curves on log10 concentration axis with 95% CI bands and IC50 dashed drop-lines.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "series",
      "x",
      "y",
      "n_grid",
      "ci_level",
      "color_scheme",
      "show_ic50_guides",
      "x_label",
      "y_label",
      "locale"
    ]
  },
  {
    "mode": "kaplan_meier_plot",
    "category": "Biomed_Clinical_Survival",
    "summary": "Kaplan-Meier survival curves with Greenwood cloglog 95% CI step bands, vertical right-censor ticks, Mantel-Cox Log-Rank p / Hazard Ratio summary, and tick-aligned Number-at-risk table.",
    "required_fields": [
      "mode",
      "output_dir",
      "groups"
    ],
    "optional_fields": [
      "risk_times",
      "show_ci",
      "show_censor",
      "show_risk_table",
      "y_scale_pct",
      "x_label",
      "y_label",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "roc_pr_curve",
    "category": "ML_Clinical_Diagnostic_Evaluation",
    "summary": "Multi-model Receiver Operating Characteristic (AUROC ± Hanley-McNeil 95% CI + Youden optimal operating cutoff) or Precision-Recall (AUPRC + prevalence baseline) curves.",
    "required_fields": [
      "mode",
      "output_dir",
      "models"
    ],
    "optional_fields": [
      "curve_kind",
      "show_optimal_point",
      "conf_level",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "nmr_spectrum",
    "category": "Chemistry_Structural_Spectroscopy",
    "summary": "1H / 13C / heteronuclear NMR chemical-shift spectrum (inverted ppm X axis, arbitrary-intensity Y axis) with elevated step-integral curves (0.42..0.78 peak headroom) and multiplet peak tags.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "peaks",
      "integrals",
      "x_label",
      "y_label",
      "x_limits",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "broken_axis_plot",
    "category": "Multi_Regime_Broken_Scale",
    "summary": "Line/scatter or grouped-bar chart with native OriginPro broken X and/or Y axes (AxisSpec.breaks) for bimodal time/concentration/outlier regimes.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "x_breaks",
      "y_breaks",
      "geom",
      "categories",
      "x_label",
      "y_label",
      "x_limits",
      "y_limits",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "dual_x_optical_spectrum",
    "category": "Physics_Optics_Spectroscopy",
    "summary": "Optical / photonic / Arrhenius spectrum with nonlinear formula-linked top X axis (e.g. bottom Wavelength nm <-> top Photon Energy eV via 1239.84193/x, or Temperature K <-> 1000/T).",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "linked_top_x",
      "x_label",
      "y_label",
      "x_limits",
      "y_limits",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "ternary_diagram",
    "category": "Materials_Geoscience_Phase_Diagram",
    "summary": "Three-component normalized (A + B + C = 100%) ternary phase / compositional diagram with custom edge/vertex titles and 2D circle markers or tie-lines.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "component_labels",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "polar_radar_plot",
    "category": "Physics_Anisotropy_and_ML_Benchmark",
    "summary": "Angular radiation/anisotropy polar plot (subtype='polar', 0..360 deg) or multi-spoke benchmark radar chart (subtype='radar', >=3 spoke categories).",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "subtype",
      "categories",
      "angle_unit",
      "r_limits",
      "fill_alpha",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "multi_track_profile",
    "category": "Earth_Ocean_Stratigraphic_Logs",
    "summary": "Synchronized K-track vertical borehole / CTD ocean / paleoclimate depth or age profile sharing an inverted Y axis with cross-track shaded horizon bands.",
    "required_fields": [
      "mode",
      "output_dir",
      "tracks"
    ],
    "optional_fields": [
      "depth_label",
      "depth_invert",
      "depth_limits",
      "horizons",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "vector_quiver_field",
    "category": "Fluid_EM_Mechanics_2D_Vector",
    "summary": "2D spatial vector quiver field (x, y, u, v) overlaid on an optional 2D scalar pseudocolor contour map (or auto-computed velocity magnitude field).",
    "required_fields": [
      "mode",
      "output_dir",
      "x",
      "y"
    ],
    "optional_fields": [
      "u",
      "v",
      "x_end",
      "y_end",
      "arrow_scale",
      "compute_magnitude_bg",
      "matrix_x",
      "matrix_y",
      "matrix_z",
      "color_scheme",
      "z_label",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "surface_4d_colormap",
    "category": "3D_and_4D_Scientific_Surfaces",
    "summary": "Native OriginPro OpenGL 3D/4D colormap surface, bottom-projection surface, or 3D waterfall (X, Y, Z + optional 4th-dimension matrix_c colorbar) using glCMAPProject, glCMAP, or glWater3D.",
    "required_fields": [
      "mode",
      "output_dir",
      "matrix_z"
    ],
    "optional_fields": [
      "sub_type",
      "matrix_x",
      "matrix_y",
      "matrix_c",
      "series",
      "x_label",
      "y_label",
      "z_label",
      "c_label",
      "color_scheme",
      "rotx",
      "roty",
      "rotz",
      "show_mesh",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "marginal_joint_lshape",
    "category": "LShape_MultiLayer_Joint_Distribution",
    "summary": "Three-layer L-shaped joint distribution: main 2D scatter/ellipses/parity panel + aligned top X marginal KDE + aligned right Y marginal KDE.",
    "required_fields": [
      "mode",
      "output_dir",
      "series"
    ],
    "optional_fields": [
      "x_label",
      "y_label",
      "parity_line",
      "show_ellipse",
      "stats_text",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "lshape_operando_triple",
    "category": "LShape_Operando_and_EEM_Maps",
    "summary": "Three-layer L-shaped operando/EEM/Hovmoller triple view: 2D pseudocolor contour map + top slice spectra sharing X + right synchronized profile sharing Y.",
    "required_fields": [
      "mode",
      "output_dir",
      "matrix_z"
    ],
    "optional_fields": [
      "matrix_x",
      "matrix_y",
      "top_series",
      "right_series",
      "x_label",
      "y_label",
      "z_label",
      "right_x_label",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "ridge_joyplot",
    "category": "Evolutionary_Distributions",
    "summary": "Stacked ridgeline / joyplot with opaque white occlusion between shifted density ridges, translucent gradient fills, and categorical Y labels.",
    "required_fields": [
      "mode",
      "output_dir",
      "curves"
    ],
    "optional_fields": [
      "series",
      "groups",
      "overlap",
      "fill_alpha",
      "x_label",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "bubble_4d_scatter",
    "category": "MultiDimensional_Pareto_and_Enrichment",
    "summary": "4D bubble scatter encoding X, Y (numeric or categorical), bubble size (sqrt-area), and continuous 4th-dimension colormap + SPECTRUM1 colorbar and optional Pareto frontier.",
    "required_fields": [
      "mode",
      "output_dir",
      "x",
      "y"
    ],
    "optional_fields": [
      "size",
      "color_value",
      "labels",
      "size_label",
      "c_label",
      "pareto_frontier",
      "categories",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "parity_residual_plot",
    "category": "Model_Diagnostics_and_Residual_Fits",
    "summary": "Two-layer stacked main model-fit/parity plot + tightly aligned bottom residual sub-panel with y=0 reference line and +/-1.96 sigma shaded band.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "x",
      "y",
      "y_fit",
      "y_residual",
      "series",
      "residual_kind",
      "residual_bands",
      "x_label",
      "y_label",
      "residual_label",
      "color_scheme",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "dumbbell_slope_plot",
    "category": "Paired_Before_After_and_Rankings",
    "summary": "Paired dumbbell comparison (before/after connecting stems + delta labels) or bidirectional signed lollipop ranking plot (SHAP/effect size).",
    "required_fields": [
      "mode",
      "output_dir",
      "categories"
    ],
    "optional_fields": [
      "variant",
      "x_before",
      "x_after",
      "values",
      "before_label",
      "after_label",
      "show_delta",
      "x_label",
      "journal_spec",
      "locale"
    ]
  },
  {
    "mode": "band_structure",
    "category": "Condensed_Matter_Electronic_Band_and_DOS",
    "summary": "Electronic/phonon band dispersion with native non-uniform high-symmetry k-point ticks (Γ-M-K-Γ, X|U), NaN path breaks, spin-polarized groups, explicit VBM/CBM bandgap highlight, and optional coupled right-hand DOS/PDOS panel.",
    "required_fields": [
      "mode",
      "output_dir"
    ],
    "optional_fields": [
      "input_file",
      "k_col",
      "k",
      "bands",
      "band_groups",
      "k_path",
      "energy_reference",
      "fermi_energy",
      "energy_unit",
      "y_limits",
      "fermi_line",
      "gap",
      "dos",
      "width_ratios",
      "journal_spec",
      "style_preset",
      "locale"
    ]
  }
]


EXTRA_UPSTREAM_WORKFLOW_MODES: List[Dict[str, Any]] = [
  {
    "mode": "modality:XPS",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "XPS domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Raman",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Raman domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:FTIR",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "FTIR domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:XRD",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "XRD domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:EPR",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "EPR domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:BET_Porosity",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "BET_Porosity domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Conductivity_Pressure",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Conductivity_Pressure domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Particle_Size",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Particle_Size domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:EIS_DRT",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "EIS_DRT domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Galvanostatic_Rate_Ragone",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Galvanostatic_Rate_Ragone domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Short_Pulse_DCR_DOD",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Short_Pulse_DCR_DOD domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:GITT_Diffusion",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "GITT_Diffusion domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "modality:Microscopy_SEM_TEM_EDS",
    "category": "Spectroscopy_and_Characterization_Modality",
    "summary": "Microscopy_SEM_TEM_EDS domain workflow",
    "required_fields": [
      "input_file",
      "output_dir"
    ],
    "optional_fields": [
      "journal_spec",
      "style_preset"
    ]
  },
  {
    "mode": "compose_figure",
    "category": "Multi_OPJU_Layout_Composition",
    "summary": "EMF-free live-linked multi-OPJU LayoutPage assembly with plot_frame alignment and uniform panel tags.",
    "required_fields": [
      "mode",
      "output_dir",
      "panels"
    ],
    "optional_fields": [
      "layout",
      "canvas",
      "panel_tags",
      "verify_reopen"
    ]
  },
  {
    "mode": "render_template",
    "category": "Template_Reuse_Zero_UFF",
    "summary": "Bind new tabular data into an existing .otpu/.opju template with preserve_template_style and zero UFF pollution.",
    "required_fields": [
      "mode",
      "template_path",
      "output_dir"
    ],
    "optional_fields": [
      "input_file",
      "preserve_template_style",
      "verify_reopen"
    ]
  },
  {
    "mode": "update_existing",
    "category": "In_Place_OPJU_Data_Refresh",
    "summary": "Copy-first .opju worksheet refresh with formula_policy='protect' and SHA-256 provenance check.",
    "required_fields": [
      "mode",
      "project_path",
      "output_dir"
    ],
    "optional_fields": [
      "updates",
      "formula_policy",
      "recalc",
      "rescale"
    ]
  },
  {
    "mode": "d1_d6_project_edit",
    "category": "Surgical_OPJU_D1_D6_Edit",
    "summary": "Transactional plan-edit / apply-edit / undo-edit on existing .opju axes, colors, typography, guides, and layout.",
    "required_fields": [
      "project_path",
      "operations"
    ],
    "optional_fields": [
      "workspace",
      "expected_sha256"
    ]
  }
]


def detect_band_discontinuities_and_spin(
    headers: Sequence[str],
    col_nums: Sequence[Sequence[float]],
) -> Dict[str, Any]:
    """Auto-detect non-uniform k-path breaks (`break_before_rows`) and spin-polarized column pairs."""
    res: Dict[str, Any] = {}
    if col_nums and len(col_nums[0]) >= 4:
        ks = list(col_nums[0])
        dks = [abs(ks[i] - ks[i - 1]) for i in range(1, len(ks))]
        pos_dks = sorted(d for d in dks if d > 1e-7)
        if pos_dks:
            med_dk = pos_dks[len(pos_dks) // 2]
            breaks: List[int] = []
            for i in range(1, len(ks) - 1):
                dk = abs(ks[i] - ks[i - 1])
                # Duplicate k coordinate (standard VASP KPOINTS block boundary) or large k-jump
                if (dk <= 1e-7 and i > 1) or (med_dk > 0 and dk > 3.8 * med_dk):
                    breaks.append(i)
            if breaks:
                res["break_before_rows"] = breaks
    up_cols: List[str] = []
    dn_cols: List[str] = []
    for h in headers[1:]:
        hl = h.strip().lower()
        if re.search(r"(?:^|[_\s\-])(up|spin_?up|spin1|alpha)(?:$|[_\s\-])|↑", hl):
            up_cols.append(h)
        elif re.search(r"(?:^|[_\s\-])(dn|down|spin_?dn|spin_?down|spin2|beta)(?:$|[_\s\-])|↓", hl):
            dn_cols.append(h)
    if up_cols and dn_cols:
        res["spin_polarized"] = True
        res["spin_up_cols"] = up_cols
        res["spin_down_cols"] = dn_cols
    return res

FIGURES4PAPERS_ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "f4p_quant_grouped_bar": {
        "label_zh": "figures4papers 定量多方法对比柱状图（figure_ImmunoStruct / figure_brainteaser）",
        "canonical_demos": ["figure_ImmunoStruct/plot_bars.py", "figure_brainteaser/plot_correctness_by_category.py"],
        "origin_mode": "bar_grouped_gradient",
        "alt_origin_modes": ["stat_bar_dot_sig", "chart_grammar"],
        "local_template": "tpl_grouped_bar",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_ai_classification",
        "design_rules": [
            "Open-L minimal frame (top & right spines OFF), frameless legend, zero background grid.",
            "Anchor Blue #0F4D92 for proposed method, Contrast Red #B64342 / Neutral Gray #4D4D4D for baselines.",
            "Crisp dark bar edges, direct numeric value labels above bars, tightened comparative Y-limits when non-stacked scores cluster tightly.",
        ],
        "keywords": ["bar", "grouped bar", "benchmark", "sota", "accuracy", "f1", "auroc", "rmse", "mae", "immunostruct", "brainteaser", "对比柱状图", "基准对比", "多方法对比", "定量对比"],
    },
    "f4p_composition_breakdown": {
        "label_zh": "figures4papers 构成占比分解堆叠图（figure_ophthal_review / figure_CellSpliceNet）",
        "canonical_demos": ["figure_ophthal_review/plot_composition.py", "figure_CellSpliceNet/plot_comparison.py"],
        "origin_mode": "bar_stacked_100pct",
        "alt_origin_modes": ["bar_stacked"],
        "local_template": "tpl_grouped_bar",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_ai_classification",
        "design_rules": [
            "100% normalized or absolute stacked composition with mandatory 0 baseline (never truncate stacked bar Y-min).",
            "Open-L minimal frame, flush bars to axis baseline, legend order aligned with stack order.",
        ],
        "keywords": ["composition", "stacked", "100%", "proportion", "share", "breakdown", "ratio", "构成图", "占比", "堆叠柱状图", "组分分解", "比例分布"],
    },
    "f4p_ablation_heterogeneity_forest": {
        "label_zh": "figures4papers 异质性回归系数 / 事件研究 / 消融置信区间森林图",
        "canonical_demos": ["figure_CellSpliceNet/plot_ablation.py", "figure_Cflows/plot_comparison_Ablation.py"],
        "origin_mode": "forest_ablation_plot",
        "alt_origin_modes": ["bar_grouped_gradient"],
        "local_template": "tpl_forest_ci",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_arial_clean",
        "design_rules": [
            "Statistical constraint: NEVER connect discrete unordered subsamples/ablations with a trend line.",
            "Horizontal forest_ablation_plot: point = estimate, bar = 95% CI, subtle dashed null line at x=0 (skip_legend=true), long category names on left Y axis.",
        ],
        "keywords": ["ablation", "forest", "coefficient", "heterogeneity", "event study", "did", "95% ci", "confidence interval", "effect size", "odds ratio", "hazard ratio", "消融", "异质性", "回归系数", "事件研究", "森林图", "置信区间", "效应量"],
    },
    "f4p_paired_before_after_dumbbell": {
        "label_zh": "figures4papers 前后配对差值 / 误差抵消哑铃图（figure_Cflows / Error Cancellation）",
        "canonical_demos": ["figure_Cflows/plot_comparison_GeneRegulatory.py"],
        "origin_mode": "dumbbell_slope_plot",
        "alt_origin_modes": ["forest_ablation_plot"],
        "local_template": "tpl_dumbbell_delta",
        "recommended_theme": "nature_editorial_open",
        "recommended_style_preset": "style_arial_clean",
        "design_rules": [
            "Horizontal paired stems connecting baseline/before/DFT anchor to proposed/after/model state with explicit signed delta labels.",
            "Include x=0 dashed zero-error reference when values cross zero; no misleading vertical trend line across unordered rows.",
        ],
        "keywords": ["dumbbell", "paired", "before after", "delta", "error cancellation", "shift", "upgrade", "decomp", "哑铃图", "前后对比", "配对差值", "误差抵消", "误差拆解", "改进幅度"],
    },
    "f4p_radar_capability_profile": {
        "label_zh": "figures4papers 多维能力包络雷达图（figure_VIGIL）",
        "canonical_demos": ["figure_VIGIL/plot_comparison_radar.py"],
        "origin_mode": "polar_radar_plot",
        "alt_origin_modes": ["bar_grouped_gradient"],
        "local_template": "tpl_grouped_bar",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_machine_learning",
        "design_rules": [
            "Multi-spoke radar (subtype='radar') with >=4 normalized higher-is-better axes and 2-4 models max.",
            "Anchor Blue #0F4D92 bold polygon + translucent fill on top for proposed model.",
        ],
        "keywords": ["radar", "spider", "multi-task", "capability", "multi-dimensional profile", "vigil", "雷达图", "蛛网图", "多维能力", "综合画像"],
    },
    "f4p_longitudinal_trend_band": {
        "label_zh": "figures4papers 训练演化 / 缩放律 / 轨迹趋势带图（figure_ophthal_review / Tutorial 2）",
        "canonical_demos": ["figure_ophthal_review/plot_trend.py", "figure_VIGIL/plot_posttraining.py", "figure_Cflows/plot_comparison_Trajectory.py"],
        "origin_mode": "xy_fit_and_band",
        "alt_origin_modes": ["chart_grammar"],
        "local_template": "tpl_line_band",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_machine_learning",
        "design_rules": [
            "Limit to 2-4 primary curves per panel with consistent 2-3 pt stroke and shaded uncertainty fill_between band.",
            "Minimal or absent grid; frameless or dedicated external legend slot so curves are never occluded.",
        ],
        "keywords": ["trend", "learning curve", "training", "validation", "scaling law", "epoch", "step", "trajectory", "longitudinal", "趋势图", "训练曲线", "收敛曲线", "缩放律", "均值阴影带", "演化曲线"],
    },
    "f4p_correlation_attention_heatmap": {
        "label_zh": "figures4papers 相关性 / 注意力 / 误差矩阵热图（figure_RNAGenScape / Tutorial 3）",
        "canonical_demos": ["figure_RNAGenScape/plot_manifold.py"],
        "origin_mode": "matrix_heatmap",
        "alt_origin_modes": ["contour_pseudocolor_2d"],
        "local_template": "tpl_heatmap",
        "recommended_theme": "crameri_batlow",
        "recommended_style_preset": "style_ai_classification",
        "design_rules": [
            "Perceptually uniform or zero-centered diverging colormap (never Jet/rainbow), crisp row/column labels, optional cell numeric labels, clean colorbar clearance.",
        ],
        "keywords": ["heatmap", "matrix", "correlation", "confusion matrix", "attention", "similarity", "rnagenscape", "热图", "热力图", "混淆矩阵", "相关性矩阵", "注意力矩阵", "误差矩阵"],
    },
    "f4p_multidim_pareto_bubble": {
        "label_zh": "figures4papers 四维性能-开销帕累托气泡图（figure_Dispersion）",
        "canonical_demos": ["figure_Dispersion/plot_idea.py"],
        "origin_mode": "bubble_4d_scatter",
        "alt_origin_modes": ["marginal_joint_lshape"],
        "local_template": "tpl_parity_scatter",
        "recommended_theme": "figures4papers_nmi",
        "recommended_style_preset": "style_machine_learning",
        "design_rules": [
            "Encode X = latency/FLOPs/cost (log10 if multi-decade), Y = accuracy/score, Area = model size/params, Color = family/4th metric, plus Pareto frontier envelope.",
        ],
        "keywords": ["bubble", "pareto", "4d", "flops", "latency", "throughput", "params", "trade-off", "tradeoff", "气泡图", "帕累托", "四维散点", "精度延迟", "算力权衡"],
    },
    "f4p_distribution_raincloud_violin": {
        "label_zh": "figures4papers & Nature 多组分布小提琴/雨云/箱线散点图",
        "canonical_demos": ["figure_FPGM/plot_freq_prior.py"],
        "origin_mode": "stat_violin_raincloud",
        "alt_origin_modes": ["stat_distribution", "stat_bar_dot_sig"],
        "local_template": "tpl_violin_dist",
        "recommended_theme": "nature_editorial_open",
        "recommended_style_preset": "style_biomedicine",
        "design_rules": [
            "Show full distribution shape (KDE half-violin + quartile box + raw jittered samples) instead of bare mean bars; hide non-significant brackets (hide_ns=true).",
        ],
        "keywords": ["violin", "raincloud", "box", "boxplot", "jitter", "distribution", "replicate", "significance", "p-value", "小提琴图", "雨云图", "箱线图", "分布图", "显著性检验"],
    },
}

# Bilingual keyword triggers covering specialized upstream native modes beyond the 9 f4p archetypes
MODE_BILINGUAL_TRIGGERS: Dict[str, List[str]] = {
    "band_structure": ["band structure", "pdos", "dos", "k-path", "vbm", "cbm", "fermi", "spin up", "break_before_rows", "能带", "态密度", "高对称点", "带隙", "自旋极化", "声子谱"],
    "parity_residual_plot": ["parity", "y=x", "predicted vs", "dft vs", "residual", "奇偶", "对角线", "预测与真值", "残差联立"],
    "volcano_plot": ["volcano", "log2fc", "fold change", "-log10", "sabatier", "descriptor", "火山图", "差异表达", "催化描述符"],
    "free_energy_diagram": ["free energy", "gibbs", "reaction step", "energy step", "overpotential", "pds", "rds", "oer", "orr", "her", "co2rr", "自由能", "台阶图", "决速步", "过电位", "反应路径台阶"],
    "ternary_diagram": ["ternary", "simplex", "3-component", "phase diagram", "三元相图", "三组分"],
    "broken_axis_plot": ["broken axis", "axis break", "outlier gap", "断轴", "截断轴"],
    "kaplan_meier_plot": ["kaplan", "meier", "survival", "censor", "number at risk", "hazard", "生存曲线", "删失"],
    "roc_pr_curve": ["roc", "auc", "precision-recall", "pr curve", "fpr", "tpr", "阈值曲线"],
    "dose_response_4pl": ["dose response", "ic50", "ec50", "4pl", "hill", "sigmoidal", "剂量反应", "半数抑制"],
    "bode_dual_panel": ["bode", "phase angle", "impedance magnitude", "frequency response", "波特图", "幅频相频"],
    "electrochem_kinetics": ["nyquist", "eis", "cv", "cyclic voltammetry", "lsv", "tafel", "dq/dv", "ragone", "gcd", "电化学", "奈奎斯特", "阻抗谱", "循环伏安", "塔菲尔", "充放电"],
    "xps_multipeak": ["xps", "binding energy", "shirley", "voigt", "deconvolution", "分峰", "结合能", "光电子能谱"],
    "raman_multipeak": ["raman", "d band", "g band", "cm-1", "lorentzian", "拉曼", "波数"],
    "xrd_stack": ["xrd", "2theta", "diffraction", "bragg", "pdf card", "衍射", "物相堆叠"],
    "ftir_uv_stack": ["ftir", "uv-vis", "transmittance", "absorbance", "红外光谱", "紫外可见", "透射率"],
    "dual_x_optical_spectrum": ["wavelength", "photon energy", "nm and ev", "dual x", "双横轴", "波长光子能量"],
    "tga_dsc_coupled": ["tga", "dsc", "dtg", "thermogravimetric", "mass loss", "heat flow", "热重", "差示扫描"],
    "bet_isotherm_pore": ["bet", "adsorption", "desorption", "isotherm", "pore size", "bjh", "p/p0", "吸脱附", "等温线", "孔径分布"],
    "nmr_spectrum": ["nmr", "chemical shift", "ppm", "multiplet", "核磁", "化学位移"],
    "ridge_joyplot": ["ridge", "joyplot", "ridgeline", "stacked density", "山脊图", "层叠分布"],
    "marginal_joint_lshape": ["marginal", "joint scatter", "l-shape", "边缘分布", "联合散点"],
    "lshape_operando_triple": ["operando", "in-situ", "2d map + profile", "原位联立", "三联图"],
    "multi_track_profile": ["depth profile", "borehole", "well log", "stratigraphy", "multi-track", "深度剖面", "钻孔多轨"],
    "vector_quiver_field": ["quiver", "vector field", "stream", "velocity field", "polarization vector", "矢量场", "流场箭头"],
    "surface_4d_colormap": ["3d surface", "4d surface", "topography", "三维曲面"],
    "contour_pseudocolor_2d": ["contour", "pseudocolor", "2d map", "等高线", "伪彩图"],
}


def load_unified_catalog() -> Dict[str, Any]:
    """Return live-synced upstream 52 modes + 20 style presets + 9 figures4papers archetypes."""
    modes = list(FALLBACK_UPSTREAM_MODES) + list(EXTRA_UPSTREAM_WORKFLOW_MODES)
    styles = list(FALLBACK_UPSTREAM_STYLES)
    source = "embedded_v9.7.4_snapshot"
    for cand in UPSTREAM_CANDIDATES:
        cat_p = cand / "presets" / "chart_catalog.json"
        if cat_p.is_file():
            try:
                cat_obj = json.loads(cat_p.read_text(encoding="utf-8-sig"))
                for v in cat_obj.values():
                    if isinstance(v, list) and v and isinstance(v[0], dict) and "mode" in v[0]:
                        modes = [
                            {
                                "mode": m["mode"],
                                "category": m.get("category", ""),
                                "summary": m.get("summary", ""),
                                "required_fields": m.get("required_fields", []),
                                "optional_fields": m.get("optional_fields", []),
                            }
                            for m in v
                        ]
                        modes = modes + list(EXTRA_UPSTREAM_WORKFLOW_MODES)
                        source = str(cat_p)
                        break
                live_styles = sorted([p.stem for p in (cand / "presets").glob("style_*.json")])
                if live_styles:
                    styles = live_styles
            except Exception:
                pass
            break
    return {
        "catalog_source": source,
        "upstream_modes_count": len(modes),
        "upstream_modes": modes,
        "upstream_style_presets_count": len(styles),
        "upstream_style_presets": styles,
        "figures4papers_archetypes_count": len(FIGURES4PAPERS_ARCHETYPES),
        "figures4papers_archetypes": FIGURES4PAPERS_ARCHETYPES,
    }


def match_semantic_catalog(
    intent_hint: str = "",
    *,
    headers: Optional[Sequence[str]] = None,
    col_stats: Optional[Sequence[Dict[str, Any]]] = None,
    col_nums: Optional[Sequence[Sequence[float]]] = None,
    rows: Optional[Sequence[Sequence[Any]]] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Rank the best native OriginPro modes & figures4papers archetypes from text intent + table fingerprint."""
    cat = load_unified_catalog()
    mode_meta = {m["mode"]: m for m in cat["upstream_modes"]}
    hdrs = [str(h).strip() for h in (headers or [])]
    hdr_low = " | ".join(hdrs).lower()
    text = f"{hdr_low} | {(intent_hint or '').lower()}"

    scores: Dict[str, float] = {}
    reasons: Dict[str, List[str]] = {}
    f4p_tag: Dict[str, str] = {}

    def _bump(m_id: str, pts: float, why: str, arch_id: str = "") -> None:
        if pts <= 0:
            return
        scores[m_id] = scores.get(m_id, 0.0) + pts
        reasons.setdefault(m_id, []).append(why)
        if arch_id and m_id not in f4p_tag:
            f4p_tag[m_id] = arch_id

    # 1. Score figures4papers archetypes by keywords
    for arch_id, arch in FIGURES4PAPERS_ARCHETYPES.items():
        m_id = arch["origin_mode"]
        hits = [kw for kw in arch["keywords"] if kw in text]
        if hits:
            _bump(m_id, min(6.0, 2.2 + 1.1 * len(hits)), f"Matched figures4papers '{arch_id}' keywords: {hits[:4]}", arch_id)

    # 2. Score specialized upstream modes by bilingual keywords
    for m_id, kws in MODE_BILINGUAL_TRIGGERS.items():
        hits = [kw for kw in kws if kw in text]
        if hits:
            _bump(m_id, min(6.5, 2.4 + 1.15 * len(hits)), f"Matched domain triggers: {hits[:4]}")

    # Also match exact mode name or summary tokens if mentioned
    for m_id in mode_meta:
        if m_id.lower() in text:
            _bump(m_id, 6.0, f"Explicit mode '{m_id}' mentioned.")

    # 3. Structural table fingerprinting (when data headers/rows are supplied)
    stats = list(col_stats or [])
    nums = list(col_nums or [])
    n_cols = len(hdrs)
    n_rows = len(rows) if rows is not None else (max((len(x) for x in nums), default=0))
    col0_is_cat = bool(n_cols >= 2 and stats and not stats[0].get("is_numeric", True) and n_rows >= 2)
    num_col_indices = [i for i in range(1 if col0_is_cat else 0, min(n_cols, len(stats))) if stats[i].get("is_numeric")]

    if col0_is_cat:
        # Check CI / forest structure: estimate/mean/coef + (ci_low & ci_high OR se/sd/err)
        has_ci_pair = any(re.search(r"\b(ci_?low?|lower|lo_?95|min_?ci)\b", h.lower()) for h in hdrs) and any(
            re.search(r"\b(ci_?high?|upper|hi_?95|max_?ci)\b", h.lower()) for h in hdrs
        )
        has_est_err = any(re.search(r"\b(est|estimate|coef|beta|effect|bias|mean|delta)\b", h.lower()) for h in hdrs) and any(
            re.search(r"\b(se|sd|std|err|error|ci|ci95)\b", h.lower()) for h in hdrs
        )
        if has_ci_pair or has_est_err:
            _bump(
                "forest_ablation_plot",
                5.2,
                "Categorical rows paired with point estimate + CI/SE columns (figures4papers horizontal coefficient rule).",
                "f4p_ablation_heterogeneity_forest",
            )
        # Check composition breakdown (row sums ~ 100 or ~ 1.0 across >=2 non-negative columns)
        if len(num_col_indices) >= 2 and rows:
            row_sums = []
            all_non_neg = True
            for r in rows:
                vals_r = []
                for ci in num_col_indices:
                    if ci < len(r):
                        try:
                            fv = float(r[ci])
                            if fv < -1e-6:
                                all_non_neg = False
                            vals_r.append(fv)
                        except Exception:
                            pass
                if len(vals_r) == len(num_col_indices):
                    row_sums.append(sum(vals_r))
            if all_non_neg and len(row_sums) >= 2:
                if all(97.5 <= s <= 102.5 for s in row_sums) or all(0.975 <= s <= 1.025 for s in row_sums):
                    _bump(
                        "bar_stacked_100pct",
                        5.4,
                        "Categorical rows sum to 100% / 1.0 across non-negative part-to-whole columns.",
                        "f4p_composition_breakdown",
                    )
        # Check paired 2-column before/after or DFT/Model dumbbell structure
        if len(num_col_indices) == 2 and not has_est_err and 2 <= n_rows <= 25:
            h1, h2 = hdrs[num_col_indices[0]].lower(), hdrs[num_col_indices[1]].lower()
            paired_hint = any(
                tok in f"{h1} {h2}"
                for tok in ("before", "after", "dft", "model", "apparent", "baseline", "ours", "proposed", "pre", "post", "init", "final")
            )
            _bump(
                "dumbbell_slope_plot",
                4.8 if paired_hint else 3.4,
                f"Categorical table ({n_rows} items) with paired 2-state numeric columns ('{hdrs[num_col_indices[0]]}' vs '{hdrs[num_col_indices[1]]}').",
                "f4p_paired_before_after_dumbbell",
            )
            _bump(
                "bar_grouped_gradient",
                2.8,
                "Alternative grouped bar comparison across categorical items.",
                "f4p_quant_grouped_bar",
            )
        elif len(num_col_indices) >= 3 and 2 <= n_rows <= 25:
            # Check square / homogeneous 2D matrix vs multi-method benchmark
            if len(num_col_indices) >= 3 and n_rows == len(num_col_indices) and rows:
                r_lbls = [str(r[0]).strip().lower() for r in rows if r]
                c_lbls = [hdrs[i].strip().lower() for i in num_col_indices]
                if r_lbls == c_lbls:
                    _bump("matrix_heatmap", 5.5, "Symmetric N x N labeled numeric matrix detected.", "f4p_correlation_attention_heatmap")
            _bump(
                "bar_grouped_gradient",
                3.6,
                f"Categorical benchmark table ({n_rows} categories x {len(num_col_indices)} numeric series).",
                "f4p_quant_grouped_bar",
            )
            if len(num_col_indices) >= 4 and n_rows <= 6:
                _bump(
                    "polar_radar_plot",
                    2.5,
                    f"{len(num_col_indices)} multi-dimensional metrics across {n_rows} models suitable for radar profile.",
                    "f4p_radar_capability_profile",
                )
    elif n_cols >= 2 and stats and stats[0].get("is_numeric"):
        # Numeric X domain fingerprints
        if n_cols == 4 and any(k in hdr_low for k in ("size", "param", "flops", "cost", "latency")):
            _bump("bubble_4d_scatter", 4.6, "4 numeric columns with size/cost/performance headers.", "f4p_multidim_pareto_bubble")
        if n_cols == 3 and rows and len(num_col_indices) == 3:
            # Check ternary A+B+C = 1 or 100
            if len(nums) >= 3 and len(nums[0]) >= 3:
                sums3 = [nums[0][i] + nums[1][i] + nums[2][i] for i in range(min(len(nums[0]), len(nums[1]), len(nums[2]), 20))]
                if all(v >= 0 for col in nums[:3] for v in col[:20]) and (
                    all(98.0 <= s <= 102.0 for s in sums3) or all(0.98 <= s <= 1.02 for s in sums3)
                ):
                    _bump("ternary_diagram", 4.8, "3 non-negative numeric columns summing to 100% / 1.0 (simplex composition).")
        if any(k in hdr_low for k in ("log2fc", "fold_change", "foldchange")) and any(k in hdr_low for k in ("pval", "p_val", "padj", "fdr", "qval")):
            _bump("volcano_plot", 5.8, "Detected log2 fold-change + p-value/FDR columns.")

    if not scores:
        _bump("chart_grammar", 2.0, "General declarative XY / multi-layer scientific chart.")

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[: max(1, top_k)]
    out: List[Dict[str, Any]] = []
    for m_id, sc in ranked:
        mm = mode_meta.get(m_id, {"mode": m_id, "category": "Declarative", "summary": "", "required_fields": [], "optional_fields": []})
        arch_id = f4p_tag.get(m_id, "")
        arch_info = FIGURES4PAPERS_ARCHETYPES.get(arch_id) if arch_id else None
        conf = round(min(0.98, 0.45 + sc / 10.0), 2)
        out.append({
            "mode": m_id,
            "confidence": conf,
            "category": mm.get("category", ""),
            "summary": mm.get("summary", ""),
            "required_fields": mm.get("required_fields", []),
            "optional_fields": mm.get("optional_fields", []),
            "figures4papers_archetype": arch_id or None,
            "recommended_theme": arch_info["recommended_theme"] if arch_info else "dft_mlip_nature",
            "recommended_style_preset": arch_info["recommended_style_preset"] if arch_info else "style_arial_clean",
            "local_template": arch_info["local_template"] if arch_info else None,
            "design_rules": arch_info["design_rules"] if arch_info else [],
            "reasons": reasons.get(m_id, []),
        })
    return out
