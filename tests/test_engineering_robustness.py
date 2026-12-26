from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
MCP_DIR = REPO_ROOT / "mcp"
for _p in (str(REPO_ROOT), str(SCRIPTS_DIR), str(MCP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import chart_templates  # noqa: E402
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

    # Adapting back to journal must also validate cleanly
    back_j, changed_j = local_guard.adapt_config_for_target(adapted, "journal", source_config_path=adapted_path)
    assert changed_j is True
    back_path = tmp_path / "fig_back_journal.json"
    back_path.write_text(json.dumps(back_j, ensure_ascii=False, indent=2), encoding="utf-8")
    assert local_guard.validate_config(back_path, target="journal")["status"] == "ok"


def test_annotation_validation_and_labtalk_sanitizer(tmp_path: Path):
    # Preserve Origin rich text escapes while stripping quotes and control newlines
    rich = '\\g(D)E\\+(++) = "1.15" eV\nsecond line'
    sanitized = opju_polish._sanitize_lt_str(rich)
    assert "\\g(D)E\\+(++)" in sanitized
    assert '"' not in sanitized
    assert "\n" not in sanitized

    cfg_path = tmp_path / "bad_ann.json"
    local_guard.init_preset("tpl_neb_barrier", cfg_path, target="journal")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["highlight_bands"] = [{"color": "#DBEAFE"}]  # Missing bounds
    cfg["callouts"] = [{"text": "", "x": 0.5}]       # Missing y & empty text
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    val = local_guard.validate_config(cfg_path, target="journal")
    codes = {e["code"] for e in val["blocking_errors"]}
    assert "LOCAL_INVALID_HIGHLIGHT_BAND" in codes
    assert "LOCAL_INVALID_CALLOUT" in codes

    # Valid x0/x1, range, and y_min/y_max must all pass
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
