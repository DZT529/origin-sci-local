# 原生 LabTalk 标注配方、物理排版与错误码自愈手册

## 1. 原生高亮带（`highlight_bands`）与标注框（`callouts`）

在图配置 `.json` 顶层（默认作用于首图层）或指定面板 `panels[i]` 内添加（多面板 `2x2` 图可按 `panels[i]` 分别指定到各自图层）：

```json
{
  "hide_title": true,
  "highlight_bands": [
    {
      "x_min": 0.40,
      "x_max": 0.60,
      "color": "#DBEAFE",
      "transparency": 72,
      "label": "TS region",
      "label_y_frac": 0.93
    },
    {
      "axis": "y",
      "range": [0.0, 25.0],
      "color": "#DCFCE7",
      "alpha": 0.25,
      "label": "Target < 25 meV/A"
    }
  ],
  "callouts": [
    {
      "text": "\\g(D)\\i(E)\\-(a) = 1.12 eV",
      "x": 0.68,
      "y": 0.95,
      "color": "#1E293B",
      "box": true
    }
  ]
}
```

- **坐标与层级契约**：
  - `highlight_bands` 兼容 `x_min/x_max`、`x0/x1`、`y_min/y_max`、`y0/y1` 或 `axis + range:[lo, hi]`（支持 `transparency` 或 `alpha`）；由原生 Origin C `GROT_RECT` 置于数据曲线底层（`BehindData = 1`），带标签的 X 轴高亮带会自动核验带内曲线峰值留白。
  - `callouts` 的 `x, y` 为**真实物理数据坐标**（`attach = 2`），支持 `align`（`auto/left/center/right`）、`border_color` 与 `fill_color`，并按 Origin 实测渲染包围盒自动约束在坐标轴内框安全留白区（绝不压轴线或越界裁切）；仍建议将其放置在远离曲线密集峰值的空白象限（参考 `visual_report.spatial_metrics.empty_corners`）。
  - `opju_polish.py` 在 `before_export` 阶段直接完成轴框（Open-L / 四边框 / 双 Y 轴对称绑色）、图例框内防越界与原生标注注入，使首次导出的 `.png`、`.tif`、矢量 `.pdf` 与 `.opju` 100% 所见即所得且直接接受上游视觉与 PDF 字号审计。

---

## 2. 科学符号与 Origin 富文本排版速查

- **轴标题 / 图标题 / Callout（支持 Origin LabTalk 富文本转义）**：
  - `scripts/sci_typography.py` 会自动转换常见简写：`HfO2` → `HfO\-(2)`、`m-HfO2` → `\i(m)-HfO\-(2)`、`Vo2+` / `V_O^2+` → `V\-(O)\+(2+)`、`E_F` → `\i(E)\-(F)`、`cm^2/s` → `cm\+(2)/s`、`meV/A` → `meV/Å`、`R^2` → `\i(R)\+(2)`。
  - 手写高级富文本语法：斜体 `\i(x)`、加粗 `\b(text)`、下标 `\-(sub)`、上标 `\+(sup)`、希腊字母 `\g(D)`（$\Delta$）/ `\g(m)`（$\mu$）。
- **系列名称 `series[*].name` 与分类轴标签（严禁含圆括号 `()` 或斜杠 `/`）**：
  - Origin LabTalk 的 `Col("... ")` 绑定遇到圆括号会断链；系列名请用纯文本或 Unicode 上下标（如 `DPA-3 + LES`、`Vo²⁺`、`m-HfO₂`），勿在 `series.name` 中手写 `\-(2)`。

---

## 3. 错误码与退出码闭环自愈表（Agent Deterministic Recovery）

| 退出码 / `error_code` | 根因诊断 | Agent 标准自愈动作（勿盲目重试同一命令） |
| :--- | :--- | :--- |
| **`Exit 10` / `CONFIG_NOT_FOUND`** | JSON 配置或 `--manifest` 路径不存在 | 检查工作区 `01_configs/` 真实文件名，修正路径 |
| **`Exit 10` / `LOCAL_CASE_MISMATCH`** 或 **`LOCAL_FONT_TOO_SMALL`** | 专有名词大小写不规范（如 `hfo2`/`dpa-3`）或字号低于期刊/PPT 下限 | 执行 `invoke_local.ps1 validate <cfg.json> --target <journal\|ppt> --fix` 一键自动修复 |
| **`Exit 10` / `LOCAL_LOG10_NONPOSITIVE`** | 对数轴（`scale: "log10"`）包含 `<= 0` 的数据点 | 过滤非正值、加偏移量，或将轴改为线性刻度并在标签注明 `log10(...)` |
| **`Exit 10` / `LOCAL_INVALID_HIGHLIGHT_BAND` / `CALLOUT`** | 标注缺少坐标范围或 `text`/`x`/`y` | 对照上方第 1 节或 `schemas/figure_config.schema.json` 补齐必填键 |
| **`PANEL_COUNT_MISMATCH`** | `compose` 传入的图片数与 `--layout` 槽位数不符（如 2 张图传了 `2x2`） | 调整输入图数量，或改用匹配数量的版式（2 图用 `1x2`，3 图用 `1x3`/`hero_left_1x2`，或 `--layout auto`） |
| **`ERR_VISUAL_LEGEND_COLLISION`** | 图例遮挡了数据曲线 | 读取返回 JSON 中 `visual_report.top_actions[0].config_patch_hint`（例如改 `legend_style` 到 `empty_corners` 指出的空角，或增大 `y1_axis.limits[1]` 顶部留白 20%）后重跑 |
| **`WARN_VISUAL_LABEL_DATA_COLLISION`** | `callouts` 文本压在曲线上 | 将 `callouts[i].x / y` 移向空白区，或适度下调 `fsize` |
| **`PNG_EDGE_CLIPPED_TOP / BOTTOM / LEFT / RIGHT`** | 标题或轴标签过长触碰画布四边 2px 裁切门禁 | 精简轴标题冗余词（使用标准符号缩写）、调 `hide_title: true` 或检查 `canvas_aspect` |
| **`PNG_NEARLY_BLANK`** | 渲染 PNG 前景墨水占比 `< 0.25%`（列未绑定或 `limits` 偏离数据区间） | 检查 `x_axis/y1_axis.limits` 与数据真实范围是否匹配 |
| **`ORIGIN_CAPACITY_BLOCKED`** | 系统中存在残留 `-Embedding` 或跨会话 Origin 实例阻塞容量门禁 | 先跑 `invoke_local.ps1 doctor` 查看 `origin_processes`；绝不关闭用户的 `interactive_pids`，仅清理残留自动化进程或等待并发任务释放 |
| **`ORIGIN_AUTOMATION_BUSY`** | 另一个 CLI 批处理或 MCP 常驻热会话占用了全局 COM 锁超过 20s | 等待前序绘图任务结束，勿并发开多终端抢占同一 Origin COM 服务 |
| **`CIF_REQUIRES_ASE`** | `build-hybrid` 传入 `.cif` 但环境未装 `ase` | 改传 `POSCAR` / `CONTCAR` / `.vasp`（内置纯 NumPy 3D 球棍渲染器零依赖直出）或安装 `ase` |
| **`Exit 10` / `BAND_NUMERIC_KPATH_AXIS`** | 能带图把 `k-path: G \| X` 塞进 X 标题而缺少 `x_axis.k_ticks`，或含未转义裸 `G` | 改用 `x_axis.k_ticks: [{"pos": 0.0, "label": "\\g(G)"}, ...]`，或执行 `validate --fix` 自动转义 |
| **`Exit 10` / `LEGEND_REFERENCE_LINE_LEAK`** | `VBM0`、`EF0`、`E_F`、`Fermi`、`zero_line` 等基准参考线泄漏进图例 | 为参考线系列设置 `"meta": {"skip_legend": true}`，或执行 `validate --fix` 一键修复 |
| **`Exit 10` / `DOS_INGAP_FEATURE_SQUASHED`** | DOS 图中带隙缺陷峰被深能带压扁至 X 轴 `< 15%` 幅面 | 收紧 `x_axis.limits` 聚焦带隙峰（或执行 `validate --fix` 自动计算聚焦上限） |
| **`Exit 10` / `COUPLED_Y_AXIS_MISMATCH`** | 联立 Band+PDOS 面板的 Y1 `limits` 或 `major_step` 不一致 | 统一 `y1_axis.limits` 与 `major_step`，并校验 `coupled_y_group` / `coupled_peer_y_limits` |
| **`Exit 10` / `DEFECT_EF_OUTSIDE_BANDGAP`** | 缺陷形成能 X 轴超出 `[0, E_g]` 带隙边界，或亚稳态价态支线与下凸包 `Envelope` 同为实线 | 声明 `band_gap_ev` 并钳位 `x_axis.limits=[0, E_g]`，亚稳态改虚线，或执行 `validate --fix` |
| **`Exit 10` / `PHONON_IMAGINARY_MODE_CLIPPED`** | 声子谱/PhDOS 含负频虚频（`< -0.05`）但 `y1_axis.limits[0] >= 0` 将其裁切 | 下调 `y1_axis.limits[0]` 至最低虚频以下（并标注软模区），或执行 `validate --fix` |
| **`Exit 10` / `PARITY_ASYMMETRIC_AXES`** | Parity 对角图 X/Y `limits` 或 `major_step` 不对称，或 `y=x` 辅助线泄漏进图例 | 统一对称 X/Y `limits` 与 `major_step`，为 `y=x` 设 `meta.skip_legend=true`，或执行 `validate --fix` |
| **`Exit 10` / `ARRHENIUS_LINEAR_Y_OR_ZIGZAG`** | Arrhenius (`1000/T`) 纵轴未用 `log10`，或拟合线带点 / 观测点连折线 | 设 `y1_axis.scale="log10"`、拟合线无点、观测点仅散点，或执行 `validate --fix` |
| **`Exit 10` / `DEVICE_SUBTHRESHOLD_SQUASHED`** | 器件转移特性 (`I_DS–V_GS`) 跨 `>= 10^3` 量级仍用线性纵轴压扁亚阈值区 | 设 `y1_axis.scale="log10"`（线性 `I_DS` 或 `g_m` 放右 Y2 轴），或执行 `validate --fix` |
