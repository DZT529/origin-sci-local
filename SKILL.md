---
name: origin-sci-local
description: 本机首选 OriginPro 2025b/2026 科研绘图、顶刊多图拼版与 PowerPoint 可编辑 OLE 装配技能（v1.9.1，解耦构建于 origin-sci-pipeline v9.7.4 之上，新图制作优先调用本技能）。内置物理意图与逐列语义角色识别引擎（8 大物理场景 + 6 类列角色）及 `init-preset auto --data` 一键编译器、9 项确定性物理护栏（能带/DOS/缺陷形成能/声子虚频/Parity 几何 1:1 等轴/Arrhenius/器件微纳安亚阈值全精度双 Y 轴）、会话级 UFF 模板库防污染卫士与 `export-compose`/`sync-layout` 手工微调回导、“主模型物理意图指挥 + 文献参考图品味提取 + VLM 实跑视觉复盘”闭环、非对称共 Y 轴 Band+PDOS 联立机制、VASP/LAMMPS/脏 CSV 数据适配器、全论文跨图实体锁色、10 套顶刊出版级主题、原生 Origin C 高亮带/标注卡、180/183mm 零漂移拼版大图与 16:9 可编辑 OLE PPTX。触发词：科研绘图、论文出图、Origin出图、OriginPro、.opju、Nature配色、NC/npj风格、Joule/Cell风格、论文拼图、能带图、Band+PDOS、缺陷形成能、声子谱、Parity对角图、NEB势垒图、Arrhenius、器件转移特性、DFT/MLIP对比图、LAMMPS/RDF/CDF/DOS绘图、图表嵌入PPT、可编辑OLE图表。
---

# OriginSci Local (`origin-sci-local` v1.9.1) — 物理意图驱动闭环工作流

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

### 第 2 步：物理意图识别、数据探查与主题/模板路由
1. **自动识别物理场景与逐列语义角色**（覆盖 8 大物理场景：`band_pdos`、`dft_defect_formation`、`phonon_dispersion_phdos`、`mlip_parity`、`neb_pathway`、`arrhenius_transport`、`device_iv_transfer`、`md_rdf`，输出 6 类列角色 `x_domain / truth_anchor / primary_hero / baseline_peer / uncertainty_or_fit / reference_or_dropped`、4 行《物理意图简报》与量程/变换建议；MCP `origin_inspect` 亦自动附带 `physics_intent_plan`）：
   ```powershell
   pwsh -NoProfile -File $local inspect-intent .\00_raw\defect_ef.csv --intent "HSE06 oxygen vacancy formation energy" --journal nature_materials
   pwsh -NoProfile -File $local ingest-data .\00_raw\neb.dat --metrics --convert-unit eV_to_meV
   ```
2. **选定 10 套出版级主题与 26 套 `tpl_*` 模板**（拿不准时调 `recommend-style` + `audit-palette`）：
   - **Band + PDOS 联立图**：左面板 `tpl_dft_band`（`k_ticks` 绑定 + `\g(G)` 自动转义 + 竖向高对称虚线 + 缺陷平带高亮），右面板 `tpl_dft_pdos_vertical`（`canvas_aspect: "dos_narrow"`、`hide_labels`/`hide_title: true`、`Total DOS` 浅灰填充 `fill_area`、带隙峰量程聚焦），用 `compose --layout band_dos` 零漂移拼合。
   - **Joule / Cell / Nature Energy** → `cell_joule_editorial` ｜ **Nature Materials 183mm 多图** → `nature_materials_airy`
   - **Science / Sci. Adv. 精密四框** → `science_aaas_grand` ｜ **NC / npj 开放 L 轴** → `nature_editorial_open`
   - **DFT 真值 + 多模型（默认）** → `dft_mlip_nature` ｜ **多组公平对比** → `nature_jewel_crisp`（禁画裸 `COLUMN`）
   - **主角 vs 基线** → `nature_hero_accent` ｜ **连续扫描** → `crameri_batlow` ｜ **PRL 衬线** → `aps_prl_serif` ｜ **IEEE 黑白** → `ieee_bw_safe`
   - 完整 26 个 `tpl_*` 模板列映射与版式表见 [references/templates_and_themes.md](references/templates_and_themes.md)。

### 第 3 步：生成锁色配置（或 `auto` 物理意图一键编译）与确定性物理护栏校验
```powershell
pwsh -NoProfile -File $local init-preset auto --data .\00_raw\defect_ef.csv --intent "HSE06 defect formation" `
  --journal nature_materials --color-lock .\paper_colors.json --output-dir .\02_build\fig_auto --out .\01_configs\fig_auto.json
pwsh -NoProfile -File $local init-preset tpl_dft_band --target journal --theme nature_materials_airy `
  --color-lock .\paper_colors.json --output-dir .\02_build\fig_band --out .\01_configs\fig_band.json
pwsh -NoProfile -File $local validate .\01_configs\fig_band.json .\01_configs\fig_pdos.json --target journal --fix
```
- **一键物理意图编译（`init-preset auto --data`）**：自动消费 `physics_intent` 的 8 大物理场景与 6 类列角色，自动过滤辅助列、为参考线打标 `skip_legend`、为 Parity 启用 `canvas_aspect: "square_1x1"`（真正几何 1:1 `45°` 正方形内框）、为 Arrhenius/器件转移自动设 `log10` 并预留左轴标题净空，直接产出零护栏报错配置。
- **全论文跨图锁色（`--color-lock`）**：按实体名锁定 `DFT/Exp`、`DPA-3`、`MACE`、`NEP4`、`CHGNet`、`Control`，缺项不串色。
- **确定性物理护栏（`validate --fix`）**：除大小写、字号下限、`log10` 非正值与标注格式外，自动拦截并辅助修复 9 类物理绘图缺陷：`BAND_NUMERIC_KPATH_AXIS`、`LEGEND_REFERENCE_LINE_LEAK`、`DOS_INGAP_FEATURE_SQUASHED`、`COUPLED_Y_AXIS_MISMATCH`、`DEFECT_EF_OUTSIDE_BANDGAP`、`PHONON_IMAGINARY_MODE_CLIPPED`、`PARITY_ASYMMETRIC_AXES`、`ARRHENIUS_LINEAR_Y_OR_ZIGZAG`、`DEVICE_SUBTHRESHOLD_SQUASHED`。详见 [references/annotations_and_troubleshooting.md](references/annotations_and_troubleshooting.md)。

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
  pwsh -NoProfile -File$local sync-layout --from .\03_release\Fig1_tuned.opju --to .\03_release\Fig2.opju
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
