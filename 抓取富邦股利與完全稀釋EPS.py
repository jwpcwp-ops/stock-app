# -*- coding: utf-8 -*-
import re
import time
from datetime import datetime
import pandas as pd
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TEST_CODES = ["1101", "1102", "1103", "1104", "1108", "1109", "1110"]
MAX_VALID_YEAR = datetime.now().year  # 以今年為上限（2026），不讓未來年份推歪欄位


def clean_num(text):
    if text is None:
        return None
    s = str(text).replace(",", "").replace("−", "-").replace("－", "-").replace("—", "-").strip()
    if not s or s in ("--", "-", "N/A", "nan", "None", ""):
        return None
    try:
        if s.startswith("(") and s.endswith(")"):
            return -float(s[1:-1].strip())
        return float(s)
    except Exception:
        return None


def parse_year(text):
    if not text:
        return None
    s = str(text).strip()
    if re.search(r"\d{2,4}[/-]\d{1,2}[/-]\d{1,2}", s):
        return None
    m_ad = re.search(r"\b(20\d{2}|19\d{2})\b", s)
    if m_ad:
        yr = int(m_ad.group(1))
        return str(yr) if 2000 <= yr <= MAX_VALID_YEAR else None
    m_roc = re.search(r"(?:民國)?\s*(\d{2,3})\s*年?", s)
    if m_roc:
        roc = int(m_roc.group(1))
        if 89 <= roc <= (MAX_VALID_YEAR - 1911):
            return str(roc + 1911)
    return None


def extract_rows(soup):
    rows = []
    for rb in soup.select("div.table-row"):
        cells = [c.get_text(" ", strip=True) for c in rb.select("span.table-cell")]
        if cells:
            rows.append(cells)
    if rows:
        return rows
    for tr in soup.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if cells:
            rows.append(cells)
    return rows


def test_one_stock(sess, code):
    div_map = {}
    eps_map = {}

    # 1. 富邦股利 zcc_{code}.djhtm
    url_div = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{code}.djhtm"
    try:
        r = sess.get(url_div, timeout=15, verify=False)
        r.encoding = "big5"
        rows = extract_rows(BeautifulSoup(r.text, "lxml"))

        # 印出前幾列與表頭，方便對照欄位位置
        total_idx = None
        for cells in rows:
            for idx, txt in enumerate(cells):
                if "合計" in txt:
                    total_idx = idx
                    break
            if total_idx is not None:
                break

        for cells in rows:
            yr = parse_year(cells[0])
            if not yr:
                continue
            val = None
            if total_idx is not None and total_idx < len(cells):
                val = clean_num(cells[total_idx])
            if val is None and len(cells) >= 8:
                val = clean_num(cells[7])
            if val is None and len(cells) >= 7:
                c_cash = clean_num(cells[3])
                c_stk = clean_num(cells[6])
                if c_cash is not None or c_stk is not None:
                    val = (c_cash or 0.0) + (c_stk or 0.0)
            if val is not None:
                div_map[yr] = round(val, 4)
    except Exception as e:
        print(f"[{code}] 股利例外: {e}")

    # 2. 富邦年報損益表 zcq0.djhtm?b=Y&a={code}
    url_eps = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={code}"
    try:
        r = sess.get(url_eps, timeout=15, verify=False)
        r.encoding = "big5"
        rows = extract_rows(BeautifulSoup(r.text, "lxml"))

        years_hdr = []
        diluted_vals = []
        for cells in rows:
            first = cells[0] if cells else ""
            if any(k in first for k in ("期別", "年度")):
                yrs = [parse_year(x) or "" for x in cells[1:]]
                if sum(1 for y in yrs if len(y) == 4) >= 2:
                    years_hdr = yrs
            elif "完全稀釋" in first:
                diluted_vals = [clean_num(x) for x in cells[1:]]

        for y, v in zip(years_hdr, diluted_vals):
            if len(y) == 4 and v is not None:
                eps_map[y] = round(v, 2)
    except Exception as e:
        print(f"[{code}] EPS例外: {e}")

    return div_map, eps_map


def main():
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
    })

    out_rows = []
    for code in TEST_CODES:
        div_map, eps_map = test_one_stock(sess, code)
        print(f"代號 {code} | 股利={div_map} | 稀釋EPS={eps_map}")
        out_rows.append({
            "代碼": code,
            "股利_原始對應": str(div_map),
            "稀釋EPS_原始對應": str(eps_map),
        })
        time.sleep(0.5)

    df = pd.DataFrame(out_rows)
    df.to_csv("test_1101_1110.csv", index=False, encoding="utf-8-sig")
    print("已完成 1101~1110 測試，結果已存至 test_1101_1110.csv")


if __name__ == "__main__":
    main()
