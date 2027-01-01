# Unified 52-Mode + `figures4papers` Semantic Routing Guide (v1.10.0)

> **Core Mandate (Zero Prompt Babysitting)**: Never wait for the user to name a template (`tpl_*`) or Origin mode (`dumbbell_slope_plot`, `forest_ablation_plot`, `polar_radar_plot`, etc.). Always inspect the data fingerprint and research claim via `inspect-intent` / `init-preset auto` (or MCP `origin_inspect`) to automatically select the most faithful visual encoding across all **52 upstream OriginPro capabilities**, **9 `figures4papers` archetypes**, and **27 local templates**.

## 1. Magpie Dual-Skill Parallel Collaboration (`origin-sci-local` + `origin-sci-pipeline`)

- **`origin-sci-pipeline` (Magpie Official Copy)**: Upstream engine (`v9.7.4+`) maintained in `~/.config/magpie/library/skills/origin-sci-pipeline`. Safe to update anytime in Magpie UI; `origin-sci-local` imports `../origin-sci-pipeline/scripts` read-only with zero file overlap.
- **`origin-sci-local` (Local Guard, Semantic Compiler & Polish Layer)**: Wraps upstream's 52 capabilities with dirty VASP/LAMMPS ingestion, paper-wide entity color-locking (`--color-lock`), `figures4papers` house style (`figures4papers_nmi`), Origin 2025b `LayoutPage` reopen & PPT `fixed=0` typography calibration, and `#00FFFF` Demo watermark auditing.
- **When to call upstream CLI directly**: Anytime a specialized upstream subcommand (`propose`, `extract-style`, `render_template`, `update_existing`, `plan-edit`/`apply-edit` D1-D6, `audit-paper`, XPS/Raman deconvolution) is the cleanest path.

## 2. `ChenLiu-1996/figures4papers` House Rules & OriginPro Native Archetype Matrix

Derived from `ChenLiu-1996/figures4papers` (`scientific-figure-making` — Nature Machine Intelligence, ICML, NeurIPS, ICLR, ECCV):

### House Visual Grammar (`--theme figures4papers_nmi`)
- **Spines & Frame**: Minimalist Open-L (`axes.spines.top = False`, `axes.spines.right = False`), frameless legend, zero background gridlines.
- **Typography**: `Arial` / `Helvetica` sans-serif; crisp stroke hierarchy (`2.0-3.2 pt` primary curves, subtle `0.9-1.1 pt` dashed reference lines).
- **Semantic Color System (`figures4papers_semantic` / `figures4papers_ablation`)**:
  - **Anchor Blue `#0F4D92` & Secondary Blue `#3775BA`**: Proposed / primary hero method (or ablation completeness progression).
  - **Warm Contrast Red `#B64342`**: Primary baseline / comparator contrast.
  - **Positive Gain Green `#3B8A4E` (fill bands `#8BCF8B` / `#AADCA9` / `#DDF3DE`)**: Incremental improvement regions.
  - **Support Neutrals `#272727` / `#4D4D4D` / `#767676`**: Reference baselines & crisp bar borders.
- **Statistical Integrity Rules**:
  1. **No Fake Categorical Trend Lines (`F4P_NO_CATEGORICAL_TREND_LINE`)**: Never connect unordered discrete subsamples, regions, ownership groups, or ablation variants with a line. Use `forest_ablation_plot` (estimate + 95% CI), `dumbbell_slope_plot` (paired before/after shift), or `bar_grouped_gradient` / `stat_bar_dot_sig`.
  2. **Dynamic Comparative Y-Focus vs Mandatory Zero Baseline**: Tighten Y-limits (`focused_y_limits`) when non-stacked benchmark scores cluster tightly (e.g., `82%-94%`), but lock `[0, 100]` strictly for stacked composition breakdowns.

### Canonical `figures4papers` Archetype -> OriginPro Native Mode Mapping

| `figures4papers` Archetype & Canonical Demo | Data / Claim Fingerprint | Native Origin `mode` | Theme / Key Options |
|---|---|---|---|
| **Quantitative Grouped Benchmark** (`figure_ImmunoStruct`, `figure_brainteaser`) | Categorical tasks x `>=2` methods | `bar_grouped_gradient` (or `stat_bar_dot_sig` with replicates) | `figures4papers_nmi`, `show_value_labels: true`, `focused_y_limits` |
| **Composition Breakdown** (`figure_ophthal_review/plot_composition.py`, `figure_CellSpliceNet`) | Non-negative components summing to `100%` / `1.0` | `bar_stacked_100pct` / `bar_stacked` | `figures4papers_nmi`, `[0, 100]` zero-anchored |
| **Heterogeneity / Event-Study / Ablation CI** (`figure_CellSpliceNet/plot_ablation.py`, DID/Coef) | Unordered categories + `estimate` + `95% CI` / `SE` | `forest_ablation_plot` | `figures4papers_nmi`, `null_value: 0.0`, no connecting line |
| **Paired Before/After & Error Cancellation** (`figure_Cflows`, DFT vs Apparent error) | Categorical items + 2 paired states (`before`/`after`) | `dumbbell_slope_plot` (`variant: "dumbbell"`) | `nature_editorial_open`, `show_delta: true` |
| **Multi-Metric Capability Radar** (`figure_VIGIL/plot_comparison_radar.py`) | `2-4` models across `>=4` normalized spokes | `polar_radar_plot` (`subtype: "radar"`) | `figures4papers_nmi`, `#0F4D92` top polygon |
| **Longitudinal Training / Scaling Trend** (`figure_ophthal_review/plot_trend.py`, `Tutorial 2`) | Continuous epoch/step/time + `2-4` curves + `±SD` band | `xy_fit_and_band` / `chart_grammar` (`line_band`) | `figures4papers_nmi`, frameless/external legend |
| **Correlation / Attention / Error Matrix** (`figure_RNAGenScape`, `Tutorial 3`) | `N x M` or symmetric `N x N` labeled matrix | `matrix_heatmap` | `crameri_batlow`, `center_zero` if signed, `show_value_labels` |
| **4D Accuracy-Cost-Size Pareto** (`figure_Dispersion`) | `(cost/FLOPs, score, params_size, family/color)` | `bubble_4d_scatter` | `figures4papers_nmi`, `pareto_frontier: true` |
| **Full Group Distribution** (`figure_FPGM`, small-N / skewed samples) | Multi-group raw distribution samples | `stat_violin_raincloud` / `stat_distribution` | `nature_editorial_open`, `hide_ns: true` |

## 3. High-Order Upstream `v9.7.4` Native Recipes (Auto-Detected by `inspect-intent`)

- **Discontinuous & Spin-Polarized Band + PDOS (`band_structure`)**:
  - Non-uniform 3D k-paths with jumps (e.g. `Γ-X-W-K|U-L-Γ`): pass `k_path.break_before_rows: [row_idx]` (`inspect-intent` auto-detects duplicate-k block boundaries and step jumps) so Origin breaks curves cleanly at `K|U` with zero spurious bridge lines.
  - Spin-polarized calculations (`*_up` / `*_dn`): use `band_groups` (`Spin ↑` solid blue/teal, `Spin ↓` dashed crimson) + `gap` (`VBM`/`CBM` markers + `E_g` span arrow) + coupled `dos` dict (`width_ratios: [2.05, 1.0]`).
- **Parity + Shared-X Residual Panel (`parity_residual_plot`)**: Stacked `` `y_pred vs y_true` diagonal + bottom `±2σ` residual strip.
- **Catalysis & Omics (`free_energy_diagram`, `volcano_plot`, `ternary_diagram`)**: Horizontal reaction-step plateaus + dashed connectors (`free_energy_diagram`), `log2FC vs -log10(p)` quadrant thresholds (`volcano_plot`), 3-component simplex (`ternary_diagram`).
- **Joint & Multi-Horizon Layouts (`marginal_joint_lshape`, `lshape_operando_triple`, `ridge_joyplot`, `broken_axis_plot`, `bode_dual_panel`, `kaplan_meier_plot`, `roc_pr_curve`)**: Select directly by `mode` whenever data semantics match (`inspect-intent --intent "..."` returns exact `required_fields` and `optional_fields`).
