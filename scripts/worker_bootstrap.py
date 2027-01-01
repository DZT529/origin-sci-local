#!/usr/bin/env python3
"""Isolated OriginPro parallel worker bootstrap (zero edits to upstream origin-sci-pipeline).

Each worker runs in its own Python subprocess with its own isolated TEMP/TMP directory and
monkey-patches `origin_builder._initialize_origin_handle` to instantiate `OriginExt.Application()`
(instead of `ApplicationCOMSI`, which shares a single Origin process on Origin 2025b).

Safety guarantees:
- Queries the COM server's real PID via `__so_owner_pid`, verifies `CreationTime >= started`
  and `-embedding` cmdline, and writes the PID to `SCIORIGIN_WORKER_PID_FILE` so the parent
  supervisor can force-reap it even if this Python process hangs inside COM.
- Injects `@N=1; @V=1; doc -s;` to suppress modal dialogs.
- Reuses one warm Origin instance across tasks assigned to this worker slot, then exits and
  reaps ONLY its own owned Origin PID handle (never touches other workers or desktop Origin).
"""
from __future__ import annotations

import atexit
import json
import math
import os
import runpy
import sys
import time
from functools import partial
from pathlib import Path
from typing import Any, Optional, Tuple

import local_guard

SCRIPT_DIR = Path(__file__).resolve().parent
UPSTREAM_SCRIPTS = Path(
    os.environ.get(
        "SCIORIGIN_UPSTREAM_SCRIPTS",
        str(SCRIPT_DIR.parent.parent / "origin-sci-pipeline" / "scripts"),
    )
)
if not UPSTREAM_SCRIPTS.is_dir():
    _home = Path(os.path.expanduser("~"))
    for _rel in (
        (".config", "magpie", "library", "skills", "origin-sci-pipeline", "scripts"),
        (".claude", "skills", "origin-sci-pipeline", "scripts"),
        (".codex", "skills", "origin-sci-pipeline", "scripts"),
        (".agents", "skills", "origin-sci-pipeline", "scripts"),
    ):
        _cand = _home.joinpath(*_rel)
        if _cand.is_dir():
            UPSTREAM_SCRIPTS = _cand
            break

if str(UPSTREAM_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_SCRIPTS))

PID_FILE = Path(os.environ["SCIORIGIN_WORKER_PID_FILE"]) if os.environ.get("SCIORIGIN_WORKER_PID_FILE") else None
SLOT_ID = os.environ.get("SCIORIGIN_PARALLEL_SLOT", "0")


def _write_pid_file(pid: int) -> None:
    if PID_FILE is None:
        return
    try:
        nonce = os.environ.get("SCIORIGIN_RUN_NONCE", "")
        local_guard.write_pid_claim(PID_FILE, pid, nonce=nonce)
    except Exception:
        pass


def _clear_pid_file() -> None:
    if PID_FILE is None:
        return
    try:
        if PID_FILE.exists():
            PID_FILE.unlink()
    except Exception:
        pass


def _claim_isolated_origin_process(app: Any, started: float, existing_pids: set[int]) -> Optional[Tuple[int, Any]]:
    import psutil
    import win32api
    import win32con
    import win32process

    app.LT_set_var("__so_owner_pid", 0)
    app.LT_execute("run -pye __import__('originpro').set_lt_var('__so_owner_pid',__import__('os').getpid());")
    value = app.LT_evaluate("__so_owner_pid")
    app.LT_execute("del -vs __so_owner_pid;")
    if not math.isfinite(value) or value <= 0 or int(value) != value:
        return None
    pid = int(value)
    if pid in existing_pids:
        return None

    flags = win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ | win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE
    handle = win32api.OpenProcess(flags, False, pid)
    try:
        created = win32process.GetProcessTimes(handle)["CreationTime"].timestamp()
        cmdline = [str(a).lower() for a in psutil.Process(pid).cmdline()[1:]]
        is_owned = (created >= started - 2.0) and ("-embedding" in cmdline)
    except Exception:
        handle.Close()
        raise
    if not is_owned:
        handle.Close()
        return None
    return pid, handle


def _force_reap_owned(pid: int, handle: Any, wait_ms: int = 1200) -> None:
    import win32api
    import win32event

    try:
        if win32event.WaitForSingleObject(handle, wait_ms) == win32event.WAIT_OBJECT_0:
            return
        win32api.TerminateProcess(handle, 0)
        win32event.WaitForSingleObject(handle, 2500)
    finally:
        try:
            handle.Close()
        except Exception:
            pass
        _clear_pid_file()


def _install_multi_instance_patch() -> None:
    import origin_builder  # type: ignore
    import origin_compat as oc  # type: ignore
    import origin_theme  # type: ignore
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import opju_polish  # type: ignore

    native_page_export = origin_builder.export_origin_publication_figures
    native_raster_export = oc.safe_expgraph_tif_and_png
    origin_builder._interprocess_origin_lock = local_guard.origin_automation_slot
    origin_builder.signal_origin_lock_yield = local_guard.signal_origin_lock_yield
    origin_builder.get_origin_lock_yield_mtime_ns = local_guard.get_origin_lock_yield_mtime_ns
    oc.run_live_doctor_probes = partial(oc.run_live_doctor_probes, op_factory=origin_builder.origin_session)

    _active_cfg_ref: dict[str, Any] = {"cfg": None}
    _orig_resolve_style_bundle = origin_theme.resolve_style_bundle

    def _tracking_resolve_style_bundle(cfg: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(cfg, dict) and ("mode" in cfg or "panels" in cfg or "series" in cfg or "journal_spec" in cfg):
            _active_cfg_ref["cfg"] = cfg
        return _orig_resolve_style_bundle(cfg, *args, **kwargs)

    origin_theme.resolve_style_bundle = _tracking_resolve_style_bundle

    try:
        import validator as _val_mod  # type: ignore

        _orig_audit_deliv = getattr(_val_mod, "audit_rendered_deliverables", None)
        if callable(_orig_audit_deliv):
            def _reconcile_origin2025b_linkgraph_names(snap: Any, receipt: Any) -> None:
                if not (isinstance(snap, dict) and isinstance(receipt, dict)):
                    return
                panels = receipt.get("panels")
                raw_lays = snap.get("layouts")
                if not isinstance(panels, list) or not raw_lays:
                    return
                lays = [raw_lays] if isinstance(raw_lays, dict) else (raw_lays if isinstance(raw_lays, list) else [])
                for ly in lays:
                    if not isinstance(ly, dict) or not isinstance(ly.get("objects"), list):
                        continue
                    objs = ly["objects"]
                    claimed_ci = {str(o.get("name") or "").strip().lower() for o in objs if isinstance(o, dict)}
                    used_ids: set[int] = set()
                    for p_exp in panels:
                        if not isinstance(p_exp, dict):
                            continue
                        exp_onm = str(p_exp.get("object_name") or "").strip()
                        exp_gnm = str(p_exp.get("graph_name") or "").strip().lower()
                        if not exp_onm or exp_onm.lower() in claimed_ci or not exp_gnm:
                            continue
                        exp_lu = p_exp.get("object_lu")
                        cands = [
                            o for o in objs
                            if isinstance(o, dict)
                            and id(o) not in used_ids
                            and o.get("oc_type_id") == 18
                            and str(o.get("name") or "").strip().lower().startswith("linkgraph")
                            and str(o.get("linked_graph") or "").strip().lower() == exp_gnm
                        ]
                        if not cands:
                            continue
                        if len(cands) > 1 and isinstance(exp_lu, (list, tuple)) and len(exp_lu) == 4:
                            cands.sort(key=lambda o: sum(abs(float((o.get("rect_lu") or [0, 0, 0, 0])[i]) - float(exp_lu[i])) for i in range(4)))
                        best_o = cands[0]
                        best_o["name"] = exp_onm
                        used_ids.add(id(best_o))
                        claimed_ci.add(exp_onm.lower())

            def _patched_audit_deliv(*a_args: Any, **a_kwargs: Any) -> Any:
                try:
                    _reconcile_origin2025b_linkgraph_names(a_kwargs.get("opju_snapshot"), a_kwargs.get("compose_receipt"))
                except Exception:
                    pass
                return _orig_audit_deliv(*a_args, **a_kwargs)

            _val_mod.audit_rendered_deliverables = _patched_audit_deliv
    except Exception:
        pass

    try:
        import native_workflows as _nw  # type: ignore

        for _vfn_name, _canon_mode in (
            ("validate_compose_figure_config", "compose_figure"),
            ("validate_render_template_config", "render_template"),
            ("validate_update_existing_config", "update_existing"),
        ):
            _orig_vfn = getattr(_nw, _vfn_name, None)
            if callable(_orig_vfn):
                def _make_nw_wrapper(_fn: Any, _cm: str) -> Any:
                    def _wrapped_nw_validate(cfg: Any, *w_args: Any, **w_kwargs: Any) -> Any:
                        if isinstance(cfg, dict):
                            cfg_c = dict(cfg)
                            cfg_c.pop("$schema", None)
                            if _cm == "compose_figure":
                                if str(cfg_c.get("mode") or "").strip().lower() == "compose":
                                    cfg_c["mode"] = "compose_figure"
                                if isinstance(cfg_c.get("layout"), dict):
                                    cfg_c["layout"] = dict(cfg_c["layout"])
                                    local_guard.normalize_compose_layout_dict(cfg_c)
                            _active_cfg_ref["cfg"] = cfg_c
                            return _fn(cfg_c, *w_args, **w_kwargs)
                        return _fn(cfg, *w_args, **w_kwargs)
                    return _wrapped_nw_validate

                setattr(_nw, _vfn_name, _make_nw_wrapper(_orig_vfn, _canon_mode))
    except Exception:
        pass

    def _resolve_cli_cfg_path() -> Optional[Path]:
        for tok in sys.argv[1:]:
            if str(tok).lower().endswith(".json") and Path(tok).is_file():
                return Path(tok)
        return None

    _orig_flush_page_overlays = getattr(origin_builder, "flush_page_overlays", None)

    def _guard_compact_xb_clipping(op: Any, gp: Any) -> None:
        gname = str(getattr(gp, "name", "") or "")
        size = origin_builder._PAGE_TARGET_INCHES.get(gname)
        if not (
            size
            and size[0] < 4.0
            and size[1] < 3.5
            and len(gp) == 1
            and abs(oc.get_session_capabilities().version_float - 10.2502) < 0.00001
        ):
            return
        gl = gp[0]
        bounds = origin_builder._query_grobj_lt_bbox_page_pct(op, gp, 1, "XB", refresh=True)
        if bounds is not None:
            xl, xt, xw, xh = bounds
            if xw > 0.0 and xh > 0.0 and (xt + xh) > 96.5:
                _left, top, _width, height, _, _ = origin_builder._query_layer_rect_page_pct(op, gp, 1, {})
                layer_bottom = top + height
                # Detach from AutoPos (attach=2) to Page-attached (attach=1) so the COM text shield
                # reads XB's exact LabTalk bbox instead of falling back to un-nudged AutoPos coordinates.
                gl.lt_exec("XB.attach=1;")
                target_top = max(layer_bottom + 6.0, 96.0 - xh)
                if target_top < xt:
                    origin_builder._set_grobj_lt_left_top_page_pct(op, gp, gl, 1, "XB", xl, target_top)

    if callable(_orig_flush_page_overlays):
        def _patched_flush_page_overlays(op: Any, gp: Any) -> None:
            gname = str(getattr(gp, "name", "") or "")
            flushed_set = getattr(origin_builder, "_FLUSHED_PAGES", set())
            was_flushed = bool(gname and gname in flushed_set)
            _orig_flush_page_overlays(op, gp)
            if gname and not was_flushed:
                try:
                    opju_polish.invalidate_graph_cache(op, gname)
                except Exception:
                    pass
                try:
                    opju_polish.polish_live_project(
                        op,
                        _resolve_cli_cfg_path(),
                        stage="before_export",
                        target_graph=gname,
                        cfg_override=_active_cfg_ref.get("cfg"),
                    )
                except Exception:
                    pass
                try:
                    _guard_compact_xb_clipping(op, gp)
                except Exception:
                    pass

        origin_builder.flush_page_overlays = _patched_flush_page_overlays

    def _export_compact_page(op: Any, gp: Any, *args: Any, **kwargs: Any) -> Any:
        """Materialize overlays, apply local publication theme/annotation polish BEFORE text-shield & export, and guard compact XB clipping."""
        prep_mode = str(kwargs.get("prepare_page", "generated") or "generated").strip().lower()
        skip_shield = bool(kwargs.get("skip_text_shield", False))
        if prep_mode == "generated" and not skip_shield:
            try:
                origin_builder.flush_page_overlays(op, gp)
            except Exception:
                pass
            try:
                opju_polish.polish_live_project(
                    op,
                    _resolve_cli_cfg_path(),
                    stage="before_export",
                    target_graph=str(getattr(gp, "name", "") or ""),
                    cfg_override=_active_cfg_ref.get("cfg"),
                )
            except Exception:
                pass
            if kwargs.get("margin_mode", kwargs.get("export_spec", {}).get("margin_mode", 2)) == 2:
                try:
                    _guard_compact_xb_clipping(op, gp)
                except Exception:
                    pass
        return native_page_export(op, gp, *args, **kwargs)

    def _strip_single_px_export_frame(path_str: str, *, is_tif: bool = False, tif_compression: str = "lzw") -> None:
        import numpy as np
        from PIL import Image

        with Image.open(path_str) as image:
            if image.mode != "RGB" or min(image.size) < 32:
                return
            pixels = np.asarray(image).copy()
            h, w, _ = pixels.shape
            moat_d = min(6, max(4, min(h, w) // 128))
            moat = np.concatenate((
                pixels[moat_d, moat_d : w - moat_d],
                pixels[h - 1 - moat_d, moat_d : w - moat_d],
                pixels[moat_d : h - moat_d, moat_d],
                pixels[moat_d : h - moat_d, w - 1 - moat_d],
            ))
            background = np.median(moat, axis=0).astype(np.int16)
            changed = False
            # Inspect each perimeter edge independently for 1..3 px export frame lines across 300-1200 DPI
            max_bw = min(3, moat_d - 1)
            for side in ("top", "bottom", "left", "right"):
                for bw in range(1, max_bw + 1):
                    if side == "top":
                        band = pixels[0:bw, bw : w - bw].reshape(-1, 3)
                        adj_e = pixels[bw, bw : w - bw]
                    elif side == "bottom":
                        band = pixels[h - bw : h, bw : w - bw].reshape(-1, 3)
                        adj_e = pixels[h - 1 - bw, bw : w - bw]
                    elif side == "left":
                        band = pixels[bw : h - bw, 0:bw].reshape(-1, 3)
                        adj_e = pixels[bw : h - bw, bw]
                    else:
                        band = pixels[bw : h - bw, w - bw : w].reshape(-1, 3)
                        adj_e = pixels[bw : h - bw, w - 1 - bw]
                    med_e = np.median(band, axis=0).astype(np.int16)
                    is_uniform_line = (np.max(np.abs(band.astype(np.int16) - med_e), axis=1) <= 16).mean() >= 0.90
                    differs_from_bg = int(np.max(np.abs(med_e - background))) >= 3
                    adj_is_bg = (np.max(np.abs(adj_e.astype(np.int16) - background), axis=1) <= 4).mean() >= 0.92
                    if is_uniform_line and differs_from_bg and adj_is_bg:
                        if side == "top":
                            pixels[0:bw, :] = pixels[bw : bw + 1, :]
                        elif side == "bottom":
                            pixels[h - bw : h, :] = pixels[h - 1 - bw : h - bw, :]
                        elif side == "left":
                            pixels[:, 0:bw] = pixels[:, bw : bw + 1]
                        else:
                            pixels[:, w - bw : w] = pixels[:, w - 1 - bw : w - bw]
                        changed = True
                        break
            if not changed:
                return
            options = {key: image.info[key] for key in ("dpi", "icc_profile") if key in image.info}
        if is_tif:
            comp_l = str(tif_compression or "lzw").strip().lower()
            options["compression"] = "tiff_lzw" if comp_l in ("lzw", "tiff_lzw") else comp_l
        Image.fromarray(pixels).save(path_str, **options)

    def _export_clean_page(*args: Any, **kwargs: Any) -> Any:
        result = native_raster_export(*args, **kwargs)
        if not isinstance(result, dict):
            return result
        if result.get("png"):
            _strip_single_px_export_frame(str(result["png"]), is_tif=False)
        if result.get("tif"):
            _strip_single_px_export_frame(
                str(result["tif"]),
                is_tif=True,
                tif_compression=str(kwargs.get("tif_compression") or "lzw"),
            )
        return result

    _orig_render_cat_x = getattr(origin_builder, "render_categorical_x_labels_clean", None)
    if callable(_orig_render_cat_x):
        def _patched_render_cat_x(
            op: Any, gp: Any, gl: Any, layer_num_1based: int, categories: Any, *c_args: Any, **c_kwargs: Any
        ) -> Any:
            # Prevent double-division inflation of layer.x.label.pt when gp.obj.Width (8x6 in) has not yet
            # been resized to _PAGE_TARGET_INCHES[gp.name] (e.g. 3.504x2.628 in for 89 mm single-column).
            try:
                origin_builder.activate_layer(op, gp, int(layer_num_1based))
            except Exception:
                pass
            pre_y_pt = oc.lt_float_safe(op, "layer.y.label.pt")
            pre_x_pt = oc.lt_float_safe(op, "layer.x.label.pt")
            ref_pt: Optional[float] = None
            for cand_pt in (pre_y_pt, pre_x_pt):
                if cand_pt is not None and math.isfinite(float(cand_pt)) and 4.0 <= float(cand_pt) <= 32.0:
                    ref_pt = float(cand_pt)
                    break
            is_tilted = _orig_render_cat_x(op, gp, gl, layer_num_1based, categories, *c_args, **c_kwargs)
            if ref_pt is not None:
                post_x_pt = oc.lt_float_safe(op, "layer.x.label.pt")
                if post_x_pt is not None and math.isfinite(float(post_x_pt)) and float(post_x_pt) > ref_pt * 1.15:
                    gl.lt_exec(f"layer.x.label.pt = {ref_pt:.4f};")
            return is_tilted

        origin_builder.render_categorical_x_labels_clean = _patched_render_cat_x

    origin_builder.export_origin_publication_figures = _export_compact_page
    oc.safe_expgraph_tif_and_png = _export_clean_page

    def _get_process_creation_time_100ns(handle: Any) -> Optional[int]:
        try:
            import ctypes
            import ctypes.wintypes as wintypes

            class _FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

            ct = _FILETIME()
            et = _FILETIME()
            kt = _FILETIME()
            ut = _FILETIME()
            if ctypes.windll.kernel32.GetProcessTimes(wintypes.HANDLE(int(handle)), ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                return (int(ct.dwHighDateTime) << 32) | int(ct.dwLowDateTime)
        except Exception:
            pass
        return None

    _owned_ref: dict[str, Any] = {"pid": None, "handle": None, "app": None, "creation_time_100ns": None}
    _orig_save_patched = {"done": False}

    def _atexit_reap() -> None:
        app = _owned_ref.pop("app", None)
        pid = _owned_ref.pop("pid", None)
        handle = _owned_ref.pop("handle", None)
        if app is not None:
            try:
                app.LT_execute("doc -s;")
            except Exception:
                pass
            try:
                app.Exit(True)
            except Exception:
                pass
        if pid is not None and handle is not None:
            try:
                _force_reap_owned(pid, handle, wait_ms=1500)
            except Exception:
                pass

    atexit.register(_atexit_reap)

    def _wrap_op_save(op: Any) -> None:
        if _orig_save_patched["done"] or not hasattr(op, "save"):
            return
        orig_save = op.save
        orig_new = getattr(op, "new", None)

        if callable(orig_new):
            def _tracked_new(*n_args: Any, **n_kwargs: Any) -> Any:
                opju_polish.reset_session_state()
                return orig_new(*n_args, **n_kwargs)

            op.new = _tracked_new

        _last_saved_ref: dict[str, Optional[Path]] = {"path": None}
        orig_open = getattr(op, "open", None)
        if callable(orig_open):
            def _tracked_open(file: Any, readonly: bool = False, asksave: bool = False, *o_args: Any, **o_kwargs: Any) -> Any:
                opju_polish.reset_session_state()
                try:
                    return orig_open(file, readonly=readonly, asksave=asksave, *o_args, **o_kwargs)
                except SystemError:
                    if not asksave and hasattr(getattr(op, "po", None), "Load"):
                        return bool(op.po.Load(str(file), bool(readonly)))
                    raise

            op.open = _tracked_open

        def _polished_save(*args: Any, **kwargs: Any) -> Any:
            cfg_p = _resolve_cli_cfg_path()
            save_p = None
            if args and isinstance(args[0], (str, os.PathLike)):
                save_p = Path(args[0])
            elif isinstance(kwargs.get("fpath"), (str, os.PathLike)):
                save_p = Path(kwargs["fpath"])
            try:
                opju_polish.polish_live_project(
                    op,
                    cfg_p,
                    save_path=save_p,
                    stage="before_save",
                    cfg_override=_active_cfg_ref.get("cfg"),
                )
            except Exception:
                pass
            res_s = orig_save(*args, **kwargs)
            if save_p is not None:
                try:
                    _last_saved_ref["path"] = save_p.resolve()
                except Exception:
                    pass
            time.sleep(0.06)
            return res_s

        op.save = _polished_save
        _orig_save_patched["done"] = True

    def _patched_initialize(
        op: Any,
        operation: str = "origin_session",
        *,
        uff_guard: Optional[Any] = None,
        out_creation_times: Optional[dict[int, int]] = None,
    ) -> None:
        local_guard.require_origin_capacity()
        _wrap_op_save(op)
        from OriginExt import Application  # type: ignore
        from win32process import EnumProcesses  # type: ignore

        if uff_guard is not None:
            try:
                inv_before = oc.inspect_origin_process_inventory() if hasattr(oc, "inspect_origin_process_inventory") else None
                if not getattr(uff_guard, "captured", False) and inv_before is not None:
                    uff_guard.capture_before(pre_inventory=inv_before)
                if inv_before is None or getattr(inv_before, "status", "") != "complete" or getattr(inv_before, "pids", None):
                    if hasattr(uff_guard, "mark_foreign_origin_seen"):
                        uff_guard.mark_foreign_origin_seen()
            except Exception:
                try:
                    if hasattr(uff_guard, "mark_foreign_origin_seen"):
                        uff_guard.mark_foreign_origin_seen()
                except Exception:
                    pass

        try:
            if op.oext:
                with local_guard.origin_com_init_lock():
                    existing_pids = set(EnumProcesses())
                    started = time.time()
                    app = Application()
                    _raw_lt_exec = getattr(app, "LT_execute", None)
                    if callable(_raw_lt_exec):
                        def _resilient_lt_exec(cmd_s: str, *l_args: Any, **l_kwargs: Any) -> Any:
                            for _att_l in range(3):
                                try:
                                    return _raw_lt_exec(cmd_s, *l_args, **l_kwargs)
                                except SystemError:
                                    if _att_l >= 2:
                                        raise
                                    time.sleep(0.16 * (_att_l + 1))
                        try:
                            app.LT_execute = _resilient_lt_exec
                        except Exception:
                            pass
                    owned = _claim_isolated_origin_process(app, started, existing_pids)
                    if owned is None:
                        raise RuntimeError("OriginExt.Application() did not return a freshly spawned -Embedding process")
                    pid, handle = owned
                    ct_100ns = _get_process_creation_time_100ns(handle)
                    _owned_ref.update(pid=pid, handle=handle, app=app, creation_time_100ns=ct_100ns)
                    _write_pid_file(pid)
                    op.po._sciorigin_owned_process = owned
                    op.po._app = app
                    if out_creation_times is not None:
                        out_creation_times.clear()
                        if ct_100ns is not None:
                            out_creation_times[int(pid)] = int(ct_100ns)
                        elif uff_guard is not None and hasattr(uff_guard, "mark_foreign_origin_seen"):
                            uff_guard.mark_foreign_origin_seen()
            op.set_show(False)
            # Suppress Origin modal save/prompt dialogs.
            try:
                op.lt_exec("@N=1; @V=1; doc -s;")
            except Exception:
                pass
            op.new()
        except Exception as exc:
            _patched_safe_exit(op)
            raise local_guard.OriginStartError(
                "ORIGIN_START_FAILED", f"[slot={SLOT_ID}] {operation}: {exc}"
            ) from exc

        try:
            oc.detect_live_session_capabilities(op)
        except Exception:
            pass

    def _patched_safe_exit(
        op: Any,
        *,
        clean_project: bool = False,
        owned_pids: Optional[set[int]] = None,
        drain_timeout_sec: float = 5.0,
        **_kwargs: Any,
    ) -> Optional[BaseException]:
        po_obj = getattr(op, "po", None)
        external = getattr(op, "oext", False)
        owned_process = vars(po_obj).pop("_sciorigin_owned_process", None) if (po_obj is not None and external) else None
        wait_ms = max(1500, min(5000, int(float(drain_timeout_sec if drain_timeout_sec is not None else 1.5) * 1000)))
        try:
            if owned_process is not None:
                app = getattr(po_obj, "_app", None)
                if app is not None:
                    try:
                        app.LT_execute("doc -s;")
                    except Exception:
                        pass
                    try:
                        import gc as _gc

                        _gc.collect()
                    except Exception:
                        pass
                    try:
                        app.Exit(True)
                    except Exception:
                        pass
        except Exception as exc:
            return exc
        finally:
            if owned_process is not None:
                po_obj._app = None
                pid, handle = owned_process
                _owned_ref["pid"] = None
                _owned_ref["handle"] = None
                _owned_ref["app"] = None
                _owned_ref["creation_time_100ns"] = None
                _force_reap_owned(pid, handle, wait_ms=wait_ms)
        return None

    def _patched_open_fresh(
        op: Any,
        *,
        operation: str = "origin_session",
        uff_guard: Optional[Any] = None,
        out_creation_times: Optional[dict[int, int]] = None,
        **_kwargs: Any,
    ) -> set[int]:
        _patched_initialize(
            op,
            operation=operation,
            uff_guard=uff_guard,
            out_creation_times=out_creation_times,
        )
        pid = _owned_ref.get("pid")
        return {int(pid)} if pid else set()

    # Patch both init and exit so every parallel worker owns & reaps its own Origin64.exe (v9.4 & v9.6+)
    if hasattr(origin_builder, "_open_fresh_origin_handle"):
        origin_builder._open_fresh_origin_handle = _patched_open_fresh
    origin_builder._initialize_origin_handle = _patched_initialize
    origin_builder._safe_origin_exit = _patched_safe_exit


def main() -> int:
    _install_multi_instance_patch()
    if sys.argv[1:]:
        try:
            runpy.run_path(str(UPSTREAM_SCRIPTS / "run_pipeline.py"), run_name="__main__")
        except local_guard.OriginStartError as exc:
            print(json.dumps(exc.result, ensure_ascii=False))
            return 2
        return 0

    import run_pipeline  # type: ignore

    # Delegate shared_origin_session ownership solely to _run_mcp_worker so idle com.yield releases the global mutex.
    try:
        run_pipeline._run_mcp_worker()
    except local_guard.OriginStartError as exc:
        line = sys.stdin.readline()
        if line:
            request = json.loads(line)
            if request.get("op") != "shutdown":
                print(json.dumps({"id": request.get("id"), "cli_exit_code": 2, "result": exc.result}, ensure_ascii=False), flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
