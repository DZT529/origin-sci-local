# origin-sci-local

Decoupled local scientific plotting & publication-figure extension on top of `origin-sci-pipeline` (OriginPro 2025b / 2026 COM automation on Windows).

## 8 Data Scenarios: Theme & Palette Showcase

![8 Data Scenarios Theme & Palette Guide](docs/8_scenarios_theme_palette_guide.png)

## Nature Communications / npj Editorial Open-L & Batch Anti-Hang Regression

![NC / npj Editorial & 6-Plot Batch Regression](docs/nc_npj_editorial_regression.png)

## Highlights

- **Scientific Data Adapter (`scripts/data_adapter.py` / `ingest-data`)**:
  - Ingests dirty CSV/TSV (UTF-8 BOM, `#`/`%`/`//` comments, blank lines, `NaN`/`inf`), Excel `.xlsx`, VASP NEB `neb.dat`/`spline.dat`, LAMMPS `log.lammps` thermo tables, and LAMMPS `rdf.dat`, with unit conversion (`eV_to_meV`) and error metrics (`MAE / RMSE / P90 / R²`). Wired directly into `init-preset --data`.
- **Paper-Wide Entity Color Lock (`--color-lock`)**:
  - Locks `DFT/Exp`, `DPA-3`, `MACE`, `NEP4`, `CHGNet`, and `Control` to fixed colors/markers/lines across Fig 1–SI (built-in defaults in `styles/scenario_rules.json` or custom `paper_colors.json`), preventing color drift even when a series is omitted.
- **Native Origin LabTalk Editorial Annotations (`highlight_bands` & `callouts`)**:
  - Configurable shaded background bands (`back = 1`) and text callouts (`attach = 2`) rendered directly inside Origin 2025b and WYSIWYG re-exported so `.opju` and PNG/TIFF stay 100% identical.
- **Data-Scenario Style & Palette Advisor (`recommend-style` / `audit-palette`)**:
  - 9 built-in data scenarios + 7 curated zero-grid publication themes (`nature_editorial_open`, `dft_mlip_nature`, `nature_jewel_crisp`, `nature_hero_accent`, `crameri_batlow`, `aps_prl_serif`, `ieee_bw_safe`) with pure-Python WCAG 2.1 contrast, OKLab grayscale, and Machado (2009) CVD auditing.
- **One-Command Journal Composite (`plot-and-compose`) & PPT OLE Assembly (`plot-and-embed`)**:
  - 9 Nature/Science layouts (`1x2`, `1x3`, `2x2`, `2x3`, `3x2`, `hero_left_1x2`, `hero_top_1x2`, `hero_top_1x3`, `mosaic_2plus3`) at 89/180/183 mm 300 DPI (PNG + physical-size PDF) with `--tag-style nature|science|paren`.
- **5-Layer Anti-Hang & Zero-Leak Guard (`parallel_runner.py` & `mcp/server.py`)**:
  - Isolated single COM slot with `--recycle-every 4` clean worker recycling (synced into MCP persistent worker), `--max-retries 1` transient timeout retry, pre-run `-Embedding` PID whitelist orphan guard (never touches desktop `/dde` Origin or WPS), live stderr progress/heartbeat, and one-command `self-test` (`--quick` / `--live`).

## Quick Start

```powershell
$local = ".\scripts\invoke_local.ps1"

# 1. One-command self-test (--quick static, --live real Origin 2025b E2E)
pwsh -NoProfile -File $local self-test --quick
pwsh -NoProfile -File $local self-test --live

# 2. Recommend style & audit palette
pwsh -NoProfile -File $local recommend-style --data-type truth_models --n-series 4 --journal nature
pwsh -NoProfile -File $local audit-palette --palette nature_jewel_crisp --n-series 5

# 3. Scaffold with real data + paper-wide entity color lock
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme nature_editorial_open --data .\neb.dat --color-lock --out .\fig1a.json
pwsh -NoProfile -File $local init-preset tpl_mlip_error_cdf --target journal --theme nature_editorial_open --data .\cdf.csv --color-lock --out .\fig1b.json

# 4. One-command plot + 180 mm journal composite (PNG + PDF)
pwsh -NoProfile -File $local plot-and-compose .\fig1a.json .\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --target journal --out .\Fig1_Composite.png
```

See [SKILL.md](SKILL.md) for the full workflow, layout reference, and Origin 2025b notes.
