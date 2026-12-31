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


@st.cache_data(ttl=600)
def _load_summary_8q_map_cached(csv_path: str | None = None) -> dict[str, dict[str, Any]]:
    """從 基本面與估價總表.csv 讀取 8 季財報（新到舊）與近60日 PE/PB、殖利率、截止日。"""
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
    code_col = "代碼" if "代碼" in cols else next(
        (c for c in cols if any(k in str(c) for k in ("代號", "股票", "stock_id", "code"))),
        cols[0],
    )

    def _find_col(candidates: list[str]) -> str | None:
        for cand in candidates:
            if cand in cols:
                return cand
        for c in cols:
            cs = str(c).replace("\n", "").replace(" ", "").strip()
            if any(cand.replace(" ", "") in cs for cand in candidates):
                return c
        return None

    pe60_col = _find_col(["近60日平均本益比", "60日平均本益比"])
    pb60_col = _find_col(["近60日平均淨值比", "60日平均淨值比"])
    yield_col = _find_col(["最新殖利率", "殖利率"])
    pepb_date_col = _find_col(["PEPB截止日", "截止日"])
    market_col = _find_col(["市場別"])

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

    # Positional fallback for exports where 股東權益 / 單季淨利 headers are followed by unprefixed quarter columns
    if not eq_cols or not ni_cols:
        for idx_c, c in enumerate(cols):
            cs = str(c).strip()
            if not eq_cols and cs in ("股東權益", "母公司股東權益合計"):
                eq_cols = cols[idx_c + 1 : idx_c + 9]
            elif not ni_cols and cs in ("單季淨利", "歸屬母公司淨利", "歸屬母公司淨利（損）"):
                ni_cols = cols[idx_c + 1 : idx_c + 9]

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
    for c in cols:
        cs = str(c).strip()
        m_yr = re.search(r"(20\d{2})", cs)
        if not m_yr:
            continue
        yr = m_yr.group(1)
        if "EPS" in cs.upper() and "季" not in cs and "Q" not in cs.upper():
            eps_y_cols.append((yr, c))
        elif "股利" in cs or "股息" in cs:
            div_y_cols.append((yr, c))

    out: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        cid = str(row.get(code_col, "") or "").strip().replace(".0", "")
        if not cid:
            continue

        eq_raw = [_clean_num_fubon(row.get(c)) for c in eq_cols[:8]] + [None] * 8
        ni_raw = [_clean_num_fubon(row.get(c)) for c in ni_cols[:8]] + [None] * 8
        eq_vals = [eq_raw[i] for i in order_idx[:8]] + [None] * 8
        ni_vals = [ni_raw[i] for i in order_idx[:8]] + [None] * 8

        for idx_q, q_lbl in enumerate(periods_8[:8]):
            if eq_vals[idx_q] is None and q_lbl in row:
                eq_vals[idx_q] = _clean_num_fubon(row.get(q_lbl))
            if ni_vals[idx_q] is None and q_lbl in row:
                ni_vals[idx_q] = _clean_num_fubon(row.get(q_lbl))

        eps_y_map, eps_y_list = {}, []
        for yr, col_name in sorted(eps_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row.get(col_name))
            if v is not None and yr not in eps_y_map:
                eps_y_map[yr] = v
                eps_y_list.append(v)

        div_map, div_years = {}, []
        for yr, col_name in sorted(div_y_cols, key=lambda x: x[0], reverse=True):
            v = _parse_pos_float(row.get(col_name))
            if v is not None and yr not in div_map:
                div_map[yr] = v
                div_years.append(yr)

        pe_60d = _parse_pos_float(row.get(pe60_col)) if pe60_col else None
        pb_60d = _parse_pos_float(row.get(pb60_col)) if pb60_col else None
        yld_raw = "" if _is_missing(row.get(yield_col)) else str(row.get(yield_col)).strip() if yield_col else ""
        pepb_date = "" if _is_missing(row.get(pepb_date_col)) else str(row.get(pepb_date_col)).strip() if pepb_date_col else ""
        market_lbl = "" if _is_missing(row.get(market_col)) else str(row.get(market_col)).strip() if market_col else ""

        has_any = (
            any(v is not None for v in eq_vals[:8])
            or any(v is not None for v in ni_vals[:8])
            or pe_60d is not None
            or pb_60d is not None
            or bool(yld_raw)
        )
        if has_any:
            out[cid] = {
                "periods_8": periods_8,
                "equity_8": eq_vals[:8],
                "ni_8": ni_vals[:8],
                "eq_cols_used": eq_cols[:8],
                "ni_cols_used": ni_cols[:8],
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

    today = datetime.today()
    if matched_market in ("TWSE", None):
        temp_pe, temp_pb = [], []
        for offset in range(0, 130):
            if len(temp_pe) >= days_target and len(temp_pb) >= days_target:
                break
            dt = today - timedelta(days=offset)
            if dt.weekday() >= 5:
                continue
            ymd = dt.strftime("%Y%m%d")
            try:
                resp = requests.get(
                    f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={ymd}&selectType=ALL&response=json",
                    headers=headers, verify=False, timeout=6,
                )
                if resp.status_code != 200:
                    continue
                js = resp.json()
                if js.get("stat") != "OK":
                    continue
                fields = js.get("fields", [])
                code_idx = fields.index("證券代號") if "證券代號" in fields else 0
                pe_idx = fields.index("本益比") if "本益比" in fields else -1
                pb_idx = fields.index("股價淨值比") if "股價淨值比" in fields else -1
                for row in js.get("data", []):
                    if str(row[code_idx]).strip() == cid:
                        matched_market = "TWSE"
                        if pe_idx >= 0 and len(temp_pe) < days_target:
                            pv = _parse_pos_float(row[pe_idx])
                            if pv and pv > 0:
                                temp_pe.append(pv)
                        if pb_idx >= 0 and len(temp_pb) < days_target:
                            bv = _parse_pos_float(row[pb_idx])
                            if bv and bv > 0:
                                temp_pb.append(bv)
                        break
            except Exception:
                continue
        if temp_pe:
            pe_vals = list(reversed(temp_pe[:days_target]))
        if temp_pb:
            pb_vals = list(reversed(temp_pb[:days_target]))

    if not pe_vals and not pb_vals:
        temp_pe_otc, temp_pb_otc = [], []
        for offset in range(0, 130):
            if len(temp_pe_otc) >= days_target and len(temp_pb_otc) >= days_target:
                break
            dt = today - timedelta(days=offset)
            if dt.weekday() >= 5:
                continue
            roc_ymd = f"{dt.year - 1911}/{dt.month:02d}/{dt.day:02d}"
            try:
                resp = requests.get(
                    f"https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php?l=zh-tw&d={roc_ymd}&s=0,asc,0",
                    headers=headers, verify=False, timeout=6,
                )
                if resp.status_code != 200:
                    continue
                for row in (resp.json().get("aaData") or []):
                    if str(row[0]).strip() == cid:
                        matched_market = "TPEX"
                        if len(row) > 2 and len(temp_pe_otc) < days_target:
                            pv = _parse_pos_float(row[2])
                            if pv and pv > 0:
                                temp_pe_otc.append(pv)
                        if len(row) > 5 and len(temp_pb_otc) < days_target:
                            bv = _parse_pos_float(row[5])
                            if bv and bv > 0:
                                temp_pb_otc.append(bv)
                        break
            except Exception:
                continue
        if temp_pe_otc:
            pe_vals = list(reversed(temp_pe_otc[:days_target]))
        if temp_pb_otc:
            pb_vals = list(reversed(temp_pb_otc[:days_target]))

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
    if mode == "histock_fixed":
        lo, hi = _parse_pos_float(fixed_low), _parse_pos_float(fixed_high)
        if lo is None or hi is None or hi <= lo:
            return empty_b
        span = hi - lo
        pr_list = [int(round(lo + span * r)) for r in FIXED_BAND_RATIOS]
        mult_list = [(pr / metric_num) if (metric_num and metric_num > 0) else 0.0 for pr in pr_list]
        t_info = classify_valuation_tier(
            latest_close_val,
            {"special": float(pr_list[0]), "cheap": float(pr_list[1]), "fair": float(pr_list[2]),
             "expensive": float(pr_list[3]), "crazy": float(pr_list[4])},
        )
        gap_val = t_info.get("gap_to_cheap_pct")
        return {
            "mode": mode, "disp": f"{metric_num:.2f}" if (metric_num and metric_num > 0) else "固定5檔",
            "mult_cells": [f"{m:.2f}" if m > 0 else "—" for m in mult_list],
            "pr_cells": [f"{pr}" for pr in pr_list], "tier_info": t_info,
            "gap_str": f"{gap_val:+.2f}%" if gap_val is not None else "—",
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
    if avg_pe_60d is None and hist_60 and eps_4q_num and eps_4q_num > 0:
        closes_60 = [
            float(x["close"]) for x in hist_60
            if _parse_pos_float(x.get("close")) is not None and float(x["close"]) > 0
        ]
        if closes_60:
            avg_pe_60d = round((sum(closes_60) / len(closes_60)) / eps_4q_num, 2)
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(str(tab4_fund.get("pe_str", "")).replace("倍", ""))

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

    src_parts = []
    if _csv_8q:
        src_parts.append(f"雲端總表({_csv_8q.get('source_csv', '基本面與估價總表.csv')})")
        if csv_pepb_date:
            src_parts.append(f"PEPB截止日:{csv_pepb_date}")
    else:
        src_parts.append("8季財報:未找到基本面與估價總表.csv")
    src_parts.append(f"交易所60日均:{ex_60d.get('source_label', '備援推算')}")
    src_lbl_val = "｜".join(src_parts)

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

    mobile_default_css = (
        ".valuation-card:not([data-table-key=\x27known\x27]) { display: none; }"
        if is_mobile else ""
    )

    dual_cards_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  :root {{
    --bg-page: #f4f6f9; --bg-card: #ffffff; --border-soft: #cbd5e1; --border-grid: #d9e1ec;
    --text-main: #1e293b; --accent-blue: #1d6fd8; --accent-pink: #d91b8d;
    --highlight-yellow: #ffff00; --row-tint-blue: #eef3fb; --row-tint-peach: #fcece2;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 6px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif; background: var(--bg-page); color: var(--text-main); }}
  .valuation-wrapper {{ max-width: 1360px; margin: 0 auto; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; border-bottom: 3px solid #1b36ff; padding-bottom: 6px; }}
  .valuation-card {{ background: var(--bg-card); border: 1px solid var(--border-soft); border-radius: 6px; padding: 8px 10px; min-width: 0; }}
  .card-header {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 6px; flex-wrap: wrap; }}
  .card-title {{ margin: 0; font-size: 16px; font-weight: 700; line-height: 1.25; }}
  .card-title .pink {{ color: var(--accent-pink); }}
  .status-badge {{ color: #ffffff; font-size: 11.5px; font-weight: 700; padding: 2px 8px; border-radius: 3px; white-space: nowrap; }}
  .val-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 13.5px; text-align: center; }}
  .val-table td {{ border: 1px solid var(--border-grid); padding: 4px 2px; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .row-header-blue td {{ background: var(--row-tint-blue); font-weight: 600; }}
  .row-peach td {{ background: var(--row-tint-peach); }}
  .hl-yellow {{ background: var(--highlight-yellow) !important; font-weight: 700; color: #000000; }}
  .txt-blue {{ color: var(--accent-blue); font-weight: 700; }}
  .mobile-tab-bar {{ display: none; }}
  {mobile_default_css}
  @media (max-width: 768px) {{
    body {{ padding: 4px; }}
    .mobile-tab-bar {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; margin-bottom: 6px; }}
    .mobile-tab-btn {{ border: 1px solid #94a3b8; background: #ffffff; color: #1e293b; padding: 5px 3px; border-radius: 5px; font-size: 11px; font-weight: 700; cursor: pointer; }}
    .mobile-tab-btn.active {{ background: var(--accent-blue); border-color: var(--accent-blue); color: #ffffff; }}
    .valuation-wrapper {{ grid-template-columns: 1fr; gap: 6px; }}
    .valuation-card.mobile-hidden {{ display: none; }}
    .val-table {{ font-size: 10.5px; }}
  }}
</style>
</head>
<body>
  <div class="mobile-tab-bar" id="mobileTabBar">
    <button type="button" class="mobile-tab-btn {'active' if not is_mobile else ''}" data-target="all">雙表縮小顯示</button>
    <button type="button" class="mobile-tab-btn {'active' if is_mobile else ''}" data-target="known">已知本益比</button>
    <button type="button" class="mobile-tab-btn" data-target="forecast">預估EPS本益比</button>
  </div>
  <section class="valuation-wrapper" id="valuationWrapper">
    {left_card_html}
    {right_card_html}
  </section>
  <script>
    (function () {{
      const tabButtons = document.querySelectorAll('.mobile-tab-btn');
      const cards = document.querySelectorAll('.valuation-card');
      tabButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          const target = btn.getAttribute('data-target');
          tabButtons.forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          cards.forEach((card) => {{
            const key = card.getAttribute('data-table-key');
            card.style.display = '';
            card.classList.toggle('mobile-hidden', !(target === 'all' || key === target));
          }});
        }});
      }});
    }})();
  </script>
</body>
</html>
"""
    components.html(dual_cards_html, height=455, scrolling=True)

    pb_info_txt = f"｜60日均淨值比(PB): {avg_pb_60d:.2f}" if avg_pb_60d is not None else "｜60日均淨值比(PB): —"
    curr_yr_lbl = div_5y_pack["curr_yr_str"]
    div_curr_yr_note = f"{curr_yr_lbl}股利已公布" if div_5y_pack["has_curr_yr_div"] else f"{curr_yr_lbl}股利尚未公布（缺值不補假資料）"

    st.markdown(
        f'<div style="background:#0f172a; border:1px solid #334155; border-radius:6px;'
        f' padding:6px 10px; margin-bottom:8px; color:#e2e8f0; font-size:12px; line-height:1.4;">'
        f'🔗 來源：{src_lbl_val}{pb_info_txt}｜{div_curr_yr_note}'
        f"</div>",
        unsafe_allow_html=True,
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
        f"<tr>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#f8fafc; font-weight:900;'>{rq}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{s_ni}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{a_eq}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff; color:#dc2626; font-weight:900;'>{r_txt}</td>"
        f"</tr>"
        for rq, s_ni, a_eq, r_txt, _ in roe_rows_calc
    )

    div_vals_5y = div_5y_pack["div_vals_5y"]
    eps_vals_5y = div_5y_pack["eps_vals_5y"]
    payout_cells = div_5y_pack["payout_cells"]
    avg_payout_5y = div_5y_pack["avg_payout_5y"]

    eps_5y_eval = _eval_5y_diluted_eps_gt_1(yr_cols, eps_vals_5y, threshold=1.0)
    eps_5y_banner_html = (
        f'<div style="display:flex; align-items:center; justify-content:space-between; gap:8px;'
        f' flex-wrap:wrap; padding:5px 8px; background:{eps_5y_eval["badge_bg"]};'
        f' border-top:2px solid {eps_5y_eval["border_color"]}; border-bottom:1px solid #93c5fd;'
        f' font-size:12px; font-weight:800; color:{eps_5y_eval["badge_fg"]};">'
        f'<span>📌 稀釋 EPS 檢核門檻：連續 5 年皆 &gt; 1.00</span>'
        f'<span>{eps_5y_eval["status_text"]}</span>'
        f'</div>'
    )
    eps_5y_td_html = "".join(
        f"<td style='background:{'#dcfce7' if passed else '#fee2e2'}; color:{'#15803d' if passed else '#dc2626'}; font-weight:900;'>{val}</td>"
        for val, passed in zip(eps_vals_5y, eps_5y_eval["passed_flags"])
    )

    est_future_eps_disp = f"{est_future_eps_num:.2f}" if est_future_eps_num is not None else "—"
    top_roe = roe_rows_calc[0][4] if roe_rows_calc else None
    if top_roe is not None and (top_roe >= 15.0) and (capped_growth > 0) and eps_5y_eval["all_pass"]:
        eval_text, eval_bg, eval_fg = "符合標準", "#dcfce7", "#15803d"
    elif top_roe is None or eps_5y_eval["has_missing"]:
        eval_text, eval_bg, eval_fg = "待確認", "#fef3c7", "#b45309"
    else:
        eval_text, eval_bg, eval_fg = "未達標準", "#ffffff", "#dc2626"

    fig1_roe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #ffffff; font-family: 'Microsoft JhengHei', Arial, sans-serif; color: #111827; padding: 4px; }}
  .wrap {{ border: 2px solid #60a5fa; background: #ffffff; border-radius: 4px; overflow: hidden; }}
  table {{ width: 100%; border-collapse: collapse; table-layout: fixed; text-align: center; font-size: 12px; }}
  td {{ border: 1px solid #93c5fd; padding: 3px 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .b-left {{ background: #e0f2fe; font-weight: 900; }}
  .b-right {{ background: #f0f9ff; color: #1d4ed8; font-weight: 900; text-decoration: underline; }}
  .hdr {{ background: #f8fafc; font-weight: 900; }}
  .qhdr {{ background: #f1f5f9; color: #334155; font-weight: 800; }}
  .bval {{ background: #ffffff; color: #0284c7; font-weight: 800; }}
  .roe-title {{ font-weight: 900; padding: 4px 8px; border-top: 2px solid #60a5fa; background: #eff6ff; font-size: 12px; }}
  .grid2 {{ display: grid; grid-template-columns: 42% 58%; }}
  @media (max-width: 768px) {{
    table {{ font-size: 10px; }}
    .grid2 {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
  <div class="wrap">
    <table>
      <tr><td class="b-left" style="width:24%;">母公司股東權益合計</td><td class="b-right" colspan="4">資產負債簡表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_top[0]}</td><td class="qhdr">{q_top[1]}</td><td class="qhdr">{q_top[2]}</td><td class="qhdr">{q_top[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">{eq_top[0]}</td><td class="bval">{eq_top[1]}</td><td class="bval">{eq_top[2]}</td><td class="bval">{eq_top[3]}</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_bot[0]}</td><td class="qhdr">{q_bot[1]}</td><td class="qhdr">{q_bot[2]}</td><td class="qhdr">{q_bot[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">{eq_bot[0]}</td><td class="bval">{eq_bot[1]}</td><td class="bval">{eq_bot[2]}</td><td class="bval">{eq_bot[3]}</td></tr>
      <tr><td class="b-left">歸屬母公司淨利（損）</td><td class="b-right" colspan="4">綜合損益表季表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_top[0]}</td><td class="qhdr">{q_top[1]}</td><td class="qhdr">{q_top[2]}</td><td class="qhdr">{q_top[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">{ni_top[0]}</td><td class="bval">{ni_top[1]}</td><td class="bval">{ni_top[2]}</td><td class="bval">{ni_top[3]}</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_bot[0]}</td><td class="qhdr">{q_bot[1]}</td><td class="qhdr">{q_bot[2]}</td><td class="qhdr">{q_bot[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">{ni_bot[0]}</td><td class="bval">{ni_bot[1]}</td><td class="bval">{ni_bot[2]}</td><td class="bval">{ni_bot[3]}</td></tr>
    </table>
    <div class="roe-title">【ROE試算區】（成長率上限 30%｜8季新→舊｜雲端總表 + 交易所60日均）</div>
    {eps_5y_banner_html}
    <div class="grid2">
      <table>
        <tr><td class="hdr">季度</td><td class="qhdr">近四季淨利</td><td class="qhdr">近四季均權益</td><td class="b-right">近四季ROE</td></tr>
        {roe_trs_html}
      </table>
      <table>
        <tr>
          <td class="hdr">年度</td>
          <td class="qhdr">{yr_cols[0]}股利</td><td class="qhdr">{yr_cols[1]}股利</td><td class="qhdr">{yr_cols[2]}股利</td><td class="qhdr">{yr_cols[3]}股利</td><td class="qhdr">{yr_cols[4]}股利</td>
        </tr>
        <tr><td class="b-right">股息</td><td>{div_vals_5y[0]}</td><td>{div_vals_5y[1]}</td><td>{div_vals_5y[2]}</td><td>{div_vals_5y[3]}</td><td>{div_vals_5y[4]}</td></tr>
        <tr><td class="b-right">EPS</td>{eps_5y_td_html}</td></tr>
        <tr><td class="hdr">分配率</td><td>{payout_cells[0]}</td><td>{payout_cells[1]}</td><td>{payout_cells[2]}</td><td>{payout_cells[3]}</td><td>{payout_cells[4]}</td></tr>
        <tr><td class="hdr">成長率</td><td>{eps_growth_disp}</td><td class="b-right">近4季EPS</td><td>{left_band["disp"]}</td><td class="hdr">5年均配</td><td>{avg_payout_5y}</td></tr>
        <tr><td style="background:#a5f3fc;font-weight:900;">預估EPS</td><td class="bval">{est_future_eps_disp}</td><td style="background:#fef3c7;font-weight:800;">成長率</td><td>{eps_growth_disp}</td><td style="background:#a5f3fc;font-weight:900;">評價</td><td style="background:{eval_bg};color:{eval_fg};font-weight:900;">{eval_text}</td></tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
    components.html(fig1_roe_html, height=650, scrolling=True)
