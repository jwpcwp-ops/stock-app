from datetime import datetime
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
        "div_map": {},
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
    div_map = {}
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
        for td in BeautifulSoup(r_d.text, "lxml").find_all("td", class_="t3n0"):
            yr_txt = td.get_text(strip=True)
            if yr_txt:
                vt = td.find_next_sibling("td", class_="t3n1")
                if vt:
                    div_map[yr_txt] = _clean_num_fubon(vt.get_text())
    except Exception:
        pass

    try:
        r_yr = sess.get(
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcqa/zcqa_{cid}.djhtm",
            verify=False,
            timeout=10,
        )
        r_yr.encoding = "big5"
        y_lb = BeautifulSoup(r_yr.text, "lxml").find(
            "span", string="每股盈餘－完全稀釋"
        )
        if y_lb and y_lb.find_parent():
            eps_y_list = [
                c.get_text(strip=True)
                for c in y_lb.find_parent().find_all("span", class_="table-cell")
                if "每股盈餘" not in c.get_text()
            ]
    except Exception:
        pass

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_map": div_map,
        "eps_y_list": eps_y_list,
    }


def _build_pe_card_html(
    title_html,
    stock_id,
    stock_name,
    close_disp,
    base_date_str,
    period_tag,
    eps_label,
    eps_disp,
    yield_disp,
    pe_cells,
    pr_cells,
    tier_info,
    gap_str,
    accent_color="#0e7490",
):
    tier_color = tier_info["color"]
    tier_name = tier_info["tier"]
    return (
        '<div style="background-color:#f8fafc;border:1px solid #94a3b8;'
        'border-radius:6px;padding:6px 8px;font-family:\'Microsoft JhengHei\',Arial,sans-serif;'
        'color:#0f172a;margin-bottom:6px;">'
        f'<div style="font-size:15px;font-weight:900;color:{accent_color};'
        'margin-bottom:5px;display:flex;justify-content:space-between;align-items:center;gap:6px;">'
        f"<div>{title_html}</div>"
        f'<div style="font-size:11px;font-weight:800;padding:1px 7px;border-radius:4px;'
        f'color:#ffffff;background-color:{tier_color};white-space:nowrap;">'
        f"{tier_name}｜距便宜 {gap_str}</div>"
        "</div>"
        '<table style="width:100%;border-collapse:collapse;text-align:center;'
        'table-layout:fixed;font-size:12px;font-weight:700;">'
        "<tr>"
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#1e293b;">股票</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0369a1;font-weight:800;">[{stock_id}] {stock_name}</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#1e293b;">收盤價</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0369a1;font-weight:800;">{close_disp}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#1e293b;">基準日 {base_date_str}</td>'
        "</tr>"
        "<tr>"
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffff00;color:#000000;font-weight:900;">{period_tag}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#1e293b;">{eps_label}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffff00;color:#000000;font-weight:900;">{eps_disp}</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#1e293b;">殖利率</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0369a1;font-weight:800;">{yield_disp}</td>'
        "</tr>"
        "<tr>"
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">0.618*</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">0.8*</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">近60日</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">1.2*</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">1.382*</td>'
        "</tr>"
        "<tr>"
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">平均本益比</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">平均本益比</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">平均本益比</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">平均本益比</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">平均本益比</td>'
        "</tr>"
        "<tr>"
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pe_cells[0]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pe_cells[1]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffff00;color:#000000;font-weight:900;">{pe_cells[2]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pe_cells[3]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pe_cells[4]}</td>'
        "</tr>"
        "<tr>"
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">特價</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">便宜</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">合理</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">昂貴</td>'
        '<td style="border:1px solid #cbd5e1;padding:3px;background:#fde8d7;color:#7c2d12;">瘋狂</td>'
        "</tr>"
        "<tr>"
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pr_cells[0]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pr_cells[1]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pr_cells[2]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pr_cells[3]}</td>'
        f'<td style="border:1px solid #cbd5e1;padding:3px;background:#ffffff;color:#0f172a;font-weight:800;">{pr_cells[4]}</td>'
        "</tr>"
        "</table></div>"
    )


def _calc_band_from_eps(eps_num, avg_pe_60d, latest_close_val):
    empty_b = {
        "disp": "--",
        "pe_cells": ["--"] * 5,
        "pr_cells": ["--"] * 5,
        "tier_info": {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None},
        "gap_str": "--",
    }
    if not (eps_num and eps_num > 0 and avg_pe_60d and avg_pe_60d > 0):
        return empty_b

    mults = [0.618, 0.800, 1.000, 1.200, 1.382]
    pe_list = [avg_pe_60d * m for m in mults]
    pr_list = [int(round(eps_num * p)) for p in pe_list]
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
        "disp": f"{eps_num:.2f}",
        "pe_cells": [f"{p:.2f}" for p in pe_list],
        "pr_cells": [f"{pr}" for pr in pr_list],
        "tier_info": t_info,
        "gap_str": gap_s,
    }


def render_fundamental_tab_stock(
    stock_id,
    stock_name,
    tab4_fund,
    fb_eps4q,
    fb_q_labels,
    fb_q_vals,
    hist_60,
):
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
        str(
            hist_60[-1].get("date", datetime.today().strftime("%Y/%m/%d"))
        ).split(" ")[0]
        if hist_60
        else datetime.today().strftime("%Y/%m/%d")
    )

    avg_pe_60d = None
    if hist_60 and eps_4q_num and eps_4q_num > 0:
        closes_60 = [float(x["close"]) for x in hist_60 if x.get("close")]
        if closes_60:
            avg_pe_60d = (sum(closes_60) / len(closes_60)) / eps_4q_num
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(
            str(tab4_fund.get("pe_str", "")).replace("倍", "")
        )

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )

    _fb_fig1 = _fetch_fubon_fig1_bundle_cached(stock_id)
    _p8 = _fb_fig1.get("periods_8") or []
    _eq8 = [_clean_num_fubon(x) for x in (_fb_fig1.get("equity_8") or [])[:8]]
    while len(_eq8) < 8:
        _eq8.append(0.0)
    _ni8 = [_clean_num_fubon(x) for x in (_fb_fig1.get("ni_8") or [])[:8]]
    while len(_ni8) < 8:
        _ni8.append(0.0)
    _dmap = _fb_fig1.get("div_map") or {}
    _epsy = _fb_fig1.get("eps_y_list") or []

    yr_cols = ["2026", "2025", "2024", "2023", "2022"]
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

    left_band = _calc_band_from_eps(eps_4q_num, avg_pe_60d, latest_close_val)
    right_band = _calc_band_from_eps(
        est_future_eps_num, avg_pe_60d, latest_close_val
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
                period_tag=latest_q_label,
                eps_label="近4季EPS",
                eps_disp=left_band["disp"],
                yield_disp=yield_disp,
                pe_cells=left_band["pe_cells"],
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
                period_tag=latest_q_label,
                eps_label="預估未來EPS",
                eps_disp=right_band["disp"],
                yield_disp=yield_disp,
                pe_cells=right_band["pe_cells"],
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
    st.markdown(
        '<div style="background:#0f172a;border:1px solid #334155;border-radius:6px;'
        'padding:6px 10px;margin-bottom:8px;color:#e2e8f0;font-size:12.5px;">'
        "🔗 資料來源：富邦證券單季損益表 "
        f'<a href="{fubon_url}" target="_blank" rel="noopener noreferrer" style="color:#38bdf8;">{fubon_url}</a>'
        "</div>",
        unsafe_allow_html=True,
    )

    q_top = [
        _p8[i] if i < len(_p8) else fq
        for i, fq in enumerate(["2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q"])
    ]
    q_bot = [
        _p8[4 + i] if (4 + i) < len(_p8) else fq
        for i, fq in enumerate(["2025.2Q", "2025.1Q", "2024.4Q", "2024.3Q"])
    ]
    eq_top = [int(round(_eq8[i])) for i in range(4)]
    eq_bot = [int(round(_eq8[4 + i])) for i in range(4)]
    ni_top = [int(round(_ni8[i])) for i in range(4)]
    ni_bot = [int(round(_ni8[4 + i])) for i in range(4)]

    roe_rows_calc = []
    for idx_r in range(5):
        if idx_r + 3 < 8:
            q_lbl = _p8[idx_r] if idx_r < len(_p8) else f"近第{idx_r+1}季"
            s_ni4 = int(round(sum(_ni8[idx_r : idx_r + 4])))
            avg_eq4 = sum(_eq8[idx_r : idx_r + 4]) / 4.0
            r_pct = (
                round((s_ni4 / avg_eq4) * 100.0, 2) if avg_eq4 != 0 else 0.0
            )
            roe_rows_calc.append((q_lbl, s_ni4, int(round(avg_eq4)), r_pct))

    roe_trs_html = "".join(
        "<tr>"
        f"<td style='border:1px solid #93c5fd;padding:4px;background:#f8fafc;font-weight:900;'>{rq}</td>"
        f"<td style='border:1px solid #93c5fd;padding:4px;background:#ffffff;'>{s_ni:,}</td>"
        f"<td style='border:1px solid #93c5fd;padding:4px;background:#ffffff;'>{a_eq:,}</td>"
        f"<td style='border:1px solid #93c5fd;padding:4px;background:#ffffff;color:#dc2626;font-weight:900;'>{r_pct:.2f}</td>"
        "</tr>"
        for rq, s_ni, a_eq, r_pct in roe_rows_calc
    )

    div_vals_5y = [
        f"{_clean_num_fubon(_dmap.get(y, 0.0)):.2f}" for y in yr_cols
    ]
    eps_vals_5y = [
        f"{_clean_num_fubon(_epsy[i]):.2f}" if i < len(_epsy) else "--"
        for i in range(5)
    ]

    payout_nums, payout_cells = [], []
    for y_idx in range(5):
        d_num = _clean_num_fubon(_dmap.get(yr_cols[y_idx], 0.0))
        e_num = (
            _clean_num_fubon(_epsy[y_idx]) if y_idx < len(_epsy) else 0.0
        )
        if e_num > 0:
            p_val = round((d_num / e_num) * 100.0, 2)
            payout_nums.append(p_val)
            payout_cells.append(f"{p_val:.2f}%")
        else:
            payout_cells.append("--")

    avg_payout_5y = (
        f"{(sum(payout_nums) / len(payout_nums)):.2f}%"
        if payout_nums
        else "--"
    )
    est_future_eps_disp = (
        f"{est_future_eps_num:.2f}"
        if est_future_eps_num is not None
        else "--"
    )
    top_roe = roe_rows_calc[0][3] if roe_rows_calc else 0.0
    eval_pass = (top_roe >= 15.0) and (capped_growth > 0)
    eval_text = "符合標準" if eval_pass else "未達標準"
    eval_bg = "#dcfce7" if eval_pass else "#ffffff"
    eval_fg = "#15803d" if eval_pass else "#dc2626"

    fig1_roe_html = """<!DOCTYPE html>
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
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QT0__</td><td class="qhdr">__QT1__</td><td class="qhdr">__QT2__</td><td class="qhdr">__QT3__</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">__EQT0__</td><td class="bval">__EQT1__</td><td class="bval">__EQT2__</td><td class="bval">__EQT3__</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QB0__</td><td class="qhdr">__QB1__</td><td class="qhdr">__QB2__</td><td class="qhdr">__QB3__</td></tr>
      <tr><td class="hdr">股東權益 (A)</td><td class="bval">__EQB0__</td><td class="bval">__EQB1__</td><td class="bval">__EQB2__</td><td class="bval">__EQB3__</td></tr>
      <tr><td class="b-left">歸屬母公司淨利（損）</td><td class="b-right" colspan="4">綜合損益表季表</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QT0__</td><td class="qhdr">__QT1__</td><td class="qhdr">__QT2__</td><td class="qhdr">__QT3__</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">__NIT0__</td><td class="bval">__NIT1__</td><td class="bval">__NIT2__</td><td class="bval">__NIT3__</td></tr>
      <tr><td class="hdr">項目 / 季度</td><td class="qhdr">__QB0__</td><td class="qhdr">__QB1__</td><td class="qhdr">__QB2__</td><td class="qhdr">__QB3__</td></tr>
      <tr><td class="hdr">單季淨利 (B)</td><td class="bval">__NIB0__</td><td class="bval">__NIB1__</td><td class="bval">__NIB2__</td><td class="bval">__NIB3__</td></tr>
    </table>
    <div class="roe-title">【ROE試算區】（成長率上限 30%）</div>
    <div class="grid2">
      <table>
        <tr><td class="hdr">季度</td><td class="qhdr">近四季淨利</td><td class="qhdr">近四季均權益</td><td class="b-right">近四季ROE</td></tr>
        __ROE_TRS__
      </table>
      <table>
        <tr>
          <td class="hdr">年度</td>
          <td class="qhdr">__Y0__股利</td><td class="qhdr">__Y1__股利</td><td class="qhdr">__Y2__股利</td><td class="qhdr">__Y3__股利</td><td class="qhdr">__Y4__股利</td>
        </tr>
        <tr><td class="b-right">股息</td><td>__DIV0__</td><td>__DIV1__</td><td>__DIV2__</td><td>__DIV3__</td><td>__DIV4__</td></tr>
        <tr><td class="b-right">EPS</td><td>__EPS0__</td><td>__EPS1__</td><td>__EPS2__</td><td>__EPS3__</td><td>__EPS4__</td></tr>
        <tr><td class="hdr">分配率</td><td>__PAY0__</td><td>__PAY1__</td><td>__PAY2__</td><td>__PAY3__</td><td>__PAY4__</td></tr>
        <tr><td class="hdr">成長率</td><td>__GRW__</td><td class="b-right">近4季EPS</td><td>__EPS4Q__</td><td class="hdr">5年均配</td><td>__AVGPAY__</td></tr>
        <tr><td style="background:#a5f3fc;font-weight:900;">預估EPS</td><td class="bval">__ESTEPS__</td><td style="background:#fef3c7;font-weight:800;">成長率</td><td>__GRW__</td><td style="background:#a5f3fc;font-weight:900;">評價</td><td style="background:__EVALBG__;color:__EVALFG__;font-weight:900;">__EVALTXT__</td></tr>
      </table>
    </div>
  </div>
</body>
</html>"""

    replacements = {
        "__QT0__": str(q_top[0]),
        "__QT1__": str(q_top[1]),
        "__QT2__": str(q_top[2]),
        "__QT3__": str(q_top[3]),
        "__QB0__": str(q_bot[0]),
        "__QB1__": str(q_bot[1]),
        "__QB2__": str(q_bot[2]),
        "__QB3__": str(q_bot[3]),
        "__EQT0__": f"{eq_top[0]:,}",
        "__EQT1__": f"{eq_top[1]:,}",
        "__EQT2__": f"{eq_top[2]:,}",
        "__EQT3__": f"{eq_top[3]:,}",
        "__EQB0__": f"{eq_bot[0]:,}",
        "__EQB1__": f"{eq_bot[1]:,}",
        "__EQB2__": f"{eq_bot[2]:,}",
        "__EQB3__": f"{eq_bot[3]:,}",
        "__NIT0__": f"{ni_top[0]:,}",
        "__NIT1__": f"{ni_top[1]:,}",
        "__NIT2__": f"{ni_top[2]:,}",
        "__NIT3__": f"{ni_top[3]:,}",
        "__NIB0__": f"{ni_bot[0]:,}",
        "__NIB1__": f"{ni_bot[1]:,}",
        "__NIB2__": f"{ni_bot[2]:,}",
        "__NIB3__": f"{ni_bot[3]:,}",
        "__ROE_TRS__": roe_trs_html,
        "__Y0__": yr_cols[0],
        "__Y1__": yr_cols[1],
        "__Y2__": yr_cols[2],
        "__Y3__": yr_cols[3],
        "__Y4__": yr_cols[4],
        "__DIV0__": div_vals_5y[0],
        "__DIV1__": div_vals_5y[1],
        "__DIV2__": div_vals_5y[2],
        "__DIV3__": div_vals_5y[3],
        "__DIV4__": div_vals_5y[4],
        "__EPS0__": eps_vals_5y[0],
        "__EPS1__": eps_vals_5y[1],
        "__EPS2__": eps_vals_5y[2],
        "__EPS3__": eps_vals_5y[3],
        "__EPS4__": eps_vals_5y[4],
        "__PAY0__": payout_cells[0],
        "__PAY1__": payout_cells[1],
        "__PAY2__": payout_cells[2],
        "__PAY3__": payout_cells[3],
        "__PAY4__": payout_cells[4],
        "__GRW__": eps_growth_disp,
        "__EPS4Q__": left_band["disp"],
        "__AVGPAY__": avg_payout_5y,
        "__ESTEPS__": est_future_eps_disp,
        "__EVALBG__": eval_bg,
        "__EVALFG__": eval_fg,
        "__EVALTXT__": eval_text,
    }
    for k_ph, v_ph in replacements.items():
        fig1_roe_html = fig1_roe_html.replace(k_ph, v_ph)

    components.html(fig1_roe_html, height=520, scrolling=True)
