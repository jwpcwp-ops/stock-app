import base64
import glob
import json
import os
import re
import ssl
import urllib.request
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path

import certifi
import matplotlib.font_manager as fm
import matplotlib.patheffects as path_effects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
import urllib3
import yfinance as yf
from bs4 import BeautifulSoup

try:
    from goto_bridge import consume_goto_code
except Exception:
    def consume_goto_code():
        return ""

try:
    from render_fundamental_tab_stock import render_fundamental_tab_stock as _external_render_fundamental_tab_stock
except Exception:
    _external_render_fundamental_tab_stock = None

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------------------------------------------------
# 1. 頁面基本設定與常數定義 (極致滿版佈局)
# ---------------------------------------------------------
st.set_page_config(
    page_title="查詢籌碼系統",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_goto_code = consume_goto_code()
_target_code = _goto_code or str(st.query_params.get("stock", "") or "").strip()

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
QT_SPIKE_RATIO = 1.45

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

FEIHU_BAR_STEPS = [50, 100, 150, 200, 250, 300, 500, 900]
MINUTE_PERIOD_LABELS = {"5分", "5分鐘", "10分", "10分鐘", "15分", "15分鐘", "30分", "30分鐘", "60分", "60分鐘"}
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
FUND_VAL_CSV_REL_PARTS = ("股票應用程式", "資料", "基本面與估價總表.csv")
MARKET_VAL_CSV_REL_PARTS = ("data", "大盤估值基準.csv")

# ---------------------------------------------------------
# 2. 注入自訂 CSS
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
        .sub-header-14 {
            font-size: 16px !important;
            font-weight: bold !important;
            color: #ffffff !important;
            margin-top: 8px !important;
            margin-bottom: 10px !important;
            padding: 4px 2px !important;
            line-height: 1.5 !important;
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
        .qt-guide-title { color: #ffff00; font-weight: bold; font-size: 13px; margin-bottom: 4px; }
        .qt-bull-tag { color: #ff4444; font-weight: bold; }
        .qt-bear-tag { color: #00e64d; font-weight: bold; }
        .fubon-src-box {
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
        }
        .fubon-src-box a { color: #38bdf8; font-weight: 700; text-decoration: underline; word-break: break-all; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# 3. 字型與通用輔助函式
# ---------------------------------------------------------
FONT_PATH = "NotoSansTC-Regular.ttf"
if not os.path.exists(FONT_PATH):
    try:
        urllib.request.urlretrieve(
            "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanstc/NotoSansTC%5Bwght%5D.ttf",
            FONT_PATH,
        )
    except Exception:
        pass

if os.path.exists(FONT_PATH):
    fm.fontManager.addfont(FONT_PATH)
    plt.rcParams["font.family"] = fm.FontProperties(fname=FONT_PATH).get_name()
else:
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Arial Unicode MS", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False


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
        headers=headers or {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json, text/plain, */*"},
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_build_ssl_context()) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _normalize_yf_df_index(df_in):
    if df_in is None or df_in.empty:
        return df_in
    out = df_in.copy()
    if hasattr(out.index, "tz") and out.index.tz is not None:
        out.index = out.index.tz_convert("Asia/Taipei").tz_localize(None)
    else:
        out.index = pd.to_datetime(out.index).tz_localize(None)
    return out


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
    is_paren_neg = s.startswith("(") and s.endswith(")")
    if is_paren_neg:
        s = s[1:-1].strip()
    s = s.replace("%", "").replace("％", "").replace(",", "").replace("，", "").replace("−", "-").replace("－", "-").replace("＋", "+").strip()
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
    s = re.sub(r"\.0+$", "", str(val).strip()).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def cap_growth_rate_30(growth_pct, cap=30.0):
    if growth_pct is None or not np.isfinite(growth_pct):
        return 0.0
    return float(min(float(growth_pct), float(cap)))


def classify_valuation_tier(current_price, tiers):
    if current_price is None or current_price <= 0:
        return {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
    sp, ch, fa, ex, cr = tiers.get("special"), tiers.get("cheap"), tiers.get("fair"), tiers.get("expensive"), tiers.get("crazy")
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
    gap_cheap = round(((current_price - ch) / ch) * 100.0, 2) if (ch is not None and ch > 0) else None
    return {"tier": tier, "color": color, "gap_to_cheap_pct": gap_cheap}


def _series_with_fallback(vals, fallback_vals):
    if vals and any(v is not None and np.isfinite(v) for v in vals):
        return [float(v) if (v is not None and np.isfinite(v)) else 0.0 for v in vals]
    return [float(v) for v in fallback_vals]


# ---------------------------------------------------------
# 4. 股票清單與導航輔助
# ---------------------------------------------------------
@st.cache_data
def load_stock_list():
    for cand_path in ["StockIDs.xlsx", os.path.join("D:\2026Q1\下載網站\代碼設置", "StockIDs.xlsx")]:
        if os.path.exists(cand_path):
            try:
                df = pd.read_excel(cand_path, sheet_name="StockIDs", dtype={"代碼": str})
                df["代碼"] = df["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
                options = (df["代碼"] + " " + df["名稱"].astype(str)).tolist()
                return options, df
            except Exception:
                pass
    default_data = pd.DataFrame({
        "代碼": ["99991", "1477", "2428", "6669"],
        "名稱": ["加權指數", "聚陽", "興勤", "緯穎"],
    })
    return (default_data["代碼"] + " " + default_data["名稱"]).tolist(), default_data


stock_options, stock_df = load_stock_list()
ID_TO_NAME = dict(zip(stock_df["代碼"].astype(str).str.strip().str.zfill(4), stock_df["名稱"].astype(str).str.strip()))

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
    st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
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
        return (
            [float(x.get("big", 0.0)) for x in series],
            [float(x.get("retail", 0.0)) for x in series],
            [str(x.get("date", "")) for x in series],
        )
    return (
        [float(x) for x in cache_item.get("big_holder", [])],
        [float(x) for x in cache_item.get("sheep_holder", [])],
        [str(x) for x in cache_item.get("w_dates", [])],
    )


def get_holder_series_for_stock(stock_id, n_periods, cache_dict=None):
    if cache_dict is None:
        cache_dict = load_local_cache_cached()
    clean_id = str(stock_id).strip().replace(".0", "")
    matched_key = next((k for k in _code_candidates(clean_id) if k in cache_dict), None)
    if matched_key is not None:
        b_arr, s_arr, w_dates = extract_tdcc_arrays(cache_dict[matched_key])
        if len(b_arr) > 0 and len(s_arr) > 0:
            if len(b_arr) >= n_periods:
                return np.array(b_arr[-n_periods:], dtype=float), np.array(s_arr[-n_periods:], dtype=float), w_dates[-n_periods:], True
            pad_len = n_periods - len(b_arr)
            return (
                np.concatenate([np.full(pad_len, b_arr[0]), np.array(b_arr)]),
                np.concatenate([np.full(pad_len, s_arr[0]), np.array(s_arr)]),
                w_dates,
                True,
            )
    rng = np.random.default_rng(int(clean_id) if clean_id.isdigit() else 42)
    big_h = np.clip(48.0 + np.cumsum(rng.normal(0.0, 0.5, size=max(1, n_periods))), 20.0, 85.0)
    sheep_h = np.clip(95.0 - big_h + rng.normal(0.0, 0.8, size=max(1, n_periods)), 15.0, 145.0)
    w_dates = pd.date_range(end=datetime.today(), periods=max(1, n_periods), freq="W").strftime("%Y-%m-%d").tolist()
    return big_h, sheep_h, w_dates, False


def _aggregate_minute_bars(df_src, group_size=2):
    if df_src is None or df_src.empty or group_size <= 1:
        return df_src
    rows = []
    for start_i in range(0, len(df_src), group_size):
        chunk = df_src.iloc[start_i : start_i + group_size]
        if not chunk.empty:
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
        "5分": ("5m", "60d", 1, fetch_len), "5分鐘": ("5m", "60d", 1, fetch_len),
        "10分": ("5m", "60d", 2, fetch_len * 2 + 4), "10分鐘": ("5m", "60d", 2, fetch_len * 2 + 4),
        "15分": ("15m", "60d", 1, fetch_len), "15分鐘": ("15m", "60d", 1, fetch_len),
        "30分": ("30m", "60d", 1, fetch_len), "30分鐘": ("30m", "60d", 1, fetch_len),
        "60分": ("60m", "120d", 1, fetch_len), "60分鐘": ("60m", "120d", 1, fetch_len),
        "週線": ("1wk", "max", 1, fetch_len), "周": ("1wk", "max", 1, fetch_len),
        "月線": ("1mo", "max", 1, fetch_len),
    }
    return period_map.get(period_type, ("1d", "5y" if fetch_len > 350 else "3y", 1, fetch_len))


@st.cache_data(ttl=300)
def fetch_raw_history(stock_id, period_type, fetch_len):
    df_yf = pd.DataFrame()
    tickers_to_try = ["^TWII"] if stock_id == "99991" else [f"{stock_id}.TW", f"{stock_id}.TWO"]
    yf_interval, yf_period, agg_factor, raw_fetch_len = _period_yf_params(period_type, fetch_len)
    for ticker in tickers_to_try:
        try:
            temp_df = yf.Ticker(ticker).history(period=yf_period, interval=yf_interval, auto_adjust=True)
            if not temp_df.empty and "Close" in temp_df.columns:
                df_yf = _normalize_yf_df_index(temp_df)
                break
        except Exception:
            continue
    if df_yf.empty:
        return []
    df_yf = df_yf.dropna(subset=["Close"])
    df_src = df_yf.tail(raw_fetch_len).copy()
    df_k = _aggregate_minute_bars(df_src, group_size=agg_factor).tail(fetch_len) if agg_factor > 1 else df_src.tail(fetch_len).copy()
    records = []
    date_fmt = "%Y/%m/%d %H:%M" if period_type in MINUTE_PERIOD_LABELS else "%Y/%m/%d"
    for idx, row in df_k.iterrows():
        o_val, h_val, l_val, c_val = float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])
        if o_val == c_val and h_val != l_val:
            o_val = l_val if c_val > l_val else h_val
        records.append({
            "date": idx.strftime(date_fmt), "open": o_val, "high": h_val, "low": l_val, "close": c_val,
            "vol": float(row["Volume"]) / 1000 if "Volume" in row else 0.0, "tx_count": np.nan,
        })
    return records


def _extract_eps_row_from_df(df_stmt):
    if df_stmt is None or not isinstance(df_stmt, pd.DataFrame) or df_stmt.empty:
        return None
    for idx_item in df_stmt.index:
        if "eps" in str(idx_item).lower() or "earning per share" in str(idx_item).lower():
            row_s = pd.to_numeric(df_stmt.loc[idx_item], errors="coerce").dropna()
            if not row_s.empty:
                try:
                    row_s.index = pd.to_datetime(row_s.index)
                    row_s = row_s.sort_index()
                except Exception:
                    pass
                return row_s
    return None


def _fetch_twse_pe_yield(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None
    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    for url in ["https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?response=json"]:
        try:
            data = _fetch_json_url(url)
            if isinstance(data, list):
                for item in data:
                    if str(item.get("Code", "")).strip() in (clean_id, code_4):
                        return _parse_pos_float(item.get("PEratio")), _parse_pos_float(item.get("DividendYield"))
        except Exception:
            continue
    return None, None


def _fetch_tpex_pe_yield(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None
    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    try:
        data = _fetch_json_url("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis")
        if isinstance(data, list):
            for item in data:
                if str(item.get("SecuritiesCompanyCode", "")).strip() in (clean_id, code_4):
                    return _parse_pos_float(item.get("PriceEarningRatio")), _parse_pos_float(item.get("DividendYield"))
    except Exception:
        pass
    return None, None


@st.cache_data(ttl=900)
def fetch_twse_60d_rolling_pe(stock_id, window=60):
    clean_id = str(stock_id).strip().replace(".0", "")
    res = {"rolling_pe": None, "valid_count": 0, "window": int(window), "is_sufficient": False, "as_of_date": "", "series": []}
    if not clean_id or clean_id == "99991":
        return res
    code_4 = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    records_by_date = {}
    latest_pe, _ = _fetch_twse_pe_yield(clean_id)
    if latest_pe and latest_pe > 0:
        records_by_date[datetime.today().strftime("%Y/%m/%d")] = float(latest_pe)
    base_dt = datetime.today().replace(day=1)
    for m_off in range(0, 7):
        if len(records_by_date) >= window + 30:
            break
        yr, mo = base_dt.year, base_dt.month - m_off
        while mo <= 0:
            mo += 12
            yr -= 1
        try:
            payload = _fetch_json_url(f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU?date={yr:04d}{mo:02d}01&stockNo={code_4}&response=json", timeout=6)
            if isinstance(payload, dict) and payload.get("data"):
                fields = [str(f).strip() for f in payload.get("fields", [])]
                dt_i = fields.index("日期") if "日期" in fields else 0
                pe_i = fields.index("本益比") if "本益比" in fields else 1
                for r_row in payload["data"]:
                    if len(r_row) > max(dt_i, pe_i):
                        d_norm = _norm_y_m_d(r_row[dt_i])
                        pv = _parse_pos_float(r_row[pe_i])
                        if d_norm and pv and pv > 0:
                            records_by_date[d_norm] = float(pv)
        except Exception:
            continue
    sorted_vals = [(d, records_by_date[d]) for d in sorted(records_by_date.keys()) if records_by_date[d] > 0]
    if len(sorted_vals) >= window:
        top_n = sorted_vals[-window:]
        res.update({"is_sufficient": True, "rolling_pe": float(np.mean([v for _, v in top_n])), "valid_count": len(sorted_vals), "as_of_date": top_n[-1][0], "series": top_n})
    return res


@st.cache_data(ttl=900)
def fetch_fubon_zcq_statement(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    empty = {"periods": [], "rev_m": [], "gp_m": [], "op_m": [], "ni_m": [], "eps": [], "gm_pct": [], "om_pct": [], "eps_4q_sum": None, "latest_q_eps": None, "latest_period": ""}
    if not clean_id or clean_id == "99991":
        return empty
    try:
        req = urllib.request.Request(f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{clean_id}.djhtm", headers={"User-Agent": "Mozilla/5.0", "Referer": "https://fubon-ebrokerdj.fbs.com.tw/"})
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")
        tables = pd.read_html(StringIO(html_txt))
        for tbl in tables:
            if tbl is not None and not tbl.empty and tbl.shape[1] >= 2:
                rows = tbl.astype(str).values.tolist()
                flat = " ".join(" ".join(r) for r in rows[:10])
                if "期別" in flat and ("營業收入" in flat or "每股盈餘" in flat):
                    periods = [str(x).strip() for x in rows[0][1:] if str(x).strip()]
                    eps_list = []
                    for r in rows:
                        if any(k in str(r[0]) for k in ["每股盈餘", "基本每股盈餘"]):
                            eps_list = [_parse_pos_float(x) for x in r[1 : len(periods) + 1]]
                            break
                    p_asc = list(reversed(periods))
                    e_asc = list(reversed(eps_list))
                    valid_e = [v for v in reversed(eps_list) if v is not None]
                    return {
                        "periods": p_asc, "rev_m": [], "gp_m": [], "op_m": [], "ni_m": [],
                        "eps": e_asc, "gm_pct": [], "om_pct": [],
                        "eps_4q_sum": round(sum(valid_e[:4]), 2) if len(valid_e) >= 4 else (round(sum(valid_e), 2) if valid_e else None),
                        "latest_q_eps": round(valid_e[0], 2) if valid_e else None,
                        "latest_period": p_asc[-1] if p_asc else "",
                    }
    except Exception:
        pass
    return empty


def _resolve_fund_val_csv_path():
    repo_root = Path(__file__).resolve().parent
    for p in [repo_root.joinpath(*FUND_VAL_CSV_REL_PARTS), repo_root / "基本面與估價總表.csv", Path.cwd().joinpath(*FUND_VAL_CSV_REL_PARTS)]:
        if p.is_file():
            return str(p)
    return None


@st.cache_data(ttl=600, show_spinner=False)
def load_fundamental_valuation_csv_map():
    csv_path = _resolve_fund_val_csv_path()
    if not csv_path:
        return {}
    df_v = None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_v = pd.read_csv(csv_path, encoding=enc, dtype=str, keep_default_na=False)
            if not df_v.empty:
                break
        except Exception:
            df_v = None
    if df_v is None or df_v.empty:
        return {}
    df_v.columns = [str(c).strip() for c in df_v.columns]
    norm_cols = {"".join(c.split()): c for c in df_v.columns}
    code_col = next((norm_cols[k] for k in norm_cols if "代碼" in k or "代號" in k), None)
    if not code_col:
        return {}
    pe60_col = next((norm_cols[k] for k in norm_cols if "近60日平均本益比" in k), None)
    yield_col = next((norm_cols[k] for k in norm_cols if "最新殖利率" in k or "殖利率" in k), None)
    end_col = next((norm_cols[k] for k in norm_cols if "PEPB截止日" in k or "截止日" in k), None)
    div_cols = sorted([(re.match(r"^股利_Y\d+_(\d{4})$", c).group(1), c) for c in df_v.columns if re.match(r"^股利_Y\d+_(\d{4})$", c)], reverse=True)
    eps_cols = sorted([(re.match(r"^稀釋EPS_Y\d+_(\d{4})$", c).group(1), c) for c in df_v.columns if re.match(r"^稀釋EPS_Y\d+_(\d{4})$", c)], reverse=True)
    record_map = {}
    for _, row in df_v.iterrows():
        cid = _normalize_stock_code_str(row.get(code_col, ""))
        if not cid:
            continue
        yr_order = [y for y, _ in (div_cols or eps_cols)][:5]
        while len(yr_order) < 5:
            yr_order.append(str((int(yr_order[-1]) - 1) if yr_order else datetime.today().year - 1))
        item = {
            "pe_60d": _clean_csv_numeric_cell(row.get(pe60_col), allow_negative=False) if pe60_col else None,
            "yield_pct": _clean_csv_numeric_cell(row.get(yield_col), allow_negative=False) if yield_col else None,
            "pe_end_date": str(row.get(end_col, "")).strip() if end_col else "",
            "yr_cols": yr_order,
            "div_map": {y: _trunc_2dec(_clean_csv_numeric_cell(row.get(col), False)) for y, col in div_cols if _clean_csv_numeric_cell(row.get(col), False) is not None},
            "eps_map": {y: _clean_csv_numeric_cell(row.get(col), True) for y, col in eps_cols if _clean_csv_numeric_cell(row.get(col), True) is not None},
        }
        for cand in _code_candidates(cid):
            record_map.setdefault(cand, item)
    return record_map


def get_csv_fundamental_valuation(stock_id):
    cid = _normalize_stock_code_str(stock_id)
    if not cid or cid == "99991":
        return None
    cmap = load_fundamental_valuation_csv_map()
    return next((cmap[c] for c in _code_candidates(cid) if c in cmap), None)


def _fetch_fubon_fig1_bundle(code):
    empty = {"periods_8": [], "equity_8": [0.0] * 8, "ni_8": [0.0] * 8, "div_map": {}, "div_years": [], "eps_y_map": {}, "eps_y_years": [], "eps_y_list": []}
    cid = str(code or "").strip().replace(".0", "")
    if not cid or cid == "99991":
        return empty
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://fubon-ebrokerdj.fbs.com.tw/"})
    periods_8, equity_8, ni_8 = [], [0.0] * 8, [0.0] * 8
    div_map, div_years, eps_y_map, eps_y_years, eps_y_list = {}, [], {}, [], []
    try:
        r1 = sess.get(f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp/zcp.djhtm?a={cid}&b=1&c=Q", verify=False, timeout=10)
        r1.encoding = "big5"
        spans1 = BeautifulSoup(r1.text, "lxml").find_all("span")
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
        r2 = sess.get(f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq.djhtm?a={cid}&b=Q", verify=False, timeout=10)
        r2.encoding = "big5"
        spans2 = BeautifulSoup(r2.text, "lxml").find_all("span")
        for i, v in enumerate(spans2):
            if "歸屬母公司淨利" in v.get_text():
                ni_8 = [_clean_num_fubon(spans2[i + j].get_text()) for j in range(1, 9)]
                break
    except Exception:
        pass
    return {"periods_8": periods_8, "equity_8": equity_8, "ni_8": ni_8, "div_map": div_map, "div_years": div_years, "eps_y_map": eps_y_map, "eps_y_years": eps_y_years, "eps_y_list": eps_y_list}


def _resolve_market_valuation_csv_path():
    repo_root = Path(__file__).resolve().parent
    for p in [repo_root.joinpath(*MARKET_VAL_CSV_REL_PARTS), repo_root / "大盤估值基準.csv", Path.cwd().joinpath(*MARKET_VAL_CSV_REL_PARTS)]:
        if p.is_file():
            return str(p)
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
            if not df_m.empty:
                break
        except Exception:
            df_m = None
    if df_m is None or df_m.empty:
        return None
    df_m.columns = [str(c).strip() for c in df_m.columns]
    norm_cols = {"".join(c.split()): c for c in df_m.columns}
    row = df_m.iloc[-1]
    cap_t_col = next((norm_cols[k] for k in norm_cols if "基準市值_兆" in k or "基準市值" in k), None)
    pts_col = next((norm_cols[k] for k in norm_cols if "基準點位" in k), None)
    profit_col = next((norm_cols[k] for k in norm_cols if "全年淨利預估_兆" in k or "淨利預估" in k), None)
    date_col = next((norm_cols[k] for k in norm_cols if "日期" in k), None)
    return {
        "csv_path": csv_path,
        "date": str(row.get(date_col, "")).strip().replace("-", "/") if date_col else "",
        "base_cap_t": _clean_csv_numeric_cell(row.get(cap_t_col), False) if cap_t_col else None,
        "base_idx_pts": _clean_csv_numeric_cell(row.get(pts_col), False) if pts_col else None,
        "est_profit_t": _clean_csv_numeric_cell(row.get(profit_col), False) if profit_col else None,
    }


def render_fundamental_tab_stock(stock_id, stock_name, tab4_fund, fb_eps4q, fb_q_labels, fb_q_vals, hist_60):
    if _external_render_fundamental_tab_stock is not None:
        return _external_render_fundamental_tab_stock(stock_id, stock_name, tab4_fund, fb_eps4q, fb_q_labels, fb_q_vals, hist_60)
    clean_sid = str(stock_id).strip().replace(".0", "")
    if clean_sid == "99991":
        return
    _csv_val = get_csv_fundamental_valuation(clean_sid)
    zcq_data = fetch_fubon_zcq_statement(stock_id)
    eps_4q_num = zcq_data.get("eps_4q_sum") or fb_eps4q or _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
    latest_close_val = next((_parse_pos_float(h.get("close")) for h in reversed(hist_60 or []) if _parse_pos_float(h.get("close"))), None)
    close_disp = f"{latest_close_val:.2f}" if latest_close_val else "--"
    yield_disp = tab4_fund.get("yield_str", "--")
    avg_pe_60d = _csv_val.get("pe_60d") if (_csv_val and _csv_val.get("pe_60d")) else fetch_twse_60d_rolling_pe(stock_id).get("rolling_pe")
    tier_info = {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
    pe_cells, pr_cells = ["--"] * 5, ["--"] * 5
    if eps_4q_num and eps_4q_num > 0 and avg_pe_60d and avg_pe_60d > 0:
        mults = [0.618, 0.8, 1.0, 1.2, 1.382]
        pes = [avg_pe_60d * m for m in mults]
        prs = [int(round(eps_4q_num * p)) for p in pes]
        pe_cells = [f"{p:.2f}" for p in pes]
        pr_cells = [f"{p}" for p in prs]
        tier_info = classify_valuation_tier(latest_close_val, {"special": prs[0], "cheap": prs[1], "fair": prs[2], "expensive": prs[3], "crazy": prs[4]})
    gap_str = f"{tier_info['gap_to_cheap_pct']:+.2f}%" if tier_info["gap_to_cheap_pct"] is not None else "--"
    st.markdown(
        f"""
        <div class="fubon-src-box">
          <strong>[{stock_id}] {stock_name}</strong>｜收盤：{close_disp}｜近4季EPS：{eps_4q_num if eps_4q_num else "--"}｜殖利率：{yield_disp}｜
          <span style="color:{tier_info['color']};font-weight:800;">{tier_info['tier']}（距便宜 {gap_str}）</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.dataframe(pd.DataFrame([dict(zip(["0.618x", "0.8x", "1.0x", "1.2x", "1.382x"], pe_cells)), dict(zip(["特價", "便宜", "合理", "昂貴", "瘋狂"], pr_cells))]), use_container_width=True, hide_index=True)


@st.cache_data(ttl=1800)
def fetch_stock_fundamentals(stock_id):
    result = {"pe_str": "--", "eps_str": "--", "eps_4q_str": "--", "yield_str": "--", "fb_q_labels": [], "fb_q_vals": []}
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return result
    zcq = fetch_fubon_zcq_statement(clean_id)
    pe, yld = _fetch_twse_pe_yield(clean_id)
    if pe is None and yld is None:
        pe, yld = _fetch_tpex_pe_yield(clean_id)
    if pe is not None:
        result["pe_str"] = f"{pe:.2f}倍"
    if yld is not None:
        result["yield_str"] = f"{yld:.2f}%"
    if zcq.get("latest_q_eps") is not None:
        result["eps_str"] = f"{zcq['latest_q_eps']:.2f}元"
    if zcq.get("eps_4q_sum") is not None:
        result["eps_4q_str"] = f"{zcq['eps_4q_sum']:.2f}元"
    result["fb_q_labels"] = zcq.get("periods", [])
    result["fb_q_vals"] = zcq.get("eps", [])
    return result


def _compute_qt_series(df_full):
    s_close, s_high, s_low, s_vol = df_full["close"].astype(float), df_full["high"].astype(float), df_full["low"].astype(float), df_full["vol"].astype(float).clip(lower=0.0)
    prev_c = s_close.shift(1).fillna(s_close)
    qt_raw = s_vol * (1.0 + np.clip(((s_high - s_low) / prev_c.replace(0, np.nan)).abs().fillna(0.0) * 4.0, 0.0, 3.0))
    qt_curve = qt_raw.rolling(3, min_periods=1).mean().fillna(0.0)
    qt_ma = qt_curve.rolling(QT_SMOOTH_WINDOW, min_periods=1).mean().bfill().fillna(0.0)
    qt_ratio = (qt_curve / qt_ma.replace(0.0, np.nan)).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    qt_colors = ["#FF3333" if r >= QT_SPIKE_RATIO else "#00FFFF" for r in qt_ratio]
    qt_labels = [f"Q/T放大({r:.2f}x)" if r >= QT_SPIKE_RATIO else f"Q/T常態({r:.2f}x)" for r in qt_ratio]
    return qt_curve, qt_ma, qt_ratio, qt_ratio >= QT_SPIKE_RATIO, qt_labels, qt_colors


def get_continuous_stock_df(stock_id, target_days=250, period_type="日線", pan_offset=0):
    fetch_len = target_days + 260
    raw = fetch_raw_history(stock_id, period_type, fetch_len)
    if raw:
        df_full = pd.DataFrame(raw)
    else:
        dates = pd.date_range(end=datetime.today(), periods=fetch_len, freq="B")
        prices = 100 + np.cumsum(np.random.randn(fetch_len) * 0.8)
        df_full = pd.DataFrame({"date": [d.strftime("%Y/%m/%d") for d in dates], "open": prices - 0.5, "high": prices + 1.0, "low": prices - 1.0, "close": prices, "vol": np.random.randint(1000, 5000, size=fetch_len).astype(float), "tx_count": np.full(fetch_len, np.nan)})
    s_close, s_high, s_low = df_full["close"], df_full["high"], df_full["low"]
    for p in [5, 10, 20, 35, 60, 120, 200]:
        df_full[f"ma_{p}"] = s_close.rolling(min(p, max(1, len(s_close))), min_periods=1).mean().ffill().bfill()
    boll_mid = s_close.rolling(min(20, max(1, len(s_close))), min_periods=1).mean().ffill().bfill()
    boll_std = s_close.rolling(min(20, max(1, len(s_close))), min_periods=1).std(ddof=0).fillna(0.0)
    df_full["boll_mid"], df_full["boll_up"], df_full["boll_dn"] = boll_mid, boll_mid + 2 * boll_std, boll_mid - 2 * boll_std
    df_full["macd_dif"] = s_close.ewm(span=12, adjust=False).mean() - s_close.ewm(span=26, adjust=False).mean()
    df_full["macd_dem"] = df_full["macd_dif"].ewm(span=9, adjust=False).mean()
    df_full["macd_osc"] = (df_full["macd_dif"] - df_full["macd_dem"]) * 2
    df_full["band_macd_dif"] = s_close.ewm(span=5, adjust=False).mean() - s_close.ewm(span=10, adjust=False).mean()
    df_full["band_macd_dem"] = df_full["band_macd_dif"].ewm(span=5, adjust=False).mean()
    df_full["band_macd_osc"] = (df_full["band_macd_dif"] - df_full["band_macd_dem"]) * 2
    bias_base = s_close.rolling(min(20, max(1, len(s_close))), min_periods=1).mean().bfill()
    df_full["band_bias_val_rev"] = -1.0 * ((s_close - bias_base) / (bias_base + 1e-8)) * 100
    df_full["mtm_val"] = (s_close - s_close.shift(10)).bfill()
    df_full["mtm_ma1"] = df_full["mtm_val"]
    bias60 = s_close.rolling(min(60, max(1, len(s_close))), min_periods=1).mean().bfill()
    df_full["bias_val"] = ((s_close - bias60) / (bias60 + 1e-8)) * 100
    low9, high9 = s_low.rolling(9, min_periods=1).min(), s_high.rolling(9, min_periods=1).max()
    rsv = (s_close - low9) / (high9 - low9 + 1e-8) * 100
    df_full["kdj_k"] = rsv.ewm(com=2, adjust=False).mean()
    df_full["kdj_d"] = df_full["kdj_k"].ewm(com=2, adjust=False).mean()
    df_full["kdj_j"] = 3 * df_full["kdj_k"] - 2 * df_full["kdj_d"]
    delta = s_close.diff().fillna(0)
    g6, l6 = delta.where(delta > 0, 0).rolling(6, min_periods=1).mean(), (-delta.where(delta < 0, 0)).rolling(6, min_periods=1).mean()
    g12, l12 = delta.where(delta > 0, 0).rolling(12, min_periods=1).mean(), (-delta.where(delta < 0, 0)).rolling(12, min_periods=1).mean()
    df_full["rsi_6"] = 100 - (100 / (1 + g6 / (l6 + 1e-8)))
    df_full["rsi_12"] = 100 - (100 / (1 + g12 / (l12 + 1e-8)))
    df_full["w_r"] = (high9 - s_close) / (high9 - low9 + 1e-8) * -100
    qt_curve, qt_ma, qt_ratio, qt_spike, qt_labels, qt_colors = _compute_qt_series(df_full)
    df_full["qt"], df_full["qt_ma"], df_full["qt_ratio"], df_full["qt_spike"], df_full["qt_label"], df_full["qt_color"] = qt_curve, qt_ma, qt_ratio, qt_spike, qt_labels, qt_colors
    df_full["vol_ma5"] = df_full["vol"].rolling(5, min_periods=1).mean().bfill()
    df_full["vol_ma20"] = df_full["vol"].rolling(20, min_periods=1).mean().bfill()

    pan_shift = max(0, int(pan_offset or 0))
    if pan_shift > 0 and len(df_full) > target_days:
        end_idx = max(target_days, len(df_full) - pan_shift)
        df_show = df_full.iloc[max(0, end_idx - target_days) : end_idx].reset_index(drop=True)
    else:
        df_show = df_full.tail(target_days).reset_index(drop=True)

    cur_vol = float(df_show["vol"].iloc[-1]) if not df_show.empty else 0.0
    cur_20ma = float(df_show["vol_ma20"].iloc[-1]) if not df_show.empty and float(df_show["vol_ma20"].iloc[-1]) > 0 else 1.0
    cache_dict = load_local_cache_cached()
    big_h, sheep_h, _, _ = get_holder_series_for_stock(stock_id, len(df_show), cache_dict=cache_dict)
    return df_show, big_h, sheep_h, cur_vol, cur_20ma, cur_vol / cur_20ma


def _try_read_csv_with_data():
    if not os.path.exists(SIGNAL_CSV_PATH):
        return None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_tmp = pd.read_csv(SIGNAL_CSV_PATH, dtype=str, encoding=enc)
            if df_tmp is not None and not df_tmp.empty:
                return df_tmp
        except Exception:
            continue
    return None


def _filter_chip_candidates(is_golden, th_val):
    results_list = []
    df_valid_csv = _try_read_csv_with_data()
    if df_valid_csv is not None:
        norm_map = {_norm_col(c): c for c in df_valid_csv.columns}
        code_c = next((norm_map[k] for k in norm_map if "代號" in k or "代碼" in k), None)
        name_c = next((norm_map[k] for k in norm_map if "名稱" in k), None)
        c1w_big_c = next((norm_map[k] for k in norm_map if "近1週大戶變動" in k or "近1週大戶變化" in k), None)
        if code_c and c1w_big_c:
            for _, r in df_valid_csv.iterrows():
                s_id = _clean_code(r.get(code_c, ""))
                if not s_id or s_id == "99991":
                    continue
                v_1w = _clean_csv_numeric_cell(r.get(c1w_big_c), True)
                if v_1w is None:
                    continue
                if (v_1w >= th_val) if is_golden else (v_1w <= -abs(th_val)):
                    results_list.append({"代碼": s_id, "名稱": str(r.get(name_c, "")).strip() if name_c else "", "近1週大戶變動": round(v_1w, 2), "神秘金字塔": _pyramid_link(s_id)})
    results_list.sort(key=lambda x: x["近1週大戶變動"], reverse=is_golden)
    return results_list[:10]


# ---------------------------------------------------------
# 6. Session State 與頂部導航列
# ---------------------------------------------------------
DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 80 if IS_MOBILE_UI else 100,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 15,
    "k_pan_offset": 0,
    "ma_active_map": {"5": False, "10": False, "20": False, "35": False, "60": True, "120": False, "200": False, "分割": False, "布林": False},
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
    next_idx = (int(st.session_state.get("selected_index", 0)) + delta) % n_stocks
    st.session_state.selected_index = next_idx
    st.session_state.k_pan_offset = 0
    st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
    try:
        st.query_params["stock_idx"] = str(next_idx)
    except Exception:
        pass
    st.rerun()


AUTO_FLIP_SECONDS = 15
flip_on = bool(st.session_state.auto_flip_active)

top_cols = st.columns([1.85, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30])
with top_cols[0]:
    if st.session_state.selected_index >= len(stock_options):
        st.session_state.selected_index = 0
    selected_stock = st.selectbox("股票選單", stock_options, index=st.session_state.selected_index, label_visibility="collapsed", key=f"stock_select_box_top_{st.session_state.stock_select_version}")
    try:
        st.session_state.selected_index = stock_options.index(selected_stock)
    except Exception:
        st.session_state.selected_index = 0
    stock_parts = selected_stock.split()
    stock_id = stock_parts[0]
    stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

with top_cols[1]:
    if st.button("上一檔", key="btn_prev_stock", use_container_width=True):
        st.session_state.auto_flip_active = False
        step_stock_index(-1, len(stock_options))
with top_cols[2]:
    if st.button("下一檔", key="btn_next_stock", use_container_width=True):
        step_stock_index(+1, len(stock_options))
with top_cols[3]:
    if st.button(f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱", key="btn_auto_flip", use_container_width=True):
        st.session_state.auto_flip_active = not flip_on
        st.rerun()
with top_cols[4]:
    actual_chart_period = st.selectbox("週期", ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"], index=0, label_visibility="collapsed", key="select_period_dropdown_top")
for col_widget, nav_label, target_mode, nav_key in [
    (top_cols[5], "📈 K 線 圖", "📈 個股籌碼圖表", "nav_chart"),
    (top_cols[6], "⚡ 選股策略", "⚡ 9大策略選股", "nav_strat"),
    (top_cols[7], "📋 大戶明細", "📋 大戶總表", "nav_table"),
    (top_cols[8], "📊 基本面", "📊 基本面與圖表", "nav_fund"),
]:
    with col_widget:
        if st.button(nav_label, key=nav_key, use_container_width=True):
            st.session_state.auto_flip_active = False
            st.session_state.app_mode_state = target_mode
            st.rerun()

app_mode = st.session_state.app_mode_state

# ---------------------------------------------------------
# 7. 主模式切換
# ---------------------------------------------------------
if app_mode == "📈 個股籌碼圖表":
    ctrl_ma_keys = ["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]
    st.session_state.setdefault("ind_choice_state", "組合")
    if st.session_state.default_indicator_override in INDICATOR_BUTTONS:
        st.session_state.ind_choice_state = st.session_state.default_indicator_override
        st.session_state.default_indicator_override = None

    def _toggle_ma_cb(m_k):
        st.session_state.ma_active_map[m_k] = not st.session_state.ma_active_map.get(m_k, False)

    def _step_bar_cb(direction):
        st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, direction)

    def _pan_k_cb(delta_bars):
        st.session_state.k_pan_offset = 0 if delta_bars == 0 else max(0, min(240, int(st.session_state.get("k_pan_offset", 0)) + delta_bars))

    ctrl_cols = st.columns([3.80, 0.42, 0.42, 0.42, 0.42, 0.42, 0.42, 0.42, 0.46, 0.46, 0.36, 0.36, 0.36, 0.36, 0.38])
    with ctrl_cols[0]:
        picked_ind = st.pills("指標組合", INDICATOR_BUTTONS, default=st.session_state.get("ind_choice_state", "組合"), selection_mode="single", label_visibility="collapsed", key="ind_pills_main_bar")
        if picked_ind in INDICATOR_BUTTONS:
            st.session_state.ind_choice_state = picked_ind
        selected_indicator = st.session_state.get("ind_choice_state", "組合")
    for i_m, m_key in enumerate(ctrl_ma_keys):
        with ctrl_cols[1 + i_m]:
            is_on = st.session_state.ma_active_map.get(m_key, False)
            st.button(f"✓{m_key}" if is_on else m_key, key=f"ma_btn_{m_key}", use_container_width=True, on_click=_toggle_ma_cb, args=(m_key,))
    with ctrl_cols[10]:
        st.button("－", key="btn_zoom_out", use_container_width=True, on_click=_step_bar_cb, args=(+1,))
    with ctrl_cols[11]:
        st.button("＋", key="btn_zoom_in", use_container_width=True, on_click=_step_bar_cb, args=(-1,))
    with ctrl_cols[12]:
        st.button("◀", key="btn_pan_left", use_container_width=True, on_click=_pan_k_cb, args=(+20,))
    with ctrl_cols[13]:
        st.button("▶", key="btn_pan_right", use_container_width=True, on_click=_pan_k_cb, args=(-20,))
    with ctrl_cols[14]:
        st.button("最新", key="btn_pan_latest", use_container_width=True, on_click=_pan_k_cb, args=(0,))

    df_k, big_h, sheep_h, cur_vol, cur_20ma, v_ratio = get_continuous_stock_df(stock_id, int(st.session_state.k_bars_count), actual_chart_period, int(st.session_state.get("k_pan_offset", 0)))
    if df_k is None or df_k.empty:
        st.warning("目前查無 K 線資料，請稍後再試或切換其他股票代碼。")
    else:
        fig, axes = plt.subplots(4, 1, figsize=(12.8, 6.1), sharex=True, gridspec_kw={"height_ratios": [3.2, 1.0, 1.0, 1.0], "hspace": 0.06})
        fig.patch.set_facecolor(BG_COLOR)
        x_idx = np.arange(len(df_k))
        o_arr, h_arr, l_arr, c_arr = df_k["open"].values, df_k["high"].values, df_k["low"].values, df_k["close"].values
        up_mask = c_arr >= o_arr
        ax_k = axes[0]
        ax_k.set_facecolor(PANEL_BG)
        ax_k.vlines(x_idx[up_mask], l_arr[up_mask], h_arr[up_mask], color=BAR_UP_COLOR, linewidth=0.8)
        ax_k.vlines(x_idx[~up_mask], l_arr[~up_mask], h_arr[~up_mask], color=BAR_DOWN_COLOR, linewidth=0.8)
        body_h = np.maximum(np.abs(c_arr - o_arr), (h_arr.max() - l_arr.min()) * 0.002)
        ax_k.bar(x_idx[up_mask], body_h[up_mask], bottom=np.minimum(o_arr, c_arr)[up_mask], color=BAR_UP_COLOR, width=0.62)
        ax_k.bar(x_idx[~up_mask], body_h[~up_mask], bottom=np.minimum(o_arr, c_arr)[~up_mask], color=BAR_DOWN_COLOR, width=0.62)
        for m_key in ["5", "10", "20", "35", "60", "120", "200"]:
            if st.session_state.ma_active_map.get(m_key, False) and f"ma_{m_key}" in df_k.columns:
                ax_k.plot(x_idx, df_k[f"ma_{m_key}"].values, color=MA_COLOR_MAP[m_key], linewidth=MA_LINE_WIDTH + 0.5)
        for ax_sub in axes[1:]:
            ax_sub.set_facecolor(PANEL_BG)
            ax_sub.grid(True, color=GRID_COLOR, linestyle=":", linewidth=0.5)
            ax_sub.yaxis.tick_right()
        axes[1].plot(x_idx, df_k["kdj_k"].values, color="#FF00FF", linewidth=0.9)
        axes[1].plot(x_idx, df_k["kdj_d"].values, color="#00FFFF", linewidth=0.9)
        osc = df_k["macd_osc"].values
        axes[2].bar(x_idx, osc, color=np.where(osc >= 0, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.6)
        axes[3].bar(x_idx, df_k["vol"].values, color=np.where(up_mask, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.65)
        tick_pos = list(range(0, len(df_k), max(1, len(df_k) // 8)))
        axes[3].set_xticks(tick_pos)
        axes[3].set_xticklabels([str(df_k["date"].iloc[i])[-5:] for i in tick_pos], color="#E2E8F0", fontsize=7.5)
        fig.subplots_adjust(left=0.01, right=0.93, top=0.98, bottom=0.06)
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

elif app_mode == "⚡ 9大策略選股":
    st.markdown('<p class="sub-header-14">⚡ 9大策略選股與籌碼過濾</p>', unsafe_allow_html=True)
    sc1, sc2, sc3 = st.columns([2.2, 1.2, 1.0])
    with sc1:
        picked_strat = st.selectbox("選擇策略", ALL_STRATEGIES, index=ALL_STRATEGIES.index(st.session_state.selected_synth_strat) if st.session_state.selected_synth_strat in ALL_STRATEGIES else 0)
        st.session_state.selected_synth_strat = picked_strat
    with sc2:
        th_val = st.number_input("近1週大戶變動門檻(%)", value=float(st.session_state.chip_1w_threshold_val), step=0.5)
        st.session_state.chip_1w_threshold_val = th_val
    with sc3:
        is_golden = st.selectbox("方向", ["大戶增加 (偏多)", "大戶減少 (偏空)"]) == "大戶增加 (偏多)"
    if st.button("🔍 執行籌碼篩選 (前10名)", type="primary"):
        st.session_state.screened_results = _filter_chip_candidates(is_golden, th_val)
    if st.session_state.screened_results:
        st.dataframe(pd.DataFrame(st.session_state.screened_results), use_container_width=True, hide_index=True)

elif app_mode == "📋 大戶總表":
    st.markdown('<p class="sub-header-14">📋 大戶與羊群籌碼明細總表</p>', unsafe_allow_html=True)
    df_csv = _try_read_csv_with_data()
    if df_csv is not None and not df_csv.empty:
        st.dataframe(df_csv, use_container_width=True, hide_index=True)
    else:
        st.warning(f"尚未找到有效的 `{SIGNAL_CSV_PATH}` 檔案。")

elif app_mode == "📊 基本面與圖表":
    tab4_fund = fetch_stock_fundamentals(stock_id)
    hist_60 = fetch_raw_history(stock_id, "日線", 60)
    if str(stock_id).strip() == "99991":
        bench = load_market_valuation_benchmark_csv()
        st.markdown('<p class="sub-header-14">📊 大盤估值模型（加權指數 99991）</p>', unsafe_allow_html=True)
        if bench and bench.get("base_cap_t") and bench.get("base_idx_pts") and bench.get("est_profit_t"):
            pe_bands = [15.0, 17.5, 20.0, 22.5, 25.0]
            pts = [f"{int(round((bench['est_profit_t'] * pe / bench['base_cap_t']) * bench['base_idx_pts'])):,}" for pe in pe_bands]
            st.dataframe(pd.DataFrame([dict(zip([f"{p:.1f}x" for p in pe_bands], pts))]), use_container_width=True, hide_index=True)
        else:
            st.info("未偵測到 `data/大盤估值基準.csv`，請先執行大盤估值基準抓取腳本。")
    else:
        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=tab4_fund,
            fb_eps4q=_parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", "")),
            fb_q_labels=tab4_fund.get("fb_q_labels", []),
            fb_q_vals=tab4_fund.get("fb_q_vals", []),
            hist_60=hist_60,
        )
