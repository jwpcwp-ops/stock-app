from __future__ import annotations

from datetime import datetime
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
    empty_out = {"avg_pe_60d": None, "avg_pb_60d": None, "source_label": "備援推算", "count_days": 0}
    if not cid or cid == "99991":
        return empty_out
    headers = {"User-Agent": "Mozilla/5.0"}
    pe_vals, pb_vals = [], []
    matched_market = None
    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", headers=headers, verify=False, timeout=8)
        if r.status_code == 200:
            for item in (r.json() or []):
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
    return {
        "avg_pe_60d": avg_pe,
        "avg_pb_60d": avg_pb,
        "source_label": f"{matched_market} {n_cnt}日均" if matched_market else "備援推算",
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
        "avg_payout": round(float(np.mean(payout_nums)), 2) if payout_nums else None,
    }


def evaluate_stock_valuation_method(
    mode: str = "rolling",
    metric_num: float | None = None,
    avg_mult_60d: float | None = None,
    latest_close_val: float | None = None,
) -> dict[str, Any]:
    empty_b = {
        "mode": mode,
        "disp": "—",
        "mult_cells": ["—"] * 5,
        "pr_cells": ["—"] * 5,
        "tier_info": {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None},
        "gap_str": "—",
    }
    if not (metric_num and metric_num > 0 and avg_mult_60d and avg_mult_60d > 0):
        return empty_b
    mult_list = [avg_mult_60d * m for m in ROLLING_MULTS]
    pr_list = [int(round(metric_num * p)) for p in mult_list]
    t_info = classify_valuation_tier(
        latest_close_val,
        {
            "special": float(pr_list[0]),
            "cheap": float(pr_list[1]),
            "fair": float(pr_list[2]),
            "expensive": float(pr_list[3]),
            "crazy": float(pr_list[4]),
        },
    )
    gap_val = t_info.get("gap_to_cheap_pct")
    return {
        "mode": mode,
        "disp": f"{metric_num:.2f}",
        "mult_cells": [f"{p:.2f}" for p in mult_list],
        "pr_cells": [f"{pr}" for pr in pr_list],
        "tier_info": t_info,
        "gap_str": f"{gap_val:+.2f}%" if gap_val is not None else "—",
    }



def load_csv_fundamental_row(df: pd.DataFrame, stock_id: str) -> dict[str, Any] | None:
    """從 基本面與估價總表.csv 擷取單一股票代號的正規化基本面與 8 季 ROE 試算資料。"""
    if df is None or df.empty:
        return None
    sid = str(stock_id or "").strip().replace(".0", "")
    if not sid:
        return None
    code_col = "代碼" if "代碼" in df.columns else df.columns[0]
    sub = df[df[code_col].astype(str).str.strip().str.replace(".0", "", regex=False) == sid]
    if sub.empty:
        return None
    r = sub.iloc[0]

    quarters_8 = ["2026.3Q", "2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q", "2025.2Q", "2025.1Q", "2024.4Q"]
    eq_8 = [_clean_num_fubon(r.get(q)) for q in quarters_8]
    ni_8 = [_clean_num_fubon(r.get(f"{q}.1")) for q in quarters_8]

    roe_4q: list[float] = []
    for i in range(4):
        ni_slice = [v for v in ni_8[i : i + 4] if v is not None]
        eq_slice = [v for v in eq_8[i : i + 4] if v is not None]
        if len(ni_slice) == 4 and len(eq_slice) == 4:
            eq_avg = sum(eq_slice) / 4.0
            roe_4q.append(round((sum(ni_slice) / eq_avg) * 100.0, 2) if eq_avg != 0 else 0.0)
        else:
            roe_4q.append(0.0)

    eps_actual_4q = _parse_pos_float(r.get("近4季實際EPS合計"))
    eps_est_4q = _parse_pos_float(r.get("預估近4季EPS"))
    pe_60d = _parse_pos_float(r.get("近60日平均本益比"))
    pb_60d = _parse_pos_float(r.get("近60日平均淨值比"))
    yield_pct = _parse_pos_float(r.get("最新殖利率"))
    growth_raw = _parse_pos_float(r.get("累計年增率"))
    growth_capped = cap_growth_rate_30(growth_raw, cap=30.0)

    return {
        "code": sid,
        "name": str(r.get("名稱", "") or "").strip(),
        "quarters_8": quarters_8,
        "equity_8": eq_8,
        "ni_8": ni_8,
        "roe_4q": roe_4q,
        "eps_actual_4q": eps_actual_4q,
        "eps_est_4q": eps_est_4q,
        "pe_60d": pe_60d,
        "pb_60d": pb_60d,
        "yield_pct": yield_pct,
        "growth_capped": growth_capped,
        "pepb_date": str(r.get("PEPB截止日", "") or "").strip(),
        "div_5y": [
            _parse_pos_float(r.get(c))
            for c in ["股利_Y1_2025", "股利_Y2_2024", "股利_Y3_2023", "股利_Y4_2022", "股利_Y5_2021"]
        ],
        "eps_5y": [
            _parse_pos_float(r.get(c))
            for c in ["稀釋EPS_Y1_2025", "稀釋EPS_Y2_2024", "稀釋EPS_Y3_2023", "稀釋EPS_Y4_2022", "稀釋EPS_Y5_2021"]
        ],
    }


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
    _cid_norm = str(stock_id or "").strip().replace(".0", "")
    _csv_map = _load_summary_8q_map_cached(str(summary_csv_path) if summary_csv_path else None)
    _csv_8q = _csv_map.get(_cid_norm)

    if not _csv_8q:
        st.warning(f"已停止渲染：基本面與估價總表.csv 找不到 [{_cid_norm}]，請先確認檔案路徑與代碼欄位。")
        st.stop()

    _p8 = _csv_8q.get("periods_8") or []
    _eq8 = (list((_csv_8q.get("equity_8") or [])[:8]) + [None] * 8)[:8]
    _ni8 = (list((_csv_8q.get("ni_8") or [])[:8]) + [None] * 8)[:8]
    q8_dyn = _build_dynamic_quarters_8(_p8, fb_q_labels or [])
    q_top, q_bot = q8_dyn[:4], q8_dyn[4:8]

    eq_top = [f"{int(round(x)):,}" if x is not None else "—" for x in _eq8[:4]]
    eq_bot = [f"{int(round(x)):,}" if x is not None else "—" for x in _eq8[4:8]]
    ni_top = [f"{int(round(x)):,}" if x is not None else "—" for x in _ni8[:4]]
    ni_bot = [f"{int(round(x)):,}" if x is not None else "—" for x in _ni8[4:8]]

    # 4-quarter ROE calculation (sum of quarterly net profit / average equity)
    ni_4q_vals = [x for x in _ni8[:4] if x is not None]
    eq_4q_vals = [x for x in _eq8[:4] if x is not None]
    roe_4q_str = "—"
    if len(ni_4q_vals) == 4 and len(eq_4q_vals) == 4 and np.mean(eq_4q_vals) > 0:
        roe_4q_str = f"{(sum(ni_4q_vals) / float(np.mean(eq_4q_vals))) * 100.0:.2f}%"

    # 5-year dividend & EPS check
    div_tbl = _build_dividend_5y_table(
        _csv_8q.get("div_map") or {},
        _csv_8q.get("eps_y_map") or {},
        _csv_8q.get("eps_y_list") or [],
        _csv_8q.get("div_years") or [],
    )
    eps_5y_eval = _eval_5y_diluted_eps_gt_1(div_tbl["cols_5y"], div_tbl["eps_vals_5y"], threshold=1.0)

    # Latest close & valuation tiers
    latest_close = None
    if hist_60:
        for rec in reversed(hist_60):
            c_val = _parse_pos_float((rec or {}).get("close"))
            if c_val is not None and c_val > 0:
                latest_close = c_val
                break

    eps_4q_num = _parse_pos_float(fb_eps4q)
    avg_pe_60d = _csv_8q.get("avg_pe_60d")
    if avg_pe_60d is None:
        ex_info = _fetch_exchange_60d_pe_pb_cached(_cid_norm)
        avg_pe_60d = ex_info.get("avg_pe_60d")

    pe_eval = evaluate_stock_valuation_method("rolling", eps_4q_num, avg_pe_60d, latest_close)

    fig1_roe_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'/><style>"
        "body{font-family:'微軟正黑體','新細明體',sans-serif;margin:0;padding:4px;}"
        "table{width:100%;border-collapse:collapse;table-layout:fixed;text-align:center;font-size:12px;}"
        "td{border:1px solid #93c5fd;padding:4px 2px;}"
        ".hdr{background:#f1f5f9;font-weight:900;}"
        "</style></head><body><table>"
        f"<tr><td class='hdr'>季度</td><td>{q_top[0]}</td><td>{q_top[1]}</td><td>{q_top[2]}</td><td>{q_top[3]}</td></tr>"
        f"<tr><td class='hdr'>股東權益</td><td>{eq_top[0]}</td><td>{eq_top[1]}</td><td>{eq_top[2]}</td><td>{eq_top[3]}</td></tr>"
        f"<tr><td class='hdr'>單季淨利</td><td>{ni_top[0]}</td><td>{ni_top[1]}</td><td>{ni_top[2]}</td><td>{ni_top[3]}</td></tr>"
        f"<tr><td class='hdr'>季度</td><td>{q_bot[0]}</td><td>{q_bot[1]}</td><td>{q_bot[2]}</td><td>{q_bot[3]}</td></tr>"
        f"<tr><td class='hdr'>股東權益</td><td>{eq_bot[0]}</td><td>{eq_bot[1]}</td><td>{eq_bot[2]}</td><td>{eq_bot[3]}</td></tr>"
        f"<tr><td class='hdr'>單季淨利</td><td>{ni_bot[0]}</td><td>{ni_bot[1]}</td><td>{ni_bot[2]}</td><td>{ni_bot[3]}</td></tr>"
        "</table></body></html>"
    )

    st.caption(
        f"{_cid_norm} {stock_name}｜來源：{_csv_8q.get('source_csv', '基本面與估價總表.csv')}｜"
        f"近4季ROE：{roe_4q_str}｜5年EPS>1：{eps_5y_eval['status_text']}｜"
        f"估價區間：{pe_eval['tier_info']['tier']}（便宜價距：{pe_eval['gap_str']}）"
    )
    components.html(fig1_roe_html, height=240, scrolling=True)

    if debug_2330 and _cid_norm == "2330":
        st.json({
            "periods_8": _p8,
            "eq_cols_used": _csv_8q.get("eq_cols_used"),
            "ni_cols_used": _csv_8q.get("ni_cols_used"),
            "equity_8": _eq8,
            "ni_8": _ni8,
        })
