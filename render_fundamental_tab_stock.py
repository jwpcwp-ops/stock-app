from __future__ import annotations

from datetime import datetime, timedelta
import glob
import os
import re
from typing import Any

import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

FUND_SUMMARY_CSV_CANDIDATES = [
    "基本面與估價總表.csv",
    "data/基本面與估價總表.csv",
    "股票應用程式/資料/基本面與估價總表.csv",
    r"D:\網站資源\新財報管線\基本面與估價總表.csv",
    r"D:\2026Q1\下載網站\基本面與估價總表.csv",
]

_Q_BASE_RE = re.compile(r"^(20\d{2})\s*\.?\s*([1-4])\s*Q", re.IGNORECASE)
_MISSING_TOKENS = {"", "-", "--", "—", "N/A", "NA", "NONE", "NAN", "NULL", "INF", "-INF"}

ROLLING_MULTS = [0.618, 0.800, 1.000, 1.200, 1.382]
FIXED_BAND_RATIOS = [0.0, 0.25, 0.50, 0.75, 1.0]


def _get_dividend_search_years(count: int = 8) -> list[str]:
    curr_y = datetime.today().year
    return [str(curr_y - i) for i in range(count)]


def _q_sort_key(q_lbl: Any) -> tuple[int, int]:
    m = re.match(r"^(\d{4})\.?([1-4])Q$", str(q_lbl or "").strip(), re.IGNORECASE)
    if not m:
        return (-1, -1)
    return (int(m.group(1)), int(m.group(2)))


def _resolve_fund_summary_csv(csv_path: str | os.PathLike | None = None) -> str | None:
    if csv_path:
        p = os.fspath(csv_path)
        if os.path.exists(p):
            return p
    for p in FUND_SUMMARY_CSV_CANDIDATES:
        if p and os.path.exists(p):
            return p
    for pat in ("**/基本面與估價總表.csv",):
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    return None


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, (float, np.floating)):
        return bool(np.isnan(val) or np.isinf(val))
    s = str(val).replace(",", "").strip().upper()
    return s in _MISSING_TOKENS


def _parse_pos_float(val: Any) -> float | None:
    if _is_missing(val):
        return None
    s = str(val).replace(",", "").replace("%", "").strip()
    try:
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _clean_num_fubon(text: Any) -> float | None:
    if _is_missing(text):
        return None
    t = str(text).strip().replace(",", "").replace("−", "-").replace("－", "-").strip()
    try:
        if "(" in t and ")" in t:
            fv = -float(t.replace("(", "").replace(")", ""))
        else:
            fv = float(t)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _format_yield_display(val: Any) -> str:
    if _is_missing(val):
        return "—"
    s = str(val).strip()
    if "%" in s:
        return s
    fv = _parse_pos_float(s)
    return f"{fv:.2f}%" if fv is not None else s


def _match_quarter_value_cols(cols: list[str], keywords: tuple[str, ...], limit: int = 8) -> list[str]:
    picked: list[str] = []
    for c in cols:
        cs = str(c).strip()
        base = re.sub(r"\.\d+$", "", cs)
        if any(k in base for k in keywords) and _Q_BASE_RE.search(base):
            picked.append(c)
            if len(picked) >= limit:
                break
    return picked


def _load_summary_8q_map_impl(csv_path: str | None = None) -> dict[str, dict[str, Any]]:
    target = _resolve_fund_summary_csv(csv_path)
    if not target or not os.path.exists(target):
        return {}

    df = None
    for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
        try:
            df = pd.read_csv(target, dtype=str, encoding=enc)
            break
        except Exception:
            continue
    if df is None or df.empty:
        return {}

    cols = [str(c).strip() for c in df.columns]
    code_idx = cols.index("代碼") if "代碼" in cols else 0

    def _find_col_idx(candidates: list[str]) -> int | None:
        for cand in candidates:
            if cand in cols:
                return cols.index(cand)
        for i, c in enumerate(cols):
            cs = c.replace("\n", "").replace(" ", "").strip()
            if any(cand.replace(" ", "") in cs for cand in candidates):
                return i
        return None

    pe60_idx = _find_col_idx(["近60日平均本益比", "60日平均本益比"])
    pb60_idx = _find_col_idx(["近60日平均淨值比", "60日平均淨值比"])
    yield_idx = _find_col_idx(["最新殖利率", "殖利率"])
    pepb_date_idx = _find_col_idx(["PEPB截止日", "截止日"])
    market_idx = _find_col_idx(["市場別"])

    def _find_section_8q(section_names: tuple[str, ...]) -> tuple[list[str], list[int]]:
        for i, c in enumerate(cols):
            base = re.sub(r"\.\d+$", "", c)
            if base in section_names or any(k in base for k in section_names):
                q_cols, q_idxs = [], []
                for j in range(i + 1, min(i + 12, len(cols))):
                    bj = re.sub(r"\.\d+$", "", cols[j])
                    if _Q_BASE_RE.search(bj):
                        q_cols.append(bj)
                        q_idxs.append(j)
                        if len(q_idxs) == 8:
                            break
                if q_idxs:
                    return q_cols, q_idxs
        return [], []

    eq_periods, eq_idxs = _find_section_8q(("股東權益", "母公司股東權益合計"))
    ni_periods, ni_idxs = _find_section_8q(("單季淨利", "歸屬母公司淨利"))

    if not eq_idxs:
        eq_cols = _match_quarter_value_cols(cols, ("股東權益", "母公司股東權益"), limit=8)
        eq_idxs = [cols.index(c) for c in eq_cols]
        eq_periods = [re.sub(r"\.\d+$", "", c) for c in eq_cols]
    if not ni_idxs:
        ni_cols = _match_quarter_value_cols(cols, ("單季淨利", "歸屬母公司淨利"), limit=8)
        ni_idxs = [cols.index(c) for c in ni_cols]
        ni_periods = [re.sub(r"\.\d+$", "", c) for c in ni_cols]

    def _order_desc(periods: list[str], idxs: list[int]) -> tuple[list[str], list[int]]:
        if len(periods) >= 2 and _q_sort_key(periods[0]) < _q_sort_key(periods[-1]):
            return list(reversed(periods)), list(reversed(idxs))
        return periods, idxs

    eq_periods, eq_idxs = _order_desc(eq_periods, eq_idxs)
    ni_periods, ni_idxs = _order_desc(ni_periods, ni_idxs)
    periods_8 = (eq_periods or ni_periods)[:8]

    eps_y_cols, div_y_cols = [], []
    for i, c in enumerate(cols):
        m_yr = re.search(r"(20\d{2})", c)
        if not m_yr:
            continue
        yr = m_yr.group(1)
        if "EPS" in c.upper() and "季" not in c and "Q" not in c.upper():
            eps_y_cols.append((yr, i))
        elif "股利" in c or "股息" in c:
            div_y_cols.append((yr, i))

    out: dict[str, dict[str, Any]] = {}
    for row_vals in df.itertuples(index=False, name=None):
        row = list(row_vals)
        cid = str(row[code_idx] or "").strip().replace(".0", "")
        if not cid:
            continue

        eq_8 = [_clean_num_fubon(row[j]) if j < len(row) else None for j in eq_idxs[:8]]
        eq_8 = (eq_8 + [None] * 8)[:8]

        ni_8 = [_clean_num_fubon(row[j]) if j < len(row) else None for j in ni_idxs[:8]]
        ni_8 = (ni_8 + [None] * 8)[:8]

        eps_y_map, eps_y_list = {}, []
        for yr, col_i in sorted(eps_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row[col_i] if col_i < len(row) else None)
            if v is not None and yr not in eps_y_map:
                eps_y_map[yr] = v
                eps_y_list.append(v)

        div_map, div_years = {}, []
        for yr, col_i in sorted(div_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row[col_i] if col_i < len(row) else None)
            if v is not None and yr not in div_map:
                div_map[yr] = v
                div_years.append(yr)

        pe_60d = _parse_pos_float(row[pe60_idx]) if (pe60_idx is not None and pe60_idx < len(row)) else None
        pb_60d = _parse_pos_float(row[pb60_idx]) if (pb60_idx is not None and pb60_idx < len(row)) else None
        yld_raw = str(row[yield_idx]).strip() if (yield_idx is not None and yield_idx < len(row) and not _is_missing(row[yield_idx])) else ""
        pepb_date = str(row[pepb_date_idx]).strip() if (pepb_date_idx is not None and pepb_date_idx < len(row) and not _is_missing(row[pepb_date_idx])) else ""
        market_lbl = str(row[market_idx]).strip() if (market_idx is not None and market_idx < len(row) and not _is_missing(row[market_idx])) else ""

        has_any = (
            any(v is not None for v in eq_8)
            or any(v is not None for v in ni_8)
            or pe_60d is not None
            or pb_60d is not None
            or bool(yld_raw)
        )
        if has_any:
            out[cid] = {
                "periods_8": periods_8,
                "equity_8": eq_8,
                "ni_8": ni_8,
                "eq_cols_used": [cols[j] for j in eq_idxs[:8]],
                "ni_cols_used": [cols[j] for j in ni_idxs[:8]],
                "eps_y_map": eps_y_map,
                "eps_y_list": eps_y_list,
                "div_map": div_map,
                "div_years": div_years,
                "avg_pe_60d": pe_60d,
                "avg_pb_60d": pb_60d,
                "yield_str": yld_raw if yld_raw else None,
                "pepb_date": pepb_date,
                "market": market_lbl,
                "source_csv": os.path.basename(target),
            }
    return out


@st.cache_data(ttl=600)
def _load_summary_8q_map_cached(csv_path: str | None = None) -> dict[str, dict[str, Any]]:
    return _load_summary_8q_map_impl(csv_path)


def _norm_q_str(q_txt: Any) -> str:
    s = str(q_txt or "").replace("\u3000", "").strip().upper()
    return s.replace(" ", "") if "Q" in s else ""


def _prev_q_str(q_lbl: str) -> str:
    m = re.match(r"^(\d{4})\.?([1-4])Q$", q_lbl)
    if not m:
        return ""
    yr, qn = int(m.group(1)), int(m.group(2))
    return f"{yr}.{qn - 1}Q" if qn > 1 else f"{yr - 1}.4Q"


def _build_dynamic_quarters_8(p8_list: list[str] | None, zcq_p_list: list[str] | None) -> list[str]:
    q8: list[str] = []
    for item in (p8_list or []):
        lbl = _norm_q_str(item)
        if lbl and lbl not in q8:
            q8.append(lbl)
        if len(q8) == 8:
            return q8
    for item in (zcq_p_list or []):
        lbl = _norm_q_str(item)
        if lbl and lbl not in q8:
            q8.append(lbl)
        if len(q8) == 8:
            return q8
    if not q8:
        now_d = datetime.today()
        est_q = (now_d.month - 1) // 3
        anchor = f"{now_d.year - 1}.3Q" if est_q <= 0 else f"{now_d.year}.{est_q}Q"
        q8.append(anchor)
    while len(q8) < 8:
        nxt_prev = _prev_q_str(q8[-1])
        if not nxt_prev:
            break
        q8.append(nxt_prev)
    idx_fallback = len(q8) + 1
    while len(q8) < 8:
        q8.append(f"近第{idx_fallback}季")
        idx_fallback += 1
    return q8[:8]


def cap_growth_rate_30(growth_pct: float | None, cap: float = 30.0) -> float:
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(max(float(growth_pct), 0.0), float(cap)))


def _eval_5y_diluted_eps_gt_1(yr_cols: list[str], eps_vals_5y: list[str], threshold: float = 1.0) -> dict[str, Any]:
    yrs = (list(yr_cols or []) + ["—"] * 5)[:5]
    vals = (list(eps_vals_5y or []) + ["—"] * 5)[:5]
    parsed, passed_flags, missing_years, failed_years = [], [], [], []
    for yr, raw_v in zip(yrs, vals):
        fv = _parse_pos_float(raw_v)
        parsed.append(fv)
        if fv is None:
            passed_flags.append(False)
            missing_years.append(yr)
        elif fv > threshold:
            passed_flags.append(True)
        else:
            passed_flags.append(False)
            failed_years.append(f"{yr}({fv:.2f})")
    passed_count = sum(1 for f in passed_flags if f)
    all_pass = all(passed_flags)
    if all_pass:
        status_text, badge_bg, badge_fg, border_color = (
            f"符合（連5年 EPS > {threshold:.0f}）", "#dcfce7", "#15803d", "#22c55e"
        )
    elif missing_years:
        status_text, badge_bg, badge_fg, border_color = (
            f"待確認（{passed_count}/5 達標，缺漏：{', '.join(missing_years)}）",
            "#fef3c7", "#b45309", "#f59e0b"
        )
    else:
        status_text, badge_bg, badge_fg, border_color = (
            f"未達標（{passed_count}/5 達標，未過關：{', '.join(failed_years)}）",
            "#fee2e2", "#dc2626", "#ef4444"
        )
    return {
        "threshold": threshold,
        "all_pass": all_pass,
        "has_
