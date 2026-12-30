#!/usr/bin/env python3
"""OriginPro batch runner and worker supervisor for OriginSci.

Features:
- Reuses an isolated Origin64.exe (-Embedding) instance for the batch, bound under a Win32 Job Object
  (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE) so crashes or Ctrl+C never leave orphaned worker subtrees.
- Uses two-factor (PID, create_time) claim records written by worker_bootstrap.py (never touches user
  desktop Origin or unrelated workers).
- Enforces hard per-task timeouts with clean owned-PID reaping and end-of-run zero-leak auditing
  across Origin64.exe -Embedding, POWERPNT.exe, and wpp.exe.
- Supports --mode fast|regression|release and --resume incremental skipping based on
  (config_sha256, data_sha256, bootstrap_sha256), writing a standardized run_manifest.json.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wintypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

SCRIPT_DIR = Path(__file__).resolve().parent
BOOTSTRAP_PY = SCRIPT_DIR / "worker_bootstrap.py"
POLISH_PY = SCRIPT_DIR / "opju_polish.py"
STYLES_DIR = SCRIPT_DIR.parent / "styles"

sys.path.insert(0, str(SCRIPT_DIR))
import local_guard  # noqa: E402

DEFAULT_PY = local_guard.resolve_python_exe()
EXIT_OK = 0
EXIT_VALIDATION_ERR = 10
EXIT_COM_TRANSIENT = 20

DATA_PATH_KEYS = {
    "data", "data_path", "data_file", "input_file", "csv_path",
    "file", "style_preset", "color_lock", "color_lock_file",
}


class _Win32JobObject:
    """Bind worker subprocesses to a Windows Job Object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE."""

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JobObjectExtendedLimitInformation = 9

    def __init__(self) -> None:
        self.handle: Optional[int] = None
        if os.name != "nt":
            return
        try:
            k32 = ctypes.windll.kernel32
            k32.CreateJobObjectW.restype = wintypes.HANDLE
            k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
            h = k32.CreateJobObjectW(None, None)
            if not h:
                return

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("ReadOperationCount", ctypes.c_uint64),
                    ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64),
                    ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64),
                    ("OtherTransferCount", ctypes.c_uint64),
                ]

            class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = self.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok = k32.SetInformationJobObject(
                h,
                self.JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if ok:
                self.handle = int(h)
            else:
                k32.CloseHandle(h)
        except Exception:
            self.handle = None

    def assign(self, proc: subprocess.Popen[Any]) -> bool:
        if not self.handle or os.name != "nt":
            return False
        try:
            proc_handle = int(getattr(proc, "_handle", 0) or 0)
            if not proc_handle:
                return False
            k32 = ctypes.windll.kernel32
            return bool(k32.AssignProcessToJobObject(wintypes.HANDLE(self.handle), wintypes.HANDLE(proc_handle)))
        except Exception:
            return False

    def close(self) -> None:
        if self.handle and os.name == "nt":
            try:
                ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(self.handle))
            except Exception:
                pass
            self.handle = None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compute_engine_sha256(target: str = "auto") -> str:
    digest = hashlib.sha256()
    digest.update(f"target={target}\n".encode("utf-8"))
    for ep in (
        BOOTSTRAP_PY,
        POLISH_PY,
        SCRIPT_DIR / "chart_templates.py",
        SCRIPT_DIR / "sci_typography.py",
        STYLES_DIR / "themes.json",
        STYLES_DIR / "palettes.json",
        STYLES_DIR / "local_rules.json",
        SCRIPT_DIR.parent.parent / "origin-sci-pipeline" / "scripts" / "__init__.py",
    ):
        if ep.is_file():
            digest.update(f"{ep.name}:{_sha256_file(ep)}\n".encode("utf-8"))
    return digest.hexdigest()


def _collect_referenced_files(obj: Any, base_dir: Path, out: List[Path]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in DATA_PATH_KEYS and isinstance(v, str) and v.strip():
                p = Path(v.strip())
                if not p.is_absolute():
                    p = (base_dir / p).resolve()
                if p.is_file():
                    out.append(p)
            else:
                _collect_referenced_files(v, base_dir, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_referenced_files(item, base_dir, out)


def _compute_data_sha256(config_path: Path) -> str:
    """Hash all external data/style files referenced by config_path (or 'inline' if data is inline)."""
    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return "unreadable"
    refs: List[Path] = []
    _collect_referenced_files(cfg, config_path.parent, refs)
    unique_refs = sorted({p.resolve() for p in refs}, key=lambda x: str(x).lower())
    if not unique_refs:
        return "inline"
    digest = hashlib.sha256()
    for rp in unique_refs:
        digest.update(str(rp).lower().encode("utf-8"))
        digest.update(b":")
        digest.update(_sha256_file(rp).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _load_previous_manifest(manifest_dir: Path, explicit_manifest: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load previous PASS artifact entries keyed by resolved config path for --resume incremental skipping."""
    candidates: List[Path] = []
    if explicit_manifest is not None and explicit_manifest.is_file():
        candidates.append(explicit_manifest)
    std_manifest = manifest_dir / "run_manifest.json"
    if std_manifest.is_file():
        candidates.append(std_manifest)
    candidates.extend(sorted(manifest_dir.glob("origin_run_manifest_*.json"), key=lambda p: p.stat().st_mtime, reverse=True))

    for cand in candidates:
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
            artifacts = data.get("artifacts")
            if isinstance(artifacts, list) and artifacts:
                by_cfg: Dict[str, Dict[str, Any]] = {}
                for item in artifacts:
                    cfg_key = item.get("config")
                    if cfg_key:
                        by_cfg[str(Path(cfg_key).resolve())] = item
                return by_cfg
        except Exception:
            continue
    return {}


def _resolve_primary_raster(
    cfg_path: Path,
    run_result: Optional[Dict[str, Any]] = None,
    artifact_paths: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Deterministically pick the exact exported PNG/TIF for cfg_path even when multiple configs share output_dir."""
    res = run_result or {}
    arts = artifact_paths or {}
    candidates: List[Path] = []
    for key in ("png", "tif", "tiff"):
        for p_s in (arts.get(key) or []):
            if p_s and Path(p_s).is_file():
                candidates.append(Path(p_s).resolve())
    for fig in (res.get("figures") or res.get("exports") or []):
        if isinstance(fig, str) and Path(fig).suffix.lower() in (".png", ".tif", ".tiff") and Path(fig).is_file():
            candidates.append(Path(fig).resolve())
        elif isinstance(fig, dict):
            for k in ("png", "tif", "tiff", "path"):
                v = fig.get(k)
                if isinstance(v, str) and Path(v).suffix.lower() in (".png", ".tif", ".tiff") and Path(v).is_file():
                    candidates.append(Path(v).resolve())
    opju_s = res.get("opju")
    preferred_stems: List[str] = []
    if isinstance(opju_s, str) and opju_s.strip():
        opju_p = Path(opju_s)
        preferred_stems.append(opju_p.stem.lower())
        if not candidates and opju_p.parent.is_dir():
            for ext in ("*.png", "*.tif", "*.tiff"):
                for f in sorted(opju_p.parent.glob(ext)):
                    if "_panel_" not in f.stem and not f.stem.endswith(".tmp"):
                        candidates.append(f.resolve())
    if cfg_path.is_file():
        try:
            c_obj = json.loads(cfg_path.read_text(encoding="utf-8"))
            if c_obj.get("title"):
                preferred_stems.append(str(c_obj["title"]).strip().replace(" ", "_").lower())
            if not candidates and c_obj.get("output_dir"):
                od = Path(str(c_obj["output_dir"]))
                if not od.is_absolute():
                    od = (cfg_path.parent / od).resolve()
                if od.is_dir():
                    for ext in ("*.png", "*.tif", "*.tiff"):
                        for f in sorted(od.glob(ext)):
                            if "_panel_" not in f.stem and not f.stem.endswith(".tmp"):
                                candidates.append(f.resolve())
        except Exception:
            pass
    preferred_stems.append(cfg_path.stem.lower())
    if not candidates:
        return None
    for stem in preferred_stems:
        for cand in candidates:
            cs = cand.stem.lower()
            if cs == stem or stem in cs or cs in stem:
                return str(cand)
    return str(candidates[0])


def _can_resume_artifact(
    prev_item: Optional[Dict[str, Any]],
    expected_hashes: Dict[str, str],
    require_audited: bool = True,
) -> bool:
    if not prev_item:
        return False
    if str(prev_item.get("run_status") or "").lower() != "ok" or not bool(prev_item.get("ok")):
        return False
    if require_audited:
        was_audited = prev_item.get("audited")
        if was_audited is None:
            was_audited = bool(prev_item.get("png_audits") or prev_item.get("pdf_audits"))
        if not was_audited:
            return False
    prev_hashes = prev_item.get("input_hashes") or {}
    for k in ("config_sha256", "data_sha256", "bootstrap_sha256"):
        if not prev_hashes.get(k) or prev_hashes.get(k) != expected_hashes.get(k):
            return False
    art_paths = prev_item.get("artifact_paths") or {}
    opjus = art_paths.get("opju") or []
    run_opju = (prev_item.get("run_result") or {}).get("opju")
    if run_opju and run_opju not in opjus:
        opjus = [run_opju] + list(opjus)
    if not opjus:
        return False
    for opju_s in opjus:
        p = Path(opju_s)
        if not (p.is_file() and p.stat().st_size > 0):
            return False
    for kind in ("png", "pdf"):
        for f_s in (art_paths.get(kind) or []):
            p = Path(f_s)
            if not (p.is_file() and p.stat().st_size > 0):
                return False
    return True


def _write_run_manifest(
    config_paths: List[Path],
    audit: Optional[Dict[str, Any]],
    run_items: List[Dict[str, Any]],
    started_epoch: float,
    elapsed_s: float,
    origin_lifecycle: Dict[str, Any],
    process_leak_audit: Dict[str, Any],
    mode: str,
    python_exe: str,
    bootstrap_sha256: str,
    hashes_by_config: Dict[str, Dict[str, str]],
    resumed_items: Dict[str, Dict[str, Any]],
    manifest_out: Optional[Path] = None,
) -> Optional[str]:
    if not config_paths:
        return None
    out_dir = manifest_out.parent if manifest_out is not None else config_paths[0].parent
    out_dir.mkdir(parents=True, exist_ok=True)
    std_manifest_path = manifest_out if manifest_out is not None else (out_dir / "run_manifest.json")
    archive_manifest_path = out_dir / f"origin_run_manifest_{time.strftime('%Y%m%d_%H%M%S')}_{os.getpid()}.json"

    audit_items = {
        str(Path(item["config"]).resolve()): item
        for item in (audit or {}).get("items", [])
        if item.get("config")
    }
    run_by_config = {str(Path(item["config"]).resolve()): item for item in run_items if item.get("config")}
    artifact_items = []
    for config_path in config_paths:
        key = str(config_path.resolve())
        if key in resumed_items:
            prev = dict(resumed_items[key])
            prev["resumed"] = True
            prev["input_hashes"] = hashes_by_config.get(key)
            artifact_items.append(prev)
            continue
        run_item = run_by_config.get(key, {"ok": False, "error_code": "MISSING"})
        audit_item = audit_items.get(key)
        result = run_item.get("result") or {}
        if audit_item is not None:
            base = dict(audit_item)
        else:
            opju_val = result.get("opju")
            base = {
                "config": key,
                "output_dir": str(Path(opju_val).parent) if opju_val else None,
                "artifact_paths": {"opju": [opju_val] if opju_val else [], "pdf": [], "png": []},
                "opju_files": [],
                "pdf_audits": [],
                "png_audits": [],
                "ok": bool(run_item.get("ok")) if mode == "fast" else False,
            }
        artifact_items.append({
            **base,
            "audited": audit_item is not None,
            "resumed": False,
            "input_hashes": hashes_by_config.get(key),
            "run_status": "ok" if run_item.get("ok") else "error",
            "run_error_code": run_item.get("error_code") or result.get("error_code"),
            "run_error": run_item.get("error") or result.get("error"),
            "origin_pid": run_item.get("origin_pid"),
            "run_result": {
                field: result.get(field)
                for field in (
                    "status", "title", "execution_mode", "mode", "opju", "figures",
                    "auto_heal_history", "rendered_audit", "windows_session_id",
                    "origin_instances", "interactive_pids", "embedding_pids",
                )
                if field in result
            },
        })

    manifest = {
        "schema_version": 4,
        "mode": mode,
        "python_exe": python_exe,
        "bootstrap_sha256": bootstrap_sha256,
        "started_epoch": started_epoch,
        "elapsed_s": round(elapsed_s, 2),
        "resumed_count": len(resumed_items),
        "executed_count": len(config_paths) - len(resumed_items),
        "origin_lifecycle": origin_lifecycle,
        "process_leak_audit": process_leak_audit,
        "configs": [
            {"path": str(p), **(hashes_by_config.get(str(p.resolve())) or {})}
            for p in config_paths
        ],
        "artifacts": artifact_items,
    }
    payload = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    std_manifest_path.write_text(payload, encoding="utf-8")
    if archive_manifest_path.resolve() != std_manifest_path.resolve():
        archive_manifest_path.write_text(payload, encoding="utf-8")
    return str(std_manifest_path.resolve())


class IsolatedOriginSlot:
    """One isolated Python `worker_bootstrap.py` process owning one dedicated `Origin64.exe` instance."""

    def __init__(self, slot_id: int, python_exe: str, idle_s: int = 120, whitelist_embedding: Optional[Set[int]] = None) -> None:
        self.slot_id = slot_id
        self.python_exe = python_exe
        self.idle_s = idle_s
        self.whitelist_embedding: Set[int] = set(whitelist_embedding or ())
        self.nonce = uuid.uuid4().hex[:12]
        self.temp_dir = Path(tempfile.mkdtemp(prefix=f"sciorigin_slot_{slot_id}_"))
        self.pid_file = self.temp_dir / "origin_owner.pid"
        self.polish_report_file = self.temp_dir / "polish_summary.json"
        self.stderr_log = self.temp_dir / "worker_stderr.log"
        self._stderr_fh: Optional[Any] = None
        self.proc: Optional[subprocess.Popen[str]] = None
        self.job: Optional[_Win32JobObject] = None
        self.req_id = 0
        self.seen_claims: Dict[int, Optional[float]] = {}
        self.clean_exited_pids: List[int] = []
        self.reaped_pids: List[int] = []
        self.force_stopped = False

    @property
    def seen_pids(self) -> Set[int]:
        return set(self.seen_claims.keys())

    def start(self) -> None:
        self.stop(force=True)
        env = dict(os.environ)
        env["SCIORIGIN_PYTHON"] = self.python_exe
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["ORIGINSCI_MCP_CALL"] = "1"
        env["ORIGINSCI_MCP_WORKER_IDLE_S"] = str(self.idle_s)
        env["SCIORIGIN_COM_STARTUP_WATCHDOG"] = "1"
        env["SCIORIGIN_PARALLEL_SLOT"] = str(self.slot_id)
        env["SCIORIGIN_RUN_NONCE"] = self.nonce
        env["SCIORIGIN_WORKER_PID_FILE"] = str(self.pid_file)
        env["SCIORIGIN_POLISH_REPORT_FILE"] = str(self.polish_report_file)
        env["TEMP"] = str(self.temp_dir)
        env["TMP"] = str(self.temp_dir)

        self._stderr_fh = open(self.stderr_log, "a", encoding="utf-8", errors="replace")
        self.job = _Win32JobObject()
        self.proc = subprocess.Popen(
            [self.python_exe, "-B", str(BOOTSTRAP_PY)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr_fh,
            text=True,
            encoding="utf-8",
            env=env,
        )
        if self.job is not None:
            self.job.assign(self.proc)

    def _record_current_pid(self) -> Optional[int]:
        claim = local_guard.read_pid_claim(self.pid_file)
        if claim and claim.get("pid"):
            pid = int(claim["pid"])
            ct = claim.get("create_time")
            if pid not in self.seen_claims or (self.seen_claims[pid] is None and ct is not None):
                self.seen_claims[pid] = float(ct) if ct is not None else local_guard.get_process_create_time(pid)
            return pid
        return None

    def run_task(self, args: List[str], timeout_s: int = 120, progress_label: str = "", heartbeat_s: float = 20.0, quiet: bool = False) -> Dict[str, Any]:
        if self.proc is None or self.proc.poll() is not None:
            self.start()
        assert self.proc is not None and self.proc.stdin is not None and self.proc.stdout is not None

        self.req_id += 1
        req_id = self.req_id
        try:
            if self.polish_report_file.exists():
                self.polish_report_file.unlink()
        except Exception:
            pass
        payload_line = json.dumps({"id": req_id, "args": args}, ensure_ascii=False) + "\n"

        holder: Dict[str, Any] = {}

        def _reader() -> None:
            try:
                holder["raw"] = self.proc.stdout.readline() if (self.proc and self.proc.stdout) else ""
            except Exception as exc:
                holder["err"] = str(exc)

        t0 = time.monotonic()
        try:
            self.proc.stdin.write(payload_line)
            self.proc.stdin.flush()
        except Exception as exc:
            self.stop(force=True)
            return {
                "ok": False,
                "error_code": "WORKER_PIPE_ERROR",
                "error": str(exc),
                "slot": self.slot_id,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "origin_pid": self._record_current_pid(),
            }

        reader_t = threading.Thread(target=_reader, daemon=True)
        reader_t.start()

        deadline = t0 + timeout_s
        next_hb = t0 + max(5.0, heartbeat_s)
        while reader_t.is_alive() and time.monotonic() < deadline:
            cur_pid = self._record_current_pid()
            now = time.monotonic()
            if (not quiet) and progress_label and now >= next_hb:
                sys.stderr.write(f"[origin-batch] ... running {progress_label} ({now - t0:.0f}s/{timeout_s}s, origin_pid={cur_pid})\n")
                sys.stderr.flush()
                next_hb = now + max(5.0, heartbeat_s)
            reader_t.join(timeout=0.25)

        origin_pid = self._record_current_pid()
        if reader_t.is_alive():
            self.stop(force=True)
            return {
                "ok": False,
                "error_code": "TASK_TIMEOUT",
                "error": f"Slot {self.slot_id} timed out after {timeout_s}s.",
                "slot": self.slot_id,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "origin_pid": origin_pid,
            }

        raw = str(holder.get("raw") or "").strip()
        if not raw:
            self.stop(force=True)
            return {
                "ok": False,
                "error_code": "WORKER_EOF",
                "error": str(holder.get("err") or "Worker closed unexpectedly"),
                "slot": self.slot_id,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "origin_pid": origin_pid,
            }

        try:
            resp = json.loads(raw)
            ec = int(resp.get("cli_exit_code", 2))
            result_obj = resp.get("result")
            polish_summary = None
            try:
                if self.polish_report_file.is_file():
                    polish_summary = json.loads(self.polish_report_file.read_text(encoding="utf-8"))
            except Exception:
                polish_summary = None
            return {
                "ok": ec == 0,
                "cli_exit_code": ec,
                "slot": self.slot_id,
                "origin_pid": origin_pid,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "polish_summary": polish_summary,
                "result": result_obj,
            }
        except Exception as exc:
            return {
                "ok": False,
                "error_code": "BAD_WORKER_JSON",
                "error": str(exc),
                "raw": raw[:400],
                "slot": self.slot_id,
                "origin_pid": origin_pid,
                "elapsed_s": round(time.monotonic() - t0, 2),
            }

    def stop(self, force: bool = False) -> None:
        self._record_current_pid()
        if force:
            self.force_stopped = True
        if self.proc is not None:
            if not force and self.proc.poll() is None:
                try:
                    if self.proc.stdin:
                        self.proc.stdin.write('{"op":"shutdown"}\n')
                        self.proc.stdin.flush()
                    self.proc.wait(timeout=6)
                except Exception:
                    force = True
                    self.force_stopped = True
            if force and self.proc.poll() is None:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=4)
                except Exception:
                    pass
            self.proc = None
        if self.job is not None:
            self.job.close()
            self.job = None
        if self._stderr_fh is not None:
            try:
                self._stderr_fh.close()
            except Exception:
                pass
            self._stderr_fh = None

        # Two-factor (PID, create_time) reaping: never touch unrelated or reused PIDs.
        for pid, expected_ct in sorted(self.seen_claims.items()):
            if pid in self.reaped_pids or pid in self.clean_exited_pids:
                continue
            reap_res = local_guard.reap_claimed_pid(
                pid,
                expected_create_time=expected_ct,
                grace_s=(0.4 if force else 1.5),
            )
            if reap_res.get("status") == "exited_cleanly":
                self.clean_exited_pids.append(pid)
            elif reap_res.get("status") == "reaped":
                self.reaped_pids.append(pid)
        # Orphan guard on forced stop: reap any newly spawned -Embedding PID not in pre-run whitelist
        if force:
            try:
                cur_emb = set(local_guard.list_automation_processes().get("origin_embedding_pids") or [])
                for orphan_pid in sorted(cur_emb - self.whitelist_embedding - set(self.reaped_pids)):
                    rr = local_guard.reap_claimed_pid(orphan_pid, expected_create_time=None, grace_s=0.3)
                    if rr.get("status") == "reaped":
                        self.reaped_pids.append(orphan_pid)
            except Exception:
                pass

    def cleanup(self, *, log_stderr: bool = False) -> None:
        self.stop(force=False)
        if log_stderr and self.stderr_log.is_file():
            sys.stderr.write(self.stderr_log.read_text(encoding="utf-8", errors="replace"))
        shutil.rmtree(self.temp_dir, ignore_errors=True)


def run_parallel(
    config_paths: List[Path],
    workers: int = 1,
    timeout_s: int = 120,
    auto_heal: int = 0,
    target: str = "auto",
    fix: bool = False,
    skip_local_guard: bool = False,
    no_post_audit: bool = False,
    mode: str = "regression",
    resume: bool = False,
    manifest_out: Optional[Path] = None,
    python_exe: str = DEFAULT_PY,
    recycle_every: int = 4,
    max_retries: int = 1,
    quiet: bool = False,
) -> Dict[str, Any]:
    t_all = time.monotonic()
    started_epoch = time.time()
    resolved = [p.resolve() for p in config_paths]
    eff_no_post_audit = no_post_audit or (mode == "fast")

    # 0. Compile seamless runtime target overlays when e.g. a journal JSON is executed with --target ppt
    runtime_temp_dir = Path(tempfile.mkdtemp(prefix="sciorigin_target_adapt_"))
    exec_path_by_orig: Dict[str, Path] = {}
    orig_by_exec_path: Dict[str, Path] = {}
    try:
        for idx_c, cp in enumerate(resolved):
            exec_cp = cp
            if target in ("journal", "ppt") and cp.is_file():
                try:
                    raw_cfg = json.loads(cp.read_text(encoding="utf-8"))
                    adapted_cfg, was_adapted = local_guard.adapt_config_for_target(raw_cfg, target, source_config_path=cp)
                    if was_adapted:
                        exec_cp = (runtime_temp_dir / f"{idx_c:02d}_{target}_{cp.name}").resolve()
                        exec_cp.write_text(json.dumps(adapted_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except Exception:
                    exec_cp = cp
            exec_path_by_orig[str(cp)] = exec_cp
            orig_by_exec_path[str(exec_cp)] = cp

        # 1. Pre-flight local guard on all effective configs before launching any Origin instance
        if not skip_local_guard:
            guard_failures = []
            for cp in resolved:
                eff_cp = exec_path_by_orig[str(cp)]
                g = local_guard.validate_config(eff_cp, target=target, fix=(fix and eff_cp == cp))
                if g["status"] != "ok":
                    g["config"] = str(cp)
                    guard_failures.append(g)
            if guard_failures:
                shutil.rmtree(runtime_temp_dir, ignore_errors=True)
                return {
                    "status": "error",
                    "error_code": "LOCAL_GUARD_FAILED",
                    "exit_code": EXIT_VALIDATION_ERR,
                    "failures": guard_failures,
                }
    except Exception:
        shutil.rmtree(runtime_temp_dir, ignore_errors=True)
        raise

    bootstrap_sha256 = _compute_engine_sha256(target)
    hashes_by_config: Dict[str, Dict[str, str]] = {}
    for cp in resolved:
        eff_cp = exec_path_by_orig[str(cp)]
        hashes_by_config[str(cp)] = {
            "config_sha256": _sha256_file(eff_cp) if eff_cp.is_file() else "",
            "data_sha256": _compute_data_sha256(cp),
            "bootstrap_sha256": bootstrap_sha256,
        }

    # Check previous manifest for --resume incremental skipping
    resumed_items: Dict[str, Dict[str, Any]] = {}
    to_execute: List[Path] = []
    if resume and resolved:
        manifest_dir = manifest_out.parent if manifest_out is not None else resolved[0].parent
        prev_by_cfg = _load_previous_manifest(manifest_dir, explicit_manifest=manifest_out)
        for cp in resolved:
            key = str(cp)
            prev_item = prev_by_cfg.get(key)
            if _can_resume_artifact(prev_item, hashes_by_config[key], require_audited=(not eff_no_post_audit)):
                assert prev_item is not None
                resumed_items[key] = prev_item
            else:
                to_execute.append(cp)
    else:
        to_execute = list(resolved)

    # Snapshot Origin -Embedding and PowerPoint/WPS processes before run
    before_procs = local_guard.list_automation_processes()
    before_embedding = set(before_procs["origin_embedding_pids"])
    before_ppt = set(before_procs["ppt_pids"])

    if workers > 1 and not quiet:
        sys.stderr.write(f"[origin-batch] Note: Origin 2025b COM auto-serialized to 1 isolated slot (recycle_every={recycle_every}, max_retries={max_retries}) to prevent COM deadlocks.\n")
        sys.stderr.flush()
    slot = IsolatedOriginSlot(slot_id=0, python_exe=python_exe, whitelist_embedding=before_embedding)
    ordered_results: List[Dict[str, Any]] = []
    attempted: List[Path] = []
    startup_failure = None
    executed_since_recycle = 0
    recycles_done = 0
    retries_done = 0
    total_n = len(resolved)
    transient_codes = {"TASK_TIMEOUT", "WORKER_EOF", "WORKER_PIPE_ERROR"}
    try:
        for idx, cp in enumerate(resolved, 1):
            key = str(cp)
            if key in resumed_items:
                prev = resumed_items[key]
                if not quiet:
                    sys.stderr.write(f"[origin-batch {idx}/{total_n}] RESUME {cp.name} (cached PASS)\n")
                    sys.stderr.flush()
                ordered_results.append({
                    "ok": True,
                    "resumed": True,
                    "skipped": True,
                    "config": key,
                    "elapsed_s": 0.0,
                    "origin_pid": None,
                    "primary_raster": _resolve_primary_raster(
                        cp, prev.get("run_result"), prev.get("artifact_paths")
                    ),
                    "result": prev.get("run_result") or {},
                })
                continue
            if recycle_every > 0 and executed_since_recycle >= recycle_every and startup_failure is None:
                if not quiet:
                    sys.stderr.write(f"[origin-batch] Recycling isolated Origin slot after {executed_since_recycle} tasks...\n")
                    sys.stderr.flush()
                slot.stop(force=False)
                time.sleep(0.4)
                executed_since_recycle = 0
                recycles_done += 1
            res = startup_failure
            attempts = 0
            if res is None:
                while True:
                    attempts += 1
                    if not quiet:
                        sys.stderr.write(f"[origin-batch {idx}/{total_n}] START {cp.name} (attempt={attempts}, timeout={timeout_s}s)\n")
                        sys.stderr.flush()
                    eff_cp = exec_path_by_orig.get(key, cp)
                    res = slot.run_task(
                        ["run", str(eff_cp), "--auto-heal", str(auto_heal)],
                        timeout_s=timeout_s,
                        progress_label=f"{idx}/{total_n} {cp.name}",
                        quiet=quiet,
                    )
                    err_code = str(res.get("error_code") or (res.get("result") or {}).get("error_code") or "")
                    if (not res.get("ok")) and err_code in transient_codes and attempts <= max_retries:
                        retries_done += 1
                        if not quiet:
                            sys.stderr.write(f"[origin-batch {idx}/{total_n}] RETRY {cp.name} after {err_code} (reaping & restarting slot)...\n")
                            sys.stderr.flush()
                        slot.stop(force=True)
                        time.sleep(0.8)
                        executed_since_recycle = 0
                        continue
                    break
                executed_since_recycle += 1
                if str((res.get("result") or {}).get("error_code", "")).startswith("ORIGIN_"):
                    startup_failure = res
                else:
                    attempted.append(exec_path_by_orig.get(key, cp))
                if not quiet:
                    st = "OK" if res.get("ok") else f"FAIL({res.get('error_code', 'ERR')})"
                    sys.stderr.write(f"[origin-batch {idx}/{total_n}] {st} {cp.name} ({res.get('elapsed_s')}s, attempts={attempts}, pid={res.get('origin_pid')})\n")
                    sys.stderr.flush()
            eff_for_raster = exec_path_by_orig.get(key, cp)
            prim_raster = _resolve_primary_raster(eff_for_raster, res.get("result")) if res.get("ok") else None
            ordered_results.append({**res, "resumed": False, "attempts": attempts, "config": key, "primary_raster": prim_raster})
    finally:
        if to_execute:
            slot.cleanup(log_stderr=len(ordered_results) != len(resolved) or any(not r.get("ok") for r in ordered_results))
        else:
            shutil.rmtree(slot.temp_dir, ignore_errors=True)

    all_ok = all(r.get("ok") for r in ordered_results)
    post_audit_res = None
    try:
        if not eff_no_post_audit and attempted:
            post_audit_res = local_guard.post_audit_configs(attempted, run_started_epoch=started_epoch)
            for item in (post_audit_res.get("items") or []):
                mapped_orig = orig_by_exec_path.get(str(Path(item["config"]).resolve()))
                if mapped_orig is not None:
                    item["config"] = str(mapped_orig)
            if post_audit_res.get("status") != "ok":
                all_ok = False
    finally:
        shutil.rmtree(runtime_temp_dir, ignore_errors=True)

    all_seen_pids = sorted(slot.seen_pids)
    force_reaped_total = sorted(set(slot.reaped_pids))
    after_procs = local_guard.list_automation_processes()
    after_embedding = set(after_procs["origin_embedding_pids"])
    after_ppt = set(after_procs["ppt_pids"])

    leaked_embedding = sorted(after_embedding - before_embedding)
    leaked_ppt = sorted(after_ppt - before_ppt)
    process_leak_audit = {
        "before": before_procs,
        "after": after_procs,
        "leaked_origin_embedding_pids": leaked_embedding,
        "leaked_ppt_pids": leaked_ppt,
        "ok": (len(leaked_embedding) == 0 and len(leaked_ppt) == 0),
    }

    origin_lifecycle = {
        "origin_pids_used": all_seen_pids,
        "origin_pids_exited_cleanly": sorted(set(slot.clean_exited_pids) - set(force_reaped_total)),
        "origin_pids_force_reaped": force_reaped_total,
        "origin_pids_remaining": sorted(after_embedding & slot.seen_pids),
        "unowned_embedding_pids_observed": sorted(after_embedding - before_embedding - slot.seen_pids),
    }
    if not process_leak_audit["ok"] or origin_lifecycle["origin_pids_remaining"]:
        all_ok = False

    elapsed_s = time.monotonic() - t_all
    manifest_path = _write_run_manifest(
        resolved,
        post_audit_res,
        ordered_results,
        started_epoch,
        elapsed_s,
        origin_lifecycle,
        process_leak_audit,
        mode=mode,
        python_exe=python_exe,
        bootstrap_sha256=bootstrap_sha256,
        hashes_by_config=hashes_by_config,
        resumed_items=resumed_items,
        manifest_out=manifest_out,
    )
    return {
        "status": "ok" if all_ok else "error",
        "mode": mode,
        "resume": resume,
        "resumed_count": len(resumed_items),
        "executed_count": len(resolved) - len(resumed_items),
        "workers_requested": workers,
        "workers_used": int(bool(all_seen_pids)),
        "task_count": len(resolved),
        "total_elapsed_s": round(elapsed_s, 2),
        "unique_origin_pids_used": len(all_seen_pids),
        "recycles_done": recycles_done,
        "retries_done": retries_done,
        **origin_lifecycle,
        "origin_pids_reaped": force_reaped_total,
        "process_leak_audit": process_leak_audit,
        "items": ordered_results,
        "post_audit": post_audit_res,
        "manifest_path": manifest_path,
    }


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="Run multiple OriginSci configs in one isolated Origin instance.")
    parser.add_argument("configs", nargs="*", type=Path)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--manifest-out", type=Path, default=None, help="Optional explicit path for run_manifest.json")
    parser.add_argument("--mode", choices=["fast", "regression", "release"], default="regression")
    parser.add_argument("--resume", action="store_true", help="Skip configs whose (config, data, bootstrap) hashes already PASSed")
    parser.add_argument("--workers", type=int, default=1, help="Requested workers (local automation limit: one).")
    parser.add_argument("--timeout-s", type=int, default=120)
    parser.add_argument("--auto-heal", type=int, default=0)
    parser.add_argument("--target", choices=["auto", "journal", "ppt"], default="auto")
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--skip-local-guard", action="store_true")
    parser.add_argument("--no-post-audit", action="store_true")
    parser.add_argument("--recycle-every", type=int, default=4, help="Cleanly recycle isolated Origin slot every N tasks (0 disables).")
    parser.add_argument("--max-retries", type=int, default=1, help="Auto-retry count on transient TASK_TIMEOUT/WORKER_EOF.")
    parser.add_argument("--quiet", action="store_true", help="Suppress stderr progress/heartbeat lines.")
    args = parser.parse_args()

    cfgs: List[Path] = list(args.configs)
    if args.manifest is not None:
        cfgs.extend(Path(p) for p in local_guard.expand_manifest(args.manifest))
    if not cfgs:
        print(json.dumps({"status": "error", "error_code": "NO_CONFIGS"}, ensure_ascii=False))
        return 2

    res = run_parallel(
        cfgs,
        workers=args.workers,
        timeout_s=args.timeout_s,
        auto_heal=args.auto_heal,
        target=args.target,
        fix=args.fix,
        skip_local_guard=args.skip_local_guard,
        no_post_audit=args.no_post_audit,
        mode=args.mode,
        resume=args.resume,
        manifest_out=args.manifest_out,
        recycle_every=args.recycle_every,
        max_retries=args.max_retries,
        quiet=args.quiet,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] == "ok":
        return EXIT_OK
    if res.get("error_code") == "LOCAL_GUARD_FAILED":
        return EXIT_VALIDATION_ERR
    return 2


if __name__ == "__main__":
    sys.exit(main())
