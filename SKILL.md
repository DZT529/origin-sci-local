---
name: origin-sci-local
description: Local decoupled wrapper on top of origin-sci-pipeline (v9.6.0) with guarded Origin batch plotting, 4 semiconductor top-journal styles, VESTA/3D crystal defect renderer, asymmetric hybrid PPTX OLE assembler with native rich captions & OOXML audit, and one-command main-figure builder.
---

# OriginSci Local Extension (`origin-sci-local`)

本扩展层与上游 `origin-sci-pipeline` 完全解耦：上游升级时不覆盖本目录的并行调度器、期刊预设、大小写白名单、自动修复、PDF 体检、PPT OLE 嵌入和本地 MCP 服务。

## 统一入口（自动锁定 `D:\conda-envs\hfo2-plot\python.exe`）
```powershell
$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'

# 1. 环境、已安装 Origin 版本（2025/2026）与 COM 绑定体检（不启动 Origin）
pwsh -NoProfile -File $local doctor
pwsh -NoProfile -File $local switch-origin

# 2. 查看全部内置模板 / 1 秒生成期刊或 PPT 图表配置
pwsh -NoProfile -File $local init-preset list
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --out .\fig_neb.json
pwsh -NoProfile -File $local init-preset tpl_parity_scatter --target ppt --out .\fig_parity.json
pwsh -NoProfile -File $local init-preset hfo2_nature_double_183mm --out .\fig_2x2.json

# 3. 校验并自动修复大小写/字号/crop（自动生成 .bak 备份）
pwsh -NoProfile -File $local validate .\fig_neb.json --target journal --fix

# 4. 单图出图（自动走独立实例 + .opju 数据表与标题润色 + 定点回收）
pwsh -NoProfile -File $local run .\fig_neb.json --target journal --auto-heal 0

# 5. 三档批量回归（fast / regression / release）与 --resume 增量续跑
pwsh -NoProfile -File $local run-parallel .\fig1.json .\fig2.json --mode regression --workers 1 --timeout-s 90 --target journal --auto-heal 0
pwsh -NoProfile -File $local run-parallel --manifest .\run_manifest.json --mode regression --resume --target journal --auto-heal 0

# 6. 一键出图 + 体检 + 清单直读拼装 16:9 Origin OLE PPT
pwsh -NoProfile -File $local plot-and-embed .\fig1.json .\fig2.json .\fig3.json .\fig4.json --mode release --target ppt --pptx .\slides.pptx --slide-mode grid_2x2 --deck-title "Results Overview" --auto-heal 0
```

## 三档运行模式、增量续跑与自动化门禁
- **前置环境门禁（`local_guard.py preflight`）**：`invoke_local.ps1` 与 `build_journal_figure.py` 启动前自动校验 `pandas`、`pptx`、`win32com`、`PIL`、`psutil`；若当前解释器缺失依赖或触发 NumPy/pyarrow ABI 冲突，自动切回 `D:\conda-envs\hfo2-plot\python.exe`。
- **三档模式（`--mode fast|regression|release`）**：
  - `fast`：跳过后置 PNG/PDF 审计，适合反复微调配色、字号与图例位置。
  - `regression`（默认）：冷隔离批量出图 + 全套单图审计 + 进程零残留门禁，输出标准化 `run_manifest.json`（`schema_version: 4`）。
  - `release`：同等严格门禁并标记为终稿交付批次，配合 `--manifest` 直读拼装 PPTX。
- **三哈希增量续跑（`--resume`）**：按 `config_sha256` + `data_sha256` + `bootstrap_sha256` 比对上次 `run_manifest.json`；未改动且产物完好的图直接跳过（不拉起 Origin）。在 `regression`/`release` 模式下会强制核验上次已完成审计（`audited=true`），防止未审计的 `fast` 结果混入正式回归。
- **单图边缘裁切门禁（`local_guard.py audit-png`）**：后置审计自动检测导出 PNG 底边/右边 2px 内的非背景前景像素，自动拦截坐标轴标题或图例裁切。
- **清单直读拼版（`--manifest`）**：`embed_ppt.py`、`build_journal_figure.py` 与 `plot-and-embed` 均支持直接传入 `run_manifest.json`，仅读取其中 `PASS` 的 `.opju` 路径，不再扫描目录。

## 内置科研模板（`scripts\chart_templates.py`）
均支持 `--target journal`（Nature 单栏 89mm + PDF/600DPI TIFF）与 `--target ppt`（汇报大字号 + 300DPI PNG），并支持 `--data <csv/xlsx>` 灌入真实数据与 `--theme dft_mlip_nature|dft_prb_box` 语义配色（DFT 真值固定炭黑 `#1A1A1A`，DPA-3/LES 钴蓝、MACE/QEq-SPD 陶红、NEP4 青绿；另内置源自 `scientific-ppt-illustration` 的 `oxide_material_swatch` 氧化物/金属材质色板）：
- **DFT 电子结构与缺陷模板**：
  - `tpl_dft_dos`：自旋极化 DOS/PDOS（自动绘制 `E - E_F = 0` 费米面竖直虚线与 `y = 0` 镜像基准线）
  - `tpl_dft_defect_formation`：带电氧空位缺陷形成能 $E_f(V_\text{O}^q)$ 随费米能级 $E_F - E_\text{VBM}$ 变化（$q=+2/+1/0$ 斜率与热力学包络线）
  - `tpl_neb_barrier` / `tpl_energy_pathway`：NEB / CI-NEB 迁移势垒曲线与阶梯反应路径图
- **MLIP 训练、验证与分子动力学模板**：
  - `tpl_parity_scatter`：DFT vs MLIP 能量/力一致性散点 + `y=x` 参考线（传入 `--data` 时自动计算 `MAE / RMSE / P90 / R²` 写入图例与 `metrics_summary`）
  - `tpl_mlip_learning_curve`：主动学习/训练集规模双对数收敛曲线（`log10 X` + `log10 Y`）
  - `tpl_mlip_error_cdf`：力/势垒误差累积分布（CDF）+ `90% (P90)` 尾部误差门禁参考线
  - `tpl_md_rdf`：LAMMPS MLMD vs VASP AIMD 径向分布函数 $g(r)$ 对比（含 `g(r)=1` 基准线）
  - `tpl_arrhenius_fit` / `tpl_line_band`：Arrhenius 对数扩散拟合与 KMC/MD 均值±标准差演化带
- **通用与多面板模板**：`tpl_dual_y`、`tpl_heatmap`、`tpl_box_jitter`、`tpl_violin_dist`、`tpl_dumbbell_delta`、`tpl_forest_ci`、`tpl_ridge_spectra`、`tpl_grouped_bar`、`tpl_multipanel_1x2`、`tpl_multipanel_2x2`（以及 `hfo2_nature_single_89mm` / `hfo2_nature_double_183mm` 等版面预设）。
- **DFT/MLIP 排版与物理量自检**：`sci_typography.py` 自动将 `m-HfO2`/`t-HfO2`、`V_O^2+`、`E_F`/`E_f`/`E_VBM`、`DeltaE`、`A^3`、`R^2` 转为 Origin 原生上下标/斜体；`local_guard.py validate` 覆盖 `PBE`/`HSE06`/`SCAN`/`CI-NEB`/`PDOS`/`AIMD`/`MLMD`/`MLIP`/`RDF`/`CDF` 大小写白名单，自动拦截 `log10` 坐标轴非正值（`LOCAL_LOG10_NONPOSITIVE`），并对“力指标误标能量单位”“力误差量级与 `eV/Å` 不符”“CDF 超出 `[0, 100]%`”“Parity X/Y 单位不一致”“Arrhenius 误用线性纵轴”发出非阻塞物理量自检告警。
- **`.opju` 空图窗清理、无框图例与剪贴板防抖**：`scripts\opju_polish.py` 保存 `.opju` 前结合 `plot_list()` 与 `DataPlots.Count` 自动关闭 0 曲线空图窗（杜绝空白 `Graph2` 误嵌进 PPT），统一执行 `Legend.background = 0; Legend.frame = 0;` 无框图例与多曲线左 Y 轴标题回写；`postprocess\embed_ppt.py` 选图窗按 `(plot_count, layer_count)` 排序、拒绝 0 曲线空图，并内置 Windows 剪贴板重试与非 HGLOBAL 格式异常隔离。
- **PPT 排布与跨子图一致性门禁**：`embed_ppt.py` 与 `build_journal_figure.py` 支持 **`grid_1x3`**（16:9 三栏等宽紧凑横排，适合 3 张等权子图）、`grid_2x2`、`grid_1x2`、`hero_left_1x2`、`hero_top_2x1` 与 `one_per_slide`；所有布局均按实际 OLE 图框顶边贴齐子图标题（自动渲染 `E_F`、`E_VBM`、`HfO2`、`V_O^2+`、`g(r)` 等原生上下标/斜体）。同一页 PPT 必须统一使用**单一绘图主题**（推荐 `dft_mlip_nature` 无衬线体），拼版结束自动运行 `consistency_audit`，检测同页混用主题（`MIXED_SLIDE_THEME`）或 OLE 缩放倍率差超 15%（`MIXED_OLE_SCALE_FACTOR`）并发出告警。
## Origin 自动化实例、进程防泄漏与 `.opju` 工程完整性
- **五层多图批处理防卡死与进程防泄漏**：`parallel_runner.py` 针对多图并发自动串行化至单隔离 COM 槽位，默认每 4 张图自动干净回收重启一次（`--recycle-every 4`）、遇到偶发超时/管道异常自动强杀新产生孤儿 `-Embedding` 并重试 1 次（`--max-retries 1`）、实时向 `stderr` 输出逐图进度与心跳日志（杜绝假死）；同时结合出图、MCP 和 PPT OLE 提取共享 Windows 自动化槽位（`Global\SciOriginLocalAutomation`），COM 启动额外受跨进程互斥锁 `Global\OriginSciLocal_COM_Init` 保护；`parallel_runner.py` 用 Win32 Job Object（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`）绑定 worker 子进程树；认领新增 `-Embedding` 进程时写入 `(PID, create_time, nonce)` 双因子记录，超时与收尾仅回收已验证的归属 PID，绝不触碰桌面交互 Origin（`/dde`）；回归与拼版结束均执行 `Origin64.exe -Embedding` / `POWERPNT.exe` / `wpp.exe` 零残留门禁。
- **双版本 Origin（2025 / 2026）与窗口上限**：Windows COM（`Origin.Application`）同一时刻只绑定一个注册版本。运行 `switch-origin` 可立即查看本机已安装的 Origin 2025/2026 路径与当前 COM 绑定，并给出管理员一键切换命令（`/regserver`），方便在学习版（12 窗口上限）与完整版之间切换。
- **`.opju` 数据表与标题自动补全**（`scripts\opju_polish.py`）：在 `op.save()` 前自动清理空默认 `Book1`（单图仅占 2 个窗口：1 个数据工作簿 + 1 个图窗，兼容学习版 12 窗口上限）；为数据表自动补全 X/Y 分离的 `Units` 与 `Comments`；在图顶居中补加原生 `GraphTitle`（按页面百分比坐标精确定位，通过 `rendered_audit` 100/100 校验）；并执行 `win -s T` 平铺，双击打开 `.opju` 时同时看到数据表和图。

## 精选零网格高对比出版级主题库与数据场景配色决策（`styles\themes.json` & `styles\scenario_rules.json`）
- **全局默认主题：`dft_mlip_nature`**（未传 `--theme` 时所有模板统一套用，确保同页 PPT / 多面板风格完全一致；传入不存在的 `--theme` 返回 `UNKNOWN_THEME`）。
- **统一视觉规范**：100% 纯白底 **零背景网格**、纯黑封闭四边框 + 向内刻度、粗体 Arial、无框图例、**黑色大空心圆 `○` 标 DFT/实验真值 + 3.0~3.5 pt（PPT/组合图）/ 1.6 pt（期刊）平滑粗实线画模型曲线**。
- **10 套精选零网格主题（含 NC / npj 开放极简风）**：
  - **DFT / MLIP 与无序分类核心（5 套）**：`dft_mlip_nature`（默认）、`nature_editorial_open`（NC / npj 顶刊开放 L 形细炭黑轴 `#222222` + 向外短刻度 + 常规体刻度 + 印刷低饱和色板 `nature_editorial_print`，`--journal nc|npj` 自动推荐）、`nature_jewel_crisp`（高饱和钴蓝/朱红/翠绿/琥珀）、`nature_hero_accent`（朱红主角高亮 + 灰蓝基线）、`okabe_ito_cvd`（*Nature Methods* 推荐通用色盲安全色板）。
  - **连续/多曲线扫描（2 套）**：`sweep_green_teal`（绿-青顺滑渐变）、`crameri_batlow`（Fabio Crameri 感知均匀、色盲与黑白打印双安全）。
  - **专项顶刊与黑白安全（3 套）**：`aps_prl_serif`（无网格全 Times New Roman 衬线体）、`semi_iedm_vlsi_bench`（IEEE IEDM/VLSI 深蓝/绯红高对比）、`ieee_bw_safe`（亮度阶梯排序 + 强制线型/符号冗余编码）。
- **不同数据场景 → 主题与配色速查决策表**（吸收 *Nature Methods* Okabe-Ito、Fabio Crameri *Scientific Colour Maps*、`SciencePlots` Paul Tol、`ggsci` 与 `scientific-ppt-illustration` 语义色板纪律）：
  | 数据场景 | 推荐主题 (`--theme`) | 推荐色板 (`--palette`) | 推荐图型与编码铁律 | 避坑红线 |
  | :--- | :--- | :--- | :--- | :--- |
  | **真值 + 多模型曲线**（DFT vs MLIP） | `dft_mlip_nature` | `dft_mlip_semantic` | `tpl_neb_barrier` / `tpl_line_band` / `tpl_md_rdf`；真值固定纯黑空心圆 `○`，模型用粗实线 | 严禁把真值画成彩色细线；正文 Fig 1~6 + SI 锁定同一实体颜色 |
  | **无序多类别对比**（3~6 组模型/材料） | `nature_jewel_crisp` / `okabe_ito_cvd` | `nature_jewel_crisp` / `okabe_ito` / `paul_tol_bright` | `tpl_box_jitter` / `tpl_dumbbell_delta` / `tpl_forest_ci`；各组明度均衡 | 严禁用连续渐变色画无序分类；严禁纯红+纯绿；>6 组拆分子图 |
  | **主角高亮 + 基线/消融**（Ours vs Baselines） | `nature_hero_accent` | `nature_mono_accent` | `tpl_mlip_error_cdf` / `tpl_dumbbell_delta`；主角朱红粗实线置顶，基线冷灰蓝虚线 | 不要给 5 条基线全上高饱和彩虹色；基线灰度不浅于 `#868686` |
  | **有序连续参数扫描**（温度/偏压/浓度） | `crameri_batlow` / `sweep_green_teal` | `crameri_batlow` / `sweep_green_teal` | `tpl_line_band` / `tpl_ridge_spectra`；亮度单调递进 + 扫描方向箭头 | 严禁使用 `jet` / `rainbow` / `turbo` 伪彩彩虹色表 |
  | **有正负零点的发散数据**（误差矩阵/相关性） | `nature_jewel_crisp` | `crameri_vik` | `tpl_heatmap` / `tpl_dumbbell_delta`；零点锚定纯白，蓝-红对称衰减，同组锁定 `(vmin, vmax, center)` | 严禁红-绿发散色表；严禁非对称零点直接套自动色标 |
  | **双 Y 轴耦合曲线**（$I_d$-$V_g$ & $g_m$） | `dft_mlip_nature` | `ted_crimson_violet` / `nelec_olive_teal` | `tpl_dual_y`；左/右轴刻度、标题、曲线颜色一一绑定 | 严禁双轴全黑让读者猜归属；超过 3~4 条线改上下共享 X 轴面板 |
  | **黑白打印 / IEEE / 严苛色盲安全** | `ieee_bw_safe` | `ieee_bw_safe` / `okabe_ito` | 亮度阶梯排序 + 每条曲线强制不同线型（solid/dash/dot）与符号形状 | 严禁只靠颜色区分系列，或选灰度亮度接近的深红+深蓝+深绿 |
  | **物理/化学衬线顶刊**（PRL / PRB / JACS） | `aps_prl_serif` | `aps_prl_classic` / `acs_classic` | 全图 Times New Roman，四面纯黑封闭框 + 向内主次刻度 | 严禁同图混用 Arial 与 Times New Roman |
- **一键场景推荐与定量色盲/灰度体检命令**（纯 Python，基于 WCAG 2.1 对比度 + OKLab 灰度亮度差 + Machado 2009 红/绿色盲模拟）：
```powershell
# 查看全部 8 大数据场景与期刊版面规格
pwsh -NoProfile -File $local recommend-style --list

# 按数据特征自动推荐主题、色板、图型与 init-preset 命令
pwsh -NoProfile -File $local recommend-style --data-type truth_models --n-series 4 --journal nature --target journal
pwsh -NoProfile -File $local recommend-style --data-type diverging --n-series 2 --journal science
pwsh -NoProfile -File $local recommend-style --has-hero --n-series 5 --grayscale-safe

# 对任意内置或自定义色板做白底对比度 / 灰度 / 色盲可分性定量体检
pwsh -NoProfile -File $local audit-palette --palette nature_jewel_crisp --n-series 5
pwsh -NoProfile -File $local audit-palette --colors "#000000" "#1F6F9F" "#D94E34" "#1B9E77"
```

- **Nature / Science 多图组合大图规范（`postprocess\compose_journal_figure.py` 与 `embed_ppt.py --tag-style`）**：
  - 期刊投稿组合大图使用 `postprocess\compose_journal_figure.py`（默认 183mm 双栏、300 DPI、同步导出 PNG + 物理尺寸 PDF），自动裁切多余外白边、按行底边对齐坐标框、控制 4.5–5.0 mm 紧凑栏/行间距，并以齐左粗体小写 **`a b c d`**（`--tag-style nature`，或 `science` 大写 `A B C D` / `paren` `(a)`）标号。
  - 汇报场景使用 `build_journal_figure.py` / `embed_ppt.py --slide-mode grid_2x2 --tag-style nature`，保留可双击编辑的原生 Origin OLE 对象，收紧 16:9 网格栏间距并附顶部细装饰线与零裁切审计。

## 半导体顶刊风格库与一键混合主图拼版（v9.6.0 兼容）
- **4 套半导体顶刊纯白底无框图例风格**（`styles\themes.json` / `palettes.json`）：`semi_ref1_ieee_compact`（IEEE TED/EDL 双 Y 紧凑模型风）、`semi_ref2_nature_elec`（Nature Electronics / EDL 极简高对比风）、`semi_iedm_vlsi_bench`（IEDM / VLSI 顶会基准风）、`semi_apl_jap_clean`（APL / JAP 半导体物理风）。
- **一键生成“3D 晶体结构 + 可编辑 Origin OLE”非对称论文主图 PPTX**（使用 `D:\conda-envs\hfo2-plot\python.exe` 运行，支持 `--inputs` 与 `--manifest run_manifest.json` 直读，自动识别 HfO₂ 氧空位位点、原生 PowerPoint 上下标富文本、OOXML 零报错净化、`layout_audit` + `audit_pptx` 审计、1920×1080 预览图导出与 0 进程泄漏校验）：
```powershell
# 方式 A：晶体结构 + 指定 .opju 混排
& 'D:\conda-envs\hfo2-plot\python.exe' -B "$env:USERPROFILE\.claude\skills\origin-sci-local\postprocess\build_journal_figure.py" `
  --inputs .\Charged_95atom_2x2x2_q2_1Vo.vasp .\HfO2_NEB.opju .\HfO2_MLIP_Drop.opju `
  --labels "m-HfO2 (2x2x2, 1 Vo2+)" "HfO2 NEB (IEEE Ref 1)" "HfO2 MLIP Drop (IEDM)" `
  --slide-mode hero_left_1x2 `
  --deck-title "HfO2 Charged Oxygen Vacancy: Atomic Structure & Migration Benchmark" `
  --pptx .\HfO2_Hybrid_MainFigure.pptx

# 方式 B：直接读取回归清单 run_manifest.json 拼装 2x2 可编辑 Origin OLE 主图
& 'D:\conda-envs\hfo2-plot\python.exe' -B "$env:USERPROFILE\.claude\skills\origin-sci-local\postprocess\build_journal_figure.py" `
  --manifest .\run_manifest.json --slide-mode grid_2x2 --batch-size 2 `
  --deck-title "H07 HfO2 NEB Migration Benchmark" `
  --pptx .\H07_MainFigure_2x2.pptx
```
## 顶刊多图组合与 Origin 2025b 精修规范（2026-12 更新）
- **9 种 Nature / Science 多子图组合版式（`postprocess\compose_journal_figure.py`）**：
  - 支持 `1x2`、`1x3`、`2x2`、`2x3`、`3x2`、`hero_left_1x2`（*Nature Materials* 左主图+右两小图）、`hero_top_1x2`、`hero_top_1x3`（*Science Advances* 上主图+下三小图）、`mosaic_2plus3`（5 图全景）。
  - 默认输出 183mm 双栏（或 89mm 单栏）300 DPI PNG + 物理尺寸 PDF；自动检测纯黑坐标框实现同行 0 px 顶/底轴对齐、0 裁切边缘审计；支持 `--tag-style nature`（齐左粗体小写 `a b c d`）、`science`（大写 `A B C D`）与 `paren`（`(a)`）。
- **多图型多样化备选（跳出单一“点+线”）**：
  - 全部默认采用高饱和宝石色板（`nature_jewel_crisp` 钴蓝 `#1F6F9F` / 朱红 `#D94E34` / 翠绿 `#1B9E77` / 琥珀 `#E69F00`）与 3.5 pt 粗实线 / 11.5–12.5 pt 饱满符号，实机 100/100 验证通过的非点线核心模板包括：`tpl_box_jitter`（盒须+散点）、`tpl_dumbbell_delta`（优化前后哑铃差值图）、`tpl_heatmap`（二维红蓝发散误差矩阵热图，精简短色条标题无擦碰）、`tpl_energy_pathway`（台阶式反应能垒路径图）、`tpl_forest_ci`（森林置信区间图）、`tpl_violin_dist`（小提琴分布图）。
  - *注（Origin 2025b 上游限制）*：上游 `origin-sci-pipeline` v9.6.0 对 `COLUMN` 类柱状图（`bar_grouped_gradient` / `bar_dot_error`）在 Origin 2025b 上调用 `OriginObject_GetTheme` 会触发 `SystemError`，建议在 Origin 2025b 环境下优先用 `tpl_box_jitter`、`tpl_dumbbell_delta` 或 `tpl_forest_ci` 替代柱状对比。
- **Origin 2025b 避坑与视觉协调硬规范（`scripts\opju_polish.py`）**：
  - **真加粗**：Origin 2025b LabTalk 文本对象不支持 `.bold`，统一自动注入原生 `\b(...)` 富文本标记加粗横纵轴标题与图例。
  - **数据表与图完全同步**：`Book2` 的 X/Y 列 `Long Name` 自动与图坐标轴标题一致，系列名称写入 `Comments`，图例自动绑定 `@C` 动态引用。
  - **统一黑框与去冗余顶标题**：单图统一 2.2 pt（PPT）/ 1.1 pt（期刊）纯黑封闭四边框与 16.5 pt（PPT）图例字号；用于多图组合的单图可在 JSON 中设 `"hide_title": true`，自动隐藏 `GraphTitle` 确保 `a/b/c/d` 顶部齐平。
