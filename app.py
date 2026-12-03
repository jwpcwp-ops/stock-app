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

def _fmt_q_label(raw_p, fallback_lbl):
    s = str(raw_p or "").strip()
    if not s:
        return fallback_lbl
    if "Q" in s or "季" in s:
        return s.replace(" ", "")
    parts = s.replace("-", "/").split("/")
    if len(parts) >= 2:
        try:
            y = int(parts[0])
            if y < 1911:
                y += 1911
            m = int(parts[1])
            q = (m - 1) // 3 + 1
            return f"{y}.{q}Q"
        except Exception:
            pass
    return s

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

        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：富邦證券單季損益表 <a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a></div>',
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

        with st.expander("🎓股東權益試算表（ROE 近四季公式 & 30% 成長率上限）", expanded=False):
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

    # ---------------------------------------------------------
    # 依圖一表格安置：資產負債簡表／綜合損益表季表、ROE試算區、年度股利與EPS總覽
    # ---------------------------------------------------------
    st.markdown("<hr style='margin: 10px 0 8px 0; border-color: #334155;'>", unsafe_allow_html=True)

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
            q_bot_default = [_fmt_q_label(p_desc[4 + i], q_bot_default[i]) for i in range(4)]

    if len(raw_ni_all) >= 4:
        ni_desc = [v for v in reversed(raw_ni_all) if v is not None]
        if len(ni_desc) >= 4:
            ni_top_default = [int(round(ni_desc[i])) for i in range(4)]
        if len(ni_desc) >= 8:
            ni_bot_default = [int(round(ni_desc[4 + i])) for i in range(4)]

    eps_desc = [float(v) for v in reversed(raw_eps_all) if v is not None] if raw_eps_all else [float(v) for v in (fb_q_vals or [])]
    eps_4q_curr = round(sum(eps_desc[:4]), 2) if len(eps_desc) >= 4 else (float(eps_4q_num) if eps_4q_num else 26.39)

    roe_rows_default = [
        ("2026.2Q", 39497, 381454, 10.35),
        ("2026.1Q", 39023, 381460, 10.23),
        ("2025.4Q", 38712, 381253, 10.15),
        ("2025.3Q", 38410, 380926, 10.08),
        ("2025.2Q", 37975, 380299, 9.99),
    ]
    if len(ni_desc) >= 7:
        calc_roe_rows = []
        for idx_r in range(min(5, len(ni_desc) - 3)):
            q_lbl = _fmt_q_label(
                list(reversed(raw_p_all))[idx_r] if len(raw_p_all) > idx_r else roe_rows_default[idx_r][0],
                roe_rows_default[idx_r][0],
            )
            s_ni4 = int(round(sum(ni_desc[idx_r : idx_r + 4])))
            avg_eq_ref = roe_rows_default[min(idx_r, len(roe_rows_default) - 1)][2]
            roe_pct = round((s_ni4 / avg_eq_ref) * 100.0, 2) if avg_eq_ref else 0.0
            calc_roe_rows.append((q_lbl, s_ni4, avg_eq_ref, roe_pct))
        if calc_roe_rows:
            roe_rows_default = calc_roe_rows

    fig1_html = f"""
    <style>
      .fig1-panel-wrap {{
        background-color: #f8fafc;
        border: 1px solid #94a3b8;
        border-radius: 6px;
        padding: 8px 10px;
        margin-bottom: 8px;
        font-family: 'Microsoft JhengHei', Arial, sans-serif;
        color: #0f172a;
      }}
      .fig1-grid-2 {{
        display: grid;
        grid-template-columns: 1.05fr 1.15fr;
        gap: 10px;
        align-items: start;
      }}
      @media (max-width: 960px) {{
        .fig1-grid-2 {{
          grid-template-columns: 1fr;
        }}
      }}
      .fig1-tbl {{
        width: 100%;
        border-collapse: collapse;
        text-align: center;
        font-size: 12px;
        font-weight: 700;
        background-color: #ffffff;
      }}
      .fig1-tbl th, .fig1-tbl td {{
        border: 1px solid #cbd5e1;
        padding: 4px 5px;
        white-space: nowrap;
      }}
      .fig1-sec-hdr {{
        background-color: #e2e8f0;
        color: #0f172a;
        font-weight: 900;
        font-size: 12.5px;
      }}
      .fig1-sub-hdr {{
        background-color: #f1f5f9;
        color: #1e293b;
        font-weight: 800;
      }}
      .fig1-q-hdr {{
        background-color: #e0f2fe;
        color: #0369a1;
        font-weight: 800;
      }}
      .fig1-num-blue {{
        color: #0284c7;
        font-weight: 800;
      }}
      .fig1-num-red {{
        color: #dc2626;
        font-weight: 900;
      }}
      .fig1-tag-yellow {{
        background-color: #fef08a;
        color: #0f172a;
        font-weight: 900;
      }}
      .fig1-tag-peach {{
        background-color: #fed7aa;
        color: #7c2d12;
        font-weight: 800;
      }}
      .fig1-tag-pink {{
        background-color: #fbcfe8;
        color: #831843;
        font-weight: 800;
      }}
      .fig1-tag-green {{
        background-color: #dcfce7;
        color: #166534;
        font-weight: 900;
      }}
      .fig1-roe-box-title {{
        background-color: #fde047;
        color: #0f172a;
        font-weight: 900;
        font-size: 12.5px;
        padding: 3px 8px;
        border: 1px solid #cbd5e1;
        border-bottom: none;
        display: inline-block;
      }}
    </style>

    <div class="fig1-panel-wrap">
      <div class="fig1-grid-2">
        <div>
          <table class="fig1-tbl">
            <tr>
              <td class="fig1-sec-hdr">母公司股東權益合計</td>
              <td class="fig1-sec-hdr" colspan="4">資產負債簡表</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">項目 / 季度</td>
              <td class="fig1-q-hdr">{q_top_default[0]}</td>
              <td class="fig1-q-hdr">{q_top_default[1]}</td>
              <td class="fig1-q-hdr">{q_top_default[2]}</td>
              <td class="fig1-q-hdr">{q_top_default[3]}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">股東權益 (A)</td>
              <td class="fig1-num-blue">{eq_top_default[0]:,}</td>
              <td class="fig1-num-blue">{eq_top_default[1]:,}</td>
              <td class="fig1-num-blue">{eq_top_default[2]:,}</td>
              <td class="fig1-num-blue">{eq_top_default[3]:,}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">項目 / 季度</td>
              <td class="fig1-q-hdr">{q_bot_default[0]}</td>
              <td class="fig1-q-hdr">{q_bot_default[1]}</td>
              <td class="fig1-q-hdr">{q_bot_default[2]}</td>
              <td class="fig1-q-hdr">{q_bot_default[3]}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">股東權益 (A)</td>
              <td class="fig1-num-blue">{eq_bot_default[0]:,}</td>
              <td class="fig1-num-blue">{eq_bot_default[1]:,}</td>
              <td class="fig1-num-blue">{eq_bot_default[2]:,}</td>
              <td class="fig1-num-blue">{eq_bot_default[3]:,}</td>
            </tr>
            <tr>
              <td class="fig1-sec-hdr">歸屬母公司淨利（損）</td>
              <td class="fig1-sec-hdr" colspan="4">綜合損益表季表</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">項目 / 季度</td>
              <td class="fig1-q-hdr">{q_top_default[0]}</td>
              <td class="fig1-q-hdr">{q_top_default[1]}</td>
              <td class="fig1-q-hdr">{q_top_default[2]}</td>
              <td class="fig1-q-hdr">{q_top_default[3]}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">單季淨利 (B)</td>
              <td class="fig1-num-blue">{ni_top_default[0]:,}</td>
              <td class="fig1-num-blue">{ni_top_default[1]:,}</td>
              <td class="fig1-num-blue">{ni_top_default[2]:,}</td>
              <td class="fig1-num-blue">{ni_top_default[3]:,}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">項目 / 季度</td>
              <td class="fig1-q-hdr">{q_bot_default[0]}</td>
              <td class="fig1-q-hdr">{q_bot_default[1]}</td>
              <td class="fig1-q-hdr">{q_bot_default[2]}</td>
              <td class="fig1-q-hdr">{q_bot_default[3]}</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">單季淨利 (B)</td>
              <td class="fig1-num-blue">{ni_bot_default[0]:,}</td>
              <td class="fig1-num-blue">{ni_bot_default[1]:,}</td>
              <td class="fig1-num-blue">{ni_bot_default[2]:,}</td>
              <td class="fig1-num-blue">{ni_bot_default[3]:,}</td>
            </tr>
          </table>
        </div>

        <div>
          <div class="fig1-roe-box-title">【ROE試算區】</div>
          <table class="fig1-tbl" style="margin-bottom:8px;">
            <tr>
              <td class="fig1-q-hdr">季度</td>
              <td class="fig1-q-hdr">近四季單季淨利合計</td>
              <td class="fig1-q-hdr">近四季平均股東權益</td>
              <td class="fig1-q-hdr">近四季ROE</td>
            </tr>
            {"".join([
                f"<tr><td class='fig1-sub-hdr'>{rq}</td><td class='fig1-num-blue'>{s_ni:,}</td><td class='fig1-num-blue'>{a_eq:,}</td><td class='fig1-num-red'>{r_pct:.2f}</td></tr>"
                for rq, s_ni, a_eq, r_pct in roe_rows_default
            ])}
          </table>

          <table class="fig1-tbl">
            <tr>
              <td class="fig1-q-hdr">年度</td>
              <td class="fig1-q-hdr">2026合計股利</td>
              <td class="fig1-q-hdr">2025合計股利</td>
              <td class="fig1-q-hdr">2024合計股利</td>
              <td class="fig1-q-hdr">2023合計股利</td>
              <td class="fig1-q-hdr">2022合計股利</td>
            </tr>
            <tr>
              <td class="fig1-tag-yellow">股息</td>
              <td class="fig1-num-blue">5.20</td>
              <td class="fig1-num-blue">5.00</td>
              <td class="fig1-num-blue">4.76</td>
              <td class="fig1-num-blue">4.70</td>
              <td class="fig1-num-blue">4.61</td>
            </tr>
            <tr>
              <td class="fig1-tag-yellow">當年度EPS</td>
              <td class="fig1-num-blue">4.99</td>
              <td class="fig1-num-blue">4.80</td>
              <td class="fig1-num-blue">4.76</td>
              <td class="fig1-num-blue">4.70</td>
              <td class="fig1-num-blue">4.61</td>
            </tr>
            <tr>
              <td class="fig1-tag-peach">股息分配率</td>
              <td class="fig1-num-blue">104.21%</td>
              <td class="fig1-num-blue">104.17%</td>
              <td class="fig1-num-blue">99.96%</td>
              <td class="fig1-num-blue">100.04%</td>
              <td class="fig1-num-blue">99.96%</td>
            </tr>
            <tr>
              <td class="fig1-tag-peach">股價成長率</td>
              <td class="fig1-num-blue">-0.17%</td>
              <td class="fig1-num-blue">5.10</td>
              <td class="fig1-num-blue">0.00%</td>
              <td class="fig1-num-blue">0.00%</td>
              <td class="fig1-num-blue">101.67%</td>
            </tr>
            <tr>
              <td class="fig1-tag-pink">預估未來EPS</td>
              <td class="fig1-num-blue">{eps_4q_curr:.2f}</td>
              <td class="fig1-tag-yellow">近4季EPS</td>
              <td class="fig1-tag-yellow">近4季5年平均</td>
              <td class="fig1-tag-yellow">近4季EPS成長率</td>
              <td class="fig1-tag-yellow">評價</td>
            </tr>
            <tr>
              <td class="fig1-sub-hdr">EPS成長率</td>
              <td class="fig1-num-blue">-0.17%</td>
              <td class="fig1-num-blue">{eps_4q_curr:.2f}</td>
              <td class="fig1-num-blue">{eps_4q_curr:.2f}</td>
              <td class="fig1-num-blue">0.00%</td>
              <td class="fig1-tag-green">未達標準</td>
            </tr>
          </table>
        </div>
      </div>
    </div>
    """
    st.markdown(fig1_html, unsafe_allow_html=True)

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
            """,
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
            left=0.008, right=right_margin, top=0.992, bottom=0.042, hspace=0.0
        )
    else:
        plt.subplots_adjust(
            left=0.008, right=0.965, top=0.992, bottom=0.042, hspace=0.08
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
        border-radius: 5px;
        padding: 4px 6px;
        font-size: 10px;
        line-height: 1.18;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
        user-select: none;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.82);
        min-width: 94px;
        max-width: 112px;
        z-index: 15;
        display: block;
      }}
      .v-hud-box.v-hud-hidden {{
        display: none !important;
      }}
      .v-hud-date {{
        font-weight: 800;
        font-size: 10px;
        color: #FFFFFF;
        border-bottom: 1px solid rgba(255, 255, 255, 0.2);
        padding-bottom: 2px;
        margin-bottom: 2px;
        letter-spacing: 0.1px;
        text-align: left;
      }}
      .v-hud-row {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 3px;
        white-space: nowrap;
      }}
      .v-hud-label {{
        color: #CBD5E1;
        font-size: 9.5px;
        font-weight: 700;
      }}
      .v-hud-val {{
        font-size: 10px;
        font-weight: 800;
        text-align: right;
        flex: 0 0 auto;
      }}
      @media (max-width: 768px) {{
        .v-hud-box {{
          padding: 2px 4px;
          font-size: 8px;
          line-height: 1.05;
          min-width: 74px;
          max-width: 88px;
          border-radius: 4px;
        }}
        .v-hud-date {{
          font-size: 8px;
          margin-bottom: 1px;
          padding-bottom: 1px;
        }}
        .v-hud-row {{
          gap: 2px;
        }}
        .v-hud-label,
        .v-hud-val {{
          font-size: 8px;
        }}
        .v-hud-measure-row {{
          margin-top: 1px;
          padding-top: 1px;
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

      function setVerticalHudVisible(visible) {{
        const hudEl = document.getElementById("vHudBox");
        if (!hudEl) return;
        if (visible) {{
          hudEl.classList.remove("v-hud-hidden");
        }} else {{
          hudEl.classList.add("v-hud-hidden");
        }}
      }}

      function renderVerticalHud(rowObj, idxBar) {{
        if (!rowObj || !rowObj.snap) return;
        const s = rowObj.snap;
        const cVal = Number(rowObj.close || 0);
        const oVal = Number(rowObj.open || 0);
        const hVal = Number(rowObj.high || 0);
        const lVal = Number(rowObj.low || 0);
        const prevClose = idxBar > 0 && rows[idxBar - 1] ? Number(rows[idxBar - 1].close || cVal) : oVal;
        const chgVal = cVal - prevClose;
        const ampVal = prevClose > 0 ? ((hVal - lVal) / prevClose) * 100 : 0;
        const isUp = chgVal >= 0;

        setEl("vhDate", rowObj.date || "--", "v-hud-date");
        setEl("vhOpen", oVal.toFixed(2), "v-hud-val " + (oVal >= prevClose ? "v-up" : "v-down"));
        setEl("vhHigh", hVal.toFixed(2), "v-hud-val v-up");
        setEl("vhLow", lVal.toFixed(2), "v-hud-val v-down");
        setEl("vhClose", cVal.toFixed(2), "v-hud-val " + (isUp ? "v-up" : "v-down"));
        setEl("vhChange", (chgVal >= 0 ? "+" : "") + chgVal.toFixed(2), "v-hud-val " + (isUp ? "v-up" : "v-down"));
        setEl("vhAmp", ampVal.toFixed(2) + "%", "v-hud-val v-accent");
        setEl("vhBig", s.v_big_str || s.big_str || "--", "v-hud-val v-up");
        setEl("vhSheep", s.v_sheep_str || s.sheep_str || "--", "v-hud-val v-down");
        setEl("vhSwing", s.v_swing_str || "--", "v-hud-val " + ((s.v_swing_str || "").includes("多") ? "v-up" : "v-down"));
        setEl("vhMa", s.v_ma_str || "--", "v-hud-val " + ((s.v_ma_str || "").includes("多") ? "v-up" : "v-down"));
        setEl("vhQma", s.v_qma_str || "--", "v-hud-val " + ((s.v_qma_str || "").includes("多") ? "v-up" : "v-down"));
        setEl("vhRev", s.v_rev_str || String(Math.max(1, rows.length - idxBar)), "v-hud-val v-cyan");

        const refPrice = (lockedAnchorPrice !== null && Number.isFinite(lockedAnchorPrice))
          ? lockedAnchorPrice
          : ((rulerStartIdx !== null && rows[rulerStartIdx]) ? Number(rows[rulerStartIdx].close) : null);
        const curPrice = (currentHoverPrice !== null && Number.isFinite(currentHoverPrice))
          ? currentHoverPrice
          : cVal;

        if (refPrice !== null && Number.isFinite(refPrice) && refPrice > 0) {{
          const mDiff = curPrice - refPrice;
          const mPct = (mDiff / refPrice) * 100;
          const mUp = mDiff >= 0;
          setEl("vhMeasPrice", curPrice.toFixed(2), "v-hud-val v-accent");
          setEl("vhMeasDiff", (mDiff >= 0 ? "+" : "") + mDiff.toFixed(2), "v-hud-val " + (mUp ? "v-up" : "v-down"));
          setEl("vhMeasPct", (mPct >= 0 ? "+" : "") + mPct.toFixed(2) + "%", "v-hud-val " + (mUp ? "v-up" : "v-down"));
        }} else {{
          setEl("vhMeasPrice", "--", "v-hud-val v-accent");
          setEl("vhMeasDiff", "--", "v-hud-val v-white");
          setEl("vhMeasPct", "--", "v-hud-val v-white");
        }}
      }}

      function getPlotMetrics(w, h) {{
        const plotLeft = w * axX0;
        const plotRight = w * axX1;
        const plotWidth = Math.max(10, plotRight - plotLeft);
        const ax1Top = h * ax1TopFrac;
        const ax1Bot = h * ax1BotFrac;
        const ax1Height = Math.max(10, ax1Bot - ax1Top);
        return {{ plotLeft, plotRight, plotWidth, ax1Top, ax1Bot, ax1Height }};
      }}

      function barIdxToX(idx, plotLeft, plotWidth) {{
        const span = Math.max(1e-6, xMaxBar - xMinBar);
        return plotLeft + ((idx - xMinBar) / span) * plotWidth;
      }}

      function xToBarIdx(px, plotLeft, plotWidth) {{
        if (totalBars <= 0) return 0;
        const span = Math.max(1e-6, xMaxBar - xMinBar);
        const rawBar = xMinBar + ((px - plotLeft) / plotWidth) * span;
        return Math.max(0, Math.min(totalBars - 1, Math.round(rawBar)));
      }}

      function yToPrice(py, ax1Top, ax1Height) {{
        const spanP = Math.max(1e-6, pMaxPlot - pMinPlot);
        const frac = (py - ax1Top) / ax1Height;
        return pMaxPlot - frac * spanP;
      }}

      function priceToY(priceVal, ax1Top, ax1Height) {{
        const spanP = Math.max(1e-6, pMaxPlot - pMinPlot);
        const frac = (pMaxPlot - priceVal) / spanP;
        return ax1Top + frac * ax1Height;
      }}

      function resizeCanvas() {{
        const rect = wrap.getBoundingClientRect();
        const w = Math.max(300, Math.floor(rect.width));
        const h = Math.max(240, Math.floor(rect.height));
        const dpr = window.devicePixelRatio || 1;
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        if (activeBarIdx === null && totalBars > 0) {{
          activeBarIdx = totalBars - 1;
        }}
        if (activeLineY === null && totalBars > 0) {{
          const {{ ax1Top, ax1Height }} = getPlotMetrics(w, h);
          const lastClose = Number(rows[totalBars - 1].close || 0);
          activeLineY = Math.max(ax1Top + 4, Math.min(ax1Top + ax1Height - 4, priceToY(lastClose, ax1Top, ax1Height)));
        }}
        drawOverlay();
      }}

      function drawTokensLine(tokens, startX, yPos, maxWidth, fontStr, alignRight) {{
        if (!tokens || !tokens.length) return;
        ctx.save();
        ctx.font = fontStr;
        ctx.textBaseline = "middle";
        const gap = 5;
        if (alignRight) {{
          let curX = startX;
          for (let i = tokens.length - 1; i >= 0; i--) {{
            const tk = tokens[i];
            const txt = String(tk.text || "");
            if (!txt) continue;
            const tw = ctx.measureText(txt).width;
            curX -= tw;
            if (curX < 4) break;
            ctx.fillStyle = "#000000";
            ctx.fillRect(curX - 1, yPos - 7, tw + 2, 14);
            ctx.fillStyle = tk.color || "#FFFFFF";
            ctx.fillText(txt, curX, yPos);
            curX -= gap;
          }}
        }} else {{
          let curX = startX;
          for (let i = 0; i < tokens.length; i++) {{
            const tk = tokens[i];
            const txt = String(tk.text || "");
            if (!txt) continue;
            const tw = ctx.measureText(txt).width;
            if (curX + tw > maxWidth) break;
            ctx.fillStyle = "#000000";
            ctx.fillRect(curX - 1, yPos - 7, tw + 2, 14);
            ctx.fillStyle = tk.color || "#FFFFFF";
            ctx.fillText(txt, curX, yPos);
            curX += tw + gap;
          }}
        }}
        ctx.restore();
      }}

      function drawRulerSegment(aIdx, bIdx, w, h, isPreview) {{
        if (aIdx === null || bIdx === null || !rows[aIdx] || !rows[bIdx]) return;
        const {{ plotLeft, plotWidth, ax1Top, ax1Height }} = getPlotMetrics(w, h);
        const x1 = barIdxToX(aIdx, plotLeft, plotWidth);
        const x2 = barIdxToX(bIdx, plotLeft, plotWidth);
        const p1 = Number(rows[aIdx].close);
        const p2 = Number(rows[bIdx].close);
        const y1 = priceToY(p1, ax1Top, ax1Height);
        const y2 = priceToY(p2, ax1Top, ax1Height);
        const diff = p2 - p1;
        const pct = p1 !== 0 ? (diff / p1) * 100.0 : 0.0;
        const barsDiff = Math.abs(bIdx - aIdx);
        const isUp = diff >= 0;
        const segColor = isPreview ? "#00FFFF" : (isUp ? "#FF5555" : "#00FF88");

        ctx.save();
        ctx.strokeStyle = segColor;
        ctx.lineWidth = isPreview ? 1.2 : 2.0;
        ctx.setLineDash(isPreview ? [5, 4] : []);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();

        ctx.setLineDash([]);
        ctx.fillStyle = segColor;
        ctx.beginPath();
        ctx.arc(x1, y1, 3.5, 0, Math.PI * 2);
        ctx.arc(x2, y2, 3.5, 0, Math.PI * 2);
        ctx.fill();

        const signStr = diff >= 0 ? "+" : "";
        const labelTxt = `${{signStr}}${{diff.toFixed(2)}} (${{signStr}}${{pct.toFixed(2)}}%) | ${{barsDiff}}根`;
        ctx.font = FONT_REG;
        const tw = ctx.measureText(labelTxt).width;
        const midX = Math.max(plotLeft + 6, Math.min(plotLeft + plotWidth - tw - 10, (x1 + x2) / 2 - tw / 2));
        const midY = Math.max(ax1Top + 26, Math.min(ax1Top + ax1Height - 14, (y1 + y2) / 2 - 12));

        ctx.fillStyle = "rgba(10, 14, 22, 0.88)";
        ctx.fillRect(midX - 4, midY - 8, tw + 8, 16);
        ctx.strokeStyle = segColor;
        ctx.lineWidth = 1;
        ctx.strokeRect(midX - 4, midY - 8, tw + 8, 16);
        ctx.fillStyle = segColor;
        ctx.textBaseline = "middle";
        ctx.fillText(labelTxt, midX, midY);
        ctx.restore();
      }}

      function drawOverlay() {{
        const dpr = window.devicePixelRatio || 1;
        const w = canvas.width / dpr;
        const h = canvas.height / dpr;
        ctx.clearRect(0, 0, w, h);

        if (overlayHiddenByClick || totalBars <= 0) {{
          setVerticalHudVisible(false);
          return;
        }}

        const {{ plotLeft, plotRight, plotWidth, ax1Top, ax1Bot, ax1Height }} = getPlotMetrics(w, h);
        const idx = Math.max(0, Math.min(totalBars - 1, activeBarIdx !== null ? activeBarIdx : totalBars - 1));
        const rowObj = rows[idx];
        const snap = rowObj.snap || {{}};

        if (activeLineY !== null && Number.isFinite(activeLineY)) {{
          currentHoverPrice = yToPrice(activeLineY, ax1Top, ax1Height);
        }} else {{
          currentHoverPrice = Number(rowObj.close || 0);
        }}

        const hudVisible = Boolean(crosshairEnabled && activeLineY !== null);
        setVerticalHudVisible(hudVisible);
        if (hudVisible) {{
          renderVerticalHud(rowObj, idx);
        }}

        const stockTitle = `${{stockCode}} ${{stockName}}`.trim();
        const headerLineTokens = [
          {{"text": stockTitle, "color": "#00FFFF"}},
          {{"text": snap.period_badge || "", "color": "#FFFF00"}},
          {{"text": snap.trend_badge || "", "color": snap.trend_badge_color || "#FF3333"}},
        ].concat(snap.header_tokens || []);

        const topTextY = Math.max(8, ax1Top - 11);
        drawTokensLine(headerLineTokens, plotLeft + 2, topTextY, plotRight - 6, FONT_REG, false);

        const maLineY = ax1Top + 9;
        const maTokens = rowObj.ma_items || [];
        if (maTokens.length > 0) {{
          drawTokensLine(maTokens, plotLeft + 2, maLineY, plotRight - 6, FONT_SM, false);
        }}

        const sub1Y = h * sub1TopFrac + 8;
        if (snap.ind_tokens && snap.ind_tokens.length > 0) {{
          drawTokensLine(snap.ind_tokens, plotLeft + 2, sub1Y, plotRight - 6, FONT_SM, false);
        }}

        const sub2Y = h * sub2TopFrac + 8;
        if (snap.sub2_tokens && snap.sub2_tokens.length > 0) {{
          drawTokensLine(snap.sub2_tokens, plotLeft + 2, sub2Y, plotRight - 6, FONT_SM, false);
        }}

        if (isFourPane && sub3TopFrac > 0) {{
          const sub3Y = h * sub3TopFrac + 8;
          if (snap.sub3_tokens && snap.sub3_tokens.length > 0) {{
            drawTokensLine(snap.sub3_tokens, plotLeft + 2, sub3Y, plotRight - 6, FONT_SM, false);
          }}
        }}

        if (lockedAnchorPrice !== null && Number.isFinite(lockedAnchorPrice)) {{
          const ancY = priceToY(lockedAnchorPrice, ax1Top, ax1Height);
          if (ancY >= ax1Top && ancY <= ax1Bot) {{
            ctx.save();
            ctx.strokeStyle = "#FFD54F";
            ctx.lineWidth = 1.25;
            ctx.setLineDash([6, 4]);
            ctx.beginPath();
            ctx.moveTo(plotLeft, ancY);
            ctx.lineTo(plotRight, ancY);
            ctx.stroke();
            ctx.setLineDash([]);

            const ancPrice = Number(lockedAnchorPrice);
            const curP = currentHoverPrice !== null && Number.isFinite(currentHoverPrice) ? currentHoverPrice : Number(rowObj.close || ancPrice);
            const diffP = curP - ancPrice;
            const pctP = ancPrice !== 0 ? (diffP / ancPrice) * 100.0 : 0.0;
            const signP = diffP >= 0 ? "+" : "";
            const badgeTxt = `錨:${{ancPrice.toFixed(2)}} | 差:${{signP}}${{diffP.toFixed(2)}} (${{signP}}${{pctP.toFixed(2)}}%)`;
            ctx.font = FONT_SM;
            const btw = ctx.measureText(badgeTxt).width;
            const bx = Math.max(plotLeft + 4, Math.min(plotRight - btw - 8, plotRight - btw - 10));
            const by = Math.max(ax1Top + 18, Math.min(ax1Bot - 12, ancY - 11));
            ctx.fillStyle = "rgba(15, 20, 30, 0.90)";
            ctx.fillRect(bx - 3, by - 7, btw + 6, 14);
            ctx.strokeStyle = "#FFD54F";
            ctx.lineWidth = 1;
            ctx.strokeRect(bx - 3, by - 7, btw + 6, 14);
            ctx.fillStyle = "#FFD54F";
            ctx.textBaseline = "middle";
            ctx.fillText(badgeTxt, bx, by);
            ctx.restore();
          }}
        }}

        if (rulerStartIdx !== null && rulerEndIdx !== null) {{
          drawRulerSegment(rulerStartIdx, rulerEndIdx, w, h, false);
        }} else if (rulerStartIdx !== null && rulerPreviewIdx !== null) {{
          drawRulerSegment(rulerStartIdx, rulerPreviewIdx, w, h, true);
        }}

        if (crosshairEnabled) {{
          const cx = barIdxToX(idx, plotLeft, plotWidth);
          const cy = activeLineY !== null ? activeLineY : priceToY(Number(rowObj.close || 0), ax1Top, ax1Height);

          ctx.save();
          ctx.strokeStyle = "rgba(255, 255, 255, 0.55)";
          ctx.lineWidth = 0.85;
          ctx.setLineDash([4, 3]);

          ctx.beginPath();
          ctx.moveTo(cx, ax1Top);
          ctx.lineTo(cx, h - 18);
          ctx.stroke();

          if (cy >= ax1Top && cy <= ax1Bot) {{
            ctx.beginPath();
            ctx.moveTo(plotLeft, cy);
            ctx.lineTo(plotRight, cy);
            ctx.stroke();

            const hoverPrice = yToPrice(cy, ax1Top, ax1Height);
            const pTxt = hoverPrice.toFixed(2);
            ctx.setLineDash([]);
            ctx.font = FONT_SM;
            const pw = ctx.measureText(pTxt).width + 8;
            const pyBox = Math.max(ax1Top, Math.min(ax1Bot - 14, cy - 7));
            ctx.fillStyle = "#00FFFF";
            ctx.fillRect(plotRight + 2, pyBox, pw, 14);
            ctx.fillStyle = "#000000";
            ctx.textBaseline = "middle";
            ctx.fillText(pTxt, plotRight + 6, pyBox + 7);
          }}

          const dTxt = String(rowObj.date || "");
          if (dTxt) {{
            ctx.setLineDash([]);
            ctx.font = FONT_SM;
            const dw = ctx.measureText(dTxt).width + 8;
            const dxBox = Math.max(plotLeft, Math.min(plotRight - dw, cx - dw / 2));
            const dyBox = h - 16;
            ctx.fillStyle = "#FFFF00";
            ctx.fillRect(dxBox, dyBox, dw, 14);
            ctx.fillStyle = "#000000";
            ctx.textBaseline = "middle";
            ctx.fillText(dTxt, dxBox + 4, dyBox + 7);
          }}
          ctx.restore();
        }}
      }}

      function triggerStreamlitControl(btnText) {{
        const docs = [document];
        try {{
          if (window.parent && window.parent.document && window.parent.document !== document) {{
            docs.push(window.parent.document);
          }}
        }} catch (e) {{}}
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

      function updateFromClientPos(clientX, clientY) {{
        const rect = canvas.getBoundingClientRect();
        const px = clientX - rect.left;
        const py = clientY - rect.top;
        const {{ plotLeft, plotWidth, ax1Top, ax1Bot }} = getPlotMetrics(rect.width, rect.height);
        activeBarIdx = xToBarIdx(px, plotLeft, plotWidth);
        if (py >= ax1Top && py <= ax1Bot) {{
          activeLineY = py;
        }} else if (py < ax1Top) {{
          activeLineY = ax1Top;
        }} else {{
          activeLineY = Math.min(py, rect.height - 20);
        }}
        if (rulerArmed && rulerStartIdx !== null && rulerEndIdx === null) {{
          rulerPreviewIdx = activeBarIdx;
        }}
        drawOverlay();
      }}

      canvas.addEventListener("mousemove", function(e) {{
        lastPointerClientX = e.clientX;
        lastPointerClientY = e.clientY;
        overlayHiddenByClick = false;
        updateFromClientPos(e.clientX, e.clientY);
      }});

      canvas.addEventListener("mouseleave", function() {{
        lastPointerClientX = null;
        lastPointerClientY = null;
        if (totalBars > 0) {{
          activeBarIdx = totalBars - 1;
        }}
        activeLineY = null;
        drawOverlay();
      }});

      canvas.addEventListener("click", function(e) {{
        wrap.focus();
        lastPointerClientX = e.clientX;
        lastPointerClientY = e.clientY;
        const rect = canvas.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;
        const {{ plotLeft, plotWidth, ax1Top, ax1Bot }} = getPlotMetrics(rect.width, rect.height);
        const clickedIdx = xToBarIdx(px, plotLeft, plotWidth);
        const clickedPrice = (py >= ax1Top && py <= ax1Bot) ? yToPrice(py, ax1Top, ax1Bot - ax1Top) : null;

        if (rulerArmed) {{
          if (rulerStartIdx === null) {{
            rulerStartIdx = clickedIdx;
            rulerEndIdx = null;
            rulerPreviewIdx = clickedIdx;
          }} else if (rulerEndIdx === null) {{
            rulerEndIdx = clickedIdx;
            rulerPreviewIdx = null;
            rulerArmed = false;
          }} else {{
            rulerStartIdx = clickedIdx;
            rulerEndIdx = null;
            rulerPreviewIdx = clickedIdx;
          }}
          overlayHiddenByClick = false;
          drawOverlay();
          return;
        }}

        if (e.shiftKey || e.altKey) {{
          if (lockedAnchorPrice !== null) {{
            lockedAnchorPrice = null;
            lockedAnchorIdx = null;
          }} else if (clickedPrice !== null) {{
            lockedAnchorPrice = clickedPrice;
            lockedAnchorIdx = clickedIdx;
          }}
          overlayHiddenByClick = false;
          updateFromClientPos(e.clientX, e.clientY);
          return;
        }}

        if (clickedPrice !== null) {{
          if (lockedAnchorPrice !== null && Math.abs(clickedPrice - lockedAnchorPrice) / Math.max(1e-6, lockedAnchorPrice) < 0.004) {{
            lockedAnchorPrice = null;
            lockedAnchorIdx = null;
          }} else {{
            lockedAnchorPrice = clickedPrice;
            lockedAnchorIdx = clickedIdx;
          }}
          overlayHiddenByClick = false;
          updateFromClientPos(e.clientX, e.clientY);
          return;
        }}

        overlayHiddenByClick = !overlayHiddenByClick;
        drawOverlay();
      }});

      canvas.addEventListener("dblclick", function(e) {{
        rulerArmed = false;
        rulerStartIdx = null;
        rulerEndIdx = null;
        rulerPreviewIdx = null;
        lockedAnchorPrice = null;
        lockedAnchorIdx = null;
        overlayHiddenByClick = false;
        if (lastPointerClientX !== null && lastPointerClientY !== null) {{
          updateFromClientPos(lastPointerClientX, lastPointerClientY);
        }} else {{
          drawOverlay();
        }}
      }});

      canvas.addEventListener("wheel", function(e) {{
        e.preventDefault();
        e.stopPropagation();
        if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {{
          const deltaX = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
          triggerStreamlitControl(deltaX < 0 ? "←平" : "平→");
        }} else {{
          triggerStreamlitControl(e.deltaY < 0 ? "↓縮" : "↑擴");
        }}
      }}, {{ passive: false }});

      let touchStartX = null;
      let touchStartY = null;
      let touchMoved = false;

      canvas.addEventListener("touchstart", function(e) {{
        if (!e.touches || e.touches.length === 0) return;
        const t0 = e.touches[0];
        touchStartX = t0.clientX;
        touchStartY = t0.clientY;
        touchMoved = false;
        overlayHiddenByClick = false;
        updateFromClientPos(t0.clientX, t0.clientY);
      }}, {{ passive: true }});

      canvas.addEventListener("touchmove", function(e) {{
        if (!e.touches || e.touches.length === 0) return;
        const t0 = e.touches[0];
        if (touchStartX !== null && touchStartY !== null) {{
          if (Math.abs(t0.clientX - touchStartX) > 6 || Math.abs(t0.clientY - touchStartY) > 6) {{
            touchMoved = true;
          }}
        }}
        e.preventDefault();
        updateFromClientPos(t0.clientX, t0.clientY);
      }}, {{ passive: false }});

      canvas.addEventListener("touchend", function(e) {{
        if (!touchMoved && touchStartX !== null && touchStartY !== null) {{
          const rect = canvas.getBoundingClientRect();
          const px = touchStartX - rect.left;
          const py = touchStartY - rect.top;
          const {{ ax1Top, ax1Bot }} = getPlotMetrics(rect.width, rect.height);
          const clickedIdx = xToBarIdx(px, getPlotMetrics(rect.width, rect.height).plotLeft, getPlotMetrics(rect.width, rect.height).plotWidth);
          if (py >= ax1Top && py <= ax1Bot) {{
            const clickedPrice = yToPrice(py, ax1Top, ax1Bot - ax1Top);
            lockedAnchorPrice = clickedPrice;
            lockedAnchorIdx = clickedIdx;
            drawOverlay();
          }}
        }}
        touchStartX = null;
        touchStartY = null;
        touchMoved = false;
      }}, {{ passive: true }});

      wrap.addEventListener("keydown", function(e) {{
        if (totalBars <= 0) return;
        if (e.key === "ArrowLeft") {{
          e.preventDefault();
          e.stopPropagation();
          if (e.shiftKey) {{
            triggerStreamlitControl("←平");
          }} else {{
            activeBarIdx = Math.max(0, (activeBarIdx !== null ? activeBarIdx : totalBars - 1) - 1);
            overlayHiddenByClick = false;
            drawOverlay();
          }}
        }} else if (e.key === "ArrowRight") {{
          e.preventDefault();
          e.stopPropagation();
          if (e.shiftKey) {{
            triggerStreamlitControl("平→");
          }} else {{
            activeBarIdx = Math.min(totalBars - 1, (activeBarIdx !== null ? activeBarIdx : totalBars - 1) + 1);
            overlayHiddenByClick = false;
            drawOverlay();
          }}
        }} else if (e.key === "ArrowUp" || e.key === "ArrowDown") {{
          e.preventDefault();
          e.stopPropagation();
          const rect = canvas.getBoundingClientRect();
          const {{ ax1Top, ax1Bot }} = getPlotMetrics(rect.width, rect.height);
          const stepPx = e.shiftKey ? 18 : 6;
          const baseY = activeLineY !== null ? activeLineY : (ax1Top + ax1Bot) / 2;
          activeLineY = Math.max(ax1Top, Math.min(ax1Bot, baseY + (e.key === "ArrowUp" ? -stepPx : stepPx)));
          overlayHiddenByClick = false;
          drawOverlay();
        }} else if (e.key === "r" || e.key === "R") {{
          e.preventDefault();
          e.stopPropagation();
          rulerArmed = true;
          rulerStartIdx = activeBarIdx !== null ? activeBarIdx : (totalBars - 1);
          rulerEndIdx = null;
          rulerPreviewIdx = rulerStartIdx;
          overlayHiddenByClick = false;
          drawOverlay();
        }} else if (e.key === "c" || e.key === "C") {{
          e.preventDefault();
          e.stopPropagation();
          crosshairEnabled = !crosshairEnabled;
          overlayHiddenByClick = false;
          drawOverlay();
        }} else if (e.key === "Escape") {{
          e.preventDefault();
          e.stopPropagation();
          rulerArmed = false;
          rulerStartIdx = null;
          rulerEndIdx = null;
          rulerPreviewIdx = null;
          lockedAnchorPrice = null;
          lockedAnchorIdx = null;
          overlayHiddenByClick = false;
          drawOverlay();
        }}
      }});

      if (window.ResizeObserver) {{
        const ro = new ResizeObserver(function() {{ resizeCanvas(); }});
        ro.observe(wrap);
      }}
      window.addEventListener("resize", resizeCanvas);
      if (img.complete) {{
        resizeCanvas();
      }} else {{
        img.addEventListener("load", resizeCanvas);
      }}
      setTimeout(resizeCanvas, 60);
    }})();
    </script>
    """

    components.html(unified_interactive_html, height=565, scrolling=False)

# =========================================================
# 分頁二：⚡ 9大策略選股
# =========================================================
elif app_mode == "⚡ 9大策略選股":
    st.markdown(
        '<p class="sub-header-14">⚡ 9大策略選股（點擊「立即執行選股」掃描股票池）</p>',
        unsafe_allow_html=True,
    )

    st.session_state.selected_synth_strat = st.selectbox(
        "選擇選股策略", ALL_STRATEGIES, key="synth_strat_select"
    )

    col_run_btn, col_info_txt = st.columns([1.2, 4.8])
    with col_run_btn:
        run_screen = st.button("🚀 立即執行選股", use_container_width=True)
    with col_info_txt:
        st.caption(
            "策略說明：依所選策略掃描股票清單，符合條件者可一鍵跳轉至「個股籌碼圖表」檢視。"
        )

    if run_screen:
        matched_rows = []
        strat_name = st.session_state.selected_synth_strat
        scan_df = stock_df[
            stock_df["代碼"].astype(str).str.strip() != "99991"
        ].head(25)
        prog_bar = st.progress(0, text="正在掃描股票池...")
        total_scan = max(1, len(scan_df))

        for idx_s, (_, s_row) in enumerate(scan_df.iterrows()):
            s_code = _clean_code(s_row["代碼"])
            s_name = str(s_row["名稱"]).strip()
            prog_bar.progress(
                (idx_s + 1) / total_scan,
                text=f"正在分析 [{s_code}] {s_name}...",
            )
            try:
                df_s, big_s, sheep_s, _, _, v_rat_s = get_continuous_stock_df(
                    s_code, target_days=90, period_type="日線"
                )
                if df_s.empty or len(df_s) < 20:
                    continue
                last_r = df_s.iloc[-1]
                prev_r = df_s.iloc[-2]
                c_now = float(last_r["close"])
                c_prev = float(prev_r["close"])
                ma5_now = float(last_r["ma_5"])
                ma10_now = float(last_r["ma_10"])
                ma20_now = float(last_r["ma_20"])
                ma60_now = float(last_r["ma_60"])
                dif_now = float(last_r["macd_dif"])
                dem_now = float(last_r["macd_dem"])
                osc_now = float(last_r["macd_osc"])
                osc_prev = float(prev_r["macd_osc"])
                k_now = float(last_r["kdj_k"])
                d_now = float(last_r["kdj_d"])
                b_chg = (
                    round(float(big_s[-1]) - float(big_s[-2]), 2)
                    if len(big_s) >= 2
                    else 0.0
                )
                high_20_prev = float(df_s["high"].iloc[-21:-1].max())

                hit = False
                reason = ""
                if strat_name == "主力底部吃貨":
                    qt_m = _eval_qt_bottom_accum_metrics(
                        df_s, min_streak=3, min_qt_ratio=1.0
                    )
                    qt_ok = bool(qt_m and qt_m["passed"])
                    hit = (b_chg > 0 and c_now >= ma20_now * 0.97) or qt_ok
                    if qt_ok and b_chg > 0:
                        reason = (
                            f"Q/T連{qt_m['qt_streak']}日墊高且高於5均({qt_m['qt_ratio']:.2f}x)"
                            f"＋大戶週增{b_chg:+.2f}%"
                        )
                    elif qt_ok:
                        reason = (
                            f"Q/T連{qt_m['qt_streak']}日墊高且高於5均({qt_m['qt_ratio']:.2f}x)"
                            f"（5均:{qt_m['qt_ma_now']}）"
                        )
                    else:
                        reason = f"近1週大戶持股 {b_chg:+.2f}%，低檔量縮築底"
                elif strat_name == "突破前高":
                    hit = c_now > high_20_prev and v_rat_s >= 1.1
                    reason = f"收盤 {c_now:.2f} 突破20日高 {high_20_prev:.2f}"
                elif strat_name == "MACD 選股":
                    hit = osc_prev <= 0 and osc_now > 0
                    reason = f"MACD 柱狀翻紅 (OSC: {osc_now:+.2f})"
                elif strat_name == "金剛指標":
                    hit = (
                        bool(last_r["is_buy_signal"])
                        or (k_now > d_now and dif_now > dem_now)
                    )
                    reason = f"KD({k_now:.1f}/{d_now:.1f})與均線多方共振"
                elif strat_name == "均線與MACD篩選":
                    hit = (
                        ma5_now > ma20_now
                        and ma20_now > ma60_now
                        and dif_now > dem_now
                    )
                    reason = "5/20/60均線多頭且 DIF > DEA"
                elif strat_name == "波段買點":
                    hit = bool(last_r["is_buy_signal"]) or (
                        int(last_r["red_days"]) <= 2 and c_now > ma20_now
                    )
                    reason = f"波段紅天數 {int(last_r['red_days'])} 日，站穩20MA"
                elif strat_name == "多空轉折信號":
                    hit = bool(last_r["is_buy_signal"]) or bool(
                        last_r["is_sell_signal"]
                    )
                    reason = "出現波段多空轉折關鍵訊號"
                elif strat_name == "5均線匯集":
                    spread_pct = (
                        abs(ma5_now - ma20_now) / max(0.01, ma20_now) * 100.0
                    )
                    hit = spread_pct <= 3.5 and c_now >= ma10_now
                    reason = f"5MA與20MA乖離僅 {spread_pct:.2f}%，均線糾結待發"
                elif strat_name == "底部量大強漲":
                    hit = (
                        v_rat_s >= 1.5
                        and c_now > c_prev
                        and c_now <= ma60_now * 1.15
                    )
                    reason = f"量比 {v_rat_s:.2f} 倍放量上漲"

                if hit:
                    matched_rows.append({
                        "代碼": s_code,
                        "名稱": s_name,
                        "最新收盤": round(c_now, 2),
                        "單日漲跌%": round(
                            (c_now - c_prev) / max(0.01, c_prev) * 100.0, 2
                        ),
                        "量比": round(v_rat_s, 2),
                        "大戶週變動%": b_chg,
                        "符合理由": reason,
                    })
            except Exception:
                continue

        prog_bar.empty()
        st.session_state.screened_results = matched_rows

    res_list = st.session_state.screened_results
    if res_list:
        st.success(f"共篩選出 {len(res_list)} 檔符合「{st.session_state.selected_synth_strat}」的股票：")
        res_df = pd.DataFrame(res_list)
        st.dataframe(res_df, use_container_width=True, hide_index=True)

        jump_cols = st.columns(min(6, len(res_list)))
        for idx_j, item_j in enumerate(res_list[:6]):
            with jump_cols[idx_j]:
                if st.button(
                    f"📈 {item_j['代碼']} {item_j['名稱']}",
                    key=f"jump_strat_{item_j['代碼']}_{idx_j}",
                    use_container_width=True,
                ):
                    _jump_to_chart_with_code(item_j["代碼"], item_j["名稱"])
    else:
        st.info("目前尚未執行選股或無符合條件標的，請點擊「🚀 立即執行選股」。")

# =========================================================
# 分頁三：📋 大戶總表
# =========================================================
elif app_mode == "📋 大戶總表":
    st.markdown(
        '<p class="sub-header-14">📋 大戶持股總表與神秘金字塔查詢</p>',
        unsafe_allow_html=True,
    )

    df_csv_table = _try_read_csv_with_data()
    if df_csv_table is not None and not df_csv_table.empty:
        st.dataframe(df_csv_table, use_container_width=True, hide_index=True)
    elif os.path.exists(EXCEL_FILENAME):
        try:
            df_xl = pd.read_excel(EXCEL_FILENAME)
            st.dataframe(df_xl, use_container_width=True, hide_index=True)
        except Exception as e:
            st.warning(f"讀取 {EXCEL_FILENAME} 發生錯誤：{e}")
    else:
        st.info("目前無大戶總表檔案，以下顯示股票清單與神秘金字塔連結：")
        quick_df = stock_df.copy()
        quick_df["神秘金字塔"] = quick_df["代碼"].apply(_pyramid_link)
        st.dataframe(quick_df, use_container_width=True, hide_index=True)

# =========================================================
# 分頁四：📊 基本面與圖表
# =========================================================
elif app_mode == "📊 基本面與圖表":
    _is_market_index = str(stock_id).strip() == "99991"

    if _is_market_index:
        st.markdown(
            '<p class="sub-header-14" style="margin-top:0px !important;">📊 大盤企業價值估值線（TWSE 台灣加權指數 99991）</p>',
            unsafe_allow_html=True,
        )

        # 1. 取得加權指數 (^TWII) 歷史行情
        hist_index_raw = fetch_raw_history("99991", "日線", 1200)
        if hist_index_raw:
            df_idx_all = pd.DataFrame(hist_index_raw)
        else:
            d_rng = pd.date_range(end=datetime.today(), periods=600, freq="B")
            p_sim = 22000.0 + np.cumsum(np.random.randn(600) * 120.0)
            df_idx_all = pd.DataFrame({
                "date": [d.strftime("%Y/%m/%d") for d in d_rng],
                "open": p_sim - 60.0,
                "high": p_sim + 110.0,
                "low": p_sim - 110.0,
                "close": p_sim,
                "vol": np.full(600, 3500000.0),
            })

        df_idx_all["close_num"] = pd.to_numeric(df_idx_all["close"], errors="coerce")
        df_idx_all = df_idx_all.dropna(subset=["close_num"]).reset_index(drop=True)

        latest_idx_close = float(df_idx_all["close_num"].iloc[-1]) if not df_idx_all.empty else 23000.0
        latest_idx_date = str(df_idx_all["date"].iloc[-1]) if not df_idx_all.empty else datetime.today().strftime("%Y/%m/%d")

        # 2. 自動查詢 MOPS 稅後淨利狀態（若未取得則保留預設 4.80 兆元，可手動調整）
        mops_status = fetch_mops_market_profit_status()
        default_profit_t = (
            float(mops_status["profit_t"])
            if mops_status.get("profit_t") is not None
            else 4.80
        )

        # 3. 估值參數設定區（預設：本益比 19.6、無風險利率 2.0%、股票風險溢酬 5.6%）
        with st.expander("⚙️ 大盤企業價值估值線參數設定（可即時調整）", expanded=True):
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

        # 4. 計算企業價值估值線（以最新收盤與淨利為基準，建立歷史估值帶）
        ke_rate = max(0.01, (float(rf_rate_pct) + float(erp_rate_pct)) / 100.0)
        implied_ev_t = float(listed_net_profit_t) * (float(market_pe_mult) / 10.0)
        # 基準合理指數水準：結合淨利規模與目標本益比折現因子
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

        # 企業價值估值線（採緩步成長與折現調整之估值中軸線與上下區間帶）
        growth_drift = np.linspace(0.92, 1.00, len(df_v))
        fair_line = base_fair_index * growth_drift
        upper_band = fair_line * (1.0 + ke_rate * 1.8)
        lower_band = fair_line * (1.0 - ke_rate * 1.8)
        extreme_hi = fair_line * (1.0 + ke_rate * 3.0)
        extreme_lo = fair_line * (1.0 - ke_rate * 3.0)

        cur_fair = float(fair_line[-1])
        cur_upper = float(upper_band[-1])
        cur_lower = float(lower_band[-1])
        premium_pct = ((latest_idx_close - cur_fair) / cur_fair * 100.0) if cur_fair > 0 else 0.0

        if latest_idx_close >= float(extreme_hi[-1]):
            val_zone_txt, val_zone_col = "過熱警戒區（高於估值上緣）", "#FF3333"
        elif latest_idx_close >= cur_upper:
            val_zone_txt, val_zone_col = "偏高區間（高於合理估值線）", "#FF9900"
        elif latest_idx_close >= cur_lower:
            val_zone_txt, val_zone_col = "合理估值區間", "#00FFFF"
        else:
            val_zone_txt, val_zone_col = "低估區間（低於合理估值線）", "#00E64D"

        # 5. 摘要指標卡片列
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("加權指數最新收盤", f"{latest_idx_close:,.2f}", f"{premium_pct:+.2f}% vs 估值線")
        m2.metric("企業價值合理估值線", f"{cur_fair:,.0f}", f"PE {market_pe_mult:.1f}倍")
        m3.metric("估值合理上下緣", f"{cur_lower:,.0f} ~ {cur_upper:,.0f}", f"Ke={ke_rate*100:.1f}%")
        m4.metric("推估企業價值規模", f"{implied_ev_t:.2f} 兆", f"淨利 {listed_net_profit_t:.2f} 兆")
        m5.metric("目前估值位置", val_zone_txt.split("（")[0], latest_idx_date)

        # 6. 繪製大盤企業價值估值線圖表
        plt.style.use("dark_background")
        fig_v, ax_v = plt.subplots(figsize=(12.2, 4.1))
        fig_v.patch.set_facecolor("#000000")
        ax_v.set_facecolor("#000000")

        ax_v.fill_between(x_v, extreme_lo, extreme_hi, color="#334155", alpha=0.22, label="估值寬幅帶")
        ax_v.fill_between(x_v, lower_band, upper_band, color="#00FFFF", alpha=0.14, label="合理估值區間")
        ax_v.plot(x_v, extreme_hi, color="#FF4444", linestyle="--", linewidth=0.9, alpha=0.85, label="過熱參考線")
        ax_v.plot(x_v, fair_line, color="#FFFF00", linestyle="-", linewidth=1.6, label="企業價值估值線")
        ax_v.plot(x_v, extreme_lo, color="#00E64D", linestyle="--", linewidth=0.9, alpha=0.85, label="低估參考線")
        ax_v.plot(x_v, idx_closes, color="#FFFFFF", linestyle="-", linewidth=1.45, label="加權指數收盤")

        tick_step = max(1, len(x_v) // 8)
        tick_pos = list(range(0, len(x_v), tick_step))
        if tick_pos and tick_pos[-1] != len(x_v) - 1:
            tick_pos.append(len(x_v) - 1)
        ax_v.set_xticks(tick_pos)
        ax_v.set_xticklabels([idx_dates[i] for i in tick_pos], fontsize=8, color="#E2E8F0")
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
        ax_v.legend(loc="upper left", fontsize=8, facecolor="#0f172a", edgecolor="#475569", ncol=3)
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
        tab4_fund = fetch_stock_fundamentals(stock_id)
        fb_eps4q = _parse_pos_float(
            str(tab4_fund.get("eps_4q_str", "")).replace("元", "")
        )
        fb_q_labels = tab4_fund.get("fb_q_labels", [])
        fb_q_vals = tab4_fund.get("fb_q_vals", [])
        hist_60 = fetch_raw_history(stock_id, "日線", 60)

        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=tab4_fund,
            fb_eps4q=fb_eps4q,
            fb_q_labels=fb_q_labels,
            fb_q_vals=fb_q_vals,
            hist_60=hist_60,
        )
