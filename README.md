[assets/hero_banner.png]

# origin-sci-local — 面向 AI Agent 的本机 OriginPro 零提示词科研绘图与汇报装配扩展

**简体中文** | [English](README_EN.md)

[[https://img.shields.io/badge/version-1.11.0-0F4D92]](https://github.com/DZT529/origin-sci-local/releases/tag/v1.11.0)
[[https://img.shields.io/badge/upstream-OriginSci%20v9.7.4-2E7D8A]](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills)
[[https://img.shields.io/badge/OriginPro-2025b%20%2F%202026%2B%20COM-C24D17]](#sec-compat)
[[https://img.shields.io/badge/21%20Scenes%20%C2%B7%2052%20Modes%20%C2%B7%209%20figures4papers-4A7C59]](#sec-scenes)
[[https://img.shields.io/badge/Agents-Claude%20%7C%20Codex%20%7C%20Agents%20%7C%20Gemini-6B4C8C]](#sec-agents)
[[https://github.com/DZT529/origin-sci-local/actions/workflows/ci.yml/badge.svg]](https://github.com/DZT529/origin-sci-local/actions/workflows/ci.yml)

[设计底线](#sec-guarantees) · [与官方上游分工](#sec-upstream) · [快速开始](#sec-quickstart) · [四端 Agent 部署](#sec-agents) · [开箱 Prompt](#sec-prompts) · [核心能力](#sec-capabilities) · [21 类场景与主题](#sec-scenes) · [全谱系展示拼版（24 图）](#sec-gallery) · [版本支持](#sec-compat) · [目录结构](#sec-layout) · [精简 6 工具 MCP 与 PPT OLE](#sec-mcp)

`origin-sci-local` 是构建在官方上游 [Jakiewbe/Origin-Sci-pipeline-Skills](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills)（`v9.7.4`）之上的**零入侵本机解耦扩展层**，深度融合 [ChenLiu-1996/figures4papers](https://github.com/ChenLiu-1996/figures4papers) 顶刊/顶会版式语法。无需用户在提示词中点名图型或手写繁琐 JSON，通过 `auto-plot` 一条命令即可直读实验室仪器与第一性原理/分子动力学原始数据，自动完成物理意图识别、10 条确定性物理护栏校验、上游 `cmd_validate_config` 契约预检、原生可双击编辑 `.opju` 渲染及 PowerPoint 可编辑 OLE 装配。

<a id="sec-guarantees"></a>
## 设计底线

| 常见痛点 | 怎么解决 | 守住的边界 |
| :--- | :--- | :--- |
| 原始仪器/计算文件格式杂，要先写脚本洗数据 | `data_adapter.py` 原生直读 Keithley B1500A `DataName/DataValue`、Origin 三行副表头（`Long Name + Units + Comments` 自动折叠单位）、`np.savetxt`/VASP `#` 注释表头 `.dat`、VASP `neb.dat`、LAMMPS `log.lammps`/`rdf.dat`、UTF-16/GB18030 与脏 CSV/XLSX。 | 绝不把半导体漏极电流 `Id` 误删为主键列；亚阈值负漏电噪声自动折叠为 `log10 abs(I_DS)` 对数坐标，零数据点丢失。 |
| 用户必须写长 Prompt 点名“用哑铃图/森林图/反转结合能” | `physics_intent.py` 根据列名、量纲、跨量级动态跨度、双向回滞翻转次数与二维笛卡尔网格指纹，在 **21 类物理/统计场景 + 上游 52 种原生模式 + 9 大 `figures4papers` 原型** 中零术语自动路由。 | XPS 强制设 `x_axis.invert=true`（高→低 eV）；首列为 `Freq` 的 EIS 自动重绑 `1:1` `-Z'' vs Z'`；3 列 `(X,Y,Z)` 网格自动透视为 `matrix_heatmap`。 |
| 改上游代码导致官方更新冲突，或本地校验过了上游却报错 | 对上游 `origin-sci-pipeline` 保持 **100% 只读零修改**（Magpie 并行自动同步）；`validate_config` 内置 `v9.7.3 -> v9.7.4` `LayoutSpec` 无损转译并实时桥接上游 `cmd_validate_config`。 | 任何字段或枚举不兼容（如 `band_structure.energy_reference`）在启动 Origin COM 前即被静态拦截或 `--fix` 自动修复。 |
| 同一张图投稿要 89 mm / 600 DPI，组会 PPT 又要粗线大字 | 同一份配置支持 `--target journal` 或 `--target ppt` 运行时内存中动态派生字号、线宽与页面规格，配合 `--color-lock` 锁定整篇论文跨图实体配色（如 `DFT=#000000`、`DPA-3=#008B8B`）。 | 不污染源 JSON、不覆盖 600 DPI 期刊产物；自动补偿 Origin 2025b `layer.fixed=0` 字号缩放因子。 |
| COM 弹窗卡死、残留后台进程，或未激活水印混入汇报 PPT | 跨进程排队互斥锁 `Global\SciOriginLocalAutomation` + 每 4 任务热回收 + `(PID, create_time)` 双因子清理 `-Embedding` 进程；嵌入 PPT 前执行四象限 + 页边距 `#00FFFF` 纯青色像素扫描。 | 绝不误杀用户桌面 `/dde` Origin 或 WPS；检出 Origin Demo 水印立即阻断写入 `.pptx`；全链路 `PYTHONNOUSERSITE=1` 隔离用户态包冲突。 |

<a id="sec-upstream"></a>
## 与官方上游仓库的架构分工

本仓库**不替代、不复刻**上游渲染内核，而是作为本机科研工作流的智能前置编译器、安全守护层与汇报交付桥接器，与官方仓库并行共存：

| 维度 | 官方上游 [`Origin-Sci-pipeline-Skills`](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills) (`v9.7.4`) | 本仓库 `origin-sci-local` (`v1.11.0`) |
| :--- | :--- | :--- |
| 核心定位 | 跨学科通用 OriginPro 原生渲染内核（4 层架构 · 31 模块 · 52 规范模式） | 零提示词实验室数据直读、物理护栏前置编译、防卡死调度与 PPT 交付层 |
| 原始数据入口 | 标准清洗后 CSV / Excel（`propose` 起草） | 直读 Keithley B1500A、Origin 多行单位表、VASP `#` 注释 `.dat`/`neb.dat`、LAMMPS、UTF-16 + 多文件 `auto-plot --merge` |
| 意图与版式路由 | 13 套 `style_*` 学科预设 + 显式 `mode` 配置 | 21 类物理/统计指纹零术语识别 + `figures4papers` 9 大顶会/顶刊原型 + 11 套出版主题 + 跨图 `--color-lock` |
| 校验与水印防线 | `validator.py` + `spatial_digest` 五维视觉评分 | 10 条确定性物理护栏 + 实时桥接上游 `cmd_validate_config` + 四象限 `#00FFFF` Demo 水印 PPT 阻断门禁 |
| 已有 `.opju` 局部编辑 | 原生提供 D1–D6 安全局部编辑、`extract-style`、`audit-paper` | 自动识别编辑诉求并无冲突让渡/协同调用上游 CLI |
| MCP 接入形态 | 可选 18 工具 MCP 适配器（`integrations/originsci_mcp`） | 零外部 SDK 依赖的 **精简 6 工具常驻热会话 MCP**（`mcp/server.py`，极低上下文开销） |

<a id="sec-quickstart"></a>
## 快速开始

### 依赖与环境

推荐在独立 Conda 环境（默认自动绑定 `D:\conda-envs\hfo2-plot\python.exe`，亦可通过环境变量 `SCIORIGIN_PYTHON` 或 `env/local_config.json` 指定）安装依赖：

```bash
pip install originpro numpy scipy pandas openpyxl pillow pymupdf python-pptx psutil pywin32
```

<a id="sec-agents"></a>
### 四端 Agent 一键联接部署

以 Magpie 技能库目录为唯一物理真源，通过 Windows 目录联接（Directory Junction）同步至本机所有主流 AI Agent，零双份拷贝漂移：

| Agent 宿主 | 联接路径 | 一键同步与健康核验 |
| :--- | :--- | :--- |
| Magpie 主库（物理真源） | `%USERPROFILE%\.config\magpie\library\skills\origin-sci-local` | `git pull` 直接更新真源 |
| Claude Code | `%USERPROFILE%\.claude\skills\origin-sci-local` | `pwsh -NoProfile -File .\scripts\sync_junction.ps1 -AllAgents` |
| Codex CLI | `%USERPROFILE%\.codex\skills\origin-sci-local` | 同上（自动校验 Junction 指向） |
| Antigravity / Cursor / `.agents` | `%USERPROFILE%\.agents\skills\origin-sci-local` | 同上（缺失时自动创建联接） |
| Gemini CLI | `%USERPROFILE%\.gemini\config\skills\origin-sci-local` | 运行 `invoke_local.ps1 doctor` 一键核验四端状态 |

### 常用命令

所有子命令 `stdout` 严格输出**单一合法 JSON 对象**，方便 Agent 程序化解析：

```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 1. 静态环境体检、Origin User Files 污染审计与快速离线自检（不弹 Origin 窗口，~1s）
pwsh -NoProfile -File $local doctor
pwsh -NoProfile -File $local doctor --uff-audit
pwsh -NoProfile -File $local self-test --quick

# 2. 初始化 4 层隔离论文工作区（00_raw / 01_configs / 02_build / 03_release + paper_colors.json）
pwsh -NoProfile -File $local init-workspace D:\Papers\HfO2_Paper\figures

# 3. 推荐黄金路径：单文件或多文件零提示词一键出图（--dry-run 仅编译校验；--skip-origin 2秒极速高清预览+Source_Data.xlsx）
pwsh -NoProfile -File $local auto-plot .\00_raw\b1500a_idvg.csv --target journal --color-lock
pwsh -NoProfile -File $local auto-plot .\00_raw\m_HfO2.csv .\00_raw\o_HfO2.csv .\00_raw\t_HfO2.csv --merge overlay --out-dir .\02_build\fig_xrd
pwsh -NoProfile -File $local auto-plot .\00_raw\eis.csv .\00_raw\hzo_pe.csv --merge multipanel --target ppt --out-dir .\02_build\fig_ab

# 4. 物理意图探针、确定性物理护栏修复与三哈希增量续跑
pwsh -NoProfile -File $local inspect-intent .\00_raw\band.dat --journal nature_materials
pwsh -NoProfile -File $local validate .\01_configs\fig1a.json .\01_configs\fig1b.json --target journal --fix
pwsh -NoProfile -File $local run-parallel .\01_configs\fig1a.json .\01_configs\fig1b.json --target journal --resume

# 5. 跨图 180 mm 顶刊拼版（栅格+矢量 PDF 或原生可编辑 Origin LayoutPage）与 PPT 可双击编辑 OLE 嵌入
pwsh -NoProfile -File $local plot-and-compose .\01_configs\fig1a.json .\01_configs\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --out .\03_release\Fig1.png
pwsh -NoProfile -File $local plot-and-embed .\01_configs\fig1a.json .\01_configs\fig1b.json --target ppt --pptx .\03_release\GroupMeeting.pptx --slide-mode grid_1x2
pwsh -NoProfile -File $local build-hybrid --inputs .\00_raw\POSCAR .\02_build\fig1a\fig1a.opju --pptx .\03_release\Hybrid_Slide.pptx
```

### 最小配置示例

#### 方式 A：零 JSON 一键直出（90% 场景推荐）

直接将原始数据交给 `auto-plot`，编译器自动落盘带 `$schema` 与完整视觉参数的 `*_auto.json` 并完成校验与出图：

```powershell
pwsh -NoProfile -File $local auto-plot .\00_raw\parity_dft_dpa3.csv --journal nature_materials --color-lock
```

#### 方式 B：显式声明原生领域模式（如含 `K/U` 路径真断点与自旋极化的 `band_structure`）

```json
{
  "$schema": "../schemas/figure_config.schema.json",
  "mode": "band_structure",
  "title": "Spin-Polarized Band Structure",
  "output_dir": "./02_build/fig_band",
  "theme": "nature_materials_airy",
  "style_preset": "style_arial_clean",
  "journal_spec": "nature_single_89mm",
  "k": [0.0, 0.5, 1.0, 1.0, 1.5, 2.0],
  "k_path": {
    "ticks": [0.0, 1.0, 2.0],
    "labels": ["\\g(G)", "K|U", "X"],
    "break_before_rows": [3]
  },
  "energy_reference": "fermi_relative",
  "fermi_line": true,
  "band_groups": [
    { "name": "Spin ↑", "bands": [[-0.2, -0.6, -0.9, -0.4, -0.1, 0.0]], "color": "#1D4ED8", "line_style": "solid" },
    { "name": "Spin ↓", "bands": [[-0.25, -0.65, -0.95, -0.45, -0.15, -0.05]], "color": "#DC2626", "line_style": "dash" }
  ],
  "export": { "formats": ["tif", "pdf"], "dpi": 600, "crop": "page" }
}
```

<a id="sec-prompts"></a>
## 开箱 Prompt 模板（发给 AI 直接套用）

### 1. 原始实验 / 计算数据零术语直出
> 用 `origin-sci-local` 直接把 `D:\Exp\202701\b1500a_sweep.csv`（以及 `xps_hf4f.csv`、`eis_nyquist.csv`）画成 Nature Materials 投稿级矢量 PDF、600 DPI TIFF 和可双击编辑 `.opju`，自动识别物理场景并过完所有物理护栏校验。

### 2. 多样品单文件集合一键叠图或拼成 `(a)(b)(c)` 多面板
> 这三个文件 `m_HfO2.csv`、`o_HfO2.csv`、`t_HfO2.csv` 是不同退火相的 XRD 数据，用 `origin-sci-local` 的 `auto-plot --merge overlay` 一键合成纵向错位瀑布图；再把 `eis.csv` 和 `pe_loop.csv` 用 `--merge multipanel` 拼成 1×2 双栏组图。

### 3. 整篇论文跨图锁色 + 投稿与组会 PPT 双版本同源生成
> 在 `D:\Papers\HfO2_MLP\figures` 初始化隔离工作区，开启 `--color-lock` 锁定整篇论文中 `DFT`、`DPA-3`、`NEP4` 的颜色，先出 89 mm / 600 DPI 期刊版，再用同一套配置切 `--target ppt` 导出大字号粗线版并作为可编辑 OLE 对象嵌入 `周报.pptx`。

### 4. VESTA 晶体结构 + Origin 曲线混合装配汇报页
> 用 `origin-sci-local` 的 `build-hybrid` 把 `POSCAR_Vo2+` 用本机 VESTA 渲染成高清无锯齿原子结构图，和旁边的缺陷形成能 `.opju` 按 1×2 版式一起装进 `HfO2_进展汇报.pptx`，完成后校验零 `#00FFFF` 水印且无后台进程残留。

### 5. 旧 `.opju` 工程局部精修与整篇一致性审计（双技能并行）
> 先用 `origin-sci-pipeline` 的 `inspect-opju` 检查 `Fig2_Draft.opju` 的图层结构，按 D1–D6 局部编辑把第二条曲线改成虚线并同步图例，不要重画覆盖手调标注；最后跑 `origin-sci-local` 的 `audit-pdf` 核验导出 PDF 的物理栏宽与最小字号。

<a id="sec-capabilities"></a>
## 核心能力（v1.11.0）

### 1. 实验室与计算物理原始格式自适应直读（`scripts/data_adapter.py`）
- **半导体与电化学仪器**：原生解析 Keithley B1500A / Keysight EasyEXPERT（`DataName` / `DataValue` 记录流），智能保留漏极电流 `Id` 并处理亚阈值区正负翻转电流；支持 CHI / Autolab / BioLogic 含首列 `Freq` 的负虚部阻抗表。
- **Origin / Python / 第一性原理导出**：自动折叠 Origin 2–3 行副表头（`Long Name` + `Units` + `Comments`/`F(x)=`）将单位无损并入列名；自动从 `np.savetxt`、VASP、Quantum ESPRESSO、Gnuplot 的 `# col1 col2` 注释行恢复真实表头；内置 VASP `neb.dat`/`spline.dat`、LAMMPS `log.lammps` 热力学表与 `rdf.dat` 解析器。
- **编码与分隔符鲁棒性**：优先识别 UTF-16 LE/BE BOM（PowerShell / Thermo XPS 常见导出），向下兼容 UTF-8-SIG、GB18030 及逗号 `,` / 制表符 `\t` / 分号 `;` / 多空格分隔，内置单位换算（`eV_to_meV`、`A_to_nm`）与误差统计（`MAE / RMSE / P90 / R²`）。

### 2. 零提示词全谱系语义路由与多文件融合编译（`physics_intent.py` + `chart_templates.py`）
- **三维能力矩阵统一路由**：一次表结构指纹扫描同时覆盖 **21 类物理/统计场景**、**上游 52 种原生模式**（35 种语法模式 + 13 种谱学/电化学模态 + 4 种工程工作流）、**`figures4papers` 9 大顶会/顶刊原型** 与 **本地 27 套 `tpl_*` 模板**。
- **多文件 `auto-plot --merge`**：传入 `>=2` 个原始文件时，`overlay` 模式自动检测同网格 X 轴合并为多序列对比/瀑布图（异构 X 轴自动多图层叠绘），`multipanel` 模式自动编排带 `(a)(b)(c)` 标签的 `1×2` / `1×3` / `2×2` 组合配置；加 `--skip-origin` 可在不启动 Origin COM 的情况下 2 秒内输出高分辨率离线预览与 `Source_Data.xlsx`。

### 3. 10 条确定性物理护栏 + 上游 `cmd_validate_config` 实时契约桥接（`local_guard.py`）
- **10 条本地确定性物理与统计护栏**（支持 `validate --fix` 自动修复）：
  1. `BAND_NUMERIC_KPATH_AXIS` / `BAND_INVALID_ENERGY_REFERENCE`（禁止高对称点路径退化为浮点刻度，自动规范化 `fermi_relative` 与 `K/U` `break_before_rows`）
  2. `DOS_INGAP_FEATURE_SQUASHED`（防止深价带峰值把带隙缺陷态压扁至 `<15%` 幅面）
  3. `COUPLED_Y_AXIS_MISMATCH`（强制 Band + PDOS 左右联立图严格共能量纵轴范围与步长）
  4. `DEFECT_EF_OUTSIDE_BANDGAP`（强制带电缺陷形成能横轴锚定 `[0, E_g]`，自动合成凸包实线并将亚稳延拓降级为虚线）
  5. `PHONON_IMAGINARY_MODE_CLIPPED`（保护声子谱负虚频软模不被 `y_min=0` 截断）
  6. `PARITY_ASYMMETRIC_AXES`（强制 DFT vs MLIP 对角图 `1:1` 正方形等量程、等步长及自动标注 `MAE/RMSE`）
  7. `ARRHENIUS_LINEAR_Y_OR_ZIGZAG`（强制 Arrhenius `1000/T` 采用 `log10` 纵轴并分离离散观测点与无标记拟合线）
  8. `DEVICE_SUBTHRESHOLD_SQUASHED`（跨 `>=10^3` 量级的转移特性强制 `log10 |I_DS|` 轴）
  9. `XPS_BE_NOT_REVERSED`（强制 XPS 结合能横轴 `invert=true` 高→低 eV 反转）
  10. `EMPTY_PLOTTED_DATA` / `LEGEND_REFERENCE_LINE_LEAK` / `F4P_NO_CATEGORICAL_TREND_LINE`（阻断 0 数据点空图、基准参考线泄漏进图例及无序类别伪趋势连线）
- **上游契约实时预检**：在调用 Origin COM 之前，自动在 `adapt_config_for_target` 适配副本上调用上游 `run_pipeline.cmd_validate_config`，确保 100% 符合上游 `v9.7.4` 运行时契约。

### 4. Origin C 原生图层精修、五层防卡死守护与无水印 PPT 门禁
- **Origin C 原生高亮框与浮窗裁剪（`opju_polish.py`）**：导出前通过原生 `GROT_RECT` 绘制数据后置色带（`BehindData=1`）与自适应边距标注框，按实时 Page-% 坐标钳制在轴脊内部，并对 Origin 2025b `LayoutPage` 执行冷重开校验。
- **五层进程隔离（`parallel_runner.py` & `worker_bootstrap.py`）**：独立 `OriginExt.Application()` 实例、`@N=1; @V=1;` 禁弹窗、`Global\SciOriginLocalAutomation` 互斥锁、三哈希 `--resume` 缓存及 `(PID, create_time)` 精确回收。
- **四象限 `#00FFFF` Demo 水印阻断（`local_guard.py` & `embed_ppt.py`）**：区分正常单象限青色数据曲线与 Origin 未激活/试用态铺满四象限及页边距的 `#00FFFF` 水印，杜绝带水印图片流入汇报 PPTX。

<a id="sec-scenes"></a>
## 21 类物理与统计场景及 11 套出版主题

### 21 类零提示词自动识别场景（`styles/physics_scenes.json`）

| 领域分类 | 场景 ID | 自动识别特征（无需 Prompt 点名） | 默认编译模式 / 核心物理规范 |
| :--- | :--- | :--- | :--- |
| 电子与声子结构 | `band_pdos` | `k` 轴 + `VB/CB/*_up/*_dn` 或轨道 PDOS 列 | `band_structure`（自动检出 `K/U` 真断点与自旋实虚线） |
| 电子与声子结构 | `phonon_dispersion_phdos` | `THz` / `cm^-1` 频散列（含负虚频检测） | `chart_grammar`（自动保留负频软模区间与 `0 THz` 基准线） |
| 缺陷、催化与相图 | `dft_defect_formation` | `E_F` / `VBM` 横轴 + 多价态能量拐点 | `chart_grammar`（锁定 `[0, E_g]`，自动合成热力学下包络凸包） |
| 缺陷、催化与相图 | `neb_pathway` | VASP `neb.dat` 或连续反应坐标迁移能量 | `chart_grammar`（平滑迁移路径 + 离散结构态锚点） |
| 缺陷、催化与相图 | `catalysis_free_energy_or_volcano` | `*OH` / `IS/TS/FS` 中间态行，或 `log2FC + pval/FDR` | 原生 `free_energy_diagram` 台阶图 或 `volcano_plot` 火山图 |
| 原子模拟与机器学习势 | `mlip_parity` | `E_DFT`/`AIMD`/`Exp` 真值列 vs `DPA-3`/`MACE`/`NEP` 预测列 | `chart_grammar`（`square_1x1`、`y=x` 对角线、自动计算 `MAE/RMSE`） |
| 原子模拟与机器学习势 | `arrhenius_transport` | `1000/T` 或 `1/T` 倒温轴 + 跨量级扩散/电导率 | `chart_grammar`（强制 `log10` 纵轴，散点观测与拟合线解耦） |
| 原子模拟与机器学习势 | `md_rdf` | LAMMPS `rdf.dat` 或 `r (Å)` + `g(r)` 对关联函数 | `chart_grammar`（裁剪 `g(r)=0` 死区并注入 `Bulk g=1` 渐近线） |
| 半导体、铁电与电化学 | `device_iv_transfer` | `Vg`/`Vd` 偏压列 + 跨量级 `Id`/`Ids`/`Ig`（支持 Keithley） | `chart_grammar`（自动折叠负亚阈值电流为 `log10 abs(I_DS)`） |
| 半导体、铁电与电化学 | `ferroelectric_cv_hysteresis` | 过零双向循环扫场（`>=2` 次方向翻转）+ `P (uC/cm2)` / `C` | `chart_grammar`（绝不按 X 排序，`square_1x1` 对称轴 + 零十字线） |
| 半导体、铁电与电化学 | `eis_nyquist_impedance` | 同时含 `Z_real`/`Z'` 与 `Z_imag`/`Z''`（即使首列为 `Freq`） | `chart_grammar`（重绑 `Z'` 横轴、负虚部取反 `-Z''`、`square_1x1`） |
| 谱学与衍射表征 | `xps_raman_xrd_spectra` | `Binding Energy` 分峰表，或多样品 `2Theta` / `Raman` 强度列 | `chart_grammar`（XPS `invert=true` 横轴反转；多条 XRD 自动瀑布堆叠） |
| 顶刊/顶会统计与基准 | `paired_dumbbell_delta` | 离散类别 + 两态前后/基准与模型配对列 | 原生 `dumbbell_slope_plot`（`figures4papers` 哑铃差值图） |
| 顶刊/顶会统计与基准 | `ablation_forest_ci` | 子样本或 `event_time` + 点估计 `coef/est` + `ci_lo/ci_hi/se` | 原生 `forest_ablation_plot`（95% CI 森林图 / DID 动态效应） |
| 顶刊/顶会统计与基准 | `f4p_categorical_benchmark` | 离散基准集 × 多方法定量指标列 | 原生 `bar_grouped_gradient`（Open-L 轴 + 高分聚类聚焦量程） |
| 顶刊/顶会统计与基准 | `f4p_composition_breakdown` | 各行非负分量之和恒为 `100%` 或 `1.0`（或显式占比诉求） | 原生 `bar_stacked_100pct`（100% 归一化构成堆叠图；3 列三元转 `ternary_diagram`） |
| 顶刊/顶会统计与基准 | `f4p_radar_profile` | `4–10` 个正交评估维度（如 `Acc/Speed/Mem/Robust/Energy`）× 多模型 | 原生 `polar_radar_plot`（多维能力画像雷达图） |
| 顶刊/顶会统计与基准 | `matrix_correlation_heatmap` | 对称相关性/混淆矩阵，或 **3 列 `(X,Y,Z)` 规则二维网格长表** | 原生 `matrix_heatmap`（自动零点居中发散色盘与长表二维透视） |
| 顶刊/顶会统计与基准 | `multidim_bubble_pareto` | 类别模型 + 异构三/四维（延迟/算力 + 精度得分 + 参数量/显存） | 原生 `bubble_4d_scatter`（四维帕累托前沿气泡图） |
| 顶刊/顶会统计与基准 | `distribution_raincloud_violin` | 长表重复分组观测，或宽表 `Sample_ID`/`Device_ID (D01..Dn)` 多列 | 原生 `stat_violin_raincloud`（小提琴 / 雨云核密度 + 散点分布图） |
| 通用兜底 | `general_scientific` | 未命中专有指纹的通用数值/三元表 | 自动联合 `semantic_catalog` 52 模式最高置信度匹配编译 |

### 11 套出版级主题（`styles/themes.json`，跨越 32 套科学色盘，含 WCAG / OKLab / CVD 审计）
- **顶刊与现代无衬线**：`nature_editorial_open`（NC / npj 开放 L 轴默认）、`nature_materials_airy`（Nature Materials 通透框线）、`cell_joule_editorial`（Cell / Joule 能源高对比）、`science_aaas_grand`（Science 经典高信息密度）、`figures4papers_nmi`（Nature Machine Intelligence / NeurIPS / ICML 顶会锚点深蓝 `#0F4D92` + 对比红 `#B64342`）。
- **物理、材料与黑白安全**：`dft_mlip_nature`（DFT 真值黑锚点 + MLIP 高区分度）、`nature_jewel_crisp`、`nature_hero_accent`、`crameri_batlow`（Fabio Crameri 感知均匀科学色盘）、`aps_prl_serif`（PRL / PRB 衬线体规范）、`ieee_bw_safe`（IEEE TED / EDL 黑白打印与线型冗余安全）。

<a id="sec-gallery"></a>
## 实机与全谱系展示拼版（4 组拼版 · 24 幅子图零重复覆盖）

| 拼版编号 | 覆盖学科领域 | 面板网格 | 包含代表性图型（均由 `auto-plot` 零提示词直读原始文件生成） |
| :--- | :--- | :--- | :--- |
| **拼版 1** | 电子结构、第一性原理与机器学习势 | `2 × 3` | `(a)` 自旋极化+`K/U`断点能带 · `(b)` 带电缺陷形成能凸包 · `(c)` DFT vs MLIP 等轴对角 · `(d)` VASP NEB 势垒 · `(e)` 虚频保护声子谱 · `(f)` Arrhenius 扩散 |
| **拼版 2** | 半导体器件、谱学分峰与电化学阻抗 | `2 × 3` | `(a)` Keithley B1500A 亚阈值转移特性 · `(b)` 铁电 HZO 闭合 `P-E` 回滞环 · `(c)` 结合能反转 XPS `Hf 4f` 分峰 · `(d)` 多文件合并 XRD 瀑布流 · `(e)` 等比例 EIS Nyquist 半圆 · `(f)` 3 列网格自动透视热图 |
| **拼版 3** | `figures4papers` 顶会/顶刊统计与多维基准 | `2 × 3` | `(a)` 4Vo 误差抵消哑铃图 · `(b)` DID 事件研究 95% CI 森林图 · `(c)` 聚焦量程多方法柱状图 · `(d)` 100% 晶相组分堆叠图 · `(e)` 五维模型能力雷达图 · `(f)` 多器件击穿雨云/小提琴分布 |
| **拼版 4** | OriginPro 2025b 连续批处理防卡死实机验收 | `2 × 3` | 单批连续 6 图实机 COM 渲染（第 4 图后自动热回收槽位、0 弹窗卡死、0 `-Embedding` 进程泄漏、0 `#00FFFF` 水印） |

### 拼版 1 · 电子结构、第一性原理与机器学习势（零提示词自动编译）
[assets/plate1_physics_dft_mlip.png]

### 拼版 2 · 半导体器件、谱学分峰与电化学阻抗（实验仪器原始文件直读）
[assets/plate2_device_spectra_electrochem.png]

### 拼版 3 · `figures4papers` 顶会/顶刊统计与多维定量基准（原生模式直编）
[assets/plate3_figures4papers_statistics.png]

### 拼版 4 · OriginPro 2025b 实机 6 图连续批处理与防卡死回归总览
[assets/plate4_origin2025b_live_batch_regression.png]

<a id="sec-compat"></a>
## OriginPro 版本与运行环境支持

| 运行模式 | 支持范围 | 输出产物 | 说明 |
| :--- | :--- | :--- | :--- |
| OriginPro 2025b / 2026+ 本机 COM | 一等实机验证（Windows 10/11） | `.opju` + 600 DPI `.tif`/`.pdf`/`.png` + PPTX OLE | 针对 Origin 2025b `ApplicationCOMSI` 单例限制、`layer.fixed=0` 字号缩放与 `LayoutPage` 冷重开做了专项适配 |
| OriginPro 2021–2024 本机 COM | 继承上游 `v9.7.4` `full_native` | `.opju` + `.tif`/`.pdf`/`.png` + PPTX OLE | 首次运行 `invoke_local.ps1 doctor` 自动探测注册表 CLSID 与安装路径 |
| 极速离线预览（`--skip-origin`）与校验（`--dry-run` / CI） | Windows / Linux / GitHub Actions | 高清预览 `.png` + `Source_Data.xlsx` + `*_auto.json` | 桌面 Origin 正忙或无 Origin 环境时，加 `--skip-origin` 2 秒内出图并完成质量审计；CI 运行全部 34 项回归测试 |

<a id="sec-layout"></a>
## 目录结构

```text
origin-sci-local/
├── assets/                           # 仓库门头图（hero_banner.png）与 4 组 24 图能力展示拼版
├── SKILL.md                          # Agent 完整路由协议、五步闭环 SOP 与护栏字典
├── README.md                         # 中文文档（默认首页）
├── README_EN.md                      # English Documentation
├── UPSTREAM_SYNC.md                  # 与官方上游 origin-sci-pipeline 并行同步指南
├── pyproject.toml                    # 包元数据（v1.11.0）、pytest 与 Ruff 规范配置
├── scripts/
│   ├── invoke_local.ps1              # Windows PowerShell 统一 JSON 输出 CLI 入口
│   ├── local_guard.py                # 环境体检、10 条物理护栏、上游校验桥接、水印检测与 auto-plot
│   ├── data_adapter.py               # Keithley / Origin 多行表头 / VASP / LAMMPS / UTF-16 数据直读器
│   ├── physics_intent.py             # 21 类物理与统计场景指纹识别 + 4 行《物理意图简报》生成器
│   ├── semantic_catalog.py           # 上游 52 模式 + figures4papers 9 原型统一语义目录与能带断点检测
│   ├── chart_templates.py            # 27 套 tpl_* 模板、原生模式自动编译器、多文件融合与跨图锁色
│   ├── style_advisor.py              # 期刊/会议主题推荐与 WCAG / OKLab / Machado CVD 审计
│   ├── opju_polish.py                # Origin C 原生色带/标注裁剪、字号比例校准与富文本格式化
│   ├── parallel_runner.py            # 跨进程互斥锁、三哈希增量续跑与防卡死批处理调度器
│   ├── worker_bootstrap.py           # 零修改上游的 OriginExt 独立进程注入与双因子 PID 回收
│   ├── sci_typography.py             # 物理化学上下标与希腊字母 Origin RichText 转译
│   ├── sync_junction.ps1             # Claude / Codex / Agents / Gemini 四端目录联接同步脚本
│   └── self_test.py                  # 快速静态自检（--quick）与实机端到端回归（--live）
├── postprocess/
│   ├── compose_journal_figure.py     # 180 mm 矢量 PDF / 高清 PNG 期刊多面板拼版引擎
│   ├── embed_ppt.py                  # 只读副本 + 剪贴板锁 + 水印阻断门禁的 16:9 PPTX OLE 嵌入器
│   ├── vesta_bridge.py               # VESTA 晶体结构高清渲染与 PPTX 版面几何审计桥接
│   └── build_journal_figure.py       # 混合面板辅助构建脚本
├── mcp/
│   ├── server.py                     # 零 SDK 依赖的精简 6 工具 stdio MCP 服务（含常驻热会话守护）
│   └── README.md                     # MCP 接入配置与工具说明
├── styles/                           # physics_scenes.json (21) · themes.json (11) · palettes.json (32) · scenario_rules.json (14)
├── schemas/                          # Draft-07 JSON Schemas（figure_config / paper_colors）
├── references/                       # 52 模式与 figures4papers 路由表、模板速查与故障排查手册
└── tests/
    └── test_engineering_robustness.py # 34 项覆盖格式解析、零术语对抗路由、护栏、锁色与文档卫生的单元测试
```

<a id="sec-mcp"></a>
## 精简 6 工具 MCP 服务与 PPT 可编辑 OLE 装配

`mcp/server.py` 采用纯 Python 标准库实现 JSON-RPC 2.0 `stdio` 协议，将全部能力严格收敛在 **6 个粗粒度工具** 内，大幅降低多 MCP 并发时的上下文 Token 消耗：

1. `origin_doctor` — 本机 Origin COM 绑定、上游 `v9.7.4` 版本、四端 Junction 状态与可选 `uff_audit` 体检。
2. `origin_inspect` — 直读各类原始科学数据或 `.opju/.otpu`，返回 21 类场景判定、4 行《物理意图简报》并支持一步编译配置。
3. `origin_validate` — 运行 10 条物理护栏 + 上游 `cmd_validate_config` 预检（支持 `fix: true` 自动修复）。
4. `origin_run_batch` — 支持直接传 `data_files`（含多文件 `merge_mode: "auto" | "overlay" | "multipanel"` 与 `dry_run`）或 `configs`，内置常驻热会话、`resume` 增量续跑、`compose_out` 拼版与 `embed_pptx` 一键入片。
5. `origin_audit_pdf` — 基于 PyMuPDF 核查导出矢量 PDF 的物理栏宽（mm）、字体嵌入与最小字号门禁。
6. `origin_embed_ppt` — 将 `.opju` 图页作为**可双击用 Origin 重新编辑的原生 OLE 对象**嵌入 16:9 PowerPoint（支持 `one_per_slide`、`grid_1x2`、`grid_1x3`、`grid_2x2`、`hero_left_1x2`、`hero_top_2x1`，自动拦截 `#00FFFF` Demo 水印）。

MCP 客户端配置示例详见 [mcp/README.md](mcp/README.md)，完整 Agent 执行 SOP 详见 [SKILL.md](SKILL.md)。

## 致谢与上游引用

- 底层 OriginPro 原生渲染引擎与 52 种规范模式由 **[Jakiewbe/Origin-Sci-pipeline-Skills](https://github.com/Jakiewbe/Origin-Sci-pipeline-Skills)**（MIT License）提供。
- 顶会/顶刊统计与定量基准版式原型参考 **[ChenLiu-1996/figures4papers](https://github.com/ChenLiu-1996/figures4papers)** 与 Fabio Crameri 科学感知均匀色盘。
