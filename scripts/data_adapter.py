#!/usr/bin/env python3
"""Scientific data adapter for origin-sci-local (VASP NEB, LAMMPS log/RDF, dirty CSV/TSV, Excel).

Pure Python stdlib (with optional openpyxl/pandas for .xlsx):
- Auto-detects format: dirty CSV/TSV (BOM, comments, blank lines, NaN/inf), VASP neb.dat/spline.dat,
  LAMMPS log.lammps thermo tables, LAMMPS ave/time rdf.dat, and Excel .xlsx.
- Supports optional unit conversion (e.g., eV_to_meV) and error metric computation (MAE, RMSE, P90, R2).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _to_float_clean(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "none", "null", "na", "n/a", "--"}:
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def compute_error_metrics(y_true: List[float], y_pred: List[float]) -> Dict[str, float]:
    n = min(len(y_true), len(y_pred))
    pairs = [(float(a), float(b)) for a, b in zip(y_true[:n], y_pred[:n]) if math.isfinite(a) and math.isfinite(b)]
    if not pairs:
        return {}
    m = len(pairs)
    errs = [abs(b - a) for a, b in pairs]
    mae = sum(errs) / m
    rmse = math.sqrt(sum((b - a) ** 2 for a, b in pairs) / m)
    errs_s = sorted(errs)
    p90 = errs_s[min(m - 1, max(0, int(math.ceil(0.90 * m)) - 1))]
    mean_t = sum(a for a, _ in pairs) / m
    ss_tot = sum((a - mean_t) ** 2 for a, _ in pairs)
    ss_res = sum((b - a) ** 2 for a, b in pairs)
    r2 = (1.0 - ss_res / ss_tot) if ss_tot > 1e-18 else 1.0
    return {
        "n": float(m),
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "p90": round(p90, 6),
        "r2": round(r2, 6),
    }


def _detect_format(path: Path, text_head: str) -> str:
    ext = path.suffix.lower()
    name = path.name.lower()
    if ext in {".xlsx", ".xls"}:
        return "xlsx"
    if "lammps" in name or "LAMMPS (" in text_head or ("Per MPI rank memory" in text_head and "Step" in text_head):
        return "lammps_log"
    if "rdf" in name or ("# Time-averaged data for fix" in text_head and "c_" in text_head):
        return "lammps_rdf"
    if re.search(r"(?:^|\n)\s*DataName\s*,", text_head) and re.search(r"(?:^|\n)\s*DataValue\s*,", text_head):
        return "keithley_csv"
    if name in {"neb.dat", "spline.dat"} or name.endswith("_neb.dat"):
        return "vasp_neb"
    if ext == ".dat":
        body_lns = [ln.strip() for ln in text_head.splitlines() if ln.strip() and not ln.lstrip().startswith(("#", "%", "//"))]
        if len(body_lns) >= 2:
            p0, p1 = body_lns[0].split(), body_lns[1].split()
            if (
                3 <= len(p0) <= 6
                and len(p1) == len(p0)
                and p0[0] in {"0", "00"}
                and p1[0] in {"1", "01"}
                and all(_to_float_clean(x) is not None for x in p0 + p1)
            ):
                return "vasp_neb"
    return "csv"


def _parse_lammps_log(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    best_headers: List[str] = []
    best_rows: List[List[str]] = []
    i = 0
    n = len(lines)
    while i < n:
        toks = lines[i].strip().split()
        if len(toks) >= 2 and toks[0] == "Step" and all(re.match(r"^[A-Za-z_][A-Za-z0-9_\[\]\-]*$", t) for t in toks):
            headers = toks
            rows: List[List[str]] = []
            i += 1
            while i < n:
                ln = lines[i].strip()
                if not ln or ln.startswith("Loop time") or ln.startswith("WARNING"):
                    break
                parts = ln.split()
                if len(parts) != len(headers):
                    break
                if any(_to_float_clean(p) is None for p in parts):
                    break
                rows.append(parts)
                i += 1
            if len(rows) > len(best_rows):
                best_headers, best_rows = headers, rows
        i += 1
    return best_headers, best_rows


def _parse_lammps_rdf(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Read the final frame of a LAMMPS fix ave/time RDF file (index r g(r) coord ...)."""
    blocks: List[List[List[str]]] = []
    cur: List[List[str]] = []
    for raw in lines:
        ln = raw.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split()
        # Header line of a block has 2 integers: timestep n_bins
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if len(parts) >= 3 and _to_float_clean(parts[1]) is not None and _to_float_clean(parts[2]) is not None:
            cur.append(parts)
    if cur:
        blocks.append(cur)
    if not blocks:
        return [], []
    last = blocks[-1]
    ncols = len(last[0])
    # Columns in LAMMPS RDF: Row, r, g(r)_1, coord_1, ...
    headers = ["r (A)"]
    rows: List[List[str]] = []
    g_indices = list(range(2, ncols, 2))
    for gi, _ in enumerate(g_indices, 1):
        headers.append("g(r)" if len(g_indices) == 1 else f"g_{gi}(r)")
    for parts in last:
        row = [parts[1]] + [parts[idx] for idx in g_indices if idx < len(parts)]
        rows.append(row)
    return headers, rows


def _parse_vasp_neb(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Parse VASP VTST neb.dat / spline.dat: col1=idx, col2=dist, col3=energy(rel or abs)."""
    data_pts: List[List[float]] = []
    for raw in lines:
        ln = raw.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split()
        vals = [_to_float_clean(p) for p in parts]
        if len(vals) >= 2 and all(v is not None for v in vals[: min(3, len(vals))]):
            data_pts.append([float(v) for v in vals if v is not None])
    if not data_pts:
        return [], []
    # VTST neb.dat has >=3 cols: image_idx, distance, energy, [force]
    if len(data_pts[0]) >= 3:
        xs = [p[1] for p in data_pts]
        ys = [p[2] for p in data_pts]
    else:
        xs = [p[0] for p in data_pts]
        ys = [p[1] for p in data_pts]
    x_span = (max(xs) - min(xs)) if len(xs) > 1 else 1.0
    x_min = min(xs)
    e0 = ys[0]
    norm_xs = [round((x - x_min) / x_span, 6) if x_span > 1e-12 else 0.0 for x in xs]
    rel_ys = [round(y - e0, 6) for y in ys]
    return ["Reaction coordinate (norm.)", "Relative energy (eV)"], [[str(x), str(y)] for x, y in zip(norm_xs, rel_ys)]


_ORIGIN_UNIT_HINT_RE = re.compile(
    r"^(?:[pnumkMGT]?[VA]|eV|meV|eV/atom|meV/atom|[kMG]?Hz|[kM]?Ohm|Ω|deg|°|rad|K|°C|C|%|pct|cm\^-?1|nm|um|μm|mm|Å|A|1/A|1/Å|[kM]?V/cm|uC/cm\^?2|μC/cm\^?2|[pnu]?F|[MG]?Pa|[pmun]?s|CPS|cps|counts|a\.u\.|arb\.?\s*u\.?)$",
    re.IGNORECASE,
)


def _fold_origin_subheader_rows(headers: List[str], rows: List[List[str]]) -> Tuple[List[str], List[List[str]]]:
    """Fold Origin exported Units/Comments/F(x)= non-numeric subheader rows when followed by numeric data rows."""
    if not headers or len(rows) < 3:
        return headers, rows

    def _row_has_number(r: List[str]) -> bool:
        return any(_to_float_clean(c) is not None for c in r if str(c).strip())

    lead_meta = 0
    while lead_meta < min(3, len(rows) - 2) and not _row_has_number(rows[lead_meta]):
        lead_meta += 1
    if lead_meta == 0:
        return headers, rows
    if sum(1 for r in rows[lead_meta:lead_meta + 4] if _row_has_number(r)) < 2:
        return headers, rows

    unit_row = rows[0]
    non_empty_u = [c.strip() for c in unit_row if c and c.strip()]
    looks_like_units = bool(non_empty_u) and all(
        len(u) <= 20 and not u.lower().startswith("f(x)") and (_ORIGIN_UNIT_HINT_RE.match(u) is not None or "/" in u or "^" in u)
        for u in non_empty_u
    )
    new_headers = list(headers)
    if looks_like_units:
        for idx, h in enumerate(new_headers):
            u = unit_row[idx].strip() if idx < len(unit_row) else ""
            if u and "(" not in h and "[" not in h:
                new_headers[idx] = f"{h} ({u})"
    return new_headers, rows[lead_meta:]


def _parse_keithley_csv(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Parse Keithley B1500A / Keysight EasyEXPERT CSV (DataName / DataValue records)."""
    headers: List[str] = []
    rows: List[List[str]] = []
    for rec in csv.reader(lines):
        if not rec:
            continue
        tag = rec[0].strip()
        if tag == "DataName" and not headers:
            headers = [c.strip() for c in rec[1:] if c.strip()]
        elif tag == "DataValue" and headers:
            vals = [rec[i + 1].strip() if (i + 1) < len(rec) else "" for i in range(len(headers))]
            if any(vals):
                rows.append(vals)
    return headers, rows


def _split_line_by_delim(line: str, delim: Optional[str]) -> List[str]:
    if delim is not None:
        return [c.strip() for c in next(csv.reader([line], delimiter=delim), [])]
    return line.strip().split()


def _parse_dirty_csv(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    clean_lines: List[str] = []
    last_comment_before_data: Optional[str] = None
    seen_data = False
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith(("#", "%", "//")):
            if not seen_data:
                stripped_c = re.sub(r"^(?:#|%|//)+\s*", "", s).strip()
                if stripped_c:
                    last_comment_before_data = stripped_c
            continue
        seen_data = True
        clean_lines.append(ln)
    if not clean_lines:
        return [], []
    sample = clean_lines[0]
    tab_ch = chr(9)
    delim: Optional[str] = None
    if "," in sample:
        delim = ","
        reader = list(csv.reader(clean_lines))
    elif tab_ch in sample:
        delim = tab_ch
        reader = list(csv.reader(clean_lines, delimiter=tab_ch))
    elif ";" in sample:
        delim = ";"
        reader = list(csv.reader(clean_lines, delimiter=";"))
    else:
        reader = [ln.strip().split() for ln in clean_lines]
    if not reader:
        return [], []
    first = [c.strip() for c in reader[0]]
    has_header = any(_to_float_clean(c) is None for c in first if c)
    if has_header:
        headers = first
        raw_rows = reader[1:]
    else:
        headers = [f"Col{i+1}" for i in range(len(first))]
        if last_comment_before_data:
            cand = _split_line_by_delim(last_comment_before_data, delim)
            if delim is None:
                cand = [re.sub(r"^\d+[:.)]\s*", "", c).strip() for c in cand if c.strip()]
            else:
                cand = [re.sub(r"^\d+[:.)]\s*", "", c).strip() for c in cand]
            if len(cand) == len(first) and any(_to_float_clean(c) is None for c in cand if c):
                headers = cand
        raw_rows = reader
    rows: List[List[str]] = []
    for r in raw_rows:
        if not any(str(c).strip() for c in r):
            continue
        cleaned = []
        for idx in range(len(headers)):
            cell = r[idx].strip() if idx < len(r) else ""
            if cell.lower() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "na", "n/a", "null", "none"}:
                cell = ""
            cleaned.append(cell)
        if any(cleaned):
            rows.append(cleaned)
    return _fold_origin_subheader_rows(headers, rows)


def _parse_xlsx(path: Path, sheet: Optional[str] = None) -> Tuple[List[str], List[List[str]]]:
    import openpyxl  # type: ignore
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[sheet] if (sheet and sheet in wb.sheetnames) else wb.active
    raw_rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not raw_rows:
        return [], []
    headers = [str(c).strip() if c is not None else f"Col{i+1}" for i, c in enumerate(raw_rows[0])]
    rows: List[List[str]] = []
    for r in raw_rows[1:]:
        if not any(c is not None and str(c).strip() for c in r):
            continue
        cleaned = []
        for idx in range(len(headers)):
            c = r[idx] if idx < len(r) else None
            if c is None:
                cleaned.append("")
            elif isinstance(c, float) and (not math.isfinite(c)):
                cleaned.append("")
            else:
                cleaned.append(str(c).strip())
        if any(cleaned):
            rows.append(cleaned)
    return _fold_origin_subheader_rows(headers, rows)


def _read_text_fallback(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8-sig", errors="replace")

UNIT_CONVERTERS: Dict[str, Tuple[float, str, str]] = {
    "eV_to_meV": (1000.0, r"\beV\b", "meV"),
    "meV_to_eV": (0.001, r"\bmeV\b", "eV"),
    "A_to_nm": (0.1, r"\b(?:A|Å)\b", "nm"),
    "nm_to_A": (10.0, r"\bnm\b", "Å"),
}


def compute_auto_table_metrics(headers: List[str], rows: List[List[str]]) -> Dict[str, Any]:
    """Auto-compare reference/truth Y column (DFT/Exp/Truth or Col 2) against all other numeric Y columns."""
    if len(headers) < 3 or not rows:
        return {}
    ref_idx = 1
    for idx in range(1, len(headers)):
        hl = headers[idx].strip().lower()
        if any(tok in hl for tok in ("dft", "exp", "truth", "ref", "aimd")):
            ref_idx = idx
            break
    by_series: Dict[str, Dict[str, float]] = {}
    for idx in range(1, len(headers)):
        if idx == ref_idx:
            continue
        yt: List[float] = []
        yp: List[float] = []
        for r in rows:
            if ref_idx < len(r) and idx < len(r):
                a, b = _to_float_clean(r[ref_idx]), _to_float_clean(r[idx])
                if a is not None and b is not None:
                    yt.append(a)
                    yp.append(b)
        if yt:
            by_series[headers[idx]] = compute_error_metrics(yt, yp)
    if not by_series:
        return {}
    return {"reference_column": headers[ref_idx], "models": by_series}


def ingest_table(
    path: Path,
    *,
    sheet: Optional[str] = None,
    format_hint: str = "auto",
    unit_convert: Optional[str] = None,
) -> Dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Data file not found: {path}")

    full_text = "" if path.suffix.lower() in {".xlsx", ".xls"} else _read_text_fallback(path)
    if format_hint == "auto":
        fmt = _detect_format(path, full_text[:4096])
    else:
        fmt = format_hint.strip().lower()

    if fmt == "xlsx":
        headers, rows = _parse_xlsx(path, sheet=sheet)
    else:
        lines = full_text.splitlines()
        if fmt == "lammps_log":
            headers, rows = _parse_lammps_log(lines)
        elif fmt == "lammps_rdf":
            headers, rows = _parse_lammps_rdf(lines)
        elif fmt == "vasp_neb":
            headers, rows = _parse_vasp_neb(lines)
        elif fmt == "keithley_csv":
            headers, rows = _parse_keithley_csv(lines)
        else:
            headers, rows = _parse_dirty_csv(lines)

    converted = False
    if unit_convert in UNIT_CONVERTERS and len(headers) >= 2:
        factor, src_pat, dst_unit = UNIT_CONVERTERS[unit_convert]
        new_headers = [headers[0]] + [
            re.sub(src_pat, dst_unit, h) for h in headers[1:]
        ]
        new_rows: List[List[str]] = []
        for r in rows:
            nr = [r[0]]
            for cell in r[1:]:
                fv = _to_float_clean(cell)
                nr.append(f"{fv * factor:.6g}" if fv is not None else cell)
            new_rows.append(nr)
        headers, rows = new_headers, new_rows
        converted = True

    return {
        "status": "ok",
        "source": str(path.resolve()),
        "format": fmt,
        "unit_converted": unit_convert if converted else None,
        "n_cols": len(headers),
        "n_rows": len(rows),
        "headers": headers,
        "rows": rows,
    }


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="Clean and normalize scientific data (CSV/Excel/VASP NEB/LAMMPS log & RDF).")
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, default=None, help="Optional clean CSV output path")
    parser.add_argument("--format", default="auto", choices=["auto", "csv", "xlsx", "vasp_neb", "lammps_log", "lammps_rdf"])
    parser.add_argument("--sheet", default=None)
    parser.add_argument(
        "--unit-convert",
        "--convert-unit",
        dest="unit_convert",
        default=None,
        choices=[None, "eV_to_meV", "meV_to_eV", "A_to_nm", "nm_to_A"],
    )
    parser.add_argument("--metrics", action="store_true", help="Auto-compute MAE/RMSE/P90/R2 against reference column")
    parser.add_argument("--metrics-cols", nargs=2, default=None, metavar=("TRUE_COL", "PRED_COL"))
    args = parser.parse_args()

    try:
        res = ingest_table(args.input, sheet=args.sheet, format_hint=args.format, unit_convert=args.unit_convert)
    except FileNotFoundError as exc:
        print(json.dumps({"status": "error", "error_code": "DATA_FILE_NOT_FOUND", "path": str(args.input), "message": str(exc)}, ensure_ascii=False, indent=2))
        return 10
    except Exception as exc:
        print(json.dumps({"status": "error", "error_code": "DATA_INGEST_FAILED", "path": str(args.input), "message": str(exc)}, ensure_ascii=False, indent=2))
        return 10
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(res["headers"])
            w.writerows(res["rows"])
        res["out_csv"] = str(args.out.resolve())

    if args.metrics_cols:
        tc, pc = args.metrics_cols
        hdr = res["headers"]
        if tc in hdr and pc in hdr:
            ti, pi = hdr.index(tc), hdr.index(pc)
            yt, yp = [], []
            for r in res["rows"]:
                a, b = _to_float_clean(r[ti]), _to_float_clean(r[pi])
                if a is not None and b is not None:
                    yt.append(a); yp.append(b)
            res["metrics"] = compute_error_metrics(yt, yp)
        else:
            print(json.dumps({"status": "error", "error_code": "METRICS_COL_NOT_FOUND", "requested": [tc, pc], "available": hdr}, ensure_ascii=False, indent=2))
            return 10
    elif args.metrics:
        auto_m = compute_auto_table_metrics(res["headers"], res["rows"])
        if auto_m:
            res["metrics"] = auto_m

    summary = {k: v for k, v in res.items() if k != "rows"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
