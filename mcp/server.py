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
        "description": "Check OriginPro COM registration, installed Origin versions (2025/2026) with switch-origin guidance, Python environment, and interactive vs -Embedding Origin sessions without launching Origin.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "origin_inspect",
        "description": "Inspect a CSV/Excel data table or Origin .opju/.otpu asset and suggest chart configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to CSV/Excel/OPJU file."},
                "suggest": {"type": "boolean", "default": True},
            },
            "required": ["path"],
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
                "target": {"type": "string", "enum": ["auto", "journal", "ppt"], "default": "journal"},
                "fix": {"type": "boolean", "default": False, "description": "Auto-fix case-whitelist, crop, and sub-floor fonts before validating."},
            },
            "required": ["config_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "origin_run_batch",
        "description": "Run one or more figure JSON configs in a persistent warm Origin COM session, with pre-validation, automatic post-export PDF/.opju audit, and optional PowerPoint OLE embedding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "configs": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "target": {"type": "string", "enum": ["auto", "journal", "ppt"], "default": "journal"},
                "auto_heal": {"type": "integer", "default": 0},
                "auto_audit": {"type": "boolean", "default": True},
                "embed_pptx": {"type": "string", "description": "Optional .pptx path to embed generated .opju graphs as editable OLE objects."},
                "slide_mode": {"type": "string", "enum": ["one_per_slide", "grid_1x2", "grid_2x2", "hero_left_1x2", "hero_top_2x1", "both"], "default": "one_per_slide"},
                "workers": {"type": "integer", "default": 1, "description": "Requested workers. The local Origin automation limit is one."},
                "timeout_s": {"type": "integer", "default": 300},
                "keep_alive": {"type": "boolean", "default": False, "description": "Keep background Origin COM worker warm after plotting (default false: exit immediately with 0 residual PIDs)."},
            },
            "required": ["configs"],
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
                "slide_mode": {"type": "string", "enum": ["one_per_slide", "grid_1x2", "grid_2x2", "hero_left_1x2", "hero_top_2x1", "both"], "default": "one_per_slide"},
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
        return _run_cmd(["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), "doctor"], timeout_s=60)

    if name == "origin_inspect":
        cmd = ["pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1), "inspect", str(args["path"])]
        if args.get("suggest", True):
            cmd.append("--suggest")
        return _run_cmd(cmd, timeout_s=90)

    if name == "origin_validate":
        cmd = [
            "pwsh", "-NoProfile", "-File", str(INVOKE_LOCAL_PS1),
            "validate", str(args["config_path"]), "--target", str(args.get("target", "journal")),
        ]
        if args.get("fix"):
            cmd.append("--fix")
        return _run_cmd(cmd, timeout_s=90)

    if name == "origin_run_batch":
        cfgs = [Path(str(c)) for c in args["configs"]]
        target = str(args.get("target", "journal"))
        workers = int(args.get("workers", 1))
        if workers > 1 and len(cfgs) > 1:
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
        # 1. Pre-flight local guard on all configs
        for cp in cfgs:
            g_res = local_guard.validate_config(cp, target=target)
            if g_res["status"] != "ok":
                return {"exit_code": 2, "stdout": json.dumps(g_res, ensure_ascii=False, indent=2), "stderr": ""}

        # 2. Execute through isolated Origin worker and immediately shut down Origin afterward unless keep_alive=true
        cli_args = (["run", str(cfgs[0])] if len(cfgs) == 1 else ["run-batch", *[str(c) for c in cfgs]]) + [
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
            audit = local_guard.post_audit_configs(cfgs)
            combined["post_audit"] = audit
            if audit["status"] != "ok":
                return {"exit_code": 2, "stdout": json.dumps(combined, ensure_ascii=False, indent=2), "stderr": ""}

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
                        "serverInfo": {"name": "origin-sci-local", "version": "1.2.0"},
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
