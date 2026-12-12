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
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# 3. 股票清單與 Session State 初始化
# ---------------------------------------------------------
@st.cache_data
def load_stock_list():
    try:
        df = pd.read_excel("StockIDs.xlsx", sheet_name="StockIDs", dtype={"代碼": str})
        df["代碼"] = df["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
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

DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 80 if IS_MOBILE_UI else 100,
    "mobile_k_inited": IS_MOBILE_UI,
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

def step_stock_index(delta: int, total_count: int = None):
    n_stocks = len(stock_options) if total_count is None else int(total_count)
    if n_stocks <= 0:
        return
    cur_idx = int(st.session_state.get("selected_index", 0)) % n_stocks
    next_idx = (cur_idx + delta) % n_stocks
    st.session_state.selected_index = next_idx
    st.session_state.k_pan_offset = 0
    st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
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
                st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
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
            }}
          }}

          try {{
            if (window.parent && window.parent.__fxKeyHandler) {{
              window.parent.document.removeEventListener("keydown", window.parent.__fxKeyHandler, true);
            }}
            window.parent.__fxKeyHandler = handleKey;
            window.parent.document.addEventListener("keydown", handleKey, true);
          }} catch (e) {{}}

          if (window.parent && window.parent.__fxFlipTimer) {{
            clearInterval(window.parent.__fxFlipTimer);
            window.parent.__fxFlipTimer = null;
          }}

          if (autoActive) {{
            window.parent.__fxFlipTimer = setInterval(function() {{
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
# 4. 頂部工具列（手機版已刪除自動翻閱按鈕開關；電腦版維持動態秒數翻閱）
# ---------------------------------------------------------
AUTO_FLIP_MIN_SEC = 5
AUTO_FLIP_MAX_SEC = 120
AUTO_FLIP_STEP_SEC = 5
flip_on = bool(st.session_state.auto_flip_active)

if IS_MOBILE_UI:
    if not st.session_state.get("mobile_k_inited", False):
        st.session_state.k_bars_count = 80
        st.session_state.mobile_k_inited = True

    if st.session_state.selected_index >= len(stock_options):
        st.session_state.selected_index = 0

    m_row1 = st.columns([0.46, 0.34, 0.20], gap="small")
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor"></span>', unsafe_allow_html=True)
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

    with m_row1[1]:
        actual_chart_period = st.selectbox(
            "週期",
            ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0,
            label_visibility="collapsed",
            key="select_period_dropdown_top",
        )

    with m_row1[2]:
        with st.popover("PgUp/Dn", use_container_width=True):
            c_pg1, c_pg2 = st.columns(2, gap="small")
            with c_pg1:
                if st.button("⬆ PgUp", key="m_pgup_btn", use_container_width=True):
                    step_stock_index(-1, len(stock_options))
            with c_pg2:
                if st.button("⬇ PgDn", key="m_pgdn_btn", use_container_width=True):
                    step_stock_index(+1, len(stock_options))

    _ind_default_m = st.session_state.default_indicator_override or "組合2"
    _ind_idx_m = (
        INDICATOR_BUTTONS.index(_ind_default_m)
        if _ind_default_m in INDICATOR_BUTTONS
        else 3
    )

    m_row2 = st.columns([0.62, 0.38], gap="small")
    with m_row2[0]:
        st.markdown('<span class="iphone-row2-anchor"></span>', unsafe_allow_html=True)
        selected_indicator = st.pills(
            "指標組合",
            INDICATOR_BUTTONS,
            default=INDICATOR_BUTTONS[_ind_idx_m],
            selection_mode="single",
            label_visibility="collapsed",
            key=f"m_ind_pills_{st.session_state.default_indicator_override or 'def'}",
        ) or INDICATOR_BUTTONS[_ind_idx_m]

    with m_row2[1]:
        _mode_short = {
            "📈 個股籌碼圖表": "📈 K線",
            "⚡ 9大策略選股": "⚡ 策略",
            "📋 大戶總表": "📋 大戶",
            "📊 基本面與圖表": "📊 基本面",
        }.get(st.session_state.app_mode_state, "📈 K線")
        with st.popover(_mode_short, use_container_width=True):
            for nav_label, target_mode, m_nav_key in [
                ("📈 K 線 圖", "📈 個股籌碼圖表", "m_go_chart"),
                ("⚡ 選股策略", "⚡ 9大策略選股", "m_go_strat"),
                ("📋 大戶明細", "📋 大戶總表", "m_go_table"),
                ("📊 基本面", "📊 基本面與圖表", "m_go_fund"),
            ]:
                if st.button(nav_label, key=m_nav_key, use_container_width=True):
                    st.session_state.app_mode_state = target_mode
                    st.rerun()
            st.markdown("---")
            _ma_labels_m = ["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]
            _m_cols = st.columns(3, gap="small")
            for _mi, _mk in enumerate(_ma_labels_m):
                with _m_cols[_mi % 3]:
                    _cur_on = bool(st.session_state.ma_active_map.get(_mk, False))
                    if st.button(f"{'●' if _cur_on else '○'}{_mk}", key=f"m_ma_{_mk}", use_container_width=True):
                        st.session_state.ma_active_map[_mk] = not _cur_on
                        st.rerun()

else:
    # === 桌機頂部導航列（保留自動翻閱開關與動態秒數調整） ===
    flip_sec_cur = int(st.session_state.get("auto_flip_interval", 20))
    flip_sec_cur = max(AUTO_FLIP_MIN_SEC, min(AUTO_FLIP_MAX_SEC, flip_sec_cur))
    flip_sec_options = list(range(AUTO_FLIP_MIN_SEC, AUTO_FLIP_MAX_SEC + 1, AUTO_FLIP_STEP_SEC))
    if flip_sec_cur not in flip_sec_options:
        flip_sec_options.append(flip_sec_cur)
        flip_sec_options.sort()

    top_cols = st.columns([1.70, 0.42, 0.42, 0.96, 0.56, 0.84, 1.18, 1.18, 1.00, 1.24])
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
        flip_label = f"⏸ 停住({flip_sec_cur}s)" if flip_on else f"▶ {flip_sec_cur}s翻閱"
        if st.button(
            flip_label,
            key="top_auto_flip_btn",
            use_container_width=True,
            help=f"每{flip_sec_cur}秒自動切下一檔，點一下即停住",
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
        picked_flip_sec = st.selectbox(
            "翻閱秒數",
            flip_sec_options,
            index=flip_sec_options.index(flip_sec_cur),
            format_func=lambda s: f"{s}s",
            label_visibility="collapsed",
            key="top_auto_flip_sec_select",
            help="動態調整電腦版自動翻閱秒數",
        )
        st.session_state.auto_flip_interval = int(picked_flip_sec)

    with top_cols[5]:
        actual_chart_period = st.selectbox(
            "週期",
            ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0,
            label_visibility="collapsed",
            key="select_period_dropdown_top",
        )

    nav_items = [
        ("📈 K 線 圖", "📈 個股籌碼圖表", "top_go_chart", 6),
        ("⚡ 選股策略", "⚡ 9大策略選股", "top_go_strat", 7),
        ("📋 大戶明細", "📋 大戶總表", "top_go_table", 8),
        ("📊 基本面", "📊 基本面與圖表", "top_go_fund", 9),
    ]
    for nav_label, target_mode, nav_key, col_idx in nav_items:
        with top_cols[col_idx]:
            if st.button(nav_label, use_container_width=True, key=nav_key):
                st.session_state.auto_flip_active = False
                st.session_state.app_mode_state = target_mode
                st.rerun()

    mount_keyboard_and_auto_flip(
        len(stock_options),
        bool(st.session_state.auto_flip_active),
        int(st.session_state.get("auto_flip_interval", 20)),
    )
