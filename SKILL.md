---
name: origin-sci-local
description: 本机首选 OriginPro 2025b/2026 科研绘图、顶刊多图拼版与 PowerPoint 可编辑 OLE 装配技能（v1.4.1，解耦构建于 origin-sci-pipeline v9.6 之上，新图制作优先调用本技能）。内置 VASP NEB/LAMMPS/脏 CSV 数据适配器、全论文跨图实体锁色、10 套顶刊出版级大气主题（Nature/NC/npj/Joule/Cell/Nature Materials/Science/PRL/IEEE）、智能空角图例避让与框内真实包围盒防越界门禁、原生 Origin C 高亮带与衬垫标注卡、5 层防卡死单会话 COM 队列、180/183mm 零漂移拼版大图与 16:9 可双击编辑 PPTX。触发词：科研绘图、论文出图、Origin出图、OriginPro、.opju、Nature配色、NC/npj风格、Joule/Cell风格、论文拼图、NEB势垒图、DFT/MLIP对比图、LAMMPS/RDF/CDF/DOS绘图、图表嵌入PPT、可编辑OLE图表。
---

# OriginSci Local (`origin-sci-local`) — 标准执行工作流

> **统一入口（`<LOCAL>`）**：`$local = Join-Path $env:USERPROFILE '.claude\skills\origin-sci-local\scripts\invoke_local.ps1'`，一律通过 `pwsh -NoProfile -File $local <subcommand> ...` 调用（自动绑定 `hfo2-plot` Python 环境与 UTF-8 管道，**所有子命令 `stdout` 均输出单一合法 JSON**，进度日志仅输出至 `stderr`）。

## 1. 技能路由与职责交接边界

- **优先使用本技能（`origin-sci-local`）**：用户给出原始数据（CSV/Excel/VASP `neb.dat`/LAMMPS `log.lammps`/`rdf.dat`）或需求，制作新科研图、全论文跨图锁色（`--color-lock`）、添加叙事高亮带/标注框、拼装 89/180/183 mm 期刊多面板大图（`plot-and-compose`）、生成单页/多页可双击编辑 Origin OLE 汇报片（`plot-and-embed`）、或 3D 晶体结构+Origin 混合主图（`build-hybrid`）。
  - **免用户手写 JSON**：由当前 Agent 探查数据、选定主题与模板、生成并校验配置；不要让用户手工编写配置 JSON。
- **转交上游 `origin-sci-pipeline`**：仅当用户提供现成 `.opju` 要求**原地局部 D1–D6 微调**（`inspect-project`/`plan-edit`/`apply-edit`）、提取外部 `.otpu/.oth` 模板样式（`extract-style`）、或执行 XPS/Raman 专用分峰工作流时调用上游。
- **转交 `/academic-ppt` 或 `cell-ppt-local`**：需要含封面、目录、论证故事线与讲稿的完整答辩/汇报整稿时，先用本技能产出 `.opju` 或高清图作为证据素材，再交由 PPT 策划技能编排整稿。

---

## 2. 五步标准闭环流程（5-Step Closed Loop）

### 第 1 步：工作区隔离与环境体检（不弹 Origin 窗口）
严禁把具体论文/课题的数据、配置或产物写进技能仓库目录。首次在课题目录作图时先初始化四层隔离工作区：
```powershell
pwsh -NoProfile -File $local init-workspace <论文绘图目录>   # 生成 00_raw / 01_configs / 02_build / 03_release + paper_colors.json
pwsh -NoProfile -File $local doctor                          # 检查 Origin COM 绑定、桌面/后台进程及 .claude Junction 软链健康
```

### 第 2 步：数据清洗探查与场景主题决策
1. **探查与清洗原始数据**（自动兼容 UTF-8 BOM / GB18030 中文表头、`#` 注释、`NaN/inf`、VASP `neb.dat`、LAMMPS `log.lammps`/`rdf.dat`）：
   ```powershell
   pwsh -NoProfile -File $local ingest-data .\00_raw\neb.dat --metrics --convert-unit eV_to_meV
   ```
2. **按数据语义与期刊气质选定 10 套出版级主题**（拿不准时调 `recommend-style` + `audit-palette` 定量查 WCAG 对比度与色盲/灰度安全）：
   - **Joule / Cell / Nature Energy 现代大气横线导引风** → `--theme cell_joule_editorial`（开阔 `#262D38` Open-L 轴 + 极淡 `#E6EAF0` 水平导引线 + 赤陶/深青/靛蓝暖调权威色板）
   - **Nature Materials / 多面板 183mm 主图舒展矿物风** → `--theme nature_materials_airy`（柔炭黑 `#1F242B` Open-L 细轴 + 低饱和矿物色板，4~6 子图并排零视觉疲劳）
   - **Science / Science Advances 旗舰精密四框风** → `--theme science_aaas_grand`（`0.95pt` 纤细深炭四边框衬托 `1.95pt` 粗实主曲线 + 内向主次刻度 + AAAS 典雅高对比色板）
   - **NC / npj 现代开放 L 轴风** → `--theme nature_editorial_open`（隐藏上/右框线，`#222222` 细轴 + 外向刻度，轴标题粗体/刻度常规）
   - **DFT/实验真值 + 多模型曲线** → `--theme dft_mlip_nature`（默认；四面黑框，`#000000` 空心圆标真值 + 粗实线画模型）
   - **无序多组公平对比（3~6 组）** → `--theme nature_jewel_crisp`（**Origin 2025b 禁画裸 `COLUMN`**，改用 `tpl_box_jitter` / `tpl_dumbbell_delta` / `tpl_forest_ci`）
   - **突出主角方法 vs 多基线** → `--theme nature_hero_accent` ｜ **连续温度/偏压扫描** → `--theme crameri_batlow`
   - **物理/化学衬线顶刊（PRL/JACS）** → `--theme aps_prl_serif` ｜ **IEEE / 黑白打印** → `--theme ieee_bw_safe`
   - 完整 24 个 `tpl_*` 模板的列映射约定与版式表见 [references/templates_and_themes.md](references/templates_and_themes.md)。

### 第 3 步：生成锁色配置、注入标注并过门禁校验
```powershell
pwsh -NoProfile -File $local init-preset tpl_neb_barrier --target journal --theme nature_editorial_open `
  --data .\00_raw\neb.dat --color-lock .\paper_colors.json --output-dir .\02_build\fig1a --out .\01_configs\fig1a.json
```
- **全论文跨图锁色（`--color-lock`）**：按实体名把 `DFT/Exp`（纯黑空心圆）、`DPA-3`（深青）、`MACE`（橄榄绿）、`NEP4`（珊瑚红）、`CHGNet`（靛紫）、`Control`（冷灰蓝）固定，某张子图缺某个模型也绝不顺位串色。
- **叙事标注（可选）**：在生成的 `.json`（已自动带 `$schema`）中按需加入 `highlight_bands` 与 `callouts`，多图拼版子图建议设 `"hide_title": true`（把标题留给图注与 `(a)/(b)` 标签）。语法细节见 [references/annotations_and_troubleshooting.md](references/annotations_and_troubleshooting.md)。
- **前置静态校验与自动修复**（拦截大小写拼写、字号下限、`log10` 非正值与非法标注）：
  ```powershell
  pwsh -NoProfile -File $local validate .\01_configs\fig1a.json .\01_configs\fig1b.json --target journal --fix
  ```

### 第 4 步：单槽位防卡死出图、顶刊拼版或 PPT 可编辑嵌入（按交付物选一）
- **A. 单图或批量防卡死出图（支持 `--resume` 全链路指纹增量续跑）**：
  ```powershell
  pwsh -NoProfile -File $local run-parallel .\01_configs\fig1a.json .\01_configs\fig1b.json --mode regression --target journal --recycle-every 4 --max-retries 1 --auto-heal 0 --resume
  ```
- **B. 论文投稿双栏/多面板组合大图（一步出图 + 0 像素轴线对齐拼版，同步产 PNG + 物理尺寸 PDF）**：
  ```powershell
  pwsh -NoProfile -File $local plot-and-compose .\01_configs\fig1a.json .\01_configs\fig1b.json --layout 1x2 --width-mm 180 --tag-style nature --target journal --out .\03_release\Fig1_Composite.png
  ```
- **C. 组会汇报 16:9 可双击编辑 Origin OLE PPTX（可直接传 `journal` 配置，`--target ppt` 运行时自动无损编译大字粗线版至 `*_ppt` 目录，不污染源 JSON 与论文 600 DPI 图）**：
  ```powershell
  pwsh -NoProfile -File $local plot-and-embed .\01_configs\fig1a.json .\01_configs\fig1b.json --mode release --target ppt --pptx .\03_release\slides.pptx --slide-mode grid_1x2 --deck-title "Results Overview" --auto-heal 0
  ```
- **D. 3D 晶体结构（`POSCAR`/`.vasp`/`.cif`）+ 可编辑 Origin OLE 混合主图**：
  ```powershell
  pwsh -NoProfile -File $local build-hybrid --inputs .\00_raw\POSCAR --manifest .\01_configs\run_manifest.json --slide-mode hero_left_1x2 --pptx .\03_release\Fig1_Hybrid.pptx
  ```

### 第 5 步：诚实交付与视觉核验门禁（Mandatory Delivery Gate）
1. **硬指标全绿才准报交付**：确认返回 JSON 的 `status == "ok"`、`process_leak_audit.ok == true`（零 `-Embedding` 孤儿进程残留，且绝不触碰用户的 `/dde` 桌面 Origin 与 WPS），且目标 `.opju` / `.pdf` / `.png` / `.pptx` 文件存在且非空。
2. **必须核验渲染预览**：
   - 具备看图工具时，**必须实际打开查看** `02_build/.../_qa_previews/*_preview.jpg`、组合大图 `Fig1_Composite.png` 或 `Slide1_Preview.png`，检查图例遮挡、标注压线、边缘裁切与双轴配色。
   - 纯文本会话无看图工具时，必须读取返回 JSON 中的 `visual_report.spatial_digest` 与 `post_audit` 结果，并在回复中诚实注明“已通过空间/PDF 量化门禁，未执行像素目视审阅”。
3. **错误码自愈**：若遇 `Exit 10`（校验拦截）或视觉碰撞报错，**严禁原样盲目重试**；按 [references/annotations_and_troubleshooting.md](references/annotations_and_troubleshooting.md) 第 3 节应用 `config_patch_hint` 或 `validate --fix` 修正后重跑。

---

## 3. 工程回归自检（修改本技能代码或样式后必跑）
```powershell
pwsh -NoProfile -File $local self-test --quick   # 1 秒纯静态编译、Schema、主题路由、锁色与数据适配器自检
pwsh -NoProfile -File $local self-test --live    # ~35 秒实机 Origin 2025b 双图 + 原生标注 + 180mm 拼版 + 进程零泄漏全链路验收
```
