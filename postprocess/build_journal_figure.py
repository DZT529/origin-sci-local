#!/usr/bin/env python3
"""One-command hybrid journal main-figure builder for origin-sci-local.

Accepts any mix of crystal structure files (.vasp/.cif/POSCAR/CONTCAR), static images (.png/.tif),
and editable Origin projects (.opju), renders structures via vesta_bridge, assembles an asymmetric
or grid PowerPoint deck via embed_ppt (with native sub/superscript captions, OOXML sanitization,
and audit_pptx), and exports 1920x1080 PNG slide previews with zero leaked PIDs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

POST_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = POST_DIR.parent / "scripts"
sys.path.insert(0, str(POST_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

import embed_ppt  # noqa: E402
import local_guard  # noqa: E402
import vesta_bridge  # noqa: E402

STRUCTURE_EXTS = {".vasp", ".cif"}
STRUCTURE_NAMES = {"poscar", "contcar"}


def _is_structure_file(p: Path) -> bool:
    return p.suffix.lower() in STRUCTURE_EXTS or p.name.lower() in STRUCTURE_NAMES


def _export_slide_previews(pptx_path: Path, preview_dir: Path, width_px: int = 1920, height_px: int = 1080) -> List[str]:
    import pythoncom  # type: ignore
    import win32com.client  # type: ignore

    preview_dir.mkdir(parents=True, exist_ok=True)
    before_ppt = embed_ppt._list_ppt_pids()
    pythoncom.CoInitialize()
    ppt_app = None
    pres = None
    exported: List[str] = []
    try:
        ppt_app = win32com.client.DispatchEx("PowerPoint.Application")
        pres = ppt_app.Presentations.Open(str(pptx_path.resolve()), True, False, False)
        for idx in range(1, pres.Slides.Count + 1):
            out_png = preview_dir / f"Slide{idx}_Preview.png"
            pres.Slides(idx).Export(str(out_png.resolve()), "PNG", width_px, height_px)
            exported.append(str(out_png.resolve()))
    finally:
        if pres is not None:
            try:
                pres.Close()
            except Exception:
                pass
        if ppt_app is not None and not before_ppt:
            try:
                ppt_app.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()
        if not before_ppt:
            import time as _time
            _deadline = _time.monotonic() + 2.5
            while _time.monotonic() < _deadline and (embed_ppt._list_ppt_pids() - before_ppt):
                _time.sleep(0.15)
    return exported


def build_figure(
    inputs: List[Path],
    pptx_path: Path,
    labels: List[str],
    slide_mode: str = "hero_left_1x2",
    deck_title: str = "OriginSci Hybrid Main Figure",
    batch_size: int = 2,
    caption_pt: float = 14.0,
    export_previews: bool = True,
    config_paths: Optional[List[Optional[Path]]] = None,
    tag_style: str = "nature",
) -> Dict[str, Any]:
    out_dir = pptx_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    resolved_inputs: List[Path] = []
    rendered_structures: List[Dict[str, Any]] = []

    for idx, p in enumerate(inputs):
        if _is_structure_file(p):
            lbl = labels[idx] if idx < len(labels) and labels[idx].strip() else p.stem
            res = vesta_bridge.render_structure_png(p, out_dir, label=lbl)
            if res.get("status") != "ok":
                return {"status": "error", "stage": "render_structure", "detail": res}
            rendered_structures.append(res)
            resolved_inputs.append(Path(res["model_png"]))
        else:
            resolved_inputs.append(p)

    embed_res = embed_ppt.embed_opjus_to_pptx(
        opju_paths=resolved_inputs,
        pptx_path=pptx_path,
        graphs=[],
        slide_mode=slide_mode,
        deck_title=deck_title,
        batch_size=batch_size,
        caption_pt=caption_pt,
        labels=labels,
        append=False,
        config_paths=config_paths,
        tag_style=tag_style,
    )
    if embed_res.get("status") != "ok":
        return {"status": "error", "stage": "embed_ppt", "detail": embed_res}

    previews: List[str] = []
    if export_previews:
        previews = _export_slide_previews(pptx_path, out_dir)

    return {
        "status": "ok",
        "pptx": str(pptx_path.resolve()),
        "rendered_structures": rendered_structures,
        "embed_result": embed_res,
        "slide_previews": previews,
    }


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="One-command hybrid journal main-figure builder (crystal + Origin OLE -> PPTX + PNG previews).")
    parser.add_argument("--inputs", type=Path, nargs="*", default=[], help="Mix of .vasp/.cif/POSCAR, .png/.tif, and .opju files")
    parser.add_argument("--manifest", type=Path, default=None, help="Read verified PASS .opju paths from run_manifest.json")
    parser.add_argument("--labels", nargs="*", default=[], help="Custom scientific panel captions (auto-formats HfO2, m-HfO2, Vo2+, 2x2x2)")
    parser.add_argument("--pptx", type=Path, required=True)
    parser.add_argument("--slide-mode", choices=["hero_left_1x2", "hero_top_2x1", "grid_1x2", "grid_1x3", "grid_2x2", "one_per_slide", "both"], default="hero_left_1x2")
    parser.add_argument("--deck-title", default="OriginSci Hybrid Main Figure")
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--caption-pt", type=float, default=14.0)
    parser.add_argument("--tag-style", choices=["nature", "science", "paren"], default="nature")
    parser.add_argument("--no-preview", action="store_true")
    args = parser.parse_args()

    pf = local_guard.preflight_check()
    if pf.get("status") != "ok":
        print(json.dumps(pf, ensure_ascii=False, indent=2))
        return 2

    input_list: List[Path] = list(args.inputs or [])
    labels_list: List[str] = list(args.labels or [])
    config_list: List[Optional[Path]] = [None] * len(input_list)
    if args.manifest is not None:
        mf_res = local_guard.extract_pass_opjus_from_manifest(args.manifest)
        if mf_res.get("status") != "ok":
            print(json.dumps(mf_res, ensure_ascii=False, indent=2))
            return 2
        input_list.extend(Path(p) for p in mf_res["opjus"])
        for cfg_s in (mf_res.get("configs") or []):
            config_list.append(Path(cfg_s) if cfg_s else None)
        if not labels_list:
            labels_list = list(mf_res.get("labels") or [])
    if not input_list:
        print(json.dumps({"status": "error", "error_code": "NO_INPUTS", "message": "Provide --inputs and/or --manifest."}, ensure_ascii=False, indent=2))
        return 2

    before_procs = local_guard.list_automation_processes()
    res = build_figure(
        inputs=input_list,
        pptx_path=args.pptx,
        labels=labels_list,
        slide_mode=args.slide_mode,
        deck_title=args.deck_title,
        batch_size=args.batch_size,
        caption_pt=args.caption_pt,
        export_previews=not args.no_preview,
        config_paths=config_list,
        tag_style=args.tag_style,
    )
    after_procs = local_guard.list_automation_processes()
    leaked_origin = sorted(set(after_procs["origin_embedding_pids"]) - set(before_procs["origin_embedding_pids"]))
    leaked_ppt = sorted(set(after_procs["ppt_pids"]) - set(before_procs["ppt_pids"]))
    res["process_leak_audit"] = {
        "leaked_origin_embedding_pids": leaked_origin,
        "leaked_ppt_pids": leaked_ppt,
        "ok": (len(leaked_origin) == 0 and len(leaked_ppt) == 0),
    }
    if not res["process_leak_audit"]["ok"]:
        res["status"] = "error"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
