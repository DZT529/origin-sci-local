#!/usr/bin/env python3
"""Lean 6-tool local stdio MCP server for OriginSci (zero external MCP SDK dependency).

Enhancements:
- Persistent Origin `mcp-worker` daemon (`run_pipeline.py mcp-worker`) retains ONE warm Origin COM
  session across consecutive tool calls (lazy-started, auto-recovered on crash/timeout, graceful
  shutdown on EOF, with -Embedding PID leak cleanup).
- Keeps tool count strictly at 6 coarse-grained tools to save context tokens and stay well under
  local MCP proxy limits:
    1. origin_doctor
    2. origin_inspect
    3. origin_validate (supports fix=true auto-repair)
    4. origin_run_batch (warm worker + auto post-export PDF/OPJU audit + optional embed_pptx)
    5. origin_audit_pdf
    6. origin_embed_ppt
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("PYTHONNOUSERSITE", "1")
LOCAL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = LOCAL_ROOT / "scripts"
INVOKE_LOCAL_PS1 = SCRIPTS_DIR / "invoke_local.ps1"
GUARD_PY = SCRIPTS_DIR / "local_guard.py"
BOOTSTRAP_PY = SCRIPTS_DIR / "worker_bootstrap.py"
EMBED_PPT_PY = LOCAL_ROOT / "postprocess" / "embed_ppt.py"
sys.path.insert(0, str(SCRIPTS_DIR))
import local_guard  # noqa: E402

DEFAULT_PY = local_guard.resolve_python_exe()


class PersistentOriginWorker:
    """Manages a single lazy-started isolated `worker_bootstrap.py` subprocess to reuse one warm Origin COM session."""

    def __init__(self, idle_s: int = 180, recycle_every: int = 4) -> None:
        self.idle_s = idle_s
        self.recycle_every = max(0, int(recycle_every))
        self._proc: Optional[subprocess.Popen[str]] = None
        self._req_id = 0
        self._calls_since_recycle = 0
        self._lock = threading.Lock()
        self._before_pids: set[int] = set()
        self._temp_dir: Optional[Path] = None
        self._pid_file: Optional[Path] = None
        self._polish_file: Optional[Path] = None
        atexit.register(self.shutdown)

    def _start(self) -> None:
        self._before_pids = set(local_guard.list_embedding_origin_pids())
        if self._temp_dir is None or not self._temp_dir.exists():
            self._temp_dir = Path(tempfile.mkdtemp(prefix="sciorigin_mcp_slot_"))
            self._pid_file = self._temp_dir / "origin_owner.pid"
            self._polish_file = self._temp_dir / "polish_summary.json"
        env = dict(os.environ)
        env["SCIORIGIN_PYTHON"] = DEFAULT_PY
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["ORIGINSCI_MCP_CALL"] = "1"
        env["ORIGINSCI_MCP_WORKER_IDLE_S"] = str(self.idle_s)
        env["SCIORIGIN_COM_STARTUP_WATCHDOG"] = "1"
        env["SCIORIGIN_PARALLEL_SLOT"] = "mcp"
        env["SCIORIGIN_WORKER_PID_FILE"] = str(self._pid_file)
        env["SCIORIGIN_POLISH_REPORT_FILE"] = str(self._polish_file)
        env["TEMP"] = str(self._temp_dir)
        env["TMP"] = str(self._temp_dir)
        self._proc = subprocess.Popen(
            [DEFAULT_PY, "-B", str(BOOTSTRAP_PY)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def _owned_claim(self) -> Optional[Dict[str, Any]]:
        if self._pid_file is None:
            return None
        return local_guard.read_pid_claim(self._pid_file)

    def _owned_pids(self) -> set[int]:
        claim = self._owned_claim()
        return {int(claim["pid"])} if (claim and claim.get("pid")) else set()

    def is_active(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def _kill_and_clean(self) -> None:
        claim = self._owned_claim()
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.wait(timeout=5)
            except Exception:
                pass
            self._proc = None
        if claim and claim.get("pid"):
            local_guard.reap_claimed_pid(
                int(claim["pid"]),
                expected_create_time=claim.get("create_time"),
                grace_s=0.5,
            )
        current_emb = set(local_guard.list_embedding_origin_pids())
        orphan_emb = current_emb - self._before_pids
        if orphan_emb:
            local_guard.cleanup_new_embedding_pids(self._before_pids, owned_pids=orphan_emb)

    def call(self, args: List[str], timeout_s: int = 300) -> Dict[str, Any]:
        with self._lock:
            if self._proc is not None and self.recycle_every > 0 and self._calls_since_recycle >= self.recycle_every:
                try:
                    if self._proc.poll() is None and self._proc.stdin:
                        self._proc.stdin.write('{"op":"shutdown"}\n')
                        self._proc.stdin.flush()
                        self._proc.wait(timeout=8)
                except Exception:
                    pass
                self._kill_and_clean()
            if self._proc is None or self._proc.poll() is not None:
                self._start()
            assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
            self._req_id += 1
            req_id = self._req_id
            if self._polish_file is not None and self._polish_file.exists():
                try:
                    self._polish_file.unlink()
                except Exception:
                    pass
            line_out = json.dumps({"id": req_id, "args": args}, ensure_ascii=False) + "\n"

            result_holder: Dict[str, Any] = {}

            def _read_resp() -> None:
                try:
                    raw = self._proc.stdout.readline() if self._proc and self._proc.stdout else ""
                    result_holder["raw"] = raw
                except Exception as exc:
                    result_holder["err"] = str(exc)

            try:
                self._proc.stdin.write(line_out)
                self._proc.stdin.flush()
            except Exception:
                # Worker exited due to idle timeout; restart once cleanly
                self._kill_and_clean()
                self._start()
                assert self._proc is not None and self._proc.stdin is not None
                self._proc.stdin.write(line_out)
                self._proc.stdin.flush()

            t = threading.Thread(target=_read_resp, daemon=True)
            t.start()
            t.join(timeout=timeout_s)
            if t.is_alive():
                self._kill_and_clean()
                return {"exit_code": 124, "stdout": "", "stderr": f"Persistent Origin worker timed out after {timeout_s}s; leaked -Embedding PIDs cleaned."}

            raw = result_holder.get("raw", "").strip()
            if not raw:
                self._kill_and_clean()
                return {"exit_code": 2, "stdout": "", "stderr": result_holder.get("err") or "Persistent Origin worker closed unexpectedly."}

            polish_summary = None
            if self._polish_file is not None and self._polish_file.is_file():
                try:
                    polish_summary = json.loads(self._polish_file.read_text(encoding="utf-8"))
                except Exception:
                    polish_summary = None

            try:
                payload = json.loads(raw)
                out_obj = payload.get("result")
                if isinstance(out_obj, dict) and polish_summary is not None:
                    out_obj = dict(out_obj)
                    out_obj["polish_summary"] = polish_summary
                self._calls_since_recycle += 1
                return {
                    "exit_code": int(payload.get("cli_exit_code", 0)),
                    "stdout": json.dumps(out_obj, ensure_ascii=False, indent=2),
                    "stderr": "",
                }
            except Exception:
                return {"exit_code": 0, "stdout": raw, "stderr": ""}

    def shutdown(self) -> Dict[str, Any]:
        cleanup_res: Dict[str, Any] = {}
        with self._lock:
            claim = self._owned_claim()
            if self._proc is not None and self._proc.poll() is None:
                try:
                    if self._proc.stdin:
                        self._proc.stdin.write('{"op":"shutdown"}\n')
                        self._proc.stdin.flush()
                    self._proc.wait(timeout=8)
                except Exception:
                    self._kill_and_clean()
            self._proc = None
            if claim and claim.get("pid"):
                cleanup_res = local_guard.reap_claimed_pid(
                    int(claim["pid"]),
                    expected_create_time=claim.get("create_time"),
                    grace_s=1.5,
                )
            if self._temp_dir is not None:
                shutil.rmtree(self._temp_dir, ignore_errors=True)
                self._temp_dir = None
        return cleanup_res


WORKER = PersistentOriginWorker(idle_s=60, recycle_every=4)

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "origin_doctor",
        "description": "Check OriginPro COM registration, installed Origin versions (2025/2026), upstream v9.7.4 health, optional Origin User Files Folder (UFF) hygiene audit, Python environment, and interactive vs -Embedding Origin sessions without launching Origin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uff_audit": {"type": "boolean", "default": False, "description": "Run read-only Origin User Files Folder (UFF) hygiene audit (--uff-audit)."},
                "live": {"type": "boolean", "default": False, "description": "Run live Origin COM probe (--live)."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_inspect",
        "description": "Inspect a scientific data file (dirty CSV/Excel, VASP neb.dat, LAMMPS log.lammps/rdf.dat), Origin .opju/.otpu asset, OR pure natural-language plotting intent; semantically match across all 52 upstream Origin modes, 9 figures4papers archetypes, and 27 local templates; optionally auto-compile ready-to-run JSON config.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Optional path to CSV/Excel/OPJU file (omit for pure intent semantic matching or catalog listing)."},
                "list_catalog": {"type": "boolean", "default": False, "description": "Include the full unified 52-mode + 20-style + 9 figures4papers archetype catalog."},
                "suggest": {"type": "boolean", "default": True},
                "intent_hint": {"type": "string", "description": "Optional natural-language physics/plotting intent hint."},
                "compile_config_out": {"type": "string", "description": "Optional output .json path to auto-compile a guardrail-clean figure config via init-preset auto."},
                "target": {"type": "string", "enum": ["journal", "ppt"], "default": "journal"},
                "theme": {"type": "string", "description": "Optional publication theme override when compile_config_out is set."},
                "aspect": {"type": "string", "enum": ["standard", "wide_2x1", "dos_narrow", "square_1x1"], "default": "standard"},
                "color_lock": {"type": ["boolean", "string"], "default": False},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_validate",
        "description": "Run local journal/PPT preset, font-floor (>=8pt/7pt), and exact-case whitelist checks (with optional auto-fix) plus upstream OriginSci validate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_path": {"type": "string", "description": "Path to figure task_config.json."},
                "additional_configs": {"type": "array", "items": {"type": "string"}, "default": [], "description": "Optional extra config JSON paths for batch validation."},
                "target": {"type": "string", "enum": ["auto", "journal", "ppt"], "default": "journal"},
                "fix": {"type": "boolean", "default": False, "description": "Auto-fix case-whitelist, crop, and sub-floor fonts before validating."},
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_run_batch",
        "description": "Run one or more figure JSON configs with runtime journal/ppt target adaptation, --resume caching, post-export PDF/.opju audit, optional 180mm journal composition (compose_out), or PowerPoint OLE embedding (embed_pptx).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "configs": {"type": "array", "items": {"type": "string"}, "default": [], "description": "Compiled figure JSON config paths."},
                "data_files": {"type": "array", "items": {"type": "string"}, "default": [], "description": "Optional raw CSV/Excel/VASP/LAMMPS data files to auto-compile into native Origin configs before rendering."},
                "intent_hint": {"type": "string", "default": "", "description": "Optional natural-language intent hint when data_files are passed."},
                "journal": {"type": "string", "default": "nature", "description": "Target venue hint (e.g. nature, neurips, icml, prl, joule) when data_files are passed."},
                "color_lock": {"type": ["boolean", "string"], "default": False, "description": "Optional entity color-lock flag or JSON path when data_files are passed."},
                "merge_mode": {"type": "string", "enum": ["auto", "overlay", "multipanel"], "default": "auto", "description": "Multi-file fusion mode when >=2 data_files are passed."},
                "dry_run": {"type": "boolean", "default": False, "description": "Compile and validate without launching Origin."},
                "target": {"type": "string", "enum": ["auto", "journal", "ppt"], "default": "journal"},
                "auto_heal": {"type": "integer", "default": 0},
                "auto_audit": {"type": "boolean", "default": True},
                "resume": {"type": "boolean", "default": False, "description": "Skip configs whose config+data+engine SHA-256 already passed."},
                "compose_out": {"type": "string", "description": "Optional composite output path (.png/.pdf for raster_stitch, or .tif/.opju for native origin_layout)."},
                "compose_mode": {"type": "string", "enum": ["raster_stitch", "origin_layout"], "default": "raster_stitch", "description": "Composite engine: 'raster_stitch' (PIL/PyMuPDF PNG+PDF) or 'origin_layout' (upstream v9.7.4 native editable Origin LayoutPage compose_figure)."},
                "compose_layout": {"type": "string", "enum": ["auto", "1x2", "1x3", "2x2", "2x3", "3x2", "band_dos", "hero_left_1x2", "hero_top_1x2", "hero_top_1x3", "mosaic_2plus3"], "default": "1x2"},
                "compose_width_mm": {"type": "number", "default": 180.0},
                "tag_style": {"type": "string", "enum": ["nature", "science", "paren"], "default": "nature"},
                "embed_pptx": {"type": "string", "description": "Optional .pptx path to embed generated .opju graphs as editable OLE objects."},
                "slide_mode": {"type": "string", "enum": ["one_per_slide", "grid_1x2", "grid_1x3", "grid_2x2", "hero_left_1x2", "hero_top_2x1", "both"], "default": "one_per_slide"},
                "workers": {"type": "integer", "default": 1, "description": "Requested workers. The local Origin automation limit is one."},
                "timeout_s": {"type": "integer", "default": 300},
                "keep_alive": {"type": "boolean", "default": False, "description": "Keep background Origin COM worker warm after plotting (default false: exit immediately with 0 residual PIDs)."},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_audit_pdf",
        "description": "Post-export PDF audit via PyMuPDF: checks non-empty size, physical mm width/height, embedded fonts, and minimum rendered font size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "width_mm": {"type": "number"},
                "height_mm": {"type": "number"},
                "min_font_pt": {"type": "number", "default": 7.0},
            },
            "required": ["pdf_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_embed_ppt",
        "description": "Embed Origin .opju graph pages into a PowerPoint .pptx as editable OLE (Origin95.Graph) objects using temp readOnlyCopy and modal suppression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "opju_path": {"type": "string"},
                "pptx_path": {"type": "string"},
                "graphs": {"type": "array", "items": {"type": "string"}, "default": []},
                "slide_mode": {"type": "string", "enum": ["one_per_slide", "grid_1x2", "grid_1x3", "grid_2x2", "hero_left_1x2", "hero_top_2x1", "both"], "default": "one_per_slide"},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["opju_path", "pptx_path"],
            "additionalProperties": False,
        },
    },
]


def _run_cmd(cmd: List[str], timeout_s: int = 180) -> Dict[str, Any]:
    env = dict(os.environ)
    env["SCIORIGIN_PYTHON"] = DEFAULT_PY
    env["PYTHONUTF8"] = "1"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, env=env)
        return {"exit_code": proc.returncode, "stdout": (proc.stdout or "").strip(), "stderr": (proc.stderr or "").strip()}
    except subprocess.TimeoutExpired:
        return {"exit_code": 124, "stdout": "", "stderr": f"Timed out after {timeout_s}s"}


def _embed_run_projects(items: List[Dict[str, Any]], args: Dict[str, Any]) -> Dict[str, Any]:
    opjus = [item.get("opju") for item in items]
    if not opjus or any(not path or not Path(path).is_file() for path in opjus):
        return {"exit_code": 2, "stdout": json.dumps({"error_code": "MISSING_RUN_OPJU", "error": "The current run did not produce all required OPJU files."}), "stderr": ""}
    return _run_cmd([
        DEFAULT_PY, "-B", str(EMBED_PPT_PY), "--opju", *opjus,
        "--pptx", str(args["embed_pptx"]), "--slide-mode", str(args.get("slide_mode", "one_per_slide")),
    ], timeout_s=30 + 40 * len(opjus))


def _dispatch_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "origin_doctor":
        doc_cmd = ["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), "doctor"]
        if args.get("uff_audit"):
            doc_cmd.append("--uff-audit")
        if args.get("live"):
            doc_cmd.append("--live")
        return _run_cmd(doc_cmd, timeout_s=90 if args.get("live") else 60)

    if name == "origin_inspect":
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            import physics_intent  # type: ignore
            import semantic_catalog  # type: ignore
            intent_only = physics_intent.analyze_physics_intent(None, intent_hint=str(args.get("intent_hint") or ""))
            payload_q: Dict[str, Any] = {"status": "ok", "mode": "semantic_query", "intent_analysis": intent_only}
            if args.get("list_catalog"):
                payload_q["unified_catalog"] = semantic_catalog.load_unified_catalog()
            return {"exit_code": 0, "stdout": json.dumps(payload_q, ensure_ascii=False, indent=2), "stderr": ""}
        p = Path(raw_path)
        if not p.exists():
            return {"exit_code": 10, "stdout": json.dumps({"status": "error", "error_code": "FILE_NOT_FOUND", "path": str(p)}, ensure_ascii=False, indent=2), "stderr": ""}
        is_origin_asset = p.suffix.lower() in (".opju", ".opj", ".otpu", ".otp", ".oth")
        ing: Optional[Dict[str, Any]] = None
        intent_plan: Optional[Dict[str, Any]] = None
        compiled_auto: Optional[Dict[str, Any]] = None
        intent_hint = str(args.get("intent_hint") or "").strip()
        compile_out_raw = str(args.get("compile_config_out") or "").strip()
        if compile_out_raw and p.is_file() and not is_origin_asset:
            compiled_auto = local_guard.init_preset(
                "auto",
                Path(compile_out_raw),
                target=str(args.get("target") or "journal"),
                theme_name=str(args.get("theme") or "").strip() or None,
                data_path=p,
                aspect=str(args.get("aspect") or "standard"),
                color_lock=args.get("color_lock", False),
                intent_hint=intent_hint,
            )
        if p.is_file() and not is_origin_asset:
            try:
                import data_adapter  # type: ignore
                import physics_intent  # type: ignore
                import style_advisor  # type: ignore
                ing = data_adapter.ingest_table(p)
                intent_plan = physics_intent.analyze_physics_intent(
                    ing["headers"],
                    rows=ing.get("rows") or [],
                    intent_hint=intent_hint,
                )
                intent_plan["source"] = ing.get("source") or str(p)
                intent_plan["format"] = ing.get("format") or intent_plan.get("format")
                if ing.get("format") in ("vasp_neb", "lammps_log", "lammps_rdf"):
                    dt = "truth_models" if ing["format"] in ("vasp_neb", "lammps_rdf") else "sequential"
                    rec = style_advisor.recommend_style(data_type=dt, n_series=max(2, int(ing.get("n_cols", 2)) - 1))
                    auto_m = data_adapter.compute_auto_table_metrics(ing["headers"], ing.get("rows") or [])
                    out_ing = {
                        "status": "ok",
                        "inspector": "data_adapter_scientific",
                        "source": ing["source"],
                        "format": ing["format"],
                        "n_rows": ing["n_rows"],
                        "n_cols": ing["n_cols"],
                        "headers": ing["headers"],
                        "sample_rows": (ing.get("rows") or [])[:5],
                        "metrics": auto_m or None,
                        "style_recommendation": rec,
                        "physics_intent_plan": intent_plan,
                    }
                    if compiled_auto is not None:
                        out_ing["compiled_config"] = compiled_auto
                    return {"exit_code": 0 if (compiled_auto is None or compiled_auto.get("status") == "ok") else 10, "stdout": json.dumps(out_ing, ensure_ascii=False, indent=2), "stderr": ""}
            except Exception:
                ing = None
                intent_plan = None
        cmd = ["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), "inspect", str(args["path"])]
        if args.get("suggest", True):
            cmd.append("--suggest")
        up_res = _run_cmd(cmd, timeout_s=90)
        if up_res["exit_code"] == 0 and (intent_plan is not None or compiled_auto is not None) and up_res.get("stdout"):
            try:
                up_obj = json.loads(up_res["stdout"])
                if isinstance(up_obj, dict):
                    if intent_plan is not None:
                        up_obj["physics_intent_plan"] = intent_plan
                    if compiled_auto is not None:
                        up_obj["compiled_config"] = compiled_auto
                        if compiled_auto.get("status") != "ok":
                            up_res["exit_code"] = 10
                    up_res["stdout"] = json.dumps(up_obj, ensure_ascii=False, indent=2)
            except Exception:
                pass
        if up_res["exit_code"] != 0 and ing is not None and ing.get("n_rows", 0) > 0:
            import data_adapter  # type: ignore
            import style_advisor  # type: ignore
            rec = style_advisor.recommend_style(n_series=max(2, int(ing.get("n_cols", 2)) - 1))
            auto_m = data_adapter.compute_auto_table_metrics(ing["headers"], ing.get("rows") or [])
            fallback_ing = {
                "status": "ok",
                "inspector": "data_adapter_fallback",
                "source": ing["source"],
                "format": ing["format"],
                "n_rows": ing["n_rows"],
                "n_cols": ing["n_cols"],
                "headers": ing["headers"],
                "sample_rows": (ing.get("rows") or [])[:5],
                "metrics": auto_m or None,
                "style_recommendation": rec,
                "physics_intent_plan": intent_plan,
            }
            return {"exit_code": 0, "stdout": json.dumps(fallback_ing, ensure_ascii=False, indent=2), "stderr": ""}
        return up_res

    if name == "origin_validate":
        extra_cfgs = [str(c) for c in (args.get("additional_configs") or []) if str(c).strip()]
        cmd = [
            "pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1),
            "validate", str(args["config_path"]), *extra_cfgs, "--target", str(args.get("target", "journal")),
        ]
        if args.get("fix"):
            cmd.append("--fix")
        return _run_cmd(cmd, timeout_s=90)

    if name == "origin_run_batch":
        cfgs = [Path(str(c)) for c in (args.get("configs") or [])]
        raw_dfs = [Path(str(d)) for d in (args.get("data_files") or [])]
        eff_tgt_auto = "ppt" if str(args.get("target", "journal")) == "ppt" else "journal"
        for df_p in raw_dfs:
            if not df_p.is_file():
                return {"exit_code": 10, "stdout": json.dumps({"status": "error", "error_code": "FILE_NOT_FOUND", "path": str(df_p)}, ensure_ascii=False, indent=2), "stderr": ""}
            out_d_df = df_p.resolve().parent / f"out_{df_p.stem}"
            out_d_df.mkdir(parents=True, exist_ok=True)
            auto_cfg_p = out_d_df / f"{df_p.stem}_auto.json"
            local_guard.init_preset(
                "auto",
                auto_cfg_p,
                target=eff_tgt_auto,
                output_dir=str(out_d_df),
                data_path=df_p.resolve(),
                color_lock=args.get("color_lock", False),
                intent_hint=str(args.get("intent_hint") or ""),
                journal=str(args.get("journal") or "nature"),
            )
            cfgs.append(auto_cfg_p)
        if not cfgs:
            return {"exit_code": 10, "stdout": json.dumps({"status": "error", "error_code": "NO_INPUTS", "message": "Provide at least one path in 'configs' or 'data_files'."}, ensure_ascii=False, indent=2), "stderr": ""}
        if bool(args.get("dry_run", False)):
            vals = [local_guard.validate_config(c, target=eff_tgt_auto, fix=True) for c in cfgs]
            ok_all = all(v.get("status") == "ok" for v in vals)
            return {
                "exit_code": 0 if ok_all else 10,
                "stdout": json.dumps({"status": "ok" if ok_all else "error", "execution_stage": "dry_run_validated", "configs": [str(c) for c in cfgs], "validations": vals}, ensure_ascii=False, indent=2),
                "stderr": "",
            }
        target = str(args.get("target", "journal"))
        workers = int(args.get("workers", 1))
        compose_out = str(args.get("compose_out") or "").strip()
        compose_mode = str(args.get("compose_mode") or "raster_stitch").strip().lower()
        embed_pptx = str(args.get("embed_pptx") or "").strip()
        if compose_out and compose_mode == "origin_layout":
            if WORKER.is_active():
                WORKER.shutdown()
            run_sub = [
                "run-parallel", *[str(c) for c in cfgs],
                "--target", target,
                "--auto-heal", str(int(args.get("auto_heal", 0))),
                "--timeout-s", str(int(args.get("timeout_s", 120))),
                "--quiet",
            ]
            if args.get("resume"):
                run_sub.append("--resume")
            if not args.get("auto_audit", True):
                run_sub.append("--no-post-audit")
            panel_res = _run_cmd(["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), *run_sub], timeout_s=max(240, int(args.get("timeout_s", 120)) * max(2, len(cfgs))))
            if panel_res["exit_code"] != 0:
                return panel_res
            batch_obj = json.loads(panel_res["stdout"])
            panel_opjus = [str((it.get("result") or {}).get("opju") or "") for it in (batch_obj.get("items") or [])]
            if not panel_opjus or any(not op_p or not Path(op_p).is_file() for op_p in panel_opjus):
                return {"exit_code": 2, "stdout": json.dumps({"status": "error", "error_code": "MISSING_PANEL_OPJU", "batch_run": batch_obj}, ensure_ascii=False, indent=2), "stderr": ""}
            lay_tok = str(args.get("compose_layout", "1x2")).strip().lower()
            grid_map = {"1x2": (1, 2), "1x3": (1, 3), "2x2": (2, 2), "2x3": (2, 3), "3x2": (3, 2)}
            nr_c, nc_c = grid_map.get(lay_tok, (1, max(1, len(panel_opjus))))
            if nr_c * nc_c < len(panel_opjus):
                nr_c = int((len(panel_opjus) + nc_c - 1) // nc_c)
            w_mm_c = float(args.get("compose_width_mm", 180.0))
            h_mm_c = max(65.0, min(320.0, round(w_mm_c * (0.44 * nr_c / max(1.0, float(nc_c) / 2.0)), 2)))
            t_style_map = {"nature": ("lower", True, "Arial"), "science": ("upper", True, "Arial"), "paren": ("paren_lower", True, "Arial")}
            pt_st, pt_bd, pt_fn = t_style_map.get(str(args.get("tag_style", "nature")).lower(), ("lower", True, "Arial"))
            out_p_c = Path(compose_out).resolve()
            out_p_c.parent.mkdir(parents=True, exist_ok=True)
            comp_cfg = {
                "mode": "compose_figure",
                "title": out_p_c.stem,
                "layout_name": "ComposeFig",
                "output_dir": str(out_p_c.parent),
                "canvas": {"width_mm": w_mm_c, "height_mm": h_mm_c, "margin_mm": 2.5, "gap_mm": 3.0},
                "layout": {"type": "grid", "rows": nr_c, "cols": nc_c},
                "panel_tags": {"enabled": True, "auto": True, "style": pt_st, "font": pt_fn, "bold": pt_bd, "size_pt": 9.5, "color": "#000000", "anchor": "slot_top_left", "offset_mm": [0.8, 0.4]},
                "panels": [
                    {"panel_id": f"panel_{idx_p + 1}", "kind": "opju_graph", "source_opju": op_p, "graph_index": 0, "row": idx_p // nc_c, "col": idx_p % nc_c}
                    for idx_p, op_p in enumerate(panel_opjus)
                ],
                "export": {"formats": ["tif"], "dpi": 600 if target == "journal" else 300, "compression": "lzw", "crop": "page", "build_opju": True},
                "verify_reopen": True,
            }
            tmp_comp_dir = Path(tempfile.mkdtemp(prefix="sciorigin_mcp_comp_"))
            try:
                comp_cfg_p = tmp_comp_dir / "compose_layout_cfg.json"
                comp_cfg_p.write_text(json.dumps(comp_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                comp_res = _run_cmd(["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), "run", str(comp_cfg_p), "--target", target, "--quiet"], timeout_s=max(180, int(args.get("timeout_s", 120))))
                if comp_res["exit_code"] != 0:
                    return comp_res
                merged_ol = {"status": "ok", "workflow": "origin_layout_compose", "compose_result": json.loads(comp_res["stdout"]), "batch_run": batch_obj}
                return {"exit_code": 0, "stdout": json.dumps(merged_ol, ensure_ascii=False, indent=2), "stderr": ""}
            finally:
                shutil.rmtree(tmp_comp_dir, ignore_errors=True)
        use_cli_workflow = bool(compose_out or embed_pptx or args.get("resume") or (not args.get("keep_alive", False) and not WORKER.is_active()))
        if use_cli_workflow:
            if WORKER.is_active():
                WORKER.shutdown()
            if compose_out:
                sub = ["plot-and-compose", *[str(c) for c in cfgs], "--out", compose_out, "--layout", str(args.get("compose_layout", "1x2")), "--width-mm", str(args.get("compose_width_mm", 180.0)), "--tag-style", str(args.get("tag_style", "nature"))]
            elif embed_pptx:
                sub = ["plot-and-embed", *[str(c) for c in cfgs], "--pptx", embed_pptx, "--slide-mode", str(args.get("slide_mode", "one_per_slide"))]
            else:
                sub = ["run-parallel", *[str(c) for c in cfgs]]
            sub += ["--target", target, "--auto-heal", str(int(args.get("auto_heal", 0))), "--timeout-s", str(int(args.get("timeout_s", 120))), "--quiet"]
            if args.get("resume"):
                sub.append("--resume")
            if not args.get("auto_audit", True):
                sub.append("--no-post-audit")
            return _run_cmd(["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), *sub], timeout_s=max(240, int(args.get("timeout_s", 120)) * max(2, len(cfgs))))
        if workers > 1 and len(cfgs) > 1:
            if WORKER.is_active():
                WORKER.shutdown()
            parallel_py = SCRIPTS_DIR / "parallel_runner.py"
            cmd = [
                DEFAULT_PY, "-B", str(parallel_py),
                *[str(c) for c in cfgs],
                "--workers", str(min(workers, 4)),
                "--target", target,
                "--auto-heal", str(int(args.get("auto_heal", 0))),
                "--timeout-s", str(int(args.get("timeout_s", 120))),
            ]
            if not args.get("auto_audit", True):
                cmd.append("--no-post-audit")
            p_res = _run_cmd(cmd, timeout_s=max(180, int(args.get("timeout_s", 120)) * 2))
            if p_res["exit_code"] != 0:
                return p_res
            combined_p: Dict[str, Any] = {"parallel_run": p_res["stdout"]}
            embed = {"exit_code": 0}
            if args.get("embed_pptx"):
                parsed = json.loads(p_res["stdout"])
                embed = _embed_run_projects([item["result"] for item in parsed["items"]], args)
                combined_p["embed_ppt"] = embed
            return {"exit_code": embed["exit_code"], "stdout": json.dumps(combined_p, ensure_ascii=False, indent=2), "stderr": ""}
        # 1. Compile seamless runtime target adaptation (journal <-> ppt) & pre-flight local guard
        adapt_dir = Path(tempfile.mkdtemp(prefix="sciorigin_mcp_adapt_"))
        exec_cfgs: List[Path] = []
        orig_by_exec: Dict[str, Path] = {}
        try:
            for idx_c, cp in enumerate(cfgs):
                if not cp.is_file():
                    return {"exit_code": 10, "stdout": json.dumps({"status": "error", "error_code": "CONFIG_NOT_FOUND", "path": str(cp)}, ensure_ascii=False, indent=2), "stderr": ""}
                eff_cp = cp.resolve()
                if target in ("journal", "ppt"):
                    try:
                        raw_cfg = json.loads(eff_cp.read_text(encoding="utf-8"))
                        adapted_cfg, changed = local_guard.adapt_config_for_target(raw_cfg, target, source_config_path=eff_cp)
                        if changed:
                            eff_cp = (adapt_dir / f"{idx_c:02d}_{target}_{cp.name}").resolve()
                            eff_cp.write_text(json.dumps(adapted_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    except Exception:
                        eff_cp = cp.resolve()
                g_res = local_guard.validate_config(eff_cp, target=target)
                if g_res["status"] != "ok":
                    g_res["config"] = str(cp)
                    return {"exit_code": 10, "stdout": json.dumps(g_res, ensure_ascii=False, indent=2), "stderr": ""}
                exec_cfgs.append(eff_cp)
                orig_by_exec[str(eff_cp)] = cp

            # 2. Execute through warm isolated Origin worker
            cli_args = (["run", str(exec_cfgs[0])] if len(exec_cfgs) == 1 else ["run-batch", *[str(c) for c in exec_cfgs]]) + [
                "--auto-heal", str(int(args.get("auto_heal", 0))),
            ]
            keep_alive = bool(args.get("keep_alive", False)) and not args.get("embed_pptx")
            cleanup_info: Dict[str, Any] = {}
            try:
                run_res = WORKER.call(cli_args, timeout_s=int(args.get("timeout_s", 300)))
            finally:
                if not keep_alive:
                    cleanup_info = WORKER.shutdown()
            if run_res["exit_code"] != 0:
                return run_res

            combined: Dict[str, Any] = {"run": run_res["stdout"]}
            if cleanup_info:
                combined["origin_cleanup"] = cleanup_info
            # 3. Optional automatic post-export PDF/.opju audit
            if args.get("auto_audit", True):
                audit = local_guard.post_audit_configs(exec_cfgs)
                for item in (audit.get("items") or []):
                    mapped = orig_by_exec.get(str(Path(item["config"]).resolve()))
                    if mapped is not None:
                        item["config"] = str(mapped)
                combined["post_audit"] = audit
                if audit["status"] != "ok":
                    return {"exit_code": 2, "stdout": json.dumps(combined, ensure_ascii=False, indent=2), "stderr": ""}
        finally:
            shutil.rmtree(adapt_dir, ignore_errors=True)

        # 4. Optional one-shot PPT OLE embed
        embed = {"exit_code": 0}
        if args.get("embed_pptx"):
            parsed = json.loads(run_res["stdout"])
            embed = _embed_run_projects(parsed["items"] if len(cfgs) > 1 else [parsed], args)
            combined["embed_ppt"] = embed

        return {"exit_code": embed["exit_code"], "stdout": json.dumps(combined, ensure_ascii=False, indent=2), "stderr": ""}

    if name == "origin_audit_pdf":
        cmd = [DEFAULT_PY, "-B", str(GUARD_PY), "audit-pdf", str(args["pdf_path"])]
        if args.get("width_mm") is not None:
            cmd += ["--width-mm", str(args["width_mm"])]
        if args.get("height_mm") is not None:
            cmd += ["--height-mm", str(args["height_mm"])]
        if args.get("min_font_pt") is not None:
            cmd += ["--min-font-pt", str(args["min_font_pt"])]
        return _run_cmd(cmd, timeout_s=60)

    if name == "origin_embed_ppt":
        if WORKER.is_active():
            WORKER.shutdown()
        cmd = [
            DEFAULT_PY, "-B", str(EMBED_PPT_PY),
            "--opju", str(args["opju_path"]),
            "--pptx", str(args["pptx_path"]),
            "--slide-mode", str(args.get("slide_mode", "one_per_slide")),
        ]
        if args.get("graphs"):
            cmd += ["--graphs", *[str(g) for g in args["graphs"]]]
        if args.get("dry_run"):
            cmd.append("--dry-run")
        return _run_cmd(cmd, timeout_s=180)

    return {"exit_code": 2, "stdout": "", "stderr": f"Unknown tool: {name}"}


def _write_msg(payload: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                continue
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params") or {}

            if method == "initialize":
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "origin-sci-local", "version": local_guard.SKILL_VERSION},
                    },
                })
            elif method == "notifications/initialized":
                continue
            elif method == "tools/list":
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            elif method == "tools/call":
                t_name = str(params.get("name") or "")
                t_args = params.get("arguments") or {}
                res = _dispatch_tool(t_name, t_args)
                text = res["stdout"] or res["stderr"] or json.dumps(res, ensure_ascii=False)
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "isError": res["exit_code"] != 0,
                    },
                })
            elif req_id is not None:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
    finally:
        WORKER.shutdown()


if __name__ == "__main__":
    main()
