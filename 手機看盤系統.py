import base64
import json
import os
from datetime import datetime
from io import BytesIO

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from 共用資料核心 import (
    ALL_STRATEGIES,
    BAR_DOWN_COLOR,
    BAR_UP_COLOR,
    BG_COLOR,
    EXCEL_FILENAME,
    FEIHU_BAR_STEPS,
    GRID_COLOR,
    IND_LINE_WIDTH,
    INDICATOR_BUTTONS,
    MA_COLOR_MAP,
    MA_LINE_WIDTH,
    OUTPUT_CSV,
    PANEL_BG,
    QT_SPIKE_RATIO,
    build_bar_analysis_snapshot,
    build_bar_fundamental_snap,
    classify_valuation_tier,
    clean_code,
    clean_num_fubon,
    eval_qt_bottom_accum_metrics,
    fetch_fubon_4q_eps,
    fetch_fubon_fig1_bundle,
    fetch_fubon_zcq_statement,
    fetch_mops_market_profit_status,
    fetch_raw_history,
    fetch_stock_fundamentals,
    fetch_twse_60d_rolling_pe,
    filter_chip_candidates,
    find_stock_index_by_code,
    get_continuous_stock_df,
    get_csv_fundamental_valuation,
    get_bright_effect,
    load_stock_list,
    parse_pos_float,
    pyramid_link,
    resolve_fund_val_csv_path,
    series_with_fallback,
    setup_matplotlib_font,
    trunc_2dec,
)

# ---------------------------------------------------------
# 1. iPhone 17 Pro Max 頁面設定與觸控友善 CSS
# ---------------------------------------------------------
st.set_page_config(
    page_title="手機看盤籌碼系統 (iPhone 17 Pro Max)",
    layout="centered",
    initial_sidebar_state="collapsed",
)

setup_matplotlib_font()

st.markdown(
    """
    <style>
        html, body, [data-testid="stAppViewContainer"], .main {
            height: auto !important;
            min-height: 100dvh !important;
            max-height: none !important;
            overflow-y: auto !important;
            overflow-x: hidden !important;
            background-color: #000000 !important;
            color: #f8fafc !important;
            -webkit-tap-highlight-color: transparent;
        }
        header[data-testid="stHeader"] {
            display: flex !important;
            visibility: visible !important;
            background: transparent !important;
            height: 2rem !important;
            min-height: 2rem !important;
        }
        footer { display: none !important; }

        .block-container {
            padding-top: 0.35rem !important;
            padding-bottom: env(safe-area-inset-bottom, 1.5rem) !important;
            padding-left: 0.35rem !important;
            padding-right: 0.35rem !important;
            max-width: 460px !important;
            margin: 0 auto !important;
        }

        [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            gap: 4px !important;
            align-items: center !important;
            margin-top: 2px !important;
            margin-bottom: 4px !important;
        }

        .stButton button {
            background-color: #141923 !important;
            color: #00ffff !important;
            border: 1px solid #00ffff !important;
            border-radius: 6px !important;
            font-weight: 700 !important;
            font-size: 12px !important;
            min-height: 34px !important;
            height: 34px !important;
            line-height: 1.1 !important;
            padding: 0 6px !important;
            white-space: nowrap !important;
        }
        .stButton button:active {
            background-color: #00ffff !important;
            color: #000000 !important;
        }

        [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            min-height: 34px !important;
            height: 34px !important;
            background-color: #141923 !important;
            border-color: #334155 !important;
            border-radius: 6px !important;
            font-size: 12.5px !important;
            font-weight: 700 !important;
            color: #f8fafc !important;
        }

        div[data-testid="stPills"] button {
            min-height: 32px !important;
            height: 32px !important;
            font-size: 12px !important;
            font-weight: 700 !important;
            border-radius: 6px !important;
            padding: 0 6px !important;
        }

        .mob-sub-title {
            font-size: 15px !important;
            font-weight: 800 !important;
            color: #ffffff !important;
            margin: 6px 0 6px 0 !important;
            padding: 4px 2px !important;
            border-left: 3px solid #00ffff;
            padding-left: 8px !important;
        }

        .qt-guide-box {
            background-color: #0c1017;
            border: 1px solid #00ffff;
            border-radius: 8px;
            padding: 8px 10px;
            margin: 4px 0 6px 0;
            color: #f8fafc;
            font-size: 12px;
            line-height: 1.5;
        }
        .qt-guide-title {
            color: #ffff00;
            font-weight: 800;
            font-size: 13px;
            margin-bottom: 4px;
        }
        .qt-bull-tag { color: #ff4444; font-weight: 800; }
        .qt-bear-tag { color: #00e64d; font-weight: 800; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# 2. Session State 初始化
# ---------------------------------------------------------
stock_options, stock_df = load_stock_list()
ID_TO_NAME = dict(
    zip(
        stock_df["代碼"].astype(str).str.strip().str.zfill(4),
        stock_df["名稱"].astype(str).str.strip(),
    )
)

MOBILE_DEFAULTS = {
    "m_selected_index": 0,
    "m_stock_version": 0,
    "m_mode": "📈 K線圖",
    "m_period": "日線",
    "m_bars": 120,
    "m_pan": 0,
    "m_indicator": "組合",
    "m_strat": "主力底部吃貨",
    "m_show_qt_guide": False,
    "m_chip_thresh": 0.00,
    "m_chip_results": [],
    "m_ma_map": {
        "5": True,
        "10": False,
        "20": True,
        "35": False,
        "60": True,
        "120": False,
        "200": False,
        "分割": False,
        "布林": False,
    },
}

for k, v in MOBILE_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v.copy() if isinstance(v, dict) else v


def step_mobile_stock(delta):
    n = len(stock_options)
    if n <= 0:
        return
    cur = int(st.session_state.m_selected_index) % n
    st.session_state.m_selected_index = (cur + delta) % n
    st.session_state.m_pan = 0
    st.session_state.m_stock_version += 1
    st.rerun()


def step_mobile_bars(direction):
    cur = int(st.session_state.m_bars)
    if direction < 0:
        smaller = [v for v in FEIHU_BAR_STEPS if v < cur]
        st.session_state.m_bars = smaller[-1] if smaller else FEIHU_BAR_STEPS[0]
    else:
        larger = [v for v in FEIHU_BAR_STEPS if v > cur]
        st.session_state.m_bars = larger[0] if larger else FEIHU_BAR_STEPS[-1]
    st.rerun()


def jump_mobile_chart(code_str, name_str=""):
    c = clean_code(code_str)
    idx = find_stock_index_by_code(c, stock_options)
    if idx != -1:
        st.session_state.m_selected_index = idx
    else:
        opt = f"{c} {name_str}".strip()
        if opt not in stock_options:
            stock_options.insert(0, opt)
        st.session_state.m_selected_index = 0
    st.session_state.m_stock_version += 1
    st.session_state.m_pan = 0
    st.session_state.m_mode = "📈 K線圖"
    st.rerun()


# ---------------------------------------------------------
# 3. 頂部雙列工具列（iPhone 17 Pro Max 單手好按）
# ---------------------------------------------------------
if st.session_state.m_selected_index >= len(stock_options):
    st.session_state.m_selected_index = 0

row1_c1, row1_c2, row1_c3 = st.columns([2.3, 0.75, 0.75])
with row1_c1:
    picked_stock = st.selectbox(
        "股票選單",
        stock_options,
        index=st.session_state.m_selected_index,
        label_visibility="collapsed",
        key=f"m_stock_box_{st.session_state.m_stock_version}",
    )
    try:
        st.session_state.m_selected_index = stock_options.index(picked_stock)
    except Exception:
        st.session_state.m_selected_index = 0

stock_parts = picked_stock.split()
stock_id = stock_parts[0]
stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

with row1_c2:
    if st.button("▲上檔", key="m_prev_btn", use_container_width=True):
        step_mobile_stock(-1)
with row1_c3:
    if st.button("▼下檔", key="m_next_btn", use_container_width=True):
        step_mobile_stock(+1)

row2_c1, row2_c2, row2_c3, row2_c4, row2_c5 = st.columns([0.92, 0.92, 0.92, 0.92, 1.05])
mode_buttons = [
    ("K線圖", "📈 K線圖", row2_c1),
    ("9大策略", "⚡ 9大策略", row2_c2),
    ("大戶總表", "📋 大戶總表", row2_c3),
    ("基本面", "📊 基本面", row2_c4),
]
for b_lbl, target_m, col_box in mode_buttons:
    with col_box:
        is_sel = st.session_state.m_mode == target_m
        if st.button(b_lbl, key=f"m_nav_{target_m}", use_container_width=True):
            st.session_state.m_mode = target_m
            st.rerun()
        if is_sel:
            st.markdown(
                f"<style>div.st-key-m_nav_{target_m.replace(' ', '_')} button {{"
                " background-color:#ffff00 !important; color:#000000 !important;"
                " border:1px solid #ffffff !important; font-weight:900 !important;"
                " }}</style>",
                unsafe_allow_html=True,
            )

with row2_c5:
    period_list = ["日線", "5分", "15分", "30分", "60分", "週線", "月線"]
    p_idx = period_list.index(st.session_state.m_period) if st.session_state.m_period in period_list else 0
    picked_period = st.selectbox(
        "週期",
        period_list,
        index=p_idx,
        label_visibility="collapsed",
        key="m_period_select",
    )
    st.session_state.m_period = picked_period

active_mode = st.session_state.m_mode

# =========================================================
# 分頁 1：📈 K線圖（iPhone 17 Pro Max 直向最佳化）
# =========================================================
if active_mode == "📈 K線圖":
    ma_quick = ["5", "20", "60", "120", "布林", "分割"]
    ma_cols = st.columns(len(ma_quick))
    for i_m, m_k in enumerate(ma_quick):
        with ma_cols[i_m]:
            flag_on = bool(st.session_state.m_ma_map.get(m_k, False))
            if st.button(m_k, key=f"m_ma_{m_k}", use_container_width=True):
                st.session_state.m_ma_map[m_k] = not flag_on
                st.rerun()
            if flag_on:
                l_col = MA_COLOR_MAP.get(m_k, "#00FFFF")
                st.markdown(
                    f"<style>div.st-key-m_ma_{m_k} button {{"
                    f" background-color:{l_col} !important; color:#000000 !important;"
                    " border:1px solid #ffffff !important; font-weight:900 !important;"
                    " }}</style>",
                    unsafe_allow_html=True,
                )

    picked_ind = st.pills(
        "指標組合",
        INDICATOR_BUTTONS,
        default=st.session_state.m_indicator if st.session_state.m_indicator in INDICATOR_BUTTONS else "組合",
        selection_mode="single",
        label_visibility="collapsed",
        key="m_ind_pills",
    ) or "組合"
    st.session_state.m_indicator = picked_ind

    pan_cur = int(st.session_state.m_pan)
    pan_step = max(5, int(st.session_state.m_bars) // 5)
    z_cols = st.columns([0.65, 0.65, 0.65, 0.65, 0.75, 1.05])
    with z_cols[0]:
        if st.button("↓縮", key="m_zoom_in", use_container_width=True):
            step_mobile_bars(-1)
    with z_cols[1]:
        if st.button("↑擴", key="m_zoom_out", use_container_width=True):
            step_mobile_bars(+1)
    with z_cols[2]:
        if st.button("←平", key="m_pan_l", use_container_width=True):
            st.session_state.m_pan = pan_cur + pan_step
            st.rerun()
    with z_cols[3]:
        if st.button("平→", key="m_pan_r", use_container_width=True):
            st.session_state.m_pan = max(0, pan_cur - pan_step)
            st.rerun()
    with z_cols[4]:
        if st.button("最新", key="m_pan_0", use_container_width=True):
            st.session_state.m_pan = 0
            st.rerun()
    with z_cols[5]:
        q_lbl = "關說明" if st.session_state.m_show_qt_guide else "Q/T說明"
        if st.button(q_lbl, key="m_qt_btn", use_container_width=True):
            st.session_state.m_show_qt_guide = not st.session_state.m_show_qt_guide
            st.rerun()

    st.caption(f"根數：{st.session_state.m_bars} 根" + (f"（平移 -{pan_cur}）" if pan_cur > 0 else "（最新）"))

    if st.session_state.m_show_qt_guide:
        st.markdown(
            f"""
            <div class="qt-guide-box">
                <div class="qt-guide-title">📌 Q/T（每筆均量）快速判讀</div>
                <div>• <span class="qt-bull-tag">低檔 Q/T 放大（≥ {QT_SPIKE_RATIO:.2f}x）</span>：相對低檔或季線下放量，可能大戶進場。</div>
                <div>• <span class="qt-bear-tag">高檔 Q/T 放大（≥ {QT_SPIKE_RATIO:.2f}x）</span>：相對高檔放量，留意大戶調節。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    k_days_choice = int(st.session_state.m_bars)
    ma_map = st.session_state.m_ma_map
    df, big_holder, sheep_holder, _, _, _ = get_continuous_stock_df(
        stock_id,
        target_days=k_days_choice,
        period_type=st.session_state.m_period,
        pan_offset=pan_cur,
    )

    ma_config = {
        k: (int(k), ma_map.get(k, k == "60"), MA_COLOR_MAP[k])
        for k in ["5", "10", "20", "35", "60", "120", "200"]
    }
    show_fib = ma_map.get("分割", False)
    show_boll = ma_map.get("布林", False)

    n_len = len(df)
    deduct_indices = {
        p: (n_len - p if 0 <= (n_len - p) < n_len else 0)
        for p in [5, 35, 65, 120, 200]
    }
    body_colors = [
        BAR_UP_COLOR if c >= o else BAR_DOWN_COLOR
        for o, c in zip(df["open"], df["close"])
    ]
    macd_bar_colors = [
        BAR_UP_COLOR if osc >= 0 else BAR_DOWN_COLOR for osc in df["macd_osc"]
    ]
    band_macd_bar_colors = [
        BAR_UP_COLOR if osc >= 0 else BAR_DOWN_COLOR
        for osc in df["band_macd_osc"]
    ]

    plt.style.use("dark_background")
    is_wave_mode = picked_ind == "波段"
    is_combo_mode = picked_ind == "組合"
    is_combo1_mode = picked_ind == "組合1"
    is_combo2_mode = picked_ind == "組合2"
    is_combo3_mode = picked_ind == "組合3"
    is_four_pane = any([is_wave_mode, is_combo_mode, is_combo1_mode, is_combo2_mode, is_combo3_mode])

    # 專為 iPhone 17 Pro Max 直向螢幕調整比例與字級
    fig = plt.figure(figsize=(7.6, 5.6))
    if is_four_pane:
        gs = fig.add_gridspec(4, 1, height_ratios=[3.3, 0.75, 0.75, 0.75], hspace=0.04)
        ax1 = fig.add_subplot(gs[0])
        ax_sub1 = fig.add_subplot(gs[1], sharex=ax1)
        ax_sub2 = fig.add_subplot(gs[2], sharex=ax1)
        ax_sub3 = fig.add_subplot(gs[3], sharex=ax1)
        axes = [ax1, ax_sub1, ax_sub2, ax_sub3]
    else:
        gs = fig.add_gridspec(3, 1, height_ratios=[3.6, 1.15, 1.25], hspace=0.06)
        ax1 = fig.add_subplot(gs[0])
        ax_sub1 = fig.add_subplot(gs[1], sharex=ax1)
        ax_sub2 = fig.add_subplot(gs[2], sharex=ax1)
        ax_sub3 = None
        axes = [ax1, ax_sub1, ax_sub2]

    for ax in [fig] + list(axes):
        ax.set_facecolor(BG_COLOR)
    fig.patch.set_facecolor(BG_COLOR)
    x = np.arange(len(df))

    ax1.set_facecolor(PANEL_BG)
    ax1.vlines(x, df["low"], df["high"], color=body_colors, linewidth=0.85, zorder=2)
    body_bottom = np.minimum(df["open"].values, df["close"].values)
    body_height = np.maximum(np.abs(df["close"].values - df["open"].values), 0.01)
    ax1.bar(
        x,
        body_height,
        bottom=body_bottom,
        width=0.76,
        color=body_colors,
        edgecolor="none",
        zorder=3,
    )

    x_min_bar = -1.0
    pad_right_bars = max(4, int(len(x) * 0.10))
    x_max_bar = float(len(x) + pad_right_bars)

    if not df.empty:
        p_max = float(df["high"].max())
        p_min = float(df["low"].min())
        p_range = p_max - p_min if p_max != p_min else 1.0
        ax1.set_ylim(p_min - p_range * 0.16, p_max + p_range * 0.22)
        ax1.set_xlim(x_min_bar, x_max_bar)

        high_idx = int(df["high"].values.argmax())
        low_idx = int(df["low"].values.argmin())
        high_val = float(df["high"].iloc[high_idx])
        low_val = float(df["low"].iloc[low_idx])

        t_hi = ax1.text(
            float(high_idx),
            high_val + p_range * 0.02,
            f"▲高:{high_val:.2f}",
            color="#FF5555",
            fontsize=8.5,
            fontweight="bold",
            ha="center",
            va="bottom",
            zorder=8,
        )
        t_hi.set_path_effects(get_bright_effect("#000000", 2.4))

        t_lo = ax1.text(
            float(low_idx),
            low_val - p_range * 0.02,
            f"▼低:{low_val:.2f}",
            color="#00FF88",
            fontsize=8.5,
            fontweight="bold",
            ha="center",
            va="top",
            zorder=8,
        )
        t_lo.set_path_effects(get_bright_effect("#000000", 2.4))

    for count_days, idx_pos in deduct_indices.items():
        ax1.axvline(x=idx_pos, color="#00FFFF", linestyle="--", linewidth=0.8, alpha=0.35)
        t_num = ax1.text(
            idx_pos,
            df["low"].min(),
            f"{count_days}",
            color="#00FFFF",
            fontsize=8.0,
            ha="center",
            va="bottom",
        )
        t_num.set_path_effects(get_bright_effect("#000000", 2.0))

    for _, (period, is_show, color) in ma_config.items():
        if is_show:
            ax1.plot(
                x,
                df[f"ma_{period}"].ffill().bfill().values,
                linewidth=max(0.75, MA_LINE_WIDTH * 1.8),
                color=color,
                zorder=4,
            )

    if show_boll and not df.empty:
        b_up_arr = df["boll_up"].ffill().bfill().values
        b_mid_arr = df["boll_mid"].ffill().bfill().values
        b_dn_arr = df["boll_dn"].ffill().bfill().values
        ax1.plot(x, b_up_arr, linewidth=0.85, color="#FF66AA", linestyle="--", zorder=3)
        ax1.plot(x, b_mid_arr, linewidth=0.85, color="#38BDF8", linestyle="-", zorder=3)
        ax1.plot(x, b_dn_arr, linewidth=0.85, color="#4ADE80", linestyle="--", zorder=3)
        ax1.fill_between(x, b_dn_arr, b_up_arr, color="#38BDF8", alpha=0.07, zorder=1)

    if show_fib and not df.empty:
        max_p = float(df["high"].max())
        min_p = float(df["low"].min())
        diff_p = max_p - min_p
        fib_levels = [
            (0.0, "0%", max_p),
            (0.382, "38.2%", max_p - diff_p * 0.382),
            (0.5, "50.0%", max_p - diff_p * 0.5),
            (0.618, "61.8%", max_p - diff_p * 0.618),
            (1.0, "100%", min_p),
        ]
        x_right_limit = ax1.get_xlim()[1]
        for _, label_txt, price_val in fib_levels:
            ax1.axhline(price_val, color="#00FFFF", linestyle=":", linewidth=1.0, alpha=0.9)
            t_fib = ax1.text(
                x_right_limit - 0.5,
                price_val,
                f" {price_val:.2f} ({label_txt}) ",
                color="#FFFFFF",
                fontsize=7.8,
                va="center",
                ha="right",
                backgroundcolor="#111111",
            )
            t_fib.set_path_effects(get_bright_effect("#000000", 2.0))

    for i in range(len(df)):
        if df["is_buy_signal"].iloc[i]:
            low_p = float(df["low"].iloc[i])
            ax1.annotate(
                "↑",
                xy=(i, low_p),
                xytext=(i, low_p * 0.985),
                ha="center",
                va="top",
                fontsize=11,
                fontweight="bold",
                color="#CC00FF",
            )
        if df["is_sell_signal"].iloc[i]:
            high_p = float(df["high"].iloc[i])
            ax1.annotate(
                "↓",
                xy=(i, high_p),
                xytext=(i, high_p * 1.015),
                ha="center",
                va="bottom",
                fontsize=11,
                fontweight="bold",
                color="#00FFFF",
            )

    ymin_lim, ymax_lim = ax1.get_ylim()
    band_height = (ymax_lim - ymin_lim) * 0.045
    trend_colors = [BAR_UP_COLOR if is_b else BAR_DOWN_COLOR for is_b in df["long_trend"]]
    ax1.bar(x, np.full(len(x), band_height), bottom=ymin_lim, width=1.0, color=trend_colors, edgecolor="none", zorder=2)

    def _style_ax(ax_obj, show_x=False):
        ax_obj.yaxis.tick_right()
        ax_obj.tick_params(axis="y", labelsize=7.5, pad=1.0, colors="#FFFFFF")
        if show_x:
            ax_obj.tick_params(axis="x", bottom=True, labelbottom=True, labelsize=7.5, colors="#FFFFFF")
        else:
            ax_obj.tick_params(axis="x", bottom=False, labelbottom=False)
        ax_obj.grid(True, which="both", linestyle="--", color=GRID_COLOR, alpha=0.5)

    def _plot_kdj(ax_k):
        ax_k.set_facecolor(PANEL_BG)
        ax_k.plot(x, df["kdj_k"], linewidth=max(0.85, IND_LINE_WIDTH * 1.4), color="#FF00FF")
        ax_k.plot(x, df["kdj_d"], linewidth=max(0.85, IND_LINE_WIDTH * 1.4), color="#00FFFF")
        ax_k.plot(x, df["kdj_j"], linewidth=max(0.85, IND_LINE_WIDTH * 1.4), color="#FFFFFF")
        ax_k.axhline(80, color="#FF6666", linestyle="--", linewidth=0.75, alpha=0.7)
        ax_k.axhline(20, color="#00E64D", linestyle="--", linewidth=0.75, alpha=0.7)

    def _plot_rsi(ax_r):
        ax_r.set_facecolor(PANEL_BG)
        ax_r.plot(x, df["rsi_6"], linewidth=0.9, color="#FF00FF")
        ax_r.plot(x, df["rsi_12"], linewidth=0.9, color="#00FFFF")
        ax_r.axhline(80, color="#FF6666", linestyle="--", linewidth=0.7, alpha=0.5)
        ax_r.axhline(20, color="#00E64D", linestyle="--", linewidth=0.7, alpha=0.5)

    def _plot_wr(ax_w):
        ax_w.set_facecolor(PANEL_BG)
        ax_w.plot(x, df["w_r"], linewidth=0.9, color="#FFFF00")
        ax_w.axhline(-20, color="#FF6666", linestyle="--", linewidth=0.7, alpha=0.5)
        ax_w.axhline(-80, color="#00E64D", linestyle="--", linewidth=0.7, alpha=0.5)

    def _plot_macd(ax_m):
        ax_m.set_facecolor(PANEL_BG)
        ax_m.bar(x, df["macd_osc"], width=0.75, color=macd_bar_colors, edgecolor="none")
        ax_m.plot(x, df["macd_dif"], linewidth=0.85, color="#FF00FF")
        ax_m.plot(x, df["macd_dem"], linewidth=0.85, color="#00FFFF")
        ax_m.axhline(0, color="#777777", linestyle=":", linewidth=0.9)

    def _plot_bias(ax_b):
        ax_b.set_facecolor(PANEL_BG)
        ax_b.plot(x, df["bias_val"], linewidth=0.85, color="#FFFF00")
        ax_b.axhline(0, color="#777777", linestyle=":", linewidth=0.9)

    def _plot_qt(ax_q):
        ax_q.set_facecolor(PANEL_BG)
        ax_q.plot(x, df["qt"].ffill().bfill().values, linewidth=1.0, color="#FFFF00")
        ax_q.plot(x, df["qt_ma"].ffill().bfill().values, linewidth=0.85, color="#00FFFF", linestyle="--")

    def _plot_chip(ax_c):
        ax_c.set_facecolor(PANEL_BG)
        n_b = len(x)
        b_raw = np.asarray(big_holder, dtype=float)
        s_raw = np.asarray(sheep_holder, dtype=float)
        b_p = b_raw[-n_b:] if len(b_raw) >= n_b else np.pad(b_raw, (n_b - len(b_raw), 0), mode="edge")
        s_p = s_raw[-n_b:] if len(s_raw) >= n_b else np.pad(s_raw, (n_b - len(s_raw), 0), mode="edge")
        ax_c.plot(x, b_p, color="#FF3333", linewidth=1.2)
        ax_c.plot(x, s_p, color="#00E64D", linewidth=1.2)

    def _plot_vol(ax_v):
        ax_v.set_facecolor(PANEL_BG)
        ax_v.bar(x, df["vol"], width=0.75, color=body_colors, edgecolor="none")
        ax_v.plot(x, df["vol_ma5"], linewidth=0.8, color="#FFFF00")
        ax_v.plot(x, df["vol_ma20"], linewidth=0.8, color="#FF9900")

    def _plot_qt_bar(ax_qb):
        ax_qb.set_facecolor(PANEL_BG)
        bar_cols = df["qt_color"].tolist() if "qt_color" in df.columns else ["#4A90E2"] * len(x)
        ax_qb.bar(x, df["qt"].ffill().bfill().values, width=0.72, color=bar_cols, edgecolor="none", alpha=0.85)
        ax_qb.plot(x, df["qt_ma"].ffill().bfill().values, linewidth=0.85, color="#00FFFF")

    _style_ax(ax1, show_x=False)
    if is_wave_mode:
        ax_sub1.set_facecolor(PANEL_BG)
        ax_sub1.bar(x, df["band_macd_osc"], width=0.75, color=band_macd_bar_colors, edgecolor="none")
        ax_sub1.plot(x, df["band_macd_dif"], linewidth=0.85, color="#FFFF00")
        ax_sub1.plot(x, df["band_macd_dem"], linewidth=0.85, color="#FF3333")
        _style_ax(ax_sub1, show_x=False)

        ax_sub2.set_facecolor(PANEL_BG)
        ax_sub2.plot(x, df["band_bias_val_rev"], linewidth=0.85, color="#00FFFF")
        _style_ax(ax_sub2, show_x=False)

        ax_sub3.set_facecolor(PANEL_BG)
        ax_sub3.plot(x, df["mtm_val"], linewidth=0.85, color="#FFFF00")
        ax_sub3.plot(x, df["mtm_ma1"], linewidth=0.85, color="#00FF66")
        _style_ax(ax_sub3, show_x=True)
    elif is_combo_mode:
        _plot_kdj(ax_sub1); _style_ax(ax_sub1, False)
        _plot_macd(ax_sub2); _style_ax(ax_sub2, False)
        _plot_vol(ax_sub3); _style_ax(ax_sub3, True)
    elif is_combo1_mode:
        _plot_kdj(ax_sub1); _style_ax(ax_sub1, False)
        _plot_rsi(ax_sub2); _style_ax(ax_sub2, False)
        _plot_wr(ax_sub3); _style_ax(ax_sub3, True)
    elif is_combo2_mode:
        _plot_qt(ax_sub1); _style_ax(ax_sub1, False)
        _plot_chip(ax_sub2); _style_ax(ax_sub2, False)
        _plot_qt_bar(ax_sub3); _style_ax(ax_sub3, True)
    elif is_combo3_mode:
        _plot_macd(ax_sub1); _style_ax(ax_sub1, False)
        _plot_bias(ax_sub2); _style_ax(ax_sub2, False)
        _plot_vol(ax_sub3); _style_ax(ax_sub3, True)
    else:
        ax_sub1.set_facecolor(PANEL_BG); _style_ax(ax_sub1, False)
        _plot_vol(ax_sub2); _style_ax(ax_sub2, True)

    plt.subplots_adjust(left=0.01, right=0.92, top=0.99, bottom=0.04, hspace=0.0)
    fig.canvas.draw()

    ax1_bbox = ax1.get_position()
    ax_sub1_bbox = ax_sub1.get_position()
    ax_sub2_bbox = ax_sub2.get_position()
    ax_sub3_bbox = ax_sub3.get_position() if ax_sub3 is not None else None

    ax_x0, ax_x1 = float(ax1_bbox.x0), float(ax1_bbox.x1)
    ax1_top_frac = float(1.0 - ax1_bbox.y1)
    ax1_bot_frac = float(1.0 - ax1_bbox.y0)
    sub1_top_frac = float(1.0 - ax_sub1_bbox.y1)
    sub2_top_frac = float(1.0 - ax_sub2_bbox.y1)
    sub3_top_frac = float(1.0 - ax_sub3_bbox.y1) if ax_sub3_bbox is not None else 0.0
    p_min_plot, p_max_plot = [float(v) for v in ax1.get_ylim()]

    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=BG_COLOR, edgecolor="none")
    plt.close(fig)
    img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    fund_data = fetch_stock_fundamentals(stock_id)
    payload_rows = []
    total_bars_cnt = len(df)
    for idx_r in range(total_bars_cnt):
        r = df.iloc[idx_r]
        ma_items_colored = []
        for ma_name, (period, is_show, color) in ma_config.items():
            if is_show:
                v_now = float(r[f"ma_{period}"])
                v_prev = float(df[f"ma_{period}"].iloc[idx_r - 1]) if idx_r > 0 else v_now
                arr = "▲" if v_now >= v_prev else "▼"
                ma_items_colored.append({"text": f"{ma_name}:{v_now:.1f}{arr}", "color": color})
        if show_boll and "boll_mid" in df.columns:
            ma_items_colored.append({"text": f"布林上:{float(r['boll_up']):.1f}", "color": "#FF66AA"})
            ma_items_colored.append({"text": f"中:{float(r['boll_mid']):.1f}", "color": "#38BDF8"})
            ma_items_colored.append({"text": f"下:{float(r['boll_dn']):.1f}", "color": "#4ADE80"})

        snap = build_bar_analysis_snapshot(
            df, big_holder, sheep_holder, idx_r, picked_ind, st.session_state.m_period, stock_id=stock_id
        )
        snap.update(build_bar_fundamental_snap(fund_data, str(r["date"]), float(r["close"])))
        payload_rows.append({
            "rev_no": total_bars_cnt - idx_r,
            "date": str(r["date"]),
            "open": round(float(r["open"]), 2),
            "high": round(float(r["high"]), 2),
            "low": round(float(r["low"]), 2),
            "close": round(float(r["close"]), 2),
            "vol": int(round(float(r["vol"]))),
            "ma_items": ma_items_colored,
            "snap": snap,
        })

    rows_json = json.dumps(payload_rows, ensure_ascii=False)
    init_snap = payload_rows[-1]["snap"] if payload_rows else {}

    mobile_chart_html = f"""
    <style>
      html, body {{
        margin: 0; padding: 0; width: 100%; height: 100%;
        background: #000; overflow: hidden;
        font-family: -apple-system, BlinkMacSystemFont, 'Microsoft JhengHei', sans-serif;
      }}
      #m-chart-wrap {{
        position: relative; width: 100%; height: 100%;
        background: #000; user-select: none; overflow: hidden;
      }}
      .m-hud {{
        position: absolute; top: 28px; left: 6px;
        background: rgba(10, 14, 22, 0.90);
        border: 1px solid #00ffff; border-radius: 6px;
        padding: 5px 7px; font-size: 10.5px; line-height: 1.25;
        color: #fff; pointer-events: none; z-index: 20;
        min-width: 106px; max-width: 126px;
      }}
      .m-hud.hidden {{ display: none !important; }}
      .m-hud-hd {{
        font-weight: 800; border-bottom: 1px solid rgba(255,255,255,0.2);
        padding-bottom: 2px; margin-bottom: 2px; color: #fff;
      }}
      .m-hud-r {{ display: flex; justify-content: space-between; gap: 4px; white-space: nowrap; }}
      .m-lbl {{ color: #cbd5e1; font-weight: 700; }}
      .m-up {{ color: #ff4444; font-weight: 800; }}
      .m-dn {{ color: #00e64d; font-weight: 800; }}
      .m-ac {{ color: #ffd54f; font-weight: 800; }}
      .m-cy {{ color: #00ffff; font-weight: 800; }}
    </style>
    <div id="m-chart-wrap">
      <img id="m-base-img" src="data:image/png;base64,{img_b64}" style="width:100%; height:100%; object-fit:fill; display:block;" />
      <canvas id="m-canvas" style="position:absolute; top:0; left:0; width:100%; height:100%; touch-action:none;"></canvas>
      <div id="mHud" class="m-hud hidden">
        <div class="m-hud-hd" id="mhDate">{init_snap.get("v_date_str", "--")}</div>
        <div class="m-hud-r"><span class="m-lbl">開盤</span><span class="m-up" id="mhOpen">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">最高</span><span class="m-up" id="mhHigh">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">最低</span><span class="m-dn" id="mhLow">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">收盤</span><span class="m-up" id="mhClose">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">漲跌</span><span class="m-up" id="mhChg">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">振幅</span><span class="m-ac" id="mhAmp">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">大戶</span><span class="m-up" id="mhBig">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">羊群</span><span class="m-dn" id="mhSheep">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">波段</span><span class="m-up" id="mhSwing">--</span></div>
        <div class="m-hud-r"><span class="m-lbl">逆序</span><span class="m-cy" id="mhRev">--</span></div>
      </div>
    </div>
    <script>
    (function() {{
      const rows = {rows_json};
      const wrap = document.getElementById("m-chart-wrap");
      const img = document.getElementById("m-base-img");
      const canvas = document.getElementById("m-canvas");
      const ctx = canvas.getContext("2d");
      const hud = document.getElementById("mHud");

      const stockCode = {json.dumps(stock_id)};
      const stockName = {json.dumps(stock_name)};
      const isFourPane = {str(is_four_pane).lower()};
      const totalBars = rows.length;
      const xMinBar = {x_min_bar};
      const xMaxBar = {x_max_bar};
      const axX0 = {ax_x0};
      const axX1 = {ax_x1};
      const ax1TopFrac = {ax1_top_frac};
      const sub1TopFrac = {sub1_top_frac};
      const sub2TopFrac = {sub2_top_frac};
      const sub3TopFrac = {sub3_top_frac};

      let showCross = false;
      let touchMoved = false;
      let startX = 0, startY = 0;

      function syncCanvas() {{
        if (wrap.clientWidth > 0 && wrap.clientHeight > 0) {{
          canvas.width = wrap.clientWidth;
          canvas.height = wrap.clientHeight;
        }}
      }}

      function getBounds() {{
        const wr = wrap.getBoundingClientRect();
        const ir = img.getBoundingClientRect();
        return {{
          left: ir.left - wr.left,
          top: ir.top - wr.top,
          width: ir.width,
          height: ir.height
        }};
      }}

      function xToIdx(clientX, b) {{
        const wr = wrap.getBoundingClientRect();
        const pL = b.left + b.width * axX0;
        const pR = b.left + b.width * axX1;
        const frac = ((clientX - wr.left) - pL) / Math.max(10, pR - pL);
        return Math.max(0, Math.min(totalBars - 1, Math.round(xMinBar + frac * (xMaxBar - xMinBar))));
      }}

      function idxToX(idx, pL, pW) {{
        return pL + ((idx - xMinBar) / (xMaxBar - xMinBar)) * pW;
      }}

      function drawTxt(txt, xP, yP, col, fStr) {{
        ctx.save();
        ctx.font = fStr;
        ctx.textBaseline = "top";
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = "rgba(0,0,0,0.9)";
        ctx.strokeText(txt, xP, yP);
        ctx.fillStyle = col;
        ctx.fillText(txt, xP, yP);
        ctx.restore();
      }}

      function drawRow(tokens, xStart, yP, fStr, maxX) {{
        let cx = xStart;
        (tokens || []).forEach((t) => {{
          if (!t || !t.text) return;
          const w = ctx.measureText(t.text).width;
          if (maxX && cx + w > maxX) return;
          drawTxt(t.text, cx, yP, t.color, fStr);
          cx += w + (t.text.endsWith(":") ? 4 : 8);
        }});
      }}

      function setHud(id, val, cls) {{
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = val;
        if (cls) el.className = cls;
      }}

      function updateHud(r, lineX) {{
        if (!showCross || !r || !r.snap) {{
          hud.classList.add("hidden");
          return;
        }}
        hud.classList.remove("hidden");
        const s = r.snap;
        setHud("mhDate", s.v_date_str || r.date || "");
        setHud("mhOpen", s.v_open_str || "--");
        setHud("mhHigh", s.v_high_str || "--");
        setHud("mhLow", s.v_low_str || "--");
        setHud("mhClose", s.v_close_str || "--");
        const cStr = s.v_change_str || "--";
        setHud("mhChg", cStr, cStr.startsWith("-") ? "m-dn" : "m-up");
        setHud("mhAmp", s.v_amp_str || "--");
        setHud("mhBig", s.v_big_str || "--");
        setHud("mhSheep", s.v_sheep_str || "--");
        const sw = s.v_swing_str || "--";
        setHud("mhSwing", sw, sw.includes("多") ? "m-up" : "m-dn");
        setHud("mhRev", s.v_rev_str || "1");

        const b = getBounds();
        const pL = b.left + b.width * axX0 + 4;
        const pR = b.left + b.width * axX1 - 6;
        const hw = hud.offsetWidth || 110;
        const midX = (pL + pR) * 0.5;
        hud.style.left = Math.round(lineX < midX ? Math.max(pL, pR - hw) : pL) + "px";
      }}

      function renderOverlay(idx, lx, ly) {{
        syncCanvas();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (totalBars <= 0) return;
        const b = getBounds();
        if (b.width <= 0 || b.height <= 0) return;
        const r = rows[Math.max(0, Math.min(totalBars - 1, idx))];
        const s = r.snap || {{}};
        const pL = b.left + b.width * axX0;
        const pR = b.left + b.width * axX1;

        if (showCross) {{
          ctx.save();
          ctx.strokeStyle = "#00ffff";
          ctx.lineWidth = 1;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(lx, b.top);
          ctx.lineTo(lx, b.top + b.height);
          ctx.moveTo(pL, ly);
          ctx.lineTo(pR, ly);
          ctx.stroke();
          ctx.restore();
        }}

        const hx0 = pL + 4;
        const hy0 = b.top + b.height * (ax1TopFrac + 0.012);
        const fTop = "8.2px -apple-system, 'Microsoft JhengHei', sans-serif";
        const fSub = "9px -apple-system, 'Microsoft JhengHei', sans-serif";

        const titleStr = `[${{stockCode}}] ${{stockName}} ${{r.date}} 收:${{Number(r.close).toFixed(2)}} 逆序:${{r.rev_no}}`;
        drawTxt(titleStr, hx0, hy0, "#ffffff", fTop);

        if (r.ma_items && r.ma_items.length > 0) {{
          drawRow(r.ma_items, hx0, hy0 + 11, fSub, pR - 6);
        }}

        if (isFourPane) {{
          drawRow(s.ind_tokens, hx0, b.top + b.height * (sub1TopFrac + 0.012), fSub, pR - 6);
          drawRow(s.sub2_tokens, hx0, b.top + b.height * (sub2TopFrac + 0.012), fSub, pR - 6);
          drawRow(s.sub3_tokens, hx0, b.top + b.height * (sub3TopFrac + 0.012), fSub, pR - 6);
        }} else {{
          drawRow(s.ind_tokens, hx0, b.top + b.height * (sub1TopFrac + 0.012), fSub, pR - 6);
          drawRow(s.vol_tokens, hx0, b.top + b.height * (sub2TopFrac + 0.012), fSub, pR - 6);
        }}

        updateHud(r, lx);
      }}

      function triggerPan(dir) {{
        const txt = dir < 0 ? "←平" : "平→";
        try {{
          const btns = Array.from(window.parent.document.querySelectorAll("button"));
          const btn = btns.find((el) => (el.innerText || "").trim() === txt);
          if (btn) btn.click();
        }} catch (e) {{}}
      }}

      canvas.addEventListener("touchstart", function(e) {{
        const t = e.touches && e.touches[0];
        if (!t) return;
        touchMoved = false;
        startX = t.clientX;
        startY = t.clientY;
        const b = getBounds();
        const wr = wrap.getBoundingClientRect();
        const idx = xToIdx(t.clientX, b);
        const lx = idxToX(idx, b.left + b.width * axX0, b.width * (axX1 - axX0));
        const ly = t.clientY - wr.top;
        showCross = true;
        renderOverlay(idx, lx, ly);
      }}, {{ passive: true }});

      canvas.addEventListener("touchmove", function(e) {{
        const t = e.touches && e.touches[0];
        if (!t) return;
        if (Math.abs(t.clientX - startX) > 6 || Math.abs(t.clientY - startY) > 6) {{
          touchMoved = true;
        }}
        const b = getBounds();
        const wr = wrap.getBoundingClientRect();
        const idx = xToIdx(t.clientX, b);
        const lx = idxToX(idx, b.left + b.width * axX0, b.width * (axX1 - axX0));
        const ly = t.clientY - wr.top;
        showCross = true;
        renderOverlay(idx, lx, ly);
      }}, {{ passive: true }});

      canvas.addEventListener("touchend", function(e) {{
        const t = e.changedTouches && e.changedTouches[0];
        if (!t) return;
        const dx = t.clientX - startX;
        if (Math.abs(dx) > 65) {{
          triggerPan(dx > 0 ? -1 : +1);
          return;
        }}
        if (!touchMoved) {{
          showCross = !showCross;
          const b = getBounds();
          const wr = wrap.getBoundingClientRect();
          const idx = xToIdx(t.clientX, b);
          const lx = idxToX(idx, b.left + b.width * axX0, b.width * (axX1 - axX0));
          const ly = t.clientY - wr.top;
          renderOverlay(idx, lx, ly);
        }}
      }}, {{ passive: true }});

      img.addEventListener("load", () => renderOverlay(totalBars - 1, 0, 0));
      setTimeout(() => renderOverlay(totalBars - 1, 0, 0), 80);
    }})();
    </script>
    """
    components.html(mobile_chart_html, height=495, scrolling=False)

# =========================================================
# 分頁 2：⚡ 9大策略選股（手機直向友善）
# =========================================================
elif active_mode == "⚡ 9大策略選股":
    st.markdown('<div class="mob-sub-title">⚡ 9大策略選股</div>', unsafe_allow_html=True)
    s_idx = ALL_STRATEGIES.index(st.session_state.m_strat) if st.session_state.m_strat in ALL_STRATEGIES else 0
    picked_strat = st.selectbox("選擇策略", ALL_STRATEGIES, index=s_idx, label_visibility="collapsed", key="m_strat_box")
    st.session_state.m_strat = picked_strat

    f1, f2, f3 = st.columns(3)
    with f1:
        dw_choice = st.selectbox("日/周", ["日", "周"], index=0, key="m_dw_sel", label_visibility="collapsed")
    with f2:
        min_vol = st.selectbox("量門檻", [500, 1000, 2000, 4000, 8000], index=0, key="m_vol_sel", label_visibility="collapsed")
    with f3:
        min_val = st.selectbox("量比門檻", [1.0, 1.4, 1.8], index=0, key="m_val_sel", label_visibility="collapsed")

    if os.path.exists(OUTPUT_CSV):
        try:
            df_res = pd.read_csv(OUTPUT_CSV, dtype={"代碼": str})
        except Exception:
            df_res = pd.DataFrame(columns=["策略名稱", "代碼"])
    else:
        df_res = pd.DataFrame(columns=["策略名稱", "代碼"])

    raw_df = df_res[df_res["策略名稱"] == picked_strat].copy() if not df_res.empty and "策略名稱" in df_res.columns else pd.DataFrame()
    has_raw = not (raw_df.empty or (len(raw_df) == 1 and raw_df.iloc[0]["代碼"] in ["無", "無符合股票"]))

    if not has_raw:
        st.info(f"【{picked_strat}】目前尚無符合標的。")
    else:
        period_arg = "週線" if dw_choice == "周" else "日線"
        col_v = f"最新{dw_choice}量(張)"
        col_r = f"{dw_choice}量比"
        is_qt_strat = picked_strat == "主力底部吃貨"
        out_rows = []
        for _, r_item in raw_df.iterrows():
            raw_c = str(r_item["代碼"]).strip()
            if raw_c in ["", "無", "無符合股票"]:
                continue
            c_code = clean_code(raw_c)
            try:
                df_c, _, _, c_v, _, v_rat = get_continuous_stock_df(c_code, target_days=30, period_type=period_arg)
                if int(round(float(c_v))) <= int(min_vol) or round(float(v_rat), 2) <= float(min_val):
                    continue
                row_d = {
                    "代碼": c_code,
                    "名稱": ID_TO_NAME.get(c_code, ""),
                    col_v: int(round(float(c_v))),
                    col_r: round(float(v_rat), 2),
                }
                if is_qt_strat:
                    q_info = eval_qt_bottom_accum_metrics(df_c, min_streak=3, min_qt_ratio=1.0)
                    if not (q_info and q_info["passed"]):
                        continue
                    row_d["Q/T倍數"] = q_info["qt_ratio"]
                    row_d["連增日"] = q_info["qt_streak"]
                out_rows.append(row_d)
            except Exception:
                continue

        df_show_s = pd.DataFrame(out_rows)
        st.caption(f"符合條件：{len(df_show_s)} 檔（點選任一列可看 K 線圖）")
        if not df_show_s.empty:
            ev = st.dataframe(
                df_show_s,
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="m_strat_df",
            )
            sel_r = ev.selection.rows if hasattr(ev, "selection") else []
            if sel_r:
                pick_row = df_show_s.iloc[sel_r[0]]
                if st.button(f"📈 查看 [{pick_row['代碼']}] {pick_row['名稱']} K線圖", use_container_width=True, key="m_go_s_chart"):
                    jump_mobile_chart(pick_row["代碼"], pick_row["名稱"])

# =========================================================
# 分頁 3：📋 大戶總表
# =========================================================
elif active_mode == "📋 大戶總表":
    st.markdown('<div class="mob-sub-title">📋 大戶與羊群籌碼過濾</div>', unsafe_allow_html=True)

    c_cross = st.radio(
        "交叉型態",
        ["🚀 黃金交叉 (大戶增)", "⚠️ 死亡交叉 (大戶減)"],
        horizontal=True,
        label_visibility="collapsed",
        key="m_chip_cross",
    )
    c_th, c_run = st.columns([1.1, 1.2])
    with c_th:
        th_v = st.number_input("1週大戶變動 >=", min_value=-20.0, max_value=50.0, value=float(st.session_state.m_chip_thresh), step=0.05, format="%.2f", key="m_chip_th_in")
        st.session_state.m_chip_thresh = float(th_v)
    with c_run:
        st.markdown("<div style='height:24px;'></div>", unsafe_allow_html=True)
        if st.button("🚀 過濾前10檔", type="primary", use_container_width=True, key="m_chip_run"):
            st.session_state.m_chip_results = filter_chip_candidates("黃金交叉" in c_cross, float(th_v), stock_df)
            st.rerun()

    if st.session_state.m_chip_results:
        df_cr = pd.DataFrame(st.session_state.m_chip_results)
        ev_c = st.dataframe(
            df_cr,
            column_config={"神秘金字塔": st.column_config.LinkColumn("金字塔", display_text="📈 連結")},
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="m_chip_table",
        )
        s_rows = ev_c.selection.rows if hasattr(ev_c, "selection") else []
        if s_rows:
            r_pick = df_cr.iloc[s_rows[0]]
            if st.button(f"📈 開啟 [{r_pick['代碼']}] {r_pick['名稱']} K線圖", use_container_width=True, key="m_go_c_chart"):
                jump_mobile_chart(r_pick["代碼"], r_pick["名稱"])

    st.markdown('<div class="mob-sub-title">📈 大戶增幅榜</div>', unsafe_allow_html=True)
    if os.path.exists(EXCEL_FILENAME):
        try:
            df_top15 = pd.read_excel(EXCEL_FILENAME, sheet_name="大戶增幅前15名", header=1)
            df_top_m = pd.DataFrame()
            df_top_m["代碼"] = df_top15["代碼"].apply(lambda x: clean_code(x))
            df_top_m["名稱"] = df_top15["名稱"].astype(str).str.strip()
            if "大戶持有率_差異(%)" in df_top15.columns:
                df_top_m["大戶增幅"] = df_top15["大戶持有率_差異(%)"].apply(lambda x: f"+{float(x):.2f}%" if pd.notna(x) else "")
            df_top_m["連結"] = df_top15["代碼"].apply(lambda x: pyramid_link(x))
            st.dataframe(
                df_top_m,
                column_config={"連結": st.column_config.LinkColumn("金字塔", display_text="📈 趨勢")},
                use_container_width=True,
                hide_index=True,
                key="m_top15_tbl",
            )
        except Exception as e:
            st.warning(f"讀取大戶總表失敗：{e}")
    else:
        st.info(f"目前無 `{EXCEL_FILENAME}` 檔案。")

# =========================================================
# 分頁 4：📊 基本面
# =========================================================
elif active_mode == "📊 基本面":
    clean_sid = clean_code(stock_id)
    st.markdown(f'<div class="mob-sub-title">📊 基本面與估值｜[{clean_sid}] {stock_name}</div>', unsafe_allow_html=True)

    if clean_sid == "99991":
        idx_h = fetch_raw_history("99991", "日線", 5)
        cur_pts = float(idx_h[-1]["close"]) if idx_h else 48000.0
        base_cap, base_pts, est_pr = 157.0, 48000.0, 7.8
        cur_cap = base_cap * (cur_pts / base_pts)
        cur_pe = cur_cap / est_pr if est_pr > 0 else 0.0
        st.metric("加權指數參考點位", f"{cur_pts:,.0f}")
        st.metric("推估總市值 / 預估P/E", f"{cur_cap:.1f} 兆 / {cur_pe:.2f} 倍")
    else:
        fund = fetch_stock_fundamentals(clean_sid)
        fb_4q, _, fb_lbls, fb_vals = fetch_fubon_4q_eps(clean_sid)
        csv_val = get_csv_fundamental_valuation(clean_sid)
        zcq = fetch_fubon_zcq_statement(clean_sid)

        eps_4q_num = fb_4q if fb_4q is not None else (zcq.get("eps_4q_sum") if zcq.get("eps_4q_sum") is not None else parse_pos_float(str(fund.get("eps_4q_str", "")).replace("元", "")))
        hist_60 = fetch_raw_history(clean_sid, "日線", 60)
        close_v = float(hist_60[-1]["close"]) if hist_60 else None

        pe_60 = None
        if csv_val and csv_val.get("pe_60d") and float(csv_val["pe_60d"]) > 0:
            pe_60 = float(csv_val["pe_60d"])
        else:
            tw_pe = fetch_twse_60d_rolling_pe(clean_sid, window=60)
            if tw_pe.get("is_sufficient") and tw_pe.get("rolling_pe"):
                pe_60 = float(tw_pe["rolling_pe"])

        m1, m2, m3 = st.columns(3)
        m1.metric("收盤價", f"{close_v:.2f}" if close_v else "--")
        m2.metric("近4季EPS", f"{eps_4q_num:.2f}" if eps_4q_num is not None else "--")
        m3.metric("近60日P/E", f"{pe_60:.2f}" if pe_60 else "--")

        if eps_4q_num and eps_4q_num > 0 and pe_60 and pe_60 > 0:
            mults = [("特價(0.618x)", 0.618), ("便宜(0.8x)", 0.8), ("合理(1.0x)", 1.0), ("昂貴(1.2x)", 1.2), ("瘋狂(1.382x)", 1.382)]
            val_rows = []
            for lbl, m_f in mults:
                p_est = int(round(eps_4q_num * pe_60 * m_f))
                val_rows.append({"區間": lbl, "參考本益比": f"{pe_60 * m_f:.2f}", "推算股價": p_est})
            t_info = classify_valuation_tier(close_v, {
                "special": float(val_rows[0]["推算股價"]),
                "cheap": float(val_rows[1]["推算股價"]),
                "fair": float(val_rows[2]["推算股價"]),
                "expensive": float(val_rows[3]["推算股價"]),
                "crazy": float(val_rows[4]["推算股價"]),
            })
            st.caption(f"目前位階：{t_info['tier']}（距便宜區：{t_info['gap_to_cheap_pct']:+.2f}%）" if t_info["gap_to_cheap_pct"] is not None else f"目前位階：{t_info['tier']}")
            st.dataframe(pd.DataFrame(val_rows), use_container_width=True, hide_index=True)

        if zcq.get("periods"):
            q_cnt = min(5, len(zcq["periods"]))
            df_q = pd.DataFrame({
                "季別": list(reversed(zcq["periods"][-q_cnt:])),
                "單季EPS": [f"{v:.2f}" if v is not None else "--" for v in reversed((zcq.get("eps") or [])[-q_cnt:])],
                "毛利率%": [f"{v:.1f}" if v is not None else "--" for v in reversed((zcq.get("gm_pct") or [])[-q_cnt:])],
                "營益率%": [f"{v:.1f}" if v is not None else "--" for v in reversed((zcq.get("om_pct") or [])[-q_cnt:])],
            })
            st.markdown('<div class="mob-sub-title">單季財報摘要</div>', unsafe_allow_html=True)
            st.dataframe(df_q, use_container_width=True, hide_index=True)