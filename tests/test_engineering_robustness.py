from __future__ import annotations

import json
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
