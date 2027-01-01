import csv
from datetime import datetime
import os
from pathlib import Path
import re

import numpy as np
import streamlit as st
import streamlit.components.v1 as components

ROLLING_MULTS = [0.618, 0.800, 1.000, 1.200, 1.382]
FIXED_BAND_RATIOS = [0.0, 0.25, 0.50, 0.75, 1.0]

BASE_DIR = Path(__file__).resolve().parent
CSV_CANDIDATE_PATHS = [
    r"D:\網站資源\新財報管線\基本面與估價總表.csv",
    str(BASE_DIR / "資料" / "基本面與估價總表.csv"),
    str(BASE_DIR / "data" / "基本面與估價總表.csv"),
    "資料/基本面與估價總表.csv",
    "data/基本面與估價總表.csv",
    "基本面與估價總表.csv",
    "./基本面與估價總表.csv",
    "../基本面與估價總表.csv",
]


def _norm_cid(val):
    s = str(val or "").strip().upper().removeprefix("TW")
    s = re.sub(r"\.0+$", "", s).strip()
    return s.zfill(4) if s.isdigit() else s


def _resolve_fundamental_csv_path(csv_path=None):
    if csv_path:
        p_in = Path(csv_path)
        if not p_in.is_absolute() and not p_in.exists():
            p_rel = BASE_DIR / p_in
            if p_rel.exists():
                return str(p_rel.resolve())
        if p_in.exists():
            return str(p_in.resolve())
    for p in CSV_CANDIDATE_PATHS:
        if os.path.exists(p):
            return str(Path(p).resolve())
    p0 = Path(CSV_CANDIDATE_PATHS[0])
    return str(p0.resolve()) if p0.is_absolute() else CSV_CANDIDATE_PATHS[0]


def _norm_q_str(q_txt):
    s = str(q_txt or "").replace("\u3000", "").strip().upper()
    s = re.sub(r"\.\d+$", "", s)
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


def _build_dynamic_quarters_8(p8_list):
    q8 = []
    for item in (p8_list or []):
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


def _clean_num_csv(text):
    if text is None:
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


def cap_growth_rate_30(growth_pct, cap=30.0):
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(float(growth_pct), float(cap)))


def _render_csv_debug_panel(stock_id, csv_path=None):
    p_dbg = _resolve_fundamental_csv_path(csv_path)
    exists = os.path.exists(p_dbg)
    if not exists:
        st.code({"path": p_dbg, "exists": False, "error": "CSV 檔案不存在"})
        return

    try:
        with open(p_dbg, "r", encoding="utf-8-sig", newline="") as f:
            r = list(csv.reader(f))
    except Exception as e:
        st.code({"path": p_dbg, "exists": True, "error": str(e)})
        return

    h_dbg = [str(c).strip() for c in r[0]] if r else []
    row_dbg = next(
        (x for x in r[1:] if x and _norm_cid(x[0]) == _norm_cid(stock_id)),
        None,
    )
    eq_anchor = next((i for i, c in enumerate(h_dbg) if "股東權益" in c), -1)
    ni_anchor = next((i for i, c in enumerate(h_dbg) if "單季淨利" in c), -1)

    st.code({
        "path": p_dbg,
        "exists": True,
        "headers_len": len(h_dbg),
        "row_found": row_dbg is not None,
        "row_len": len(row_dbg) if row_dbg else 0,
        "eq_anchor": eq_anchor,
        "ni_anchor": ni_anchor,
        "eq_8q": row_dbg[eq_anchor + 1 : eq_anchor + 9] if (row_dbg and eq_anchor >= 0) else None,
        "ni_8q": row_dbg[ni_anchor + 1 : ni_anchor + 9] if (row_dbg and ni_anchor >= 0) else None,
    })


@st.cache_data(ttl=300)
def _load_fundamental_csv_bundle_cached(stock_id, csv_path=None):
    """唯一資料來源：直接從 基本面與估價總表.csv 讀取單一股票基本面與估價資料。"""
    cid = _norm_cid(stock_id)
    empty_bundle = {
        "found": False,
        "csv_path": csv_path or CSV_CANDIDATE_PATHS[0],
        "name": "",
        "market": "",
        "avg_pe_60d": None,
        "avg_pb_60d": None,
        "yield_pct": None,
        "pepb_date": "",
        "base_year": "",
        "latest_quarter": "",
        "eps_4q_actual": None,
        "eps_4q_forecast": None,
        "periods_8": [],
        "ni_periods_8": [],
        "equity_8": [0.0] * 8,
        "ni_8": [0.0] * 8,
        "has_roe_data": False,
        "div_years": [],
        "div_map": {},
        "eps_y_map": {},
        "eps_y_list": [],
        "updated_at": "",
        "status": "",
    }
    if not cid:
        return empty_bundle

    resolved_path = _resolve_fundamental_csv_path(csv_path)
    empty_bundle["csv_path"] = resolved_path
    if not os.path.exists(resolved_path):
        return empty_bundle

    try:
        with open(resolved_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            headers = next(reader, None)
            if not headers:
                return empty_bundle

            norm_headers = [str(h).replace("\r", "").replace("\n", "").strip() for h in headers]
            code_idx = next((i for i, h in enumerate(norm_headers) if "代碼" in h or "代號" in h), 0)
            target_row = None
            for row in reader:
                if row and len(row) > code_idx and _norm_cid(row[code_idx]) == cid:
                    target_row = row
                    break
            if target_row is None:
                return empty_bundle
    except Exception:
        return empty_bundle

    def col_val(col_name):
        if col_name in norm_headers:
            idx = norm_headers.index(col_name)
            if idx < len(target_row):
                return str(target_row[idx]).strip()
        return ""

    div_items = []
    eps_items = []

    for i, hs in enumerate(norm_headers):
        raw_v = str(target_row[i]).strip() if i < len(target_row) else ""
        m_div = re.match(r"^股利_Y(\d+)_(\d{4})$", hs)
        if m_div:
            div_items.append((int(m_div.group(1)), m_div.group(2), _parse_pos_float(raw_v)))
            continue
        m_eps = re.match(r"^稀釋EPS_Y(\d+)_(\d{4})$", hs)
        if m_eps:
            eps_items.append((int(m_eps.group(1)), m_eps.group(2), _parse_pos_float(raw_v)))

    div_items.sort(key=lambda x: x[0])
    eps_items.sort(key=lambda x: x[0])

    div_years, div_map = [], {}
    for _, yr, pv in div_items:
        if yr not in div_years:
            div_years.append(yr)
        div_map[yr] = pv

    eps_y_map, eps_y_list = {}, []
    for _, yr, pv in eps_items:
        eps_y_map[yr] = pv
        eps_y_list.append(pv if pv is not None else 0.0)

    eq_anchor = next((i for i, h in enumerate(norm_headers) if "股東權益" in h), -1)
    ni_anchor = next(
        (i for i, h in enumerate(norm_headers) if "單季淨利" in h and i > eq_anchor),
        -1,
    )
    if ni_anchor == -1:
        ni_anchor = next((i for i, h in enumerate(norm_headers) if "單季淨利" in h), -1)

    periods_8 = []
    ni_periods_8 = []
    equity_8 = [0.0] * 8
    ni_8 = [0.0] * 8

    def _take_8_after_anchor(anchor_idx, target_list, period_out):
        cnt = 0
        if anchor_idx < 0:
            return cnt
        period_out.clear()
        for k in range(8):
            idx = anchor_idx + 1 + k
            if idx >= len(norm_headers):
                break
            q_lbl = _norm_q_str(norm_headers[idx])
            if q_lbl:
                period_out.append(q_lbl)
            if idx < len(target_row):
                raw_s = str(target_row[idx]).strip()
                if raw_s not in ("", "-", "--", "N/A", "nan", "None"):
                    cnt += 1
                target_list[k] = _clean_num_csv(raw_s)
        return cnt

    non_empty_eq = _take_8_after_anchor(eq_anchor, equity_8, periods_8)
    non_empty_ni = _take_8_after_anchor(ni_anchor, ni_8, ni_periods_8)

    # 固定欄位位置兜底（AO=40, AX=49）
    if non_empty_eq == 0 and len(norm_headers) > 48:
        non_empty_eq = _take_8_after_anchor(40, equity_8, periods_8)
    if non_empty_ni == 0 and len(norm_headers) > 57:
        non_empty_ni = _take_8_after_anchor(49, ni_8, ni_periods_8)

    # 若單季淨利與股東權益季別順序不同，依季別對齊
    if periods_8 and ni_periods_8 and periods_8 != ni_periods_8:
        ni_map = {q: ni_8[i] for i, q in enumerate(ni_periods_8) if i < len(ni_8)}
        ni_8 = [ni_map.get(q, ni_8[i] if i < len(ni_8) else 0.0) for i, q in enumerate(periods_8)]

    has_roe_data = (non_empty_eq >= 4 and non_empty_ni >= 4) and (
        any(v != 0.0 for v in equity_8) or any(v != 0.0 for v in ni_8)
    )

    return {
        "found": True,
        "csv_path": resolved_path,
        "name": col_val("名稱"),
        "market": col_val("市場別"),
        "avg_pe_60d": _parse_pos_float(col_val("近60日平均本益比")),
        "avg_pb_60d": _parse_pos_float(col_val("近60日平均淨值比")),
        "yield_pct": _parse_pos_float(col_val("最新殖利率")),
        "pepb_date": col_val("PEPB截止日"),
        "base_year": col_val("基準最新年度"),
        "latest_quarter": col_val("最新季別"),
        "eps_4q_actual": _parse_pos_float(col_val("近4季實際EPS合計")),
        "eps_4q_forecast": _parse_pos_float(col_val("預估近4季EPS")),
        "periods_8": periods_8,
        "ni_periods_8": ni_periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "has_roe_data": has_roe_data,
        "div_years": div_years,
        "div_map": div_map,
        "eps_y_map": eps_y_map,
        "eps_y_list": eps_y_list,
        "updated_at": col_val("更新時間") or col_val("富邦更新時間"),
        "status": col_val("資料狀態"),
    }


def _eval_5y_diluted_eps_gt_1(yr_cols, eps_vals_5y, threshold=1.0):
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


def _build_dividend_5y_table(div_map, eps_y_map, eps_y_list, div_years=None):
    cols_5y = list(div_years or [])[:5]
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

        d_val = _parse_pos_float(div_map.get(yr))
        e_val = _parse_pos_float(eps_y_map.get(yr))
        if e_val is None and idx_y < len(eps_y_list):
            e_val = _parse_pos_float(eps_y_list[idx_y])

        div_vals_5y.append(f"{d_val:.2f}" if d_val is not None else "--")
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

    return {
        "cols_5y": cols_5y,
        "div_vals_5y": div_vals_5y,
        "eps_vals_5y": eps_vals_5y,
        "payout_cells": payout_cells,
        "avg_payout_5y": avg_payout_5y,
    }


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
    csv_path=None,
    debug_csv=False,
):
    tab4_fund = tab4_fund or {}
    if debug_csv:
        _render_csv_debug_panel(stock_id, csv_path=csv_path)

    resolved_csv_path = _resolve_fundamental_csv_path(csv_path)
    csv_bundle = _load_fundamental_csv_bundle_cached(stock_id, csv_path=resolved_csv_path)
    csv_found = bool(csv_bundle.get("found"))

    if not stock_name and csv_found:
        stock_name = csv_bundle.get("name", "")

    eps_4q_num = (
        csv_bundle.get("eps_4q_actual")
        if (csv_found and csv_bundle.get("eps_4q_actual") is not None)
        else (
            fb_eps4q
            if fb_eps4q is not None
            else _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
        )
    )

    latest_close_val = None
    latest_hist_date = ""
    if hist_60:
        for item_h in reversed(hist_60):
            c_tmp = _parse_pos_float(item_h.get("close"))
            if c_tmp is not None and c_tmp > 0:
                latest_close_val = float(c_tmp)
                latest_hist_date = str(item_h.get("date", "")).split(" ")[0]
                break

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"
    raw_date_str = latest_hist_date or csv_bundle.get("pepb_date") or datetime.today().strftime("%Y/%m/%d")
    m_dt = re.search(r"(\d{1,2})/(\d{1,2})$", raw_date_str.replace("-", "/"))
    base_date_str = f"{int(m_dt.group(1)):02d}/{int(m_dt.group(2)):02d}" if m_dt else raw_date_str

    avg_pe_60d = csv_bundle.get("avg_pe_60d") if csv_found else None
    avg_pb_60d = csv_bundle.get("avg_pb_60d") if csv_found else None

    if avg_pe_60d is None and hist_60 and eps_4q_num and eps_4q_num > 0:
        closes_60 = [
            float(x["close"])
            for x in hist_60
            if _parse_pos_float(x.get("close")) is not None and float(x["close"]) > 0
        ]
        if closes_60:
            avg_pe_60d = round((sum(closes_60) / len(closes_60)) / eps_4q_num, 2)
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(str(tab4_fund.get("pe_str", "")).replace("倍", ""))

    _p8 = csv_bundle.get("periods_8") or []
    _eq8 = [_clean_num_csv(x) for x in (csv_bundle.get("equity_8") or [])[:8]]
    while len(_eq8) < 8:
        _eq8.append(0.0)
    _ni8 = [_clean_num_csv(x) for x in (csv_bundle.get("ni_8") or [])[:8]]
    while len(_ni8) < 8:
        _ni8.append(0.0)
    has_roe_data = bool(csv_bundle.get("has_roe_data"))

    _div_years = csv_bundle.get("div_years") or []
    _dmap = csv_bundle.get("div_map") or {}
    _eps_ymap = csv_bundle.get("eps_y_map") or {}
    _epsy = csv_bundle.get("eps_y_list") or []

    div_5y_pack = _build_dividend_5y_table(_dmap, _eps_ymap, _epsy, div_years=_div_years)
    yr_cols = div_5y_pack["cols_5y"]

    e0 = _clean_num_csv(_epsy[0]) if len(_epsy) >= 1 else 0.0
    e1 = _clean_num_csv(_epsy[1]) if len(_epsy) >= 2 else 0.0
    raw_growth = ((e0 - e1) / abs(e1)) * 100.0 if e1 != 0 else 0.0
    capped_growth = cap_growth_rate_30(raw_growth, cap=30.0)
    eps_growth_disp = f"{capped_growth:.2f}%" if e1 != 0 else "--"

    eps_4q_curr = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else e0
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

    if csv_found and csv_bundle.get("yield_pct") is not None:
        yield_disp = f"{csv_bundle['yield_pct']:.2f}%"
    else:
        yield_disp = tab4_fund.get("yield_str", "--")

    left_disp_val = left_band["disp"]
    q8_dyn = _build_dynamic_quarters_8(_p8)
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
  .card-title .pink {{ color: var(--accent-pink); }}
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
  .row-header-blue td {{ background: var(--row-tint-blue); font-weight: 600; }}
  .row-peach td {{ background: var(--row-tint-peach); }}
  .hl-yellow {{ background: var(--highlight-yellow) !important; font-weight: 700; color: #000000; }}
  .txt-blue {{ color: var(--accent-blue); font-weight: 700; }}
  .mobile-tab-bar {{ display: none; }}
  @media (max-width: 768px) {{
    body {{ padding: 4px; }}
    .mobile-tab-bar {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; margin-bottom: 6px; }}
    .mobile-tab-btn {{
      border: 1px solid #94a3b8; background: #ffffff; color: #1e293b;
      padding: 5px 3px; border-radius: 5px; font-size: 11px; font-weight: 700; cursor: pointer; line-height: 1.15;
    }}
    .mobile-tab-btn.active {{ background: var(--accent-blue); border-color: var(--accent-blue); color: #ffffff; }}
    .valuation-wrapper {{ grid-template-columns: 1fr; gap: 6px; border-bottom-width: 2px; padding-bottom: 5px; }}
    .valuation-card {{ padding: 5px; border-radius: 5px; }}
    .valuation-card.mobile-hidden {{ display: none; }}
    .card-header {{ margin-bottom: 4px; gap: 4px; }}
    .card-title {{ font-size: 12.5px; }}
    .status-badge {{ font-size: 10px; padding: 2px 5px; }}
    .val-table {{ font-size: 10.5px; }}
    .val-table td {{ padding: 2.5px 1px; line-height: 1.15; }}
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
    }})();
  </script>
</body>
</html>
"""
    components.html(dual_cards_html, height=455, scrolling=True)

    pb_info_txt = (
        f"｜60日均淨值比(PB): {avg_pb_60d:.2f}"
        if avg_pb_60d is not None
        else "｜60日均淨值比(PB): 待補充"
    )
    csv_meta_txt = (
        f"最新季別：{csv_bundle.get('latest_quarter') or '--'}｜PEPB截止日：{csv_bundle.get('pepb_date') or '--'}"
        if csv_found
        else "找不到指定股票代碼之 CSV 資料"
    )
    st.markdown(
        f'<div style="background:#0f172a; border:1px solid #334155; border-radius:6px;'
        f' padding:6px 10px; margin-bottom:8px; color:#e2e8f0; font-size:12px; line-height:1.4;">'
        f'📄 資料來源：基本面與估價總表.csv｜{csv_meta_txt}{pb_info_txt}'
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
            q_lbl = q8_dyn[idx_r] if idx_r < len(q8_dyn) else f"近第{idx_r + 1}季"
            s_ni4 = int(round(sum(_ni8[idx_r : idx_r + 4])))
            avg_eq4 = sum(_eq8[idx_r : idx_r + 4]) / 4.0
            r_pct = round((s_ni4 / avg_eq4) * 100.0, 2) if (has_roe_data and avg_eq4 != 0) else 0.0
            roe_rows_calc.append((q_lbl, s_ni4, int(round(avg_eq4)), r_pct))

    roe_trs_html = "".join(
        f"<tr>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#f8fafc; font-weight:900;'>{rq}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{s_ni:,}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff;'>{a_eq:,}</td>"
        f"<td style='border:1px solid #93c5fd; padding:3px 2px; background:#ffffff; color:#dc2626; font-weight:900;'>{'--' if not has_roe_data else f'{r_pct:.2f}'}</td>"
        f"</tr>"
        for rq, s_ni, a_eq, r_pct in roe_rows_calc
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
        (
            f"<td style='background:#dcfce7; color:#15803d; font-weight:900;'>{val}</td>"
            if passed
            else f"<td style='background:#fee2e2; color:#dc2626; font-weight:900;'>{val}</td>"
        )
        for val, passed in zip(eps_vals_5y, eps_5y_eval["passed_flags"])
    )

    est_future_eps_disp = f"{est_future_eps_num:.2f}" if est_future_eps_num is not None else "--"
    top_roe = roe_rows_calc[0][3] if (has_roe_data and roe_rows_calc) else 0.0

    if not has_roe_data:
        eval_text = "ROE待補"
        eval_bg = "#fef3c7"
        eval_fg = "#b45309"
    else:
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
    <div class="roe-title">【ROE試算區】（成長率上限 30%｜年度直接對齊 CSV 欄位）</div>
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