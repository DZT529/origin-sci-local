from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
POST_DIR = REPO_ROOT / "postprocess"
MCP_DIR = REPO_ROOT / "mcp"
for _p in (str(REPO_ROOT), str(SCRIPTS_DIR), str(POST_DIR), str(MCP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import chart_templates  # noqa: E402
import compose_journal_figure  # noqa: E402
import local_guard  # noqa: E402
import opju_polish  # noqa: E402
import parallel_runner  # noqa: E402
import server as mcp_server  # noqa: E402


def test_schema_matches_all_themes_and_specs():
    schema = json.loads((REPO_ROOT / "schemas" / "figure_config.schema.json").read_text(encoding="utf-8"))
    themes = chart_templates.load_themes()
    assert set(schema["properties"]["theme"]["enum"]) == set(themes.keys())

    color_schema = json.loads((REPO_ROOT / "schemas" / "paper_colors.schema.json").read_text(encoding="utf-8"))
    assert "entities" in color_schema["properties"]


def test_nature_editorial_open_journal_passes_guard_and_injects_schema(tmp_path: Path):
    cfg_path = tmp_path / "fig1a.json"
    res = local_guard.init_preset(
        "tpl_neb_barrier",
        cfg_path,
        target="journal",
        theme_name="nature_editorial_open",
        color_lock=True,
    )
    assert res["status"] == "ok"
    cfg_obj = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg_obj.get("$schema", "").endswith("schemas/figure_config.schema.json")
    assert cfg_obj["panels"][0]["legend_style"] == "interior_upper_right"

    val = local_guard.validate_config(cfg_path, target="journal")
    assert val["status"] == "ok", f"Expected journal validation PASS, got: {val}"


def test_seamless_runtime_target_adaptation_journal_to_ppt(tmp_path: Path):
    cfg_path = tmp_path / "fig_journal.json"
    local_guard.init_preset(
        "tpl_neb_barrier",
        cfg_path,
        target="journal",
        theme_name="nature_editorial_open",
        output_dir="./out_fig1a",
    )
    raw_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    adapted, changed = local_guard.adapt_config_for_target(raw_cfg, "ppt", source_config_path=cfg_path)
    assert changed is True
    assert adapted["journal_spec"] == "presentation_4_3"
    assert adapted["output_dir"].endswith("out_fig1a_ppt")

    adapted_path = tmp_path / "fig_adapted_ppt.json"
    adapted_path.write_text(json.dumps(adapted, ensure_ascii=False, indent=2), encoding="utf-8")
    val_ppt = local_guard.validate_config(adapted_path, target="ppt")
    assert val_ppt["status"] == "ok", f"Adapted PPT config failed validation: {val_ppt}"

    back_j, changed_j = local_guard.adapt_config_for_target(adapted, "journal", source_config_path=adapted_path)
    assert changed_j is True
    back_path = tmp_path / "fig_back_journal.json"
    back_path.write_text(json.dumps(back_j, ensure_ascii=False, indent=2), encoding="utf-8")
    assert local_guard.validate_config(back_path, target="journal")["status"] == "ok"


def test_annotation_validation_and_labtalk_sanitizer(tmp_path: Path):
    rich = '\\g(D)E\\+(++) = "1.15" eV\nsecond line'
    sanitized = opju_polish._sanitize_lt_str(rich)
    assert "\\g(D)E\\+(++)" in sanitized
    assert '"' not in sanitized
    assert "\n" not in sanitized

    cfg_path = tmp_path / "bad_ann.json"
    local_guard.init_preset("tpl_neb_barrier", cfg_path, target="journal")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["highlight_bands"] = [{"color": "#DBEAFE"}]
    cfg["callouts"] = [{"text": "", "x": 0.5}]
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    val = local_guard.validate_config(cfg_path, target="journal")
    codes = {e["code"] for e in val["blocking_errors"]}
    assert "LOCAL_INVALID_HIGHLIGHT_BAND" in codes
    assert "LOCAL_INVALID_CALLOUT" in codes

    cfg["highlight_bands"] = [
        {"x0": 0.4, "x1": 0.6, "label": "TS"},
        {"axis": "y", "range": [0.0, 0.2]},
        {"y_min": 0.8, "y_max": 1.0},
    ]
    cfg["callouts"] = [{"text": "Ea = 1.15 eV", "x": 0.5, "y": 1.1}]
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    assert local_guard.validate_config(cfg_path, target="journal")["status"] == "ok"


def test_mcp_json_pid_claim_and_grid_1x2_enum(tmp_path: Path):
    w = mcp_server.PersistentOriginWorker(idle_s=10, recycle_every=4)
    pid_file = tmp_path / "origin_owner.pid"
    local_guard.write_pid_claim(pid_file, pid=999991, nonce="unit", create_time=123456.0)
    w._pid_file = pid_file
    claim = w._owned_claim()
    assert claim is not None and claim["pid"] == 999991 and claim["create_time"] == 123456.0

    for tool in mcp_server.TOOLS:
        props = tool["inputSchema"].get("properties", {})
        if "slide_mode" in props:
            assert "grid_1x2" in props["slide_mode"]["enum"]


def test_parallel_runner_engine_and_data_fingerprint(tmp_path: Path):
    data_f = tmp_path / "neb.dat"
    data_f.write_text("0 0.0 -500.0 0.0\n1 1.5 -498.9 0.0\n", encoding="utf-8")
    cfg_f = tmp_path / "fig.json"
    cfg_f.write_text(json.dumps({"data": "neb.dat", "mode": "chart_grammar"}), encoding="utf-8")

    h1 = parallel_runner._compute_data_sha256(cfg_f)
    assert h1 not in ("inline", "unreadable")
    data_f.write_text("0 0.0 -500.0 0.0\n1 1.5 -498.5 0.0\n", encoding="utf-8")
    h2 = parallel_runner._compute_data_sha256(cfg_f)
    assert h1 != h2

    e_j = parallel_runner._compute_engine_sha256("journal")
    e_p = parallel_runner._compute_engine_sha256("ppt")
    assert e_j != e_p


def test_open_l_plot_box_detection_and_layout_panel_count_guard(tmp_path: Path):
    im = Image.new("RGB", (400, 300), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.line([(70, 35), (70, 240)], fill=(34, 34, 34), width=2)
    dr.line([(70, 240), (360, 240)], fill=(34, 34, 34), width=2)
    box = compose_journal_figure._detect_plot_box(im)
    assert box is not None, "Open-L plot box failed detection!"
    left, top, right, bottom = box
    assert abs(left - 70) <= 3 and abs(top - 35) <= 3 and abs(right - 360) <= 3 and abs(bottom - 240) <= 3

    p1 = tmp_path / "p1.png"
    p2 = tmp_path / "p2.png"
    im.save(p1)
    im.save(p2)
    mismatch = compose_journal_figure.compose_journal_figure([p1, p2], tmp_path / "out.png", layout="2x2")
    assert mismatch["status"] == "error" and mismatch["error_code"] == "PANEL_COUNT_MISMATCH"

    ok_comp = compose_journal_figure.compose_journal_figure([p1, p2], tmp_path / "out_1x2.png", layout="1x2")
    assert ok_comp["status"] == "ok"


def test_data_adapter_gbk_auto_metrics_and_convert_unit_cli(tmp_path: Path):
    csv_gbk = tmp_path / "gbk_bench.csv"
    content = "反应坐标,DFT (eV),DPA-3 (eV),NEP4 (eV)\n0.0,0.00,0.00,0.00\n0.5,1.12,1.10,1.25\n1.0,0.18,0.17,0.22\n"
    csv_gbk.write_bytes(content.encode("gb18030"))

    res = subprocess.run(
        [
            local_guard.resolve_python_exe(),
            "-B",
            str(SCRIPTS_DIR / "data_adapter.py"),
            str(csv_gbk),
            "--metrics",
            "--convert-unit",
            "eV_to_meV",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    info = json.loads(res.stdout)
    assert info["headers"][0] == "反应坐标"
    assert "meV" in info["headers"][1]
    assert info["metrics"]["reference_column"] == "DFT (meV)"
    assert "DPA-3 (meV)" in info["metrics"]["models"]
    assert "NEP4 (meV)" in info["metrics"]["models"]


def test_primary_raster_disambiguation_in_shared_dir_and_missing_cfg_fastfail(tmp_path: Path):
    shared = tmp_path / "shared_out"
    shared.mkdir()
    (shared / "Figure_Alpha.tif").write_bytes(b"II*\x00" + b"\x00" * 600)
    (shared / "Figure_Beta.tif").write_bytes(b"II*\x00" + b"\x00" * 600)
    cfg_b = tmp_path / "fig_b.json"
    cfg_b.write_text(json.dumps({"title": "Figure_Beta", "output_dir": str(shared)}), encoding="utf-8")

    chosen = parallel_runner._resolve_primary_raster(cfg_b, {"opju": str(shared / "Figure_Beta.opju")})
    assert chosen is not None and chosen.endswith("Figure_Beta.tif")

    invoke_ps1 = SCRIPTS_DIR / "invoke_local.ps1"
    bad_run = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(invoke_ps1), "run", str(tmp_path / "non_existent.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert bad_run.returncode == 10
    assert "CONFIG_NOT_FOUND" in bad_run.stdout


def test_real_data_neb_purges_sample_layer_and_rescales_axes(tmp_path: Path):
    csv_mev = tmp_path / "barrier_mev.csv"
    csv_mev.write_text(
        "Coord,DFT (meV),DPA-3 (meV)\n0.0,0.0,0.0\n0.5,1180.0,1150.0\n1.0,140.0,130.0\n",
        encoding="utf-8",
    )
    out_cfg = tmp_path / "neb_real.json"
    local_guard.init_preset("tpl_neb_barrier", out_cfg, target="journal", data_path=csv_mev, color_lock=True)
    cfg = json.loads(out_cfg.read_text(encoding="utf-8"))
    layers = cfg["panels"][0]["layers"]
    assert len(layers) == 1, f"Phantom sample layer leaked into real user data: {layers}"
    y_lims = cfg["panels"][0]["y1_axis"]["limits"]
    assert y_lims[1] > 1250.0, f"y1_axis limits failed to rescale for meV data: {y_lims}"


def test_init_workspace_and_junction_health(tmp_path: Path):
    ws_dir = tmp_path / "paper_workspace"
    init_ps1 = SCRIPTS_DIR / "init_workspace.ps1"
    res = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(init_ps1), str(ws_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    info = json.loads(res.stdout)
    assert info["status"] == "ok"
    for sub in ("00_raw", "01_configs", "02_build", "03_release"):
        assert (ws_dir / sub).is_dir()
    assert (ws_dir / "paper_colors.json").is_file()

    hc = local_guard.health_check()
    assert hc["claude_is_junction"] is True
    assert hc["claude_junction_target_ok"] is True

def test_cli_single_json_stdout_contract(tmp_path: Path):
    invoke_ps1 = SCRIPTS_DIR / "invoke_local.ps1"

    # 1. --help must return single valid JSON
    h_res = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "--help"], capture_output=True, text=True, encoding="utf-8", check=True)
    h_obj = json.loads(h_res.stdout)
    assert h_obj["status"] == "ok" and "commands" in h_obj
    assert h_obj["version"] == local_guard.SKILL_VERSION

    # 2. doctor must return single merged JSON (not two JSON blobs separated by banner text)
    d_res = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "doctor"], capture_output=True, text=True, encoding="utf-8", check=True)
    d_obj = json.loads(d_res.stdout)
    assert d_obj["status"] == "ok" and "local_extension" in d_obj and d_obj["local_extension"]["claude_junction_target_ok"] is True

    # 3. multi-file validate with --fix must return single valid JSON
    c1 = tmp_path / "v1.json"
    c2 = tmp_path / "v2.json"
    local_guard.init_preset("tpl_neb_barrier", c1, target="journal")
    local_guard.init_preset("tpl_mlip_error_cdf", c2, target="journal")
    v_res = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "validate", str(c1), str(c2), "--target", "journal", "--fix"], capture_output=True, text=True, encoding="utf-8", check=True)
    v_obj = json.loads(v_res.stdout)
    assert v_obj["status"] == "ok" and v_obj["validated_count"] == 2


def test_mcp_scientific_inspect_and_strict_6_tool_budget(tmp_path: Path):
    assert len(mcp_server.TOOLS) == 6, f"MCP tool count drifted from 6: {len(mcp_server.TOOLS)}"
    neb = tmp_path / "neb.dat"
    neb.write_text("0 0.0 -500.0 0.0\n1 1.5 -498.8 0.0\n2 3.0 -499.9 0.0\n", encoding="utf-8")
    resp = mcp_server._dispatch_tool("origin_inspect", {"path": str(neb)})
    assert resp["exit_code"] == 0
    parsed = json.loads(resp["stdout"])
    assert parsed["format"] == "vasp_neb" and "style_recommendation" in parsed


def test_vesta_bridge_bom_free_and_vasp4_poscar_render(tmp_path: Path):
    import vesta_bridge
    vb_bytes = (POST_DIR / "vesta_bridge.py").read_bytes()
    assert not vb_bytes.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM still present in vesta_bridge.py"

    # VASP 4 POSCAR (no element line on line 5; counts directly on line 5)
    poscar4 = tmp_path / "POSCAR"
    poscar4.write_text(
        "Hf O cubic\n1.0\n5.12 0.0 0.0\n0.0 5.12 0.0\n0.0 0.0 5.12\n1 2\nDirect\n0.0 0.0 0.0\n0.25 0.25 0.25\n0.75 0.75 0.75\n",
        encoding="utf-8",
    )
    cell, pos, syms = vesta_bridge._read_poscar_pure(poscar4)
    assert syms == ["Hf", "O", "O"] and len(pos) == 3

    cif_dummy = tmp_path / "test.cif"
    cif_dummy.write_text("data_test\n", encoding="utf-8")
    try:
        import ase  # noqa: F401
    except ImportError:
        cif_res = vesta_bridge.render_structure_png(cif_dummy, tmp_path / "out_cif")
        assert cif_res["status"] == "error" and cif_res["error_code"] == "CIF_REQUIRES_ASE"


def test_switch_origin_sync_junction_and_ingest_error_json_contracts(tmp_path: Path):
    invoke_ps1 = SCRIPTS_DIR / "invoke_local.ps1"

    sw_res = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "switch-origin"], capture_output=True, text=True, encoding="utf-8", check=True)
    sw_obj = json.loads(sw_res.stdout)
    assert sw_obj["status"] == "ok" and "switch_commands" in sw_obj

    sj_res = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "sync-junction", "-CheckOnly"], capture_output=True, text=True, encoding="utf-8", check=True)
    sj_obj = json.loads(sj_res.stdout)
    assert sj_obj["status"] == "ok" and sj_obj["ok"] is True

    bad_ing = subprocess.run(["pwsh", "-NoProfile", "-File", str(invoke_ps1), "ingest-data", str(tmp_path / "missing_data.csv")], capture_output=True, text=True, encoding="utf-8")
    assert bad_ing.returncode == 10
    bad_ing_obj = json.loads(bad_ing.stdout)
    assert bad_ing_obj["error_code"] == "DATA_FILE_NOT_FOUND"


def test_grouped_bar_real_data_and_non_panel_color_lock(tmp_path: Path):
    bar_csv = tmp_path / "models_rmse.csv"
    bar_csv.write_text("Model,Force RMSE (meV/A)\nNEP4,148.0\nDPA-3,72.5\n", encoding="utf-8")
    out_bar = tmp_path / "bar.json"
    local_guard.init_preset("tpl_grouped_bar", out_bar, target="journal", data_path=bar_csv, color_lock=True)
    cfg_bar = json.loads(out_bar.read_text(encoding="utf-8"))
    bar_series = cfg_bar["panels"][0]["layers"][0]["series"]
    assert [s["name"] for s in bar_series] == ["NEP4", "DPA-3"]
    assert bar_series[0]["color"].upper() == "#D64045"
    assert bar_series[1]["color"].upper() == "#008B8B"
    assert cfg_bar["panels"][0]["y1_axis"]["limits"][1] > 160.0

    # Reference line 'P90 ref' in tpl_mlip_error_cdf must NOT be hijacked by DFT 'ref' alias
    cdf_cfg = chart_templates.build_template_config("tpl_mlip_error_cdf", target="journal", color_lock=True)
    p90_ser = cdf_cfg["panels"][0]["layers"][0]["series"][0]
    assert p90_ser["name"] == "P90 ref" and p90_ser["color"].upper() == "#555555"

    # Non-panel templates (violin, forest_ci, dumbbell) must also honor --color-lock
    v_cfg = chart_templates.build_template_config("tpl_violin_dist", target="journal", color_lock=True)
    v_colors = {g["name"]: g["color"].upper() for g in v_cfg["groups"]}
    assert v_colors["DPA-3"] == "#008B8B" and v_colors["NEP4"] == "#D64045"

    d_cfg = chart_templates.build_template_config("tpl_dumbbell_delta", target="journal", color_lock=True)
    assert d_cfg["after_color"].upper() == "#008B8B"  # DPA-3 + LES
    assert d_cfg["before_color"].upper() == "#64748B"  # Short-range MLIP -> Control


def test_vesta_bridge_blank_comment_and_negative_volume_scale(tmp_path: Path):
    import numpy as np
    import vesta_bridge

    # Blank comment line 0 + negative volume scale (-125.0 A^3 -> eff_scale = 5.0) + Cartesian coords
    poscar_vol = tmp_path / "CONTCAR"
    poscar_vol.write_text(
        "\n-125.0\n1.0 0.0 0.0\n0.0 1.0 0.0\n0.0 0.0 1.0\nHf O\n1 1\nCartesian\n0.0 0.0 0.0\n0.5 0.5 0.5\n",
        encoding="utf-8",
    )
    cell, pos, syms = vesta_bridge._read_poscar_pure(poscar_vol)
    assert syms == ["Hf", "O"]
    assert abs(float(cell[0, 0]) - 5.0) < 1e-6
    assert np.allclose(pos[1], [2.5, 2.5, 2.5]), f"Negative volume scale corrupted Cartesian coords: {pos[1]}"

    out_png = tmp_path / "crystal_render.png"
    vesta_bridge._render_ase_3d_fallback(poscar_vol, out_png, {"Hf": "#3B6EA5", "O": "#D94E4E"})
    assert out_png.is_file() and out_png.stat().st_size > 5000

    missing_res = vesta_bridge.render_structure_png(tmp_path / "no_such_POSCAR", tmp_path / "out_missing")
    assert missing_res["status"] == "error" and missing_res["error_code"] == "STRUCTURE_NOT_FOUND"


def test_mcp_dirty_csv_inspect_and_missing_file_fastfail(tmp_path: Path):
    missing = mcp_server._dispatch_tool("origin_inspect", {"path": str(tmp_path / "nope.dat")})
    assert missing["exit_code"] == 10
    assert json.loads(missing["stdout"])["error_code"] == "FILE_NOT_FOUND"

    # Headerless VTST neb.dat renamed to custom .dat filename
    custom_neb = tmp_path / "ev02_climb.dat"
    custom_neb.write_text("% VTST climb\n0 0.00 -512.40 0.00\n1 1.12 -511.25 0.03\n2 2.24 -512.30 0.00\n", encoding="utf-8")
    insp = mcp_server._dispatch_tool("origin_inspect", {"path": str(custom_neb)})
    assert insp["exit_code"] == 0
    obj = json.loads(insp["stdout"])
    assert obj["format"] == "vasp_neb"


def test_repo_zero_bom_zero_hardcoded_user_and_progressive_disclosure():
    assert not (REPO_ROOT / "templates").exists(), "Obsolete empty templates/ directory still exists"
    assert (REPO_ROOT / "references" / "templates_and_themes.md").is_file()
    assert (REPO_ROOT / "references" / "annotations_and_troubleshooting.md").is_file()

    exts = {".py", ".ps1", ".md", ".json", ".yml", ".toml"}
    skip_dirs = {".git", "__pycache__", ".pytest_cache"}
    user_pat = "Users" + "\\" + "PC"
    user_pat_posix = "Users" + "/" + "PC"
    for p in REPO_ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        raw = p.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {p.relative_to(REPO_ROOT)}"
        txt = raw.decode("utf-8", errors="replace")
        assert user_pat not in txt and user_pat_posix not in txt, f"Hardcoded user path found in {p.relative_to(REPO_ROOT)}"


def test_v14_version_consistency_grand_themes_smart_legend_and_visual_qa(tmp_path: Path):
    import style_advisor

    # 1. Software & version self-consistency (v1.9.0 across pyproject, local_guard, themes, scenario_rules)
    pyproject_txt = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.11.0"' in pyproject_txt
    assert local_guard.SKILL_VERSION == "1.11.0"
    hc = local_guard.health_check()
    assert hc["version"] == "1.11.0"
    assert isinstance(hc["upstream_pipeline_ok"], bool)
    if not (os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")):
        assert hc["upstream_pipeline_ok"] is True

    # 2. All 10 themes & 3 newly absorbed grand editorial themes route and pass WCAG contrast screening
    themes = chart_templates.load_themes()
    assert len(themes) >= 11
    for j_name, expected_th in (
        ("joule", "cell_joule_editorial"),
        ("nature_materials", "nature_materials_airy"),
        ("science", "science_aaas_grand"),
    ):
        rec = style_advisor.recommend_style(journal=j_name, n_series=6)
        assert rec["recommended_theme"] == expected_th
        assert rec["palette_screen"]["bg_contrast_ok"] is True

    # 3. Smart empty-corner legend placement: endothermic curve peaking on right auto-flips to interior_upper_left
    rising_csv = tmp_path / "rising.csv"
    rising_csv.write_text("Coord,DFT,DPA-3\n0.0,0.0,0.0\n0.25,0.2,0.22\n0.75,1.15,1.12\n1.0,1.35,1.32\n", encoding="utf-8")
    cfg_rise = chart_templates.build_template_config("tpl_neb_barrier", target="journal", theme_name="cell_joule_editorial", data_path=rising_csv)
    assert cfg_rise["panels"][0]["legend_style"] == "interior_upper_left"

    # 4. Upgraded 4-edge + blank-render + aesthetic_score visual inspection & composite visual_qa
    blank_png = tmp_path / "blank.png"
    Image.new("RGB", (320, 240), (255, 255, 255)).save(blank_png)
    b_aud = local_guard.audit_png_edge_clip(blank_png)
    assert b_aud["status"] == "error" and any(e["code"] == "PNG_NEARLY_BLANK" for e in b_aud["blocking_errors"])

    good_png = tmp_path / "good_panel.png"
    im = Image.new("RGB", (420, 320), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.line([(65, 36), (65, 260)], fill=(38, 45, 56), width=2)
    dr.line([(65, 260), (375, 260)], fill=(38, 45, 56), width=2)
    dr.line([(70, 240), (200, 95), (365, 210)], fill=(200, 75, 49), width=4)
    im.save(good_png)
    g_aud = local_guard.audit_png_edge_clip(good_png)
    assert g_aud["status"] == "ok"
    assert g_aud["visual_quality"]["aesthetic_score"] >= 90.0
    assert g_aud["visual_quality"]["canvas_occupancy_pct"] > 50.0

    good_png2 = tmp_path / "good_panel2.png"
    im.save(good_png2)
    comp = compose_journal_figure.compose_journal_figure([good_png, good_png2], tmp_path / "comp_1x2.png", layout="1x2")
    assert comp["status"] == "ok" and comp["visual_qa"]["ok"] is True and comp["visual_qa"]["max_row_spine_drift_px"] == 0


def test_all_24_templates_distinct_and_pass_local_guard_across_journal_and_ppt(tmp_path: Path):
    assert len(chart_templates.TEMPLATE_CATALOG) == 27
    seen_signatures = set()
    for tpl_id in sorted(chart_templates.TEMPLATE_CATALOG.keys()):
        for tgt in ("journal", "ppt"):
            out_p = tmp_path / f"{tpl_id}_{tgt}.json"
            res = local_guard.init_preset(tpl_id, out_p, target=tgt, theme_name="dft_mlip_nature")
            assert res["status"] == "ok", f"init_preset failed for {tpl_id} ({tgt}): {res}"
            val = local_guard.validate_config(out_p, target=tgt)
            assert val["status"] == "ok", f"validate_config failed for {tpl_id} ({tgt}): {val}"
            if tgt == "journal":
                cfg = json.loads(out_p.read_text(encoding="utf-8"))
                sig = (cfg.get("mode"), cfg["panels"][0]["panel_id"] if cfg.get("panels") else cfg.get("title"))
                seen_signatures.add((tpl_id, sig))
    # Ensure tpl_device_dual_y no longer falls through to tpl_box_jitter's panel_dist
    dev_cfg = chart_templates.build_template_config("tpl_device_dual_y", target="journal")
    assert dev_cfg["panels"][0]["panel_id"] in ("panel_ted_dual", "panel_nelec_dual")


def test_v141_template_element_matching_tick_bitmask_and_lifecycle():
    import opju_polish

    # 1. Default tpl_neb_barrier has 65-pt smooth curves, generous top headroom, and open-circle DFT truth
    neb_cfg = chart_templates.build_template_config("tpl_neb_barrier", target="journal", theme_name="dft_mlip_nature")
    p_neb = neb_cfg["panels"][0]
    assert p_neb["legend_style"] == "interior_upper_right"
    assert p_neb["y1_axis"]["limits"][1] >= 1.52
    assert len(p_neb["layers"][0]["series"][0]["x"]) == 65
    assert p_neb["layers"][1]["series"][0]["marker_style"] == "circle_open"
    assert p_neb["layers"][1]["series"][0]["color"] == "#000000"

    # 2. tpl_dual_y binds distinct non-black colors to Y1 & Y2 axes and clean rich label on Y2
    dy_cfg = chart_templates.build_template_config("tpl_dual_y", target="journal", theme_name="dft_mlip_nature")
    p_dy = dy_cfg["panels"][0]
    assert p_dy["x_axis"].get("major_step") == 300 and "tick_step" not in p_dy["x_axis"]
    c_y1 = p_dy["y1_axis"]["color"]
    c_y2 = p_dy["y2_axis"]["color"]
    assert c_y1.lower() != "#000000" and c_y2.lower() != "#000000" and c_y1.lower() != c_y2.lower()
    assert p_dy["layers"][0]["series"][0]["color"] == c_y1
    assert p_dy["layers"][1]["series"][0]["color"] == c_y2
    assert "origin_rich_label" in p_dy["y2_axis"]

    dev_cfg = chart_templates.build_template_config("tpl_device_dual_y", target="journal", palette_name="ted_crimson_violet")
    p_dev = dev_cfg["panels"][0]
    assert p_dev["x_axis"].get("major_step") == 0.3
    assert p_dev["y1_axis"]["limits"][1] >= 1e-4 and p_dev["y2_axis"]["limits"][1] >= 8.0

    # Linear & log10 _axis_frac <-> _frac_to_axis round-trip precision
    assert abs(opju_polish._frac_to_axis(opju_polish._axis_frac(0.35, -0.05, 1.05), -0.05, 1.05) - 0.35) < 1e-9
    assert abs(opju_polish._frac_to_axis(opju_polish._axis_frac(1e-7, 1e-11, 1e-4, is_log=True), 1e-11, 1e-4, is_log=True) - 1e-7) < 1e-12
    # Unclamped differential anchor-shift identity for out-of-range callout x (e.g. cx=-8.42 on [-9.65, -8.95])
    raw_xf = opju_polish._axis_frac_raw(-8.42, -9.65, -8.95)
    assert raw_xf > 1.70
    ll_c, lw_c, ow_c = 25.0, 56.0, 29.0
    for alpha in (0.0, 0.5, 1.0):
        ol_c = ll_c + raw_xf * lw_c - alpha * ow_c
        cl_c = 50.0
        new_xf = raw_xf + (cl_c - ol_c) / lw_c
        ol_after = ll_c + new_xf * lw_c - alpha * ow_c
        assert abs(ol_after - cl_c) < 1e-9

    # Explicit quantitative major_step enforcement & <=6 tick un-tilting
    class _MockApp:
        def __init__(self, vals):
            self._vals = vals
        def LT_evaluate(self, expr):
            return self._vals[expr]

    class _MockLayer:
        def __init__(self):
            self.cmds = []
        def lt_exec(self, cmd):
            self.cmds.append(cmd)

    m_app = _MockApp({"layer.x.from": 450.0, "layer.x.to": 1950.0, "layer.y.from": 12.0, "layer.y.to": 58.0})
    m_gl = _MockLayer()
    assert opju_polish._apply_panel_major_steps(m_app, m_gl, p_dy, is_dual_overlay=False) is True
    assert any("layer.x.inc = 300;" in c and "layer.x.firstTick = 600;" in c and "layer.x.label.rotate = 0;" in c for c in m_gl.cmds)

    m_app_dev = _MockApp({"layer.x.from": -0.65, "layer.x.to": 0.75})
    m_gl_dev = _MockLayer()
    assert opju_polish._apply_panel_major_steps(m_app_dev, m_gl_dev, p_dev, is_dual_overlay=False) is True
    assert any("layer.x.inc = 0.3;" in c and "layer.x.firstTick = -0.6;" in c and "layer.x.label.rotate = 0;" in c for c in m_gl_dev.cmds)

    m_app_cat = _MockApp({"layer.x.label.pt": 22.47, "layer.y.label.pt": 9.84})
    m_gl_cat = _MockLayer()
    assert opju_polish._harmonize_axis_tick_label_pt(m_app_cat, m_gl_cat) is True
    assert any("layer.x.label.pt = 9.8400;" in c for c in m_gl_cat.cmds)

    # 3. opju_polish source must never emit invalid LabTalk 'layer.frame = 0' or 'layer.x2.showAxes = 0'
    polish_src = (REPO_ROOT / "scripts" / "opju_polish.py").read_text(encoding="utf-8")
    assert "layer.frame = 0" not in polish_src
    assert "layer.x2.showAxes = 0" not in polish_src
    assert "Legend.bold" not in polish_src
    assert "xb.bold" not in polish_src
    assert "yl.bold" not in polish_src
    assert "label.fsize" not in polish_src
    assert "as_posix()" not in polish_src
    assert "sciorigin_local_set_layer_frame" in polish_src
    assert "sciorigin_local_add_band" in polish_src
    assert "sciorigin_local_style_callout" in polish_src
    opju_polish.reset_session_state()

    # 4. Contiguous _detect_plot_box ignores dense bottom axis-title text and detects colored Dual-Y spines
    im_box = Image.new("RGB", (500, 380), (255, 255, 255))
    dr_box = ImageDraw.Draw(im_box)
    # Colored left Y1 (#0072B2) + colored right Y2 (#D55E00) + charcoal bottom X spine
    dr_box.line([(80, 30), (80, 300)], fill=(0, 114, 178), width=2)
    dr_box.line([(450, 30), (450, 300)], fill=(213, 94, 0), width=2)
    dr_box.line([(80, 300), (450, 300)], fill=(30, 41, 59), width=2)
    # Dense broken bold glyph blocks at y=348..356 spanning >50% of width (must NOT hijack bottom spine y=300)
    for x_glyph in range(100, 430, 12):
        dr_box.rectangle([x_glyph, 348, x_glyph + 7, 356], fill=(0, 0, 0))
    detected = compose_journal_figure._detect_plot_box(im_box)
    assert detected is not None
    assert abs(detected[1] - 30) <= 3 and abs(detected[3] - 300) <= 3

    # Interrupted left vertical spine (white callout box erasing y=75..110) must still recover true top y=30
    dr_box.rectangle([60, 75, 120, 110], fill=(255, 255, 255))
    detected_broken = compose_journal_figure._detect_plot_box(im_box)
    assert detected_broken is not None and abs(detected_broken[1] - 30) <= 3
    dl, dt, dr_x, db = detected
    assert abs(dl - 80) <= 2 and abs(dt - 30) <= 2 and abs(dr_x - 450) <= 2 and abs(db - 300) <= 2


def test_v142_real_data_typography_grouped_bar_subdecade_log_and_neb_headroom(tmp_path: Path):
    import opju_polish
    import sci_typography

    # 1. Unicode sub/superscripts (r₁, Å², cm⁻³) convert to Origin rich-text to prevent Arial tofu boxes
    assert sci_typography.format_origin_richtext("Hessian residual r₁ (eV/Å²)") == r"Hessian residual r\-(1) (eV/Å\+(2))"
    assert sci_typography.format_origin_richtext(r"\b(Residual r₁)") == r"\b(Residual r\-(1))"

    # 2. _sanitize_series_name strips trailing unit parens but keeps non-unit qualifiers & replaces '_'
    assert chart_templates._sanitize_series_name("D4 MAE (meV)") == "D4 MAE"
    assert chart_templates._sanitize_series_name("0Vo (Bulk)") == "0Vo Bulk"
    assert chart_templates._sanitize_series_name("ev_02 (O79)") == "ev-02 O79"

    # 3. tpl_grouped_bar routes multi-metric categorical CSV to bar_grouped_gradient with show_legend=True
    csv_bar = tmp_path / "d4.csv"
    csv_bar.write_text("Model,D4 MAE (meV),D4 P90 (meV)\nS3,111.18,166.89\nS4,49.52,74.80\n", encoding="utf-8")
    cfg_bar = chart_templates.build_template_config("tpl_grouped_bar", target="journal", data_path=csv_bar)
    assert cfg_bar["show_legend"] is True
    ly_bar = cfg_bar["panels"][0]["layers"][0]
    assert ly_bar["mark"] == "bar_grouped_gradient"
    assert [s["name"] for s in ly_bar["series"]] == ["D4 MAE", "D4 P90"]
    assert ly_bar["categories"] == ["S3", "S4"]

    # 4. tpl_mlip_learning_curve keeps sub-decade X (ratio 4.0 < 8.0) linear while log10 Y (>= 8.0)
    csv_lc = tmp_path / "lc.csv"
    csv_lc.write_text("delta (Å),ev_02 (O79)\n0.006,0.00382\n0.012,0.01365\n0.024,0.04727\n", encoding="utf-8")
    cfg_lc = chart_templates.build_template_config("tpl_mlip_learning_curve", target="journal", data_path=csv_lc)
    assert cfg_lc["panels"][0]["x_axis"].get("scale") != "log10"
    assert cfg_lc["panels"][0]["y1_axis"].get("scale") == "log10"

    # 5. tpl_neb_barrier preserves 2-layer smooth PCHIP MEP + hollow-circle charcoal DFT Ref & central-peak headroom
    csv_neb = tmp_path / "neb.csv"
    csv_neb.write_text(
        "Reaction coordinate,ML Fixed-EP,DFT Ref [DEV]\n"
        "0.0,0.0,0.0\n0.17,0.31,\n0.33,0.95,\n0.5,1.34,1.85\n0.67,0.91,\n0.83,0.35,\n1.0,0.30,0.26\n",
        encoding="utf-8",
    )
    cfg_neb = chart_templates.build_template_config("tpl_neb_barrier", target="journal", data_path=csv_neb)
    assert len(cfg_neb["panels"][0]["layers"]) == 2
    assert len(cfg_neb["panels"][0]["layers"][0]["series"][0]["x"]) == 73
    s_dft = [s for s in cfg_neb["panels"][0]["layers"][1]["series"] if "DFT" in s["name"]][0]
    assert s_dft["color"] == "#1A1A1A" and s_dft["marker_style"] == "circle_open" and s_dft["line_style"] == "none"
    assert cfg_neb["panels"][0]["y1_axis"]["limits"][1] >= 2.45

    # 6. Sub-decade log-axis guard in opju_polish._apply_panel_major_steps
    class _MockAppLog:
        def __init__(self, vals):
            self._vals = vals
        def LT_evaluate(self, expr):
            return self._vals.get(expr, 1.0)

    class _MockLayerLog:
        def __init__(self):
            self.cmds = []
        def lt_exec(self, cmd):
            self.cmds.append(cmd)

    m_app = _MockAppLog({"layer.x.type": 2, "layer.x.from": 0.0045, "layer.x.to": 0.032, "layer.y.type": 2, "layer.y.from": 0.001, "layer.y.to": 0.1})
    m_gl = _MockLayerLog()
    assert opju_polish._apply_panel_major_steps(m_app, m_gl, {}, is_dual_overlay=False) is True
    assert any("layer.x.inc = 1; layer.x.minorTicks = 0;" in c for c in m_gl.cmds)
    assert not any("layer.y.inc = 1;" in c for c in m_gl.cmds)


def test_v150_reviewer_aesthetic_and_data_form_upgrades(tmp_path: Path):
    import opju_polish
    import style_advisor

    # 1. Strip 2-edge 1px Origin page-export grey border rim so whitespace trimming works seamlessly
    im_rim = Image.new("RGB", (420, 320), (255, 255, 255))
    dr_rim = ImageDraw.Draw(im_rim)
    dr_rim.line([(0, 319), (419, 319)], fill=(160, 160, 160), width=1)
    dr_rim.line([(419, 0), (419, 319)], fill=(160, 160, 160), width=1)
    dr_rim.line([(80, 40), (80, 240)], fill=(31, 36, 43), width=2)
    dr_rim.line([(80, 240), (340, 240)], fill=(31, 36, 43), width=2)
    trimmed = compose_journal_figure._trim_whitespace(im_rim, pad_px=6)
    assert trimmed.width < 300 and trimmed.height < 230

    # 2. Multi-series shared-X error-bar curves auto-apply x_dodge to eliminate black barbed-wire overlap
    csv_band = tmp_path / "force.csv"
    csv_band.write_text(
        "T (K),0Vo,0Vo_sd,1Vo,1Vo_sd,2Vo,2Vo_sd\n300,1.6,0.4,2.2,0.5,2.5,0.4\n1500,4.3,1.2,5.1,1.1,5.6,0.9\n3000,8.7,2.1,9.9,1.8,9.4,1.5\n",
        encoding="utf-8",
    )
    cfg_band = chart_templates.build_template_config("tpl_line_band", target="journal", data_path=csv_band)
    xs_per_series = [s["x"][0] for s in cfg_band["panels"][0]["layers"][0]["series"]]
    assert len(set(xs_per_series)) == 3 and xs_per_series[0] < 300.0 < xs_per_series[2]

    # 3. Quantile-pair (MAE <= P90) CSV routes cleanly into sorted range-dumbbell & style_advisor recommends tpl_dumbbell_delta
    csv_db = tmp_path / "d4_qeq.csv"
    csv_db.write_text("Model,D4 MAE (meV),D4 P90 (meV)\nS3,111.18,166.89\nS4,49.52,74.80\nS7a,202.54,358.86\n", encoding="utf-8")
    cfg_db = chart_templates.build_template_config("tpl_dumbbell_delta", target="journal", data_path=csv_db)
    assert cfg_db["categories"] == ["S7a", "S3", "S4"]
    assert "meV" in cfg_db["x_label"]
    adv = style_advisor.recommend_style(journal="nature_materials", data_type="mae_p90", n_series=2)
    assert adv["recommended_templates"][0] == "tpl_dumbbell_delta"

    # 4. Dyadic step-halving sub-decade log X axis keeps Log10 scale with dyadic major tick stepping & Greek rich-text
    import sci_typography
    assert sci_typography.format_origin_richtext("ΔE = −0.51 eV") == r"\g(D)E = -0.51 eV"
    assert sci_typography.format_origin_richtext("O(δ²)") == r"O(\g(d)\+(2))"

    class _MockAppDyadic:
        def LT_evaluate(self, expr):
            return {"layer.x.type": 2, "layer.x.from": 4.8, "layer.x.to": 28.0}.get(expr, 1.0)
    class _MockLayerDyadic:
        def __init__(self): self.cmds = []
        def lt_exec(self, cmd): self.cmds.append(cmd)
    m_gl_d = _MockLayerDyadic()
    p_dyadic = {"layers": [{"series": [{"x": [6.0, 12.0, 24.0], "y": [0.003, 0.012, 0.048]}]}]}
    assert opju_polish._apply_panel_major_steps(_MockAppDyadic(), m_gl_d, p_dyadic) is True
    assert any("layer.x.inc = 0.30103;" in c and "layer.x.firstTick = 6;" in c for c in m_gl_d.cmds)


def test_v16_band_pdos_closed_loop_and_physics_guardrails(tmp_path: Path):
    import style_advisor

    # 1. SKILL.md contains the 3 mandatory v1.6.0 closed-loop gates
    skill_txt = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert "物理意图简报" in skill_txt
    assert "文献参考图品味提取" in skill_txt
    assert "VLM 实跑视觉复盘" in skill_txt

    # 2. Templates tpl_dft_band & tpl_dft_pdos_vertical build cleanly & pass local_guard
    band_p = tmp_path / "band.json"
    pdos_p = tmp_path / "pdos.json"
    local_guard.init_preset("tpl_dft_band", band_p, target="journal")
    local_guard.init_preset("tpl_dft_pdos_vertical", pdos_p, target="journal")
    assert local_guard.validate_config(band_p, target="journal")["status"] == "ok"
    assert local_guard.validate_config(pdos_p, target="journal")["status"] == "ok"

    band_cfg = json.loads(band_p.read_text(encoding="utf-8"))
    pdos_cfg = json.loads(pdos_p.read_text(encoding="utf-8"))
    assert band_cfg["panels"][0]["x_axis"]["k_ticks"][0]["label"] == "\\g(G)"
    assert pdos_cfg["canvas_aspect"] == "dos_narrow"
    assert pdos_cfg["panels"][0]["y1_axis"]["hide_labels"] is True
    assert pdos_cfg["panels"][0]["y1_axis"]["hide_title"] is True
    assert pdos_cfg["panels"][0]["x_axis"]["limits"][1] <= 60.0

    # 3. style_advisor routes band_dos to tpl_dft_band + tpl_dft_pdos_vertical
    adv = style_advisor.recommend_style(data_type="band_dos", journal="nature_materials")
    assert adv["recommended_templates"][:2] == ["tpl_dft_band", "tpl_dft_pdos_vertical"]

    # 4. opju_polish legend sanitizer strips VBM0 / EF0 / skip_legend entries
    dirty_leg = "\\l(1) VBM0\n\\l(2) Total DOS\n\\l(3) O 2p\n\\l(4) Hf 5d\n\\l(5) EF0"
    clean_leg = opju_polish._sanitize_legend_text(dirty_leg, {"VB_2"})
    assert "VBM0" not in clean_leg and "EF0" not in clean_leg
    assert "Total DOS" in clean_leg and "O 2p" in clean_leg and "Hf 5d" in clean_leg

    # 5. Deterministic physics guardrails + --fix auto-repair
    bad_band = tmp_path / "bad_band.json"
    b_obj = json.loads(band_p.read_text(encoding="utf-8"))
    b_obj["panels"][0]["x_axis"].pop("k_ticks", None)
    b_obj["panels"][0]["x_axis"]["label"] = "k-path: G | X | S | Y | G | Z"
    b_obj["show_legend"] = True
    b_obj["panels"][0]["layers"][0]["series"][0]["meta"] = {}  # VBM0 leaks into legend
    b_obj["coupled_peer_y_limits"] = [-3.0, 7.0]  # mismatch with [-1.5, 5.5]
    bad_band.write_text(json.dumps(b_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    v_bad = local_guard.validate_config(bad_band, target="journal")
    bad_codes = {e["code"] for e in v_bad["blocking_errors"]}
    assert "BAND_NUMERIC_KPATH_AXIS" in bad_codes
    assert "LEGEND_REFERENCE_LINE_LEAK" in bad_codes
    assert "COUPLED_Y_AXIS_MISMATCH" in bad_codes

    # Test --fix on bare G in k_ticks + VBM0 leak + squashed DOS peak
    fix_dos = tmp_path / "fix_dos.json"
    d_obj = json.loads(pdos_p.read_text(encoding="utf-8"))
    d_obj["panels"][0]["layers"][0]["series"][0]["meta"] = {}
    d_obj["panels"][0]["x_axis"]["limits"] = [0.0, 200.0]  # squashes ~19.4 peak to <10%
    fix_dos.write_text(json.dumps(d_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    v_sq = local_guard.validate_config(fix_dos, target="journal")
    sq_codes = {e["code"] for e in v_sq["blocking_errors"]}
    assert "LEGEND_REFERENCE_LINE_LEAK" in sq_codes
    assert "DOS_INGAP_FEATURE_SQUASHED" in sq_codes
    v_fixed = local_guard.validate_config(fix_dos, target="journal", fix=True)
    assert v_fixed["status"] == "ok", f"Expected --fix to repair DOS config, got: {v_fixed}"

    # 6. Asymmetric band_dos composer produces 0-px spine drift
    img_band = Image.new("RGB", (900, 700), (255, 255, 255))
    db = ImageDraw.Draw(img_band)
    db.rectangle([140, 60, 860, 600], outline=(20, 20, 20), width=3)
    img_dos = Image.new("RGB", (420, 700), (255, 255, 255))
    dd = ImageDraw.Draw(img_dos)
    dd.rectangle([30, 60, 390, 600], outline=(20, 20, 20), width=3)
    p_b = tmp_path / "p_band.png"
    p_d = tmp_path / "p_dos.png"
    img_band.save(p_b)
    img_dos.save(p_d)
    comp = compose_journal_figure.compose_journal_figure(
        [p_b, p_d],
        out_png=tmp_path / "band_dos_comp.png",
        layout="band_dos",
        width_mm=183.0,
        dpi=300,
    )
    assert comp["status"] == "ok" and comp["layout"] == "band_dos"
    assert comp["visual_qa"]["max_row_spine_drift_px"] <= 1
    w_band = comp["panels"][0]["box_px"][2] - comp["panels"][0]["box_px"][0]
    w_dos = comp["panels"][1]["box_px"][2] - comp["panels"][1]["box_px"][0]
    assert w_band > w_dos * 1.8


def test_v17_physics_intent_engine_and_five_guardrails(tmp_path: Path):
    import physics_intent
    sys.path.insert(0, str(REPO_ROOT / "mcp"))
    import server as mcp_server  # noqa: E402

    assert local_guard.SKILL_VERSION == "1.11.0"

    # 1. All 8 physical scenes + fallback classification + column role assignment
    cases = [
        ("band_pdos", ["k_path", "Total_DOS", "Hf-5d", "O-2p", "VBM0"], [[0.0, 12.0, 2.0, 8.0, 0.0], [0.5, 4.0, 3.5, 0.5, 0.0]], "Band+PDOS"),
        ("dft_defect_formation", ["E_F - E_VBM (eV)", "Envelope", "Vo2+", "Vo+", "Vo0"], [[0.0, -1.2, -1.2, 2.15, 6.1], [3.35, 5.5, 5.5, 5.5, 6.1], [5.6, 6.1, 10.0, 7.75, 6.1]], ""),
        ("phonon_dispersion_phdos", ["k-path", "Soft_Mode (THz)", "Acoustic (THz)"], [[0.0, -1.8, 0.0], [0.5, -0.4, 3.2], [1.0, 2.1, 6.5]], "phonon dispersion"),
        ("mlip_parity", ["DFT energy (eV/atom)", "DPA-3 energy (eV/atom)", "Ideal y=x"], [[-9.5, -9.49, -9.5], [-9.2, -9.21, -9.2], [-9.0, -8.99, -9.0]], ""),
        ("neb_pathway", ["Reaction coordinate", "DFT Ref", "DPA-3"], [[0.0, 0.0, 0.0], [0.5, 1.18, 1.15], [1.0, 0.14, 0.13]], ""),
        ("arrhenius_transport", ["1000/T (K^-1)", "D_exp (cm^2/s)", "Arrhenius_fit"], [[0.5, 1e-4, 1.02e-4], [1.0, 1e-7, 9.8e-8], [1.5, 1e-10, 1.05e-10]], ""),
        ("device_iv_transfer", ["V_GS (V)", "I_DS (A)", "g_m (S)"], [[-0.5, 1e-11, 1e-9], [0.0, 1e-8, 1e-6], [0.5, 1e-4, 1e-3]], "MOSFET transfer"),
        ("md_rdf", ["r (A)", "g_Hf-O(r)", "g=1"], [[1.5, 0.0, 1.0], [2.1, 4.8, 1.0], [3.5, 1.05, 1.0]], ""),
    ]
    for expected_scene, hdrs, rows_data, hint in cases:
        plan = physics_intent.analyze_physics_intent(hdrs, rows=rows_data, intent_hint=hint)
        assert plan["scene_id"] == expected_scene, f"Expected {expected_scene}, got {plan['scene_id']} ({plan['evidence']})"
        assert len(plan["physical_intent_brief_lines"]) == 4
        assert plan["column_roles"][0]["role"] == "x_domain"

    # Specific role checks: VBM0 / Ideal y=x / g=1 -> reference_or_dropped; Arrhenius_fit -> uncertainty_or_fit; DFT Ref -> truth_anchor
    p_neb = physics_intent.analyze_physics_intent(["Reaction coordinate", "DFT Ref", "DPA-3", "DPA-3_sd"], rows=[[0.0, 0.0, 0.0, 0.01], [0.5, 1.18, 1.15, 0.04], [1.0, 0.14, 0.13, 0.02]])
    role_map = {c["column"]: c["role"] for c in p_neb["column_roles"]}
    assert role_map["DFT Ref"] == "truth_anchor"
    assert role_map["DPA-3"] == "primary_hero"
    assert role_map["DPA-3_sd"] == "uncertainty_or_fit"

    # 2. MCP server exposes band_dos layout and intent_hint on origin_inspect
    tool_by_name = {t["name"]: t for t in mcp_server.TOOLS}
    assert "band_dos" in tool_by_name["origin_run_batch"]["inputSchema"]["properties"]["compose_layout"]["enum"]
    assert "intent_hint" in tool_by_name["origin_inspect"]["inputSchema"]["properties"]

    # 3. Guardrail 5: DEFECT_EF_OUTSIDE_BANDGAP block + --fix
    def_p = tmp_path / "defect_bad.json"
    local_guard.init_preset("tpl_dft_defect_formation", def_p, target="journal")
    assert local_guard.validate_config(def_p, target="journal")["status"] == "ok"
    d_cfg = json.loads(def_p.read_text(encoding="utf-8"))
    d_cfg["panels"][0]["x_axis"]["limits"] = [-1.0, 7.5]
    d_cfg["panels"][0]["layers"][0]["series"][1]["line_style"] = "solid"
    def_p.write_text(json.dumps(d_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    v_def = local_guard.validate_config(def_p, target="journal")
    assert "DEFECT_EF_OUTSIDE_BANDGAP" in {e["code"] for e in v_def["blocking_errors"]}
    assert local_guard.validate_config(def_p, target="journal", fix=True)["status"] == "ok"

    # 4. Guardrail 6: PHONON_IMAGINARY_MODE_CLIPPED block + --fix
    ph_p = tmp_path / "phonon_bad.json"
    ph_cfg = {
        "mode": "chart_grammar",
        "title": "Phonon Dispersion with Soft Mode",
        "output_dir": str(tmp_path / "out_ph"),
        "journal_spec": "nature_single_89mm",
        "panels": [{
            "panel_id": "panel_phonon",
            "title": "Phonon Dispersion",
            "x_axis": {"label": "Wavevector", "k_ticks": [{"pos": 0.0, "label": "\\g(G)"}, {"pos": 1.0, "label": "X"}]},
            "y1_axis": {"label": "Frequency", "unit": "THz", "limits": [0.0, 15.0]},
            "layers": [{"mark": "line_scatter", "series": [{"name": "Soft mode", "x": [0.0, 0.5, 1.0], "y": [-2.1, -0.5, 4.0], "color": "#0072B2"}]}],
        }],
    }
    ph_p.write_text(json.dumps(ph_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    v_ph = local_guard.validate_config(ph_p, target="journal")
    assert "PHONON_IMAGINARY_MODE_CLIPPED" in {e["code"] for e in v_ph["blocking_errors"]}
    assert local_guard.validate_config(ph_p, target="journal", fix=True)["status"] == "ok"
    assert json.loads(ph_p.read_text(encoding="utf-8"))["panels"][0]["y1_axis"]["limits"][0] < -2.1

    # 5. Guardrail 7: PARITY_ASYMMETRIC_AXES block + --fix
    par_p = tmp_path / "parity_bad.json"
    local_guard.init_preset("tpl_parity_scatter", par_p, target="journal")
    assert local_guard.validate_config(par_p, target="journal")["status"] == "ok"
    par_cfg = json.loads(par_p.read_text(encoding="utf-8"))
    par_cfg["panels"][0]["x_axis"]["limits"] = [-9.7, -8.9]
    par_cfg["panels"][0]["y1_axis"]["limits"] = [-9.6, -9.0]
    par_cfg["panels"][0]["x_axis"]["major_step"] = 0.2
    par_cfg["panels"][0]["y1_axis"]["major_step"] = 0.1
    par_cfg["panels"][0]["layers"][0]["series"][0]["meta"] = {}
    par_p.write_text(json.dumps(par_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    v_par = local_guard.validate_config(par_p, target="journal")
    assert "PARITY_ASYMMETRIC_AXES" in {e["code"] for e in v_par["blocking_errors"]}
    assert local_guard.validate_config(par_p, target="journal", fix=True)["status"] == "ok"
    par_fixed = json.loads(par_p.read_text(encoding="utf-8"))
    assert par_fixed["panels"][0]["x_axis"]["limits"] == par_fixed["panels"][0]["y1_axis"]["limits"]
    assert par_fixed["panels"][0]["layers"][0]["series"][0]["meta"]["skip_legend"] is True

    # 6. Guardrail 8: ARRHENIUS_LINEAR_Y_OR_ZIGZAG block + --fix
    arr_p = tmp_path / "arrhenius_bad.json"
    arr_cfg = {
        "mode": "chart_grammar",
        "title": "Arrhenius Oxygen Diffusivity",
        "output_dir": str(tmp_path / "out_arr"),
        "journal_spec": "nature_single_89mm",
        "panels": [{
            "panel_id": "panel_arrhenius",
            "title": "Arrhenius Plot",
            "x_axis": {"label": "1000/T", "unit": "K^-1"},
            "y1_axis": {"label": "Diffusivity D", "unit": "cm^2/s", "scale": "linear"},
            "layers": [{"mark": "line_scatter", "series": [
                {"name": "MD Data", "x": [0.5, 1.0, 1.5], "y": [1e-4, 1e-7, 1e-10], "color": "#000000", "line_style": "solid", "marker_style": "circle_open"},
                {"name": "Arrhenius Fit", "x": [0.5, 1.0, 1.5], "y": [1e-4, 1e-7, 1e-10], "color": "#D55E00", "line_style": "dash", "marker_style": "square_solid"},
            ]}],
        }],
    }
    arr_p.write_text(json.dumps(arr_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    v_arr = local_guard.validate_config(arr_p, target="journal")
    assert "ARRHENIUS_LINEAR_Y_OR_ZIGZAG" in {e["code"] for e in v_arr["blocking_errors"]}
    assert local_guard.validate_config(arr_p, target="journal", fix=True)["status"] == "ok"
    arr_fixed = json.loads(arr_p.read_text(encoding="utf-8"))
    assert arr_fixed["panels"][0]["y1_axis"]["scale"] == "log10"
    assert arr_fixed["panels"][0]["layers"][0]["series"][0]["line_style"] == "none"
    assert arr_fixed["panels"][0]["layers"][0]["series"][1]["marker_style"] == "none"

    # 7. Guardrail 9: DEVICE_SUBTHRESHOLD_SQUASHED block + --fix
    dev_p = tmp_path / "device_bad.json"
    dev_cfg = {
        "mode": "chart_grammar",
        "title": "MOSFET Transfer Characteristics",
        "output_dir": str(tmp_path / "out_dev"),
        "journal_spec": "nature_single_89mm",
        "panels": [{
            "panel_id": "panel_transfer",
            "title": "Transfer I-V",
            "x_axis": {"label": "V_GS", "unit": "V"},
            "y1_axis": {"label": "Drain current I_DS", "unit": "A", "scale": "linear"},
            "layers": [{"mark": "line_scatter", "series": [
                {"name": "V_DS=0.5V", "x": [-0.5, 0.0, 0.5], "y": [1e-11, 1e-8, 1e-4], "color": "#0072B2"},
            ]}],
        }],
    }
    dev_p.write_text(json.dumps(dev_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    v_dev = local_guard.validate_config(dev_p, target="journal")
    assert "DEVICE_SUBTHRESHOLD_SQUASHED" in {e["code"] for e in v_dev["blocking_errors"]}
    assert local_guard.validate_config(dev_p, target="journal", fix=True)["status"] == "ok"
    assert json.loads(dev_p.read_text(encoding="utf-8"))["panels"][0]["y1_axis"]["scale"] == "log10"


def test_v18_auto_intent_compiler_square_parity_and_polish_geometry(tmp_path: Path):
    import opju_polish

    # 1. Strict physical 1:1 square layer box math
    l_pct, t_pct, w_pct, h_pct = opju_polish.compute_square_layer_box(89.0, 65.0)
    phys_w = 89.0 * (w_pct / 100.0)
    phys_h = 65.0 * (h_pct / 100.0)
    assert abs(phys_w - phys_h) / phys_h < 0.01
    assert 15.0 <= l_pct <= 45.0 and 8.0 <= t_pct <= 20.0

    # 2. tpl_parity_scatter defaults to canvas_aspect == "square_1x1" and passes schema + validate
    par_p = tmp_path / "parity_sq.json"
    res_par = local_guard.init_preset("tpl_parity_scatter", par_p, target="journal")
    assert res_par["status"] == "ok"
    par_cfg = json.loads(par_p.read_text(encoding="utf-8"))
    assert par_cfg.get("canvas_aspect") == "square_1x1"
    assert local_guard.validate_config(par_p, target="journal")["status"] == "ok"

    # 3. init-preset auto --data across 4 representative raw CSVs -> zero blocking errors out-of-the-box
    csv_cases = [
        (
            "defect_raw.csv",
            "idx,E_F - E_VBM (eV),Vo2+ (eV),Vo+ (eV),Vo0 (eV)\n"
            "0,0.0,-1.2,2.15,6.1\n1,2.0,2.8,4.15,6.1\n2,3.5,5.8,5.65,6.1\n3,5.6,10.0,7.75,6.1\n",
            "dft_defect_formation",
            "HSE06 oxygen vacancy formation energy",
        ),
        (
            "parity_raw.csv",
            "DFT energy (eV/atom),DPA-3 energy (eV/atom),Ideal y=x\n"
            "-9.50,-9.49,-9.50\n-9.30,-9.31,-9.30\n-9.10,-9.09,-9.10\n-8.95,-8.96,-8.95\n",
            "mlip_parity",
            "MLIP parity",
        ),
        (
            "arrhenius_raw.csv",
            "1000/T (K^-1),D_exp (cm^2/s),Arrhenius_fit\n"
            "0.6,1.2e-4,1.1e-4\n0.9,3.5e-6,3.8e-6\n1.2,1.1e-7,1.0e-7\n1.5,3.2e-9,3.4e-9\n",
            "arrhenius_transport",
            "Arrhenius diffusivity",
        ),
        (
            "phonon_raw.csv",
            "k-path,Soft_Mode (THz),Acoustic (THz)\n"
            "0.0,-1.8,0.0\n0.5,-0.4,3.2\n1.0,2.1,6.5\n",
            "phonon_dispersion_phdos",
            "phonon dispersion",
        ),
    ]
    for fname, content, exp_scene, hint in csv_cases:
        csv_p = tmp_path / fname
        csv_p.write_text(content, encoding="utf-8")
        out_cfg = tmp_path / f"{csv_p.stem}.json"
        r_auto = local_guard.init_preset(
            "auto",
            out_cfg,
            target="journal",
            data_path=csv_p,
            intent_hint=hint,
            output_dir=str(tmp_path / f"out_{csv_p.stem}"),
        )
        assert r_auto["status"] == "ok", f"auto failed for {fname}: {r_auto}"
        assert r_auto["scene_id"] == exp_scene
        v_res = local_guard.validate_config(out_cfg, target="journal")
        assert v_res["status"] == "ok", f"validate failed for {fname}: {v_res['blocking_errors']}"
        cfg_obj = json.loads(out_cfg.read_text(encoding="utf-8"))
        if exp_scene == "mlip_parity":
            assert cfg_obj.get("canvas_aspect") == "square_1x1"
        if exp_scene == "arrhenius_transport":
            assert cfg_obj["panels"][0]["y1_axis"]["scale"] == "log10"
        if exp_scene == "dft_defect_formation":
            # idx dropped, Envelope auto-synthesized as first solid series
            s_names = [s["name"] for lyr in cfg_obj["panels"][0]["layers"] for s in lyr["series"]]
            assert "idx" not in s_names
            assert "Envelope" in s_names


def test_v19_upstream_v973_hooks_schema_and_cli_passthrough(tmp_path: Path):
    import inspect
    import types

    # 1. Verify worker_bootstrap patches _open_fresh_origin_handle and _safe_origin_exit with v9.7.3 kwargs
    wb_src = (REPO_ROOT / "scripts" / "worker_bootstrap.py").read_text(encoding="utf-8")
    assert "uff_guard" in wb_src and "out_creation_times" in wb_src
    assert "owned_pids" in wb_src and "drain_timeout_sec" in wb_src

    # Simulate _install_multi_instance_patch against stub upstream modules in standalone/CI environments
    fake_ob = types.ModuleType("origin_builder")
    fake_ob.export_origin_publication_figures = lambda *a, **kw: {}
    fake_ob._interprocess_origin_lock = None
    fake_ob.signal_origin_lock_yield = None
    fake_ob.get_origin_lock_yield_mtime_ns = None
    fake_ob.origin_session = lambda: None
    fake_ob._open_fresh_origin_handle = lambda op, *, operation="origin_session", uff_guard=None, out_creation_times=None: set()
    fake_ob._safe_origin_exit = lambda op, *, owned_pids=None, drain_timeout_sec=5.0: None

    fake_oc = types.ModuleType("origin_compat")
    fake_oc.safe_expgraph_tif_and_png = lambda *a, **kw: {}
    fake_oc.run_live_doctor_probes = lambda op_factory=None, **kw: {}

    fake_ot = types.ModuleType("origin_theme")
    fake_ot.resolve_style_bundle = lambda cfg, *a, **kw: {}

    saved_mods = {k: sys.modules.get(k) for k in ("origin_builder", "origin_compat", "origin_theme")}
    try:
        sys.modules["origin_builder"] = fake_ob
        sys.modules["origin_compat"] = fake_oc
        sys.modules["origin_theme"] = fake_ot
        import importlib
        import worker_bootstrap

        importlib.reload(worker_bootstrap)
        worker_bootstrap._install_multi_instance_patch()
        sig_open = inspect.signature(fake_ob._open_fresh_origin_handle)
        sig_exit = inspect.signature(fake_ob._safe_origin_exit)
        assert "uff_guard" in sig_open.parameters and "out_creation_times" in sig_open.parameters
        assert "owned_pids" in sig_exit.parameters and "drain_timeout_sec" in sig_exit.parameters
        # Calling _safe_origin_exit with v9.7.3 keyword arguments on a non-external stub op must succeed cleanly
        stub_op = types.SimpleNamespace(po=None, oext=False)
        assert fake_ob._safe_origin_exit(stub_op, owned_pids={12345}, drain_timeout_sec=2.5) is None
    finally:
        for k, prev in saved_mods.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev

    # 2. Schema & local_guard accept v9.7.3 fine controls (shared_band, y_headroom_pct, show_ticks, legend_ncols, layout_backend, clean_delivery)
    schema = json.loads((REPO_ROOT / "schemas" / "figure_config.schema.json").read_text(encoding="utf-8"))
    cfg_p = tmp_path / "v973_controls.json"
    local_guard.init_preset("tpl_device_dual_y", cfg_p, target="journal", output_dir=str(tmp_path / "out_v973"))
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    cfg["style_overrides"].update({"lock_legend_pt": True, "legend_ncols": 2, "legend_grid_align": True, "fixed_layer_scale": False})
    cfg["panels"][0]["legend_style"] = "shared_band"
    cfg["panels"][0]["y1_axis"]["y_headroom_pct"] = 12.0
    cfg["panels"][0]["x_axis"]["show_ticks"] = True
    cfg["layout"] = {"align_mode": "plot_frame", "gap_x_mm": 4.0, "uniform_cols": True}
    cfg["export"].update({"clean_delivery": False, "layout_backend": "auto"})
    cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    props = schema["properties"]
    assert "legend_ncols" in props["style_overrides"]["properties"]
    assert "plot_frame" in props["layout"]["properties"]["align_mode"]["enum"]
    assert "emf_free_direct" in props["export"]["properties"]["layout_backend"]["enum"]
    assert "clean_delivery" in props["export"]["properties"]
    panel_props = props["panels"]["items"]["properties"]
    assert "legend_style" in panel_props
    assert "y_headroom_pct" in panel_props["y1_axis"]["properties"]
    assert "show_ticks" in panel_props["x_axis"]["properties"]
    v_res = local_guard.validate_config(cfg_p, target="journal")
    assert v_res["status"] == "ok", v_res["blocking_errors"]

    # 3. invoke_local.ps1 exposes v9.7.3 commands and health_check includes upstream_pipeline_version key
    ps1_txt = (REPO_ROOT / "scripts" / "invoke_local.ps1").read_text(encoding="utf-8")
    for subcmd in ("uff-clean", "uff-rollback", "export-compose", "sync-layout", "--uff-audit"):
        assert subcmd in ps1_txt
    hc = local_guard.health_check()
    assert "upstream_pipeline_version" in hc
    if not (os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")):
        assert tuple(int(x) for x in str(hc["upstream_pipeline_version"]).split(".")[:3]) >= (9, 7, 4)

    # 4. opju_polish protects external shared_band / above_frame legends from _reclamp_legend_in_frame & invalidates warm graph cache
    import opju_polish

    for ext_style in ("shared_band", "above_frame", "outside_right", "page_upper_right", "none"):
        assert (
            opju_polish._reclamp_legend_in_frame(None, None, None, None, 0, is_ppt=False, legend_style=ext_style)
            is False
        )
    fake_app_obj = object()
    fake_op = types.SimpleNamespace(po=types.SimpleNamespace(_app=fake_app_obj))
    opju_polish._POLISHED_GRAPHS[(id(fake_app_obj), "Graph1")] = {"arch": "test"}
    opju_polish.invalidate_graph_cache(fake_op, "Graph1")
    assert (id(fake_app_obj), "Graph1") not in opju_polish._POLISHED_GRAPHS


def test_v191_fixed_scale_polish_compose_guard_and_mcp_parity(tmp_path: Path):
    import types

    # 1. P0-1: layer.fixed == 1 true physical typography vs legacy unscaled layers
    class _StubApp:
        def __init__(self, fixed: int, factor: float = 1.0):
            self.fixed = fixed
            self.factor = factor
            self.cmds: list[str] = []

        def LT_evaluate(self, expr: str) -> float:
            table = {
                "layer.fixed": float(self.fixed),
                "layer.factor": float(self.factor),
                "page.width": 252.0,
                "page.height": 190.0,
                "Legend.left": 80.0,
                "Legend.top": 30.0,
                "Legend.width": 40.0,
                "Legend.height": 18.0,
                "layer.x.label.pt": 8.0,
                "layer.y.label.pt": 8.0,
                "exist(xb, 16)": 1.0,
                "xb.fsize": 8.5,
                "exist(Legend, 16)": 1.0,
                "Legend.fsize": 8.8,
                "Legend.background": 0.0,
                "Legend.box": 0.0,
            }
            return table.get(expr, 0.0)

    app_fixed = _StubApp(1, 1.0)
    app_unscaled = _StubApp(0, 1.0)
    assert opju_polish._is_layer_fixed_scale(app_fixed) == (True, 1.0)
    assert opju_polish._is_layer_fixed_scale(app_unscaled) == (False, 1.0)
    assert opju_polish._resolve_layer_leg_fsize(app_fixed, 8.9, 7.2, False) == 7.2
    assert opju_polish._resolve_layer_leg_fsize(app_unscaled, 8.9, 7.2, False) == 8.9
    lock_lt = opju_polish._build_fixed_scale_lock_lt(None, app_unscaled, None, is_ppt=False)
    assert "layer.fixed = 1; layer.factor = 1;" in lock_lt
    assert "layer.x.label.pt = 7.2;" in lock_lt and "xb.fsize = 8.0;" in lock_lt and "Legend.fsize = 7.2;" in lock_lt

    # 2. P0-4: allow_whiteout scoping (disabled on highlight_bands/grid/bar charts, enabled on pure XY)
    executed_lt: list[str] = []
    stub_gl = types.SimpleNamespace(activate=lambda: None, lt_exec=lambda s: executed_lt.append(s))
    orig_meas = opju_polish._query_layer_and_obj_page_pct
    try:
        opju_polish._query_layer_and_obj_page_pct = lambda *a, **kw: (
            (27.7, 11.8, 46.7, 62.0),
            (32.0, 15.0, 12.0, 8.0),
            252.0,
            190.0,
        )
        executed_lt.clear()
        opju_polish._reclamp_legend_in_frame(
            None, app_fixed, None, stub_gl, 0, is_ppt=False, legend_style="interior_upper_left", allow_whiteout=False
        )
        assert not any("Legend.background = 4" in c for c in executed_lt)
        executed_lt.clear()
        opju_polish._reclamp_legend_in_frame(
            None, app_fixed, None, stub_gl, 0, is_ppt=False, legend_style="interior_upper_left", allow_whiteout=True
        )
        assert any("Legend.background = 4" in c for c in executed_lt)
    finally:
        opju_polish._query_layer_and_obj_page_pct = orig_meas

    # 3. P0-2: polish_live_project skips compose_figure & local_guard supports tight_in_page + compose_figure
    comp_p = tmp_path / "fig1_compose.json"
    comp_cfg = {
        "$schema": local_guard.SCHEMA_PATH_POSIX,
        "mode": "compose",
        "title": "Fig1_Compose",
        "layout_name": "ComposeFig",
        "output_dir": str(tmp_path / "out_comp"),
        "canvas": {"width_mm": 183.0, "height_mm": 82.0, "margin_mm": 2.5, "gap_mm": 3.0},
        "layout": {"type": "grid", "nrows": 1, "ncols": 2},
        "panels": [
            {"panel_id": "panel_a", "kind": "opju_graph", "source_opju": "a.opju", "row": 0, "col": 0},
            {"panel_id": "panel_b", "kind": "opju_graph", "source_opju": "b.opju", "row": 0, "col": 1},
        ],
        "export": {"formats": ["tif"], "dpi": 600, "crop": "tight_in_page", "build_opju": True},
    }
    comp_p.write_text(json.dumps(comp_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    skip_res = opju_polish.polish_live_project(None, comp_p, stage="before_save")
    assert skip_res.get("skipped_native_workflow") == "compose"

    v_comp = local_guard.validate_config(comp_p, target="journal", fix=True)
    assert v_comp["status"] == "ok", v_comp["blocking_errors"]
    assert not any(w["code"] == "LOCAL_CROP_NOT_PAGE" for w in v_comp["warnings"])
    saved_comp = json.loads(comp_p.read_text(encoding="utf-8"))
    assert saved_comp["mode"] == "compose_figure"
    assert saved_comp["export"]["crop"] == "tight_in_page"

    adapted_c, chg_c = local_guard.adapt_config_for_target(saved_comp, "journal", source_config_path=comp_p)
    assert chg_c is True
    assert "$schema" not in adapted_c
    assert "style_overrides" not in adapted_c
    assert "journal_spec" not in adapted_c

    # 4. P1-1 & P2-1: MCP 6-tool budget preserved with uff_audit, compile_config_out, compose_mode & top-level schema parity
    assert len(mcp_server.TOOLS) == 6
    tools_by_name = {t["name"]: t for t in mcp_server.TOOLS}
    assert "uff_audit" in tools_by_name["origin_doctor"]["inputSchema"]["properties"]
    assert "compile_config_out" in tools_by_name["origin_inspect"]["inputSchema"]["properties"]
    assert "compose_mode" in tools_by_name["origin_run_batch"]["inputSchema"]["properties"]

    raw_csv = tmp_path / "neb_test.csv"
    raw_csv.write_text("Reaction coordinate,DFT (eV),DPA-3 (eV)\n0.0,0.0,0.0\n0.5,0.84,0.81\n1.0,0.18,0.17\n", encoding="utf-8")
    compiled_json = tmp_path / "auto_neb_from_mcp.json"
    mcp_res = mcp_server._dispatch_tool(
        "origin_inspect",
        {"path": str(raw_csv), "suggest": False, "intent_hint": "NEB barrier", "compile_config_out": str(compiled_json)},
    )
    assert compiled_json.is_file(), mcp_res
    assert local_guard.validate_config(compiled_json, target="journal")["status"] == "ok"

    schema = json.loads((REPO_ROOT / "schemas" / "figure_config.schema.json").read_text(encoding="utf-8"))
    for top_k in ("nrows", "ncols", "width_mm", "height_mm", "style_preset", "canvas", "panel_tags", "layout_name", "verify_reopen"):
        assert top_k in schema["properties"]

    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        import fitz  # type: ignore

    pdf_ok = tmp_path / "exponent_ok.pdf"
    doc_ok = fitz.open()
    pg_ok = doc_ok.new_page(width=89.0 * 72.0 / 25.4, height=67.0 * 72.0 / 25.4)
    pg_ok.insert_text((40, 60), "10", fontname="helv", fontsize=7.5)
    pg_ok.insert_text((50, 56), "-10", fontname="helv", fontsize=5.2)
    doc_ok.save(str(pdf_ok))
    doc_ok.close()
    aud_ok = local_guard.audit_pdf(pdf_ok, expected_width_mm=89.0, min_font_pt=7.0)
    assert aud_ok["status"] == "ok", aud_ok

    pdf_bad = tmp_path / "tiny_isolated.pdf"
    doc_bad = fitz.open()
    pg_bad = doc_bad.new_page(width=89.0 * 72.0 / 25.4, height=67.0 * 72.0 / 25.4)
    pg_bad.insert_text((40, 60), "10", fontname="helv", fontsize=7.5)
    pg_bad.insert_text((180, 140), "tiny", fontname="helv", fontsize=5.2)
    doc_bad.save(str(pdf_bad))
    doc_bad.close()
    aud_bad = local_guard.audit_pdf(pdf_bad, expected_width_mm=89.0, min_font_pt=7.0)
    assert aud_bad["status"] == "error" and aud_bad["blocking_errors"][0]["code"] == "PDF_FONT_BELOW_FLOOR"


def test_v191_upstream_v974_fusion_band_structure_grid_and_compose(tmp_path: Path) -> None:
    import chart_templates
    import local_guard
    import opju_polish

    # 1. Native v9.7.4 tpl_band_structure_pdos template + physics guardrails
    assert "tpl_band_structure_pdos" in chart_templates.TEMPLATE_CATALOG
    bs_p = tmp_path / "hfo2_band_pdos.json"
    res_bs = local_guard.init_preset("tpl_band_structure_pdos", bs_p, target="journal")
    assert res_bs["status"] == "ok"
    v_bs = local_guard.validate_config(bs_p, target="journal")
    assert v_bs["status"] == "ok", v_bs["blocking_errors"]
    bs_cfg = json.loads(bs_p.read_text(encoding="utf-8"))
    assert bs_cfg["mode"] == "band_structure" and "dos" in bs_cfg and "theme" not in bs_cfg
    meta_bs = opju_polish._extract_project_meta(bs_cfg)
    assert meta_bs["cfg_ink_color"] == "#1E293B"

    # Detect mismatched k_path ticks & Fermi level outside y_limits
    bad_bs = tmp_path / "bad_band_pdos.json"
    bad_obj = json.loads(bs_p.read_text(encoding="utf-8"))
    bad_obj["k_path"]["tick_labels"] = ["Γ", "X"]
    bad_obj["y_limits"] = [1.0, 7.0]
    bad_bs.write_text(json.dumps(bad_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    v_bad_bs = local_guard.validate_config(bad_bs, target="journal")
    bad_codes = {e["code"] for e in v_bad_bs["blocking_errors"]}
    assert "BAND_KPATH_TICK_MISMATCH" in bad_codes
    assert "BAND_FERMI_OUTSIDE_YLIMITS" in bad_codes

    # 2. Compose grid layout legacy nrows/ncols -> rows/cols auto-normalization
    legacy_comp = {
        "mode": "compose",
        "title": "Legacy_Grid",
        "output_dir": str(tmp_path / "out_leg"),
        "canvas": {"width_mm": 183.0, "height_mm": 80.0},
        "layout": {"type": "grid", "nrows": 1, "ncols": 2},
        "panels": [
            {"panel_id": "a", "kind": "opju_graph", "source_opju": "a.opju", "row": 0, "col": 0},
            {"panel_id": "b", "kind": "opju_graph", "source_opju": "b.opju", "row": 0, "col": 1},
        ],
    }
    ad_c, ch_c = local_guard.adapt_config_for_target(legacy_comp, "journal")
    assert ch_c is True
    assert ad_c["layout"]["rows"] == 1 and ad_c["layout"]["cols"] == 2
    assert "nrows" not in ad_c["layout"] and "ncols" not in ad_c["layout"]

    # 3. Right-corner legend swatch-width compensation (v9.7.4 abbdf7f parity)
    class _StubRightApp:
        def LT_evaluate(self, expr: str) -> float:
            return {"layer.fixed": 1.0, "layer.factor": 1.0, "Legend.fsize": 7.2, "Legend.background": 0.0, "Legend.box": 0.0}.get(expr, 0.0)

    exec_cmds: list[str] = []
    import types as _types
    stub_gl = _types.SimpleNamespace(activate=lambda: None, lt_exec=lambda s: exec_cmds.append(s))
    orig_m = opju_polish._query_layer_and_obj_page_pct
    try:
        opju_polish._query_layer_and_obj_page_pct = lambda *a, **kw: ((20.0, 10.0, 70.0, 70.0), (75.0, 12.0, 14.0, 10.0), 100.0, 100.0)
        opju_polish._reclamp_legend_in_frame(None, _StubRightApp(), None, stub_gl, 0, is_ppt=False, legend_style="interior_upper_right", allow_whiteout=False)
        assert any("Legend.left = 72.15" in c for c in exec_cmds), exec_cmds
    finally:
        opju_polish._query_layer_and_obj_page_pct = orig_m

def test_ppt_unscaled_typography_and_demo_watermark_detection(tmp_path: Path) -> None:
    class _StubPptUnscaledApp:
        def LT_evaluate(self, expr: str) -> float:
            return {"layer.fixed": 0.0, "layer.factor": 0.8, "layer.x.label.pt": 26.0}.get(expr, 0.0)

    app_u = _StubPptUnscaledApp()
    leg_fs = opju_polish._resolve_layer_leg_fsize(app_u, 18.0, 16.5, is_ppt=True)
    title_fs = opju_polish._resolve_layer_title_fsize(app_u, is_ppt=True, default_fs=18.0)
    assert 23.0 <= leg_fs <= 26.5
    assert title_fs > leg_fs and title_fs >= 28.0

    import numpy as np
    from PIL import Image

    arr = np.full((300, 400, 3), 255, dtype=np.uint8)
    # Central dark plot frame away from outer border
    arr[60:240, 80:320] = [31, 36, 43]
    arr[64:236, 84:316] = [255, 255, 255]
    # Tiled pure-cyan (#00FFFF) demo watermark pixels including near border
    arr[0:2, 10:110] = [0, 255, 255]
    arr[100:120, 120:200] = [0, 255, 255]
    png_p = tmp_path / "demo_watermarked.png"
    Image.fromarray(arr, mode="RGB").save(png_p)

    rep = local_guard.audit_png_edge_clip(png_p)
    assert rep["status"] == "ok", rep
    assert rep["cyan_demo_px"] == 1800
    assert any(w["code"] == "ORIGIN_DEMO_WATERMARK_DETECTED" for w in rep["warnings"])
    assert rep["visual_quality"]["aesthetic_score"] <= 75.0

def test_v110_unified_52mode_and_figures4papers_semantic_matching(tmp_path: Path) -> None:
    import sys
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import chart_templates
    import physics_intent
    import semantic_catalog
    import style_advisor

    # 1. Unified catalog breadth: >=52 upstream modes/workflows, >=17 style presets, 9 figures4papers archetypes
    uni = semantic_catalog.load_unified_catalog()
    assert uni["upstream_modes_count"] >= 52
    assert uni["upstream_style_presets_count"] >= 17
    assert uni["figures4papers_archetypes_count"] == 9

    # 2. figures4papers house theme & venue routing (NMI / NeurIPS / ICML)
    rec_nmi = style_advisor.recommend_style(journal="neurips", n_series=4)
    assert rec_nmi["recommended_theme"] == "figures4papers_nmi"
    assert rec_nmi["recommended_palette"] == "figures4papers_semantic"
    assert rec_nmi["palette_screen"]["bg_contrast_ok"] is True

    # 3. Paired 4Vo categorical CSV -> auto-compiles native dumbbell_slope_plot (no 0.45 general_scientific fallback!)
    db_csv = tmp_path / "fig06_4vo.csv"
    db_csv.write_text(
        "\n".join([
            "Metric,Same-Geometry / DFT,Apparent / Model",
            "4Vo(0) Formation,-140,-15",
            "4 x Isolated Vo(0),-128,-108",
            "Clustering Binding,-12,93",
        ]) + "\n",
        encoding="utf-8",
    )
    cfg_db, plan_db = chart_templates.build_auto_intent_config(db_csv, target="ppt", title="Neutral 4Vo Error Cancellation")
    assert plan_db["scene_id"] == "paired_dumbbell_delta"
    assert plan_db["confidence"] >= 0.80
    assert cfg_db["mode"] == "dumbbell_slope_plot"
    assert cfg_db["categories"] == ["4Vo(0) Formation", "4 x Isolated Vo(0)", "Clustering Binding"]
    assert cfg_db["x_before"] == [-140.0, -128.0, -12.0]
    assert cfg_db["x_after"] == [-15.0, -108.0, 93.0]

    # 4. Heterogeneity / Ablation 95% CI CSV -> auto-compiles native forest_ablation_plot (figures4papers statistical rule)
    fo_csv = tmp_path / "heterogeneity_ci.csv"
    fo_csv.write_text(
        "\n".join([
            "Subsample,Estimate,CI_Low,CI_High",
            "Full Sample,0.42,0.28,0.56",
            "Eastern Region,0.51,0.31,0.71",
            "Central & Western,0.19,-0.04,0.42",
            "Private Firms,0.48,0.29,0.67",
        ]) + "\n",
        encoding="utf-8",
    )
    cfg_fo, plan_fo = chart_templates.build_auto_intent_config(fo_csv, target="journal")
    assert plan_fo["scene_id"] == "ablation_forest_ci"
    assert "F4P_NO_CATEGORICAL_TREND_LINE" in plan_fo["guardrail_codes"]
    assert cfg_fo["mode"] == "forest_ablation_plot"
    assert len(cfg_fo["items"]) == 4
    assert cfg_fo["items"][0]["estimate"] == 0.42

    # 5. 100% Composition Breakdown CSV -> auto-compiles native bar_stacked_100pct
    comp_csv = tmp_path / "composition.csv"
    comp_csv.write_text(
        "\n".join([
            "Dataset,3-Coord O,4-Coord O,Sub-Oxide",
            "Pristine,66.7,33.3,0.0",
            "2Vo Core,52.0,30.0,18.0",
            "4Vo Filament,38.5,24.5,37.0",
        ]) + "\n",
        encoding="utf-8",
    )
    cfg_cp, plan_cp = chart_templates.build_auto_intent_config(comp_csv, target="journal")
    assert plan_cp["scene_id"] == "f4p_composition_breakdown"
    assert cfg_cp["mode"] == "bar_stacked_100pct"

    # 6. Multi-method benchmark CSV -> auto-compiles bar_grouped_gradient with focused_y_limits
    bm_csv = tmp_path / "benchmark_f4p.csv"
    bm_csv.write_text(
        "\n".join([
            "Task,Ours,Baseline-A,Baseline-B",
            "IEDB,91.4,86.2,84.5",
            "CEDAR,89.8,85.0,83.1",
            "Cancer,92.6,87.4,85.9",
        ]) + "\n",
        encoding="utf-8",
    )
    cfg_bm, plan_bm = chart_templates.build_auto_intent_config(bm_csv, target="journal")
    assert plan_bm["scene_id"] == "f4p_categorical_benchmark"
    assert cfg_bm["mode"] == "bar_grouped_gradient"
    assert cfg_bm["theme"] == "figures4papers_nmi"
    assert "focused_y_limits" in plan_bm["axis_suggestions"]

    # 7. Band k-path discontinuity (K|U duplicate k) & spin-polarized column auto-detection + query-only matching
    bd = semantic_catalog.detect_band_discontinuities_and_spin(
        ["k", "band1_up", "band1_dn"],
        [[0.0, 0.1, 0.2, 0.3, 0.3, 0.4, 0.5], [-1.2] * 7, [-1.0] * 7],
    )
    assert bd["break_before_rows"] == [4]
    assert bd["spin_polarized"] is True

    q_volc = physics_intent.analyze_physics_intent(None, intent_hint="差异表达火山图 log2FC 与 p-value")
    assert q_volc["recommended_mode"] == "volcano_plot"
    q_rad = physics_intent.analyze_physics_intent(None, intent_hint="多模型五维能力对比雷达图 figure_VIGIL")
    assert q_rad["recommended_mode"] == "polar_radar_plot"

def test_v1101_adversarial_zero_jargon_and_auto_plot_cli(tmp_path: Path) -> None:
    import sys
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import chart_templates

    cases = [
        ("fe.csv", "Reaction Coordinate,Pristine (eV),Vo (eV)\n* + H2O,0.0,0.0\n*OH + *H,0.68,0.22\n*O + H2,1.45,0.74\nO2(g),1.23,1.23\n", "", "free_energy_diagram"),
        ("volc.csv", "Gene,log2FC,pvalue\nG1,2.85,0.0001\nG2,-1.92,0.0008\nG3,0.14,0.62\nG4,3.41,0.00001\n", "", "volcano_plot"),
        ("v_long.csv", "Group,Barrier_Error_meV\nNEP4,142\nNEP4,158\nNEP4,131\nMACE,74\nMACE,82\nMACE,68\nDPA3,24\nDPA3,28\nDPA3,21\n", "", "stat_violin_raincloud"),
        ("v_wide.csv", "SampleID,NEP4,MACE,DPA-3\nS1,142,74,24\nS2,158,82,28\nS3,131,68,21\nS4,169,79,26\nS5,151,75,25\nS6,163,80,23\n", "", "stat_violin_raincloud"),
        ("bub.csv", "Model,Latency_ms,Accuracy_pct,Params_M\nNEP4,1.2,81.4,0.8\nMACE-S,4.8,89.2,3.5\nMACE-L,14.5,91.0,12.0\nDPA-3,3.1,93.8,4.2\n", "", "bubble_4d_scatter"),
        ("rad.csv", "Capability,DPA-3,MACE,NEP4\nBulk,95,88,82\nNEB,93,81,69\nCharged,91,79,61\nSlab,94,85,74\nMD,96,84,90\n", "多维度综合能力对比", "polar_radar_plot"),
        ("band.csv", "k,VB_up,CB_up,VB_dn,CB_dn\n0.0,-0.5,2.1,-0.6,2.3\n0.1,-0.2,1.8,-0.3,2.0\n0.2,0.0,1.5,-0.1,1.7\n0.2,-0.4,1.9,-0.5,2.1\n0.3,-0.7,2.2,-0.8,2.4\n", "", "band_structure"),
        ("did.csv", "event_time,estimate,ci_low,ci_high\n-2,-0.02,-0.10,0.06\n-1,0.0,0.0,0.0\n0,0.18,0.08,0.28\n1,0.31,0.20,0.42\n", "DID动态效应", "forest_ablation_plot"),
        ("tern.csv", "Hf_pct,O_pct,La_pct\n33.3,66.7,0.0\n30.0,60.0,10.0\n25.0,55.0,20.0\n", "", "ternary_diagram"),
    ]
    for fn, content, hint, exp_mode in cases:
        cp = tmp_path / fn
        cp.write_text(content, encoding="utf-8")
        cfg, _ = chart_templates.build_auto_intent_config(cp, intent_hint=hint)
        assert cfg["mode"] == exp_mode, f"{fn}: expected {exp_mode}, got {cfg['mode']}"
        if exp_mode == "band_structure":
            assert cfg["k_path"]["break_before_rows"] == [3]
            assert len(cfg["band_groups"]) == 2

    # Color-lock on top-level native mode series
    cl_csv = tmp_path / "cl_bar.csv"
    cl_csv.write_text("Path,DFT,DPA-3,NEP4\nP1,1.8,1.85,2.1\nP2,2.3,2.29,2.7\n", encoding="utf-8")
    cfg_cl, _ = chart_templates.build_auto_intent_config(cl_csv, color_lock=True)
    cols_cl = [s["color"].upper() for s in cfg_cl["series"]]
    assert cols_cl == ["#000000", "#008B8B", "#D64045"]

    # EMPTY_PLOTTED_DATA guardrail blocks empty chart_grammar configs
    empty_cfg_p = tmp_path / "empty_cg.json"
    empty_cfg_p.write_text(
        json.dumps({
            "mode": "chart_grammar",
            "title": "Empty",
            "output_dir": str(tmp_path / "out_e"),
            "journal_spec": "nature_single_89mm",
            "nrows": 1,
            "ncols": 1,
            "panels": [{"panel_id": "p1", "x_axis": {"label": "X"}, "y1_axis": {"label": "Y"}, "layers": []}],
        }),
        encoding="utf-8",
    )
    v_emp = local_guard.validate_config(empty_cfg_p, target="journal")
    assert v_emp["status"] == "error"
    assert any(b["code"] == "EMPTY_PLOTTED_DATA" for b in v_emp["blocking_errors"])

    # 1-command auto-plot --dry-run CLI single-JSON contract
    invoke_ps1 = SCRIPTS_DIR / "invoke_local.ps1"
    ap_res = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(invoke_ps1), "auto-plot", str(tmp_path / "volc.csv"), "--out-dir", str(tmp_path / "ap_out"), "--dry-run"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    ap_obj = json.loads(ap_res.stdout)
    assert ap_obj["status"] == "ok"
    assert ap_obj["compiled_mode"] == "volcano_plot"


def test_v1110_lab_formats_new_physics_multifile_and_watermark(tmp_path: Path) -> None:
    """Verify v1.11.0 raw lab formats, new physics scenes, multi-file auto-plot, and 4-quadrant Demo watermark gate."""
    import numpy as np
    from PIL import Image
    import chart_templates
    import embed_ppt

    f_band = tmp_path / "band.dat"
    f_band.write_text("\n".join(["# k_path  VB_eV  CB_eV", "0.00 -0.20 5.40", "0.25 -0.45 5.15", "0.50 -0.80 4.95", "0.50 -0.30 5.20", "0.75 -0.10 5.50", "1.00 0.00 5.68"]), encoding="utf-8")
    cfg_b, pl_b = chart_templates.build_auto_intent_config(f_band)
    assert pl_b["scene_id"] == "band_pdos"
    assert cfg_b["mode"] == "band_structure"
    assert cfg_b["energy_reference"] == "fermi_relative"

    f_orig = tmp_path / "iv_origin.csv"
    f_orig.write_text("\n".join(["Vg,Id_AsDep,Id_Anneal", "V,A,A", "Gate,Pristine,500C", "-1.0,1e-12,5e-13", "0.0,3e-10,8e-11", "1.0,2e-6,4e-6", "2.0,3e-4,5e-4"]), encoding="utf-8")
    cfg_o, pl_o = chart_templates.build_auto_intent_config(f_orig)
    assert pl_o["scene_id"] == "device_iv_transfer"
    assert cfg_o["panels"][0]["y1_axis"]["scale"] == "log10"
    assert cfg_o["panels"][0]["x_axis"]["unit"] == "V"

    f_b1500 = tmp_path / "b1500a.csv"
    f_b1500.write_text("\n".join(["SetupTitle,IdVg", "PrimitiveTest,Sweep", "DataName,Vg,Id,Ig", "DataValue,-2.0,-1.5e-13,1.1e-14", "DataValue,-1.0,-4.0e-13,1.0e-14", "DataValue,0.0,2.5e-11,1.2e-14", "DataValue,1.0,3.8e-7,1.5e-14", "DataValue,2.0,1.4e-4,2.1e-14"]), encoding="utf-8")
    cfg_k, pl_k = chart_templates.build_auto_intent_config(f_b1500)
    assert pl_k["scene_id"] == "device_iv_transfer"
    sers_k = [s for lyr in cfg_k["panels"][0]["layers"] for s in lyr["series"]]
    names_k = [s["name"] for s in sers_k]
    assert "Id" in names_k
    id_ser = next(s for s in sers_k if s["name"] == "Id")
    assert len(id_ser["y"]) == 5 and all(v > 0 for v in id_ser["y"])
    assert "|" in cfg_k["panels"][0]["y1_axis"]["label"]

    f_xps = tmp_path / "xps.csv"
    f_xps.write_bytes("\n".join(["Binding Energy (eV);Raw_CPS;Fit_Sum;Hf4f_7_2;Shirley_BG", "14.0;1100;1095;15;1080", "16.8;9500;9480;8280;1200", "19.5;2400;2410;1110;1300"]).encode("utf-16"))
    cfg_xps, pl_xps = chart_templates.build_auto_intent_config(f_xps)
    assert pl_xps["scene_id"] == "xps_raman_xrd_spectra"
    assert cfg_xps["panels"][0]["x_axis"]["reverse"] is True

    f_eis = tmp_path / "eis.csv"
    f_eis.write_text("\n".join(["Freq (Hz),Z_real (Ohm),Z_imag (Ohm)", "100000,12.0,-1.5", "1000,45.0,-38.6", "10,142.0,-4.1"]), encoding="utf-8")
    cfg_eis, pl_eis = chart_templates.build_auto_intent_config(f_eis)
    assert pl_eis["scene_id"] == "eis_nyquist_impedance"
    assert cfg_eis["canvas_aspect"] == "square_1x1"
    assert cfg_eis["panels"][0]["x_axis"]["label"] == "Z'"
    assert all(v > 0 for v in cfg_eis["panels"][0]["layers"][0]["series"][0]["y"])

    f_pe = tmp_path / "pe.csv"
    f_pe.write_text("\n".join(["E (MV/cm),P (uC/cm2)", "0.0,-18", "1.5,-5", "3.0,24", "1.5,21", "0.0,18.5", "-1.5,4", "-3.0,-24.2", "-1.5,-21", "0.0,-18"]), encoding="utf-8")
    cfg_pe, pl_pe = chart_templates.build_auto_intent_config(f_pe)
    assert pl_pe["scene_id"] == "ferroelectric_cv_hysteresis"
    assert cfg_pe["canvas_aspect"] == "square_1x1"

    f_grid = tmp_path / "grid.csv"
    f_grid.write_text("\n".join(["Strain_pct,Field_MV_cm,Barrier_eV", "-2,0,0.82", "-2,1,0.74", "0,0,0.68", "0,1,0.59", "2,0,0.54", "2,1,0.45"]), encoding="utf-8")
    cfg_g, _ = chart_templates.build_auto_intent_config(f_grid)
    assert cfg_g["mode"] == "matrix_heatmap"
    assert len(cfg_g["series"][0]["matrix_z"]) == 2 and len(cfg_g["series"][0]["matrix_z"][0]) == 3

    xrd1 = tmp_path / "m_HfO2.csv"
    xrd2 = tmp_path / "o_HfO2.csv"
    xrd1.write_text("\n".join(["2Theta (deg),Intensity", "24,120", "28.2,980", "30.4,80"]), encoding="utf-8")
    xrd2.write_text("\n".join(["2Theta (deg),Intensity", "24,40", "28.2,90", "30.4,920"]), encoding="utf-8")
    invoke_ps1 = SCRIPTS_DIR / "invoke_local.ps1"
    res_ov = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(invoke_ps1), "auto-plot", str(xrd1), str(xrd2), "--merge", "overlay", "--out-dir", str(tmp_path / "ov_out"), "--dry-run"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    obj_ov = json.loads(res_ov.stdout)
    assert obj_ov["status"] == "ok" and obj_ov["input_count"] == 2
    assert obj_ov["multifile_merge_mode"] == "overlay_aligned_table"

    res_mp = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(invoke_ps1), "auto-plot", str(f_eis), str(f_pe), "--merge", "multipanel", "--out-dir", str(tmp_path / "mp_out"), "--dry-run"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    obj_mp = json.loads(res_mp.stdout)
    assert obj_mp["status"] == "ok" and obj_mp["multifile_merge_mode"] == "multipanel_grid"
    mp_cfg = json.loads(Path(obj_mp["config_path"]).read_text(encoding="utf-8"))
    assert mp_cfg["nrows"] == 1 and mp_cfg["ncols"] == 2 and len(mp_cfg["panels"]) == 2

    arr_wm = np.full((300, 400, 3), 255, dtype=np.uint8)
    arr_wm[20:45, 20:55] = [0, 255, 255]
    arr_wm[20:45, 320:355] = [0, 255, 255]
    arr_wm[220:245, 20:55] = [0, 255, 255]
    arr_wm[220:245, 320:355] = [0, 255, 255]
    wm_png = tmp_path / "demo_wm.png"
    Image.fromarray(arr_wm).save(wm_png)
    wm_det = local_guard.detect_origin_demo_watermark(wm_png)
    assert wm_det["has_watermark"] is True and wm_det["quadrants_hit"] == 4
    emb_block = embed_ppt.embed_opjus_to_pptx([wm_png], tmp_path / "out.pptx", ["Graph1"])
    assert emb_block["status"] == "error" and emb_block["error_code"] == "ORIGIN_DEMO_WATERMARK_DETECTED"

    arr_clean = np.full((300, 400, 3), 255, dtype=np.uint8)
    arr_clean[40:80, 40:90] = [0, 255, 255]
    clean_png = tmp_path / "clean_cyan.png"
    Image.fromarray(arr_clean).save(clean_png)
    assert local_guard.detect_origin_demo_watermark(clean_png)["has_watermark"] is False
    sk_txt = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert not any(ord(ch) < 32 and ch not in ("\r", "\n", "\t") for ch in sk_txt)
    assert cfg_xps["panels"][0]["x_axis"]["invert"] is True
    for md_rel in ("README.md", "README_EN.md", "SKILL.md", "mcp/README.md", "UPSTREAM_SYNC.md"):
        md_t = (REPO_ROOT / md_rel).read_text(encoding="utf-8")
        assert not any(ord(c) < 32 and c not in ("\r", "\n") for c in md_t), f"Control/tab char in {md_rel}"
        assert not any(0x7F <= ord(c) <= 0x9F for c in md_t), f"C1 char in {md_rel}"
        import re
        assert r"\|" not in md_t, f"Escaped pipe in {md_rel}"
    for rd_rel in ("README.md", "README_EN.md"):
        rd_p = REPO_ROOT / rd_rel
        rd_t = rd_p.read_text(encoding="utf-8")
        anchors = set(re.findall(r"<a id=\"([^\"]+)\"></a>", rd_t))
        assert "assets/hero_banner.png" in rd_t
        for m_lnk in re.finditer(r"!?\[[^\]]*\]\(([^)]+)\)", rd_t):
            tgt = m_lnk.group(1).strip()
            if tgt.startswith("#"):
                assert tgt[1:] in anchors, f"Missing anchor {tgt} in {rd_rel}"
            elif not tgt.startswith(("http://", "https://")):
                fp_a = rd_p.parent / tgt.split("#")[0]
                assert fp_a.is_file() and fp_a.stat().st_size > 0, f"Missing asset {tgt} in {rd_rel}"
