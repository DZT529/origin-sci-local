# OriginSci Local MCP（v1.1 精简 6 工具 + 常驻热会话版）

纯 Python 标准库 JSON-RPC 2.0 stdio MCP 服务，直接跑在 `D:\conda-envs\hfo2-plot\python.exe` 下，无需安装额外 MCP SDK。

## 核心增强
- **复用常驻热 Origin 会话**：`origin_run_batch` 底层懒启动并复用上游 `run_pipeline.py mcp-worker`，连续画图共享同一个 Origin COM 会话（空闲 60 秒或服务端退出时自动优雅关闭；超时/崩溃仅回收本 worker 明确认领的 `-Embedding` PID，不误杀桌面手动 Origin 或其他任务）。
- 出图、MCP 和 PPT OLE 提取共享同一个自动化槽位。MCP 默认用完退出。`keep_alive` 会继续占用槽位直至空闲退出，带 `embed_pptx` 的请求会先释放出图实例。
- **只暴露 6 个高层工具**（省 Token、不撑爆本地 MCP 代理 100 工具上限）：
  1. `origin_doctor` — 环境与桌面/自动化 Origin 进程体检（不启动 Origin）
  2. `origin_inspect` — 检查数据表或 `.opju` 资产并给出配置建议
  3. `origin_validate` — 本地预设/字号/大小写校验（支持 `fix: true` 一键自动修复）+ 上游 `validate`
  4. `origin_run_batch` — 常驻热会话单/多图出图，默认附带出图后 `.opju`/PDF 体检（`auto_audit: true`），并支持传 `embed_pptx` 一步嵌入 PPT
  5. `origin_audit_pdf` — PyMuPDF 成品 PDF 体检（物理栏宽 mm、嵌入字体、全图最小渲染字号）
  6. `origin_embed_ppt` — 将 `.opju` 图页以只读副本 + 弹窗抑制模式嵌入 PowerPoint（`Origin95.Graph` OLE）

## 接入配置（Claude Code / Codex / local-mcp-go）
```json
{
  "mcpServers": {
    "origin-sci-local": {
      "command": "D:\\conda-envs\\hfo2-plot\\python.exe",
      "args": [
        "-u",
        "C:\\Users\\PC\\.claude\\skills\\origin-sci-local\\mcp\\server.py"
      ],
      "env": {
        "SCIORIGIN_PYTHON": "D:\\conda-envs\\hfo2-plot\\python.exe"
      }
    }
  }
}
```
