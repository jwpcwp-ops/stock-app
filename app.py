import base64
from datetime import datetime
from bs4 import BeautifulSoup
from io import BytesIO, StringIO
import json
import os
import re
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

def _histock_pe_url(code_str):
    clean_c = _clean_code(code_str)
    return f"https://histock.tw/stock/{clean_c}/本益比"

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

def _parse_histock_pe_values(html_txt, years=5):
    """
    從 HiStock 本益比頁 (https://histock.tw/stock/{id}/本益比) 擷取歷年/歷月本益比數值。
    回傳 dict: {"records": [(ym_or_y, pe_val), ...], "raw_max": float|None, "raw_min": float|None}
    """
    if not html_txt:
        return {"records": [], "raw_max": None, "raw_min": None}

    cutoff_year = datetime.today().year - int(max(1, years))
    records = []

    try:
        tables = pd.read_html(StringIO(html_txt))
        for tbl in tables:
            if tbl is None or tbl.empty or tbl.shape[1] < 2:
                continue
            flat_head = " ".join(str(x) for x in tbl.columns.tolist()) + " " + " ".join(
                " ".join(str(c) for c in r) for r in tbl.astype(str).values[:3]
            )
            if "本益比" in flat_head or re.search(r"20\d\d[/\-]\d{1,2}", flat_head):
                grid = tbl.astype(str).values.tolist()
                for r_cells in grid:
                    cleaned = [str(c).replace("\u3000", "").strip() for c in r_cells]
                    for idx_c, cell_v in enumerate(cleaned):
                        m = re.match(r"^(20\d\d)[/\-](\d{1,2})$", cell_v)
                        if m:
                            yr = int(m.group(1))
                            if yr >= cutoff_year and idx_c + 1 < len(cleaned):
                                pe_v = _parse_pos_float(cleaned[idx_c + 1])
                                if pe_v is not None and 0.1 <= pe_v <= 5000.0:
                                    records.append((cell_v, float(pe_v)))
                if len(records) >= 6:
                    break
    except Exception:
        pass

    if len(records) < 4:
        soup = BeautifulSoup(html_txt, "html.parser")
        for tr in soup.select("tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            for idx_c, cell_v in enumerate(tds):
                m = re.match(r"^(20\d\d)[/\-](\d{1,2})$", cell_v.strip())
                if m:
                    yr = int(m.group(1))
                    if yr >= cutoff_year and idx_c + 1 < len(tds):
                        pe_v = _parse_pos_float(tds[idx_c + 1])
                        if pe_v is not None and 0.1 <= pe_v <= 5000.0:
                            records.append((cell_v.strip(), float(pe_v)))

    # 文字/標籤備援擷取（例如頁面摘要或圖表統計標示之最高/最低本益比）
    if len(records) < 2:
        plain_txt = BeautifulSoup(html_txt, "html.parser").get_text(" ", strip=True)
        hi_matches = re.findall(r"(?:最高|高點|上限)本益比[^\d\-+]*([0-9]+(?:\.[0-9]+)?)", plain_txt)
        lo_matches = re.findall(r"(?:最低|低點|下限)本益比[^\d\-+]*([0-9]+(?:\.[0-9]+)?)", plain_txt)
        for idx_h, hv in enumerate(hi_matches):
            fv = _parse_pos_float(hv)
            if fv is not None and 0.1 <= fv <= 5000.0:
                records.append((f"高值標示_{idx_h+1}", float(fv)))
        for idx_l, lv in enumerate(lo_matches):
            fv = _parse_pos_float(lv)
            if fv is not None and 0.1 <= fv <= 5000.0:
                records.append((f"低值標示_{idx_l+1}", float(fv)))

    seen_keys = set()
    dedup_records = []
    for lbl, val in records:
        k = (lbl, round(val, 4))
        if k not in seen_keys:
            seen_keys.add(k)
            dedup_records.append((lbl, val))

    vals_only = [v for _, v in dedup_records if v is not None and np.isfinite(v) and v > 0]
    if not vals_only:
        return {"records": [], "raw_max": None, "raw_min": None}

    return {
        "records": dedup_records,
        "raw_max": round(float(max(vals_only)), 2),
        "raw_min": round(float(min(vals_only)), 2),
    }

@st.cache_data(ttl=1800)
def fetch_histock_fixed_pe(stock_id, years=5):
    """
    抓取 https://histock.tw/stock/{stock_id}/本益比 歷史本益比資料，
    計算過去 N 年最低本益比、原始最高本益比，並判斷高值極端數據（塗1標記）與剔除後最高本益比。
    """
    clean_id = str(stock_id).strip().replace(".0", "")
    if clean_id.isdigit():
        clean_id = clean_id.zfill(4)

    target_url = _histock_pe_url(clean_id)
    empty_out = {
        "ok": False,
        "years": int(years),
        "url": target_url,
        "count": 0,
        "min_pe": None,
        "raw_max_pe": None,
        "trimmed_max_pe": None,
        "effective_max_pe": None,
        "upper_fence": None,
        "extreme_high_count": 0,
        "extreme_flag_mark": "0",
        "extreme_items": [],
        "records": [],
    }
    if not clean_id or clean_id == "99991":
        return empty_out

    req = urllib.request.Request(
        target_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://histock.tw/",
        },
    )
    html_txt = ""
    try:
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            raw_b = resp.read()
        html_txt = raw_b.decode("utf-8", errors="ignore")
        if "本益比" not in html_txt:
            html_txt = raw_b.decode("big5", errors="ignore")
    except Exception as e:
        print(f"HiStock 本益比抓取失敗 ({clean_id}): {e}")
        return empty_out

    parsed = _parse_histock_pe_values(html_txt, years=years)
    recs = parsed.get("records") or []
    if not recs:
        return empty_out

    arr = np.array([v for _, v in recs], dtype=float)
    min_pe = float(np.min(arr))
    raw_max_pe = float(np.max(arr))

    # 高值極端數據判斷（IQR 1.5x 上界 與 中位數防線 2.2x 雙重防呆）
    q25, med_pe, q75 = np.percentile(arr, [25, 50, 75])
    iqr = float(q75 - q25)
    iqr_fence = float(q75 + 1.5 * iqr) if iqr > 0 else float(q75 * 1.5)
    med_fence = float(med_pe * 2.2) if med_pe > 0 else iqr_fence
    upper_fence = max(iqr_fence, med_fence) if len(arr) >= 6 else iqr_fence

    extreme_items = [(lbl, round(float(v), 2)) for lbl, v in recs if float(v) > upper_fence]
    extreme_cnt = len(extreme_items)
    has_extreme_high = extreme_cnt > 0

    non_extreme = [float(v) for _, v in recs if float(v) <= upper_fence]
    if non_extreme:
        trimmed_max_pe = float(max(non_extreme))
    else:
        trimmed_max_pe = float(np.percentile(arr, 90))

    effective_max_pe = trimmed_max_pe if has_extreme_high else raw_max_pe

    return {
        "ok": True,
        "years": int(years),
        "url": target_url,
        "count": int(len(arr)),
        "min_pe": round(min_pe, 2),
        "raw_max_pe": round(raw_max_pe, 2),
        "trimmed_max_pe": round(trimmed_max_pe, 2),
        "effective_max_pe": round(effective_max_pe, 2),
        "upper_fence": round(float(upper_fence), 2),
        "extreme_high_count": int(extreme_cnt),
        "extreme_flag_mark": "1" if has_extreme_high else "0",
        "extreme_items": extreme_items,
        "records": recs,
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
    base_date_str = datetime.today().strftime("%Y/%m/%d")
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
        avg_pe_60d = _parse_pos_float(str(tab4_fund.get("pe_str", "")).replace("倍", ""))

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

    # ---------------------------------------------------------
    # 左側（滾動式本益比）與 右側（固定式本益比 + HiStock 最高/最低 + 網址連結）
    # ---------------------------------------------------------
    main_left, main_right = st.columns([1.05, 1.05])

    with main_left:
        rolling_pe_html = f"""
        <style>
          .rpe-wrap {{
            background-color: #f8fafc;
            border: 1px solid #94a3b8;
            border-radius: 6px;
            padding: 8px 10px;
            font-family: 'Microsoft JhengHei', Arial, sans-serif;
            color: #0f172a;
            margin-bottom: 6px;
          }}
          .rpe-title {{
            font-size: 17.5px;
            font-weight: 900;
            color: #0e7490;
            margin-bottom: 6px;
            letter-spacing: 0.4px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
          }}
          .rpe-title span {{
            color: #ec4899;
          }}
          .rpe-badge {{
            font-size: 12px;
            font-weight: 800;
            padding: 2px 8px;
            border-radius: 4px;
            color: #ffffff;
            background-color: {tier_info["color"]};
            white-space: nowrap;
          }}
          .rpe-tbl {{
            width: 100%;
            border-collapse: collapse;
            text-align: center;
            table-layout: fixed;
            font-size: 13px;
            font-weight: 700;
          }}
          .rpe-tbl td {{
            border: 1px solid #cbd5e1;
            padding: 5px 4px;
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
            font-size: 14px;
            font-weight: 800;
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
        """
        st.markdown(rolling_pe_html, unsafe_allow_html=True)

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
            st.caption(
                f"資料來源：富邦證券單季損益表 "
                f"(https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm)"
            )
            st.dataframe(q_df, use_container_width=True, hide_index=True)

        # 保留原有 ROE 式算與 30% 成長率上限教學試算區
        with st.expander("🎓 基本面教學試算（ROE 近四季公式 & 30% 成長率上限）", expanded=False):
            default_ni_str = (
                ", ".join([str(int(round(x))) for x in zcq_data["ni_m"][-4:] if x is not None])
                if len([x for x in zcq_data.get("ni_m", [])[-4:] if x is not None]) == 4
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

        # 左側擴充分析區圖表（保留原有功能）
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

    # ---------------------------------------------------------
    # 右側：固定式本益比（抓取 HiStock 最高/最低 + 連結 HiStock 網址）
    # ---------------------------------------------------------
    with main_right:
        ctrl_c1, ctrl_c2, ctrl_c3 = st.columns([1.35, 0.95, 0.75])
        with ctrl_c1:
            n_years_sel = st.radio(
                "固定式本益比回看年數 (HiStock)",
                [3, 5, 10],
                index=1,
                key=f"fixed_pe_years_{stock_id}",
                horizontal=True,
            )
        with ctrl_c2:
            st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)
            st.link_button(
                "🔗 開啟 HiStock 本益比頁",
                _histock_pe_url(stock_id),
                use_container_width=True,
            )
        with ctrl_c3:
            st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)
            if st.button("🔄 重整", key=f"btn_refresh_histock_pe_{stock_id}", use_container_width=True):
                fetch_histock_fixed_pe.clear()
                st.rerun()

        hpe = fetch_histock_fixed_pe(stock_id, years=int(n_years_sel))
        histock_url = hpe.get("url") or _histock_pe_url(stock_id)
        extreme_mark = hpe.get("extreme_flag_mark", "0")
        has_ext_high = (extreme_mark == "1")
        ext_cnt = int(hpe.get("extreme_high_count", 0))
        raw_max_pe = hpe.get("raw_max_pe")
        min_pe_val = hpe.get("min_pe")
        eff_max_pe = hpe.get("effective_max_pe")
        upper_fence_val = hpe.get("upper_fence")

        if eps_4q_num and eps_4q_num > 0 and min_pe_val and eff_max_pe and eff_max_pe >= min_pe_val:
            span_pe = eff_max_pe - min_pe_val
            f_pe_1 = min_pe_val
            f_pe_2 = min_pe_val + span_pe * 0.25
            f_pe_3 = min_pe_val + span_pe * 0.50
            f_pe_4 = min_pe_val + span_pe * 0.75
            f_pe_5 = eff_max_pe
            f_pe_cells = [f"{v:.2f}" for v in [f_pe_1, f_pe_2, f_pe_3, f_pe_4, f_pe_5]]
            f_pr_cells = [
                f"{int(round(eps_4q_num * v))}"
                for v in [f_pe_1, f_pe_2, f_pe_3, f_pe_4, f_pe_5]
            ]
        else:
            f_pe_cells = ["--", "--", "--", "--", "--"]
            f_pr_cells = ["--", "--", "--", "--", "--"]

        ext_cell_style = (
            "background-color: #ef4444 !important; color: #ffffff !important; font-weight: 900 !important;"
            if has_ext_high
            else "background-color: #ffffff; color: #0f172a; font-weight: 800;"
        )
        ext_mark_style = (
            "background-color: #ef4444 !important; color: #ffff00 !important; font-weight: 900 !important;"
            if has_ext_high
            else "background-color: #e2e8f0; color: #334155; font-weight: 800;"
        )
        raw_max_disp = f"{raw_max_pe:.2f}" if raw_max_pe is not None else "--"
        eff_max_disp = f"{eff_max_pe:.2f}" if eff_max_pe is not None else "--"
        min_pe_disp = f"{min_pe_val:.2f}" if min_pe_val is not None else "--"
        fence_disp = f"{upper_fence_val:.2f}" if upper_fence_val is not None else "--"
        eps4q_disp_r = f"{eps_4q_num:.2f}" if eps_4q_num is not None else "--"

        fixed_pe_html = f"""
        <div class="rpe-wrap">
          <div class="rpe-title">
            <div>近4季EPS*<span>固定式</span>本益比（近{n_years_sel}年）</div>
            <div class="rpe-badge" style="background-color: {'#dc2626' if has_ext_high else '#0284c7'};">
              極端塗1：{extreme_mark}（{ext_cnt}筆超標）
            </div>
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
              <td class="rpe-hi-yellow">{eps4q_disp_r}</td>
              <td class="rpe-top-lbl">HiStock網址</td>
              <td class="rpe-top-val"><a href="{histock_url}" target="_blank" style="color:#0369a1; font-weight:900; text-decoration:underline;">本益比連結↗</a></td>
            </tr>
            <tr>
              <td class="rpe-peach">過去{n_years_sel}年最低</td>
              <td class="rpe-white">{min_pe_disp}</td>
              <td class="rpe-peach">原始最高</td>
              <td style="{ext_cell_style}">{raw_max_disp}</td>
              <td class="rpe-hi-yellow">剔除後最高 {eff_max_disp}</td>
            </tr>
            <tr>
              <td class="rpe-peach">極端高值塗1</td>
              <td style="{ext_mark_style}">{extreme_mark}</td>
              <td class="rpe-peach">超標筆數</td>
              <td class="rpe-white">{ext_cnt} 筆</td>
              <td class="rpe-peach">上界 {fence_disp}</td>
            </tr>
            <tr>
              <td class="rpe-peach">最低(特價)</td>
              <td class="rpe-peach">25%分位</td>
              <td class="rpe-peach">50%中位</td>
              <td class="rpe-peach">75%分位</td>
              <td class="rpe-peach">有效最高(瘋狂)</td>
            </tr>
            <tr>
              <td class="rpe-white">{f_pe_cells[0]}</td>
              <td class="rpe-white">{f_pe_cells[1]}</td>
              <td class="rpe-hi-yellow">{f_pe_cells[2]}</td>
              <td class="rpe-white">{f_pe_cells[3]}</td>
              <td style="{ext_cell_style}">{f_pe_cells[4]}</td>
            </tr>
            <tr>
              <td class="rpe-peach">特價估算</td>
              <td class="rpe-peach">便宜估算</td>
              <td class="rpe-peach">合理估算</td>
              <td class="rpe-peach">昂貴估算</td>
              <td class="rpe-peach">瘋狂估算</td>
            </tr>
            <tr>
              <td class="rpe-white">{f_pr_cells[0]}</td>
              <td class="rpe-white">{f_pr_cells[1]}</td>
              <td class="rpe-white">{f_pr_cells[2]}</td>
              <td class="rpe-white">{f_pr_cells[3]}</td>
              <td class="rpe-white">{f_pr_cells[4]}</td>
            </tr>
          </table>
        </div>
        """
        st.markdown(fixed_pe_html, unsafe_allow_html=True)

        st.markdown(
            f"🔗 **HiStock 歷史本益比來源**：[{histock_url}]({histock_url}) ｜ "
            f"**最低本益比**：`{min_pe_disp}` ｜ **原始最高本益比**：`{raw_max_disp}`"
        )

        with st.expander("📌 固定式本益比「塗 1」極端值判斷與剃除規則說明", expanded=has_ext_high):
            st.markdown(
                f"""
                * **數據來源**：抓取 [{histock_url}]({histock_url}) 近 **{n_years_sel}** 年歷史本益比序列（共 `{hpe.get("count", 0)}` 筆）。
                * **最低值與高值差異**：**最低本益比**通常穩健易找（目前 `{min_pe_disp}` 倍）；但**高值**常因單季 EPS 驟降、虧損轉盈或景氣循環谷底導致本益比飆升（原始最高 `{raw_max_disp}` 倍）。
                * **「塗 1」判斷邏輯**：以四分位距上界 `Q75 + 1.5 × IQR` 與中位數防線 `2.2 × 中位數` 取較寬者作為極端高值門檻（目前上界 `≈ {fence_disp}` 倍）。只要偵測到超過門檻的極端高值，即**塗 1**（標記 `1` 並醒目紅底提示，目前為 **`{extreme_mark}`**，共 `{ext_cnt}` 筆）。
                * **剃除極端數據方式**：將超過上界的極端高值剔除後，以剩餘正常樣本的最大值作為固定式高值上限（目前剔除後最高為 **`{eff_max_disp}`** 倍），避免單一極端倍數拉歪整組估值區間。
                """
            )
