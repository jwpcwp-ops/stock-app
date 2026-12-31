from datetime import datetime, timedelta
from io import StringIO
import re
import urllib.request

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
import glob
import os

FUND_SUMMARY_CSV_CANDIDATES = [
    "基本面與估價總表.csv",
    "data/基本面與估價總表.csv",
    "股票應用程式/資料/基本面與估價總表.csv",
    r"D:\網站資源\新財報管線\基本面與估價總表.csv",
    r"D:\2026Q1\下載網站\基本面與估價總表.csv",
]

_Q_BASE_RE = re.compile(r"^(20\d{2})\s*\.?\s*([1-4])\s*Q", re.IGNORECASE)


def _resolve_fund_summary_csv():
    for p in FUND_SUMMARY_CSV_CANDIDATES:
        if p and os.path.exists(p):
            return p
    for pat in ("**/基本面與估價總表.csv",):
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    return None


@st.cache_data(ttl=600)
def _load_summary_8q_map_cached(csv_path=None):
    """從 基本面與估價總表.csv 讀取「股東權益」與「單季淨利」各 8 季欄位，保留原欄位順序並支援 fallback。"""
    target = csv_path or _resolve_fund_summary_csv()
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

    eq_cols = []
    ni_cols = []
    mode = None
    for c in cols:
        cs = str(c).strip()
        if cs == "股東權益":
            mode = "eq"
            continue
        if cs == "單季淨利":
            mode = "ni"
            continue
        if mode == "eq" and len(eq_cols) < 8:
            eq_cols.append(c)
        elif mode == "ni" and len(ni_cols) < 8:
            ni_cols.append(c)

    # 若未找到精準標記欄，退回正則掃描
    if not eq_cols and not ni_cols:
        for c in cols:
            cs = str(c).strip()
            if "股東權益" in cs and _Q_BASE_RE.search(cs) and len(eq_cols) < 8:
                eq_cols.append(c)
            elif ("單季淨利" in cs or "歸屬母公司淨利" in cs) and _Q_BASE_RE.search(cs) and len(ni_cols) < 8:
                ni_cols.append(c)

    if len(eq_cols) < 4 and len(ni_cols) < 4:
        return {}

    def _q_lbl(col_name):
        base = str(col_name).strip()
        base = re.sub(r"\.\d+$", "", base)
        m = _Q_BASE_RE.match(base)
        if m:
            return f"{m.group(1)}.{m.group(2)}Q"
        m2 = re.search(r"(20\d{2})\s*\.?\s*([1-4])\s*Q", base, re.IGNORECASE)
        return f"{m2.group(1)}.{m2.group(2)}Q" if m2 else base

    periods_8 = [_q_lbl(c) for c in (eq_cols or ni_cols)[:8]]

    out = {}
    for _, row in df.iterrows():
        cid = str(row.get(code_col, "") or "").strip().replace(".0", "")
        if not cid:
            continue
        eq_vals = [_clean_num_fubon(row.get(c)) for c in eq_cols[:8]]
        ni_vals = [_clean_num_fubon(row.get(c)) for c in ni_cols[:8]]
        while len(eq_vals) < 8:
            eq_vals.append(0.0)
        while len(ni_vals) < 8:
            ni_vals.append(0.0)
        if any(v != 0.0 for v in eq_vals) or any(v != 0.0 for v in ni_vals):
            out[cid] = {
                "periods_8": periods_8,
                "equity_8": eq_vals[:8],
                "ni_8": ni_vals[:8],
                "source_csv": os.path.basename(target),
            }
    return out


ROLLING_MULTS = [0.618, 0.800, 1.000, 1.200, 1.382]
FIXED_BAND_RATIOS = [0.0, 0.25, 0.50, 0.75, 1.0]
DIVIDEND_SEARCH_YEARS = ["2026", "2025", "2024", "2023", "2022", "2021", "2020"]


def _norm_q_str(q_txt):
    s = str(q_txt or "").replace("\u3000", "").strip().upper()
    return s.replace(" ", "") if "Q" in s else ""


def _prev_q_str(q_lbl):
    m = re.match(r"^(\d{4})\.?([1-4])Q$", q_lbl)
    if not m:
        return ""
    yr = int(m.group(1))
    qn = int(m.group(2))
    if qn > 1:
        return f"{yr}.{qn - 1}Q"
    return f"{yr - 1}.4Q"


def _build_dynamic_quarters_8(p8_list, zcq_p_list):
    q8 = []
    for item in (p8_list or []):
        lbl = _norm_q_str(item)
        if lbl and lbl not in q8:
            q8.append(lbl)
        if len(q8) == 8:
            return q8

    for item in reversed(zcq_p_list or []):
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


def _parse_pos_float(val):
    if val is None:
        return None
    s = str(val).replace(",", "").strip()
    if not s or s in ("-", "--", "N/A", "nan", "None"):
        return None
    try:
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _clean_num_fubon(text):
    if not text:
        return 0.0
    s = str(text).strip()
    if s in ["--", "", "N/A", "nan", "None"]:
        return 0.0
    t = s.replace(",", "").replace("−", "-").replace("－", "-").strip()
    try:
        if "(" in t and ")" in t:
            return -float(t.replace("(", "").replace(")", ""))
        return float(t)
    except Exception:
        return 0.0


def _parse_zcq_number(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("%", "").strip()
    if not s or s in ("-", "--", "N/A", "nan", "None", ""):
        return None
    try:
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _rows_to_quarter_map(rows_cells):
    quarter_cols = []
    data_rows = {}
    for r_cells in rows_cells:
        cleaned = [
            str(c).replace("\u3000", "").strip()
            for c in r_cells
            if str(c).strip() != ""
        ]
        if len(cleaned) < 2:
            continue
        label = cleaned[0]
        vals = cleaned[1:]
        if label == "期別" and not quarter_cols:
            quarter_cols = vals
        elif label and label not in data_rows:
            data_rows[label] = vals
    if quarter_cols:
        data_rows["__PERIODS__"] = quarter_cols
    return data_rows


def cap_growth_rate_30(growth_pct, cap=30.0):
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(max(float(growth_pct), 0.0), float(cap)))


def _eval_5y_diluted_eps_gt_1(yr_cols, eps_vals_5y, threshold=1.0):
    """評估連續 5 年稀釋 EPS 是否皆大於指定門檻（預設 > 1.0）。"""
    yrs = list(yr_cols or [])[:5]
    vals = list(eps_vals_5y or [])[:5]
    while len(yrs) < 5:
        yrs.append("--")
    while len(vals) < 5:
        vals.append("--")

    parsed = []
    passed_flags = []
    missing_years = []
    failed_years = []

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
        status_text = f"符合（連5年 EPS > {threshold:.0f}）"
        badge_bg = "#dcfce7"
        badge_fg = "#15803d"
        border_color = "#22c55e"
    elif missing_years:
        status_text = f"待確認（{passed_count}/5 達標，缺漏：{', '.join(missing_years)}）"
        badge_bg = "#fef3c7"
        badge_fg = "#b45309"
        border_color = "#f59e0b"
    else:
        status_text = f"未達標（{passed_count}/5 達標，未過關：{', '.join(failed_years)}）"
        badge_bg = "#fee2e2"
        badge_fg = "#dc2626"
        border_color = "#ef4444"

    return {
        "threshold": threshold,
        "all_pass": all_pass,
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


def filter_eps_gt_1(candidates, threshold=1.0):
    """篩選出連續 5 年稀釋 EPS 皆大於指定門檻的股票清單。"""
    matched = []
    for item in (candidates or []):
        if isinstance(item, dict):
            yr_cols = item.get("yr_cols") or item.get("cols_5y") or []
            eps_vals = item.get("eps_vals_5y") or item.get("eps_5y") or []
            res = _eval_5y_diluted_eps_gt_1(yr_cols, eps_vals, threshold=threshold)
            if res["all_pass"]:
                matched.append(item)
    return matched


def classify_valuation_tier(current_price, tiers):
    if current_price is None or current_price <= 0:
        return {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}

    sp = tiers.get("special")
    ch = tiers.get("cheap")
    fa = tiers.get("fair")
    ex = tiers.get("expensive")
    cr = tiers.get("crazy")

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

    gap_cheap = (
        round(((current_price - ch) / ch) * 100.0, 2)
        if (ch is not None and ch > 0)
        else None
    )
    return {
        "tier": tier,
        "color": color,
        "gap_to_cheap_pct": gap_cheap,
    }


def _normalize_roc_year(yr_text):
    txt = str(yr_text or "").strip()
    digits = "".join(ch for ch in txt if ch.isdigit())
    if not digits:
        return ""
    val = int(digits)
    if val < 1911:
        val += 1911
    return str(val)


def _parse_zcc_dividend_table(html_text):
    ordered_years = []
    div_map = {}
    if not html_text:
        return ordered_years, div_map

    try:
        tables = pd.read_html(StringIO(html_text))
        for df_t in tables:
            if df_t is None or df_t.empty or df_t.shape[1] < 2:
                continue
            rows_str = df_t.astype(str).values.tolist()
            flat_head = " ".join(" ".join(r) for r in rows_str[:4])
            if "股利所屬年度" not in flat_head:
                continue

            total_col_idx = None
            cash_sub_idx = None
            stock_sub_idx = None

            hdr_row_idx = 0
            for idx_r in range(min(4, len(rows_str))):
                joined_r = "".join(str(x).replace(" ", "") for x in rows_str[idx_r])
                if "股利所屬年度" in joined_r:
                    hdr_row_idx = idx_r
                    break

            top_hdrs = [
                str(rows_str[0][c]).replace(" ", "")
                for c in range(len(rows_str[0]))
            ]
            sub_hdrs = [
                str(rows_str[hdr_row_idx][c]).replace(" ", "")
                for c in range(len(rows_str[hdr_row_idx]))
            ]

            for c_i in range(len(sub_hdrs)):
                s_h = sub_hdrs[c_i]
                t_h = top_hdrs[c_i] if c_i < len(top_hdrs) else ""
                if s_h == "合計" or t_h == "合計":
                    total_col_idx = c_i
                elif "小計" in s_h and "現金" in t_h:
                    cash_sub_idx = c_i
                elif "小計" in s_h and "股票" in t_h:
                    stock_sub_idx = c_i

            for r_i in range(hdr_row_idx + 1, len(rows_str)):
                row_vals = rows_str[r_i]
                yr_raw = str(row_vals[0]).strip()
                yr_norm = _normalize_roc_year(yr_raw)
                if not yr_norm or not yr_norm.isdigit() or len(yr_norm) != 4:
                    continue

                val_total = None
                if total_col_idx is not None and total_col_idx < len(row_vals):
                    val_total = _parse_pos_float(row_vals[total_col_idx])

                if val_total is None:
                    c_sub = (
                        _parse_pos_float(row_vals[cash_sub_idx])
                        if (cash_sub_idx is not None and cash_sub_idx < len(row_vals))
                        else None
                    )
                    s_sub = (
                        _parse_pos_float(row_vals[stock_sub_idx])
                        if (stock_sub_idx is not None and stock_sub_idx < len(row_vals))
                        else None
                    )
                    if c_sub is not None or s_sub is not None:
                        val_total = round((c_sub or 0.0) + (s_sub or 0.0), 4)

                if yr_norm not in div_map:
                    ordered_years.append(yr_norm)
                    div_map[yr_norm] = val_total

            if ordered_years:
                return ordered_years, div_map
    except Exception:
        pass

    return ordered_years, div_map


@st.cache_data(ttl=1800)
def _fetch_exchange_60d_pe_pb_cached(stock_id, days_target=60):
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

    pe_vals = []
    pb_vals = []
    matched_market = None

    try:
        r_openapi = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
            headers=headers,
            verify=False,
            timeout=8,
        )
        if r_openapi.status_code == 200:
            rows = r_openapi.json()
            if isinstance(rows, list):
                for item in rows:
                    if str(item.get("Code", "")).strip() == cid:
                        matched_market = "TWSE"
                        pe_v = _parse_pos_float(item.get("PEratio"))
                        pb_v = _parse_pos_float(item.get("PBratio"))
                        if pe_v is not None and pe_v > 0:
                            pe_vals.append(pe_v)
                        if pb_v is not None and pb_v > 0:
                            pb_vals.append(pb_v)
                        break
    except Exception:
        pass

    today = datetime.today()
    if matched_market == "TWSE" or matched_market is None:
        temp_pe = []
        temp_pb = []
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
                    headers=headers,
                    verify=False,
                    timeout=6,
                )
                if resp.status_code != 200:
                    continue
                js = resp.json()
                if js.get("stat") != "OK":
                    continue
                fields = js.get("fields", [])
                data = js.get("data", [])
                code_idx = fields.index("證券代號") if "證券代號" in fields else 0
                pe_idx = fields.index("本益比") if "本益比" in fields else -1
                pb_idx = fields.index("股價淨值比") if "股價淨值比" in fields else -1
                for row in data:
                    if str(row[code_idx]).strip() == cid:
                        matched_market = "TWSE"
                        if pe_idx >= 0 and len(temp_pe) < days_target:
                            pv = _parse_pos_float(row[pe_idx])
                            if pv is not None and pv > 0:
                                temp_pe.append(pv)
                        if pb_idx >= 0 and len(temp_pb) < days_target:
                            bv = _parse_pos_float(row[pb_idx])
                            if bv is not None and bv > 0:
                                temp_pb.append(bv)
                        break
            except Exception:
                continue

        if temp_pe:
            pe_vals = list(reversed(temp_pe[:days_target]))
        if temp_pb:
            pb_vals = list(reversed(temp_pb[:days_target]))

    if not pe_vals and not pb_vals:
        temp_pe_otc = []
        temp_pb_otc = []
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
                    headers=headers,
                    verify=False,
                    timeout=6,
                )
                if resp.status_code != 200:
                    continue
                js = resp.json()
                aa_data = js.get("aaData", [])
                for row in aa_data:
                    if str(row[0]).strip() == cid:
                        matched_market = "TPEX"
                        if len(row) > 2 and len(temp_pe_otc) < days_target:
                            pv = _parse_pos_float(row[2])
                            if pv is not None and pv > 0:
                                temp_pe_otc.append(pv)
                        if len(row) > 5 and len(temp_pb_otc) < days_target:
                            bv = _parse_pos_float(row[5])
                            if bv is not None and bv > 0:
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
    src_lbl = (
        f"{matched_market} {n_cnt}日均"
        if matched_market and n_cnt > 0
        else "備援推算"
    )

    return {
        "avg_pe_60d": avg_pe,
        "avg_pb_60d": avg_pb,
        "pe_series_60d": pe_vals,
        "pb_series_60d": pb_vals,
        "source_label": src_lbl,
        "count_days": n_cnt,
    }


@st.cache_data(ttl=900)
def _fetch_zcq_statement_cached(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    empty_res = {
        "periods": [],
        "rev_m": [],
        "gp_m": [],
        "op_m": [],
        "ni_m": [],
        "eps": [],
        "gm_pct": [],
        "om_pct": [],
        "eps_4q_sum": None,
        "latest_q_eps": None,
        "latest_period": "",
    }
    if not clean_id or clean_id == "99991":
        return empty_res

    url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{clean_id}.djhtm"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
        },
    )

    rows_cells = []
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")

        try:
            tables = pd.read_html(StringIO(html_txt))
            for tbl in tables:
                if tbl is None or tbl.empty or tbl.shape[1] < 2:
                    continue
                cand_rows = tbl.astype(str).values.tolist()
                flat_txt = " ".join(" ".join(r) for r in cand_rows[:15])
                if "期別" in flat_txt and (
                    "營業收入" in flat_txt or "每股盈餘" in flat_txt
                ):
                    rows_cells = cand_rows
                    break
        except Exception:
            rows_cells = []

        if not rows_cells:
            soup = BeautifulSoup(html_txt, "html.parser")
            for div_r in soup.select("div.table-row"):
                cells = [
                    sp.get_text(" ", strip=True)
                    for sp in div_r.select("span.table-cell")
                ]
                if cells:
                    rows_cells.append(cells)
    except Exception:
        return empty_res

    if not rows_cells:
        return empty_res

    rmap = _rows_to_quarter_map(rows_cells)
    raw_periods = rmap.get("__PERIODS__", [])

    def pick_series(keys):
        for k in keys:
            if k in rmap:
                return [_parse_zcq_number(v) for v in rmap[k]]
        for label_k, v_list in rmap.items():
            if label_k == "__PERIODS__":
                continue
            if any(k in label_k for k in keys):
                return [_parse_zcq_number(v) for v in v_list]
        return []

    rev_raw = pick_series(["營業收入淨額", "營業收入毛額", "營業收入"])
    gp_raw = pick_series(["營業毛利", "已實現銷貨毛利"])
    op_raw = pick_series(["營業利益"])
    ni_raw = pick_series(
        ["歸屬母公司淨利（損）", "歸屬母公司淨利", "本期淨利", "合併總損益"]
    )
    eps_raw = pick_series(["每股盈餘", "基本每股盈餘"])

    n_cols = max(
        len(raw_periods),
        len(rev_raw),
        len(gp_raw),
        len(op_raw),
        len(ni_raw),
        len(eps_raw),
    )
    if n_cols == 0:
        return empty_res

    def align_list(arr, default_val=None):
        out = list(arr[:n_cols])
        while len(out) < n_cols:
            out.append(default_val)
        return out

    periods_all = (
        list(raw_periods[:n_cols])
        if raw_periods
        else [f"近第{i+1}季" for i in range(n_cols)]
    )
    rev_all = align_list(rev_raw)
    gp_all = align_list(gp_raw)
    op_all = align_list(op_raw)
    ni_all = align_list(ni_raw)
    eps_all = align_list(eps_raw)

    p_asc = list(reversed(periods_all))
    rev_asc = list(reversed(rev_all))
    gp_asc = list(reversed(gp_all))
    op_asc = list(reversed(op_all))
    ni_asc = list(reversed(ni_all))
    eps_asc = list(reversed(eps_all))

    gm_asc = [
        round((g / r) * 100.0, 2)
        if (g is not None and r is not None and r != 0)
        else None
        for g, r in zip(gp_asc, rev_asc)
    ]
    om_asc = [
        round((o / r) * 100.0, 2)
        if (o is not None and r is not None and r != 0)
        else None
        for o, r in zip(op_asc, rev_asc)
    ]

    valid_eps_newest = [v for v in reversed(eps_asc) if v is not None]
    eps_4q_sum = (
        round(sum(valid_eps_newest[:4]), 2)
        if len(valid_eps_newest) >= 4
        else (round(sum(valid_eps_newest), 2) if valid_eps_newest else None)
    )
    latest_q_eps = round(valid_eps_newest[0], 2) if valid_eps_newest else None

    return {
        "periods": p_asc,
        "rev_m": rev_asc,
        "gp_m": gp_asc,
        "op_m": op_asc,
        "ni_m": ni_asc,
        "eps": eps_asc,
        "gm_pct": gm_asc,
        "om_pct": om_asc,
        "eps_4q_sum": eps_4q_sum,
        "latest_q_eps": latest_q_eps,
        "latest_period": p_asc[-1] if p_asc else "",
    }


@st.cache_data(ttl=900)
def _fetch_fubon_fig1_bundle_cached(code):
    empty_bundle = {
        "periods_8": [],
        "equity_8": [0.0] * 8,
        "ni_8": [0.0] * 8,
        "div_years": [],
        "div_map": {},
        "eps_y_map": {},
        "eps_y_list": [],
    }
    cid = str(code or "").strip().replace(".0", "")
    if not cid or cid == "99991":
        return empty_bundle

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
    })

    periods_8 = []
    equity_8 = [0.0] * 8
    ni_8 = [0.0] * 8
    div_years = []
    div_map = {}
    eps_y_map = {}
    eps_y_list = []

    try:
        r1 = sess.get(
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp/zcp.djhtm?a={cid}&b=1&c=Q",
            verify=False,
            timeout=10,
        )
        r1.encoding = "big5"
        soup1 = BeautifulSoup(r1.text, "lxml")
        spans1 = soup1.find_all("span")
        q_cands = [
            sp.get_text(strip=True)
            for sp in spans1
            if sp.get_text(strip=True).endswith("Q")
        ]
        if q_cands:
            periods_8 = q_cands[:8]
        for i, v in enumerate(spans1):
            if "母公司股東權益合計" in v.get_text():
                equity_8 = [
                    _clean_num_fubon(spans1[i + j].get_text())
                    for j in range(1, 9)
                ]
                break
    except Exception:
        pass

    try:
        r2 = sess.get(
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq.djhtm?a={cid}&b=Q",
            verify=False,
            timeout=10,
        )
        r2.encoding = "big5"
        spans2 = BeautifulSoup(r2.text, "lxml").find_all("span")
        for i, v in enumerate(spans2):
            if "歸屬母公司淨利" in v.get_text():
                ni_8 = [
                    _clean_num_fubon(spans2[i + j].get_text())
                    for j in range(1, 9)
                ]
                break
    except Exception:
        pass

    try:
        r_d = sess.get(
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{cid}.djhtm",
            verify=False,
            timeout=10,
        )
        r_d.encoding = "big5"
        div_years, div_map = _parse_zcc_dividend_table(r_d.text)
        if not div_map:
            for td in BeautifulSoup(r_d.text, "lxml").find_all("td", class_="t3n0"):
                yr_key = _normalize_roc_year(td.get_text(strip=True))
                if yr_key:
                    vt = td.find_next_sibling("td", class_="t3n1")
                    if vt:
                        if yr_key not in div_years:
                            div_years.append(yr_key)
                        div_map[yr_key] = _parse_pos_float(vt.get_text())
    except Exception:
        pass

    try:
        r_yr = sess.get(
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcqa/zcqa_{cid}.djhtm",
            verify=False,
            timeout=10,
        )
        r_yr.encoding = "big5"
        soup_yr = BeautifulSoup(r_yr.text, "lxml")
        for tr in soup_yr.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if not cells:
                continue
            head = cells[0]
            if "每股盈餘" in head and len(cells) > 1:
                eps_y_list = [_clean_num_fubon(c) for c in cells[1:]]
                for idx_c, c_val in enumerate(cells[1:]):
                    yr_guess = str(datetime.today().year - idx_c)
                    eps_y_map[yr_guess] = _clean_num_fubon(c_val)
                break
    except Exception:
        pass

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_years": div_years,
        "div_map": div_map,
        "eps_y_map": eps_y_map,
        "eps_y_list": eps_y_list,
    }


def _build_dividend_5y_table(div_map, eps_y_map, eps_y_list, div_years=None):
    candidate_years = []
    for y in (div_years or []):
        if y not in candidate_years:
            candidate_years.append(y)
    for y in DIVIDEND_SEARCH_YEARS:
        if y not in candidate_years:
            candidate_years.append(y)

    cols_5y = candidate_years[:5]
    while len(cols_5y) < 5:
        cols_5y.append("--")

    div_vals_5y = []
    eps_vals_5y = []
    payout_nums = []
    payout_cells = []

    curr_yr_str = str(datetime.today().year)

    for idx_y, yr in enumerate(cols_5y):
        if yr == "--":
            div_vals_5y.append("--")
            eps_vals_5y.append("--")
            payout_cells.append("--")
            continue

        d_val = _parse_pos_float(div_map.get(yr))
        e_val = _parse_pos_float(eps_y_map.get(yr))
        if e_val is None and idx_y < len(eps_y_list):
            e_val = _parse_pos_float(eps_y_list[idx_y])

        if d_val is not None:
            div_vals_5y.append(f"{d_val:.2f}")
        elif yr == curr_yr_str:
            div_vals_5y.append("未公布")
        else:
            div_vals_5y.append("--")

        eps_vals_5y.append(f"{e_val:.2f}" if e_val is not None else "--")

        if d_val is not None and e_val is not None and e_val > 0:
            p_pct = round((d_val / e_val) * 100.0, 2)
            payout_nums.append(p_pct)
            payout_cells.append(f"{p_pct:.2f}%")
        else:
            payout_cells.append("--")

    avg_payout_5y = (
        f"{(sum(payout_nums) / len(payout_nums)):.2f}%"
        if payout_nums
        else "--"
    )

    has_curr_yr_div = _parse_pos_float(div_map.get(curr_yr_str)) is not None

    return {
        "cols_5y": cols_5y,
        "div_vals_5y": div_vals_5y,
        "eps_vals_5y": eps_vals_5y,
        "payout_cells": payout_cells,
        "avg_payout_5y": avg_payout_5y,
        "has_curr_yr_div": has_curr_yr_div,
        "curr_yr_str": curr_yr_str,
    }


def evaluate_stock_valuation_method(
    mode="rolling",
    metric_num=None,
    avg_mult_60d=None,
    latest_close_val=None,
    fixed_low=None,
    fixed_high=None,
):
    empty_b = {
        "mode": mode,
        "disp": "--",
        "mult_cells": ["--"] * 5,
        "pr_cells": ["--"] * 5,
        "tier_info": {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None},
        "gap_str": "--",
    }

    if mode == "histock_fixed":
        lo = _parse_pos_float(fixed_low)
        hi = _parse_pos_float(fixed_high)
        if lo is None or hi is None or hi <= lo:
            return empty_b
        span = hi - lo
        pr_list = [int(round(lo + span * r)) for r in FIXED_BAND_RATIOS]
        mult_list = [
            (pr / metric_num) if (metric_num and metric_num > 0) else 0.0
            for pr in pr_list
        ]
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
        gap_s = f"{gap_val:+.2f}%" if gap_val is not None else "--"
        return {
            "mode": mode,
            "disp": f"{metric_num:.2f}" if (metric_num and metric_num > 0) else "固定5檔",
            "mult_cells": [f"{m:.2f}" if m > 0 else "--" for m in mult_list],
            "pr_cells": [f"{pr}" for pr in pr_list],
            "tier_info": t_info,
            "gap_str": gap_s,
        }

    if not (
        metric_num
        and metric_num > 0
        and avg_mult_60d
        and avg_mult_60d > 0
    ):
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
    gap_s = f"{gap_val:+.2f}%" if gap_val is not None else "--"
    return {
        "mode": mode,
        "disp": f"{metric_num:.2f}",
        "mult_cells": [f"{p:.2f}" for p in mult_list],
        "pr_cells": [f"{pr}" for pr in pr_list],
        "tier_info": t_info,
        "gap_str": gap_s,
    }


def _build_single_card_article_html(
    table_key,
    title_html,
    stock_id,
    stock_name,
    close_disp,
    base_date_str,
    quarter_tag,
    eps_label,
    eps_disp,
    yield_disp,
    pe_cells,
    pr_cells,
    tier_info,
    gap_str,
    title_color="#1d6fd8",
):
    tier_color = tier_info.get("color", "#b47b00")
    tier_name = tier_info.get("tier", "資料不足")
    return f"""
    <article class="valuation-card" data-table-key="{table_key}">
      <div class="card-header">
        <h2 class="card-title" style="color:{title_color};">{title_html}</h2>
        <span class="status-badge" style="background:{tier_color};">{tier_name} | 距便宜 {gap_str}</span>
      </div>
      <table class="val-table">
        <tbody>
          <tr class="row-header-blue">
            <td>股票</td>
            <td class="txt-blue">[{stock_id}] {stock_name}</td>
            <td>收盤價</td>
            <td class="txt-blue">{close_disp}</td>
            <td>日期 {base_date_str}</td>
          </tr>
          <tr>
            <td class="hl-yellow">{quarter_tag}</td>
            <td>{eps_label}</td>
            <td class="hl-yellow">{eps_disp}</td>
            <td>殖利率</td>
            <td class="txt-blue">{yield_disp}</td>
          </tr>
          <tr class="row-peach">
            <td>0.618*</td>
            <td>0.8*</td>
            <td>近60日</td>
            <td>1.2*</td>
            <td>1.382*</td>
          </tr>
          <tr class="row-peach">
            <td>平均本益比</td>
            <td>平均本益比</td>
            <td>平均本益比</td>
            <td>平均本益比</td>
            <td>平均本益比</td>
          </tr>
          <tr>
            <td>{pe_cells[0]}</td>
            <td>{pe_cells[1]}</td>
            <td class="hl-yellow">{pe_cells[2]}</td>
            <td>{pe_cells[3]}</td>
            <td>{pe_cells[4]}</td>
          </tr>
          <tr class="row-peach">
            <td>特價</td>
            <td>便宜</td>
            <td>合理</td>
            <td>昂貴</td>
            <td>瘋狂</td>
          </tr>
          <tr>
            <td>{pr_cells[0]}</td>
            <td>{pr_cells[1]}</td>
            <td>{pr_cells[2]}</td>
            <td>{pr_cells[3]}</td>
            <td>{pr_cells[4]}</td>
          </tr>
        </tbody>
      </table>
    </article>
    """


def render_fundamental_tab_stock(
    stock_id,
    stock_name,
    tab4_fund,
    fb_eps4q,
    fb_q_labels,
    fb_q_vals,
    hist_60,
):
    tab4_fund = tab4_fund or {}
    zcq_data = _fetch_zcq_statement_cached(stock_id)
    eps_4q_num = (
        zcq_data.get("eps_4q_sum")
        if zcq_data.get("eps_4q_sum") is not None
        else (
            fb_eps4q
            if fb_eps4q is not None
            else _parse_pos_float(
                str(tab4_fund.get("eps_4q_str", "")).replace("元", "")
            )
        )
    )

    latest_close_val = None
    if hist_60:
        for item_h in reversed(hist_60):
            c_tmp = _parse_pos_float(item_h.get("close"))
            if c_tmp is not None and c_tmp > 0:
                latest_close_val = float(c_tmp)
                break

    close_disp = (
        f"{latest_close_val:.2f}" if latest_close_val is not None else "--"
    )
    raw_date_str = (
        str(hist_60[-1].get("date", datetime.today().strftime("%Y/%m/%d"))).split(" ")[0]
        if hist_60
        else datetime.today().strftime("%Y/%m/%d")
    )
    m_dt = re.search(r"(\d{1,2})/(\d{1,2})$", raw_date_str.replace("-", "/"))
    base_date_str = f"{int(m_dt.group(1)):02d}/{int(m_dt.group(2)):02d}" if m_dt else raw_date_str

    ex_60d = _fetch_exchange_60d_pe_pb_cached(stock_id, days_target=60)
    avg_pe_60d = ex_60d.get("avg_pe_60d")
    avg_pb_60d = ex_60d.get("avg_pb_60d")

    if avg_pe_60d is None and hist_60 and eps_4q_num and eps_4q_num > 0:
        closes_60 = [
            float(x["close"])
            for x in hist_60
            if _parse_pos_float(x.get("close")) is not None and float(x["close"]) > 0
        ]
        if closes_60:
            avg_pe_60d = round((sum(closes_60) / len(closes_60)) / eps_4q_num, 2)
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(
            str(tab4_fund.get("pe_str", "")).replace("倍", "")
        )

    _fb_fig1 = _fetch_fubon_fig1_bundle_cached(stock_id)
    _cid_norm = str(stock_id or "").strip().replace(".0", "")
    _csv_8q = _load_summary_8q_map_cached().get(_cid_norm)
    _p8 = (_csv_8q or {}).get("periods_8") or _fb_fig1.get("periods_8") or []
    _eq8_src = (_csv_8q or {}).get("equity_8") or _fb_fig1.get("equity_8") or []
    _ni8_src = (_csv_8q or {}).get("ni_8") or _fb_fig1.get("ni_8") or []
    _eq8 = [_clean_num_fubon(x) for x in _eq8_src[:8]]
    while len(_eq8) < 8:
        _eq8.append(0.0)
    _ni8 = [_clean_num_fubon(x) for x in _ni8_src[:8]]
    while len(_ni8) < 8:
        _ni8.append(0.0)
    _div_years = _fb_fig1.get("div_years") or []
    _dmap = _fb_fig1.get("div_map") or {}
    _eps_ymap = _fb_fig1.get("eps_y_map") or {}
    _epsy = _fb_fig1.get("eps_y_list") or []

    div_5y_pack = _build_dividend_5y_table(
        _dmap, _eps_ymap, _epsy, div_years=_div_years
    )
    yr_cols = div_5y_pack["cols_5y"]

    e0 = _clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else 0.0
    e1 = _clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else 0.0
    raw_growth = ((e0 - e1) / abs(e1)) * 100.0 if e1 != 0 else 0.0
    capped_growth = cap_growth_rate_30(raw_growth, cap=30.0)
    eps_growth_disp = f"{capped_growth:.2f}%" if e1 != 0 else "--"

    eps_4q_curr = (
        float(eps_4q_num)
        if (eps_4q_num is not None and eps_4q_num > 0)
        else e0
    )
    est_future_eps_num = (
        round(eps_4q_curr * (1.0 + capped_growth / 100.0), 2)
        if eps_4q_curr > 0
        else None
    )

    left_band = evaluate_stock_valuation_method(
        mode="rolling",
        metric_num=eps_4q_num,
        avg_mult_60d=avg_pe_60d,
        latest_close_val=latest_close_val,
    )
    right_band = evaluate_stock_valuation_method(
        mode="rolling",
        metric_num=est_future_eps_num,
        avg_mult_60d=avg_pe_60d,
        latest_close_val=latest_close_val,
    )
    yield_disp = tab4_fund.get("yield_str", "--")
    left_disp_val = left_band["disp"]
    src_lbl_val = ex_60d["source_label"]
    if _csv_8q:
        src_lbl_val = f"{src_lbl_val}｜8季財報:{_csv_8q.get('source_csv', '基本面與估價總表.csv')}"

    q8_dyn = _build_dynamic_quarters_8(_p8, zcq_data.get("periods") or [])
    quarter_tag = q8_dyn[0] if q8_dyn else "近4季"

    left_card_html = _build_single_card_article_html(
        table_key="known",
        title_html='近4季EPS*<span class="pink">滾動式</span>本益比（已知）',
        stock_id=stock_id,
        stock_name=stock_name,
        close_disp=close_disp,
        base_date_str=base_date_str,
        quarter_tag=quarter_tag,
        eps_label="近4季EPS",
        eps_disp=left_band["disp"],
        yield_disp=yield_disp,
        pe_cells=left_band["mult_cells"],
        pr_cells=left_band["pr_cells"],
        tier_info=left_band["tier_info"],
        gap_str=left_band["gap_str"],
        title_color="#0e7490",
    )
    right_card_html = _build_single_card_article_html(
        table_key="forecast",
        title_html='股東權益ROE<span class="pink">滾動式</span>預估EPS（下季）',
        stock_id=stock_id,
        stock_name=stock_name,
        close_disp=close_disp,
        base_date_str=base_date_str,
        quarter_tag=quarter_tag,
        eps_label="預估未來EPS",
        eps_disp=right_band["disp"],
        yield_disp=yield_disp,
        pe_cells=right_band["mult_cells"],
        pr_cells=right_band["pr_cells"],
        tier_info=right_band["tier_info"],
        gap_str=right_band["gap_str"],
        title_color="#1d6fd8",
    )

    dual_cards_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  :root {{
    --bg-page: #f4f6f9;
    --bg-card: #ffffff;
    --border-soft: #cbd5e1;
    --border-grid: #d9e1ec;
    --text-main: #1e293b;
    --accent-blue: #1d6fd8;
    --accent-pink: #d91b8d;
    --highlight-yellow: #ffff00;
    --row-tint-blue: #eef3fb;
    --row-tint-peach: #fcece2;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 6px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
    background-color: var(--bg-page);
    color: var(--text-main);
  }}
  .valuation-wrapper {{
    max-width: 1360px;
    margin: 0 auto;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    border-bottom: 3px solid #1b36ff;
    padding-bottom: 6px;
  }}
  .valuation-card {{
    background: var(--bg-card);
    border: 1px solid var(--border-soft);
    border-radius: 6px;
    padding: 8px 10px;
    min-width: 0;
  }}
  .card-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    margin-bottom: 6px;
    flex-wrap: wrap;
  }}
  .card-title {{
    margin: 0;
    font-size: 16px;
    font-weight: 700;
    line-height: 1.25;
  }}
  .card-title .pink {{
    color: var(--accent-pink);
  }}
  .status-badge {{
    color: #ffffff;
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 3px;
    white-space: nowrap;
  }}
  .val-table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    font-size: 13.5px;
    text-align: center;
  }}
  .val-table td {{
    border: 1px solid var(--border-grid);
    padding: 4px 2px;
    line-height: 1.2;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}
  .row-header-blue td {{
    background: var(--row-tint-blue);
    font-weight: 600;
  }}
  .row-peach td {{
    background: var(--row-tint-peach);
  }}
  .hl-yellow {{
    background: var(--highlight-yellow) !important;
    font-weight: 700;
    color: #000000;
  }}
  .txt-blue {{
    color: var(--accent-blue);
    font-weight: 700;
  }}
  .mobile-tab-bar {{
    display: none;
  }}
  @media (max-width: 768px) {{
    body {{
      padding: 4px;
    }}
    .mobile-tab-bar {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 4px;
      margin-bottom: 6px;
    }}
    .mobile-tab-btn {{
      border: 1px solid #94a3b8;
      background: #ffffff;
      color: #1e293b;
      padding: 5px 3px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      line-height: 1.15;
    }}
    .mobile-tab-btn.active {{
      background: var(--accent-blue);
      border-color: var(--accent-blue);
      color: #ffffff;
    }}
    .valuation-wrapper {{
      grid-template-columns: 1fr;
      gap: 6px;
      border-bottom-width: 2px;
      padding-bottom: 5px;
    }}
    .valuation-card {{
      padding: 5px;
      border-radius: 5px;
    }}
    .valuation-card.mobile-hidden {{
      display: none;
    }}
    .card-header {{
      margin-bottom: 4px;
      gap: 4px;
    }}
    .card-title {{
      font-size: 12.5px;
    }}
    .status-badge {{
      font-size: 10px;
      padding: 2px 5px;
    }}
    .val-table {{
      font-size: 10.5px;
    }}
    .val-table td {{
      padding: 2.5px 1px;
      line-height: 1.15;
    }}
  }}
</style>
</head>
<body>
  <div class="mobile-tab-bar" id="mobileTabBar">
    <button type="button" class="mobile-tab-btn active" data-target="all">雙表縮小顯示</button>
    <button type="button" class="mobile-tab-btn" data-target="known">已知本益比</button>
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
      function applyDefaultMobileView() {{
        if (window.innerWidth <= 768) {{
          cards.forEach((c) => c.classList.remove('mobile-hidden'));
        }} else {{
          cards.forEach((c) => c.classList.remove('mobile-hidden'));
        }}
      }}
      tabButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          const target = btn.getAttribute('data-target');
          tabButtons.forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          cards.forEach((card) => {{
            const key = card.getAttribute('data-table-key');
            if (target === 'all' || key === target) {{
              card.classList.remove('mobile-hidden');
            }} else {{
              card.classList.add('mobile-hidden');
            }}
          }});
        }});
      }});
      window.addEventListener('resize', applyDefaultMobileView);
    }})();
  </script>
</body>
</html>
"""
    components.html(dual_cards_html, height=455, scrolling=True)

    fubon_url = (
        f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
    )
    pb_info_txt = (
        f"｜60日均淨值比(PB): {avg_pb_60d:.2f}"
        if avg_pb_60d is not None
        else "｜60日均淨值比(PB): 待補充"
    )
    curr_yr_lbl = div_5y_pack["curr_yr_str"]
    div_curr_yr_note = (
        f"{curr_yr_lbl}股利已公布"
        if div_5y_pack["has_curr_yr_div"]
        else f"{curr_yr_lbl}股利尚未公布（已動態依網站年度載回，缺值不補假資料）"
    )
    st.markdown(
        f'<div style="background:#0f172a; border:1px solid #334155; border-radius:6px;'
        f' padding:6px 10px; margin-bottom:8px; color:#e2e8f0; font-size:12px; line-height:1.4;">'
        f'🔗 來源：{src_lbl_val}{pb_info_txt}｜{div_curr_yr_note}｜'
        f'<a href="{fubon_url}" target="_blank" rel="noopener noreferrer" style="color:#38bdf8;">富邦財報</a>'
        f"</div>",
        unsafe_allow_html=True,
    )

    q_top = q8_dyn[:4]
    q_bot = q8_dyn[4:8]
    eq_top = [int(round(_eq8[i])) for i in range(4)]
    eq_bot = [int(round(_eq8[4 + i])) for i in range(4)]
    ni_top = [int(round(_ni8[i])) for i in range(4)]
    ni_bot = [int(round(_ni8[4 + i])) for i in range(4)]

    roe_rows_calc = []
    for idx_r in range(5):
        if idx_r + 3 < 8:
            q_lbl = q8_dyn[idx_r] if idx_r < len(q8_dyn) else f"近第{idx_r+1}季"
            s_ni4 = int(round(sum(_ni8[idx_r : idx_r + 4])))
            avg_eq4 = sum(_eq8[idx_r : idx_r + 4]) / 4.0
            r_pct = (
                round((s_ni4 / avg_eq4) * 100.0, 2) if avg_eq4 != 0 else 0.0
            )
            roe_rows_calc.append((q_lbl, s_ni4, int(round(avg_eq4)), r_pct))

    roe_trs_html = "".join(
        f"<tr>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#f8fafc; font-weight:900;'>{rq}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{s_ni:,}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{a_eq:,}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff; color:#dc2626; font-weight:900;'>{r_pct:.2f}</td>"
        f"</tr>"
        for rq, s_ni, a_eq, r_pct in roe_rows_calc
    )

    div_vals_5y = div_5y_pack["div_vals_5y"]
    eps_vals_5y = div_5y_pack["eps_vals_5y"]
    payout_cells = div_5y_pack["payout_cells"]
    avg_payout_5y = div_5y_pack["avg_payout_5y"]

    # 連續 5 年稀釋 EPS > 1 評估、Banner 與達標著色儲存格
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
        (
            f"<td style='background:#dcfce7; color:#15803d; font-weight:900;'>{val}</td>"
            if passed
            else f"<td style='background:#fee2e2; color:#dc2626; font-weight:900;'>{val}</td>"
        )
        for val, passed in zip(eps_vals_5y, eps_5y_eval["passed_flags"])
    )

    est_future_eps_disp = (
        f"{est_future_eps_num:.2f}"
        if est_future_eps_num is not None
        else "--"
    )
    top_roe = roe_rows_calc[0][3] if roe_rows_calc else 0.0
    eval_pass = (top_roe >= 15.0) and (capped_growth > 0) and eps_5y_eval["all_pass"]
    eval_text = "符合標準" if eval_pass else "未達標準"
    eval_bg = "#dcfce7" if eval_pass else "#ffffff"
    eval_fg = "#15803d" if eval_pass else "#dc2626"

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
    td {{ padding: 2px 1px; }}
    .roe-title {{ font-size: 11px; padding: 3px 6px; }}
    .grid2 {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
  <div class="wrap">
    <table>
      <tr><td class="b-left" style="width:24%;">母公司股東權益合計</td><td class="b-right" colspan="4">資產負債簡表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_top[0]}</td><td class="qhdr">{q_top[1]}</td><td class="qhdr">{q_top[2]}</td><td class="qhdr">{q_top[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">{eq_top[0]:,}</td><td class="bval">{eq_top[1]:,}</td><td class="bval">{eq_top[2]:,}</td><td class="bval">{eq_top[3]:,}</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_bot[0]}</td><td class="qhdr">{q_bot[1]}</td><td class="qhdr">{q_bot[2]}</td><td class="qhdr">{q_bot[3]}</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">{eq_bot[0]:,}</td><td class="bval">{eq_bot[1]:,}</td><td class="bval">{eq_bot[2]:,}</td><td class="bval">{eq_bot[3]:,}</td></tr>
      <tr><td class="b-left">歸屬母公司淨利（損）</td><td class="b-right" colspan="4">綜合損益表季表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_top[0]}</td><td class="qhdr">{q_top[1]}</td><td class="qhdr">{q_top[2]}</td><td class="qhdr">{q_top[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">{ni_top[0]:,}</td><td class="bval">{ni_top[1]:,}</td><td class="bval">{ni_top[2]:,}</td><td class="bval">{ni_top[3]:,}</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">{q_bot[0]}</td><td class="qhdr">{q_bot[1]}</td><td class="qhdr">{q_bot[2]}</td><td class="qhdr">{q_bot[3]}</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">{ni_bot[0]:,}</td><td class="bval">{ni_bot[1]:,}</td><td class="bval">{ni_bot[2]:,}</td><td class="bval">{ni_bot[3]:,}</td></tr>
    </table>
    <div class="roe-title">【ROE試算區】（成長率上限 30%｜股利動態依網站年度載回）</div>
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
        <tr><td class="b-right">EPS</td>{eps_5y_td_html}</tr>
        <tr><td class="hdr">分配率</td><td>{payout_cells[0]}</td><td>{payout_cells[1]}</td><td>{payout_cells[2]}</td><td>{payout_cells[3]}</td><td>{payout_cells[4]}</td></tr>
        <tr><td class="hdr">成長率</td><td>{eps_growth_disp}</td><td class="b-right">近4季EPS</td><td>{left_disp_val}</td><td class="hdr">5年均配</td><td>{avg_payout_5y}</td></tr>
        <tr><td style="background:#a5f3fc;font-weight:900;">預估EPS</td><td class="bval">{est_future_eps_disp}</td><td style="background:#fef3c7;font-weight:800;">成長率</td><td>{eps_growth_disp}</td><td style="background:#a5f3fc;font-weight:900;">評價</td><td style="background:{eval_bg};color:{eval_fg};font-weight:900;">{eval_text}</td></tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
    components.html(fig1_roe_html, height=650, scrolling=True)
