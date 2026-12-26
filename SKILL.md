---
name: origin-sci-local
description: Local decoupled wrapper on top of origin-sci-pipeline (v9.6.0) with 7 curated Nature/Science/NC/npj/PRL/IEEE zero-grid themes, scientific data adapter (CSV/Excel/VASP NEB/LAMMPS), paper-wide entity color locking, native LabTalk highlight bands & callouts, 5-layer anti-hang Origin COM batch runner, isolated 4-tier paper workspace scaffolding (`init-workspace`), one-command journal composite (`plot-and-compose`) & PPT OLE assembler (`plot-and-embed`), and `self-test` regression suite.
---

# OriginSci Local Extension (`origin-sci-local`)

## 目录与工程架构（单一事实源）
- **开发主仓（Git 唯一物理源）**：`C:\Users\PC\.config\magpie\library\skills\origin-sci-local\`
- **运行软链（Claude Code 镜像）**：`C:\Users\PC\.claude\skills\origin-sci-local\`（通过 Windows `Junction` 目录联接直指主仓，物理零拷贝；`doctor` 自动巡检软链健康，异常时跑 `sync-junction` 一键修复）
- **环境与配置层**：`env\local_config.json`（可选覆盖默认 `D:\conda-envs\hfo2-plot\python.exe` 与锁等待毫秒数）、`env\environment.yml`、`schemas\figure_config.schema.json`（VS Code 自动补全）
- **论文数据与引擎严格隔离**：日常绘图一律通过 `init-workspace <论文目录>` 在科研数据盘建立 `00_raw / 01_configs / 02_build / 03_release` 四层工作区，**严禁将具体课题数据写入本工具仓库**。

## 30 秒速查（标准作业流 SOP）
```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 0. 开新论文/组会：一键初始化四层隔离工作区（自动生成带 Schema 的 paper_colors.json 锁色表）
pwsh -NoProfile -File $local init-workspace D:\Papers\2027_HfO2_MLIP\figures
cd D:\Papers\2027_HfO2_MLIP\figures

# 1. 环境体检与软链巡检（--quick 纯静态 1 秒不弹 Origin；--live 实机跑 2 图 + 180mm 拼版 + 零泄漏门禁）
pwsh -NoProfile -File $local doctor
pwsh -NoProfile -File $local self-test --quick

# 2. 按数据场景自动选主题 / 审计色盲与灰度安全 / 预检脏 CSV、VASP NEB、LAMMPS 数据
pwsh -NoProfile -File $local recommend-style --data-type truth_models --n-series 4 --journal nature --target journal
pwsh -NoProfile -File $local audit-palette --palette nature_jewel_crisp --n-series 5
pwsh -NoProfile -File $local ingest-data .\00_raw\neb.dat --metrics --convert-unit eV_to_meV

# 3. 灌入真实数据 + 锁死全论文实体颜色（自动写入 $schema，DFT/DPA-3/MACE/NEP4 跨图永不串色）
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme nature_editorial_open --data .\00_raw\neb.dat --color-lock .\paper_colors.json --output-dir .\02_build\fig1a --out .\01_configs\fig1a.json
pwsh -NoProfile -File $local init-preset tpl_mlip_error_cdf --target journal --theme nature_editorial_open --data .\00_raw\cdf.csv --color-lock .\paper_colors.json --output-dir .\02_build\fig1b --out .\01_configs\fig1b.json

# 4. 配置门禁预检与大小写/字号自动修复
pwsh -NoProfile -File $local validate .\01_configs\fig1a.json --target journal --fix
pwsh -NoProfile -File $local validate .\01_configs\fig1b.json --target journal --fix

# 5A. 论文投稿：一键出图 + 拼装 180mm 顶刊双栏组合大图（同步输出高清 PNG + 物理尺寸矢量 PDF）
pwsh -NoProfile -File $local plot-and-compose .\01_configs\fig1a.json .\01_configs\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --target journal --out .\03_release\Fig1_Composite.png

# 5B. 组会汇报：直接复用同一套 JSON，运行时无损编译 PPT 大字粗线版并嵌入 16:9 可双击编辑 Origin OLE
pwsh -NoProfile -File $local plot-and-embed .\01_configs\fig1a.json .\01_configs\fig1b.json --mode release --target ppt --pptx .\03_release\slides.pptx --slide-mode grid_1x2 --deck-title "Results Overview" --auto-heal 0
```

## 六大端到端核心能力与健壮性门禁
1. **科学数据直通适配器（`scripts\data_adapter.py` / `ingest-data`）**：
   - 原生支持带 UTF-8 BOM、注释行（`#`/`%`/`//`）、空行、`NaN`/`inf` 的脏 CSV/TSV，Excel `.xlsx`，VASP NEB `neb.dat`/`spline.dat`，LAMMPS `log.lammps` 热力学表与 `rdf.dat`；内置 `eV_to_meV` 换算与 `MAE / RMSE / P90 / R²` 统计。
2. **全论文跨图实体锁色（`--color-lock`）**：
   - 读取 `styles\scenario_rules.json["entity_color_lock_defaults"]` 或工作区 `paper_colors.json`，按实体名锁定 `DFT/Exp`（纯黑 `#000000` 空心圆）、`DPA-3`（深青 `#008B8B`）、`MACE`（橄榄绿 `#6B9E1F`）、`NEP4`（珊瑚红 `#D64045`）、`CHGNet`（靛紫 `#5A21B5`）、`Control`（冷灰蓝 `#64748B`），缺系列绝不顺位串色。
3. **顶刊叙事高亮带与标注框（`highlight_bands` & `callouts`）**：
   - 在图 JSON 顶层或 `panels[0]` 中配置（带 `$schema` 自动补全与 `validate` 预检）：
     - 纵向 X 高亮带：`{"x_min": 0.35, "x_max": 0.65, "color": "#DBEAFE", "transparency": 72, "label": "TS region"}`（亦兼容 `x0`/`x1` 或 `"range": [0.35, 0.65]`）
     - 横向 Y 高亮带：`{"y_min": 0.0, "y_max": 30.0, "color": "#DCFCE7", "transparency": 75, "label": "Target zone"}`（或 `"axis": "y", "range": [0, 30]`）
     - 坐标绑定标注框：`{"text": "\\g(D)E\\+(++) = 1.12 eV", "x": 0.52, "y": 1.32, "color": "#1F2937", "box": true}`
   - `scripts\opju_polish.py` 对动态文本执行 LabTalk 安全转义，并在重导出时采用**临时文件校验 + `os.replace` 原子替换**，杜绝 0 字节残损图，确保 `.opju` 与 PNG/TIFF 100% 一致。
4. **运行时 `--target journal|ppt` 无损自适应覆盖**：
   - CLI 的 `--target` 拥有最高覆盖权：拿 `--target journal` 创建的 JSON 直接运行 `--target ppt`（如 `plot-and-embed`）时，`parallel_runner.py` 会在隔离临时区自动编译大字粗线 `presentation_4_3` 派生配置并将产物分流至 `*_ppt` 目录，**不篡改原 JSON、不覆盖论文 600 DPI 产物**。
5. **五层多图防卡死、跨进程互斥与真·断点续跑（`parallel_runner.py` & `mcp\server.py`）**：
   - 全局命名互斥锁 `Global\SciOriginLocalAutomation` 支持排队等待（默认 20s，可由 `env/local_config.json` 配置），防止 CLI 批处理与 MCP 常驻 Worker 并发撞车；
   - 单隔离 COM 槽位每 **4 张图**干净回收重启（`--recycle-every 4`），结合 Win32 Job Object 与 `(PID, create_time)` 双因子认领回收，**绝不触碰**桌面交互式 Origin（`/dde`）及 WPS/PowerPoint；
   - **分级退出码**：配置/物理门禁错误返回 `Exit 10`（立即快速失败，0 重试），仅对 COM 超时/管道断开等瞬态故障执行进程清理与 `--max-retries 1` 重试；
   - `--resume` 同时校验 **有效配置 SHA-256 + 关联外部数据文件 SHA-256 + 引擎/主题规则库 SHA-256**，任何数据、主题或目标模式变动均自动精准重绘。
6. **一键顶刊拼版与实机回归门禁（`plot-and-compose` & `self-test`）**：
   - 支持 `1x2`/`1x3`/`2x2`/`2x3`/`3x2`/`hero_left_1x2`/`hero_top_1x2`/`hero_top_1x3`/`mosaic_2plus3` 9 种版式与 89/180/183 mm 物理栏宽；
   - 每次修改 `scripts\` 或 `styles\` 后运行 `invoke_local.ps1 self-test --live`（约 35s），自动验收实机出图、标注生效、180 mm 拼版及 `-Embedding` 进程零残留。

## 7 套精选零网格出版级主题决策表
| 数据场景 | 推荐主题 (`--theme`) | 推荐色板 (`--palette`) | 典型模板与规范 |
| :--- | :--- | :--- | :--- |
| **NC / npj 现代开放编辑风** | `nature_editorial_open` | `nature_editorial_print` | 开放 L 形细炭黑轴 `#222222`、短刻度朝外、轴标题 8pt 加粗 / 刻度 7pt 常规 |
| **真值 + 多模型曲线**（DFT vs MLIP） | `dft_mlip_nature` *(默认)* | `dft_mlip_semantic` | `tpl_neb_barrier` / `tpl_line_band` / `tpl_md_rdf`；真值 `#000000` 空心圆 + 模型粗实线 |
| **无序多类别公平对比**（3~6 组） | `nature_jewel_crisp` | `nature_jewel_crisp` | `tpl_box_jitter` / `tpl_dumbbell_delta` / `tpl_forest_ci` / `tpl_violin_dist` |
| **主角高亮 + 基线/消融** | `nature_hero_accent` | `nature_mono_accent` | `tpl_mlip_error_cdf` / `tpl_dumbbell_delta`；主角朱红粗实线置顶，基线冷灰蓝虚线 |
| **有序连续参数扫描**（温度/偏压/浓度） | `crameri_batlow` | `crameri_batlow` | `tpl_line_band` / `tpl_ridge_spectra` / `tpl_arrhenius_fit`；感知均匀、严禁 Jet/Rainbow |
| **物理/化学传统衬线顶刊**（PRL/JACS） | `aps_prl_serif` | `aps_prl_classic` | `tpl_dft_dos` / `tpl_dft_defect_formation`；全图 Times New Roman + 四边框向内刻度 |
| **黑白打印 / IEEE / 严苛色盲安全** | `ieee_bw_safe` | `ieee_bw_safe` | 亮度阶梯排序 + 强制不同线型与符号冗余编码 |

## Origin 2025b 强制避坑规则
- **严禁直接画传统 `COLUMN` 柱状图**：上游 `origin-sci-pipeline` v9.6.0 在 Origin 2025b 上调 `COLUMN` 易触发 `OriginObject_GetTheme` COM 异常；分组对比一律优先选用 `tpl_box_jitter`、`tpl_dumbbell_delta` 或 `tpl_forest_ci`。
- **窗口配额卫生**：`opju_polish.py` 自动清理 0 行空 `Book1` 与 0 曲线空图窗（单图仅占 2 窗口，兼容学习版 12 窗口上限）。
