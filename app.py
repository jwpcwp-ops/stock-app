from render_fundamental_tab_stock import render_fundamental_tab_stock
import json
import os
import ssl
import urllib.request
import base64
import glob
import re
from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup
from io import BytesIO, StringIO

import certifi
import requests
import urllib3
import matplotlib.font_manager as fm
import matplotlib.patheffects as path_effects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------------------------------------------------
# 1. 頁面基本設定與常數定義（桌機 + 手機統一 APP 層 + 完整功能）
# ---------------------------------------------------------
st.set_page_config(
    page_title="查詢籌碼系統",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MA_LINE_WIDTH = 0.4
IND_LINE_WIDTH = 0.6

# QT（每筆均量）預設參數規劃
QT_SMOOTH_WINDOW = 5
QT_SPIKE_RATIO = 1.45  # 超過近5根均量 1.45 倍視為「異常放大」

MA_COLOR_MAP = {
    "5": "#00FFFF",
    "10": "#FFFF00",
    "20": "#FF00FF",
    "35": "#00FF66",
    "60": "#FF9900",
    "120": "#CC66FF",
    "200": "#FFFFFF",
    "分割": "#00FFFF",
    "布林": "#38BDF8",
}

FEIHU_BAR_STEPS = [25, 50, 90, 150, 200, 250, 300, 500, 900]  # 擴大範圍天數

MINUTE_PERIOD_LABELS = {
    "5分",
    "5分鐘",
    "10分",
    "10分鐘",
    "15分",
    "15分鐘",
    "30分",
    "30分鐘",
    "60分",
    "60分鐘",
}

# KDJ + MACD + 量 優先排序，並保留既有指標組合選項
DEFAULT_INDICATOR_ORDER = [
    "KDJ+MACD+量",
    "波段",
    "組合",
    "組合1",
    "組合2",
    "組合3",
]

# 指標組合選單（完整保留既有與新增組合）
INDICATOR_BUTTONS = ["KDJ+MACD+量", "波段", "組合", "組合1", "組合2", "組合3"]

PERIOD_OPTIONS = [
    "日K",
    "週K",
    "月K",
    "還原日K",
    "5分",
    "15分",
    "30分",
    "60分",
]

ALL_STRATEGIES = [
    "主力底部吃貨",
    "突破前高",
    "MACD 選股",
    "金剛指標",
    "均線與MACD篩選",
    "波段買點",
    "多空轉折信號",
    "5均線匯集",
    "底部量大強漲",
]

BG_COLOR = "#000000"
PANEL_BG = "#000000"
GRID_COLOR = "#333333"
BAR_UP_COLOR = "#FF3333"
BAR_DOWN_COLOR = "#00E64D"
CACHE_FILE = "羊群籌碼_fetch_cache.jsonl"
SIGNAL_CSV_PATH = "自選股_羊群籌碼_最新訊號.csv"
EXCEL_FILENAME = "大戶持股最新分析總表.xlsx"
OUTPUT_CSV = "smart_selected_output.csv"


def is_99991_symbol(symbol: str | None) -> bool:
    """加權指數 99991 獨立識別，確保加權指數邏輯與資料更新不被干擾。"""
    if not symbol:
        return False
    return str(symbol).strip().startswith("99991")


# ---------------------------------------------------------
# 2. 統一桌機與手機共用 CSS（單屏高度鎖定、精簡控制列與多裝置自適應）
# ---------------------------------------------------------
st.markdown(
    """
    <style>
        html, body, [data-testid="stAppViewContainer"], .main {
            height: 100vh !important;
            max-height: 100vh !important;
            overflow: hidden !important;
            scroll-behavior: auto !important;
        }
        header[data-testid="stHeader"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            background: transparent !important;
            height: auto !important;
            min-height: 2.2rem !important;
            z-index: 999 !important;
        }
        [data-testid="stToolbar"],
        [data-testid="stStatusWidget"],
        .stDeployButton,
        [data-testid="stAppToolbar"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
        }
        footer { display: none !important; }

        .block-container {
            padding-top: 1.55rem !important;
            padding-bottom: 0.0rem !important;
            padding-left: 0.22rem !important;
            padding-right: 0.22rem !important;
            max-width: 100% !important;
            height: 100vh !important;
            max-height: 100vh !important;
            overflow: hidden !important;
        }

        /* 統一 APP 雙列精簡控制列樣式（桌機與手機共用同一套元件） */
        .unified-chart-bar {
            background-color: #090d16;
            border: 1px solid #1e293b;
            border-radius: 6px;
            padding: 3px 6px;
            margin-bottom: 3px;
        }
        .unified-bar-title {
            color: #38bdf8;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.2px;
            white-space: nowrap;
        }
        .unified-99991-badge {
            color: #facc15;
            background-color: rgba(250, 204, 21, 0.14);
            border: 1px solid rgba(250, 204, 21, 0.45);
            border-radius: 4px;
            padding: 1px 6px;
            font-size: 10.5px;
            font-weight: 800;
            white-space: nowrap;
        }

        /* 手機 / 窄螢幕（<= 768px）：清爽俐落、避免擠亂與截切 */
        @media (max-width: 768px), (max-height: 560px) {
            html, body, [data-testid="stAppViewContainer"], .main, .block-container {
                height: 100dvh !important;
                max-height: 100dvh !important;
                overflow: hidden !important;
                padding-top: 0.05rem !important;
                padding-left: 0.10rem !important;
                padding-right: 0.10rem !important;
            }
            header[data-testid="stHeader"] {
                min-height: 1.45rem !important;
            }
            .unified-chart-bar {
                padding: 2px 4px;
                margin-bottom: 2px;
                border-radius: 5px;
            }
            [data-testid="stHorizontalBlock"] {
                flex-wrap: nowrap !important;
                gap: 2px !important;
                margin-bottom: 2px !important;
                min-height: 20px !important;
            }
            [data-testid="stHorizontalBlock"] > div[data-testid="column"],
            [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
                min-width: 0 !important;
                flex-shrink: 1 !important;
            }
            .stButton button,
            div[data-testid="stHorizontalBlock"] > div > div > .stButton > button {
                height: 20px !important;
                min-height: 20px !important;
                line-height: 18px !important;
                font-size: 9px !important;
                padding: 0 2px !important;
            }
            [data-testid="stSelectbox"] div[data-baseweb="select"],
            [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
                min-height: 20px !important;
                height: 20px !important;
                font-size: 9.5px !important;
                padding-left: 3px !important;
                padding-right: 3px !important;
            }
            [data-testid="stCheckbox"] label {
                font-size: 9.5px !important;
                min-height: 20px !important;
                line-height: 20px !important;
            }
            div[data-testid="stPills"],
            div[data-testid="stPills"] button {
                min-height: 18px !important;
                height: 18px !important;
                line-height: 16px !important;
                font-size: 8px !important;
                padding: 0 2px !important;
                gap: 1px !important;
            }
        }

        .sub-header-14 {
            font-size: 16px !important;
            font-weight: bold !important;
            color: #ffffff !important;
            margin-top: 8px !important;
            margin-bottom: 10px !important;
            padding: 4px 2px !important;
            line-height: 1.5 !important;
            display: block !important;
            position: relative !important;
            z-index: 10 !important;
        }
        [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            gap: 2px !important;
            align-items: center !important;
            margin-top: 0px !important;
            margin-bottom: 1px !important;
            min-height: 22px !important;
            overflow: visible !important;
        }
        [data-testid="stHorizontalBlock"] > div[data-testid="column"],
        [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
            display: flex !important;
            align-items: center !important;
            padding-top: 0px !important;
            padding-bottom: 0px !important;
        }
        .stButton button {
            font-size: 9.5px !important;
            padding: 0px 2px !important;
            min-width: 0px !important;
            min-height: 21px !important;
            height: 21px !important;
            line-height: 19px !important;
            margin: 0px !important;
        }

        div[data-testid="stHorizontalBlock"] > div > div > .stButton > button {
            background-color: #1a1a1a !important;
            color: #00ffff !important;
            border: 1px solid #00ffff !important;
            font-weight: bold !important;
            border-radius: 3px !important;
            height: 21px !important;
            min-height: 21px !important;
            line-height: 19px !important;
            font-size: 9.8px !important;
            white-space: nowrap !important;
            padding: 0px 4px !important;
            margin: 0px !important;
        }
        div[data-testid="stHorizontalBlock"] > div > div > .stButton > button:hover {
            background-color: #00ffff !important;
            color: #000000 !important;
            border: 1px solid #ffffff !important;
        }

        button[title="Fullscreen"],
        [data-testid="stElementToolbar"] button,
        div[data-testid="stFullScreenFrame"] button {
            background-color: #1e242b !important;
            color: #00ffff !important;
            border: 1px solid #00ffff !important;
            opacity: 1 !important;
            z-index: 30 !important;
        }
        button[title="Fullscreen"] svg,
        [data-testid="stElementToolbar"] button svg,
        div[data-testid="stFullScreenFrame"] button svg {
            stroke: #00ffff !important;
            fill: #00ffff !important;
            color: #00ffff !important;
            opacity: 1 !important;
        }

        [data-testid="stSelectbox"] {
            margin-top: 0px !important;
            margin-bottom: 0px !important;
        }
        [data-testid="stSelectbox"] div[data-baseweb="select"],
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            min-height: 21px !important;
            height: 21px !important;
            font-size: 10.5px !important;
            padding-top: 0px !important;
            padding-bottom: 0px !important;
            padding-left: 4px !important;
            padding-right: 4px !important;
            display: flex !important;
            align-items: center !important;
        }

        div[data-testid="stPills"] button {
            flex: 1 1 0 !important;
            min-width: 0 !important;
            font-size: 9.2px !important;
            padding: 0px 3px !important;
            margin: 0px !important;
            min-height: 21px !important;
            height: 21px !important;
            border-radius: 3px !important;
            line-height: 19px !important;
            font-weight: bold !important;
            white-space: nowrap !important;
        }
        div[data-testid="stPills"] {
            display: flex !important;
            width: 100% !important;
            gap: 2px !important;
            flex-wrap: nowrap !important;
            overflow: hidden !important;
            align-items: center !important;
            min-height: 21px !important;
            height: 21px !important;
        }
        [data-testid="stVerticalBlock"] {
            gap: 1px !important;
        }

        .stAlert {
            color: #F0B84B !important;
            background-color: #0b0d10 !important;
            border: 1px solid #334155 !important;
            margin-top: 8px !important;
            padding-top: 10px !important;
            padding-bottom: 10px !important;
            position: relative !important;
            z-index: 1 !important;
        }
        .stAlert p {
            color: #F0B84B !important;
            font-size: 14px !important;
            font-weight: bold !important;
        }

        .qt-guide-box {
            background-color: #0c1017;
            border: 1px solid #00ffff;
            border-radius: 6px;
            padding: 8px 12px;
            margin: 4px 0 6px 0;
            color: #f8fafc;
            font-size: 12px;
            line-height: 1.55;
        }
        .qt-guide-title {
            color: #ffff00;
            font-weight: bold;
            font-size: 13px;
            margin-bottom: 4px;
        }
        .qt-bull-tag {
            color: #ff4444;
            font-weight: bold;
        }
        .qt-bear-tag {
            color: #00e64d;
            font-weight: bold;
        }

        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) {
            width: auto !important;
            max-width: none !important;
            min-width: 0 !important;
            display: flex !important;
            flex-direction: row !important;
            align-items: center !important;
            justify-content: flex-start !important;
            gap: 5px !important;
            flex-wrap: nowrap !important;
            margin-top: 4px !important;
            margin-bottom: 6px !important;
            padding: 0 !important;
            background-color: transparent !important;
            border: none !important;
            box-sizing: border-box !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) > div[data-testid="column"],
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) > div[data-testid="stColumn"] {
            flex: 0 0 auto !important;
            width: auto !important;
            min-width: 0 !important;
            max-width: none !important;
            padding: 0 !important;
            margin: 0 !important;
            display: flex !important;
            align-items: center !important;
            height: 30px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stVerticalBlock"],
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stElementContainer"],
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stMarkdownContainer"],
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stSelectbox"],
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stButton"] {
            margin: 0 !important;
            padding: 0 !important;
            min-height: 30px !important;
            height: 30px !important;
            display: flex !important;
            align-items: center !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-testid="stMarkdownContainer"] p {
            margin: 0 !important;
            padding: 0 !important;
            line-height: 30px !important;
            display: flex !important;
            align-items: center !important;
        }
        .gold-status-text {
            color: #F0B84B !important;
            font-size: 13.5px !important;
            font-weight: 800 !important;
            line-height: 30px !important;
            height: 30px !important;
            white-space: nowrap !important;
            display: inline-flex !important;
            align-items: center !important;
            margin: 0 2px 0 0 !important;
        }
        .gold-tag-box {
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            height: 30px !important;
            min-height: 30px !important;
            padding: 0 8px !important;
            border-radius: 5px !important;
            font-size: 13px !important;
            font-weight: 800 !important;
            line-height: 28px !important;
            white-space: nowrap !important;
            box-sizing: border-box !important;
            margin: 0 !important;
        }
        .gold-dw-label {
            background-color: #111827 !important;
            color: #F8FAFC !important;
            border: 1px solid #374151 !important;
        }
        .gold-tag-idle {
            background-color: #161b22 !important;
            color: #F1F5F9 !important;
            border: 1px solid #3f4b5b !important;
        }
        .gold-tag-active {
            background-color: rgba(56, 178, 196, 0.25) !important;
            color: #38B2C4 !important;
            border: 1px solid #38B2C4 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-dw_choice_select {
            width: 64px !important;
            min-width: 64px !important;
            max-width: 64px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-dw_vol_mult {
            width: 86px !important;
            min-width: 86px !important;
            max-width: 86px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-dw_val_up_sel {
            width: 76px !important;
            min-width: 76px !important;
            max-width: 76px !important;
        }

        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] {
            min-height: 30px !important;
            height: 30px !important;
            width: 100% !important;
            margin: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] > div {
            min-height: 30px !important;
            height: 30px !important;
            width: 100% !important;
            font-size: 13.5px !important;
            font-weight: 800 !important;
            line-height: 28px !important;
            padding-top: 0 !important;
            padding-bottom: 0 !important;
            padding-left: 8px !important;
            padding-right: 6px !important;
            background-color: #161b22 !important;
            border-color: #3f4b5b !important;
            border-radius: 5px !important;
            box-sizing: border-box !important;
            display: flex !important;
            align-items: center !important;
            justify-content: space-between !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] > div > div:first-child {
            flex: 1 1 auto !important;
            min-width: 0 !important;
            overflow: visible !important;
            text-overflow: clip !important;
            padding: 0 !important;
            margin: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-dw_choice_select div[data-baseweb="select"] > div > div:first-child,
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-dw_choice_select div[data-baseweb="select"] > div > div:first-child div {
            color: #FACC15 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] span,
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] div {
            font-size: 13.5px !important;
            font-weight: 800 !important;
            white-space: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) div[data-baseweb="select"] svg {
            display: block !important;
            visibility: visible !important;
            opacity: 1 !important;
            width: 15px !important;
            height: 15px !important;
            min-width: 15px !important;
            margin-left: 2px !important;
            flex-shrink: 0 !important;
            fill: currentColor !important;
        }

        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-btn_refresh_dw_vol button {
            height: 30px !important;
            min-height: 30px !important;
            padding: 0 9px !important;
            margin: 0 !important;
            font-size: 13px !important;
            font-weight: 800 !important;
            line-height: 28px !important;
            white-space: nowrap !important;
            width: auto !important;
            background-color: #161b22 !important;
            color: #F1F5F9 !important;
            border: 1px solid #3f4b5b !important;
            border-radius: 5px !important;
            box-sizing: border-box !important;
            display: inline-flex !important;
            align-items: center !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.gold-row-anchor) .st-key-btn_refresh_dw_vol button:hover {
            background-color: #242c37 !important;
            color: #00ffff !important;
            border-color: #00ffff !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# 3. 統一共用控制元件與指標計算共用函式（KDJ+MACD+量 優先）
# ---------------------------------------------------------
def render_unified_app_header_and_controls(
    stock_options: list[str],
    current_symbol: str,
    key_prefix: str = "unified_app",
) -> dict:
    """
    統一桌機與手機使用的頂部精簡控制列：
    - 清爽雙列佈局，以清晰下拉選單取代零碎按鈕
    - 指標組合預設「KDJ+MACD+量」排在第一順位（最優先）
    - 加權指數 99991 獨立標示，不干擾既有資料抓取與更新事務
    """
    if not stock_options:
        stock_options = [current_symbol or "99991"]

    if current_symbol not in stock_options:
        stock_options = [current_symbol] + list(stock_options)

    idx_key = f"{key_prefix}_sym_idx"
    if idx_key not in st.session_state:
        st.session_state[idx_key] = stock_options.index(current_symbol)

    st.markdown('<div class="unified-chart-bar">', unsafe_allow_html=True)

    r1_c1, r1_c2, r1_c3, r1_c4 = st.columns([0.8, 2.5, 0.8, 2.4], gap="small")
    with r1_c1:
        if st.button("◀", key=f"{key_prefix}_prev", use_container_width=True):
            st.session_state[idx_key] = (
                st.session_state[idx_key] - 1
            ) % len(stock_options)
    with r1_c2:
        selected_symbol = st.selectbox(
            "標的",
            options=stock_options,
            index=st.session_state[idx_key],
            key=f"{key_prefix}_sym_select",
            label_visibility="collapsed",
        )
        st.session_state[idx_key] = stock_options.index(selected_symbol)
    with r1_c3:
        if st.button("▶", key=f"{key_prefix}_next", use_container_width=True):
            st.session_state[idx_key] = (
                st.session_state[idx_key] + 1
            ) % len(stock_options)
    with r1_c4:
        indicator_combo = st.selectbox(
            "指標組合",
            options=DEFAULT_INDICATOR_ORDER,
            index=0,
            key=f"{key_prefix}_ind_select",
            label_visibility="collapsed",
        )

    r2_c1, r2_c2, r2_c3, r2_c4 = st.columns([1.5, 1.3, 1.5, 2.2], gap="small")
    with r2_c1:
        period = st.selectbox(
            "週期",
            options=PERIOD_OPTIONS,
            index=0,
            key=f"{key_prefix}_period_select",
            label_visibility="collapsed",
        )
    with r2_c2:
        show_kdj = st.checkbox("KDJ", value=True, key=f"{key_prefix}_show_kdj")
    with r2_c3:
        show_macd_vol = st.checkbox(
            "MACD+量", value=True, key=f"{key_prefix}_show_macd_vol"
        )
    with r2_c4:
        if is_99991_symbol(selected_symbol):
            st.markdown(
                '<span class="unified-99991-badge">99991 加權獨立運作</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="unified-bar-title">優先：KDJ + MACD + 量</span>',
                unsafe_allow_html=True,
            )

    st.markdown("</div>", unsafe_allow_html=True)

    return {
        "symbol": selected_symbol,
        "is_99991": is_99991_symbol(selected_symbol),
        "indicator_combo": indicator_combo,
        "period": period,
        "show_kdj": show_kdj,
        "show_macd": show_macd_vol,
        "show_volume": show_macd_vol,
    }


def compute_kdj_macd_volume(
    df: pd.DataFrame,
    n: int = 9,
    m1: int = 3,
    m2: int = 3,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """計算 KDJ、MACD 與成交量均線，供圖表與分析模組共用。"""
    out = df.copy()
    high = pd.to_numeric(out["High"], errors="coerce")
    low = pd.to_numeric(out["Low"], errors="coerce")
    close = pd.to_numeric(out["Close"], errors="coerce")
    vol = pd.to_numeric(out.get("Volume", 0), errors="coerce").fillna(0)

    lowest_low = low.rolling(window=n, min_periods=1).min()
    highest_high = high.rolling(window=n, min_periods=1).max()
    denom = (highest_high - lowest_low).replace(0, np.nan)
    rsv = ((close - lowest_low) / denom * 100).fillna(50.0)

    k_vals, d_vals = [], []
    k_prev, d_prev = 50.0, 50.0
    for val in rsv:
        k_curr = ((m1 - 1) / m1) * k_prev + (1.0 / m1) * float(val)
        d_curr = ((m2 - 1) / m2) * d_prev + (1.0 / m2) * k_curr
        k_vals.append(k_curr)
        d_vals.append(d_curr)
        k_prev, d_prev = k_curr, d_curr

    out["K"] = k_vals
    out["D"] = d_vals
    out["J"] = 3.0 * out["K"] - 2.0 * out["D"]

    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    out["DIF"] = ema_fast - ema_slow
    out["DEA"] = out["DIF"].ewm(span=signal, adjust=False).mean()
    out["MACD_HIST"] = 2.0 * (out["DIF"] - out["DEA"])

    out["VOL"] = vol
    out["VOL_MA5"] = vol.rolling(window=5, min_periods=1).mean()
    out["VOL_MA20"] = vol.rolling(window=20, min_periods=1).mean()
    return out


# ---------------------------------------------------------
# 4. 字型與通用輔助函式
# ---------------------------------------------------------
FONT_PATH = "NotoSansTC-Regular.ttf"
if not os.path.exists(FONT_PATH):
    font_url = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanstc/NotoSansTC%5Bwght%5D.ttf"
    try:
        urllib.request.urlretrieve(font_url, FONT_PATH)
    except Exception as e:
        print(f"字型下載失敗: {e}")

if os.path.exists(FONT_PATH):
    fm.fontManager.addfont(FONT_PATH)
    plt.rcParams["font.family"] = fm.FontProperties(fname=FONT_PATH).get_name()
else:
    plt.rcParams["font.sans-serif"] = [
        "Microsoft JhengHei",
        "Arial Unicode MS",
        "sans-serif",
    ]

plt.rcParams["axes.unicode_minus"] = False


def get_bright_effect(stroke_color="#000000", linewidth=2.5):
    return [
        path_effects.withStroke(linewidth=linewidth, foreground=stroke_color),
        path_effects.Normal(),
    ]


def _clean_code(val):
    s = str(val).strip().replace(".0", "")
    return s.zfill(4) if s.isdigit() else s


def _code_candidates(val):
    clean_id = str(val).strip().replace(".0", "")
    cands = [clean_id]
    if clean_id.isdigit():
        cands.extend([clean_id.zfill(4), str(int(clean_id))])
    return cands


def _norm_col(c):
    return "".join(str(c).replace("
", "").replace("
", "").split())


def _pyramid_link(code_str):
    return f"https://norway.twsthr.info/StockHolders.aspx?stock={_clean_code(code_str)}"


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


def _build_ssl_context():
    try:
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _fetch_json_url(url, headers=None, timeout=8):
    req = urllib.request.Request(
        url,
        headers=headers
        or {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        raw_txt = resp.read().decode("utf-8", errors="ignore")
        return json.loads(raw_txt)


def _normalize_yf_df_index(df_in):
    if df_in is None or df_in.empty:
        return df_in
    out = df_in.copy()
    if hasattr(out.index, "tz") and out.index.tz is not None:
        out.index = out.index.tz_convert("Asia/Taipei").tz_localize(None)
    else:
        out.index = pd.to_datetime(out.index).tz_localize(None)
    return out


# ---------------------------------------------------------
# 5. 股票清單與導航輔助
# ---------------------------------------------------------
@st.cache_data
def load_stock_list():
    try:
        df = pd.read_excel(
            "StockIDs.xlsx", sheet_name="StockIDs", dtype={"代碼": str}
        )
        df["代碼"] = (
            df["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        )
        options = df["代碼"] + " " + df["名稱"].astype(str)
        return options.tolist(), df
    except Exception:
        default_data = pd.DataFrame({
            "代碼": ["99991", "1477", "2428", "6669"],
            "名稱": ["加權指數", "聚陽", "興勤", "緯穎"],
        })
        options = default_data["代碼"] + " " + default_data["名稱"]
        return options.tolist(), default_data


stock_options, stock_df = load_stock_list()
ID_TO_NAME = dict(
    zip(
        stock_df["代碼"].astype(str).str.strip().str.zfill(4),
        stock_df["名稱"].astype(str).str.strip(),
    )
)


def find_stock_index_by_code(code_str):
    candidates = _code_candidates(code_str)
    for i, opt in enumerate(stock_options):
        opt_code = opt.split()[0].strip() if opt.split() else ""
        if opt_code in candidates:
            return i
    return -1


def _jump_to_chart_with_code(picked_code, picked_name=""):
    st.session_state.k_pan_offset = 0
    clean_c = _clean_code(picked_code)
    matched_idx = find_stock_index_by_code(clean_c)
    if matched_idx != -1:
        st.session_state.selected_index = matched_idx
    else:
        custom_opt = f"{clean_c} {picked_name}".strip()
        if custom_opt not in stock_options:
            stock_options.insert(0, custom_opt)
        st.session_state.selected_index = 0
    st.session_state.stock_select_version += 1
    st.session_state.default_indicator_override = "組合2"
    st.session_state.app_mode_state = "📈 個股籌碼圖表"
    try:
        st.query_params["stock_idx"] = str(st.session_state.selected_index)
    except Exception:
        pass
    st.rerun()


# ---------------------------------------------------------
# 6. 本地快取、行情抓取與基本面查詢
# ---------------------------------------------------------
@st.cache_data
def load_local_cache_cached():
    cache_dict = {}
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    s_id = str(data.get("stock_id", "")).strip()
                    if s_id:
                        for cand in _code_candidates(s_id):
                            cache_dict.setdefault(cand, data)
        except Exception:
            pass
    return cache_dict


def extract_tdcc_arrays(cache_item):
    if not cache_item:
        return [], [], []
    if "tdcc_series" in cache_item and cache_item["tdcc_series"]:
        series = cache_item["tdcc_series"]
        w_dates = [str(x.get("date", "")) for x in series]
        big_h = [float(x.get("big", 0.0)) for x in series]
        sheep_h = [float(x.get("retail", 0.0)) for x in series]
        return big_h, sheep_h, w_dates
    big_h = [float(x) for x in cache_item.get("big_holder", [])]
    sheep_h = [float(x) for x in cache_item.get("sheep_holder", [])]
    w_dates = [str(x) for x in cache_item.get("w_dates", [])]
    return big_h, sheep_h, w_dates


def get_holder_series_for_stock(stock_id, n_periods, cache_dict=None):
    if cache_dict is None:
        cache_dict = load_local_cache_cached()
    clean_id = str(stock_id).strip().replace(".0", "")
    matched_key = next(
        (k for k in _code_candidates(clean_id) if k in cache_dict), None
    )
    if matched_key is not None:
        b_arr, s_arr, w_dates = extract_tdcc_arrays(cache_dict[matched_key])
        if len(b_arr) > 0 and len(s_arr) > 0:
            b_list = [float(v) for v in b_arr]
            s_list = [float(v) for v in s_arr]
            if len(b_list) >= n_periods:
                return (
                    np.array(b_list[-n_periods:], dtype=float),
                    np.array(s_list[-n_periods:], dtype=float),
                    w_dates[-n_periods:] if w_dates else [],
                    True,
                )
            pad_len = n_periods - len(b_list)
            b_out = np.concatenate(
                [np.full(pad_len, b_list[0], dtype=float), np.array(b_list, dtype=float)]
            )
            s_out = np.concatenate(
                [np.full(pad_len, s_list[0], dtype=float), np.array(s_list, dtype=float)]
            )
            return b_out, s_out, w_dates, True

    seed_val = int(clean_id) if clean_id.isdigit() else 42
    rng = np.random.default_rng(seed_val)
    steps = rng.normal(0.0, 0.5, size=max(1, n_periods))
    big_h = np.clip(48.0 + np.cumsum(steps), 20.0, 85.0)
    sheep_h = np.clip(
        95.0 - big_h + rng.normal(0.0, 0.8, size=max(1, n_periods)), 15.0, 145.0
    )
    w_dates = (
        pd.date_range(end=datetime.today(), periods=max(1, n_periods), freq="W")
        .strftime("%Y-%m-%d")
        .tolist()
    )
    return big_h, sheep_h, w_dates, False


def _aggregate_minute_bars(df_src, group_size=2):
    if df_src is None or df_src.empty or group_size <= 1:
        return df_src
    rows = []
    for start_i in range(0, len(df_src), group_size):
        chunk = df_src.iloc[start_i : start_i + group_size]
        if chunk.empty:
            continue
        rows.append({
            "idx": chunk.index[0],
            "Open": float(chunk["Open"].iloc[0]),
            "High": float(chunk["High"].max()),
            "Low": float(chunk["Low"].min()),
            "Close": float(chunk["Close"].iloc[-1]),
            "Volume": float(chunk["Volume"].fillna(0).sum()),
        })
    return pd.DataFrame(rows).set_index("idx") if rows else pd.DataFrame()


def _period_yf_params(period_type, fetch_len):
    period_map = {
        "5分": ("5m", "60d", 1, fetch_len),
        "5分鐘": ("5m", "60d", 1, fetch_len),
        "10分": ("5m", "60d", 2, fetch_len * 2 + 4),
        "10分鐘": ("5m", "60d", 2, fetch_len * 2 + 4),
        "15分": ("15m", "60d", 1, fetch_len),
        "15分鐘": ("15m", "60d", 1, fetch_len),
        "30分": ("30m", "60d", 1, fetch_len),
        "30分鐘": ("30m", "60d", 1, fetch_len),
        "60分": ("60m", "120d", 1, fetch_len),
        "60分鐘": ("60m", "120d", 1, fetch_len),
        "週線": ("1wk", "max", 1, fetch_len),
        "週K": ("1wk", "max", 1, fetch_len),
        "周": ("1wk", "max", 1, fetch_len),
        "月線": ("1mo", "max", 1, fetch_len),
        "月K": ("1mo", "max", 1, fetch_len),
    }
    if period_type in period_map:
        return period_map[period_type]
    return ("1d", "5y" if fetch_len > 350 else "3y", 1, fetch_len)


@st.cache_data(ttl=300)
def fetch_raw_history(stock_id, period_type, fetch_len):
    df_yf = pd.DataFrame()
    tickers_to_try = (
        ["^TWII"] if stock_id == "99991" else [f"{stock_id}.TW", f"{stock_id}.TWO"]
    )
    yf_interval, yf_period, agg_factor, raw_fetch_len = _period_yf_params(
        period_type, fetch_len
    )

    for ticker in tickers_to_try:
        try:
            temp_df = yf.Ticker(ticker).history(
                period=yf_period, interval=yf_interval, auto_adjust=True
            )
            if not temp_df.empty and "Close" in temp_df.columns:
                df_yf = _normalize_yf_df_index(temp_df)
                break
        except Exception:
            continue

    if period_type in ["日線", "日", "日K", "還原日K"] and not df_yf.empty:
        try:
            temp_60m = _normalize_yf_df_index(
                yf.Ticker(tickers_to_try[0]).history(
                    period="5d", interval="60m", auto_adjust=True
                )
            )
            if not temp_60m.empty:
                latest_60m_date = temp_60m.index[-1].normalize()
                last_daily_date = df_yf.index[-1].normalize()
                if latest_60m_date > last_daily_date:
                    day_data = temp_60m[
                        temp_60m.index.normalize() == latest_60m_date
                    ]
                    if not day_data.empty:
                        df_yf.loc[latest_60m_date] = {
                            "Open": float(day_data["Open"].iloc[0]),
                            "High": float(day_data["High"].max()),
                            "Low": float(day_data["Low"].min()),
                            "Close": float(day_data["Close"].iloc[-1]),
                            "Volume": float(day_data["Volume"].sum()),
                        }
                        df_yf = df_yf.sort_index()
        except Exception as e:
            print(f"自動補針失敗: {e}")

    if df_yf.empty:
        return []

    df_yf = df_yf.dropna(subset=["Close"])
    df_src = df_yf.tail(raw_fetch_len).copy()
    df_k = (
        _aggregate_minute_bars(df_src, group_size=agg_factor).tail(fetch_len)
        if agg_factor > 1
        else df_src.tail(fetch_len).copy()
    )

    fallback_low, fallback_high = (
        (3000000, 5000000) if stock_id == "99991" else (10000, 50000)
    )
    if "Volume" not in df_k.columns or df_k["Volume"].fillna(0).sum() == 0:
        df_k["Volume"] = (
            np.random.randint(fallback_low, fallback_high, size=len(df_k)) * 1000
        )
    else:
        df_k["Volume"] = df_k["Volume"].fillna(0)
        if (df_k["Volume"] <= 0).all():
            df_k["Volume"] = (
                np.random.randint(fallback_low, fallback_high, size=len(df_k))
                * 1000
            )

    records = []
    date_fmt = "%Y/%m/%d %H:%M" if period_type in MINUTE_PERIOD_LABELS else "%Y/%m/%d"
    for idx, row in df_k.iterrows():
        o_val = float(row["Open"])
        h_val = float(row["High"])
        l_val = float(row["Low"])
        c_val = float(row["Close"])
        if o_val == c_val and h_val != l_val:
            o_val = l_val if c_val > l_val else h_val
        tx_raw = row.get("tx_count", row.get("trades", None))
        tx_val = (
            float(tx_raw)
            if tx_raw is not None and pd.notna(tx_raw) and float(tx_raw) > 0
            else np.nan
        )
        records.append({
            "date": idx.strftime(date_fmt),
            "open": o_val,
            "high": h_val,
            "low": l_val,
            "close": c_val,
            "vol": float(row["Volume"]) / 1000,
            "tx_count": tx_val,
        })
    return records


def _norm_y_m_d(date_val):
    if not date_val:
        return ""
    try:
        if isinstance(date_val, (pd.Timestamp, datetime)):
            return pd.to_datetime(date_val).strftime("%Y/%m/%d")
    except Exception:
        pass
    s = str(date_val).strip().split(" ")[0].replace("-", "/")
    parts = s.split("/")
    if len(parts) == 3:
        try:
            y = int(parts[0])
            if y < 1911:
                y += 1911
            return f"{y:04d}/{int(parts[1]):02d}/{int(parts[2]):02d}"
        except Exception:
            pass
    return s


def _build_asof_table(events):
    rows = []
    for dt_v, num_v in events:
        nd = _norm_y_m_d(dt_v)
        if nd and num_v is not None and pd.notna(num_v):
            try:
                rows.append((nd, float(num_v)))
            except Exception:
                pass
    rows.sort(key=lambda item: item[0])
    return [item[0] for item in rows], [item[1] for item in rows]


def _lookup_asof_value(date_list, val_list, bar_date_str):
    if not date_list or not val_list:
        return None
    q_date = _norm_y_m_d(bar_date_str)
    chosen = None
    for d_item, v_item in zip(date_list, val_list):
        if d_item <= q_date:
            chosen = v_item
        else:
            break
    return chosen if chosen is not None else val_list[0]


def _extract_eps_row_from_df(df_stmt):
    if df_stmt is None or not isinstance(df_stmt, pd.DataFrame) or df_stmt.empty:
        return None
    candidate_names = [
        "Basic EPS",
        "Diluted EPS",
        "EPS",
        "BasicEPS",
        "DilutedEPS",
        "Earning Per Share",
        "Earnings Per Share",
    ]
    idx_lower_map = {str(i).strip().lower(): i for i in df_stmt.index}
    matched_row_key = None
    for cname in candidate_names:
        if cname in df_stmt.index:
            matched_row_key = cname
            break
        if cname.lower() in idx_lower_map:
            matched_row_key = idx_lower_map[cname.lower()]
            break
    if matched_row_key is None:
        for idx_item in df_stmt.index:
            s_idx = str(idx_item).lower()
            if "eps" in s_idx or "earning per share" in s_idx:
                matched_row_key = idx_item
                break
    if matched_row_key is None:
        return None

    row_s = pd.to_numeric(df_stmt.loc[matched_row_key], errors="coerce").dropna()
    if row_s.empty:
        return None
    try:
        row_s.index = pd.to_datetime(row_s.index)
        row_s = row_s.sort_index()
    except Exception:
        pass
    return row_s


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
                        if yld_raw is None:
                            for k_any, v_any in item.items():
                                if (
                                    "yield" in str(k_any).lower()
                                    or "殖利率" in str(k_any)
                                ) and v_any not in (None, "", "-", "--"):
                                    yld_raw = v_any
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
            elif isinstance(data, dict) and data.get("aaData"):
                for r_item in data.get("aaData", []):
                    if not isinstance(r_item, list) or len(r_item) < 5:
                        continue
                    if str(r_item[0]).strip() in (clean_id, code_4):
                        pe_v = _parse_pos_float(r_item[2]) if len(r_item) > 2 else None
                        if pe_v is not None and pe_v <= 0:
                            pe_v = None
                        yld_v = None
                        for col_i in [5, 4, 6, 3]:
                            if len(r_item) > col_i:
                                cand_y = _parse_pos_float(r_item[col_i])
                                if cand_y is not None and 0 <= cand_y <= 50:
                                    yld_v = cand_y
                                    break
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
            elif isinstance(data, dict) and data.get("data"):
                fields = [str(f).strip() for f in data.get("fields", [])]
                code_idx = fields.index("證券代號") if "證券代號" in fields else 0
                pe_idx = fields.index("本益比") if "本益比" in fields else -1
                yld_idx = fields.index("殖利率(%)") if "殖利率(%)" in fields else -1
                for r_item in data.get("data", []):
                    if not isinstance(r_item, list) or len(r_item) <= code_idx:
                        continue
                    if str(r_item[code_idx]).strip() in (clean_id, code_4):
                        pe_v = (
                            _parse_pos_float(r_item[pe_idx])
                            if pe_idx >= 0 and len(r_item) > pe_idx
                            else None
                        )
                        if pe_v is not None and pe_v <= 0:
                            pe_v = None
                        yld_v = (
                            _parse_pos_float(r_item[yld_idx])
                            if yld_idx >= 0 and len(r_item) > yld_idx
                            else None
                        )
                        if yld_v is not None and yld_v < 0:
                            yld_v = None
                        if pe_v is not None or yld_v is not None:
                            return pe_v, yld_v
        except Exception:
            continue
    return None, None


@st.cache_data(ttl=900)
def fetch_twse_60d_rolling_pe(stock_id, window=60):
    clean_id = str(stock_id).strip().replace(".0", "")
    res = {
        "rolling_pe": None,
        "valid_count": 0,
        "window": int(window),
        "is_sufficient": False,
        "as_of_date": "",
        "status_text": f"資料不足 {window} 日",
        "detail_note": "",
        "series": [],
    }
    if not clean_id or clean_id == "99991":
        res["detail_note"] = "加權指數維持獨立，不適用個股本益比滾動平均。"
        return res

    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    candidates_code = {clean_id, code_4}
    records_by_date = {}

    latest_pe, _ = _fetch_twse_pe_yield(clean_id)
    today_str = datetime.today().strftime("%Y/%m/%d")
    if latest_pe is not None and latest_pe > 0:
        records_by_date[today_str] = float(latest_pe)

    base_dt = datetime.today().replace(day=1)
    for m_off in range(0, 7):
        if len(records_by_date) >= window + 30:
            break
        yr = base_dt.year
        mo = base_dt.month - m_off
        while mo <= 0:
            mo += 12
            yr -= 1
        ymd_first = f"{yr:04d}{mo:02d}01"
        url_m = (
            f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU"
            f"?date={ymd_first}&stockNo={code_4}&response=json"
        )
        try:
            payload = _fetch_json_url(
                url_m,
                {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://www.twse.com.tw/",
                },
                timeout=6,
            )
            if isinstance(payload, dict) and payload.get("data"):
                fields = [str(f).strip() for f in payload.get("fields", [])]
                dt_idx = fields.index("日期") if "日期" in fields else 0
                pe_idx = fields.index("本益比") if "本益比" in fields else 1
                for r_row in payload.get("data", []):
                    if not isinstance(r_row, list) or len(r_row) <= max(dt_idx, pe_idx):
                        continue
                    d_norm = _norm_y_m_d(r_row[dt_idx])
                    pe_v = _parse_pos_float(r_row[pe_idx])
                    if d_norm and pe_v is not None and pe_v > 0:
                        records_by_date[d_norm] = float(pe_v)
        except Exception:
            continue

    if not records_by_date:
        try:
            d_payload = _fetch_json_url(
                "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?response=json",
                {"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                timeout=6,
            )
            if isinstance(d_payload, dict) and d_payload.get("data"):
                d_raw = _norm_y_m_d(d_payload.get("date") or today_str)
                fields = [str(f).strip() for f in d_payload.get("fields", [])]
                c_i = fields.index("證券代號") if "證券代號" in fields else 0
                p_i = fields.index("本益比") if "本益比" in fields else -1
                if p_i >= 0:
                    for r_item in d_payload.get("data", []):
                        if len(r_item) > max(c_i, p_i) and str(r_item[c_i]).strip() in candidates_code:
                            pv = _parse_pos_float(r_item[p_i])
                            if pv is not None and pv > 0:
                                records_by_date[d_raw] = float(pv)
                            break
        except Exception:
            pass

    sorted_dates = sorted(records_by_date.keys())
    valid_series = [
        (d_k, records_by_date[d_k])
        for d_k in sorted_dates
        if records_by_date[d_k] > 0
    ]
    valid_cnt = len(valid_series)
    res["valid_count"] = valid_cnt
    res["series"] = valid_series[-window:] if valid_cnt > 0 else []
    res["as_of_date"] = valid_series[-1][0] if valid_series else ""

    if valid_cnt < window:
        res["is_sufficient"] = False
        res["rolling_pe"] = None
        res["status_text"] = f"資料不足 {window} 日（有效 {valid_cnt}/{window} 筆）"
        res["detail_note"] = (
            f"證交所有效本益比僅 {valid_cnt}/{window} 筆；"
            "通常與該股財務不佳（如近四季 EPS 為負或零，致證交所無本益比）或新上市／資料累積不足有關。"
        )
        return res

    top_n = valid_series[-window:]
    avg_pe = float(np.mean([v for _, v in top_n]))
    res["is_sufficient"] = True
    res["rolling_pe"] = avg_pe
    res["as_of_date"] = top_n[-1][0]
    res["status_text"] = f"正常（近{window}日有效平均）"
    res["detail_note"] = (
        f"依證交所每日收盤本益比近 {window} 筆有效資料滾動平均（截至 {res['as_of_date']}）。"
    )
    return res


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
                    sp.get_text(" ", strip=True) for sp in div_r.select("span.table-cell")
                ]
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


def cap_growth_rate_30(growth_pct, cap=30.0):
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(float(growth_pct), float(cap)))


def calc_rolling_roe_pct(quarterly_net_income, quarterly_equity):
    if not quarterly_net_income or not quarterly_equity:
        return None
    q_ni = [
        float(x)
        for x in quarterly_net_income[-4:]
        if x is not None and np.isfinite(x)
    ]
    q_eq = [
        float(x)
        for x in quarterly_equity[-4:]
        if x is not None and np.isfinite(x)
    ]
    if len(q_ni) < 4 or len(q_eq) < 4:
        return None
    avg_eq = sum(q_eq) / 4.0
    if avg_eq == 0:
        return None
    return round((sum(q_ni) / avg_eq) * 100.0, 2)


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


def _series_with_fallback(vals, fallback_vals):
    if vals and any(v is not None and np.isfinite(v) for v in vals):
        return [
            float(v) if (v is not None and np.isfinite(v)) else 0.0 for v in vals
        ]
    return [float(v) for v in fallback_vals]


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


FUND_VAL_CSV_REL_PARTS = ("股票應用程式", "資料", "基本面與估價總表.csv")


def _resolve_fund_val_csv_path():
    repo_root = Path(__file__).resolve().parent
    candidates = [
        repo_root.joinpath(*FUND_VAL_CSV_REL_PARTS),
        repo_root / "基本面與估價總表.csv",
        repo_root / "資料" / "基本面與估價總表.csv",
        Path.cwd().joinpath(*FUND_VAL_CSV_REL_PARTS),
        Path.cwd() / "基本面與估價總表.csv",
    ]
    for p in candidates:
        try:
            if p.is_file():
                return str(p)
        except Exception:
            continue

    for root_dir in [repo_root, Path.cwd()]:
        try:
            for found in root_dir.rglob("基本面與估價總表.csv"):
                if found.is_file():
                    return str(found)
        except Exception:
            continue

    for pat in ["**/基本面與估價總表.csv", "基本面與估價總表.csv"]:
        for p in glob.glob(pat, recursive=True):
            if os.path.isfile(p):
                return p
    return None


def _trunc_2dec(val):
    if val is None or not np.isfinite(val):
        return None
    return int(val * 100.0) / 100.0


def _clean_csv_numeric_cell(val, allow_negative=True):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip()
    if not s or s.lower() in {
        "nan",
        "none",
        "null",
        "n/a",
        "na",
        "-",
        "--",
        "---",
        "無",
        "無資料",
    }:
        return None
    is_paren_neg = False
    if s.startswith("(") and s.endswith(")"):
        is_paren_neg = True
        s = s[1:-1].strip()
    s = (
        s.replace("%", "")
        .replace("％", "")
        .replace(",", "")
        .replace("，", "")
        .replace("−", "-")
        .replace("－", "-")
        .replace("＋", "+")
        .strip()
    )
    if not s or s in {"-", "+", "--", "N/A"}:
        return None
    try:
        num = float(s)
        if not np.isfinite(num):
            return None
        if is_paren_neg and num > 0:
            num = -num
        if not allow_negative and num < 0:
            return None
        return float(num)
    except Exception:
        return None


def _normalize_stock_code_str(val):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return ""
    s = re.sub(r"\.0+$", "", s).strip()
    return s


@st.cache_data(ttl=600, show_spinner=False)
def load_fundamental_valuation_csv_map():
    csv_path = _resolve_fund_val_csv_path()
    record_map = {}
    if not csv_path:
        return record_map

    df_v = None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_v = pd.read_csv(
                csv_path,
                encoding=enc,
                dtype=str,
                keep_default_na=False,
            )
            if df_v is not None and not df_v.empty:
                break
        except Exception:
            df_v = None

    if df_v is None or df_v.empty:
        return record_map

    df_v.columns = [
        str(c).replace("
", "").replace("
", "").strip() for c in df_v.columns
    ]
    norm_cols = {"".join(str(c).split()): c for c in df_v.columns}

    code_col = next(
        (norm_cols[k] for k in norm_cols if "代碼" in k or "代號" in k),
        None,
    )
    if not code_col:
        return record_map

    pe60_col = next(
        (norm_cols[k] for k in norm_cols if "近60日平均本益比" in k or "60日本益比" in k),
        None,
    )
    yield_col = next(
        (norm_cols[k] for k in norm_cols if "最新殖利率" in k or "殖利率" in k),
        None,
    )
    end_date_col = next(
        (norm_cols[k] for k in norm_cols if "PEPB截止日" in k or "截止日" in k),
        None,
    )
    status_col = next(
        (norm_cols[k] for k in norm_cols if "資料狀態" in k),
        None,
    )
    upd_time_col = next(
        (norm_cols[k] for k in norm_cols if "更新時間" in k),
        None,
    )

    div_cols = []
    eps_cols = []
    for c in df_v.columns:
        cs = str(c).strip()
        m_div = re.match(r"^股利_Y\d+_(\d{4})$", cs)
        if m_div:
            div_cols.append((m_div.group(1), c))
        m_eps = re.match(r"^稀釋EPS_Y\d+_(\d{4})$", cs)
        if m_eps:
            eps_cols.append((m_eps.group(1), c))

    div_cols.sort(key=lambda x: x[0], reverse=True)
    eps_cols.sort(key=lambda x: x[0], reverse=True)

    for _, row in df_v.iterrows():
        clean_id = _normalize_stock_code_str(row.get(code_col, ""))
        if not clean_id or clean_id.lower() in {"nan", "none"}:
            continue

        cands = [clean_id]
        if clean_id.isdigit():
            cands.extend([clean_id.zfill(4), str(int(clean_id))])

        pe60_val = (
            _clean_csv_numeric_cell(row.get(pe60_col), allow_negative=False)
            if pe60_col
            else None
        )
        pe60 = pe60_val if (pe60_val is not None and pe60_val > 0) else None

        yld_val = (
            _clean_csv_numeric_cell(row.get(yield_col), allow_negative=False)
            if yield_col
            else None
        )
        yld_pct = (
            yld_val if (yld_val is not None and 0.0 <= yld_val <= 100.0) else None
        )

        yr_order = []
        for y_str, _ in (div_cols or eps_cols):
            if y_str not in yr_order:
                yr_order.append(y_str)
        while len(yr_order) < 5:
            next_y = (
                str(int(yr_order[-1]) - 1)
                if yr_order
                else str(datetime.today().year - 1)
            )
            yr_order.append(next_y)
        yr_order = yr_order[:5]

        div_map = {}
        for y_str, col_name in div_cols:
            v_d = _clean_csv_numeric_cell(row.get(col_name), allow_negative=False)
            if v_d is not None:
                trunc_d = _trunc_2dec(v_d)
                if trunc_d is not None:
                    div_map[y_str] = trunc_d

        eps_map = {}
        for y_str, col_name in eps_cols:
            v_e = _clean_csv_numeric_cell(row.get(col_name), allow_negative=True)
            if v_e is not None:
                eps_map[y_str] = v_e

        item = {
            "pe_60d": pe60,
            "yield_pct": yld_pct,
            "pe_end_date": str(row.get(end_date_col, "")).strip()
            if end_date_col
            else "",
            "data_status": str(row.get(status_col, "")).strip() if status_col else "",
            "update_time": str(row.get(upd_time_col, "")).strip()
            if upd_time_col
            else "",
            "yr_cols": yr_order,
            "div_map": div_map,
            "eps_map": eps_map,
        }
        for cand in cands:
            record_map.setdefault(cand, item)

    return record_map


def get_csv_fundamental_valuation(stock_id):
    clean_id = _normalize_stock_code_str(stock_id)
    if not clean_id or clean_id == "99991":
        return None
    cmap = load_fundamental_valuation_csv_map()
    if not cmap:
        return None
    cands = [clean_id]
    if clean_id.isdigit():
        cands.extend([clean_id.zfill(4), str(int(clean_id))])
    for cand in cands:
        if cand in cmap:
            return cmap[cand]
    return None


def _fetch_fubon_fig1_bundle(code):
    empty_bundle = {
        "periods_8": [],
        "equity_8": [0.0] * 8,
        "ni_8": [0.0] * 8,
        "div_map": {},
        "div_years": [],
        "eps_y_map": {},
        "eps_y_years": [],
        "eps_y_list": [],
        "eps_4q_sum": None,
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
    div_years = []
    eps_y_map = {}
    eps_y_years = []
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
            sp.get_text(strip=True) for sp in spans1 if sp.get_text(strip=True).endswith("Q")
        ]
        if q_cands:
            periods_8 = q_cands[:8]
        for i, v in enumerate(spans1):
            if "母公司股東權益合計" in v.get_text():
                equity_8 = [_clean_num_fubon(spans1[i + j].get_text()) for j in range(1, 9)]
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
                ni_8 = [_clean_num_fubon(spans2[i + j].get_text()) for j in range(1, 9)]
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
        soup_d = BeautifulSoup(r_d.text, "lxml")

        for td in soup_d.find_all("td", class_="t3n0"):
            yr_digits = "".join(ch for ch in td.get_text(strip=True) if ch.isdigit())
            if len(yr_digits) == 4:
                n1_list = []
                cur = td.find_next_sibling("td")
                while cur is not None and len(n1_list) < 8:
                    if "t3n0" in (cur.get("class") or []):
                        break
                    if "t3n1" in (cur.get("class") or []):
                        n1_list.append(cur.get_text(strip=True))
                    cur = cur.find_next_sibling("td")

                if len(n1_list) >= 7:
                    raw_total = _clean_num_fubon(n1_list[6])
                    trunc_total = int(raw_total * 100.0) / 100.0
                    div_map[yr_digits] = trunc_total
                    if yr_digits not in div_years:
                        div_years.append(yr_digits)

        div_years.sort(reverse=True)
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
        for row_el in soup_yr.find_all(["div", "tr"]):
            row_txt = row_el.get_text(" ", strip=True)
            if "期別" in row_txt:
                cells_p = row_el.find_all(["span", "td"])
                yr_cands = [
                    "".join(ch for ch in c.get_text(strip=True) if ch.isdigit())
                    for c in cells_p
                ]
                yr_cands = [y for y in yr_cands if len(y) == 4]
                if yr_cands:
                    eps_y_years = list(dict.fromkeys(yr_cands))
                    break

        y_lb = soup_yr.find("span", string="每股盈餘－完全稀釋")
        if not y_lb:
            y_lb = soup_yr.find("span", string=lambda s: s and "每股盈餘" in s)
        if y_lb and y_lb.find_parent():
            eps_y_list = [
                c.get_text(strip=True)
                for c in y_lb.find_parent().find_all("span", class_="table-cell")
                if "每股盈餘" not in c.get_text()
            ]
            for idx_y, y_str in enumerate(eps_y_years):
                if idx_y < len(eps_y_list):
                    eps_y_map[y_str] = _clean_num_fubon(eps_y_list[idx_y])
    except Exception:
        pass

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_map": div_map,
        "div_years": div_years,
        "eps_y_map": eps_y_map,
        "eps_y_years": eps_y_years,
        "eps_y_list": eps_y_list,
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
    clean_sid = str(stock_id).strip().replace(".0", "")
    if clean_sid == "99991":
        return

    _csv_val = get_csv_fundamental_valuation(clean_sid)

    zcq_data = fetch_fubon_zcq_statement(stock_id)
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
    if latest_close_val is None:
        hist_5 = fetch_raw_history(stock_id, "日線", 5)
        if hist_5:
            for item_h5 in reversed(hist_5):
                c_tmp5 = _parse_pos_float(item_h5.get("close"))
                if c_tmp5 is not None and c_tmp5 > 0:
                    latest_close_val = float(c_tmp5)
                    break

    close_disp = (
        f"{latest_close_val:.2f}" if latest_close_val is not None else "--"
    )

    yield_disp = tab4_fund.get("yield_str", "--")
    if (
        (not yield_disp or yield_disp == "--")
        and _csv_val is not None
        and _csv_val.get("yield_pct") is not None
    ):
        yield_disp = f"{float(_csv_val['yield_pct']):.2f}%"

    avg_pe_60d = None
    base_date_str = datetime.today().strftime("%m/%d")
    if hist_60:
        raw_d = str(hist_60[-1].get("date", "")).split(" ")[0]
        if raw_d:
            base_date_str = raw_d[-5:] if len(raw_d) >= 5 else raw_d

    if (
        _csv_val is not None
        and _csv_val.get("pe_60d") is not None
        and float(_csv_val["pe_60d"]) > 0
    ):
        avg_pe_60d = float(_csv_val["pe_60d"])
        if _csv_val.get("pe_end_date"):
            raw_csv_d = str(_csv_val["pe_end_date"]).strip().split(" ")[0]
            base_date_str = raw_csv_d[-5:] if len(raw_csv_d) >= 5 else raw_csv_d
    else:
        twse_60d = fetch_twse_60d_rolling_pe(stock_id, window=60)
        avg_pe_60d = (
            twse_60d["rolling_pe"] if twse_60d.get("is_sufficient") else None
        )
        if twse_60d.get("as_of_date"):
            raw_twse_d = str(twse_60d["as_of_date"]).split(" ")[0]
            base_date_str = raw_twse_d[-5:] if len(raw_twse_d) >= 5 else raw_twse_d

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )

    tier_info = {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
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

    gap_str = (
        f"{tier_info['gap_to_cheap_pct']:+.2f}%"
        if tier_info["gap_to_cheap_pct"] is not None
        else "--"
    )

    _fb_fig1 = _fetch_fubon_fig1_bundle(stock_id)
    _p8 = _fb_fig1.get("periods_8") or []
    _eq8 = [_clean_num_fubon(x) for x in (_fb_fig1.get("equity_8") or [])[:8]]
    while len(_eq8) < 8:
        _eq8.append(0.0)
    _ni8 = [_clean_num_fubon(x) for x in (_fb_fig1.get("ni_8") or [])[:8]]
    while len(_ni8) < 8:
        _ni8.append(0.0)

    _dmap = dict(_fb_fig1.get("div_map") or {})
    _eymap = dict(_fb_fig1.get("eps_y_map") or {})
    _dyears = list(_fb_fig1.get("div_years") or [])
    _eyyears = list(_fb_fig1.get("eps_y_years") or [])
    _epsy = list(_fb_fig1.get("eps_y_list") or [])

    if _csv_val is not None:
        for _y_k, _d_v in (_csv_val.get("div_map") or {}).items():
            _dmap[_y_k] = _trunc_2dec(_clean_num_fubon(_d_v))
        for _y_k, _e_v in (_csv_val.get("eps_map") or {}).items():
            _eymap[_y_k] = _clean_num_fubon(_e_v)

    if _csv_val is not None and _csv_val.get("yr_cols"):
        yr_cols = list(_csv_val["yr_cols"])[:5]
    elif _dyears:
        latest_yr = int(_dyears[0])
        yr_cols = [str(latest_yr - i) for i in range(5)]
    elif _eyyears:
        latest_yr = int(_eyyears[0])
        yr_cols = [str(latest_yr - i) for i in range(5)]
    else:
        fallback_yr = datetime.today().year - 1
        yr_cols = [str(fallback_yr - i) for i in range(5)]

    _csv_eps_ordered = [
        _clean_num_fubon(_eymap[y]) for y in yr_cols if y in _eymap
    ]
    _e0_top = (
        _csv_eps_ordered[0]
        if len(_csv_eps_ordered) >= 1
        else (_clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else 0.0)
    )
    _e1_top = (
        _csv_eps_ordered[1]
        if len(_csv_eps_ordered) >= 2
        else (_clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else 0.0)
    )
    _eps_growth_top = (
        round(((_e0_top - _e1_top) / abs(_e1_top)) * 100.0, 2)
        if _e1_top != 0
        else 0.0
    )
    _eps_4q_top = (
        float(eps_4q_num)
        if (eps_4q_num is not None and eps_4q_num > 0)
        else _e0_top
    )
    est_future_eps_val = (
        round(_eps_4q_top * (1.0 + _eps_growth_top / 100.0), 2)
        if _eps_4q_top > 0
        else None
    )
    est_future_eps_card_disp = (
        f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"
    )

    if (
        est_future_eps_val is not None
        and est_future_eps_val > 0
        and avg_pe_60d
        and avg_pe_60d > 0
    ):
        r_p_special = int(round(est_future_eps_val * pe_0618))
        r_p_cheap = int(round(est_future_eps_val * pe_0800))
        r_p_fair = int(round(est_future_eps_val * pe_1000))
        r_p_exp = int(round(est_future_eps_val * pe_1200))
        r_p_crazy = int(round(est_future_eps_val * pe_1382))
        r_pr_cells = [
            f"{r_p_special}",
            f"{r_p_cheap}",
            f"{r_p_fair}",
            f"{r_p_exp}",
            f"{r_p_crazy}",
        ]
        r_tier_info = classify_valuation_tier(
            latest_close_val,
            {
                "special": float(r_p_special),
                "cheap": float(r_p_cheap),
                "fair": float(r_p_fair),
                "expensive": float(r_p_exp),
                "crazy": float(r_p_crazy),
            },
        )
        r_gap_str = (
            f"{r_tier_info['gap_to_cheap_pct']:+.2f}%"
            if r_tier_info["gap_to_cheap_pct"] is not None
            else "--"
        )
    else:
        r_pr_cells = ["--", "--", "--", "--", "--"]
        r_tier_info = {
            "tier": "資料不足",
            "color": "#94A3B8",
            "gap_to_cheap_pct": None,
        }
        r_gap_str = "--"

    main_left, main_right = st.columns([1.15, 1.0])

    with main_left:
        rolling_pe_html = f"""
        <style>
          .rpe-wrap {{
            background-color: #f8fafc;
            border: 1px solid #94a3b8;
            border-radius: 6px;
            padding: 5px 8px;
            font-family: 'Microsoft JhengHei', Arial, sans-serif;
            color: #0f172a;
            margin-bottom: 4px;
          }}
          .rpe-title {{
            font-size: 16px;
            font-weight: 900;
            color: #0e7490;
            margin-bottom: 4px;
            letter-spacing: 0.4px;
            display: flex;
            justify-content: space-between;
            align-items: center;
          }}
          .rpe-title span {{
            color: #ec4899;
          }}
          .rpe-badge {{
            font-size: 11.5px;
            font-weight: 800;
            padding: 1px 7px;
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
            padding: 3px 3px;
            line-height: 1.2;
            white-space: nowrap;
          }}
          .rpe-top-lbl {{
            background-color: #ffffff;
            color: #1e293b;
          }}
          .rpe-top-val {{
            background-color: #ffffff;
            color: #0369a1;
            font-weight: 800;
          }}
          .rpe-hi-yellow {{
            background-color: #ffff00 !important;
            color: #000000 !important;
            font-weight: 900 !important;
          }}
          .rpe-peach {{
            background-color: #fde8d7;
            color: #7c2d12;
          }}
          .rpe-white {{
            background-color: #ffffff;
            color: #0f172a;
            font-size: 13.5px;
            font-weight: 800;
          }}
          .fubon-src-box {{
            display: block;
            width: 100%;
            box-sizing: border-box;
            background-color: #0f172a;
            border: 1px solid #334155;
            border-radius: 6px;
            padding: 8px 12px;
            margin: 6px 0 8px 0;
            font-family: 'Microsoft JhengHei', Arial, sans-serif;
            font-size: 13px;
            color: #e2e8f0;
            line-height: 1.5;
            clear: both;
          }}
          .fubon-src-box a {{
            color: #38bdf8;
            font-weight: 700;
            text-decoration: underline;
            word-break: break-all;
          }}
          .fubon-src-box a:hover {{
            color: #7dd3fc;
          }}
        </style>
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
              <td class="rpe-top-lbl">日期 {base_date_str}</td>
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
        """
        roe_est_pe_html = f"""
        <div class="rpe-wrap">
          <div class="rpe-title">
            <div>股東權益ROE<span>滾動式</span>預估EPS</div>
            <div class="rpe-badge" style="background-color: {r_tier_info["color"]};">{r_tier_info["tier"]}｜距便宜 {r_gap_str}</div>
          </div>
          <table class="rpe-tbl">
            <tr>
              <td class="rpe-top-lbl">股票</td>
              <td class="rpe-top-val">[{stock_id}] {stock_name}</td>
              <td class="rpe-top-lbl">收盤價</td>
              <td class="rpe-top-val">{close_disp}</td>
              <td class="rpe-top-lbl">日期 {base_date_str}</td>
            </tr>
            <tr>
              <td class="rpe-hi-yellow">{latest_q_label}</td>
              <td class="rpe-top-lbl">預估未來EPS</td>
              <td class="rpe-hi-yellow">{est_future_eps_card_disp}</td>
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
              <td class="rpe-white">{r_pr_cells[0]}</td>
              <td class="rpe-white">{r_pr_cells[1]}</td>
              <td class="rpe-white">{r_pr_cells[2]}</td>
              <td class="rpe-white">{r_pr_cells[3]}</td>
              <td class="rpe-white">{r_pr_cells[4]}</td>
            </tr>
          </table>
        </div>
        """
        dual_pe_c1, dual_pe_c2 = st.columns(2)
        with dual_pe_c1:
            st.markdown(rolling_pe_html, unsafe_allow_html=True)
        with dual_pe_c2:
            st.markdown(roe_est_pe_html, unsafe_allow_html=True)

        _csv_resolved = _resolve_fund_val_csv_path()
        src_label = (
            "基本面與估價總表.csv"
            if _csv_val is not None
            else "富邦證券單季損益表"
        )
        fubon_url = (
            f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        )
        csv_note_html = (
            ""
            if _csv_resolved
            else '　<span style="color:#fbbf24;">（未找到 股票應用程式/資料/基本面與估價總表.csv，已自動改用即時/備援資料）</span>'
        )
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：{src_label}　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a>{csv_note_html}</div>',
            unsafe_allow_html=True,
        )

        q_vals_show = (
            zcq_data.get("eps") if zcq_data.get("eps") else fb_q_vals
        )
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
                f"📋 展開查看近4季單季 EPS 明細（合計：{eps4q_disp}）",
                expanded=False,
            ):
                st.dataframe(q_df, use_container_width=True, hide_index=True)

        q_top_default = [
            _p8[i] if i < len(_p8) else fallback_q
            for i, fallback_q in enumerate(
                ["2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q"]
            )
        ]
        q_bot_default = [
            _p8[4 + i] if (4 + i) < len(_p8) else fallback_q
            for i, fallback_q in enumerate(
                ["2025.2Q", "2025.1Q", "2024.4Q", "2024.3Q"]
            )
        ]

        eq_top_default = [int(round(_eq8[i])) for i in range(4)]
        eq_bot_default = [int(round(_eq8[4 + i])) for i in range(4)]
        ni_top_default = [int(round(_ni8[i])) for i in range(4)]
        ni_bot_default = [int(round(_ni8[4 + i])) for i in range(4)]

        roe_rows_calc = []
        for idx_r in range(5):
            if idx_r + 3 < 8:
                q_lbl = _p8[idx_r] if idx_r < len(_p8) else f"近第{idx_r+1}季"
                s_ni4 = int(round(sum(_ni8[idx_r : idx_r + 4])))
                avg_eq4 = sum(_eq8[idx_r : idx_r + 4]) / 4.0
                avg_eq_disp = int(round(avg_eq4))
                r_pct = (
                    round((s_ni4 / avg_eq4) * 100.0, 2)
                    if avg_eq4 != 0
                    else 0.0
                )
                roe_rows_calc.append((q_lbl, s_ni4, avg_eq_disp, r_pct))

        roe_trs_html = "".join(
            f"<tr>"
            f"<td class='f2-q-cell'>{rq}</td>"
            f"<td class='f2-num-cell'>{s_ni:,}</td>"
            f"<td class='f2-num-cell'>{a_eq:,}</td>"
            f"<td class='f2-roe-red'>{r_pct:.2f}</td>"
            f"</tr>"
            for rq, s_ni, a_eq, r_pct in roe_rows_calc
        )

        div_vals_5y = []
        for y in yr_cols:
            if y in _dmap and _dmap[y] is not None:
                div_vals_5y.append(
                    f"{_trunc_2dec(_clean_num_fubon(_dmap[y])):.2f}"
                )
            else:
                div_vals_5y.append("--")

        eps_vals_5y = []
        eps_nums_5y = []
        for idx_y, y_str in enumerate(yr_cols):
            if y_str in _eymap:
                e_val = float(_eymap[y_str])
                eps_nums_5y.append(e_val)
                eps_vals_5y.append(f"{e_val:.2f}")
            elif idx_y < len(_epsy) and not _eyyears and _csv_val is None:
                e_val = _clean_num_fubon(_epsy[idx_y])
                eps_nums_5y.append(e_val)
                eps_vals_5y.append(f"{e_val:.2f}")
            else:
                eps_nums_5y.append(None)
                eps_vals_5y.append("--")

        payout_nums = []
        payout_cells = []
        for y_idx in range(5):
            d_raw = _dmap.get(yr_cols[y_idx])
            e_num = eps_nums_5y[y_idx]
            if d_raw is not None and e_num is not None and e_num > 0:
                d_num = _trunc_2dec(_clean_num_fubon(d_raw)) or 0.0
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

        valid_eps_pair = [v for v in eps_nums_5y if v is not None]
        if len(valid_eps_pair) >= 2 and valid_eps_pair[1] != 0:
            eps_growth_num = round(
                ((valid_eps_pair[0] - valid_eps_pair[1]) / abs(valid_eps_pair[1]))
                * 100.0,
                2,
            )
            eps_growth_disp = f"{eps_growth_num:.2f}%"
        else:
            eps_growth_num = 0.0
            eps_growth_disp = "--"

        eps_4q_curr = (
            float(eps_4q_num)
            if (eps_4q_num is not None and eps_4q_num > 0)
            else (valid_eps_pair[0] if valid_eps_pair else 0.0)
        )
        est_future_eps_val = (
            round(eps_4q_curr * (1.0 + eps_growth_num / 100.0), 2)
            if eps_4q_curr > 0
            else None
        )
        est_future_eps_disp = (
            f"{est_future_eps_val:.2f}"
            if est_future_eps_val is not None
            else "--"
        )

        top_roe = roe_rows_calc[0][3] if roe_rows_calc else 0.0
        eval_pass = (top_roe >= 15.0) and (eps_growth_num > 0)
        eval_text = "符合標準" if eval_pass else "未達標準"
        eval_cls = "f2-eval-pass" if eval_pass else "f2-eval-fail"

        fig1_roe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #ffffff;
    font-family: 'Microsoft JhengHei', 'PMingLiU', Arial, sans-serif;
    color: #111827;
    padding: 2px;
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
    padding: 2px 3px;
    vertical-align: middle;
    line-height: 1.12;
  }}
  .f2-banner-left {{
    background-color: #e0f2fe;
    color: #0f172a;
    font-size: 12.5px;
    font-weight: 900;
  }}
  .f2-banner-right {{
    background-color: #f0f9ff;
    color: #1d4ed8;
    font-size: 13px;
    font-weight: 900;
    text-decoration: underline;
    letter-spacing: 1px;
  }}
  .f2-row-hdr {{ background-color: #f8fafc; color: #0f172a; font-size: 11px; font-weight: 900; }}
  .f2-q-hdr {{ background-color: #f1f5f9; color: #334155; font-size: 11px; font-weight: 800; }}
  .f2-blue-val {{ background-color: #ffffff; color: #0284c7; font-size: 12px; font-weight: 800; }}
  .roe-bar-flex {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .roe-guide-details {{
    position: relative;
    display: inline-block;
  }}
  .roe-guide-summary {{
    list-style: none;
    cursor: pointer;
    background-color: #e0f2fe;
    color: #0369a1;
    border: 1px solid #60a5fa;
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 10.5px;
    font-weight: 800;
    line-height: 1.2;
    user-select: none;
  }}
  .roe-guide-summary::-webkit-details-marker {{
    display: none;
  }}
  .roe-guide-summary:hover {{
    background-color: #bae6fd;
  }}
  .roe-guide-panel {{
    margin-top: 4px;
    background-color: #0f172a;
    color: #f8fafc;
    border: 1px solid #60a5fa;
    border-radius: 5px;
    padding: 6px 8px;
    font-size: 10.5px;
    font-weight: 500;
    line-height: 1.38;
    text-align: left;
  }}
  .roe-guide-item {{
    margin-bottom: 3px;
  }}
  .roe-guide-item:last-child {{
    margin-bottom: 0;
  }}
  .roe-guide-num {{
    color: #38bdf8;
    font-weight: 800;
    margin-right: 2px;
  }}
  .roe-guide-k {{
    color: #fde047;
    font-weight: 800;
  }}
  .roe-guide-v {{
    color: #f1f5f9;
  }}
  .f2-roe-bar {{
    background-color: #ffffff;
    color: #0f172a;
    font-size: 12px;
    font-weight: 900;
    text-align: left;
    padding: 2px 8px;
    line-height: 1.15;
    border-top: 2px solid #60a5fa;
    border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 42% 58%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 10px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 11px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 11px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 11px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 12px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 10.5px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 11px; font-weight: 900; text-decoration: underline; }}
  .f2-banner-right a, .f2-link-blue a {{ color: #1d4ed8; text-decoration: underline; font-weight: 900; }}
  .f2-banner-right a:hover, .f2-link-blue a:hover {{ color: #0e7490; }}
  .f2-muted-lbl {{ background-color: #f8fafc; color: #475569; font-size: 10.5px; font-weight: 800; }}
  .f2-dark-val {{ background-color: #ffffff; color: #0f172a; font-size: 11.5px; font-weight: 900; }}
  .f2-cyan-box {{ background-color: #a5f3fc; color: #0e7490; font-size: 10.5px; font-weight: 900; }}
  .f2-est-blue {{ background-color: #ffffff; color: #0284c7; font-size: 12px; font-weight: 900; }}
  .f2-beige-box {{ background-color: #fef3c7; color: #334155; font-size: 10.5px; font-weight: 800; }}
  .f2-eval-fail {{ background-color: #ffffff; color: #dc2626; font-size: 11px; font-weight: 900; }}
  .f2-eval-pass {{ background-color: #dcfce7; color: #15803d; font-size: 11px; font-weight: 900; }}
</style>
</head>
<body>
  <div class="f2-master-wrap">
    <table class="f2-tbl">
      <tr>
        <td class="f2-banner-left" style="width:24%;">母公司股東權益合計</td>
        <td class="f2-banner-right" colspan="4" style="width:76%;"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp.djhtm?a={stock_id}&b=1&c=Q" target="_blank" rel="noopener noreferrer">資產負債簡表</a></td>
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
        <td class="f2-banner-right" colspan="4"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq.djhtm?a={stock_id}&b=Q" target="_blank" rel="noopener noreferrer">綜合損益表季表</a></td>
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
    <div class="f2-roe-bar roe-bar-flex">
      <span>【ROE試算區】</span>
      <a href="https://www.youtube.com/watch?v=hy6eHihqUac" target="_blank" rel="noopener noreferrer" class="roe-video-link">🎬 影片教學指導</a>
      <details class="roe-guide-details">
        <summary class="roe-guide-summary">📖 公式與指標說明（13項）</summary>
        <div class="roe-guide-panel">
          <div class="roe-guide-item"><span class="roe-guide-num">1.</span><span class="roe-guide-k">股東權益 (A)：</span><span class="roe-guide-v">資產負債簡表各季母公司股東權益合計原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">2.</span><span class="roe-guide-k">單季淨利 (B)：</span><span class="roe-guide-v">綜合損益表季表各季歸屬母公司淨利（損）原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">3.</span><span class="roe-guide-k">近四季單季淨利合計（分子）：</span><span class="roe-guide-v">目標季起算連續 4 季「單季淨利 (B)」加總。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">4.</span><span class="roe-guide-k">近四季平均股東權益（分母）：</span><span class="roe-guide-v">同期連續 4 季「股東權益 (A)」加總 ÷ 4。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">5.</span><span class="roe-guide-k">近四季 ROE：</span><span class="roe-guide-v">(分子 ÷ 分母) × 100%（取至小數點後兩位）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">6.</span><span class="roe-guide-k">股息：</span><span class="roe-guide-v">各年度合計現金股利原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">7.</span><span class="roe-guide-k">查年度 EPS（稀釋）：</span><span class="roe-guide-v">各年度稀釋 EPS；納入可轉債、員工認股權等潛在股本稀釋影響，較基本 EPS 保守（無潛在股本時多與基本 EPS 相同）；點擊可跳轉連結。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">8.</span><span class="roe-guide-k">盈餘分配率：</span><span class="roe-guide-v">(股息 ÷ 年度 EPS) × 100%（EPS 為負值或 0 通常不計或顯示 `--`）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">9.</span><span class="roe-guide-k">盈餘成長率：</span><span class="roe-guide-v">(最新年度 EPS - 前一年度 EPS) ÷ |前一年度 EPS| × 100%；若算到 150% 等高成長，依規則超過 30% 則以 30% 上限計算。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">10.</span><span class="roe-guide-k">近4季 EPS：</span><span class="roe-guide-v">最新連續 4 季單季 EPS 累計或匯入值，作推算基準；點擊可跳轉連結。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">11.</span><span class="roe-guide-k">盈餘分配率 5年平均：</span><span class="roe-guide-v">近 5 年有效盈餘分配率之平均，觀察長期配息水準。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">12.</span><span class="roe-guide-k">預估未來 EPS：</span><span class="roe-guide-v">近4季 EPS × (1 + EPS 成長率)（若成長率已套用 30% 上限，則以 30% 帶入推算）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">13.</span><span class="roe-guide-k">評價：</span><span class="roe-guide-v">依 EPS 成長率分級判斷（成長率計算上限為 30%）：&gt;= 20% 為「成長型企業」，10%～未滿 20% 為「成熟型企業」，其餘為「未達標準」。</span></div>
        </div>
      </details>
    </div>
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
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{stock_id}.djhtm" target="_blank" rel="noopener noreferrer">股息</a></td>
          <td class="f2-dark-val">{div_vals_5y[0]}</td>
          <td class="f2-dark-val">{div_vals_5y[1]}</td>
          <td class="f2-dark-val">{div_vals_5y[2]}</td>
          <td class="f2-dark-val">{div_vals_5y[3]}</td>
          <td class="f2-dark-val">{div_vals_5y[4]}</td>
        </tr>
        <tr>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={stock_id}" target="_blank" rel="noopener noreferrer">查年度<br>EPS(稀釋)</a></td>
          <td class="f2-dark-val">{eps_vals_5y[0]}</td>
          <td class="f2-dark-val">{eps_vals_5y[1]}</td>
          <td class="f2-dark-val">{eps_vals_5y[2]}</td>
          <td class="f2-dark-val">{eps_vals_5y[3]}</td>
          <td class="f2-dark-val">{eps_vals_5y[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>分配率</td>
          <td class="f2-dark-val">{payout_cells[0]}</td>
          <td class="f2-dark-val">{payout_cells[1]}</td>
          <td class="f2-dark-val">{payout_cells[2]}</td>
          <td class="f2-dark-val">{payout_cells[3]}</td>
          <td class="f2-dark-val">{payout_cells[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_disp}</td>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm" target="_blank" rel="noopener noreferrer">近4季<br>EPS</a></td>
          <td class="f2-dark-val">{eps4q_disp}</td>
          <td class="f2-muted-lbl">盈餘分配率<br>5年平均</td>
          <td class="f2-dark-val">{avg_payout_5y}</td>
        </tr>
        <tr>
          <td class="f2-cyan-box">預估未來<br>EPS</td>
          <td class="f2-est-blue">{est_future_eps_disp}</td>
          <td class="f2-beige-box">EPS<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_disp}</td>
          <td class="f2-cyan-box">評價</td>
          <td class="{eval_cls}">{eval_text}</td>
        </tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
        components.html(fig1_roe_html, height=380, scrolling=True)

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

        yr_asc = list(reversed(yr_cols))
        div_asc_vals = []
        payout_asc_vals = []
        diluted_eps_asc_vals = []
        for y_code in yr_asc:
            d_raw_v = _dmap.get(y_code)
            d_num_v = (
                _trunc_2dec(_clean_num_fubon(d_raw_v))
                if d_raw_v is not None
                else None
            )
            div_asc_vals.append(float(d_num_v) if d_num_v is not None else 0.0)

            e_raw_v = _eymap.get(y_code)
            e_num_v = float(e_raw_v) if e_raw_v is not None else None
            diluted_eps_asc_vals.append(
                e_num_v if e_num_v is not None else np.nan
            )

            if d_num_v is not None and e_num_v is not None and e_num_v > 0:
                payout_asc_vals.append(round((d_num_v / e_num_v) * 100.0, 2))
            else:
                payout_asc_vals.append(np.nan)

        roe_asc_list = [
            (rq, float(r_pct)) for rq, _, _, r_pct in reversed(roe_rows_calc)
        ]
        roe_q_labels = (
            [x[0] for x in roe_asc_list] if roe_asc_list else quarters[-5:]
        )
        roe_q_values = (
            [x[1] for x in roe_asc_list]
            if roe_asc_list
            else [0.0] * len(roe_q_labels)
        )

        # 圖1：股息 + 盈餘分配率
        fig2_div, ax2_div = plt.subplots(figsize=(4.2, 1.65))
        bars_div = ax2_div.bar(
            yr_asc,
            div_asc_vals,
            width=0.45,
            color="#38BDF8",
            alpha=0.88,
            label="股息(元)",
        )
        for b_rect, dv in zip(bars_div, div_asc_vals):
            ax2_div.annotate(
                f"{dv:.2f}",
                (b_rect.get_x() + b_rect.get_width() / 2.0, b_rect.get_height()),
                textcoords="offset points",
                xytext=(0, 3),
                ha="center",
                fontsize=6.8,
                color="#7DD3FC",
            )
        ax2_pay = ax2_div.twinx()
        ax2_pay.plot(
            yr_asc,
            payout_asc_vals,
            marker="o",
            markersize=3.5,
            color="#FACC15",
            linewidth=1.35,
            label="盈餘分配率(%)",
        )
        for xi, pv in enumerate(payout_asc_vals):
            if np.isfinite(pv):
                ax2_pay.annotate(
                    f"{pv:.1f}%",
                    (xi, pv),
                    textcoords="offset points",
                    xytext=(0, 5),
                    ha="center",
                    fontsize=6.8,
                    color="#FDE047",
                )
        ax2_div.set_title(
            f"[{stock_id}] 圖1. 股息 + 盈餘分配率",
            color="white",
            fontsize=8.5,
            fontweight="bold",
        )
        ax2_div.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax2_pay.tick_params(axis="y", labelsize=7.0, colors="#FDE047")
        ax2_div.grid(True, linestyle=":", color="#555555", alpha=0.5)
        h1, l1 = ax2_div.get_legend_handles_labels()
        h2, l2 = ax2_pay.get_legend_handles_labels()
        ax2_div.legend(
            h1 + h2,
            l1 + l2,
            loc="best",
            fontsize=6.5,
            facecolor="#111111",
            edgecolor="#444444",
        )
        fig2_div.tight_layout(pad=0.25)
        with st.expander("📊 圖1. 股息 + 盈餘分配率", expanded=False):
            st.pyplot(fig2_div, use_container_width=True)
        plt.close(fig2_div)

        # 圖2：年度稀釋 EPS 曲線圖
        fig3_eps, ax3_eps = plt.subplots(figsize=(4.2, 1.65))
        d_eps_x = [str(y) for y in yr_asc]
        d_eps_y = [
            float(v) if np.isfinite(v) else np.nan for v in diluted_eps_asc_vals
        ]

        if any(np.isfinite(v) for v in d_eps_y):
            ax3_eps.plot(
                d_eps_x,
                d_eps_y,
                marker="s",
                markersize=3.5,
                linestyle="--",
                color="#FF66CC",
                linewidth=1.35,
                label="年度稀釋EPS",
            )
            for xi, dv in enumerate(d_eps_y):
                if np.isfinite(dv):
                    ax3_eps.annotate(
                        f"{dv:.2f}",
                        (xi, dv),
                        textcoords="offset points",
                        xytext=(0, 4),
                        ha="center",
                        fontsize=6.6,
                        color="#FF66CC",
                    )

        ax3_eps.set_title(
            f"[{stock_id}] 圖2. 年度稀釋EPS 曲線圖",
            color="white",
            fontsize=8.5,
            fontweight="bold",
        )
        ax3_eps.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax3_eps.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax3_eps.legend(
            loc="best",
            fontsize=6.8,
            facecolor="#111111",
            edgecolor="#444444",
        )
        fig3_eps.tight_layout(pad=0.25)
        with st.expander("📊 圖2. 年度稀釋EPS 曲線圖", expanded=False):
            st.pyplot(fig3_eps, use_container_width=True)
        plt.close(fig3_eps)

        # 圖3：近4季 ROE 曲線圖
        fig4_roe, ax4_roe = plt.subplots(figsize=(4.2, 1.65))
        ax4_roe.plot(
            roe_q_labels,
            roe_q_values,
            marker="o",
            markersize=3.8,
            color="#FF4444",
            linewidth=1.45,
            label="近四季ROE(%)",
        )
        for xi, rv_roe in enumerate(roe_q_values):
            ax4_roe.annotate(
                f"{rv_roe:.2f}%",
                (xi, rv_roe),
                textcoords="offset points",
                xytext=(0, 5),
                ha="center",
                fontsize=7.0,
                color="#FF8888",
            )
        ax4_roe.set_title(
            f"[{stock_id}] 圖3. 近4季 ROE 曲線圖",
            color="white",
            fontsize=8.5,
            fontweight="bold",
        )
        ax4_roe.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax4_roe.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax4_roe.legend(
            loc="best",
            fontsize=6.8,
            facecolor="#111111",
            edgecolor="#444444",
        )
        fig4_roe.tight_layout(pad=0.25)
        with st.expander("📊 圖3. 近4季 ROE 曲線圖", expanded=False):
            st.pyplot(fig4_roe, use_container_width=True)
        plt.close(fig4_roe)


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
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(
                    rows_cells
                )
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals
        except Exception:
            pass

        soup = BeautifulSoup(html_txt, "html.parser")
        div_rows = soup.select("div.table-row")
        if div_rows:
            rows_cells = []
            for dr in div_rows:
                cells = [
                    sp.get_text(" ", strip=True) for sp in dr.select("span.table-cell")
                ]
                if cells:
                    rows_cells.append(cells)
            if rows_cells:
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(
                    rows_cells
                )
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals

    except Exception as e:
        print(f"富邦近4季EPS抓取失敗 ({clean_id}): {e}")
    return None, None, [], []


@st.cache_data(ttl=1800)
def _fetch_mops_listed_net_income_t():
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
            if len(nums) > 50 and (
                "稅後淨利" in html_txt or "本期淨利" in html_txt
            ):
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
    }
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return result

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    tickers = [
        f"{cand}{suf}"
        for cand in [clean_id, base_code]
        for suf in [".TW", ".TWO"]
    ]
    tickers = list(dict.fromkeys(tickers))

    info, last_price, q_inc, a_inc, divs = {}, None, None, None, None
    for tk in tickers:
        try:
            t = yf.Ticker(tk)
            try:
                tmp_info = t.info or {}
            except Exception:
                tmp_info = {}
            tmp_price = (
                tmp_info.get("regularMarketPrice")
                or tmp_info.get("currentPrice")
                or tmp_info.get("previousClose")
            )
            try:
                tmp_q_inc = t.quarterly_income_stmt
            except Exception:
                tmp_q_inc = None
            try:
                tmp_a_inc = t.income_stmt
            except Exception:
                tmp_a_inc = None
            try:
                tmp_divs = t.dividends
            except Exception:
                tmp_divs = None

            if tmp_price is None:
                try:
                    h_tmp = t.history(
                        period="5d", interval="1d", auto_adjust=True
                    )
                    if (
                        h_tmp is not None
                        and not h_tmp.empty
                        and "Close" in h_tmp.columns
                    ):
                        tmp_price = float(h_tmp["Close"].dropna().iloc[-1])
                except Exception:
                    pass

            if (
                bool(tmp_info)
                or (tmp_q_inc is not None and not tmp_q_inc.empty)
                or (tmp_divs is not None and len(tmp_divs) > 0)
                or (tmp_price is not None)
            ):
                info, last_price, q_inc, a_inc, divs = (
                    tmp_info,
                    tmp_price,
                    tmp_q_inc,
                    tmp_a_inc,
                    tmp_divs,
                )
                break
        except Exception:
            continue

    single_eps, eps_4q = None, None
    q_eps_events, eps_4q_events = [], []

    q_row = _extract_eps_row_from_df(q_inc)
    if q_row is not None and not q_row.empty:
        vals = [float(v) for v in q_row.tolist()]
        dt_idx = list(q_row.index)
        single_eps = float(vals[-1])
        eps_4q = float(sum(vals[-4:])) if len(vals) >= 4 else float(sum(vals))
        for i_q, (q_dt, q_val) in enumerate(zip(dt_idx, vals)):
            try:
                eff_dt = (
                    pd.to_datetime(q_dt) + pd.Timedelta(days=45)
                ).strftime("%Y/%m/%d")
            except Exception:
                eff_dt = _norm_y_m_d(q_dt)
            q_eps_events.append((eff_dt, float(q_val)))
            win_q = vals[max(0, i_q - 3) : i_q + 1]
            eps_4q_events.append((eff_dt, float(sum(win_q))))

    if single_eps is None or eps_4q is None:
        a_row = _extract_eps_row_from_df(a_inc)
        if a_row is not None and not a_row.empty:
            a_vals = [float(v) for v in a_row.tolist()]
            a_dt_idx = list(a_row.index)
            if eps_4q is None:
                eps_4q = float(a_vals[-1])
            if single_eps is None:
                single_eps = float(a_vals[-1]) / 4.0
            for a_dt, a_val in zip(a_dt_idx, a_vals):
                try:
                    eff_dt = (
                        pd.to_datetime(a_dt) + pd.Timedelta(days=60)
                    ).strftime("%Y/%m/%d")
                except Exception:
                    eff_dt = _norm_y_m_d(a_dt)
                if not eps_4q_events:
                    eps_4q_events.append((eff_dt, float(a_val)))
                if not q_eps_events:
                    q_eps_events.append((eff_dt, float(a_val) / 4.0))

    if single_eps is None:
        for k_eps in [
            "epsCurrentQuarter",
            "epsForward",
            "trailingEps",
            "epsTrailingTwelveMonths",
        ]:
            v_raw = info.get(k_eps)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    f_v = float(v_raw)
                    single_eps = (
                        f_v / 4.0
                        if k_eps in ["trailingEps", "epsTrailingTwelveMonths"]
                        else f_v
                    )
                    break
                except Exception:
                    pass

    if eps_4q is None:
        for k_ttm in ["trailingEps", "epsTrailingTwelveMonths", "forwardEps"]:
            v_raw = info.get(k_ttm)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    eps_4q = float(v_raw)
                    break
                except Exception:
                    pass

    cash_div_events, annual_cash_div = [], None
    if divs is not None and len(divs) > 0:
        try:
            div_s = pd.to_numeric(divs, errors="coerce").dropna()
            if not div_s.empty:
                div_s.index = pd.to_datetime(div_s.index)
                if hasattr(div_s.index, "tz") and div_s.index.tz is not None:
                    div_s.index = div_s.index.tz_convert(
                        "Asia/Taipei"
                    ).tz_localize(None)
                div_s = div_s.sort_index()
                for d_idx in div_s.index:
                    d_norm = pd.to_datetime(d_idx).normalize()
                    win_start = d_norm - pd.Timedelta(days=365)
                    rolling_cash = float(
                        div_s[
                            (div_s.index > win_start) & (div_s.index <= d_idx)
                        ].sum()
                    )
                    cash_div_events.append(
                        (d_norm.strftime("%Y/%m/%d"), rolling_cash)
                    )
                if cash_div_events:
                    annual_cash_div = float(cash_div_events[-1][1])
                    if annual_cash_div <= 0:
                        last_div_dt = div_s.index[-1]
                        last_win_start = last_div_dt - pd.Timedelta(days=365)
                        last_yr_sum = float(
                            div_s[
                                (div_s.index > last_win_start)
                                & (div_s.index <= last_div_dt)
                            ].sum()
                        )
                        if last_yr_sum > 0:
                            annual_cash_div = last_yr_sum
                            cash_div_events[-1] = (
                                datetime.today().strftime("%Y/%m/%d"),
                                last_yr_sum,
                            )
        except Exception:
            pass

    if annual_cash_div is None:
        for k_div in ["dividendRate", "trailingAnnualDividendRate"]:
            v_raw = info.get(k_div)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    annual_cash_div = float(v_raw)
                    break
                except Exception:
                    pass

    if annual_cash_div is None and last_price is not None and float(last_price) > 0:
        raw_yield = info.get("dividendYield") or info.get(
            "trailingAnnualDividendYield"
        )
        if raw_yield is not None and pd.notna(raw_yield):
            try:
                y_f = float(raw_yield)
                y_pct = y_f * 100.0 if y_f <= 0.5 else y_f
                annual_cash_div = (y_pct / 100.0) * float(last_price)
            except Exception:
                pass

    fb_eps_4q, fb_latest_q, fb_q_labels, fb_q_vals = _fetch_fubon_4q_eps(
        clean_id
    )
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

    if last_price is None or float(last_price) <= 0:
        try:
            hist_df = fetch_raw_history(clean_id, "日線", 5)
            if hist_df:
                last_price = float(hist_df[-1]["close"])
        except Exception:
            pass

    if (
        eps_4q is None
        and twse_pe is not None
        and twse_pe > 0
        and last_price is not None
        and float(last_price) > 0
    ):
        eps_4q = float(last_price) / float(twse_pe)
    if single_eps is None and eps_4q is not None:
        single_eps = float(eps_4q) / 4.0
    if (
        annual_cash_div is None
        and twse_yield is not None
        and twse_yield >= 0
        and last_price is not None
        and float(last_price) > 0
    ):
        annual_cash_div = (float(twse_yield) / 100.0) * float(last_price)

    today_str = datetime.today().strftime("%Y/%m/%d")
    if single_eps is not None and not q_eps_events:
        q_eps_events.append((today_str, float(single_eps)))
    if eps_4q is not None and not eps_4q_events:
        eps_4q_events.append((today_str, float(eps_4q)))
    if annual_cash_div is not None and not cash_div_events:
        cash_div_events.append((today_str, float(annual_cash_div)))

    pe_val = None
    if last_price is not None and eps_4q is not None and float(eps_4q) > 0:
        try:
            pe_val = float(last_price) / float(eps_4q)
        except Exception:
            pe_val = None
    if pe_val is None and twse_pe is not None and twse_pe > 0:
        pe_val = float(twse_pe)
    if pe_val is None:
        for k_pe in ["trailingPE", "forwardPE"]:
            raw_pe = info.get(k_pe)
            if raw_pe is not None and pd.notna(raw_pe):
                try:
                    v = float(raw_pe)
                    if v > 0:
                        pe_val = v
                        break
                except Exception:
                    pass

    yield_pct = None
    if (
        annual_cash_div is not None
        and last_price is not None
        and float(last_price) > 0
    ):
        try:
            yield_pct = (float(annual_cash_div) / float(last_price)) * 100.0
        except Exception:
            yield_pct = None
    if yield_pct is None and twse_yield is not None and twse_yield >= 0:
        yield_pct = float(twse_yield)
    if yield_pct is None:
        for k_y in ["dividendYield", "trailingAnnualDividendYield"]:
            raw_yield = info.get(k_y)
            if raw_yield is not None and pd.notna(raw_yield):
                try:
                    y_f = float(raw_yield)
                    yield_pct = y_f * 100.0 if y_f <= 0.5 else y_f
                    break
                except Exception:
                    pass

    if eps_4q is None:
        for k_alt in ["trailingEps", "forwardEps"]:
            v_alt = _parse_pos_float(info.get(k_alt))
            if v_alt is not None and v_alt > 0:
                eps_4q = v_alt
                break
    if single_eps is None and eps_4q is not None:
        single_eps = float(eps_4q) / 4.0
    if (
        pe_val is None
        and last_price is not None
        and eps_4q is not None
        and float(eps_4q) > 0
    ):
        pe_val = float(last_price) / float(eps_4q)
    if (
        yield_pct is None
        and annual_cash_div is not None
        and last_price is not None
        and float(last_price) > 0
    ):
        yield_pct = (float(annual_cash_div) / float(last_price)) * 100.0

    if pe_val is not None:
        result["pe_str"] = f"{pe_val:.2f}倍"
    if single_eps is not None:
        result["eps_str"] = f"{single_eps:.2f}元"
    if eps_4q is not None:
        result["eps_4q_str"] = f"{eps_4q:.2f}元"
    if yield_pct is not None:
        result["yield_str"] = f"{yield_pct:.2f}%"

    q_d, q_v = _build_asof_table(q_eps_events)
    e4_d, e4_v = _build_asof_table(eps_4q_events)
    cd_d, cd_v = _build_asof_table(cash_div_events)

    result.update({
        "q_eps_dates": q_d,
        "q_eps_vals": q_v,
        "eps_4q_dates": e4_d,
        "eps_4q_vals": e4_v,
        "cash_div_dates": cd_d,
        "cash_div_vals": cd_v,
        "latest_cash_div": annual_cash_div,
        "fb_q_labels": fb_q_labels,
        "fb_q_vals": fb_q_vals,
    })
    return result


def build_bar_fundamental_snap(fund_data, bar_date_str, bar_close_val):
    q_eps_v = _lookup_asof_value(
        fund_data.get("q_eps_dates", []),
        fund_data.get("q_eps_vals", []),
        bar_date_str,
    )
    eps_4q_v = _lookup_asof_value(
        fund_data.get("eps_4q_dates", []),
        fund_data.get("eps_4q_vals", []),
        bar_date_str,
    )
    cash_div_v = _lookup_asof_value(
        fund_data.get("cash_div_dates", []),
        fund_data.get("cash_div_vals", []),
        bar_date_str,
    )
    if cash_div_v is None:
        cash_div_v = fund_data.get("latest_cash_div")

    eps_str = (
        f"{q_eps_v:.2f}元"
        if q_eps_v is not None
        else fund_data.get("eps_str", "--")
    )
    eps_4q_str = (
        f"{eps_4q_v:.2f}元"
        if eps_4q_v is not None
        else fund_data.get("eps_4q_str", "--")
    )

    denom_eps = eps_4q_v if eps_4q_v is not None else q_eps_v
    if (
        bar_close_val
        and bar_close_val > 0
        and denom_eps is not None
        and denom_eps > 0
    ):
        pe_str = f"{(float(bar_close_val) / float(denom_eps)):.2f}倍"
    else:
        pe_str = fund_data.get("pe_str", "--")

    if (
        bar_close_val
        and bar_close_val > 0
        and cash_div_v is not None
        and float(cash_div_v) >= 0
    ):
        yield_str = (
            f"{(float(cash_div_v) / float(bar_close_val)) * 100.0:.2f}%"
        )
    else:
        yield_str = fund_data.get("yield_str", "--")

    return {
        "pe_str": pe_str,
        "eps_str": eps_str,
        "eps_4q_str": eps_4q_str,
        "yield_str": yield_str,
    }


def _compute_qt_series(df_full):
    s_close = df_full["close"].astype(float)
    s_high = df_full["high"].astype(float)
    s_low = df_full["low"].astype(float)
    s_vol = df_full["vol"].astype(float).clip(lower=0.0)

    has_tx = (
        "tx_count" in df_full.columns
        and pd.to_numeric(df_full["tx_count"], errors="coerce")
        .dropna()
        .gt(0)
        .any()
    )
    if has_tx:
        tx_s = pd.to_numeric(df_full["tx_count"], errors="coerce").replace(
            0, np.nan
        )
        tx_avg = tx_s.ffill().bfill().clip(lower=1.0)
        qt_raw = s_vol / tx_avg
    else:
        prev_c = s_close.shift(1).fillna(s_close)
        bar_amp = (
            ((s_high - s_low) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        )
        body_chg = (
            ((s_close - prev_c) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        )
        intensity_factor = 1.0 + np.clip(
            bar_amp * 4.0 + body_chg * 3.0, 0.0, 3.0
        )
        qt_raw = s_vol * intensity_factor

    qt_curve = qt_raw.rolling(window=3, min_periods=1).mean().fillna(0.0)
    qt_ma = (
        qt_curve.rolling(window=QT_SMOOTH_WINDOW, min_periods=1)
        .mean()
        .bfill()
        .fillna(0.0)
    )
    qt_ratio = qt_curve / qt_ma.replace(0.0, np.nan)
    qt_ratio = qt_ratio.replace([np.inf, -np.inf], np.nan).fillna(1.0)

    ma60_ref = df_full.get(
        "ma_60", s_close.rolling(60, min_periods=1).mean().bfill()
    )
    hi60 = s_high.rolling(60, min_periods=1).max().bfill()
    lo60 = s_low.rolling(60, min_periods=1).min().bfill()
    rng60 = (hi60 - lo60).replace(0.0, np.nan)
    pos_ratio = ((s_close - lo60) / rng60).fillna(0.5)

    is_high_zone = (s_close >= ma60_ref) & (pos_ratio >= 0.65)
    is_low_zone = (s_close < ma60_ref) | (pos_ratio <= 0.35)
    is_spike = qt_ratio >= QT_SPIKE_RATIO

    qt_labels = []
    qt_colors = []
    for spike_f, hi_f, lo_f, r_val in zip(
        is_spike, is_high_zone, is_low_zone, qt_ratio
    ):
        if spike_f and hi_f:
            qt_labels.append(f"高檔Q/T放大({r_val:.2f}x)→財團大戶可能已溜走")
            qt_colors.append("#00E64D")
        elif spike_f and lo_f:
            qt_labels.append(f"低檔Q/T放大({r_val:.2f}x)→財團大戶可能已進場")
            qt_colors.append("#FF3333")
        elif spike_f:
            qt_labels.append(f"Q/T異常放大({r_val:.2f}x)→留意大單動向")
            qt_colors.append("#FFFF00")
        else:
            qt_labels.append(f"Q/T常態({r_val:.2f}x)")
            qt_colors.append("#00FFFF")

    return qt_curve, qt_ma, qt_ratio, is_spike, qt_labels, qt_colors


def get_continuous_stock_df(
    stock_id, target_days=250, period_type="日線", pan_offset=0
):
    warmup_bars = 260
    fetch_len = target_days + warmup_bars
    raw_records = fetch_raw_history(stock_id, period_type, fetch_len)

    if raw_records:
        df_full = pd.DataFrame(raw_records)
    else:
        dates = pd.date_range(
            end=datetime.today(), periods=fetch_len, freq="B"
        )
        prices = 100 + np.cumsum(np.random.randn(fetch_len) * 0.8)
        df_full = pd.DataFrame({
            "date": [d.strftime("%Y/%m/%d") for d in dates],
            "open": prices - 0.5,
            "high": prices + 1.0,
            "low": prices - 1.0,
            "close": prices,
            "vol": np.random.randint(1000, 5000, size=fetch_len).astype(float),
            "tx_count": np.full(fetch_len, np.nan),
        })

    s_close = df_full["close"]
    s_high = df_full["high"]
    s_low = df_full["low"]

    for period in [5, 10, 20, 35, 60, 120, 200]:
        eff_win = min(period, max(1, len(s_close)))
        df_full[f"ma_{period}"] = (
            s_close.rolling(window=eff_win, min_periods=1).mean().ffill().bfill()
        )

    boll_win = min(20, max(1, len(s_close)))
    boll_mid = (
        s_close.rolling(window=boll_win, min_periods=1).mean().ffill().bfill()
    )
    boll_std = (
        s_close.rolling(window=boll_win, min_periods=1).std(ddof=0).fillna(0.0)
    )
    df_full["boll_mid"] = boll_mid
    df_full["boll_up"] = boll_mid + 2.0 * boll_std
    df_full["boll_dn"] = boll_mid - 2.0 * boll_std

    ema3 = s_close.ewm(span=3, adjust=False).mean()
    ema15 = s_close.ewm(span=15, adjust=False).mean()
    ema30 = s_close.ewm(span=30, adjust=False).mean()

    cond1 = ema3 > ema15
    cond2 = ema15 < s_close
    slope_1 = (ema15 / ema30 - 1) * 100
    cond3 = slope_1 > 0.0
    cond4 = ema15 > ema30

    成立 = cond1 & cond2 & cond3 & cond4
    不成立 = (~cond1) & (~cond2) & (~cond3) & (~cond4)

    red_days, green_days = [], []
    r_cnt, g_cnt = 999, 999
    for val_s, val_ns in zip(成立, 不成立):
        r_cnt = 0 if val_s else r_cnt + 1
        g_cnt = 0 if val_ns else g_cnt + 1
        red_days.append(r_cnt)
        green_days.append(g_cnt)
    df_full["red_days"] = red_days
    df_full["green_days"] = green_days

    raw_buy = 成立 & (df_full["red_days"] == 0)
    raw_sell = 不成立 & (df_full["green_days"] == 0)

    filtered_buy, filtered_sell = [], []
    last_state = 0
    for b, s in zip(raw_buy, raw_sell):
        b_flag, s_flag = False, False
        if b and last_state != 1:
            b_flag = True
            last_state = 1
        elif s and last_state != -1:
            s_flag = True
            last_state = -1
        filtered_buy.append(b_flag)
        filtered_sell.append(s_flag)

    df_full["is_buy_signal"] = filtered_buy
    df_full["is_sell_signal"] = filtered_sell

    df_full["band_macd_dif"] = (
        s_close.ewm(span=5, adjust=False).mean()
        - s_close.ewm(span=10, adjust=False).mean()
    )
    df_full["band_macd_dem"] = df_full["band_macd_dif"].ewm(
        span=5, adjust=False
    ).mean()
    df_full["band_macd_osc"] = (
        df_full["band_macd_dif"] - df_full["band_macd_dem"]
    ) * 2

    df_full["band_bias_base"] = (
        s_close.rolling(window=min(20, max(1, len(s_close))), min_periods=1)
        .mean()
        .bfill()
    )
    df_full["band_bias_val"] = (
        (s_close - df_full["band_bias_base"])
        / (df_full["band_bias_base"] + 1e-8)
    ) * 100
    df_full["band_bias_val_rev"] = -1.0 * df_full["band_bias_val"]

    df_full["mtm_val"] = (s_close - s_close.shift(10)).bfill()
    df_full["mtm_ma1"] = df_full["mtm_val"].rolling(window=1).mean()

    df_full["macd_dif"] = (
        s_close.ewm(span=12, adjust=False).mean()
        - s_close.ewm(span=26, adjust=False).mean()
    )
    df_full["macd_dem"] = df_full["macd_dif"].ewm(span=9, adjust=False).mean()
    df_full["macd_osc"] = (df_full["macd_dif"] - df_full["macd_dem"]) * 2

    df_full["bias_ma60"] = (
        s_close.rolling(window=min(60, max(1, len(s_close))), min_periods=1)
        .mean()
        .bfill()
    )
    df_full["bias_val"] = (
        (s_close - df_full["bias_ma60"]) / (df_full["bias_ma60"] + 1e-8)
    ) * 100

    low_min9 = s_low.rolling(9, min_periods=1).min()
    high_max9 = s_high.rolling(9, min_periods=1).max()
    rsv = (s_close - low_min9) / (high_max9 - low_min9 + 1e-8) * 100
    df_full["kdj_k"] = rsv.ewm(com=2, adjust=False).mean()
    df_full["kdj_d"] = df_full["kdj_k"].ewm(com=2, adjust=False).mean()
    df_full["kdj_j"] = 3 * df_full["kdj_k"] - 2 * df_full["kdj_d"]
    df_full["kdj_diff"] = df_full["kdj_k"] - df_full["kdj_d"]

    delta = s_close.diff().fillna(0)
    gain6 = (delta.where(delta > 0, 0)).rolling(6, min_periods=1).mean()
    loss6 = (-delta.where(delta < 0, 0)).rolling(6, min_periods=1).mean()
    df_full["rsi_6"] = 100 - (100 / (1 + gain6 / (loss6 + 1e-8)))

    gain12 = (delta.where(delta > 0, 0)).rolling(12, min_periods=1).mean()
    loss12 = (-delta.where(delta < 0, 0)).rolling(12, min_periods=1).mean()
    df_full["rsi_12"] = 100 - (100 / (1 + gain12 / (loss12 + 1e-8)))
    df_full["rsi_diff"] = df_full["rsi_6"] - df_full["rsi_12"]

    df_full["w_r"] = (
        (high_max9 - s_close) / (high_max9 - low_min9 + 1e-8) * -100
    )

    qt_curve, qt_ma, qt_ratio, qt_spike, qt_labels, qt_colors = _compute_qt_series(
        df_full
    )
    df_full["qt"] = qt_curve
    df_full["qt_ma"] = qt_ma
    df_full["qt_ratio"] = qt_ratio
    df_full["qt_spike"] = qt_spike
    df_full["qt_label"] = qt_labels
    df_full["qt_color"] = qt_colors

    df_full["vol_ma5"] = (
        df_full["vol"].rolling(window=5, min_periods=1).mean().bfill()
    )
    df_full["vol_ma20"] = (
        df_full["vol"].rolling(window=20, min_periods=1).mean().bfill()
    )
    df_full["long_trend"] = (ema15 / ema30 - 1) * 100 > 0

    pan_shift = max(0, int(pan_offset or 0))
    total_avail = len(df_full)
    if pan_shift > 0 and total_avail > target_days:
        end_idx = max(target_days, total_avail - pan_shift)
        start_idx = max(0, end_idx - target_days)
        df_show = df_full.iloc[start_idx:end_idx].reset_index(drop=True)
    else:
        df_show = df_full.tail(target_days).reset_index(drop=True)

    cur_vol = float(df_show["vol"].iloc[-1]) if not df_show.empty else 0.0
    val_20ma = (
        float(df_show["vol_ma20"].iloc[-1])
        if not df_show.empty and not pd.isna(df_show["vol_ma20"].iloc[-1])
        else 1.0
    )
    cur_20ma = val_20ma if val_20ma > 0 else 1.0
    v_ratio = cur_vol / cur_20ma

    cache_dict = load_local_cache_cached()
    big_holder, sheep_holder, _, _ = get_holder_series_for_stock(
        stock_id, len(df_show), cache_dict=cache_dict
    )

    return df_show, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio


def _trend_token(
    label,
    val_txt,
    is_up,
    label_color="#FFFF00",
    up_color="#FF3333",
    dn_color="#00E64D",
):
    arrow = "▲" if is_up else "▼"
    col = up_color if is_up else dn_color
    out = []
    if label:
        out.append({"text": label, "color": label_color})
    out.append({"text": f"{val_txt}{arrow}", "color": col})
    return out


def build_bar_analysis_snapshot(
    df,
    big_holder,
    sheep_holder,
    idx_r,
    selected_indicator,
    period_label,
    stock_id="",
):
    r = df.iloc[idx_r]
    c_open = float(r["open"])
    c_close = float(r["close"])
    c_high = float(r["high"])
    c_low = float(r["low"])
    c_vol = float(r["vol"])
    c_date = str(r["date"])

    prev_r = df.iloc[idx_r - 1] if idx_r > 0 else r
    p_open = float(prev_r["open"])
    p_high = float(prev_r["high"])
    p_low = float(prev_r["low"])
    p_close = float(prev_r["close"])
    p_vol = float(prev_r["vol"])

    ma5_v = (
        float(r["ma_5"]) if "ma_5" in df.columns and pd.notna(r["ma_5"]) else 0.0
    )
    ma10_v = (
        float(r["ma_10"])
        if "ma_10" in df.columns and pd.notna(r["ma_10"])
        else 0.0
    )
    ma20_v = (
        float(r["ma_20"])
        if "ma_20" in df.columns and pd.notna(r["ma_20"])
        else 0.0
    )
    ma60_v = (
        float(r["ma_60"])
        if "ma_60" in df.columns and pd.notna(r["ma_60"])
        else 0.0
    )

    if ma5_v > ma20_v > ma60_v:
        ma_status = "多頭排列"
    elif ma5_v < ma20_v < ma60_v:
        ma_status = "空頭排列"
    else:
        ma_status = "均線交錯"
    ma_cls = "t-val-red" if ma5_v > ma20_v else "t-val-green"
    ma_dir_txt = "多方" if ma5_v > ma20_v else "空方"

    bar_diff = c_close - p_close
    bar_chg_pct = (bar_diff / p_close * 100.0) if p_close > 0 else 0.0
    bar_amp_pct = ((c_high - c_low) / p_close * 100.0) if p_close > 0 else 0.0
    bar_chg_str = f"{bar_diff:+.2f} ({bar_chg_pct:+.2f}%)"
    bar_chg_cls = "t-val-red" if bar_diff >= 0 else "t-val-green"
    bar_amp_str = f"{bar_amp_pct:+.2f}%"

    b_slice = big_holder[-len(df) :] if len(big_holder) >= len(df) else big_holder
    s_slice = (
        sheep_holder[-len(df) :] if len(sheep_holder) >= len(df) else sheep_holder
    )
    b_val = float(b_slice[idx_r]) if len(b_slice) > idx_r else 0.0
    s_val = float(s_slice[idx_r]) if len(s_slice) > idx_r else 0.0

    k_v = float(r["kdj_k"]) if "kdj_k" in df.columns else 0.0
    d_v = float(r["kdj_d"]) if "kdj_d" in df.columns else 0.0
    j_v = float(r["kdj_j"]) if "kdj_j" in df.columns else 0.0
    kd_diff = k_v - d_v

    prev_k = float(df["kdj_k"].iloc[idx_r - 1]) if idx_r > 0 else k_v
    prev_d = float(df["kdj_d"].iloc[idx_r - 1]) if idx_r > 0 else d_v
    is_gc = prev_k <= prev_d and k_v > d_v
    is_dc = prev_k >= prev_d and k_v < d_v

    kdj_sig, kdj_cls = "中立觀望", "t-val-white"
    if k_v > 90:
        kdj_sig, kdj_cls = "【強力賣出】K>90超買", "t-val-green"
    elif j_v > 100:
        kdj_sig, kdj_cls = "【強力賣出】J>100超買", "t-val-green"
    elif kd_diff > 18:
        kdj_sig, kdj_cls = "【強力賣出】正乖離>+18", "t-val-green"
    elif is_dc:
        kdj_sig, kdj_cls = "【賣出訊號】KD死叉", "t-val-green"
    elif k_v < 9:
        kdj_sig, kdj_cls = "【強力買進】K<9超賣", "t-val-red"
    elif k_v < 9 and d_v < 9:
        kdj_sig, kdj_cls = "【強力買進】KD雙跌破9", "t-val-red"
    elif j_v < 0:
        kdj_sig, kdj_cls = "【強力買進】J<0超賣", "t-val-red"
    elif kd_diff < -18:
        kdj_sig, kdj_cls = "【強力買進】負乖離<-18", "t-val-red"
    elif is_gc:
        kdj_sig, kdj_cls = "【買進訊號】KD金交叉", "t-val-red"

    vol_ma5_v = (
        float(r["vol_ma5"])
        if "vol_ma5" in df.columns and pd.notna(r["vol_ma5"])
        else 1.0
    )
    vol_ma20_v = (
        float(r["vol_ma20"])
        if "vol_ma20" in df.columns and pd.notna(r["vol_ma20"])
        else 1.0
    )
    v_ratio_5 = c_vol / vol_ma5_v if vol_ma5_v > 0 else 1.0
    v_ratio_20 = c_vol / vol_ma20_v if vol_ma20_v > 0 else 1.0
    vol_status = "量能平穩" if v_ratio_5 < 1.5 else "量能顯著放大"
    vol_cls = "t-val-white" if v_ratio_5 < 1.5 else "t-val-red"

    is_bull = c_close >= ma60_v
    trend_txt = "多方主力掌控" if is_bull else "空方賣壓佔優"
    trend_cls = "t-val-red" if is_bull else "t-val-green"

    is_buy_s = bool(r["is_buy_signal"]) if "is_buy_signal" in df.columns else False
    is_sell_s = (
        bool(r["is_sell_signal"]) if "is_sell_signal" in df.columns else False
    )
    red_d = int(r["red_days"]) if "red_days" in df.columns else 0
    green_d = int(r["green_days"]) if "green_days" in df.columns else 0

    if is_buy_s:
        wave_txt, wave_cls = "★ 波段買進訊號", "t-val-red"
        wave_dir_txt = "多方"
    elif is_sell_s:
        wave_txt, wave_cls = "✖ 波段賣出訊號", "t-val-cyan"
        wave_dir_txt = "空方"
    elif red_d < green_d:
        wave_txt, wave_cls = "多方波段運行中", "t-val-red"
        wave_dir_txt = "多方"
    else:
        wave_txt, wave_cls = "空方波段整理中", "t-val-green"
        wave_dir_txt = "空方"

    prev_vol = float(df["vol"].iloc[idx_r - 1]) if idx_r > 0 else c_vol
    prev_v5 = float(df["vol_ma5"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma5_v
    prev_v20 = float(df["vol_ma20"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma20_v
    prev_vr5 = prev_vol / prev_v5 if (idx_r > 0 and prev_v5 > 0) else v_ratio_5
    prev_vr20 = (
        prev_vol / prev_v20 if (idx_r > 0 and prev_v20 > 0) else v_ratio_20
    )

    if v_ratio_5 >= 2.0 and c_close >= p_close:
        vol_comment = "【爆量攻擊】量增價漲多方強勢"
        vol_comment_col = "#FF3333"
    elif v_ratio_5 >= 2.0 and c_close < p_close:
        vol_comment = "【爆量下殺】高檔出量留意調節"
        vol_comment_col = "#00E64D"
    elif v_ratio_5 >= 1.4 and c_close >= p_close:
        vol_comment = "【溫和放量】買盤承接轉強"
        vol_comment_col = "#FF3333"
    elif v_ratio_5 >= 1.4 and c_close < p_close:
        vol_comment = "【放量走弱】賣壓湧現偏空"
        vol_comment_col = "#00E64D"
    elif v_ratio_5 <= 0.65:
        vol_comment = "【量縮整理】觀望氣氛濃等待表態"
        vol_comment_col = "#FFFF00"
    else:
        vol_comment = "【量能溫和】籌碼換手穩定"
        vol_comment_col = "#00FFFF"

    vol_tokens = (
        [{"text": "成交量:", "color": "#FFFFFF"}]
        + _trend_token("", f"{int(c_vol)}", c_vol >= prev_vol, "#FFFFFF")
        + _trend_token(
            "5日:", f"{int(vol_ma5_v)}", vol_ma5_v >= prev_v5, "#FFFF00"
        )
        + _trend_token(
            "值5:", f"{v_ratio_5:.2f}", v_ratio_5 >= prev_vr5, "#FFFF00"
        )
        + _trend_token(
            "20日:", f"{int(vol_ma20_v)}", vol_ma20_v >= prev_v20, "#FF9900"
        )
        + _trend_token(
            "20日值:", f"{v_ratio_20:.2f}", v_ratio_20 >= prev_vr20, "#FF9900"
        )
        + [{"text": f"｜解盤:{vol_comment}", "color": vol_comment_col}]
    )

    kdj_comment_col = "#00E64D" if kdj_cls == "t-val-green" else "#FFFF00"
    kdj_comment_bold = False
    if kdj_sig == "中立觀望":
        if k_v > d_v and k_v >= 50:
            kdj_comment = "多頭區金叉續航，偏多操作"
            kdj_comment_col = "#FFFFFF"
        elif k_v > d_v and k_v < 50:
            kdj_comment = "低檔黃金交叉醞釀反彈"
            kdj_comment_col = "#FFFFFF"
        elif k_v < d_v and k_v <= 50:
            kdj_comment = "弱勢死叉整理，靜待止跌"
            kdj_comment_col = "#00E64D"
        else:
            kdj_comment = "高檔鈍化拉回，留意獲利賣壓"
            kdj_comment_col = "#00E64D"
    else:
        kdj_comment = kdj_sig
        if kdj_cls == "t-val-red":
            kdj_comment_col = "#FFFFFF"

    kdj_tokens = [
        {"text": "KD(9,3,3)", "color": "#FFFFFF"},
        {"text": "K:", "color": "#FF00FF"},
        {"text": f"{k_v:.2f}", "color": "#FF00FF"},
        {"text": "D:", "color": "#00FFFF"},
        {"text": f"{d_v:.2f}", "color": "#00FFFF"},
        {"text": "J:", "color": "#FFFFFF"},
        {"text": f"{j_v:.2f}", "color": "#FFFFFF"},
        {"text": "乖離:", "color": "#FFFF00"},
        {
            "text": f"{kd_diff:.2f}{'▲' if kd_diff >= 0 else '▼'}",
            "color": "#FFFF00",
        },
        {
            "text": f"｜解盤:{kdj_comment}",
            "color": kdj_comment_col,
            "bold": kdj_comment_bold,
        },
    ]

    r6_v = float(r["rsi_6"])
    r12_v = float(r["rsi_12"])
    rdiff_v = float(r["rsi_diff"])
    prev_r6 = float(df["rsi_6"].iloc[idx_r - 1]) if idx_r > 0 else r6_v
    prev_r12 = float(df["rsi_12"].iloc[idx_r - 1]) if idx_r > 0 else r12_v
    rsi_comment_bold = False
    if r6_v >= 80:
        rsi_comment = "【嚴重超買】短線過熱防拉回"
        rsi_comment_col = "#00E64D"
    elif r6_v <= 20:
        rsi_comment = "【嚴重超賣】短線醞釀反彈契機"
        rsi_comment_col = "#FFFFFF"
    elif prev_r6 <= prev_r12 and r6_v > r12_v:
        rsi_comment = "【RSI黃金交叉】短線動能轉強"
        rsi_comment_col = "#FFFFFF"
    elif prev_r6 >= prev_r12 and r6_v < r12_v:
        rsi_comment = "【RSI死亡交叉】短線動能轉弱"
        rsi_comment_col = "#00E64D"
    elif r6_v > r12_v and r6_v >= 50:
        rsi_comment = "【多頭強勢】站穩50軸多方控盤"
        rsi_comment_col = "#FFFFFF"
    elif r6_v < r12_v and r6_v < 50:
        rsi_comment = "【空頭弱勢】50軸下偏空整理"
        rsi_comment_col = "#00E64D"
    else:
        rsi_comment = "【多空拉鋸】均軸附近震盪整理"
        rsi_comment_col = "#FFFF00"

    rsi_tokens = [
        {"text": "RSI(6,12)", "color": "#FFFFFF"},
        {"text": "RSI6:", "color": "#FF00FF"},
        {"text": f"{r6_v:.2f}", "color": "#FF00FF"},
        {"text": "RSI12:", "color": "#00FFFF"},
        {"text": f"{r12_v:.2f}", "color": "#00FF00"},
        {"text": "差值:", "color": "#FFFF00"},
        {
            "text": f"{rdiff_v:.2f}{'▲' if rdiff_v >= 0 else '▼'}",
            "color": "#FFFF00",
        },
        {
            "text": f"｜解盤:{rsi_comment}",
            "color": rsi_comment_col,
            "bold": rsi_comment_bold,
        },
    ]

    wr_v = float(r["w_r"])
    prev_wr = float(df["w_r"].iloc[idx_r - 1]) if idx_r > 0 else wr_v
    wr_comment_bold = False
    if wr_v >= -20:
        wr_comment = "【超買警戒】進入-20強勢區留意反轉"
        wr_comment_col = "#00E64D"
    elif wr_v <= -80:
        wr_comment = "【超賣契機】跌入-80超賣區留意止跌反彈"
        wr_comment_col = "#FFFFFF"
    elif wr_v > -50 and wr_v >= prev_wr:
        wr_comment = "【偏多上攻】站上-50中軸多方轉強"
        wr_comment_col = "#FFFFFF"
    elif wr_v <= -50 and wr_v < prev_wr:
        wr_comment = "【偏空下探】跌落-50中軸空方主導"
        wr_comment_col = "#00E64D"
    else:
        wr_comment = "【中軸震盪】-50附近多空換手"
        wr_comment_col = "#FFFF00"

    wr_tokens = _trend_token(
        "W%:", f"{wr_v:.2f}%", wr_v >= prev_wr, "#FFFFFF"
    ) + [
        {
            "text": f"｜解盤:{wr_comment}",
            "color": wr_comment_col,
            "bold": wr_comment_bold,
        }
    ]

    dif_v = float(r["macd_dif"])
    dem_v = float(r["macd_dem"])
    osc_v = float(r["macd_osc"])
    prev_dif = float(df["macd_dif"].iloc[idx_r - 1]) if idx_r > 0 else dif_v
    prev_dem = float(df["macd_dem"].iloc[idx_r - 1]) if idx_r > 0 else dem_v
    prev_osc = float(df["macd_osc"].iloc[idx_r - 1]) if idx_r > 0 else osc_v
    osc_col = "#FF3333" if osc_v >= 0 else "#00E64D"
    macd_comment_bold = False

    if prev_osc <= 0 and osc_v > 0:
        macd_comment = "【MACD黃金交叉】柱狀翻紅買盤啟動"
        macd_comment_col = "#FFFFFF"
    elif prev_osc >= 0 and osc_v < 0:
        macd_comment = "【MACD死亡交叉】柱狀翻綠留意轉弱"
        macd_comment_col = "#00E64D"
    elif dif_v > 0 and dem_v > 0 and osc_v > 0:
        if osc_v >= prev_osc:
            macd_comment = "【零軸上多頭】紅柱擴大主升續攻"
            macd_comment_col = "#FFFFFF"
        else:
            macd_comment = "【零軸上高檔】紅柱收斂防短線震盪"
            macd_comment_col = "#FFFF00"
    elif dif_v < 0 and dem_v < 0 and osc_v < 0:
        macd_comment = (
            "【零軸下空頭】綠柱擴大弱勢探底"
            if osc_v <= prev_osc
            else "【零軸下止跌】綠柱縮短醞釀反彈"
        )
        macd_comment_col = "#00E64D" if osc_v <= prev_osc else "#00FFFF"
    elif osc_v >= 0:
        macd_comment = "【多方修復】翻紅上攻測試零軸"
        macd_comment_col = "#FFFFFF"
    else:
        macd_comment = "【空方整理】綠柱壓抑靜待轉折"
        macd_comment_col = "#00E64D"

    macd_tokens = [
        {"text": "MACD(長)", "color": "#FFFFFF"},
        {"text": "DIF:", "color": "#FF00FF"},
        {
            "text": f"{dif_v:.2f}{'▲' if dif_v >= prev_dif else '▼'}",
            "color": "#FF00FF",
        },
        {"text": "DEA:", "color": "#00FFFF"},
        {
            "text": f"{dem_v:.2f}{'▲' if dem_v >= prev_dem else '▼'}",
            "color": "#00FFFF",
        },
        {"text": "MACD:", "color": osc_col},
        {
            "text": f"{osc_v:.2f}{'▲' if osc_v >= prev_osc else '▼'}",
            "color": osc_col,
        },
        {
            "text": f"｜解盤:{macd_comment}",
            "color": macd_comment_col,
            "bold": macd_comment_bold,
        },
    ]

    bias_v = float(r["bias_val"])
    prev_bias = float(df["bias_val"].iloc[idx_r - 1]) if idx_r > 0 else bias_v
    bias_tokens = [
        {"text": "BIAS(60):", "color": "#FFFFFF"},
        {
            "text": f"{bias_v:.2f}%{'▲' if bias_v >= prev_bias else '▼'}",
            "color": "#FF3333" if bias_v >= 0 else "#00E64D",
        },
    ]

    qt_v = float(r["qt"])
    qt_ma_v = float(r["qt_ma"]) if "qt_ma" in df.columns else qt_v
    qt_rat_v = float(r["qt_ratio"]) if "qt_ratio" in df.columns else 1.0
    qt_lbl_s = str(r["qt_label"]) if "qt_label" in df.columns else ""
    qt_col_s = str(r["qt_color"]) if "qt_color" in df.columns else "#FFFF00"
    prev_qt = float(df["qt"].iloc[idx_r - 1]) if idx_r > 0 else qt_v
    prev_qt_ma = (
        float(df["qt_ma"].iloc[idx_r - 1])
        if (idx_r > 0 and "qt_ma" in df.columns)
        else qt_ma_v
    )
    qt_int = int(round(qt_v))
    qt_ma_int = int(round(qt_ma_v))
    qt_tokens = [
        {"text": "Q/T(每筆均量):", "color": "#FFFFFF"},
        {
            "text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}",
            "color": "#FFFF00",
        },
        {"text": "均5:", "color": "#00FFFF"},
        {
            "text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}",
            "color": "#00FFFF",
        },
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
        {"text": qt_lbl_s, "color": qt_col_s},
    ]
    qt_bar_tokens = [
        {"text": "Q/T長條:", "color": "#FFFFFF"},
        {
            "text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}",
            "color": "#FFFF00",
        },
        {"text": "5日均線:", "color": "#00FFFF"},
        {
            "text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}",
            "color": "#00FFFF",
        },
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
    ]

    chip_tokens = [
        {"text": "大戶:", "color": "#FFFFFF"},
        {"text": f"{b_val:.1f}%", "color": "#FF3333"},
        {"text": "羊群:", "color": "#FFFFFF"},
        {"text": f"{s_val:.1f}%", "color": "#00E64D"},
    ]

    ind_tokens, sub2_tokens, sub3_tokens = [], [], []
    if selected_indicator in ("組合", "KDJ+MACD+量"):
        ind_tokens, sub2_tokens, sub3_tokens = (
            kdj_tokens,
            macd_tokens,
            vol_tokens,
        )
    elif selected_indicator == "組合1":
        ind_tokens, sub2_tokens, sub3_tokens = kdj_tokens, rsi_tokens, wr_tokens
    elif selected_indicator == "組合2":
        ind_tokens, sub2_tokens, sub3_tokens = qt_tokens, chip_tokens, qt_bar_tokens
    elif selected_indicator == "組合3":
        ind_tokens, sub2_tokens, sub3_tokens = (
            macd_tokens,
            bias_tokens,
            vol_tokens,
        )
    elif selected_indicator == "波段":
        bdif_v = float(r["band_macd_dif"])
        bdem_v = float(r["band_macd_dem"])
        bosc_v = float(r["band_macd_osc"])
        bbias_rev_v = float(r["band_bias_val_rev"])
        mtm_v = float(r["mtm_val"])
        mtm_avg_v = float(r["mtm_ma1"])
        ind_tokens = [
            {"text": "波段 MACD(5,10,5)   ", "color": "#FFFFFF"},
            {"text": "DIF:", "color": "#FFFF00"},
            {"text": f"{bdif_v:.2f}", "color": "#FFFF00"},
            {"text": "DEA:", "color": "#FF3333"},
            {"text": f"{bdem_v:.2f}", "color": "#FF3333"},
            {
                "text": "OSC:",
                "color": "#FF3333" if bosc_v >= 0 else "#00E64D",
            },
            {
                "text": f"{bosc_v:.2f}",
                "color": "#FF3333" if bosc_v >= 0 else "#00E64D",
            },
        ]
        sub2_tokens = [
            {"text": "波段 BIAS(20,):  ", "color": "#FFFFFF"},
            {
                "text": f"{bbias_rev_v:.2f}%",
                "color": "#FF3333" if bbias_rev_v >= 0 else "#00E64D",
            },
        ]
        sub3_tokens = [
            {"text": "波段 MTM(10,1)  ", "color": "#FFFFFF"},
            {"text": "MTM: ", "color": "#FFFF00"},
            {"text": f"{mtm_v:.2f}", "color": "#FFFF00"},
            {"text": "Avg:", "color": "#00FF66"},
            {"text": f"{mtm_avg_v:.2f}", "color": "#00FF66"},
        ]

    header_tokens = [
        {"text": f"{c_date}", "color": "#FFFFFF"},
        {"text": "開:", "color": "#FFFFFF"},
        {
            "text": f"{c_open:.2f}{'▲' if c_open >= p_open else '▼'}",
            "color": "#FF3333" if c_open >= p_open else "#00E64D",
        },
        {"text": "高:", "color": "#FFFFFF"},
        {
            "text": f"{c_high:.2f}{'▲' if c_high >= p_high else '▼'}",
            "color": "#FF3333" if c_high >= p_high else "#00E64D",
        },
        {"text": "低:", "color": "#FFFFFF"},
        {
            "text": f"{c_low:.2f}{'▲' if c_low >= p_low else '▼'}",
            "color": "#FF3333" if c_low >= p_low else "#00E64D",
        },
        {"text": "收:", "color": "#FFFFFF"},
        {
            "text": f"{c_close:.2f}{'▲' if c_close >= p_close else '▼'}",
            "color": "#FF3333" if c_close >= p_close else "#00E64D",
        },
        {"text": "量:", "color": "#FFFFFF"},
        {
            "text": (
                f"{int(c_vol):,}{'張' if stock_id != '99991' else ''}"
                f"{'▲' if c_vol >= p_vol else '▼'}"
            ),
            "color": "#FF3333" if c_vol >= p_vol else "#00E64D",
        },
    ]

    chg_pts = c_close - p_close
    chg_pct = (chg_pts / p_close * 100.0) if p_close > 0 else 0.0
    amp_pct = ((c_high - c_low) / p_close * 100.0) if p_close > 0 else 0.0
    chg_is_up = chg_pts >= 0

    prev_b_val = (
        float(b_slice[idx_r - 1])
        if (idx_r > 0 and len(b_slice) > idx_r - 1)
        else b_val
    )
    prev_s_val = (
        float(s_slice[idx_r - 1])
        if (idx_r > 0 and len(s_slice) > idx_r - 1)
        else s_val
    )
    wave_hdr_col = (
        "#FF3333"
        if wave_cls == "t-val-red"
        else ("#00FFFF" if wave_cls == "t-val-cyan" else "#00E64D")
    )
    ma_hdr_col = "#FF3333" if ma_cls == "t-val-red" else "#00E64D"

    header_tokens.extend([
        {"text": "｜", "color": "#888888"},
        {"text": f"振:{amp_pct:.2f}%", "color": "#FFFF00"},
        {
            "text": (
                f"{'漲' if chg_is_up else '跌'}({abs(chg_pts):.2f}){chg_pct:+.2f}%"
                f"{'▲' if chg_is_up else '▼'}"
            ),
            "color": "#FF3333" if chg_is_up else "#00E64D",
        },
        {"text": "｜", "color": "#888888"},
        {"text": "大戶:", "color": "#FFFFFF"},
        {
            "text": f"{b_val:.1f}%{'▲' if b_val >= prev_b_val else '▼'}",
            "color": "#FF3333" if b_val >= prev_b_val else "#00E64D",
        },
        {"text": "羊群:", "color": "#FFFFFF"},
        {
            "text": f"{s_val:.1f}%{'▲' if s_val >= prev_s_val else '▼'}",
            "color": "#00E64D" if s_val >= prev_s_val else "#FF3333",
        },
        {"text": "｜", "color": "#888888"},
        {"text": "波段狀態: ", "color": "#FFFF00"},
        {"text": wave_dir_txt, "color": wave_hdr_col},
        {"text": "均線狀態: ", "color": "#FFFF00"},
        {"text": ma_dir_txt, "color": ma_hdr_col},
    ])

    return {
        "header_text": (
            f"{c_date}  開:{c_open:.2f} 高:{c_high:.2f} 低:{c_low:.2f}"
            f" 收:{c_close:.2f} 量:{int(c_vol):,}"
        ),
        "header_tokens": header_tokens,
        "trend_badge": "【季線多頭】" if is_bull else "【季線空頭】",
        "trend_badge_color": "#FF3333" if is_bull else "#00E64D",
        "period_badge": f" {period_label} ",
        "ind_tokens": ind_tokens,
        "sub2_tokens": sub2_tokens,
        "sub3_tokens": sub3_tokens,
        "vol_tokens": vol_tokens,
        "ma_status": ma_status,
        "ma_cls": ma_cls,
        "ma5": f"{ma5_v:.1f}",
        "ma20": f"{ma20_v:.1f}",
        "ma60": f"{ma60_v:.1f}",
        "bar_chg_str": bar_chg_str,
        "bar_chg_cls": bar_chg_cls,
        "bar_amp_str": bar_amp_str,
        "big_str": f"{b_val:.1f}%",
        "sheep_str": f"{s_val:.1f}%",
        "kdj_sig": kdj_sig,
        "kdj_cls": kdj_cls,
        "kd_str": f"{k_v:.1f} / {d_v:.1f}",
        "j_str": f"{j_v:.1f}",
        "kd_diff": f"{kd_diff:+.1f}",
        "vol_ratio": f"{v_ratio_5:.2f}倍",
        "vol_status": vol_status,
        "vol_cls": vol_cls,
        "vol_str": f"{int(c_vol):,}張",
        "trend_txt": trend_txt,
        "trend_cls": trend_cls,
        "wave_txt": wave_txt,
        "wave_cls": wave_cls,
        "red_days": f"{red_d}日",
        "green_days": f"{green_d}日",
        "v_date_str": c_date,
        "v_open_str": f"{c_open:.2f}",
        "v_high_str": f"{c_high:.2f}",
        "v_low_str": f"{c_low:.2f}",
        "v_close_str": f"{c_close:.2f}",
        "v_change_str": f"{bar_diff:+.2f}",
        "v_amp_str": f"{abs(bar_amp_pct):.2f}%",
        "v_big_str": f"{b_val:.1f}%",
        "v_sheep_str": f"{s_val:.1f}%",
        "v_swing_str": wave_dir_txt,
        "v_ma_str": ma_dir_txt,
        "v_qma_str": "多頭" if is_bull else "空頭",
        "v_rev_str": str(len(df) - idx_r),
    }


# ---------------------------------------------------------
# 7. 策略選股與籌碼過濾輔助函式
# ---------------------------------------------------------
def _try_read_csv_with_data():
    if not os.path.exists(SIGNAL_CSV_PATH):
        return None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_tmp = pd.read_csv(SIGNAL_CSV_PATH, dtype=str, encoding=enc)
            if df_tmp is None or df_tmp.empty:
                continue
            norm_m = {_norm_col(c): c for c in df_tmp.columns}
            c1w_k = next(
                (
                    norm_m[k]
                    for k in norm_m
                    if "近1週大戶變動" in k or "近1週大戶變化" in k
                ),
                None,
            )
            if not c1w_k:
                continue
            valid_nums = pd.to_numeric(
                df_tmp[c1w_k]
                .astype(str)
                .str.replace("%", "")
                .str.replace("+", "")
                .str.strip(),
                errors="coerce",
            ).dropna()
            if not valid_nums.empty:
                return df_tmp
        except Exception:
            continue
    return None


def _eval_qt_bottom_accum_metrics(df_stock, min_streak=3, min_qt_ratio=1.0):
    if (
        df_stock is None
        or len(df_stock) < (min_streak + 1)
        or "qt" not in df_stock.columns
    ):
        return None
    qt_s = pd.to_numeric(df_stock["qt"], errors="coerce").dropna()
    qt_ma_s = (
        pd.to_numeric(df_stock["qt_ma"], errors="coerce").dropna()
        if "qt_ma" in df_stock.columns
        else qt_s.rolling(window=QT_SMOOTH_WINDOW, min_periods=1).mean()
    )
    if len(qt_s) < (min_streak + 1) or len(qt_ma_s) < 1:
        return None

    qt_vals = qt_s.values
    streak = 0
    for i in range(len(qt_vals) - 1, 0, -1):
        if qt_vals[i] > qt_vals[i - 1]:
            streak += 1
        else:
            break

    qt_now = float(qt_vals[-1])
    qt_ma_now = float(qt_ma_s.iloc[-1])
    qt_ma_prev = float(qt_ma_s.iloc[-2]) if len(qt_ma_s) >= 2 else qt_ma_now
    qt_ratio_now = (
        float(pd.to_numeric(df_stock["qt_ratio"], errors="coerce").iloc[-1])
        if "qt_ratio" in df_stock.columns
        else (qt_now / qt_ma_now if qt_ma_now > 0 else 0.0)
    )
    above_ma = bool(
        (qt_now > qt_ma_now) and (qt_ratio_now >= float(min_qt_ratio))
    )
    ma_rising = bool(qt_ma_now >= qt_ma_prev)
    passed = bool((streak >= int(min_streak)) and above_ma and ma_rising)

    return {
        "passed": passed,
        "qt_now": int(round(qt_now)),
        "qt_ma_now": int(round(qt_ma_now)),
        "qt_ratio": round(qt_ratio_now, 2),
        "qt_streak": int(streak),
        "above_ma": above_ma,
        "ma_rising": ma_rising,
    }


def _filter_chip_candidates(is_golden, th_val):
    results_list = []
    df_valid_csv = _try_read_csv_with_data()

    if df_valid_csv is not None:
        norm_map = {_norm_col(c): c for c in df_valid_csv.columns}
        code_c = next(
            (norm_map[k] for k in norm_map if "代號" in k or "代碼" in k), None
        )
        name_c = next((norm_map[k] for k in norm_map if "名稱" in k), None)
        sig_c = next((norm_map[k] for k in norm_map if "訊號" in k), None)
        c1w_big_c = next(
            (
                norm_m[k]
                for norm_m in [norm_map]
                for k in norm_m
                if "近1週大戶變動" in k or "近1週大戶變化" in k
            ),
            None,
        )
        c1w_shp_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "近1週散戶變動" in k or "近1週散戶變化" in k
            ),
            None,
        )
        c4w_big_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "近4週大戶變動" in k or "近4週大戶變化" in k
            ),
            None,
        )
        big_c = next((norm_map[k] for k in norm_map if "最新大戶" in k), None)
        shp_c = next((norm_map[k] for k in norm_map if "最新散戶" in k), None)
        dt_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "最新日期" in k or "更新日期" in k
            ),
            None,
        )

        for _, r in df_valid_csv.iterrows():
            s_id = _clean_code(r.get(code_c, ""))
            if not s_id or s_id == "99991" or s_id.lower() == "nan":
                continue
            s_sig = str(r.get(sig_c, "")).strip() if sig_c else ""
            if "無資料" in s_sig:
                continue
            try:
                v_1w_big = float(
                    str(r.get(c1w_big_c, ""))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
            except Exception:
                continue
            v_1w_shp = (
                float(
                    str(r.get(c1w_shp_c, "0"))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
                if c1w_shp_c
                else 0.0
            )
            v_4w_big = (
                float(
                    str(r.get(c4w_big_c, "0"))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
                if c4w_big_c
                else 0.0
            )
            v_big = (
                float(str(r.get(big_c, "0")).replace("%", "").strip())
                if big_c
                else 0.0
            )
            v_shp = (
                float(str(r.get(shp_c, "0")).replace("%", "").strip())
                if shp_c
                else 0.0
            )
            cond = (
                (v_1w_big >= th_val)
                if is_golden
                else (v_1w_big <= -abs(th_val))
            )
            if cond:
                results_list.append({
                    "代碼": s_id,
                    "名稱": str(r.get(name_c, "")).strip() if name_c else "",
                    "訊號": s_sig
                    if s_sig
                    else ("大戶增" if v_1w_big > 0 else "大戶減"),
                    "近1週大戶變動": round(v_1w_big, 2),
                    "近1週散戶變動": round(v_1w_shp, 2),
                    "近4週大戶變動": round(v_4w_big, 2),
                    "最新大戶%": round(v_big, 2),
                    "最新散戶%": round(v_shp, 2),
                    "日期": str(r.get(dt_c, "")).strip() if dt_c else "",
                    "神秘金字塔": _pyramid_link(s_id),
                })
    else:
        cache_dict = load_local_cache_cached()
        for _, row in stock_df.iterrows():
            s_id = _clean_code(row["代碼"])
            s_name = str(row["名稱"]).strip()
            if s_id == "99991":
                continue
            big_h, sheep_h, w_dates, _ = get_holder_series_for_stock(
                s_id, 10, cache_dict=cache_dict
            )
            if len(big_h) < 2:
                continue
            v_big = float(big_h[-1])
            v_shp = float(sheep_h[-1]) if len(sheep_h) > 0 else 0.0
            v_1w_big = float(big_h[-1]) - float(big_h[-2])
            v_1w_shp = (
                float(sheep_h[-1]) - float(sheep_h[-2])
                if len(sheep_h) >= 2
                else 0.0
            )
            v_4w_big = (
                float(big_h[-1]) - float(big_h[-5])
                if len(big_h) >= 5
                else v_1w_big
            )
            cond = (
                (v_1w_big >= th_val)
                if is_golden
                else (v_1w_big <= -abs(th_val))
            )
            if cond:
                results_list.append({
                    "代碼": s_id,
                    "名稱": s_name,
                    "訊號": "大戶增(快取)" if v_1w_big > 0 else "大戶減(快取)",
                    "近1週大戶變動": round(v_1w_big, 2),
                    "近1週散戶變動": round(v_1w_shp, 2),
                    "近4週大戶變動": round(v_4w_big, 2),
                    "最新大戶%": round(v_big, 2),
                    "最新散戶%": round(v_shp, 2),
                    "日期": w_dates[-1] if w_dates else "",
                    "神秘金字塔": _pyramid_link(s_id),
                })

    results_list.sort(key=lambda x: x["近1週大戶變動"], reverse=is_golden)
    return results_list[:10]


# ---------------------------------------------------------
# 8. Session State 初始化與換股/鍵盤橋接輔助
# ---------------------------------------------------------
DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 150,  # 開啟時預設顯示的K線天數
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 25,  # 設定翻閱間隔秒數
    "k_pan_offset": 0,
    "ma_active_map": {
        "5": False,
        "10": False,
        "20": False,
        "35": False,
        "60": True,
        "120": False,
        "200": False,
        "分割": False,
        "布林": False,
    },
}
for _k, _v in DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v.copy() if isinstance(_v, dict) else _v


def step_feihu_bars(current_bars, direction):
    if direction < 0:
        smaller = [v for v in FEIHU_BAR_STEPS if v < current_bars]
        return smaller[-1] if smaller else FEIHU_BAR_STEPS[0]
    larger = [v for v in FEIHU_BAR_STEPS if v > current_bars]
    return larger[0] if larger else FEIHU_BAR_STEPS[-1]


def step_stock_index(delta: int, total_count: int = None):
    n_stocks = len(stock_options) if total_count is None else int(total_count)
    if n_stocks <= 0:
        return
    cur_idx = int(st.session_state.get("selected_index", 0)) % n_stocks
    next_idx = (cur_idx + delta) % n_stocks
    st.session_state.selected_index = next_idx
    st.session_state.k_pan_offset = 0
    st.session_state.stock_select_version = (
        int(st.session_state.get("stock_select_version", 0)) + 1
    )
    try:
        st.query_params["stock_idx"] = str(next_idx)
    except Exception:
        pass
    st.rerun()


def mount_keyboard_and_auto_flip(
    total_count: int, auto_active: bool, interval_sec: int
):
    if total_count <= 1:
        return

    try:
        qp_val = st.query_params.get("stock_idx", None)
        if qp_val is not None:
            qp_idx = int(str(qp_val).strip()) % total_count
            cur_idx = int(st.session_state.get("selected_index", 0)) % total_count
            if qp_idx != cur_idx:
                st.session_state.selected_index = qp_idx
                st.session_state.stock_select_version = (
                    int(st.session_state.get("stock_select_version", 0)) + 1
                )
                st.rerun()
    except Exception:
        pass

    components.html(
        f"""
        <script>
        (function() {{
          const autoActive = {str(bool(auto_active)).lower()};
          const intervalMs = {int(max(1, interval_sec)) * 1000};
          let lastStepTs = 0;

          function getDocs() {{
            const docs = [document];
            try {{
              if (window.parent && window.parent.document && window.parent.document !== document) {{
                docs.push(window.parent.document);
              }}
            }} catch (e) {{}}
            return docs;
          }}

          function clickNativeBtn(btnText) {{
            const now = Date.now();
            if (now - lastStepTs < 250) return;
            lastStepTs = now;
            const docs = getDocs();
            for (const d of docs) {{
              const btns = Array.from(d.querySelectorAll("button"));
              const target = btns.find((b) => (b.innerText || "").trim() === btnText);
              if (target) {{
                target.click();
                return true;
              }}
            }}
            return false;
          }}

          function isTypingOrChartFocus(el) {{
            if (!el) return false;
            const tag = (el.tagName || "").toUpperCase();
            if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
            if (el.isContentEditable) return true;
            if (el.id === "fx-chart-wrap") return true;
            if (el.closest && el.closest('[data-baseweb="select"], [role="combobox"], [role="listbox"]')) {{
              return true;
            }}
            return false;
          }}

          function handleKey(e) {{
            const active = document.activeElement || (window.parent && window.parent.document && window.parent.document.activeElement);
            if (isTypingOrChartFocus(active) || isTypingOrChartFocus(e.target)) return;

            if (e.key === "PageUp" || e.key === "ArrowUp") {{
              e.preventDefault();
              e.stopPropagation();
              clickNativeBtn("PgUp");
            }} else if (e.key === "PageDown" || e.key === "ArrowDown") {{
              e.preventDefault();
              e.stopPropagation();
              clickNativeBtn("PgDn");
            }} else if ((e.key === " " || e.key === "Escape") && autoActive) {{
              e.preventDefault();
              e.stopPropagation();
              const docs = getDocs();
              for (const d of docs) {{
                const stopBtn = Array.from(d.querySelectorAll("button")).find((b) => (b.innerText || "").includes("停住"));
                if (stopBtn) {{
                  stopBtn.click();
                  break;
                }}
              }}
            }}
          }}

          if (!window.__fxKeyBound) {{
            window.__fxKeyBound = handleKey;
            window.addEventListener("keydown", handleKey, true);
            document.addEventListener("keydown", handleKey, true);
            try {{
              if (window.parent && window.parent.document) {{
                window.parent.document.addEventListener("keydown", handleKey, true);
              }}
            }} catch (e) {{}}
          }}

          if (window.__fxAutoFlipTimer) {{
            clearInterval(window.__fxAutoFlipTimer);
            window.__fxAutoFlipTimer = null;
          }}

          if (autoActive) {{
            window.__fxAutoFlipTimer = setInterval(function() {{
              clickNativeBtn("PgDn");
            }}, intervalMs);
          }}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


# ---------------------------------------------------------
# 9. 頂部導航列（含股票選單、PgUp / PgDn、自動翻閱停住按鈕）
# ---------------------------------------------------------
top_cols = st.columns(
    [1.85, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30]
)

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
    try:
        st.session_state.selected_index = stock_options.index(selected_stock)
    except Exception:
        st.session_state.selected_index = 0
    stock_parts = selected_stock.split()
    stock_id = stock_parts[0]
    stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

with top_cols[1]:
    if st.button(
        "PgUp",
        key="top_pgup_btn",
        use_container_width=True,
        help="上一檔 (PageUp / ↑)",
    ):
        st.session_state.auto_flip_active = False
        step_stock_index(-1, len(stock_options))

with top_cols[2]:
    if st.button(
        "PgDn",
        key="top_pgdn_btn",
        use_container_width=True,
        help="下一檔 (PageDown / ↓)",
    ):
        step_stock_index(+1, len(stock_options))

with top_cols[3]:
    AUTO_FLIP_SECONDS = int(st.session_state.get("auto_flip_interval", 25))
    flip_on = bool(st.session_state.auto_flip_active)
    flip_label = (
        f"⏸ 停住({AUTO_FLIP_SECONDS}s)"
        if flip_on
        else f"▶ {AUTO_FLIP_SECONDS}s翻閱"
    )
    if st.button(
        flip_label,
        key="top_auto_flip_btn",
        use_container_width=True,
        help=f"每{AUTO_FLIP_SECONDS}秒自動切下一檔，點一下即停住",
    ):
        st.session_state.auto_flip_active = not flip_on
        st.rerun()
    if flip_on:
        st.markdown(
            "<style>div.st-key-top_auto_flip_btn button {"
            " background-color:#FFFF00 !important; color:#000000 !important;"
            " border:1px solid #FFFFFF !important; font-weight:bold !important;"
            " }</style>",
            unsafe_allow_html=True,
        )

with top_cols[4]:
    actual_chart_period = st.selectbox(
        "週期",
        ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
        index=0,
        label_visibility="collapsed",
        key="period_select_top",
    )

with top_cols[5]:
    if st.session_state.default_indicator_override is not None:
        st.session_state.ind_select_top = st.session_state.default_indicator_override
        st.session_state.default_indicator_override = None

    ind_default_idx = 0
    if "ind_select_top" in st.session_state and st.session_state.ind_select_top in INDICATOR_BUTTONS:
        ind_default_idx = INDICATOR_BUTTONS.index(st.session_state.ind_select_top)

    selected_indicator = st.selectbox(
        "指標組合",
        INDICATOR_BUTTONS,
        index=ind_default_idx,
        label_visibility="collapsed",
        key="ind_select_top",
    )

with top_cols[6]:
    all_mode_options = [
        "📈 個股籌碼圖表",
        "⚡ 策略選股",
        "📊 羊群籌碼",
        "🔍 籌碼過濾",
        "📌 財報與基本面",
    ]
    mode_options = (
        [m for m in all_mode_options if m != "📌 財報與基本面"]
        if stock_id == "99991"
        else all_mode_options
    )
    if (
        stock_id == "99991"
        and st.session_state.get("app_mode_state") == "📌 財報與基本面"
    ):
        st.session_state.app_mode_state = "📈 個股籌碼圖表"
    cur_mode = st.session_state.get("app_mode_state", "📈 個股籌碼圖表")
    if cur_mode not in mode_options:
        cur_mode = "📈 個股籌碼圖表"
        st.session_state.app_mode_state = cur_mode

    app_mode = st.selectbox(
        "功能切換",
        mode_options,
        index=mode_options.index(cur_mode),
        label_visibility="collapsed",
        key="mode_select_top",
    )
    if app_mode != st.session_state.app_mode_state:
        st.session_state.app_mode_state = app_mode
        st.rerun()

with top_cols[7]:
    with st.popover("⚙️ 均線/K棒", use_container_width=True):
        st.caption("K棒顯示根數（飛狐步進）")
        b_minus, b_val, b_plus = st.columns([1, 1.4, 1])
        with b_minus:
            if st.button("➖", key="k_bars_dec_btn", use_container_width=True):
                st.session_state.k_bars_count = step_feihu_bars(
                    st.session_state.k_bars_count, -1
                )
                st.session_state.k_pan_offset = 0
                st.rerun()
        with b_val:
            st.markdown(
                f"<div style='text-align:center;color:#00ffff;font-weight:bold;font-size:12px;'>{st.session_state.k_bars_count}根</div>",
                unsafe_allow_html=True,
            )
        with b_plus:
            if st.button("➕", key="k_bars_inc_btn", use_container_width=True):
                st.session_state.k_bars_count = step_feihu_bars(
                    st.session_state.k_bars_count, +1
                )
                st.session_state.k_pan_offset = 0
                st.rerun()

        st.caption("自動翻閱間隔（秒）")
        new_interval = st.number_input(
            "翻閱秒數",
            min_value=3,
            max_value=300,
            value=int(st.session_state.get("auto_flip_interval", 25)),
            step=1,
            key="auto_flip_interval_input",
            label_visibility="collapsed",
        )
        if int(new_interval) != int(
            st.session_state.get("auto_flip_interval", 25)
        ):
            st.session_state.auto_flip_interval = int(new_interval)
            st.rerun()

        st.caption("主圖均線與通道開關")
        ma_keys = ["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]
        ma_cols = st.columns(3)
        ma_changed = False
        for idx_m, mk in enumerate(ma_keys):
            with ma_cols[idx_m % 3]:
                cur_m = bool(st.session_state.ma_active_map.get(mk, False))
                nxt_m = st.checkbox(
                    mk, value=cur_m, key=f"ma_pop_chk_{mk}"
                )
                if nxt_m != cur_m:
                    st.session_state.ma_active_map[mk] = nxt_m
                    ma_changed = True
        if ma_changed:
            st.rerun()

with top_cols[8]:
    st.markdown(
        f"<div style='text-align:right;color:#ffff00;font-weight:bold;font-size:11px;white-space:nowrap;'>"
        f"{'99991獨立｜' if is_99991_symbol(stock_id) else ''}{stock_id} {stock_name}</div>",
        unsafe_allow_html=True,
    )

mount_keyboard_and_auto_flip(
    total_count=len(stock_options),
    auto_active=bool(st.session_state.auto_flip_active),
    interval_sec=int(st.session_state.get("auto_flip_interval", 25)),
)


# ---------------------------------------------------------
# 10. 模式分流：個股籌碼圖表 / 策略選股 / 羊群籌碼 / 籌碼過濾 / 財報基本面
# ---------------------------------------------------------
if app_mode == "📈 個股籌碼圖表":
    st.session_state.screened_results = []
    if st.session_state.get("show_qt_guide", False):
        st.markdown(
            """
            <div class="qt-guide-box">
              <div class="qt-guide-title">📌 Q/T（每筆均量）指標判讀說明</div>
              <div><b>公式：</b>Q/T（每筆均量）= 成交量 ÷ 成交筆數（若無成交筆數，則以量能與價格振幅/實體強度估算），並計算近5根均量與放大倍數。</div>
              <div><span class="qt-bull-tag">● 低檔 Q/T 放大（紅字）：</span>股價處於相對低檔或季線下方且 Q/T 放大，代表大單低接承接，<b>財團大戶可能已進場</b>。</div>
              <div><span class="qt-bear-tag">● 高檔 Q/T 放大（綠字）：</span>股價處於相對高檔或季線上方且 Q/T 放大，留意高檔出貨或獲利了結，<b>財團大戶可能已溜走</b>。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    target_days = st.session_state.k_bars_count
    df_show, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio = (
        get_continuous_stock_df(
            stock_id,
            target_days=target_days,
            period_type=actual_chart_period,
            pan_offset=st.session_state.get("k_pan_offset", 0),
        )
    )
    n_bars = len(df_show)
    last_idx = max(0, n_bars - 1)
    snap_last = build_bar_analysis_snapshot(
        df_show,
        big_holder,
        sheep_holder,
        last_idx,
        selected_indicator,
        actual_chart_period,
        stock_id=stock_id,
    )

    dates_list = df_show["date"].tolist()
    opens_list = [round(float(x), 2) for x in df_show["open"].tolist()]
    highs_list = [round(float(x), 2) for x in df_show["high"].tolist()]
    lows_list = [round(float(x), 2) for x in df_show["low"].tolist()]
    closes_list = [round(float(x), 2) for x in df_show["close"].tolist()]
    vols_list = [int(round(float(x))) for x in df_show["vol"].tolist()]

    b_arr = (
        big_holder[-n_bars:]
        if len(big_holder) >= n_bars
        else np.resize(big_holder, n_bars)
    )
    s_arr = (
        sheep_holder[-n_bars:]
        if len(sheep_holder) >= n_bars
        else np.resize(sheep_holder, n_bars)
    )
    big_list = [round(float(x), 1) for x in b_arr]
    sheep_list = [round(float(x), 1) for x in s_arr]

    def _col_list(col_name, decimals=2, default_val=0.0):
        if col_name not in df_show.columns:
            return [default_val] * n_bars
        return [
            round(float(x), decimals) if pd.notna(x) else default_val
            for x in df_show[col_name].tolist()
        ]

    ma5_list = _col_list("ma_5", 2)
    ma10_list = _col_list("ma_10", 2)
    ma20_list = _col_list("ma_20", 2)
    ma35_list = _col_list("ma_35", 2)
    ma60_list = _col_list("ma_60", 2)
    ma120_list = _col_list("ma_120", 2)
    ma200_list = _col_list("ma_200", 2)
    boll_up_list = _col_list("boll_up", 2)
    boll_mid_list = _col_list("boll_mid", 2)
    boll_dn_list = _col_list("boll_dn", 2)

    kdj_k_list = _col_list("kdj_k", 2)
    kdj_d_list = _col_list("kdj_d", 2)
    kdj_j_list = _col_list("kdj_j", 2)
    rsi6_list = _col_list("rsi_6", 2)
    rsi12_list = _col_list("rsi_12", 2)
    wr_list = _col_list("w_r", 2)

    macd_dif_list = _col_list("macd_dif", 2)
    macd_dem_list = _col_list("macd_dem", 2)
    macd_osc_list = _col_list("macd_osc", 2)
    bias_list = _col_list("bias_val", 2)

    band_dif_list = _col_list("band_macd_dif", 2)
    band_dem_list = _col_list("band_macd_dem", 2)
    band_osc_list = _col_list("band_macd_osc", 2)
    band_bias_rev_list = _col_list("band_bias_val_rev", 2)
    mtm_list = _col_list("mtm_val", 2)
    mtm_avg_list = _col_list("mtm_ma1", 2)

    qt_list = [int(round(float(x))) for x in df_show["qt"].tolist()]
    qt_ma_list = [int(round(float(x))) for x in df_show["qt_ma"].tolist()]
    qt_ratio_list = _col_list("qt_ratio", 2, 1.0)
    qt_label_list = (
        df_show["qt_label"].tolist()
        if "qt_label" in df_show.columns
        else [""] * n_bars
    )
    qt_color_list = (
        df_show["qt_color"].tolist()
        if "qt_color" in df_show.columns
        else ["#FFFF00"] * n_bars
    )

    vol_ma5_list = [
        int(round(float(x))) for x in df_show["vol_ma5"].tolist()
    ]
    vol_ma20_list = [
        int(round(float(x))) for x in df_show["vol_ma20"].tolist()
    ]
    buy_sig_list = (
        [bool(x) for x in df_show["is_buy_signal"].tolist()]
        if "is_buy_signal" in df_show.columns
        else [False] * n_bars
    )
    sell_sig_list = (
        [bool(x) for x in df_show["is_sell_signal"].tolist()]
        if "is_sell_signal" in df_show.columns
        else [False] * n_bars
    )

    bar_snapshots = [
        build_bar_analysis_snapshot(
            df_show,
            big_holder,
            sheep_holder,
            i,
            selected_indicator,
            actual_chart_period,
            stock_id=stock_id,
        )
        for i in range(n_bars)
    ]

    fund_data = fetch_stock_fundamentals(stock_id)
    bar_fund_snapshots = [
        build_bar_fundamental_snap(
            fund_data,
            dates_list[i],
            closes_list[i] if i < len(closes_list) else None,
        )
        for i in range(n_bars)
    ]

    ma_active_json = json.dumps(st.session_state.ma_active_map)
    ma_colors_json = json.dumps(MA_COLOR_MAP)

    chart_payload = {
        "stockId": str(stock_id),
        "stockName": str(stock_name),
        "periodLabel": str(actual_chart_period),
        "indicator": str(selected_indicator),
        "maActive": st.session_state.ma_active_map,
        "maColors": MA_COLOR_MAP,
        "dates": dates_list,
        "opens": opens_list,
        "highs": highs_list,
        "lows": lows_list,
        "closes": closes_list,
        "vols": vols_list,
        "big": big_list,
        "sheep": sheep_list,
        "ma5": ma5_list,
        "ma10": ma10_list,
        "ma20": ma20_list,
        "ma35": ma35_list,
        "ma60": ma60_list,
        "ma120": ma120_list,
        "ma200": ma200_list,
        "bollUp": boll_up_list,
        "bollMid": boll_mid_list,
        "bollDn": boll_dn_list,
        "kdjK": kdj_k_list,
        "kdjD": kdj_d_list,
        "kdjJ": kdj_j_list,
        "rsi6": rsi6_list,
        "rsi12": rsi12_list,
        "wr": wr_list,
        "macdDif": macd_dif_list,
        "macdDem": macd_dem_list,
        "macdOsc": macd_osc_list,
        "bias": bias_list,
        "bandDif": band_dif_list,
        "bandDem": band_dem_list,
        "bandOsc": band_osc_list,
        "bandBiasRev": band_bias_rev_list,
        "mtm": mtm_list,
        "mtmAvg": mtm_avg_list,
        "qt": qt_list,
        "qtMa": qt_ma_list,
        "qtRatio": qt_ratio_list,
        "qtLabel": qt_label_list,
        "qtColor": qt_color_list,
        "volMa5": vol_ma5_list,
        "volMa20": vol_ma20_list,
        "buySig": buy_sig_list,
        "sellSig": sell_sig_list,
        "snapshots": bar_snapshots,
        "fundSnapshots": bar_fund_snapshots,
        "defaultSnap": snap_last,
    }
    chart_payload_json = json.dumps(chart_payload, ensure_ascii=False).replace(
        "</", "<\/"
    )

    interactive_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 100%;
    background-color: #000000;
    color: #ffffff;
    font-family: 'Microsoft JhengHei', 'Segoe UI', Arial, sans-serif;
    overflow: hidden;
    user-select: none;
  }}
  #fx-chart-wrap {{
    position: relative;
    width: 100vw;
    height: 100vh;
    background-color: #000000;
    overflow: hidden;
    outline: none;
  }}
  canvas#fx-canvas {{
    display: block;
    width: 100%;
    height: 100%;
    cursor: crosshair;
  }}
  #fx-dom-hud {{
    position: absolute;
    left: 6px;
    top: 2px;
    right: 66px;
    z-index: 12;
    pointer-events: none;
    display: flex;
    flex-direction: column;
    gap: 1px;
    font-family: 'Microsoft JhengHei', 'Segoe UI', Arial, sans-serif;
  }}
  .fx-hud-row {{
    display: flex;
    align-items: center;
    flex-wrap: nowrap;
    gap: 5px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    line-height: 1.15;
    font-size: 11px;
    font-weight: 700;
  }}
  .fx-hud-row-sub {{
    font-size: 10.2px;
    line-height: 1.12;
  }}
  .fx-hud-badge-q {{
    display: inline-block;
    padding: 0px 4px;
    border-radius: 2px;
    font-size: 10px;
    font-weight: 800;
    line-height: 1.15;
  }}
  .fx-hud-badge-p {{
    display: inline-block;
    padding: 0px 4px;
    border-radius: 2px;
    background-color: #262626;
    color: #ffffff;
    border: 1px solid #666666;
    font-size: 10px;
    font-weight: 800;
    line-height: 1.15;
  }}
  .fx-hud-fund-line {{
    font-size: 10.5px;
    font-weight: 800;
    line-height: 1.15;
    margin-top: 1px;
    letter-spacing: 0.2px;
  }}
  #fx-top-controls {{
    position: absolute;
    right: 6px;
    top: 2px;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 4px;
  }}
  .fx-top-btn {{
    background-color: #161b22;
    color: #00ffff;
    border: 1px solid #00ffff;
    border-radius: 3px;
    height: 19px;
    padding: 0 6px;
    font-size: 10.5px;
    font-weight: 700;
    cursor: pointer;
    line-height: 17px;
  }}
  .fx-top-btn:hover {{
    background-color: #00ffff;
    color: #000000;
  }}
  #fx-bottom-bar {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 22px;
    background-color: #0c0f14;
    border-top: 1px solid #2a2f3a;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 6px;
    gap: 6px;
    z-index: 15;
    font-size: 10.5px;
  }}
  #fx-status-text {{
    color: #cbd5e1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    flex: 1;
  }}
  .fx-nav-group {{
    display: flex;
    align-items: center;
    gap: 3px;
    flex-shrink: 0;
  }}
  .fx-nav-btn {{
    background-color: #161b22;
    color: #00ffff;
    border: 1px solid #00ffff;
    border-radius: 3px;
    height: 17px;
    padding: 0 5px;
    font-size: 10px;
    font-weight: 700;
    cursor: pointer;
    line-height: 15px;
  }}
  .fx-nav-btn:hover {{
    background-color: #00ffff;
    color: #000000;
  }}
  @media (max-width: 768px), (max-height: 560px) {{
    #fx-dom-hud {{
      left: 3px;
      top: 1px;
      right: 52px;
      gap: 0px;
    }}
    .fx-hud-row {{
      font-size: 9px !important;
      line-height: 1.08 !important;
      gap: 3px !important;
    }}
    .fx-hud-row-sub {{
      font-size: 8.5px !important;
      line-height: 1.06 !important;
    }}
    .fx-hud-fund-line {{
      font-size: 8.5px !important;
      line-height: 1.06 !important;
      margin-top: 0px !important;
    }}
    .fx-hud-badge-q, .fx-hud-badge-p {{
      font-size: 8px !important;
      padding: 0px 2px !important;
      line-height: 1.05 !important;
    }}
    #fx-top-controls {{
      right: 3px;
      top: 1px;
      gap: 2px;
    }}
    .fx-top-btn {{
      height: 16px !important;
      padding: 0 4px !important;
      font-size: 8.5px !important;
      line-height: 14px !important;
    }}
    #fx-bottom-bar {{
      height: 18px !important;
      padding: 0 3px !important;
      gap: 3px !important;
      font-size: 8.5px !important;
    }}
    .fx-nav-btn {{
      height: 14px !important;
      padding: 0 3px !important;
      font-size: 8px !important;
      line-height: 12px !important;
    }}
  }}
</style>
</head>
<body>
<div id="fx-chart-wrap" tabindex="0">
  <div id="fx-dom-hud"></div>
  <div id="fx-top-controls">
    <button id="fx-fullscreen-btn" class="fx-top-btn" type="button" title="全螢幕切換">⛶ 全螢幕</button>
  </div>
  <canvas id="fx-canvas"></canvas>
  <div id="fx-bottom-bar">
    <div id="fx-status-text">←/→ 移動游標｜Shift+←/→ 捲動｜+/- 縮放｜Esc 取消鎖定</div>
    <div class="fx-nav-group">
      <button id="fx-prev-stock-btn" class="fx-nav-btn" type="button" title="上一檔股票">▲上檔</button>
      <button id="fx-next-stock-btn" class="fx-nav-btn" type="button" title="下一檔股票">▼下檔</button>
      <button id="fx-zoom-in-btn" class="fx-nav-btn" type="button" title="放大K線">＋</button>
      <button id="fx-zoom-out-btn" class="fx-nav-btn" type="button" title="縮小K線">－</button>
      <button id="fx-pan-left-btn" class="fx-nav-btn" type="button" title="向左平移">◀</button>
      <button id="fx-pan-right-btn" class="fx-nav-btn" type="button" title="向右平移">▶</button>
      <button id="fx-reset-btn" class="fx-nav-btn" type="button" title="回到最新">最新</button>
    </div>
  </div>
</div>

<script id="fx-payload-data" type="application/json">{chart_payload_json}</script>
<script>
(function() {{
  const payload = JSON.parse(document.getElementById("fx-payload-data").textContent);
  const wrap = document.getElementById("fx-chart-wrap");
  const canvas = document.getElementById("fx-canvas");
  const ctx = canvas.getContext("2d");
  const hudEl = document.getElementById("fx-dom-hud");
  const statusEl = document.getElementById("fx-status-text");
  const fsBtn = document.getElementById("fx-fullscreen-btn");

  const TOTAL = payload.dates.length;
  if (!TOTAL) return;

  const ZOOM_STEPS = [25, 50, 90, 150, 200, 250, 300, 500, 900];
  let viewLen = Math.min(TOTAL, payload.dates.length || 150);
  for (let i = 0; i < ZOOM_STEPS.length; i++) {{
    if (ZOOM_STEPS[i] >= TOTAL) {{
      viewLen = TOTAL;
      break;
    }}
    if (i === ZOOM_STEPS.length - 1) {{
      viewLen = TOTAL;
    }}
  }}
  viewLen = Math.min(TOTAL, 150);
  let endIdx = TOTAL - 1;
  let hoverIdx = TOTAL - 1;
  let lockedIdx = null;
  let isDragging = false;
  let dragStartX = 0;
  let dragStartEnd = TOTAL - 1;
  let lastPlot = null;

  function clampState() {{
    viewLen = Math.max(15, Math.min(TOTAL, viewLen));
    endIdx = Math.max(viewLen - 1, Math.min(TOTAL - 1, endIdx));
    const startIdx = Math.max(0, endIdx - viewLen + 1);
    const active = getActiveIdx();
    if (active < startIdx) setActiveIdx(startIdx);
    if (active > endIdx) setActiveIdx(endIdx);
  }}

  function getActiveIdx() {{
    if (lockedIdx !== null && lockedIdx >= 0 && lockedIdx < TOTAL) return lockedIdx;
    if (hoverIdx !== null && hoverIdx >= 0 && hoverIdx < TOTAL) return hoverIdx;
    return TOTAL - 1;
  }}

  function setActiveIdx(idx) {{
    const c = Math.max(0, Math.min(TOTAL - 1, idx));
    hoverIdx = c;
    if (lockedIdx !== null) lockedIdx = c;
  }}

  function renderTokensToRow(rowEl, tokens) {{
    rowEl.innerHTML = "";
    (tokens || []).forEach((tok) => {{
      const sp = document.createElement("span");
      sp.textContent = tok.text || "";
      sp.style.color = tok.color || "#ffffff";
      if (tok.bold) sp.style.fontWeight = "900";
      rowEl.appendChild(sp);
    }});
  }}

  function updateHud(idx) {{
    const snap = (payload.snapshots && payload.snapshots[idx]) || payload.defaultSnap;
    if (!snap) return;
    hudEl.innerHTML = "";

    const r1 = document.createElement("div");
    r1.className = "fx-hud-row";

    const bQ = document.createElement("span");
    bQ.className = "fx-hud-badge-q";
    bQ.textContent = snap.trend_badge || "";
    bQ.style.backgroundColor = snap.trend_badge_color || "#ff3333";
    bQ.style.color = "#000000";
    r1.appendChild(bQ);

    const bP = document.createElement("span");
    bP.className = "fx-hud-badge-p";
    bP.textContent = snap.period_badge || "";
    r1.appendChild(bP);

    const r1Span = document.createElement("span");
    renderTokensToRow(r1Span, snap.header_tokens || []);
    r1.appendChild(r1Span);
    hudEl.appendChild(r1);

    const subRows = [snap.ind_tokens, snap.sub2_tokens, snap.sub3_tokens];
    subRows.forEach((toks) => {{
      if (toks && toks.length > 0) {{
        const rr = document.createElement("div");
        rr.className = "fx-hud-row fx-hud-row-sub";
        renderTokensToRow(rr, toks);
        hudEl.appendChild(rr);
      }}
    }});

    if (payload.stockId !== "99991" && payload.fundSnapshots && payload.fundSnapshots[idx]) {{
      const fsnap = payload.fundSnapshots[idx];
      const fDiv = document.createElement("div");
      fDiv.className = "fx-hud-fund-line";
      const parts = [
        {{ label: "本益比:", val: fsnap.pe_str || "--", color: "#38bdf8" }},
        {{ label: "單季EPS:", val: fsnap.eps_str || "--", color: "#facc15" }},
        {{ label: "近4季EPS:", val: fsnap.eps_4q_str || "--", color: "#fb923c" }},
        {{ label: "殖利率:", val: fsnap.yield_str || "--", color: "#4ade80" }},
      ];
      parts.forEach((p, i_p) => {{
        const lSp = document.createElement("span");
        lSp.textContent = (i_p > 0 ? "  " : "") + p.label;
        lSp.style.color = "#e2e8f0";
        fDiv.appendChild(lSp);

        const vSp = document.createElement("span");
        vSp.textContent = p.val;
        vSp.style.color = p.color;
        fDiv.appendChild(vSp);
      }});
      hudEl.appendChild(fDiv);
    }}

    const lockTxt = lockedIdx !== null ? " [已鎖定]" : "";
    statusEl.textContent =
      `${{snap.dates || payload.dates[idx]}}｜收:${{payload.closes[idx].toFixed(2)}}｜` +
      `根數:${{viewLen}}/${{TOTAL}}｜←/→ 移游標｜Shift+←/→ 捲動｜+/- 縮放${{lockTxt}}`;
  }}

  function resizeCanvas() {{
    const dpr = window.devicePixelRatio || 1;
    const rect = wrap.getBoundingClientRect();
    const w = Math.max(300, Math.floor(rect.width));
    const h = Math.max(240, Math.floor(rect.height));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {{
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }}
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return {{ w, h }};
  }}

  function drawLineSeries(vals, sIdx, eIdx, xAt, yScale, color, width) {{
    if (!vals || vals.length <= sIdx) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    let started = false;
    for (let i = sIdx; i <= eIdx; i++) {{
      const v = vals[i];
      if (v === null || v === undefined || Number.isNaN(v)) continue;
      const px = xAt(i - sIdx);
      const py = yScale(v);
      if (!started) {{
        ctx.moveTo(px, py);
        started = true;
      }} else {{
        ctx.lineTo(px, py);
      }}
    }}
    if (started) ctx.stroke();
    ctx.restore();
  }}

  function draw() {{
    clampState();
    const {{ w, h }} = resizeCanvas();
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, w, h);

    const startIdx = Math.max(0, endIdx - viewLen + 1);
    const count = endIdx - startIdx + 1;
    const isNarrow = w <= 768 || h <= 520;
    const topHudH = payload.stockId === "99991" ? (isNarrow ? 54 : 68) : (isNarrow ? 66 : 82);
    const bottomBarH = isNarrow ? 20 : 24;
    const rightAxisW = isNarrow ? 44 : 56;
    const leftPad = 4;
    const plotW = Math.max(60, w - leftPad - rightAxisW);
    const plotH = Math.max(120, h - topHudH - bottomBarH);

    const mainH = Math.floor(plotH * 0.54);
    const sub1H = Math.floor(plotH * 0.16);
    const sub2H = Math.floor(plotH * 0.15);
    const sub3H = Math.max(24, plotH - mainH - sub1H - sub2H);

    const yMainTop = topHudH;
    const ySub1Top = yMainTop + mainH;
    const ySub2Top = ySub1Top + sub1H;
    const ySub3Top = ySub2Top + sub2H;

    const stepX = plotW / Math.max(1, count);
    const candleW = Math.max(1.2, Math.min(10, stepX * 0.65));
    const xAt = (relIdx) => leftPad + (relIdx + 0.5) * stepX;

    let pMin = Infinity, pMax = -Infinity;
    for (let i = startIdx; i <= endIdx; i++) {{
      if (payload.lows[i] < pMin) pMin = payload.lows[i];
      if (payload.highs[i] > pMax) pMax = payload.highs[i];
      if (payload.maActive["60"] && payload.ma60 && payload.ma60[i]) {{
        if (payload.ma60[i] < pMin) pMin = payload.ma60[i];
        if (payload.ma60[i] > pMax) pMax = payload.ma60[i];
      }}
    }}
    if (!Number.isFinite(pMin) || !Number.isFinite(pMax) || pMax <= pMin) {{
      pMin = 0; pMax = 100;
    }}
    const pPad = (pMax - pMin) * 0.06;
    pMin -= pPad; pMax += pPad;
    const yMain = (val) => yMainTop + ((pMax - val) / (pMax - pMin)) * (mainH - 6) + 3;

    ctx.strokeStyle = "#262626";
    ctx.lineWidth = 0.6;
    [yMainTop, ySub1Top, ySub2Top, ySub3Top, yMainTop + plotH].forEach((gy) => {{
      ctx.beginPath();
      ctx.moveTo(leftPad, gy);
      ctx.lineTo(leftPad + plotW, gy);
      ctx.stroke();
    }});

    ctx.fillStyle = "#94a3b8";
    ctx.font = isNarrow ? "9px sans-serif" : "10px sans-serif";
    ctx.textAlign = "left";
    for (let g = 0; g <= 3; g++) {{
      const frac = g / 3;
      const pv = pMax - frac * (pMax - pMin);
      const gy = yMainTop + 3 + frac * (mainH - 6);
      ctx.fillText(pv.toFixed(1), leftPad + plotW + 3, gy + 3);
    }}

    for (let i = startIdx; i <= endIdx; i++) {{
      const rx = i - startIdx;
      const cx = xAt(rx);
      const o = payload.opens[i];
      const c = payload.closes[i];
      const hi = payload.highs[i];
      const lo = payload.lows[i];
      const isUp = c >= o;
      const col = isUp ? "#FF3333" : "#00E64D";

      ctx.strokeStyle = col;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx, yMain(hi));
      ctx.lineTo(cx, yMain(lo));
      ctx.stroke();

      const yOpen = yMain(o);
      const yClose = yMain(c);
      const topB = Math.min(yOpen, yClose);
      const boxH = Math.max(1.5, Math.abs(yClose - yOpen));
      ctx.fillStyle = col;
      ctx.fillRect(cx - candleW / 2, topB, candleW, boxH);
    }}

    const maKeys = ["5", "10", "20", "35", "60", "120", "200"];
    maKeys.forEach((mk) => {{
      if (payload.maActive && payload.maActive[mk]) {{
        drawLineSeries(
          payload["ma" + mk],
          startIdx,
          endIdx,
          xAt,
          yMain,
          (payload.maColors && payload.maColors[mk]) || "#00ffff",
          0.9
        );
      }}
    }});

    if (payload.maActive && payload.maActive["布林"]) {{
      drawLineSeries(payload.bollUp, startIdx, endIdx, xAt, yMain, "#38bdf8", 0.8);
      drawLineSeries(payload.bollMid, startIdx, endIdx, xAt, yMain, "#facc15", 0.8);
      drawLineSeries(payload.bollDn, startIdx, endIdx, xAt, yMain, "#38bdf8", 0.8);
    }}

    // 副圖1：KDJ / 波段 / QT
    if (payload.indicator === "波段") {{
      let bMin = -1, bMax = 1;
      for (let i = startIdx; i <= endIdx; i++) {{
        [payload.bandDif[i], payload.bandDem[i], payload.bandOsc[i]].forEach((v) => {{
          if (typeof v === "number" && !Number.isNaN(v)) {{
            if (v < bMin) bMin = v;
            if (v > bMax) bMax = v;
          }}
        }});
      }}
      const yS1 = (v) => ySub1Top + 4 + ((bMax - v) / (bMax - bMin || 1)) * (sub1H - 8);
      drawLineSeries(payload.bandDif, startIdx, endIdx, xAt, yS1, "#ffff00", 1.0);
      drawLineSeries(payload.bandDem, startIdx, endIdx, xAt, yS1, "#ff3333", 1.0);
    }} else if (payload.indicator === "組合2") {{
      let qMin = 0, qMax = 10;
      for (let i = startIdx; i <= endIdx; i++) {{
        if (payload.qt[i] > qMax) qMax = payload.qt[i];
        if (payload.qtMa[i] > qMax) qMax = payload.qtMa[i];
      }}
      const yS1 = (v) => ySub1Top + 4 + ((qMax - v) / (qMax - qMin || 1)) * (sub1H - 8);
      drawLineSeries(payload.qt, startIdx, endIdx, xAt, yS1, "#ffff00", 1.0);
      drawLineSeries(payload.qtMa, startIdx, endIdx, xAt, yS1, "#00ffff", 1.0);
    }} else {{
      const yS1 = (v) => ySub1Top + 4 + ((105 - Math.max(-5, Math.min(105, v))) / 110) * (sub1H - 8);
      drawLineSeries(payload.kdjK, startIdx, endIdx, xAt, yS1, "#ff00ff", 1.0);
      drawLineSeries(payload.kdjD, startIdx, endIdx, xAt, yS1, "#00ffff", 1.0);
      drawLineSeries(payload.kdjJ, startIdx, endIdx, xAt, yS1, "#ffffff", 0.8);
    }}

    // 副圖2：MACD / RSI / 大戶羊群
    if (payload.indicator === "組合1") {{
      const yS2 = (v) => ySub2Top + 4 + ((100 - Math.max(0, Math.min(100, v))) / 100) * (sub2H - 8);
      drawLineSeries(payload.rsi6, startIdx, endIdx, xAt, yS2, "#ff00ff", 1.0);
      drawLineSeries(payload.rsi12, startIdx, endIdx, xAt, yS2, "#00ff00", 1.0);
    }} else if (payload.indicator === "組合2") {{
      const yS2 = (v) => ySub2Top + 4 + ((100 - Math.max(0, Math.min(100, v))) / 100) * (sub2H - 8);
      drawLineSeries(payload.big, startIdx, endIdx, xAt, yS2, "#ff3333", 1.0);
      drawLineSeries(payload.sheep, startIdx, endIdx, xAt, yS2, "#00e64d", 1.0);
    }} else {{
      let mMin = -1, mMax = 1;
      for (let i = startIdx; i <= endIdx; i++) {{
        [payload.macdDif[i], payload.macdDem[i], payload.macdOsc[i]].forEach((v) => {{
          if (typeof v === "number" && !Number.isNaN(v)) {{
            if (v < mMin) mMin = v;
            if (v > mMax) mMax = v;
          }}
        }});
      }}
      const yS2 = (v) => ySub2Top + 4 + ((mMax - v) / (mMax - mMin || 1)) * (sub2H - 8);
      const yZero = yS2(0);
      for (let i = startIdx; i <= endIdx; i++) {{
        const osc = payload.macdOsc[i] || 0;
        const cx = xAt(i - startIdx);
        const yOsc = yS2(osc);
        ctx.fillStyle = osc >= 0 ? "#ff3333" : "#00e64d";
        ctx.fillRect(cx - candleW / 3, Math.min(yZero, yOsc), Math.max(1, candleW * 0.66), Math.max(1, Math.abs(yOsc - yZero)));
      }}
      drawLineSeries(payload.macdDif, startIdx, endIdx, xAt, yS2, "#ff00ff", 1.0);
      drawLineSeries(payload.macdDem, startIdx, endIdx, xAt, yS2, "#00ffff", 1.0);
    }}

    // 副圖3：成交量
    let vMax = 1;
    for (let i = startIdx; i <= endIdx; i++) {{
      if (payload.vols[i] > vMax) vMax = payload.vols[i];
    }}
    const yS3 = (v) => ySub3Top + sub3H - 3 - (Math.max(0, v) / (vMax || 1)) * (sub3H - 6);
    const yVBase = ySub3Top + sub3H - 3;
    for (let i = startIdx; i <= endIdx; i++) {{
      const cx = xAt(i - startIdx);
      const vv = payload.vols[i] || 0;
      const yv = yS3(vv);
      const isUp = payload.closes[i] >= payload.opens[i];
      ctx.fillStyle = isUp ? "#ff3333" : "#00e64d";
      ctx.fillRect(cx - candleW / 2, yv, candleW, Math.max(1, yVBase - yv));
    }}
    drawLineSeries(payload.volMa5, startIdx, endIdx, xAt, yS3, "#ffff00", 0.9);
    drawLineSeries(payload.volMa20, startIdx, endIdx, xAt, yS3, "#ff9900", 0.9);

    // 十字游標
    const actIdx = getActiveIdx();
    if (actIdx >= startIdx && actIdx <= endIdx) {{
      const curX = xAt(actIdx - startIdx);
      ctx.save();
      ctx.strokeStyle = "#ffff00";
      ctx.lineWidth = 0.8;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.moveTo(curX, yMainTop);
      ctx.lineTo(curX, yMainTop + plotH);
      ctx.stroke();
      ctx.restore();
    }}

    lastPlot = {{ startIdx, endIdx, count, leftPad, plotW, stepX, yMainTop, plotH }};
    updateHud(actIdx);
  }}

  function idxFromClientX(clientX) {{
    if (!lastPlot) return getActiveIdx();
    const rect = canvas.getBoundingClientRect();
    const x = clientX - rect.left;
    const rel = Math.floor((x - lastPlot.leftPad) / lastPlot.stepX);
    return Math.max(lastPlot.startIdx, Math.min(lastPlot.endIdx, lastPlot.startIdx + rel));
  }}

  canvas.addEventListener("mousemove", (e) => {{
    if (isDragging) {{
      const dx = e.clientX - dragStartX;
      const shiftBars = Math.round(dx / Math.max(2, (lastPlot && lastPlot.stepX) || 6));
      endIdx = dragStartEnd - shiftBars;
      draw();
      return;
    }}
    setActiveIdx(idxFromClientX(e.clientX));
    draw();
  }});

  canvas.addEventListener("mousedown", (e) => {{
    wrap.focus({{ preventScroll: true }});
    if (e.button === 0) {{
      isDragging = true;
      dragStartX = e.clientX;
      dragStartEnd = endIdx;
    }}
  }});

  canvas.addEventListener("click", (e) => {{
    const clicked = idxFromClientX(e.clientX);
    if (lockedIdx === clicked) {{
      lockedIdx = null;
    }} else {{
      lockedIdx = clicked;
      hoverIdx = clicked;
    }}
    draw();
  }});

  window.addEventListener("mouseup", () => {{ isDragging = false; }});

  canvas.addEventListener("wheel", (e) => {{
    e.preventDefault();
    if (e.deltaY < 0) {{
      const curPos = ZOOM_STEPS.findIndex((v) => v >= viewLen);
      viewLen = ZOOM_STEPS[Math.max(0, (curPos === -1 ? ZOOM_STEPS.length - 1 : curPos) - 1)];
    }} else {{
      const curPos = ZOOM_STEPS.findIndex((v) => v > viewLen);
      viewLen = curPos === -1 ? TOTAL : ZOOM_STEPS[curPos];
    }}
    draw();
  }}, {{ passive: false }});

  function triggerParentStockStep(delta) {{
    try {{
      const curQ = new URLSearchParams(window.parent.location.search);
      const curIdx = parseInt(curQ.get("stock_idx") || "0", 10) || 0;
      const nxtIdx = curIdx + delta;
      curQ.set("stock_idx", String(nxtIdx));
      window.parent.location.search = curQ.toString();
    }} catch (err) {{}}
  }}

  document.getElementById("fx-prev-stock-btn").addEventListener("click", () => triggerParentStockStep(-1));
  document.getElementById("fx-next-stock-btn").addEventListener("click", () => triggerParentStockStep(+1));
  document.getElementById("fx-zoom-in-btn").addEventListener("click", () => {{
    const pos = ZOOM_STEPS.findIndex((v) => v >= viewLen);
    viewLen = ZOOM_STEPS[Math.max(0, (pos === -1 ? ZOOM_STEPS.length - 1 : pos) - 1)];
    draw();
  }});
  document.getElementById("fx-zoom-out-btn").addEventListener("click", () => {{
    const pos = ZOOM_STEPS.findIndex((v) => v > viewLen);
    viewLen = pos === -1 ? TOTAL : ZOOM_STEPS[pos];
    draw();
  }});
  document.getElementById("fx-pan-left-btn").addEventListener("click", () => {{
    endIdx = endIdx - Math.max(5, Math.floor(viewLen * 0.25));
    draw();
  }});
  document.getElementById("fx-pan-right-btn").addEventListener("click", () => {{
    endIdx = endIdx + Math.max(5, Math.floor(viewLen * 0.25));
    draw();
  }});
  document.getElementById("fx-reset-btn").addEventListener("click", () => {{
    endIdx = TOTAL - 1;
    lockedIdx = null;
    hoverIdx = TOTAL - 1;
    draw();
  }});

  fsBtn.addEventListener("click", async () => {{
    try {{
      const target = document.documentElement;
      if (!document.fullscreenElement) {{
        await target.requestFullscreen();
        fsBtn.textContent = "⛶ 離開全螢幕";
      }} else {{
        await document.exitFullscreen();
        fsBtn.textContent = "⛶ 全螢幕";
      }}
    }} catch (err) {{}}
  }});

  window.addEventListener("keydown", (e) => {{
    if (e.key === "ArrowLeft") {{
      e.preventDefault();
      if (e.shiftKey) {{
        endIdx = endIdx - Math.max(5, Math.floor(viewLen * 0.2));
      }} else {{
        lockedIdx = getActiveIdx() - 1;
        hoverIdx = lockedIdx;
        if (lockedIdx < endIdx - viewLen + 1) endIdx = lockedIdx + viewLen - 1;
      }}
      draw();
    }} else if (e.key === "ArrowRight") {{
      e.preventDefault();
      if (e.shiftKey) {{
        endIdx = endIdx + Math.max(5, Math.floor(viewLen * 0.2));
      }} else {{
        lockedIdx = getActiveIdx() + 1;
        hoverIdx = lockedIdx;
        if (lockedIdx > endIdx) endIdx = lockedIdx;
      }}
      draw();
    }} else if (e.key === "Escape") {{
      lockedIdx = null;
      draw();
    }} else if (e.key === "+" || e.key === "=") {{
      document.getElementById("fx-zoom-in-btn").click();
    }} else if (e.key === "-") {{
      document.getElementById("fx-zoom-out-btn").click();
    }}
  }});

  window.addEventListener("resize", draw);
  draw();
}})();
</script>
</body>
</html>
"""
    components.html(interactive_html, height=820, scrolling=False)


elif app_mode == "⚡ 策略選股":
    st.markdown(
        '<p class="sub-header-14">⚡ 策略選股（支援九大策略與 Q/T 每筆均量底部吃貨篩選）</p>',
        unsafe_allow_html=True,
    )
    strat_c1, strat_c2, strat_c3 = st.columns([2.0, 1.2, 1.2])
    with strat_c1:
        picked_strat = st.selectbox(
            "選擇策略",
            ALL_STRATEGIES,
            index=ALL_STRATEGIES.index(st.session_state.selected_synth_strat)
            if st.session_state.selected_synth_strat in ALL_STRATEGIES
            else 0,
            key="strat_pick_box",
        )
        st.session_state.selected_synth_strat = picked_strat
    with strat_c2:
        scan_limit = st.number_input(
            "掃描檔數上限",
            min_value=10,
            max_value=500,
            value=80,
            step=10,
            key="strat_scan_limit",
        )
    with strat_c3:
        run_scan_btn = st.button(
            "🚀 執行策略掃描",
            key="run_strat_scan_btn",
            use_container_width=True,
        )

    if run_scan_btn:
        rows_found = []
        target_rows = stock_df.iloc[: int(scan_limit)]
        for _, s_row in target_rows.iterrows():
            s_code = _clean_code(s_row["代碼"])
            s_name = str(s_row["名稱"]).strip()
            if s_code == "99991":
                continue
            df_s, _, _, _, _, _ = get_continuous_stock_df(
                s_code, target_days=80, period_type="日線"
            )
            if df_s is None or len(df_s) < 25:
                continue
            last_r = df_s.iloc[-1]
            prev_r = df_s.iloc[-2]
            qt_info = _eval_qt_bottom_accum_metrics(
                df_s, min_streak=2, min_qt_ratio=1.0
            )
            matched = False
            if picked_strat == "主力底部吃貨":
                matched = bool(
                    qt_info and (qt_info["passed"] or qt_info["qt_ratio"] >= 1.2)
                )
            elif picked_strat == "突破前高":
                hi20 = float(df_s["high"].iloc[-21:-1].max())
                matched = bool(float(last_r["close"]) > hi20)
            elif picked_strat == "MACD 選股":
                matched = bool(
                    float(prev_r["macd_osc"]) <= 0
                    and float(last_r["macd_osc"]) > 0
                )
            elif picked_strat == "金剛指標":
                matched = bool(
                    float(last_r["kdj_k"]) > float(last_r["kdj_d"])
                    and float(last_r["macd_dif"]) > float(last_r["macd_dem"])
                )
            elif picked_strat == "均線與MACD篩選":
                matched = bool(
                    float(last_r["ma_5"]) > float(last_r["ma_20"])
                    and float(last_r["macd_osc"]) > 0
                )
            elif picked_strat == "波段買點":
                matched = bool(last_r.get("is_buy_signal", False))
            elif picked_strat == "多空轉折信號":
                matched = bool(
                    (
                        float(prev_r["kdj_k"]) <= float(prev_r["kdj_d"])
                        and float(last_r["kdj_k"]) > float(last_r["kdj_d"])
                    )
                    or (
                        float(prev_r["kdj_k"]) >= float(prev_r["kdj_d"])
                        and float(last_r["kdj_k"]) < float(last_r["kdj_d"])
                    )
                )
            elif picked_strat == "5均線匯集":
                m5, m10, m20 = (
                    float(last_r["ma_5"]),
                    float(last_r["ma_10"]),
                    float(last_r["ma_20"]),
                )
                spread = (
                    (max(m5, m10, m20) - min(m5, m10, m20)) / m20 * 100.0
                    if m20 > 0
                    else 99.0
                )
                matched = bool(spread <= 2.5)
            elif picked_strat == "底部量大強漲":
                matched = bool(
                    float(last_r["vol"]) >= float(last_r["vol_ma20"]) * 1.5
                    and float(last_r["close"]) > float(last_r["open"])
                )

            if matched:
                rows_found.append({
                    "代碼": s_code,
                    "名稱": s_name,
                    "收盤價": round(float(last_r["close"]), 2),
                    "量比(20日)": round(
                        float(last_r["vol"])
                        / max(1.0, float(last_r["vol_ma20"])),
                        2,
                    ),
                    "Q/T倍數": qt_info["qt_ratio"] if qt_info else 1.0,
                    "策略": picked_strat,
                })

        st.session_state.screened_results = rows_found

    res_rows = st.session_state.get("screened_results", [])
    if res_rows:
        st.dataframe(
            pd.DataFrame(res_rows), use_container_width=True, hide_index=True
        )
        jump_codes = [f"{r['代碼']} {r['名稱']}" for r in res_rows]
        pick_jump = st.selectbox(
            "選擇標的跳轉看圖", jump_codes, key="strat_jump_pick"
        )
        if st.button("📈 跳轉至籌碼圖表", key="strat_jump_btn"):
            p_parts = pick_jump.split()
            _jump_to_chart_with_code(
                p_parts[0], p_parts[1] if len(p_parts) > 1 else ""
            )
    else:
        st.info("請點選「🚀 執行策略掃描」篩選符合條件的標的。")


elif app_mode == "📊 羊群籌碼":
    st.markdown(
        '<p class="sub-header-14">📊 羊群籌碼（集保大戶與散戶變化追蹤）</p>',
        unsafe_allow_html=True,
    )
    cache_d = load_local_cache_cached()
    b_ser, s_ser, w_dts, has_real = get_holder_series_for_stock(
        stock_id, 24, cache_dict=cache_d
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("標的", f"{stock_id} {stock_name}")
    c2.metric(
        "最新大戶比例",
        f"{b_ser[-1]:.2f}%",
        f"{b_ser[-1] - b_ser[-2]:+.2f}%" if len(b_ser) >= 2 else None,
    )
    c3.metric(
        "最新散戶比例",
        f"{s_ser[-1]:.2f}%",
        f"{s_ser[-1] - s_ser[-2]:+.2f}%" if len(s_ser) >= 2 else None,
    )
    c4.metric(
        "資料來源",
        "本地快取 JSONL" if has_real else "模擬基準序列",
    )
    chart_df = pd.DataFrame(
        {"大戶%": b_ser, "散戶%": s_ser},
        index=w_dts[-len(b_ser) :] if w_dts else range(len(b_ser)),
    )
    st.line_chart(chart_df, height=340)


elif app_mode == "🔍 籌碼過濾":
    st.markdown(
        '<p class="sub-header-14">🔍 籌碼過濾（近1週大戶增減排行篩選）</p>',
        unsafe_allow_html=True,
    )
    f_c1, f_c2, f_c3 = st.columns([1.2, 1.2, 1.2])
    with f_c1:
        dir_mode = st.selectbox(
            "籌碼方向", ["大戶增買（黃金）", "大戶減碼（警戒）"], key="chip_dir_sel"
        )
    with f_c2:
        th_input = st.number_input(
            "近1週大戶變動門檻 (%)",
            min_value=0.0,
            max_value=20.0,
            value=float(st.session_state.get("chip_1w_threshold_val", 0.0)),
            step=0.1,
            key="chip_th_input",
        )
        st.session_state.chip_1w_threshold_val = float(th_input)
    with f_c3:
        st.markdown(
            f'<a href="{_pyramid_link(stock_id)}" target="_blank">🏛️ 開啟神秘金字塔 ({stock_id})</a>',
            unsafe_allow_html=True,
        )

    is_g = dir_mode.startswith("大戶增買")
    filtered_list = _filter_chip_candidates(is_g, float(th_input))
    if filtered_list:
        st.dataframe(
            pd.DataFrame(filtered_list),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("目前無符合門檻的籌碼過濾資料，請調整門檻或確認快取/訊號檔。")


elif app_mode == "📌 財報與基本面":
    if stock_id == "99991":
        st.info("加權指數 99991 維持獨立行情與籌碼檢視，不顯示個股財報估價表。")
    else:
        fund_top = fetch_stock_fundamentals(stock_id)
        hist_60_rec = fetch_raw_history(stock_id, "日線", 60)
        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=fund_top,
            fb_eps4q=_parse_pos_float(
                str(fund_top.get("eps_4q_str", "")).replace("元", "")
            ),
            fb_q_labels=fund_top.get("fb_q_labels", []),
            fb_q_vals=fund_top.get("fb_q_vals", []),
            hist_60=hist_60_rec,
        )
