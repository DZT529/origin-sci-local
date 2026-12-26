---
name: origin-sci-local
description: Local decoupled wrapper on top of origin-sci-pipeline (v9.6.0) with 7 curated Nature/Science/NC/npj/PRL/IEEE themes, scientific data adapter (CSV/Excel/VASP NEB/LAMMPS), paper-wide entity color locking, native LabTalk highlight bands & callouts, 5-layer anti-hang Origin COM batch runner, one-command journal composite (`plot-and-compose`) & PPT OLE assembler (`plot-and-embed`), and `self-test` regression suite.
---

# OriginSci Local Extension (`origin-sci-local`)

本扩展层与上游 `origin-sci-pipeline` 完全解耦：上游升级时不覆盖本目录的防卡死批处理调度器、7 套精选顶刊主题库、科学数据适配器、全论文实体锁色、原生 LabTalk 叙事标注、多图拼版与本地 MCP 服务。

## 30 秒速查（常用一条龙命令）
```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 1. 一键全链路体检（--quick 纯静态 1 秒；--live 实机跑 2 图 + 180mm 拼版 + 零泄漏门禁）
pwsh -NoProfile -File $local self-test --quick
pwsh -NoProfile -File $local self-test --live

# 2. 按数据场景自动选主题 / 检查色盲与灰度安全 / 预检脏 CSV、VASP NEB、LAMMPS 数据
pwsh -NoProfile -File $local recommend-style --data-type truth_models --n-series 4 --journal nature --target journal
pwsh -NoProfile -File $local audit-palette --palette nature_jewel_crisp --n-series 5
pwsh -NoProfile -File $local ingest-data .\neb.dat --metrics --convert-unit eV_to_meV

# 3. 灌入真实数据 + 锁死全论文实体颜色（DFT/DPA-3/MACE/NEP4 跨图永不串色）
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme nature_editorial_open --data .\neb.dat --color-lock --out .\fig1a.json
pwsh -NoProfile -File $local init-preset tpl_mlip_error_cdf --target journal --theme nature_editorial_open --data .\cdf.csv --color-lock --out .\fig1b.json

# 4. 一键出图 + 拼装 180mm 顶刊双栏组合大图（同时输出 300 DPI PNG + 物理尺寸 PDF）
pwsh -NoProfile -File $local plot-and-compose .\fig1a.json .\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --target journal --out .\Fig1_Composite.png

# 5. 一键出图 + 拼装 16:9 可双击编辑 Origin OLE 汇报 PPTX
pwsh -NoProfile -File $local plot-and-embed .\fig1a.json .\fig1b.json --mode release --target ppt --pptx .\slides.pptx --slide-mode grid_1x2 --deck-title "Results Overview" --auto-heal 0
```

## 五大端到端核心能力
1. **科学数据直通适配器（`scripts\data_adapter.py` / `ingest-data`）**：
   - 支持带 UTF-8 BOM、注释行（`#`/`%`/`//`）、空行、`NaN`/`inf` 的脏 CSV/TSV，Excel `.xlsx`，VASP NEB `neb.dat`/`spline.dat`，LAMMPS `log.lammps` 热力学表与 `rdf.dat`。
   - 内置单位换算（如 `eV_to_meV`）与误差指标计算（`MAE / RMSE / P90 / R²`）；`init-preset --data` 自动调用该适配器清洗后灌图。
2. **全论文跨图实体锁色（`--color-lock`）**：
   - 默认读取 `styles\scenario_rules.json["entity_color_lock_defaults"]`（或传入自定义 `paper_colors.json`），按系列名把 `DFT/Exp`（纯黑 `#000000` 空心圆）、`DPA-3`（深青 `#008B8B`）、`MACE`（橄榄绿 `#6B9E1F`）、`NEP4`（珊瑚红 `#D64045`）、`CHGNet`（靛紫 `#5A21B5`）、`Control`（冷灰蓝 `#64748B`）锁死。即使某张图缺了某个模型，其余模型颜色与符号绝不按列顺位漂移。
3. **顶刊叙事高亮带与标注框（`highlight_bands` & `callouts`）**：
   - 在任意图 JSON 顶层或 `panels[0]` 中直接配置：
     - `"highlight_bands": [{"x_min": 0.35, "x_max": 0.65, "color": "#DBEAFE", "transparency": 72, "label": "TS region"}]`
     - `"callouts": [{"text": "Ea = 1.12 eV", "x": 0.52, "y": 1.32, "color": "#1F2937", "box": true}]`
   - `scripts\opju_polish.py` 通过 Origin 2025b 原生 LabTalk 绘制（`back = 1` 置于数据线底层、`attach = 2` 绑定坐标刻度）并自动触发所见即所得重导（WYSIWYG re-export），保证 `.opju` 与导出 PNG/TIFF 100% 一致。
4. **五层多图批处理防卡死与进程零残留（`parallel_runner.py` & `mcp\server.py`）**：
   - 多图默认串行化至单隔离 COM 槽位，每 **4 张图**自动干净回收重启一次（`--recycle-every 4`，MCP 持久 worker 同步启用）；
   - 单图硬超时保护 + 偶发管道异常自动强杀新产生孤儿 `-Embedding` 并重试 1 次（`--max-retries 1`）；
   - 启动前快照 `-Embedding` PID 白名单，结合 Win32 Job Object 与 `(PID, create_time, nonce)` 双因子校验，**绝不触碰**用户已打开的桌面交互 Origin（`/dde`）及 WPS（`wpp.exe`）；
   - 实时向 `stderr` 输出逐图进度与耗时，支持 `--resume` 三哈希断点续跑与 `--quiet` 静默模式。
5. **一键顶刊拼版与自检回归（`plot-and-compose` & `self-test`）**：
   - `plot-and-compose` 一条命令串联 `validate -> parallel_runner -> compose_journal_figure.py`（支持 `1x2`/`1x3`/`2x2`/`2x3`/`3x2`/`hero_left_1x2`/`hero_top_1x2`/`hero_top_1x3`/`mosaic_2plus3` 共 9 种版式、89/180/183 mm 物理宽度、300 DPI PNG + 物理尺寸 PDF、`--tag-style nature|science|paren`）。
   - `self-test`（`--quick` / `--live`）在每次改动后一键回归全部模块编译、主题/场景规则、锁色、数据适配器、实机 Origin 2025b 出图、180 mm 拼版与进程零残留。

## 7 套精选出版级主题与场景决策（`styles\themes.json` & `styles\scenario_rules.json`）
全局默认主题为 `dft_mlip_nature`（纯白底零网格、纯黑封闭四边框、黑色空心圆标真值 + 粗实线画模型）。按数据场景选用：

| 数据场景 | 推荐主题 (`--theme`) | 推荐色板 (`--palette`) | 典型模板与规范 |
| :--- | :--- | :--- | :--- |
| **NC / npj 现代开放编辑风** | `nature_editorial_open` | `nature_editorial_print` | 开放 L 形细炭黑轴 `#222222`（隐藏上/右框线）、短刻度朝外、轴标题加粗/刻度常规体、支持 `highlight_bands` |
| **真值 + 多模型曲线**（DFT vs MLIP） | `dft_mlip_nature`（默认） | `dft_mlip_semantic` | `tpl_neb_barrier` / `tpl_line_band` / `tpl_md_rdf`；真值 `#000000` 空心圆 `○` + 模型粗实线 |
| **无序多类别公平对比**（3~6 组） | `nature_jewel_crisp` | `nature_jewel_crisp` | `tpl_box_jitter` / `tpl_dumbbell_delta` / `tpl_forest_ci` / `tpl_violin_dist` |
| **主角高亮 + 基线/消融** | `nature_hero_accent` | `nature_mono_accent` | `tpl_mlip_error_cdf` / `tpl_dumbbell_delta`；主角朱红粗实线置顶，基线冷灰蓝虚线 |
| **有序连续参数扫描**（温度/偏压/浓度） | `crameri_batlow` | `crameri_batlow` | `tpl_line_band` / `tpl_ridge_spectra` / `tpl_arrhenius_fit`；感知均匀、严禁 Jet/Rainbow |
| **物理/化学传统衬线顶刊**（PRL/JACS） | `aps_prl_serif` | `aps_prl_classic` | `tpl_dft_dos` / `tpl_dft_defect_formation`；全图 Times New Roman + 四边框向内刻度 |
| **黑白打印 / IEEE / 严苛色盲安全** | `ieee_bw_safe` | `ieee_bw_safe` | 亮度阶梯排序 + 强制不同线型与符号冗余编码 |
| **正负零点发散 / 双 Y 轴耦合** | `nature_jewel_crisp` / `dft_mlip_nature` | `crameri_vik` / `ted_crimson_violet` | `tpl_heatmap`（零点纯白对称）/ `tpl_dual_y`（左右 Y 轴刻度与标题严格同色绑定） |

## 常用维护命令与 Origin 2025b 注意事项
- **环境与双版本 Origin 检查**：`invoke_local.ps1 doctor` / `switch-origin`（自动锁定 `D:\conda-envs\hfo2-plot\python.exe`，`preflight` 自动检查 `pandas`/`pptx`/`win32com`/`PIL`/`psutil`）。
- **三档模式（`--mode fast|regression|release`）**：`fast` 跳过后置审计用于快速调样式；`regression`（默认）与 `release` 执行全套 `.opju` + PDF + PNG 边缘零裁切审计并输出 `run_manifest.json`（支持 `--resume` 增量续跑与 `--manifest` 直读拼装）。
- **Origin 2025b 已知限制与自动规避**：
  - 上游 `origin-sci-pipeline` v9.6.0 对 `COLUMN` 柱状图在 Origin 2025b 上易触发 `OriginObject_GetTheme` 异常，优先使用 `tpl_box_jitter`、`tpl_dumbbell_delta` 或 `tpl_forest_ci`。
  - `opju_polish.py` 自动注入 `\b(...)` 富文本真加粗、同步 `Book2` 列名与 `@C` 动态图例、清理 0 曲线空图窗与空 `Book1`（单图仅占 2 窗口，兼容学习版 12 窗口上限），并在多图组合时支持 `"hide_title": true` 隐藏单图顶标题。
  - 3D 晶体结构 + 可编辑 Origin OLE 混合主图拼装仍由 `postprocess\build_journal_figure.py` 提供（支持 `--inputs` 与 `--manifest`）。
