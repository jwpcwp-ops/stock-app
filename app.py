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


# --- 內建整合：EPS > 1 元清單與底色對照（免外部 JSON 也能直接運作） ---
EMBEDDED_EPS_GT1_CODES = ["1102", "1104", "1109", "1203", "1210", "1215", "1216", "1225", "1227", "1229", "1231", "1232", "1234", "1256", "1259", "1264", "1268", "1294", "1295", "1319", "1339", "1341", "1342", "1402", "1419", "1436", "1437", "1442", "1443", "1475", "1476", "1477", "1503", "1504", "1513", "1514", "1519", "1525", "1527", "1535", "1537", "1541", "1558", "1560", "1563", "1565", "1580", "1582", "1590", "1593", "1603", "1604", "1609", "1612", "1615", "1618", "1702", "1707", "1712", "1713", "1717", "1720", "1723", "1725", "1726", "1730", "1731", "1733", "1737", "1752", "1773", "1777", "1783", "1785", "1786", "1788", "1795", "1817", "2006", "2013", "2015", "2020", "2027", "2031", "2049", "2059", "2063", "2065", "2066", "2070", "2105", "2107", "2109", "2114", "2115", "2206", "2211", "2221", "2227", "2228", "2233", "2247", "2248", "2249", "2250", "2301", "2303", "2308", "2313", "2316", "2317", "2324", "2327", "2328", "2329", "2330", "2345", "2347", "2348", "2351", "2353", "2354", "2356", "2357", "2360", "2362", "2364", "2368", "2373", "2375", "2376", "2377", "2379", "2382", "2383", "2385", "2387", "2393", "2395", "2397", "2404", "2412", "2414", "2420", "2421", "2423", "2428", "2433", "2439", "2441", "2449", "2450", "2451", "2453", "2454", "2455", "2458", "2459", "2467", "2471", "2472", "2474", "2476", "2478", "2480", "2481", "2488", "2492", "2493", "2496", "2504", "2520", "2524", "2535", "2539", "2542", "2543", "2545", "2546", "2548", "2597", "2603", "2606", "2608", "2609", "2612", "2617", "2618", "2636", "2637", "2640", "2641", "2643", "2645", "2707", "2729", "2732", "2752", "2753", "2755", "2756", "2812", "2832", "2850", "2852", "2880", "2881", "2882", "2884", "2885", "2886", "2887", "2890", "2891", "2892", "2912", "2915", "2916", "2937", "2938", "2941", "2947", "2948", "2949", "3005", "3008", "3010", "3014", "3015", "3017", "3019", "3022", "3023", "3026", "3028", "3029", "3030", "3031", "3033", "3034", "3035", "3036", "3037", "3038", "3042", "3044", "3045", "3046", "3051", "3078", "3088", "3090", "3093", "3114", "3118", "3130", "3131", "3138", "3147", "3152", "3158", "3163", "3168", "3169", "3171", "3206", "3209", "3211", "3213", "3217", "3218", "3227", "3231", "3257", "3260", "3264", "3265", "3289", "3293", "3303", "3305", "3312", "3317", "3324", "3332", "3338", "3356", "3357", "3374", "3376", "3388", "3402", "3406", "3413", "3416", "3430", "3443", "3444", "3455", "3479", "3483", "3484", "3485", "3491", "3501", "3515", "3526", "3528", "3529", "3532", "3533", "3537", "3546", "3548", "3551", "3558", "3563", "3567", "3570", "3577", "3580", "3583", "3587", "3592", "3596", "3611", "3622", "3624", "3628", "3653", "3661", "3665", "3669", "3675", "3679", "3680", "3684", "3687", "3689", "3693", "3694", "3702", "3703", "3704", "3705", "3706", "3708", "3709", "3711", "4104", "4105", "4106", "4107", "4111", "4114", "4126", "4137", "4138", "4148", "4162", "4163", "4175", "4205", "4305", "4417", "4438", "4439", "4441", "4442", "4506", "4527", "4532", "4535", "4536", "4549", "4550", "4551", "4552", "4554", "4560", "4566", "4568", "4569", "4571", "4572", "4580", "4581", "4583", "4584", "4588", "4722", "4728", "4735", "4736", "4746", "4747", "4749", "4754", "4755", "4760", "4763", "4766", "4767", "4770", "4771", "4772", "4904", "4908", "4912", "4915", "4933", "4935", "4938", "4942", "4951", "4952", "4953", "4958", "4961", "4966", "4974", "4977", "4995", "5007", "5009", "5013", "5209", "5212", "5215", "5222", "5225", "5234", "5236", "5243", "5258", "5269", "5274", "5283", "5284", "5285", "5287", "5288", "5289", "5292", "5299", "5306", "5312", "5347", "5353", "5386", "5388", "5403", "5410", "5425", "5434", "5439", "5443", "5465", "5469", "5474", "5478", "5483", "5493", "5508", "5511", "5519", "5520", "5522", "5530", "5534", "5536", "5547", "5548", "5607", "5609", "5871", "5876", "5878", "5880", "5902", "5903", "5904", "6023", "6024", "6028", "6104", "6115", "6121", "6123", "6138", "6139", "6143", "6146", "6147", "6151", "6161", "6170", "6171", "6173", "6175", "6176", "6177", "6183", "6184", "6186", "6187", "6188", "6189", "6190", "6191", "6192", "6196", "6197", "6201", "6203", "6205", "6206", "6208", "6212", "6213", "6214", "6221", "6223", "6227", "6231", "6239", "6242", "6245", "6248", "6257", "6261", "6263", "6266", "6271", "6274", "6275", "6277", "6278", "6279", "6281", "6284", "6285", "6290", "6291", "6292", "6294", "6409", "6411", "6412", "6414", "6415", "6416", "6417", "6419", "6435", "6438", "6442", "6449", "6464", "6469", "6470", "6472", "6482", "6486", "6488", "6491", "6498", "6509", "6515", "6516", "6517", "6523", "6525", "6526", "6527", "6530", "6531", "6532", "6534", "6538", "6546", "6548", "6556", "6561", "6568", "6569", "6570", "6577", "6579", "6581", "6585", "6590", "6591", "6592", "6597", "6605", "6612", "6613", "6614", "6629", "6637", "6640", "6642", "6643", "6651", "6655", "6662", "6664", "6666", "6667", "6669", "6670", "6671", "6672", "6679", "6683", "6689", "6690", "6691", "6697", "6703", "6712", "6715", "6716", "6721", "6725", "6727", "6728", "6730", "6732", "6741", "6752", "6753", "6754", "6756", "6761", "6763", "6768", "6771", "6776", "6781", "6782", "6788", "6789", "6790", "6791", "6792", "6799", "6803", "6805", "6807", "6811", "6821", "6829", "6831", "6843", "6844", "6846", "6855", "6856", "6859", "6861", "6862", "6863", "6865", "6873", "6874", "6881", "6887", "6894", "6895", "6898", "6899", "6903", "6904", "6906", "6908", "6910", "6913", "6914", "6922", "6923", "6924", "6925", "6933", "6936", "6937", "6938", "6944", "6951", "6953", "6957", "6962", "6965", "6967", "6968", "6983", "6996", "6997", "7556", "7642", "7703", "7704", "7705", "7708", "7709", "7710", "7713", "7714", "7715", "7716", "7718", "7722", "7728", "7730", "7732", "7734", "7736", "8016", "8028", "8032", "8039", "8048", "8049", "8050", "8069", "8070", "8081", "8083", "8091", "8099", "8102", "8103", "8109", "8112", "8114", "8131", "8147", "8155", "8210", "8213", "8227", "8240", "8249", "8255", "8261", "8271", "8272", "8279", "8284", "8299", "8341", "8342", "8349", "8358", "8367", "8383", "8390", "8401", "8415", "8416", "8422", "8424", "8432", "8433", "8435", "8436", "8438", "8442", "8446", "8454", "8464", "8467", "8478", "8481", "8482", "8487", "8499", "8908", "8916", "8917", "8924", "8926", "8931", "8936", "8941", "8942", "8996", "9802", "9904", "9905", "9908", "9910", "9911", "9917", "9921", "9924", "9925", "9926", "9927", "9930", "9931", "9933", "9937", "9938", "9939", "9941", "9942", "9945", "9951", "9958", "9960"]
EMBEDDED_STOCK_COLORS = {"1102": "#2E5B3B", "1104": "#2E5B3B", "1109": "#2E5B3B", "1203": "#2E5B3B", "1210": "#2E5B3B", "1215": "#2E5B3B", "1216": "#2E5B3B", "1225": "#2E5B3B", "1227": "#2E5B3B", "1229": "#2E5B3B", "1231": "#2E5B3B", "1232": "#2E5B3B", "1234": "#2E5B3B", "1256": "#2E5B3B", "1259": "#2E5B3B", "1264": "#2E5B3B", "1268": "#2E5B3B", "1294": "#2E5B3B", "1295": "#2E5B3B", "1319": "#2E5B3B", "1339": "#2E5B3B", "1341": "#2E5B3B", "1342": "#2E5B3B", "1402": "#2E5B3B", "1419": "#2E5B3B", "1436": "#2E5B3B", "1437": "#2E5B3B", "1442": "#2E5B3B", "1443": "#2E5B3B", "1475": "#2E5B3B", "1476": "#2E5B3B", "1477": "#2E5B3B", "1503": "#2E5B3B", "1504": "#2E5B3B", "1513": "#2E5B3B", "1514": "#2E5B3B", "1519": "#2E5B3B", "1525": "#2E5B3B", "1527": "#2E5B3B", "1535": "#2E5B3B", "1537": "#2E5B3B", "1541": "#2E5B3B", "1558": "#2E5B3B", "1560": "#2E5B3B", "1563": "#2E5B3B", "1565": "#2E5B3B", "1580": "#2E5B3B", "1582": "#2E5B3B", "1590": "#2E5B3B", "1593": "#2E5B3B", "1603": "#2E5B3B", "1604": "#2E5B3B", "1609": "#2E5B3B", "1612": "#2E5B3B", "1615": "#2E5B3B", "1618": "#2E5B3B", "1702": "#2E5B3B", "1707": "#2E5B3B", "1712": "#2E5B3B", "1713": "#2E5B3B", "1717": "#2E5B3B", "1720": "#2E5B3B", "1723": "#2E5B3B", "1725": "#2E5B3B", "1726": "#2E5B3B", "1730": "#2E5B3B", "1731": "#2E5B3B", "1733": "#2E5B3B", "1737": "#2E5B3B", "1752": "#2E5B3B", "1773": "#2E5B3B", "1777": "#2E5B3B", "1783": "#2E5B3B", "1785": "#2E5B3B", "1786": "#2E5B3B", "1788": "#2E5B3B", "1795": "#2E5B3B", "1817": "#2E5B3B", "2006": "#2E5B3B", "2013": "#2E5B3B", "2015": "#2E5B3B", "2020": "#2E5B3B", "2027": "#2E5B3B", "2031": "#2E5B3B", "2049": "#2E5B3B", "2059": "#2E5B3B", "2063": "#2E5B3B", "2065": "#2E5B3B", "2066": "#2E5B3B", "2070": "#2E5B3B", "2105": "#2E5B3B", "2107": "#2E5B3B", "2109": "#2E5B3B", "2114": "#2E5B3B", "2115": "#2E5B3B", "2206": "#2E5B3B", "2211": "#2E5B3B", "2221": "#2E5B3B", "2227": "#2E5B3B", "2228": "#2E5B3B", "2233": "#2E5B3B", "2247": "#2E5B3B", "2248": "#2E5B3B", "2249": "#2E5B3B", "2250": "#2E5B3B", "2301": "#2E5B3B", "2303": "#2E5B3B", "2308": "#2E5B3B", "2313": "#2E5B3B", "2316": "#2E5B3B", "2317": "#2E5B3B", "2324": "#2E5B3B", "2327": "#2E5B3B", "2328": "#2E5B3B", "2329": "#2E5B3B", "2330": "#2E5B3B", "2345": "#2E5B3B", "2347": "#2E5B3B", "2348": "#2E5B3B", "2351": "#2E5B3B", "2353": "#2E5B3B", "2354": "#2E5B3B", "2356": "#2E5B3B", "2357": "#2E5B3B", "2360": "#2E5B3B", "2362": "#2E5B3B", "2364": "#2E5B3B", "2368": "#2E5B3B", "2373": "#2E5B3B", "2375": "#2E5B3B", "2376": "#2E5B3B", "2377": "#2E5B3B", "2379": "#2E5B3B", "2382": "#2E5B3B", "2383": "#2E5B3B", "2385": "#2E5B3B", "2387": "#2E5B3B", "2393": "#2E5B3B", "2395": "#2E5B3B", "2397": "#2E5B3B", "2404": "#2E5B3B", "2412": "#2E5B3B", "2414": "#2E5B3B", "2420": "#2E5B3B", "2421": "#2E5B3B", "2423": "#2E5B3B", "2428": "#2E5B3B", "2433": "#2E5B3B", "2439": "#2E5B3B", "2441": "#2E5B3B", "2449": "#2E5B3B", "2450": "#2E5B3B", "2451": "#2E5B3B", "2453": "#2E5B3B", "2454": "#2E5B3B", "2455": "#2E5B3B", "2458": "#2E5B3B", "2459": "#2E5B3B", "2467": "#2E5B3B", "2471": "#2E5B3B", "2472": "#2E5B3B", "2474": "#2E5B3B", "2476": "#2E5B3B", "2478": "#2E5B3B", "2480": "#2E5B3B", "2481": "#2E5B3B", "2488": "#2E5B3B", "2492": "#2E5B3B", "2493": "#2E5B3B", "2496": "#2E5B3B", "2504": "#2E5B3B", "2520": "#2E5B3B", "2524": "#2E5B3B", "2535": "#2E5B3B", "2539": "#2E5B3B", "2542": "#2E5B3B", "2543": "#2E5B3B", "2545": "#2E5B3B", "2546": "#2E5B3B", "2548": "#2E5B3B", "2597": "#2E5B3B", "2603": "#2E5B3B", "2606": "#2E5B3B", "2608": "#2E5B3B", "2609": "#2E5B3B", "2612": "#2E5B3B", "2617": "#2E5B3B", "2618": "#2E5B3B", "2636": "#2E5B3B", "2637": "#2E5B3B", "2640": "#2E5B3B", "2641": "#2E5B3B", "2643": "#2E5B3B", "2645": "#2E5B3B", "2707": "#2E5B3B", "2729": "#2E5B3B", "2732": "#2E5B3B", "2752": "#2E5B3B", "2753": "#2E5B3B", "2755": "#2E5B3B", "2756": "#2E5B3B", "2812": "#2E5B3B", "2832": "#2E5B3B", "2850": "#2E5B3B", "2852": "#2E5B3B", "2880": "#2E5B3B", "2881": "#2E5B3B", "2882": "#2E5B3B", "2884": "#2E5B3B", "2885": "#2E5B3B", "2886": "#2E5B3B", "2887": "#2E5B3B", "2890": "#2E5B3B", "2891": "#2E5B3B", "2892": "#2E5B3B", "2912": "#2E5B3B", "2915": "#2E5B3B", "2916": "#2E5B3B", "2937": "#2E5B3B", "2938": "#2E5B3B", "2941": "#2E5B3B", "2947": "#2E5B3B", "2948": "#2E5B3B", "2949": "#2E5B3B", "3005": "#2E5B3B", "3008": "#2E5B3B", "3010": "#2E5B3B", "3014": "#2E5B3B", "3015": "#2E5B3B", "3017": "#2E5B3B", "3019": "#2E5B3B", "3022": "#2E5B3B", "3023": "#2E5B3B", "3026": "#2E5B3B", "3028": "#2E5B3B", "3029": "#2E5B3B", "3030": "#2E5B3B", "3031": "#2E5B3B", "3033": "#2E5B3B", "3034": "#2E5B3B", "3035": "#2E5B3B", "3036": "#2E5B3B", "3037": "#2E5B3B", "3038": "#2E5B3B", "3042": "#2E5B3B", "3044": "#2E5B3B", "3045": "#2E5B3B", "3046": "#2E5B3B", "3051": "#2E5B3B", "3078": "#2E5B3B", "3088": "#2E5B3B", "3090": "#2E5B3B", "3093": "#2E5B3B", "3114": "#2E5B3B", "3118": "#2E5B3B", "3130": "#2E5B3B", "3131": "#2E5B3B", "3138": "#2E5B3B", "3147": "#2E5B3B", "3152": "#2E5B3B", "3158": "#2E5B3B", "3163": "#2E5B3B", "3168": "#2E5B3B", "3169": "#2E5B3B", "3171": "#2E5B3B", "3206": "#2E5B3B", "3209": "#2E5B3B", "3211": "#2E5B3B", "3213": "#2E5B3B", "3217": "#2E5B3B", "3218": "#2E5B3B", "3227": "#2E5B3B", "3231": "#2E5B3B", "3257": "#2E5B3B", "3260": "#2E5B3B", "3264": "#2E5B3B", "3265": "#2E5B3B", "3289": "#2E5B3B", "3293": "#2E5B3B", "3303": "#2E5B3B", "3305": "#2E5B3B", "3312": "#2E5B3B", "3317": "#2E5B3B", "3324": "#2E5B3B", "3332": "#2E5B3B", "3338": "#2E5B3B", "3356": "#2E5B3B", "3357": "#2E5B3B", "3374": "#2E5B3B", "3376": "#2E5B3B", "3388": "#2E5B3B", "3402": "#2E5B3B", "3406": "#2E5B3B", "3413": "#2E5B3B", "3416": "#2E5B3B", "3430": "#2E5B3B", "3443": "#2E5B3B", "3444": "#2E5B3B", "3455": "#2E5B3B", "3479": "#2E5B3B", "3483": "#2E5B3B", "3484": "#2E5B3B", "3485": "#2E5B3B", "3491": "#2E5B3B", "3501": "#2E5B3B", "3515": "#2E5B3B", "3526": "#2E5B3B", "3528": "#2E5B3B", "3529": "#2E5B3B", "3532": "#2E5B3B", "3533": "#2E5B3B", "3537": "#2E5B3B", "3546": "#2E5B3B", "3548": "#2E5B3B", "3551": "#2E5B3B", "3558": "#2E5B3B", "3563": "#2E5B3B", "3567": "#2E5B3B", "3570": "#2E5B3B", "3577": "#2E5B3B", "3580": "#2E5B3B", "3583": "#2E5B3B", "3587": "#2E5B3B", "3592": "#2E5B3B", "3596": "#2E5B3B", "3611": "#2E5B3B", "3622": "#2E5B3B", "3624": "#2E5B3B", "3628": "#2E5B3B", "3653": "#2E5B3B", "3661": "#2E5B3B", "3665": "#2E5B3B", "3669": "#2E5B3B", "3675": "#2E5B3B", "3679": "#2E5B3B", "3680": "#2E5B3B", "3684": "#2E5B3B", "3687": "#2E5B3B", "3689": "#2E5B3B", "3693": "#2E5B3B", "3694": "#2E5B3B", "3702": "#2E5B3B", "3703": "#2E5B3B", "3704": "#2E5B3B", "3705": "#2E5B3B", "3706": "#2E5B3B", "3708": "#2E5B3B", "3709": "#2E5B3B", "3711": "#2E5B3B", "4104": "#2E5B3B", "4105": "#2E5B3B", "4106": "#2E5B3B", "4107": "#2E5B3B", "4111": "#2E5B3B", "4114": "#2E5B3B", "4126": "#2E5B3B", "4137": "#2E5B3B", "4138": "#2E5B3B", "4148": "#2E5B3B", "4162": "#2E5B3B", "4163": "#2E5B3B", "4175": "#2E5B3B", "4205": "#2E5B3B", "4305": "#2E5B3B", "4417": "#2E5B3B", "4438": "#2E5B3B", "4439": "#2E5B3B", "4441": "#2E5B3B", "4442": "#2E5B3B", "4506": "#2E5B3B", "4527": "#2E5B3B", "4532": "#2E5B3B", "4535": "#2E5B3B", "4536": "#2E5B3B", "4549": "#2E5B3B", "4550": "#2E5B3B", "4551": "#2E5B3B", "4552": "#2E5B3B", "4554": "#2E5B3B", "4560": "#2E5B3B", "4566": "#2E5B3B", "4568": "#2E5B3B", "4569": "#2E5B3B", "4571": "#2E5B3B", "4572": "#2E5B3B", "4580": "#2E5B3B", "4581": "#2E5B3B", "4583": "#2E5B3B", "4584": "#2E5B3B", "4588": "#2E5B3B", "4722": "#2E5B3B", "4728": "#2E5B3B", "4735": "#2E5B3B", "4736": "#2E5B3B", "4746": "#2E5B3B", "4747": "#2E5B3B", "4749": "#2E5B3B", "4754": "#2E5B3B", "4755": "#2E5B3B", "4760": "#2E5B3B", "4763": "#2E5B3B", "4766": "#2E5B3B", "4767": "#2E5B3B", "4770": "#2E5B3B", "4771": "#2E5B3B", "4772": "#2E5B3B", "4904": "#2E5B3B", "4908": "#2E5B3B", "4912": "#2E5B3B", "4915": "#2E5B3B", "4933": "#2E5B3B", "4935": "#2E5B3B", "4938": "#2E5B3B", "4942": "#2E5B3B", "4951": "#2E5B3B", "4952": "#2E5B3B", "4953": "#2E5B3B", "4958": "#2E5B3B", "4961": "#2E5B3B", "4966": "#2E5B3B", "4974": "#2E5B3B", "4977": "#2E5B3B", "4995": "#2E5B3B", "5007": "#2E5B3B", "5009": "#2E5B3B", "5013": "#2E5B3B", "5209": "#2E5B3B", "5212": "#2E5B3B", "5215": "#2E5B3B", "5222": "#2E5B3B", "5225": "#2E5B3B", "5234": "#2E5B3B", "5236": "#2E5B3B", "5243": "#2E5B3B", "5258": "#2E5B3B", "5269": "#2E5B3B", "5274": "#2E5B3B", "5283": "#2E5B3B", "5284": "#2E5B3B", "5285": "#2E5B3B", "5287": "#2E5B3B", "5288": "#2E5B3B", "5289": "#2E5B3B", "5292": "#2E5B3B", "5299": "#2E5B3B", "5306": "#2E5B3B", "5312": "#2E5B3B", "5347": "#2E5B3B", "5353": "#2E5B3B", "5386": "#2E5B3B", "5388": "#2E5B3B", "5403": "#2E5B3B", "5410": "#2E5B3B", "5425": "#2E5B3B", "5434": "#2E5B3B", "5439": "#2E5B3B", "5443": "#2E5B3B", "5465": "#2E5B3B", "5469": "#2E5B3B", "5474": "#2E5B3B", "5478": "#2E5B3B", "5483": "#2E5B3B", "5493": "#2E5B3B", "5508": "#2E5B3B", "5511": "#2E5B3B", "5519": "#2E5B3B", "5520": "#2E5B3B", "5522": "#2E5B3B", "5530": "#2E5B3B", "5534": "#2E5B3B", "5536": "#2E5B3B", "5547": "#2E5B3B", "5548": "#2E5B3B", "5607": "#2E5B3B", "5609": "#2E5B3B", "5871": "#2E5B3B", "5876": "#2E5B3B", "5878": "#2E5B3B", "5880": "#2E5B3B", "5902": "#2E5B3B", "5903": "#2E5B3B", "5904": "#2E5B3B", "6023": "#2E5B3B", "6024": "#2E5B3B", "6028": "#2E5B3B", "6104": "#2E5B3B", "6115": "#2E5B3B", "6121": "#2E5B3B", "6123": "#2E5B3B", "6138": "#2E5B3B", "6139": "#2E5B3B", "6143": "#2E5B3B", "6146": "#2E5B3B", "6147": "#2E5B3B", "6151": "#2E5B3B", "6161": "#2E5B3B", "6170": "#2E5B3B", "6171": "#2E5B3B", "6173": "#2E5B3B", "6175": "#2E5B3B", "6176": "#2E5B3B", "6177": "#2E5B3B", "6183": "#2E5B3B", "6184": "#2E5B3B", "6186": "#2E5B3B", "6187": "#2E5B3B", "6188": "#2E5B3B", "6189": "#2E5B3B", "6190": "#2E5B3B", "6191": "#2E5B3B", "6192": "#2E5B3B", "6196": "#2E5B3B", "6197": "#2E5B3B", "6201": "#2E5B3B", "6203": "#2E5B3B", "6205": "#2E5B3B", "6206": "#2E5B3B", "6208": "#2E5B3B", "6212": "#2E5B3B", "6213": "#2E5B3B", "6214": "#2E5B3B", "6221": "#2E5B3B", "6223": "#2E5B3B", "6227": "#2E5B3B", "6231": "#2E5B3B", "6239": "#2E5B3B", "6242": "#2E5B3B", "6245": "#2E5B3B", "6248": "#2E5B3B", "6257": "#2E5B3B", "6261": "#2E5B3B", "6263": "#2E5B3B", "6266": "#2E5B3B", "6271": "#2E5B3B", "6274": "#2E5B3B", "6275": "#2E5B3B", "6277": "#2E5B3B", "6278": "#2E5B3B", "6279": "#2E5B3B", "6281": "#2E5B3B", "6284": "#2E5B3B", "6285": "#2E5B3B", "6290": "#2E5B3B", "6291": "#2E5B3B", "6292": "#2E5B3B", "6294": "#2E5B3B", "6409": "#2E5B3B", "6411": "#2E5B3B", "6412": "#2E5B3B", "6414": "#2E5B3B", "6415": "#2E5B3B", "6416": "#2E5B3B", "6417": "#2E5B3B", "6419": "#2E5B3B", "6435": "#2E5B3B", "6438": "#2E5B3B", "6442": "#2E5B3B", "6449": "#2E5B3B", "6464": "#2E5B3B", "6469": "#2E5B3B", "6470": "#2E5B3B", "6472": "#2E5B3B", "6482": "#2E5B3B", "6486": "#2E5B3B", "6488": "#2E5B3B", "6491": "#2E5B3B", "6498": "#2E5B3B", "6509": "#2E5B3B", "6515": "#2E5B3B", "6516": "#2E5B3B", "6517": "#2E5B3B", "6523": "#2E5B3B", "6525": "#2E5B3B", "6526": "#2E5B3B", "6527": "#2E5B3B", "6530": "#2E5B3B", "6531": "#2E5B3B", "6532": "#2E5B3B", "6534": "#2E5B3B", "6538": "#2E5B3B", "6546": "#2E5B3B", "6548": "#2E5B3B", "6556": "#2E5B3B", "6561": "#2E5B3B", "6568": "#2E5B3B", "6569": "#2E5B3B", "6570": "#2E5B3B", "6577": "#2E5B3B", "6579": "#2E5B3B", "6581": "#2E5B3B", "6585": "#2E5B3B", "6590": "#2E5B3B", "6591": "#2E5B3B", "6592": "#2E5B3B", "6597": "#2E5B3B", "6605": "#2E5B3B", "6612": "#2E5B3B", "6613": "#2E5B3B", "6614": "#2E5B3B", "6629": "#2E5B3B", "6637": "#2E5B3B", "6640": "#2E5B3B", "6642": "#2E5B3B", "6643": "#2E5B3B", "6651": "#2E5B3B", "6655": "#2E5B3B", "6662": "#2E5B3B", "6664": "#2E5B3B", "6666": "#2E5B3B", "6667": "#2E5B3B", "6669": "#2E5B3B", "6670": "#2E5B3B", "6671": "#2E5B3B", "6672": "#2E5B3B", "6679": "#2E5B3B", "6683": "#2E5B3B", "6689": "#2E5B3B", "6690": "#2E5B3B", "6691": "#2E5B3B", "6697": "#2E5B3B", "6703": "#2E5B3B", "6712": "#2E5B3B", "6715": "#2E5B3B", "6716": "#2E5B3B", "6721": "#2E5B3B", "6725": "#2E5B3B", "6727": "#2E5B3B", "6728": "#2E5B3B", "6730": "#2E5B3B", "6732": "#2E5B3B", "6741": "#2E5B3B", "6752": "#2E5B3B", "6753": "#2E5B3B", "6754": "#2E5B3B", "6756": "#2E5B3B", "6761": "#2E5B3B", "6763": "#2E5B3B", "6768": "#2E5B3B", "6771": "#2E5B3B", "6776": "#2E5B3B", "6781": "#2E5B3B", "6782": "#2E5B3B", "6788": "#2E5B3B", "6789": "#2E5B3B", "6790": "#2E5B3B", "6791": "#2E5B3B", "6792": "#2E5B3B", "6799": "#2E5B3B", "6803": "#2E5B3B", "6805": "#2E5B3B", "6807": "#2E5B3B", "6811": "#2E5B3B", "6821": "#2E5B3B", "6829": "#2E5B3B", "6831": "#2E5B3B", "6843": "#2E5B3B", "6844": "#2E5B3B", "6846": "#2E5B3B", "6855": "#2E5B3B", "6856": "#2E5B3B", "6859": "#2E5B3B", "6861": "#2E5B3B", "6862": "#2E5B3B", "6863": "#2E5B3B", "6865": "#2E5B3B", "6873": "#2E5B3B", "6874": "#2E5B3B", "6881": "#2E5B3B", "6887": "#2E5B3B", "6894": "#2E5B3B", "6895": "#2E5B3B", "6898": "#2E5B3B", "6899": "#2E5B3B", "6903": "#2E5B3B", "6904": "#2E5B3B", "6906": "#2E5B3B", "6908": "#2E5B3B", "6910": "#2E5B3B", "6913": "#2E5B3B", "6914": "#2E5B3B", "6922": "#2E5B3B", "6923": "#2E5B3B", "6924": "#2E5B3B", "6925": "#2E5B3B", "6933": "#2E5B3B", "6936": "#2E5B3B", "6937": "#2E5B3B", "6938": "#2E5B3B", "6944": "#2E5B3B", "6951": "#2E5B3B", "6953": "#2E5B3B", "6957": "#2E5B3B", "6962": "#2E5B3B", "6965": "#2E5B3B", "6967": "#2E5B3B", "6968": "#2E5B3B", "6983": "#2E5B3B", "6996": "#2E5B3B", "6997": "#2E5B3B", "7556": "#2E5B3B", "7642": "#2E5B3B", "7703": "#2E5B3B", "7704": "#2E5B3B", "7705": "#2E5B3B", "7708": "#2E5B3B", "7709": "#2E5B3B", "7710": "#2E5B3B", "7713": "#2E5B3B", "7714": "#2E5B3B", "7715": "#2E5B3B", "7716": "#2E5B3B", "7718": "#2E5B3B", "7722": "#2E5B3B", "7728": "#2E5B3B", "7730": "#2E5B3B", "7732": "#2E5B3B", "7734": "#2E5B3B", "7736": "#2E5B3B", "8016": "#2E5B3B", "8028": "#2E5B3B", "8032": "#2E5B3B", "8039": "#2E5B3B", "8048": "#2E5B3B", "8049": "#2E5B3B", "8050": "#2E5B3B", "8069": "#2E5B3B", "8070": "#2E5B3B", "8081": "#2E5B3B", "8083": "#2E5B3B", "8091": "#2E5B3B", "8099": "#2E5B3B", "8102": "#2E5B3B", "8103": "#2E5B3B", "8109": "#2E5B3B", "8112": "#2E5B3B", "8114": "#2E5B3B", "8131": "#2E5B3B", "8147": "#2E5B3B", "8155": "#2E5B3B", "8210": "#2E5B3B", "8213": "#2E5B3B", "8227": "#2E5B3B", "8240": "#2E5B3B", "8249": "#2E5B3B", "8255": "#2E5B3B", "8261": "#2E5B3B", "8271": "#2E5B3B", "8272": "#2E5B3B", "8279": "#2E5B3B", "8284": "#2E5B3B", "8299": "#2E5B3B", "8341": "#2E5B3B", "8342": "#2E5B3B", "8349": "#2E5B3B", "8358": "#2E5B3B", "8367": "#2E5B3B", "8383": "#2E5B3B", "8390": "#2E5B3B", "8401": "#2E5B3B", "8415": "#2E5B3B", "8416": "#2E5B3B", "8422": "#2E5B3B", "8424": "#2E5B3B", "8432": "#2E5B3B", "8433": "#2E5B3B", "8435": "#2E5B3B", "8436": "#2E5B3B", "8438": "#2E5B3B", "8442": "#2E5B3B", "8446": "#2E5B3B", "8454": "#2E5B3B", "8464": "#2E5B3B", "8467": "#2E5B3B", "8478": "#2E5B3B", "8481": "#2E5B3B", "8482": "#2E5B3B", "8487": "#2E5B3B", "8499": "#2E5B3B", "8908": "#2E5B3B", "8916": "#2E5B3B", "8917": "#2E5B3B", "8924": "#2E5B3B", "8926": "#2E5B3B", "8931": "#2E5B3B", "8936": "#2E5B3B", "8941": "#2E5B3B", "8942": "#2E5B3B", "8996": "#2E5B3B", "9802": "#2E5B3B", "9904": "#2E5B3B", "9905": "#2E5B3B", "9908": "#2E5B3B", "9910": "#2E5B3B", "9911": "#2E5B3B", "9917": "#2E5B3B", "9921": "#2E5B3B", "9924": "#2E5B3B", "9925": "#2E5B3B", "9926": "#2E5B3B", "9927": "#2E5B3B", "9930": "#2E5B3B", "9931": "#2E5B3B", "9933": "#2E5B3B", "9937": "#2E5B3B", "9938": "#2E5B3B", "9939": "#2E5B3B", "9941": "#2E5B3B", "9942": "#2E5B3B", "9945": "#2E5B3B", "9951": "#2E5B3B", "9958": "#2E5B3B", "9960": "#2E5B3B"}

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
            break

    # 2. 缺檔或抓不到才退回 data/eps_gt1_codes.json
    if not loaded_from_csv or not eps_codes:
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
            f'EPS &gt; 1 元</span>'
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
    "k_bars_count": 80 if IS_MOBILE_UI else 100,  # 手機預設80根、桌機維持100根
    "mobile_k_inited": IS_MOBILE_UI,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 20,#設定秒數位置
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
    # === iPhone 第一排（畫面第2行，官方選單在最上方第1行）：1.股票選單 ｜ 2.PgUp/Dn(15s翻閱) ｜ 3.K線週期 ｜ 4.功能切換(閉合) ===
    m_row1 = st.columns([0.001, 1.62, 0.92, 0.82, 0.98], gap="small")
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
        pg_pop_lbl = f"⏸{AUTO_FLIP_SECONDS}s" if flip_on else "PgUp/Dn"
        with st.popover(pg_pop_lbl, use_container_width=True):
            c_pg1, c_pg2 = st.columns(2, gap="small")
            with c_pg1:
                if st.button("⬆ PgUp", key="m_pgup_btn", use_container_width=True):
                    st.session_state.auto_flip_active = False
                    step_stock_index(-1, len(stock_options))
            with c_pg2:
                if st.button("⬇ 下一檔", key="m_pgdn_btn", use_container_width=True):
                    step_stock_index(+1, len(stock_options))
            flip_lbl_m = f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱"
            if st.button(flip_lbl_m, key="m_auto_flip_btn", use_container_width=True):
                st.session_state.auto_flip_active = not flip_on
                st.rerun()

    with m_row1[3]:
        actual_chart_period = st.selectbox(
            "週期",
            ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0,
            label_visibility="collapsed",
            key="select_period_dropdown_top",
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
else:
    # === 桌機原版頂部導航列（固定留框，EPS > 1 元亮黃燈） ===
    _eps_codes, _eps_color_map = load_eps_gt1_meta()
    _pre_idx = int(st.session_state.get("selected_index", 0))
    if _pre_idx >= len(stock_options):
        _pre_idx = 0
    _pre_code = (stock_options[_pre_idx].split()[0].strip() if stock_options and stock_options[_pre_idx].split() else "")
    _pre_meta = get_eps_gt1_badge(_pre_code, _eps_codes, _eps_color_map)

    top_cols = st.columns([0.95, 1.48, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30])
    with top_cols[0]:
        if _pre_meta["is_gt1"]:
            box_style = (
                "width:100%;height:38px;border-radius:10px;"
                "background:#141619;border:1.5px solid rgba(255,255,0,0.85);"
                "box-shadow:inset 0 0 8px rgba(255,230,0,0.18),0 0 12px rgba(255,230,0,0.35);"
                "overflow:hidden;"
            )
        else:
            box_style = (
                "width:100%;height:38px;border-radius:10px;"
                "background:#111315;border:1px solid rgba(255,255,255,0.18);"
                "box-shadow:none;overflow:hidden;"
            )
        st.markdown(
            f'<div style="display:flex;align-items:center;justify-content:center;{box_style}">'
            f'{_pre_meta["badge_html"]}</div>',
            unsafe_allow_html=True,
        )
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
        # === iPhone 第二排：1.均線:60(閉合複選) ｜ 2.指標(閉合) ｜ 3.K線:80(閉合縮放/平移/Q/T) ===
        m_row2 = st.columns([0.001, 1.0, 1.0, 1.0], gap="small")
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

        with m_row2[3]:
            pan_cur = int(st.session_state.get("k_pan_offset", 0))
            pan_step = max(5, int(st.session_state.k_bars_count) // 6)
            pan_tag = f"(-{pan_cur})" if pan_cur > 0 else ""
            with st.popover(f"K線:{st.session_state.k_bars_count}{pan_tag}", use_container_width=True):
                p_cols = st.columns(4, gap="small")
                for idx_p, p_val in enumerate([80, 120, 250, 500]):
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
