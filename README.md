# origin-sci-local

Decoupled local scientific plotting & publication-figure extension on top of `origin-sci-pipeline` (OriginPro 2025b / 2026 COM automation on Windows).

## 8 Data Scenarios: Theme & Palette Showcase

![8 Data Scenarios Theme & Palette Guide](docs/8_scenarios_theme_palette_guide.png)

## Nature Communications / npj Editorial Open-L & Batch Anti-Hang Regression

![NC / npj Editorial & 6-Plot Batch Regression](docs/nc_npj_editorial_regression.png)

## Highlights

- **Data-Scenario Style & Palette Advisor (`recommend-style` / `audit-palette`)**:
  - 9 built-in data scenarios (`truth_vs_models`, `categorical_benchmark`, `hero_vs_baselines`, `sequential_sweep`, `diverging_signed`, `dual_y_coupled`, `grayscale_print`, `physics_serif`, `nc_npj_editorial`) synthesized from *Nature Methods* (Okabe-Ito), Fabio Crameri *Scientific Colour Maps*, `SciencePlots` (Paul Tol), `ggsci`, and semantic entity-locking rules.
  - Pure-Python quantitative palette screener checking WCAG 2.1 contrast vs white, OKLab grayscale lightness delta, and Machado (2009) protanopia/deuteranopia separation.
- **10 Curated Zero-Grid Publication Themes (`styles/themes.json`)**:
  - Pure-white canvas, zero background gridlines, 4-sided pure-black closed box, inward ticks, bold Arial/Times typography, frameless legends, and `#000000` open-circle truth + thick solid model curves.
- **9 Nature / Science Multi-Panel Composite Layouts (`postprocess/compose_journal_figure.py`)**:
  - `1x2`, `1x3`, `2x2`, `2x3`, `3x2`, `hero_left_1x2`, `hero_top_1x2`, `hero_top_1x3`, `mosaic_2plus3` at 183 mm / 89 mm 300 DPI (PNG + physical-size PDF) with automatic black-frame top/bottom axis alignment and `--tag-style nature|science|paren`.
- **Origin 2025b Hardened Polish (`scripts/opju_polish.py`)**:
  - Native `\b(...)` rich-text bolding, automatic `Book2` Long Name / Comments synchronization, `hide_title` for clean multi-panel alignment, empty-window pruning, and 5-layer anti-hang & process leak guard (`--recycle-every 4` clean COM slot recycle, `--max-retries 1` transient timeout auto-retry, pre-run `-Embedding` PID whitelist orphan guard, live stderr progress/heartbeat, never touches interactive `/dde` sessions), plus `nature_editorial_open` NC/npj Open-L charcoal theme and symmetric dual-Y axis color binding.
- **Rich Chart Templates (`scripts/chart_templates.py`)**:
  - DFT/MLIP & general publication charts: `tpl_neb_barrier`, `tpl_line_band`, `tpl_parity_scatter`, `tpl_dft_dos`, `tpl_dft_defect_formation`, `tpl_mlip_learning_curve`, `tpl_mlip_error_cdf`, `tpl_md_rdf`, `tpl_arrhenius_fit`, `tpl_box_jitter`, `tpl_dumbbell_delta`, `tpl_heatmap`, `tpl_energy_pathway`, `tpl_forest_ci`, `tpl_violin_dist`, `tpl_ridge_spectra`, `tpl_dual_y`.

## Quick Start

```powershell
$local = ".\scripts\invoke_local.ps1"

# 1. Environment & Origin COM health check (read-only)
pwsh -NoProfile -File $local doctor

# 2. Recommend theme, palette & template by data scenario
pwsh -NoProfile -File $local recommend-style --list
pwsh -NoProfile -File $local recommend-style --data-type truth_models --n-series 4 --journal nature

# 3. Audit any palette for contrast, grayscale, and CVD (colorblind) safety
pwsh -NoProfile -File $local audit-palette --palette nature_jewel_crisp --n-series 5

# 4. Scaffold, validate, and render a publication figure
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme dft_mlip_nature --out .\fig_neb.json
pwsh -NoProfile -File $local validate .\fig_neb.json --target journal --fix
pwsh -NoProfile -File $local run .\fig_neb.json --target journal --auto-heal 0
```

See [SKILL.md](SKILL.md) for the full workflow, layout reference, and Origin 2025b notes.
