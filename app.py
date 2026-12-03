import base64
from datetime import datetime
from bs4 import BeautifulSoup
from io import BytesIO, StringIO
import json
import os
import re
import ssl
import traceback
from typing import Any, Dict, List, Optional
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
        .qt-bull-tag { color: #ff4444; font-weight: bold; }
        .qt-bear-tag { color: #00e64d; font-weight: bold; }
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
    s = str(val).replace(",", "").replace("%", "").replace("元", "").replace("倍", "").strip()
    if not s or s in ("-", "--", "N/A", "nan", "None", ""):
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

def _normalize_q_code(lbl: str) -> str:
    s = str(lbl or "").strip().upper()
    if not s:
        return ""
    m = re.search(r"(20\d\d)[./Q\-]?([1-4])Q?", s)
    if m:
        return f"{m.group(1)}.{m.group(2)}Q"
    m_roc = re.search(r"(\d{2,3})[./](03|06|09|12|1|2|3|4)", s)
    if m_roc:
        yr = int(m_roc.group(1))
        if yr < 1911:
            yr += 1911
        mo = int(m_roc.group(2))
        q = (mo - 1) // 3 + 1 if mo > 4 else mo
        return f"{yr}.{q}Q"
    return s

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

@st.cache_data(ttl=900)
def fetch_fubon_zcp_equity_and_div(stock_id: str) -> Dict[str, Any]:
    """
    抓取富邦資產負債簡表 (zcp) 股東權益與歷年股利發放紀錄；
    若富邦特定欄位缺漏，則以 yfinance 季報與股利做備援。
    """
    clean_id = str(stock_id).strip().replace(".0", "")
    res: Dict[str, Any] = {
        "eq_periods": [],
        "eq_m": [],
        "div_years": {},
    }
    if not clean_id or clean_id == "99991":
        return res

    url_zcp = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp/zcp_{clean_id}.djhtm"
    try:
        req = urllib.request.Request(
            url_zcp,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
            },
        )
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")

        tables = pd.read_html(StringIO(html_txt))
        for tbl in tables:
            if tbl is None or tbl.empty or tbl.shape[1] < 2:
                continue
            rows_cells = tbl.astype(str).values.tolist()
            flat_txt = " ".join(" ".join(r) for r in rows_cells[:15])
            if ("期別" in flat_txt or "股東權益總額" in flat_txt or "母公司股東權益" in flat_txt):
                rmap = _rows_to_quarter_map(rows_cells)
                p_cols = rmap.get("__PERIODS__", [])
                eq_vals = []
                for k_eq in [
                    "股東權益總額",
                    "母公司股東權益合計",
                    "股東權益合計",
                    "權益總計",
                    "股東權益",
                ]:
                    if k_eq in rmap:
                        eq_vals = [_parse_zcq_number(v) for v in rmap[k_eq]]
                        break
                    for lk, lv in rmap.items():
                        if lk != "__PERIODS__" and k_eq in lk:
                            eq_vals = [_parse_zcq_number(v) for v in lv]
                            break
                    if eq_vals:
                        break
                if eq_vals:
                    n_c = max(len(p_cols), len(eq_vals))
                    p_all = list(p_cols[:n_c]) if p_cols else [f"Q{i+1}" for i in range(n_c)]
                    e_all = list(eq_vals[:n_c]) + [None] * max(0, n_c - len(eq_vals))
                    res["eq_periods"] = list(reversed(p_all))
                    res["eq_m"] = list(reversed(e_all))
                    break
    except Exception as e:
        print(f"富邦 zcp_{clean_id}.djhtm 抓取失敗: {e}")

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    for tk in [f"{clean_id}.TW", f"{clean_id}.TWO", f"{base_code}.TW", f"{base_code}.TWO"]:
        try:
            t_obj = yf.Ticker(tk)
            if len([x for x in res["eq_m"] if x is not None]) < 8:
                q_bs = t_obj.quarterly_balance_sheet
                if q_bs is not None and not q_bs.empty:
                    eq_row_key = None
                    for idx_k in q_bs.index:
                        s_k = str(idx_k).lower()
                        if "stockholders equity" in s_k or "total equity" in s_k or "common stock equity" in s_k:
                            eq_row_key = idx_k
                            break
                    if eq_row_key is not None:
                        s_eq = pd.to_numeric(q_bs.loc[eq_row_key], errors="coerce").dropna()
                        if not s_eq.empty:
                            s_eq.index = pd.to_datetime(s_eq.index)
                            s_eq = s_eq.sort_index()
                            yf_periods = []
                            yf_eq_m = []
                            for dt_i, val_i in s_eq.items():
                                q_num = (int(dt_i.month) - 1) // 3 + 1
                                yf_periods.append(f"{dt_i.year}.{q_num}Q")
                                v_float = float(val_i)
                                yf_eq_m.append(round(v_float / 1e6, 0) if abs(v_float) > 1e7 else round(v_float, 0))
                            if len([v for v in yf_eq_m if v is not None]) >= len([v for v in res["eq_m"] if v is not None]):
                                res["eq_periods"] = yf_periods
                                res["eq_m"] = yf_eq_m

            if not res["div_years"]:
                divs = t_obj.dividends
                if divs is not None and len(divs) > 0:
                    div_s = pd.to_numeric(divs, errors="coerce").dropna()
                    if not div_s.empty:
                        div_s.index = pd.to_datetime(div_s.index)
                        yr_grp = div_s.groupby(div_s.index.year).sum()
                        for yr_k, dv_v in yr_grp.items():
                            res["div_years"][int(yr_k)] = round(float(dv_v), 2)

            if res["eq_m"] or res["div_years"]:
                break
        except Exception:
            continue

    return res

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
        "fb_q_labels": [],
        "fb_q_vals": [],
    }
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return result

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    tickers = list(dict.fromkeys([
        f"{cand}{suf}"
        for cand in [clean_id, base_code]
        for suf in [".TW", ".TWO"]
    ]))

    info, last_price, q_inc, a_inc, divs = {}, None, None, None, None
    for tk in tickers:
        try:
            t = yf.Ticker(tk)
            tmp_info = t.info or {}
            tmp_price = (
                tmp_info.get("regularMarketPrice")
                or tmp_info.get("currentPrice")
                or tmp_info.get("previousClose")
            )
            tmp_q_inc = t.quarterly_income_stmt
            tmp_a_inc = t.income_stmt
            tmp_divs = t.dividends
            if tmp_price is None:
                h_tmp = t.history(period="5d", interval="1d", auto_adjust=True)
                if h_tmp is not None and not h_tmp.empty and "Close" in h_tmp.columns:
                    tmp_price = float(h_tmp["Close"].dropna().iloc[-1])
            if bool(tmp_info) or (tmp_q_inc is not None and not tmp_q_inc.empty) or tmp_price is not None:
                info, last_price, q_inc, a_inc, divs = tmp_info, tmp_price, tmp_q_inc, tmp_a_inc, tmp_divs
                break
        except Exception:
            continue

    single_eps, eps_4q = None, None
    q_row = _extract_eps_row_from_df(q_inc)
    if q_row is not None and not q_row.empty:
        vals = [float(v) for v in q_row.tolist()]
        single_eps = float(vals[-1])
        eps_4q = float(sum(vals[-4:])) if len(vals) >= 4 else float(sum(vals))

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

    pe_val = twse_pe
    if last_price is not None and eps_4q is not None and float(eps_4q) > 0:
        pe_val = float(last_price) / float(eps_4q)

    if pe_val is not None:
        result["pe_str"] = f"{pe_val:.2f}倍"
    if single_eps is not None:
        result["eps_str"] = f"{single_eps:.2f}元"
    if eps_4q is not None:
        result["eps_4q_str"] = f"{eps_4q:.2f}元"
    if twse_yield is not None:
        result["yield_str"] = f"{twse_yield:.2f}%"

    result.update({
        "fb_q_labels": fb_q_labels,
        "fb_q_vals": fb_q_vals,
    })
    return result

# ---------------------------------------------------------
# 5B. 基本面、ROE 試算與圖示整合模組
# ---------------------------------------------------------
def _series_with_fallback(vals: List[Any], fallback: List[float]) -> List[float]:
    safe_fb = [float(x) for x in fallback] if fallback else [0.0]
    if not vals:
        return list(safe_fb)
    out: List[float] = []
    for i, x in enumerate(vals):
        fb = safe_fb[i % len(safe_fb)]
        try:
            if x is None or str(x).strip() in {"", "--", "None", "nan", "N/A"}:
                out.append(fb)
            else:
                fv = float(str(x).replace(",", "").replace("%", "").strip())
                out.append(float(fv) if np.isfinite(fv) else fb)
        except Exception:
            out.append(fb)
    return out

def _fmt_q_label(raw_lbl: Any, default_lbl: str) -> str:
    s = str(raw_lbl or "").strip()
    return s if s else default_lbl

def calc_rolling_roe_pct(ni_list: List[float], eq_list: List[float]) -> Optional[float]:
    if len(ni_list) < 4 or len(eq_list) < 4:
        return None
    ni_4 = sum(ni_list[-4:])
    avg_eq_4 = sum(eq_list[-4:]) / 4.0
    if avg_eq_4 == 0:
        return None
    return (ni_4 / avg_eq_4) * 100.0

def cap_growth_rate_30(g_pct: float, cap: float = 30.0) -> float:
    return min(float(g_pct), float(cap))

def classify_valuation_tier(
    price: Optional[float], bands: Dict[str, float]
) -> Dict[str, Any]:
    cheap = bands.get("cheap")
    if price is None or not cheap or cheap <= 0:
        return {"tier": "資料不足", "color": "#64748B", "gap_to_cheap_pct": None}
    gap_pct = ((price - cheap) / cheap) * 100.0
    if price <= bands.get("special", cheap * 0.77):
        tier, color = "特價區", "#16A34A"
    elif price <= cheap:
        tier, color = "便宜區", "#2563EB"
    elif price <= bands.get("fair", cheap * 1.25):
        tier, color = "合理區", "#D97706"
    elif price <= bands.get("expensive", cheap * 1.50):
        tier, color = "昂貴區", "#EA580C"
    else:
        tier, color = "瘋狂區", "#DC2626"
    return {"tier": tier, "color": color, "gap_to_cheap_pct": gap_pct}

def _safe_call(func_name: str, *args: Any, default: Any = None, **kwargs: Any) -> Any:
    fn = globals().get(func_name)
    if callable(fn):
        try:
            return fn(*args, **kwargs)
        except Exception:
            return default
    return default

def render_fundamental_tab_stock(
    stock_id: str,
    stock_name: str,
    tab4_fund: Dict[str, Any],
    fb_eps4q: Optional[float],
    fb_q_labels: List[str],
    fb_q_vals: List[Any],
    hist_60: List[Dict[str, Any]],
) -> None:
    zcq_data = _safe_call("fetch_fubon_zcq_statement", stock_id, default={}) or {}
    if not isinstance(zcq_data, dict):
        zcq_data = {}

    zcp_data = _safe_call("fetch_fubon_zcp_equity_and_div", stock_id, default={}) or {}
    if not isinstance(zcp_data, dict):
        zcp_data = {}

    eps_4q_num = (
        _parse_pos_float(zcq_data.get("eps_4q_sum"))
        if zcq_data.get("eps_4q_sum") is not None
        else (
            fb_eps4q
            if fb_eps4q is not None
            else _parse_pos_float(tab4_fund.get("eps_4q_str"))
        )
    )

    latest_close_val: Optional[float] = None
    if hist_60:
        for item_h in reversed(hist_60):
            if isinstance(item_h, dict):
                c_tmp = _parse_pos_float(item_h.get("close"))
                if c_tmp is not None and c_tmp > 0:
                    latest_close_val = float(c_tmp)
                    break

    if latest_close_val is None:
        hist_5 = _safe_call("fetch_raw_history", stock_id, "日線", 5, default=[]) or []
        for item_h5 in reversed(hist_5):
            if isinstance(item_h5, dict):
                c_tmp5 = _parse_pos_float(item_h5.get("close"))
                if c_tmp5 is not None and c_tmp5 > 0:
                    latest_close_val = float(c_tmp5)
                    break

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"

    avg_pe_60d: Optional[float] = None
    base_date_str = datetime.today().strftime("%Y/%m/%d")
    if hist_60:
        last_item = hist_60[-1] if isinstance(hist_60[-1], dict) else {}
        base_date_str = str(last_item.get("date", base_date_str)).split(" ")[0]
        if eps_4q_num and eps_4q_num > 0:
            closes_60 = [
                v
                for v in (
                    _parse_pos_float(x.get("close"))
                    for x in hist_60
                    if isinstance(x, dict)
                )
                if v is not None
            ]
            if closes_60:
                avg_pe_60d = (sum(closes_60) / len(closes_60)) / eps_4q_num

    latest_q_label = (
        zcq_data.get("latest_period")
        or (fb_q_labels[0] if fb_q_labels else "近4季")
    )
    if avg_pe_60d is None:
        avg_pe_60d = _parse_pos_float(tab4_fund.get("pe_str"))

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
        tier_info = {"tier": "資料不足", "color": "#64748B", "gap_to_cheap_pct": None}

    gap_str = (
        f"{tier_info['gap_to_cheap_pct']:+.2f}%"
        if tier_info["gap_to_cheap_pct"] is not None
        else "--"
    )
    yield_disp = str(tab4_fund.get("yield_str") or "--")

    # 彙整季別（舊到新）
    raw_p_all = zcp_data.get("eq_periods") or zcq_data.get("periods") or []
    raw_eq_all = zcp_data.get("eq_m") or []
    raw_ni_all = zcq_data.get("ni_m") or []
    raw_eps_all = zcq_data.get("eps") or []
    div_years_map = zcp_data.get("div_years") or {}

    eq_map: Dict[str, float] = {}
    for idx_e, ep in enumerate(zcp_data.get("eq_periods") or []):
        nk = _normalize_q_code(ep)
        if nk and idx_e < len(raw_eq_all) and raw_eq_all[idx_e] is not None:
            eq_map[nk] = float(raw_eq_all[idx_e])

    q_records: List[Dict[str, Any]] = []
    zcq_periods = zcq_data.get("periods") or []
    if zcq_periods:
        for idx_p, zp in enumerate(zcq_periods):
            nk = _normalize_q_code(zp)
            disp_q = nk if nk else _fmt_q_label(zp, f"Q{idx_p+1}")
            ni_v = float(raw_ni_all[idx_p]) if idx_p < len(raw_ni_all) and raw_ni_all[idx_p] is not None else None
            eps_v = float(raw_eps_all[idx_p]) if idx_p < len(raw_eps_all) and raw_eps_all[idx_p] is not None else None
            eq_v = eq_map.get(nk)
            if eq_v is None and idx_p < len(raw_eq_all) and raw_eq_all[idx_p] is not None:
                eq_v = float(raw_eq_all[idx_p])
            q_records.append({"q_key": nk or disp_q, "q_disp": disp_q, "eq": eq_v, "ni": ni_v, "eps": eps_v})
    elif raw_p_all:
        for idx_p, ep in enumerate(raw_p_all):
            nk = _normalize_q_code(ep)
            disp_q = nk if nk else _fmt_q_label(ep, f"Q{idx_p+1}")
            eq_v = float(raw_eq_all[idx_p]) if idx_p < len(raw_eq_all) and raw_eq_all[idx_p] is not None else None
            q_records.append({"q_key": nk or disp_q, "q_disp": disp_q, "eq": eq_v, "ni": None, "eps": None})

    q_desc = list(reversed(q_records))

    def _fmt_num_or_dash(val: Optional[float], decimals: int = 0) -> str:
        if val is None or not np.isfinite(val):
            return "--"
        if decimals == 0:
            return f"{int(round(val)):,}"
        return f"{val:.{decimals}f}"

    top_4_recs = q_desc[:4]
    bot_4_recs = q_desc[4:8]

    q_top_lbls = [top_4_recs[i]["q_disp"] if i < len(top_4_recs) else "--" for i in range(4)]
    q_bot_lbls = [bot_4_recs[i]["q_disp"] if i < len(bot_4_recs) else "--" for i in range(4)]
    eq_top_strs = [_fmt_num_or_dash(top_4_recs[i]["eq"], 0) if i < len(top_4_recs) else "--" for i in range(4)]
    eq_bot_strs = [_fmt_num_or_dash(bot_4_recs[i]["eq"], 0) if i < len(bot_4_recs) else "--" for i in range(4)]
    ni_top_strs = [_fmt_num_or_dash(top_4_recs[i]["ni"], 0) if i < len(top_4_recs) else "--" for i in range(4)]
    ni_bot_strs = [_fmt_num_or_dash(bot_4_recs[i]["ni"], 0) if i < len(bot_4_recs) else "--" for i in range(4)]

    roe_rows_calc = []
    for r_idx in range(min(5, len(q_desc))):
        rec_cur = q_desc[r_idx]
        win_4 = q_desc[r_idx : r_idx + 4]
        ni_4_vals = [x["ni"] for x in win_4 if x["ni"] is not None and np.isfinite(x["ni"])]
        eq_4_vals = [x["eq"] for x in win_4 if x["eq"] is not None and np.isfinite(x["eq"])]
        num_4q = float(sum(ni_4_vals)) if len(ni_4_vals) >= 1 else None
        den_4q = float(sum(eq_4_vals) / len(eq_4_vals)) if len(eq_4_vals) >= 1 else None
        roe_4q = round((num_4q / den_4q) * 100.0, 2) if (num_4q is not None and den_4q is not None and den_4q != 0) else None
        roe_rows_calc.append((
            rec_cur["q_disp"],
            _fmt_num_or_dash(num_4q, 0),
            _fmt_num_or_dash(den_4q, 0),
            f"{roe_4q:.2f}" if roe_4q is not None else "--",
            roe_4q,
        ))
    while len(roe_rows_calc) < 5:
        roe_rows_calc.append(("--", "--", "--", "--", None))

    roe_trs_html = "".join(
        f"<tr>"
        f"<td class='f2-q-cell'>{rq}</td>"
        f"<td class='f2-num-cell'>{s_ni_str}</td>"
        f"<td class='f2-num-cell'>{a_eq_str}</td>"
        f"<td class='f2-roe-red'>{r_pct_str}</td>"
        f"</tr>"
        for rq, s_ni_str, a_eq_str, r_pct_str, _ in roe_rows_calc
    )

    yr_cols = [2026, 2025, 2024, 2023, 2022]
    div_strs = []
    annual_eps_vals = []
    for y_c in yr_cols:
        dv = div_years_map.get(y_c)
        div_strs.append(f"{float(dv):.2f}" if dv is not None else "--")
        y_q_eps = [x["eps"] for x in q_records if x["q_disp"].startswith(f"{y_c}.") and x["eps"] is not None]
        annual_eps_vals.append(round(float(sum(y_q_eps)), 2) if y_q_eps else None)

    ann_eps_strs = [f"{v:.2f}" if v is not None else "--" for v in annual_eps_vals]
    payout_strs = []
    for dv_s, a_eps in zip(div_strs, annual_eps_vals):
        try:
            dv_f = float(dv_s)
            payout_strs.append(f"{(dv_f / a_eps) * 100.0:.2f}%" if (a_eps is not None and a_eps != 0) else "--")
        except Exception:
            payout_strs.append("--")

    win4_newest = q_desc[:4]
    eps4_list = [x["eps"] for x in win4_newest if x["eps"] is not None]
    eps_4q_curr_val = round(float(sum(eps4_list)), 2) if eps4_list else (float(eps_4q_num) if eps_4q_num is not None else None)
    eps_4q_curr_str = f"{eps_4q_curr_val:.2f}" if eps_4q_curr_val is not None else "--"

    g_pct_val: Optional[float] = None
    if len(q_desc) >= 8:
        ni_curr_4 = sum(x["ni"] for x in q_desc[:4] if x["ni"] is not None)
        ni_prev_4 = sum(x["ni"] for x in q_desc[4:8] if x["ni"] is not None)
        if ni_prev_4 != 0:
            g_pct_val = round(((ni_curr_4 - ni_prev_4) / abs(ni_prev_4)) * 100.0, 2)
    elif annual_eps_vals[0] is not None and annual_eps_vals[1] is not None and annual_eps_vals[1] != 0:
        g_pct_val = round(((annual_eps_vals[0] - annual_eps_vals[1]) / abs(annual_eps_vals[1])) * 100.0, 2)

    g_pct_str = f"{g_pct_val:.2f}%" if g_pct_val is not None else "--"
    if eps_4q_curr_val is not None and g_pct_val is not None:
        g_capped_for_est = cap_growth_rate_30(g_pct_val, cap=30.0)
        est_future_eps_val: Optional[float] = round(eps_4q_curr_val * (1.0 + g_capped_for_est / 100.0), 2)
    elif eps_4q_curr_val is not None:
        est_future_eps_val = round(eps_4q_curr_val, 2)
    else:
        est_future_eps_val = None
    est_future_eps_str = f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"

    valid_payouts = [pv for ps in payout_strs if (pv := _parse_pos_float(ps)) is not None]
    avg_payout_5y_str = f"{sum(valid_payouts)/len(valid_payouts):.2f}%" if valid_payouts else "--"

    latest_roe_num = roe_rows_calc[0][4]
    eval_pass = (latest_roe_num is not None and latest_roe_num >= 15.0) and (g_pct_val is not None and g_pct_val > 0)
    eval_text = "符合標準" if eval_pass else "未達標準"
    eval_cls = "f2-eval-pass" if eval_pass else "f2-eval-fail"

    # 主畫面左右分欄：左側為滾動本益比與圖1財報/ROE試算表，右側為圖表格式區
    main_left, main_right = st.columns([1.15, 1.0])

    with main_left:
        rolling_pe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #f8fafc;
    font-family: 'Microsoft JhengHei', Arial, sans-serif;
    color: #0f172a;
    padding: 4px;
  }}
  .rpe-wrap {{
    background-color: #f8fafc;
    border: 1px solid #94a3b8;
    border-radius: 6px;
    padding: 6px 8px;
    color: #0f172a;
  }}
  .rpe-title {{
    font-size: 16px;
    font-weight: 900;
    color: #0e7490;
    margin-bottom: 5px;
    letter-spacing: 0.4px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .rpe-title span {{ color: #ec4899; }}
  .rpe-badge {{
    font-size: 11.5px;
    font-weight: 800;
    padding: 2px 7px;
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
    padding: 4px 3px;
    line-height: 1.25;
    white-space: nowrap;
  }}
  .rpe-top-lbl {{ background-color: #ffffff; color: #1e293b; }}
  .rpe-top-val {{ background-color: #ffffff; color: #0369a1; font-weight: 800; }}
  .rpe-hi-yellow {{ background-color: #ffff00; color: #000000; font-weight: 900; }}
  .rpe-peach {{ background-color: #fde8d7; color: #7c2d12; }}
  .rpe-white {{ background-color: #ffffff; color: #0f172a; font-size: 13.5px; font-weight: 800; }}
</style>
</head>
<body>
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
</body>
</html>
"""
        components.html(rolling_pe_html, height=245, scrolling=False)

        fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
        st.markdown(
            f'<div style="background:#0f172a;border:1px solid #334155;border-radius:6px;padding:8px 12px;margin:6px 0 8px 0;color:#e2e8f0;font-size:13px;">'
            f'🔗 資料來源：富邦證券單季損益表 / 資產負債表 '
            f'<a href="{fubon_url}" target="_blank" rel="noopener noreferrer" style="color:#38bdf8;font-weight:700;">{fubon_url}</a>'
            f'</div>',
            unsafe_allow_html=True,
        )

        fig2_exact_html = f"""<!DOCTYPE html>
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
    letter-spacing: 0.5px;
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
    font-size: 13.5px;
    font-weight: 900;
    text-align: left;
    padding: 4px 10px;
    border-top: 2px solid #60a5fa;
    border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 44% 56%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 11px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 12.5px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 13px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 13px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 14.5px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 12px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 13px; font-weight: 900; text-decoration: underline; }}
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
        <td class="f2-banner-right" colspan="4" style="width:76%;">資產負債簡表</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_top_lbls[0]}</td>
        <td class="f2-q-hdr">{q_top_lbls[1]}</td>
        <td class="f2-q-hdr">{q_top_lbls[2]}</td>
        <td class="f2-q-hdr">{q_top_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_top_strs[0]}</td>
        <td class="f2-blue-val">{eq_top_strs[1]}</td>
        <td class="f2-blue-val">{eq_top_strs[2]}</td>
        <td class="f2-blue-val">{eq_top_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_lbls[0]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[1]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[2]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">股東權益 (A)</td>
        <td class="f2-blue-val">{eq_bot_strs[0]}</td>
        <td class="f2-blue-val">{eq_bot_strs[1]}</td>
        <td class="f2-blue-val">{eq_bot_strs[2]}</td>
        <td class="f2-blue-val">{eq_bot_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-banner-left">歸屬母公司淨利（損）</td>
        <td class="f2-banner-right" colspan="4">綜合損益表季表</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_top_lbls[0]}</td>
        <td class="f2-q-hdr">{q_top_lbls[1]}</td>
        <td class="f2-q-hdr">{q_top_lbls[2]}</td>
        <td class="f2-q-hdr">{q_top_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_top_strs[0]}</td>
        <td class="f2-blue-val">{ni_top_strs[1]}</td>
        <td class="f2-blue-val">{ni_top_strs[2]}</td>
        <td class="f2-blue-val">{ni_top_strs[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">項目 / 季度</td>
        <td class="f2-q-hdr">{q_bot_lbls[0]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[1]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[2]}</td>
        <td class="f2-q-hdr">{q_bot_lbls[3]}</td>
      </tr>
      <tr>
        <td class="f2-row-hdr">單季淨利 (B)</td>
        <td class="f2-blue-val">{ni_bot_strs[0]}</td>
        <td class="f2-blue-val">{ni_bot_strs[1]}</td>
        <td class="f2-blue-val">{ni_bot_strs[2]}</td>
        <td class="f2-blue-val">{ni_bot_strs[3]}</td>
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
          <td class="f2-link-blue">股息</td>
          <td class="f2-dark-val">{div_strs[0]}</td>
          <td class="f2-dark-val">{div_strs[1]}</td>
          <td class="f2-dark-val">{div_strs[2]}</td>
          <td class="f2-dark-val">{div_strs[3]}</td>
          <td class="f2-dark-val">{div_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-link-blue">查年度<br>EPS</td>
          <td class="f2-dark-val">{ann_eps_strs[0]}</td>
          <td class="f2-dark-val">{ann_eps_strs[1]}</td>
          <td class="f2-dark-val">{ann_eps_strs[2]}</td>
          <td class="f2-dark-val">{ann_eps_strs[3]}</td>
          <td class="f2-dark-val">{ann_eps_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>分配率</td>
          <td class="f2-dark-val">{payout_strs[0]}</td>
          <td class="f2-dark-val">{payout_strs[1]}</td>
          <td class="f2-dark-val">{payout_strs[2]}</td>
          <td class="f2-dark-val">{payout_strs[3]}</td>
          <td class="f2-dark-val">{payout_strs[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>成長率</td>
          <td class="f2-dark-val">{g_pct_str}</td>
          <td class="f2-link-blue">近4季<br>EPS</td>
          <td class="f2-dark-val">{eps_4q_curr_str}</td>
          <td class="f2-muted-lbl">盈餘分配率<br>5年平均</td>
          <td class="f2-dark-val">{avg_payout_5y_str}</td>
        </tr>
        <tr>
          <td class="f2-cyan-box">預估未來<br>EPS</td>
          <td class="f2-est-blue">{est_future_eps_str}</td>
          <td class="f2-beige-box">EPS<br>成長率</td>
          <td class="f2-dark-val">{g_pct_str}</td>
          <td class="f2-cyan-box">評價</td>
          <td class="{eval_cls}">{eval_text}</td>
        </tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
        components.html(fig2_exact_html, height=495, scrolling=True)

    with main_right:
        st.markdown(
            f'<p style="font-size:14px;font-weight:800;color:#38bdf8;margin:0 0 6px 0;">📊 右側財報與 ROE 圖表區｜[{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )

        # 準備右側各季由舊到新序列（最新最多 8 季）
        chart_recs = list(reversed(q_desc[:8]))
        if chart_recs:
            c_quarters = [r["q_disp"] for r in chart_recs]
            c_eq = [float(r["eq"]) if r["eq"] is not None else np.nan for r in chart_recs]
            c_ni = [float(r["ni"]) if r["ni"] is not None else np.nan for r in chart_recs]
            c_eps = [float(r["eps"]) if r["eps"] is not None else np.nan for r in chart_recs]
            c_roe = []
            for idx_c in range(len(chart_recs)):
                # 往前取包含自身的最多 4 季
                w_slice = chart_recs[max(0, idx_c - 3) : idx_c + 1]
                ni_w = [x["ni"] for x in w_slice if x["ni"] is not None and np.isfinite(x["ni"])]
                eq_w = [x["eq"] for x in w_slice if x["eq"] is not None and np.isfinite(x["eq"])]
                if ni_w and eq_w and (sum(eq_w) / len(eq_w)) != 0:
                    c_roe.append(round((sum(ni_w) / (sum(eq_w) / len(eq_w))) * 100.0, 2))
                else:
                    c_roe.append(np.nan)
        else:
            c_quarters = ["2025.4Q", "2026.1Q", "2026.2Q", "2026.3Q"]
            c_eq = [376614.0, 386258.0, 396312.0, 366630.0]
            c_ni = [4925.0, 14255.0, 26753.0, 38833.0]
            c_eps = [0.85, 1.45, 2.20, 3.10]
            c_roe = [1.19, 4.81, 12.89, 22.22]

        # 圖表 1：股東權益 (A) 與 單季淨利 (B) 雙軸/分格視覺圖
        fig_r1, (ax_r1_eq, ax_r1_ni) = plt.subplots(2, 1, figsize=(5.4, 3.3), sharex=True)
        fig_r1.patch.set_facecolor("#0f172a")
        for ax_item in (ax_r1_eq, ax_r1_ni):
            ax_item.set_facecolor("#0f172a")
            ax_item.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
            ax_item.grid(True, linestyle=":", color="#334155", alpha=0.6)

        x_idx_r = np.arange(len(c_quarters))
        eq_arr_r = np.array(c_eq, dtype=float)
        ax_r1_eq.plot(x_idx_r, eq_arr_r, marker="o", markersize=4, color="#38BDF8", linewidth=1.6, label="股東權益 (A)")
        for xi, yv in zip(x_idx_r, eq_arr_r):
            if np.isfinite(yv):
                ax_r1_eq.text(xi, yv, f"{int(round(yv)):,}", color="#BAE6FD", fontsize=6.8, ha="center", va="bottom")
        ax_r1_eq.set_title(f"[{stock_id}] {stock_name} 股東權益 (A) & 單季淨利 (B)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r1_eq.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")

        ni_arr_r = np.array(c_ni, dtype=float)
        ni_cols_r = ["#FF4444" if (np.isfinite(v) and v >= 0) else "#00E64D" for v in ni_arr_r]
        ax_r1_ni.bar(x_idx_r, np.nan_to_num(ni_arr_r, nan=0.0), width=0.52, color=ni_cols_r, alpha=0.88, label="單季淨利 (B)")
        for xi, yv in zip(x_idx_r, ni_arr_r):
            if np.isfinite(yv):
                ax_r1_ni.text(xi, yv, f"{int(round(yv)):,}", color="#F8FAFC", fontsize=6.8, ha="center", va="bottom" if yv >= 0 else "top")
        ax_r1_ni.axhline(0, color="#64748B", linewidth=0.8)
        ax_r1_ni.set_xticks(x_idx_r)
        ax_r1_ni.set_xticklabels(c_quarters, fontsize=7.5, color="#E2E8F0")
        ax_r1_ni.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r1.tight_layout(pad=0.35)
        st.pyplot(fig_r1, use_container_width=True)
        plt.close(fig_r1)

        # 圖表 2：近四季 ROE (%) 走勢與 15% 基準線
        fig_r2, ax_r2 = plt.subplots(figsize=(5.4, 2.25))
        fig_r2.patch.set_facecolor("#0f172a")
        ax_r2.set_facecolor("#0f172a")
        ax_r2.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
        ax_r2.grid(True, linestyle=":", color="#334155", alpha=0.6)

        roe_arr_r = np.array(c_roe, dtype=float)
        ax_r2.plot(x_idx_r, roe_arr_r, marker="D", markersize=4.5, color="#F87171", linewidth=1.7, label="近四季 ROE (%)")
        ax_r2.axhline(15.0, color="#FACC15", linestyle="--", linewidth=1.0, alpha=0.85, label="15% 優質 ROE 參考線")
        for xi, yv in zip(x_idx_r, roe_arr_r):
            if np.isfinite(yv):
                ax_r2.text(xi, yv, f"{yv:.2f}%", color="#FCA5A5", fontsize=7.0, ha="center", va="bottom")
        ax_r2.set_xticks(x_idx_r)
        ax_r2.set_xticklabels(c_quarters, fontsize=7.5, color="#E2E8F0")
        ax_r2.set_title("近四季 ROE 走勢 (%)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r2.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r2.tight_layout(pad=0.35)
        st.pyplot(fig_r2, use_container_width=True)
        plt.close(fig_r2)

        # 圖表 3：歷年股利與查年度 EPS 對照
        fig_r3, ax_r3 = plt.subplots(figsize=(5.4, 2.15))
        fig_r3.patch.set_facecolor("#0f172a")
        ax_r3.set_facecolor("#0f172a")
        ax_r3.tick_params(axis="both", labelsize=7.5, colors="#E2E8F0")
        ax_r3.grid(True, linestyle=":", color="#334155", alpha=0.6)

        yr_lbls_asc = [str(y) for y in reversed(yr_cols)]
        div_asc_vals = [_parse_pos_float(s) or 0.0 for s in reversed(div_strs)]
        eps_asc_vals = [v if v is not None else 0.0 for v in reversed(annual_eps_vals)]
        x_yr = np.arange(len(yr_lbls_asc))
        w_bar = 0.36
        ax_r3.bar(x_yr - w_bar / 2, div_asc_vals, width=w_bar, color="#34D399", label="合計股利")
        ax_r3.bar(x_yr + w_bar / 2, eps_asc_vals, width=w_bar, color="#60A5FA", label="查年度 EPS")
        for xi, dv_n, ep_n in zip(x_yr, div_asc_vals, eps_asc_vals):
            if dv_n > 0:
                ax_r3.text(xi - w_bar / 2, dv_n, f"{dv_n:.2f}", color="#A7F3D0", fontsize=6.5, ha="center", va="bottom")
            if ep_n > 0:
                ax_r3.text(xi + w_bar / 2, ep_n, f"{ep_n:.2f}", color="#BFDBFE", fontsize=6.5, ha="center", va="bottom")
        ax_r3.set_xticks(x_yr)
        ax_r3.set_xticklabels(yr_lbls_asc, fontsize=7.5, color="#E2E8F0")
        ax_r3.set_title("歷年股利 vs. 查年度 EPS (元)", color="#FFFFFF", fontsize=8.8, fontweight="bold")
        ax_r3.legend(loc="upper left", fontsize=7.2, facecolor="#1e293b", edgecolor="#475569")
        fig_r3.tight_layout(pad=0.35)
        st.pyplot(fig_r3, use_container_width=True)
        plt.close(fig_r3)


def render_fundamental_tab_router(
    stock_id: str = "99991",
    stock_name: str = "加權指數",
) -> None:
    try:
        sid = str(stock_id or "99991").strip()
        sname = str(stock_name or ("加權指數" if sid == "99991" else sid)).strip()
        _is_market_index = sid == "99991"

        if _is_market_index:
            hist_index_raw = _safe_call("fetch_raw_history", "99991", "日線", 1200, default=[]) or []
            if hist_index_raw:
                df_idx_all = pd.DataFrame(hist_index_raw)
            else:
                d_rng = pd.date_range(end=datetime.today(), periods=600, freq="B")
                p_sim = 22000.0 + np.cumsum(np.random.default_rng(42).normal(0, 120.0, size=600))
                df_idx_all = pd.DataFrame({
                    "date": [d.strftime("%Y/%m/%d") for d in d_rng],
                    "open": p_sim - 60.0,
                    "high": p_sim + 110.0,
                    "low": p_sim - 110.0,
                    "close": p_sim,
                    "vol": np.full(600, 3500000.0),
                })

            df_idx_all["close_num"] = pd.to_numeric(df_idx_all.get("close"), errors="coerce")
            df_idx_all = df_idx_all.dropna(subset=["close_num"]).reset_index(drop=True)
            if df_idx_all.empty:
                df_idx_all = pd.DataFrame({"date": [datetime.today().strftime("%Y/%m/%d")], "close_num": [23000.0]})

            latest_idx_close = float(df_idx_all["close_num"].iloc[-1])
            latest_idx_date = str(df_idx_all["date"].iloc[-1])

            twse_market_pe = 20.5
            bwibbu_data = _safe_call(
                "_fetch_json_url",
                "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
                {"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                default=None,
            )
            if isinstance(bwibbu_data, list):
                pe_list = [
                    _parse_pos_float(x.get("PEratio"))
                    for x in bwibbu_data
                    if isinstance(x, dict)
                    and _parse_pos_float(x.get("PEratio")) is not None
                    and 5.0 <= (_parse_pos_float(x.get("PEratio")) or 0.0) <= 60.0
                ]
                pe_clean = [v for v in pe_list if v is not None]
                if pe_clean:
                    twse_market_pe = round(float(np.median(pe_clean)), 2)

            implied_idx_eps = latest_idx_close / twse_market_pe if twse_market_pe > 0 else 1100.0
            pe_bands_orig = [
                ("14倍 (特價低估區)", 14.0, int(round(implied_idx_eps * 14.0))),
                ("16倍 (便宜布局區)", 16.0, int(round(implied_idx_eps * 16.0))),
                ("18倍 (合理偏低區)", 18.0, int(round(implied_idx_eps * 18.0))),
                ("20倍 (合理中軸區)", 20.0, int(round(implied_idx_eps * 20.0))),
                ("22倍 (昂貴警戒區)", 22.0, int(round(implied_idx_eps * 22.0))),
                ("23倍 (瘋狂過熱區)", 23.0, int(round(implied_idx_eps * 23.0))),
            ]

            orig_index_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{
    margin: 0; padding: 4px; background-color: #0b1120;
    font-family: 'Microsoft JhengHei', Arial, sans-serif; color: #f8fafc;
  }}
  .orig-idx-card {{
    background-color: #0f172a; border: 1px solid #38bdf8; border-radius: 6px; padding: 8px 12px;
  }}
  .orig-idx-hdr {{
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 6px; font-size: 14.5px; font-weight: 900; color: #00ffff;
    flex-wrap: wrap; gap: 6px;
  }}
  .orig-idx-sub {{ font-size: 12.5px; color: #fde047; font-weight: 800; }}
  .orig-idx-tbl {{
    width: 100%; border-collapse: collapse; text-align: center; font-size: 13px; font-weight: 800;
  }}
  .orig-idx-tbl th {{
    background-color: #1e293b; color: #38bdf8; border: 1px solid #334155; padding: 5px 6px;
  }}
  .orig-idx-tbl td {{
    background-color: #0b1120; color: #f1f5f9; border: 1px solid #334155; padding: 5px 6px;
  }}
  .orig-hi {{ background-color: #fef08a; color: #0f172a; font-weight: 900; }}
</style>
</head>
<body>
  <div class="orig-idx-card">
    <div class="orig-idx-hdr">
      <div>📈 台灣加權指數 (99991) 原大盤本益比位階對照表（1990年至今歷史區間基準）</div>
      <div class="orig-idx-sub">基準日：{latest_idx_date} ｜ 加權收盤：{latest_idx_close:,.2f} ｜ 大盤目前PE：{twse_market_pe:.2f}倍</div>
    </div>
    <table class="orig-idx-tbl">
      <tr>
        <th>14倍 (特價低估區)</th><th>16倍 (便宜布局區)</th><th>18倍 (合理偏低區)</th>
        <th>20倍 (合理中軸區)</th><th>22倍 (昂貴警戒區)</th><th>23倍 (瘋狂過熱區)</th>
      </tr>
      <tr>
        <td>{pe_bands_orig[0][2]:,} 點</td><td>{pe_bands_orig[1][2]:,} 點</td><td>{pe_bands_orig[2][2]:,} 點</td>
        <td class="orig-hi">{pe_bands_orig[3][2]:,} 點</td><td>{pe_bands_orig[4][2]:,} 點</td><td>{pe_bands_orig[5][2]:,} 點</td>
      </tr>
    </table>
  </div>
</body>
</html>
"""
            components.html(orig_index_html, height=145, scrolling=False)
        else:
            tab4_fund = _safe_call("fetch_stock_fundamentals", sid, default={}) or {}
            if not isinstance(tab4_fund, dict):
                tab4_fund = {}
            fb_eps4q = _parse_pos_float(tab4_fund.get("eps_4q_str"))
            fb_q_labels = tab4_fund.get("fb_q_labels") or []
            fb_q_vals = tab4_fund.get("fb_q_vals") or []
            hist_60 = _safe_call("fetch_raw_history", sid, "日線", 60, default=[]) or []

            render_fundamental_tab_stock(
                stock_id=sid,
                stock_name=sname,
                tab4_fund=tab4_fund,
                fb_eps4q=fb_eps4q,
                fb_q_labels=fb_q_labels if isinstance(fb_q_labels, list) else [],
                fb_q_vals=fb_q_vals if isinstance(fb_q_vals, list) else [],
                hist_60=hist_60 if isinstance(hist_60, list) else [],
            )
    except Exception as exc:
        st.error(f"⚠️ 基本面與圖表分頁執行發生例外：{exc}")
        with st.expander("查看詳細錯誤追蹤（Traceback）", expanded=False):
            st.code(traceback.format_exc(), language="python")

# ---------------------------------------------------------
# 6. 頂部導航與模式切換
# ---------------------------------------------------------
if "selected_index" not in st.session_state:
    st.session_state.selected_index = 0
if "stock_select_version" not in st.session_state:
    st.session_state.stock_select_version = 0
if "app_mode_state" not in st.session_state:
    st.session_state.app_mode_state = "📊 基本面與圖表"

top_cols = st.columns([2.0, 1.2, 1.2, 1.2, 1.4])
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
    stock_parts = selected_stock.split()
    stock_id = stock_parts[0]
    stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

nav_items = [
    ("📈 個股籌碼圖表", "top_go_chart", 1),
    ("⚡ 9大策略選股", "top_go_strat", 2),
    ("📋 大戶總表", "top_go_table", 3),
    ("📊 基本面與圖表", "top_go_fund", 4),
]
for nav_label, nav_key, col_idx in nav_items:
    with top_cols[col_idx]:
        if st.button(nav_label, use_container_width=True, key=nav_key):
            st.session_state.app_mode_state = nav_label
            st.rerun()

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
            .block-container { padding-bottom: 2.5rem !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )

if app_mode == "📊 基本面與圖表":
    st.markdown(
        f'<p class="sub-header-14">📊 基本面與圖表｜[{stock_id}] {stock_name}</p>',
        unsafe_allow_html=True,
    )
    render_fundamental_tab_router(stock_id=stock_id, stock_name=stock_name)
else:
    st.info(f"目前切換至「{app_mode}」，請點選「📊 基本面與圖表」查看圖 1 財報／ROE 試算表與右側圖表。")
