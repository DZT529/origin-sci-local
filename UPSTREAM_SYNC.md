# OriginSci 上游同步与本地解耦说明

## 1. 目录职责
- **上游底座（已于 2026-12-30 升级至纯正官方 `v9.7.3`，commit `3bc767df`）**：
  `$env:USERPROFILE\.config\magpie\library\skills\origin-sci-pipeline`（通过 Magpie Copy 镜像至 `.claude`、`.codex` 与 `.gemini\config`）
  - 本地 Git 分支与回滚标签：
    - `upstream` / `v9.7.3-upstream`：当前官方 v9.7.3 洁净快照（含单遍 `auto_heal` 快路径、会话级 `OriginUffHygieneGuard` 防污染卫士、免 EMF 失真 `compose_figure` / `export-compose` / `sync-layout`、`1e-6 ~ 1e-10` 微纳双 Y 轴全精度零线对齐）
    - `local-patch`：快进对齐 `v9.7.3-upstream`（零上游源码改动，所有本地钩子由 `origin-sci-local/scripts/worker_bootstrap.py` 动态注入）
    - `v9.6.0-upstream`、`v9.4-local-snapshot-20261224` & `v9.4-local-patch-backup-20261225`：历史一键回滚标签
- **本地外挂扩展**（上游更新完全不覆盖）：
  `$env:USERPROFILE\.config\magpie\library\skills\origin-sci-local`（通过 Directory Junction 软链至 `$env:USERPROFILE\.claude\skills\origin-sci-local`）
  - 仅保留上游未提供的业务与审美能力：4 套半导体顶刊样式架构（`semi_ref1_ieee_compact`、`semi_ref2_nature_elec`、`semi_iedm_vlsi_bench`、`semi_apl_jap_clean`）、纯白底与无框原生图例注入（`opju_polish.py`）、`worker_bootstrap.py`（已适配 v9.6.0 `_open_fresh_origin_handle`）、以及支持 **1×2 / 2×2 / 非对称 `hero_left_1x2` / `hero_top_2x1` 与图片+Origin OLE 混排** 的 `postprocess\embed_ppt.py`。
- **平行参考组件库**：
  `D:\ref_repos\scientific-ppt-illustration`（VESTA 批量构型/单原子着色、DFT-NEB 轨迹投影、PPT 出版级拼版与 `audit_pptx.py` 验收）

## 2. 一键回滚到 v9.4（如需）
```powershell
$up = Join-Path $env:USERPROFILE '.config\magpie\library\skills\origin-sci-pipeline'
git -C $up checkout local-patch
git -C $up reset --hard v9.4-local-patch-backup-20261225
robocopy $up "$env:USERPROFILE\.claude\skills\origin-sci-pipeline" /MIR /XD .git
```

## 3. 以后上游发 v9.5 / 新 MCP 版时的平滑升级步骤
```powershell
$up = Join-Path $env:USERPROFILE '.config\magpie\library\skills\origin-sci-pipeline'
git -C $up checkout upstream
# 将作者新版文件覆盖进 $up（不要删除 .git），然后提交到 upstream：
git -C $up add -A
git -C $up commit -m "chore: upgrade upstream OriginSci to v9.x"

# 将本地最小补丁变基到新版；若新版已内置 run-batch/watchdog，直接跳过对应改动
git -C $up checkout local-patch
git -C $up rebase upstream
```
外挂目录 `origin-sci-local` 无需任何变动，升级后直接跑一遍 `invoke_local.ps1 doctor` 即可验收。
