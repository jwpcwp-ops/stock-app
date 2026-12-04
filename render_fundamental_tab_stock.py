from __future__ import annotations

from typing import Any, Dict, Optional
import numpy as np
import pandas as pd
import streamlit as st


GROWTH_CAP = 0.30  # 成長率超過 30% 時以 30% 計算


def _safe_float(val: Any, default: float = np.nan) -> float:
    """安全轉換數值為 float，無法轉換時回傳 NaN 或預設值。"""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return default
    try:
        if isinstance(val, str):
            cleaned = val.replace(",", "").replace("%", "").strip()
            if cleaned == "" or cleaned in {"-", "--", "N/A", "nan", "None"}:
                return default
            return float(cleaned)
        return float(val)
    except (ValueError, TypeError):
        return default


def _format_num(val: Any, decimals: int = 2, suffix: str = "") -> str:
    """格式化數值顯示，空值時顯示 '-'。"""
    num = _safe_float(val)
    if np.isnan(num):
        return "-"
    return f"{num:,.{decimals}f}{suffix}"


def _format_pct(val: Any, decimals: int = 2, from_ratio: bool = False) -> str:
    """格式化百分比顯示；若傳入為小數比率（如 0.15），設 from_ratio=True。"""
    num = _safe_float(val)
    if np.isnan(num):
        return "-"
    pct = num * 100.0 if from_ratio else num
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.{decimals}f}%"


def calculate_ttm_roe(quarterly_df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    """
    依「近四季單季淨利合計 / 近四季平均股東權益」計算 ROE。
    預期欄位（可依實際資料調整）：
      - period: 季別字串（如 '2026Q3'）
      - net_income: 單季淨利
      - equity: 期末股東權益
    """
    result = {
        "roe": np.nan,
        "ttm_net_income": np.nan,
        "avg_equity": np.nan,
        "quarters_used": 0,
    }
    if quarterly_df is None or quarterly_df.empty:
        return result

    df = quarterly_df.copy()
    if "net_income" not in df.columns or "equity" not in df.columns:
        return result

    df["net_income"] = pd.to_numeric(df["net_income"], errors="coerce")
    df["equity"] = pd.to_numeric(df["equity"], errors="coerce")
    df = df.dropna(subset=["net_income", "equity"]).tail(4)

    if len(df) < 4:
        return result

    ttm_net_income = float(df["net_income"].sum())
    avg_equity = float(df["equity"].mean())

    result["ttm_net_income"] = ttm_net_income
    result["avg_equity"] = avg_equity
    result["quarters_used"] = len(df)

    if avg_equity != 0:
        result["roe"] = (ttm_net_income / avg_equity) * 100.0

    return result


def calculate_capped_valuation(
    price: Any,
    eps: Any,
    book_value_per_share: Any,
    growth_rate_pct: Any,
    growth_cap_pct: float = GROWTH_CAP * 100.0,
) -> Dict[str, Any]:
    """
    計算 PE、PB、PEG 與成長率上限（預設 30%）下的調整後 PEG / 合理估值參考。
    growth_rate_pct 傳入百分比數值（例如 38.5 代表 38.5%）。
    """
    p = _safe_float(price)
    e = _safe_float(eps)
    bvps = _safe_float(book_value_per_share)
    g_raw = _safe_float(growth_rate_pct)

    pe = p / e if (not np.isnan(p) and not np.isnan(e) and e > 0) else np.nan
    pb = p / bvps if (not np.isnan(p) and not np.isnan(bvps) and bvps > 0) else np.nan

    g_capped = np.nan
    is_capped = False
    if not np.isnan(g_raw):
        is_capped = g_raw > growth_cap_pct
        g_capped = min(g_raw, growth_cap_pct)

    peg_raw = pe / g_raw if (not np.isnan(pe) and not np.isnan(g_raw) and g_raw > 0) else np.nan
    peg_capped = pe / g_capped if (not np.isnan(pe) and not np.isnan(g_capped) and g_capped > 0) else np.nan

    # 參考本益比（以 capped 成長率對應 1 倍 PEG 的簡化參考，實務可依策略調整）
    ref_pe_peg1 = g_capped if not np.isnan(g_capped) and g_capped > 0 else np.nan
    ref_fair_price = ref_pe_peg1 * e if (not np.isnan(ref_pe_peg1) and not np.isnan(e) and e > 0) else np.nan

    return {
        "pe": pe,
        "pb": pb,
        "g_raw": g_raw,
        "g_capped": g_capped,
        "is_capped": is_capped,
        "peg_raw": peg_raw,
        "peg_capped": peg_capped,
        "ref_fair_price": ref_fair_price,
    }


def _apply_tab_styles() -> None:
    """套用深色低眩光卡片與表格樣式。"""
    st.markdown(
        """
        <style>
        .fund-card {
            background-color: #161A22;
            border: 1px solid #2A3140;
            border-radius: 10px;
            padding: 14px 16px;
            margin-bottom: 10px;
        }
        .fund-label {
            color: #9AA4B2;
            font-size: 0.82rem;
            margin-bottom: 4px;
        }
        .fund-value {
            color: #F3F6FA;
            font-size: 1.35rem;
            font-weight: 700;
        }
        .fund-sub {
            color: #B8C2D0;
            font-size: 0.82rem;
            margin-top: 4px;
        }
        .pos-text { color: #FF5C5C; font-weight: 600; }
        .neg-text { color: #38D996; font-weight: 600; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_kpi_cards(summary: Dict[str, Any], roe_info: Dict[str, Any], val_info: Dict[str, Any]) -> None:
    """渲染上方核心基本面 KPI 卡片。"""
    cols = st.columns(4)

    with cols[0]:
        roe_str = _format_pct(roe_info.get("roe"), decimals=2)
        sub_str = (
            f"近4季淨利: {_format_num(roe_info.get('ttm_net_income'), 2)} | "
            f"均權益: {_format_num(roe_info.get('avg_equity'), 2)}"
            if roe_info.get("quarters_used") == 4
            else "需近4季淨利與股東權益資料"
        )
        st.markdown(
            f"""
            <div class="fund-card">
                <div class="fund-label">近四季 ROE（淨利合計 / 平均權益）</div>
                <div class="fund-value">{roe_str}</div>
                <div class="fund-sub">{sub_str}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with cols[1]:
        yoy_str = _format_pct(summary.get("rev_yoy"), decimals=2)
        mom_str = _format_pct(summary.get("rev_mom"), decimals=2)
        st.markdown(
            f"""
            <div class="fund-card">
                <div class="fund-label">最新月營收年增率（YoY）</div>
                <div class="fund-value">{yoy_str}</div>
                <div class="fund-sub">月增率 (MoM): {mom_str}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with cols[2]:
        pe_str = _format_num(val_info.get("pe"), decimals=2, suffix="x")
        pb_str = _format_num(val_info.get("pb"), decimals=2, suffix="x")
        st.markdown(
            f"""
            <div class="fund-card">
                <div class="fund-label">本益比（PE） / 股價淨值比（PB）</div>
                <div class="fund-value">{pe_str}</div>
                <div class="fund-sub">股價淨值比 (PB): {pb_str}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with cols[3]:
        peg_cap_str = _format_num(val_info.get("peg_capped"), decimals=2)
        g_raw_str = _format_pct(val_info.get("g_raw"), decimals=1)
        g_cap_str = _format_pct(val_info.get("g_capped"), decimals=1)
        cap_note = f"成長率 {g_raw_str} → 上限 {g_cap_str}" if val_info.get("is_capped") else f"採用成長率: {g_cap_str}"
        st.markdown(
            f"""
            <div class="fund-card">
                <div class="fund-label">PEG（成長率上限 30%）</div>
                <div class="fund-value">{peg_cap_str}</div>
                <div class="fund-sub">{cap_note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_detail_metrics(summary: Dict[str, Any], val_info: Dict[str, Any]) -> None:
    """渲染合約負債、自由現金流與估值補充指標。"""
    st.subheader("合約負債、現金流與估值明細")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric(
            label="合約負債（最新季）",
            value=_format_num(summary.get("contract_liability"), decimals=2),
            delta=_format_pct(summary.get("contract_liability_qoq"), decimals=2)
            if not np.isnan(_safe_float(summary.get("contract_liability_qoq")))
            else None,
        )
    with c2:
        st.metric(
            label="自由現金流（FCF）",
            value=_format_num(summary.get("fcf"), decimals=2),
            delta=_format_pct(summary.get("fcf_yoy"), decimals=2)
            if not np.isnan(_safe_float(summary.get("fcf_yoy")))
            else None,
        )
    with c3:
        st.metric(
            label="PEG=1 參考價格（30% 成長上限）",
            value=_format_num(val_info.get("ref_fair_price"), decimals=2, suffix=" 元"),
            delta=f"原始 PEG: {_format_num(val_info.get('peg_raw'), 2)}"
            if not np.isnan(_safe_float(val_info.get("peg_raw")))
            else None,
        )


def _render_tables(
    quarterly_df: Optional[pd.DataFrame],
    revenue_df: Optional[pd.DataFrame],
) -> None:
    """渲染近季財報與月營收明細表。"""
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### 近季財報與 ROE 計算明細")
        if quarterly_df is not None and not quarterly_df.empty:
            st.dataframe(quarterly_df, use_container_width=True, hide_index=True)
        else:
            st.info("目前尚未提供近季財報資料表（quarterly_df）。")

    with col_right:
        st.markdown("#### 月營收與年增率明細")
        if revenue_df is not None and not revenue_df.empty:
            st.dataframe(revenue_df, use_container_width=True, hide_index=True)
        else:
            st.info("目前尚未提供月營收資料表（revenue_df）。")


def render_fundamental_tab_stock(
    ticker: str,
    stock_name: str = "",
    summary: Optional[Dict[str, Any]] = None,
    quarterly_df: Optional[pd.DataFrame] = None,
    revenue_df: Optional[pd.DataFrame] = None,
) -> None:
    """
    渲染個股基本面分頁主入口。

    參數說明：
      - ticker: 股票代號（如 '2330'）
      - stock_name: 股票名稱（如 '台積電'）
      - summary: 單檔摘要字典，可含 price, eps, bvps, growth_rate_pct,
        rev_yoy, rev_mom, contract_liability, contract_liability_qoq, fcf, fcf_yoy
      - quarterly_df: 近季財報 DataFrame（建議含 period, net_income, equity, eps）
      - revenue_df: 月營收 DataFrame（建議含 year_month, revenue, yoy, mom）
    """
    _apply_tab_styles()
    summary = summary or {}

    title_text = f"{ticker} {stock_name}".strip()
    st.markdown(f"### 基本面總覽 — {title_text}")

    roe_info = calculate_ttm_roe(quarterly_df)
    val_info = calculate_capped_valuation(
        price=summary.get("price"),
        eps=summary.get("eps"),
        book_value_per_share=summary.get("bvps"),
        growth_rate_pct=summary.get("growth_rate_pct"),
    )

    _render_kpi_cards(summary, roe_info, val_info)
    st.divider()
    _render_detail_metrics(summary, val_info)
    st.divider()
    _render_tables(quarterly_df, revenue_df)


# --- 獨立測試用範例（若直接執行此檔可預覽畫面） ---
if __name__ == "__main__":
    st.set_page_config(page_title="基本面分頁預覽", layout="wide")

    sample_summary = {
        "price": 1050.0,
        "eps": 42.5,
        "bvps": 145.0,
        "growth_rate_pct": 36.0,  # 超過 30%，將自動以 30% 計算 PEG 與參考價
        "rev_yoy": 28.4,
        "rev_mom": 4.2,
        "contract_liability": 1850.5,
        "contract_liability_qoq": 6.8,
        "fcf": 4120.0,
        "fcf_yoy": 19.5,
    }

    sample_q_df = pd.DataFrame(
        [
            {"季別": "2025Q4", "單季淨利": 2380.0, "股東權益": 34200.0, "單季EPS": 9.18},
            {"季別": "2026Q1", "單季淨利": 2510.0, "股東權益": 35600.0, "單季EPS": 9.68},
            {"季別": "2026Q2", "單季淨利": 2690.0, "股東權益": 37100.0, "單季EPS": 10.38},
            {"季別": "2026Q3", "單季淨利": 2890.0, "股東權益": 38900.0, "單季EPS": 11.15},
        ]
    )

    # 重新對應英文欄位供計算函式使用
    calc_q_df = sample_q_df.rename(
        columns={
            "季別": "period",
            "單季淨利": "net_income",
            "股東權益": "equity",
        }
    )

    sample_rev_df = pd.DataFrame(
        [
            {"年月": "2026-08", "單月營收": 2508.7, "年增率(%)": 33.0, "月增率(%)": -2.4},
            {"年月": "2026-09", "單月營收": 2714.8, "年增率(%)": 39.6, "月增率(%)": 8.2},
            {"年月": "2026-10", "單月營收": 3142.4, "年增率(%)": 29.2, "月增率(%)": 15.7},
            {"年月": "2026-11", "單月營收": 2980.0, "年增率(%)": 28.4, "月增率(%)": -5.2},
        ]
    )

    render_fundamental_tab_stock(
        ticker="2330",
        stock_name="台積電",
        summary=sample_summary,
        quarterly_df=calc_q_df,
        revenue_df=sample_rev_df,
    )
