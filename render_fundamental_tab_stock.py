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


def _col_letter_to_idx(col_letters: str) -> int:
    """Convert Excel column letters (e.g. 'AO' -> 40, 'AP' -> 41) to 0-based index."""
    col_letters = col_letters.strip().upper()
    idx = 0
    for ch in col_letters:
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1 if idx > 0 else -1


def _extract_quarter_values_by_position(
    cols: list[str],
    row_values: list[Any],
    section_headers: set[str],
    stop_headers: set[str],
    limit: int = 8,
) -> tuple[list[str], list[float | None]]:
    """
    Positional + header-aware extractor that handles duplicate/suffixed CSV column names
    (e.g. 股東權益, 股東權益.1, 2026.3Q, Unnamed: xx) without losing values.
    """
    matched_cols: list[str] = []
    matched_vals: list[float | None] = []
    in_section = False

    for i, c in enumerate(cols):
        cs = str(c).strip()
        base = re.sub(r"\.\d+$", "", cs)
        if cs in section_headers or base in section_headers:
            in_section = True
            continue
        if in_section and (cs in stop_headers or base in stop_headers):
            break
        if in_section:
            raw_v = row_values[i] if i < len(row_values) else None
            num_v = _clean_num_fubon(raw_v)
            if _Q_BASE_RE.search(base) or num_v is not None:
                matched_cols.append(cs)
                matched_vals.append(num_v)
                if len(matched_cols) >= limit:
                    break

    return matched_cols, matched_vals


def _extract_section_quarter_cols(
    cols: list[str],
    section_headers: set[str],
    stop_headers: set[str],
    limit: int = 8,
) -> list[str]:
    matched: list[str] = []
    in_section = False
    for c in cols:
        cs = str(c).strip()
        base = re.sub(r"\.\d+$", "", cs)
        if cs in section_headers or base in section_headers:
            in_section = True
            continue
        if in_section and (cs in stop_headers or base in stop_headers):
            break
        if in_section and _Q_BASE_RE.search(base):
            matched.append(c)
            if len(matched) >= limit:
                break
    return matched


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
    """Core CSV loader (uncached so it can also be unit-tested directly)."""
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

    cols = list(df.columns)
    code_idx = 0
    if "代碼" in cols:
        code_idx = cols.index("代碼")
    else:
        for i, c in enumerate(cols):
            if any(k in str(c) for k in ("代號", "股票", "stock_id", "code")):
                code_idx = i
                break

    def _find_col_idx(candidates: list[str]) -> int | None:
        for cand in candidates:
            if cand in cols:
                return cols.index(cand)
        for i, c in enumerate(cols):
            cs = str(c).replace("\n", "").replace(" ", "").strip()
            if any(cand.replace(" ", "") in cs for cand in candidates):
                return i
        return None

    pe60_idx = _find_col_idx(["近60日平均本益比", "60日平均本益比"])
    pb60_idx = _find_col_idx(["近60日平均淨值比", "60日平均淨值比"])
    yield_idx = _find_col_idx(["最新殖利率", "殖利率"])
    pepb_date_idx = _find_col_idx(["PEPB截止日", "截止日"])
    market_idx = _find_col_idx(["市場別"])

    eq_cols = _extract_section_quarter_cols(
        cols,
        section_headers={"股東權益", "母公司股東權益合計"},
        stop_headers={"單季淨利", "歸屬母公司淨利", "歸屬母公司淨利（損）"},
        limit=8,
    )
    if not eq_cols:
        eq_cols = _match_quarter_value_cols(cols, ("股東權益", "母公司股東權益"), limit=8)

    ni_cols = _extract_section_quarter_cols(
        cols,
        section_headers={"單季淨利", "歸屬母公司淨利", "歸屬母公司淨利（損）"},
        stop_headers={"股東權益", "母公司股東權益合計", "年度EPS", "股利"},
        limit=8,
    )
    if not ni_cols:
        ni_cols = _match_quarter_value_cols(cols, ("單季淨利", "歸屬母公司淨利"), limit=8)

    # Locate AO/AP-style equity section index if present
    ao_idx = _col_letter_to_idx("AO")
    ap_idx = _col_letter_to_idx("AP")

    def _q_lbl(col_name: str) -> str:
        base = re.sub(r"\.\d+$", "", str(col_name).strip())
        m = _Q_BASE_RE.match(base)
        if m:
            return f"{m.group(1)}.{m.group(2)}Q"
        m2 = re.search(r"(20\d{2})\s*\.?\s*([1-4])\s*Q", base, re.IGNORECASE)
        return f"{m2.group(1)}.{m2.group(2)}Q" if m2 else base

    raw_periods_8 = [_q_lbl(c) for c in (eq_cols or ni_cols)[:8]]
    order_idx = list(range(len(raw_periods_8)))
    if len(raw_periods_8) >= 2:
        k0, k1 = _q_sort_key(raw_periods_8[0]), _q_sort_key(raw_periods_8[-1])
        if k0 != (-1, -1) and k1 != (-1, -1) and k0 < k1:
            order_idx = list(reversed(order_idx))
    periods_8 = [raw_periods_8[i] for i in order_idx]

    eps_y_cols, div_y_cols = [], []
    for i, c in enumerate(cols):
        cs = str(c).strip()
        m_yr = re.search(r"(20\d{2})", cs)
        if not m_yr:
            continue
        yr = m_yr.group(1)
        if "EPS" in cs.upper() and "季" not in cs and "Q" not in cs.upper():
            eps_y_cols.append((yr, i))
        elif "股利" in cs or "股息" in cs:
            div_y_cols.append((yr, i))

    out: dict[str, dict[str, Any]] = {}
    for row_vals in df.itertuples(index=False, name=None):
        row_list = list(row_vals)
        cid = str(row_list[code_idx] if code_idx < len(row_list) else "" or "").strip().replace(".0", "")
        if not cid:
            continue

        # Positional extraction first (immune to duplicate column name collisions)
        pos_eq_cols, pos_eq_vals = _extract_quarter_values_by_position(
            cols,
            row_list,
            section_headers={"股東權益", "母公司股東權益合計"},
            stop_headers={"單季淨利", "歸屬母公司淨利", "歸屬母公司淨利（損）"},
            limit=8,
        )
        pos_ni_cols, pos_ni_vals = _extract_quarter_values_by_position(
            cols,
            row_list,
            section_headers={"單季淨利", "歸屬母公司淨利", "歸屬母公司淨利（損）"},
            stop_headers={"股東權益", "母公司股東權益合計", "年度EPS", "股利"},
            limit=8,
        )

        eq_vals: list[float | None] = (pos_eq_vals + [None] * 8)[:8]
        ni_vals: list[float | None] = (pos_ni_vals + [None] * 8)[:8]

        # Direct AO/AP fallback when section headers are in AO/AP positions
        if eq_vals[0] is None and 0 <= ap_idx < len(row_list):
            if 0 <= ao_idx < len(row_list) and "股東權益" in str(cols[ao_idx]):
                eq_vals[0] = _clean_num_fubon(row_list[ap_idx])

        # Reorder if ascending
        if len(order_idx) == 8 and order_idx != list(range(8)):
            eq_vals = [eq_vals[i] if i < len(eq_vals) else None for i in order_idx]
            ni_vals = [ni_vals[i] if i < len(ni_vals) else None for i in order_idx]

        # Period labels from positional equity cols if available
        row_periods = [_q_lbl(c) for c in (pos_eq_cols or eq_cols)[:8]]
        if len(row_periods) >= 2:
            k0, k1 = _q_sort_key(row_periods[0]), _q_sort_key(row_periods[-1])
            if k0 != (-1, -1) and k1 != (-1, -1) and k0 < k1:
                row_periods = list(reversed(row_periods))
        effective_periods = row_periods if row_periods else periods_8

        eps_y_map, eps_y_list = {}, []
        for yr, col_i in sorted(eps_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row_list[col_i] if col_i < len(row_list) else None)
            if v is not None and yr not in eps_y_map:
                eps_y_map[yr] = v
                eps_y_list.append(v)

        div_map, div_years = {}, []
        for yr, col_i in sorted(div_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row_list[col_i] if col_i < len(row_list) else None)
            if v is not None and yr not in div_map:
                div_map[yr] = v
                div_years.append(yr)

        pe_60d = _parse_pos_float(row_list[pe60_idx]) if (pe60_idx is not None and pe60_idx < len(row_list)) else None
        pb_60d = _parse_pos_float(row_list[pb60_idx]) if (pb60_idx is not None and pb60_idx < len(row_list)) else None
        yld_raw = ""
        if yield_idx is not None and yield_idx < len(row_list) and not _is_missing(row_list[yield_idx]):
            yld_raw = str(row_list[yield_idx]).strip()
        pepb_date = ""
        if pepb_date_idx is not None and pepb_date_idx < len(row_list) and not _is_missing(row_list[pepb_date_idx]):
            pepb_date = str(row_list[pepb_date_idx]).strip()
        market_lbl = ""
        if market_idx is not None and market_idx < len(row_list) and not _is_missing(row_list[market_idx]):
            market_lbl = str(row_list[market_idx]).strip()

        has_any = (
            any(v is not None for v in eq_vals[:8])
            or any(v is not None for v in ni_vals[:8])
            or pe_60d is not None
            or pb_60d is not None
            or bool(yld_raw)
        )
        if has_any:
            out[cid] = {
                "periods_8": effective_periods,
                "equity_8": eq_vals[:8],
                "ni_8": ni_vals[:8],
                "eq_cols_used": (pos_eq_cols or eq_cols)[:8],
                "ni_cols_used": (pos_ni_cols or ni_cols)[:8],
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
    """從 基本面與估價總表.csv 讀取 8 季財報（新到舊）與近60日 PE/PB、殖利率、截止日。"""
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
        "has_missing": bool(missing_years),
        "passed_count": passed_count,
        "parsed_vals": parsed,
        "passed_flags": passed_flags,
        "missing_years": missing_years,
        "failed_years": failed_years,
        "status_text": status_text,
        "badge_bg": badge_bg,
        "badge_fg": badge_fg,
        "border_color": border_color,
    }


def filter_eps_gt_1(candidates: list[dict[str, Any]] | None, threshold: float = 1.0) -> list[dict[str, Any]]:
    return [
        item for item in (candidates or [])
        if isinstance(item, dict)
        and _eval_5y_diluted_eps_gt_1(
            item.get("yr_cols") or item.get("cols_5y") or [],
            item.get("eps_vals_5y") or item.get("eps_5y") or [],
            threshold=threshold,
        )["all_pass"]
    ]


def classify_valuation_tier(current_price: float | None, tiers: dict[str, float | None]) -> dict[str, Any]:
    if current_price is None or current_price <= 0:
        return {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}

    sp, ch, fa, ex, cr = (
        tiers.get("special"), tiers.get("cheap"), tiers.get("fair"),
        tiers.get("expensive"), tiers.get("crazy")
    )
    if sp is not None and current_price <= sp:
        tier, color = "特價區", "#16A34A"
    elif ch is not None and current_price <= ch:
        tier, color = "便宜區", "#22C55E"
    elif fa is not None and current_price <= fa:
        tier, color = "合理區", "#b47b00"
    elif ex is not None and current_price <= ex:
        tier, color = "昂貴區", "#EA580C"
    elif cr is not None and current_price <= cr:
        tier, color = "瘋狂區", "#DC2626"
    else:
        tier, color = "瘋狂之上", "#B91C1C"

    gap_cheap = round(((current_price - ch) / ch) * 100.0, 2) if (ch and ch > 0) else None
    return {"tier": tier, "color": color, "gap_to_cheap_pct": gap_cheap}


@st.cache_data(ttl=1800)
def _fetch_exchange_60d_pe_pb_cached(stock_id: str, days_target: int = 60) -> dict[str, Any]:
    cid = str(stock_id or "").strip().replace(".0", "")
    empty_out = {
        "avg_pe_60d": None,
        "avg_pb_60d": None,
        "pe_series_60d": [],
        "pb_series_60d": [],
        "source_label": "備援推算",
        "count_days": 0,
    }
    if not cid or cid == "99991":
        return empty_out

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }

    pe_vals, pb_vals = [], []
    matched_market = None

    try:
        r_openapi = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
            headers=headers, verify=False, timeout=8,
        )
        if r_openapi.status_code == 200:
            for item in (r_openapi.json() or []):
                if str(item.get("Code", "")).strip() == cid:
                    matched_market = "TWSE"
                    pv = _parse_pos_float(item.get("PEratio"))
                    bv = _parse_pos_float(item.get("PBratio"))
                    if pv and pv > 0:
                        pe_vals.append(pv)
                    if bv and bv > 0:
                        pb_vals.append(bv)
                    break
    except Exception:
        pass

    avg_pe = round(float(np.mean(pe_vals)), 2) if pe_vals else None
    avg_pb = round(float(np.mean(pb_vals)), 2) if pb_vals else None
    n_cnt = max(len(pe_vals), len(pb_vals))
    src_lbl = f"{matched_market} {n_cnt}日均" if matched_market and n_cnt > 0 else "備援推算"

    return {
        "avg_pe_60d": avg_pe,
        "avg_pb_60d": avg_pb,
        "pe_series_60d": pe_vals,
        "pb_series_60d": pb_vals,
        "source_label": src_lbl,
        "count_days": n_cnt,
    }


def _build_dividend_5y_table(
    div_map: dict[str, Any],
    eps_y_map: dict[str, Any],
    eps_y_list: list[Any],
    div_years: list[str] | None = None,
) -> dict[str, Any]:
    candidate_years: list[str] = []
    for y in (div_years or []) + _get_dividend_search_years(count=8):
        if y not in candidate_years:
            candidate_years.append(y)

    cols_5y = (candidate_years[:5] + ["—"] * 5)[:5]
    curr_yr_str = str(datetime.today().year)

    div_vals_5y, eps_vals_5y, payout_nums, payout_cells = [], [], [], []
    for idx_y, yr in enumerate(cols_5y):
        if yr == "—":
            div_vals_5y.append("—")
            eps_vals_5y.append("—")
            payout_cells.append("—")
            continue

        d_val = _parse_pos_float((div_map or {}).get(yr))
        e_val = _parse_pos_float((eps_y_map or {}).get(yr))
        if e_val is None and idx_y < len(eps_y_list or []):
            e_val = _parse_pos_float(eps_y_list[idx_y])

        div_vals_5y.append(f"{d_val:.2f}" if d_val is not None else ("未公布" if yr == curr_yr_str else "—"))
        eps_vals_5y.append(f"{e_val:.2f}" if e_val is not None else "—")

        if d_val is not None and e_val is not None and e_val > 0:
            p_pct = round((d_val / e_val) * 100.0, 2)
            payout_nums.append(p_pct)
            payout_cells.append(f"{p_pct:.2f}%")
        else:
            payout_cells.append("—")

    return {
        "cols_5y": cols_5y,
        "div_vals_5y": div_vals_5y,
        "eps_vals_5y": eps_vals_5y,
        "payout_cells": payout_cells,
        "avg_payout_5y": f"{(sum(payout_nums) / len(payout_nums)):.2f}%" if payout_nums else "—",
        "has_curr_yr_div": _parse_pos_float((div_map or {}).get(curr_yr_str)) is not None,
        "curr_yr_str": curr_yr_str,
    }


def evaluate_stock_valuation_method(
    mode: str = "rolling",
    metric_num: float | None = None,
    avg_mult_60d: float | None = None,
    latest_close_val: float | None = None,
    fixed_low: float | None = None,
    fixed_high: float | None = None,
) -> dict[str, Any]:
    empty_b = {
        "mode": mode, "disp": "—", "mult_cells": ["—"] * 5, "pr_cells": ["—"] * 5,
        "tier_info": {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}, "gap_str": "—",
    }
    if not (metric_num and metric_num > 0 and avg_mult_60d and avg_mult_60d > 0):
        return empty_b

    mult_list = [avg_mult_60d * m for m in ROLLING_MULTS]
    pr_list = [int(round(metric_num * p)) for p in mult_list]
    t_info = classify_valuation_tier(
        latest_close_val,
        {"special": float(pr_list[0]), "cheap": float(pr_list[1]), "fair": float(pr_list[2]),
         "expensive": float(pr_list[3]), "crazy": float(pr_list[4])},
    )
    gap_val = t_info.get("gap_to_cheap_pct")
    return {
        "mode": mode, "disp": f"{metric_num:.2f}",
        "mult_cells": [f"{p:.2f}" for p in mult_list],
        "pr_cells": [f"{pr}" for pr in pr_list], "tier_info": t_info,
        "gap_str": f"{gap_val:+.2f}%" if gap_val is not None else "—",
    }


def _build_single_card_article_html(
    table_key: str,
    title_html: str,
    stock_id: str,
    stock_name: str,
    close_disp: str,
    base_date_str: str,
    quarter_tag: str,
    eps_label: str,
    eps_disp: str,
    yield_disp: str,
    pe_cells: list[str],
    pr_cells: list[str],
    tier_info: dict[str, Any],
    gap_str: str,
    title_color: str = "#1d6fd8",
) -> str:
    return f"""
    <article class="valuation-card" data-table-key="{table_key}">
      <div class="card-header">
        <h2 class="card-title" style="color:{title_color};">{title_html}</h2>
        <span class="status-badge" style="background:{tier_info.get('color', '#b47b00')};">{tier_info.get('tier', '資料不足')} | 距便宜 {gap_str}</span>
      </div>
      <table class="val-table">
        <tbody>
          <tr class="row-header-blue">
            <td>股票</td><td class="txt-blue">[{stock_id}] {stock_name}</td>
            <td>收盤價</td><td class="txt-blue">{close_disp}</td><td>日期 {base_date_str}</td>
          </tr>
          <tr>
            <td class="hl-yellow">{quarter_tag}</td><td>{eps_label}</td>
            <td class="hl-yellow">{eps_disp}</td><td>殖利率</td><td class="txt-blue">{yield_disp}</td>
          </tr>
          <tr class="row-peach"><td>0.618*</td><td>0.8*</td><td>近60日</td><td>1.2*</td><td>1.382*</td></tr>
          <tr class="row-peach"><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td></tr>
          <tr><td>{pe_cells[0]}</td><td>{pe_cells[1]}</td><td class="hl-yellow">{pe_cells[2]}</td><td>{pe_cells[3]}</td><td>{pe_cells[4]}</td></tr>
          <tr class="row-peach"><td>特價</td><td>便宜</td><td>合理</td><td>昂貴</td><td>瘋狂</td></tr>
          <tr><td>{pr_cells[0]}</td><td>{pr_cells[1]}</td><td>{pr_cells[2]}</td><td>{pr_cells[3]}</td><td>{pr_cells[4]}</td></tr>
        </tbody>
      </table>
    </article>
    """


def render_fundamental_tab_stock(
    stock_id: str,
    stock_name: str,
    tab4_fund: dict[str, Any] | None,
    fb_eps4q: float | str | None,
    fb_q_labels: list[str] | None,
    fb_q_vals: list[Any] | None,
    hist_60: list[dict[str, Any]] | None,
    *,
    summary_csv_path: str | os.PathLike | None = None,
    is_mobile: bool | None = None,
    debug_2330: bool = False,
) -> None:
    tab4_fund = tab4_fund or {}
    if is_mobile is None:
        is_mobile = bool(st.session_state.get("is_mobile_ui", False))

    _cid_norm = str(stock_id or "").strip().replace(".0", "")
    _csv_8q = _load_summary_8q_map_cached(
        str(summary_csv_path) if summary_csv_path else None
    ).get(_cid_norm) or {}

    eps_4q_num = (
        _parse_pos_float(fb_eps4q)
        if fb_eps4q is not None
        else _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
    )
    if eps_4q_num is None and fb_q_vals:
        valid_q = [v for v in (_parse_pos_float(v) for v in fb_q_vals) if v is not None]
        if len(valid_q) >= 4:
            eps_4q_num = round(sum(valid_q[:4]), 2)

    latest_close_val = None
    if hist_60:
        for item_h in reversed(hist_60):
            c_tmp = _parse_pos_float(item_h.get("close"))
            if c_tmp is not None and c_tmp > 0:
                latest_close_val = float(c_tmp)
                break
    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "—"

    raw_date_str = (
        str(hist_60[-1].get("date", datetime.today().strftime("%Y/%m/%d"))).split(" ")[0]
        if hist_60 else datetime.today().strftime("%Y/%m/%d")
    )
    m_dt = re.search(r"(\d{1,2})/(\d{1,2})$", raw_date_str.replace("-", "/"))
    base_date_str = f"{int(m_dt.group(1)):02d}/{int(m_dt.group(2)):02d}" if m_dt else raw_date_str

    ex_60d = _fetch_exchange_60d_pe_pb_cached(stock_id, days_target=60)
    csv_pe_60d = _csv_8q.get("avg_pe_60d")
    csv_pb_60d = _csv_8q.get("avg_pb_60d")
    csv_pepb_date = _csv_8q.get("pepb_date") or ""

    avg_pe_60d = csv_pe_60d if csv_pe_60d is not None else ex_60d.get("avg_pe_60d")
    avg_pb_60d = csv_pb_60d if csv_pb_60d is not None else ex_60d.get("avg_pb_60d")
    yield_disp = _format_yield_display(_csv_8q.get("yield_str") or tab4_fund.get("yield_str") or "—")

    _p8 = _csv_8q.get("periods_8") or []
    _eq8 = (list((_csv_8q.get("equity_8") or [])[:8]) + [None] * 8)[:8]
    _ni8 = (list((_csv_8q.get("ni_8") or [])[:8]) + [None] * 8)[:8]

    if debug_2330:
        st.caption(
            f"DEBUG [{_cid_norm}] eq_cols={_csv_8q.get('eq_cols_used')} | eq8[:2]={_eq8[:2]} | ni8[:2]={_ni8[:2]}"
        )

    div_5y_pack = _build_dividend_5y_table(
        _csv_8q.get("div_map") or tab4_fund.get("div_map") or {},
        _csv_8q.get("eps_y_map") or tab4_fund.get("eps_y_map") or {},
        _csv_8q.get("eps_y_list") or tab4_fund.get("eps_y_list") or [],
        div_years=_csv_8q.get("div_years") or tab4_fund.get("div_years") or [],
    )
    yr_cols = div_5y_pack["cols_5y"]
    _epsy = _csv_8q.get("eps_y_list") or tab4_fund.get("eps_y_list") or []

    e0 = _clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else None
    e1 = _clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else None
    if e0 is not None and e1 is not None and e1 != 0:
        capped_growth = cap_growth_rate_30(((e0 - e1) / abs(e1)) * 100.0, cap=30.0)
        eps_growth_disp = f"{capped_growth:.2f}%"
    else:
        capped_growth = 0.0
        eps_growth_disp = "—"

    eps_4q_curr = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else e0
    est_future_eps_num = round(eps_4q_curr * (1.0 + capped_growth / 100.0), 2) if (eps_4q_curr and eps_4q_curr > 0) else None

    left_band = evaluate_stock_valuation_method("rolling", eps_4q_num, avg_pe_60d, latest_close_val)
    right_band = evaluate_stock_valuation_method("rolling", est_future_eps_num, avg_pe_60d, latest_close_val)

    q8_dyn = _build_dynamic_quarters_8(_p8, fb_q_labels or [])
    quarter_tag = q8_dyn[0] if q8_dyn else "近4季"

    left_card_html = _build_single_card_article_html(
        "known", '近4季EPS*<span class="pink">滾動式</span>本益比（已知）',
        stock_id, stock_name, close_disp, base_date_str, quarter_tag,
        "近4季EPS", left_band["disp"], yield_disp, left_band["mult_cells"],
        left_band["pr_cells"], left_band["tier_info"], left_band["gap_str"], "#0e7490",
    )
    right_card_html = _build_single_card_article_html(
        "forecast", '股東權益ROE<span class="pink">滾動式</span>預估EPS（下季）',
        stock_id, stock_name, close_disp, base_date_str, quarter_tag,
        "預估未來EPS", right_band["disp"], yield_disp, right_band["mult_cells"],
        right_band["pr_cells"], right_band["tier_info"], right_band["gap_str"], "#1d6fd8",
    )

    components.html(
        f"<!DOCTYPE html><html><head><meta charset='utf-8'/>"
        f"<style>.valuation-wrapper{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;}}"
        f".valuation-card{{background:#fff;border:1px solid #cbd5e1;border-radius:6px;padding:8px 10px;}}"
        f".val-table{{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px;text-align:center;}}"
        f".val-table td{{border:1px solid #d9e1ec;padding:4px 2px;}}"
        f".row-header-blue td{{background:#eef3fb;font-weight:600;}}.row-peach td{{background:#fcece2;}}"
        f".hl-yellow{{background:#ffff00;font-weight:700;}}.txt-blue{{color:#1d6fd8;font-weight:700;}}</style></head>"
        f"<body><section class='valuation-wrapper'>{left_card_html}{right_card_html}</section></body></html>",
        height=310,
        scrolling=True,
    )

    def _fmt_q_int(v: float | None) -> str:
        return f"{int(round(v)):,}" if v is not None else "—"

    q_top, q_bot = q8_dyn[:4], q8_dyn[4:8]
    eq_top = [_fmt_q_int(x) for x in _eq8[:4]]
    eq_bot = [_fmt_q_int(x) for x in _eq8[4:8]]
    ni_top = [_fmt_q_int(x) for x in _ni8[:4]]
    ni_bot = [_fmt_q_int(x) for x in _ni8[4:8]]

    roe_rows_calc: list[tuple[str, str, str, str, float | None]] = []
    for idx_r in range(5):
        if idx_r + 3 < 8:
            q_lbl = q8_dyn[idx_r] if idx_r < len(q8_dyn) else f"近第{idx_r+1}季"
            ni_win = _ni8[idx_r : idx_r + 4]
            eq_win = _eq8[idx_r : idx_r + 4]
            if all(v is not None for v in ni_win) and all(v is not None for v in eq_win):
                s_ni4 = sum(ni_win)  # type: ignore[arg-type]
                avg_eq4 = sum(eq_win) / 4.0  # type: ignore[arg-type]
                if avg_eq4 != 0:
                    r_pct = round((s_ni4 / avg_eq4) * 100.0, 2)
                    roe_rows_calc.append((q_lbl, f"{int(round(s_ni4)):,}", f"{int(round(avg_eq4)):,}", f"{r_pct:.2f}", r_pct))
                else:
                    roe_rows_calc.append((q_lbl, f"{int(round(s_ni4)):,}", "0", "—", None))
            else:
                roe_rows_calc.append((q_lbl, "—", "—", "—", None))

    roe_trs_html = "".join(
        f"<tr><td>{rq}</td><td>{s_ni}</td><td>{a_eq}</td><td style='color:#dc2626;font-weight:900;'>{r_txt}</td></tr>"
        for rq, s_ni, a_eq, r_txt, _ in roe_rows_calc
    )
    eps_5y_eval = _eval_5y_diluted_eps_gt_1(yr_cols, div_5y_pack["eps_vals_5y"], threshold=1.0)
    eps_5y_td_html = "".join(
        f"<td style='background:{'#dcfce7' if p else '#fee2e2'};color:{'#15803d' if p else '#dc2626'};font-weight:900;'>{v}</td>"
        for v, p in zip(div_5y_pack["eps_vals_5y"], eps_5y_eval["passed_flags"])
    )
    est_future_eps_disp = f"{est_future_eps_num:.2f}" if est_future_eps_num is not None else "—"
    top_roe = roe_rows_calc[0][4] if roe_rows_calc else None
    if top_roe is not None and top_roe >= 15.0 and capped_growth > 0 and eps_5y_eval["all_pass"]:
        eval_text, eval_bg, eval_fg = "符合標準", "#dcfce7", "#15803d"
    elif top_roe is None or eps_5y_eval["has_missing"]:
        eval_text, eval_bg, eval_fg = "待確認", "#fef3c7", "#b45309"
    else:
        eval_text, eval_bg, eval_fg = "未達標準", "#ffffff", "#dc2626"

    fig1_roe_html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
    <style>table{width:100%;border-collapse:collapse;table-layout:fixed;text-align:center;font-size:12px;}
    td{border:1px solid #93c5fd;padding:3px 2px;}.hdr{background:#f8fafc;font-weight:900;}
    .qhdr{background:#f1f5f9;font-weight:800;}.grid2{display:grid;grid-template-columns:42% 58%;}</style></head><body>
    <table>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_top[0]}</td><td class="qhdr">{q_top[1]}</td><td class="qhdr">{q_top[2]}</td><td class="qhdr">{q_top[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td>{eq_top[0]}</td><td>{eq_top[1]}</td><td>{eq_top[2]}</td><td>{eq_top[3]}</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_bot[0]}</td><td class="q_bot[1]}</td><td class="q_bot[2]}</td><td class="q_bot[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td>{eq_bot[0]}</td><td>{eq_bot[1]}</td><td>{eq_bot[2]}</td><td>{eq_bot[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td>{ni_top[0]}</td><td>{ni_top[1]}</td><td>{ni_top[2]}</td><td>{ni_top[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td>{ni_bot[0]}</td><td>{ni_bot[1]}</td><td>{ni_bot[2]}</td><td>{ni_bot[3]}</td></tr>
    </table>
    <div class="grid2">
      <table><tr><td class="hdr">季度</td><td class="qhdr">近四季淨利</td><td class="qhdr">近四季均權益</td><td class="hdr">近四季ROE</td></tr>{roe_trs_html}</table>
      <table>
        <tr><td class="hdr">年度</td><td class="qhdr">{yr_cols[0]}</td><td class="qhdr">{yr_cols[1]}</td><td class="qhdr">{yr_cols[2]}</td><td class="qhdr">{yr_cols[3]}</td><td class="qhdr">{yr_cols[4]}</td></tr>
        <tr><td class="hdr">EPS</td>{eps_5y_td_html}</tr>
        <tr><td class="hdr">評價</td><td colspan="5" style="background:{eval_bg};color:{eval_fg};font-weight:900;">{eval_text}｜預估EPS:{est_future_eps_disp}｜PB:{avg_pb_60d if avg_pb_60d is not None else '—'}</td></tr>
      </table>
    </div></body></html>"""
    components.html(fig1_roe_html, height=420, scrolling=True)
