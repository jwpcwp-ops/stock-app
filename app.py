from render_fundamental_tab_stock import render_fundamental_tab_stock
import json
import os
import re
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

FEIHU_BAR_STEPS = [25, 50, 90, 150, 200, 250, 300, 500, 900]#擴大範圍天數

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
        header[data-testid="stHeader"] { display: none !important; }
        footer { display: none !important; }

        .block-container {
            padding-top: 0.04rem !important;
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

def _norm_roc_or_ad_year(txt):
    """將 '114'、'114年度'、'2025'、'2025Q4' 等統一轉成西元年字串 '2025'"""
    s = str(txt or "").strip()
    m = re.search(r"(19\d\d|20\d\d|\d{2,3})", s)
    if not m:
        return ""
    val = int(m.group(1))
    if val < 1911:
        val += 1911
    return str(val)

def _fetch_fubon_fig1_bundle(code):
    empty_bundle = {
        "periods_8": [],
        "equity_8": [0.0] * 8,
        "ni_8": [0.0] * 8,
        "div_years": [],
        "div_map": {},
        "eps_y_map": {},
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
    div_years = []
    div_map = {}
    eps_y_map = {}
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
        q_cands = [sp.get_text(strip=True) for sp in spans1 if re.match(r"^\d{4}\.\dQ$", sp.get_text(strip=True))]
        if not q_cands:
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
        if not periods_8:
            q2 = [sp.get_text(strip=True) for sp in spans2 if re.match(r"^\d{4}\.\dQ$", sp.get_text(strip=True))]
            if q2:
                periods_8 = q2[:8]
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
        parsed_div = False
        try:
            dfs_d = pd.read_html(StringIO(r_d.text))
            for df_t in dfs_d:
                if df_t is None or df_t.empty or df_t.shape[1] < 4:
                    continue
                flat_t = " ".join(df_t.astype(str).values.flatten()[:30])
                if "股利" in flat_t and ("年度" in flat_t or "發放" in flat_t or "股息" in flat_t):
                    for _, row_s in df_t.iterrows():
                        yr_ad = _norm_roc_or_ad_year(row_s.iloc[0])
                        if yr_ad and yr_ad not in div_map:
                            tot_val = _clean_num_fubon(row_s.iloc[3]) if df_t.shape[1] > 3 else _clean_num_fubon(row_s.iloc[-1])
                            div_years.append(yr_ad)
                            div_map[yr_ad] = tot_val
                    if div_years:
                        parsed_div = True
                        break
        except Exception:
            parsed_div = False

        if not parsed_div:
            for td in soup_d.find_all("td", class_="t3n0"):
                yr_txt = td.get_text(strip=True)
                yr_ad = _norm_roc_or_ad_year(yr_txt)
                if yr_ad and yr_ad not in div_map:
                    vt = td.find_next_sibling("td", class_="t3n1")
                    if vt:
                        div_years.append(yr_ad)
                        div_map[yr_ad] = _clean_num_fubon(vt.get_text())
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
        yr_headers = []
        for sp in soup_yr.find_all("span"):
            txt = sp.get_text(strip=True)
            if re.match(r"^(20\d\d|1\d\d)(年度)?$", txt):
                ya = _norm_roc_or_ad_year(txt)
                if ya and ya not in yr_headers:
                    yr_headers.append(ya)

        y_lb = soup_yr.find("span", string=re.compile("每股盈餘"))
        if y_lb and y_lb.find_parent():
            eps_y_list = [
                c.get_text(strip=True)
                for c in y_lb.find_parent().find_all("span", class_="table-cell")
                if "每股盈餘" not in c.get_text()
            ]
            for idx_y, y_code in enumerate(yr_headers[:len(eps_y_list)]):
                eps_y_map[y_code] = _clean_num_fubon(eps_y_list[idx_y])
    except Exception:
        pass

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_years": div_years,
        "div_map": div_map,
        "eps_y_map": eps_y_map,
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

    avg_pe_60d = None
    base_date_str = datetime.today().strftime("%m/%d")
    if hist_60:
        raw_d = str(hist_60[-1].get("date", "")).split(" ")[0]
        if raw_d:
            base_date_str = raw_d[-5:] if len(raw_d) >= 5 else raw_d
        if eps_4q_num and eps_4q_num > 0:
            closes_60 = [float(x["close"]) for x in hist_60 if x.get("close")]
            if closes_60:
                avg_pe_60d = (sum(closes_60) / len(closes_60)) / eps_4q_num

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )
    if str(stock_id).strip().replace(".0", "") == "99991":
        return
    twse_60d = fetch_twse_60d_rolling_pe(stock_id, window=60)
    avg_pe_60d = twse_60d["rolling_pe"] if twse_60d.get("is_sufficient") else None
    if twse_60d.get("as_of_date"):
        raw_twse_d = str(twse_60d["as_of_date"]).split(" ")[0]
        base_date_str = raw_twse_d[-5:] if len(raw_twse_d) >= 5 else raw_twse_d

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

    _fb_fig1_top = _fetch_fubon_fig1_bundle(stock_id)
    _p8_top = _fb_fig1_top.get("periods_8") or []
    _eq8_top = [_clean_num_fubon(x) for x in (_fb_fig1_top.get("equity_8") or [])[:8]]
    while len(_eq8_top) < 8:
        _eq8_top.append(0.0)
    _ni8_top = [_clean_num_fubon(x) for x in (_fb_fig1_top.get("ni_8") or [])[:8]]
    while len(_ni8_top) < 8:
        _ni8_top.append(0.0)
    _epsy_top = _fb_fig1_top.get("eps_y_list") or []
    _e0_top = _clean_num_fubon(_epsy_top[0]) if len(_epsy_top) >= 1 else 0.0
    _e1_top = _clean_num_fubon(_epsy_top[1]) if len(_epsy_top) >= 2 else 0.0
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

        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：富邦證券單季損益表　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a></div>',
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

        _fb_fig1 = _fetch_fubon_fig1_bundle(stock_id)
        _p8 = _fb_fig1.get("periods_8") or []
        _eq8 = _fb_fig1.get("equity_8") or ([0.0] * 8)
        _ni8 = _fb_fig1.get("ni_8") or ([0.0] * 8)
        _dy_list = _fb_fig1.get("div_years") or []
        _dmap = _fb_fig1.get("div_map") or {}
        _eps_ymap = _fb_fig1.get("eps_y_map") or {}
        _epsy = _fb_fig1.get("eps_y_list") or []

        def _pad8(arr, fill=0.0):
            out = [_clean_num_fubon(x) for x in (arr or [])[:8]]
            while len(out) < 8:
                out.append(fill)
            return out

        _eq8 = _pad8(_eq8, 0.0)
        _ni8 = _pad8(_ni8, 0.0)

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

        # 動態對齊富邦網頁實際表頭年度（若尚未公告最新年度股利，自動對齊網頁已公告年度）
        candidate_yrs = []
        for y_item in (_dy_list + list(_eps_ymap.keys())):
            if y_item and y_item not in candidate_yrs:
                candidate_yrs.append(y_item)
        candidate_yrs = sorted(candidate_yrs, reverse=True)
        cur_ad_yr = datetime.today().year
        yr_cols = (candidate_yrs + [str(cur_ad_yr - i) for i in range(6)])[:5]

        div_vals_5y = [
            f"{_clean_num_fubon(_dmap.get(y, 0.0)):.2f}" if y in _dmap else "--"
            for y in yr_cols
        ]
        eps_vals_5y = []
        eps_nums_5y = []
        for i, y in enumerate(yr_cols):
            if y in _eps_ymap:
                ev = _clean_num_fubon(_eps_ymap[y])
                eps_vals_5y.append(f"{ev:.2f}")
                eps_nums_5y.append(ev)
            elif not _eps_ymap and i < len(_epsy):
                ev = _clean_num_fubon(_epsy[i])
                eps_vals_5y.append(f"{ev:.2f}")
                eps_nums_5y.append(ev)
            else:
                eps_vals_5y.append("--")
                eps_nums_5y.append(0.0)

        payout_nums = []
        payout_cells = []
        for y_idx, y in enumerate(yr_cols):
            has_div = y in _dmap
            d_num = _clean_num_fubon(_dmap.get(y, 0.0))
            e_num = eps_nums_5y[y_idx]
            if has_div and e_num > 0:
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

        e0 = eps_nums_5y[0] if len(eps_nums_5y) >= 1 and eps_vals_5y[0] != "--" else (_clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else 0.0)
        e1 = eps_nums_5y[1] if len(eps_nums_5y) >= 2 and eps_vals_5y[1] != "--" else (_clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else 0.0)
        if e1 != 0:
            eps_growth_num = round(((e0 - e1) / abs(e1)) * 100.0, 2)
            eps_growth_disp = f"{eps_growth_num:.2f}%"
        else:
            eps_growth_num = 0.0
            eps_growth_disp = "--"

        eps_4q_curr = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else e0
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
    font-size: 14px;
    font-weight: 900;
    text-align: left;
    padding: 4px 10px;
    border-top: 2px solid #60a5fa;
    border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 42% 58%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 11px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 12.5px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 13px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 13px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 14.5px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 12px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 13px; font-weight: 900; text-decoration: underline; }}
  .f2-banner-right a, .f2-link-blue a {{ color: #1d4ed8; text-decoration: underline; font-weight: 900; }}
  .f2-banner-right a:hover, .f2-link-blue a:hover {{ color: #0e7490; }}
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
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{stock_id}.djhtm" target="_blank" rel="noopener noreferrer">股息</a></td>
          <td class="f2-dark-val">{div_vals_5y[0]}</td>
          <td class="f2-dark-val">{div_vals_5y[1]}</td>
          <td class="f2-dark-val">{div_vals_5y[2]}</td>
          <td class="f2-dark-val">{div_vals_5y[3]}</td>
          <td class="f2-dark-val">{div_vals_5y[4]}</td>
        </tr>
        <tr>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={stock_id}" target="_blank" rel="noopener noreferrer">查年度<br>EPS</a></td>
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
        components.html(fig1_roe_html, height=560, scrolling=True)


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


def render_fundamental_tab_index(
    stock_id,
    stock_name,
    tab4_fund,
    fb_eps4q,
    fb_q_labels,
    fb_q_vals,
    hist_60,
):
    st.markdown(
        '<p class="sub-header-14">📊 大盤基本面與估值區間總覽（富邦單季財報模組）</p>',
        unsafe_allow_html=True,
    )
    st.info(
        f"目前查詢標的為 **[{stock_id}] {stock_name}**（大盤加權指數），已保留獨立大盤檢視區塊，不與個股「近4季EPS*滾動式本益比」混用。"
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("指數名稱", f"[{stock_id}] {stock_name}")
    c2.metric("大盤參考PE", tab4_fund.get("pe_str", "--"))
    c3.metric("大盤殖利率", tab4_fund.get("yield_str", "--"))
    c4.metric(
        "最新收盤點位",
        f"{hist_60[-1]['close']:.2f}" if hist_60 else "--",
    )


def _fetch_fubon_eps_4q_and_quarters(stock_id):
    zcq = fetch_fubon_zcq_statement(stock_id)
    if zcq.get("eps"):
        q_eps_newest = list(reversed([v for v in zcq["eps"] if v is not None]))
        q_lbl_newest = list(reversed(zcq["periods"]))[: len(q_eps_newest)]
        return zcq.get("eps_4q_sum"), q_lbl_newest, q_eps_newest
    return None, [], []


@st.cache_data(ttl=900)
def fetch_tab4_fundamental_metrics(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    res = {
        "pe_val": None,
        "pe_str": "--",
        "yield_val": None,
        "yield_str": "--",
        "eps_4q_val": None,
        "eps_4q_str": "--",
        "source_note": "",
    }
    if not clean_id or clean_id == "99991":
        res["source_note"] = "加權指數無單一個股 EPS / 殖利率"
        return res

    pe_v, yld_v = _fetch_twse_pe_yield(clean_id)
    src_tags = []
    if pe_v is not None or yld_v is not None:
        src_tags.append("TWSE")

    if pe_v is None or yld_v is None:
        tpex_pe, tpex_yld = _fetch_tpex_pe_yield(clean_id)
        if pe_v is None and tpex_pe is not None:
            pe_v = tpex_pe
        if yld_v is None and tpex_yld is not None:
            yld_v = tpex_yld
        if tpex_pe is not None or tpex_yld is not None:
            src_tags.append("TPEx")

    eps_4q_v, _, _ = _fetch_fubon_eps_4q_and_quarters(clean_id)
    if eps_4q_v is not None:
        src_tags.append("富邦單季財報")

    if pe_v is None or yld_v is None or eps_4q_v is None:
        for suffix in (".TW", ".TWO"):
            try:
                tk = yf.Ticker(f"{clean_id}{suffix}")
                info = tk.info or {}
                if not info:
                    continue
                if pe_v is None:
                    cand_pe = _parse_pos_float(info.get("trailingPE"))
                    if cand_pe is not None and cand_pe > 0:
                        pe_v = cand_pe
                if yld_v is None:
                    raw_dy = _parse_pos_float(info.get("dividendYield"))
                    if raw_dy is not None and raw_dy > 0:
                        yld_v = raw_dy * 100.0 if raw_dy < 0.5 else raw_dy
                if eps_4q_v is None:
                    cand_eps = _parse_pos_float(info.get("trailingEps"))
                    if cand_eps is not None:
                        eps_4q_v = cand_eps
                if pe_v is not None or yld_v is not None or eps_4q_v is not None:
                    src_tags.append("Yahoo Finance")
                    break
            except Exception:
                continue

    if pe_v is not None and pe_v > 0:
        res["pe_val"] = float(pe_v)
        res["pe_str"] = f"{pe_v:.2f} 倍"
    if yld_v is not None and yld_v >= 0:
        res["yield_val"] = float(yld_v)
        res["yield_str"] = f"{yld_v:.2f}%"
    if eps_4q_v is not None:
        res["eps_4q_val"] = float(eps_4q_v)
        res["eps_4q_str"] = f"{eps_4q_v:.2f} 元"
    res["source_note"] = " / ".join(dict.fromkeys(src_tags)) if src_tags else "暫無公開資料"
    return res

@st.cache_data(ttl=1800)
def fetch_per_pbr_river_series(stock_id, dates_tuple):
    n = len(dates_tuple)
    if n == 0:
        return None
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None

    eps_events = []
    bps_events = []
    for suffix in (".TW", ".TWO"):
        try:
            tk = yf.Ticker(f"{clean_id}{suffix}")
            q_inc = getattr(tk, "quarterly_income_stmt", None)
            if q_inc is None or q_inc.empty:
                q_inc = getattr(tk, "quarterly_financials", None)
            eps_row = _extract_eps_row_from_df(q_inc)
            if eps_row is not None and len(eps_row) >= 1:
                if len(eps_row) >= 4:
                    ttm_s = eps_row.rolling(4).sum().dropna()
                    if not ttm_s.empty:
                        eps_events = list(zip(ttm_s.index, ttm_s.values))
                if not eps_events:
                    eps_events = [
                        (dt_i, float(v_i) * 4.0)
                        for dt_i, v_i in zip(eps_row.index, eps_row.values)
                    ]

            q_bs = getattr(tk, "quarterly_balance_sheet", None)
            info_dict = {}
            try:
                info_dict = tk.info or {}
            except Exception:
                info_dict = {}
            shares_out = info_dict.get("sharesOutstanding") or info_dict.get("impliedSharesOutstanding")

            if q_bs is not None and not q_bs.empty and shares_out and float(shares_out) > 0:
                eq_key = next(
                    (
                        k
                        for k in [
                            "Stockholders Equity",
                            "Total Stockholder Equity",
                            "Common Stock Equity",
                            "Total Equity Gross Minority Interest",
                        ]
                        if k in q_bs.index
                    ),
                    None,
                )
                if eq_key is not None:
                    eq_s = pd.to_numeric(q_bs.loc[eq_key], errors="coerce").dropna()
                    if not eq_s.empty:
                        bps_s = eq_s / float(shares_out)
                        bps_events = list(zip(bps_s.index, bps_s.values))
            if not bps_events and info_dict.get("bookValue"):
                bps_events = [(dates_tuple[0], float(info_dict["bookValue"]))]
            if not eps_events and info_dict.get("trailingEps"):
                eps_events = [(dates_tuple[0], float(info_dict["trailingEps"]))]

            if eps_events or bps_events:
                break
        except Exception:
            continue

    if not eps_events and not bps_events:
        return None

    eps_dates, eps_vals = _build_asof_table(eps_events)
    bps_dates, bps_vals = _build_asof_table(bps_events)

    eps_arr = np.full(n, np.nan, dtype=float)
    bps_arr = np.full(n, np.nan, dtype=float)
    for i, d_str in enumerate(dates_tuple):
        ev = _lookup_asof_value(eps_dates, eps_vals, d_str)
        bv = _lookup_asof_value(bps_dates, bps_vals, d_str)
        if ev is not None:
            eps_arr[i] = ev
        if bv is not None:
            bps_arr[i] = bv

    if np.all(np.isnan(eps_arr)) and np.all(np.isnan(bps_arr)):
        return None
    return {"eps_ttm": eps_arr, "bps": bps_arr}

def _calc_river_bands(base_series, mults):
    arr = np.asarray(base_series, dtype=float)
    valid = np.where(np.isfinite(arr) & (arr > 0), arr, np.nan)
    return [valid * m for m in mults]

# ---------------------------------------------------------
# 6. 技術指標、QT（每筆均量）與波段訊號計算
# ---------------------------------------------------------
def calculate_indicators(df):
    close = df["close"]
    high = df["high"]
    low = df["low"]

    for p in [5, 10, 20, 35, 60, 120, 200]:
        df[f"MA{p}"] = close.rolling(window=p, min_periods=1).mean()

    df["BB_MID"] = close.rolling(window=20, min_periods=1).mean()
    bb_std = close.rolling(window=20, min_periods=1).std().fillna(0)
    df["BB_UPPER"] = df["BB_MID"] + 2 * bb_std
    df["BB_LOWER"] = df["BB_MID"] - 2 * bb_std

    df["BIAS10"] = ((close - df["MA10"]) / df["MA10"].replace(0, np.nan) * 100).fillna(0)
    df["BIAS20"] = ((close - df["MA20"]) / df["MA20"].replace(0, np.nan) * 100).fillna(0)

    low_min = low.rolling(window=9, min_periods=1).min()
    high_max = high.rolling(window=9, min_periods=1).max()
    rsv = (close - low_min) / (high_max - low_min + 1e-9) * 100
    k_list, d_list = [], []
    k_prev, d_prev = 50.0, 50.0
    for r in rsv:
        k_curr = (2 / 3) * k_prev + (1 / 3) * r
        d_curr = (2 / 3) * d_prev + (1 / 3) * k_curr
        k_list.append(k_curr)
        d_list.append(d_curr)
        k_prev, d_prev = k_curr, d_curr
    df["K"] = k_list
    df["D"] = d_list

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["DIF"] = ema12 - ema26
    df["MACD"] = df["DIF"].ewm(span=9, adjust=False).mean()
    df["OSC"] = (df["DIF"] - df["MACD"]) * 2

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain6 = gain.ewm(alpha=1 / 6, adjust=False).mean()
    avg_loss6 = loss.ewm(alpha=1 / 6, adjust=False).mean()
    df["RSI6"] = 100 - (100 / (1 + avg_gain6 / (avg_loss6 + 1e-9)))
    avg_gain12 = gain.ewm(alpha=1 / 12, adjust=False).mean()
    avg_loss12 = loss.ewm(alpha=1 / 12, adjust=False).mean()
    df["RSI12"] = 100 - (100 / (1 + avg_gain12 / (avg_loss12 + 1e-9)))

    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    df["PDI"] = (
        pd.Series(plus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean()
        / (atr + 1e-9)
        * 100
    )
    df["MDI"] = (
        pd.Series(minus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean()
        / (atr + 1e-9)
        * 100
    )
    dx = (df["PDI"] - df["MDI"]).abs() / (df["PDI"] + df["MDI"] + 1e-9) * 100
    df["ADX"] = dx.ewm(alpha=1 / 14, adjust=False).mean()

    h10 = high.rolling(10, min_periods=1).max()
    l10 = low.rolling(10, min_periods=1).min()
    df["WR10"] = (h10 - close) / (h10 - l10 + 1e-9) * 100

    tp = (high + low + close) / 3
    tp_ma = tp.rolling(14, min_periods=1).mean()
    md = tp.rolling(14, min_periods=1).apply(
        lambda x: np.mean(np.abs(x - np.mean(x))), raw=True
    )
    df["CCI"] = (tp - tp_ma) / (0.015 * md + 1e-9)

    # QT（每筆均量）指標計算：總成交張數 / 總成交筆數；若無真實筆數則由波動結構估算
    vol_s = pd.to_numeric(df["vol"], errors="coerce").fillna(0.0).clip(lower=0.0)
    if "tx_count" in df.columns and df["tx_count"].notna().any():
        tx_s = pd.to_numeric(df["tx_count"], errors="coerce").replace(0, np.nan)
        qt_raw = (vol_s / tx_s).ffill().fillna(0.0)
    else:
        spread_pct = ((high - low) / close.replace(0, np.nan)).fillna(0.015).clip(lower=0.004)
        body_pct = ((close - df["open"]).abs() / close.replace(0, np.nan)).fillna(0.005)
        est_tx = (
            np.sqrt(vol_s.clip(lower=1.0))
            * (1.0 + spread_pct * 18.0)
            / (1.0 + body_pct * 10.0)
        ).clip(lower=1.0)
        qt_raw = (vol_s / est_tx).replace([np.inf, -np.inf], np.nan).fillna(0.0)

    df["QT"] = qt_raw
    df["QT_MA5"] = df["QT"].rolling(QT_SMOOTH_WINDOW, min_periods=1).mean()
    df["QT_RATIO"] = (
        df["QT"] / df["QT_MA5"].shift(1).replace(0, np.nan)
    ).fillna(1.0)

    is_up_bar = close >= df["open"]
    is_spike = (df["QT_RATIO"] >= QT_SPIKE_RATIO) & (df["QT"] > 0)
    df["QT_BULL_SPIKE"] = is_spike & is_up_bar
    df["QT_BEAR_SPIKE"] = is_spike & (~is_up_bar)

    df["VOL_MA5"] = df["vol"].rolling(5, min_periods=1).mean()
    df["VOL_MA20"] = df["vol"].rolling(20, min_periods=1).mean()
    df["OBV"] = (np.sign(close.diff()).fillna(0) * df["vol"]).cumsum()
    return df

def calc_swing_signals(df):
    n = len(df)
    if n < 5:
        return pd.Series("", index=df.index)

    close = df["close"].values
    open_p = df["open"].values
    high = df["high"].values
    low = df["low"].values
    vol = df["vol"].values
    ma5 = df["MA5"].values
    ma10 = df["MA10"].values
    ma20 = df["MA20"].values
    dif = df["DIF"].values
    osc = df["OSC"].values
    k_val = df["K"].values
    d_val = df["D"].values

    def _ema(arr, span):
        return pd.Series(arr).ewm(span=span, adjust=False).mean().values

    def _sma_cn(arr, n_p, m_w=1):
        res = np.zeros_like(arr, dtype=float)
        res[0] = arr[0]
        alpha = m_w / n_p
        for idx in range(1, len(arr)):
            res[idx] = alpha * arr[idx] + (1 - alpha) * res[idx - 1]
        return res

    var1 = _ema(_ema(_ema(close, 3), 3), 3)
    zs = np.zeros(n)
    zs[1:] = (var1[1:] - var1[:-1]) / np.where(var1[:-1] == 0, 1e-9, var1[:-1]) * 100
    zd = _sma_cn(zs, 3, 1)
    zq = _sma_cn(zs, 1, 1)

    low_min9 = pd.Series(low).rolling(9, min_periods=1).min().values
    high_max9 = pd.Series(high).rolling(9, min_periods=1).max().values
    rsv_swing = (close - low_min9) / np.where(high_max9 == low_min9, 1e-9, high_max9 - low_min9) * 100
    k_sw = _sma_cn(rsv_swing, 3, 1)
    d_sw = _sma_cn(k_sw, 3, 1)
    j_sw = 3 * k_sw - 2 * d_sw
    j1 = _sma_cn(j_sw, 3, 1)

    llv13 = pd.Series(low).rolling(13, min_periods=1).min().values
    hhv13 = pd.Series(high).rolling(13, min_periods=1).max().values
    rsv13 = (close - llv13) / np.where(hhv13 == llv13, 1e-9, hhv13 - llv13) * 100
    k13 = _sma_cn(rsv13, 3, 1)
    d13 = _sma_cn(k13, 3, 1)
    j13 = 3 * k13 - 2 * d13
    j24 = _sma_cn(j13, 3, 1)

    a1 = np.zeros(n, dtype=bool)
    a2 = np.zeros(n, dtype=bool)
    a3 = np.zeros(n, dtype=bool)
    a4 = np.zeros(n, dtype=bool)
    for i in range(1, n):
        a1[i] = (zq[i - 1] <= zd[i - 1]) and (zq[i] > zd[i])
        a2[i] = (zq[i - 1] >= zd[i - 1]) and (zq[i] < zd[i])
        a3[i] = (j_sw[i - 1] <= j1[i - 1]) and (j_sw[i] > j1[i])
        a4[i] = (j13[i - 1] <= j24[i - 1]) and (j13[i] > j24[i])

    labels = [""] * n
    for i in range(5, n):
        sig_list = []
        if a1[i] and a3[i] and a4[i]:
            sig_list.append("全倉買")
        elif a1[i] and a3[i]:
            sig_list.append("加倉買")
        elif a1[i] and a4[i]:
            sig_list.append("波段買")
        elif a3[i] and a4[i]:
            sig_list.append("抄底")

        if (
            close[i] > open_p[i]
            and close[i] > ma5[i]
            and close[i] > ma10[i]
            and close[i] > ma20[i]
            and vol[i] > np.mean(vol[max(0, i - 5) : i]) * 1.5
            and osc[i] > 0
            and osc[i] > osc[i - 1]
        ):
            sig_list.append("攻擊")

        if (
            k_val[i - 1] <= d_val[i - 1]
            and k_val[i] > d_val[i]
            and k_val[i] < 45
            and close[i] >= ma10[i]
            and dif[i] > dif[i - 1]
        ):
            sig_list.append("買")

        if a2[i]:
            sig_list.append("賣")

        if sig_list:
            labels[i] = "/".join(dict.fromkeys(sig_list))

    return pd.Series(labels, index=df.index)

def detect_all_strategies_on_df(df):
    results = []
    if df is None or len(df) < 35:
        return results

    close = df["close"].values
    open_p = df["open"].values
    high = df["high"].values
    low = df["low"].values
    vol = df["vol"].values
    ma5 = df["MA5"].values
    ma10 = df["MA10"].values
    ma20 = df["MA20"].values
    ma60 = df["MA60"].values
    ma120 = df["MA120"].values
    dif = df["DIF"].values
    macd = df["MACD"].values
    osc = df["OSC"].values
    k_val = df["K"].values
    d_val = df["D"].values

    idx = len(df) - 1
    swing_series = calc_swing_signals(df)
    last_swing = swing_series.iloc[-1]

    if (
        close[idx] <= np.min(low[max(0, idx - 30) : idx + 1]) * 1.15
        and vol[idx] > np.mean(vol[max(0, idx - 20) : idx]) * 1.3
        and close[idx] > open_p[idx]
    ):
        results.append("主力底部吃貨")

    prev_high_20 = np.max(high[max(0, idx - 20) : idx])
    if (
        close[idx] > prev_high_20
        and close[idx - 1] <= prev_high_20
        and vol[idx] > np.mean(vol[max(0, idx - 10) : idx]) * 1.2
    ):
        results.append("突破前高")

    if (
        dif[idx] > macd[idx]
        and dif[idx - 1] <= macd[idx - 1]
        and dif[idx] > -0.5
    ) or (osc[idx] > 0 and osc[idx] > osc[idx - 1] > osc[idx - 2]):
        results.append("MACD 選股")

    if (
        close[idx] > ma5[idx] > ma10[idx] > ma20[idx]
        and vol[idx] > np.mean(vol[max(0, idx - 5) : idx]) * 1.5
        and close[idx] > open_p[idx]
    ):
        results.append("金剛指標")

    if (
        close[idx] > ma20[idx]
        and close[idx] > ma60[idx]
        and ma20[idx] >= ma20[idx - 1]
        and dif[idx] > 0
        and osc[idx] > 0
    ):
        results.append("均線與MACD篩選")

    if any(tag in last_swing for tag in ["全倉買", "加倉買", "波段買", "抄底", "買"]):
        results.append("波段買點")

    if (
        (
            k_val[idx] > d_val[idx]
            and k_val[idx - 1] <= d_val[idx - 1]
            and k_val[idx] < 50
        )
        or "全倉買" in last_swing
        or "加倉買" in last_swing
        or "波段買" in last_swing
    ):
        results.append("多空轉折信號")

    if idx >= 1:
        ma_vals_now = [ma5[idx], ma10[idx], ma20[idx], ma60[idx], ma120[idx]]
        ma_max_now = max(ma_vals_now)
        ma_min_now = min(ma_vals_now)
        spread_now = (ma_max_now - ma_min_now) / max(ma_min_now, 1e-6)
        cond_converge = spread_now <= 0.035
        cond_all_up = (
            ma5[idx] > ma5[idx - 1]
            and ma10[idx] > ma10[idx - 1]
            and ma20[idx] > ma20[idx - 1]
            and ma60[idx] > ma60[idx - 1]
            and ma120[idx] > ma120[idx - 1]
        )
        cond_break_out = close[idx] >= ma_max_now and close[idx] > open_p[idx]
        if cond_converge and cond_all_up and cond_break_out:
            results.append("5均線匯集")

    if idx >= 5:
        low_60 = np.min(low[max(0, idx - 60) : idx + 1])
        high_60 = np.max(high[max(0, idx - 60) : idx + 1])
        price_span = max(high_60 - low_60, 1e-6)
        pos_in_60d = (close[idx] - low_60) / price_span
        cond_at_bottom = pos_in_60d <= 0.35
        vol_ma5_prev = np.mean(vol[max(0, idx - 5) : idx])
        cond_huge_vol = vol[idx] >= max(vol_ma5_prev * 2.0, 100)
        gain_pct = (close[idx] - close[idx - 1]) / max(close[idx - 1], 1e-6) * 100
        cond_strong_up = gain_pct >= 3.5 and close[idx] > open_p[idx]
        if cond_at_bottom and cond_huge_vol and cond_strong_up:
            results.append("底部量大強漲")

    return results

# ---------------------------------------------------------
# 7. 籌碼資料整合與多日彙整邏輯
# ---------------------------------------------------------
def fetch_and_merge_data(stock_id, period_type="日線", n_bars=90, pan_offset=0):
    fetch_len = max(n_bars + pan_offset + 250, 420)
    raw_records = fetch_raw_history(stock_id, period_type, fetch_len)
    if not raw_records:
        return pd.DataFrame(), False

    df = pd.DataFrame(raw_records)
    df = calculate_indicators(df)

    total_len = len(df)
    end_idx = max(1, total_len - pan_offset)
    start_idx = max(0, end_idx - n_bars)
    df = df.iloc[start_idx:end_idx].copy().reset_index(drop=True)
    n = len(df)

    cache_dict = load_local_cache_cached()
    big_h, sheep_h, w_dates, has_real_tdcc = get_holder_series_for_stock(
        stock_id, n, cache_dict
    )

    if len(w_dates) > 0:
        w_dates_norm = [d.replace("-", "/") for d in w_dates]
        mapped_big = np.zeros(n)
        mapped_sheep = np.zeros(n)
        for i, k_date in enumerate(df["date"].values):
            k_d = str(k_date).split(" ")[0]
            idx_match = -1
            for w_i, w_d in enumerate(w_dates_norm):
                if w_d <= k_d:
                    idx_match = w_i
                else:
                    break
            if idx_match == -1:
                idx_match = 0
            mapped_big[i] = big_h[idx_match]
            mapped_sheep[i] = sheep_h[idx_match]
        df["big_holder"] = mapped_big
        df["sheep_holder"] = mapped_sheep
    else:
        df["big_holder"] = big_h
        df["sheep_holder"] = sheep_h

    return df, has_real_tdcc

@st.cache_data(ttl=120)
def run_daily_screener_scan(selected_strats):
    cache_dict = load_local_cache_cached()
    matched_rows = []
    if not selected_strats:
        return pd.DataFrame()

    for idx_row, row in stock_df.iterrows():
        code = _clean_code(row["代碼"])
        name = str(row["名稱"]).strip()
        if code == "99991" or not code:
            continue

        raw_records = fetch_raw_history(code, "日線", 160)
        if not raw_records or len(raw_records) < 35:
            continue

        df_calc = calculate_indicators(pd.DataFrame(raw_records))
        hit_strats = detect_all_strategies_on_df(df_calc)
        matched_selected = [s for s in hit_strats if s in selected_strats]

        if matched_selected:
            last_bar = df_calc.iloc[-1]
            prev_bar = df_calc.iloc[-2] if len(df_calc) >= 2 else last_bar
            chg_pct = (
                (last_bar["close"] - prev_bar["close"])
                / max(prev_bar["close"], 1e-6)
                * 100
            )
            big_arr, sheep_arr, _, has_real = get_holder_series_for_stock(
                code, 5, cache_dict
            )
            big_now = round(float(big_arr[-1]), 2) if has_real else None
            sheep_now = round(float(sheep_arr[-1]), 2) if has_real else None

            matched_rows.append({
                "代碼": code,
                "名稱": name,
                "收盤價": round(float(last_bar["close"]), 2),
                "漲跌幅(%)": round(float(chg_pct), 2),
                "成交量(張)": int(round(float(last_bar["vol"]), 0)),
                "符合選股策略": "、".join(matched_selected),
                "命中策略數": len(matched_selected),
                "大戶持股(%)": big_now if big_now is not None else "-",
                "散戶持股(%)": sheep_now if sheep_now is not None else "-",
                "資料日期": str(last_bar["date"]),
                "大戶籌碼查詢": _pyramid_link(code),
            })

    if not matched_rows:
        return pd.DataFrame()
    res_df = pd.DataFrame(matched_rows)
    res_df = res_df.sort_values(
        by=["命中策略數", "漲跌幅(%)"], ascending=[False, False]
    ).reset_index(drop=True)
    return res_df

def build_multi_day_gold_summary(
    period_choice="日",
    vol_mult_min=2.0,
    val_up_min=2.0,
    cache_version=0,
):
    _ = cache_version
    cache_dict = load_local_cache_cached()
    target_rows = []
    if os.path.exists(SIGNAL_CSV_PATH):
        try:
            df_sig = pd.read_csv(SIGNAL_CSV_PATH, dtype=str)
            col_c = next(
                (c for c in df_sig.columns if "代號" in c or "代碼" in c),
                df_sig.columns[0],
            )
            col_n = next(
                (c for c in df_sig.columns if "名稱" in c),
                df_sig.columns[1] if len(df_sig.columns) > 1 else None,
            )
            for _, r in df_sig.iterrows():
                c_str = _clean_code(r[col_c])
                if c_str and c_str != "99991" and c_str.lower() != "nan":
                    n_str = (
                        str(r[col_n]).strip()
                        if col_n and pd.notna(r[col_n])
                        else ID_TO_NAME.get(c_str, "")
                    )
                    target_rows.append((c_str, n_str))
        except Exception:
            pass

    if not target_rows:
        for _, r in stock_df.iterrows():
            c_str = _clean_code(r["代碼"])
            if c_str and c_str != "99991":
                target_rows.append((c_str, str(r["名稱"]).strip()))

    seen = set()
    unique_targets = []
    for c_str, n_str in target_rows:
        if c_str not in seen:
            seen.add(c_str)
            unique_targets.append((c_str, n_str))

    period_label = "週" if str(period_choice).startswith("週") else "日"
    fetch_p = "週線" if period_label == "週" else "日線"
    summary_rows = []
    for c_str, n_str in unique_targets:
        raw_records = fetch_raw_history(c_str, fetch_p, 80)
        if not raw_records or len(raw_records) < 10:
            continue
        df_c = calculate_indicators(pd.DataFrame(raw_records))
        last_b = df_c.iloc[-1]
        prev_b = df_c.iloc[-2]
        chg_pct = (
            (last_b["close"] - prev_b["close"]) / max(prev_b["close"], 1e-6) * 100
        )
        vol_now = float(last_b["vol"])
        vol_prev = float(prev_b["vol"])
        vol_ma5 = float(df_c["vol"].iloc[-6:-1].mean()) if len(df_c) >= 6 else max(vol_prev, 1.0)
        vol_ratio = vol_now / max(vol_ma5, 1.0)
        val_now = vol_now * float(last_b["close"])
        val_prev = max(vol_prev * float(prev_b["close"]), 1.0)
        val_ratio = val_now / val_prev

        if vol_ratio < float(vol_mult_min) or val_ratio < float(val_up_min):
            continue

        hit_strats = detect_all_strategies_on_df(df_c)
        big_arr, sheep_arr, _, has_real = get_holder_series_for_stock(
            c_str, 5, cache_dict
        )
        big_now = round(float(big_arr[-1]), 2) if has_real else None
        big_diff = (
            round(float(big_arr[-1] - big_arr[-2]), 2)
            if has_real and len(big_arr) >= 2
            else 0.0
        )
        sheep_now = round(float(sheep_arr[-1]), 2) if has_real else None

        summary_rows.append({
            "代碼": c_str,
            "名稱": n_str or ID_TO_NAME.get(c_str, ""),
            "週期": period_label,
            "收盤價": round(float(last_b["close"]), 2),
            "漲跌幅(%)": round(float(chg_pct), 2),
            "成交量(張)": int(round(vol_now, 0)),
            "量倍數": round(vol_ratio, 2),
            "量值倍數": round(val_ratio, 2),
            "大戶持股(%)": big_now if big_now is not None else "-",
            "大戶週增減(%)": big_diff if has_real else "-",
            "散戶持股(%)": sheep_now if sheep_now is not None else "-",
            "黃金多頭訊號": "、".join(hit_strats) if hit_strats else "價量齊揚觀察",
            "訊號數": len(hit_strats),
            "更新日期": str(last_b["date"]),
            "大戶籌碼查詢": _pyramid_link(c_str),
        })

    if not summary_rows:
        return pd.DataFrame()
    out_df = pd.DataFrame(summary_rows)
    out_df = out_df.sort_values(
        by=["量值倍數", "量倍數", "漲跌幅(%)"], ascending=[False, False, False]
    ).reset_index(drop=True)
    return out_df

def sync_and_filter_excel_data():
    if not os.path.exists(EXCEL_FILENAME):
        return (
            pd.DataFrame(),
            f"⚠️ 找不到本地檔案 `{EXCEL_FILENAME}`，請確認檔案是否位於程式同目錄下。",
        )
    try:
        raw_df = pd.read_excel(EXCEL_FILENAME, dtype=str)
        raw_df.columns = [_norm_col(c) for c in raw_df.columns]
        code_col = next(
            (c for c in raw_df.columns if "代號" in c or "代碼" in c),
            raw_df.columns[0],
        )
        raw_df[code_col] = raw_df[code_col].apply(_clean_code)
        raw_df = raw_df[
            raw_df[code_col].str.len().between(4, 6) & (raw_df[code_col] != "99991")
        ].copy()

        cache_dict = load_local_cache_cached()
        synced_rows = []
        for _, r in raw_df.iterrows():
            c_str = r[code_col]
            row_dict = r.to_dict()
            row_dict["大戶籌碼查詢"] = _pyramid_link(c_str)
            big_arr, sheep_arr, _, has_real = get_holder_series_for_stock(
                c_str, 5, cache_dict
            )
            if has_real:
                row_dict["快取最新大戶(%)"] = round(float(big_arr[-1]), 2)
                row_dict["快取最新散戶(%)"] = round(float(sheep_arr[-1]), 2)
            synced_rows.append(row_dict)

        out_df = pd.DataFrame(synced_rows)
        out_df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
        return (
            out_df,
            f"✅ 已成功同步 `{EXCEL_FILENAME}` 並產生 `{OUTPUT_CSV}`（共 {len(out_df)} 檔）。",
        )
    except Exception as e:
        return pd.DataFrame(), f"❌ 同步失敗：{e}"

# ---------------------------------------------------------
# 8. K線主圖與副圖繪製引擎（含「波段」與「QT每筆均量」）
# ---------------------------------------------------------
def draw_technical_chart(
    df,
    stock_code,
    stock_name,
    period_label,
    ma_mode,
    sub1_mode,
    sub2_mode,
    sub3_mode,
    has_real_tdcc,
    river_data=None,
):
    n = len(df)
    x = np.arange(n)
    dates = df["date"].values
    opens = df["open"].values
    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values
    vols = df["vol"].values

    is_index = stock_code == "99991"

    plt.style.use("dark_background")
    fig, axes = plt.subplots(
        4,
        1,
        figsize=(16, 7.6),
        gridspec_kw={"height_ratios": [3.55, 1.08, 1.08, 1.08], "hspace": 0.03},
        sharex=True,
    )
    fig.patch.set_facecolor(BG_COLOR)
    fig.subplots_adjust(left=0.008, right=0.955, top=0.955, bottom=0.05)

    for ax in axes:
        ax.set_facecolor(PANEL_BG)
        ax.grid(True, color=GRID_COLOR, linestyle=":", linewidth=0.5, alpha=0.75)
        ax.yaxis.tick_right()
        ax.yaxis.set_label_position("right")
        ax.tick_params(axis="y", colors="#FFFFFF", labelsize=8.0, pad=2)
        ax.tick_params(axis="x", colors="#FFFFFF", labelsize=7.5, pad=1)
        for spine in ax.spines.values():
            spine.set_color("#444444")
            spine.set_linewidth(0.8)

    ax_k = axes[0]
    for i in range(n):
        c_open, c_close, c_high, c_low = opens[i], closes[i], highs[i], lows[i]
        is_up = c_close >= c_open
        color = BAR_UP_COLOR if is_up else BAR_DOWN_COLOR
        ax_k.plot([x[i], x[i]], [c_low, c_high], color=color, linewidth=1.0, zorder=2)
        body_bottom = min(c_open, c_close)
        body_height = abs(c_close - c_open)
        if body_height < (highs.max() - lows.min()) * 0.0015:
            body_height = max((highs.max() - lows.min()) * 0.0015, 0.02)
        rect = plt.Rectangle(
            (x[i] - 0.34, body_bottom),
            0.68,
            body_height,
            facecolor=color if is_up else BAR_DOWN_COLOR,
            edgecolor=color,
            linewidth=0.6,
            zorder=3,
        )
        ax_k.add_patch(rect)

    river_mode = (
        ma_mode in ("本益比河流圖", "本淨比河流圖")
        and (not is_index)
        and (river_data is not None)
    )
    river_plotted = False

    if river_mode:
        if ma_mode == "本益比河流圖":
            mults = [8.0, 12.0, 16.0, 20.0, 24.0, 28.0]
            base_arr = river_data.get("eps_ttm")
            unit_suffix = "倍"
        else:
            mults = [0.8, 1.2, 1.6, 2.0, 2.5, 3.0]
            base_arr = river_data.get("bps")
            unit_suffix = "倍"

        if base_arr is not None and np.any(np.isfinite(base_arr) & (base_arr > 0)):
            bands = _calc_river_bands(base_arr, mults)
            band_fill_colors = [
                "#0EA5E9",
                "#10B981",
                "#84CC16",
                "#EAB308",
                "#F97316",
            ]
            band_line_colors = [
                "#38BDF8",
                "#34D399",
                "#A3E635",
                "#FACC15",
                "#FB923C",
                "#F87171",
            ]
            for b_i in range(len(bands) - 1):
                ax_k.fill_between(
                    x,
                    bands[b_i],
                    bands[b_i + 1],
                    color=band_fill_colors[b_i],
                    alpha=0.14,
                    zorder=1,
                )
            for b_i, b_line in enumerate(bands):
                lbl_txt = f"{mults[b_i]:g}{unit_suffix}"
                ax_k.plot(
                    x,
                    b_line,
                    color=band_line_colors[b_i],
                    linewidth=0.95,
                    linestyle="-",
                    alpha=0.92,
                    zorder=4,
                    label=lbl_txt,
                )
                valid_idx = np.where(np.isfinite(b_line))[0]
                if len(valid_idx) > 0:
                    last_vi = valid_idx[-1]
                    t_r = ax_k.text(
                        x[last_vi] + 0.35,
                        b_line[last_vi],
                        lbl_txt,
                        color=band_line_colors[b_i],
                        fontsize=7.2,
                        fontweight="bold",
                        va="center",
                        ha="left",
                        zorder=6,
                    )
                    t_r.set_path_effects(get_bright_effect(linewidth=1.8))
            river_plotted = True

    if not river_plotted:
        if ma_mode == "波段":
            ma_items = [
                ("MA5", "5MA", MA_COLOR_MAP["5"]),
                ("MA10", "10MA", MA_COLOR_MAP["10"]),
                ("MA20", "20MA", MA_COLOR_MAP["20"]),
            ]
        elif ma_mode == "布林":
            ma_items = [
                ("BB_UPPER", "布林上軌", "#FF66FF"),
                ("BB_MID", "20MA中軌", "#00FFFF"),
                ("BB_LOWER", "布林下軌", "#FFFF00"),
            ]
        elif ma_mode == "分割":
            ma_items = [
                ("MA5", "5MA", MA_COLOR_MAP["5"]),
                ("MA20", "20MA", MA_COLOR_MAP["20"]),
                ("MA60", "60MA", MA_COLOR_MAP["60"]),
            ]
        else:
            ma_items = [
                ("MA5", "5MA", MA_COLOR_MAP["5"]),
                ("MA10", "10MA", MA_COLOR_MAP["10"]),
                ("MA20", "20MA", MA_COLOR_MAP["20"]),
                ("MA60", "60MA", MA_COLOR_MAP["60"]),
                ("MA120", "120MA", MA_COLOR_MAP["120"]),
            ]

        for col_name, lbl, col_hex in ma_items:
            if col_name in df.columns:
                ax_k.plot(
                    x,
                    df[col_name].values,
                    color=col_hex,
                    linewidth=MA_LINE_WIDTH + 0.45,
                    label=lbl,
                    zorder=4,
                )

    if ma_mode == "波段":
        swing_labels = calc_swing_signals(df).values
        price_span = max(float(highs.max() - lows.min()), 0.5)
        offset_step = price_span * 0.042
        for i in range(n):
            sig_txt = swing_labels[i]
            if not sig_txt:
                continue
            is_sell = "賣" in sig_txt and len(sig_txt) == 1
            if is_sell:
                y_pos = highs[i] + offset_step
                txt_color = "#00FF66"
                va_align = "bottom"
            else:
                y_pos = lows[i] - offset_step
                txt_color = "#FFFF00" if "全倉" in sig_txt or "波段" in sig_txt else "#00FFFF"
                va_align = "top"
            t_sig = ax_k.text(
                x[i],
                y_pos,
                sig_txt,
                color=txt_color,
                fontsize=7.6,
                fontweight="bold",
                ha="center",
                va=va_align,
                zorder=8,
            )
            t_sig.set_path_effects(get_bright_effect(linewidth=2.0))

    max_idx = int(np.argmax(highs))
    min_idx = int(np.argmin(lows))
    t_hi = ax_k.text(
        x[max_idx],
        highs[max_idx],
        f"▲{highs[max_idx]:.2f}",
        color="#FF5555",
        fontsize=8,
        fontweight="bold",
        ha="center",
        va="bottom",
        zorder=7,
    )
    t_hi.set_path_effects(get_bright_effect())
    t_lo = ax_k.text(
        x[min_idx],
        lows[min_idx],
        f"▼{lows[min_idx]:.2f}",
        color="#00FF66",
        fontsize=8,
        fontweight="bold",
        ha="center",
        va="top",
        zorder=7,
    )
    t_lo.set_path_effects(get_bright_effect())

    last_close = closes[-1]
    prev_close = closes[-2] if n >= 2 else closes[-1]
    diff_val = last_close - prev_close
    diff_pct = (diff_val / prev_close * 100) if prev_close != 0 else 0.0
    sign_str = "+" if diff_val >= 0 else ""

    if river_plotted:
        base_latest = (
            river_data.get("eps_ttm")[-1]
            if ma_mode == "本益比河流圖"
            else river_data.get("bps")[-1]
        )
        ratio_now = (
            last_close / base_latest
            if (base_latest is not None and np.isfinite(base_latest) and base_latest > 0)
            else np.nan
        )
        ratio_lbl = "PE" if ma_mode == "本益比河流圖" else "PB"
        ratio_str = f" | {ratio_lbl}:{ratio_now:.2f}倍" if np.isfinite(ratio_now) else ""
        title_str = (
            f"[{stock_code}] {stock_name} ({period_label} | {ma_mode})  "
            f"收:{last_close:.2f} ({sign_str}{diff_val:.2f} / {sign_str}{diff_pct:.2f}%)"
            f"{ratio_str}  量:{int(vols[-1]):,}張"
        )
    else:
        title_str = (
            f"[{stock_code}] {stock_name} ({period_label} | {ma_mode})  "
            f"開:{opens[-1]:.2f} 高:{highs[-1]:.2f} 低:{lows[-1]:.2f} 收:{last_close:.2f} "
            f"({sign_str}{diff_val:.2f} / {sign_str}{diff_pct:.2f}%)  量:{int(vols[-1]):,}張"
        )
    ax_k.set_title(
        title_str,
        color="#FFFF00" if diff_val >= 0 else "#00FF66",
        fontsize=10.2,
        fontweight="bold",
        loc="left",
        pad=4,
    )
    ax_k.legend(
        loc="upper left",
        ncol=6,
        frameon=False,
        fontsize=7.8,
        handlelength=1.2,
        columnspacing=0.8,
    )

    def _plot_sub_panel(ax_sub, mode_name):
        mode_clean = str(mode_name).strip()
        if mode_clean in ("成交量", "量"):
            bar_cols = [
                BAR_UP_COLOR if closes[i] >= opens[i] else BAR_DOWN_COLOR
                for i in range(n)
            ]
            ax_sub.bar(x, vols, color=bar_cols, width=0.65, alpha=0.9)
            ax_sub.plot(
                x, df["VOL_MA5"].values, color="#FFFF00", linewidth=0.8, label="5均量"
            )
            ax_sub.plot(
                x, df["VOL_MA20"].values, color="#00FFFF", linewidth=0.8, label="20均量"
            )
            ax_sub.legend(loc="upper left", ncol=3, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("量(張)", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "QT":
            qt_vals = df["QT"].values
            qt_ma5 = df["QT_MA5"].values
            bull_sp = df["QT_BULL_SPIKE"].values
            bear_sp = df["QT_BEAR_SPIKE"].values

            qt_colors = []
            for i in range(n):
                if bull_sp[i]:
                    qt_colors.append("#FF2222")
                elif bear_sp[i]:
                    qt_colors.append("#00FF66")
                elif closes[i] >= opens[i]:
                    qt_colors.append("#994444")
                else:
                    qt_colors.append("#2E7D5B")

            ax_sub.bar(x, qt_vals, color=qt_colors, width=0.65, alpha=0.92, zorder=2)
            ax_sub.plot(
                x,
                qt_ma5,
                color="#FFFF00",
                linewidth=0.95,
                label=f"QT{QT_SMOOTH_WINDOW}均線",
                zorder=4,
            )

            spike_indices = [i for i in range(n) if bull_sp[i] or bear_sp[i]]
            for i in spike_indices[-6:]:
                marker_sym = "▲" if bull_sp[i] else "▼"
                marker_col = "#FFFF00" if bull_sp[i] else "#00FFFF"
                t_qt = ax_sub.text(
                    x[i],
                    qt_vals[i],
                    f"{marker_sym}{qt_vals[i]:.1f}",
                    color=marker_col,
                    fontsize=6.8,
                    fontweight="bold",
                    ha="center",
                    va="bottom",
                    zorder=6,
                )
                t_qt.set_path_effects(get_bright_effect(linewidth=1.6))

            last_qt = qt_vals[-1] if n > 0 else 0.0
            last_ratio = df["QT_RATIO"].values[-1] if n > 0 else 1.0
            ax_sub.legend(
                loc="upper left",
                ncol=2,
                frameon=False,
                fontsize=7.2,
                title=f"QT每筆均量:{last_qt:.1f}張 ({last_ratio:.2f}x)",
                title_fontsize=7.2,
            )
            ax_sub.get_legend().get_title().set_color("#00FFFF")
            ax_sub.set_ylabel("QT(張/筆)", color="#00FFFF", fontsize=7.5)

        elif mode_clean == "MACD":
            osc_vals = df["OSC"].values
            osc_cols = [
                BAR_UP_COLOR if v >= 0 else BAR_DOWN_COLOR for v in osc_vals
            ]
            ax_sub.bar(x, osc_vals, color=osc_cols, width=0.6, alpha=0.85)
            ax_sub.plot(
                x, df["DIF"].values, color="#FFFF00", linewidth=0.9, label="DIF"
            )
            ax_sub.plot(
                x, df["MACD"].values, color="#00FFFF", linewidth=0.9, label="MACD"
            )
            ax_sub.axhline(0, color="#666666", linewidth=0.6)
            ax_sub.legend(loc="upper left", ncol=3, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("MACD", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "KD":
            ax_sub.plot(x, df["K"].values, color="#FFFF00", linewidth=0.95, label="K9")
            ax_sub.plot(x, df["D"].values, color="#FF00FF", linewidth=0.95, label="D9")
            ax_sub.axhline(80, color="#FF5555", linestyle="--", linewidth=0.6)
            ax_sub.axhline(20, color="#00FF66", linestyle="--", linewidth=0.6)
            ax_sub.set_ylim(0, 100)
            ax_sub.legend(loc="upper left", ncol=2, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("KD", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "RSI":
            ax_sub.plot(
                x, df["RSI6"].values, color="#00FFFF", linewidth=0.9, label="RSI6"
            )
            ax_sub.plot(
                x, df["RSI12"].values, color="#FFFF00", linewidth=0.9, label="RSI12"
            )
            ax_sub.axhline(70, color="#FF5555", linestyle="--", linewidth=0.6)
            ax_sub.axhline(30, color="#00FF66", linestyle="--", linewidth=0.6)
            ax_sub.set_ylim(0, 100)
            ax_sub.legend(loc="upper left", ncol=2, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("RSI", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "大戶散戶":
            ax_sub.plot(
                x,
                df["big_holder"].values,
                color="#FF4444",
                linewidth=1.15,
                label="大戶(%)",
            )
            ax_sub.plot(
                x,
                df["sheep_holder"].values,
                color="#00FF66",
                linewidth=1.15,
                label="散戶(%)",
            )
            src_tag = "集保真實" if has_real_tdcc else "模擬"
            ax_sub.legend(
                loc="upper left",
                ncol=2,
                frameon=False,
                fontsize=7.2,
                title=f"大戶/散戶({src_tag})",
                title_fontsize=7.0,
            )
            ax_sub.get_legend().get_title().set_color("#FFFF00")
            ax_sub.set_ylabel("持股%", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "大戶":
            ax_sub.plot(
                x,
                df["big_holder"].values,
                color="#FF4444",
                linewidth=1.2,
                label="大戶持股%",
            )
            ax_sub.fill_between(
                x,
                df["big_holder"].values,
                df["big_holder"].min(),
                color="#FF4444",
                alpha=0.18,
            )
            ax_sub.legend(loc="upper left", frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("大戶%", color="#FF6666", fontsize=7.5)

        elif mode_clean == "散戶":
            ax_sub.plot(
                x,
                df["sheep_holder"].values,
                color="#00FF66",
                linewidth=1.2,
                label="散戶持股%",
            )
            ax_sub.fill_between(
                x,
                df["sheep_holder"].values,
                df["sheep_holder"].min(),
                color="#00FF66",
                alpha=0.18,
            )
            ax_sub.legend(loc="upper left", frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("散戶%", color="#00FF66", fontsize=7.5)

        elif mode_clean == "乖離率":
            ax_sub.plot(
                x, df["BIAS10"].values, color="#FFFF00", linewidth=0.9, label="10乖離"
            )
            ax_sub.plot(
                x, df["BIAS20"].values, color="#00FFFF", linewidth=0.9, label="20乖離"
            )
            ax_sub.axhline(0, color="#666666", linewidth=0.6)
            ax_sub.legend(loc="upper left", ncol=2, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("BIAS%", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "DMI":
            ax_sub.plot(
                x, df["PDI"].values, color="#FF4444", linewidth=0.85, label="+DI"
            )
            ax_sub.plot(
                x, df["MDI"].values, color="#00FF66", linewidth=0.85, label="-DI"
            )
            ax_sub.plot(
                x, df["ADX"].values, color="#FFFF00", linewidth=0.95, label="ADX"
            )
            ax_sub.legend(loc="upper left", ncol=3, frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("DMI", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "OBV":
            ax_sub.plot(
                x, df["OBV"].values, color="#00FFFF", linewidth=1.0, label="OBV能量潮"
            )
            ax_sub.legend(loc="upper left", frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("OBV", color="#00FFFF", fontsize=7.5)

        elif mode_clean == "威廉":
            ax_sub.plot(
                x, df["WR10"].values, color="#FF00FF", linewidth=0.9, label="WR10"
            )
            ax_sub.axhline(80, color="#00FF66", linestyle="--", linewidth=0.6)
            ax_sub.axhline(20, color="#FF5555", linestyle="--", linewidth=0.6)
            ax_sub.set_ylim(0, 100)
            ax_sub.legend(loc="upper left", frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("WR", color="#FFFFFF", fontsize=7.5)

        elif mode_clean == "CCI":
            ax_sub.plot(
                x, df["CCI"].values, color="#00FFFF", linewidth=0.9, label="CCI"
            )
            ax_sub.axhline(100, color="#FF5555", linestyle="--", linewidth=0.6)
            ax_sub.axhline(-100, color="#00FF66", linestyle="--", linewidth=0.6)
            ax_sub.legend(loc="upper left", frameon=False, fontsize=7.2)
            ax_sub.set_ylabel("CCI", color="#FFFFFF", fontsize=7.5)

    _plot_sub_panel(axes[1], sub1_mode)
    _plot_sub_panel(axes[2], sub2_mode)
    _plot_sub_panel(axes[3], sub3_mode)

    step = max(1, n // 10)
    tick_positions = list(range(0, n, step))
    if (n - 1) not in tick_positions:
        tick_positions.append(n - 1)
    tick_labels = [
        str(dates[i])[5:] if len(str(dates[i])) >= 10 else str(dates[i])
        for i in tick_positions
    ]
    axes[3].set_xticks(tick_positions)
    axes[3].set_xticklabels(tick_labels, rotation=0, color="#FFFFFF", fontsize=7.5)
    axes[0].set_xlim(-0.8, n + 0.5)

    return fig

# ---------------------------------------------------------
# 9. Session State 初始化
# ---------------------------------------------------------
if "selected_index" not in st.session_state:
    st.session_state.selected_index = 0
if "stock_select_version" not in st.session_state:
    st.session_state.stock_select_version = 0
if "bar_step_idx" not in st.session_state:
    st.session_state.bar_step_idx = 2  # 預設 90 根
if "k_pan_offset" not in st.session_state:
    st.session_state.k_pan_offset = 0
if "app_mode_state" not in st.session_state:
    st.session_state.app_mode_state = "📈 個股籌碼圖表"
if "default_indicator_override" not in st.session_state:
    st.session_state.default_indicator_override = None
if "show_qt_guide" not in st.session_state:
    st.session_state.show_qt_guide = False
if "dw_summary_cache_ver" not in st.session_state:
    st.session_state.dw_summary_cache_ver = 0

try:
    qp = st.query_params
    if "stock_idx" in qp:
        idx_from_qp = int(qp["stock_idx"])
        if 0 <= idx_from_qp < len(stock_options):
            st.session_state.selected_index = idx_from_qp
except Exception:
    pass

# ---------------------------------------------------------
# 10. 頂部精簡雙排導航列（保留完整功能與新版「波段 / QT」配置）
# ---------------------------------------------------------
row1_cols = st.columns([0.55, 0.55, 1.55, 0.50, 0.50, 0.50, 0.50, 2.35, 1.15])

with row1_cols[0]:
    if st.button("▲上檔", key="btn_prev_stock", use_container_width=True):
        st.session_state.selected_index = (
            st.session_state.selected_index - 1
        ) % len(stock_options)
        st.session_state.k_pan_offset = 0
        st.session_state.stock_select_version += 1
        st.rerun()

with row1_cols[1]:
    if st.button("▼下檔", key="btn_next_stock", use_container_width=True):
        st.session_state.selected_index = (
            st.session_state.selected_index + 1
        ) % len(stock_options)
        st.session_state.k_pan_offset = 0
        st.session_state.stock_select_version += 1
        st.rerun()

with row1_cols[2]:
    sb_key = f"stock_sb_v{st.session_state.stock_select_version}"
    selected_stock_str = st.selectbox(
        "股票",
        options=stock_options,
        index=min(st.session_state.selected_index, len(stock_options) - 1),
        key=sb_key,
        label_visibility="collapsed",
    )
    new_idx = stock_options.index(selected_stock_str)
    if new_idx != st.session_state.selected_index:
        st.session_state.selected_index = new_idx
        st.session_state.k_pan_offset = 0

parts = selected_stock_str.split(" ", 1)
current_stock_id = _clean_code(parts[0])
current_stock_name = parts[1].strip() if len(parts) > 1 else ""

with row1_cols[3]:
    if st.button("➕放大", key="btn_zoom_in", use_container_width=True):
        if st.session_state.bar_step_idx > 0:
            st.session_state.bar_step_idx -= 1
            st.rerun()

with row1_cols[4]:
    if st.button("➖縮小", key="btn_zoom_out", use_container_width=True):
        if st.session_state.bar_step_idx < len(FEIHU_BAR_STEPS) - 1:
            st.session_state.bar_step_idx += 1
            st.rerun()

with row1_cols[5]:
    if st.button("◀左移", key="btn_pan_left", use_container_width=True):
        st.session_state.k_pan_offset += 15
        st.rerun()

with row1_cols[6]:
    if st.button("右移▶", key="btn_pan_right", use_container_width=True):
        st.session_state.k_pan_offset = max(0, st.session_state.k_pan_offset - 15)
        st.rerun()

with row1_cols[7]:
    period_choice = st.pills(
        "週期",
        options=["日線", "週線", "月線", "15分", "30分", "60分"],
        default="日線",
        key="period_pills",
        label_visibility="collapsed",
    )
    if not period_choice:
        period_choice = "日線"

with row1_cols[8]:
    mode_options = [
        "📈 個股籌碼圖表",
        "📊 基本面分析",
        "🔍 每日選股器",
        "🏆 大戶金叉彙整",
        "📑 大戶持股總表",
    ]
    current_mode_idx = (
        mode_options.index(st.session_state.app_mode_state)
        if st.session_state.app_mode_state in mode_options
        else 0
    )
    app_mode = st.selectbox(
        "模式",
        options=mode_options,
        index=current_mode_idx,
        key="app_mode_select",
        label_visibility="collapsed",
    )
    st.session_state.app_mode_state = app_mode

# 第二排：指標組合按鈕列 + 主圖/副圖下拉選單 + QT實戰說明開關
row2_cols = st.columns([2.25, 1.05, 0.95, 0.95, 0.95, 0.65, 0.95])

default_combo = st.session_state.default_indicator_override or "波段"
if default_combo not in INDICATOR_BUTTONS:
    default_combo = "波段"

with row2_cols[0]:
    combo_choice = st.pills(
        "指標組合",
        options=INDICATOR_BUTTONS,
        default=default_combo,
        key="combo_pills",
        label_visibility="collapsed",
    )
    if not combo_choice:
        combo_choice = default_combo
    if st.session_state.default_indicator_override:
        st.session_state.default_indicator_override = None

# 根據指標組合自動映射預設主圖與三副圖
# 「波段」預設：主圖=波段、副圖1=成交量、副圖2=QT、副圖3=MACD
COMBO_PRESETS = {
    "波段": ("波段", "成交量", "QT", "MACD"),
    "組合": ("均線", "成交量", "KD", "MACD"),
    "組合1": ("布林", "成交量", "RSI", "乖離率"),
    "組合2": ("波段", "大戶散戶", "QT", "MACD"),
    "組合3": ("本益比河流圖", "大戶", "散戶", "DMI"),
}
preset_ma, preset_s1, preset_s2, preset_s3 = COMBO_PRESETS.get(
    combo_choice, ("波段", "成交量", "QT", "MACD")
)

ma_options = ["波段", "均線", "布林", "分割", "本益比河流圖", "本淨比河流圖"]
sub_options = [
    "成交量",
    "QT",
    "MACD",
    "KD",
    "RSI",
    "大戶散戶",
    "大戶",
    "散戶",
    "乖離率",
    "DMI",
    "OBV",
    "威廉",
    "CCI",
]

if st.session_state.get("_last_combo") != combo_choice:
    st.session_state["_last_combo"] = combo_choice
    st.session_state["sel_ma_mode"] = preset_ma
    st.session_state["sel_sub1"] = preset_s1
    st.session_state["sel_sub2"] = preset_s2
    st.session_state["sel_sub3"] = preset_s3

with row2_cols[1]:
    ma_mode = st.selectbox(
        "主圖",
        options=ma_options,
        index=ma_options.index(st.session_state.get("sel_ma_mode", preset_ma)),
        key="sel_ma_mode",
        label_visibility="collapsed",
    )

with row2_cols[2]:
    sub1_mode = st.selectbox(
        "副圖1",
        options=sub_options,
        index=sub_options.index(st.session_state.get("sel_sub1", preset_s1)),
        key="sel_sub1",
        label_visibility="collapsed",
    )

with row2_cols[3]:
    sub2_mode = st.selectbox(
        "副圖2",
        options=sub_options,
        index=sub_options.index(st.session_state.get("sel_sub2", preset_s2)),
        key="sel_sub2",
        label_visibility="collapsed",
    )

with row2_cols[4]:
    sub3_mode = st.selectbox(
        "副圖3",
        options=sub_options,
        index=sub_options.index(st.session_state.get("sel_sub3", preset_s3)),
        key="sel_sub3",
        label_visibility="collapsed",
    )

with row2_cols[5]:
    if st.button("📖QT說明", key="btn_qt_help", use_container_width=True):
        st.session_state.show_qt_guide = not st.session_state.show_qt_guide

with row2_cols[6]:
    pyramid_url = _pyramid_link(current_stock_id)
    st.markdown(
        f'<a href="{pyramid_url}" target="_blank" style="display:inline-block;width:100%;text-align:center;'
        f'background:#1a1a1a;color:#ffff00;border:1px solid #ffff00;border-radius:3px;'
        f'height:21px;line-height:19px;font-size:9.8px;font-weight:bold;text-decoration:none;">'
        f'🔗神秘金字塔</a>',
        unsafe_allow_html=True,
    )

# 若開啟 QT 指標實戰判斷指南，於圖表上方顯示精簡高對比提示框
if st.session_state.show_qt_guide:
    st.markdown(
        """
        <div class="qt-guide-box">
            <div class="qt-guide-title">📊 副圖「QT（每筆均量）」實戰判斷指南（每筆均量 = 總成交張數 ÷ 總成交筆數）</div>
            <div>• <b>核心邏輯：</b>用來區分「主力大單敲進」與「散戶小單沖刷」。當 <b>QT 柱狀突破黃色 5 日均量線 1.45 倍以上</b>，代表大戶單筆成交張數顯著放大：</div>
            <div>&nbsp;&nbsp;1. <span class="qt-bull-tag">▲ 亮紅柱 + 黃色數字標記（多方大單攻擊）：</span>K線收紅且每筆均量暴增，主力真實吃貨或點火突破，可配合主圖「波段」買點確認。</div>
            <div>&nbsp;&nbsp;2. <span class="qt-bear-tag">▼ 亮綠柱 + 青色數字標記（空方大單倒貨）：</span>K線收黑且每筆均量暴增，大戶大單積極調節出貨，宜避開或配合「賣」訊號減碼。</div>
            <div>&nbsp;&nbsp;3. <b>量增但 QT 持平／縮小：</b>成交量放大但每筆均量未同步放大，代表多為散戶或當沖客小單對敲，籌碼較凌亂。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------
# 11. 依目前選擇的功能模式渲染主畫面
# ---------------------------------------------------------
if app_mode == "📈 個股籌碼圖表":
    n_bars = FEIHU_BAR_STEPS[st.session_state.bar_step_idx]
    df_chart, has_real_tdcc = fetch_and_merge_data(
        current_stock_id,
        period_type=period_choice,
        n_bars=n_bars,
        pan_offset=st.session_state.k_pan_offset,
    )
    if df_chart.empty:
        st.warning(
            f"⚠️ 無法取得 [{current_stock_id}] {current_stock_name} 的「{period_choice}」行情資料，請切換週期或稍後再試。"
        )
    else:
        river_data = None
        if ma_mode in ("本益比河流圖", "本淨比河流圖") and current_stock_id != "99991":
            river_data = fetch_per_pbr_river_series(
                current_stock_id, tuple(df_chart["date"].astype(str).tolist())
            )
        fig = draw_technical_chart(
            df_chart,
            current_stock_id,
            current_stock_name,
            period_choice,
            ma_mode,
            sub1_mode,
            sub2_mode,
            sub3_mode,
            has_real_tdcc,
            river_data=river_data,
        )
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

elif app_mode == "📊 基本面分析":
    tab4_fund = fetch_tab4_fundamental_metrics(current_stock_id)
    fb_eps4q, fb_q_labels, fb_q_vals = _fetch_fubon_eps_4q_and_quarters(
        current_stock_id
    )
    hist_60 = fetch_raw_history(current_stock_id, "日線", 60)

    if current_stock_id == "99991":
        render_fundamental_tab_index(
            current_stock_id,
            current_stock_name,
            tab4_fund,
            fb_eps4q,
            fb_q_labels,
            fb_q_vals,
            hist_60,
        )
    else:
        render_fundamental_tab_stock(
            current_stock_id,
            current_stock_name,
            tab4_fund,
            fb_eps4q,
            fb_q_labels,
            fb_q_vals,
            hist_60,
        )

elif app_mode == "🔍 每日選股器":
    st.markdown(
        '<p class="sub-header-14">🔍 多策略智慧選股器（點擊代號可直接跳轉至波段/QT籌碼圖表）</p>',
        unsafe_allow_html=True,
    )
    selected_strats = st.multiselect(
        "請勾選要掃描的技術/波段策略：",
        options=ALL_STRATEGIES,
        default=["波段買點", "5均線匯集", "底部量大強漲", "突破前高"],
        key="screener_strats_sel",
    )
    if st.button("🚀 立即執行全清單掃描", key="btn_run_screener"):
        with st.spinner("正在掃描股票清單與計算技術訊號..."):
            df_screen = run_daily_screener_scan(selected_strats)
            st.session_state["last_screener_df"] = df_screen

    df_screen = st.session_state.get("last_screener_df", pd.DataFrame())
    if not df_screen.empty:
        st.success(f"✅ 共篩選出 {len(df_screen)} 檔符合條件標的：")
        pick_cols = st.columns([2.0, 1.0])
        with pick_cols[0]:
            jump_opts = [
                f"{r['代碼']} {r['名稱']}（{r['符合選股策略']}）"
                for _, r in df_screen.iterrows()
            ]
            chosen_jump = st.selectbox(
                "快速跳轉檢視個股：", options=jump_opts, key="screener_jump_sb"
            )
        with pick_cols[1]:
            if st.button("📈 切換至該股圖表", key="btn_screener_jump"):
                j_code = chosen_jump.split()[0]
                j_name = chosen_jump.split()[1].split("（")[0]
                _jump_to_chart_with_code(j_code, j_name)

        st.dataframe(
            df_screen,
            use_container_width=True,
            hide_index=True,
            column_config={
                "大戶籌碼查詢": st.column_config.LinkColumn(
                    "大戶籌碼查詢", display_text="開啟金字塔"
                )
            },
        )
    else:
        st.info("請點選上方「🚀 立即執行全清單掃描」按鈕以取得最新符合訊號股票。")

elif app_mode == "🏆 大戶金叉彙整":
    st.markdown(
        '<p class="sub-header-14">🏆 大戶籌碼與價量齊揚多日彙整總表</p>',
        unsafe_allow_html=True,
    )
    g_cols = st.columns([0.1, 1.4, 1.0, 1.2, 1.2, 1.2, 2.0])
    with g_cols[0]:
        st.markdown('<span class="gold-row-anchor"></span>', unsafe_allow_html=True)
    with g_cols[1]:
        st.markdown(
            '<span class="gold-status-text">⚡ 篩選條件設定：</span>',
            unsafe_allow_html=True,
        )
    with g_cols[2]:
        dw_period = st.selectbox(
            "週期", options=["日", "週"], index=0, key="dw_choice_select", label_visibility="collapsed"
        )
    with g_cols[3]:
        dw_vol_mult = st.selectbox(
            "量倍數",
            options=[1.2, 1.5, 2.0, 2.5, 3.0],
            index=2,
            format_func=lambda v: f"量≥{v}x",
            key="dw_vol_mult",
            label_visibility="collapsed",
        )
    with g_cols[4]:
        dw_val_up = st.selectbox(
            "量值倍數",
            options=[1.2, 1.5, 2.0, 2.5, 3.0],
            index=2,
            format_func=lambda v: f"值≥{v}x",
            key="dw_val_up_sel",
            label_visibility="collapsed",
        )
    with g_cols[5]:
        if st.button("🔄 重新彙整", key="btn_refresh_dw_vol"):
            st.session_state.dw_summary_cache_ver += 1
            st.rerun()

    df_gold = build_multi_day_gold_summary(
        period_choice=dw_period,
        vol_mult_min=dw_vol_mult,
        val_up_min=dw_val_up,
        cache_version=st.session_state.dw_summary_cache_ver,
    )
    if df_gold.empty:
        st.info("目前篩選門檻下暫無符合標的，可嘗試調降「量倍數」或「量值倍數」。")
    else:
        st.dataframe(
            df_gold,
            use_container_width=True,
            hide_index=True,
            column_config={
                "大戶籌碼查詢": st.column_config.LinkColumn(
                    "大戶籌碼查詢", display_text="開啟金字塔"
                )
            },
        )

elif app_mode == "📑 大戶持股總表":
    st.markdown(
        '<p class="sub-header-14">📑 本地大戶持股分析總表與集保快取同步</p>',
        unsafe_allow_html=True,
    )
    if st.button("🔄 同步本地大戶持股最新分析總表.xlsx", key="btn_sync_excel"):
        df_synced, msg_str = sync_and_filter_excel_data()
        st.session_state["synced_excel_df"] = df_synced
        st.session_state["synced_excel_msg"] = msg_str

    if st.session_state.get("synced_excel_msg"):
        st.info(st.session_state["synced_excel_msg"])

    df_synced_show = st.session_state.get("synced_excel_df", pd.DataFrame())
    if not df_synced_show.empty:
        st.dataframe(
            df_synced_show,
            use_container_width=True,
            hide_index=True,
            column_config={
                "大戶籌碼查詢": st.column_config.LinkColumn(
                    "大戶籌碼查詢", display_text="開啟金字塔"
                )
            },
        )
