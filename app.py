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
try:
    from goto_bridge import consume_goto_code
except Exception:
    def consume_goto_code():
        return ""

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
            div[data-baseweb="popover"] ul[role="listbox"] li {
                min-height: 36px !important;
                font-size: 14px !important;
                padding: 6px 10px !important;
            }
        }
        @media (max-width: 820px) {
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-testid="stSelectbox"] div[data-baseweb="select"],
            div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
                height: 32px !important;
                min-height: 32px !important;
                font-size: 12px !important;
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

# ---------------------------------------------------------
# 3. 字型與通用輔助函式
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
    return "".join(str(c).replace("\n", "").replace("\r", "").split())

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



from pathlib import Path
import re

def _norm_code_eps(code: str) -> str:
    s = str(code or "").strip().upper().removeprefix("TW")
    s = re.sub(r"\.0+$", "", s).strip()
    return s.zfill(4) if s.isdigit() else s

def _parse_eps_num(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("，", "").strip()
    if not s or s.lower() in {"nan", "none", "null", "-", "--", "n/a"}:
        return None
    try:
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None

@st.cache_data(ttl=300)
def load_eps_gt1_meta():
    base_dir = Path(__file__).resolve().parent
    eps_codes = set()
    color_map = {}

    # 1. 優先讀 data/基本面與估價總表.csv（抓 代碼 與最新年度 稀釋EPS_Y1_* > 1）
    csv_candidates = [
        base_dir / "data" / "基本面與估價總表.csv",
        base_dir / "股票應用程式" / "資料" / "基本面與估價總表.csv",
    ]
    loaded_from_csv = False
    for csv_path in csv_candidates:
        if not csv_path.is_file():
            continue
        df_eps = None
        for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
            try:
                df_eps = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding=enc)
                if df_eps is not None and not df_eps.empty:
                    break
            except Exception:
                df_eps = None
        if df_eps is None or df_eps.empty:
            continue

        df_eps.columns = [str(c).replace("\r", "").replace("\n", "").strip() for c in df_eps.columns]
        code_col = next((c for c in df_eps.columns if "代碼" in c or "代號" in c), None)
        eps_y1_cols = sorted(
            [c for c in df_eps.columns if re.match(r"^稀釋EPS_Y1_\d{4}$", c)],
            reverse=True,
        ) 
        if code_col and eps_y1_cols:
            latest_eps_col = eps_y1_cols[0]
            for _, row in df_eps.iterrows():
                code_norm = _norm_code_eps(row.get(code_col, ""))
                eps_val = _parse_eps_num(row.get(latest_eps_col, ""))
                if code_norm and eps_val is not None and eps_val > 1.0:
                    eps_codes.add(code_norm)
                    loaded_from_csv = True

    # 2. 缺檔或抓不到才退回 data/eps_gt1_codes.json
    if not loaded_from_csv:
        for p in (base_dir / "data" / "eps_gt1_codes.json", base_dir / "eps_gt1_codes.json"):
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8-sig"))
                    if isinstance(raw, list):
                        eps_codes = {_norm_code_eps(x) for x in raw if str(x).strip()}
                        break
                except Exception:
                    pass

    # 3. 色票讀 data/stock_colors.json
    for p in (
        base_dir / "data" / "stock_colors.json",
        base_dir / "stock_colors.json",
        base_dir / "data" / "stock_text_colors.json",
    ):
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    color_map = {_norm_code_eps(k): str(v).strip() for k, v in raw.items()}
                    break
            except Exception:
                pass

    return eps_codes, color_map

def get_eps_gt1_badge(code: str, eps_codes: set, color_map: dict):
    norm = _norm_code_eps(code)
    is_gt1 = norm in eps_codes
    text_color = color_map.get(norm) or ("#F5D061" if is_gt1 else "#E6EDF3")
    glow_yellow = "#FFFF00"

    if is_gt1:
        badge_html = (
            f'<span style="display:inline-flex;align-items:center;justify-content:center;'
            f'width:100%;height:100%;padding:0 10px;box-sizing:border-box;'
            f'font-size:13.5px;font-weight:900;letter-spacing:0.5px;white-space:nowrap;'
            f'color:{glow_yellow};'
            f'text-shadow:0 0 8px rgba(255,255,0,0.95),0 0 18px rgba(250,204,21,0.75);">'
            f' 稀 釋 EPS &gt; 1 元</span>'
        )
    else:
        badge_html = ""

    return {"is_gt1": is_gt1, "text_color": text_color, "badge_html": badge_html}
# ---------------------------------------------------------
# 4. 股票清單與導航輔助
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
_goto_code = str(st.session_state.get("goto_target_code") or "").strip()
if _goto_code:
    for _i, _opt in enumerate(stock_options):
        _opt_code = str(_opt).split()[0].strip()
        if _opt_code == _goto_code or _opt_code.lstrip("0") == _goto_code.lstrip("0"):
            st.session_state["selected_index"] = _i
            st.session_state["stock_select_version"] = st.session_state.get("stock_select_version", 0) + 1
            st.session_state["goto_target_code"] = ""
            break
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
# 5. 本地快取、行情抓取與基本面查詢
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
        "周": ("1wk", "max", 1, fetch_len),
        "月線": ("1mo", "max", 1, fetch_len),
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

    if period_type in ["日線", "日"] and not df_yf.empty:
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
        tx_raw = row["tx_count"] if "tx_count" in row.index else (row["trades"] if "trades" in row.index else None)
        try:
            tx_val = float(tx_raw) if tx_raw is not None and pd.notna(tx_raw) and float(tx_raw) > 0 else np.nan
        except Exception:
            tx_val = np.nan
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
    """
    抓取證交所 (TWSE) 每日收盤後公布的本益比資料（BWIBBU 歷日 / BWIBBU_ALL / BWIBBU_d），
    篩選有效正數本益比（> 0），取最新 window（預設 60）個有效交易日算平均。
    若有效筆數 < window，不寫死固定數值，回傳資料不足 60 日與財務/虧損缺值提示。
    加權指數（99991）維持獨立，不納入此邏輯。
    """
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
    valid_series = [(d_k, records_by_date[d_k]) for d_k in sorted_dates if records_by_date[d_k] > 0]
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
    res["detail_note"] = f"依證交所每日收盤本益比近 {window} 筆有效資料滾動平均（截至 {res['as_of_date']}）。"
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
        cleaned = [str(c).replace("\u3000", "").strip() for c in r_cells if str(c).strip() != ""]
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


def cap_growth_rate_30(growth_pct, cap=30.0):
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(float(growth_pct), float(cap)))


def calc_rolling_roe_pct(quarterly_net_income, quarterly_equity):
    if not quarterly_net_income or not quarterly_equity:
        return None
    q_ni = [float(x) for x in quarterly_net_income[-4:] if x is not None and np.isfinite(x)]
    q_eq = [float(x) for x in quarterly_equity[-4:] if x is not None and np.isfinite(x)]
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
        return [float(v) if (v is not None and np.isfinite(v)) else 0.0 for v in vals]
    return [float(v) for v in fallback_vals]



import urllib3 as _urllib3_fubon
_urllib3_fubon.disable_warnings(_urllib3_fubon.exceptions.InsecureRequestWarning)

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

import glob
import re
from pathlib import Path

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
    if not s or s.lower() in {"nan", "none", "null", "n/a", "na", "-", "--", "---", "無", "無資料"}:
        return None
    # 處理括號負數、百分比符號、千分位逗號、全形減號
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

    # 清理欄名前後空白與換行
    df_v.columns = [str(c).replace("\r", "").replace("\n", "").strip() for c in df_v.columns]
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

        pe60_val = _clean_csv_numeric_cell(row.get(pe60_col), allow_negative=False) if pe60_col else None
        pe60 = pe60_val if (pe60_val is not None and pe60_val > 0) else None

        yld_val = _clean_csv_numeric_cell(row.get(yield_col), allow_negative=False) if yield_col else None
        yld_pct = yld_val if (yld_val is not None and 0.0 <= yld_val <= 100.0) else None

        yr_order = []
        for y_str, _ in (div_cols or eps_cols):
            if y_str not in yr_order:
                yr_order.append(y_str)
        while len(yr_order) < 5:
            next_y = str(int(yr_order[-1]) - 1) if yr_order else str(datetime.today().year - 1)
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
            "pe_end_date": str(row.get(end_date_col, "")).strip() if end_date_col else "",
            "data_status": str(row.get(status_col, "")).strip() if status_col else "",
            "update_time": str(row.get(upd_time_col, "")).strip() if upd_time_col else "",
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
        q_cands = [sp.get_text(strip=True) for sp in spans1 if sp.get_text(strip=True).endswith("Q")]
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
                    # 無條件捨去至小數點後 2 位（不四捨五入，例如 25.1235 -> 25.12）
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
        "eps_4q_sum": None,
    }

MARKET_VAL_CSV_REL_PARTS = ("data", "大盤估值基準.csv")


def _resolve_market_valuation_csv_path():
    repo_root = Path(__file__).resolve().parent
    candidates = [
        repo_root.joinpath(*MARKET_VAL_CSV_REL_PARTS),
        repo_root / "大盤估值基準.csv",
        Path.cwd().joinpath(*MARKET_VAL_CSV_REL_PARTS),
        Path.cwd() / "stock-app" / "data" / "大盤估值基準.csv",
        Path.cwd() / "大盤估值基準.csv",
    ]
    if repo_root.name.lower() == "stock-app":
        candidates.insert(0, repo_root / "data" / "大盤估值基準.csv")
    else:
        candidates.insert(1, repo_root / "stock-app" / "data" / "大盤估值基準.csv")

    for p in candidates:
        try:
            if p.is_file():
                return str(p)
        except Exception:
            continue

    for root_dir in [repo_root, Path.cwd()]:
        try:
            for found in root_dir.rglob("大盤估值基準.csv"):
                if found.is_file():
                    return str(found)
        except Exception:
            continue
    return None


@st.cache_data(ttl=600, show_spinner=False)
def load_market_valuation_benchmark_csv():
    csv_path = _resolve_market_valuation_csv_path()
    if not csv_path:
        return None

    df_m = None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_m = pd.read_csv(csv_path, encoding=enc, dtype=str, keep_default_na=False)
            if df_m is not None and not df_m.empty:
                break
        except Exception:
            df_m = None

    if df_m is None or df_m.empty:
        return None

    df_m.columns = [str(c).replace("\r", "").replace("\n", "").strip() for c in df_m.columns]
    norm_cols = {"".join(str(c).split()): c for c in df_m.columns}

    # 優先取最新一列（若有多列則依日期排序）
    date_col = next((norm_cols[k] for k in norm_cols if "日期" in k), None)
    row = df_m.iloc[-1]
    if date_col:
        try:
            df_tmp = df_m.copy()
            df_tmp["_dt"] = pd.to_datetime(df_tmp[date_col], errors="coerce")
            if df_tmp["_dt"].notna().any():
                row = df_tmp.sort_values("_dt").iloc[-1]
        except Exception:
            pass

    cap_t_col = next((norm_cols[k] for k in norm_cols if "基準市值_兆" in k or "基準市值" in k), None)
    cap_100m_col = next((norm_cols[k] for k in norm_cols if "市值_億元" in k), None)
    pts_col = next((norm_cols[k] for k in norm_cols if "基準點位" in k), None)
    profit_col = next((norm_cols[k] for k in norm_cols if "全年淨利預估_兆" in k or "淨利預估" in k), None)
    src_col = next((norm_cols[k] for k in norm_cols if "資料來源" in k), None)
    upd_col = next((norm_cols[k] for k in norm_cols if "更新時間" in k), None)

    base_cap_t = _clean_csv_numeric_cell(row.get(cap_t_col), allow_negative=False) if cap_t_col else None
    if (base_cap_t is None or base_cap_t <= 0) and cap_100m_col:
        cap_100m = _clean_csv_numeric_cell(row.get(cap_100m_col), allow_negative=False)
        if cap_100m is not None and cap_100m > 0:
            base_cap_t = round(cap_100m / 10000.0, 4)

    base_pts = _clean_csv_numeric_cell(row.get(pts_col), allow_negative=False) if pts_col else None
    est_profit_t = _clean_csv_numeric_cell(row.get(profit_col), allow_negative=False) if profit_col else None

    date_str = str(row.get(date_col, "")).strip().replace("-", "/") if date_col else ""
    src_str = str(row.get(src_col, "")).strip() if src_col else ""
    upd_str = str(row.get(upd_col, "")).strip() if upd_col else ""

    if (base_cap_t is None or base_cap_t <= 0) and (base_pts is None or base_pts <= 0) and (est_profit_t is None or est_profit_t <= 0):
        return None

    return {
        "csv_path": csv_path,
        "date": date_str,
        "base_cap_t": float(base_cap_t) if (base_cap_t and base_cap_t > 0) else None,
        "base_idx_pts": float(base_pts) if (base_pts and base_pts > 0) else None,
        "est_profit_t": float(est_profit_t) if (est_profit_t and est_profit_t > 0) else None,
        "source": src_str,
        "updated_at": upd_str,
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
            else _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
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

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"

    yield_disp = tab4_fund.get("yield_str", "--")
    if (not yield_disp or yield_disp == "--") and _csv_val is not None and _csv_val.get("yield_pct") is not None:
        yield_disp = f"{float(_csv_val['yield_pct']):.2f}%"

    avg_pe_60d = None
    base_date_str = datetime.today().strftime("%m/%d")
    if hist_60:
        raw_d = str(hist_60[-1].get("date", "")).split(" ")[0]
        if raw_d:
            base_date_str = raw_d[-5:] if len(raw_d) >= 5 else raw_d

    if _csv_val is not None and _csv_val.get("pe_60d") is not None and float(_csv_val["pe_60d"]) > 0:
        avg_pe_60d = float(_csv_val["pe_60d"])
        if _csv_val.get("pe_end_date"):
            raw_csv_d = str(_csv_val["pe_end_date"]).strip().split(" ")[0]
            base_date_str = raw_csv_d[-5:] if len(raw_csv_d) >= 5 else raw_csv_d
    else:
        twse_60d = fetch_twse_60d_rolling_pe(stock_id, window=60)
        avg_pe_60d = twse_60d["rolling_pe"] if twse_60d.get("is_sufficient") else None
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
        _clean_num_fubon(_eymap[y])
        for y in yr_cols
        if y in _eymap
    ]
    _e0_top = _csv_eps_ordered[0] if len(_csv_eps_ordered) >= 1 else (_clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else 0.0)
    _e1_top = _csv_eps_ordered[1] if len(_csv_eps_ordered) >= 2 else (_clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else 0.0)
    _eps_growth_top = round(((_e0_top - _e1_top) / abs(_e1_top)) * 100.0, 2) if _e1_top != 0 else 0.0
    _eps_4q_top = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else _e0_top
    est_future_eps_val = round(_eps_4q_top * (1.0 + _eps_growth_top / 100.0), 2) if _eps_4q_top > 0 else None
    est_future_eps_card_disp = f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"

    if est_future_eps_val is not None and est_future_eps_val > 0 and avg_pe_60d and avg_pe_60d > 0:
        r_p_special = int(round(est_future_eps_val * pe_0618))
        r_p_cheap = int(round(est_future_eps_val * pe_0800))
        r_p_fair = int(round(est_future_eps_val * pe_1000))
        r_p_exp = int(round(est_future_eps_val * pe_1200))
        r_p_crazy = int(round(est_future_eps_val * pe_1382))
        r_pr_cells = [f"{r_p_special}", f"{r_p_cheap}", f"{r_p_fair}", f"{r_p_exp}", f"{r_p_crazy}"]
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
        r_tier_info = {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
        r_gap_str = "--"

    if IS_MOBILE_UI:
        mobile_dual_pe_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  :root {{
    --bg-card: #ffffff;
    --border-soft: #cbd5e1;
    --border-grid: #d9e1ec;
    --text-main: #1e293b;
    --accent-blue: #1d6fd8;
    --accent-pink: #d91b8d;
    --highlight-yellow: #ffff00;
    --badge-amber: #b47b00;
    --row-tint-blue: #eef3fb;
    --row-tint-peach: #fcece2;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 4px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
    background-color: transparent;
    color: var(--text-main);
  }}
  .mobile-tab-bar {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 5px;
    margin-bottom: 6px;
  }}
  .mobile-tab-btn {{
    border: 1px solid #94a3b8;
    background: #f8fafc;
    color: #0f172a;
    padding: 5px 4px;
    border-radius: 6px;
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
    line-height: 1.2;
  }}
  .mobile-tab-btn.active {{
    background: var(--accent-blue);
    border-color: var(--accent-blue);
    color: #ffffff;
  }}
  .valuation-wrapper {{
    width: 100%;
    display: grid;
    grid-template-columns: 1fr;
    gap: 7px;
    border-bottom: 2px solid #1b36ff;
    padding-bottom: 5px;
  }}
  .valuation-card {{
    background: var(--bg-card);
    border: 1px solid var(--border-soft);
    border-radius: 6px;
    padding: 5px 6px;
    min-width: 0;
  }}
  .valuation-card.mobile-hidden {{
    display: none;
  }}
  .card-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 4px;
    margin-bottom: 4px;
    flex-wrap: nowrap;
  }}
  .card-title {{
    margin: 0;
    font-size: 12.5px;
    font-weight: 800;
    color: var(--accent-blue);
    line-height: 1.25;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .card-title .pink {{
    color: var(--accent-pink);
  }}
  .status-badge {{
    background: var(--badge-amber);
    color: #ffffff;
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 3px;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .val-table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    font-size: 10.5px;
    text-align: center;
  }}
  .val-table th,
  .val-table td {{
    border: 1px solid var(--border-grid);
    padding: 3px 1px;
    line-height: 1.15;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .row-header-blue td {{
    background: var(--row-tint-blue);
    font-weight: 700;
  }}
  .row-peach td {{
    background: var(--row-tint-peach);
  }}
  .hl-yellow {{
    background: var(--highlight-yellow) !important;
    font-weight: 800;
    color: #000000;
  }}
  .txt-blue {{
    color: var(--accent-blue);
    font-weight: 700;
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
    <article class="valuation-card" data-table-key="known">
      <div class="card-header">
        <h2 class="card-title">近4季EPS*<span class="pink">滾動式</span>本益比(已知)</h2>
        <span class="status-badge" style="background-color:{tier_info["color"]};">{tier_info["tier"]} | 距便宜 {gap_str}</span>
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
            <td class="hl-yellow">{latest_q_label}</td>
            <td>近4季EPS</td>
            <td class="hl-yellow">{eps4q_disp}</td>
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

    <article class="valuation-card" data-table-key="forecast">
      <div class="card-header">
        <h2 class="card-title">股東權益ROE<span class="pink">滾動式</span>預估EPS(下季)</h2>
        <span class="status-badge" style="background-color:{r_tier_info["color"]};">{r_tier_info["tier"]} | 距便宜 {r_gap_str}</span>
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
            <td class="hl-yellow">{latest_q_label}</td>
            <td>預估未來EPS</td>
            <td class="hl-yellow">{est_future_eps_card_disp}</td>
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
            <td>{r_pr_cells[0]}</td>
            <td>{r_pr_cells[1]}</td>
            <td>{r_pr_cells[2]}</td>
            <td>{r_pr_cells[3]}</td>
            <td>{r_pr_cells[4]}</td>
          </tr>
        </tbody>
      </table>
    </article>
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
        components.html(mobile_dual_pe_html, height=445, scrolling=False)
        _csv_resolved = _resolve_fund_val_csv_path()
        src_label = "基本面與估價總表.csv" if _csv_val is not None else "富邦證券單季損益表"
        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        csv_note_html = "" if _csv_resolved else '　<span style="color:#fbbf24;">（未找到 股票應用程式/資料/基本面與估價總表.csv，已自動改用即時/備援資料）</span>'
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：{src_label}　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a>{csv_note_html}</div>',
            unsafe_allow_html=True,
        )
        return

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
            <div>近4季EPS*<span>滾動式</span>本益比(已知)</div>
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
            <div>股東權益ROE<span>滾動式</span>預估EPS(下季)</div>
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
        src_label = "基本面與估價總表.csv" if _csv_val is not None else "富邦證券單季損益表"
        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        csv_note_html = "" if _csv_resolved else '　<span style="color:#fbbf24;">（未找到 股票應用程式/資料/基本面與估價總表.csv，已自動改用即時/備援資料）</span>'
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：{src_label}　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a>{csv_note_html}</div>',
            unsafe_allow_html=True,
        )

        q_vals_show = zcq_data.get("eps") if zcq_data.get("eps") else fb_q_vals
        q_lbls_show = zcq_data.get("periods") if zcq_data.get("periods") else fb_q_labels
        if q_vals_show:
            tail_n = min(6, len(q_vals_show))
            show_v = list(reversed(q_vals_show[-tail_n:]))
            show_l = (
                list(reversed(q_lbls_show[-tail_n:]))
                if q_lbls_show and len(q_lbls_show) >= tail_n
                else [f"近第{i+1}季" for i in range(tail_n)]
            )
            q_df = pd.DataFrame([
                dict(zip(show_l, [f"{v:.2f}" if v is not None else "--" for v in show_v]))
            ])
            q_df["近4季合計"] = eps4q_disp
            with st.expander(f"📋 展開查看近4季單季 EPS 明細（合計：{eps4q_disp}）", expanded=False):
                st.dataframe(q_df, use_container_width=True, hide_index=True)

        q_top_default = [
            _p8[i] if i < len(_p8) else fallback_q
            for i, fallback_q in enumerate(["2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q"])
        ]
        q_bot_default = [
            _p8[4 + i] if (4 + i) < len(_p8) else fallback_q
            for i, fallback_q in enumerate(["2025.2Q", "2025.1Q", "2024.4Q", "2024.3Q"])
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
                r_pct = round((s_ni4 / avg_eq4) * 100.0, 2) if avg_eq4 != 0 else 0.0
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
                div_vals_5y.append(f"{_trunc_2dec(_clean_num_fubon(_dmap[y])):.2f}")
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
                ((valid_eps_pair[0] - valid_eps_pair[1]) / abs(valid_eps_pair[1])) * 100.0, 2
            )
            eps_growth_disp = f"{eps_growth_num:.2f}%"
        else:
            eps_growth_num = 0.0
            eps_growth_disp = "--"

        eps_4q_curr = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else (valid_eps_pair[0] if valid_eps_pair else 0.0)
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
    <div style="border-top:2px solid #60a5fa;padding:4px 6px;background:#ffffff;text-align:center;">
      <div style="font-size:11px;font-weight:800;color:#0f172a;text-align:left;margin-bottom:2px;">圖1（ROE 試算對照參考）</div>
      <img src="data:image/png;base64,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" alt="圖1" style="width:100%;height:auto;display:block;border:1px solid #cbd5e1;border-radius:3px;" />
    </div>
  </div>
</body>
</html>
"""
        components.html(fig1_roe_html, height=640, scrolling=True)

    with main_right:
        st.markdown(
            f'<p class="sub-header-14" style="margin-top:0px !important;">📊 擴充分析區（富邦單季財報）｜ [{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )
        raw_p = zcq_data.get("periods") or []
        if raw_p:
            show_cnt = min(6, len(raw_p))
            quarters = raw_p[-show_cnt:]
            gm_vals = _series_with_fallback((zcq_data.get("gm_pct") or [])[-show_cnt:], [15.2, 16.5, 18.0, 17.2, 19.1, 20.0][-show_cnt:])
            om_vals = _series_with_fallback((zcq_data.get("om_pct") or [])[-show_cnt:], [8.1, 9.0, 10.5, 9.8, 11.2, 12.0][-show_cnt:])
            rev_vals = _series_with_fallback((zcq_data.get("rev_m") or [])[-show_cnt:], [12500, 13200, 14100, 13800, 15000, 15800][-show_cnt:])
            eps_vals = _series_with_fallback((zcq_data.get("eps") or [])[-show_cnt:], [0.85, 0.92, 1.15, 1.02, 1.30, 1.45][-show_cnt:])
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
                rev_qoq.append(round(((rv - rev_vals[idx_r - 1]) / abs(rev_vals[idx_r - 1])) * 100.0, 2))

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
        # -----------------------------------------------------
        # 右側區域新增繪圖：圖1 股息+盈餘分配率 / 圖2 季與稀釋EPS / 圖3 近4季 ROE
        # -----------------------------------------------------
        yr_asc = list(reversed(yr_cols))
        div_asc_vals = []
        payout_asc_vals = []
        diluted_eps_asc_vals = []
        for y_code in yr_asc:
            d_raw_v = _dmap.get(y_code)
            d_num_v = _trunc_2dec(_clean_num_fubon(d_raw_v)) if d_raw_v is not None else None
            div_asc_vals.append(float(d_num_v) if d_num_v is not None else 0.0)

            e_raw_v = _eymap.get(y_code)
            e_num_v = float(e_raw_v) if e_raw_v is not None else None
            diluted_eps_asc_vals.append(e_num_v if e_num_v is not None else np.nan)

            if d_num_v is not None and e_num_v is not None and e_num_v > 0:
                payout_asc_vals.append(round((d_num_v / e_num_v) * 100.0, 2))
            else:
                payout_asc_vals.append(np.nan)

        # 圖1：擴充分析區總覽（近四季 ROE & 季 EPS 雙指標摘要圖）
        roe_asc_list = [
            (rq, float(r_pct))
            for rq, _, _, r_pct in reversed(roe_rows_calc)
        ]
        roe_q_labels = [x[0] for x in roe_asc_list] if roe_asc_list else quarters[-5:]
        roe_q_values = [x[1] for x in roe_asc_list] if roe_asc_list else [0.0] * len(roe_q_labels)

        fig1_ext, ax1_ext = plt.subplots(figsize=(4.2, 1.6))
        ax1_ext.plot(
            roe_q_labels,
            roe_q_values,
            marker="o",
            markersize=3.5,
            color="#FF5555",
            linewidth=1.4,
            label="近四季ROE(%)",
        )
        for xi, yi in enumerate(roe_q_values):
            ax1_ext.annotate(
                f"{yi:.2f}%",
                (xi, yi),
                textcoords="offset points",
                xytext=(0, 5),
                ha="center",
                fontsize=6.8,
                color="#FF8888",
            )
        plt.close(fig1_ext)
        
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
        ax2_div.set_title(f"[{stock_id}] 圖1. 股息 + 盈餘分配率", color="white", fontsize=8.5, fontweight="bold")
        ax2_div.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax2_pay.tick_params(axis="y", labelsize=7.0, colors="#FDE047")
        ax2_div.grid(True, linestyle=":", color="#555555", alpha=0.5)
        h1, l1 = ax2_div.get_legend_handles_labels()
        h2, l2 = ax2_pay.get_legend_handles_labels()
        ax2_div.legend(h1 + h2, l1 + l2, loc="best", fontsize=6.5, facecolor="#111111", edgecolor="#444444")
        fig2_div.tight_layout(pad=0.25)
        with st.expander("📊 圖1. 股息 + 盈餘分配率", expanded=False):
            st.pyplot(fig2_div, use_container_width=True)
        plt.close(fig2_div)

        # 圖2：年度稀釋 EPS 曲線圖
        fig3_eps, ax3_eps = plt.subplots(figsize=(4.2, 1.65))
        d_eps_x = [str(y) for y in yr_asc]
        d_eps_y = [float(v) if np.isfinite(v) else np.nan for v in diluted_eps_asc_vals]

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

        ax3_eps.set_title(f"[{stock_id}] 圖2. 年度稀釋EPS 曲線圖", color="white", fontsize=8.5, fontweight="bold")
        ax3_eps.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax3_eps.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax3_eps.legend(loc="best", fontsize=6.8, facecolor="#111111", edgecolor="#444444")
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
        ax4_roe.set_title(f"[{stock_id}] 圖3. 近4季 ROE 曲線圖", color="white", fontsize=8.5, fontweight="bold")
        ax4_roe.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax4_roe.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax4_roe.legend(loc="best", fontsize=6.8, facecolor="#111111", edgecolor="#444444")
        fig4_roe.tight_layout(pad=0.25)
        with st.expander("📊 圖3. 近4季 ROE 曲線圖", expanded=False):
            st.pyplot(fig4_roe, use_container_width=True)
        plt.close(fig4_roe)

def _parse_eps_from_rows(rows_cells):
    """從二維字串列中擷取期別與基本每股盈餘 / 每股盈餘數值"""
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
        row_name = row_vals[0].replace("\u3000", "").strip()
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
    """
    從富邦證券 (嘉實資訊) 單季損益表抓取最新 4 季 EPS 並加總：
    網址格式：https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm
    回傳: (eps_4q_sum, latest_q_eps, q_labels, q_values)
    """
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

        # 1. 以 StringIO 傳入 pd.read_html，避免將長 HTML 字串誤判為檔名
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

        # 2. 備援：解析 <div class="table-row"> / <span class="table-cell"> 結構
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

def _fetch_mops_listed_net_income_t():
    """
    嘗試由公開資訊觀測站 (MOPS) 彙總報表查詢上市公司已公布稅後淨利總額（單位：兆元）。
    若查詢或解析未成功，回傳 (None, "")，由呼叫端保留預設/既有值並顯示提示。
    """
    import re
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
                    h_tmp = t.history(period="5d", interval="1d", auto_adjust=True)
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
                eff_dt = (pd.to_datetime(q_dt) + pd.Timedelta(days=45)).strftime(
                    "%Y/%m/%d"
                )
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
                    eff_dt = (pd.to_datetime(a_dt) + pd.Timedelta(days=60)).strftime(
                        "%Y/%m/%d"
                    )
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
                    cash_div_events.append((d_norm.strftime("%Y/%m/%d"), rolling_cash))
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
    if annual_cash_div is not None and last_price is not None and float(last_price) > 0:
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
    if pe_val is None and last_price is not None and eps_4q is not None and float(eps_4q) > 0:
        pe_val = float(last_price) / float(eps_4q)
    if yield_pct is None and annual_cash_div is not None and last_price is not None and float(last_price) > 0:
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
    if bar_close_val and bar_close_val > 0 and denom_eps is not None and denom_eps > 0:
        pe_str = f"{(float(bar_close_val) / float(denom_eps)):.2f}倍"
    else:
        pe_str = fund_data.get("pe_str", "--")

    if (
        bar_close_val
        and bar_close_val > 0
        and cash_div_v is not None
        and float(cash_div_v) >= 0
    ):
        yield_str = f"{(float(cash_div_v) / float(bar_close_val)) * 100.0:.2f}%"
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
        and pd.to_numeric(df_full["tx_count"], errors="coerce").dropna().gt(0).any()
    )
    if has_tx:
        tx_s = pd.to_numeric(df_full["tx_count"], errors="coerce").replace(0, np.nan)
        tx_avg = tx_s.ffill().bfill().clip(lower=1.0)
        qt_raw = s_vol / tx_avg
    else:
        prev_c = s_close.shift(1).fillna(s_close)
        bar_amp = ((s_high - s_low) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        body_chg = ((s_close - prev_c) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        intensity_factor = 1.0 + np.clip(bar_amp * 4.0 + body_chg * 3.0, 0.0, 3.0)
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

    ma60_ref = df_full.get("ma_60", s_close.rolling(60, min_periods=1).mean().bfill())
    hi60 = s_high.rolling(60, min_periods=1).max().bfill()
    lo60 = s_low.rolling(60, min_periods=1).min().bfill()
    rng60 = (hi60 - lo60).replace(0.0, np.nan)
    pos_ratio = ((s_close - lo60) / rng60).fillna(0.5)

    is_high_zone = (s_close >= ma60_ref) & (pos_ratio >= 0.65)
    is_low_zone = (s_close < ma60_ref) | (pos_ratio <= 0.35)
    is_spike = qt_ratio >= QT_SPIKE_RATIO

    qt_labels = []
    qt_colors = []
    for spike_f, hi_f, lo_f, r_val in zip(is_spike, is_high_zone, is_low_zone, qt_ratio):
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

def get_continuous_stock_df(stock_id, target_days=250, period_type="日線", pan_offset=0):
    warmup_bars = 260
    fetch_len = target_days + warmup_bars
    raw_records = fetch_raw_history(stock_id, period_type, fetch_len)

    if raw_records:
        df_full = pd.DataFrame(raw_records)
    else:
        dates = pd.date_range(end=datetime.today(), periods=fetch_len, freq="B")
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
    boll_mid = s_close.rolling(window=boll_win, min_periods=1).mean().ffill().bfill()
    boll_std = s_close.rolling(window=boll_win, min_periods=1).std(ddof=0).fillna(0.0)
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

def _trend_token(label, val_txt, is_up, label_color="#FFFF00", up_color="#FF3333", dn_color="#00E64D"):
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

    ma5_v = float(r["ma_5"]) if "ma_5" in df.columns and pd.notna(r["ma_5"]) else 0.0
    ma10_v = float(r["ma_10"]) if "ma_10" in df.columns and pd.notna(r["ma_10"]) else 0.0
    ma20_v = float(r["ma_20"]) if "ma_20" in df.columns and pd.notna(r["ma_20"]) else 0.0
    ma60_v = float(r["ma_60"]) if "ma_60" in df.columns and pd.notna(r["ma_60"]) else 0.0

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
    s_slice = sheep_holder[-len(df) :] if len(sheep_holder) >= len(df) else sheep_holder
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
    is_sell_s = bool(r["is_sell_signal"]) if "is_sell_signal" in df.columns else False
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
    prev_vr20 = prev_vol / prev_v20 if (idx_r > 0 and prev_v20 > 0) else v_ratio_20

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
        + _trend_token("5日:", f"{int(vol_ma5_v)}", vol_ma5_v >= prev_v5, "#FFFF00")
        + _trend_token("值5:", f"{v_ratio_5:.2f}", v_ratio_5 >= prev_vr5, "#FFFF00")
        + _trend_token("20日:", f"{int(vol_ma20_v)}", vol_ma20_v >= prev_v20, "#FF9900")
        + _trend_token("20日值:", f"{v_ratio_20:.2f}", v_ratio_20 >= prev_vr20, "#FF9900")
        + [{"text": f"｜解盤:{vol_comment}", "color": vol_comment_col}]
    )

    kdj_comment_col = "#00E64D" if kdj_cls == "t-val-green" else "#FFFF00"
    kdj_comment_bold = False
    if kdj_sig == "中立觀望":
        if k_v > d_v and k_v >= 50:
            kdj_comment = "多頭區金叉續航，偏多操作"
            kdj_comment_col = "#FFFFFF"
            kdj_comment_bold = False
        elif k_v > d_v and k_v < 50:
            kdj_comment = "低檔黃金交叉醞釀反彈"
            kdj_comment_col = "#FFFFFF"
            kdj_comment_bold = False
        elif k_v < d_v and k_v <= 50:
            kdj_comment = "弱勢死叉整理，靜待止跌"
            kdj_comment_col = "#00E64D"
            kdj_comment_bold = False
        else:
            kdj_comment = "高檔鈍化拉回，留意獲利賣壓"
            kdj_comment_col = "#00E64D"
            kdj_comment_bold = False
    else:
        kdj_comment = kdj_sig
        if kdj_cls == "t-val-red":
            kdj_comment_col = "#FFFFFF"
            kdj_comment_bold = False

    kdj_tokens = [
        {"text": "KD(9,3,3)", "color": "#FFFFFF"},
        {"text": "K:", "color": "#FF00FF"},
        {"text": f"{k_v:.2f}", "color": "#FF00FF"},
        {"text": "D:", "color": "#00FFFF"},
        {"text": f"{d_v:.2f}", "color": "#00FFFF"},
        {"text": "J:", "color": "#FFFFFF"},
        {"text": f"{j_v:.2f}", "color": "#FFFFFF"},
        {"text": "乖離:", "color": "#FFFF00"},
        {"text": f"{kd_diff:.2f}{'▲' if kd_diff >= 0 else '▼'}", "color": "#FFFF00"},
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
        {"text": "乖離:", "color": "#FFFF00"},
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

    wr_tokens = _trend_token("W%:", f"{wr_v:.2f}%", wr_v >= prev_wr, "#FFFFFF") + [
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
        {"text": f"{dif_v:.2f}{'▲' if dif_v >= prev_dif else '▼'}", "color": "#FF00FF"},
        {"text": "DEA:", "color": "#00FFFF"},
        {"text": f"{dem_v:.2f}{'▲' if dem_v >= prev_dem else '▼'}", "color": "#00FFFF"},
        {"text": "MACD:", "color": osc_col},
        {"text": f"{osc_v:.2f}{'▲' if osc_v >= prev_osc else '▼'}", "color": osc_col},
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
    if selected_indicator == "組合":
        ind_tokens, sub2_tokens, sub3_tokens = kdj_tokens, macd_tokens, vol_tokens
    elif selected_indicator == "組合1":
        ind_tokens, sub2_tokens, sub3_tokens = kdj_tokens, rsi_tokens, wr_tokens
    elif selected_indicator == "組合2":
        ind_tokens, sub2_tokens, sub3_tokens = qt_tokens, chip_tokens, qt_bar_tokens
    elif selected_indicator == "組合3":
        ind_tokens, sub2_tokens, sub3_tokens = macd_tokens, bias_tokens, vol_tokens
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
            {"text": "OSC:", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
            {"text": f"{bosc_v:.2f}", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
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

    prev_b_val = float(b_slice[idx_r - 1]) if (idx_r > 0 and len(b_slice) > idx_r - 1) else b_val
    prev_s_val = float(s_slice[idx_r - 1]) if (idx_r > 0 and len(s_slice) > idx_r - 1) else s_val
    wave_hdr_col = "#FF3333" if wave_cls == "t-val-red" else ("#00FFFF" if wave_cls == "t-val-cyan" else "#00E64D")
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
# 6. 策略選股與籌碼過濾輔助函式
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
    """
    依附圖 Q/T長條副圖結構計算：
    1. Q/T長條（qt）高過 5日均線（青色曲線 qt_ma）：qt > qt_ma（且倍數 >= min_qt_ratio）
    2. Q/T長條 連續 > 昨日達 min_streak 日以上（預設 3 日，如圖最右側連續階梯墊高）
    3. 5日均線（qt_ma）本身向上走揚（qt_ma[-1] >= qt_ma[-2]）
    """
    if df_stock is None or len(df_stock) < (min_streak + 1) or "qt" not in df_stock.columns:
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
    above_ma = bool((qt_now > qt_ma_now) and (qt_ratio_now >= float(min_qt_ratio)))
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
                norm_map[k]
                for k in norm_map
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
            (norm_map[k] for k in norm_map if "最新日期" in k or "更新日期" in k),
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
            cond = (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val))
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
            cond = (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val))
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
# 7. Session State 初始化與換股/鍵盤橋接輔助
# ---------------------------------------------------------
DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 60 if IS_MOBILE_UI else 100,  # 手機預設80根、桌機維持100根
    "mobile_k_inited": IS_MOBILE_UI,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 20,#設定秒數位置
    "m_val_mode": "關閉",
    "k_pan_offset": 0,#以下設置開機直接產生顯示目前20日啟動True 其餘關閉False
    "ma_active_map": {
        "5": False,
        "10": False,
        "20": False,
        "35": True,
        "60": False,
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

def mount_keyboard_and_auto_flip(total_count: int, auto_active: bool, interval_sec: int):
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

          if (window.__fxAutoFlipTimer) {{
            clearInterval(window.__fxAutoFlipTimer);
            window.__fxAutoFlipTimer = null;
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
# 8. 頂部導航列（iPhone 兩排閉合選單 vs 桌機原版佈局）
# ---------------------------------------------------------
AUTO_FLIP_SECONDS = 15 #更新秒數數據
flip_on = bool(st.session_state.auto_flip_active)

if IS_MOBILE_UI:
    # 載入稀釋 EPS > 1 燈號資料（與桌機版共用，不影響 99991 與既有快取）
    _m_eps_codes, _m_eps_color_map = load_eps_gt1_meta()
    if st.session_state.selected_index >= len(stock_options):
        st.session_state.selected_index = 0
    _m_pre_opt = stock_options[int(st.session_state.get("selected_index", 0))]
    _m_pre_code = _m_pre_opt.split()[0].strip() if _m_pre_opt.split() else ""
    _m_eps_meta = get_eps_gt1_badge(_m_pre_code, _m_eps_codes, _m_eps_color_map)

    # === iPhone 第一排（畫面第2行，5欄）：股票選單 ｜ 稀釋EPS>1 ｜ 週期(日/周/月/5/15/30/60) ｜ 功能切換 ===
    m_row1 = st.columns([0.001, 1.38, 0.72, 0.78, 0.88], gap="small")
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor" style="display:none;"></span>', unsafe_allow_html=True)

    with m_row1[1]:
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
        _m_eps_meta = get_eps_gt1_badge(stock_id, _m_eps_codes, _m_eps_color_map)

    with m_row1[2]:
        if _m_eps_meta["is_gt1"]:
            m_box_style = (
                "box-sizing:border-box;display:flex;align-items:center;justify-content:center;"
                "width:100%;height:32px;margin:0;padding:0 4px;border-radius:6px;"
                "background:#141619;border:1.5px solid rgba(255,255,0,0.88);"
                "box-shadow:0 0 8px rgba(255,230,0,0.28);overflow:hidden;white-space:nowrap;"
            )
            m_badge = (
                '<span style="font-size:13.5px;font-weight:900;color:#FFFF00;'
                'text-shadow:0 0 6px rgba(255,255,0,0.85);">稀 釋 EPS&gt;1</span>'
            )
        else:
            m_box_style = (
                "box-sizing:border-box;display:flex;align-items:center;justify-content:center;"
                "width:100%;height:32px;margin:0;padding:0 4px;border-radius:6px;"
                "background:#111315;border:1px solid rgba(255,255,255,0.16);"
                "overflow:hidden;white-space:nowrap;"
            )
            m_badge = '<span style="font-size:10px;color:#64748B;">EPS≤1</span>'
        st.markdown(
            f'<div style="{m_box_style}">{m_badge}</div>',
            unsafe_allow_html=True,
        )

    with m_row1[3]:
        # 手機版補回 日 / 周 / 月 / 5 / 15 / 30 / 60 分線下拉選單
        mobile_period_opts = ["日線", "周", "月線", "5分", "15分", "30分", "60分"]
        mobile_period_labels = {
            "日線": "日線",
            "周": "周線",
            "月線": "月線",
            "5分": "5分",
            "15分": "15分",
            "30分": "30分",
            "60分": "60分",
        }
        cur_p = st.session_state.get("select_period_dropdown_top", "日線")
        if cur_p == "週線":
            cur_p = "周"
        p_idx = mobile_period_opts.index(cur_p) if cur_p in mobile_period_opts else 0

        def _on_mobile_period_change():
            st.session_state.k_pan_offset = 0

        actual_chart_period = st.selectbox(
            "週期",
            mobile_period_opts,
            index=p_idx,
            format_func=lambda v: mobile_period_labels.get(v, v),
            label_visibility="collapsed",
            key="select_period_dropdown_top",
            on_change=_on_mobile_period_change,
        )

    with m_row1[4]:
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
                    st.session_state.auto_flip_active = False
                    st.session_state.app_mode_state = target_mode
                    st.rerun()
            if flip_on:
                if st.button(f"⏹ 一鍵停住自動翻閱 ({AUTO_FLIP_SECONDS}s)", key="m_stop_flip_btn", use_container_width=True):
                    st.session_state.auto_flip_active = False
                    st.rerun()
else:
    # === 桌機原版頂部導航列（固定留框，EPS > 1 元亮黃燈；先佔位、切檔後同步並對齊高度） ===
    _eps_codes, _eps_color_map = load_eps_gt1_meta()
    top_cols = st.columns(
        [0.95, 1.48, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30],
        vertical_alignment="center",
    )
    _eps_badge_slot = top_cols[0].empty()
    _nav_offset = 1

    with top_cols[_nav_offset]:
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

    _cur_meta = get_eps_gt1_badge(stock_id, _eps_codes, _eps_color_map)
    _base_box = (
        "box-sizing:border-box;"
        "display:flex;align-items:center;justify-content:center;"
        "width:100%;height:38px;min-height:38px;max-height:38px;"
        "margin:0;padding:0 10px;border-radius:10px;"
        "line-height:1;overflow:hidden;white-space:nowrap;"
    )
    if _cur_meta["is_gt1"]:
        _box_style = (
            _base_box + "background:#141619;"
            "border:1.5px solid rgba(255,255,0,0.85);"
            "box-shadow:inset 0 0 8px rgba(255,230,0,0.18),0 0 8px rgba(255,230,0,0.25);"
        )
    else:
        _box_style = (
            _base_box + "background:#111315;"
            "border:1px solid rgba(255,255,255,0.18);"
            "box-shadow:none;"
        )
    _eps_badge_slot.markdown(
        f'<div style="{_box_style}">{_cur_meta["badge_html"]}</div>',
        unsafe_allow_html=True,
    )

    with top_cols[1 + _nav_offset]:
        if st.button("上一檔", key="top_pgup_btn", use_container_width=True, help=""):
            st.session_state.auto_flip_active = False
            step_stock_index(-1, len(stock_options))

    with top_cols[2 + _nav_offset]:
        if st.button("下一檔", key="top_pgdn_btn", use_container_width=True, help=""):
            step_stock_index(+1, len(stock_options))

    with top_cols[3 + _nav_offset]:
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

    with top_cols[4 + _nav_offset]:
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
        with top_cols[col_idx + _nav_offset]:
            if st.button(nav_label, use_container_width=True, key=nav_key):
                st.session_state.auto_flip_active = False
                st.session_state.app_mode_state = target_mode
                st.rerun()

st.session_state.auto_flip_interval = AUTO_FLIP_SECONDS
mount_keyboard_and_auto_flip(
    len(stock_options),
    st.session_state.auto_flip_active,
    st.session_state.auto_flip_interval,
)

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
            .block-container {
                padding-bottom: 2.5rem !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

# =========================================================
# 分頁一：📈 個股籌碼圖表
# =========================================================
if app_mode == "📈 個股籌碼圖表":
    default_ind_val = (
        st.session_state.default_indicator_override
        if st.session_state.default_indicator_override in INDICATOR_BUTTONS
        else "組合"
    )
    if st.session_state.default_indicator_override:
        st.session_state["pills_ind"] = default_ind_val
        st.session_state.default_indicator_override = None

    if IS_MOBILE_UI:
        # === iPhone 第二排：均線 ｜ 估價（圖1箭頭位置）｜ 指標 ｜ K線 ===
        m_row2 = st.columns([0.001, 0.92, 0.72, 0.95, 1.02], gap="small")
        with m_row2[0]:
            st.markdown('<span class="iphone-row2-anchor" style="display:none;"></span>', unsafe_allow_html=True)

        with m_row2[1]:
            ma_items_m = ["10", "20", "35", "60", "120", "200"]
            active_mas = [k for k in ma_items_m if st.session_state.ma_active_map.get(k, False)]
            ma_btn_title = f"均線:{','.join(active_mas[:2])}" if active_mas else "均線:60"
            with st.popover(ma_btn_title, use_container_width=True):
                ma_grid = st.columns(3, gap="small")
                for idx_m, m_key in enumerate(ma_items_m):
                    is_on = st.session_state.ma_active_map.get(m_key, False)
                    lbl_m = f"✓{m_key}" if is_on else m_key
                    with ma_grid[idx_m % 3]:
                        if st.button(lbl_m, key=f"m_ma_btn_{m_key}", use_container_width=True):
                            st.session_state.ma_active_map[m_key] = not is_on
                            st.rerun()

        with m_row2[2]:
            val_mode_opts = ["關閉", "雙表", "已知", "預估", "ROE表"]
            val_mode_cur = st.session_state.get("m_val_mode", "關閉")
            v_idx = val_mode_opts.index(val_mode_cur) if val_mode_cur in val_mode_opts else 0
            picked_val_mode = st.selectbox(
                "估價",
                val_mode_opts,
                index=v_idx,
                format_func=lambda v: "估價" if v == "關閉" else f"估:{v}",
                label_visibility="collapsed",
                key="m_val_mode_select",
            )
            st.session_state["m_val_mode"] = picked_val_mode

        with m_row2[3]:
            cur_ind = st.session_state.get("pills_ind") or default_ind_val
            with st.popover(f"指標:{cur_ind}", use_container_width=True):
                sp_cols = st.columns(2, gap="small")
                for idx_sp, sp_key in enumerate(["分割", "布林"]):
                    sp_on = st.session_state.ma_active_map.get(sp_key, False)
                    with sp_cols[idx_sp]:
                        if st.button(f"{'✓' if sp_on else ''}{sp_key}", key=f"m_sp_btn_{sp_key}", use_container_width=True):
                            st.session_state.ma_active_map[sp_key] = not sp_on
                            st.rerun()
                ind_grid = st.columns(3, gap="small")
                for idx_i, ind_name in enumerate(INDICATOR_BUTTONS):
                    with ind_grid[idx_i % 3]:
                        lbl_i = f"●{ind_name}" if cur_ind == ind_name else ind_name
                        if st.button(lbl_i, key=f"m_ind_btn_{ind_name}", use_container_width=True):
                            st.session_state["pills_ind"] = ind_name
                            st.rerun()
            selected_indicator = st.session_state.get("pills_ind") or default_ind_val

        with m_row2[4]:
            pan_cur = int(st.session_state.get("k_pan_offset", 0))
            pan_step = max(5, int(st.session_state.k_bars_count) // 6)
            pan_tag = f"(-{pan_cur})" if pan_cur > 0 else ""
            with st.popover(f"K線:{st.session_state.k_bars_count}{pan_tag}", use_container_width=True):
                p_cols = st.columns(4, gap="small")
                for idx_p, p_val in enumerate([60, 120, 250, 500]):#手機板顯示K線數量
                    with p_cols[idx_p]:
                        if st.button(str(p_val), key=f"m_preset_{p_val}", use_container_width=True):
                            st.session_state.k_bars_count = p_val
                            st.session_state.k_pan_offset = 0
                            st.rerun()
                z_cols = st.columns(4, gap="small")
                with z_cols[0]:
                    if st.button("↓縮", key="m_zoom_in", use_container_width=True):
                        st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, -1)
                        st.rerun()
                with z_cols[1]:
                    if st.button("↑擴", key="m_zoom_out", use_container_width=True):
                        st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, +1)
                        st.rerun()
                with z_cols[2]:
                    if st.button("←平", key="m_pan_l", use_container_width=True):
                        st.session_state.k_pan_offset = pan_cur + pan_step
                        st.rerun()
                with z_cols[3]:
                    if st.button("平→", key="m_pan_r", use_container_width=True):
                        st.session_state.k_pan_offset = max(0, pan_cur - pan_step)
                        st.rerun()
                q_cols = st.columns(2, gap="small")
                with q_cols[0]:
                    if st.button("最新", key="m_pan_latest", use_container_width=True):
                        st.session_state.k_pan_offset = 0
                        st.rerun()
                with q_cols[1]:
                    qt_guide_on = bool(st.session_state.show_qt_guide)
                    if st.button("關閉說明" if qt_guide_on else "Q/T說明", key="m_qt_guide", use_container_width=True):
                        st.session_state.show_qt_guide = not qt_guide_on
                        st.rerun()
    else:
        # === 桌機原版第 3 排工具列（完全保持原樣） ===
        third_row_cols = st.columns([1.02, 0.92, 1.26])

        with third_row_cols[0]:
            ma_items = ["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]
            ma_btn_cols = st.columns(len(ma_items), gap="small")
            for idx_m, m_key in enumerate(ma_items):
                with ma_btn_cols[idx_m]:
                    if st.button(
                        m_key, key=f"ma_toggle_{m_key}", use_container_width=True
                    ):
                        st.session_state.ma_active_map[m_key] = (
                            not st.session_state.ma_active_map.get(m_key, False)
                        )
                        st.rerun()

            active_css_rules = []
            for m_key in ma_items:
                active_flag = st.session_state.ma_active_map.get(m_key, False)
                line_col = MA_COLOR_MAP.get(m_key, "#00FFFF")
                btn_sel = (
                    f"div.st-key-ma_toggle_{m_key} button,"
                    f" div[data-testid='stHorizontalBlock'] div.st-key-ma_toggle_{m_key}"
                    " button"
                )
                if active_flag:
                    active_css_rules.append(
                        f"""
                        {btn_sel} {{
                            background-color: {line_col} !important;
                            color: #000000 !important;
                            border: 1px solid #ffffff !important;
                            font-weight: bold !important;
                            box-shadow: 0 0 4px {line_col} !important;
                            padding: 1px 1px !important;
                            font-size: 8.5px !important;
                        }}
                        """
                    )
                else:
                    active_css_rules.append(
                        f"""
                        {btn_sel} {{
                            background-color: #181c22 !important;
                            color: #b8c4d0 !important;
                            border: 1px solid #3d4a5a !important;
                            font-weight: bold !important;
                            box-shadow: none !important;
                            padding: 1px 1px !important;
                            font-size: 8.5px !important;
                        }}
                        """
                    )
            st.markdown(
                f"<style>{''.join(active_css_rules)}</style>", unsafe_allow_html=True
            )

        with third_row_cols[1]:
            selected_indicator = (
                st.pills(
                    "指標",
                    INDICATOR_BUTTONS,
                    default=default_ind_val,
                    selection_mode="single",
                    label_visibility="collapsed",
                    key="pills_ind",
                )
                or "組合"
            )

        with third_row_cols[2]:
            pan_cur = int(st.session_state.get("k_pan_offset", 0))
            pan_step = max(5, int(st.session_state.k_bars_count) // 6)
            row_bar_cols = st.columns([0.44, 0.44, 0.44, 0.42, 0.42, 0.42, 0.42, 0.52, 0.68, 0.86])
            for p_idx, p_val in enumerate([120, 250, 500]):
                with row_bar_cols[p_idx]:
                    is_cur = st.session_state.k_bars_count == p_val
                    if st.button(
                        str(p_val), key=f"btn_preset_{p_val}", use_container_width=True
                    ):
                        st.session_state.k_bars_count = p_val
                        st.session_state.k_pan_offset = 0
                        st.rerun()
                    if is_cur:
                        st.markdown(
                            f"<style>div.st-key-btn_preset_{p_val} button {{"
                            " background-color:#00ffff !important; color:#000000"
                            " !important; border:1px solid #ffffff !important;"
                            " font-weight:bold !important; }}</style>",
                            unsafe_allow_html=True,
                        )

            with row_bar_cols[3]:
                if st.button("↓縮", key="btn_zoom_in_bars", use_container_width=True, help="縮小顯示K線根數"):
                    st.session_state.k_bars_count = step_feihu_bars(
                        st.session_state.k_bars_count, -1
                    )
                    st.rerun()

            with row_bar_cols[4]:
                if st.button("↑擴", key="btn_zoom_out_bars", use_container_width=True, help="放大顯示K線根數"):
                    st.session_state.k_bars_count = step_feihu_bars(
                        st.session_state.k_bars_count, +1
                    )
                    st.rerun()

            with row_bar_cols[5]:
                if st.button("←平", key="btn_pan_left", use_container_width=True, help="向左平移查看較早K線（亦可於圖表按 Shift+左/右 或拖曳）"):
                    st.session_state.k_pan_offset = pan_cur + pan_step
                    st.rerun()

            with row_bar_cols[6]:
                if st.button("平→", key="btn_pan_right", use_container_width=True, help="向右平移靠近最新K線"):
                    st.session_state.k_pan_offset = max(0, pan_cur - pan_step)
                    st.rerun()

            with row_bar_cols[7]:
                is_latest = pan_cur <= 0
                if st.button("最新", key="btn_pan_reset", use_container_width=True, help="回到最新K線"):
                    st.session_state.k_pan_offset = 0
                    st.rerun()
                if not is_latest:
                    st.markdown(
                        "<style>div.st-key-btn_pan_reset button {"
                        " background-color:#FFFF00 !important; color:#000000"
                        " !important; border:1px solid #FFFFFF !important;"
                        " font-weight:bold !important; }}</style>",
                        unsafe_allow_html=True,
                    )

            with row_bar_cols[8]:
                qt_guide_on = bool(st.session_state.show_qt_guide)
                qt_btn_lbl = "💡 關閉說明" if qt_guide_on else "💡 Q/T 說明"
                if st.button(qt_btn_lbl, key="btn_toggle_qt_guide", use_container_width=True):
                    st.session_state.show_qt_guide = not qt_guide_on
                    st.rerun()
                if qt_guide_on:
                    st.markdown(
                        "<style>div.st-key-btn_toggle_qt_guide button {"
                        " background-color:#00FFFF !important; color:#000000"
                        " !important; border:1px solid #FFFFFF !important;"
                        " font-weight:bold !important; }}</style>",
                        unsafe_allow_html=True,
                    )

            with row_bar_cols[9]:
                pan_badge = f" (-{pan_cur})" if pan_cur > 0 else ""
                st.markdown(
                    f"<div style='width:100%; color:#00FFFF; font-size:9.8px; font-weight:bold;"
                    f" text-align:right; padding-right:4px; line-height:21px; height:21px;"
                    f" white-space:nowrap; overflow:visible; box-sizing:border-box;'>K線:{st.session_state.k_bars_count}{pan_badge}</div>",
                    unsafe_allow_html=True,
                )
    if st.session_state.show_qt_guide:
        st.markdown(
            f"""
            <div class="qt-guide-box">
                <div class="qt-guide-title">📌 Q/T（每筆均量）說明（組合 2 曲線版）</div>
                <div>• <b>Q/T 是什麼</b>：代表「每筆均量」（單筆成交規模）。若資料含成交筆數則以 <code>量 ÷ 筆數</code> 計算；若無成交筆數，則以 <code>成交量 × 量價波幅權重</code> 推估單筆規模，並搭配 <code>QT_MA5</code> 均線與 <code>{QT_SPIKE_RATIO:.2f}x</code> 放大門檻。</div>
                <div>• <span class="qt-bull-tag">低檔突然 Q/T 異常放大</span>：股價處於相對低檔或季線下，若 Q/T 突然放大（≥ {QT_SPIKE_RATIO:.2f} 倍均線），<b>可能財團大戶已進場</b>。</div>
                <div>• <span class="qt-bear-tag">高檔突然 Q/T 異常放大</span>：股價處於相對高檔或季線上高區，若 Q/T 突然放大（≥ {QT_SPIKE_RATIO:.2f} 倍均線），<b>可能財團大戶已溜走</b>。</div>
            </div>
            """
            ,
            unsafe_allow_html=True,
        )

    k_days_choice = int(st.session_state.k_bars_count)
    ma_map = st.session_state.ma_active_map

    pan_offset_choice = int(st.session_state.get("k_pan_offset", 0))
    df, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio = (
        get_continuous_stock_df(
            stock_id,
            target_days=k_days_choice,
            period_type=actual_chart_period,
            pan_offset=pan_offset_choice,
        )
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

    is_wave_mode = selected_indicator == "波段"
    is_combo_mode = selected_indicator == "組合"
    is_combo1_mode = selected_indicator == "組合1"
    is_combo2_mode = selected_indicator == "組合2"
    is_combo3_mode = selected_indicator == "組合3"
    is_four_pane = (
        is_wave_mode
        or is_combo_mode
        or is_combo1_mode
        or is_combo2_mode
        or is_combo3_mode
    )
    fig = plt.figure(figsize=(12.6, 4.35))

    if is_four_pane:
        wave_hspace = 0.0 if is_wave_mode else 0.05
        gs = fig.add_gridspec(
            4, 1, height_ratios=[3.25, 0.68, 0.68, 0.68], hspace=wave_hspace
        )
        ax1 = fig.add_subplot(gs[0])
        ax_sub1 = fig.add_subplot(gs[1], sharex=ax1)
        ax_sub2 = fig.add_subplot(gs[2], sharex=ax1)
        ax_sub3 = fig.add_subplot(gs[3], sharex=ax1)
        axes = [ax1, ax_sub1, ax_sub2, ax_sub3]
    else:
        gs = fig.add_gridspec(3, 1, height_ratios=[3.60, 1.15, 1.25], hspace=0.08)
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
    ax1.vlines(
        x,
        df["low"],
        df["high"],
        color=body_colors,
        linewidth=0.75,
        alpha=1.0,
        zorder=2,
    )
    body_bottom = np.minimum(df["open"].values, df["close"].values)
    body_height = np.maximum(
        np.abs(df["close"].values - df["open"].values), 0.01
    )
    ax1.bar(
        x,
        body_height,
        bottom=body_bottom,
        width=0.78,
        color=body_colors,
        edgecolor="none",
        linewidth=0,
        zorder=3,
    )

    x_min_bar = -1.0
    pad_right_bars = max(4, int(len(x) * 0.12))
    x_max_bar = float(len(x) + pad_right_bars)

    if not df.empty:
        p_max = float(df["high"].max())
        p_min = float(df["low"].min())
        p_range = p_max - p_min if p_max != p_min else 1.0
        y_top_pad = p_range * 0.22
        y_bot_pad = p_range * 0.16
        ax1.set_ylim(p_min - y_bot_pad, p_max + y_top_pad)
        ax1.set_xlim(x_min_bar, x_max_bar)

        high_idx = int(df["high"].values.argmax())
        low_idx = int(df["low"].values.argmin())
        high_val = float(df["high"].iloc[high_idx])
        low_val = float(df["low"].iloc[low_idx])

        left_safe_x = x_min_bar + max(3.5, len(x) * 0.03)
        right_safe_x = float(len(x) - 1) - max(3.5, len(x) * 0.03)
        hi_text_x = float(np.clip(high_idx, left_safe_x, right_safe_x))
        lo_text_x = float(np.clip(low_idx, left_safe_x, right_safe_x))

        y_hi_upper_limit = p_max + y_top_pad * 0.68
        if high_val + p_range * 0.03 > y_hi_upper_limit:
            hi_text_y = max(p_min + p_range * 0.08, high_val - p_range * 0.03)
            hi_va = "top"
        else:
            hi_text_y = min(y_hi_upper_limit, high_val + p_range * 0.018)
            hi_va = "bottom"

        y_lo_lower_limit = p_min - y_bot_pad * 0.55
        if low_val - p_range * 0.03 < y_lo_lower_limit:
            lo_text_y = min(p_max - p_range * 0.08, low_val + p_range * 0.03)
            lo_va = "bottom"
        else:
            lo_text_y = max(y_lo_lower_limit, low_val - p_range * 0.018)
            lo_va = "top"

        t_hi = ax1.text(
            hi_text_x,
            hi_text_y,
            f"▲高:{high_val:.2f}",
            color="#FF5555",
            fontsize=7.8,
            fontweight="bold",
            ha="center",
            va=hi_va,
            zorder=8,
        )
        t_hi.set_path_effects(get_bright_effect("#000000", 2.6))

        t_lo = ax1.text(
            lo_text_x,
            lo_text_y,
            f"▼低:{low_val:.2f}",
            color="#00FF88",
            fontsize=7.8,
            fontweight="bold",
            ha="center",
            va=lo_va,
            zorder=8,
        )
        t_lo.set_path_effects(get_bright_effect("#000000", 2.6))

    for count_days, idx_pos in deduct_indices.items():
        ax1.axvline(
            x=idx_pos, color="#00FFFF", linestyle="--", linewidth=0.9, alpha=0.4
        )
        t_num = ax1.text(
            idx_pos,
            df["low"].min(),
            f"{count_days}",
            color="#00FFFF",
            fontsize=8.0,
            fontweight="bold",
            ha="center",
            va="bottom",
            alpha=1.0,
        )
        t_num.set_path_effects(get_bright_effect("#000000", 2.5))

    for _, (period, is_show, color) in ma_config.items():
        if is_show:
            ax1.plot(
                x,
                df[f"ma_{period}"].ffill().bfill().values,
                linewidth=MA_LINE_WIDTH,
                color=color,
                linestyle="-",
                alpha=1.0,
                zorder=4,
            )

    if show_boll and not df.empty:
        b_up_arr = df["boll_up"].ffill().bfill().values
        b_mid_arr = df["boll_mid"].ffill().bfill().values
        b_dn_arr = df["boll_dn"].ffill().bfill().values
        ax1.plot(x, b_up_arr, linewidth=0.85, color="#FF66AA", linestyle="--", alpha=0.95, zorder=3)
        ax1.plot(x, b_mid_arr, linewidth=0.85, color="#38BDF8", linestyle="-", alpha=0.95, zorder=3)
        ax1.plot(x, b_dn_arr, linewidth=0.85, color="#4ADE80", linestyle="--", alpha=0.95, zorder=3)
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
            ax1.axhline(
                price_val,
                color="#00FFFF",
                linestyle=":",
                linewidth=1.1,
                alpha=0.95,
            )
            t_fib = ax1.text(
                x_right_limit - 0.8,
                price_val,
                f" {price_val:.2f} ({label_txt}) ",
                color="#FFFFFF",
                fontsize=8.0,
                fontweight="bold",
                va="center",
                ha="right",
                backgroundcolor="#111111",
            )
            t_fib.set_path_effects(get_bright_effect("#000000", 2.5))

    for i in range(len(df)):
        if df["is_buy_signal"].iloc[i]:
            low_p = float(df["low"].iloc[i])
            ax1.annotate(
                "↑",
                xy=(i, low_p),
                xytext=(i, low_p * 0.985),
                ha="center",
                va="top",
                fontsize=12,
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
                fontsize=12,
                fontweight="bold",
                color="#00FFFF",
            )

    ymin_lim, ymax_lim = ax1.get_ylim()
    band_height = (ymax_lim - ymin_lim) * 0.045
    trend_colors = [
        BAR_UP_COLOR if is_bull else BAR_DOWN_COLOR
        for is_bull in df["long_trend"]
    ]
    ax1.bar(
        x,
        np.full(len(x), band_height),
        bottom=ymin_lim,
        width=1.0,
        color=trend_colors,
        edgecolor="none",
        linewidth=0,
        alpha=1.0,
        zorder=2,
    )

    if not df.empty:
        month_start_marks = []
        seen_ym = set()
        for idx_m, dt_str in enumerate(df["date"].astype(str)):
            date_part = dt_str.split(" ")[0]
            parts = date_part.split("/")
            if len(parts) >= 2:
                ym = f"{parts[0]}/{parts[1]}"
                if ym not in seen_ym:
                    seen_ym.add(ym)
                    try:
                        m_num = str(int(parts[1]))
                        month_start_marks.append((idx_m, m_num))
                    except Exception:
                        pass

        step_m = max(1, int(np.ceil(len(month_start_marks) / 14.0)))
        for m_i, (m_idx, m_lbl) in enumerate(month_start_marks):
            if m_i % step_m == 0:
                t_m = ax1.text(
                    m_idx,
                    ymin_lim + band_height * 0.50,
                    m_lbl,
                    color="#E2E8F0",
                    fontsize=6.8,
                    fontweight="normal",
                    ha="center",
                    va="center",
                    alpha=0.85,
                    zorder=7,
                )
                t_m.set_path_effects(get_bright_effect("#000000", 1.2))

    def _style_axis(ax_obj, show_x=False):
        ax_obj.yaxis.tick_right()
        ax_obj.tick_params(axis="y", labelsize=6.5, pad=1.0, colors="#FFFFFF")
        if show_x:
            ax_obj.tick_params(
                axis="x",
                which="both",
                bottom=True,
                top=False,
                labelbottom=True,
                labelsize=7.5,
                colors="#FFFFFF",
            )
            for lbl in ax_obj.get_xticklabels():
                lbl.set_color("#FFFFFF")
                lbl.set_fontsize(7.5)
        else:
            ax_obj.tick_params(
                axis="x",
                which="both",
                bottom=False,
                top=False,
                labelbottom=False,
            )
        ax_obj.grid(
            True, which="both", linestyle="--", color=GRID_COLOR, alpha=0.5
        )

    def _plot_kdj_axis(ax_kdj):
        ax_kdj.set_facecolor(PANEL_BG)
        ax_kdj.plot(x, df["kdj_k"], linewidth=IND_LINE_WIDTH, color="#FF00FF", label="K", zorder=3)
        ax_kdj.plot(x, df["kdj_d"], linewidth=IND_LINE_WIDTH, color="#00FFFF", label="D", zorder=3)
        ax_kdj.plot(x, df["kdj_j"], linewidth=IND_LINE_WIDTH, color="#FFFFFF", label="J", zorder=3)
        ax_kdj.axhline(80, color="#FF6666", linestyle="--", linewidth=0.85, alpha=0.75, zorder=2)
        ax_kdj.axhline(20, color="#00E64D", linestyle="--", linewidth=0.85, alpha=0.75, zorder=2)
        ax_kdj.axhline(50, color="#666666", linestyle=":", linewidth=0.75, alpha=0.55, zorder=1)
        kdj_comb = np.concatenate([
            df["kdj_k"].fillna(50).values,
            df["kdj_d"].fillna(50).values,
            df["kdj_j"].fillna(50).values,
        ])
        kdj_comb = kdj_comb[np.isfinite(kdj_comb)]
        if len(kdj_comb) > 0:
            y_lo = min(0.0, float(np.min(kdj_comb)))
            y_hi = max(100.0, float(np.max(kdj_comb)))
            pad_y = max(4.0, (y_hi - y_lo) * 0.08)
            ax_kdj.set_ylim(y_lo - pad_y, y_hi + pad_y)

    def _plot_rsi_axis(ax_rsi):
        ax_rsi.set_facecolor(PANEL_BG)
        ax_rsi.plot(x, df["rsi_6"], linewidth=IND_LINE_WIDTH, color="#FF00FF", label="RSI6", zorder=3)
        ax_rsi.plot(x, df["rsi_12"], linewidth=IND_LINE_WIDTH, color="#00FFFF", label="RSI12", zorder=3)
        ax_rsi.axhline(80, color="#FF6666", linestyle="--", linewidth=0.75, alpha=0.55, zorder=2)
        ax_rsi.axhline(20, color="#00E64D", linestyle="--", linewidth=0.75, alpha=0.55, zorder=2)
        ax_rsi.axhline(50, color="#777777", linestyle=":", linewidth=0.85, zorder=1)

    def _plot_wr_axis(ax_wr):
        ax_wr.set_facecolor(PANEL_BG)
        ax_wr.plot(x, df["w_r"], linewidth=IND_LINE_WIDTH, color="#FFFF00", label="W%", zorder=3)
        ax_wr.axhline(-20, color="#FF6666", linestyle="--", linewidth=0.75, alpha=0.55, zorder=2)
        ax_wr.axhline(-80, color="#00E64D", linestyle="--", linewidth=0.75, alpha=0.55, zorder=2)
        ax_wr.axhline(-50, color="#777777", linestyle=":", linewidth=0.85, zorder=1)

    def _plot_macd_axis(ax_macd):
        ax_macd.set_facecolor(PANEL_BG)
        ax_macd.bar(x, df["macd_osc"], width=0.75, color=macd_bar_colors, edgecolor="none", linewidth=0, alpha=1.0, zorder=2)
        ax_macd.plot(x, df["macd_dif"], linewidth=0.6, color="#FF00FF", label="DIF", zorder=3)
        ax_macd.plot(x, df["macd_dem"], linewidth=0.6, color="#00FFFF", label="DEA", zorder=3)
        ax_macd.axhline(0, color="#777777", linestyle=":", linewidth=1.0)

    def _plot_bias_axis(ax_bias):
        ax_bias.set_facecolor(PANEL_BG)
        ax_bias.plot(x, df["bias_val"], linewidth=0.6, color="#FFFF00", label="BIAS(60)", zorder=3)
        ax_bias.axhline(0, color="#777777", linestyle=":", linewidth=1.0)

    def _plot_qt_axis(ax_qt):
        ax_qt.set_facecolor(PANEL_BG)
        qt_vals = df["qt"].ffill().bfill().values
        qt_ma_vals = df["qt_ma"].ffill().bfill().values
        ax_qt.plot(
            x,
            qt_vals,
            linewidth=0.95,
            color="#FFFF00",
            linestyle="-",
            label="Q/T",
            zorder=4,
        )
        ax_qt.plot(
            x,
            qt_ma_vals,
            linewidth=0.70,
            color="#00FFFF",
            linestyle="--",
            label="QT_MA5",
            zorder=3,
        )

    def _plot_chip_axis(ax_chip):
        ax_chip.set_facecolor(PANEL_BG)
        n_bars_now = len(x)
        b_raw = np.asarray(big_holder, dtype=float)
        s_raw = np.asarray(sheep_holder, dtype=float)
        b_plot = (
            b_raw[-n_bars_now:]
            if len(b_raw) >= n_bars_now
            else np.concatenate([
                b_raw,
                np.full(
                    n_bars_now - len(b_raw),
                    float(b_raw[-1]) if len(b_raw) > 0 else 45.0,
                ),
            ])
        )
        s_plot = (
            s_raw[-n_bars_now:]
            if len(s_raw) >= n_bars_now
            else np.concatenate([
                s_raw,
                np.full(
                    n_bars_now - len(s_raw),
                    float(s_raw[-1]) if len(s_raw) > 0 else 45.0,
                ),
            ])
        )
        ax_chip.plot(x, b_plot, color="#FF3333", linewidth=1.25, linestyle="-", label="大戶(%)", zorder=4)
        ax_chip.plot(x, s_plot, color="#00E64D", linewidth=1.25, linestyle="-", label="羊群(%)", zorder=5)
        comb = np.concatenate([b_plot, s_plot])
        comb = comb[np.isfinite(comb)]
        if len(comb) > 0:
            y_lo, y_hi = float(np.min(comb)), float(np.max(comb))
            pad = max(y_hi - y_lo, 5.0) * 0.18
            ax_chip.set_ylim(max(0.0, y_lo - pad), y_hi + pad)
            ax_chip.axhline(float(np.mean(comb)), color="#666666", linestyle=":", linewidth=0.9, zorder=2)

    def _plot_vol_axis(ax_vol):
        ax_vol.set_facecolor(PANEL_BG)
        ax_vol.bar(x, df["vol"], width=0.75, color=body_colors, edgecolor="none", linewidth=0, alpha=1.0, zorder=2)
        ax_vol.plot(x, df["vol_ma5"], linewidth=0.6, color="#FFFF00", label="Vol MA5", alpha=0.95, zorder=3)
        ax_vol.plot(x, df["vol_ma20"], linewidth=0.6, color="#FF9900", label="Vol MA20", alpha=0.95, zorder=3)

    def _plot_qt_bar_axis(ax_qt_bar):
        ax_qt_bar.set_facecolor(PANEL_BG)
        qt_vals = df["qt"].ffill().bfill().values
        qt_ma_vals = df["qt_ma"].ffill().bfill().values
        bar_cols = (
            df["qt_color"].tolist()
            if "qt_color" in df.columns
            else ["#4A90E2"] * len(x)
        )
        ax_qt_bar.bar(
            x,
            qt_vals,
            width=0.72,
            color=bar_cols,
            edgecolor="none",
            linewidth=0,
            alpha=0.85,
            zorder=2,
        )
        ax_qt_bar.plot(
            x,
            qt_ma_vals,
            linewidth=0.75,
            color="#00FFFF",
            linestyle="-",
            label="QT 5日均線",
            alpha=0.95,
            zorder=3,
        )

    _style_axis(ax1, show_x=False)

    if is_wave_mode:
        ax_sub1.set_facecolor(PANEL_BG)
        ax_sub1.bar(x, df["band_macd_osc"], width=0.75, color=band_macd_bar_colors, edgecolor="none", linewidth=0, alpha=1.0, zorder=2)
        ax_sub1.plot(x, df["band_macd_dif"], linewidth=0.6, color="#FFFF00", label="DIF", zorder=3)
        ax_sub1.plot(x, df["band_macd_dem"], linewidth=0.6, color="#FF3333", label="MACD", zorder=3)
        ax_sub1.axhline(0, color="#777777", linestyle=":", linewidth=1.0)
        _style_axis(ax_sub1, show_x=False)

        ax_sub2.set_facecolor(PANEL_BG)
        ax_sub2.plot(x, df["band_bias_val_rev"], linewidth=0.65, color="#00FFFF", label="BIAS(反向)", zorder=3)
        ax_sub2.axhline(0, color="#777777", linestyle=":", linewidth=1.0)
        _style_axis(ax_sub2, show_x=False)

        ax_sub3.set_facecolor(PANEL_BG)
        ax_sub3.plot(x, df["mtm_val"], linewidth=0.65, color="#FFFF00", label="MTM", zorder=3)
        ax_sub3.plot(x, df["mtm_ma1"], linewidth=0.65, color="#00FF66", label="Avg", zorder=3)
        ax_sub3.axhline(0, color="#777777", linestyle=":", linewidth=1.0)
        _style_axis(ax_sub3, show_x=True)
    elif is_combo_mode:
        _plot_kdj_axis(ax_sub1)
        _style_axis(ax_sub1, show_x=False)
        _plot_macd_axis(ax_sub2)
        _style_axis(ax_sub2, show_x=False)
        _plot_vol_axis(ax_sub3)
        _style_axis(ax_sub3, show_x=True)
    elif is_combo1_mode:
        _plot_kdj_axis(ax_sub1)
        _style_axis(ax_sub1, show_x=False)
        _plot_rsi_axis(ax_sub2)
        _style_axis(ax_sub2, show_x=False)
        _plot_wr_axis(ax_sub3)
        _style_axis(ax_sub3, show_x=True)
    elif is_combo2_mode:
        _plot_qt_axis(ax_sub1)
        _style_axis(ax_sub1, show_x=False)
        _plot_chip_axis(ax_sub2)
        _style_axis(ax_sub2, show_x=False)
        _plot_qt_bar_axis(ax_sub3)
        _style_axis(ax_sub3, show_x=True)
    elif is_combo3_mode:
        _plot_macd_axis(ax_sub1)
        _style_axis(ax_sub1, show_x=False)
        _plot_bias_axis(ax_sub2)
        _style_axis(ax_sub2, show_x=False)
        _plot_vol_axis(ax_sub3)
        _style_axis(ax_sub3, show_x=True)
    else:
        ax_sub1.set_facecolor(PANEL_BG)
        _style_axis(ax_sub1, show_x=False)
        _plot_vol_axis(ax_sub2)
        _style_axis(ax_sub2, show_x=True)

    for ax in axes:
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_color("#777777")
            spine.set_linewidth(1.0 if is_wave_mode else 1.2)

    if is_four_pane:
        ax1.spines["bottom"].set_visible(False)
        ax_sub1.spines["bottom"].set_visible(False)
        ax_sub2.spines["bottom"].set_visible(False)

        right_margin = 0.92 if is_wave_mode else 0.965
        plt.subplots_adjust(
            left=0.008, right=right_margin, top=0.992, bottom=0.072, hspace=0.0 #改0.14
        )
    else:
        plt.subplots_adjust(
            left=0.008, right=0.965, top=0.992, bottom=0.072, hspace=0.08 #改0.14
        )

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
    ax1_y_min, ax1_y_max = ax1.get_ylim()
    p_min_plot = float(ax1_y_min)
    p_max_plot = float(ax1_y_max)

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
                ma_items_colored.append(
                    {"text": f"{ma_name}:{v_now:.1f}{arr}", "color": color}
                )
        if show_boll and "boll_mid" in df.columns:
            bu_v = float(r["boll_up"])
            bm_v = float(r["boll_mid"])
            bd_v = float(r["boll_dn"])
            ma_items_colored.append({"text": f"布林上:{bu_v:.1f}", "color": "#FF66AA"})
            ma_items_colored.append({"text": f"中:{bm_v:.1f}", "color": "#38BDF8"})
            ma_items_colored.append({"text": f"下:{bd_v:.1f}", "color": "#4ADE80"})

        snap = build_bar_analysis_snapshot(
            df,
            big_holder,
            sheep_holder,
            idx_r,
            selected_indicator,
            actual_chart_period,
            stock_id=stock_id,
        )
        snap.update(
            build_bar_fundamental_snap(
                fund_data, str(r["date"]), float(r["close"])
            )
        )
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
    feihu_steps_json = json.dumps(FEIHU_BAR_STEPS)
    init_snap = payload_rows[-1]["snap"] if payload_rows else {}
    for _k, _v in fund_data.items():
        init_snap.setdefault(_k, _v)

    unified_interactive_html = f"""
    <style>
      .fx-root {{
        display: flex;
        gap: 6px;
        width: 100%;
        background: #000000;
        box-sizing: border-box;
        font-family: Arial, 'Microsoft JhengHei', sans-serif;
        color: #ffffff;
      }}
      html, body {{
        margin: 0;
        padding: 0;
        width: 100%;
        height: 100%;
        background: #000000;
        overflow: hidden;
      }}
      .fx-root {{
        display: flex;
        width: 100%;
        height: 100vh;
        max-height: 100vh;
        background: #000000;
        box-sizing: border-box;
        font-family: Arial, 'Microsoft JhengHei', sans-serif;
        color: #ffffff;
        overflow: hidden;
      }}
      #fx-chart-wrap {{
        position: relative;
        flex: 1;
        width: 100%;
        height: 100%;
        min-width: 0;
        background: #000000;
        user-select: none;
        overflow: hidden;
        outline: none;
      }}
    </style>

    <style>
      .v-hud-box {{
        position: absolute;
        top: 22px;
        left: 6px;
        background: rgba(10, 13, 18, 0.88);
        border: 1px solid rgba(0, 255, 255, 0.78);
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 13px;
        line-height: 1.28;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
        user-select: none;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.82);
        min-width: 134px;
        max-width: 166px;
        z-index: 15;
        display: block;
      }}
      .v-hud-box.v-hud-hidden {{
        display: none !important;
      }}
      .v-hud-date {{
        font-weight: 800;
        font-size: 13px;
        color: #FFFFFF;
        border-bottom: 1px solid rgba(255, 255, 255, 0.2);
        padding-bottom: 3px;
        margin-bottom: 3px;
        letter-spacing: 0.2px;
        text-align: left;
      }}
      .v-hud-row {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px;
        white-space: nowrap;
      }}
      .v-hud-label {{
        color: #CBD5E1;
        font-size: 12px;
        font-weight: 700;
      }}
      .v-hud-val {{
        font-size: 13px;
        font-weight: 800;
        text-align: right;
        flex: 0 0 auto;
      }}
      @media (max-width: 820px) {{
        .v-hud-box {{
          padding: 8px 11px;
          font-size: 14px;
          line-height: 1.32;
          min-width: 152px;
          max-width: 186px;
          border-radius: 8px;
          border-width: 1.6px;
        }}
        .v-hud-date {{
          font-size: 14px;
          margin-bottom: 3px;
          padding-bottom: 3px;
        }}
        .v-hud-row {{
          gap: 8px;
        }}
        .v-hud-label {{
          font-size: 13.5px;
        }}
        .v-hud-val {{
          font-size: 14px;
        }}
        .v-hud-measure-row {{
          margin-top: 3px;
          padding-top: 3px;
        }}
      }}
      .v-hud-measure-row {{
        margin-top: 2px;
        padding-top: 2px;
        border-top: 0.5px dashed rgba(255, 255, 255, 0.22);
      }}
      .v-up {{ color: #FF4444; }}
      .v-down {{ color: #00E64D; }}
      .v-accent {{ color: #FFD54F; }}
      .v-cyan {{ color: #00FFFF; }}
      .v-white {{ color: #FFFFFF; }}
    </style>
    <div class="fx-root">
      <div id="fx-chart-wrap" tabindex="0">
        <img id="fx-base-img" src="data:image/png;base64,{img_b64}" style="width:100%; height:100%; object-fit:fill; display:block; margin:0;" />
        <canvas id="fx-cross-canvas" style="position:absolute; top:0; left:0; width:100%; height:100%; cursor:crosshair; touch-action:none;"></canvas>
        <div class="v-hud-box v-hud-hidden" id="vHudBox">
          <div class="v-hud-date" id="vhDate">{init_snap.get("v_date_str", "2026/11/27")}</div>
          <div class="v-hud-row"><span class="v-hud-label">開   盤</span><span class="v-hud-val v-up" id="vhOpen">{init_snap.get("v_open_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">最   高</span><span class="v-hud-val v-up" id="vhHigh">{init_snap.get("v_high_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">最   低</span><span class="v-hud-val v-down" id="vhLow">{init_snap.get("v_low_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">收   盤</span><span class="v-hud-val v-up" id="vhClose">{init_snap.get("v_close_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">漲   跌</span><span class="v-hud-val v-up" id="vhChange">{init_snap.get("v_change_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">振   幅</span><span class="v-hud-val v-accent" id="vhAmp">{init_snap.get("v_amp_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">大   戶</span><span class="v-hud-val v-up" id="vhBig">{init_snap.get("v_big_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">羊   群</span><span class="v-hud-val v-down" id="vhSheep">{init_snap.get("v_sheep_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">波   段</span><span class="v-hud-val v-down" id="vhSwing">{init_snap.get("v_swing_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">均   線</span><span class="v-hud-val v-down" id="vhMa">{init_snap.get("v_ma_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">季   線</span><span class="v-hud-val v-down" id="vhQma">{init_snap.get("v_qma_str", "--")}</span></div>
          <div class="v-hud-row"><span class="v-hud-label">逆   序</span><span class="v-hud-val v-cyan" id="vhRev">{init_snap.get("v_rev_str", "1")}</span></div>
          <div class="v-hud-row v-hud-measure-row"><span class="v-hud-label">測   價</span><span class="v-hud-val v-accent" id="vhMeasPrice">--</span></div>
          <div class="v-hud-row"><span class="v-hud-label">測   差</span><span class="v-hud-val v-up" id="vhMeasDiff">--</span></div>
          <div class="v-hud-row"><span class="v-hud-label">測   幅</span><span class="v-hud-val v-up" id="vhMeasPct">--</span></div>
        </div>
      </div>

    </div>

    <script>
    (function() {{
      const rows = {rows_json};
      const feihuSteps = {feihu_steps_json};
      const wrap = document.getElementById("fx-chart-wrap");
      const img = document.getElementById("fx-base-img");
      const canvas = document.getElementById("fx-cross-canvas");
      const ctx = canvas.getContext("2d");

      const stockCode = {json.dumps(stock_id)};
      const stockName = {json.dumps(stock_name)};
      const isFourPane = {str(is_four_pane).lower()};
      const totalBars = rows.length;
      const xMinBar = {x_min_bar};
      const xMaxBar = {x_max_bar};
      const axX0 = {ax_x0};
      const axX1 = {ax_x1};
      const ax1TopFrac = {ax1_top_frac};
      const ax1BotFrac = {ax1_bot_frac};
      const pMinPlot = {p_min_plot};
      const pMaxPlot = {p_max_plot};
      const sub1TopFrac = {sub1_top_frac};
      const FONT_REG = "11.5px Arial, 'Microsoft JhengHei', sans-serif";
      const FONT_SM = "11px Arial, 'Microsoft JhengHei', sans-serif";
      const sub2TopFrac = {sub2_top_frac};
      const sub3TopFrac = {sub3_top_frac};

      let crosshairEnabled = true;
      let overlayHiddenByClick = false;
      let rulerArmed = false;
      let rulerStartIdx = null;
      let rulerEndIdx = null;
      let rulerPreviewIdx = null;
      let lockedAnchorPrice = null;
      let lockedAnchorIdx = null;
      let currentHoverPrice = null;
      let lastPointerClientX = null;
      let lastPointerClientY = null;
      let activeBarIdx = null;
      let activeLineY = null;

      function setEl(id, text, cls) {{
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = text;
        if (cls) el.className = cls;
      }}

      function calcRangeStats(idxA, idxB) {{
        if (idxA === null || idxB === null || totalBars <= 0) return null;
        const i1 = Math.max(0, Math.min(idxA, idxB));
        const i2 = Math.min(totalBars - 1, Math.max(idxA, idxB));
        const r1 = rows[i1];
        const r2 = rows[i2];
        if (!r1 || !r2) return null;

        const startClose = Number(r1.close);
        const endClose = Number(r2.close);
        const diffPts = endClose - startClose;
        const diffPct = startClose > 0 ? (diffPts / startClose) * 100 : 0;

        let maxH = -Infinity, minL = Infinity, sumVol = 0;
        for (let k = i1; k <= i2; k++) {{
          const h = Number(rows[k].high);
          const l = Number(rows[k].low);
          const v = Number(rows[k].vol || 0);
          if (h > maxH) maxH = h;
          if (l < minL) minL = l;
          sumVol += v;
        }}

        const barCount = i2 - i1 + 1;
        const ampPct = minL > 0 ? ((maxH - minL) / minL) * 100 : 0;
        const avgVol = barCount > 0 ? Math.round(sumVol / barCount) : 0;

        return {{
          i1, i2,
          startDate: r1.date,
          endDate: r2.date,
          barCount,
          startClose,
          endClose,
          diffPts,
          diffPct,
          maxH,
          minL,
          ampPct,
          sumVol: Math.round(sumVol),
          avgVol
        }};
      }}

      function updateDynamicSidePanel(r) {{
        const titleEl = document.getElementById("p-dyn-title");
        const rowsEl = document.getElementById("p-dyn-rows");
        if (!titleEl || !rowsEl) return;

        const targetEnd = (rulerEndIdx !== null) ? rulerEndIdx : rulerPreviewIdx;
        const st = (rulerStartIdx !== null && targetEnd !== null)
          ? calcRangeStats(rulerStartIdx, targetEnd)
          : null;

        if (st) {{
          const isUp = st.diffPts >= 0;
          const chgCls = isUp ? "t-val-red" : "t-val-green";
          const sgn = isUp ? "+" : "";
          const psgn = st.diffPct >= 0 ? "+" : "";
          const ampSign = isUp ? "+" : "-";
          titleEl.className = "terminal-title-ruler";
          titleEl.textContent = `【尺規區間統計 (${{st.barCount}}K)】`;
          rowsEl.innerHTML =
            `<div class="t-row"><span class="t-label">起訖:</span><span class="t-val-cyan">${{st.startDate.slice(5)}}~${{st.endDate.slice(5)}}</span></div>` +
            `<div class="t-row"><span class="t-label">區間漲跌:</span><span class="${{chgCls}}">${{sgn}}${{st.diffPts.toFixed(2)}} (${{psgn}}${{st.diffPct.toFixed(2)}}%)</span></div>` +
            `<div class="t-row"><span class="t-label">高低/振:</span><span class="${{chgCls}}">${{st.maxH.toFixed(1)}}/${{st.minL.toFixed(1)}} (${{ampSign}}${{st.ampPct.toFixed(1)}}%)</span></div>` +
            `<div class="t-row"><span class="t-label">累量/均:</span><span class="t-val-cyan">${{st.sumVol.toLocaleString()}} / ${{st.avgVol.toLocaleString()}}</span></div>`;
        }} else {{
          const s = (r && r.snap) ? r.snap : {{}};
          titleEl.className = "terminal-title";
          titleEl.textContent = "【當日漲跌與籌碼】";
          rowsEl.innerHTML =
            `<div class="t-row"><span class="t-label">當日漲跌:</span><span class="${{s.bar_chg_cls || "t-val-white"}}">${{s.bar_chg_str || "--"}}</span></div>` +
            `<div class="t-row"><span class="t-label">當日振幅:</span><span class="t-val-cyan">${{s.bar_amp_str || "--"}}</span></div>` +
            `<div class="t-row"><span class="t-label">大戶持股:</span><span class="t-val-red">${{s.big_str || "--"}}</span></div>` +
            `<div class="t-row"><span class="t-label">羊群持股:</span><span class="t-val-green">${{s.sheep_str || "--"}}</span></div>`;
        }}
      }}

      function setVerticalHudVisible(visible) {{
        const hudEl = document.getElementById("vHudBox");
        if (!hudEl) return;
        if (visible) {{
          hudEl.classList.remove("v-hud-hidden");
        }} else {{
          hudEl.classList.add("v-hud-hidden");
        }}
      }}

      function positionVerticalHudBox(cursorX, cursorY) {{
        const hudEl = document.getElementById("vHudBox");
        if (!hudEl) return;
        if (overlayHiddenByClick || cursorX === null || cursorX === undefined || !Number.isFinite(cursorX)) {{
          setVerticalHudVisible(false);
          return;
        }}
        setVerticalHudVisible(true);
        const b = getImgBounds();
        const plotLeft = b.left + b.width * axX0 + 4;
        const plotRight = b.left + b.width * axX1 - 6;
        const boxW = hudEl.offsetWidth || 148;
        const headerBaseY = b.top + b.height * (ax1TopFrac + 0.014);
        const topDockY = Math.round(headerBaseY + 38);

        // 智慧靠邊避讓：手指在左半邊時卡片停右上角，手指在右半邊時停左上角，絕不遮擋手指與K棒
        const midX = (plotLeft + plotRight) * 0.5;
        const nextLeft = (cursorX < midX)
          ? Math.max(plotLeft, plotRight - boxW)
          : plotLeft;

        hudEl.style.left = `${{Math.round(nextLeft)}}px`;
        hudEl.style.top = `${{topDockY}}px`;
      }}

      function updateVerticalHudBox(r, hoverPrice, cursorX, cursorY) {{
        if (!r || !r.snap) return;
        const s = r.snap;
        setEl("vhDate", s.v_date_str || r.date || "", "v-hud-date");
        setEl("vhOpen", s.v_open_str || "--", "v-hud-val v-up");
        setEl("vhHigh", s.v_high_str || "--", "v-hud-val v-up");
        setEl("vhLow", s.v_low_str || "--", "v-hud-val v-down");
        setEl("vhClose", s.v_close_str || "--", "v-hud-val v-up");

        const chgStr = s.v_change_str || "--";
        const chgIsNeg = String(chgStr).startsWith("-");
        setEl("vhChange", chgStr, "v-hud-val " + (chgIsNeg ? "v-down" : "v-up"));

        setEl("vhAmp", s.v_amp_str || "--", "v-hud-val v-accent");
        setEl("vhBig", s.v_big_str || "--", "v-hud-val v-up");
        setEl("vhSheep", s.v_sheep_str || "--", "v-hud-val v-down");

        const swingTxt = s.v_swing_str || "--";
        setEl("vhSwing", swingTxt, "v-hud-val " + (swingTxt.includes("多") ? "v-up" : "v-down"));

        const maTxt = s.v_ma_str || "--";
        setEl("vhMa", maTxt, "v-hud-val " + (maTxt.includes("多") ? "v-up" : "v-down"));

        const qmaTxt = s.v_qma_str || "--";
        setEl("vhQma", qmaTxt, "v-hud-val " + (qmaTxt.includes("多") ? "v-up" : "v-down"));

        setEl("vhRev", s.v_rev_str || "1", "v-hud-val v-cyan");

        const basePrice = (lockedAnchorPrice !== null && Number.isFinite(lockedAnchorPrice))
          ? lockedAnchorPrice
          : Number(r.close);
        const targetPrice = (hoverPrice !== null && Number.isFinite(hoverPrice))
          ? hoverPrice
          : Number(r.close);

        const diffPts = targetPrice - basePrice;
        const diffPct = basePrice > 0 ? (diffPts / basePrice) * 100.0 : 0.0;
        const isMeasUp = diffPts >= 0;
        const measCls = "v-hud-val " + (isMeasUp ? "v-up" : "v-down");
        const sgn = isMeasUp ? "+" : "";
        setEl("vhMeasPrice", targetPrice.toFixed(2), "v-hud-val v-accent");
        setEl("vhMeasDiff", `${{sgn}}${{diffPts.toFixed(2)}}`, measCls);
        setEl("vhMeasPct", `${{sgn}}${{diffPct.toFixed(2)}}%`, measCls);

        positionVerticalHudBox(cursorX, cursorY);
      }}

      function syncAnalysisPanel(r) {{
        if (!r || !r.snap) return;
        updateVerticalHudBox(r, currentHoverPrice, lastPointerClientX, lastPointerClientY);
      }}

      function syncSize() {{
        const w = wrap.clientWidth;
        const h = wrap.clientHeight;
        if (w > 0 && h > 0) {{
          canvas.width = w;
          canvas.height = h;
        }}
      }}

      function getImgBounds() {{
        const wRect = wrap.getBoundingClientRect();
        const iRect = img.getBoundingClientRect();
        return {{
          left: iRect.left - wRect.left,
          top: iRect.top - wRect.top,
          width: iRect.width,
          height: iRect.height
        }};
      }}

      function clientXToBarIdx(clientX, b) {{
        const plotLeft = b.left + b.width * axX0;
        const plotRight = b.left + b.width * axX1;
        const plotW = Math.max(10, plotRight - plotLeft);
        const wRect = wrap.getBoundingClientRect();
        const frac = ((clientX - wRect.left) - plotLeft) / plotW;
        const barPos = xMinBar + frac * (xMaxBar - xMinBar);
        return Math.max(0, Math.min(totalBars - 1, Math.round(barPos)));
      }}

      function barIdxToX(idx, plotLeft, plotW) {{
        const fracIdx = (idx - xMinBar) / (xMaxBar - xMinBar);
        return plotLeft + fracIdx * plotW;
      }}

      function drawOutlinedText(txt, xPos, yPos, color, fontStr, strokeW) {{
        ctx.save();
        ctx.font = (fontStr || FONT_REG).replace(/^bold\s+/i, "");
        ctx.textBaseline = "top";
        ctx.lineWidth = 1.0;
        ctx.strokeStyle = "rgba(0, 0, 0, 0.85)";
        ctx.strokeText(txt, xPos, yPos);
        ctx.fillStyle = color;
        ctx.fillText(txt, xPos, yPos);
        ctx.restore();
      }}

      function drawSharpText(txt, xPos, yPos, color, fontStr, align) {{
        ctx.save();
        ctx.font = (fontStr || FONT_SM).replace(/^bold\s+/i, "");
        ctx.textAlign = align || "left";
        ctx.textBaseline = "middle";
        ctx.lineWidth = 1.0;
        ctx.strokeStyle = "rgba(0, 0, 0, 0.85)";
        ctx.strokeText(txt, xPos, yPos);
        ctx.fillStyle = color;
        ctx.fillText(txt, xPos, yPos);
        ctx.restore();
      }}

      function yToPrice(yPos, b) {{
        const kTop = b.top + b.height * ax1TopFrac;
        const kBot = b.top + b.height * ax1BotFrac;
        if (kBot <= kTop || pMaxPlot <= pMinPlot) return null;
        if (yPos < kTop || yPos > kBot) return null;
        const ratio = (yPos - kTop) / (kBot - kTop);
        return pMaxPlot - ratio * (pMaxPlot - pMinPlot);
      }}

      function drawHorizontalPriceBadge(priceVal, lineX, lineY, plotLeft, plotRight, b) {{
        const priceTxt = priceVal.toFixed(2);
        ctx.save();
        ctx.font = FONT_SM;
        ctx.textBaseline = "middle";

        // 1. 右側 Y 軸即時價位牌
        const badgeW = Math.max(48, ctx.measureText(priceTxt).width + 10);
        const badgeH = 17;
        const badgeX = plotRight + 2;
        const badgeY = Math.max(
          b.top + b.height * ax1TopFrac,
          Math.min(b.top + b.height * ax1BotFrac - badgeH, lineY - badgeH / 2)
        );
        ctx.fillStyle = "#00ffff";
        ctx.fillRect(badgeX, badgeY, badgeW, badgeH);
        ctx.fillStyle = "#000000";
        ctx.textAlign = "center";
        ctx.fillText(priceTxt, badgeX + badgeW / 2, badgeY + badgeH / 2 + 0.5);

        // 2. 水平線旁即時價位標籤
        const tagTxt = `價 ${{priceTxt}}`;
        const tagW = ctx.measureText(tagTxt).width + 10;
        const tagH = 16;
        let tagX = lineX + 10;
        if (tagX + tagW > plotRight - 6) {{
          tagX = Math.max(plotLeft + 6, lineX - tagW - 10);
        }}
        let tagY = lineY - tagH - 4;
        if (tagY < b.top + b.height * ax1TopFrac + 2) {{
          tagY = lineY + 4;
        }}
        ctx.fillStyle = "rgba(10, 14, 22, 0.90)";
        ctx.strokeStyle = "#00ffff";
        ctx.lineWidth = 1;
        ctx.fillRect(tagX, tagY, tagW, tagH);
        ctx.strokeRect(tagX, tagY, tagW, tagH);
        ctx.fillStyle = "#ffff00";
        ctx.textAlign = "left";
        ctx.fillText(tagTxt, tagX + 5, tagY + tagH / 2 + 0.5);
        ctx.restore();
      }}

      function drawVerticalBarCard(barIdx, lineX, lineY, hoverPrice, plotLeft, plotRight, b) {{
        if (barIdx < 0 || barIdx >= totalBars) return;
        const r = rows[barIdx];
        const prevR = barIdx > 0 ? rows[barIdx - 1] : r;
        const closeVal = Number(r.close);
        const prevClose = Number(prevR.close);
        const highVal = Number(r.high);
        const lowVal = Number(r.low);
        const diffPts = closeVal - prevClose;
        const diffPct = prevClose > 0 ? (diffPts / prevClose) * 100 : 0;
        const ampPct = prevClose > 0 ? ((highVal - lowVal) / prevClose) * 100 : 0;
        const isUp = diffPts >= 0;
        const chgCol = isUp ? "#ff4444" : "#00e64d";
        const sgn = isUp ? "+" : "";

        const s = r.snap || {{}};
        const line1 = `${{r.date}}  收 ${{closeVal.toFixed(2)}}`;
        const line2 = `漲跌 ${{sgn}}${{diffPts.toFixed(2)}} (${{sgn}}${{diffPct.toFixed(2)}}%)`;
        const line3 = `高 ${{highVal.toFixed(2)}}  低 ${{lowVal.toFixed(2)}}  振 ${{ampPct.toFixed(2)}}%`;

        let line4 = `量 ${{Number(r.vol || 0).toLocaleString()}}  大戶 ${{s.big_str || "--"}}`;
        if (hoverPrice !== null && Number.isFinite(hoverPrice) && closeVal > 0) {{
          const vsClosePts = hoverPrice - closeVal;
          const vsClosePct = (vsClosePts / closeVal) * 100;
          const vSgn = vsClosePts >= 0 ? "+" : "";
          line4 = `距收盤 ${{vSgn}}${{vsClosePts.toFixed(2)}} (${{vSgn}}${{vsClosePct.toFixed(2)}}%)`;
        }}

        ctx.save();
        ctx.font = FONT_SM;
        const maxW = Math.max(
          ctx.measureText(line1).width,
          ctx.measureText(line2).width,
          ctx.measureText(line3).width,
          ctx.measureText(line4).width
        );
        const cardW = Math.ceil(maxW + 16);
        const cardH = 74;

        let cardX = lineX + 12;
        if (cardX + cardW > plotRight - 8) {{
          cardX = Math.max(plotLeft + 8, lineX - cardW - 12);
        }}

        const kTop = b.top + b.height * ax1TopFrac + 24;
        const kBot = b.top + b.height * ax1BotFrac - cardH - 6;
        let cardY = lineY ? (lineY - cardH / 2) : kTop;
        if (kBot > kTop) {{
          cardY = Math.max(kTop, Math.min(kBot, cardY));
        }} else {{
          cardY = kTop;
        }}

        ctx.fillStyle = "rgba(10, 14, 22, 0.90)";
        ctx.strokeStyle = isUp ? "rgba(255, 68, 68, 0.85)" : "rgba(0, 230, 77, 0.85)";
        ctx.lineWidth = 1;
        ctx.fillRect(cardX, cardY, cardW, cardH);
        ctx.strokeRect(cardX, cardY, cardW, cardH);

        drawSharpText(line1, cardX + 8, cardY + 10, "#ffffff", FONT_SM, "left");
        drawSharpText(line2, cardX + 8, cardY + 27, chgCol, FONT_SM, "left");
        drawSharpText(line3, cardX + 8, cardY + 44, "#00ffff", FONT_SM, "left");
        drawSharpText(line4, cardX + 8, cardY + 61, "#ffff00", FONT_SM, "left");
        ctx.restore();
      }}

      function drawTokensRow(tokens, startX, yPos, fontStr, baseGap, maxRightX) {{
        let curX = startX;
        (tokens || []).forEach((tk) => {{
          if (!tk || !tk.text) return;
          const w = ctx.measureText(tk.text).width;
          if (maxRightX && (curX + w) > maxRightX) return;
          drawOutlinedText(tk.text, curX, yPos, tk.color, fontStr, 1.4);
          const isLabel = tk.text.endsWith(":");
          curX += w + (isLabel ? 8.0 : (baseGap || 12.0));
        }});
      }}

      function renderInPlaceOverlay(r, drawLines, lineX, lineY, b) {{
        syncSize();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (!r || b.width <= 0 || b.height <= 0) return;

        const plotLeft = b.left + b.width * axX0;
        const plotRight = b.left + b.width * axX1;
        const maxTextRight = plotRight - 10;

        if (crosshairEnabled && drawLines && !overlayHiddenByClick) {{
          ctx.save();
          ctx.strokeStyle = "#00ffff";
          ctx.lineWidth = 1;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(lineX, b.top);
          ctx.lineTo(lineX, b.top + b.height);
          ctx.moveTo(plotLeft, lineY);
          ctx.lineTo(plotRight, lineY);
          ctx.stroke();
          ctx.restore();

          const hoverPrice = yToPrice(lineY, b);
          if (hoverPrice !== null && Number.isFinite(hoverPrice)) {{
            drawHorizontalPriceBadge(hoverPrice, lineX, lineY, plotLeft, plotRight, b);
          }}

          // 已由右上/左上智慧避讓精簡浮動查價卡 #vHudBox 顯示
        }}


        if (!overlayHiddenByClick && lockedAnchorPrice !== null && Number.isFinite(lockedAnchorPrice) && pMaxPlot > pMinPlot) {{
          const kTop = b.top + b.height * ax1TopFrac;
          const kBot = b.top + b.height * ax1BotFrac;
          if (kBot > kTop) {{
            const ratio = (pMaxPlot - lockedAnchorPrice) / (pMaxPlot - pMinPlot);
            const ancY = kTop + ratio * (kBot - kTop);
            ctx.save();
            ctx.strokeStyle = "#FFD54F";
            ctx.lineWidth = 1.2;
            ctx.setLineDash([5, 3]);
            ctx.beginPath();
            ctx.moveTo(plotLeft, ancY);
            ctx.lineTo(plotRight, ancY);
            ctx.stroke();
            ctx.setLineDash([]);

            const ancLbl = `起點 ${{lockedAnchorPrice.toFixed(2)}}`;
            ctx.font = FONT_SM;
            const lw = ctx.measureText(ancLbl).width + 10;
            const lh = 16;
            const hudApproxRight = plotLeft + 114;
            const minAncY = (b.top + b.height * (ax1TopFrac + 0.014)) + 38 + 205;
            const drawAncX = (ancY < minAncY) ? Math.max(plotLeft + 122, hudApproxRight + 8) : (plotLeft + 122);
            const drawAncY = Math.max(kTop + 2, ancY - lh - 2);
            ctx.fillStyle = "#FFD54F";
            ctx.fillRect(drawAncX, drawAncY, lw, lh);
            ctx.fillStyle = "#000000";
            ctx.textAlign = "left";
            ctx.textBaseline = "middle";
            ctx.fillText(ancLbl, drawAncX + 5, drawAncY + lh / 2 + 0.5);
            ctx.restore();
          }}
        }}

        const s = r.snap || {{}};
        const headerX = plotLeft + b.width * 0.010;
        const headerY = b.top + b.height * (ax1TopFrac + 0.014);

        const isCompactMobile = (b.width < 960 || b.height < 420);
        const fontHeaderDyn = b.width < 760
          ? "7.6px Arial, 'Microsoft JhengHei', sans-serif"
          : (b.width < 1180
            ? "9.2px Arial, 'Microsoft JhengHei', sans-serif"
            : "11.2px Arial, 'Microsoft JhengHei', sans-serif");
        const prefixTitle = `[${{stockCode}}] ${{stockName}}`;
        drawOutlinedText(prefixTitle, headerX, headerY, "#FFFFFF", fontHeaderDyn, 1.4);
        let hx = headerX + ctx.measureText(prefixTitle).width + 8.0;

        if (s.header_tokens && s.header_tokens.length > 0) {{
          s.header_tokens.forEach((ht) => {{
            if (!ht || !ht.text) return;
            drawOutlinedText(ht.text, hx, headerY, ht.color, fontHeaderDyn, 1.4);
            const isTag = ht.text.endsWith(":");
            const isPipe = ht.text === "｜";
            hx += ctx.measureText(ht.text).width + (isPipe ? 4.0 : (isTag ? 2.5 : 7.0));
          }});
        }} else {{
          drawOutlinedText(s.header_text || "", hx, headerY, "#FFFFFF", fontHeaderDyn, 1.4);
          hx += ctx.measureText(s.header_text || "").width + 8.0;
        }}

        const badgeTxt = s.trend_badge || "";
        drawOutlinedText(badgeTxt, hx + 4.0, headerY, s.trend_badge_color || "#FF3333", fontHeaderDyn, 1.4);
        hx += ctx.measureText(badgeTxt).width + 10.0;
        drawOutlinedText(`逆序:${{r.rev_no}}`, hx, headerY, "#00FFFF", fontHeaderDyn, 1.4);

        if (r.ma_items && r.ma_items.length > 0) {{
          const maY = headerY + (isCompactMobile ? 12 : 20);
          let curX = headerX;
          const fontMa = isCompactMobile
            ? "8.5px Arial, 'Microsoft JhengHei', sans-serif"
            : "12px Arial, 'Microsoft JhengHei', sans-serif";
          r.ma_items.forEach((m) => {{
            drawOutlinedText(m.text, curX, maY, m.color, fontMa, 1.4);
            curX += ctx.measureText(m.text).width + 16.0;
          }});
        }}

        function drawSoftGlowDot(cx, cy) {{
          ctx.save();
          const grad = ctx.createRadialGradient(cx, cy, 0.5, cx, cy, 4.5);
          grad.addColorStop(0, "rgba(255, 255, 255, 0.85)");
          grad.addColorStop(0.55, "rgba(226, 232, 240, 0.35)");
          grad.addColorStop(1, "rgba(255, 255, 255, 0.0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, 4.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
          ctx.beginPath();
          ctx.arc(cx, cy, 1.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }}

        const fontSub = b.width < 760
          ? "8.2px Arial, 'Microsoft JhengHei', sans-serif"
          : (isCompactMobile
            ? "9.5px Arial, 'Microsoft JhengHei', sans-serif"
            : "12px Arial, 'Microsoft JhengHei', sans-serif");
        const dotX = plotLeft + b.width * 0.004;
        if (isFourPane) {{
          const y1 = b.top + b.height * (sub1TopFrac + 0.014);
          const y2 = b.top + b.height * (sub2TopFrac + 0.014);
          const y3 = b.top + b.height * (sub3TopFrac + 0.014);
          drawSoftGlowDot(dotX, y1 + 6);
          drawSoftGlowDot(dotX, y2 + 6);
          drawSoftGlowDot(dotX, y3 + 6);
          drawTokensRow(s.ind_tokens, headerX, y1, fontSub, 12.0, maxTextRight);
          drawTokensRow(s.sub2_tokens, headerX, y2, fontSub, 12.0, maxTextRight);
          drawTokensRow(s.sub3_tokens, headerX, y3, fontSub, 12.0, maxTextRight);
        }} else {{
          const y1 = b.top + b.height * (sub1TopFrac + 0.016);
          const y2 = b.top + b.height * (sub2TopFrac + 0.016);
          drawSoftGlowDot(dotX, y1 + 6);
          drawSoftGlowDot(dotX, y2 + 6);
          drawTokensRow(s.ind_tokens, headerX, y1, fontSub, 12.0, maxTextRight);
          drawTokensRow(s.vol_tokens, headerX, y2, fontSub, 12.0, maxTextRight);
        }}
      }}

      function moveCrosshairToBar(idx, keepLineY) {{
        const b = getImgBounds();
        if (b.width <= 0 || b.height <= 0 || totalBars <= 0) return;

        const clampedIdx = Math.max(0, Math.min(totalBars - 1, idx));
        activeBarIdx = clampedIdx;
        const r = rows[clampedIdx];
        if (rulerStartIdx !== null && rulerEndIdx === null) rulerPreviewIdx = clampedIdx;

        overlayHiddenByClick = false;
        crosshairEnabled = true;

        const plotLeft = b.left + b.width * axX0;
        const plotRight = b.left + b.width * axX1;
        const plotW = Math.max(10, plotRight - plotLeft);
        const wRect = wrap.getBoundingClientRect();

        const lineX = barIdxToX(clampedIdx, plotLeft, plotW);
        let lineY = (keepLineY !== null && keepLineY !== undefined && Number.isFinite(keepLineY))
          ? keepLineY
          : activeLineY;
        if (lineY === null || lineY === undefined || !Number.isFinite(lineY)) {{
          const kTop = b.top + b.height * ax1TopFrac;
          const kBot = b.top + b.height * ax1BotFrac;
          const closeNum = Number(r.close);
          if (kBot > kTop && pMaxPlot > pMinPlot && Number.isFinite(closeNum)) {{
            const ratio = (pMaxPlot - closeNum) / (pMaxPlot - pMinPlot);
            lineY = Math.max(kTop, Math.min(kBot, kTop + ratio * (kBot - kTop)));
          }} else {{
            lineY = b.top + b.height * 0.35;
          }}
        }}
        activeLineY = lineY;
        lastPointerClientX = wRect.left + lineX;
        lastPointerClientY = wRect.top + lineY;

        const hp = yToPrice(lineY, b);
        currentHoverPrice = (hp !== null && Number.isFinite(hp)) ? hp : Number(r.close);

        renderInPlaceOverlay(r, true, lineX, lineY, b);
        syncAnalysisPanel(r);
        positionVerticalHudBox(lineX, lineY);
      }}

      function onHover(clientX, clientY) {{
        lastPointerClientX = clientX;
        lastPointerClientY = clientY;
        const b = getImgBounds();
        if (b.width <= 0 || b.height <= 0 || totalBars <= 0) return;

        const idx = clientXToBarIdx(clientX, b);
        activeBarIdx = idx;
        const r = rows[idx];
        if (rulerStartIdx !== null && rulerEndIdx === null) rulerPreviewIdx = idx;

        if (overlayHiddenByClick) {{
          currentHoverPrice = null;
          renderInPlaceOverlay(r, false, 0, 0, b);
          syncAnalysisPanel(r);
          setVerticalHudVisible(false);
          return;
        }}

        const plotLeft = b.left + b.width * axX0;
        const plotRight = b.left + b.width * axX1;
        const plotW = Math.max(10, plotRight - plotLeft);
        const wRect = wrap.getBoundingClientRect();

        const lineX = barIdxToX(idx, plotLeft, plotW);
        const lineY = clientY ? (clientY - wRect.top) : (b.top + b.height * 0.35);
        activeLineY = lineY;
        const hp = yToPrice(lineY, b);
        currentHoverPrice = (hp !== null && Number.isFinite(hp)) ? hp : Number(r.close);

        renderInPlaceOverlay(r, crosshairEnabled, lineX, lineY, b);
        syncAnalysisPanel(r);
        positionVerticalHudBox(lineX, lineY);
      }}

      function fitIframeToViewport() {{
        try {{
          if (window.frameElement && window.parent) {{
            const parentH = window.parent.innerHeight || document.documentElement.clientHeight;
            const rect = window.frameElement.getBoundingClientRect();
            const availH = Math.max(220, Math.floor(parentH - rect.top - 2));
            if (Math.abs(window.frameElement.clientHeight - availH) > 2) {{
              window.frameElement.style.height = availH + "px";
              window.frameElement.setAttribute("height", String(availH));
            }}
          }}
        }} catch (e) {{}}
      }}

      function initDefault() {{
        fitIframeToViewport();
        setVerticalHudVisible(false);
        const b = getImgBounds();
        if (totalBars > 0 && b.width > 0) {{
          const latest = rows[totalBars - 1];
          renderInPlaceOverlay(latest, false, 0, 0, b);
          syncAnalysisPanel(latest);
        }}
      }}

      img.addEventListener("load", initDefault);
      window.addEventListener("resize", initDefault);
      try {{
        if (window.parent) {{
          window.parent.addEventListener("resize", initDefault);
        }}
      }} catch (e) {{}}
      setTimeout(initDefault, 50);
      setTimeout(initDefault, 220);

      let leftMouseDownActive = false;
      let leftMouseStartX = 0;
      let leftMouseStartY = 0;
      let leftMouseDragged = false;
      let leftDragAccumSteps = 0;

      canvas.addEventListener("mousedown", function(e) {{
        if (e.button !== 0) return;
        wrap.focus();
        const b = getImgBounds();
        const idx = clientXToBarIdx(e.clientX, b);

        if (rulerArmed || e.shiftKey) {{
          if (rulerStartIdx === null || rulerEndIdx !== null) {{
            rulerStartIdx = idx;
            rulerEndIdx = null;
          }} else {{
            rulerEndIdx = idx;
          }}
          rulerPreviewIdx = idx;
          onHover(e.clientX, e.clientY);
          return;
        }}

        if (rulerStartIdx !== null && rulerEndIdx !== null) {{
          rulerStartIdx = null;
          rulerEndIdx = null;
          rulerPreviewIdx = null;
          onHover(e.clientX, e.clientY);
          return;
        }}

        leftMouseDownActive = true;
        leftMouseStartX = e.clientX;
        leftMouseStartY = e.clientY;
        leftMouseDragged = false;
        leftDragAccumSteps = 0;
      }});

      window.addEventListener("mousemove", function(e) {{
        if (!leftMouseDownActive) return;
        const dx = e.clientX - leftMouseStartX;
        const dy = e.clientY - leftMouseStartY;
        if (Math.abs(dx) > 6 || Math.abs(dy) > 6) {{
          leftMouseDragged = true;
        }}
        if (!leftMouseDragged) return;

        const b = getImgBounds();
        const plotW = Math.max(100, b.width * (axX1 - axX0));
        const pxPerBar = plotW / Math.max(10, totalBars);
        const stepBars = Math.max(5, Math.round(totalBars / 8));
        const steps = Math.trunc(dx / (pxPerBar * stepBars));
        if (steps !== leftDragAccumSteps) {{
          const diffSteps = steps - leftDragAccumSteps;
          leftDragAccumSteps = steps;
          if (diffSteps > 0) {{
            for (let i = 0; i < diffSteps; i++) triggerPanStep(-1);
          }} else if (diffSteps < 0) {{
            for (let i = 0; i < Math.abs(diffSteps); i++) triggerPanStep(+1);
          }}
        }}
      }});

      window.addEventListener("mouseup", function(e) {{
        if (!leftMouseDownActive || e.button !== 0) return;
        const wasDragged = leftMouseDragged;
        leftMouseDownActive = false;
        leftMouseDragged = false;
        leftDragAccumSteps = 0;
        if (wasDragged) return;

        const b = getImgBounds();
        const idx = clientXToBarIdx(e.clientX, b);
        const wRect = wrap.getBoundingClientRect();
        const clickY = e.clientY - wRect.top;
        const clickPrice = yToPrice(clickY, b);
        if (!overlayHiddenByClick) {{
          overlayHiddenByClick = true;
          lockedAnchorPrice = null;
          lockedAnchorIdx = null;
          currentHoverPrice = null;
          renderInPlaceOverlay(rows[idx], false, 0, 0, b);
          syncAnalysisPanel(rows[idx]);
          setVerticalHudVisible(false);
        }} else {{
          overlayHiddenByClick = false;
          lockedAnchorPrice = (clickPrice !== null && Number.isFinite(clickPrice)) ? clickPrice : Number(rows[idx].close);
          lockedAnchorIdx = idx;
          crosshairEnabled = true;
          onHover(e.clientX, e.clientY);
        }}
      }});

      canvas.addEventListener("mousemove", function(e) {{
        onHover(e.clientX, e.clientY);
      }});

      canvas.addEventListener("mouseleave", function() {{
        setVerticalHudVisible(false);
        const b = getImgBounds();
        if (totalBars > 0 && b.width > 0) {{
          const latest = rows[totalBars - 1];
          renderInPlaceOverlay(latest, false, 0, 0, b);
          syncAnalysisPanel(latest);
        }}
      }});

      let touchMovedFlag = false;
      let touchStartX = 0;
      let touchStartY = 0;

      function getTouchPos(e) {{
        const t = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]);
        return t ? {{ x: t.clientX, y: t.clientY }} : null;
      }}

      canvas.addEventListener("touchstart", function(e) {{
        const pos = getTouchPos(e);
        if (!pos) return;
        e.preventDefault();
        wrap.focus();
        touchMovedFlag = false;
        touchStartX = pos.x;
        touchStartY = pos.y;

        const b = getImgBounds();
        const idx = clientXToBarIdx(pos.x, b);
        const wRect = wrap.getBoundingClientRect();
        const tapY = pos.y - wRect.top;
        const tapPrice = yToPrice(tapY, b);

        if (rulerArmed) {{
          if (rulerStartIdx === null || rulerEndIdx !== null) {{
            rulerStartIdx = idx;
            rulerEndIdx = null;
          }} else {{
            rulerEndIdx = idx;
          }}
          rulerPreviewIdx = idx;
        }} else if (overlayHiddenByClick) {{
          overlayHiddenByClick = false;
          lockedAnchorPrice = (tapPrice !== null && Number.isFinite(tapPrice)) ? tapPrice : Number(rows[idx].close);
          lockedAnchorIdx = idx;
        }}
        crosshairEnabled = true;
        onHover(pos.x, pos.y);
      }}, {{ passive: false }});

      canvas.addEventListener("touchmove", function(e) {{
        const pos = getTouchPos(e);
        if (!pos) return;
        e.preventDefault();
        if (Math.abs(pos.x - touchStartX) > 4 || Math.abs(pos.y - touchStartY) > 4) {{
          touchMovedFlag = true;
        }}
        overlayHiddenByClick = false;
        crosshairEnabled = true;
        onHover(pos.x, pos.y);
      }}, {{ passive: false }});

      canvas.addEventListener("touchend", function(e) {{
        const pos = getTouchPos(e);
        if (!pos) return;
        if (!touchMovedFlag && !rulerArmed) {{
          // 純輕點（未左右拖曳）可切換顯示/隱藏查價卡
          const b = getImgBounds();
          const idx = clientXToBarIdx(pos.x, b);
          if (!overlayHiddenByClick && lockedAnchorIdx !== null && lockedAnchorIdx === idx) {{
            overlayHiddenByClick = true;
            lockedAnchorPrice = null;
            lockedAnchorIdx = null;
            currentHoverPrice = null;
            renderInPlaceOverlay(rows[idx], false, 0, 0, b);
            syncAnalysisPanel(rows[idx]);
            setVerticalHudVisible(false);
            return;
          }}
          lockedAnchorIdx = idx;
        }}
        onHover(pos.x, pos.y);
      }}, {{ passive: true }});

      function triggerFeihuStep(dir) {{
        const curBars = totalBars;
        let nextBars = curBars;
        if (dir < 0) {{
          const smaller = feihuSteps.filter((v) => v < curBars);
          nextBars = smaller.length > 0 ? smaller[smaller.length - 1] : feihuSteps[0];
        }} else {{
          const larger = feihuSteps.filter((v) => v > curBars);
          nextBars = larger.length > 0 ? larger[0] : feihuSteps[feihuSteps.length - 1];
        }}
        if (nextBars === curBars) return;

        const targetBtnText = dir < 0 ? "↓縮" : "↑擴";
        try {{
          const parentDoc = window.parent && window.parent.document;
          if (parentDoc) {{
            const btns = Array.from(parentDoc.querySelectorAll("button"));
            const matchBtn = btns.find((b) => (b.innerText || "").trim() === targetBtnText);
            if (matchBtn) matchBtn.click();
          }}
        }} catch (err) {{
          console.log("跳動觸發:", err);
        }}
      }}

      let isPanDragging = false;
      let panDragStartX = 0;
      let panLastStepDelta = 0;

      function triggerPanStep(dir) {{
        const targetBtnText = dir < 0 ? "←平" : "平→";
        try {{
          const parentDoc = window.parent && window.parent.document;
          if (parentDoc) {{
            const btns = Array.from(parentDoc.querySelectorAll("button"));
            const matchBtn = btns.find((b) => (b.innerText || "").trim() === targetBtnText);
            if (matchBtn) matchBtn.click();
          }}
        }} catch (err) {{
          console.log("平移觸發:", err);
        }}
      }}

      canvas.addEventListener("mousedown", function(e) {{
        if (e.button === 1 || (e.button === 0 && (e.altKey || e.ctrlKey || e.metaKey))) {{
          e.preventDefault();
          isPanDragging = true;
          panDragStartX = e.clientX;
          panLastStepDelta = 0;
        }}
      }}, true);

      window.addEventListener("mousemove", function(e) {{
        if (!isPanDragging) return;
        const b = getImgBounds();
        const plotW = Math.max(100, b.width * (axX1 - axX0));
        const pxPerBar = plotW / Math.max(10, totalBars);
        const dx = e.clientX - panDragStartX;
        const stepBars = Math.max(5, Math.round(totalBars / 8));
        const steps = Math.trunc(dx / (pxPerBar * stepBars));
        if (steps !== panLastStepDelta) {{
          const diffSteps = steps - panLastStepDelta;
          panLastStepDelta = steps;
          if (diffSteps > 0) {{
            for (let i = 0; i < diffSteps; i++) triggerPanStep(-1);
          }} else if (diffSteps < 0) {{
            for (let i = 0; i < Math.abs(diffSteps); i++) triggerPanStep(+1);
          }}
        }}
      }});

      window.addEventListener("mouseup", function() {{
        isPanDragging = false;
        panLastStepDelta = 0;
      }});

      wrap.addEventListener("keydown", function(e) {{
        if (e.key === "Escape") {{
          rulerStartIdx = null;
          rulerEndIdx = null;
          rulerPreviewIdx = null;
          lockedAnchorPrice = null;
          lockedAnchorIdx = null;
          currentHoverPrice = null;
          activeBarIdx = null;
          activeLineY = null;
          initDefault();
        }} else if (e.key === "ArrowUp") {{
          e.preventDefault();
          triggerFeihuStep(+1);
        }} else if (e.key === "ArrowDown") {{
          e.preventDefault();
          triggerFeihuStep(-1);
        }} else if (e.key === "ArrowLeft" && e.shiftKey) {{
          e.preventDefault();
          triggerPanStep(-1);
        }} else if (e.key === "ArrowRight" && e.shiftKey) {{
          e.preventDefault();
          triggerPanStep(+1);
        }} else if (e.key === "ArrowLeft" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) {{
          e.preventDefault();
          e.stopPropagation();
          const baseIdx = (activeBarIdx !== null && Number.isFinite(activeBarIdx))
            ? activeBarIdx
            : (totalBars - 1);
          moveCrosshairToBar(baseIdx - 1, activeLineY);
        }} else if (e.key === "ArrowRight" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) {{
          e.preventDefault();
          e.stopPropagation();
          const baseIdx = (activeBarIdx !== null && Number.isFinite(activeBarIdx))
            ? activeBarIdx
            : (totalBars - 1);
          moveCrosshairToBar(baseIdx + 1, activeLineY);
        }}
      }});
    }})();
    </script>
    """
    chart_iframe_height = 520 if IS_MOBILE_UI else 618
    components.html(unified_interactive_html, height=chart_iframe_height, scrolling=False)

    if IS_MOBILE_UI and st.session_state.get("m_val_mode", "關閉") != "關閉":
        _m_mode = st.session_state["m_val_mode"]
        if _m_mode == "ROE表" or _clean_code(stock_id) == "99991":
            st.session_state["m_val_mode"] = "關閉"
            st.session_state.app_mode_state = "📊 基本面與圖表"
            st.rerun()
        else:
            _tab4_fund = fetch_stock_fundamentals(stock_id)
            _fb_eps4q, _fb_q1, _fb_q_labels, _fb_q_vals = _fetch_fubon_4q_eps(stock_id)
            _hist_60 = fetch_raw_history(stock_id, "日線", 60)
            with st.expander(f"📊 估價檢視（{_m_mode}）", expanded=True):
                if "render_fundamental_tab_stock" in globals():
                    render_fundamental_tab_stock(
                        stock_id=stock_id,
                        stock_name=stock_name,
                        tab4_fund=_tab4_fund,
                        fb_eps4q=_fb_eps4q,
                        fb_q_labels=_fb_q_labels,
                        fb_q_vals=_fb_q_vals,
                        hist_60=_hist_60,
                    )
                else:
                    st.info("目前版本尚未載入 render_fundamental_tab_stock，請改至上方「基本面」分頁檢視。")


# =========================================================
# 分頁二：⚡ 9大策略選股
# =========================================================
elif app_mode == "⚡ 9大策略選股":
    strat_cols = st.columns(len(ALL_STRATEGIES))
    for idx, strat_name in enumerate(ALL_STRATEGIES):
        with strat_cols[idx]:
            is_active = st.session_state.selected_synth_strat == strat_name
            btn_label = f"🔥 {strat_name}" if is_active else strat_name
            if st.button(btn_label, key=f"strat_btn_{idx}", use_container_width=True):
                st.session_state.selected_synth_strat = strat_name
                st.rerun()

    selected_strat = st.session_state.selected_synth_strat

    vol_mult_options = [500 * (2**i) for i in range(6)]
    val_up_options = [1.4, 1.8]

    dw_choice_cur = st.session_state.get("dw_choice_select", "日")
    min_dw_vol_cur = st.session_state.get("dw_vol_mult", 500)
    min_dw_val_cur = st.session_state.get("dw_val_up_sel", 1.4)

    is_dw_active = (min_dw_vol_cur != 500) or (
        abs(float(min_dw_val_cur) - 1.4) > 1e-6
    )
    tag_cls = "gold-tag-active" if is_dw_active else "gold-tag-idle"

    if os.path.exists(OUTPUT_CSV):
        try:
            df_res = pd.read_csv(OUTPUT_CSV, dtype={"代碼": str})
        except Exception:
            df_res = pd.DataFrame(columns=["策略名稱", "代碼"])
    else:
        df_res = pd.DataFrame(columns=["策略名稱", "代碼"])

    raw_strat_df = (
        df_res[df_res["策略名稱"] == selected_strat].copy()
        if not df_res.empty and "策略名稱" in df_res.columns
        else pd.DataFrame(columns=["策略名稱", "代碼"])
    )

    has_raw_candidates = not (
        raw_strat_df.empty
        or (
            len(raw_strat_df) == 1
            and raw_strat_df.iloc[0]["代碼"] in ["無", "無符合股票"]
        )
    )

    period_arg = "週線" if dw_choice_cur == "周" else "日線"
    col_v_name = f"最新{dw_choice_cur}量(張)"
    col_val_name = f"{dw_choice_cur}量比"
    is_bottom_qt_strat = (selected_strat == "主力底部吃貨")
    qt_ratio_min_cur = float(st.session_state.get("qt_bottom_ratio_min", 1.0))

    if not has_raw_candidates:
        filtered_df = pd.DataFrame(columns=["策略名稱", "代碼"])
        status_msg = f"【{selected_strat}】尚無符合"
    else:
        filtered_df = raw_strat_df.copy()
        if "代碼" in filtered_df.columns:
            filtered_df["名稱"] = (
                filtered_df["代碼"]
                .astype(str)
                .str.zfill(4)
                .map(ID_TO_NAME)
                .fillna("")
            )
            metrics_rows = []
            for _, r_item in filtered_df.iterrows():
                raw_c = str(r_item["代碼"]).strip()
                if raw_c in ["", "無", "無符合股票"]:
                    base_m = {col_v_name: None, col_val_name: None}
                    if is_bottom_qt_strat:
                        base_m.update({
                            "最新Q/T": None,
                            "QT5日均線": None,
                            "Q/T倍數": None,
                            "Q/T連增日": None,
                            "_qt_ok": False,
                        })
                    metrics_rows.append(base_m)
                    continue
                c_code = raw_c.zfill(4) if raw_c.isdigit() else raw_c
                try:
                    df_c, _, _, c_v, _, v_rat = get_continuous_stock_df(
                        c_code, target_days=30, period_type=period_arg
                    )
                    m_dict = {
                        col_v_name: int(round(float(c_v))),
                        col_val_name: round(float(v_rat), 2),
                    }
                    if is_bottom_qt_strat:
                        qt_info = _eval_qt_bottom_accum_metrics(df_c, min_streak=3, min_qt_ratio=qt_ratio_min_cur)
                        if qt_info:
                            m_dict.update({
                                "最新Q/T": qt_info["qt_now"],
                                "QT5日均線": qt_info["qt_ma_now"],
                                "Q/T倍數": qt_info["qt_ratio"],
                                "Q/T連增日": qt_info["qt_streak"],
                                "_qt_ok": qt_info["passed"],
                            })
                        else:
                            m_dict.update({
                                "最新Q/T": None,
                                "QT5日均線": None,
                                "Q/T倍數": None,
                                "Q/T連增日": 0,
                                "_qt_ok": False,
                            })
                    metrics_rows.append(m_dict)
                except Exception:
                    err_m = {col_v_name: None, col_val_name: None}
                    if is_bottom_qt_strat:
                        err_m.update({
                            "最新Q/T": None,
                            "QT5日均線": None,
                            "Q/T倍數": None,
                            "Q/T連增日": 0,
                            "_qt_ok": False,
                        })
                    metrics_rows.append(err_m)

            if metrics_rows:
                filtered_df = pd.concat(
                    [
                        filtered_df.reset_index(drop=True),
                        pd.DataFrame(metrics_rows).reset_index(drop=True),
                    ],
                    axis=1,
                )
                keep_mask = pd.Series([True] * len(filtered_df))
                if col_v_name in filtered_df.columns:
                    keep_mask = keep_mask & (
                        filtered_df[col_v_name].fillna(0) > min_dw_vol_cur
                    )
                if col_val_name in filtered_df.columns:
                    keep_mask = keep_mask & (
                        filtered_df[col_val_name].fillna(0.0)
                        > float(min_dw_val_cur)
                    )
                if is_bottom_qt_strat and "_qt_ok" in filtered_df.columns:
                    keep_mask = keep_mask & filtered_df["_qt_ok"].fillna(False)

                filtered_df = filtered_df[keep_mask].reset_index(drop=True)
                if "_qt_ok" in filtered_df.columns:
                    filtered_df = filtered_df.drop(columns=["_qt_ok"])

        qt_suffix = "｜QT>均線且連3日↑" if is_bottom_qt_strat else ""
        status_msg = (
            f"【{selected_strat}｜{dw_choice_cur}{qt_suffix}】{len(filtered_df)}檔"
            if not filtered_df.empty
            else (
                f"【{selected_strat}｜{dw_choice_cur}{qt_suffix}】0檔"
                if has_raw_candidates
                else f"【{selected_strat}】尚無符合"
            )
        )

    f_cols = st.columns(10 if is_bottom_qt_strat else 8, gap="small")

    with f_cols[0]:
        st.markdown(
            f'<span class="gold-row-anchor"></span><div class="gold-status-text">{status_msg}</div>',
            unsafe_allow_html=True,
        )
    with f_cols[1]:
        st.markdown(
            '<div class="gold-tag-box gold-dw-label">日/周</div>',
            unsafe_allow_html=True,
        )
    with f_cols[2]:
        st.selectbox(
            "日周",
            ["日", "周"],
            index=0,
            key="dw_choice_select",
            label_visibility="collapsed",
        )
    with f_cols[3]:
        st.markdown(
            f'<div class="gold-tag-box {tag_cls}">成交量&gt;</div>',
            unsafe_allow_html=True,
        )
    with f_cols[4]:
        st.selectbox(
            "成交量倍數",
            vol_mult_options,
            index=0,
            key="dw_vol_mult",
            label_visibility="collapsed",
        )
    with f_cols[5]:
        st.markdown(
            f'<div class="gold-tag-box {tag_cls}">值&gt;</div>',
            unsafe_allow_html=True,
        )
    with f_cols[6]:
        st.selectbox(
            "值門檻",
            val_up_options,
            index=0,
            key="dw_val_up_sel",
            label_visibility="collapsed",
        )
    if is_bottom_qt_strat:
        with f_cols[7]:
            st.markdown(
                '<div class="gold-tag-box gold-tag-active">QT倍數≥</div>',
                unsafe_allow_html=True,
            )
        with f_cols[8]:
            st.selectbox(
                "QT倍數門檻",
                [1.0, 1.2, 1.45, 1.5],
                index=0,
                key="qt_bottom_ratio_min",
                label_visibility="collapsed",
            )
        with f_cols[9]:
            if st.button("🔄 重整", key="btn_refresh_dw_vol"):
                fetch_raw_history.clear()
                st.rerun()
    else:
        with f_cols[7]:
            if st.button("🔄 重整", key="btn_refresh_dw_vol"):
                fetch_raw_history.clear()
                st.rerun()

    if has_raw_candidates and not filtered_df.empty:
        event = st.dataframe(
            filtered_df,
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
        )
        selected_rows = event.selection.rows if hasattr(event, "selection") else []
        if selected_rows:
            row_idx = selected_rows[0]
            raw_code = str(filtered_df.iloc[row_idx]["代碼"]).strip()
            target_name = (
                str(filtered_df.iloc[row_idx]["名稱"])
                if "名稱" in filtered_df.columns
                else ""
            )
            matched_idx = find_stock_index_by_code(raw_code)
            if (
                matched_idx != -1
                and st.session_state.selected_index != matched_idx
            ):
                st.session_state.selected_index = matched_idx
                st.session_state.stock_select_version += 1

            display_code = raw_code.zfill(4) if raw_code.isdigit() else raw_code
            st.markdown("---")
            st.markdown(
                f"👉 您目前選中：**`{display_code}` {target_name}**，請選擇要直達的功能區："
            )

            nav_col1, nav_col2, nav_col3 = st.columns(3)
            with nav_col1:
                if st.button(
                    "📈 1. 直達個股籌碼圖表",
                    key="go_chart_from_strat",
                    use_container_width=True,
                ):
                    if matched_idx != -1:
                        st.session_state.selected_index = matched_idx
                        st.session_state.stock_select_version += 1
                    st.session_state.app_mode_state = "📈 個股籌碼圖表"
                    st.rerun()
            with nav_col2:
                if st.button(
                    "📊 2. 直達基本面與圖表",
                    key="go_fund_from_strat",
                    use_container_width=True,
                ):
                    if matched_idx != -1:
                        st.session_state.selected_index = matched_idx
                        st.session_state.stock_select_version += 1
                    st.session_state.app_mode_state = "📊 基本面與圖表"
                    st.rerun()
            with nav_col3:
                if st.button(
                    "⚡ 3. 留在9大策略選股",
                    key="stay_strat",
                    use_container_width=True,
                ):
                    st.rerun()

# =========================================================
# 分頁三：📋 大戶總表 (含大戶與羊群秒速籌碼選股 + 籌碼增幅榜)
# =========================================================
elif app_mode == "📋 大戶總表":
    st.markdown(
        '<p class="sub-header-14">⚡ 大戶與羊群秒速籌碼選股（CSV 無資料時自動改抓快取/總表，取前 10 檔）</p>',
        unsafe_allow_html=True,
    )

    col_s1, col_s2, col_s3, col_s4 = st.columns([1.4, 1.3, 1.3, 1.1])
    with col_s1:
        cross_type = st.radio(
            "選擇型態",
            ["🚀 黃金交叉 (大戶增)", "⚠️ 死亡交叉 (大戶減)"],
            horizontal=True,
            label_visibility="collapsed",
            key="chip_cross_type",
        )
    with col_s2:
        thresh_input = st.number_input(
            "近1週大戶變動 (>=)",
            min_value=-20.0,
            max_value=50.0,
            value=float(st.session_state.chip_1w_threshold_val),
            step=0.05,
            format="%.2f",
            key="chip_1w_thresh_input",
        )
        st.session_state.chip_1w_threshold_val = float(thresh_input)
    with col_s3:
        run_btn = st.button(
            "🚀 執行籌碼過濾（前10檔）",
            type="primary",
            use_container_width=True,
            key="btn_run_chip_screen",
        )
    with col_s4:
        if st.button(
            "📌 重設基準 0.00",
            use_container_width=True,
            key="btn_sync_csv_thresh",
        ):
            st.session_state.chip_1w_threshold_val = 0.00
            st.rerun()

    st.caption(
        f"📌 基準 `>= {st.session_state.chip_1w_threshold_val:.2f}`（最多取前 10 檔；若 `{SIGNAL_CSV_PATH}` 為「無資料」，會自動改抓快取或 Excel 總表計算）"
    )

    if run_btn:
        is_golden = "黃金交叉" in cross_type
        th_val = float(st.session_state.chip_1w_threshold_val)
        st.session_state.screened_results = _filter_chip_candidates(
            is_golden, th_val
        )
        if not st.session_state.screened_results:
            st.warning(
                f"目前 `近1週大戶變動 >= {th_val:.2f}` 無符合標的（若 `{SIGNAL_CSV_PATH}` 顯示「無資料」，請先執行集保抓取腳本更新 CSV 或快取）。"
            )

    if st.session_state.screened_results:
        df_chip_res = pd.DataFrame(st.session_state.screened_results)
        st.markdown(
            f'<div style="color:#4ADE80; font-size:13px; font-weight:bold; margin:4px 0 4px 0;">'
            f'✅ 共選出前 {len(df_chip_res)} 檔（點股票列直達「個股籌碼圖表」，或點右側「神秘金字塔」看趨勢圖）：</div>',
            unsafe_allow_html=True,
        )
        chip_tbl_h = min(38 + len(df_chip_res) * 35, 260)
        chip_event = st.dataframe(
            df_chip_res,
            column_config={
                "神秘金字塔": st.column_config.LinkColumn(
                    "🔗 神秘金字塔", display_text="📈 神秘金字塔"
                )
            },
            height=chip_tbl_h,
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="df_chip_screen_table",
        )
        chip_selected_rows = (
            chip_event.selection.rows if hasattr(chip_event, "selection") else []
        )
        if chip_selected_rows:
            c_idx = chip_selected_rows[0]
            _jump_to_chart_with_code(
                str(df_chip_res.iloc[c_idx]["代碼"]).strip(),
                str(df_chip_res.iloc[c_idx]["名稱"]).strip()
                if "名稱" in df_chip_res.columns
                else "",
            )

    st.markdown("<hr style='margin: 8px 0; border-color: #334155;'>", unsafe_allow_html=True)

    # 緊跟在執行籌碼過濾之後顯示「籌碼增幅榜」（不可刪除）
    if os.path.exists(EXCEL_FILENAME):
        try:
            df_meta = pd.read_excel(
                EXCEL_FILENAME, sheet_name="大戶增幅前15名", nrows=1, header=None
            )
            week_info = (
                str(df_meta.iloc[0, 0])
                if not pd.isna(df_meta.iloc[0, 0])
                else "最新單週"
            )
            date_info = (
                str(df_meta.iloc[0, 4])
                if df_meta.shape[1] > 4 and not pd.isna(df_meta.iloc[0, 4])
                else ""
            )

            df_top15 = pd.read_excel(
                EXCEL_FILENAME, sheet_name="大戶增幅前15名", header=1
            )
            df_display = pd.DataFrame()
            code_col_15 = "代碼" if "代碼" in df_top15.columns else df_top15.columns[0]
            name_col_15 = "名稱" if "名稱" in df_top15.columns else df_top15.columns[1]
            df_display["代碼"] = df_top15[code_col_15].apply(lambda x: _clean_code(x))
            df_display["名稱"] = df_top15[name_col_15].astype(str).str.strip()
            diff_col_15 = next(
                (c for c in df_top15.columns if "差異" in str(c) or "增幅" in str(c)),
                None,
            )
            if diff_col_15:
                df_display["大戶增幅(%)"] = df_top15[diff_col_15].apply(
                    lambda x: f"{float(x):+.2f}%" if pd.notna(x) and str(x).strip() != "" else ""
                )
            df_display["趨勢圖連結"] = df_display["代碼"].apply(lambda x: _pyramid_link(x))

            c_title, c_btn = st.columns([3, 1])
            with c_title:
                _title_parts = ["📋 籌碼增幅榜"]
                if week_info and str(week_info).strip():
                    _title_parts.append(str(week_info).strip())
                if date_info and str(date_info).strip():
                    _dt_str = str(date_info).strip()
                    if not _dt_str.startswith("收盤價日期"):
                        _dt_str = f"收盤價日期:{_dt_str}"
                    _title_parts.append(_dt_str)
                st.markdown(
                    f'<p class="sub-header-14">{" ｜ ".join(_title_parts)}</p>',
                    unsafe_allow_html=True,
                )
            with c_btn:
                with open(EXCEL_FILENAME, "rb") as file:
                    st.download_button(
                        "📥 下載 Excel",
                        data=file,
                        file_name=EXCEL_FILENAME,
                        use_container_width=True,
                        key="btn_download_chip_excel",
                    )

            col_l, col_r = st.columns(2)
            link_cfg = {
                "趨勢圖連結": st.column_config.LinkColumn(
                    "🔗 連結", display_text="📈 金字塔"
                )
            }
            with col_l:
                st.dataframe(
                    df_display.iloc[:8],
                    column_config=link_cfg,
                    use_container_width=True,
                    hide_index=True,
                    key="df_top15_left",
                )
            with col_r:
                st.dataframe(
                    df_display.iloc[8:],
                    column_config=link_cfg,
                    use_container_width=True,
                    hide_index=True,
                    key="df_top15_right",
                )
        except Exception as e:
            st.error(f"讀取總表格式發生錯誤：{e}")
    else:
        st.warning(
            f"找不到總表檔案 (`{EXCEL_FILENAME}`)，請確認背景自動更新排程已順利執行。"
        )

# =========================================================
# 分頁四：📊 基本面與圖表
# =========================================================
elif app_mode == "📊 基本面與圖表":
    _is_market_index = (_clean_code(stock_id) == "99991")

    if _is_market_index:
        # -----------------------------------------------------
        # 99991 加權指數：獨立讀取 data/大盤估值基準.csv + 台股大盤企業價值估值線
        # -----------------------------------------------------
        _mkt_csv = load_market_valuation_benchmark_csv()
        _csv_sync_key = ""
        if _mkt_csv is not None:
            _csv_sync_key = f"{_mkt_csv.get('date','')}|{_mkt_csv.get('updated_at','')}|{_mkt_csv.get('base_cap_t')}|{_mkt_csv.get('base_idx_pts')}|{_mkt_csv.get('est_profit_t')}"

        if "mkt_base_cap_t" not in st.session_state:
            st.session_state.mkt_base_cap_t = (
                float(_mkt_csv["base_cap_t"]) if (_mkt_csv and _mkt_csv.get("base_cap_t")) else 157.0
            )
        if "mkt_base_idx_pts" not in st.session_state:
            st.session_state.mkt_base_idx_pts = (
                float(_mkt_csv["base_idx_pts"]) if (_mkt_csv and _mkt_csv.get("base_idx_pts")) else 48000.0
            )
        if "mkt_est_profit_t" not in st.session_state:
            st.session_state.mkt_est_profit_t = (
                float(_mkt_csv["est_profit_t"]) if (_mkt_csv and _mkt_csv.get("est_profit_t")) else 7.8
            )

        if _csv_sync_key and st.session_state.get("_mkt_csv_applied_sig") != _csv_sync_key:
            if _mkt_csv.get("base_cap_t") is not None:
                st.session_state.mkt_base_cap_t = float(_mkt_csv["base_cap_t"])
                st.session_state["inp_mkt_base_cap"] = float(_mkt_csv["base_cap_t"])
            if _mkt_csv.get("base_idx_pts") is not None:
                st.session_state.mkt_base_idx_pts = float(_mkt_csv["base_idx_pts"])
                st.session_state["inp_mkt_base_pts"] = float(_mkt_csv["base_idx_pts"])
            if _mkt_csv.get("est_profit_t") is not None:
                st.session_state.mkt_est_profit_t = float(_mkt_csv["est_profit_t"])
                st.session_state["inp_mkt_est_profit"] = float(_mkt_csv["est_profit_t"])
            st.session_state["_mkt_csv_applied_sig"] = _csv_sync_key

        _idx_hist = fetch_raw_history("99991", "日線", 5)
        _cur_idx_pts = None
        _cur_idx_date = (
            _mkt_csv["date"]
            if (_mkt_csv and _mkt_csv.get("date"))
            else datetime.today().strftime("%Y/%m/%d")
        )
        if _idx_hist:
            try:
                _cur_idx_pts = float(_idx_hist[-1]["close"])
                _hist_d = str(_idx_hist[-1].get("date", "")).split(" ")[0]
                if _hist_d:
                    _cur_idx_date = _hist_d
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
                    format="%.2f",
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
                    load_market_valuation_benchmark_csv.clear()
                    st.session_state.pop("_mkt_csv_applied_sig", None)
                    st.rerun()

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
                  <td class="mkt-top-lbl">日期</td>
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
            _cap_text = (
                f"📄 基準來源：<code>data/大盤估值基準.csv</code>"
                f"（{_mkt_csv.get('source') or 'CSV'}｜基準 {_base_cap:.2f}兆 / {_base_pts:,.0f}點"
                f"｜更新：{_mkt_csv.get('updated_at') or _mkt_csv.get('date') or '--'}）"
                if _mkt_csv is not None
                else (
                    f"⚠️ 未找到 <code>data/大盤估值基準.csv</code>，"
                    f"目前使用預設基準（{_base_cap:.2f}兆 / {_base_pts:,.0f}點 / 淨利 {_est_pr:.1f}兆）。"
                )
            )
            st.markdown(
                f"""
                <div style="margin-top:26px; font-size:15px; line-height:1.6; color:#cbd5e1;">
                    {_cap_text}
                </div>
                """,
                unsafe_allow_html=True,
            )

        with _m_right:
            st.markdown(
                f'<p class="sub-header-14" style="margin-top:0px !important;">📊 大盤估值說明與查詢管道 ｜ [{stock_id}] {stock_name}</p>',
                unsafe_allow_html=True,
            )
            st.markdown(
                """
                * **基準市值與點位**：優先由 `stock-app/data/大盤估值基準.csv` 帶入（如截圖 `126.05` 兆、`48000` 點、`7.8` 兆），亦可於上方輸入框微調。
                * **五級估值公式**：`對應總市值 = 預估全年淨利 × 倍數`；`對應指數 = 基準點位 × (對應總市值 ÷ 基準市值)`。
                """
            )

    else:
        _tab4_fund = fetch_stock_fundamentals(stock_id)
        _fb_eps4q, _fb_q1, _fb_q_labels, _fb_q_vals = _fetch_fubon_4q_eps(stock_id)
        _hist_60 = fetch_raw_history(stock_id, "日線", 60)
        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=_tab4_fund,
            fb_eps4q=_fb_eps4q,
            fb_q_labels=_fb_q_labels,
            fb_q_vals=_fb_q_vals,
            hist_60=_hist_60,
        )
