import re
from datetime import datetime
from io import StringIO
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf


def _build_ssl_context():
    import ssl
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _fetch_json_url(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 8):
    import json
    import urllib.request
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
    return json.loads(raw)


def _parse_pos_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).replace(",", "").replace("%", "").replace("倍", "").replace("元", "").strip()
    if not s or s in ("-", "--", "N/A", "nan", "None", ""):
        return None
    try:
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _clean_code(val: Any) -> str:
    return str(val or "").strip().replace(".0", "")


def _extract_eps_row_from_df(df: Optional[pd.DataFrame]) -> Optional[pd.Series]:
    if df is None or df.empty:
        return None
    for idx in df.index:
        k = str(idx).lower()
        if "basic eps" in k or "diluted eps" in k or "eps" in k:
            row_s = pd.to_numeric(df.loc[idx], errors="coerce").dropna()
            if not row_s.empty:
                try:
                    row_s.index = pd.to_datetime(row_s.index)
                    row_s = row_s.sort_index()
                except Exception:
                    pass
                return row_s
    return None


@st.cache_data(ttl=900)
def fetch_raw_history(stock_id: str, timeframe: str = "日線", limit: int = 60) -> List[Dict[str, Any]]:
    clean_id = _clean_code(stock_id)
    if not clean_id:
        return []
    if clean_id == "99991":
        tickers = ["^TWII"]
    else:
        base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
        tickers = list(dict.fromkeys([
            f"{cand}{suf}"
            for cand in [clean_id, base_code]
            for suf in [".TW", ".TWO"]
        ]))
    period_str = "6mo" if int(limit) <= 120 else "1y"
    for tk in tickers:
        try:
            df = yf.Ticker(tk).history(period=period_str, interval="1d", auto_adjust=True)
            if df is not None and not df.empty and "Close" in df.columns:
                df = df.dropna(subset=["Close"]).tail(int(limit))
                out: List[Dict[str, Any]] = []
                for idx_dt, row_r in df.iterrows():
                    dt_str = pd.to_datetime(idx_dt).strftime("%Y/%m/%d")
                    out.append({
                        "date": dt_str,
                        "open": float(row_r.get("Open", row_r["Close"])),
                        "high": float(row_r.get("High", row_r["Close"])),
                        "low": float(row_r.get("Low", row_r["Close"])),
                        "close": float(row_r["Close"]),
                        "volume": float(row_r.get("Volume", 0.0)),
                    })
                if out:
                    return out
        except Exception:
            continue
    return []


def _fetch_tpex_pe_yield(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None
    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    urls = [
        "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis",
        "https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php?l=zh-tw&o=json",
    ]
    pe_found, yld_found = None, None
    for url in urls:
        try:
            data = _fetch_json_url(
                url,
                {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://www.tpex.org.tw/",
                },
            )
            if isinstance(data, list):
                for item in data:
                    item_code = str(
                        item.get("SecuritiesCompanyCode")
                        or item.get("Code")
                        or item.get("股票代號")
                        or ""
                    ).strip()
                    if item_code in (clean_id, code_4):
                        pe_raw = (
                            item.get("PriceEarningRatio")
                            or item.get("PEratio")
                            or item.get("本益比")
                        )
                        yld_raw = None
                        for yk in [
                            "DividendYield",
                            "CashDividendYield",
                            "Yield",
                            "殖利率(%)",
                            "現金殖利率(%)",
                            "現金殖利率",
                            "殖利率",
                        ]:
                            if yk in item and item.get(yk) not in (None, "", "-", "--"):
                                yld_raw = item.get(yk)
                                break
                        pe_v = _parse_pos_float(pe_raw)
                        if pe_v is not None and pe_v <= 0:
                            pe_v = None
                        yld_v = _parse_pos_float(yld_raw)
                        if yld_v is not None and yld_v < 0:
                            yld_v = None
                        if pe_found is None and pe_v is not None:
                            pe_found = pe_v
                        if yld_found is None and yld_v is not None:
                            yld_found = yld_v
                        if pe_found is not None and yld_found is not None:
                            return pe_found, yld_found
        except Exception:
            continue
    return pe_found, yld_found


def _fetch_twse_pe_yield(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None
    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    urls = [
        "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
        "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?response=json",
    ]
    for url in urls:
        try:
            data = _fetch_json_url(
                url, {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
            )
            if isinstance(data, list):
                for item in data:
                    if str(item.get("Code", "")).strip() in (clean_id, code_4):
                        pe_v = _parse_pos_float(item.get("PEratio"))
                        if pe_v is not None and pe_v <= 0:
                            pe_v = None
                        yld_v = _parse_pos_float(item.get("DividendYield"))
                        if yld_v is not None and yld_v < 0:
                            yld_v = None
                        if pe_v is not None or yld_v is not None:
                            return pe_v, yld_v
        except Exception:
            continue
    return None, None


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
        cleaned = [str(c).replace("　", "").strip() for c in r_cells if str(c).strip() != ""]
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


def _normalize_q_code(lbl: str) -> str:
    s = str(lbl or "").strip().upper()
    if not s:
        return ""
    m = re.search(r"(20\d\d)[./Q\-]?([1-4])Q?", s)
    if m:
        return f"{m.group(1)}.{m.group(2)}Q"
    m_roc = re.search(r"(\d{2,3})[./](03|06|09|12|1|2|3|4)", s)
    if m_roc:
        yr = int(m_roc.group(1))
        if yr < 1911:
            yr += 1911
        mo = int(m_roc.group(2))
        q = (mo - 1) // 3 + 1 if mo > 4 else mo
        return f"{yr}.{q}Q"
    return s


@st.cache_data(ttl=900)
def fetch_fubon_zcq_statement(stock_id):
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
    import urllib.request
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
        },
    )

    rows_cells = []
    try:
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")

        try:
            tables = pd.read_html(StringIO(html_txt))
            for tbl in tables:
                if tbl is None or tbl.empty or tbl.shape[1] < 2:
                    continue
                cand_rows = tbl.astype(str).values.tolist()
                flat_txt = " ".join(" ".join(r) for r in cand_rows[:15])
                if "期別" in flat_txt and ("營業收入" in flat_txt or "每股盈餘" in flat_txt):
                    rows_cells = cand_rows
                    break
        except Exception:
            rows_cells = []

        if not rows_cells:
            soup = BeautifulSoup(html_txt, "html.parser")
            for div_r in soup.select("div.table-row"):
                cells = [sp.get_text(" ", strip=True) for sp in div_r.select("span.table-cell")]
                if cells:
                    rows_cells.append(cells)
    except Exception as e:
        print(f"富邦 zcq_{clean_id}.djhtm 抓取失敗: {e}")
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
    ni_raw = pick_series(["歸屬母公司淨利（損）", "歸屬母公司淨利", "本期淨利", "合併總損益"])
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
        round((g / r) * 100.0, 2) if (g is not None and r is not None and r != 0) else None
        for g, r in zip(gp_asc, rev_asc)
    ]
    om_asc = [
        round((o / r) * 100.0, 2) if (o is not None and r is not None and r != 0) else None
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
def fetch_fubon_zcp_equity_and_div(stock_id: str) -> Dict[str, Any]:
    """
    抓取富邦資產負債簡表 (zcp) 股東權益與歷年股利發放紀錄；
    若富邦特定欄位缺漏，則以 yfinance 季報與股利做備援。
    """
    import urllib.request
    clean_id = str(stock_id).strip().replace(".0", "")
    res: Dict[str, Any] = {
        "eq_periods": [],
        "eq_m": [],
        "div_years": {},
    }
    if not clean_id or clean_id == "99991":
        return res

    url_zcp = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp/zcp_{clean_id}.djhtm"
    try:
        req = urllib.request.Request(
            url_zcp,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
            },
        )
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")

        tables = pd.read_html(StringIO(html_txt))
        for tbl in tables:
            if tbl is None or tbl.empty or tbl.shape[1] < 2:
                continue
            rows_cells = tbl.astype(str).values.tolist()
            flat_txt = " ".join(" ".join(r) for r in rows_cells[:15])
            if ("期別" in flat_txt or "股東權益總額" in flat_txt or "母公司股東權益" in flat_txt):
                rmap = _rows_to_quarter_map(rows_cells)
                p_cols = rmap.get("__PERIODS__", [])
                eq_vals = []
                for k_eq in [
                    "股東權益總額",
                    "母公司股東權益合計",
                    "股東權益合計",
                    "權益總計",
                    "股東權益",
                ]:
                    if k_eq in rmap:
                        eq_vals = [_parse_zcq_number(v) for v in rmap[k_eq]]
                        break
                    for lk, lv in rmap.items():
                        if lk != "__PERIODS__" and k_eq in lk:
                            eq_vals = [_parse_zcq_number(v) for v in lv]
                            break
                    if eq_vals:
                        break
                if eq_vals:
                    n_c = max(len(p_cols), len(eq_vals))
                    p_all = list(p_cols[:n_c]) if p_cols else [f"Q{i+1}" for i in range(n_c)]
                    e_all = list(eq_vals[:n_c]) + [None] * max(0, n_c - len(eq_vals))
                    res["eq_periods"] = list(reversed(p_all))
                    res["eq_m"] = list(reversed(e_all))
                    break
    except Exception as e:
        print(f"富邦 zcp_{clean_id}.djhtm 抓取失敗: {e}")

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    for tk in [f"{clean_id}.TW", f"{clean_id}.TWO", f"{base_code}.TW", f"{base_code}.TWO"]:
        try:
            t_obj = yf.Ticker(tk)
            if len([x for x in res["eq_m"] if x is not None]) < 8:
                q_bs = t_obj.quarterly_balance_sheet
                if q_bs is not None and not q_bs.empty:
                    eq_row_key = None
                    for idx_k in q_bs.index:
                        s_k = str(idx_k).lower()
                        if "stockholders equity" in s_k or "total equity" in s_k or "common stock equity" in s_k:
                            eq_row_key = idx_k
                            break
                    if eq_row_key is not None:
                        s_eq = pd.to_numeric(q_bs.loc[eq_row_key], errors="coerce").dropna()
                        if not s_eq.empty:
                            s_eq.index = pd.to_datetime(s_eq.index)
                            s_eq = s_eq.sort_index()
                            yf_periods = []
                            yf_eq_m = []
                            for dt_i, val_i in s_eq.items():
                                q_num = (int(dt_i.month) - 1) // 3 + 1
                                yf_periods.append(f"{dt_i.year}.{q_num}Q")
                                v_float = float(val_i)
                                yf_eq_m.append(round(v_float / 1e6, 0) if abs(v_float) > 1e7 else round(v_float, 0))
                            if len([v for v in yf_eq_m if v is not None]) >= len([v for v in res["eq_m"] if v is not None]):
                                res["eq_periods"] = yf_periods
                                res["eq_m"] = yf_eq_m

            if not res["div_years"]:
                divs = t_obj.dividends
                if divs is not None and len(divs) > 0:
                    div_s = pd.to_numeric(divs, errors="coerce").dropna()
                    if not div_s.empty:
                        div_s.index = pd.to_datetime(div_s.index)
                        yr_grp = div_s.groupby(div_s.index.year).sum()
                        for yr_k, dv_v in yr_grp.items():
                            res["div_years"][int(yr_k)] = round(float(dv_v), 2)

            if res["eq_m"] or res["div_years"]:
                break
        except Exception:
            continue

    return res


def _parse_eps_from_rows(rows_cells):
    quarter_headers = []
    for r_i in range(min(6, len(rows_cells))):
        row_vals = [str(v).strip() for v in rows_cells[r_i]]
        if any(("期別" in v) or ("Q" in v) or ("季" in v) for v in row_vals):
            quarter_headers = [v for v in row_vals[1:] if v and v != "期別"][:4]
            break

    for r_i in range(len(rows_cells)):
        row_vals = [str(v).strip() for v in rows_cells[r_i]]
        if not row_vals:
            continue
        row_name = row_vals[0].replace("　", "").strip()
        if any(k in row_name for k in ["基本每股盈餘", "每股盈餘", "EPS"]):
            vals = []
            headers_matched = []
            for c_i in range(1, min(5, len(row_vals))):
                v_num = _parse_pos_float(row_vals[c_i])
                if v_num is not None:
                    vals.append(float(v_num))
                    if c_i - 1 < len(quarter_headers):
                        headers_matched.append(quarter_headers[c_i - 1])
            if vals:
                q_lbls = (
                    headers_matched
                    if len(headers_matched) == len(vals)
                    else quarter_headers[: len(vals)]
                )
                return round(sum(vals[:4]), 2), round(vals[0], 2), q_lbls[:4], vals[:4]
    return None, None, [], []


def _fetch_fubon_4q_eps(stock_id):
    import urllib.request
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None, [], []

    url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{clean_id}.djhtm"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            raw_bytes = resp.read()
        html_txt = raw_bytes.decode("big5", errors="ignore")

        try:
            tables = pd.read_html(StringIO(html_txt))
            for tbl in tables:
                if tbl is None or tbl.empty or tbl.shape[1] < 2:
                    continue
                rows_cells = tbl.astype(str).values.tolist()
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(rows_cells)
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals
        except Exception:
            pass

        soup = BeautifulSoup(html_txt, "html.parser")
        div_rows = soup.select("div.table-row")
        if div_rows:
            rows_cells = []
            for dr in div_rows:
                cells = [sp.get_text(" ", strip=True) for sp in dr.select("span.table-cell")]
                if cells:
                    rows_cells.append(cells)
            if rows_cells:
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(rows_cells)
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals

    except Exception as e:
        print(f"富邦近4季EPS抓取失敗 ({clean_id}): {e}")
    return None, None, [], []


@st.cache_data(ttl=1800)
def _fetch_mops_listed_net_income_t():
    import urllib.request
    urls = [
        "https://mops.twse.com.tw/mops/web/t163sb04",
        "https://mops.twse.com.tw/mops/web/ajax_t163sb04",
    ]
    for u in urls:
        try:
            req = urllib.request.Request(
                u,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "Referer": "https://mops.twse.com.tw/",
                },
            )
            with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
                raw = resp.read()
            html_txt = raw.decode("big5", errors="ignore")
            if "稅後" not in html_txt and "淨利" not in html_txt:
                html_txt = raw.decode("utf-8", errors="ignore")
            nums = re.findall(r"[-+]?[0-9,]+(?:\.[0-9]+)?", html_txt)
            if len(nums) > 50 and ("稅後淨利" in html_txt or "本期淨利" in html_txt):
                return None, "MOPS 已回傳頁面（需依季別與單位確認彙總欄位）"
        except Exception:
            continue
    return None, "MOPS 連線或欄位需手動核對"


@st.cache_data(ttl=3600)
def fetch_mops_market_profit_status():
    val_t, note = _fetch_mops_listed_net_income_t()
    return {
        "profit_t": val_t,
        "status_note": note,
        "checked_at": datetime.today().strftime("%Y/%m/%d"),
    }


def fetch_stock_fundamentals(stock_id):
    result = {
        "pe_str": "--",
        "eps_str": "--",
        "eps_4q_str": "--",
        "yield_str": "--",
        "q_eps_dates": [],
        "q_eps_vals": [],
        "eps_4q_dates": [],
        "eps_4q_vals": [],
        "cash_div_dates": [],
        "cash_div_vals": [],
        "latest_cash_div": None,
        "fb_q_labels": [],
        "fb_q_vals": [],
    }
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return result

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    tickers = list(dict.fromkeys([
        f"{cand}{suf}"
        for cand in [clean_id, base_code]
        for suf in [".TW", ".TWO"]
    ]))

    info, last_price, q_inc, a_inc, divs = {}, None, None, None, None
    for tk in tickers:
        try:
            t = yf.Ticker(tk)
            tmp_info = t.info or {}
            tmp_price = (
                tmp_info.get("regularMarketPrice")
                or tmp_info.get("currentPrice")
                or tmp_info.get("previousClose")
            )
            tmp_q_inc = t.quarterly_income_stmt
            tmp_a_inc = t.income_stmt
            tmp_divs = t.dividends
            if tmp_price is None:
                h_tmp = t.history(period="5d", interval="1d", auto_adjust=True)
                if h_tmp is not None and not h_tmp.empty and "Close" in h_tmp.columns:
                    tmp_price = float(h_tmp["Close"].dropna().iloc[-1])
            if bool(tmp_info) or (tmp_q_inc is not None and not tmp_q_inc.empty) or tmp_price is not None:
                info, last_price, q_inc, a_inc, divs = tmp_info, tmp_price, tmp_q_inc, tmp_a_inc, tmp_divs
                break
        except Exception:
            continue

    single_eps, eps_4q = None, None
    q_row = _extract_eps_row_from_df(q_inc)
    if q_row is not None and not q_row.empty:
        vals = [float(v) for v in q_row.tolist()]
        single_eps = float(vals[-1])
        eps_4q = float(sum(vals[-4:])) if len(vals) >= 4 else float(sum(vals))

    fb_eps_4q, fb_latest_q, fb_q_labels, fb_q_vals = _fetch_fubon_4q_eps(clean_id)
    if fb_eps_4q is not None:
        eps_4q = fb_eps_4q
    if fb_latest_q is not None:
        single_eps = fb_latest_q

    twse_pe, twse_yield = _fetch_twse_pe_yield(clean_id)
    if twse_pe is None or twse_yield is None:
        tpex_pe, tpex_yield = _fetch_tpex_pe_yield(clean_id)
        if twse_pe is None:
            twse_pe = tpex_pe
        if twse_yield is None:
            twse_yield = tpex_yield

    pe_val = twse_pe
    if last_price is not None and eps_4q is not None and float(eps_4q) > 0:
        pe_val = float(last_price) / float(eps_4q)

    if pe_val is not None:
        result["pe_str"] = f"{pe_val:.2f}倍"
    if single_eps is not None:
        result["eps_str"] = f"{single_eps:.2f}元"
    if eps_4q is not None:
        result["eps_4q_str"] = f"{eps_4q:.2f}元"
    if twse_yield is not None:
        result["yield_str"] = f"{twse_yield:.2f}%"

    result.update({
        "fb_q_labels": fb_q_labels,
        "fb_q_vals": fb_q_vals,
    })
    return result


# ---------------------------------------------------------
# 5B. 基本面、ROE 試算與圖示整合模組
# ---------------------------------------------------------
def _series_with_fallback(vals: List[Any], fallback: List[float]) -> List[float]:
    safe_fb = [float(x) for x in fallback] if fallback else [0.0]
    if not vals:
        return list(safe_fb)
    out: List[float] = []
    for i, x in enumerate(vals):
        fb = safe_fb[i % len(safe_fb)]
        try:
            if x is None or str(x).strip() in {"", "--", "None", "nan", "N/A"}:
                out.append(fb)
            else:
                fv = float(str(x).replace(",", "").replace("%", "").strip())
                out.append(float(fv) if np.isfinite(fv) else fb)
        except Exception:
            out.append(fb)
    return out


def _fmt_q_label(raw_lbl: Any, default_lbl: str) -> str:
    s = str(raw_lbl or "").strip()
    return s if s else default_lbl


def calc_rolling_roe_pct(ni_list: List[float], eq_list: List[float]) -> Optional[float]:
    if len(ni_list) < 4 or len(eq_list) < 4:
        return None
    ni_4 = sum(ni_list[-4:])
    avg_eq_4 = sum(eq_list[-4:]) / 4.0
    if avg_eq_4 == 0:
        return None
    return (ni_4 / avg_eq_4) * 100.0


def cap_growth_rate_30(g_pct: float, cap: float = 30.0) -> float:
    return min(float(g_pct), float(cap))


def classify_valuation_tier(
    price: Optional[float], bands: Dict[str, float]
) -> Dict[str, Any]:
    cheap = bands.get("cheap")
    if price is None or not cheap or cheap <= 0:
        return {"tier": "資料不足", "color": "#64748B", "gap_to_cheap_pct": None}
    gap_pct = ((price - cheap) / cheap) * 100.0
    if price <= bands.get("special", cheap * 0.77):
        tier, color = "特價區", "#16A34A"
    elif price <= cheap:
        tier, color = "便宜區", "#2563EB"
    elif price <= bands.get("fair", cheap * 1.25):
        tier, color = "合理區", "#D97706"
    elif price <= bands.get("expensive", cheap * 1.50):
        tier, color = "昂貴區", "#EA580C"
    else:
        tier, color = "瘋狂區", "#DC2626"
    return {"tier": tier, "color": color, "gap_to_cheap_pct": gap_pct}


def _safe_call(func_name: str, *args: Any, default: Any = None, **kwargs: Any) -> Any:
    fn = globals().get(func_name)
    if callable(fn):
        try:
            return fn(*args, **kwargs)
        except Exception:
            return default
    return default


def render_fundamental_tab_stock(
    stock_id: str,
    stock_name: str,
    tab4_fund: Dict[str, Any],
    fb_eps4q: Optional[float],
    fb_q_labels: List[str],
    fb_q_vals: List[Any],
    hist_60: List[Dict[str, Any]],
) -> None:
    zcq_data = _safe_call("fetch_fubon_zcq_statement", stock_id, default={}) or {}
    if not isinstance(zcq_data, dict):
        zcq_data = {}

    zcp_data = _safe_call("fetch_fubon_zcp_equity_and_div", stock_id, default={}) or {}
    if not isinstance(zcp_data, dict):
        zcp_data = {}

    eps_4q_num = (
        _parse_pos_float(zcq_data.get("eps_4q_sum"))
        if zcq_data.get("eps_4q_sum") is not None
        else (
            fb_eps4q
            if fb_eps4q is not None
            else _parse_pos_float(tab4_fund.get("eps_4q_str"))
        )
    )

    latest_close_val: Optional[float] = None
    if hist_60:
        for item_h in reversed(hist_60):
            if isinstance(item_h, dict):
                c_tmp = _parse_pos_float(item_h.get("close"))
                if c_tmp is not None and c_tmp > 0:
                    latest_close_val = float(c_tmp)
                    break

    if latest_close_val is None:
        hist_5 = _safe_call("fetch_raw_history", stock_id, "日線", 5, default=[]) or []
        for item_h5 in reversed(hist_5):
            if isinstance(item_h5, dict):
                c_tmp5 = _parse_pos_float(item_h5.get("close"))
                if c_tmp5 is not None and c_tmp5 > 0:
                    latest_close_val = float(c_tmp5)
                    break

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"

    avg_pe_60d: Optional[float] = None
    base_date_str = datetime.today().strftime("%Y/%m/%d")
    if hist_60:
        last_item = hist_60[-1] if isinstance(hist_60[-1], dict) else {}
        base_date_str = str(last_item.get("date", base_date_str)).split(" ")[0]
        if eps_4q_num and eps_4q_num > 0:
            closes_60 = [
                v
                for v in (
                    _parse_pos_float(x.get("close"))
                    for x in hist_60
                    if isinstance(x, dict)
                )
                if v is not None
            ]
            if closes_60:
                avg_pe_60d = (sum(closes_60) / len(closes_60)) / eps_4q_num

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(tab4_fund.get("pe_str"))

    if eps_4q_num and eps_4q_num > 0 and avg_pe_60d and avg_pe_60d > 0:
        pe_0618 = avg_pe_60d * 0.618
        pe_0800 = avg_pe_60d * 0.800
        pe_1000 = avg_pe_60d * 1.000
        pe_1200 = avg_pe_60d * 1.200
        pe_1382 = avg_pe_60d * 1.382

        p_special = int(round(eps_4q_num * pe_0618))
        p_cheap = int(round(eps_4q_num * pe_0800))
        p_fair = int(round(eps_4q_num * pe_1000))
        p_exp = int(round(eps_4q_num * pe_1200))
        p_crazy = int(round(eps_4q_num * pe_1382))

        eps4q_disp = f"{eps_4q_num:.2f}"
        pe_cells = [
            f"{pe_0618:.2f}",
            f"{pe_0800:.2f}",
            f"{pe_1000:.2f}",
            f"{pe_1200:.2f}",
            f"{pe_1382:.2f}",
        ]
        pr_cells = [
            f"{p_special}",
            f"{p_cheap}",
            f"{p_fair}",
            f"{p_exp}",
            f"{p_crazy}",
        ]
        tier_info = classify_valuation_tier(
            latest_close_val,
            {
                "special": float(p_special),
                "cheap": float(p_cheap),
                "fair": float(p_fair),
                "expensive": float(p_exp),
                "crazy": float(p_crazy),
            },
        )
    else:
        eps4q_disp = f"{eps_4q_num:.2f}" if eps_4q_num is not None else "--"
        pe_cells = ["--", "--", "--", "--", "--"]
        pr_cells = ["--", "--", "--", "--", "--"]
        tier_info = {"tier": "資料不足", "color": "#64748B", "gap_to_cheap_pct": None}

    gap_str = (
        f"{tier_info['gap_to_cheap_pct']:+.2f}%"
        if tier_info["gap_to_cheap_pct"] is not None
        else "--"
    )
    yield_disp = str(tab4_fund.get("yield_str") or "--")

    raw_p_all = zcp_data.get("eq_periods") or zcq_data.get("periods") or []
    raw_eq_all = zcp_data.get("eq_m") or []
    raw_ni_all = zcq_data.get("ni_m") or []
    raw_eps_all = zcq_data.get("eps") or []
    div_years_map = zcp_data.get("div_years") or {}

    eq_map: Dict[str, float] = {}
    for idx_e, ep in enumerate(zcp_data.get("eq_periods") or []):
        nk = _normalize_q_code(ep)
        if nk and idx_e < len(raw_eq_all) and raw_eq_all[idx_e] is not None:
            eq_map[nk] = float(raw_eq_all[idx_e])

    q_records: List[Dict[str, Any]] = []
    zcq_periods = zcq_data.get("periods") or []
    if zcq_periods:
        for idx_p, zp in enumerate(zcq_periods):
            nk = _normalize_q_code(zp)
            disp_q = nk if nk else _fmt_q_label(zp, f"Q{idx_p+1}")
            ni_v = float(raw_ni_all[idx_p]) if idx_p < len(raw_ni_all) and raw_ni_all[idx_p] is not None else None
            eps_v = float(raw_eps_all[idx_p]) if idx_p < len(raw_eps_all) and raw_eps_all[idx_p] is not None else None
            eq_v = eq_map.get(nk)
            if eq_v is None and idx_p < len(raw_eq_all) and raw_eq_all[idx_p] is not None:
                eq_v = float(raw_eq_all[idx_p])
            q_records.append({"q_key": nk or disp_q, "q_disp": disp_q, "eq": eq_v, "ni": ni_v, "eps": eps_v})
    elif raw_p_all:
        for idx_p, ep in enumerate(raw_p_all):
            nk = _normalize_q_code(ep)
            disp_q = nk if nk else _fmt_q_label(ep, f"Q{idx_p+1}")
            eq_v = float(raw_eq_all[idx_p]) if idx_p < len(raw_eq_all) and raw_eq_all[idx_p] is not None else None
            q_records.append({"q_key": nk or disp_q, "q_disp": disp_q, "eq": eq_v, "ni": None, "eps": None})

    q_desc = list(reversed(q_records))

    def _fmt_num_or_dash(val: Optional[float], decimals: int = 0) -> str:
        if val is None or not np.isfinite(val):
            return "--"
        if decimals == 0:
            return f"{int(round(val)):,}"
        return f"{val:.{decimals}f}"

    top_4_recs = q_desc[:4]
    bot_4_recs = q_desc[4:8]

    q_top_lbls = [top_4_recs[i]["q_disp"] if i < len(top_4_recs) else "--" for i in range(4)]
    q_bot_lbls = [bot_4_recs[i]["q_disp"] if i < len(bot_4_recs) else "--" for i in range(4)]
    eq_top_strs = [_fmt_num_or_dash(top_4_recs[i]["eq"], 0) if i < len(top_4_recs) else "--" for i in range(4)]
    eq_bot_strs = [_fmt_num_or_dash(bot_4_recs[i]["eq"], 0) if i < len(bot_4_recs) else "--" for i in range(4)]
    ni_top_strs = [_fmt_num_or_dash(top_4_recs[i]["ni"], 0) if i < len(top_4_recs) else "--" for i in range(4)]
    ni_bot_strs = [_fmt_num_or_dash(bot_4_recs[i]["ni"], 0) if i < len(bot_4_recs) else "--" for i in range(4)]

    roe_rows_calc = []
    for r_idx in range(min(5, len(q_desc))):
        rec_cur = q_desc[r_idx]
        win_4 = q_desc[r_idx : r_idx + 4]
        ni_4_vals = [x["ni"] for x in win_4 if x["ni"] is not None and np.isfinite(x["ni"])]
        eq_4_vals = [x["eq"] for x in win_4 if x["eq"] is not None and np.isfinite(x["eq"])]
        num_4q = float(sum(ni_4_vals)) if len(ni_4_vals) >= 1 else None
        den_4q = float(sum(eq_4_vals) / len(eq_4_vals)) if len(eq_4_vals) >= 1 else None
        roe_4q = round((num_4q / den_4q) * 100.0, 2) if (num_4q is not None and den_4q is not None and den_4q != 0) else None
        roe_rows_calc.append((
            rec_cur["q_disp"],
            _fmt_num_or_dash(num_4q, 0),
            _fmt_num_or_dash(den_4q, 0),
            f"{roe_4q:.2f}" if roe_4q is not None else "--",
            roe_4q,
        ))
    while len(roe_rows_calc) < 5:
        roe_rows_calc.append(("--", "--", "--", "--", None))

    roe_trs_html = "".join(
        f"<tr>"
        f"<td class='f2-q-cell'>{rq}</td>"
        f"<td class='f2-num-cell'>{s_ni_str}</td>"
        f"<td class='f2-num-cell'>{a_eq_str}</td>"
        f"<td class='f2-roe-red'>{r_pct_str}</td>"
        f"</tr>"
        for rq, s_ni_str, a_eq_str, r_pct_str, _ in roe_rows_calc
    )

    yr_cols = [2026, 2025, 2024, 2023, 2022]
    div_strs = []
    annual_eps_vals = []
    for y_c in yr_cols:
        dv = div_years_map.get(y_c)
        div_strs.append(f"{float(dv):.2f}" if dv is not None else "--")
        y_q_eps = [x["eps"] for x in q_records if x["q_disp"].startswith(f"{y_c}.") and x["eps"] is not None]
        annual_eps_vals.append(round(float(sum(y_q_eps)), 2) if y_q_eps else None)

    ann_eps_strs = [f"{v:.2f}" if v is not None else "--" for v in annual_eps_vals]
    payout_strs = []
    for dv_s, a_eps in zip(div_strs, annual_eps_vals):
        try:
            dv_f = float(dv_s)
            payout_strs.append(f"{(dv_f / a_eps) * 100.0:.2f}%" if (a_eps is not None and a_eps != 0) else "--")
        except Exception:
            payout_strs.append("--")

    win4_newest = q_desc[:4]
    eps4_list = [x["eps"] for x in win4_newest if x["eps"] is not None]
    eps_4q_curr_val = round(float(sum(eps4_list)), 2) if eps4_list else (float(eps_4q_num) if eps_4q_num is not None else None)
    eps_4q_curr_str = f"{eps_4q_curr_val:.2f}" if eps_4q_curr_val is not None else "--"

    g_pct_val: Optional[float] = None
    if len(q_desc) >= 8:
        ni_curr_4 = sum(x["ni"] for x in q_desc[:4] if x["ni"] is not None)
        ni_prev_4 = sum(x["ni"] for x in q_desc[4:8] if x["ni"] is not None)
        if ni_prev_4 != 0:
            g_pct_val = round(((ni_curr_4 - ni_prev_4) / abs(ni_prev_4)) * 100.0, 2)
    elif annual_eps_vals[0] is not None and annual_eps_vals[1] is not None and annual_eps_vals[1] != 0:
        g_pct_val = round(((annual_eps_vals[0] - annual_eps_vals[1]) / abs(annual_eps_vals[1])) * 100.0, 2)

    g_pct_str = f"{g_pct_val:.2f}%" if g_pct_val is not None else "--"
    if eps_4q_curr_val is not None and g_pct_val is not None:
        g_capped_for_est = cap_growth_rate_30(g_pct_val, cap=30.0)
        est_future_eps_val: Optional[float] = round(eps_4q_curr_val * (1.0 + g_capped_for_est / 100.0), 2)
    elif eps_4q_curr_val is not None:
        est_future_eps_val = round(eps_4q_curr_val, 2)
    else:
        est_future_eps_val = None
    est_future_eps_str = f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"

    valid_payouts = [pv for ps in payout_strs if (pv := _parse_pos_float(ps)) is not None]
    avg_payout_5y_str = f"{sum(valid_payouts)/len(valid_payouts):.2f}%" if valid_payouts else "--"

    latest_roe_num = roe_rows_calc[0][4]
    eval_pass = (latest_roe_num is not None and latest_roe_num >= 15.0) and (g_pct_val is not None and g_pct_val > 0)
    eval_text = "符合標準" if eval_pass else "未達標準"
    eval_cls = "f2-eval-pass" if eval_pass else "f2-eval-fail"

    main_left, main_right = st.columns([1.15, 1.0])

    with main_left:
        rolling_pe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #f8fafc;
    font-family: 'Microsoft JhengHei', Arial, sans-serif;
    color: #0f172a;
    padding: 4px;
  }}
  .rpe-wrap {{
    background-color: #f8fafc;
    border: 1px solid #94a3b8;
    border-radius: 6px;
    padding: 6px 8px;
    color: #0f172a;
  }}
  .rpe-title {{
    font-size: 16px;
    font-weight: 900;
    color: #0e7490;
    margin-bottom: 5px;
    letter-spacing: 0.4px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .rpe-title span {{ color: #ec4899; }}
  .rpe-badge {{
    font-size: 11.5px;
    font-weight: 800;
    padding: 2px 7px;
    border-radius: 4px;
    color: #ffffff;
    background-color: {tier_info["color"]};
  }}
  .rpe-tbl {{
    width: 100%;
    border-collapse: collapse;
    text-align: center;
    table-layout: fixed;
    font-size: 12.5px;
    font-weight: 700;
  }}
  .rpe-tbl td {{
    border: 1px solid #cbd5e1;
    padding: 4px 3px;
    line-height: 1.25;
    white-space: nowrap;
  }}
  .rpe-top-lbl {{ background-color: #ffffff; color: #1e293b; }}
  .rpe-top-val {{ background-color: #ffffff; color: #0369a1; font-weight: 800; }}
  .rpe-hi-yellow {{ background-color: #ffff00; color: #000000; font-weight: 900; }}
  .rpe-peach {{ background-color: #fde8d7; color: #7c2d12; }}
  .rpe-white {{ background-color: #ffffff; color: #0f172a; font-size: 13.5px; font-weight: 800; }}
</style>
</head>
<body>
<div class="rpe-wrap">
  <div class="rpe-title">
    <div>近4季EPS*<span>滾動式</span>本益比</div>
    <div class="rpe-badge">{tier_info["tier"]}｜距便宜 {gap_str}</div>
  </div>
  <table class="rpe-tbl">
    <tr>
      <td class="rpe-top-lbl">股票</td>
      <td class="rpe-top-val">[{stock_id}] {stock_name}</td>
      <td class="rpe-top-lbl">收盤價</td>
      <td class="rpe-top-val">{close_disp}</td>
      <td class="rpe-top-lbl">基準日 {base_date_str}</td>
    </tr>
    <tr>
      <td class="rpe-hi-yellow">{latest_q_label}</td>
      <td class="rpe-top-lbl">近4季EPS</td>
      <td class="rpe-hi-yellow">{eps4q_disp}</td>
      <td class="rpe-top-lbl">殖利率</td>
      <td class="rpe-top-val">{yield_disp}</td>
    </tr>
    <tr>
      <td class="rpe-peach">0.618*</td>
      <td class="rpe-peach">0.8*</td>
      <td class="rpe-peach">近60日</td>
      <td class="rpe-peach">1.2*</td>
      <td class="rpe-peach">1.382*</td>
    </tr>
    <tr>
      <td class="rpe-peach">平均本益比</td>
      <td class="rpe-peach">平均本益比</td>
      <td class="rpe-peach">平均本益比</td>
      <td class="rpe-peach">平均本益比</td>
      <td class="rpe-peach">平均本益比</td>
    </tr>
    <tr>
      <td class="rpe-white">{pe_cells[0]}</td>
      <td class="rpe-white">{pe_cells[1]}</td>
      <td class="rpe-hi-yellow">{pe_cells[2]}</td>
      <td class="rpe-white">{pe_cells[3]}</td>
      <td class="rpe-white">{pe_cells[4]}</td>
    </tr>
    <tr>
      <td class="rpe-peach">特價</td>
      <td class="rpe-peach">便宜</td>
      <td class="rpe-peach">合理</td>
      <td class="rpe-peach">昂貴</td>
      <td class="rpe-peach">瘋狂</td>
    </tr>
    <tr>
      <td class="rpe-white">{pr_cells[0]}</td>
      <td class="rpe-white">{pr_cells[1]}</td>
      <td class="rpe-white">{pr_cells[2]}</td>
      <td class="rpe-white">{pr_cells[3]}</td>
      <td class="rpe-white">{pr_cells[4]}</td>
    </tr>
  </table>
</div>
</body>
</html>
"""
        components.html(rolling_pe_html, height=245, scrolling=False)

        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        st.markdown(
            f'<div style="background:#0f172a;border:1px solid #334155;border-radius:6px;padding:8px 12px;margin:6px 0 8px 0;color:#e2e8f0;font-size:13px;">'
            f'🔗 資料來源：富邦證券單季損益表 / 資產負債表 '
            f'<a href="{fubon_url}" target="_blank" rel="noopener noreferrer" style="color:#38bdf8;font-weight:700;">{fubon_url}</a>'
            f'</div>',
            unsafe_allow_html=True,
        )

        fig2_exact_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #ffffff;
    font-family: 'Microsoft JhengHei', 'PMingLiU', Arial, sans-serif;
    color: #111827;
    padding: 4px;
  }}
  .f2-master-wrap {{
    width: 100%;
    border: 2px solid #60a5fa;
    background-color: #ffffff;
  }}
  .f2-tbl {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    text-align: center;
  }}
  .f2-tbl td, .f2-tbl th {{
    border: 1px solid #93c5fd;
    padding: 5px 4px;
    vertical-align: middle;
    line-height: 1.25;
  }}
  .f2-banner-left {{
    background-color: #e0f2fe;
    color: #0f172a;
    font-size: 15px;
    font-weight: 900;
    letter-spacing: 0.5px;
  }}
  .f2-banner-right {{
    background-color: #f0f9ff;
    color: #1d4ed8;
    font-size: 16px;
    font-weight: 900;
    text-decoration: underline;
    letter-spacing: 2px;
  }}
  .f2-row-hdr {{ background-color: #f8fafc; color: #0f172a; font-size: 13px; font-weight: 900; }}
  .f2-q-hdr {{ background-color: #f1f5f9; color: #334155; font-size: 12.5px; font-weight: 800; }}
  .f2-blue-val {{ background-color: #ffffff; color: #0284c7; font-size: 14px; font-weight: 800; }}
  .f2-roe-bar {{
    background-color: #ffffff;
    color: #0f172a;
    font-size: 13.5px;
    font-weight: 900;
    text-align: left;
    padding: 4px 10px;
    border-top: 2px solid #60a5fa;
    border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 44% 56%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 11px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 12.5px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 13px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 13px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 14.5px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 12px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 13px; font-weight: 900; text-decoration: underline; }}
  .f2-muted-lbl {{ background-color: #f8fafc; color: #475569; font-size: 11.5px; font-weight: 800; }}
  .f2-dark-val {{ background-color: #ffffff; color: #0f172a; font-size: 13px; font-weight: 900; }}
  .f2-cyan-box {{ background-color: #a5f3fc; color: #0e7490; font-size: 12px; font-weight: 900; }}
  .f2-est-blue {{ background-color: #ffffff; color: #0284c7; font-size: 14px; font-weight: 900; }}
  .f2-beige-box {{ background-color: #fef3c7; color: #334155; font-size: 12px; font-weight: 800; }}
  .f2-eval-fail {{ background-color: #ffffff; color: #dc2626; font-size: 12.5px; font-weight: 900; }}
  .f2-eval-pass {{ background-color: #dcfce7; color: #15803d; font-size: 12.5px; font-weight: 900; }}
</style>
</head>
<body>
  <div class="f2-master-wrap">
    <table class="f2-tbl">
      <tr>
        <td class="f2-banner-left" style="width:24%;">母公司股東權益合計</td>
        <td class="f2-banner-right" colspan="4" style="width:76%;">資產負債簡表</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_top_lbls[0]}</td>
        <td class="f2-q-hdr">{q_top_lbls[1]}</td>
        <td class="f2-q-hdr">{q_top_lbls[2]}</td>
        <td class="f2-q-hdr">{q_top_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_top_strs[0]}</td>
        <td class="f2-blue-val">{eq_top_strs[1]}</td>
        <td class="f2-blue-val">{eq_top_strs[2]}</td>
        <td class="f2-blue-val">{eq_top_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_lbls[0]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[1]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[2]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_bot_strs[0]}</td>
        <td class="f2-blue-val">{eq_bot_strs[1]}</td>
        <td class="f2-blue-val">{eq_bot_strs[2]}</td>
        <td class="f2-blue-val">{eq_bot_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-banner-left">歸屬母公司淨利（損）</td>
        <td class="f2-banner-right" colspan="4">綜合損益表季表</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_top_lbls[0]}</td>
        <td class="f2-q-hdr">{q_top_lbls[1]}</td>
        <td class="f2-q-hdr">{q_top_lbls[2]}</td>
        <td class="f2-q-hdr">{q_top_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_top_strs[0]}</td>
        <td class="f2-blue-val">{ni_top_strs[1]}</td>
        <td class="f2-blue-val">{ni_top_strs[2]}</td>
        <td class="f2-blue-val">{ni_top_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_lbls[0]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[1]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[2]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_bot_strs[0]}</td>
        <td class="f2-blue-val">{ni_bot_strs[1]}</td>
        <td class="f2-blue-val">{ni_bot_strs[2]}</td>
        <td class="f2-blue-val">{ni_bot_strs[3]}</td>
      </tr>
    </table>

    <div class="f2-roe-bar">【ROE試算區】</div>

    <div class="f2-bottom-grid">
      <table class="f2-tbl">
        <tr>
          <td class="f2-q-cell" style="width:22%;">季度</td>
          <td class="f2-sub-hdr-sm" style="width:27%;">近四季單季<br>淨利合計 (分子)</td>
          <td class="f2-sub-hdr-sm" style="width:28%;">近四季平均<br>股東權益 (分母)</td>
          <td class="f2-sub-hdr-blue" style="width:23%;">近四季ROE</td>
        </tr>
        {roe_trs_html}
      </table>

      <table class="f2-tbl">
        <tr>
          <td class="f2-q-cell" style="width:17%;">年度</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[0]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[1]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[2]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[3]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[4]}合計<br>股利</td>
        </tr>
        <tr>
          <td class="f2-link-blue">股息</td>
          <td class="f2-dark-val">{div_strs[0]}</td>
          <td class="f2-dark-val">{div_strs[1]}</td>
          <td class="f2-dark-val">{div_strs[2]}</td>
          <td class="f2-dark-val">{div_strs[3]}</td>
          <td class="f2-dark-val">{div_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-link-blue">查年度<br>EPS</td>
          <td class="f2-dark-val">{ann_eps_strs[0]}</td>
          <td class="f2-dark-val">{ann_eps_strs[1]}</td>
          <td class="f2-dark-val">{ann_eps_strs[2]}</td>
          <td class="f2-dark-val">{ann_eps_strs[3]}</td>
          <td class="f2-dark-val">{ann_eps_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>分配率</td>
          <td class="f2-dark-val">{payout_strs[0]}</td>
          <td class="f2-dark-val">{payout_strs[1]}</td>
          <td class="f2-dark-val">{payout_strs[2]}</td>
          <td class="f2-dark-val">{payout_strs[3]}</td>
          <td class="f2-dark-val">{payout_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>成長率</td>
          <td class="f2-dark-val">{g_pct_str}</td>
          <td class="f2-link-blue">近4季<br>EPS</td>
          <td class="f2-dark-val">{eps_4q_curr_str}</td>
          <td class="f2-muted-lbl">盈餘分配率<br>5年平均</td>
          <td class="f2-dark-val">{avg_payout_5y_str}</td>
        </tr>
        <tr>
          <td class="f2-cyan-box">預估未來<br>EPS</td>
          <td class="f2-est-blue">{est_future_eps_str}</td>
          <td class="f2-beige-box">EPS<br>成長率</td>
          <td class="f2-dark-val">{g_pct_str}</td>
          <td class="f2-cyan-box">評價</td>
          <td class="{eval_cls}">{eval_text}</td>
        </tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
        components.html(fig2_exact_html, height=495, scrolling=True)

    with main_right:
        st.markdown(
            f'<p style="font-size:14px;font-weight:800;color:#38bdf8;margin:0 0 6px 0;">📊 右側財報與 ROE 圖表區｜[{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )

        chart_recs = list(reversed(q_desc[:8]))
        if chart_recs:
            c_quarters = [r["q_disp"] for r in chart_recs]
            c_eq = [float(r["eq"]) if r["eq"] is not None else np.nan for r in chart_recs]
            c_ni = [float(r["ni"]) if r["ni"] is not None else np.nan for r in chart_recs]
            c_eps = [float(r["eps"]) if r["eps"] is not None else np.nan for r in chart_recs]
            c_roe = []
            for idx_c in range(len(chart_recs)):
                w_slice = chart_recs[max(0, idx_c - 3) : idx_c + 1]
                ni_w = [x["ni"] for x in w_slice if x["ni"] is not None and np.isfinite(x["ni"])]
                eq_w = [x["eq"] for x in w_slice if x["eq"] is not None and np.isfinite(x["eq"])]
                if ni_w and eq_w and (sum(eq_w) / len(eq_w)) != 0:
                    c_roe.append(round((sum(ni_w) / (sum(eq_w) / len(eq_w))) * 100.0, 2))
                else:
                    c_roe.append(np.nan)
        else:
            c_quarters = ["2025.4Q", "2026.1Q", "2026.2Q", "2026.3Q"]
            c_eq = [376614.0, 386258.0, 396312.0, 366630.0]
            c_ni = [4925.0, 14255.0, 26753.0, 38833.0]
            c_eps = [0.85, 1.45, 2.20, 3.10]
            c_roe = [1.19, 4.81, 12.89, 22.22]

        fig_r1, (ax_r1_eq, ax_r1_ni) = plt.subplots(2, 1, figsize=(5.4, 3.3), sharex=True)
        fig_r1.patch.set_facecolor("#0f172a")
        for ax_item in (ax_r1_eq, ax_r1_ni):
            ax_item.set_facecolor("#0f172a")
            ax_item.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
            ax_item.grid(True, linestyle=":", color="#334155", alpha=0.6)

        x_idx_r = np.arange(len(c_quarters))
        eq_arr_r = np.array(c_eq, dtype=float)
        ax_r1_eq.plot(x_idx_r, eq_arr_r, marker="o", markersize=4, color="#38BDF8", linewidth=1.6, label="股東權益 (A)")
        for xi, yv in zip(x_idx_r, eq_arr_r):
            if np.isfinite(yv):
                ax_r1_eq.text(xi, yv, f"{int(round(yv)):,}", color="#BAE6FD", fontsize=6.8, ha="center", va="bottom")
        ax_r1_eq.set_title(f"[{stock_id}] {stock_name} 股東權益 (A) & 單季淨利 (B)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r1_eq.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")

        ni_arr_r = np.array(c_ni, dtype=float)
        ni_cols_r = ["#FF4444" if (np.isfinite(v) and v >= 0) else "#00E64D" for v in ni_arr_r]
        ax_r1_ni.bar(x_idx_r, np.nan_to_num(ni_arr_r, nan=0.0), width=0.52, color=ni_cols_r, alpha=0.88, label="單季淨利 (B)")
        for xi, yv in zip(x_idx_r, ni_arr_r):
            if np.isfinite(yv):
                ax_r1_ni.text(xi, yv, f"{int(round(yv)):,}", color="#F8FAFC", fontsize=6.8, ha="center", va="bottom" if yv >= 0 else "top")
        ax_r1_ni.axhline(0, color="#64748B", linewidth=0.8)
        ax_r1_ni.set_xticks(x_idx_r)
        ax_r1_ni.set_xticklabels(c_quarters, fontsize=7.5, color="#E2E8F0")
        ax_r1_ni.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r1.tight_layout(pad=0.35)
        st.pyplot(fig_r1, use_container_width=True)
        plt.close(fig_r1)

        fig_r2, ax_r2 = plt.subplots(figsize=(5.4, 2.25))
        fig_r2.patch.set_facecolor("#0f172a")
        ax_r2.set_facecolor("#0f172a")
        ax_r2.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
        ax_r2.grid(True, linestyle=":", color="#334155", alpha=0.6)

        roe_arr_r = np.array(c_roe, dtype=float)
        ax_r2.plot(x_idx_r, roe_arr_r, marker="D", markersize=4.5, color="#F87171", linewidth=1.7, label="近四季 ROE (%)")
        ax_r2.axhline(15.0, color="#FACC15", linestyle="--", linewidth=1.0, alpha=0.85, label="15% 優質 ROE 參考線")
        for xi, yv in zip(x_idx_r, roe_arr_r):
            if np.isfinite(yv):
                ax_r2.text(xi, yv, f"{yv:.2f}%", color="#FCA5A5", fontsize=7.0, ha="center", va="bottom")
        ax_r2.set_xticks(x_idx_r)
        ax_r2.set_xticklabels(c_quarters, fontsize=7.5, color="#E2E8F0")
        ax_r2.set_title("近四季 ROE 走勢 (%)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r2.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r2.tight_layout(pad=0.35)
        st.pyplot(fig_r2, use_container_width=True)
        plt.close(fig_r2)

        fig_r3, ax_r3 = plt.subplots(figsize=(5.4, 2.15))
        fig_r3.patch.set_facecolor("#0f172a")
        ax_r3.set_facecolor("#0f172a")
        ax_r3.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
        ax_r3.grid(True, linestyle=":", color="#334155", alpha=0.6)

        yr_lbls_asc = [str(y) for y in reversed(yr_cols)]
        div_asc_vals = [_parse_pos_float(s) or 0.0 for s in reversed(div_strs)]
        eps_asc_vals = [v if v is not None else 0.0 for v in reversed(annual_eps_vals)]
        x_yr = np.arange(len(yr_lbls_asc))
        w_bar = 0.36
        ax_r3.bar(x_yr - w_bar / 2, div_asc_vals, width=w_bar, color="#34D399", label="合計股利")
        ax_r3.bar(x_yr + w_bar / 2, eps_asc_vals, width=w_bar, color="#60A5FA", label="查年度 EPS")
        for xi, dv_n, ep_n in zip(x_yr, div_asc_vals, eps_asc_vals):
            if dv_n > 0:
                ax_r3.text(xi - w_bar / 2, dv_n, f"{dv_n:.2f}", color="#A7F3D0", fontsize=6.5, ha="center", va="bottom")
            if ep_n > 0:
                ax_r3.text(xi + w_bar / 2, ep_n, f"{ep_n:.2f}", color="#BFDBFE", fontsize=6.5, ha="center", va="bottom")
        ax_r3.set_xticks(x_yr)
        ax_r3.set_xticklabels(yr_lbls_asc, fontsize=7.5, color="#E2E8F0")
        ax_r3.set_title("歷年股利 vs. 查年度 EPS (元)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r3.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r3.tight_layout(pad=0.35)
        st.pyplot(fig_r3, use_container_width=True)
        plt.close(fig_r3)


def _render_original_market_index_valuation(stock_id: str, stock_name: str) -> None:
    """
    原版 app_3.py (APP.PY) 99991 加權指數：台股大盤企業價值估值線（五級估值 + 即時換算）
    """
    if "mkt_base_cap_t" not in st.session_state:
        st.session_state.mkt_base_cap_t = 157.0
    if "mkt_base_idx_pts" not in st.session_state:
        st.session_state.mkt_base_idx_pts = 48000.0
    if "mkt_est_profit_t" not in st.session_state:
        st.session_state.mkt_est_profit_t = 7.8

    _idx_hist = fetch_raw_history("99991", "日線", 5)
    _cur_idx_pts = None
    _cur_idx_date = datetime.today().strftime("%Y/%m/%d")
    if _idx_hist:
        try:
            _cur_idx_pts = float(_idx_hist[-1]["close"])
            _cur_idx_date = str(_idx_hist[-1].get("date", _cur_idx_date)).split(" ")[0]
        except Exception:
            _cur_idx_pts = None

    _m_left, _m_right = st.columns([1.25, 1.0])

    with _m_left:
        _c1, _c2, _c3, _c4 = st.columns([1.0, 1.0, 1.0, 0.8])
        with _c1:
            _cap_in = st.number_input(
                "基準市值(兆)",
                min_value=10.0,
                max_value=500.0,
                value=float(st.session_state.mkt_base_cap_t),
                step=1.0,
                format="%.1f",
                key="inp_mkt_base_cap",
            )
            st.session_state.mkt_base_cap_t = float(_cap_in)
        with _c2:
            _pts_in = st.number_input(
                "基準點位",
                min_value=5000.0,
                max_value=150000.0,
                value=float(st.session_state.mkt_base_idx_pts),
                step=500.0,
                format="%.0f",
                key="inp_mkt_base_pts",
            )
            st.session_state.mkt_base_idx_pts = float(_pts_in)
        with _c3:
            _pr_in = st.number_input(
                "全年淨利預估(兆)",
                min_value=0.5,
                max_value=50.0,
                value=float(st.session_state.mkt_est_profit_t),
                step=0.1,
                format="%.1f",
                key="inp_mkt_est_profit",
            )
            st.session_state.mkt_est_profit_t = float(_pr_in)
        with _c4:
            st.markdown("<div style='height:22px;'></div>", unsafe_allow_html=True)
            if st.button("🔄 重整", key="btn_refresh_mkt_pe", use_container_width=True):
                fetch_raw_history.clear()
                fetch_mops_market_profit_status.clear()
                st.rerun()

        _mops_info = fetch_mops_market_profit_status()
        if _mops_info.get("profit_t") is not None:
            st.session_state.mkt_est_profit_t = float(_mops_info["profit_t"])
            st.caption(f"🌐 公開資訊觀測站（MOPS）已更新：{st.session_state.mkt_est_profit_t:.2f} 兆元（{_mops_info.get('checked_at', '')}）")
        else:
            st.caption(f"ℹ️ 公開資訊觀測站（MOPS）已公布稅後淨利可至 MOPS「彙總報表」查核；目前使用設定值 {st.session_state.mkt_est_profit_t:.1f} 兆元（{_mops_info.get('status_note', '')}）")

        _base_cap = float(st.session_state.mkt_base_cap_t)
        _base_pts = float(st.session_state.mkt_base_idx_pts)
        _est_pr = float(st.session_state.mkt_est_profit_t)

        _ref_pts = _cur_idx_pts if (_cur_idx_pts and _cur_idx_pts > 0) else _base_pts
        _cur_cap = _base_cap * (_ref_pts / _base_pts) if _base_pts > 0 else _base_cap
        _cur_pe = (_cur_cap / _est_pr) if _est_pr > 0 else 0.0

        if _cur_pe < 12.5:
            _zone_name = "特價區 (10x)"
        elif _cur_pe < 17.5:
            _zone_name = "便宜區 (15x)"
        elif _cur_pe < 22.5:
            _zone_name = "合理區 (20x)"
        elif _cur_pe < 27.5:
            _zone_name = "昂貴區 (25x)"
        else:
            _zone_name = "瘋狂區 (30x)"

        _pe_mults = [10.0, 15.0, 20.0, 25.0, 30.0]
        _cap_cells = [f"{int(round(_est_pr * m))}" for m in _pe_mults]
        _exact_pts_cells = [
            f"{int(round(_base_pts * ((_est_pr * m) / _base_cap))):,}" if _base_cap > 0 else "--"
            for m in _pe_mults
        ]
        _approx_pts_cells = [
            f"{int(round((_base_pts * ((_est_pr * m) / _base_cap)) / 10.0) * 10):,}" if _base_cap > 0 else "--"
            for m in _pe_mults
        ]

        _mkt_pe_html = f"""
        <style>
          .mkt-wrap {{
            background-color: #f8fafc;
            border: 1px solid #94a3b8;
            border-radius: 6px;
            padding: 8px 10px;
            font-family: 'Microsoft JhengHei', Arial, sans-serif;
            color: #0f172a;
            margin-top: 4px;
            margin-bottom: 6px;
          }}
          .mkt-title {{
            font-size: 17px;
            font-weight: 900;
            color: #0e7490;
            margin-bottom: 6px;
            letter-spacing: 0.4px;
          }}
          .mkt-title span {{
            color: #ec4899;
          }}
          .mkt-tbl {{
            width: 100%;
            border-collapse: collapse;
            text-align: center;
            table-layout: fixed;
            font-size: 13px;
            font-weight: 700;
          }}
          .mkt-tbl td {{
            border: 1px solid #cbd5e1;
            padding: 5px 4px;
            white-space: nowrap;
          }}
          .mkt-top-lbl {{
            background-color: #ffffff;
            color: #1e293b;
          }}
          .mkt-top-val {{
            background-color: #ffffff;
            color: #0369a1;
            font-weight: 800;
          }}
          .mkt-hi-yellow {{
            background-color: #ffff00 !important;
            color: #000000 !important;
            font-weight: 900 !important;
          }}
          .mkt-peach {{
            background-color: #fde8d7;
            color: #7c2d12;
          }}
          .mkt-white {{
            background-color: #ffffff;
            color: #0f172a;
            font-size: 13.5px;
            font-weight: 800;
          }}
        </style>
        <div class="mkt-wrap">
          <div class="mkt-title">台股大盤企業價值估值線｜<span>預估本益比推算</span></div>
          <table class="mkt-tbl">
            <tr>
              <td class="mkt-top-lbl">指數</td>
              <td class="mkt-top-val">[{stock_id}] {stock_name}</td>
              <td class="mkt-top-lbl">基準日</td>
              <td class="mkt-hi-yellow" colspan="2">{_cur_idx_date}</td>
            </tr>
            <tr>
              <td class="mkt-top-lbl">現點/推估市值</td>
              <td class="mkt-top-val">{_ref_pts:,.0f} / {_cur_cap:.1f}兆</td>
              <td class="mkt-top-lbl">預估P/E</td>
              <td class="mkt-hi-yellow">{_cur_pe:.2f}倍</td>
              <td class="mkt-top-val">{_zone_name}</td>
            </tr>
            <tr>
              <td class="mkt-peach">10.0x</td>
              <td class="mkt-peach">15.0x</td>
              <td class="mkt-peach">20.0x</td>
              <td class="mkt-peach">25.0x</td>
              <td class="mkt-peach">30.0x</td>
            </tr>
            <tr>
              <td class="mkt-peach">特價</td>
              <td class="mkt-peach">便宜</td>
              <td class="mkt-peach">合理</td>
              <td class="mkt-peach">昂貴</td>
              <td class="mkt-peach">瘋狂</td>
            </tr>
            <tr>
              <td class="mkt-white">{_cap_cells[0]}兆</td>
              <td class="mkt-white">{_cap_cells[1]}兆</td>
              <td class="mkt-hi-yellow">{_cap_cells[2]}兆</td>
              <td class="mkt-white">{_cap_cells[3]}兆</td>
              <td class="mkt-white">{_cap_cells[4]}兆</td>
            </tr>
            <tr>
              <td class="mkt-peach">精確點位</td>
              <td class="mkt-peach">精確點位</td>
              <td class="mkt-peach">精確點位</td>
              <td class="mkt-peach">精確點位</td>
              <td class="mkt-peach">精確點位</td>
            </tr>
            <tr>
              <td class="mkt-white">{_exact_pts_cells[0]}</td>
              <td class="mkt-white">{_exact_pts_cells[1]}</td>
              <td class="mkt-hi-yellow">{_exact_pts_cells[2]}</td>
              <td class="mkt-white">{_exact_pts_cells[3]}</td>
              <td class="mkt-white">{_exact_pts_cells[4]}</td>
            </tr>
            <tr>
              <td class="mkt-top-lbl">概數點位</td>
              <td class="mkt-top-val">{_approx_pts_cells[0]}</td>
              <td class="mkt-top-val">{_approx_pts_cells[1]}</td>
              <td class="mkt-top-val">{_approx_pts_cells[2]}</td>
              <td class="mkt-top-val">{_approx_pts_cells[3]}</td>
            </tr>
          </table>
        </div>
        """
        st.markdown(_mkt_pe_html, unsafe_allow_html=True)

    with _m_right:
        st.markdown(
            f'<p class="sub-header-14" style="margin-top:0px !important;">📊 大盤估值說明與查詢管道 ｜ [{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            * **上市股票總市值（預設 157 兆元）**：隨指數漲跌變動，可至 **TWSE 證交所**「交易資訊 > 統計報表 > 市值週報」或 **財經M平方** 查詢。
            * **全年稅後淨利（預設 7.8 兆元）**：屬券商投顧法人預估值；已公布實際獲利可至 **公開資訊觀測站（MOPS）**「彙總報表」或 **金管會** 每季營運情形新聞稿查核。
            * **五級估值公式**：`對應總市值 = 預估全年淨利 × 倍數`；`對應指數 = 基準點位 × (對應總市值 ÷ 基準市值)`，每 5 倍本益比約等距遞增（預設約 11,923 點）。
            """
        )


def render_fundamental_tab_router(
    stock_id: str = "99991",
    stock_name: str = "加權指數",
) -> None:
    import traceback
    try:
        sid = str(stock_id or "99991").strip()
        sname = str(stock_name or ("加權指數" if sid == "99991" else sid)).strip()
        _is_market_index = _clean_code(sid) == "99991" or sid == "99991"

        if _is_market_index:
            _render_original_market_index_valuation(stock_id=sid, stock_name=sname)
        else:
            tab4_fund = _safe_call("fetch_stock_fundamentals", sid, default={}) or {}
            if not isinstance(tab4_fund, dict):
                tab4_fund = {}
            fb_eps4q = _parse_pos_float(tab4_fund.get("eps_4q_str"))
            fb_q_labels = tab4_fund.get("fb_q_labels") or []
            fb_q_vals = tab4_fund.get("fb_q_vals") or []
            hist_60 = _safe_call("fetch_raw_history", sid, "日線", 60, default=[]) or []

            render_fundamental_tab_stock(
                stock_id=sid,
                stock_name=sname,
                tab4_fund=tab4_fund,
                fb_eps4q=fb_eps4q,
                fb_q_labels=fb_q_labels if isinstance(fb_q_labels, list) else [],
                fb_q_vals=fb_q_vals if isinstance(fb_q_vals, list) else [],
                hist_60=hist_60 if isinstance(hist_60, list) else [],
            )
    except Exception as exc:
        st.error(f"⚠️ 基本面與圖表分頁執行發生例外：{exc}")
        with st.expander("查看詳細錯誤追蹤（Traceback）", expanded=False):
            st.code(traceback.format_exc(), language="python")


# ---------------------------------------------------------
# 6. 頂部導航與模式切換
# ---------------------------------------------------------
stock_options = ["99991 加權指數", "2330 台積電", "2317 鴻海", "2454 聯發科"]

if "selected_index" not in st.session_state:
    st.session_state.selected_index = 0
if "stock_select_version" not in st.session_state:
    st.session_state.stock_select_version = 0
if "app_mode_state" not in st.session_state:
    st.session_state.app_mode_state = "📊 基本面與圖表"

top_cols = st.columns([2.0, 1.2, 1.2, 1.2, 1.4])
with top_cols[0]:
    if st.session_state.selected_index >= len(stock_options):
        st.session_state.selected_index = 0
    selected_stock = st.selectbox(
        "股票選單",
        stock_options,
        index=st.session_state.selected_index,
        label_visibility="collapsed",
        key=f"stock_select_box_top_{st.session_state.stock_select_version}",
    )
    stock_parts = selected_stock.split()
    stock_id = stock_parts[0]
    stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

nav_items = [
    ("📈 個股籌碼圖表", "top_go_chart", 1),
    ("⚡ 9大策略選股", "top_go_strat", 2),
    ("📋 大戶總表", "top_go_table", 3),
    ("📊 基本面與圖表", "top_go_fund", 4),
]
for nav_label, nav_key, col_idx in nav_items:
    with top_cols[col_idx]:
        if st.button(nav_label, use_container_width=True, key=nav_key):
            st.session_state.app_mode_state = nav_label
            st.rerun()

app_mode = st.session_state.app_mode_state
if app_mode != "📈 個股籌碼圖表":
    st.markdown(
        """
        <style>
            html, body, [data-testid="stAppViewContainer"], .main, .block-container,
            [data-testid="stMainBlockContainer"], section.main {
                height: auto !important;
                min-height: 100vh !important;
                max-height: none !important;
                overflow-y: auto !important;
                overflow-x: hidden !important;
            }
            .block-container { padding-bottom: 2.5rem !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )

if app_mode == "📊 基本面與圖表":
    st.markdown(
        f'<p class="sub-header-14">📊 基本面與圖表｜[{stock_id}] {stock_name}</p>',
        unsafe_allow_html=True,
    )
    render_fundamental_tab_router(stock_id=stock_id, stock_name=stock_name)
else:
    st.info(f"目前切換至「{app_mode}」，請點選「📊 基本面與圖表」查看圖 1 財報／ROE 試算表與右側圖表。")
