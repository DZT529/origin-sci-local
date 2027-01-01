# origin-sci-local

Decoupled local scientific plotting & publication-figure extension (`v1.11.0`) on top of `origin-sci-pipeline v9.7.4` (OriginPro 2025b / 2026 COM automation on Windows).

## 8 Data Scenarios: Theme & Palette Showcase

![8 Data Scenarios Theme & Palette Guide](docs/8_scenarios_theme_palette_guide.png)

## Nature Communications / npj Editorial Open-L & Batch Anti-Hang Regression

![NC / npj Editorial & 6-Plot Batch Regression](docs/nc_npj_editorial_regression.png)

## Highlights

- **Clean Engineering & 4-Tier Paper Workspace (`init-workspace` / `sync-junction` / `schemas/`)**:
  - Single physical source of truth (`~/.config/magpie/library/skills/origin-sci-local`) linked via Windows Directory Junctions (`sync-junction -AllAgents`) to `.claude`, `.codex`, `.agents`, and `.gemini` (audited automatically by `doctor`).
  - `init-workspace <dir>` scaffolds `00_raw/`, `01_configs/`, `02_build/`, `03_release/`, and `paper_colors.json` so research data never pollutes the tool repo.
  - Draft-07 JSON Schemas (`schemas/figure_config.schema.json`, `schemas/paper_colors.schema.json`) auto-injected by `init-preset` for instant VS Code autocomplete & validation.
- **Scientific Data Adapter (`scripts/data_adapter.py` / `ingest-data`)**:
  - Ingests dirty CSV/TSV (UTF-8 BOM, `#`/`%`/`//` comments, blank lines, `NaN`/`inf`), Excel `.xlsx`, VASP NEB `neb.dat`/`spline.dat`, LAMMPS `log.lammps` thermo tables, and LAMMPS `rdf.dat`, with unit conversion (`eV_to_meV`) and error metrics (`MAE / RMSE / P90 / R²`).
- **Paper-Wide Entity Color Lock (`--color-lock`) & Seamless `--target journal|ppt` Overlay**:
  - Locks `DFT/Exp`, `DPA-3`, `MACE`, `NEP4`, `CHGNet`, and `Control` across Fig 1–SI without series-omission color drift.
  - Runtime `--target ppt` transparently compiles presentation typography/line-weights from a `--target journal` JSON without mutating the source file or overwriting 600 DPI journal exports.
- **Native Origin C Editorial Annotations & Live BBox Clamping (`highlight_bands` & `callouts`)**:
  - Compiles native Origin C `GROT_RECT` background bands (`sciorigin_local_add_band`, `BehindData = 1`) and padded callout cards (`sciorigin_local_style_callout`) during `before_export`, with live Page-% bounding-box clamping inside layer spines, horizontal-guide legend background masking, and single-pass WYSIWYG export.
- **Data-Scenario Style & Palette Advisor (`recommend-style` / `audit-palette`)**:
  - 12 built-in data scenarios + 10 curated publication themes (`cell_joule_editorial`, `nature_materials_airy`, `science_aaas_grand`, `nature_editorial_open`, `dft_mlip_nature`, `nature_jewel_crisp`, `nature_hero_accent`, `crameri_batlow`, `aps_prl_serif`, `ieee_bw_safe`) with smart empty-corner legend auto-placement, 4-edge + occupancy/aesthetic-score visual QA, WCAG 2.1 contrast, OKLab grayscale, and Machado (2009) CVD auditing.
- **5-Layer Anti-Hang & Zero-Leak Guard (`parallel_runner.py` & `mcp/server.py`)**:
  - Queueing cross-process COM mutex (`Global\SciOriginLocalAutomation`), single isolated COM slot with `--recycle-every 4`, fast-fail validation exit code (`10`) vs transient COM retry (`--max-retries 1`), two-factor `(PID, create_time)` reaping (never touches desktop `/dde` Origin or WPS), full engine+data SHA-256 `--resume`, and offline CI + live `self-test`.

## Quick Start

```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 1. Verify Junction health & run self-test (--quick static ~1s, --live real Origin 2025b E2E ~35s)
pwsh -NoProfile -File $local doctor
pwsh -NoProfile -File $local self-test --quick

# 2. Initialize a clean paper workspace
pwsh -NoProfile -File $local init-workspace D:\Papers\My_HfO2_Paper\figures

# 3. Auto-compile guardrail-clean configs from raw scientific data (8 physics scenes + 9 guardrails + square_1x1 parity)
pwsh -NoProfile -File $local doctor --uff-audit
pwsh -NoProfile -File $local init-preset auto --data .\parity.csv --intent "DFT vs DPA-3 energy parity" --color-lock --out .\fig1a.json
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme nature_editorial_open --data .\neb.dat --color-lock --out .\fig1b.json

# 4. One-command plot + 180 mm journal composite (PNG + PDF or native Origin LayoutPage compose_figure), or embed editable OLE into PPTX
pwsh -NoProfile -File $local plot-and-compose .\fig1a.json .\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --target journal --out .\Fig1_Composite.png
pwsh -NoProfile -File $local plot-and-embed .\fig1a.json .\fig1b.json --mode release --target ppt --pptx .\slides.pptx --slide-mode grid_1x2 --deck-title "Results Overview" --auto-heal 0
```

See [SKILL.md](SKILL.md) for the complete SOP, layout reference, and Origin 2025b notes.
