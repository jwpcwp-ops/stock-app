render_fundamental_tab_stock
from datetime import datetime, timedelta
from io import StringIO
import urllib.request

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROLLING_MULTS = [0.618, 0.800, 1.000, 1.200, 1.382]
FIXED_BAND_RATIOS = [0.0, 0.25, 0.50, 0.75, 1.0]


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
    if text:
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
            str(c).replace("　", "").strip()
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
        tier, color = "合理區", "#CA8A04"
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


def _extract_years_from_header_cells(cells):
    years = []
    for c in cells:
        yr = _normalize_roc_year(c)
        if yr and len(yr) == 4 and yr not in years:
            years.append(yr)
    return years


@st.cache_data(ttl=1800)
def _fetch_exchange_60d_pe_pb_cached(stock_id, days_target=60):
    cid = str(stock_id or "").strip().replace(".0", "")
    empty_out = {
        "avg_pe_60d": None,
        "avg_pb_60d": None,
        "pe_series_60d": [],
        "pb_series_60d": [],
        "source_label": "查無交易所資料",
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
        for offset in range(0, 140):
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
        for offset in range(0, 140):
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
        else "查無交易所資料"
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
        "equity_8": [None] * 8,
        "ni_8": [None] * 8,
        "div_map": {},
        "eps_y_map": {},
        "eps_y_list": [],
        "detected_years": [],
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
    equity_8 = [None] * 8
    ni_8 = [None] * 8
    div_map = {}
    eps_y_map = {}
    eps_y_list = []
    detected_years = []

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
                    _parse_zcq_number(spans1[i + j].get_text())
                    for j in range(1, min(9, len(spans1) - i))
                ]
                while len(equity_8) < 8:
                    equity_8.append(None)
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
                    _parse_zcq_number(spans2[i + j].get_text())
                    for j in range(1, min(9, len(spans2) - i))
                ]
                while len(ni_8) < 8:
                    ni_8.append(None)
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
        for td in BeautifulSoup(r_d.text, "lxml").find_all("td", class_="t3n0"):
            yr_key = _normalize_roc_year(td.get_text(strip=True))
            if yr_key:
                vt = td.find_next_sibling("td", class_="t3n1")
                if vt:
                    div_map[yr_key] = _parse_zcq_number(vt.get_text())
                    if yr_key not in detected_years:
                        detected_years.append(yr_key)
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
        header_years = []
        for tr in soup_yr.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if not cells:
                continue
            cand_yrs = _extract_years_from_header_cells(cells[1:])
            if len(cand_yrs) >= 3:
                header_years = cand_yrs
                for y in header_years:
                    if y not in detected_years:
                        detected_years.append(y)
            head = cells[0]
            if "每股盈餘" in head and len(cells) > 1:
                parsed_eps_cells = [_parse_zcq_number(c) for c in cells[1:]]
                eps_y_list = parsed_eps_cells
                for idx_c, e_val in enumerate(parsed_eps_cells):
                    if idx_c < len(header_years):
                        eps_y_map[header_years[idx_c]] = e_val
                break
    except Exception:
        pass

    detected_years_sorted = sorted(set(detected_years), reverse=True)

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_map": div_map,
        "eps_y_map": eps_y_map,
        "eps_y_list": eps_y_list,
        "detected_years": detected_years_sorted,
    }


def _build_dividend_5y_table_dynamic(div_map, eps_y_map, eps_y_list, detected_years):
    """
    動態產生最新 5 個已配息年度欄位：
    - 若最新年度股利為 0 或未公布（例如當年度尚未除權息），自動略過該年，順延取前 5 個完整年度
    """
    all_yr_set = set(detected_years or [])
    all_yr_set.update(k for k, v in (div_map or {}).items() if v is not None)
    all_yr_set.update(k for k, v in (eps_y_map or {}).items() if v is not None)

    ordered_years = sorted(
        [y for y in all_yr_set if str(y).isdigit() and len(str(y)) == 4],
        reverse=True,
    )

    skipped_latest = False
    if ordered_years:
        latest_yr = ordered_years[0]
        latest_div = _parse_zcq_number((div_map or {}).get(latest_yr))
        if latest_div is None or latest_div == 0:
            ordered_years = ordered_years[1:]
            skipped_latest = True

    priority_years = [
        y for y in ordered_years
        if (_parse_zcq_number((div_map or {}).get(y)) is not None)
        or (_parse_zcq_number((eps_y_map or {}).get(y)) is not None)
    ]
    for y in ordered_years:
        if y not in priority_years:
            priority_years.append(y)

    cols_5y = priority_years[:5]
    while len(cols_5y) < 5:
        cols_5y.append("--")

    div_vals_5y = []
    eps_vals_5y = []
    payout_nums = []
    payout_cells = []

    for idx_y, yr in enumerate(cols_5y):
        if yr == "--":
            div_vals_5y.append("--")
            eps_vals_5y.append("--")
            payout_cells.append("--")
            continue

        d_val = _parse_zcq_number((div_map or {}).get(yr))
        e_val = _parse_zcq_number((eps_y_map or {}).get(yr))
        if e_val is None and eps_y_list:
            orig_idx = idx_y + (1 if skipped_latest else 0)
            if orig_idx < len(eps_y_list):
                e_val = _parse_zcq_number(eps_y_list[orig_idx])

        if d_val is not None:
            div_vals_5y.append(f"{d_val:.2f}")
        else:
            div_vals_5y.append("未公布")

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

    valid_eps_pair = []
    for yr in ordered_years:
        ev = _parse_zcq_number((eps_y_map or {}).get(yr))
        if ev is not None:
            valid_eps_pair.append((yr, ev))
    if len(valid_eps_pair) < 2 and eps_y_list:
        raw_eps_nums = [
            _parse_zcq_number(x) for x in eps_y_list if _parse_zcq_number(x) is not None
        ]
        if skipped_latest and len(raw_eps_nums) > 2:
            raw_eps_nums = raw_eps_nums[1:]
        for i_e, ev in enumerate(raw_eps_nums[:2]):
            if i_e >= len(valid_eps_pair):
                valid_eps_pair.append((f"第{i_e+1}期", ev))

    return {
        "cols_5y": cols_5y,
        "div_vals_5y": div_vals_5y,
        "eps_vals_5y": eps_vals_5y,
        "payout_cells": payout_cells,
        "avg_payout_5y": avg_payout_5y,
        "latest_two_eps": valid_eps_pair[:2],
        "detected_years": ordered_years,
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
        gap_s = (
            f"{t_info['gap_to_cheap_pct']:+.2f}%"
            if t_info["gap_to_cheap_pct"] is not None
            else "--"
        )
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
    gap_s = (
        f"{t_info['gap_to_cheap_pct']:+.2f}%"
        if t_info["gap_to_cheap_pct"] is not None
        else "--"
    )
    return {
        "mode": mode,
        "disp": f"{metric_num:.2f}",
        "mult_cells": [f"{p:.2f}" for p in mult_list],
        "pr_cells": [f"{pr}" for pr in pr_list],
        "tier_info": t_info,
        "gap_str": gap_s,
    }


def _build_pe_card_html(
    title_html,
    stock_id,
    stock_name,
    close_disp,
    base_date_str,
    eps_label,
    eps_disp,
    yield_disp,
    pe_cells,
    pr_cells,
    tier_info,
    gap_str,
    accent_color="#0e7490",
):
    return f"""
    <div style="
      background-color: #f8fafc;
      border: 1px solid #94a3b8;
      border-radius: 6px;
      padding: 6px 8px;
      font-family: 'Microsoft JhengHei', Arial, sans-serif;
      color: #0f172a;
      margin-bottom: 6px;
    ">
      <div style="
        font-size: 14.5px;
        font-weight: 900;
        color: {accent_color};
        margin-bottom: 5px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px;
      ">
        <div>{title_html}</div>
        <div style="
          font-size: 11px;
          font-weight: 800;
          padding: 1px 7px;
          border-radius: 4px;
          color: #ffffff;
          background-color: {tier_info['color']};
          white-space: nowrap;
        ">{tier_info['tier']}｜距便宜 {gap_str}</div>
      </div>
      <table style="
        width: 100%;
        border-collapse: collapse;
        text-align: center;
        table-layout: fixed;
        font-size: 12px;
        font-weight: 700;
      ">
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#1e293b;">股票</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0369a1; font-weight:800;">[{stock_id}] {stock_name}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#1e293b;">收盤價</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0369a1; font-weight:800;">{close_disp}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#1e293b;">{base_date_str}</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffff00; color:#000000; font-weight:900;">近4季</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#1e293b;">{eps_label}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffff00; color:#000000; font-weight:900;">{eps_disp}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#1e293b;">殖利率</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0369a1; font-weight:800;">{yield_disp}</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">0.618*</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">0.8*</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">近60日</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">1.2*</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">1.382*</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">平均本益比</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">平均本益比</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">平均本益比</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">平均本益比</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">平均本益比</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pe_cells[0]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pe_cells[1]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffff00; color:#000000; font-weight:900;">{pe_cells[2]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pe_cells[3]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pe_cells[4]}</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">特價</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">便宜</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">合理</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">昂貴</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#fde8d7; color:#7c2d12;">瘋狂</td>
        </tr>
        <tr>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pr_cells[0]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pr_cells[1]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pr_cells[2]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pr_cells[3]}</td>
          <td style="border:1px solid #cbd5e1; padding:3px; background:#ffffff; color:#0f172a; font-weight:800;">{pr_cells[4]}</td>
        </tr>
      </table>
    </div>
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
    base_date_str = (
        str(hist_60[-1].get("date", "")).split(" ")[0]
        if (hist_60 and hist_60[-1].get("date"))
        else "--"
    )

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
    _p8 = list(_fb_fig1.get("periods_8") or [])
    if not _p8 and fb_q_labels:
        _p8 = list(fb_q_labels)[:8]

    _eq8 = list((_fb_fig1.get("equity_8") or [])[:8])
    while len(_eq8) < 8:
        _eq8.append(None)

    _ni8 = list((_fb_fig1.get("ni_8") or [])[:8])
    if all(v is None for v in _ni8) and fb_q_vals:
        _ni8 = [_parse_zcq_number(v) for v in list(fb_q_vals)[:8]]
    while len(_ni8) < 8:
        _ni8.append(None)

    _dmap = _fb_fig1.get("div_map") or {}
    _eps_ymap = _fb_fig1.get("eps_y_map") or {}
    _epsy = _fb_fig1.get("eps_y_list") or []
    _det_yrs = _fb_fig1.get("detected_years") or []

    div_5y_pack = _build_dividend_5y_table_dynamic(_dmap, _eps_ymap, _epsy, _det_yrs)
    yr_cols = div_5y_pack["cols_5y"]

    two_eps = div_5y_pack.get("latest_two_eps") or []
    if len(two_eps) >= 2:
        e0 = float(two_eps[0][1])
        e1 = float(two_eps[1][1])
        has_two_eps = True
    elif len(_epsy) >= 2 and _parse_zcq_number(_epsy[0]) is not None and _parse_zcq_number(_epsy[1]) is not None:
        e0 = float(_parse_zcq_number(_epsy[0]))
        e1 = float(_parse_zcq_number(_epsy[1]))
        has_two_eps = True
    else:
        e0 = 0.0
        e1 = 0.0
        has_two_eps = False

    if has_two_eps and e1 != 0:
        raw_growth = ((e0 - e1) / abs(e1)) * 100.0
        capped_growth = cap_growth_rate_30(raw_growth, cap=30.0)
        eps_growth_disp = f"{capped_growth:.2f}%"
    else:
        capped_growth = 0.0
        eps_growth_disp = "--"

    eps_4q_curr = (
        float(eps_4q_num)
        if (eps_4q_num is not None and eps_4q_num > 0)
        else (e0 if (has_two_eps and e0 > 0) else None)
    )
    est_future_eps_num = (
        round(eps_4q_curr * (1.0 + capped_growth / 100.0), 2)
        if (eps_4q_curr is not None and eps_4q_curr > 0)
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

    top_left_card, top_right_card = st.columns([1.0, 1.0])
    with top_left_card:
        st.markdown(
            _build_pe_card_html(
                title_html='近4季EPS*<span style="color:#ec4899;">滾動式</span>本益比',
                stock_id=stock_id,
                stock_name=stock_name,
                close_disp=close_disp,
                base_date_str=base_date_str,
                eps_label="近4季EPS",
                eps_disp=left_band["disp"],
                yield_disp=yield_disp,
                pe_cells=left_band["mult_cells"],
                pr_cells=left_band["pr_cells"],
                tier_info=left_band["tier_info"],
                gap_str=left_band["gap_str"],
                accent_color="#0e7490",
            ),
            unsafe_allow_html=True,
        )
    with top_right_card:
        st.markdown(
            _build_pe_card_html(
                title_html='股東權益ROE<span style="color:#ec4899;">滾動式</span>預估EPS',
                stock_id=stock_id,
                stock_name=stock_name,
                close_disp=close_disp,
                base_date_str=base_date_str,
                eps_label="預估未來EPS",
                eps_disp=right_band["disp"],
                yield_disp=yield_disp,
                pe_cells=right_band["mult_cells"],
                pr_cells=right_band["pr_cells"],
                tier_info=right_band["tier_info"],
                gap_str=right_band["gap_str"],
                accent_color="#1d4ed8",
            ),
            unsafe_allow_html=True,
        )

    fubon_url = (
        f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
    )
    pb_info_txt = (
        f"｜60日均淨值比(PB): {avg_pb_60d:.2f}"
        if avg_pb_60d is not None
        else "｜60日均淨值比(PB): --"
    )
    yr_range_txt = (
        f"{div_5y_pack['detected_years'][-1]}~{div_5y_pack['detected_years'][0]}"
        if div_5y_pack.get("detected_years")
        else "動態抓取"
    )
    st.markdown(
        f'<div style="background:#0f172a; border:1px solid #334155; border-radius:6px;'
        f' padding:6px 10px; margin-bottom:8px; color:#e2e8f0; font-size:12px;">'
        f'🔗 來源：{ex_60d["source_label"]}{pb_info_txt}｜動態偵測年度：{yr_range_txt}｜'
        f'<a href="{fubon_url}" target="_blank" rel="noopener noreferrer" style="color:#38bdf8;">富邦財報</a>'
        f"</div>",
        unsafe_allow_html=True,
    )

    q_top = [_p8[i] if i < len(_p8) and _p8[i] else "--" for i in range(4)]
    q_bot = [_p8[4 + i] if (4 + i) < len(_p8) and _p8[4 + i] else "--" for i in range(4)]

    def _fmt_int_or_dash(v):
        return f"{int(round(v)):,}" if v is not None else "--"

    eq_top_disp = [_fmt_int_or_dash(_eq8[i]) for i in range(4)]
    eq_bot_disp = [_fmt_int_or_dash(_eq8[4 + i]) for i in range(4)]
    ni_top_disp = [_fmt_int_or_dash(_ni8[i]) for i in range(4)]
    ni_bot_disp = [_fmt_int_or_dash(_ni8[4 + i]) for i in range(4)]

    roe_rows_calc = []
    for idx_r in range(5):
        if idx_r + 3 < 8:
            q_lbl = _p8[idx_r] if idx_r < len(_p8) and _p8[idx_r] else "--"
            ni_win = _ni8[idx_r : idx_r + 4]
            eq_win = _eq8[idx_r : idx_r + 4]
            if all(x is not None for x in ni_win) and all(x is not None for x in eq_win):
                s_ni4 = int(round(sum(ni_win)))
                avg_eq4 = sum(eq_win) / 4.0
                r_pct_str = (
                    f"{round((s_ni4 / avg_eq4) * 100.0, 2):.2f}"
                    if avg_eq4 != 0
                    else "--"
                )
                r_pct_num = (
                    round((s_ni4 / avg_eq4) * 100.0, 2) if avg_eq4 != 0 else None
                )
                roe_rows_calc.append(
                    (q_lbl, f"{s_ni4:,}", f"{int(round(avg_eq4)):,}", r_pct_str, r_pct_num)
                )
            else:
                roe_rows_calc.append((q_lbl, "--", "--", "--", None))

    roe_trs_html = "".join(
        f"<tr>"
        f"<td style='border:1px solid #93c5fd; padding:4px; background:#f8fafc; font-weight:900;'>{rq}</td>"
        f"<td style='border:1px solid #93c5fd; padding:4px; background:#ffffff;'>{s_ni_s}</td>"
        f"<td style='border:1px solid #93c5fd; padding:4px; background:#ffffff;'>{a_eq_s}</td>"
        f"<td style='border:1px solid #93c5fd; padding:4px; background:#ffffff; color:#dc2626; font-weight:900;'>{r_pct_s}</td>"
        f"</tr>"
        for rq, s_ni_s, a_eq_s, r_pct_s, _ in roe_rows_calc
    )

    div_vals_5y = div_5y_pack["div_vals_5y"]
    eps_vals_5y = div_5y_pack["eps_vals_5y"]
    payout_cells = div_5y_pack["payout_cells"]
    avg_payout_5y = div_5y_pack["avg_payout_5y"]

    est_future_eps_disp = (
        f"{est_future_eps_num:.2f}"
        if est_future_eps_num is not None
        else "--"
    )
    top_roe_num = roe_rows_calc[0][4] if roe_rows_calc else None
    if top_roe_num is not None and has_two_eps:
        eval_pass = (top_roe_num >= 15.0) and (capped_growth > 0)
        eval_text = "符合標準" if eval_pass else "未達標準"
        eval_bg = "#dcfce7" if eval_pass else "#ffffff"
        eval_fg = "#15803d" if eval_pass else "#dc2626"
    else:
        eval_text = "--"
        eval_bg = "#ffffff"
        eval_fg = "#64748b"

    _replacements = {
        "__QTOP_0__": str(q_top[0]), "__QTOP_1__": str(q_top[1]), "__QTOP_2__": str(q_top[2]), "__QTOP_3__": str(q_top[3]),
        "__QBOT_0__": str(q_bot[0]), "__QBOT_1__": str(q_bot[1]), "__QBOT_2__": str(q_bot[2]), "__QBOT_3__": str(q_bot[3]),
        "__EQTOP_0__": str(eq_top_disp[0]), "__EQTOP_1__": str(eq_top_disp[1]), "__EQTOP_2__": str(eq_top_disp[2]), "__EQTOP_3__": str(eq_top_disp[3]),
        "__EQBOT_0__": str(eq_bot_disp[0]), "__EQBOT_1__": str(eq_bot_disp[1]), "__EQBOT_2__": str(eq_bot_disp[2]), "__EQBOT_3__": str(eq_bot_disp[3]),
        "__NITOP_0__": str(ni_top_disp[0]), "__NITOP_1__": str(ni_top_disp[1]), "__NITOP_2__": str(ni_top_disp[2]), "__NITOP_3__": str(ni_top_disp[3]),
        "__NIBOT_0__": str(ni_bot_disp[0]), "__NIBOT_1__": str(ni_bot_disp[1]), "__NIBOT_2__": str(ni_bot_disp[2]), "__NIBOT_3__": str(ni_bot_disp[3]),
        "__ROE_TRS__": roe_trs_html,
        "__YR0__": str(yr_cols[0]), "__YR1__": str(yr_cols[1]), "__YR2__": str(yr_cols[2]), "__YR3__": str(yr_cols[3]), "__YR4__": str(yr_cols[4]),
        "__DIV0__": str(div_vals_5y[0]), "__DIV1__": str(div_vals_5y[1]), "__DIV2__": str(div_vals_5y[2]), "__DIV3__": str(div_vals_5y[3]), "__DIV4__": str(div_vals_5y[4]),
        "__EPS0__": str(eps_vals_5y[0]), "__EPS1__": str(eps_vals_5y[1]), "__EPS2__": str(eps_vals_5y[2]), "__EPS3__": str(eps_vals_5y[3]), "__EPS4__": str(eps_vals_5y[4]),
        "__PAY0__": str(payout_cells[0]), "__PAY1__": str(payout_cells[1]), "__PAY2__": str(payout_cells[2]), "__PAY3__": str(payout_cells[3]), "__PAY4__": str(payout_cells[4]),
        "__GROWTH__": str(eps_growth_disp),
        "__EPS4Q__": str(left_band["disp"]),
        "__AVG_PAY__": str(avg_payout_5y),
        "__EST_EPS__": str(est_future_eps_disp),
        "__EVAL_BG__": str(eval_bg),
        "__EVAL_FG__": str(eval_fg),
        "__EVAL_TXT__": str(eval_text),
    }
    fig1_roe_html = _FIG1_ROE_HTML_TEMPLATE
    for _k_rep, _v_rep in _replacements.items():
        fig1_roe_html = fig1_roe_html.replace(_k_rep, _v_rep)
    components.html(fig1_roe_html, height=520, scrolling=True)


_FIG1_ROE_HTML_TEMPLATE = '''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #ffffff; font-family: 'Microsoft JhengHei', Arial, sans-serif; color: #111827; padding: 4px; }
  .wrap { border: 2px solid #60a5fa; background: #ffffff; }
  table { width: 100%; border-collapse: collapse; table-layout: fixed; text-align: center; font-size: 12.5px; }
  td { border: 1px solid #93c5fd; padding: 4px; }
  .b-left { background: #e0f2fe; font-weight: 900; }
  .b-right { background: #f0f9ff; color: #1d4ed8; font-weight: 900; text-decoration: underline; }
  .hdr { background: #f8fafc; font-weight: 900; }
  .qhdr { background: #f1f5f9; color: #334155; font-weight: 800; }
  .bval { background: #ffffff; color: #0284c7; font-weight: 800; }
  .roe-title { font-weight: 900; padding: 4px 10px; border-top: 2px solid #60a5fa; }
  .grid2 { display: grid; grid-template-columns: 42% 58%; }
</style>
</head>
<body>
  <div class="wrap">
    <table>
      <tr><td class="b-left" style="width:24%;">母公司股東權益合計</td><td class="b-right" colspan="4">資產負債簡表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QTOP_0__</td><td class="qhdr">__QTOP_1__</td><td class="qhdr">__QTOP_2__</td><td class="qhdr">__QTOP_3__</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">__EQTOP_0__</td><td class="bval">__EQTOP_1__</td><td class="bval">__EQTOP_2__</td><td class="bval">__EQTOP_3__</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QBOT_0__</td><td class="qhdr">__QBOT_1__</td><td class="qhdr">__QBOT_2__</td><td class="qhdr">__QBOT_3__</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">__EQBOT_0__</td><td class="bval">__EQBOT_1__</td><td class="bval">__EQBOT_2__</td><td class="bval">__EQBOT_3__</td></tr>
      <tr><td class="b-left">歸屬母公司淨利（損）</td><td class="b-right" colspan="4">綜合損益表季表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QTOP_0__</td><td class="qhdr">__QTOP_1__</td><td class="qhdr">__QTOP_2__</td><td class="qhdr">__QTOP_3__</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">__NITOP_0__</td><td class="bval">__NITOP_1__</td><td class="bval">__NITOP_2__</td><td class="bval">__NITOP_3__</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QBOT_0__</td><td class="qhdr">__QBOT_1__</td><td class="qhdr">__QBOT_2__</td><td class="qhdr">__QBOT_3__</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">__NIBOT_0__</td><td class="bval">__NIBOT_1__</td><td class="bval">__NIBOT_2__</td><td class="bval">__NIBOT_3__</td></tr>
    </table>
    <div class="roe-title">【ROE試算區】（成長率上限 30%｜年度與股利依抓取結果動態產生）</div>
    <div class="grid2">
      <table>
        <tr><td class="hdr">季度</td><td class="qhdr">近四季淨利</td><td class="qhdr">近四季均權益</td><td class="b-right">近四季ROE</td></tr>
        __ROE_TRS__
      </table>
      <table>
        <tr>
          <td class="hdr">年度</td>
          <td class="qhdr">__YR0__合計<br>股利</td><td class="qhdr">__YR1__合計<br>股利</td><td class="qhdr">__YR2__合計<br>股利</td><td class="qhdr">__YR3__合計<br>股利</td><td class="qhdr">__YR4__合計<br>股利</td>
        </tr>
        <tr><td class="b-right">股息</td><td>__DIV0__</td><td>__DIV1__</td><td>__DIV2__</td><td>__DIV3__</td><td>__DIV4__</td></tr>
        <tr><td class="b-right">查年度<br>EPS</td><td>__EPS0__</td><td>__EPS1__</td><td>__EPS2__</td><td>__EPS3__</td><td>__EPS4__</td></tr>
        <tr><td class="hdr">盈餘<br>分配率</td><td>__PAY0__</td><td>__PAY1__</td><td>__PAY2__</td><td>__PAY3__</td><td>__PAY4__</td></tr>
        <tr><td class="hdr">盈餘<br>成長率</td><td>__GROWTH__</td><td class="b-right">近4季<br>EPS</td><td>__EPS4Q__</td><td class="hdr">盈餘分配率<br>5年平均</td><td>__AVG_PAY__</td></tr>
        <tr><td style="background:#a5f3fc;font-weight:900;">預估未來<br>EPS</td><td class="bval">__EST_EPS__</td><td style="background:#fef3c7;font-weight:800;">EPS<br>成長率</td><td>__GROWTH__</td><td style="background:#a5f3fc;font-weight:900;">評價</td><td style="background:__EVAL_BG__;color:__EVAL_FG__;font-weight:900;">__EVAL_TXT__</td></tr>
      </table>
    </div>
  </div>
</body>
</html>'''
