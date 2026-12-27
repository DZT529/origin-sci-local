# 图表模板目录、主题决策与版式规格参考（24 Templates × 10 Themes）

> 本文件由 `SKILL.md` 按需引用。可通过 `invoke_local.ps1 init-preset --list` 或 `recommend-style --list` 动态查询最新 JSON 定义。

## 1. 26 个科研图表模板（`init-preset <tpl_id>`）

> **Origin 2025b 避坑强约束**：上游 `COLUMN` 柱状图在 Origin 2025b 易触发 `OriginObject_GetTheme` COM 异常。遇到分类均值/误差对比，**优先使用 `tpl_box_jitter`、`tpl_dumbbell_delta`、`tpl_forest_ci` 或 `tpl_grouped_bar`（底层已映射为安全 `bar_dot_error`）**，勿手写裸 `COLUMN` 配置。

### A. 第一性原理 / 机器学习势 / 分子动力学（DFT & MLIP & MD）
| 模板 ID | 图表形态 | `--data` 自动列映射约定 | 典型用途 |
| :--- | :--- | :--- | :--- |
| `tpl_neb_barrier` | 曲线 + 空心圆真值 | 第 1 列横坐标（或 VASP `neb.dat` 自动归一化反应坐标），其余列为各模型/DFT 能量 | 氧空位/离子迁移 NEB 势垒对比 |
| `tpl_parity_scatter` | 散点 + `y=x` 对角线 | 第 1 列 DFT 基准值，其余列为各 MLIP 预测值（自动算 `MAE/RMSE/R²`） | 能量/原子力/应力对角相关性校验 |
| `tpl_mlip_learning_curve` | 双对数 `log10` 点线 | 第 1 列训练集构型数/轮次，其余列为各模型 Force RMSE / Energy MAE | 主动学习与样本量幂律收敛曲线 |
| `tpl_mlip_error_cdf` | 累积曲线 + `P90` 虚线 | 第 1 列误差阈值，其余列为各模型累积百分比 `0~100%` | 力误差长尾分布与 P90 诊断 |
| `tpl_md_rdf` | 实线(MLMD) + 空心点(AIMD) | LAMMPS `rdf.dat`（自动抽末帧 `r` 与 `g(r)`）或多列 `r, g_1(r), ...` | 径向分布函数 `g(r)` 结构验证 |
| `tpl_dft_dos` | 自旋上下曲线 + `E_F=0` 线 | 第 1 列 `E - E_F (eV)`，其余列为 TDOS / PDOS（含负值时自动画自旋向下） | 电子态密度（DOS / PDOS） |
| `tpl_dft_defect_formation` | 分段斜线 + 最低包络线 | 第 1 列 `E_F - E_VBM`，其余列为各价态缺陷形成能 | 带电缺陷形成能随费米能级演化 |
| `tpl_arrhenius_fit` | `log10(Y)` 散点 + 拟合线 | 第 1 列 `1000/T (K^-1)`，其余列为扩散系数 `D` 或电导率 | Arrhenius 扩散激活能拟合 |
| `tpl_energy_pathway` | 阶梯自由能台阶图 | 第 1 列反应步骤名（`IS, TS1, FS`），其余列为各路径台阶能量 | 多步反应路径 / 催化自由能台阶 |

### B. 统计分布、分类对比与消融实验（Statistical & Categorical）
| 模板 ID | 图表形态 | `--data` 自动列映射约定 | 典型用途 |
| :--- | :--- | :--- | :--- |
| `tpl_box_jitter` | 箱线框 + 半透明抖动散点 | 每列为一个独立模型或实验组的样本值（支持不等长缺失值） | 多模型力误差/性能分布公平对比 |
| `tpl_violin_dist` | 核密度小提琴 + 内嵌四分位 | 第 1 列或所有列为各组样本分布（`--y-cols` 可指定子集） | 大样本误差密度形态对比 |
| `tpl_dumbbell_delta` | 水平配对哑铃差值图 | 第 1 列分类名，第 2 列改进前（Before），第 3 列改进后（After） | 方法升级前后对比（如 `+LES` 降误差） |
| `tpl_forest_ci` | 95% 置信区间森林图 | 第 1 列模型名，第 2~4 列依次为 `estimate`, `ci_low`, `ci_high` | 零点基准偏差与置信区间横向评测 |
| `tpl_grouped_bar` | 均值柱 + 原始样本散点误差 | 第 1 列分类标签，其余列为各组指标 | 少量离散类别的均值对比 |
| `tpl_heatmap` | 零点对称发散二维热图 | 首行第 2..N 列为 X 标签，首列为 Y 标签，内部矩阵为数值（自动对称 `±max`） | 带符号误差矩阵 / 参数相图 |
| `tpl_line_band` | 均值实线 + `±SD` 阴影带 | 第 1 列时间/横轴，其余列为均值曲线（自动配对同名 `*_err / *_sd` 列） | MD / KMC 系综平均轨迹与不确定度 |
| `tpl_nature_hero_band` | 朱红主角带 + 冷灰基线 | 同 `tpl_line_band`，首条主曲线突出高亮，其余降饱和处理 | 主角方法 vs 多条基线突出展示 |
| `tpl_ridge_spectra` | 纵向叠置山脊图（Batlow） | 第 1 列公共横轴（波数/角度/能量），其余列为不同温度/组分谱线 | 随温度/组分连续演化的 XRD / 光谱 / DOS |

### C. 双轴耦合、半导体器件与原生多面板（Device & Multi-Panel）
| 模板 ID | 图表形态 | `--data` 自动列映射约定 | 典型用途 |
| :--- | :--- | :--- | :--- |
| `tpl_dual_y` | 左右同色绑定双 Y 轴 | 第 1 列 X，第 2 列绑定左 Y1 轴，第 3 列绑定右 Y2 轴 | 同一温度/时间下的双物理量耦合演化 |
| `tpl_device_dual_y` | 对数+线性双 Y 转移特性 | 同 `tpl_dual_y`（预设 IEEE TED / Nature Electronics 半导体风格） | `I_DS - V_GS` 转移曲线与跨导标定 |
| `tpl_family_sweep` | 连续参数扫描曲线族 | 第 1 列偏压/横轴，其余列为不同栅压/温度下的扫描族 | `I_DS - V_DS` 输出特性曲线族 |
| `tpl_calib_multi` | 实线模型 + 空心圆实验对 | 成对模型与实验/NEGF 标定列 | 多偏置/多尺寸器件仿真标定 |
| `tpl_multipanel_1x2` | 单 `.opju` 内原生 `1x2` | 多面板 JSON `panels[0..1]` | 单工程文件内并排双子图 |
| `tpl_multipanel_2x2` | 单 `.opju` 内原生 `2x2` | 多面板 JSON `panels[0..3]` | 单工程文件内 `2x2` 综合评测图 |

---

## 2. 10 套精选顶刊出版级主题（`--theme`）与期刊栏宽对照

| 主题名 (`--theme`) | 轴框形态 | 字体与字重阶梯 | 默认色板 | 适用期刊 / 场景 |
| :--- | :--- | :--- | :--- | :--- |
| `dft_mlip_nature` *(默认)* | 四面纯黑封闭框 + 向内刻度 | Arial 加粗 | `dft_mlip_semantic` | Nature 系列通用 DFT 真值（黑空心圆）+ 多模型实线 |
| `nature_editorial_open` | **开放 L 轴**（无上/右框，`#222222` 细轴 + 向外短刻度） | Arial 轴标题加粗 / 刻度图例常规 | `nature_editorial_print` | **Nature Communications / npj** 现代透气编辑风 |
| `cell_joule_editorial` | **开放 L 轴 + 极淡水平导引线**（`#262D38` 细轴 + `#E6EAF0` 0.5pt 横线） | Arial 轴标题加粗 / 刻度图例常规 | `cell_joule_warm` | **Joule / Cell / Matter / Nature Energy** 横向舒展大气主图 |
| `nature_materials_airy` | **柔炭黑开放 L 轴**（`#1F242B` 0.88pt 细轴 + 1.95pt 主曲线 + 充裕留白） | Arial 轴标题加粗 / 刻度常规 | `nature_materials_soft` | **Nature Materials / Adv. Mater.** 4~6 面板 183mm 综合大图 |
| `science_aaas_grand` | **纤细深炭四边框**（`#181C22` 0.95pt 细框 + 向内主次刻度 + 1.95pt 粗曲线） | Arial 轴标题加粗 / 刻度常规 | `science_editorial` | **Science / Science Advances / PNAS** 精密典雅旗舰风 |
| `nature_jewel_crisp` | 四面纯黑封闭框 + 向内刻度 | Arial 加粗 | `nature_jewel_crisp` | 3~6 组无序多类别公平对比 |
| `nature_hero_accent` | 四面纯黑封闭框 + 向内刻度 | Arial 加粗 | 朱红主角 + 石板灰基线 | 突出 Our Method 优于多组消融/基线 |
| `crameri_batlow` | 封闭黑框 + 向内主次刻度 | Arial 加粗 | `crameri_batlow` | 温度/浓度/偏压等连续有序扫描（严禁 Jet/Rainbow） |
| `aps_prl_serif` | 封闭黑框 + 向内主次刻度 | **Times New Roman** 全衬线 | `nature_jewel_crisp` | APS (`PRL`/`PRB`)、ACS (`JACS`)、`Angew.` 物理化学顶刊 |
| `ieee_bw_safe` | 封闭黑框 + 向内主次刻度 | Arial 加粗 | `ieee_bw_safe` | IEEE Transactions / 黑白打印（明度阶梯 + 线型符号冗余） |

### 期刊物理栏宽与面板标签规范
- **Nature / Nature Materials**：单栏 `89 mm`，双栏 `183 mm`，标签 `--tag-style nature`（小写粗体 `a  b  c`）
- **Nature Communications / npj**：单栏 `88 mm`，双栏 `180 mm`，标签 `--tag-style nature`（小写粗体 `a  b  c`）
- **Science / Science Advances / Cell**：单栏 `55 mm` (Science) / `85 mm` (Cell)，双栏 `184 mm` / `174 mm`，标签 `--tag-style science`（大写粗体 `A  B  C`）
- **ACS / APS / IEEE**：单栏 `82.55 ~ 88.9 mm`，双栏 `178 ~ 181 mm`，标签 `--tag-style paren`（括号 `(a)  (b)`）

---

## 3. 多图组合拼版（`plot-and-compose` / `compose`）与 PPT 版式（`plot-and-embed`）

- **论文拼版 9 种 `--layout`（严格校验输入图数量）**：
  - 2 图：`1x2`
  - 3 图：`1x3` ｜ `hero_left_1x2`（左 56% 主图 + 右上下叠放 2 图）｜ `hero_top_1x2`（顶通栏主图 + 底并排 2 图）
  - 4 图：`2x2` ｜ `hero_top_1x3`（顶通栏主图 + 底并排 3 图，顶图推荐加 `--aspect wide_2x1`）
  - 5 图：`mosaic_2plus3`（顶 2 等宽 + 底 3 等宽）
  - 6 图：`2x3`（2 行 3 列）｜ `3x2`（3 行 2 列）
  - 不定数量：`auto`
- **PPT 可编辑 OLE 嵌入 7 种 `--slide-mode`**：
  `one_per_slide` ｜ `grid_1x2` ｜ `grid_1x3` ｜ `grid_2x2` ｜ `hero_left_1x2` ｜ `hero_top_2x1` ｜ `both`

### Band + PDOS 非对称共 Y 轴联立模板（v1.6.0 新增）
- **`tpl_dft_band`**：电子能带结构，原生绑定 `x_axis.k_ticks` 高对称点（自动转义 `G`→`\g(G)`）+ 竖向虚线导引 + 高亮带隙缺陷平带，严禁在 X 轴出现浮点数字刻度。
- **`tpl_dft_pdos_vertical`**：竖排能量 Y 轴 PDOS（`canvas_aspect: "dos_narrow"`），`Total DOS` 为浅灰半透明面积填充（`fill_area`），`O 2p` / `Hf 5d` 为高对比前景实线，隐藏右侧重复 Y 轴刻度与标题（`hide_labels`/`hide_title: true`），智能聚焦带隙缺陷峰量程。
- **联立拼版**：`compose` / `plot-and-compose --layout band_dos`（约 `2.4:1` 宽度比、紧凑间距、上下框线 `0 px` 漂移对齐）。
