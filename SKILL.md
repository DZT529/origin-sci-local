---
name: origin-sci-local
description: 本机首选科研论文与汇报图表自动语义编译、OriginPro 2025b/2026 原生 .opju 出图、figures4papers 顶会/顶刊版式与 PowerPoint 可编辑 OLE 装配技能（v1.11.0，并行协同 origin-sci-pipeline v9.7.4 全量 52 能力）。无需用户在提示词点名图型，通过 `auto-plot <数据文件>` 一条命令自动识别 21 类物理/统计意图与 ChenLiu-1996/figures4papers 9 大原型，直编原生哑铃图、异质性/DID 事件研究 95% CI 森林图、定量基准柱状图、100% 构成堆叠图、多维雷达图、相关性/误差热图、四维帕累托气泡图、长宽表小提琴/雨云分布图、火山图、催化自由能台阶图、三元相图、含 K|U 路径断点与自旋极化的 Band+PDOS、Parity 对角+残差图等可双击编辑 .opju + 矢量 PDF/高清 PNG，内置跨图实体锁色、字号比例校准与 Demo 水印像素检测。触发词：科研绘图、论文出图、论文配图、汇报做图、Origin出图、OriginPro、.opju、figures4papers、消融实验、ablation、基准对比、benchmark、森林图、回归系数图、异质性分析、事件研究、DID、置信区间、哑铃图、前后差值、误差拆解、雷达图、构成图、占比堆叠图、热图、相关性矩阵、混淆矩阵、小提琴图、雨云图、箱线图、误差分布、火山图、自由能台阶图、帕累托气泡图、三元相图、能带图、Band+PDOS、缺陷形成能、声子谱、Parity对角图、NEB势垒图、Arrhenius、器件转移特性、Keithley B1500A、XPS结合能分峰、XRD瀑布图、Raman光谱、EIS阻抗半圆图、Nyquist、铁电P-E回滞环、C-V回滞、2D网格热图、DFT/MLIP对比图、LAMMPS/RDF、多文件合并出图、论文拼图、可编辑OLE图表。
---

# OriginSci Local (`origin-sci-local` v1.11.0) — 零提示词自动语义匹配与一键闭环工作流

> **统一入口（`<LOCAL>`）**：`$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'`，一律通过 `pwsh -NoProfile -File $local <subcommand> ...` 调用（自动绑定 `hfo2-plot` Python 环境与 UTF-8 管道，**所有子命令 `stdout` 均输出单一合法 JSON**，进度日志仅输出至 `stderr`）。

## 1. 全量自动语义匹配与 Magpie 双技能并行路由（v1.10.0）

- **核心原则（免提示词点名图型）**：**严禁等用户在提示词里点名“用哑铃图/森林图/雷达图/加 K|U 断点”才去匹配！** 拿到数据或一句话研究诉求后，主模型必须先调 `inspect-intent [<数据文件>] --intent "<研究诉求>"`（或 MCP `origin_inspect`），在 **上游全部 52 种原生模式 + `ChenLiu-1996/figures4papers` 9 大顶刊/顶会图表原型 + 本地 27 套领域模板** 中自动完成语义匹配与参数编译（详见 `references/figures4papers_and_52modes_routing.md`）：
  - 离散类别 + 前后/基准与模型两态差值（如误差抵消） → 自动编译原生 `dumbbell_slope_plot`；
  - 无序子样本/消融变体 + 点估计与 95% CI/SE（如异质性回归、DID 事件研究） → 自动编译原生 `forest_ablation_plot`（严禁把无序类别连成折线）；
  - 多方法定量对比 / 100% 构成占比 / 多维能力画像 / 相关性矩阵 / 四维算力帕累托 → 自动匹配 `figures4papers_nmi` 主题（Open-L 去顶右轴、锚点深蓝 `#0F4D92` + 对比红 `#B64342`、动态聚焦量程）及原生 `bar_grouped_gradient` / `bar_stacked_100pct` / `polar_radar_plot` / `matrix_heatmap` / `bubble_4d_scatter`；
  - 能带 k 路径跳变（如 `K|U`）或 `up/down` 自旋极化列 → 自动提取 `k_path.break_before_rows` 无连桥真断点与 `Spin ↑/↓` 实虚线分组（原生 `band_structure`）；
  - 其余跨学科专有场景（`parity_residual_plot`、`free_energy_diagram`、`volcano_plot`、`ternary_diagram`、`stat_violin_raincloud`、`marginal_joint_lshape`、`ridge_joyplot`、`broken_axis_plot`、`bode_dual_panel`、`kaplan_meier_plot`、`roc_pr_curve` 等）均由 `semantic_catalog_matches` 直接给出精确字段契约并交由 `run` / `run-parallel` 原生渲染。
- **Magpie 双技能并行无冲突协同（`origin-sci-local` + `origin-sci-pipeline`）**：
  - `origin-sci-pipeline` 由 Magpie 原生同步官方更新；`origin-sci-local` 只读复用其全部 52 种底层渲染能力，并叠加 VASP/LAMMPS 直读、跨图锁色（`--color-lock`）、Origin 2025b `LayoutPage` 冷重开保护、PPT `fixed=0` 字号比例校准及 `#00FFFF` Demo 水印检测。
  - 涉及现成 `.opju` 原地 D1–D6 局部编辑（`plan-edit`/`apply-edit`）、外部 `.otpu/.oth` 样式提取（`extract-style`）、XPS/Raman 分峰或整篇论文一致性审计（`audit-paper`）时，直接并行调用上游 `origin-sci-pipeline` CLI。
- **转交 `/academic-ppt` 或 `cell-ppt-local`**：需要整套汇报 PPT 时，先用本技能产无水印 `.opju`/高清图素材，再交由 PPT 技能编排。

## 2. 主模型物理意图指挥与品味提取协议（绘图前必过）

### 入口门禁：《物理意图简报》（4 行强制声明）
严禁拿到数据就机械套模板！在生成任何 `.json` 配置前，主模型必须先输出 4 行《物理意图简报》：
1. **物理主角（Physical Hero）**：指出本图唯一核心物理特征（如带隙内 `Hf-5d` 局域态、NEB 过渡态势垒、相变临界点），决定主线宽、高对比主色与视觉重心。
2. **学科标准范式（Domain Schema）**：明确所遵循的顶刊惯例（如 Band+PDOS 非对称共 Y 轴 `~2.4:1`、高对称点 `k_ticks` 绑定、NEB 单调 PCHIP + 离散 DFT 空心圆、无重复 Y 轴刻度）。
3. **量程聚焦策略（Range Focus）**：评估深能带/极端离群峰是否会压扁主角；若会，主动设定聚焦量程（确保主角占有效读图幅面 `>= 25%`）并说明截断策略。
4. **参考线图例边界（Ref Boundary）**：`VBM0`、`EF0`/`E_F`、`Fermi`、`P90`、`y=x`、`KGuide` 等基准/辅助线一律设 `meta.skip_legend: true`，严禁污染图例。

### 中段协议：《文献参考图品味提取》（Taste Extraction）
当用户提供参考图或指定顶刊范式（Nature/Science/PRL/Joule/Nature Materials）时，提取其**视觉语法与版式参数**写入 JSON（面板宽高比 `band_dos`/`dos_narrow`、共轴隐藏 `hide_labels`/`hide_title`、填充与描边层级 `fill_area`、高对称点 `k_ticks`、标注落点），**严禁篡改、平滑失真或编造任何原始科学数据**。

## 3. 五步标准执行闭环（5-Step Closed Loop）

### 第 1 步：工作区隔离与环境体检（不弹 Origin 窗口）
严禁把课题数据、配置或产物写进技能仓库目录。首次作图先初始化隔离工作区：
```powershell
pwsh -NoProfile -File $local init-workspace <论文绘图目录>   # 生成 00_raw / 01_configs / 02_build / 03_release + paper_colors.json
pwsh -NoProfile -File $local doctor                          # 检查 Origin COM 绑定、上游 v9.7.4 版本、桌面/后台进程及 4 端 Junction 健康
pwsh -NoProfile -File $local doctor --uff-audit              # 只读审计 Origin User Files 模板库/最近文件清洁度（如需清理调 uff-clean --dry-run）
```

### 第 2 步：【首选快车道】一条命令完成“意图识别 → 原生配置直编 → 护栏校验 → Origin 出图审计”（`auto-plot`）
90% 的单图任务**禁止拆成 5–6 条碎片命令或手写临时 Python 脚本绕过护栏**！直接调 `auto-plot`（或 MCP `origin_run_batch(data_files=[...])`）：
```powershell
# 论文投稿单图（自动识别 18 场景 / 52 原生模式 / figures4papers 原型 + 跨图锁色 + 导出后 PDF/水印审计）
pwsh -NoProfile -File $local auto-plot .\00_raw\data.csv --out-dir .\02_build\fig01 --target journal --journal nature --color-lock .\paper_colors.json

# 顶会 / NMI 基准与消融对比（自动切换 figures4papers_nmi 主题：Open-L 去顶右轴、#0F4D92 主色、动态聚焦 Y 量程或横向 95% CI 森林图）
pwsh -NoProfile -File $local auto-plot .\00_raw\ablation.csv --out-dir .\02_build\fig02 --target journal --journal neurips --intent "模块消融与95%置信区间"

# 组会 / 答辩 PPT 单图（自动校准 presentation_4_3 图层字号层级：主标题 32 > 轴标题/图例 26.5 > 刻度 24.5）
pwsh -NoProfile -File $local auto-plot .\00_raw\fig06_4vo.csv --out-dir .\02_build\fig06 --target ppt

# 仅编译并校验 JSON（不启动 Origin，供复杂多面板微调前预览 4 行物理/统计简报与配置）
pwsh -NoProfile -File $local auto-plot .\00_raw\band_spin.csv --out-dir .\01_configs --dry-run
```
- **零术语结构指纹自动编译**：即使提示词不写图型名，`auto-plot` / `init-preset auto` 也会自动按数据结构直编原生模式：两态配对列 → `dumbbell_slope_plot`；点估计+CI/SE（含离散 `event_time` DID） → `forest_ablation_plot`（严禁无序类别连折线）；`log2FC + pvalue` → `volcano_plot`；离散反应中间态 `*OH/*O` → `free_energy_diagram`；长表重复组或宽表多样本 → `stat_violin_raincloud`；异构量纲（延迟+精度+参数量） → `bubble_4d_scatter`；行和 100% → `bar_stacked_100pct`；三组分和 100% → `ternary_diagram`；多维能力综合对比 → `polar_radar_plot`；对称矩阵 → `matrix_heatmap`；含重复/跳变 `k` 点与 `*_up/*_dn` 列 → 原生 `band_structure`（自动注入 `break_before_rows` 与 `Spin ↑/↓`）。

### 第 3 步：【精细定制通道】查看全目录语义匹配、手工选模板或批量物理护栏校验
当需要先探查无数据诉求、使用特定 `tpl_*` 模板或对手工微调后的 JSON 做护栏修复时：
```powershell
pwsh -NoProfile -File $local inspect-intent --intent "多模型五维能力对比" --journal icml   # 纯文本意图也可查 52 模式契约
pwsh -NoProfile -File $local init-preset --list                                                # 列出 27 本地模板 + 52 上游模式 + 9 figures4papers 原型 + 11 主题
pwsh -NoProfile -File $local validate .\01_configs\fig1.json .\01_configs\fig2.json --target journal --fix
```
- **确定性护栏（`validate --fix`）**：拦截空数据配置（`EMPTY_PLOTTED_DATA`）、无序分类伪趋势线（`F4P_NO_CATEGORICAL_TREND_LINE`）及 11 项物理缺陷（`BAND_NUMERIC_KPATH_AXIS`、`BAND_KPATH_TICK_MISMATCH`、`BAND_FERMI_OUTSIDE_YLIMITS`、`LEGEND_REFERENCE_LINE_LEAK`、`DOS_INGAP_FEATURE_SQUASHED`、`COUPLED_Y_AXIS_MISMATCH`、`DEFECT_EF_OUTSIDE_BANDGAP`、`PHONON_IMAGINARY_MODE_CLIPPED`、`PARITY_ASYMMETRIC_AXES`、`ARRHENIUS_LINEAR_Y_OR_ZIGZAG`、`DEVICE_SUBTHRESHOLD_SQUASHED`）。详见 [references/figures4papers_and_52modes_routing.md](references/figures4papers_and_52modes_routing.md) 与 [references/annotations_and_troubleshooting.md](references/annotations_and_troubleshooting.md)。

### 第 4 步：防卡死出图、顶刊拼版或 PPT OLE 装配（按交付物选一）
- **A. 单图/批量出图（支持 `--resume` 增量续跑）**：
  ```powershell
  pwsh -NoProfile -File $local run-parallel .\01_configs\fig1a.json .\01_configs\fig1b.json --mode regression --target journal --recycle-every 4 --max-retries 1 --auto-heal 0 --resume
  ```
- **B. 论文投稿双栏/多面板或 Band+PDOS 组合大图（0 px 轴框漂移，同步产 PNG + PDF）**：
  ```powershell
  pwsh -NoProfile -File $local plot-and-compose .\01_configs\fig_band.json .\01_configs\fig_pdos.json --layout band_dos --width-mm 183 --tag-style nature --target journal --out .\03_release\Fig_Band_PDOS.png
  ```
- **C. 组会 16:9 可双击编辑 Origin OLE PPTX**（`--target ppt` 自动无损编译大字粗线版至 `*_ppt`）：
  ```powershell
  pwsh -NoProfile -File $local plot-and-embed .\01_configs\fig1a.json .\01_configs\fig1b.json --mode release --target ppt --pptx .\03_release\slides.pptx --slide-mode grid_1x2 --deck-title "Results Overview" --auto-heal 0
  ```
- **D. 3D 晶体结构（`POSCAR`/`.vasp`/`.cif`）+ Origin OLE 混合主图**：
  ```powershell
  pwsh -NoProfile -File $local build-hybrid --inputs .\00_raw\POSCAR --manifest .\01_configs\run_manifest.json --slide-mode hero_left_1x2 --pptx .\03_release\Fig1_Hybrid.pptx
  ```
- **E. Origin GUI 手工微调后的零 EMF 失真重导与跨图版式同步（v9.7.4 能力透传）**：
  ```powershell
  pwsh -NoProfile -File $local export-compose .\03_release\Fig1_tuned.opju -o .\03_release\Fig1_tuned.tif --dpi 600
  pwsh -NoProfile -File $local sync-layout --from .\03_release\Fig1_tuned.opju --to .\03_release\Fig2.opju
  ```

### 第 5 步：出口门禁：《VLM 实跑视觉复盘（Be Empirical）》
**`exit 0` 绝不等于完成！** 在向用户交付前必须完成两项硬核验：
1. **量化门禁全绿**：`status == "ok"`、`process_leak_audit.ok == true`（零 `-Embedding` 残留，绝不干扰桌面 `/dde` Origin/WPS）、`visual_qa.max_row_spine_drift_px <= 2`，目标 `.opju`/`.pdf`/`.png`/`.pptx` 非空。
2. **VLM 实跑目视复盘**：具备看图能力时，**必须实际打开查验**渲染出的 PNG（单图 `_qa_previews/*_preview.jpg` 或组合大图），逐项核查：
   - 物理主角是否清晰突出、未被深能带/异常峰压扁；
   - 共 Y 轴面板上下框线与能量刻度是否零漂移对齐、右侧无重复 Y 标题/刻度；
   - 图例是否零参考线泄漏（无 `VBM0`/`EF0`）、零遮挡曲线；
   - 希腊字母（`\g(G)`→$\Gamma$）与上下标是否正确渲染、无乱码与边缘裁切。
   发现任意缺陷则记录原因、调整参数重跑，直至实测通过；纯文本无看图环境须显式声明“仅通过空间/PDF 量化门禁，未执行像素目视审阅”。

## 4. 工程回归自检（修改本技能代码或样式后必跑）
```powershell
pwsh -NoProfile -File $local self-test --quick   # 纯静态编译、Schema、主题路由、锁色与物理护栏自检
pwsh -NoProfile -File $local self-test --live    # 实机 Origin 2025b 双图 + 原生标注 + 180mm 拼版 + 进程零泄漏全链路验收
```
