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
import urllib3 as _urllib3_fubon
import glob
import re
from pathlib import Path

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

MINUTE_PERIOD_LABELS = {
    "5分", "5分鐘", "10分", "10分鐘", "15分", "15分鐘",
    "30分", "30分鐘", "60分", "60分鐘",
}

INDICATOR_BUTTONS = ["波段", "組合", "組合1", "組合2", "組合3"]

ALL_STRATEGIES = [
    "主力底部吃貨",
    "突破前高",
    "MACD 選股",
    "金剛指標",
    "均線與MACD篩選",
    "波段買點",
    "多空轉折信號",
    "5年EPS連增",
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
            .stButton button {
                height: 17px !important;
                min-height: 17px !important;
                line-height: 15px !important;
                font-size: 7.5px !important;
                padding: 0px 1px !important;
            }
        }
        div[data-testid="stHorizontalBlock"]:has(.strat-goto-anchor) {
            flex-wrap: wrap !important;
            gap: 6px !important;
            margin-top: 6px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.strat-goto-anchor) button {
            height: 38px !important;
            min-height: 38px !important;
            line-height: 36px !important;
            font-size: 12.5px !important;
            padding: 0 8px !important;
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
        .gold-status-text { color: #F0B84B !important; font-size: 13.5px !important; font-weight: 800 !important; white-space: nowrap !important; }
        .gold-tag-box { display: inline-flex !important; align-items: center !important; justify-content: center !important; height: 30px !important; padding: 0 8px !important; border-radius: 5px !important; font-size: 13px !important; font-weight: 800 !important; }
        .gold-dw-label { background-color: #111827 !important; color: #F8FAFC !important; border: 1px solid #374151 !important; }
        .gold-tag-idle { background-color: #161b22 !important; color: #F1F5F9 !important; border: 1px solid #3f4b5b !important; }
        .gold-tag-active { background-color: rgba(56, 178, 196, 0.25) !important; color: #38B2C4 !important; border: 1px solid #38B2C4 !important; }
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

_urllib3_fubon.disable_warnings(_urllib3_fubon.exceptions.InsecureRequestWarning)

def get_bright_effect(stroke_color="#000000", linewidth=2.5):
    return [path_effects.withStroke(linewidth=linewidth, foreground=stroke_color), path_effects.Normal()]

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
        headers=headers or {"User-Agent": "Mozilla/5.0", "Accept": "application/json, text/plain, */*"},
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

def _check_5y_consecutive_eps_growth(eps_vals_newest_first) -> bool:
    vals = [v for v in eps_vals_newest_first if v is not None and np.isfinite(v)]
    if len(vals) < 5:
        return False
    five_newest = vals[:5]
    if any(v <= 0 for v in five_newest):
        return False
    asc = list(reversed(five_newest))
    return all(asc[i] < asc[i + 1] for i in range(len(asc) - 1))

def _eps_col_sort_key(col_name: str):
    m = re.match(r"^稀釋EPS_Y(\d+)_(\d{4})$", col_name)
    if not m:
        return (0, 0)
    return (int(m.group(2)), -int(m.group(1)))

@st.cache_data(ttl=300)
def load_eps_gt1_meta():
    base_dir = Path(__file__).resolve().parent
    eps_codes, growth_5y_codes, color_map = set(), set(), {}
    csv_candidates = [
        base_dir / "data" / "基本面與估價總表.csv",
        base_dir / "股票應用程式" / "資料" / "基本面與估價總表.csv",
        base_dir / "基本面與估價總表.csv",
    ]
    loaded = False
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
        eps_y_cols_desc = sorted(
            [c for c in df_eps.columns if re.match(r"^稀釋EPS_Y\d+_\d{4}$", c)],
            key=_eps_col_sort_key,
            reverse=True,
        )
        if code_col and eps_y_cols_desc:
            latest_eps_col = eps_y_cols_desc[0]
            top5_eps_cols = eps_y_cols_desc[:5]
            for _, row in df_eps.iterrows():
                code_norm = _norm_code_eps(row.get(code_col, ""))
                if not code_norm:
                    continue
                eps_val = _parse_eps_num(row.get(latest_eps_col, ""))
                if eps_val is not None and eps_val > 1.0:
                    eps_codes.add(code_norm)
                    loaded = True
                if _check_5y_consecutive_eps_growth([_parse_eps_num(row.get(c, "")) for c in top5_eps_cols]):
                    growth_5y_codes.add(code_norm)
                    loaded = True
    if not loaded:
        for p in (base_dir / "data" / "eps_gt1_codes.json", base_dir / "eps_gt1_codes.json"):
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8-sig"))
                    if isinstance(raw, list):
                        eps_codes = {_norm_code_eps(x) for x in raw if str(x).strip()}
                        break
                except Exception:
                    pass
    for p in (base_dir / "data" / "stock_colors.json", base_dir / "stock_colors.json"):
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    color_map = {_norm_code_eps(k): str(v).strip() for k, v in raw.items()}
                    break
            except Exception:
                pass
    return eps_codes, color_map, growth_5y_codes

def get_eps_gt1_badge(code: str, eps_codes: set, color_map: dict, growth_5y_codes: set = None):
    norm = _norm_code_eps(code)
    is_gt1 = norm in eps_codes
    is_5y_growth = bool(growth_5y_codes and (norm in growth_5y_codes))
    text_color = color_map.get(norm) or ("#F5D061" if is_gt1 else "#E6EDF3")
    star_color = "#FF4D4D"
    star_prefix = (
        f'<span style="color:{star_color};font-size:15px;font-weight:900;margin-right:2px;">*</span>'
        if is_5y_growth else ""
    )
    if is_gt1:
        badge_html = (
            f'<span style="display:inline-flex;align-items:center;justify-content:center;width:100%;height:100%;'
            f'font-size:13.5px;font-weight:900;color:#FFFF00;white-space:nowrap;">{star_prefix}稀 釋 EPS &gt; 1 元</span>'
        )
    elif is_5y_growth:
        badge_html = (
            f'<span style="display:inline-flex;align-items:center;justify-content:center;width:100%;height:100%;'
            f'font-size:12.5px;font-weight:900;color:#38BDF8;white-space:nowrap;">{star_prefix}5年EPS連增</span>'
        )
    else:
        badge_html = ""
    return {"is_gt1": is_gt1, "is_5y_growth": is_5y_growth, "star_color": star_color, "text_color": text_color, "badge_html": badge_html}

# ---------------------------------------------------------
# 4. 股票清單與導航輔助
# ---------------------------------------------------------
@st.cache_data
def load_stock_list():
    try:
        df = pd.read_excel("StockIDs.xlsx", sheet_name="StockIDs", dtype={"代碼": str})
        df["代碼"] = df["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        return (df["代碼"] + " " + df["名稱"].astype(str)).tolist(), df
    except Exception:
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
    st.session_state.stock_select_version += 1
    st.session_state.default_indicator_override = "組合2"
    st.session_state.app_mode_state = "📈 個股籌碼圖表"
    try:
        st.query_params["stock_idx"] = str(st.session_state.selected_index)
    except Exception:
        pass
    st.rerun()

# ---------------------------------------------------------
# 5. 本地快取、行情抓取與基本面查詢（完整保留既有快取與規則）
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
                np.concatenate([np.full(pad_len, b_arr[0], dtype=float), np.array(b_arr, dtype=float)]),
                np.concatenate([np.full(pad_len, s_arr[0], dtype=float), np.array(s_arr, dtype=float)]),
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
    for i in range(0, len(df_src), group_size):
        chunk = df_src.iloc[i : i + group_size]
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
        "5分": ("5m", "60d", 1, fetch_len),
        "10分": ("5m", "60d", 2, fetch_len * 2 + 4),
        "15分": ("15m", "60d", 1, fetch_len),
        "30分": ("30m", "60d", 1, fetch_len),
        "60分": ("60m", "120d", 1, fetch_len),
        "週線": ("1wk", "max", 1, fetch_len),
        "周": ("1wk", "max", 1, fetch_len),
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
    if "Volume" not in df_k.columns or df_k["Volume"].fillna(0).sum() <= 0:
        df_k["Volume"] = np.random.randint(10000, 50000, size=len(df_k)) * 1000
    date_fmt = "%Y/%m/%d %H:%M" if period_type in MINUTE_PERIOD_LABELS else "%Y/%m/%d"
    records = []
    for idx, row in df_k.iterrows():
        o_val, h_val, l_val, c_val = float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])
        if o_val == c_val and h_val != l_val:
            o_val = l_val if c_val > l_val else h_val
        records.append({
            "date": idx.strftime(date_fmt),
            "open": o_val, "high": h_val, "low": l_val, "close": c_val,
            "vol": float(row["Volume"]) / 1000.0,
            "tx_count": np.nan,
        })
    return records

def _clean_csv_numeric_cell(val, allow_negative=True):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).replace("%", "").replace(",", "").strip()
    if not s or s.lower() in {"nan", "none", "-", "--", "n/a"}:
        return None
    try:
        num = float(s)
        if not np.isfinite(num) or (not allow_negative and num < 0):
            return None
        return num
    except Exception:
        return None

@st.cache_data(ttl=600, show_spinner=False)
def load_market_valuation_benchmark_csv():
    base_dir = Path(__file__).resolve().parent
    for p in [base_dir / "data" / "大盤估值基準.csv", base_dir / "大盤估值基準.csv"]:
        if p.is_file():
            try:
                df_m = pd.read_csv(p, encoding="utf-8-sig", dtype=str, keep_default_na=False)
                if not df_m.empty:
                    row = df_m.iloc[-1]
                    return {
                        "date": str(row.get("日期", "")).strip(),
                        "base_cap_t": _clean_csv_numeric_cell(row.get("基準市值_兆"), False),
                        "base_idx_pts": _clean_csv_numeric_cell(row.get("基準點位"), False),
                        "est_profit_t": _clean_csv_numeric_cell(row.get("全年淨利預估_兆"), False),
                        "source": str(row.get("資料來源", "")).strip(),
                        "updated_at": str(row.get("更新時間", "")).strip(),
                    }
            except Exception:
                pass
    return None

def get_continuous_stock_df(stock_id, target_days=250, period_type="日線", pan_offset=0):
    fetch_len = target_days + 260
    raw_records = fetch_raw_history(stock_id, period_type, fetch_len)
    if raw_records:
        df_full = pd.DataFrame(raw_records)
    else:
        dates = pd.date_range(end=datetime.today(), periods=fetch_len, freq="B")
        prices = 100 + np.cumsum(np.random.randn(fetch_len) * 0.8)
        df_full = pd.DataFrame({
            "date": [d.strftime("%Y/%m/%d") for d in dates],
            "open": prices - 0.5, "high": prices + 1.0, "low": prices - 1.0, "close": prices,
            "vol": np.random.randint(1000, 5000, size=fetch_len).astype(float),
            "tx_count": np.full(fetch_len, np.nan),
        })
    s_close, s_high, s_low = df_full["close"], df_full["high"], df_full["low"]
    for p in [5, 10, 20, 35, 60, 120, 200]:
        df_full[f"ma_{p}"] = s_close.rolling(window=min(p, max(1, len(s_close))), min_periods=1).mean().ffill().bfill()
    boll_mid = s_close.rolling(window=min(20, max(1, len(s_close))), min_periods=1).mean().ffill().bfill()
    boll_std = s_close.rolling(window=min(20, max(1, len(s_close))), min_periods=1).std(ddof=0).fillna(0.0)
    df_full["boll_mid"], df_full["boll_up"], df_full["boll_dn"] = boll_mid, boll_mid + 2 * boll_std, boll_mid - 2 * boll_std
    ema3, ema15, ema30 = s_close.ewm(span=3, adjust=False).mean(), s_close.ewm(span=15, adjust=False).mean(), s_close.ewm(span=30, adjust=False).mean()
    成立 = (ema3 > ema15) & (ema15 < s_close) & ((ema15 / ema30 - 1) * 100 > 0.0) & (ema15 > ema30)
    不成立 = (~(ema3 > ema15)) & (~(ema15 < s_close)) & ((ema15 / ema30 - 1) * 100 <= 0.0) & (~(ema15 > ema30))
    df_full["red_days"] = 0
    df_full["green_days"] = 0
    df_full["is_buy_signal"] = 成立 & (~成立.shift(1, fill_value=False))
    df_full["is_sell_signal"] = 不成立 & (~不成立.shift(1, fill_value=False))
    df_full["band_macd_dif"] = s_close.ewm(span=5, adjust=False).mean() - s_close.ewm(span=10, adjust=False).mean()
    df_full["band_macd_dem"] = df_full["band_macd_dif"].ewm(span=5, adjust=False).mean()
    df_full["band_macd_osc"] = (df_full["band_macd_dif"] - df_full["band_macd_dem"]) * 2
    df_full["band_bias_val_rev"] = -((s_close - df_full["ma_20"]) / (df_full["ma_20"] + 1e-8)) * 100
    df_full["mtm_val"] = (s_close - s_close.shift(10)).bfill()
    df_full["mtm_ma1"] = df_full["mtm_val"]
    df_full["macd_dif"] = s_close.ewm(span=12, adjust=False).mean() - s_close.ewm(span=26, adjust=False).mean()
    df_full["macd_dem"] = df_full["macd_dif"].ewm(span=9, adjust=False).mean()
    df_full["macd_osc"] = (df_full["macd_dif"] - df_full["macd_dem"]) * 2
    df_full["bias_val"] = ((s_close - df_full["ma_60"]) / (df_full["ma_60"] + 1e-8)) * 100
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
    qt = df_full["vol"].rolling(3, min_periods=1).mean().fillna(0.0)
    qt_ma = qt.rolling(QT_SMOOTH_WINDOW, min_periods=1).mean().bfill().fillna(0.0)
    qt_ratio = (qt / qt_ma.replace(0.0, np.nan)).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    df_full["qt"], df_full["qt_ma"], df_full["qt_ratio"] = qt, qt_ma, qt_ratio
    df_full["qt_color"] = ["#FF3333" if r >= QT_SPIKE_RATIO else "#00FFFF" for r in qt_ratio]
    df_full["qt_label"] = [f"Q/T({r:.2f}x)" for r in qt_ratio]
    df_full["vol_ma5"] = df_full["vol"].rolling(5, min_periods=1).mean().bfill()
    df_full["vol_ma20"] = df_full["vol"].rolling(20, min_periods=1).mean().bfill()
    df_full["long_trend"] = (ema15 / ema30 - 1) * 100 > 0

    pan_shift = max(0, int(pan_offset or 0))
    if pan_shift > 0 and len(df_full) > target_days:
        end_idx = max(target_days, len(df_full) - pan_shift)
        df_show = df_full.iloc[max(0, end_idx - target_days):end_idx].reset_index(drop=True)
    else:
        df_show = df_full.tail(target_days).reset_index(drop=True)

    cur_vol = float(df_show["vol"].iloc[-1]) if not df_show.empty else 0.0
    cur_20ma = float(df_show["vol_ma20"].iloc[-1]) if not df_show.empty and float(df_show["vol_ma20"].iloc[-1]) > 0 else 1.0
    cache_dict = load_local_cache_cached()
    big_holder, sheep_holder, _, _ = get_holder_series_for_stock(stock_id, len(df_show), cache_dict=cache_dict)
    return df_show, big_holder, sheep_holder, cur_vol, cur_20ma, cur_vol / cur_20ma

def _eval_qt_bottom_accum_metrics(df_stock, min_streak=3, min_qt_ratio=1.0):
    if df_stock is None or len(df_stock) < (min_streak + 1) or "qt" not in df_stock.columns:
        return None
    qt_vals = pd.to_numeric(df_stock["qt"], errors="coerce").dropna().values
    qt_ma_s = pd.to_numeric(df_stock.get("qt_ma", pd.Series(qt_vals)), errors="coerce").dropna()
    if len(qt_vals) < (min_streak + 1) or len(qt_ma_s) < 1:
        return None
    streak = 0
    for i in range(len(qt_vals) - 1, 0, -1):
        if qt_vals[i] > qt_vals[i - 1]:
            streak += 1
        else:
            break
    qt_now, qt_ma_now = float(qt_vals[-1]), float(qt_ma_s.iloc[-1])
    qt_ma_prev = float(qt_ma_s.iloc[-2]) if len(qt_ma_s) >= 2 else qt_ma_now
    qt_ratio_now = float(pd.to_numeric(df_stock["qt_ratio"], errors="coerce").iloc[-1]) if "qt_ratio" in df_stock.columns else (qt_now / qt_ma_now if qt_ma_now > 0 else 0.0)
    return {
        "passed": bool(streak >= min_streak and qt_now > qt_ma_now and qt_ratio_now >= min_qt_ratio and qt_ma_now >= qt_ma_prev),
        "qt_now": int(round(qt_now)),
        "qt_ma_now": int(round(qt_ma_now)),
        "qt_ratio": round(qt_ratio_now, 2),
        "qt_streak": int(streak),
    }

def _filter_chip_candidates(is_golden, th_val):
    results_list = []
    cache_dict = load_local_cache_cached()
    for _, row in stock_df.iterrows():
        s_id = _clean_code(row["代碼"])
        if s_id == "99991":
            continue
        big_h, sheep_h, w_dates, _ = get_holder_series_for_stock(s_id, 10, cache_dict=cache_dict)
        if len(big_h) < 2:
            continue
        v_1w_big = float(big_h[-1]) - float(big_h[-2])
        cond = (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val))
        if cond:
            results_list.append({
                "代碼": s_id,
                "名稱": str(row["名稱"]).strip(),
                "訊號": "大戶增" if v_1w_big > 0 else "大戶減",
                "近1週大戶變動": round(v_1w_big, 2),
                "最新大戶%": round(float(big_h[-1]), 2),
                "最新散戶%": round(float(sheep_h[-1]), 2),
                "日期": w_dates[-1] if w_dates else "",
                "神秘金字塔": _pyramid_link(s_id),
            })
    results_list.sort(key=lambda x: x["近1週大戶變動"], reverse=is_golden)
    return results_list[:10]

# ---------------------------------------------------------
# 6. Session State 與換股輔助
# ---------------------------------------------------------
DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 60 if IS_MOBILE_UI else 100,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 20,
    "k_pan_offset": 0,
    "ma_active_map": {"5": False, "10": False, "20": False, "35": True, "60": False, "120": False, "200": False, "分割": False, "布林": False},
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
    st.session_state.selected_index = (int(st.session_state.get("selected_index", 0)) + delta) % n_stocks
    st.session_state.k_pan_offset = 0
    st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
    st.rerun()

# ---------------------------------------------------------
# 7. 頂部導航列
# ---------------------------------------------------------
AUTO_FLIP_SECONDS = 15
flip_on = bool(st.session_state.auto_flip_active)
_eps_codes, _eps_color_map, _growth_5y_codes = load_eps_gt1_meta()

if IS_MOBILE_UI:
    m_row1 = st.columns([0.001, 1.38, 0.72, 0.78, 0.88], gap="small")
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor" style="display:none;"></span>', unsafe_allow_html=True)
    with m_row1[1]:
        cur_idx_m = min(int(st.session_state.get("selected_index", 0)), len(stock_options) - 1)
        selected_stock = st.selectbox("股票選單", stock_options, index=cur_idx_m, label_visibility="collapsed", key=f"m_stock_{st.session_state.stock_select_version}")
        stock_parts = selected_stock.split()
        stock_id, stock_name = stock_parts[0], (stock_parts[1] if len(stock_parts) > 1 else "")
    with m_row1[2]:
        _m_meta = get_eps_gt1_badge(stock_id, _eps_codes, _eps_color_map, _growth_5y_codes)
        _m_badge_html = _m_meta["badge_html"] or '<span style="font-size:10px;color:#64748B;">EPS≤1</span>'
        st.markdown(f'<div style="display:flex;align-items:center;justify-content:center;height:32px;background:#141619;border:1px solid #334155;border-radius:6px;">{_m_badge_html}</div>', unsafe_allow_html=True)
    with m_row1[3]:
        actual_chart_period = st.selectbox("週期", ["日線", "周", "月線", "5分", "15分", "30分", "60分"], index=0, label_visibility="collapsed", key="select_period_dropdown_top")
    with m_row1[4]:
        with st.popover("功能", use_container_width=True):
            for lbl, mode, k in [("📈 K線圖", "📈 個股籌碼圖表", "m_c"), ("⚡ 策略", "⚡ 9大策略選股", "m_s"), ("📋 明細", "📋 大戶總表", "m_t"), ("📊 基本面", "📊 基本面與圖表", "m_f")]:
                if st.button(lbl, key=k, use_container_width=True):
                    st.session_state.app_mode_state = mode
                    st.rerun()
else:
    top_cols = st.columns([0.95, 1.48, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30], vertical_alignment="center")
    _eps_slot = top_cols[0].empty()
    with top_cols[1]:
        cur_idx = min(int(st.session_state.get("selected_index", 0)), len(stock_options) - 1)
        selected_stock = st.selectbox("股票選單", stock_options, index=cur_idx, label_visibility="collapsed", key=f"stock_select_box_top_{st.session_state.stock_select_version}")
        st.session_state.selected_index = stock_options.index(selected_stock) if selected_stock in stock_options else 0
        stock_parts = selected_stock.split()
        stock_id, stock_name = stock_parts[0], (stock_parts[1] if len(stock_parts) > 1 else "")
    _meta = get_eps_gt1_badge(stock_id, _eps_codes, _eps_color_map, _growth_5y_codes)
    _eps_slot.markdown(f'<div style="display:flex;align-items:center;justify-content:center;height:38px;background:#141619;border:1px solid rgba(255,255,0,0.5);border-radius:10px;">{_meta["badge_html"]}</div>', unsafe_allow_html=True)
    with top_cols[2]:
        if st.button("上一檔", key="top_pgup_btn", use_container_width=True):
            step_stock_index(-1, len(stock_options))
    with top_cols[3]:
        if st.button("下一檔", key="top_pgdn_btn", use_container_width=True):
            step_stock_index(+1, len(stock_options))
    with top_cols[4]:
        if st.button(f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱", key="top_auto_flip_btn", use_container_width=True):
            st.session_state.auto_flip_active = not flip_on
            st.rerun()
    with top_cols[5]:
        actual_chart_period = st.selectbox("週期", ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"], index=0, label_visibility="collapsed", key="select_period_dropdown_top")
    for nav_label, target_mode, nav_key, col_idx in [
        ("📈 K 線 圖", "📈 個股籌碼圖表", "top_go_chart", 6),
        ("⚡ 選股策略", "⚡ 9大策略選股", "top_go_strat", 7),
        ("📋 大戶明細", "📋 大戶總表", "top_go_table", 8),
        ("📊 基本面", "📊 基本面與圖表", "top_go_fund", 9),
    ]:
        with top_cols[col_idx]:
            if st.button(nav_label, use_container_width=True, key=nav_key):
                st.session_state.app_mode_state = target_mode
                st.rerun()

app_mode = st.session_state.app_mode_state

if app_mode != "📈 個股籌碼圖表":
    st.markdown("<style>html,body,[data-testid='stAppViewContainer'],.main,.block-container{height:auto!important;max-height:none!important;overflow-y:auto!important;}</style>", unsafe_allow_html=True)

# =========================================================
# 分頁一：📈 個股籌碼圖表
# =========================================================
if app_mode == "📈 個股籌碼圖表":
    selected_indicator = st.session_state.get("pills_ind") or "組合"
    if not IS_MOBILE_UI:
        c_ma, c_ind, c_bars = st.columns([1.02, 0.92, 1.26])
        with c_ma:
            ma_cols = st.columns(9, gap="small")
            for idx_m, m_key in enumerate(["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]):
                with ma_cols[idx_m]:
                    if st.button(m_key, key=f"ma_toggle_{m_key}", use_container_width=True):
                        st.session_state.ma_active_map[m_key] = not st.session_state.ma_active_map.get(m_key, False)
                        st.rerun()
        with c_ind:
            selected_indicator = st.pills("指標", INDICATOR_BUTTONS, default=selected_indicator, selection_mode="single", label_visibility="collapsed", key="pills_ind") or "組合"
        with c_bars:
            b_cols = st.columns([0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.9])
            for i_p, p_v in enumerate([120, 250, 500]):
                with b_cols[i_p]:
                    if st.button(str(p_v), key=f"p_{p_v}", use_container_width=True):
                        st.session_state.k_bars_count = p_v
                        st.session_state.k_pan_offset = 0
                        st.rerun()
            with b_cols[3]:
                if st.button("↓縮", key="z_in", use_container_width=True):
                    st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, -1)
                    st.rerun()
            with b_cols[4]:
                if st.button("↑擴", key="z_out", use_container_width=True):
                    st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, +1)
                    st.rerun()
            with b_cols[5]:
                if st.button("←平", key="p_l", use_container_width=True):
                    st.session_state.k_pan_offset += max(5, st.session_state.k_bars_count // 6)
                    st.rerun()
            with b_cols[6]:
                st.markdown(f"<div style='color:#00FFFF;font-size:10px;font-weight:bold;text-align:right;'>K線:{st.session_state.k_bars_count}</div>", unsafe_allow_html=True)

    df, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio = get_continuous_stock_df(
        stock_id, target_days=int(st.session_state.k_bars_count), period_type=actual_chart_period, pan_offset=int(st.session_state.k_pan_offset)
    )
    plt.style.use("dark_background")
    fig, axes = plt.subplots(4 if selected_indicator in ("波段", "組合", "組合1", "組合2", "組合3") else 3, 1, figsize=(12.6, 4.35), sharex=True, gridspec_kw={"hspace": 0.05})
    fig.patch.set_facecolor(BG_COLOR)
    x = np.arange(len(df))
    colors = [BAR_UP_COLOR if c >= o else BAR_DOWN_COLOR for o, c in zip(df["open"], df["close"])]
    axes[0].vlines(x, df["low"], df["high"], color=colors, linewidth=0.75)
    axes[0].bar(x, np.maximum(np.abs(df["close"] - df["open"]), 0.01), bottom=np.minimum(df["open"], df["close"]), width=0.78, color=colors)
    for k, flag in st.session_state.ma_active_map.items():
        if flag and f"ma_{k}" in df.columns:
            axes[0].plot(x, df[f"ma_{k}"], linewidth=MA_LINE_WIDTH, color=MA_COLOR_MAP.get(k, "#00FFFF"))
    axes[0].set_title(f"[{stock_id}] {stock_name} ({actual_chart_period})", color="#FFFFFF", fontsize=10, loc="left")
    axes[-1].bar(x, df["vol"], color=colors, width=0.75)
    fig.tight_layout(pad=0.3)
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=BG_COLOR)
    plt.close(fig)
    st.image(buf.getvalue(), use_container_width=True)

# =========================================================
# 分頁二：⚡ 9大策略選股
# =========================================================
elif app_mode == "⚡ 9大策略選股":
    strat_cols = st.columns(len(ALL_STRATEGIES))
    for idx, strat_name in enumerate(ALL_STRATEGIES):
        with strat_cols[idx]:
            if st.button(f"🔥 {strat_name}" if st.session_state.selected_synth_strat == strat_name else strat_name, key=f"strat_btn_{idx}", use_container_width=True):
                st.session_state.selected_synth_strat = strat_name
                st.rerun()

    selected_strat = st.session_state.selected_synth_strat
    if selected_strat == "5年EPS連增":
        eps_list_path = Path(__file__).resolve().parent / "data" / "eps_5y_growth_list.csv"
        if eps_list_path.is_file():
            raw_strat_df = pd.read_csv(eps_list_path, dtype={"代碼": str}, encoding="utf-8-sig")
        else:
            _eps_gt1, _, _growth_5y = load_eps_gt1_meta()
            raw_strat_df = pd.DataFrame([{"策略名稱": selected_strat, "代碼": c, "名稱": ID_TO_NAME.get(c, "")} for c in sorted(_eps_gt1 & _growth_5y)])
    elif os.path.exists(OUTPUT_CSV):
        df_res = pd.read_csv(OUTPUT_CSV, dtype={"代碼": str})
        raw_strat_df = df_res[df_res["策略名稱"] == selected_strat].copy() if "策略名稱" in df_res.columns else pd.DataFrame()
    else:
        raw_strat_df = pd.DataFrame()

    if raw_strat_df.empty:
        st.info(f"【{selected_strat}】目前尚無符合標的。")
    else:
        if "代碼" in raw_strat_df.columns and "名稱" not in raw_strat_df.columns:
            raw_strat_df["名稱"] = raw_strat_df["代碼"].astype(str).str.zfill(4).map(ID_TO_NAME).fillna("")
        event = st.dataframe(raw_strat_df, use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row")
        sel = event.selection.rows if hasattr(event, "selection") else []
        if sel:
            raw_code = str(raw_strat_df.iloc[sel[0]]["代碼"]).strip()
            st.markdown("---")
            g1, g2 = st.columns(2)
            with g1:
                st.markdown('<span class="strat-goto-anchor"></span>', unsafe_allow_html=True)
                if st.button(f"📈 直達 {raw_code} K線圖", use_container_width=True):
                    _jump_to_chart_with_code(raw_code)
            with g2:
                if st.button(f"📊 直達 {raw_code} 基本面", use_container_width=True):
                    idx = find_stock_index_by_code(raw_code)
                    if idx != -1:
                        st.session_state.selected_index = idx
                        st.session_state.stock_select_version += 1
                    st.session_state.app_mode_state = "📊 基本面與圖表"
                    st.rerun()

# =========================================================
# 分頁三：📋 大戶總表
# =========================================================
elif app_mode == "📋 大戶總表":
    st.markdown('<p class="sub-header-14">⚡ 大戶與羊群秒速籌碼選股（前 10 檔）</p>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.4, 1.3, 1.3])
    with c1:
        cross_type = st.radio("型態", ["🚀 黃金交叉 (大戶增)", "⚠️ 死亡交叉 (大戶減)"], horizontal=True, label_visibility="collapsed")
    with c2:
        th_val = st.number_input("近1週大戶變動 (>=", min_value=-20.0, max_value=50.0, value=float(st.session_state.chip_1w_threshold_val), step=0.05, format="%.2f")
        st.session_state.chip_1w_threshold_val = float(th_val)
    with c3:
        if st.button("🚀 執行籌碼過濾（前10檔）", type="primary", use_container_width=True):
            st.session_state.screened_results = _filter_chip_candidates("黃金交叉" in cross_type, float(th_val))

    if st.session_state.screened_results:
        df_chip = pd.DataFrame(st.session_state.screened_results)
        ev = st.dataframe(df_chip, use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row")
        rows = ev.selection.rows if hasattr(ev, "selection") else []
        if rows:
            _jump_to_chart_with_code(str(df_chip.iloc[rows[0]]["代碼"]).strip())

    if os.path.exists(EXCEL_FILENAME):
        try:
            df_top15 = pd.read_excel(EXCEL_FILENAME, sheet_name="大戶增幅前15名", header=1)
            st.markdown('<p class="sub-header-14">📋 籌碼增幅榜</p>', unsafe_allow_html=True)
            st.dataframe(df_top15, use_container_width=True, hide_index=True)
        except Exception as e:
            st.warning(f"讀取 {EXCEL_FILENAME} 失敗：{e}")

# =========================================================
# 分頁四：📊 基本面與圖表（含 99991 獨立估值線）
# =========================================================
elif app_mode == "📊 基本面與圖表":
    if str(stock_id).strip() == "99991":
        _mkt_csv = load_market_valuation_benchmark_csv() or {}
        _base_cap = float(_mkt_csv.get("base_cap_t") or 98.0)
        _base_pts = float(_mkt_csv.get("base_idx_pts") or 28000.0)
        _est_pr = float(_mkt_csv.get("est_profit_t") or 4.9)
        hist_idx = fetch_raw_history("99991", "日線", 5)
        _cur_pts = float(hist_idx[-1]["close"]) if hist_idx else _base_pts
        _cur_cap = (_cur_pts / _base_pts) * _base_cap if _base_pts > 0 else _base_cap
        _cur_pe = _cur_cap / _est_pr if _est_pr > 0 else 0.0
        _mults = [10, 15, 20, 25, 30]
        _cap_cells = [f"{_est_pr * m:.1f}" for m in _mults]
        _exact_pts_cells = [f"{(_est_pr * m / _base_cap) * _base_pts:,.2f}" for m in _mults]
        _approx_pts_cells = [f"{int(round((_est_pr * m / _base_cap) * _base_pts / 10.0) * 10):,}" for m in _mults]
        _zone_name = "特價區" if _cur_pe <= 10 else ("便宜區" if _cur_pe <= 15 else ("合理區" if _cur_pe <= 20 else ("昂貴區" if _cur_pe <= 25 else "瘋狂區")))
        st.markdown(f"### 🌐 台股大盤企業價值估值線（99991 加權指數）｜目前推估 PE：`{_cur_pe:.2f}x`（{_zone_name}）")
        st.dataframe(pd.DataFrame({
            "估值區間": ["特價區", "便宜區", "合理區", "昂貴區", "瘋狂區"],
            "本益比倍數": [f"{m}x" for m in _mults],
            "對應市值(兆)": [f"{c} 兆" for c in _cap_cells],
            "精準點位": _exact_pts_cells,
            "整十點位": _approx_pts_cells,
        }), use_container_width=True, hide_index=True)
    else:
        st.markdown(f"### 📊 [{stock_id}] {stock_name} 基本面與估值總覽")
        csv_candidates = [
            Path(__file__).resolve().parent / "股票應用程式" / "資料" / "基本面與估價總表.csv",
            Path(__file__).resolve().parent / "data" / "基本面與估價總表.csv",
            Path(__file__).resolve().parent / "基本面與估價總表.csv",
        ]
        found_df = None
        for p in csv_candidates:
            if p.is_file():
                try:
                    df_f = pd.read_csv(p, dtype=str, encoding="utf-8-sig")
                    code_col = next((c for c in df_f.columns if "代碼" in c or "代號" in c), None)
                    if code_col:
                        hit = df_f[df_f[code_col].astype(str).str.strip().isin(_code_candidates(stock_id))]
                        if not hit.empty:
                            found_df = hit
                            break
                except Exception:
                    pass
        if found_df is not None and not found_df.empty:
            st.dataframe(found_df.T, use_container_width=True)
        else:
            st.info("尚未在本機/專案找到該股的 `基本面與估價總表.csv` 紀錄，可先執行財報管線更新。")
