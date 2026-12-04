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

def _norm_fubon_year(yr_raw):
    if yr_raw is None:
        return ""
    s = str(yr_raw).strip()
    m = re.search(r"(\d{2,4})", s)
    if not m:
        return ""
    y = int(m.group(1))
    if y < 1911:
        y += 1911
    return f"{y:04d}"

def _parse_fubon_annual_eps_from_html(html_txt):
    year_cols = []
    eps_by_year = {}
    eps_raw_list = []

    if not html_txt:
        return year_cols, eps_by_year, eps_raw_list

    soup = BeautifulSoup(html_txt, "lxml")

    div_rows = soup.select("div.table-row")
    if div_rows:
        parsed_rows = []
        for dr in div_rows:
            cells = [sp.get_text(" ", strip=True) for sp in dr.select("span.table-cell")]
            cells = [c for c in cells if c != ""]
            if len(cells) >= 2:
                parsed_rows.append(cells)

        period_row = None
        for r_c in parsed_rows:
            first_t = r_c[0].replace("\u3000", "").strip()
            if any(k in first_t for k in ["期別", "年度", "年別"]):
                period_row = r_c[1:]
                break

        target_eps_row = None
        priority_keys = [
            "每股盈餘－完全稀釋",
            "每股盈餘—完全稀釋",
            "稀釋每股盈餘",
            "基本每股盈餘",
            "每股盈餘",
        ]
        for pkey in priority_keys:
            for r_c in parsed_rows:
                first_t = r_c[0].replace("\u3000", "").strip()
                if pkey in first_t:
                    target_eps_row = r_c[1:]
                    break
            if target_eps_row is not None:
                break

        if target_eps_row is not None:
            eps_raw_list = list(target_eps_row)
            if period_row:
                for p_lbl, e_val in zip(period_row, target_eps_row):
                    ny = _norm_fubon_year(p_lbl)
                    if ny:
                        if ny not in year_cols:
                            year_cols.append(ny)
                        fv = _parse_zcq_number(e_val)
                        if fv is not None:
                            eps_by_year[ny] = float(fv)

    if not eps_by_year:
        try:
            tables = pd.read_html(StringIO(html_txt))
            for tbl in tables:
                if tbl is None or tbl.empty or tbl.shape[1] < 2:
                    continue
                rows_list = tbl.astype(str).values.tolist()
                hdr_years = []
                for r_item in rows_list[:6]:
                    c0 = str(r_item[0]).replace("\u3000", "").strip()
                    if any(k in c0 for k in ["期別", "年度", "年別"]) or sum(
                        1 for cell_v in r_item[1:] if _norm_fubon_year(cell_v)
                    ) >= 2:
                        cand_yrs = [_norm_fubon_year(cell_v) for cell_v in r_item[1:]]
                        if any(cand_yrs):
                            hdr_years = cand_yrs
                            break

                for r_item in rows_list:
                    c0 = str(r_item[0]).replace("\u3000", "").strip()
                    if any(k in c0 for k in ["每股盈餘", "EPS"]):
                        vals_c = r_item[1:]
                        if not eps_raw_list:
                            eps_raw_list = [str(v).strip() for v in vals_c]
                        for idx_c, v_str in enumerate(vals_c):
                            ny = hdr_years[idx_c] if idx_c < len(hdr_years) else ""
                            if ny:
                                if ny not in year_cols:
                                    year_cols.append(ny)
                                fv = _parse_zcq_number(v_str)
                                if fv is not None:
                                    eps_by_year[ny] = float(fv)
                        if eps_by_year:
                            break
                if eps_by_year:
                    break
        except Exception:
            pass

    year_cols_sorted = sorted(set(year_cols), reverse=True)
    return year_cols_sorted, eps_by_year, eps_raw_list

def _fetch_fubon_fig1_bundle(code):
    empty_bundle = {
        "periods_8": [],
        "equity_8": [0.0] * 8,
        "ni_8": [0.0] * 8,
        "div_map": {},
        "div_years": [],
        "eps_y_list": [],
        "eps_by_year": {},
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
    eps_y_list = []
    eps_by_year = {}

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

        matched_table = None
        for tbl_el in soup_d.find_all("table"):
            t_txt = tbl_el.get_text(" ", strip=True)
            if "股利所屬年度" in t_txt and ("合計" in t_txt or "現金股利" in t_txt):
                matched_table = tbl_el
                break

        if matched_table is not None:
            tr_list = matched_table.find_all("tr")
            yr_col_idx = 0
            tot_col_idx = None
            for tr_el in tr_list[:4]:
                hdr_cells = [c.get_text(" ", strip=True) for c in tr_el.find_all(["th", "td"])]
                for idx_h, h_txt in enumerate(hdr_cells):
                    h_clean = h_txt.replace(" ", "")
                    if "股利所屬年度" in h_clean:
                        yr_col_idx = idx_h
                    if h_clean == "合計" or ("合計" in h_clean and tot_col_idx is None):
                        tot_col_idx = idx_h

            for tr_el in tr_list:
                cells_el = tr_el.find_all(["th", "td"])
                if len(cells_el) <= yr_col_idx:
                    continue
                ny = _norm_fubon_year(cells_el[yr_col_idx].get_text(strip=True))
                if not ny:
                    continue
                if tot_col_idx is not None and len(cells_el) > tot_col_idx:
                    d_val = _clean_num_fubon(cells_el[tot_col_idx].get_text(strip=True))
                else:
                    num_cands = [
                        _clean_num_fubon(c.get_text(strip=True))
                        for c in cells_el[yr_col_idx + 1 :]
                        if "%" not in c.get_text()
                    ]
                    d_val = num_cands[-1] if num_cands else 0.0
                div_map[ny] = d_val
                if ny not in div_years:
                    div_years.append(ny)

        if not div_map:
            for td in soup_d.find_all("td", class_="t3n0"):
                yr_txt = td.get_text(strip=True)
                ny = _norm_fubon_year(yr_txt)
                if ny:
                    vt = td.find_next_sibling("td", class_="t3n1")
                    if vt:
                        div_map[ny] = _clean_num_fubon(vt.get_text())
                        if ny not in div_years:
                            div_years.append(ny)
    except Exception:
        pass

    yr_cols_eps = []
    for yr_url in [
        f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcqa/zcqa_{cid}.djhtm",
        f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={cid}",
    ]:
        try:
            r_yr = sess.get(yr_url, verify=False, timeout=10)
            r_yr.encoding = "big5"
            y_cols_tmp, eps_map_tmp, eps_raw_tmp = _parse_fubon_annual_eps_from_html(r_yr.text)
            if eps_map_tmp:
                eps_by_year = eps_map_tmp
                yr_cols_eps = y_cols_tmp
                if eps_raw_tmp:
                    eps_y_list = eps_raw_tmp
                break
            elif eps_raw_tmp and not eps_y_list:
                eps_y_list = eps_raw_tmp
        except Exception:
            continue

    all_detected_years = sorted(
        set(div_years) | set(div_map.keys()) | set(yr_cols_eps) | set(eps_by_year.keys()),
        reverse=True,
    )
    if all_detected_years:
        latest_y = int(all_detected_years[0])
        if len(all_detected_years) >= 5 and (int(all_detected_years[0]) - int(all_detected_years[4]) == 4):
            yr_cols_5 = all_detected_years[:5]
        else:
            yr_cols_5 = [f"{latest_y - k:04d}" for k in range(5)]
    else:
        curr_y = datetime.today().year
        yr_cols_5 = [f"{curr_y - k:04d}" for k in range(5)]

    return {
        "periods_8": periods_8,
        "equity_8": equity_8,
        "ni_8": ni_8,
        "div_map": div_map,
        "div_years": div_years,
        "yr_cols_5": yr_cols_5,
        "eps_y_list": eps_y_list,
        "eps_by_year": eps_by_year,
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
        _dmap = _fb_fig1.get("div_map") or {}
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

        _eps_by_yr = _fb_fig1.get("eps_by_year") or {}
        _raw_yr_cols = _fb_fig1.get("yr_cols_5") or []
        if len(_raw_yr_cols) == 5:
            yr_cols = list(_raw_yr_cols)
        else:
            _cand_yrs = sorted(
                set((_dmap or {}).keys()) | set((_eps_by_yr or {}).keys()),
                reverse=True,
            )
            if _cand_yrs:
                _top_y = int(_cand_yrs[0])
                yr_cols = [f"{_top_y - k:04d}" for k in range(5)]
            else:
                _now_y = datetime.today().year
                yr_cols = [f"{_now_y - k:04d}" for k in range(5)]

        div_nums_5y = []
        div_vals_5y = []
        eps_nums_5y = []
        eps_vals_5y = []
        for y_idx, y_lbl in enumerate(yr_cols):
            d_num = _clean_num_fubon(_dmap.get(y_lbl, 0.0))
            div_nums_5y.append(d_num)
            div_vals_5y.append(f"{d_num:.2f}")

            if y_lbl in _eps_by_yr and _eps_by_yr[y_lbl] is not None:
                e_num = float(_eps_by_yr[y_lbl])
                eps_nums_5y.append(e_num)
                eps_vals_5y.append(f"{e_num:.2f}")
            elif y_idx < len(_epsy):
                e_tmp = _parse_zcq_number(_epsy[y_idx])
                if e_tmp is not None:
                    eps_nums_5y.append(float(e_tmp))
                    eps_vals_5y.append(f"{float(e_tmp):.2f}")
                else:
                    eps_nums_5y.append(None)
                    eps_vals_5y.append("--")
            else:
                eps_nums_5y.append(None)
                eps_vals_5y.append("--")

        payout_nums = []
        payout_cells = []
        for y_idx in range(5):
            d_num = div_nums_5y[y_idx]
            e_num = eps_nums_5y[y_idx]
            if e_num is not None and e_num > 0:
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

        _valid_eps_seq = [v for v in eps_nums_5y if v is not None]
        e0 = _valid_eps_seq[0] if len(_valid_eps_seq) >= 1 else 0.0
        e1 = _valid_eps_seq[1] if len(_valid_eps_seq) >= 2 else 0.0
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
          {"".join(f'<td class="f2-yr-hdr" style="width:16.6%;">{y_h}合計<br>股利</td>' for y_h in yr_cols)}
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
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(rows_cells)
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals
        except Exception:
            pass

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
    "k_bars_count": 150,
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
# 8. 頂部導航列（含股票選單、PgUp / PgDn、20秒自動翻閱停住按鈕）
# ---------------------------------------------------------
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
    if st.button("PgUp", key="top_pgup_btn", use_container_width=True, help="上一檔 (PageUp / ↑)"):
        st.session_state.auto_flip_active = False
        step_stock_index(-1, len(stock_options))

with top_cols[2]:
    if st.button("PgDn", key="top_pgdn_btn", use_container_width=True, help="下一檔 (PageDown / ↓)"):
        step_stock_index(+1, len(stock_options))

with top_cols[3]:
    AUTO_FLIP_SECONDS = 20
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
    actual_chart_period = st.selectbox(
        "週期",
        ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
        index=0,
        label_visibility="collapsed",
        key="select_period_dropdown_top",
    )

nav_items = [
    ("📈 個股籌碼圖表", "top_go_chart", 5),
    ("⚡ 9大策略選股", "top_go_strat", 6),
    ("📋 大戶總表", "top_go_table", 7),
    ("📊 基本面與圖表", "top_go_fund", 8),
]
for nav_label, nav_key, col_idx in nav_items:
    with top_cols[col_idx]:
        if st.button(nav_label, use_container_width=True, key=nav_key):
            st.session_state.auto_flip_active = False
            st.session_state.app_mode_state = nav_label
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
        default_ind_val = (
            st.session_state.default_indicator_override
            if st.session_state.default_indicator_override in INDICATOR_BUTTONS
            else "組合"
        )
        if st.session_state.default_indicator_override:
            st.session_state["pills_ind"] = default_ind_val
            st.session_state.default_indicator_override = None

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
            if st.button("←平", key="btn_pan_left", use_container_width=True, help="向左平移查看較早K線"):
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
                    b_raw[-1] if len(b_raw) > 0 else 50.0,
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
                    s_raw[-1] if len(s_raw) > 0 else 25.0,
                ),
            ])
        )
        ax_chip.plot(x, b_plot, linewidth=0.95, color="#FF3333", label="大戶%", zorder=4)
        ax_chip.plot(x, s_plot, linewidth=0.95, color="#00E64D", label="羊群%", zorder=4)

    def _plot_qt_bar_axis(ax_qt_b):
        ax_qt_b.set_facecolor(PANEL_BG)
        qt_vals = df["qt"].ffill().bfill().values
        qt_ma_vals = df["qt_ma"].ffill().bfill().values
        prev_qt = np.concatenate([[qt_vals[0]], qt_vals[:-1]]) if len(qt_vals) > 0 else qt_vals
        qt_bar_cols = [
            "#FF3333" if q_v >= p_v else "#00E64D"
            for q_v, p_v in zip(qt_vals, prev_qt)
        ]
        ax_qt_b.bar(
            x,
            qt_vals,
            width=0.72,
            color=qt_bar_cols,
            edgecolor="none",
            linewidth=0,
            alpha=0.92,
            zorder=2,
        )
        ax_qt_b.plot(
            x,
            qt_ma_vals,
            linewidth=0.80,
            color="#00FFFF",
            linestyle="-",
            label="QT_MA5",
            zorder=4,
        )

    def _plot_vol_axis(ax_v):
        ax_v.set_facecolor(PANEL_BG)
        ax_v.bar(x, df["vol"], width=0.75, color=body_colors, edgecolor="none", linewidth=0, alpha=1.0, zorder=2)
        ax_v.plot(x, df["vol_ma5"], linewidth=0.6, color="#FFFF00", zorder=3)
        ax_v.plot(x, df["vol_ma20"], linewidth=0.6, color="#FF9900", zorder=3)

    if is_combo_mode:
        _plot_kdj_axis(ax_sub1)
        _plot_macd_axis(ax_sub2)
        _plot_vol_axis(ax_sub3)
    elif is_combo1_mode:
        _plot_kdj_axis(ax_sub1)
        _plot_rsi_axis(ax_sub2)
        _plot_wr_axis(ax_sub3)
    elif is_combo2_mode:
        _plot_qt_axis(ax_sub1)
        _plot_chip_axis(ax_sub2)
        _plot_qt_bar_axis(ax_sub3)
    elif is_combo3_mode:
        _plot_macd_axis(ax_sub1)
        _plot_bias_axis(ax_sub2)
        _plot_vol_axis(ax_sub3)
    elif is_wave_mode:
        ax_sub1.set_facecolor(PANEL_BG)
        ax_sub1.bar(x, df["band_macd_osc"], width=0.75, color=band_macd_bar_colors, edgecolor="none", linewidth=0, alpha=1.0, zorder=2)
        ax_sub1.plot(x, df["band_macd_dif"], linewidth=0.6, color="#FFFF00", zorder=3)
        ax_sub1.plot(x, df["band_macd_dem"], linewidth=0.6, color="#FF3333", zorder=3)
        ax_sub1.axhline(0, color="#777777", linestyle=":", linewidth=1.0)

        ax_sub2.set_facecolor(PANEL_BG)
        ax_sub2.plot(x, df["band_bias_val_rev"], linewidth=0.6, color="#FFFF00", zorder=3)
        ax_sub2.axhline(0, color="#777777", linestyle=":", linewidth=1.0)

        ax_sub3.set_facecolor(PANEL_BG)
        ax_sub3.plot(x, df["mtm_val"], linewidth=0.6, color="#FFFF00", zorder=3)
        ax_sub3.plot(x, df["mtm_ma1"], linewidth=0.6, color="#00FF66", zorder=3)
        ax_sub3.axhline(0, color="#777777", linestyle=":", linewidth=1.0)
    else:
        _plot_kdj_axis(ax_sub1)
        _plot_vol_axis(ax_sub2)

    for i_ax, ax_obj in enumerate(axes):
        _style_axis(ax_obj, show_x=(i_ax == len(axes) - 1))

    last_ax = axes[-1]
    step_x = max(1, len(x) // 10)
    tick_idx = list(range(0, len(x), step_x))
    if len(x) > 0 and (len(x) - 1) not in tick_idx:
        tick_idx.append(len(x) - 1)

    def _fmt_x_tick(raw_dt):
        s_dt = str(raw_dt).strip()
        if actual_chart_period in MINUTE_PERIOD_LABELS:
            return s_dt[5:] if len(s_dt) >= 11 else s_dt
        return s_dt[2:] if len(s_dt) >= 8 else s_dt

    last_ax.set_xticks(tick_idx)
    last_ax.set_xticklabels(
        [_fmt_x_tick(df["date"].iloc[i]) for i in tick_idx],
        fontsize=7.5,
        color="#FFFFFF",
    )

    fig.subplots_adjust(left=0.008, right=0.955, top=0.985, bottom=0.045)

    img_buf = BytesIO()
    fig.savefig(img_buf, format="png", dpi=118, facecolor=fig.get_facecolor())
    plt.close(fig)
    img_buf.seek(0)
    img_b64 = base64.b64encode(img_buf.read()).decode("utf-8")

    bar_snapshots = [
        build_bar_analysis_snapshot(
            df,
            big_holder,
            sheep_holder,
            i,
            selected_indicator,
            actual_chart_period,
            stock_id=stock_id,
        )
        for i in range(len(df))
    ]
    fund_bundle = fetch_stock_fundamentals(stock_id)
    fund_snapshots = [
        build_bar_fundamental_snap(
            fund_bundle,
            str(df["date"].iloc[i]),
            float(df["close"].iloc[i]),
        )
        for i in range(len(df))
    ]
    snapshots_json = json.dumps(bar_snapshots, ensure_ascii=False)
    fund_snapshots_json = json.dumps(fund_snapshots, ensure_ascii=False)
    def_idx = max(0, len(df) - 1)
    def_snap = (
        bar_snapshots[def_idx]
        if bar_snapshots
        else {
            "header_text": "",
            "header_tokens": [],
            "trend_badge": "",
            "trend_badge_color": "#FFFFFF",
            "period_badge": actual_chart_period,
            "ind_tokens": [],
            "sub2_tokens": [],
            "sub3_tokens": [],
            "vol_tokens": [],
            "ma_status": "",
            "ma_cls": "t-val-white",
            "ma5": "-",
            "ma20": "-",
            "ma60": "-",
            "bar_chg_str": "-",
            "bar_chg_cls": "t-val-white",
            "bar_amp_str": "-",
            "big_str": "-",
            "sheep_str": "-",
            "kdj_sig": "-",
            "kdj_cls": "t-val-white",
            "kd_str": "-",
            "j_str": "-",
            "kd_diff": "-",
            "vol_ratio": "-",
            "vol_status": "-",
            "vol_cls": "t-val-white",
            "vol_str": "-",
            "trend_txt": "-",
            "trend_cls": "t-val-white",
            "wave_txt": "-",
            "wave_cls": "t-val-white",
            "red_days": "-",
            "green_days": "-",
            "v_date_str": "-",
            "v_open_str": "-",
            "v_high_str": "-",
            "v_low_str": "-",
            "v_close_str": "-",
            "v_change_str": "-",
            "v_amp_str": "-",
            "v_big_str": "-",
            "v_sheep_str": "-",
            "v_swing_str": "-",
            "v_ma_str": "-",
            "v_qma_str": "-",
            "v_rev_str": "-",
        }
    )

    def _render_tokens_html(tok_list, prefix_html="", suffix_html=""):
        parts = [prefix_html]
        for tk in tok_list:
            col = tk.get("color", "#FFFFFF")
            txt = str(tk.get("text", "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            is_b = bool(tk.get("bold", False))
            fw_css = "font-weight:900;" if is_b else ""
            parts.append(f'<span style="color:{col};{fw_css}">{txt}</span>')
        parts.append(suffix_html)
        return "".join(parts)

    def_hdr_html = _render_tokens_html(
        def_snap.get("header_tokens", []),
        prefix_html=f'<span id="fx-trend-badge" style="color:{def_snap["trend_badge_color"]};font-weight:bold;">{def_snap["trend_badge"]}</span> ',
    )
    def_ind_html = _render_tokens_html(def_snap.get("ind_tokens", []))
    def_sub2_html = _render_tokens_html(def_snap.get("sub2_tokens", []))
    def_sub3_html = _render_tokens_html(def_snap.get("sub3_tokens", []))
    def_vol_html = _render_tokens_html(def_snap.get("vol_tokens", []))

    bar_count_now = max(1, len(df))

    interactive_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8" />
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; }}
      html, body {{
        background-color: #000000;
        color: #ffffff;
        font-family: 'Microsoft JhengHei', 'Noto Sans TC', Arial, sans-serif;
        overflow: hidden;
        user-select: none;
        width: 100%;
        height: 100%;
      }}
      #fx-root {{
        position: relative;
        width: 100%;
        height: 100%;
        background-color: #000000;
        overflow: hidden;
      }}
      #fx-top-bar {{
        position: relative;
        z-index: 6;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 6px;
        background-color: #07090c;
        border-bottom: 1px solid #262b33;
        padding: 1px 6px;
        font-size: 10.5px;
        font-weight: bold;
        line-height: 1.25;
        min-height: 20px;
        white-space: nowrap;
        overflow: hidden;
      }}
      #fx-hdr-text {{
        color: #ffffff;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        flex: 1 1 auto;
        min-width: 0;
      }}
      #fx-top-right-group {{
        display: inline-flex;
        align-items: center;
        gap: 4px;
        flex-shrink: 0;
      }}
      #fx-mode-hint {{
        color: #00ffff;
        font-size: 9.5px;
        background-color: #111827;
        border: 1px solid #2b3a4a;
        border-radius: 3px;
        padding: 0 5px;
        white-space: nowrap;
      }}
      #fx-period-badge {{
        color: #ffff00;
        background-color: #1f242d;
        border: 1px solid #475569;
        border-radius: 3px;
        padding: 0 5px;
        font-size: 9.8px;
        white-space: nowrap;
      }}
      #fx-chart-wrap {{
        position: relative;
        width: 100%;
        height: calc(100% - 20px);
        background-color: #000000;
        overflow: hidden;
        cursor: crosshair;
      }}
      #fx-chart-img {{
        display: block;
        width: 100%;
        height: 100%;
        object-fit: fill;
        pointer-events: none;
      }}
      #fx-ind-overlay {{
        position: absolute;
        left: 6px;
        top: 23.2%;
        z-index: 7;
        pointer-events: none;
        font-size: 9.5px;
        font-weight: bold;
        line-height: 1.15;
        color: #ffffff;
        text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000, 0 0 3px #000;
        white-space: nowrap;
      }}
      #fx-sub2-overlay {{
        position: absolute;
        left: 6px;
        top: 48.2%;
        z-index: 7;
        pointer-events: none;
        font-size: 9.5px;
        font-weight: bold;
        line-height: 1.15;
        color: #ffffff;
        text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000, 0 0 3px #000;
        white-space: nowrap;
      }}
      #fx-vol-overlay {{
        position: absolute;
        left: 6px;
        top: 73.2%;
        z-index: 7;
        pointer-events: none;
        font-size: 9.5px;
        font-weight: bold;
        line-height: 1.15;
        color: #ffffff;
        text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000, 0 0 3px #000;
        white-space: nowrap;
      }}
      #fx-vline {{
        position: absolute;
        top: 0;
        bottom: 0;
        width: 1px;
        background-color: rgba(0, 255, 255, 0.85);
        box-shadow: 0 0 4px rgba(0, 255, 255, 0.6);
        pointer-events: none;
        display: none;
        z-index: 8;
      }}
      #fx-hline {{
        position: absolute;
        left: 0;
        right: 0;
        height: 1px;
        border-top: 1px dashed rgba(255, 255, 0, 0.72);
        pointer-events: none;
        display: none;
        z-index: 8;
      }}
      #fx-cross-dot {{
        position: absolute;
        width: 7px;
        height: 7px;
        margin-left: -3.5px;
        margin-top: -3.5px;
        border-radius: 50%;
        background-color: #ffff00;
        border: 1px solid #000000;
        pointer-events: none;
        display: none;
        z-index: 9;
      }}
      #fx-info-card {{
        position: absolute;
        top: 6px;
        left: 10px;
        z-index: 12;
        width: 176px;
        background-color: rgba(11, 14, 20, 0.94);
        border: 1px solid #00ffff;
        border-radius: 5px;
        padding: 5px 7px;
        font-size: 10.2px;
        line-height: 1.28;
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.85);
        pointer-events: none;
        display: none;
      }}
      .fx-card-title {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: #00ffff;
        font-weight: bold;
        font-size: 10.5px;
        border-bottom: 1px solid #263241;
        padding-bottom: 2px;
        margin-bottom: 3px;
      }}
      .fx-row {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin: 0.5px 0;
      }}
      .fx-lbl {{ color: #cbd5e1; }}
      .fx-val {{ font-weight: bold; color: #ffffff; }}
      .fx-up {{ color: #ff4444; font-weight: bold; }}
      .fx-dn {{ color: #00e64d; font-weight: bold; }}
      .fx-cy {{ color: #00ffff; font-weight: bold; }}
      .fx-yw {{ color: #ffff00; font-weight: bold; }}
      .fx-sep {{ border-top: 1px dashed #263241; margin: 2.5px 0; }}
      @media (max-width: 768px), (max-height: 520px) {{
        #fx-top-bar {{
          font-size: 7.5px;
          padding: 0px 3px;
          min-height: 14px;
          line-height: 1.15;
        }}
        #fx-mode-hint, #fx-period-badge {{
          font-size: 7px;
          padding: 0 3px;
        }}
        #fx-chart-wrap {{
          height: calc(100% - 14px);
        }}
        #fx-ind-overlay, #fx-sub2-overlay, #fx-vol-overlay {{
          font-size: 7px;
          left: 3px;
        }}
        #fx-info-card {{
          width: 128px;
          font-size: 7.8px;
          padding: 3px 5px;
          line-height: 1.18;
        }}
        .fx-card-title {{
          font-size: 8px;
        }}
      }}
    </style>
    </head>
    <body>
      <div id="fx-root">
        <div id="fx-top-bar">
          <div id="fx-hdr-text">{def_hdr_html}</div>
          <div id="fx-top-right-group">
            <span id="fx-mode-hint">←/→移K線｜點擊鎖定</span>
            <span id="fx-period-badge">{def_snap["period_badge"]}</span>
          </div>
        </div>
        <div id="fx-chart-wrap" tabindex="0">
          <img id="fx-chart-img" src="data:image/png;base64,{img_b64}" alt="K線圖" />
          <div id="fx-ind-overlay">{def_ind_html}</div>
          <div id="fx-sub2-overlay">{def_sub2_html}</div>
          <div id="fx-vol-overlay">{def_vol_html}</div>
          <div id="fx-vline"></div>
          <div id="fx-hline"></div>
          <div id="fx-cross-dot"></div>
          <div id="fx-info-card">
            <div class="fx-card-title">
              <span id="c-date">-</span>
              <span id="c-lock-tag" class="fx-cy">檢視</span>
            </div>
            <div class="fx-row"><span class="fx-lbl">開盤</span><span id="c-open" class="fx-val">-</span></div>
            <div class="fx-row"><span class="fx-lbl">最高</span><span id="c-high" class="fx-up">-</span></div>
            <div class="fx-row"><span class="fx-lbl">最低</span><span id="c-low" class="fx-dn">-</span></div>
            <div class="fx-row"><span class="fx-lbl">收盤</span><span id="c-close" class="fx-val">-</span></div>
            <div class="fx-row"><span class="fx-lbl">漲跌</span><span id="c-chg" class="fx-val">-</span></div>
            <div class="fx-row"><span class="fx-lbl">振幅</span><span id="c-amp" class="fx-yw">-</span></div>
            <div class="fx-sep"></div>
            <div class="fx-row"><span class="fx-lbl">本益比</span><span id="c-pe" class="fx-cy">-</span></div>
            <div class="fx-row"><span class="fx-lbl">單季EPS</span><span id="c-eps" class="fx-yw">-</span></div>
            <div class="fx-row"><span class="fx-lbl">近4季EPS</span><span id="c-eps4q" class="fx-val">-</span></div>
            <div class="fx-row"><span class="fx-lbl">殖利率</span><span id="c-yield" class="fx-up">-</span></div>
            <div class="fx-sep"></div>
            <div class="fx-row"><span class="fx-lbl">大戶持股</span><span id="c-big" class="fx-up">-</span></div>
            <div class="fx-row"><span class="fx-lbl">羊群持股</span><span id="c-sheep" class="fx-dn">-</span></div>
            <div class="fx-row"><span class="fx-lbl">KD(K/D)</span><span id="c-kd" class="fx-cy">-</span></div>
            <div class="fx-row"><span class="fx-lbl">J值/乖離</span><span id="c-jdiff" class="fx-yw">-</span></div>
            <div class="fx-row"><span class="fx-lbl">量能比</span><span id="c-vrat" class="fx-val">-</span></div>
            <div class="fx-row"><span class="fx-lbl">波段</span><span id="c-wave" class="fx-val">-</span></div>
          </div>
        </div>
      </div>

      <script>
      (function() {{
        const snaps = {snapshots_json};
        const fundSnaps = {fund_snapshots_json};
        const barCount = {bar_count_now};
        const initIdx = {def_idx};

        const PLOT_LEFT_RATIO = 0.008;
        const PLOT_RIGHT_RATIO = 0.955;
        const PAD_RIGHT_BARS = Math.max(4, Math.floor(barCount * 0.12));
        const X_MIN_BAR = -1.0;
        const X_MAX_BAR = barCount + PAD_RIGHT_BARS;

        const wrap = document.getElementById("fx-chart-wrap");
        const vline = document.getElementById("fx-vline");
        const hline = document.getElementById("fx-hline");
        const dot = document.getElementById("fx-cross-dot");
        const card = document.getElementById("fx-info-card");
        const hdrEl = document.getElementById("fx-hdr-text");
        const indEl = document.getElementById("fx-ind-overlay");
        const sub2El = document.getElementById("fx-sub2-overlay");
        const volEl = document.getElementById("fx-vol-overlay");
        const periodBadge = document.getElementById("fx-period-badge");

        let activeIdx = Math.max(0, Math.min(barCount - 1, initIdx));
        let isLocked = false;
        let hasInteracted = false;

        function renderTokens(tokList, prefixHtml) {{
          let html = prefixHtml || "";
          if (!Array.isArray(tokList)) return html;
          for (let i = 0; i < tokList.length; i++) {{
            const tk = tokList[i] || {{}};
            const col = tk.color || "#FFFFFF";
            const raw = String(tk.text == null ? "" : tk.text)
              .replace(/&/g, "&amp;")
              .replace(/</g, "&lt;")
              .replace(/>/g, "&gt;");
            const fw = tk.bold ? "font-weight:900;" : "";
            html += `<span style="color:${{col}};${{fw}}">${{raw}}</span>`;
          }}
          return html;
        }}

        function barToRatioX(idx) {{
          const barNorm = (idx - X_MIN_BAR) / (X_MAX_BAR - X_MIN_BAR);
          const clamped = Math.max(0, Math.min(1, barNorm));
          return PLOT_LEFT_RATIO + clamped * (PLOT_RIGHT_RATIO - PLOT_LEFT_RATIO);
        }}

        function clientXToBarIdx(clientX) {{
          const rect = wrap.getBoundingClientRect();
          const relX = (clientX - rect.left) / Math.max(1, rect.width);
          const plotW = Math.max(0.0001, PLOT_RIGHT_RATIO - PLOT_LEFT_RATIO);
          const normInPlot = Math.max(0, Math.min(1, (relX - PLOT_LEFT_RATIO) / plotW));
          const barFloat = X_MIN_BAR + normInPlot * (X_MAX_BAR - X_MIN_BAR);
          const rounded = Math.round(barFloat);
          return Math.max(0, Math.min(barCount - 1, rounded));
        }}

        function updateCardPosition(px, py, rect) {{
          const cardW = card.offsetWidth || 176;
          const cardH = card.offsetHeight || 230;
          const margin = 10;
          let leftPos = px + 14;
          if (leftPos + cardW > rect.width - margin) {{
            leftPos = px - cardW - 14;
          }}
          if (leftPos < margin) {{
            leftPos = Math.max(margin, Math.min(rect.width - cardW - margin, px + 10));
          }}
          let topPos = py - cardH * 0.35;
          if (topPos + cardH > rect.height - margin) {{
            topPos = rect.height - cardH - margin;
          }}
          if (topPos < margin) {{
            topPos = margin;
          }}
          card.style.left = `${{Math.round(leftPos)}}px`;
          card.style.top = `${{Math.round(topPos)}}px`;
        }}

        function syncSnapshot(idx, pointerX, pointerY, showCrosshair) {{
          if (!snaps || !snaps.length) return;
          const safeIdx = Math.max(0, Math.min(snaps.length - 1, idx));
          activeIdx = safeIdx;
          const s = snaps[safeIdx];
          const f = (fundSnaps && fundSnaps[safeIdx]) ? fundSnaps[safeIdx] : {{}};

          if (hdrEl) {{
            const badgeHtml = `<span style="color:${{s.trend_badge_color || "#FFFFFF"}};font-weight:bold;">${{s.trend_badge || ""}}</span> `;
            hdrEl.innerHTML = renderTokens(s.header_tokens, badgeHtml);
          }}
          if (periodBadge && s.period_badge) {{
            periodBadge.textContent = s.period_badge;
          }}
          if (indEl) {{
            indEl.innerHTML = renderTokens(s.ind_tokens, "");
          }}
          if (sub2El) {{
            sub2El.innerHTML = renderTokens(s.sub2_tokens, "");
          }}
          if (volEl) {{
            volEl.innerHTML = renderTokens(s.vol_tokens, "");
          }}

          if (!hasInteracted) {{
            card.style.display = "none";
            vline.style.display = "none";
            hline.style.display = "none";
            dot.style.display = "none";
            return;
          }}

          document.getElementById("c-date").textContent = s.v_date_str || "-";
          document.getElementById("c-lock-tag").textContent = isLocked ? "🔒已鎖定" : "檢視";
          document.getElementById("c-lock-tag").className = isLocked ? "fx-yw" : "fx-cy";

          const cOpen = document.getElementById("c-open");
          const cClose = document.getElementById("c-close");
          const cChg = document.getElementById("c-chg");
          cOpen.textContent = s.v_open_str || "-";
          cClose.textContent = s.v_close_str || "-";
          cChg.textContent = s.v_change_str || "-";

          const chgNum = parseFloat(s.v_change_str);
          const isUp = !isNaN(chgNum) ? chgNum >= 0 : true;
          cOpen.className = isUp ? "fx-up" : "fx-dn";
          cClose.className = isUp ? "fx-up" : "fx-dn";
          cChg.className = isUp ? "fx-up" : "fx-dn";

          document.getElementById("c-high").textContent = s.v_high_str || "-";
          document.getElementById("c-low").textContent = s.v_low_str || "-";
          document.getElementById("c-amp").textContent = s.v_amp_str || "-";

          document.getElementById("c-pe").textContent = f.pe_str || "--";
          document.getElementById("c-eps").textContent = f.eps_str || "--";
          document.getElementById("c-eps4q").textContent = f.eps_4q_str || "--";
          document.getElementById("c-yield").textContent = f.yield_str || "--";

          document.getElementById("c-big").textContent = s.v_big_str || "-";
          document.getElementById("c-sheep").textContent = s.v_sheep_str || "-";
          document.getElementById("c-kd").textContent = s.kd_str || "-";
          document.getElementById("c-jdiff").textContent = `${{s.j_str || "-"}} / ${{s.kd_diff || "-"}}`;
          document.getElementById("c-vrat").textContent = s.vol_ratio || "-";

          const wEl = document.getElementById("c-wave");
          wEl.textContent = s.v_swing_str || "-";
          wEl.className = (s.v_swing_str === "多方") ? "fx-up" : "fx-dn";

          const rect = wrap.getBoundingClientRect();
          const ratioX = barToRatioX(safeIdx);
          const px = (pointerX !== undefined && pointerX !== null) ? pointerX : (ratioX * rect.width);
          const py = (pointerY !== undefined && pointerY !== null) ? pointerY : (rect.height * 0.35);

          if (showCrosshair || isLocked) {{
            vline.style.left = `${{Math.round(px)}}px`;
            vline.style.display = "block";
            hline.style.top = `${{Math.round(py)}}px`;
            hline.style.display = "block";
            dot.style.left = `${{Math.round(px)}}px`;
            dot.style.top = `${{Math.round(py)}}px`;
            dot.style.display = "block";
          }} else {{
            vline.style.display = "none";
            hline.style.display = "none";
            dot.style.display = "none";
          }}

          card.style.display = "block";
          updateCardPosition(px, py, rect);
        }}

        wrap.addEventListener("mousemove", function(e) {{
          if (isLocked) return;
          hasInteracted = true;
          const rect = wrap.getBoundingClientRect();
          const idx = clientXToBarIdx(e.clientX);
          syncSnapshot(idx, e.clientX - rect.left, e.clientY - rect.top, true);
        }});

        wrap.addEventListener("click", function(e) {{
          hasInteracted = true;
          const rect = wrap.getBoundingClientRect();
          const idx = clientXToBarIdx(e.clientX);
          if (isLocked && idx === activeIdx) {{
            isLocked = false;
            syncSnapshot(idx, e.clientX - rect.left, e.clientY - rect.top, true);
          }} else {{
            isLocked = true;
            syncSnapshot(idx, e.clientX - rect.left, e.clientY - rect.top, true);
          }}
          wrap.focus({{ preventScroll: true }});
        }});

        wrap.addEventListener("mouseleave", function() {{
          if (!isLocked) {{
            vline.style.display = "none";
            hline.style.display = "none";
            dot.style.display = "none";
            card.style.display = "none";
          }}
        }});

        wrap.addEventListener("keydown", function(e) {{
          if (e.key === "ArrowLeft") {{
            e.preventDefault();
            e.stopPropagation();
            hasInteracted = true;
            isLocked = true;
            syncSnapshot(activeIdx - 1, null, null, true);
          }} else if (e.key === "ArrowRight") {{
            e.preventDefault();
            e.stopPropagation();
            hasInteracted = true;
            isLocked = true;
            syncSnapshot(activeIdx + 1, null, null, true);
          }} else if (e.key === "Escape") {{
            isLocked = false;
            hasInteracted = false;
            syncSnapshot(barCount - 1, null, null, false);
          }}
        }});

        syncSnapshot(activeIdx, null, null, false);
      }})();
      </script>
    </body>
    </html>
    """
    components.html(interactive_html, height=455, scrolling=False)

# =========================================================
# 分頁二：⚡ 9大策略選股
# =========================================================
elif app_mode == "⚡ 9大策略選股":
    st.markdown(
        '<p class="sub-header-14">⚡ 9大策略選股與籌碼交叉篩選</p>',
        unsafe_allow_html=True,
    )

    strat_cols = st.columns(5)
    for idx_s, s_name in enumerate(ALL_STRATEGIES[:5]):
        with strat_cols[idx_s]:
            is_sel = st.session_state.selected_synth_strat == s_name
            if st.button(
                s_name, key=f"strat_btn_{idx_s}", use_container_width=True
            ):
                st.session_state.selected_synth_strat = s_name
                st.rerun()
            if is_sel:
                st.markdown(
                    f"<style>div.st-key-strat_btn_{idx_s} button {{"
                    " background-color:#00ffff !important; color:#000000"
                    " !important; border:1px solid #ffffff !important;"
                    " font-weight:bold !important; }}</style>",
                    unsafe_allow_html=True,
                )

    strat_cols2 = st.columns(5)
    for idx_s2, s_name2 in enumerate(ALL_STRATEGIES[5:]):
        with strat_cols2[idx_s2]:
            real_idx = idx_s2 + 5
            is_sel2 = st.session_state.selected_synth_strat == s_name2
            if st.button(
                s_name2, key=f"strat_btn_{real_idx}", use_container_width=True
            ):
                st.session_state.selected_synth_strat = s_name2
                st.rerun()
            if is_sel2:
                st.markdown(
                    f"<style>div.st-key-strat_btn_{real_idx} button {{"
                    " background-color:#00ffff !important; color:#000000"
                    " !important; border:1px solid #ffffff !important;"
                    " font-weight:bold !important; }}</style>",
                    unsafe_allow_html=True,
                )

    st.markdown(
        f"<div style='color:#00ffff; font-size:13px; font-weight:bold;"
        f" margin:4px 0;'>目前策略：{st.session_state.selected_synth_strat}</div>",
        unsafe_allow_html=True,
    )

    with strat_cols2[4]:
        run_screen_clicked = st.button(
            "🚀 執行策略掃描", key="btn_run_strat_scan", use_container_width=True
        )

    is_qt_strat = st.session_state.selected_synth_strat == "主力底部吃貨"
    if is_qt_strat:
        qt_f_cols = st.columns([1.2, 1.2, 1.2, 1.4])
        with qt_f_cols[0]:
            qt_min_streak = st.selectbox(
                "Q/T 連續遞增根數",
                options=[2, 3, 4, 5],
                index=1,
                key="qt_scan_min_streak",
            )
        with qt_f_cols[1]:
            qt_min_ratio = st.selectbox(
                "Q/T 站上均線倍數門檻",
                options=[1.00, 1.15, 1.30, 1.45],
                index=0,
                key="qt_scan_min_ratio",
            )
        with qt_f_cols[2]:
            qt_scan_limit = st.selectbox(
                "掃描股票檔數上限",
                options=[60, 120, 200, 400],
                index=1,
                key="qt_scan_limit",
            )
        with qt_f_cols[3]:
            st.markdown(
                "<div style='color:#FFFF00; font-size:12px; font-weight:bold; padding-top:24px;'>"
                "條件：Q/T 連增 + 站上 QT_MA5 + 均線向上</div>",
                unsafe_allow_html=True,
            )

    if run_screen_clicked:
        with st.spinner(
            f"正在掃描【{st.session_state.selected_synth_strat}】候選股票..."
        ):
            cache_dict = load_local_cache_cached()
            found_rows = []
            scan_limit = int(st.session_state.get("qt_scan_limit", 120)) if is_qt_strat else 80
            min_streak_val = int(st.session_state.get("qt_scan_min_streak", 3)) if is_qt_strat else 3
            min_ratio_val = float(st.session_state.get("qt_scan_min_ratio", 1.0)) if is_qt_strat else 1.0

            for _, r_st in stock_df.iterrows():
                s_id = _clean_code(r_st["代碼"])
                s_nm = str(r_st["名稱"]).strip()
                if not s_id or s_id == "99991":
                    continue
                df_tmp, _, _, _, _, vr_tmp = get_continuous_stock_df(
                    s_id, target_days=90, period_type="日線"
                )
                if df_tmp.empty:
                    continue
                last_r = df_tmp.iloc[-1]
                prev_r = df_tmp.iloc[-2] if len(df_tmp) > 1 else last_r
                c_now = float(last_r["close"])
                ma5_now = float(last_r["ma_5"])
                ma20_now = float(last_r["ma_20"])
                ma60_now = float(last_r["ma_60"])
                osc_now = float(last_r["macd_osc"])
                osc_prev = float(prev_r["macd_osc"])
                k_now = float(last_r["kdj_k"])
                d_now = float(last_r["kdj_d"])
                hi_prev = (
                    float(df_tmp["high"].iloc[:-1].max())
                    if len(df_tmp) > 1
                    else c_now
                )

                strat_now = st.session_state.selected_synth_strat
                qt_metrics = _eval_qt_bottom_accum_metrics(
                    df_tmp, min_streak=min_streak_val, min_qt_ratio=min_ratio_val
                )
                hit = False
                if strat_now == "主力底部吃貨":
                    hit = bool(
                        (qt_metrics is not None and qt_metrics["passed"])
                        and (c_now <= ma60_now * 1.08)
                    )
                elif strat_now == "突破前高":
                    hit = c_now > hi_prev and vr_tmp >= 1.2
                elif strat_now == "MACD 選股":
                    hit = osc_prev <= 0 and osc_now > 0
                elif strat_now == "金剛指標":
                    hit = (k_now > d_now) and (osc_now > 0) and (c_now > ma20_now)
                elif strat_now == "均線與MACD篩選":
                    hit = (ma5_now > ma20_now) and (osc_now > osc_prev)
                elif strat_now == "波段買點":
                    hit = bool(last_r.get("is_buy_signal", False)) or (
                        ma5_now > ma20_now and k_now > d_now and k_now < 60
                    )
                elif strat_now == "多空轉折信號":
                    hit = (
                        bool(last_r.get("is_buy_signal", False))
                        or bool(last_r.get("is_sell_signal", False))
                        or (osc_prev * osc_now < 0)
                    )
                elif strat_now == "5均線匯集":
                    spread_pct = (
                        abs(ma5_now - ma20_now) / ma20_now * 100.0
                        if ma20_now > 0
                        else 999.0
                    )
                    hit = spread_pct <= 1.8 and vr_tmp >= 1.1
                elif strat_now == "底部量大強漲":
                    hit = (
                        c_now > float(prev_r["close"])
                        and vr_tmp >= 1.6
                        and k_now < 75
                    )

                if hit:
                    b_h, s_h, _, _ = get_holder_series_for_stock(
                        s_id, 5, cache_dict=cache_dict
                    )
                    b_chg = (
                        round(float(b_h[-1]) - float(b_h[-2]), 2)
                        if len(b_h) >= 2
                        else 0.0
                    )
                    row_obj = {
                        "代碼": s_id,
                        "名稱": s_nm,
                        "策略": strat_now,
                        "收盤價": round(c_now, 2),
                        "量比": round(vr_tmp, 2),
                    }
                    if strat_now == "主力底部吃貨" and qt_metrics is not None:
                        row_obj["Q/T"] = qt_metrics["qt_now"]
                        row_obj["QT_MA5"] = qt_metrics["qt_ma_now"]
                        row_obj["Q/T倍數"] = qt_metrics["qt_ratio"]
                        row_obj["連增根數"] = qt_metrics["qt_streak"]
                    row_obj.update({
                        "近1週大戶變動": b_chg,
                        "大戶%": round(float(b_h[-1]), 1) if len(b_h) > 0 else 0.0,
                        "羊群%": round(float(s_h[-1]), 1) if len(s_h) > 0 else 0.0,
                        "神秘金字塔": _pyramid_link(s_id),
                    })
                    found_rows.append(row_obj)
                if len(found_rows) >= scan_limit:
                    break

            st.session_state.screened_results = found_rows

    res_rows = st.session_state.screened_results
    if res_rows:
        df_res = pd.DataFrame(res_rows)
        st.dataframe(
            df_res,
            use_container_width=True,
            hide_index=True,
            column_config={
                "神秘金字塔": st.column_config.LinkColumn(
                    "神秘金字塔", display_text="查看籌碼"
                )
            },
        )
        pick_opts = [f"{r['代碼']} {r['名稱']}" for r in res_rows]
        p_cols = st.columns([2.0, 1.0, 3.0])
        with p_cols[0]:
            picked_item = st.selectbox(
                "選擇候選股跳轉K線圖", pick_opts, key="strat_jump_pick"
            )
        with p_cols[1]:
            if st.button(
                "📈 載入選定股K線圖",
                key="strat_jump_btn",
                use_container_width=True,
            ):
                parts = picked_item.split()
                _jump_to_chart_with_code(
                    parts[0], parts[1] if len(parts) > 1 else ""
                )
    else:
        st.info(
            "💡 點擊上方「🚀 執行策略掃描」即可依目前選定策略篩選候選股票，並一鍵跳轉至個股籌碼圖表檢視。"
        )

# =========================================================
# 分頁三：📋 大戶總表
# =========================================================
elif app_mode == "📋 大戶總表":
    st.markdown(
        '<p class="sub-header-14">📋 大戶籌碼總表與近1週增減篩選</p>',
        unsafe_allow_html=True,
    )

    f_cols = st.columns([1.2, 1.2, 1.2, 1.4])
    with f_cols[0]:
        th_val = st.number_input(
            "近1週大戶變動門檻 (%)",
            min_value=0.0,
            max_value=20.0,
            value=float(st.session_state.chip_1w_threshold_val),
            step=0.1,
            key="chip_th_input",
        )
        st.session_state.chip_1w_threshold_val = th_val
    with f_cols[1]:
        btn_gold = st.button(
            "🔥 近1週大戶增加(黃金籌碼)",
            key="btn_chip_gold",
            use_container_width=True,
        )
    with f_cols[2]:
        btn_dead = st.button(
            "❄️ 近1週大戶減少(籌碼鬆動)",
            key="btn_chip_dead",
            use_container_width=True,
        )
    with f_cols[3]:
        btn_all_cache = st.button(
            "📂 顯示快取全部清單",
            key="btn_chip_all",
            use_container_width=True,
        )

    chip_rows = []
    if btn_gold:
        chip_rows = _filter_chip_candidates(True, th_val)
    elif btn_dead:
        chip_rows = _filter_chip_candidates(False, th_val)
    elif btn_all_cache:
        chip_rows = _filter_chip_candidates(True, 0.0)
    else:
        chip_rows = _filter_chip_candidates(True, th_val)

    if chip_rows:
        df_chip = pd.DataFrame(chip_rows)
        st.dataframe(
            df_chip,
            use_container_width=True,
            hide_index=True,
            column_config={
                "神秘金字塔": st.column_config.LinkColumn(
                    "神秘金字塔", display_text="查看籌碼"
                )
            },
        )
        c_jump_cols = st.columns([2.0, 1.0, 3.0])
        c_opts = [f"{r['代碼']} {r['名稱']}" for r in chip_rows]
        with c_jump_cols[0]:
            c_pick = st.selectbox(
                "選擇籌碼股跳轉K線圖", c_opts, key="chip_jump_pick"
            )
        with c_jump_cols[1]:
            if st.button(
                "📈 跳轉至K線圖",
                key="chip_jump_btn",
                use_container_width=True,
            ):
                parts = c_pick.split()
                _jump_to_chart_with_code(
                    parts[0], parts[1] if len(parts) > 1 else ""
                )
    else:
        st.info("目前無符合條件的籌碼資料，請調整門檻或確認快取檔。")

# =========================================================
# 分頁四：📊 基本面與圖表
# =========================================================
elif app_mode == "📊 基本面與圖表":
    st.markdown(
        f'<p class="sub-header-14">📊 基本面與圖表分析 ｜ [{stock_id}] {stock_name}</p>',
        unsafe_allow_html=True,
    )
    tab4_fund = fetch_stock_fundamentals(stock_id)
    hist_60_t4 = fetch_raw_history(stock_id, "日線", 60)
    fb_eps4q_t4, _, fb_q_lbls_t4, fb_q_vals_t4 = _fetch_fubon_4q_eps(stock_id)

    render_fundamental_tab_stock(
        stock_id=stock_id,
        stock_name=stock_name,
        tab4_fund=tab4_fund,
        fb_eps4q=fb_eps4q_t4,
        fb_q_labels=fb_q_lbls_t4,
        fb_q_vals=fb_q_vals_t4,
        hist_60=hist_60_t4,
    )
