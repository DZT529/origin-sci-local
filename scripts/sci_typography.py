#!/usr/bin/env python3
"""Scientific typography & OriginPro rich-text normalization utilities.

Two distinct, safe formatters:
1. `format_origin_richtext(text)`: For GraphTitle, axis labels/units, and callouts where Origin
   LabTalk escape sequences (`\\-(sub)`, `\\+(sup)`, `\\i(italic)`) render natively.
2. `format_unicode_label(text)`: For worksheet series names, legend entries, and categorical
   labels where parentheses `()` must be avoided so Origin `Col("...")` binding never breaks.
"""
from __future__ import annotations

import re
from typing import Tuple

_RICHTEXT_RULES: Tuple[Tuple[str, str], ...] = (
    (r"\bmeV/A\b", "meV/Å"),
    (r"\beV/A\b", "eV/Å"),
    (r"\bA\^3\b", r"Å\+(3)"),
    (r"\bA\^2\b", r"Å\+(2)"),
    (r"\bcm\^2/s\b", r"cm\+(2)/s"),
    (r"\bnm\^2\b", r"nm\+(2)"),
    (r"\bK\^-1\b", r"K\+(-1)"),
    (r"\bcm\^-3\b", r"cm\+(-3)"),
    (r"\buA\b", "μA"),
    (r"\bum\b", "μm"),
    (r"\bm-HfO2\b", r"\i(m)-HfO\-(2)"),
    (r"\bt-HfO2\b", r"\i(t)-HfO\-(2)"),
    (r"\bo-HfO2\b", r"\i(o)-HfO\-(2)"),
    (r"\bc-HfO2\b", r"\i(c)-HfO\-(2)"),
    (r"\bHfO2\b", r"HfO\-(2)"),
    (r"\bZrO2\b", r"ZrO\-(2)"),
    (r"\bSiO2\b", r"SiO\-(2)"),
    (r"\bAl2O3\b", r"Al\-(2)O\-(3)"),
    (r"\bTiO2\b", r"TiO\-(2)"),
    (r"\bH2O\b", r"H\-(2)O"),
    (r"\bV_O\^2\+|\bV_O2\+|\bVo\s*\+2\b|\bVo2\+", r"V\-(O)\+(2+)"),
    (r"\bV_O\^\+|\bV_O1\+|\bVo\s*\+1\b|\bVo1\+|\bVo\+", r"V\-(O)\+(+)"),
    (r"\bV_O\^0\b|\bV_O0\b|\bVo\s*0\b|\bVo0\b", r"V\-(O)\+(0)"),
    (r"\bV_O\b|\bVo\b", r"V\-(O)"),
    (r"\bI_DS\b|\bIds\b", r"\i(I)\-(DS)"),
    (r"\bV_GS\b|\bVgs\b", r"\i(V)\-(GS)"),
    (r"\bV_DS\b|\bVds\b", r"\i(V)\-(DS)"),
    (r"\bL_g\b|\bLg\b", r"\i(L)\-(g)"),
    (r"\bE_VBM\b", r"\i(E)\-(VBM)"),
    (r"\bE_CBM\b", r"\i(E)\-(CBM)"),
    (r"\bE_F\b", r"\i(E)\-(F)"),
    (r"\bE_f\b", r"\i(E)\-(f)"),
    (r"\bE_g\b", r"\i(E)\-(g)"),
    (r"\bE_b\b", r"\i(E)\-(b)"),
    (r"\bE_a\b", r"\i(E)\-(a)"),
    (r"\bk_B\b", r"\i(k)\-(B)"),
    (r"\bDeltaE\b", r"\g(D)\i(E)"),
    (r"\bR\^2\b", r"\i(R)\+(2)"),
    (r"\b1000/T\b", r"1000/\i(T)"),
)

_UNICODE_RULES: Tuple[Tuple[str, str], ...] = (
    (r"\bmeV/A\b", "meV/Å"),
    (r"\beV/A\b", "eV/Å"),
    (r"\bA\^3\b", "Å³"),
    (r"\bA\^2\b", "Å²"),
    (r"\bcm\^2/s\b", "cm²/s"),
    (r"\bnm\^2\b", "nm²"),
    (r"\bK\^-1\b", "K⁻¹"),
    (r"\bcm\^-3\b", "cm⁻³"),
    (r"\buA\b", "μA"),
    (r"\bum\b", "μm"),
    (r"\bm-HfO2\b", "m-HfO₂"),
    (r"\bt-HfO2\b", "t-HfO₂"),
    (r"\bo-HfO2\b", "o-HfO₂"),
    (r"\bc-HfO2\b", "c-HfO₂"),
    (r"\bHfO2\b", "HfO₂"),
    (r"\bZrO2\b", "ZrO₂"),
    (r"\bSiO2\b", "SiO₂"),
    (r"\bAl2O3\b", "Al₂O₃"),
    (r"\bTiO2\b", "TiO₂"),
    (r"\bV_O\^2\+|\bV_O2\+|\bVo\s*\+2\b|\bVo2\+", "Vo²⁺"),
    (r"\bV_O\^\+|\bV_O1\+|\bVo\s*\+1\b|\bVo1\+|\bVo\+", "Vo⁺"),
    (r"\bV_O\^0\b|\bV_O0\b|\bVo\s*0\b|\bVo0\b", "Vo⁰"),
    (r"\bDeltaE\b", "ΔE"),
    (r"\bR\^2\b", "R²"),
)


_UNICODE_SUB_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ", "0123456789+-=()aeoxhklmnpst")
_UNICODE_SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ", "0123456789+-=()ni")
_UNICODE_SUB_RE = re.compile(r"[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ]+")
_UNICODE_SUP_RE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+")
_UNICODE_GREEK_TO_ORIGIN: Tuple[Tuple[str, str], ...] = (
    ("\u0394", r"\g(D)"),
    ("\u2206", r"\g(D)"),
    ("\u03b4", r"\g(d)"),
    ("\u03bc", r"\g(m)"),
    ("\u00b5", r"\g(m)"),
    ("\u03b1", r"\g(a)"),
    ("\u03b2", r"\g(b)"),
    ("\u03b3", r"\g(g)"),
    ("\u03b5", r"\g(e)"),
    ("\u03b8", r"\g(q)"),
    ("\u03bb", r"\g(l)"),
    ("\u03c0", r"\g(p)"),
    ("\u03c1", r"\g(r)"),
    ("\u03c3", r"\g(s)"),
    ("\u03c4", r"\g(t)"),
    ("\u03c6", r"\g(f)"),
    ("\u03c9", r"\g(w)"),
    ("\u03a9", r"\g(W)"),
    ("\u2126", r"\g(W)"),
    ("\u2212", "-"),
    ("\u221d", "~"),
)


def _convert_unicode_scripts_to_origin(text: str) -> str:
    """Convert Unicode sub/superscript runs and Greek/math symbols to native 7-bit-safe Origin escapes.

    Windows Arial lacks several Unicode subscript/math glyphs (like '₁' U+2081, '∝' U+221D) and exports
    subsetted CID fonts without ToUnicode CMaps for raw Greek symbols unless mapped to \\-(...), \\+(...), \\g(...).
    """
    if not text:
        return text
    s = _UNICODE_SUB_RE.sub(lambda m: f"\\-({m.group(0).translate(_UNICODE_SUB_MAP)})", text)
    s = _UNICODE_SUP_RE.sub(lambda m: f"\\+({m.group(0).translate(_UNICODE_SUP_MAP)})", s)
    for uc_ch, orig_esc in _UNICODE_GREEK_TO_ORIGIN:
        if uc_ch in s:
            s = s.replace(uc_ch, orig_esc)
    return s


def format_origin_richtext(text: str) -> str:
    """Convert physics/materials ASCII shorthand and Unicode sub/superscripts into OriginPro rich text."""
    s = str(text or "")
    if not s:
        return s
    has_origin_rt = any(tok in s for tok in (r"\-(", r"\+(", r"\i(", r"\b(", r"\g("))
    # Always convert Unicode sub/superscript glyphs (e.g. r₁ -> r\-(1), Å² -> Å\+(2)) to avoid Arial tofu boxes
    s = _convert_unicode_scripts_to_origin(s)
    if has_origin_rt:
        return s
    s = s.replace("+-", "±").replace("+/-", "±").replace("->", "→")
    for pat, repl in _RICHTEXT_RULES:
        s = re.sub(pat, lambda _, r=repl: r, s)
    # Convert generic ASCII letter_digit shorthand (e.g. r_1 -> r\-(1)) when not already formatted
    if not any(tok in s for tok in (r"\-(", r"\+(")):
        s = re.sub(r"(?<![A-Za-z0-9\\])([A-Za-z])_([0-9]+)\b", r"\1\-(\2)", s)
    s = _convert_unicode_scripts_to_origin(s)
    return s


def format_unicode_label(text: str) -> str:
    """Convert ASCII shorthand into clean Unicode without parentheses (safe for Col names)."""
    s = str(text or "")
    if not s:
        return s
    s = s.replace("+-", "±").replace("+/-", "±").replace("->", "→")
    for pat, repl in _UNICODE_RULES:
        s = re.sub(pat, lambda _, r=repl: r, s)
    return s
