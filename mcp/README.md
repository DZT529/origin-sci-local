# OriginSci Local MCP（v1.11.0 精简 6 工具 + 物理意图自动编译 + 原生 LayoutPage 拼版 + 常驻热会话）

纯 Python 标准库 JSON-RPC 2.0 `stdio` MCP 服务，直接运行在 `hfo2-plot` Python 环境下（构建于上游 `origin-sci-pipeline v9.7.4`），零外部 MCP SDK 依赖。

## 核心设计
- **严格收敛在 6 个粗粒度工具**（节省上下文 Token，不挤占本地 MCP 代理工具槽位）：
  1. `origin_doctor` — 环境、双版本 Origin COM 绑定、上游 `v9.7.4` 版本、4 端 Junction 软链、进程状态及可选 `uff_audit: true`（Origin User Files 防污染只读体检，不弹窗）
  2. `origin_inspect` — 原生识别脏 CSV/Excel、VASP `neb.dat`、LAMMPS `log.lammps`/`rdf.dat` 及 `.opju/.otpu` 资产，输出 21 类物理/统计场景与 6 类列语义角色，并支持 `compile_config_out` 单次调用一键生成通过 10 条物理护栏与上游契约校验的绘图 JSON（含 `square_1x1` 等轴与跨图锁色）
  3. `origin_validate` — 本地 10 条确定性物理护栏 + 上游 `cmd_validate_config` 契约桥接、期刊/PPT 字号下限、专有名词大小写、`tight_in_page` 及 `compose_figure` 拼版校验（支持 `fix: true` 自动修复）
  4. `origin_run_batch` — 单/多图防卡死出图（支持 `target: "journal"|"ppt"` 运行时无损字号覆盖、`keep_alive: true` 常驻热会话复用、`resume: true` 三哈希增量续跑、`compose_out` + `compose_mode: "raster_stitch"|"origin_layout"` 一步生成 180mm 矢量/栅格拼版或原生可编辑 Origin `LayoutPage` 拼版、`embed_pptx` 一步生成可双击编辑 OLE 汇报片）
  5. `origin_audit_pdf` — PyMuPDF 成品矢量 PDF 体检（物理栏宽 mm、嵌入字体、多字母物理上下标豁免与最小字号门禁）
  6. `origin_embed_ppt` — 将 `.opju` 图页以只读副本 + 剪贴板全局互斥锁嵌入 16:9 PowerPoint（支持 `one_per_slide` / `grid_1x2` / `grid_1x3` / `grid_2x2` / `hero_left_1x2` / `hero_top_2x1`）
- **五层进程安全**：与 CLI 共享 `Global\SciOriginLocalAutomation` 排队互斥锁（默认等待 20s），每 4 次任务自动回收热会话，双因子 `(PID, create_time)` 精确清理 `-Embedding` 进程，绝不触碰用户桌面 `/dde` Origin 与 WPS。

## 接入配置示例（Claude Code / Codex / LocalMCP）
```json
{
  "mcpServers": {
    "origin-sci-local": {
      "command": "D:\\conda-envs\\hfo2-plot\\python.exe",
      "args": [
        "-u",
        "<USERPROFILE>\\.claude\\skills\\origin-sci-local\\mcp\\server.py"
      ],
      "env": {
        "SCIORIGIN_PYTHON": "D:\\conda-envs\\hfo2-plot\\python.exe"
      }
    }
  }
}
```
