#!/usr/bin/env python3
"""One-command self-test & regression suite for origin-sci-local.

Modes:
- --quick (default, ~1s, no Origin launched): py_compile, JSON schema, 9 scenarios -> 7 themes,
  paper-wide entity color-lock invariance, data_adapter (dirty CSV / VASP neb.dat / LAMMPS log),
  and compose_journal_figure import check.
- --live: runs --quick PLUS a live Origin 2025b 2-figure batch (nature_editorial_open with
  highlight_bands + callouts + color_lock), composes a 180 mm 1x2 NC/npj figure (PNG + PDF),
  and verifies zero leaked Origin64.exe -Embedding processes.
"""
from __future__ import annotations

import argparse
import json
import py_compile
import shutil
import sys
import tempfile
from pathlib import Path

LOCAL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = LOCAL_ROOT / "scripts"
POST_DIR = LOCAL_ROOT / "postprocess"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(POST_DIR))

import chart_templates  # noqa: E402
import data_adapter  # noqa: E402
import local_guard  # noqa: E402
import physics_intent  # noqa: E402
import style_advisor  # noqa: E402


def run_quick_checks() -> dict:
    report = {"checks": {}, "status": "ok"}

    # 1. py_compile all .py files
    py_files = sorted(LOCAL_ROOT.rglob("*.py"))
    for f in py_files:
        py_compile.compile(str(f), doraise=True)
    report["checks"]["py_compile"] = {"ok": True, "count": len(py_files)}

    # 2. JSON files + 9 scenarios -> 7 themes
    themes_data = json.loads((LOCAL_ROOT / "styles" / "themes.json").read_text(encoding="utf-8-sig"))
    themes = themes_data["themes"]
    sr_data = json.loads((LOCAL_ROOT / "styles" / "scenario_rules.json").read_text(encoding="utf-8-sig"))
    for jf in (
        sorted((LOCAL_ROOT / "styles").glob("*.json"))
        + sorted((LOCAL_ROOT / "presets").glob("*.json"))
        + sorted((LOCAL_ROOT / "schemas").glob("*.json"))
    ):
        json.loads(jf.read_text(encoding="utf-8-sig"))
    for sc_k in sr_data["scenarios"]:
        rec = style_advisor.recommend_style(scenario=sc_k)
        assert rec["recommended_theme"] in themes, f"Invalid theme {rec['recommended_theme']} for {sc_k}"
    rec_nc = style_advisor.recommend_style(journal="nc", n_series=4)
    assert rec_nc["recommended_theme"] == "nature_editorial_open"
    report["checks"]["themes_and_scenarios"] = {
        "ok": True,
        "theme_count": len(themes),
        "scenario_count": len(sr_data["scenarios"]),
        "nc_theme": rec_nc["recommended_theme"],
    }

    # 3. Paper-wide entity color-lock invariance test (omitting MACE must keep NEP4 locked!)
    tmp_dir = Path(tempfile.mkdtemp(prefix="origin_sci_selftest_"))
    try:
        csv_p = tmp_dir / "omitted_mace.csv"
        csv_p.write_text(
            "# Dirty comment header\n\n"
            "Reaction_Coord,DFT,DPA-3,NEP4\n"
            "0.0,0.0,0.0,0.0\n"
            "0.5,1.18,1.15,1.32\n"
            "0.75,NaN,0.60,0.72\n"
            "1.0,0.14,0.13,0.18\n",
            encoding="utf-8",
        )
        cfg = chart_templates.build_template_config(
            "tpl_neb_barrier",
            target="journal",
            theme_name="nature_editorial_open",
            data_path=csv_p,
            color_lock=True,
        )
        ser_map = {s["name"]: s["color"].upper() for s in cfg["panels"][0]["layers"][0]["series"]}
        assert ser_map["DFT"] == "#000000", f"DFT color drifted: {ser_map}"
        assert ser_map["NEP4"] == "#D64045", f"NEP4 color drifted when MACE omitted: {ser_map}"
        j_cfg_p = tmp_dir / "journal_ed.json"
        j_cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        val_j = local_guard.validate_config(j_cfg_p, target="journal")
        assert val_j["status"] == "ok", f"nature_editorial_open journal validation failed: {val_j}"
        ppt_adapted, changed = local_guard.adapt_config_for_target(cfg, "ppt", source_config_path=j_cfg_p)
        assert changed is True and ppt_adapted["journal_spec"] == "presentation_4_3"
        report["checks"]["color_lock"] = {"ok": True, "series_colors": ser_map, "journal_and_ppt_overlay_valid": True}

        # 4. Data adapter tests: VASP neb.dat & LAMMPS log.lammps
        neb_p = tmp_dir / "neb.dat"
        neb_p.write_text("0 0.00 -500.00 0.00\n1 1.50 -498.82 0.02\n2 3.00 -499.86 0.00\n", encoding="utf-8")
        neb_res = data_adapter.ingest_table(neb_p)
        assert neb_res["format"] == "vasp_neb" and neb_res["n_rows"] == 3
        assert abs(float(neb_res["rows"][1][1]) - 1.18) < 1e-4

        log_p = tmp_dir / "log.lammps"
        log_p.write_text(
            "LAMMPS (29 Aug 2024)\nPer MPI rank memory = 12.3 MB\n"
            "Step Temp PotEng\n0 300.0 -500.1\n100 305.2 -500.4\n200 298.9 -500.2\n"
            "Loop time of 0.5 on 4 procs\n",
            encoding="utf-8",
        )
        log_res = data_adapter.ingest_table(log_p)
        assert log_res["format"] == "lammps_log" and log_res["n_rows"] == 3 and log_res["headers"] == ["Step", "Temp", "PotEng"]

        m = data_adapter.compute_error_metrics([1.0, 2.0, 3.0], [1.1, 1.9, 3.0])
        assert m["n"] == 3.0 and m["mae"] > 0
        report["checks"]["data_adapter"] = {"ok": True, "formats_verified": ["csv_dirty", "vasp_neb", "lammps_log"]}

        # 4b. Physics-intent & column-role engine quick check (v1.7.0)
        pi_def = physics_intent.analyze_physics_intent(
            ["E_F - E_VBM (eV)", "Envelope", "Vo2+", "Vo+"],
            rows=[[0.0, -1.2, -1.2, 2.15], [3.35, 5.5, 5.5, 5.5], [5.6, 6.1, 10.0, 7.75]],
        )
        assert pi_def["scene_id"] == "dft_defect_formation"
        assert any(c["role"] == "primary_hero" and c["column"] == "Envelope" for c in pi_def["column_roles"])
        report["checks"]["physics_intent"] = {
            "ok": True,
            "scenes_loaded": len(physics_intent.load_physics_scenes()),
            "sample_scene": pi_def["scene_id"],
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # 5. compose_journal_figure import check
    import compose_journal_figure  # noqa: F401
    report["checks"]["compose_journal_figure"] = {"ok": True}
    return report


def run_live_check() -> dict:
    import parallel_runner
    import compose_journal_figure

    tmp_dir = Path(tempfile.mkdtemp(prefix="origin_sci_live_selftest_"))
    try:
        c1_dir = tmp_dir / "out_neb"
        c2_dir = tmp_dir / "out_cdf"
        c1_dir.mkdir(parents=True, exist_ok=True)
        c2_dir.mkdir(parents=True, exist_ok=True)

        cfg1 = chart_templates.build_template_config(
            "tpl_neb_barrier",
            target="ppt",
            theme_name="nature_editorial_open",
            output_dir=str(c1_dir),
            color_lock=True,
        )
        cfg1["hide_title"] = True
        cfg1["highlight_bands"] = [
            {"x0": 0.42, "x1": 0.58, "color": "#E2E8F0", "label": "Transition state"}
        ]
        cfg1["callouts"] = [
            {"x": 0.52, "y": 0.45, "text": "\\g(D)E\\+(++) = 1.15 eV", "color": "#1E293B", "box": True}
        ]
        p1 = tmp_dir / "01_neb_editorial.json"
        p1.write_text(json.dumps(cfg1, ensure_ascii=False, indent=2), encoding="utf-8")

        cfg2 = chart_templates.build_template_config(
            "tpl_mlip_error_cdf",
            target="ppt",
            theme_name="nature_editorial_open",
            output_dir=str(c2_dir),
        )
        cfg2["hide_title"] = True
        cfg2["highlight_bands"] = [
            {"x0": 0.0, "x1": 30.0, "color": "#DCFCE7", "label": "Target <30", "label_y_frac": 0.16}
        ]
        cfg2["callouts"] = [
            {"x": 58.0, "y": 55.0, "text": "P90 = 27.5 meV/A", "color": "#C84B31", "box": True}
        ]
        p2 = tmp_dir / "02_cdf_editorial.json"
        p2.write_text(json.dumps(cfg2, ensure_ascii=False, indent=2), encoding="utf-8")

        res = parallel_runner.run_parallel(
            [p1, p2],
            workers=1,
            timeout_s=75,
            mode="fast",
            target="ppt",
            auto_heal=0,
            recycle_every=4,
            max_retries=1,
            manifest_out=tmp_dir / "run_manifest.json",
        )
        pngs = sorted(c1_dir.glob("*.png")) + sorted(c2_dir.glob("*.png"))
        assert res["status"] == "ok", f"Live batch failed: {res}"
        assert len(pngs) == 2, f"Expected 2 PNGs, got {pngs}"
        assert res["process_leak_audit"]["ok"], f"Process leak detected: {res['process_leak_audit']}"
        for item in res["items"]:
            ann = (item.get("polish_summary") or {}).get("annotations_applied") or {}
            assert ann.get("highlight_bands", 0) >= 1, f"highlight_bands silently skipped in live run: {item}"
            assert ann.get("callouts", 0) >= 1, f"callouts silently skipped in live run: {item}"

        comp_out = tmp_dir / "composite_1x2.png"
        comp_pdf = tmp_dir / "composite_1x2.pdf"
        comp_res = compose_journal_figure.compose_journal_figure(
            panel_paths=pngs,
            out_png=comp_out,
            out_pdf=comp_pdf,
            layout="1x2",
            width_mm=180.0,
            dpi=300,
            tag_style="nature",
        )
        assert comp_out.is_file() and comp_out.stat().st_size > 10000
        return {
            "ok": True,
            "elapsed_s": res["total_elapsed_s"],
            "leak_ok": res["process_leak_audit"]["ok"],
            "composite_size": comp_res.get("canvas_px") if isinstance(comp_res, dict) else comp_out.stat().st_size,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="Self-test & regression suite for origin-sci-local.")
    parser.add_argument("--quick", action="store_true", help="Fast static checks only")
    parser.add_argument("--live", action="store_true", help="Also run a live Origin 2025b 2-plot + 1x2 composite smoke test.")
    args = parser.parse_args()

    out = run_quick_checks()
    if args.live:
        out["checks"]["live_origin_e2e"] = run_live_check()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
