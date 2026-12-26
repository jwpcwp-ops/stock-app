from render_fundamental_tab_stock import render_fundamental_tab_stock
import json
import os
import ssl
import urllib.request
import certifi
import requests
import base64
from datetime import datetime
from bs4 import BeautifulSoup
from io import BytesIO, StringIO
import matplotlib.font_manager as fm
import matplotlib.patheffects as path_effects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

# ---------------------------------------------------------
# 1. 頁面基本設定與常數定義 (極致滿版佈局)
# ---------------------------------------------------------
st.set_page_config(
    page_title="查詢籌碼系統",
    layout="wide",
    initial_sidebar_state="collapsed",
)
from goto_bridge import consume_goto_code

_goto_code = consume_goto_code()
_target_code = _goto_code
if not _target_code:
    _target_code = str(st.query_params.get("stock", "") or "").strip()

if _target_code and st.session_state.get("_last_url_goto") != _target_code:
    st.session_state["app_mode_state"] = "📈 個股籌碼圖表"
    st.session_state["goto_target_code"] = _target_code
    st.session_state["stock_select_version"] = st.session_state.get("stock_select_version", 0) + 1
    st.session_state["_last_url_goto"] = _target_code
    try:
        for _k in ("stock", "goto"):
            if _k in st.query_params:
                del st.query_params[_k]
    except Exception:
        pass
# ---------------------------------------------------------
# 1.1 iPhone / 手機裝置自動偵測（不影響桌機版與 99991 加權指數）
# ---------------------------------------------------------
def _detect_mobile_client() -> bool:
    try:
        qp_m = str(st.query_params.get("mobile", "")).strip().lower()
        if qp_m in ("1", "true", "yes", "iphone"):
            return True
        if qp_m in ("0", "false", "no", "desktop"):
            return False
    except Exception:
        pass
    try:
        hdrs = getattr(st.context, "headers", None) or {}
        ua = str(hdrs.get("User-Agent", "") or hdrs.get("user-agent", "")).lower()
        mobile_tokens = ("iphone", "ipod", "android", "mobile", "webos", "blackberry")
        if any(tok in ua for tok in mobile_tokens) and "ipad" not in ua:
            return True
    except Exception:
        pass
    return False

IS_MOBILE_UI = _detect_mobile_client()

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

FEIHU_BAR_STEPS = [ 50, 100, 150, 200, 250, 300, 500, 900]#擴大範圍天數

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

# 指標組合選單：波段、組合、組合1、組合2、組合3
INDICATOR_BUTTONS = ["波段", "組合", "組合1", "組合2", "組合3"]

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

# ---------------------------------------------------------
# 2. 注入自訂 CSS（鎖定單屏高度、消除右側多餘滑動空間）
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
            padding-top: 1.65rem !important;
            padding-bottom: 0.0rem !important;
            padding-left: 0.22rem !important;
            padding-right: 0.22rem !important;
            max-width: 100% !important;
            height: 100vh !important;
            max-height: 100vh !important;
            overflow: hidden !important;
        }
        /* iPhone 專屬：第1列保留 Streamlit 官方選單列，第2列為功能列1，第3列為功能列2，上下徹底分離不重疊 */
        @media (max-width: 820px) {
            header[data-testid="stHeader"] {
                position: fixed !important;
                top: 0 !important;
                left: 0 !important;
                right: 0 !important;
                height: 2.55rem !important;
                min-height: 2.55rem !important;
                background-color: #0e1117 !important;
                border-bottom: 1px solid #262730 !important;
                z-index: 1000020 !important;
            }
            .block-container {
                padding-top: 2.75rem !important;
                padding-left: 0.16rem !important;
                padding-right: 0.16rem !important;
            }
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor),
            div[data-testid="stHorizontalBlock"]:has(.iphone-row2-anchor) {
                display: flex !important;
                flex-direction: row !important;
                flex-wrap: nowrap !important;
                align-items: center !important;
                gap: 4px !important;
                margin-bottom: 4px !important;
                position: relative !important;
                z-index: 10 !important;
            }
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) > div,
            div[data-testid="stHorizontalBlock"]:has(.iphone-row2-anchor) > div {
                min-width: 0 !important;
                padding: 0 !important;
            }
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) button,
            div[data-testid="stHorizontalBlock"]:has(.iphone-row2-anchor) button,
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-baseweb="select"],
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-baseweb="select"] > div {
                height: 32px !important;
                min-height: 32px !important;
                font-size: 12.5px !important;
                font-weight: 800 !important;
                padding: 0 5px !important;
                border-radius: 6px !important;
                white-space: nowrap !important;
            }
            /* iPhone 股票選單放大可點擊與搜尋輸入區域，解決無法輸入/選擇個股問題 */
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-baseweb="select"] input {
                font-size: 16px !important;
                min-width: 48px !important;
                color: #ffffff !important;
            }
            div[data-testid="stPopoverBody"] ul[role="listbox"] li {
                min-height: 36px !important;
                font-size: 14px !important;
                padding: 6px 10px !important;
            }
        }
        /* iPhone Popover 內部的 selectbox 需恢復正常高度與清晰字色，避免被外層工具列 button 高度規則壓扁 */
        div[data-testid="stPopoverBody"] [data-baseweb="select"],
        div[data-testid="stPopoverBody"] [data-baseweb="select"] > div {
            height: 38px !important;
            min-height: 38px !important;
            font-size: 14px !important;
            line-height: 1.35 !important;
            color: #ffffff !important;
        }
        div[data-testid="stPopoverBody"] input {
            font-size: 16px !important;
            min-height: 36px !important;
            color: #ffffff !important;
        }
        div[data-testid="stPopoverBody"] button {
            height: 34px !important;
            min-height: 34px !important;
            font-size: 13px !important;
        }
        /* 手機直向/橫向自適應一屏完整顯示（上端3行：官方列+兩排工具列 + 4格圖表不截切） */
        @media (max-width: 1024px), (max-height: 560px) {
            html, body, [data-testid="stAppViewContainer"], .main, .block-container {
                height: 100dvh !important;
                max-height: 100dvh !important;
                overflow: hidden !important;
                padding-top: 2.75rem !important;
                padding-left: 0.14rem !important;
                padding-right: 0.14rem !important;
            }
            [data-testid="stHorizontalBlock"] {
                flex-wrap: nowrap !important;
                gap: 1px !important;
                margin-bottom: 1px !important;
                min-height: 17px !important;
            }
            [data-testid="stHorizontalBlock"] > div[data-testid="column"],
            [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
                min-width: 0 !important;
                flex-shrink: 1 !important;
            }
            .stButton button,
            div[data-testid="stHorizontalBlock"] > div > div > .stButton > button {
                height: 17px !important;
                min-height: 17px !important;
                line-height: 15px !important;
                font-size: 7.5px !important;
                padding: 0px 1px !important;
            }
            [data-testid="stSelectbox"] div[data-baseweb="select"],
            [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
                min-height: 17px !important;
                height: 17px !important;
                font-size: 8px !important;
                padding-left: 2px !important;
                padding-right: 2px !important;
            }
            div[data-testid="stPills"],
            div[data-testid="stPills"] button {
                min-height: 17px !important;
                height: 17px !important;
                line-height: 15px !important;
                font-size: 7.5px !important;
                padding: 0px 1px !important;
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

# （中間 3. 字型、4. 股票清單、5. 快取/行情/基本面、6. 策略選股函式與原檔完全相同，以下接續 7. Session State 與頂部導航列）

# ---------------------------------------------------------
# 7. Session State 初始化與換股/鍵盤橋接輔助
# ---------------------------------------------------------
DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 80 if IS_MOBILE_UI else 100,
    "mobile_k_inited": IS_MOBILE_UI,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 20,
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

def mount_keyboard_and_auto_flip(total_count: int, auto_active: bool, interval_sec: int, is_mobile_ui: bool = False):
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
          const isMobileUi = {str(bool(is_mobile_ui)).lower()};
          if (window.__fxAutoFlipTimer) {{
            clearInterval(window.__fxAutoFlipTimer);
            window.__fxAutoFlipTimer = null;
          }}
          if (isMobileUi) {{
            return;
          }}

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
              clickNativeBtn("上一檔");
            }} else if (e.key === "PageDown" || e.key === "ArrowDown") {{
              e.preventDefault();
              e.stopPropagation();
              clickNativeBtn("下一檔");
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

          if (autoActive) {{
            window.__fxAutoFlipTimer = setInterval(function() {{
              clickNativeBtn("下一檔");
            }}, intervalMs);
          }}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )

# ---------------------------------------------------------
# 8. 頂部導航列（iPhone 精簡頂部列 vs 桌機原版佈局）
# ---------------------------------------------------------
# 防呆：若第 4 節股票清單尚未載入，先補齊預設值避免 NameError
if "ID_TO_NAME" not in globals():
    ID_TO_NAME = {"99991": "加權指數"}

if "stock_options" not in globals() or not stock_options:
    stock_options = [f"99991 {ID_TO_NAME.get('99991', '加權指數')}"]

if "find_stock_index_by_code" not in globals():
    def find_stock_index_by_code(code: str) -> int:
        target = str(code or "").strip()
        for idx, opt in enumerate(stock_options):
            head = opt.split()[0].strip() if opt.split() else opt.strip()
            if head == target:
                return idx
        return -1

AUTO_FLIP_SECONDS = 15 #更新秒數數據
flip_on = bool(st.session_state.auto_flip_active)

if IS_MOBILE_UI:
    # === iPhone 第一排（移除翻閱 Popover，只保留股票選單、週期、功能切換） ===
    m_row1 = st.columns([0.001, 2.35, 0.92, 1.15], gap="small")
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor" style="display:none;"></span>', unsafe_allow_html=True)

    with m_row1[1]:
        if st.session_state.selected_index >= len(stock_options):
            st.session_state.selected_index = 0
        mobile_stock_opts = list(stock_options)
        twii_opt_label = next(
            (o for o in mobile_stock_opts if (o.split()[0].strip() if o.split() else "") == "99991"),
            None,
        )
        if twii_opt_label is None:
            twii_opt_label = f"99991 {ID_TO_NAME.get('99991', '加權指數')}"
            mobile_stock_opts.insert(0, twii_opt_label)

        cur_idx_m = int(st.session_state.get("selected_index", 0))
        cur_opt_raw = (
            stock_options[cur_idx_m]
            if 0 <= cur_idx_m < len(stock_options)
            else mobile_stock_opts[0]
        )
        cur_code_m = cur_opt_raw.split()[0].strip() if cur_opt_raw.split() else cur_opt_raw.strip()
        if cur_code_m == "99991":
            cur_opt_m = twii_opt_label
        elif cur_opt_raw in mobile_stock_opts:
            cur_opt_m = cur_opt_raw
        else:
            mobile_stock_opts.insert(0, cur_opt_raw)
            cur_opt_m = cur_opt_raw

        m_box_idx = mobile_stock_opts.index(cur_opt_m) if cur_opt_m in mobile_stock_opts else 0

        def _on_mobile_stock_change():
            picked_val = st.session_state.get(
                f"m_stock_selectbox_{st.session_state.stock_select_version}"
            )
            if not picked_val:
                return
            p_code = picked_val.split()[0].strip() if picked_val.split() else picked_val.strip()
            if p_code == "99991":
                idx_99991 = find_stock_index_by_code("99991")
                st.session_state.selected_index = idx_99991 if idx_99991 != -1 else 0
            else:
                hit_i = find_stock_index_by_code(p_code)
                if hit_i != -1:
                    st.session_state.selected_index = hit_i
                elif picked_val in stock_options:
                    st.session_state.selected_index = stock_options.index(picked_val)
                else:
                    stock_options.insert(0, picked_val)
                    st.session_state.selected_index = 0
            st.session_state.k_pan_offset = 0
            try:
                st.query_params["stock_idx"] = str(st.session_state.selected_index)
            except Exception:
                pass

        selected_stock = st.selectbox(
            "股票選單",
            mobile_stock_opts,
            index=m_box_idx,
            label_visibility="collapsed",
            key=f"m_stock_selectbox_{st.session_state.stock_select_version}",
            on_change=_on_mobile_stock_change,
        )
        stock_parts = selected_stock.split()
        stock_id = stock_parts[0]
        stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

    with m_row1[2]:
        actual_chart_period = st.selectbox(
            "週期",
            ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0,
            label_visibility="collapsed",
            key="select_period_dropdown_top",
        )

    with m_row1[3]:
        mode_short_map = {
            "📈 個股籌碼圖表": "📈 K線圖",
            "⚡ 9大策略選股": "⚡ 策略",
            "📋 大戶總表": "📋 明細",
            "📊 基本面與圖表": "📊 基本面",
        }
        cur_m_lbl = mode_short_map.get(st.session_state.app_mode_state, "📈 K線圖")
        with st.popover(cur_m_lbl, use_container_width=True):
            for nav_label, target_mode, m_nav_key in [
                ("📈 K 線 圖", "📈 個股籌碼圖表", "m_go_chart"),
                ("⚡ 選股策略", "⚡ 9大策略選股", "m_go_strat"),
                ("📋 大戶明細", "📋 大戶總表", "m_go_table"),
                ("📊 基本面", "📊 基本面與圖表", "m_go_fund"),
            ]:
                if st.button(nav_label, key=m_nav_key, use_container_width=True):
                    st.session_state.app_mode_state = target_mode
                    st.rerun()
else:
    # === 桌機原版頂部導航列（完全保持原樣） ===
    top_cols = st.columns([1.85, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30])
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
        if st.button("上一檔", key="top_pgup_btn", use_container_width=True, help=""):
            st.session_state.auto_flip_active = False
            step_stock_index(-1, len(stock_options))

    with top_cols[2]:
        if st.button("下一檔", key="top_pgdn_btn", use_container_width=True, help=""):
            step_stock_index(+1, len(stock_options))

    with top_cols[3]:
        flip_label = f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱"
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
            key="select_period_dropdown_top",
        )

    nav_items = [
        ("📈 K 線 圖", "📈 個股籌碼圖表", "top_go_chart", 5),
        ("⚡ 選股策略", "⚡ 9大策略選股", "top_go_strat", 6),
        ("📋 大戶明細", "📋 大戶總表", "top_go_table", 7),
        ("📊 基本面", "📊 基本面與圖表", "top_go_fund", 8),
    ]
    for nav_label, target_mode, nav_key, col_idx in nav_items:
        with top_cols[col_idx]:
            if st.button(nav_label, use_container_width=True, key=nav_key):
                st.session_state.auto_flip_active = False
                st.session_state.app_mode_state = target_mode
                st.rerun()

st.session_state.auto_flip_interval = AUTO_FLIP_SECONDS
mount_keyboard_and_auto_flip(
    len(stock_options),
    st.session_state.auto_flip_active,
    st.session_state.auto_flip_interval,
    is_mobile_ui=IS_MOBILE_UI,
)