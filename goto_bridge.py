# goto_bridge.py — 篩選結果跳轉到 APP 內個股的小外掛
import re
import streamlit as st


def clean_code(code: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", str(code or "")).upper()


def consume_goto_code() -> str:
    """讀取網址 ?goto=2330，只觸發一次，回傳代號（沒有就回傳空字串）。"""
    qp = st.query_params
    raw = qp.get("goto") or ""
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    code = clean_code(raw)
    if code and st.session_state.get("_goto_consumed") != code:
        st.session_state["_goto_consumed"] = code
        return code
    return ""


def render_goto_links(codes: list[str], label_prefix: str = "查看 "):
    """在篩選結果下方產生可點跳轉的連結。"""
    clean_codes = []
    for c in codes:
        cc = clean_code(c)
        if cc and cc not in clean_codes:
            clean_codes.append(cc)
    if not clean_codes:
        return
    cols = st.columns(min(len(clean_codes), 6))
    for i, code in enumerate(clean_codes[:18]):
        with cols[i % len(cols)]:
            st.markdown(f"[{label_prefix}{code}](?goto={code})")
