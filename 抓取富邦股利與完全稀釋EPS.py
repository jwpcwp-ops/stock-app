# -*- coding: utf-8 -*-
"""
檔案名稱：抓取富邦股利與完全稀釋EPS.py
功能說明：
1. 讀取根目錄 StockIDs.xlsx（工作表 StockIDs）約 1950 檔股票。
2. 使用 data/富邦股利與稀釋EPS_fetch_cache.jsonl 作為增量快取（嚴格保留歷史紀錄 2 年 / 730 天，不刪除舊紀錄）：
   - 若某檔股票在快取中已有最新年度資料，且目前非「財報／股利公告視窗（公告前 5 天起）」，
     或該檔於本季視窗內已成功更新過，則直接沿用快取，不重複向富邦網站發送請求（避免鎖 IP）。
   - 若尚未抓取、缺漏、或處於公告視窗內尚未更新，則抓取：
     (a) https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{代碼}.djhtm -> 股利所屬年度「合計」(股息+股利)
     (b) https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={代碼} -> 年報「每股盈餘－完全稀釋」
3. 合併 data/上市櫃60日本益比淨值比平均.csv，產出 APP 專用整合檔：
   data/基本面與估價總表.csv
"""

import json
import os
import re
import time
from datetime import datetime, timedelta
import pandas as pd
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DATA_DIR = "data"
CACHE_JSONL = os.path.join(DATA_DIR, "富邦股利與稀釋EPS_fetch_cache.jsonl")
PE_PB_CSV = os.path.join(DATA_DIR, "上市櫃60日本益比淨值比平均.csv")
FINAL_CSV = os.path.join(DATA_DIR, "基本面與估價總表.csv")
STOCK_EXCEL = "StockIDs.xlsx"
RETENTION_DAYS = 730  # 保留歷史紀錄 2 年
MAX_FETCH_PER_RUN = int(os.environ.get("FUBON_BATCH_LIMIT", "500"))


def _clean_code(val):
    s = str(val).strip().replace(".0", "")
    return s.zfill(4) if s.isdigit() else s


def _clean_num(text):
    if text is None:
        return None
    s = str(text).replace(",", "").replace("−", "-").replace("－", "-").strip()
    if not s or s in ("--", "-", "N/A", "nan", "None"):
        return None
    try:
        if "(" in s and ")" in s:
            return -float(s.replace("(", "").replace(")", ""))
        return float(s)
    except Exception:
        return None


def _parse_roc_or_ad_year(text):
    """
    將富邦 zcc 表格第一欄的年度轉為 4 位數西元年：
    - 若為 2~3 位數民國年（如 114、113、98），轉為 +1911（2025、2024、2009）
    - 若為 4 位數西元年（如 2025、2024），直接回傳
    """
    if not text:
        return None
    s = str(text).strip()
    m_ad = re.search(r"\b(20\d{2}|19\d{2})\b", s)
    if m_ad:
        return m_ad.group(1)
    m_roc = re.search(r"\b(\d{2,3})\b", s)
    if m_roc:
        yr = int(m_roc.group(1)) + 1911
        if 2000 <= yr <= 2099:
            return str(yr)
    return None


def load_target_stocks():
    df = pd.read_excel(STOCK_EXCEL, sheet_name="StockIDs", dtype={"代碼": str})
    df["代碼"] = df["代碼"].apply(_clean_code)
    df["名稱"] = df["名稱"].astype(str).str.strip()
    df = df[df["代碼"].notna() & (df["代碼"] != "") & (df["代碼"] != "99991")]
    return list(zip(df["代碼"], df["名稱"]))


def load_cache_2years():
    """讀取 JSONL 歷史快取，保留近 2 年（730 天）的所有歷史快照"""
    records = []
    latest_by_code = {}
    cutoff_dt = datetime.now() - timedelta(days=RETENTION_DAYS)

    if os.path.exists(CACHE_JSONL):
        with open(CACHE_JSONL, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    ts_str = obj.get("fetched_at", "")
                    keep = True
                    if ts_str:
                        try:
                            dt_obj = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S")
                            if dt_obj < cutoff_dt:
                                keep = False
                        except Exception:
                            keep = True
                    if keep:
                        records.append(obj)
                        cid = _clean_code(obj.get("stock_id", ""))
                        if cid:
                            latest_by_code[cid] = obj
                except Exception:
                    continue
    return records, latest_by_code


def save_cache_2years(records):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CACHE_JSONL, "w", encoding="utf-8") as f:
        for obj in records:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def get_announcement_window_tag(now_dt):
    """
    台灣上市櫃財報與股利公告視窗（含公告截止日前 5 天起至公告後緩衝期）：
    - 年度財報 & 董事會股利密集公告：03/26 ~ 04/15
    - Q1 季報 & 股利旺季：05/10 ~ 05/25
    - 除權息旺季補齊：06/25 ~ 07/15
    - Q2 季報：08/09 ~ 08/22
    - Q3 季報：11/09 ~ 11/22
    """
    y = now_dt.year
    windows = [
        (f"{y}-ANNUAL", datetime(y, 3, 26), datetime(y, 4, 15)),
        (f"{y}-Q1", datetime(y, 5, 10), datetime(y, 5, 25)),
        (f"{y}-DIV", datetime(y, 6, 25), datetime(y, 7, 15)),
        (f"{y}-Q2", datetime(y, 8, 9), datetime(y, 8, 22)),
        (f"{y}-Q3", datetime(y, 11, 9), datetime(y, 11, 22)),
    ]
    for tag, d_start, d_end in windows:
        if d_start <= now_dt <= d_end:
            return tag
    return None


def need_update_stock(code, latest_rec, window_tag, force_all=False):
    if force_all or latest_rec is None:
        return True
    div_map = latest_rec.get("div_map") or {}
    eps_map = latest_rec.get("eps_map") or {}
    # 若股利為空（例如先前民國年未解析到），自動重抓一次補齊
    if not div_map:
        return True
    if not div_map and not eps_map:
        return True
    if window_tag and latest_rec.get("window_tag") != window_tag:
        return True
    return False


def _extract_div_from_cells(cells, target_col_idx=None):
    """從單一列儲存格萃取 (4位數西元年, 合計數值)"""
    if not cells:
        return None, None
    yr_str = _parse_roc_or_ad_year(cells[0])
    if not yr_str:
        return None, None

    # 優先使用表頭鎖定的「合計」欄；若無，嘗試常見欄位索引（7: 股利合計, -2: 倒數第二欄）
    candidate_indices = []
    if target_col_idx is not None and 0 <= target_col_idx < len(cells):
        candidate_indices.append(target_col_idx)
    if len(cells) >= 8:
        candidate_indices.append(7)
    if len(cells) >= 2:
        candidate_indices.append(len(cells) - 2)
        candidate_indices.append(len(cells) - 1)

    for idx in candidate_indices:
        val = _clean_num(cells[idx])
        if val is not None:
            return yr_str, round(val, 4)

    # 若仍無數值，嘗試將現金股利小計 + 股票股利小計相加（欄位 3 + 6）
    if len(cells) >= 7:
        c_cash = _clean_num(cells[3])
        c_stk = _clean_num(cells[6])
        if c_cash is not None or c_stk is not None:
            return yr_str, round((c_cash or 0.0) + (c_stk or 0.0), 4)

    return None, None


def fetch_fubon_div_and_diluted_eps(sess, code):
    """
    1. zcc_{code}.djhtm -> 抓取「股利所屬年度」與「合計」(股息+股利)
    2. zcq0.djhtm?b=Y&a={code} -> 抓取年報「每股盈餘－完全稀釋」
    """
    div_map = {}
    eps_map = {}

    # (A) 股利政策：合計欄位
    url_div = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{code}.djhtm"
    try:
        r_div = sess.get(url_div, timeout=12, verify=False)
        r_div.encoding = "big5"
        soup_div = BeautifulSoup(r_div.text, "lxml")

        target_col_idx = None

        # 支援 div.table-row 與 tr 兩種版型
        row_blocks = soup_div.select("div.table-row")
        if row_blocks:
            for rb in row_blocks:
                cells = [c.get_text(" ", strip=True) for c in rb.select("span.table-cell")]
                if not cells:
                    continue
                if "合計" in cells:
                    for idx_c, txt_c in enumerate(cells):
                        if "合計" in txt_c:
                            target_col_idx = idx_c
                yr_str, val_num = _extract_div_from_cells(cells, target_col_idx)
                if yr_str and val_num is not None:
                    div_map[yr_str] = val_num

        if not div_map:
            for tr in soup_div.find_all("tr"):
                cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
                if not cells:
                    continue
                if "合計" in cells:
                    for idx_c, txt_c in enumerate(cells):
                        if "合計" in txt_c:
                            target_col_idx = idx_c
                yr_str, val_num = _extract_div_from_cells(cells, target_col_idx)
                if yr_str and val_num is not None:
                    div_map[yr_str] = val_num
    except Exception:
        pass

    # (B) 年報損益表：每股盈餘－完全稀釋
    url_eps = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={code}"
    try:
        r_eps = sess.get(url_eps, timeout=12, verify=False)
        r_eps.encoding = "big5"
        soup_eps = BeautifulSoup(r_eps.text, "lxml")

        years_hdr = []
        diluted_vals = []

        row_blocks = soup_eps.select("div.table-row")
        if row_blocks:
            for rb in row_blocks:
                cells = [c.get_text(" ", strip=True) for c in rb.select("span.table-cell")]
                if not cells:
                    continue
                if "期別" in cells[0]:
                    years_hdr = [_parse_roc_or_ad_year(x) or "" for x in cells[1:]]
                elif "每股盈餘－完全稀釋" in cells[0] or "每股盈餘-完全稀釋" in cells[0] or "完全稀釋" in cells[0]:
                    diluted_vals = [_clean_num(x) for x in cells[1:]]
        else:
            for tr in soup_eps.find_all("tr"):
                cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
                if not cells:
                    continue
                if "期別" in cells[0]:
                    years_hdr = [_parse_roc_or_ad_year(x) or "" for x in cells[1:]]
                elif "每股盈餘－完全稀釋" in cells[0] or "每股盈餘-完全稀釋" in cells[0] or "完全稀釋" in cells[0]:
                    diluted_vals = [_clean_num(x) for x in cells[1:]]

        for yr_s, ep_v in zip(years_hdr, diluted_vals):
            if len(yr_s) == 4 and ep_v is not None:
                eps_map[yr_s] = round(ep_v, 2)
    except Exception:
        pass

    return div_map, eps_map


def export_merged_csv(target_stocks, latest_by_code):
    pe_pb_map = {}
    if os.path.exists(PE_PB_CSV):
        try:
            df_pe = pd.read_csv(PE_PB_CSV, dtype={"代碼": str})
            df_pe["代碼"] = df_pe["代碼"].apply(_clean_code)
            pe_pb_map = df_pe.set_index("代碼").to_dict(orient="index")
        except Exception:
            pass

    all_div_years = set()
    for rec in latest_by_code.values():
        all_div_years.update((rec.get("div_map") or {}).keys())
    if all_div_years:
        latest_yr = max(int(y) for y in all_div_years if y.isdigit())
    else:
        latest_yr = datetime.now().year - 1
    yr_cols = [str(latest_yr - i) for i in range(5)]

    rows = []
    for code, name in target_stocks:
        pe_info = pe_pb_map.get(code, {})
        rec = latest_by_code.get(code, {})
        d_map = rec.get("div_map") or {}
        e_map = rec.get("eps_map") or {}

        row = {
            "代碼": code,
            "名稱": name,
            "市場別": pe_info.get("市場別", ""),
            "近60日平均本益比": pe_info.get("近60日平均本益比", ""),
            "近60日平均淨值比": pe_info.get("近60日平均淨值比", ""),
            "最新殖利率": pe_info.get("最新殖利率", ""),
            "PEPB截止日": pe_info.get("資料截止日", ""),
            "基準最新年度": str(latest_yr),
        }
        for idx, y_str in enumerate(yr_cols):
            row[f"股利_Y{idx+1}_{y_str}"] = d_map.get(y_str, "")
        for idx, y_str in enumerate(yr_cols):
            row[f"稀釋EPS_Y{idx+1}_{y_str}"] = e_map.get(y_str, "")
        row["富邦更新時間"] = rec.get("fetched_at", "")
        row["資料狀態"] = "已更新" if (d_map or e_map) else "尚無資料"
        rows.append(row)

    df_final = pd.DataFrame(rows)
    df_final.to_csv(FINAL_CSV, index=False, encoding="utf-8-sig")
    print(f"已產生最終總表：{FINAL_CSV}（共 {len(df_final)} 檔）")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    now_dt = datetime.now()
    window_tag = get_announcement_window_tag(now_dt)
    force_all = os.environ.get("FORCE_REFRESH_ALL", "0") == "1"

    target_stocks = load_target_stocks()
    history_records, latest_by_code = load_cache_2years()

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
    })

    fetched_cnt = 0
    for code, name in target_stocks:
        if fetched_cnt >= MAX_FETCH_PER_RUN:
            print(f"已達單次安全抓取上限 {MAX_FETCH_PER_RUN} 檔，其餘將於下次排程接續增量補齊。")
            break

        prev_rec = latest_by_code.get(code)
        if not need_update_stock(code, prev_rec, window_tag, force_all=force_all):
            continue

        div_map, eps_map = fetch_fubon_div_and_diluted_eps(sess, code)
        fetched_cnt += 1

        final_div = div_map if div_map else (prev_rec.get("div_map", {}) if prev_rec else {})
        final_eps = eps_map if eps_map else (prev_rec.get("eps_map", {}) if prev_rec else {})

        new_rec = {
            "stock_id": code,
            "name": name,
            "fetched_at": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "window_tag": window_tag or "INIT",
            "div_map": final_div,
            "eps_map": final_eps,
        }
        history_records.append(new_rec)
        latest_by_code[code] = new_rec

        if fetched_cnt % 50 == 0:
            print(f"已增量抓取 {fetched_cnt} 檔...")
            save_cache_2years(history_records)

        time.sleep(0.45)

    save_cache_2years(history_records)
    export_merged_csv(target_stocks, latest_by_code)


if __name__ == "__main__":
    main()
