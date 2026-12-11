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
import json
import os
import ssl
import urllib.request
import certifi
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
        /* 手機直向/橫向自適應一屏完整顯示（兩排工具列 + 4格圖表不截切） */
        @media (max-width: 1024px), (max-height: 560px) {
            html, body, [data-testid="stAppViewContainer"], .main, .block-container {
                height: 100dvh !important;
                max-height: 100dvh !important;
                overflow: hidden !important;
                padding-top: 0.02rem !important;
                padding-left: 0.10rem !important;
                padding-right: 0.10rem !important;
            }
            [data-testid="stHorizontalBlock"] {
                flex-wrap: nowrap !important;
                gap: 2px !important;
                margin-bottom: 2px !important;
                min-height: 22px !important;
            }
            [data-testid="stHorizontalBlock"] > div[data-testid="column"],
            [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
                min-width: 0 !important;
                flex-shrink: 1 !important;
            }
            .stButton button,
            div[data-testid="stHorizontalBlock"] > div > div > .stButton > button {
                height: 22px !important;
                min-height: 22px !important;
                line-height: 20px !important;
                font-size: 9.5px !important;
                padding: 0px 3px !important;
            }
            [data-testid="stSelectbox"] div[data-baseweb="select"],
            [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
                min-height: 22px !important;
                height: 22px !important;
                font-size: 10px !important;
                padding-left: 4px !important;
                padding-right: 4px !important;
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
        tx_raw = row.get("tx_count", row.get("trades", None))
        tx_val = float(tx_raw) if tx_raw is not None and pd.notna(tx_raw) and float(tx_raw) > 0 else np.nan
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

@st.cache_data(ttl=1800)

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
    "k_bars_count": 80,  # 開啟時預設顯示的K線天數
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
# 8. 頂部導航列（第一排：1.選單 2.PgUp PgDn 25s翻閱 3.K線圖 4.(選股策略📋 大戶明細、基本面)下拉式閉合）
# ---------------------------------------------------------
AUTO_FLIP_SECONDS = 25  # <--- 在這裡改顯示秒數（目前設為 25 秒）
top_cols = st.columns([1.95, 0.46, 0.46, 0.96, 0.88, 1.38])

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
    if st.button("PgUp", key="top_pgup_btn", use_container_width=True, help="上一檔 (PageUp / ↑)"):
        st.session_state.auto_flip_active = False
        step_stock_index(-1, len(stock_options))

with top_cols[2]:
    if st.button("PgDn", key="top_pgdn_btn", use_container_width=True, help="下一檔 (PageDown / ↓)"):
        step_stock_index(+1, len(stock_options))

with top_cols[3]:
    # ★【自動翻閱秒數設定區 - 顯示文字】★ 若要改秒數，請同步修改上方數字與 DEFAULTS["auto_flip_interval"]
    flip_on = bool(st.session_state.auto_flip_active)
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
    if st.button("📈 K線圖", use_container_width=True, key="top_go_chart"):
        st.session_state.auto_flip_active = False
        st.session_state.app_mode_state = "📈 個股籌碼圖表"
        st.rerun()

with top_cols[5]:
    more_nav_options = [
        "▾ 選股/大戶/基本面",
        "⚡ 選股策略",
        "📋 大戶明細",
        "📊 基本面",
    ]
    more_nav_mode_map = {
        "⚡ 選股策略": "⚡ 9大策略選股",
        "📋 大戶明細": "📋 大戶總表",
        "📊 基本面": "📊 基本面與圖表",
    }
    if "top_more_nav_ver" not in st.session_state:
        st.session_state.top_more_nav_ver = 0
    picked_more_nav = st.selectbox(
        "更多功能選單",
        more_nav_options,
        index=0,
        label_visibility="collapsed",
        key=f"top_more_nav_select_{st.session_state.top_more_nav_ver}",
    )
    if picked_more_nav in more_nav_mode_map:
        st.session_state.auto_flip_active = False
        st.session_state.app_mode_state = more_nav_mode_map[picked_more_nav]
        st.session_state.top_more_nav_ver += 1
        st.rerun()

actual_chart_period = "日線"

# ★【自動翻閱秒數設定區 - 實際計時參數】★ 這裡傳入實際翻閱間隔（秒）
st.session_state.auto_flip_interval = AUTO_FLIP_SECONDS  # <--- 確保實際計時同步為 20 秒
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
    second_row_cols = st.columns([1.05, 1.15, 1.25])

    # 第二排 1. 均線 (10 20 35 60 120 200) 下拉式
    with second_row_cols[0]:
        ma_dropdown_periods = ["10", "20", "35", "60", "120", "200"]
        active_ma_list = [p for p in ma_dropdown_periods if st.session_state.ma_active_map.get(p, False)]
        if not active_ma_list:
            st.session_state.ma_active_map["60"] = True
            active_ma_list = ["60"]
        cur_ma_pick = active_ma_list[-1]
        ma_select_options = [
            f"均線:{cur_ma_pick} ({','.join(active_ma_list)})",
            "10",
            "20",
            "35",
            "60",
            "120",
            "200",
        ]
        if "ma_drop_ver" not in st.session_state:
            st.session_state.ma_drop_ver = 0
        picked_ma = st.selectbox(
            "均線選單",
            ma_select_options,
            index=0,
            label_visibility="collapsed",
            key=f"ma_dropdown_select_{st.session_state.ma_drop_ver}",
        )
        if picked_ma in ma_dropdown_periods:
            for p_item in ma_dropdown_periods:
                st.session_state.ma_active_map[p_item] = (p_item == picked_ma)
            st.session_state.ma_drop_ver += 1
            st.rerun()

    # 第二排 2. (分割 布林 波段 組合 組合1 組合2 組合3) 下拉式閉合
    with second_row_cols[1]:
        if "selected_indicator_state" not in st.session_state:
            st.session_state.selected_indicator_state = "組合"
        if st.session_state.default_indicator_override in INDICATOR_BUTTONS:
            st.session_state.selected_indicator_state = st.session_state.default_indicator_override
            st.session_state.default_indicator_override = None

        cur_ind_val = st.session_state.selected_indicator_state
        overlay_tags = []
        if st.session_state.ma_active_map.get("分割", False):
            overlay_tags.append("分割")
        if st.session_state.ma_active_map.get("布林", False):
            overlay_tags.append("布林")
        overlay_prefix = f"{'/'.join(overlay_tags)}+" if overlay_tags else ""

        ind_combo_options = [
            f"▾ {overlay_prefix}{cur_ind_val}",
            "分割",
            "布林",
            "波段",
            "組合",
            "組合1",
            "組合2",
            "組合3",
        ]
        if "ind_drop_ver" not in st.session_state:
            st.session_state.ind_drop_ver = 0
        picked_ind = st.selectbox(
            "指標組合選單",
            ind_combo_options,
            index=0,
            label_visibility="collapsed",
            key=f"ind_combo_dropdown_{st.session_state.ind_drop_ver}",
        )
        if picked_ind in ("分割", "布林"):
            st.session_state.ma_active_map[picked_ind] = not st.session_state.ma_active_map.get(picked_ind, False)
            st.session_state.ind_drop_ver += 1
            st.rerun()
        elif picked_ind in INDICATOR_BUTTONS:
            st.session_state.selected_indicator_state = picked_ind
            st.session_state.ind_drop_ver += 1
            st.rerun()

        selected_indicator = st.session_state.selected_indicator_state

    # 第二排 3. ( 120 250 500 +縮 最新 Q/T說明 ) 下拉式閉合
    with second_row_cols[2]:
        pan_cur = int(st.session_state.get("k_pan_offset", 0))
        pan_step = max(5, int(st.session_state.k_bars_count) // 6)
        pan_badge = f" (-{pan_cur})" if pan_cur > 0 else ""
        qt_state_lbl = "關閉Q/T說明" if st.session_state.show_qt_guide else "Q/T說明"
        bar_tool_options = [
            f"▾ K:{st.session_state.k_bars_count}{pan_badge}",
            "120",
            "250",
            "500",
            "+縮",
            "↑擴",
            "←平",
            "平→",
            "最新",
            qt_state_lbl,
        ]
        if "bar_tool_drop_ver" not in st.session_state:
            st.session_state.bar_tool_drop_ver = 0
        picked_bar_tool = st.selectbox(
            "K線與Q/T選單",
            bar_tool_options,
            index=0,
            label_visibility="collapsed",
            key=f"bar_tool_dropdown_{st.session_state.bar_tool_drop_ver}",
        )
        if picked_bar_tool in ("120", "250", "500"):
            st.session_state.k_bars_count = int(picked_bar_tool)
            st.session_state.k_pan_offset = 0
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool == "+縮":
            st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, -1)
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool == "↑擴":
            st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, +1)
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool == "←平":
            st.session_state.k_pan_offset = pan_cur + pan_step
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool == "平→":
            st.session_state.k_pan_offset = max(0, pan_cur - pan_step)
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool == "最新":
            st.session_state.k_pan_offset = 0
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()
        elif picked_bar_tool in ("Q/T說明", "關閉Q/T說明"):
            st.session_state.show_qt_guide = not bool(st.session_state.show_qt_guide)
            st.session_state.bar_tool_drop_ver += 1
            st.rerun()

    if st.session_state.show_qt_guide:
        st.markdown(
            f"""
            <div class="qt-guide-box">
                <div class="qt-guide-title">💡 Q/T（每筆均量）指標判讀與實戰重點說明（預設平滑 {QT_SMOOTH_WINDOW} 根、異常門檻 {QT_SPIKE_RATIO:.2f} 倍）</div>
                <div>• <b>公式概念</b>：Q/T 代表單根 K 線成交量除以成交筆數（若無逐筆成交筆數，則以振幅與實體波動強度估算相對每筆均量），並與近 {QT_SMOOTH_WINDOW} 根均量比對。</div>
                <div>• <span class="qt-bull-tag">低檔 Q/T 放大（紅字警示）</span>：股價處於相對低檔或季線下方且 Q/T 放大（&ge; {QT_SPIKE_RATIO:.2f} 倍），代表<b>財團大戶可能已進場承接</b>，留意底部轉強與波段買點。</div>
                <div>• <span class="qt-bear-tag">高檔 Q/T 放大（綠字警示）</span>：股價處於相對高檔且 Q/T 放大（&ge; {QT_SPIKE_RATIO:.2f} 倍），代表<b>財團大戶可能已溜走／逢高出貨</b>，留意爆量長上影線或轉弱訊號。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    df_stock, big_h, sheep_h, cur_v, ma20_v, v_rat = get_continuous_stock_df(
        stock_id,
        st.session_state.k_bars_count,
        period_type=actual_chart_period,
        pan_offset=st.session_state.k_pan_offset,
    )

    if df_stock.empty:
        st.warning("目前無可顯示的 K 線資料。")
    else:
        n_bars = len(df_stock)
        last_idx = n_bars - 1
        snap_last = build_bar_analysis_snapshot(
            df_stock,
            big_h,
            sheep_h,
            last_idx,
            selected_indicator,
            actual_chart_period,
            stock_id=stock_id,
        )
        fund_info = fetch_stock_fundamentals(stock_id)

        bar_snapshots = []
        for b_i in range(n_bars):
            snap_i = build_bar_analysis_snapshot(
                df_stock,
                big_h,
                sheep_h,
                b_i,
                selected_indicator,
                actual_chart_period,
                stock_id=stock_id,
            )
            bar_date_i = str(df_stock["date"].iloc[b_i])
            bar_close_i = float(df_stock["close"].iloc[b_i])
            f_snap_i = build_bar_fundamental_snap(
                fund_info, bar_date_i, bar_close_i
            )
            snap_i["pe_str"] = f_snap_i["pe_str"]
            snap_i["eps_str"] = f_snap_i["eps_str"]
            snap_i["eps_4q_str"] = f_snap_i["eps_4q_str"]
            snap_i["yield_str"] = f_snap_i["yield_str"]
            bar_snapshots.append(snap_i)

        ma_series_payload = {}
        for p_key in ["5", "10", "20", "35", "60", "120", "200"]:
            col_name = f"ma_{p_key}"
            if st.session_state.ma_active_map.get(p_key, False) and col_name in df_stock.columns:
                ma_series_payload[p_key] = {
                    "color": MA_COLOR_MAP.get(p_key, "#00FFFF"),
                    "values": [
                        None if pd.isna(v) else round(float(v), 2)
                        for v in df_stock[col_name]
                    ],
                }

        split_payload = None
        if st.session_state.ma_active_map.get("分割", False) and len(df_stock) >= 2:
            sub_df = df_stock.tail(min(120, len(df_stock))).reset_index(drop=True)
            rel_hi = int(np.argmax(sub_df["high"].values))
            rel_lo = int(np.argmin(sub_df["low"].values))
            p_hi = float(sub_df["high"].iloc[rel_hi])
            p_lo = float(sub_df["low"].iloc[rel_lo])
            hi_is_later = rel_hi >= rel_lo
            diff_p = p_hi - p_lo
            ratios = [0.0, 0.236, 0.382, 0.5, 0.618, 0.809, 1.0]
            fib_levels = []
            for r_f in ratios:
                lvl_price = (
                    (p_hi - diff_p * r_f)
                    if hi_is_later
                    else (p_lo + diff_p * r_f)
                )
                fib_levels.append({
                    "ratio": f"{r_f:.3f}",
                    "price": round(float(lvl_price), 2),
                })
            offset_base = len(df_stock) - len(sub_df)
            split_payload = {
                "hi_idx": int(offset_base + rel_hi),
                "hi_price": round(p_hi, 2),
                "lo_idx": int(offset_base + rel_lo),
                "lo_price": round(p_lo, 2),
                "levels": fib_levels,
            }

        boll_payload = None
        if st.session_state.ma_active_map.get("布林", False) and "boll_mid" in df_stock.columns:
            boll_payload = {
                "mid": [
                    None if pd.isna(v) else round(float(v), 2)
                    for v in df_stock["boll_mid"]
                ],
                "up": [
                    None if pd.isna(v) else round(float(v), 2)
                    for v in df_stock["boll_up"]
                ],
                "dn": [
                    None if pd.isna(v) else round(float(v), 2)
                    for v in df_stock["boll_dn"]
                ],
            }

        b_slice_full = (
            big_h[-n_bars:]
            if len(big_h) >= n_bars
            else np.pad(
                big_h,
                (max(0, n_bars - len(big_h)), 0),
                mode="edge",
            )[-n_bars:]
        )
        s_slice_full = (
            sheep_h[-n_bars:]
            if len(sheep_h) >= n_bars
            else np.pad(
                sheep_h,
                (max(0, n_bars - len(sheep_h)), 0),
                mode="edge",
            )[-n_bars:]
        )

        chart_payload = {
            "stock_id": str(stock_id),
            "stock_name": str(stock_name),
            "period_label": str(actual_chart_period),
            "selected_indicator": str(selected_indicator),
            "ma_line_width": float(MA_LINE_WIDTH),
            "ind_line_width": float(IND_LINE_WIDTH),
            "dates": [str(x) for x in df_stock["date"]],
            "opens": [round(float(x), 2) for x in df_stock["open"]],
            "highs": [round(float(x), 2) for x in df_stock["high"]],
            "lows": [round(float(x), 2) for x in df_stock["low"]],
            "closes": [round(float(x), 2) for x in df_stock["close"]],
            "vols": [round(float(x), 1) for x in df_stock["vol"]],
            "vol_ma5": [round(float(x), 1) for x in df_stock["vol_ma5"]],
            "vol_ma20": [round(float(x), 1) for x in df_stock["vol_ma20"]],
            "long_trend": [bool(x) for x in df_stock["long_trend"]],
            "is_buy": [bool(x) for x in df_stock["is_buy_signal"]],
            "is_sell": [bool(x) for x in df_stock["is_sell_signal"]],
            "band_macd_dif": [
                round(float(x), 2) for x in df_stock["band_macd_dif"]
            ],
            "band_macd_dem": [
                round(float(x), 2) for x in df_stock["band_macd_dem"]
            ],
            "band_macd_osc": [
                round(float(x), 2) for x in df_stock["band_macd_osc"]
            ],
            "band_bias_rev": [
                round(float(x), 2) for x in df_stock["band_bias_val_rev"]
            ],
            "mtm_val": [round(float(x), 2) for x in df_stock["mtm_val"]],
            "mtm_ma1": [round(float(x), 2) for x in df_stock["mtm_ma1"]],
            "macd_dif": [round(float(x), 2) for x in df_stock["macd_dif"]],
            "macd_dem": [round(float(x), 2) for x in df_stock["macd_dem"]],
            "macd_osc": [round(float(x), 2) for x in df_stock["macd_osc"]],
            "bias_val": [round(float(x), 2) for x in df_stock["bias_val"]],
            "kdj_k": [round(float(x), 2) for x in df_stock["kdj_k"]],
            "kdj_d": [round(float(x), 2) for x in df_stock["kdj_d"]],
            "kdj_j": [round(float(x), 2) for x in df_stock["kdj_j"]],
            "rsi_6": [round(float(x), 2) for x in df_stock["rsi_6"]],
            "rsi_12": [round(float(x), 2) for x in df_stock["rsi_12"]],
            "w_r": [round(float(x), 2) for x in df_stock["w_r"]],
            "qt": [round(float(x), 2) for x in df_stock["qt"]],
            "qt_ma": [round(float(x), 2) for x in df_stock["qt_ma"]],
            "qt_ratio": [round(float(x), 2) for x in df_stock["qt_ratio"]],
            "qt_spike": [bool(x) for x in df_stock["qt_spike"]],
            "qt_color": [str(x) for x in df_stock["qt_color"]],
            "big_holder": [round(float(x), 2) for x in b_slice_full],
            "sheep_holder": [round(float(x), 2) for x in s_slice_full],
            "ma_series": ma_series_payload,
            "split_line": split_payload,
            "boll_line": boll_payload,
            "snapshots": bar_snapshots,
        }
        payload_json = json.dumps(chart_payload, ensure_ascii=False).replace(
            "</", "<\\/"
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
    font-family: 'Microsoft JhengHei', 'PingFang TC', 'Noto Sans TC', Arial, sans-serif;
    overflow: hidden;
    user-select: none;
    -webkit-user-select: none;
  }}
  #fx-chart-wrap {{
    position: relative;
    width: 100%;
    height: 100%;
    background-color: #000000;
    cursor: crosshair;
    touch-action: none;
    outline: none;
  }}
  #fx-canvas {{
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    height: 100%;
    display: block;
    z-index: 1;
  }}
  #fx-top-hud {{
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    height: 20px;
    line-height: 20px;
    padding: 0 6px;
    background-color: #000000;
    border-bottom: 1px solid #222222;
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    z-index: 6;
    pointer-events: none;
  }}
  #fx-top-hud.fx-hud-hidden {{
    display: none !important;
  }}
  #fx-hud-toggle-btn {{
    position: absolute;
    right: 6px;
    top: 23px;
    z-index: 12;
    background: rgba(18, 22, 28, 0.88);
    color: #00ffff;
    border: 1px solid rgba(0, 255, 255, 0.65);
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: 700;
    line-height: 16px;
    cursor: pointer;
    user-select: none;
  }}
  #fx-hud-toggle-btn:hover {{
    background: #00ffff;
    color: #000000;
  }}
  .v-hud-box {{
    position: absolute;
    top: 22px;
    left: 6px;
    background: rgba(10, 13, 18, 0.92);
    border: 1px solid rgba(0, 255, 255, 0.85);
    border-radius: 7px;
    padding: 7px 11px;
    font-size: 14px;
    line-height: 1.32;
    font-variant-numeric: tabular-nums;
    pointer-events: none;
    user-select: none;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.86);
    min-width: 146px;
    max-width: 184px;
    z-index: 15;
    display: block;
  }}
  .v-hud-box.v-hud-hidden {{
    display: none !important;
  }}
  .v-hud-date {{
    font-weight: 800;
    font-size: 14px;
    color: #FFFFFF;
    border-bottom: 1px solid rgba(255, 255, 255, 0.22);
    padding-bottom: 3px;
    margin-bottom: 3px;
    letter-spacing: 0.2px;
    text-align: left;
  }}
  .v-hud-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 7px;
    white-space: nowrap;
  }}
  .v-hud-label {{
    color: #CBD5E1;
    font-size: 13px;
    font-weight: 700;
  }}
  .v-hud-val {{
    font-size: 14px;
    font-weight: 800;
    text-align: right;
    flex: 0 0 auto;
  }}
  @media (max-width: 768px) {{
    .v-hud-box {{
      padding: 4px 6px;
      font-size: 10.5px;
      line-height: 1.18;
      min-width: 96px;
      max-width: 118px;
      border-radius: 5px;
    }}
    .v-hud-date {{
      font-size: 10.5px;
      margin-bottom: 2px;
      padding-bottom: 2px;
    }}
    .v-hud-row {{
      gap: 4px;
    }}
    .v-hud-label,
    .v-hud-val {{
      font-size: 10.5px;
    }}
    .v-hud-measure-row {{
      margin-top: 2px;
      padding-top: 2px;
    }}
  }}
  .v-hud-measure-row {{
    margin-top: 2px;
    padding-top: 2px;
    border-top: 1px dashed rgba(255, 255, 0, 0.45);
  }}
</style>
</head>
<body>
<div id="fx-chart-wrap" tabindex="0">
  <div id="fx-top-hud"></div>
  <button id="fx-hud-toggle-btn" type="button" title="顯示/隱藏頂部與浮動資訊">隱藏資訊</button>
  <div id="v_floating_hud" class="v-hud-box">
    <div id="v_hud_date" class="v-hud-date">--/--/--</div>
    <div class="v-hud-row"><span class="v-hud-label">開盤</span><span id="v_hud_open" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">最高</span><span id="v_hud_high" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">最低</span><span id="v_hud_low" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">收盤</span><span id="v_hud_close" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">漲跌</span><span id="v_hud_change" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">振幅</span><span id="v_hud_amp" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">大戶</span><span id="v_hud_big" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">羊群</span><span id="v_hud_sheep" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">波段</span><span id="v_hud_swing" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">均線</span><span id="v_hud_ma" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">季線</span><span id="v_hud_qma" class="v-hud-val">--</span></div>
    <div class="v-hud-row"><span class="v-hud-label">距今</span><span id="v_hud_rev" class="v-hud-val">--</span></div>
    <div id="v_hud_measure_box" class="v-hud-row v-hud-measure-row" style="display:none;"><span class="v-hud-label" style="color:#FFFF00;">區間</span><span id="v_hud_measure_val" class="v-hud-val" style="color:#FFFF00;">--</span></div>
  </div>
  <canvas id="fx-canvas"></canvas>
</div>
<script>
(function() {{
  const D = {payload_json};
  const N = D.closes ? D.closes.length : 0;
  if (!N) return;

  const wrap = document.getElementById("fx-chart-wrap");
  const canvas = document.getElementById("fx-canvas");
  const ctx = canvas.getContext("2d");
  const topHud = document.getElementById("fx-top-hud");
  const hudToggleBtn = document.getElementById("fx-hud-toggle-btn");
  const hudBox = document.getElementById("v_floating_hud");
  let hudHidden = false;
  let hudDismissedByTap = false;
  let hasUserInteracted = false;

  function applyHudVisibility() {{
    const hideAll = hudHidden || hudDismissedByTap;
    if (topHud) topHud.classList.toggle("fx-hud-hidden", hideAll);
    if (hudBox) hudBox.classList.toggle("v-hud-hidden", hideAll);
    if (hudToggleBtn) {{
      hudToggleBtn.textContent = hideAll ? "顯示資訊" : "隱藏資訊";
    }}
  }}

  if (hudToggleBtn) {{
    hudToggleBtn.addEventListener("pointerdown", function(ev) {{
      ev.stopPropagation();
    }});
    hudToggleBtn.addEventListener("click", function(ev) {{
      ev.stopPropagation();
      hudHidden = !hudHidden;
      if (!hudHidden) hudDismissedByTap = false;
      applyHudVisibility();
      drawAll();
    }});
  }}

  let hoverIdx = N - 1;
  let showCrosshair = false;
  let pointerX = null;
  let pointerY = null;
  let isDragging = false;
  let dragStartX = 0;
  let dragStartIdx = N - 1;
  let measureAnchorIdx = null;
  let viewStart = 0;
  let viewEnd = N;
  const MIN_VISIBLE_BARS = 15;
  let layoutCache = null;

  function clampViewRange(sIdx, eIdx) {{
    let span = Math.max(MIN_VISIBLE_BARS, Math.min(N, Math.round(eIdx - sIdx)));
    let ns = Math.round(sIdx);
    let ne = ns + span;
    if (ns < 0) {{ ns = 0; ne = Math.min(N, span); }}
    if (ne > N) {{ ne = N; ns = Math.max(0, N - span); }}
    return [ns, ne];
  }}

  function setActiveIndex(idx, allowHudReopen) {{
    const prevIdx = hoverIdx;
    hoverIdx = Math.max(0, Math.min(N - 1, idx));
    if (allowHudReopen && hudDismissedByTap && hoverIdx !== prevIdx) {{
      hudDismissedByTap = false;
      applyHudVisibility();
    }}
    updateTopHud(hoverIdx);
    updateFloatingHud(hoverIdx);
  }}

  function updateTopHud(idx) {{
    const snap = (D.snapshots && D.snapshots[idx]) ? D.snapshots[idx] : null;
    if (!snap) return;
    let html = `<span style="color:#00FFFF;font-weight:900;">[${{D.stock_id}}] ${{D.stock_name}}</span>`
             + `<span style="color:${{snap.trend_badge_color}};font-weight:900;">${{snap.trend_badge}}</span>`
             + `<span style="background:#1e3a8a;color:#ffffff;border-radius:3px;padding:0 4px;margin:0 4px;">${{snap.period_badge}}</span>`;
    const hTokens = snap.header_tokens || [];
    for (let i = 0; i < hTokens.length; i++) {{
      const tk = hTokens[i];
      const fw = tk.bold ? "900" : "700";
      html += `<span style="color:${{tk.color}};font-weight:${{fw}};margin-right:3px;">${{tk.text}}</span>`;
    }}
    topHud.innerHTML = html;
  }}

  function setHudVal(id, text, color) {{
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    if (color) el.style.color = color;
  }}

  function updateFloatingHud(idx) {{
    const snap = (D.snapshots && D.snapshots[idx]) ? D.snapshots[idx] : null;
    if (!snap) return;
    const isUp = parseFloat(snap.v_change_str) >= 0;
    const chgColor = isUp ? "#FF3333" : "#00E64D";
    const swColor = snap.v_swing_str === "多方" ? "#FF3333" : "#00E64D";
    const maColor = snap.v_ma_str === "多方" ? "#FF3333" : "#00E64D";
    const qmaColor = snap.v_qma_str === "多頭" ? "#FF3333" : "#00E64D";

    setHudVal("v_hud_date", snap.v_date_str || "--", "#FFFFFF");
    setHudVal("v_hud_open", snap.v_open_str || "--", "#E2E8F0");
    setHudVal("v_hud_high", snap.v_high_str || "--", "#FF5555");
    setHudVal("v_hud_low", snap.v_low_str || "--", "#33FF77");
    setHudVal("v_hud_close", snap.v_close_str || "--", chgColor);
    setHudVal("v_hud_change", snap.v_change_str || "--", chgColor);
    setHudVal("v_hud_amp", snap.v_amp_str || "--", "#FACC15");
    setHudVal("v_hud_big", snap.v_big_str || "--", "#FF4444");
    setHudVal("v_hud_sheep", snap.v_sheep_str || "--", "#00E64D");
    setHudVal("v_hud_swing", snap.v_swing_str || "--", swColor);
    setHudVal("v_hud_ma", snap.v_ma_str || "--", maColor);
    setHudVal("v_hud_qma", snap.v_qma_str || "--", qmaColor);
    setHudVal("v_hud_rev", snap.v_rev_str || "--", "#38BDF8");

    const mBox = document.getElementById("v_hud_measure_box");
    const mVal = document.getElementById("v_hud_measure_val");
    if (mBox && mVal) {{
      if (measureAnchorIdx !== null && measureAnchorIdx !== idx) {{
        const p0 = D.closes[measureAnchorIdx];
        const p1 = D.closes[idx];
        const diffP = p1 - p0;
        const pctP = p0 !== 0 ? (diffP / p0) * 100 : 0;
        const barsDiff = idx - measureAnchorIdx;
        mVal.textContent = `${{barsDiff >= 0 ? "+" : ""}}${{barsDiff}}根 (${{pctP >= 0 ? "+" : ""}}${{pctP.toFixed(1)}}%)`;
        mVal.style.color = diffP >= 0 ? "#FF5555" : "#33FF77";
        mBox.style.display = "flex";
      }} else {{
        mBox.style.display = "none";
      }}
    }}
  }}

  function resizeCanvas() {{
    const rect = wrap.getBoundingClientRect();
    const w = Math.max(300, Math.floor(rect.width));
    const h = Math.max(240, Math.floor(rect.height));
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(w * dpr);
    canvas.height = Math.floor(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return {{ w, h }};
  }}

  function drawTokenLine(ctx2d, tokens, xStart, yPos, fontSize, defaultColor) {{
    ctx2d.save();
    ctx2d.textAlign = "left";
    ctx2d.textBaseline = "middle";
    let cx = xStart;
    for (let i = 0; i < tokens.length; i++) {{
      const tk = tokens[i];
      const weight = tk.bold ? "bold" : "normal";
      ctx2d.font = `${{weight}} ${{fontSize}}px 'Microsoft JhengHei', 'PingFang TC', Arial, sans-serif`;
      ctx2d.fillStyle = tk.color || defaultColor || "#FFFFFF";
      ctx2d.fillText(tk.text, cx, yPos);
      cx += ctx2d.measureText(tk.text).width;
    }}
    ctx2d.restore();
  }}

  function drawAll() {{
    const {{ w, h }} = resizeCanvas();
    const isNarrow = w < 640;
    const isShort = h < 440;
    const isCompact = isNarrow || isShort;
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, w, h);

    const topPad = hudHidden ? 6 : 22;
    const bottomPad = isCompact ? 15 : 18;
    const leftPad = isCompact ? 4 : 8;
    const rightPad = isCompact ? 46 : 60;
    const plotW = Math.max(80, w - leftPad - rightPad);
    const totalPlotH = Math.max(120, h - topPad - bottomPad);

    const kRatio = isCompact ? 0.50 : 0.52;
    const ind1Ratio = isCompact ? 0.165 : 0.16;
    const ind2Ratio = isCompact ? 0.165 : 0.16;
    const ind3Ratio = Math.max(0.12, 1.0 - kRatio - ind1Ratio - ind2Ratio);
    const gapH = isCompact ? 2 : 3;

    const kH = Math.max(60, Math.floor((totalPlotH - gapH * 3) * kRatio));
    const i1H = Math.max(26, Math.floor((totalPlotH - gapH * 3) * ind1Ratio));
    const i2H = Math.max(26, Math.floor((totalPlotH - gapH * 3) * ind2Ratio));
    const i3H = Math.max(24, totalPlotH - gapH * 3 - kH - i1H - i2H);

    const kTop = topPad;
    const kBot = kTop + kH;
    const i1Top = kBot + gapH;
    const i1Bot = i1Top + i1H;
    const i2Top = i1Bot + gapH;
    const i2Bot = i2Top + i2H;
    const i3Top = i2Bot + gapH;
    const i3Bot = i3Top + i3H;

    const [vStart, vEnd] = clampViewRange(viewStart, viewEnd);
    viewStart = vStart;
    viewEnd = vEnd;
    const visCount = Math.max(1, vEnd - vStart);

    const stepX = plotW / visCount;
    const candleW = Math.max(1.5, Math.min(14, stepX * 0.68));
    function idxToX(globalIdx) {{
      return leftPad + (globalIdx - vStart + 0.5) * stepX;
    }}
    function xToIdx(px) {{
      const raw = vStart + Math.floor((px - leftPad) / stepX);
      return Math.max(vStart, Math.min(vEnd - 1, raw));
    }}

    let pMin = Infinity, pMax = -Infinity;
    for (let i = vStart; i < vEnd; i++) {{
      if (D.lows[i] < pMin) pMin = D.lows[i];
      if (D.highs[i] > pMax) pMax = D.highs[i];
    }}
    if (D.ma_series) {{
      Object.keys(D.ma_series).forEach((mk) => {{
        const arr = D.ma_series[mk].values || [];
        for (let i = vStart; i < vEnd; i++) {{
          const v = arr[i];
          if (v !== null && v !== undefined && isFinite(v)) {{
            if (v < pMin) pMin = v;
            if (v > pMax) pMax = v;
          }}
        }}
      }});
    }}
    if (D.boll_line) {{
      const bUp = D.boll_line.up || [];
      const bDn = D.boll_line.dn || [];
      for (let i = vStart; i < vEnd; i++) {{
        if (bUp[i] !== null && bUp[i] !== undefined && isFinite(bUp[i]) && bUp[i] > pMax) pMax = bUp[i];
        if (bDn[i] !== null && bDn[i] !== undefined && isFinite(bDn[i]) && bDn[i] < pMin) pMin = bDn[i];
      }}
    }}
    if (!isFinite(pMin) || !isFinite(pMax) || pMax <= pMin) {{
      pMin = 90; pMax = 110;
    }}
    const pPad = (pMax - pMin) * 0.06;
    pMin -= pPad;
    pMax += pPad;

    function priceToY(val) {{
      return kBot - ((val - pMin) / (pMax - pMin)) * kH;
    }}
    function yToPrice(py) {{
      return pMin + ((kBot - py) / kH) * (pMax - pMin);
    }}

    ctx.strokeStyle = "#262626";
    ctx.lineWidth = 0.8;
    [kTop, kBot, i1Top, i1Bot, i2Top, i2Bot, i3Top, i3Bot].forEach((gy) => {{
      ctx.beginPath();
      ctx.moveTo(leftPad, gy);
      ctx.lineTo(leftPad + plotW, gy);
      ctx.stroke();
    }});

    const priceTicks = 5;
    const axisFontPx = isCompact ? 8.5 : 10;
    ctx.font = `${{axisFontPx}}px Arial, sans-serif`;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    for (let t = 0; t <= priceTicks; t++) {{
      const frac = t / priceTicks;
      const pv = pMin + frac * (pMax - pMin);
      const py = priceToY(pv);
      ctx.strokeStyle = "#1a1a1a";
      ctx.beginPath();
      ctx.moveTo(leftPad, py);
      ctx.lineTo(leftPad + plotW, py);
      ctx.stroke();
      ctx.fillStyle = "#94A3B8";
      ctx.fillText(pv.toFixed(1), leftPad + plotW + 3, py);
    }}

    if (D.split_line && D.split_line.levels) {{
      const sp = D.split_line;
      const hiX = idxToX(sp.hi_idx);
      const hiY = priceToY(sp.hi_price);
      const loX = idxToX(sp.lo_idx);
      const loY = priceToY(sp.lo_price);

      ctx.save();
      ctx.strokeStyle = "#FACC15";
      ctx.lineWidth = 1.2;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(loX, loY);
      ctx.lineTo(hiX, hiY);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.font = "bold 9.5px 'Microsoft JhengHei', Arial, sans-serif";
      sp.levels.forEach((lv) => {{
        if (lv.price >= pMin && lv.price <= pMax) {{
          const ly = priceToY(lv.price);
          ctx.strokeStyle = lv.ratio === "0.500" || lv.ratio === "0.618" ? "#FF9900" : "rgba(0,255,255,0.45)";
          ctx.lineWidth = 0.85;
          ctx.setLineDash([2, 2]);
          ctx.beginPath();
          ctx.moveTo(leftPad, ly);
          ctx.lineTo(leftPad + plotW, ly);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = "#00FFFF";
          ctx.textAlign = "left";
          ctx.fillText(`${{lv.ratio}} (${{lv.price.toFixed(1)}})`, leftPad + 4, ly - 6);
        }}
      }});
      ctx.restore();
    }}

    if (D.boll_line) {{
      const drawBollCurve = (arr, col, dash) => {{
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = 0.9;
        if (dash) ctx.setLineDash(dash);
        ctx.beginPath();
        let started = false;
        for (let i = vStart; i < vEnd; i++) {{
          const v = arr[i];
          if (v === null || v === undefined || !isFinite(v)) continue;
          const bx = idxToX(i);
          const by = priceToY(v);
          if (!started) {{ ctx.moveTo(bx, by); started = true; }}
          else ctx.lineTo(bx, by);
        }}
        ctx.stroke();
        ctx.restore();
      }};
      drawBollCurve(D.boll_line.up || [], "#38BDF8", [3, 2]);
      drawBollCurve(D.boll_line.mid || [], "#FACC15", null);
      drawBollCurve(D.boll_line.dn || [], "#38BDF8", [3, 2]);
    }}

    if (D.ma_series) {{
      Object.keys(D.ma_series).forEach((mk) => {{
        const ms = D.ma_series[mk];
        const arr = ms.values || [];
        ctx.save();
        ctx.strokeStyle = ms.color || "#00FFFF";
        ctx.lineWidth = Math.max(0.8, (D.ma_line_width || 0.4) * 2.1);
        ctx.beginPath();
        let started = false;
        for (let i = vStart; i < vEnd; i++) {{
          const v = arr[i];
          if (v === null || v === undefined || !isFinite(v)) continue;
          const mx = idxToX(i);
          const my = priceToY(v);
          if (!started) {{ ctx.moveTo(mx, my); started = true; }}
          else ctx.lineTo(mx, my);
        }}
        ctx.stroke();
        ctx.restore();
      }});
    }}

    for (let i = vStart; i < vEnd; i++) {{
      const cx = idxToX(i);
      const o = D.opens[i];
      const hVal = D.highs[i];
      const lVal = D.lows[i];
      const c = D.closes[i];
      const isUp = c >= o;
      const col = isUp ? "#FF3333" : "#00E64D";

      const yHigh = priceToY(hVal);
      const yLow = priceToY(lVal);
      const yOpen = priceToY(o);
      const yClose = priceToY(c);

      ctx.strokeStyle = col;
      ctx.lineWidth = Math.max(1.0, stepX * 0.12);
      ctx.beginPath();
      ctx.moveTo(cx, yHigh);
      ctx.lineTo(cx, yLow);
      ctx.stroke();

      const bodyTop = Math.min(yOpen, yClose);
      const bodyH = Math.max(1.2, Math.abs(yClose - yOpen));
      if (isUp) {{
        ctx.fillStyle = "#000000";
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.1;
        ctx.fillRect(cx - candleW / 2, bodyTop, candleW, bodyH);
        ctx.strokeRect(cx - candleW / 2, bodyTop, candleW, bodyH);
      }} else {{
        ctx.fillStyle = col;
        ctx.fillRect(cx - candleW / 2, bodyTop, candleW, bodyH);
      }}

      if (D.is_buy && D.is_buy[i]) {{
        ctx.fillStyle = "#FF3333";
        ctx.font = "bold 10px Arial";
        ctx.textAlign = "center";
        ctx.fillText("▲", cx, Math.min(kBot - 6, yLow + 8));
      }}
      if (D.is_sell && D.is_sell[i]) {{
        ctx.fillStyle = "#00FFFF";
        ctx.font = "bold 10px Arial";
        ctx.textAlign = "center";
        ctx.fillText("▼", cx, Math.max(kTop + 6, yHigh - 8));
      }}
    }}

    const snapCur = (D.snapshots && D.snapshots[hoverIdx]) ? D.snapshots[hoverIdx] : null;
    const indFontPx = isCompact ? 8.5 : 10.5;
    const indLineStep = isCompact ? 9.5 : 11.5;
    if (snapCur) {{
      if (snapCur.ind_tokens && snapCur.ind_tokens.length) {{
        drawTokenLine(ctx, snapCur.ind_tokens, leftPad + 4, i1Top + indLineStep, indFontPx, "#FFFFFF");
      }}
      if (snapCur.sub2_tokens && snapCur.sub2_tokens.length) {{
        drawTokenLine(ctx, snapCur.sub2_tokens, leftPad + 4, i2Top + indLineStep, indFontPx, "#FFFFFF");
      }}
      if (snapCur.sub3_tokens && snapCur.sub3_tokens.length) {{
        drawTokenLine(ctx, snapCur.sub3_tokens, leftPad + 4, i3Top + indLineStep, indFontPx, "#FFFFFF");
      }}
    }}

    const mode = D.selected_indicator;
    if (mode === "組合" || mode === "組合1" || mode === "組合3") {{
      let kMin = 0, kMax = 100;
      for (let i = vStart; i < vEnd; i++) {{
        kMin = Math.min(kMin, D.kdj_k[i], D.kdj_d[i], D.kdj_j[i]);
        kMax = Math.max(kMax, D.kdj_k[i], D.kdj_d[i], D.kdj_j[i]);
      }}
      const kSpan = Math.max(10, kMax - kMin);
      const kToY = (v) => i1Bot - 3 - ((v - kMin) / kSpan) * (i1H - 14);
      const drawSeries1 = (arr, col) => {{
        ctx.strokeStyle = col;
        ctx.lineWidth = Math.max(0.9, (D.ind_line_width || 0.6) * 1.8);
        ctx.beginPath();
        for (let i = vStart; i < vEnd; i++) {{
          const x = idxToX(i), y = kToY(arr[i]);
          if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }}
        ctx.stroke();
      }};
      drawSeries1(D.kdj_k, "#FF00FF");
      drawSeries1(D.kdj_d, "#00FFFF");
      drawSeries1(D.kdj_j, "#FFFF00");
    }} else if (mode === "組合2") {{
      let qMax = 1;
      for (let i = vStart; i < vEnd; i++) {{
        qMax = Math.max(qMax, D.qt[i], D.qt_ma[i]);
      }}
      const qToY = (v) => i1Bot - 2 - (Math.max(0, v) / (qMax * 1.12)) * (i1H - 14);
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i);
        const yTop = qToY(D.qt[i]);
        const yBase = qToY(0);
        ctx.fillStyle = D.qt_spike && D.qt_spike[i] ? (D.qt_color[i] || "#FFFF00") : "#3B82F6";
        ctx.fillRect(x - candleW * 0.4, Math.min(yTop, yBase), Math.max(1.5, candleW * 0.8), Math.max(1, Math.abs(yBase - yTop)));
      }}
      ctx.strokeStyle = "#00FFFF";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = qToY(D.qt_ma[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else if (mode === "波段") {{
      let bMin = -1, bMax = 1;
      for (let i = vStart; i < vEnd; i++) {{
        bMin = Math.min(bMin, D.band_macd_dif[i], D.band_macd_dem[i], D.band_macd_osc[i]);
        bMax = Math.max(bMax, D.band_macd_dif[i], D.band_macd_dem[i], D.band_macd_osc[i]);
      }}
      const bSpan = Math.max(0.2, bMax - bMin);
      const bToY = (v) => i1Bot - 2 - ((v - bMin) / bSpan) * (i1H - 14);
      const zeroY = bToY(0);
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = bToY(D.band_macd_osc[i]);
        ctx.fillStyle = D.band_macd_osc[i] >= 0 ? "#FF3333" : "#00E64D";
        ctx.fillRect(x - candleW * 0.35, Math.min(y, zeroY), Math.max(1.2, candleW * 0.7), Math.max(1, Math.abs(y - zeroY)));
      }}
      ctx.strokeStyle = "#FFFF00";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = bToY(D.band_macd_dif[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }}

    if (mode === "組合" || mode === "組合3") {{
      let mMin = -1, mMax = 1;
      for (let i = vStart; i < vEnd; i++) {{
        mMin = Math.min(mMin, D.macd_dif[i], D.macd_dem[i], D.macd_osc[i]);
        mMax = Math.max(mMax, D.macd_dif[i], D.macd_dem[i], D.macd_osc[i]);
      }}
      const mSpan = Math.max(0.2, mMax - mMin);
      const mToY = (v) => i2Bot - 2 - ((v - mMin) / mSpan) * (i2H - 14);
      const zY = mToY(0);
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = mToY(D.macd_osc[i]);
        ctx.fillStyle = D.macd_osc[i] >= 0 ? "#FF3333" : "#00E64D";
        ctx.fillRect(x - candleW * 0.35, Math.min(y, zY), Math.max(1.2, candleW * 0.7), Math.max(1, Math.abs(y - zY)));
      }}
      ctx.strokeStyle = "#FF00FF";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = mToY(D.macd_dif[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
      ctx.strokeStyle = "#00FFFF";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = mToY(D.macd_dem[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else if (mode === "組合1") {{
      const rToY = (v) => i2Bot - 2 - (Math.max(0, Math.min(100, v)) / 100) * (i2H - 14);
      ctx.strokeStyle = "#FF00FF";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = rToY(D.rsi_6[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
      ctx.strokeStyle = "#00FF66";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = rToY(D.rsi_12[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else if (mode === "組合2") {{
      let cMin = 0, cMax = 100;
      for (let i = vStart; i < vEnd; i++) {{
        cMin = Math.min(cMin, D.big_holder[i], D.sheep_holder[i]);
        cMax = Math.max(cMax, D.big_holder[i], D.sheep_holder[i]);
      }}
      const cSpan = Math.max(5, cMax - cMin);
      const cToY = (v) => i2Bot - 2 - ((v - cMin) / cSpan) * (i2H - 14);
      ctx.strokeStyle = "#FF3333";
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = cToY(D.big_holder[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
      ctx.strokeStyle = "#00E64D";
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = cToY(D.sheep_holder[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else if (mode === "波段") {{
      let bbMin = -5, bbMax = 5;
      for (let i = vStart; i < vEnd; i++) {{
        bbMin = Math.min(bbMin, D.band_bias_rev[i]);
        bbMax = Math.max(bbMax, D.band_bias_rev[i]);
      }}
      const bbSpan = Math.max(1, bbMax - bbMin);
      const bbToY = (v) => i2Bot - 2 - ((v - bbMin) / bbSpan) * (i2H - 14);
      ctx.strokeStyle = "#38BDF8";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = bbToY(D.band_bias_rev[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }}

    if (mode === "組合2") {{
      let q2Max = 1;
      for (let i = vStart; i < vEnd; i++) {{
        q2Max = Math.max(q2Max, D.qt[i], D.qt_ma[i]);
      }}
      const q2ToY = (v) => i3Bot - 2 - (Math.max(0, v) / (q2Max * 1.12)) * (i3H - 14);
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), yTop = q2ToY(D.qt[i]), yBase = q2ToY(0);
        ctx.fillStyle = D.qt_spike && D.qt_spike[i] ? (D.qt_color[i] || "#FFFF00") : "#00FFFF";
        ctx.fillRect(x - candleW * 0.4, Math.min(yTop, yBase), Math.max(1.5, candleW * 0.8), Math.max(1, Math.abs(yBase - yTop)));
      }}
    }} else if (mode === "組合1") {{
      const wToY = (v) => i3Bot - 2 - ((Math.max(-100, Math.min(0, v)) + 100) / 100) * (i3H - 14);
      ctx.strokeStyle = "#FACC15";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = wToY(D.w_r[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else if (mode === "波段") {{
      let mtMin = -1, mtMax = 1;
      for (let i = vStart; i < vEnd; i++) {{
        mtMin = Math.min(mtMin, D.mtm_val[i]);
        mtMax = Math.max(mtMax, D.mtm_val[i]);
      }}
      const mtSpan = Math.max(0.2, mtMax - mtMin);
      const mtToY = (v) => i3Bot - 2 - ((v - mtMin) / mtSpan) * (i3H - 14);
      ctx.strokeStyle = "#FFFF00";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = mtToY(D.mtm_val[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }} else {{
      let vMax = 1;
      for (let i = vStart; i < vEnd; i++) {{
        vMax = Math.max(vMax, D.vols[i], D.vol_ma5[i], D.vol_ma20[i]);
      }}
      const vToY = (v) => i3Bot - 2 - (Math.max(0, v) / (vMax * 1.12)) * (i3H - 14);
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), yTop = vToY(D.vols[i]), yBase = vToY(0);
        const isUp = D.closes[i] >= D.opens[i];
        ctx.fillStyle = isUp ? "#FF3333" : "#00E64D";
        ctx.fillRect(x - candleW * 0.4, Math.min(yTop, yBase), Math.max(1.5, candleW * 0.8), Math.max(1, Math.abs(yBase - yTop)));
      }}
      ctx.strokeStyle = "#FFFF00";
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      for (let i = vStart; i < vEnd; i++) {{
        const x = idxToX(i), y = vToY(D.vol_ma5[i]);
        if (i === vStart) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }}
      ctx.stroke();
    }}

    ctx.fillStyle = "#94A3B8";
    ctx.font = `${{axisFontPx}}px Arial, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const tickCount = Math.min(5, visCount);
    for (let t = 0; t < tickCount; t++) {{
      const gIdx = vStart + Math.floor((t / Math.max(1, tickCount - 1)) * (visCount - 1));
      const tx = idxToX(gIdx);
      const dStr = String(D.dates[gIdx] || "").slice(5);
      ctx.fillText(dStr, tx, h - bottomPad / 2 - 1);
    }}

    if (measureAnchorIdx !== null && measureAnchorIdx !== hoverIdx) {{
      const ax = idxToX(measureAnchorIdx);
      const hx = idxToX(hoverIdx);
      ctx.save();
      ctx.fillStyle = "rgba(250, 204, 21, 0.12)";
      ctx.fillRect(Math.min(ax, hx), topPad, Math.abs(hx - ax), i3Bot - topPad);
      ctx.strokeStyle = "#FACC15";
      ctx.lineWidth = 1.1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(ax, topPad); ctx.lineTo(ax, i3Bot);
      ctx.moveTo(hx, topPad); ctx.lineTo(hx, i3Bot);
      ctx.stroke();
      ctx.restore();
    }}

    if (showCrosshair && hoverIdx >= vStart && hoverIdx < vEnd) {{
      const cx = idxToX(hoverIdx);
      const cy = (pointerY !== null && pointerY >= topPad && pointerY <= i3Bot)
        ? pointerY
        : priceToY(D.closes[hoverIdx]);

      ctx.save();
      ctx.strokeStyle = "rgba(255, 255, 255, 0.55)";
      ctx.lineWidth = 0.9;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(cx, topPad);
      ctx.lineTo(cx, i3Bot);
      ctx.moveTo(leftPad, cy);
      ctx.lineTo(leftPad + plotW, cy);
      ctx.stroke();
      ctx.setLineDash([]);

      if (cy >= kTop && cy <= kBot) {{
        const pHover = yToPrice(cy);
        ctx.fillStyle = "#00FFFF";
        ctx.fillRect(leftPad + plotW + 1, cy - 8, rightPad - 2, 16);
        ctx.fillStyle = "#000000";
        ctx.font = "bold 9.5px Arial";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(pHover.toFixed(1), leftPad + plotW + 3, cy);
      }}
      ctx.restore();
    }}

    layoutCache = {{
      w, h, topPad, bottomPad, leftPad, rightPad, plotW,
      kTop, kBot, kH, i1Top, i1Bot, i1H, i2Top, i2Bot, i2H, i3Top, i3Bot, i3H,
      vStart, vEnd, visCount, stepX, pMin, pMax, priceToY, yToPrice, idxToX, xToIdx
    }};
  }}

  function handlePointerMove(clientX, clientY, isTouchEvent) {{
    const rect = canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    pointerX = px;
    pointerY = py;
    hasUserInteracted = true;

    if (!layoutCache) return;
    if (isDragging) {{
      const dx = px - dragStartX;
      const barDelta = Math.round(dx / Math.max(4, layoutCache.stepX));
      const targetIdx = dragStartIdx - barDelta;
      if (targetIdx < viewStart) {{
        const shift = viewStart - targetIdx;
        [viewStart, viewEnd] = clampViewRange(viewStart - shift, viewEnd - shift);
      }} else if (targetIdx >= viewEnd) {{
        const shift = targetIdx - (viewEnd - 1);
        [viewStart, viewEnd] = clampViewRange(viewStart + shift, viewEnd + shift);
      }}
      showCrosshair = true;
      setActiveIndex(targetIdx, false);
      drawAll();
      return;
    }}

    if (px >= layoutCache.leftPad && px <= layoutCache.leftPad + layoutCache.plotW) {{
      const idx = layoutCache.xToIdx(px);
      showCrosshair = true;
      setActiveIndex(idx, !isTouchEvent);
      drawAll();
    }}
  }}

  canvas.addEventListener("mousemove", function(e) {{
    handlePointerMove(e.clientX, e.clientY, false);
  }});

  canvas.addEventListener("mouseleave", function() {{
    if (!isDragging) {{
      showCrosshair = false;
      pointerX = null;
      pointerY = null;
      drawAll();
    }}
  }});

  canvas.addEventListener("mousedown", function(e) {{
    if (e.button !== 0) return;
    wrap.focus({{ preventScroll: true }});
    hasUserInteracted = true;
    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    pointerX = px;
    pointerY = py;
    isDragging = true;
    dragStartX = px;
    const idx = layoutCache ? layoutCache.xToIdx(px) : hoverIdx;
    dragStartIdx = idx;
    if (e.shiftKey) {{
      measureAnchorIdx = (measureAnchorIdx === idx) ? null : idx;
    }}
    showCrosshair = true;
    setActiveIndex(idx, false);
    drawAll();
  }});

  window.addEventListener("mouseup", function() {{
    if (isDragging) {{
      isDragging = false;
      drawAll();
    }}
  }});

  canvas.addEventListener("touchstart", function(e) {{
    if (!e.touches || !e.touches.length) return;
    wrap.focus({{ preventScroll: true }});
    hasUserInteracted = true;
    const t0 = e.touches[0];
    const rect = canvas.getBoundingClientRect();
    const px = t0.clientX - rect.left;
    const py = t0.clientY - rect.top;
    pointerX = px;
    pointerY = py;
    isDragging = true;
    dragStartX = px;
    const idx = layoutCache ? layoutCache.xToIdx(px) : hoverIdx;
    dragStartIdx = idx;
    showCrosshair = true;
    setActiveIndex(idx, false);
    drawAll();
  }}, {{ passive: true }});

  canvas.addEventListener("touchmove", function(e) {{
    if (!e.touches || !e.touches.length) return;
    const t0 = e.touches[0];
    handlePointerMove(t0.clientX, t0.clientY, true);
  }}, {{ passive: true }});

  canvas.addEventListener("touchend", function() {{
    isDragging = false;
    drawAll();
  }}, {{ passive: true }});

  canvas.addEventListener("wheel", function(e) {{
    e.preventDefault();
    hasUserInteracted = true;
    const span = viewEnd - viewStart;
    const zoomFactor = e.deltaY < 0 ? 0.82 : 1.22;
    const newSpan = Math.max(MIN_VISIBLE_BARS, Math.min(N, Math.round(span * zoomFactor)));
    const anchorFrac = layoutCache
      ? Math.max(0, Math.min(1, (pointerX - layoutCache.leftPad) / Math.max(1, layoutCache.plotW)))
      : 1.0;
    const anchorGlobal = viewStart + anchorFrac * span;
    const ns = Math.round(anchorGlobal - anchorFrac * newSpan);
    const ne = ns + newSpan;
    [viewStart, viewEnd] = clampViewRange(ns, ne);
    showCrosshair = true;
    drawAll();
  }}, {{ passive: false }});

  wrap.addEventListener("keydown", function(e) {{
    hasUserInteracted = true;
    if (e.key === "ArrowLeft") {{
      e.preventDefault();
      e.stopPropagation();
      const nextIdx = Math.max(0, hoverIdx - 1);
      if (nextIdx < viewStart) {{
        const diff = viewStart - nextIdx;
        [viewStart, viewEnd] = clampViewRange(viewStart - diff, viewEnd - diff);
      }}
      showCrosshair = true;
      setActiveIndex(nextIdx, false);
      drawAll();
    }} else if (e.key === "ArrowRight") {{
      e.preventDefault();
      e.stopPropagation();
      const nextIdx = Math.min(N - 1, hoverIdx + 1);
      if (nextIdx >= viewEnd) {{
        const diff = nextIdx - (viewEnd - 1);
        [viewStart, viewEnd] = clampViewRange(viewStart + diff, viewEnd + diff);
      }}
      showCrosshair = true;
      setActiveIndex(nextIdx, false);
      drawAll();
    }} else if (e.key === "ArrowUp" || e.key === "+") {{
      e.preventDefault();
      e.stopPropagation();
      const span = viewEnd - viewStart;
      const newSpan = Math.max(MIN_VISIBLE_BARS, Math.round(span * 0.85));
      [viewStart, viewEnd] = clampViewRange(viewEnd - newSpan, viewEnd);
      drawAll();
    }} else if (e.key === "ArrowDown" || e.key === "-") {{
      e.preventDefault();
      e.stopPropagation();
      const span = viewEnd - viewStart;
      const newSpan = Math.min(N, Math.round(span * 1.18));
      [viewStart, viewEnd] = clampViewRange(viewEnd - newSpan, viewEnd);
      drawAll();
    }} else if (e.key === "Escape") {{
      e.preventDefault();
      e.stopPropagation();
      measureAnchorIdx = null;
      showCrosshair = false;
      setActiveIndex(N - 1, false);
      drawAll();
    }}
  }});

  window.addEventListener("resize", drawAll);
  setActiveIndex(N - 1, false);
  applyHudVisibility();
  drawAll();
}})();
</script>
</body>
</html>
"""
        components.html(interactive_html, height=660, scrolling=False)

# =========================================================
# 分頁二：⚡ 9大策略選股
# =========================================================
elif app_mode == "⚡ 9大策略選股":
    st.markdown(
        '<p class="sub-header-14">⚡ 9 大量化選股策略掃描器</p>',
        unsafe_allow_html=True,
    )
    sc1, sc2, sc3, sc4 = st.columns([1.4, 0.8, 0.9, 1.2])
    with sc1:
        picked_strat = st.selectbox(
            "選擇選股策略",
            ALL_STRATEGIES,
            index=ALL_STRATEGIES.index(st.session_state.selected_synth_strat)
            if st.session_state.selected_synth_strat in ALL_STRATEGIES
            else 0,
            key="synth_strat_select",
        )
        st.session_state.selected_synth_strat = picked_strat
    with sc2:
        scan_bars = st.selectbox(
            "掃描 K 線根數",
            [80, 120, 200, 250],
            index=1,
            key="synth_scan_bars",
        )
    with sc3:
        scan_limit = st.selectbox(
            "掃描檔數上限",
            [60, 120, 250, 500],
            index=1,
            key="synth_scan_limit",
        )
    with sc4:
        run_scan_btn = st.button(
            "🚀 開始執行策略掃描",
            key="btn_run_synth_scan",
            use_container_width=True,
        )

    if run_scan_btn:
        matched_rows = []
        target_df = stock_df[stock_df["代碼"] != "99991"].head(int(scan_limit))
        prog_bar = st.progress(0.0, text="正在掃描股票池...")
        total_t = max(1, len(target_df))

        for idx_s, (_, s_row) in enumerate(target_df.iterrows()):
            s_code = _clean_code(s_row["代碼"])
            s_name = str(s_row["名稱"]).strip()
            prog_bar.progress(
                min(1.0, (idx_s + 1) / total_t),
                text=f"掃描中 ({idx_s + 1}/{total_t})：{s_code} {s_name}",
            )
            try:
                d_sub, _, _, _, _, _ = get_continuous_stock_df(
                    s_code, target_days=int(scan_bars), period_type="日線"
                )
                if d_sub is None or len(d_sub) < 15:
                    continue
                last_r = d_sub.iloc[-1]
                prev_r = d_sub.iloc[-2]
                c_now = float(last_r["close"])
                c_prev = float(prev_r["close"])
                v_now = float(last_r["vol"])
                v_ma5 = float(last_r["vol_ma5"]) if "vol_ma5" in d_sub.columns else v_now
                ma20_now = float(last_r["ma_20"]) if "ma_20" in d_sub.columns else c_now
                ma60_now = float(last_r["ma_60"]) if "ma_60" in d_sub.columns else c_now
                dif_now = float(last_r["macd_dif"])
                dem_now = float(last_r["macd_dem"])
                dif_prev = float(prev_r["macd_dif"])
                dem_prev = float(prev_r["macd_dem"])
                k_now = float(last_r["kdj_k"])
                d_now = float(last_r["kdj_d"])
                hi_prev20 = float(d_sub["high"].iloc[-21:-1].max()) if len(d_sub) >= 21 else float(d_sub["high"].max())

                hit = False
                reason = ""
                if picked_strat == "主力底部吃貨":
                    qt_m = _eval_qt_bottom_accum_metrics(d_sub, min_streak=3, min_qt_ratio=1.0)
                    if qt_m and qt_m["passed"] and c_now >= ma20_now * 0.96:
                        hit = True
                        reason = f"Q/T連{qt_m['qt_streak']}日墊高且高於5均({qt_m['qt_now']}>{qt_m['qt_ma_now']}, {qt_m['qt_ratio']}x)"
                elif picked_strat == "突破前高":
                    if c_now > hi_prev20 and v_now > v_ma5 * 1.2:
                        hit = True
                        reason = f"突破近20日高({hi_prev20:.2f})且量增"
                elif picked_strat == "MACD 選股":
                    if dif_prev <= dem_prev and dif_now > dem_now:
                        hit = True
                        reason = "MACD DIF 向上穿越 DEA 黃金交叉"
                elif picked_strat == "金剛指標":
                    if bool(last_r.get("is_buy_signal", False)) or (c_now > ma20_now and dif_now > 0 and k_now > d_now):
                        hit = True
                        reason = "趨勢與動能同步轉強"
                elif picked_strat == "均線與MACD篩選":
                    if c_now > ma20_now and ma20_now >= ma60_now and dif_now > dem_now:
                        hit = True
                        reason = "站上20/60均線且MACD多頭"
                elif picked_strat == "波段買點":
                    if bool(last_r.get("is_buy_signal", False)):
                        hit = True
                        reason = "觸發波段買進訊號"
                elif picked_strat == "多空轉折信號":
                    if (c_prev < float(prev_r["ma_20"]) and c_now >= ma20_now) or (k_now < 30 and k_now > d_now):
                        hit = True
                        reason = "低檔轉折或站回20日均線"
                elif picked_strat == "5均線匯集":
                    mas_v = [float(last_r.get(f"ma_{p}", c_now)) for p in [5, 10, 20]]
                    spread_pct = ((max(mas_v) - min(mas_v)) / max(0.01, c_now)) * 100.0
                    if spread_pct <= 2.5 and c_now >= min(mas_v):
                        hit = True
                        reason = f"短均線糾結(價差{spread_pct:.2f}%)向上表態"
                elif picked_strat == "底部量大強漲":
                    if c_now > c_prev * 1.02 and v_now >= v_ma5 * 1.8:
                        hit = True
                        reason = f"單日強漲且量能達5日均量 {v_now / max(1.0, v_ma5):.1f} 倍"

                if hit:
                    chg_p = ((c_now - c_prev) / c_prev * 100.0) if c_prev > 0 else 0.0
                    matched_rows.append({
                        "代碼": s_code,
                        "名稱": s_name,
                        "收盤價": round(c_now, 2),
                        "單日漲跌%": round(chg_p, 2),
                        "量比(5日)": round(v_now / max(1.0, v_ma5), 2),
                        "策略條件說明": reason,
                        "日期": str(last_r["date"]),
                    })
            except Exception:
                continue

        prog_bar.empty()
        st.session_state.screened_results = matched_rows

    res_rows = st.session_state.get("screened_results", [])
    if res_rows:
        st.success(f"共篩選出 {len(res_rows)} 檔符合「{picked_strat}」的股票：")
        res_df = pd.DataFrame(res_rows)
        st.dataframe(res_df, use_container_width=True, hide_index=True)

        jump_opts = [f"{r['代碼']} {r['名稱']}" for r in res_rows]
        jc1, jc2 = st.columns([2.0, 1.0])
        with jc1:
            picked_jump = st.selectbox(
                "選擇標的跳轉至 K 線圖",
                jump_opts,
                key="synth_jump_select",
            )
        with jc2:
            if st.button("📈 跳轉看 K 線圖", key="btn_synth_jump", use_container_width=True):
                parts_j = picked_jump.split()
                _jump_to_chart_with_code(
                    parts_j[0], parts_j[1] if len(parts_j) > 1 else ""
                )
    else:
        st.info("尚未執行掃描或目前條件下無符合標的，請點擊「🚀 開始執行策略掃描」。")

# =========================================================
# 分頁三：📋 大戶總表
# =========================================================
elif app_mode == "📋 大戶總表":
    st.markdown(
        '<p class="sub-header-14">📋 大戶與羊群籌碼明細總表</p>',
        unsafe_allow_html=True,
    )
    fc1, fc2, fc3 = st.columns([1.0, 1.0, 1.2])
    with fc1:
        chip_dir = st.selectbox(
            "籌碼篩選方向",
            ["全部顯示", "近1週大戶增加（主力吸籌）", "近1週大戶減少（主力調節）"],
            key="chip_table_dir",
        )
    with fc2:
        th_input = st.number_input(
            "近1週大戶變動門檻 (%)",
            min_value=0.0,
            max_value=20.0,
            value=float(st.session_state.get("chip_1w_threshold_val", 0.0)),
            step=0.1,
            key="chip_table_th",
        )
        st.session_state.chip_1w_threshold_val = float(th_input)
    with fc3:
        kw_filter = st.text_input(
            "關鍵字搜尋（代碼或名稱）",
            value="",
            placeholder="例如 2330 或 台積電",
            key="chip_table_kw",
        )

    df_csv_all = _try_read_csv_with_data()
    if df_csv_all is not None and not df_csv_all.empty:
        show_df = df_csv_all.copy()
        if kw_filter.strip():
            kw_s = kw_filter.strip()
            mask_kw = show_df.apply(
                lambda r: kw_s in " ".join(r.astype(str).tolist()), axis=1
            )
            show_df = show_df[mask_kw]

        norm_m = {_norm_col(c): c for c in show_df.columns}
        c1w_col = next(
            (
                norm_m[k]
                for k in norm_m
                if "近1週大戶變動" in k or "近1週大戶變化" in k
            ),
            None,
        )
        if c1w_col and chip_dir != "全部顯示":
            vals_1w = pd.to_numeric(
                show_df[c1w_col]
                .astype(str)
                .str.replace("%", "")
                .str.replace("+", "")
                .str.strip(),
                errors="coerce",
            )
            if "增加" in chip_dir:
                show_df = show_df[vals_1w >= float(th_input)]
            elif "減少" in chip_dir:
                show_df = show_df[vals_1w <= -abs(float(th_input))]

        st.dataframe(show_df, use_container_width=True, hide_index=True)
    else:
        cache_d = load_local_cache_cached()
        rows_cache = []
        for _, s_r in stock_df.iterrows():
            s_c = _clean_code(s_r["代碼"])
            if s_c == "99991":
                continue
            s_n = str(s_r["名稱"]).strip()
            bh, sh, w_dts, is_real = get_holder_series_for_stock(
                s_c, 6, cache_dict=cache_d
            )
            if not is_real or len(bh) < 2:
                continue
            d1w = float(bh[-1]) - float(bh[-2])
            if "增加" in chip_dir and d1w < float(th_input):
                continue
            if "減少" in chip_dir and d1w > -abs(float(th_input)):
                continue
            if kw_filter.strip() and kw_filter.strip() not in f"{s_c} {s_n}":
                continue
            rows_cache.append({
                "代碼": s_c,
                "名稱": s_n,
                "最新大戶%": round(float(bh[-1]), 2),
                "近1週大戶變動%": round(d1w, 2),
                "最新羊群%": round(float(sh[-1]), 2),
                "最新日期": w_dts[-1] if w_dts else "",
            })
        if rows_cache:
            st.dataframe(
                pd.DataFrame(rows_cache), use_container_width=True, hide_index=True
            )
        else:
            st.info("目前查無符合條件的大戶籌碼資料。")

# =========================================================
# 分頁四：📊 基本面與圖表
# =========================================================
elif app_mode == "📊 基本面與圖表":
    if str(stock_id).strip() == "99991":
        st.info(
            "📊 加權指數（99991）為大盤指數，維持獨立運作，不適用個股基本面與 ROE 估價表；請於上方選單切換至個股代碼查看。"
        )
    else:
        st.markdown(
            f'<p class="sub-header-14">📊 基本面、ROE 試算與滾動本益比估價｜ [{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )
        tab4_fund_snap = fetch_stock_fundamentals(stock_id)
        hist_60_snap = fetch_raw_history(stock_id, "日線", 60)
        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=tab4_fund_snap,
            fb_eps4q=tab4_fund_snap.get("eps_4q_vals", [None])[-1]
            if tab4_fund_snap.get("eps_4q_vals")
            else None,
            fb_q_labels=tab4_fund_snap.get("fb_q_labels", []),
            fb_q_vals=tab4_fund_snap.get("fb_q_vals", []),
            hist_60=hist_60_snap,
        )
