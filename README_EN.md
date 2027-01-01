[assets/hero_banner.png]

# origin-sci-local — Agent-Oriented Zero-Prompt OriginPro Scientific Plotting & Slide Assembly Extension

[简体中文](README.md) | **English**

[[https://img.shields.io/badge/version-1.11.0-0F4D92]](https://github.com/DZT529/origin-sci-local/releases/tag/v1.11.0)
[[https://img.shields.io/badge/upstream-OriginSci%20v9.7.4-2E7D8A]](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills)
[[https://img.shields.io/badge/OriginPro-2025b%20%2F%202026%2B%20COM-C24D17]](#en-compat)
[[https://img.shields.io/badge/21%20Scenes%20%C2%B7%2052%20Modes%20%C2%B7%209%20figures4papers-4A7C59]](#en-scenes)
[[https://img.shields.io/badge/Agents-Claude%20%7C%20Codex%20%7C%20Agents%20%7C%20Gemini-6B4C8C]](#en-agents)
[[https://github.com/DZT529/origin-sci-local/actions/workflows/ci.yml/badge.svg]](https://github.com/DZT529/origin-sci-local/actions/workflows/ci.yml)

[Core Guarantees](#en-guarantees) · [Upstream Architecture Split](#en-upstream) · [Quickstart](#en-quickstart) · [4-Host Agent Setup](#en-agents) · [Ready-to-Use Prompts](#en-prompts) · [Capabilities](#en-capabilities) · [21 Scenes & 11 Themes](#en-scenes) · [Visual Gallery (4 Plates / 24 Figs)](#en-gallery) · [Compatibility](#en-compat) · [Repository Layout](#en-layout) · [Lean 6-Tool MCP & PPT OLE](#en-mcp)

`origin-sci-local` is a **zero-intrusion decoupled local extension** built on top of the official [Jakiewbe/Origin-Sci-pipeline-Skills](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills) (`v9.7.4`) engine and unified with [ChenLiu-1996/figures4papers](https://github.com/ChenLiu-1996/figures4papers) publication design archetypes. Without requiring users to name chart modes in prompts or hand-author complex JSON configs, a single `auto-plot` command directly ingests raw lab-instrument and DFT/MD simulation files, infers physical plotting intent, enforces 10 deterministic physics guardrails plus upstream `cmd_validate_config` validation, renders natively editable `.opju` projects, and embeds editable Origin OLE objects into PowerPoint decks.

<a id="en-guarantees"></a>
## Core Guarantees

| Common Pain Point | How It Is Solved | Enforced Boundary |
| :--- | :--- | :--- |
| Raw lab & DFT files require custom pre-cleaning scripts | `data_adapter.py` natively ingests Keithley B1500A `DataName/DataValue` CSVs, Origin 2/3-row subheaders (`Long Name + Units + Comments`), `np.savetxt`/VASP `#`-header `.dat`, VASP `neb.dat`, LAMMPS `log.lammps`/`rdf.dat`, UTF-16/GB18030, and dirty CSV/XLSX. | Never drops semiconductor drain current `Id` as an auxiliary ID column; folds negative subthreshold off-state noise into `log10 abs(I_DS)` with zero dropped sweep points. |
| Users must write jargon-heavy prompts to trigger the right chart | `physics_intent.py` fingerprints headers, units, dynamic range, cyclic sweep reversals, and 2D Cartesian grids to auto-route across **21 physics/statistical scenes, 52 upstream modes, and 9 `figures4papers` archetypes**. | XPS sets `x_axis.invert=true` (high -> low eV); EIS with col-0 `Freq` binds `1:1` `-Z'' vs Z'`; 3-col `(X,Y,Z)` grids auto-pivot to `matrix_heatmap`. |
| Patching upstream breaks git sync, or local checks miss upstream schema changes | Keeps official `origin-sci-pipeline` **100% read-only** (synced in parallel via Magpie); `validate_config` translates legacy `v9.7.3 -> v9.7.4` `LayoutSpec` keys and bridges directly into upstream `cmd_validate_config`. | Schema mismatches (e.g., `band_structure.energy_reference`) are caught or auto-repaired (`--fix`) before Origin COM ever launches. |
| Same data needs 89 mm / 600 DPI for Nature and bold 24 pt typography for slides | Runtime `--target journal` or `--target ppt` dynamically derives typography, line weights, and canvas specs in memory, paired with paper-wide entity `--color-lock` (`DFT=#000000`, `DPA-3=#008B8B`). | Never mutates source JSON or overwrites 600 DPI journal exports; compensates for Origin 2025b `layer.fixed=0` font scaling. |
| Modal COM hangs, leaked `Origin64.exe` processes, or Demo watermarks in slides | Cross-process mutex `Global\SciOriginLocalAutomation` + 4-task worker recycling + two-factor `(PID, create_time)` reaping + 4-quadrant/border `#00FFFF` pure-cyan watermark scanner before PPTX embedding. | Never kills desktop `/dde` Origin or WPS; blocks Demo-watermarked rasters from entering `.pptx`; isolates subprocesses with `PYTHONNOUSERSITE=1`. |

<a id="en-upstream"></a>
## Relationship with Official Upstream

`origin-sci-local` does **not** fork or replace the upstream rendering engine; it operates side-by-side with [`Jakiewbe/Origin-Sci-pipeline-Skills`](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills):

| Dimension | Official Upstream [`Origin-Sci-pipeline-Skills`](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills) (`v9.7.4`) | `origin-sci-local` (`v1.11.0`) |
| :--- | :--- | :--- |
| Primary Role | Universal native OriginPro rendering kernel (4-layer architecture · 31 modules · 52 canonical modes) | Zero-prompt raw lab data ingestion, physics guardrail pre-compiler, anti-hang supervisor & PPT delivery layer |
| Raw Data Ingestion | Clean CSV / Excel (`propose` workflow) | Direct Keithley B1500A, Origin multi-row unit headers, VASP `#`-header `.dat`/`neb.dat`, LAMMPS, UTF-16 + multi-file `auto-plot --merge` |
| Semantic & Style Routing | 13 discipline `style_*` presets + explicit `mode` configs | 21 zero-jargon physics/stat scenes + 9 `figures4papers` archetypes + 11 publication themes + paper-wide `--color-lock` |
| Validation & QA Gate | `validator.py` + 5-axis `spatial_digest` visual scorecard | 10 deterministic physics guardrails + live bridge to upstream `cmd_validate_config` + 4-quadrant `#00FFFF` Demo watermark PPT gate |
| In-Place `.opju` Editing | Native D1–D6 copy-first `.opju` edits, `extract-style`, `audit-paper` | Cleanly defers and co-routes D1–D6 in-place edit tasks to upstream CLI |
| MCP Integration | Optional 18-tool MCP package (`integrations/originsci_mcp`) | Zero-SDK **lean 6-tool warm-worker stdio MCP** (`mcp/server.py`) with minimal context token footprint |

<a id="en-quickstart"></a>
## Quickstart

### Dependencies

Install dependencies in a dedicated Conda environment (auto-bound to `D:\conda-envs\hfo2-plot\python.exe` by default, or configured via `SCIORIGIN_PYTHON` / `env/local_config.json`):

```bash
pip install originpro numpy scipy pandas openpyxl pillow pymupdf python-pptx psutil pywin32
```

<a id="en-agents"></a>
### 4-Host Agent Junction Setup

Maintain a single physical repository in Magpie's skill library and mirror it via Windows NTFS Directory Junctions across all local AI coding agents:

| Agent Host | Junction Path | Sync & Verification Command |
| :--- | :--- | :--- |
| Magpie Library (Canonical Source) | `%USERPROFILE%\.config\magpie\library\skills\origin-sci-local` | `git pull` on canonical source |
| Claude Code | `%USERPROFILE%\.claude\skills\origin-sci-local` | `pwsh -NoProfile -File .\scripts\sync_junction.ps1 -AllAgents` |
| Codex CLI | `%USERPROFILE%\.codex\skills\origin-sci-local` | Verified automatically |
| Antigravity / Cursor / `.agents` | `%USERPROFILE%\.agents\skills\origin-sci-local` | Created automatically if missing |
| Gemini CLI | `%USERPROFILE%\.gemini\config\skills\origin-sci-local` | Run `invoke_local.ps1 doctor` to audit all 4 mirrors |

### Essential Commands

Every subcommand prints **a single valid JSON object** to `stdout` for deterministic agent parsing:

```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 1. Non-intrusive health check, Origin User Files hygiene audit & ~1s offline self-test
pwsh -NoProfile -File $local doctor
pwsh -NoProfile -File $local doctor --uff-audit
pwsh -NoProfile -File $local self-test --quick

# 2. Scaffold an isolated 4-tier paper workspace (00_raw / 01_configs / 02_build / 03_release + paper_colors.json)
pwsh -NoProfile -File $local init-workspace D:\Papers\HfO2_Paper\figures

# 3. Golden Path: 1-command single-file or multi-file auto-plot (--dry-run for compile+validate; --skip-origin for 2s high-DPI preview)
pwsh -NoProfile -File $local auto-plot .\00_raw\b1500a_idvg.csv --target journal --color-lock
pwsh -NoProfile -File $local auto-plot .\00_raw\m_HfO2.csv .\00_raw\o_HfO2.csv .\00_raw\t_HfO2.csv --merge overlay --out-dir .\02_build\fig_xrd
pwsh -NoProfile -File $local auto-plot .\00_raw\eis.csv .\00_raw\hzo_pe.csv --merge multipanel --target ppt --out-dir .\02_build\fig_ab

# 4. Physics intent inspection, deterministic guardrail auto-fix & SHA-256 incremental batch execution
pwsh -NoProfile -File $local inspect-intent .\00_raw\band.dat --journal nature_materials
pwsh -NoProfile -File $local validate .\01_configs\fig1a.json .\01_configs\fig1b.json --target journal --fix
pwsh -NoProfile -File $local run-parallel .\01_configs\fig1a.json .\01_configs\fig1b.json --target journal --resume

# 5. 180 mm journal multi-panel composition & editable PowerPoint OLE slide assembly
pwsh -NoProfile -File $local plot-and-compose .\01_configs\fig1a.json .\01_configs\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --out .\03_release\Fig1.png
pwsh -NoProfile -File $local plot-and-embed .\01_configs\fig1a.json .\01_configs\fig1b.json --target ppt --pptx .\03_release\GroupMeeting.pptx --slide-mode grid_1x2
pwsh -NoProfile -File $local build-hybrid --inputs .\00_raw\POSCAR .\02_build\fig1a\fig1a.opju --pptx .\03_release\Hybrid_Slide.pptx
```

<a id="en-prompts"></a>
## Ready-to-Use Prompts (Copy for Your AI Agent)

### 1. Zero-Jargon Plotting from Raw Lab / DFT Files
> Use `origin-sci-local` to plot `D:\Exp\202701\b1500a_sweep.csv`, `xps_hf4f.csv`, and `eis_nyquist.csv` into Nature Materials submission-ready vector PDFs, 600 DPI TIFFs, and editable `.opju` files, verifying all physics guardrails.

### 2. Multi-File Waterfall Overlay or `(a)(b)` Multi-Panel Assembly
> Merge `m_HfO2.csv`, `o_HfO2.csv`, and `t_HfO2.csv` into a stacked XRD waterfall figure with `auto-plot --merge overlay`, then combine `eis.csv` and `pe_loop.csv` into a 1×2 composite figure with `auto-plot --merge multipanel`.

### 3. Paper-Wide Entity Color Lock + Dual Journal / PPT Delivery
> Initialize a workspace in `D:\Papers\HfO2_MLP\figures` with `--color-lock` for `DFT`, `DPA-3`, and `NEP4`. Render 89 mm / 600 DPI journal figures first, then render `--target ppt` editable OLE slides into `Weekly_Report.pptx`.

<a id="en-capabilities"></a>
## Capabilities (v1.11.0)

- **Raw Scientific Data Ingestion (`scripts/data_adapter.py`)**: Native parsers for Keithley B1500A (`DataName`/`DataValue`), Origin multi-row `Units`/`Comments` headers, `#`-commented `np.savetxt`/VASP `.dat` headers, VASP `neb.dat`, LAMMPS `log.lammps`/`rdf.dat`, UTF-16 BOM, GB18030, comma `,` / tab `\t` / semicolon `;` delimiters, unit converters, and `MAE/RMSE/P90/R²` calculators.
- **Zero-Prompt Semantic Compiler (`physics_intent.py` + `chart_templates.py`)**: Unifies **21 physics/statistical scenes**, **52 upstream Origin modes**, **9 `figures4papers` archetypes**, and **27 local `tpl_*` templates**, plus multi-file `overlay` / `multipanel` fusion and 2-second `--skip-origin` high-DPI previews.
- **10 Deterministic Guardrails & Live Upstream Contract Bridge (`local_guard.py`)**: Auto-repairs or blocks `BAND_NUMERIC_KPATH_AXIS`, `BAND_INVALID_ENERGY_REFERENCE`, `DOS_INGAP_FEATURE_SQUASHED`, `COUPLED_Y_AXIS_MISMATCH`, `DEFECT_EF_OUTSIDE_BANDGAP`, `PHONON_IMAGINARY_MODE_CLIPPED`, `PARITY_ASYMMETRIC_AXES`, `ARRHENIUS_LINEAR_Y_OR_ZIGZAG`, `DEVICE_SUBTHRESHOLD_SQUASHED`, `XPS_BE_NOT_REVERSED`, and `EMPTY_PLOTTED_DATA`, then validates adapted configs against upstream `run_pipeline.cmd_validate_config`.
- **5-Layer COM Anti-Hang & 4-Quadrant `#00FFFF` Watermark Gate (`parallel_runner.py`, `embed_ppt.py`)**: Isolated `OriginExt.Application()` workers, `Global\SciOriginLocalAutomation` mutex, `(PID, create_time)` reaping, `PYTHONNOUSERSITE=1` subprocess isolation, and automatic blocking of Demo-watermarked rasters before PPTX insertion.

<a id="en-scenes"></a>
## 21 Physics/Statistical Scenes & 11 Publication Themes

- **Electronic, Phonon, Defect & Atomistic Scenes (8)**: `band_pdos` (native `band_structure` with `K/U` breaks & spin groups), `phonon_dispersion_phdos`, `dft_defect_formation`, `neb_pathway`, `catalysis_free_energy_or_volcano` (`free_energy_diagram` / `volcano_plot`), `mlip_parity` (`1:1` square + auto `MAE/RMSE`), `arrhenius_transport`, `md_rdf`.
- **Semiconductor, Ferroelectric, Electrochemistry & Spectroscopy Scenes (4)**: `device_iv_transfer` (`log10 |I_DS|` preserving negative subthreshold points), `ferroelectric_cv_hysteresis` (closed sweep order + zero crosshairs), `eis_nyquist_impedance` (`1:1` `-Z'' vs Z'` ignoring col-0 `Freq`), `xps_raman_xrd_spectra` (reversed XPS Binding Energy `invert=true` + stacked XRD/Raman waterfall).
- **`figures4papers` & Cross-Science Statistical Scenes (9)**: `paired_dumbbell_delta` (`dumbbell_slope_plot`), `ablation_forest_ci` (`forest_ablation_plot`), `f4p_categorical_benchmark` (`bar_grouped_gradient`), `f4p_composition_breakdown` (`bar_stacked_100pct` / `ternary_diagram`), `f4p_radar_profile` (`polar_radar_plot`), `matrix_correlation_heatmap` (`matrix_heatmap` + 3-col `(X,Y,Z)` grid auto-pivot), `multidim_bubble_pareto` (`bubble_4d_scatter`), `distribution_raincloud_violin` (`stat_violin_raincloud`), `general_scientific`.
- **11 Curated Themes (`styles/themes.json`)**: `nature_editorial_open`, `nature_materials_airy`, `cell_joule_editorial`, `science_aaas_grand`, `figures4papers_nmi`, `dft_mlip_nature`, `nature_jewel_crisp`, `nature_hero_accent`, `crameri_batlow`, `aps_prl_serif`, `ieee_bw_safe` (audited for WCAG contrast, OKLab grayscale separation, and Machado 2009 CVD safety across 32 palettes).

<a id="en-gallery"></a>
## Visual Gallery (4 Showcase Plates · 24 Non-Duplicative Subfigures)

### Plate 1 · Electronic Structure, First-Principles DFT & Machine-Learning Potentials
[assets/plate1_physics_dft_mlip.png]

### Plate 2 · Semiconductor Devices, Core-Level Spectroscopy & Electrochemistry
[assets/plate2_device_spectra_electrochem.png]

### Plate 3 · `figures4papers` Statistical & Multi-Metric Quantitative Benchmarks
[assets/plate3_figures4papers_statistics.png]

### Plate 4 · OriginPro 2025b Live 6-Figure Batch Anti-Hang COM Regression
[assets/plate4_origin2025b_live_batch_regression.png]

<a id="en-compat"></a>
## OriginPro Version & Environment Support

| Mode | Supported Environment | Outputs | Notes |
| :--- | :--- | :--- | :--- |
| OriginPro 2025b / 2026+ COM | First-class live-verified (Windows 10/11) | `.opju` + 600 DPI `.tif`/`.pdf`/`.png` + PPTX OLE | Includes Origin 2025b `ApplicationCOMSI` bypass, `layer.fixed=0` font scaling compensation, and `LayoutPage` cold-reopen verification |
| OriginPro 2021–2024 COM | Inherited `full_native` via upstream `v9.7.4` | `.opju` + `.tif`/`.pdf`/`.png` + PPTX OLE | Auto-discovered via `invoke_local.ps1 doctor` registry & path probes |
| Fast Preview (`--skip-origin`) & CI (`--dry-run`) | Windows / Linux / GitHub Actions | High-DPI `.png` + `Source_Data.xlsx` + `*_auto.json` | `--skip-origin` renders high-DPI previews + quality audits in ~2s when Origin COM is busy or absent; CI runs all 34 tests offline |

<a id="en-layout"></a>
## Repository Layout

See the Chinese homepage [README.md](README.md#sec-layout) for the annotated module tree (`assets/`, `SKILL.md`, `scripts/`, `postprocess/`, `mcp/`, `styles/`, `schemas/`, `references/`, `tests/`).

<a id="en-mcp"></a>
## Lean 6-Tool MCP Server & Editable PowerPoint OLE

`mcp/server.py` implements a zero-SDK JSON-RPC 2.0 `stdio` MCP server exposing **strictly 6 coarse-grained tools** (`origin_doctor`, `origin_inspect`, `origin_validate`, `origin_run_batch`, `origin_audit_pdf`, `origin_embed_ppt`) backed by a persistent warm Origin worker and automatic `#00FFFF` Demo watermark blocking. See [mcp/README.md](mcp/README.md) and [SKILL.md](SKILL.md) for configuration details.

## Acknowledgements

- Core native OriginPro rendering engine and 52 canonical modes powered by **[Jakiewbe/Origin-Sci-pipeline-Skills](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills)** (MIT License).
- Statistical and ML benchmark layout archetypes inspired by **[ChenLiu-1996/figures4papers](https://github.com/ChenLiu-1996/figures4papers)** and Fabio Crameri scientific colormaps.
