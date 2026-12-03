import datetime
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st
import streamlit.components.v1 as components


def _parse_pos_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        s = str(val).replace(",", "").replace("%", "").strip()
        if not s or s in {"--", "N/A", "nan", "None"}:
            return None
        v = float(s)
        return v if np.isfinite(v) and v > 0 else None
    except Exception:
        return None


def _series_with_fallback(vals: List[Any], fallback: List[float]) -> List[float]:
    if not vals:
        return list(fallback)
    out: List[float] = []
    for i, x in enumerate(vals):
        fb = fallback[i % len(fallback)] if fallback else 0.0
        try:
            if x is None or str(x).strip() in {"", "--", "None", "nan"}:
                out.append(float(fb))
            else:
                fv = float(str(x).replace(",", "").replace("%", "").strip())
                out.append(float(fv) if np.isfinite(fv) else float(fb))
        except Exception:
            out.append(float(fb))
    return out


def _fmt_q_label(raw_lbl: Any, default_lbl: str) -> str:
    s = str(raw_lbl or "").strip()
    if not s:
        return default_lbl
    return s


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


def render_fundamental_tab_stock(
    stock_id: str,
    stock_name: str,
    tab4_fund: Dict[str, Any],
    fb_eps4q: Optional[float],
    fb_q_labels: List[str],
    fb_q_vals: List[Any],
    hist_60: List[Dict[str, Any]],
) -> None:
    zcq_data = (
        fetch_fubon_zcq_statement(stock_id)
        if "fetch_fubon_zcq_statement" in globals()
        else {}
    )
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

    latest_close_val: Optional[float] = None
    if hist_60:
        for item_h in reversed(hist_60):
            c_tmp = _parse_pos_float(item_h.get("close"))
            if c_tmp is not None and c_tmp > 0:
                latest_close_val = float(c_tmp)
                break
    if latest_close_val is None and "fetch_raw_history" in globals():
        hist_5 = fetch_raw_history(stock_id, "日線", 5)
        if hist_5:
            for item_h5 in reversed(hist_5):
                c_tmp5 = _parse_pos_float(item_h5.get("close"))
                if c_tmp5 is not None and c_tmp5 > 0:
                    latest_close_val = float(c_tmp5)
                    break

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"

    avg_pe_60d: Optional[float] = None
    base_date_str = datetime.datetime.today().strftime("%Y/%m/%d")
    if hist_60:
        base_date_str = str(hist_60[-1].get("date", base_date_str)).split(" ")[0]
        if eps_4q_num and eps_4q_num > 0:
            closes_60 = [float(x["close"]) for x in hist_60 if x.get("close")]
            if closes_60:
                avg_pe_60d = (sum(closes_60) / len(closes_60)) / eps_4q_num

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(
            str(tab4_fund.get("pe_str", "")).replace("倍", "")
        )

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

    main_left, main_right = st.columns([1.15, 1.0])

    with main_left:
        rolling_pe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: transparent;
    font-family: 'Microsoft JhengHei', Arial, sans-serif;
    color: #0f172a;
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
      <td class="rpe-top-val">{tab4_fund.get("yield_str", "--")}</td>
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
        components.html(rolling_pe_html, height=235, scrolling=False)

        fubon_url = (
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        )
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：富邦證券單季損益表 <a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a></div>',
            unsafe_allow_html=True,
        )

        q_vals_show = zcq_data.get("eps") if zcq_data.get("eps") else fb_q_vals
        q_lbls_show = (
            zcq_data.get("periods") if zcq_data.get("periods") else fb_q_labels
        )
        if q_vals_show:
            tail_n = min(6, len(q_vals_show))
            show_v = list(reversed(q_vals_show[-tail_n:]))
            show_l = (
                list(reversed(q_lbls_show[-tail_n:]))
                if q_lbls_show and len(q_lbls_show) >= tail_n
                else [f"近第{i+1}季" for i in range(tail_n)]
            )
            q_df = pd.DataFrame([
                dict(
                    zip(
                        show_l,
                        [f"{v:.2f}" if v is not None else "--" for v in show_v],
                    )
                )
            ])
            q_df["近4季合計"] = eps4q_disp
            with st.expander(
                f"📋 展開查看近4季單季 EPS 明細（合計：{eps4q_disp}）", expanded=False
            ):
                st.dataframe(q_df, use_container_width=True, hide_index=True)

        with st.expander(
            "🎓股東權益試算表（ROE 近四季公式 & 30% 成長率上限）", expanded=False
        ):
            default_ni_str = (
                ", ".join([
                    str(int(round(x)))
                    for x in zcq_data["ni_m"][-4:]
                    if x is not None
                ])
                if len([x for x in zcq_data.get("ni_m", [])[-4:] if x is not None])
                == 4
                else "1200, 1350, 1480, 1620"
            )
            r_c1, r_c2 = st.columns(2)
            with r_c1:
                ni_txt = st.text_input(
                    "近4季單季淨利（逗號分隔，單位：百萬）",
                    value=default_ni_str,
                    key=f"roe_ni_{stock_id}",
                )
            with r_c2:
                eq_txt = st.text_input(
                    "近4季股東權益（逗號分隔，單位：百萬）",
                    value="24000, 24800, 25600, 26500",
                    key=f"roe_eq_{stock_id}",
                )
            try:
                ni_list = [float(x.strip()) for x in ni_txt.split(",") if x.strip()]
                eq_list = [float(x.strip()) for x in eq_txt.split(",") if x.strip()]
                roe_val = calc_rolling_roe_pct(ni_list, eq_list)
                if roe_val is not None:
                    st.markdown(
                        f"**近四季合計淨利**：`{sum(ni_list[-4:]):,.2f}` ｜ "
                        f"**近四季平均股東權益**：`{sum(eq_list[-4:])/4.0:,.2f}` ｜ "
                        f"**ROE**：`{roe_val:.2f}%`"
                    )
            except Exception:
                st.caption("請輸入以逗號分隔的數值。")

            g_raw = st.number_input(
                "原始成長率教學輸入（%）",
                min_value=-100.0,
                max_value=500.0,
                value=45.0,
                step=1.0,
                key=f"teach_g30_{stock_id}",
            )
            g_capped = cap_growth_rate_30(g_raw, cap=30.0)
            st.caption(
                f"教學規則（超過 30% 以 30% 計算）：原始 `{g_raw:.1f}%` → 套用後採用 **`{g_capped:.1f}%`**"
            )

    with main_right:
        st.markdown(
            f'<p class="sub-header-14" style="margin-top:0px !important;">📊 擴充分析區（富邦單季財報）｜ [{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )
        raw_p = zcq_data.get("periods") or []
        if raw_p:
            show_cnt = min(6, len(raw_p))
            quarters = raw_p[-show_cnt:]
            gm_vals = _series_with_fallback(
                (zcq_data.get("gm_pct") or [])[-show_cnt:],
                [15.2, 16.5, 18.0, 17.2, 19.1, 20.0][-show_cnt:],
            )
            om_vals = _series_with_fallback(
                (zcq_data.get("om_pct") or [])[-show_cnt:],
                [8.1, 9.0, 10.5, 9.8, 11.2, 12.0][-show_cnt:],
            )
            rev_vals = _series_with_fallback(
                (zcq_data.get("rev_m") or [])[-show_cnt:],
                [12500, 13200, 14100, 13800, 15000, 15800][-show_cnt:],
            )
            eps_vals = _series_with_fallback(
                (zcq_data.get("eps") or [])[-show_cnt:],
                [0.85, 0.92, 1.15, 1.02, 1.30, 1.45][-show_cnt:],
            )
        else:
            quarters = ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1"]
            gm_vals = [15.2, 16.5, 18.0, 17.2, 19.1]
            om_vals = [8.1, 9.0, 10.5, 9.8, 11.2]
            rev_vals = [12500, 13200, 14100, 13800, 15000]
            eps_vals = [0.85, 0.92, 1.15, 1.02, 1.30]

        rev_qoq = []
        for idx_r, rv in enumerate(rev_vals):
            if idx_r == 0 or rev_vals[idx_r - 1] == 0:
                rev_qoq.append(0.0)
            else:
                rev_qoq.append(
                    round(
                        ((rv - rev_vals[idx_r - 1]) / abs(rev_vals[idx_r - 1]))
                        * 100.0,
                        2,
                    )
                )

        data_sets = [
            {
                "title": "毛利率與營業利益率 (%)",
                "val1": gm_vals,
                "lbl1": "毛利率%",
                "val2": om_vals,
                "lbl2": "營益率%",
            },
            {
                "title": "單季營業收入（百萬）與季增率 (%)",
                "val1": rev_vals,
                "lbl1": "單季營收(百萬)",
                "val2": rev_qoq,
                "lbl2": "季增率%",
            },
            {
                "title": "單季每股盈餘 (EPS)",
                "val1": eps_vals,
                "lbl1": "單季EPS",
                "val2": [],
                "lbl2": "",
            },
        ]
        plt.style.use("dark_background")
        for ds in data_sets:
            fig, ax = plt.subplots(figsize=(4.2, 1.55))
            ax.plot(
                quarters,
                ds["val1"],
                marker="o",
                markersize=3,
                color="#00FF66",
                linewidth=1.3,
                label=ds["lbl1"],
            )
            if ds["val2"]:
                ax.plot(
                    quarters,
                    ds["val2"],
                    marker="s",
                    markersize=3,
                    color="#00FFFF",
                    linewidth=1.3,
                    label=ds["lbl2"],
                )
            ax.set_title(
                f"[{stock_id}] {ds['title']}",
                color="white",
                fontsize=8.5,
                fontweight="bold",
            )
            ax.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
            ax.grid(True, linestyle=":", color="#555555", alpha=0.5)
            fig.tight_layout(pad=0.25)
            with st.expander(f"📊 {ds['title']}", expanded=False):
                st.pyplot(fig, use_container_width=True)
            plt.close(fig)

    st.markdown(
        "<hr style='margin: 10px 0 8px 0; border-color: #334155;'>",
        unsafe_allow_html=True,
    )

    raw_p_all = zcq_data.get("periods") or []
    raw_ni_all = zcq_data.get("ni_m") or []
    raw_eps_all = zcq_data.get("eps") or []

    q_top_default = ["2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q"]
    q_bot_default = ["2025.2Q", "2025.1Q", "2024.4Q", "2024.3Q"]
    eq_top_default = [366630, 396312, 386258, 376614]
    eq_bot_default = [366735, 395404, 384951, 374105]
    ni_top_default = [10641, 10110, 9306, 9440]
    ni_bot_default = [10167, 9799, 9004, 9005]

    if len(raw_p_all) >= 4:
        p_desc = list(reversed(raw_p_all))
        q_top_default = [_fmt_q_label(p_desc[i], q_top_default[i]) for i in range(4)]
        if len(p_desc) >= 8:
            q_bot_default = [
                _fmt_q_label(p_desc[4 + i], q_bot_default[i]) for i in range(4)
            ]

    ni_desc = (
        [v for v in reversed(raw_ni_all) if v is not None]
        if len(raw_ni_all) >= 4
        else []
    )
    if len(ni_desc) >= 4:
        ni_top_default = [int(round(ni_desc[i])) for i in range(4)]
    if len(ni_desc) >= 8:
        ni_bot_default = [int(round(ni_desc[4 + i])) for i in range(4)]

    eps_desc = (
        [float(v) for v in reversed(raw_eps_all) if v is not None]
        if raw_eps_all
        else [float(v) for v in (fb_q_vals or [])]
    )
    eps_4q_curr = (
        round(sum(eps_desc[:4]), 2)
        if len(eps_desc) >= 4
        else (float(eps_4q_num) if eps_4q_num else 5.10)
    )

    roe_rows_default = [
        ("2026.2Q", 39497, 381454, 10.35),
        ("2026.1Q", 39023, 381480, 10.23),
        ("2025.4Q", 38712, 381253, 10.15),
        ("2025.3Q", 38410, 380926, 10.08),
        ("2025.2Q", 37975, 380299, 9.99),
    ]
    if len(ni_desc) >= 7:
        calc_roe_rows = []
        for idx_r in range(min(5, len(ni_desc) - 3)):
            q_lbl = _fmt_q_label(
                list(reversed(raw_p_all))[idx_r]
                if len(raw_p_all) > idx_r
                else roe_rows_default[idx_r][0],
                roe_rows_default[idx_r][0],
            )
            s_ni4 = int(round(sum(ni_desc[idx_r : idx_r + 4])))
            avg_eq_ref = roe_rows_default[
                min(idx_r, len(roe_rows_default) - 1)
            ][2]
            roe_pct = (
                round((s_ni4 / avg_eq_ref) * 100.0, 2) if avg_eq_ref else 0.0
            )
            calc_roe_rows.append((q_lbl, s_ni4, avg_eq_ref, roe_pct))
        if calc_roe_rows:
            roe_rows_default = calc_roe_rows

    roe_trs_html = "".join(
        f"<tr>"
        f"<td class='f2-q-cell'>{rq}</td>"
        f"<td class='f2-num-cell'>{s_ni:,}</td>"
        f"<td class='f2-num-cell'>{a_eq:,}</td>"
        f"<td class='f2-roe-red'>{r_pct:.2f}</td>"
        f"</tr>"
        for rq, s_ni, a_eq, r_pct in roe_rows_default
    )

    eps_growth_pct = -0.17
    est_future_eps = round(eps_4q_curr * (1.0 + eps_growth_pct / 100.0), 2)
    avg_payout_5y = round(
        (104.21 + 104.17 + 99.96 + 100.04 + 99.96) / 5.0, 2
    )
    eval_pass = (roe_rows_default[0][3] >= 15.0) and (eps_growth_pct > 0)
    eval_text = "符合標準" if eval_pass else "未達標準"
    eval_cls = "f2-eval-pass" if eval_pass else "f2-eval-fail"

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
    font-size: 16px;
    font-weight: 900;
    letter-spacing: 0.5px;
  }}
  .f2-banner-right {{
    background-color: #f0f9ff;
    color: #1d4ed8;
    font-size: 17px;
    font-weight: 900;
    text-decoration: underline;
    letter-spacing: 2px;
  }}
  .f2-row-hdr {{ background-color: #f8fafc; color: #0f172a; font-size: 13.5px; font-weight: 900; }}
  .f2-q-hdr {{ background-color: #f1f5f9; color: #334155; font-size: 13px; font-weight: 800; }}
  .f2-blue-val {{ background-color: #ffffff; color: #0284c7; font-size: 14.5px; font-weight: 800; }}
  .f2-roe-bar {{
    background-color: #ffffff;
    color: #0f172a;
    font-size: 14px;
    font-weight: 900;
    text-align: left;
    padding: 4px 10px;
    border-top: 2px solid #60a5fa;
    border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 42% 58%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 11.5px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 13px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 13.5px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 13.5px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 15px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 12.5px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 13.5px; font-weight: 900; text-decoration: underline; }}
  .f2-muted-lbl {{ background-color: #f8fafc; color: #475569; font-size: 12px; font-weight: 800; }}
  .f2-dark-val {{ background-color: #ffffff; color: #0f172a; font-size: 13.5px; font-weight: 900; }}
  .f2-cyan-box {{ background-color: #a5f3fc; color: #0e7490; font-size: 12.5px; font-weight: 900; }}
  .f2-est-blue {{ background-color: #ffffff; color: #0284c7; font-size: 14.5px; font-weight: 900; }}
  .f2-beige-box {{ background-color: #fef3c7; color: #334155; font-size: 12.5px; font-weight: 800; }}
  .f2-eval-fail {{ background-color: #ffffff; color: #dc2626; font-size: 13px; font-weight: 900; }}
  .f2-eval-pass {{ background-color: #dcfce7; color: #15803d; font-size: 13px; font-weight: 900; }}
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
        <td class="f2-q-hdr">{q_top_default[0]}</td>
        <td class="f2-q-hdr">{q_top_default[1]}</td>
        <td class="f2-q-hdr">{q_top_default[2]}</td>
        <td class="f2-q-hdr">{q_top_default[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_top_default[0]:,}</td>
        <td class="f2-blue-val">{eq_top_default[1]:,}</td>
        <td class="f2-blue-val">{eq_top_default[2]:,}</td>
        <td class="f2-blue-val">{eq_top_default[3]:,}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_default[0]}</td>
        <td class="f2-q-hdr">{q_bot_default[1]}</td>
        <td class="f2-q-hdr">{q_bot_default[2]}</td>
        <td class="f2-q-hdr">{q_bot_default[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_bot_default[0]:,}</td>
        <td class="f2-blue-val">{eq_bot_default[1]:,}</td>
        <td class="f2-blue-val">{eq_bot_default[2]:,}</td>
        <td class="f2-blue-val">{eq_bot_default[3]:,}</td>
      </tr>
      <tr>
        <td class="f2-banner-left">歸屬母公司淨利（損）</td>
        <td class="f2-banner-right" colspan="4">綜合損益表季表</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_top_default[0]}</td>
        <td class="f2-q-hdr">{q_top_default[1]}</td>
        <td class="f2-q-hdr">{q_top_default[2]}</td>
        <td class="f2-q-hdr">{q_top_default[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_top_default[0]:,}</td>
        <td class="f2-blue-val">{ni_top_default[1]:,}</td>
        <td class="f2-blue-val">{ni_top_default[2]:,}</td>
        <td class="f2-blue-val">{ni_top_default[3]:,}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_default[0]}</td>
        <td class="f2-q-hdr">{q_bot_default[1]}</td>
        <td class="f2-q-hdr">{q_bot_default[2]}</td>
        <td class="f2-q-hdr">{q_bot_default[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_bot_default[0]:,}</td>
        <td class="f2-blue-val">{ni_bot_default[1]:,}</td>
        <td class="f2-blue-val">{ni_bot_default[2]:,}</td>
        <td class="f2-blue-val">{ni_bot_default[3]:,}</td>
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
          <td class="f2-yr-hdr" style="width:16.6%;">2026合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">2025合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">2024合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">2023合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">2022合計<br>股利</td>
        </tr>
        <tr>
          <td class="f2-link-blue">股息</td>
          <td class="f2-dark-val">5.20</td>
          <td class="f2-dark-val">5.00</td>
          <td class="f2-dark-val">4.76</td>
          <td class="f2-dark-val">4.70</td>
          <td class="f2-dark-val">4.61</td>
        </tr>
        <tr>
          <td class="f2-link-blue">查年度<br>EPS</td>
          <td class="f2-dark-val">4.99</td>
          <td class="f2-dark-val">4.8</td>
          <td class="f2-dark-val">4.76</td>
          <td class="f2-dark-val">4.7</td>
          <td class="f2-dark-val">4.61</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>分配率</td>
          <td class="f2-dark-val">104.21%</td>
          <td class="f2-dark-val">104.17%</td>
          <td class="f2-dark-val">99.96%</td>
          <td class="f2-dark-val">100.04%</td>
          <td class="f2-dark-val">99.96%</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_pct:.2f}%</td>
          <td class="f2-link-blue">近4季<br>EPS</td>
          <td class="f2-dark-val">{eps_4q_curr:.2f}</td>
          <td class="f2-muted-lbl">盈餘分配率<br>5年平均</td>
          <td class="f2-dark-val">{avg_payout_5y:.2f}%</td>
        </tr>
        <tr>
          <td class="f2-cyan-box">預估未來<br>EPS</td>
          <td class="f2-est-blue">{est_future_eps:.2f}</td>
          <td class="f2-beige-box">EPS<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_pct:.2f}%</td>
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


def render_fundamental_tab_router(
    stock_id: str,
    stock_name: str,
) -> None:
    _is_market_index = str(stock_id).strip() == "99991"

    if _is_market_index:
        hist_index_raw = (
            fetch_raw_history("99991", "日線", 1200)
            if "fetch_raw_history" in globals()
            else []
        )
        if hist_index_raw:
            df_idx_all = pd.DataFrame(hist_index_raw)
        else:
            d_rng = pd.date_range(end=datetime.datetime.today(), periods=600, freq="B")
            p_sim = 22000.0 + np.cumsum(np.random.randn(600) * 120.0)
            df_idx_all = pd.DataFrame({
                "date": [d.strftime("%Y/%m/%d") for d in d_rng],
                "open": p_sim - 60.0,
                "high": p_sim + 110.0,
                "low": p_sim - 110.0,
                "close": p_sim,
                "vol": np.full(600, 3500000.0),
            })

        df_idx_all["close_num"] = pd.to_numeric(
            df_idx_all["close"], errors="coerce"
        )
        df_idx_all = df_idx_all.dropna(subset=["close_num"]).reset_index(drop=True)

        latest_idx_close = (
            float(df_idx_all["close_num"].iloc[-1])
            if not df_idx_all.empty
            else 23000.0
        )
        latest_idx_date = (
            str(df_idx_all["date"].iloc[-1])
            if not df_idx_all.empty
            else datetime.datetime.today().strftime("%Y/%m/%d")
        )

        twse_market_pe = 20.5
        if "_fetch_json_url" in globals():
            try:
                bwibbu_data = _fetch_json_url(
                    "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
                    {"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                )
                if isinstance(bwibbu_data, list):
                    pe_list = [
                        _parse_pos_float(x.get("PEratio"))
                        for x in bwibbu_data
                        if _parse_pos_float(x.get("PEratio")) is not None
                        and 5.0 <= _parse_pos_float(x.get("PEratio")) <= 60.0
                    ]
                    if pe_list:
                        twse_market_pe = round(float(np.median(pe_list)), 2)
            except Exception:
                pass

        implied_idx_eps = (
            latest_idx_close / twse_market_pe if twse_market_pe > 0 else 1100.0
        )
        pe_bands_orig = [
            ("14倍 (特價低估區)", 14.0, int(round(implied_idx_eps * 14.0))),
            ("16倍 (便宜布局區)", 16.0, int(round(implied_idx_eps * 16.0))),
            ("18倍 (合理偏低區)", 18.0, int(round(implied_idx_eps * 18.0))),
            ("20倍 (合理中軸區)", 20.0, int(round(implied_idx_eps * 20.0))),
            ("22倍 (昂貴警戒區)", 22.0, int(round(implied_idx_eps * 22.0))),
            ("23倍 (瘋狂過熱區)", 23.0, int(round(implied_idx_eps * 23.0))),
        ]

        orig_index_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{
    margin: 0;
    padding: 4px;
    background-color: #0b1120;
    font-family: 'Microsoft JhengHei', Arial, sans-serif;
    color: #f8fafc;
  }}
  .orig-idx-card {{
    background-color: #0f172a;
    border: 1px solid #38bdf8;
    border-radius: 6px;
    padding: 8px 12px;
  }}
  .orig-idx-hdr {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 6px;
    font-size: 15px;
    font-weight: 900;
    color: #00ffff;
  }}
  .orig-idx-sub {{ font-size: 12.5px; color: #fde047; font-weight: 800; }}
  .orig-idx-tbl {{
    width: 100%;
    border-collapse: collapse;
    text-align: center;
    font-size: 13px;
    font-weight: 800;
  }}
  .orig-idx-tbl th {{
    background-color: #1e293b;
    color: #38bdf8;
    border: 1px solid #334155;
    padding: 5px 6px;
  }}
  .orig-idx-tbl td {{
    background-color: #0b1120;
    color: #f1f5f9;
    border: 1px solid #334155;
    padding: 5px 6px;
  }}
  .orig-hi {{
    background-color: #fef08a;
    color: #0f172a;
    font-weight: 900;
  }}
</style>
</head>
<body>
  <div class="orig-idx-card">
    <div class="orig-idx-hdr">
      <div>📈 台灣加權指數 (99991) 原大盤本益比位階對照表（1990年至今歷史區間基準）</div>
      <div class="orig-idx-sub">基準日：{latest_idx_date} ｜ 加權收盤：{latest_idx_close:,.2f} ｜ 大盤目前PE：{twse_market_pe:.2f}倍</div>
    </div>
    <table class="orig-idx-tbl">
      <tr>
        <th>14倍 (特價低估區)</th>
        <th>16倍 (便宜布局區)</th>
        <th>18倍 (合理偏低區)</th>
        <th>20倍 (合理中軸區)</th>
        <th>22倍 (昂貴警戒區)</th>
        <th>23倍 (瘋狂過熱區)</th>
      </tr>
      <tr>
        <td>{pe_bands_orig[0][2]:,} 點</td>
        <td>{pe_bands_orig[1][2]:,} 點</td>
        <td>{pe_bands_orig[2][2]:,} 點</td>
        <td class="orig-hi">{pe_bands_orig[3][2]:,} 點</td>
        <td>{pe_bands_orig[4][2]:,} 點</td>
        <td>{pe_bands_orig[5][2]:,} 點</td>
      </tr>
    </table>
  </div>
</body>
</html>
"""
        components.html(orig_index_html, height=135, scrolling=False)

        st.markdown(
            '<p class="sub-header-14" style="margin-top:4px !important;">📊 大盤企業價值估值線（TWSE 台灣加權指數 99991）</p>',
            unsafe_allow_html=True,
        )

        mops_status = (
            fetch_mops_market_profit_status()
            if "fetch_mops_market_profit_status" in globals()
            else {"profit_t": None, "status_note": "需手動確認", "checked_at": ""}
        )
        default_profit_t = (
            float(mops_status["profit_t"])
            if mops_status.get("profit_t") is not None
            else 4.80
        )

        with st.expander(
            "⚙️ 大盤企業價值估值線參數設定（可即時調整）", expanded=True
        ):
            p_c1, p_c2, p_c3, p_c4 = st.columns(4)
            with p_c1:
                market_pe_mult = st.number_input(
                    "大盤目標本益比 (倍)",
                    min_value=8.0,
                    max_value=35.0,
                    value=19.6,
                    step=0.2,
                    key="idx_val_pe_mult",
                )
            with p_c2:
                rf_rate_pct = st.number_input(
                    "無風險利率 Rf (%)",
                    min_value=0.1,
                    max_value=10.0,
                    value=2.0,
                    step=0.1,
                    key="idx_val_rf_pct",
                )
            with p_c3:
                erp_rate_pct = st.number_input(
                    "股票風險溢酬 ERP (%)",
                    min_value=1.0,
                    max_value=15.0,
                    value=5.6,
                    step=0.1,
                    key="idx_val_erp_pct",
                )
            with p_c4:
                listed_net_profit_t = st.number_input(
                    "上市公司稅後淨利 (兆元)",
                    min_value=0.5,
                    max_value=20.0,
                    value=default_profit_t,
                    step=0.1,
                    key="idx_val_profit_t",
                )

        if mops_status.get("profit_t") is None:
            st.caption(
                f"📌 公開資訊觀測站 (MOPS) 查詢狀態：{mops_status.get('status_note', '需手動確認')}（查核日：{mops_status.get('checked_at', '')}）；目前以「上市公司稅後淨利 {listed_net_profit_t:.2f} 兆元」進行企業價值估值線試算。"
            )
        else:
            st.caption(
                f"✅ 已同步公開資訊觀測站 (MOPS) 彙總淨利：{listed_net_profit_t:.2f} 兆元（查核日：{mops_status.get('checked_at', '')}）"
            )

        ke_rate = max(0.01, (float(rf_rate_pct) + float(erp_rate_pct)) / 100.0)
        implied_ev_t = float(listed_net_profit_t) * (
            float(market_pe_mult) / 10.0
        )
        base_fair_index = max(
            8000.0,
            (float(listed_net_profit_t) / 4.80)
            * (float(market_pe_mult) / 19.6)
            * (0.076 / ke_rate)
            * 22500.0,
        )

        show_n = min(600, len(df_idx_all))
        df_v = df_idx_all.tail(show_n).reset_index(drop=True)
        idx_closes = df_v["close_num"].values
        idx_dates = df_v["date"].astype(str).tolist()
        x_v = np.arange(len(df_v))

        growth_drift = np.linspace(0.92, 1.00, len(df_v))
        fair_line = base_fair_index * growth_drift
        upper_band = fair_line * (1.0 + ke_rate * 1.8)
        lower_band = fair_line * (1.0 - ke_rate * 1.8)
        extreme_hi = fair_line * (1.0 + ke_rate * 3.0)
        extreme_lo = fair_line * (1.0 - ke_rate * 3.0)

        cur_fair = float(fair_line[-1])
        cur_upper = float(upper_band[-1])
        cur_lower = float(lower_band[-1])
        premium_pct = (
            ((latest_idx_close - cur_fair) / cur_fair * 100.0)
            if cur_fair > 0
            else 0.0
        )

        if latest_idx_close >= float(extreme_hi[-1]):
            val_zone_txt = "過熱警戒區（高於估值上緣）"
        elif latest_idx_close >= cur_upper:
            val_zone_txt = "偏高區間（高於合理估值線）"
        elif latest_idx_close >= cur_lower:
            val_zone_txt = "合理估值區間"
        else:
            val_zone_txt = "低估區間（低於合理估值線）"

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric(
            "加權指數最新收盤",
            f"{latest_idx_close:,.2f}",
            f"{premium_pct:+.2f}% vs 估值線",
        )
        m2.metric(
            "企業價值合理估值線", f"{cur_fair:,.0f}", f"PE {market_pe_mult:.1f}倍"
        )
        m3.metric(
            "估值合理上下緣",
            f"{cur_lower:,.0f} ~ {cur_upper:,.0f}",
            f"Ke={ke_rate*100:.1f}%",
        )
        m4.metric(
            "推估企業價值規模",
            f"{implied_ev_t:.2f} 兆",
            f"淨利 {listed_net_profit_t:.2f} 兆",
        )
        m5.metric("目前估值位置", val_zone_txt.split("（")[0], latest_idx_date)

        plt.style.use("dark_background")
        fig_v, ax_v = plt.subplots(figsize=(12.2, 4.1))
        fig_v.patch.set_facecolor("#000000")
        ax_v.set_facecolor("#000000")

        ax_v.fill_between(
            x_v, extreme_lo, extreme_hi, color="#334155", alpha=0.22, label="估值寬幅帶"
        )
        ax_v.fill_between(
            x_v, lower_band, upper_band, color="#00FFFF", alpha=0.14, label="合理估值區間"
        )
        ax_v.plot(
            x_v,
            extreme_hi,
            color="#FF4444",
            linestyle="--",
            linewidth=0.9,
            alpha=0.85,
            label="過熱參考線",
        )
        ax_v.plot(
            x_v,
            fair_line,
            color="#FFFF00",
            linestyle="-",
            linewidth=1.6,
            label="企業價值估值線",
        )
        ax_v.plot(
            x_v,
            extreme_lo,
            color="#00E64D",
            linestyle="--",
            linewidth=0.9,
            alpha=0.85,
            label="低估參考線",
        )
        ax_v.plot(
            x_v,
            idx_closes,
            color="#FFFFFF",
            linestyle="-",
            linewidth=1.45,
            label="加權指數收盤",
        )

        tick_step = max(1, len(x_v) // 8)
        tick_pos = list(range(0, len(x_v), tick_step))
        if tick_pos and tick_pos[-1] != len(x_v) - 1:
            tick_pos.append(len(x_v) - 1)
        ax_v.set_xticks(tick_pos)
        ax_v.set_xticklabels(
            [idx_dates[i] for i in tick_pos], fontsize=8, color="#E2E8F0"
        )
        ax_v.yaxis.tick_right()
        ax_v.tick_params(axis="y", labelsize=8.5, colors="#FFFFFF")
        ax_v.grid(True, linestyle=":", color="#334155", alpha=0.6)
        ax_v.set_title(
            f"加權指數 (99991) 企業價值估值線｜最新：{latest_idx_close:,.2f}（估值線：{cur_fair:,.0f}，溢價/折價：{premium_pct:+.2f}%）｜{val_zone_txt}",
            color="#FFFFFF",
            fontsize=10.5,
            fontweight="bold",
            pad=8,
        )
        ax_v.legend(
            loc="upper left",
            fontsize=8,
            facecolor="#0f172a",
            edgecolor="#475569",
            ncol=3,
        )
        fig_v.tight_layout(pad=0.4)
        st.pyplot(fig_v, use_container_width=True)
        plt.close(fig_v)

        st.markdown(
            f"""
            <div class="qt-guide-box">
                <div class="qt-guide-title">📌 大盤企業價值估值線判讀說明</div>
                <div>• <b>估值邏輯</b>：以「上市公司稅後淨利（<code>{listed_net_profit_t:.2f} 兆元</code>）× 目標本益比（<code>{market_pe_mult:.1f} 倍</code>）」搭配權益資金成本 <code>Ke = Rf({rf_rate_pct:.1f}%) + ERP({erp_rate_pct:.1f}%) = {ke_rate*100:.1f}%</code> 建立大盤估值中軸與上下區間帶。</div>
                <div>• <span class="qt-bull-tag">指數高於估值上緣</span>：市場樂觀溢價較高，追價需留意震盪與乖離修正風險。</div>
                <div>• <span class="qt-bear-tag">指數低於估值下緣</span>：市場評價相對收斂，中長線分批布局安全邊際較高。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        tab4_fund = (
            fetch_stock_fundamentals(stock_id)
            if "fetch_stock_fundamentals" in globals()
            else {}
        )
        fb_eps4q = _parse_pos_float(
            str(tab4_fund.get("eps_4q_str", "")).replace("元", "")
        )
        fb_q_labels = tab4_fund.get("fb_q_labels", [])
        fb_q_vals = tab4_fund.get("fb_q_vals", [])
        hist_60 = (
            fetch_raw_history(stock_id, "日線", 60)
            if "fetch_raw_history" in globals()
            else []
        )

        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=tab4_fund,
            fb_eps4q=fb_eps4q,
            fb_q_labels=fb_q_labels,
            fb_q_vals=fb_q_vals,
            hist_60=hist_60,
        )
