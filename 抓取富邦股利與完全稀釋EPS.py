# -*- coding: utf-8 -*-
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
RETENTION_DAYS = 730
MAX_FETCH_PER_RUN = int(os.environ.get("FUBON_BATCH_LIMIT", "500"))


def _max_valid_year():
    return datetime.now().year


def _is_valid_year(yr_int):
    return 2000 <= yr_int <= _max_valid_year()


def _clean_code(val):
    s = str(val).strip().replace(".0", "")
    return s.zfill(4) if s.isdigit() else s


def _clean_num(text):
    if text is None:
        return None
    s = (
        str(text)
        .replace(",", "")
        .replace("−", "-")
        .replace("－", "-")
        .replace("—", "-")
        .strip()
    )
    if not s or s in ("--", "-", "N/A", "nan", "None", ""):
        return None
    try:
        if s.startswith("(") and s.endswith(")"):
            return -float(s[1:-1].strip())
        return float(s)
    except Exception:
        return None


def _parse_roc_or_ad_year(text):
    if not text:
        return None
    s = str(text).strip()
    if re.search(r"\d{2,4}[/-]\d{1,2}[/-]\d{1,2}", s):
        return None

    max_yr = _max_valid_year()
    m_ad = re.search(r"\b(20\d{2}|19\d{2})\b", s)
    if m_ad:
        yr = int(m_ad.group(1))
        return str(yr) if 2000 <= yr <= max_yr else None

    m_roc = re.search(r"(?:民國)?\s*(\d{2,3})\s*年?", s)
    if m_roc:
        roc_val = int(m_roc.group(1))
        if 89 <= roc_val <= (max_yr - 1911):
            return str(roc_val + 1911)
    return None


def load_target_stocks():
    df = pd.read_excel(STOCK_EXCEL, sheet_name="StockIDs", dtype={"代碼": str})
    df["代碼"] = df["代碼"].apply(_clean_code)
    df["名稱"] = df["名稱"].astype(str).str.strip()
    df = df[df["代碼"].notna() & (df["代碼"] != "") & (df["代碼"] != "99991")]
    return list(zip(df["代碼"], df["名稱"]))


def load_cache_2years():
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
                        clean_div = {
                            k: v
                            for k, v in (obj.get("div_map") or {}).items()
                            if str(k).isdigit() and _is_valid_year(int(k))
                        }
                        clean_eps = {
                            k: v
                            for k, v in (obj.get("eps_map") or {}).items()
                            if str(k).isdigit() and _is_valid_year(int(k))
                        }
                        obj["div_map"] = clean_div
                        obj["eps_map"] = clean_eps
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
    if not div_map or not eps_map:
        return True
    if window_tag and latest_rec.get("window_tag") != window_tag:
        return True
    return False


def _extract_rows_from_soup(soup):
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


def _parse_div_from_rows(rows):
    div_map = {}
    max_yr = _max_valid_year()

    # 1. 逐列格式嘗試
    total_idx = None
    for cells in rows:
        for idx, txt in enumerate(cells):
            if "合計" in txt:
                total_idx = idx
                break
        if total_idx is not None:
            break

    for cells in rows:
        if len(cells) >= 4:
            yr = _parse_roc_or_ad_year(cells[0])
            if yr:
                val = None
                if total_idx is not None and total_idx < len(cells):
                    val = _clean_num(cells[total_idx])
                if val is None and len(cells) >= 8:
                    val = _clean_num(cells[7])
                if val is None and len(cells) >= 7:
                    c_cash = _clean_num(cells[3])
                    c_stk = _clean_num(cells[6])
                    if c_cash is not None or c_stk is not None:
                        val = (c_cash or 0.0) + (c_stk or 0.0)
                if val is not None:
                    div_map[yr] = round(val, 4)

    if div_map:
        return div_map

    # 2. 富邦 zcc 單一長字串格式（整張表塞在同一 cell 內）
    full_text = " ".join(" ".join(c) for c in rows if c)
    start_pos = full_text.find("股利所屬年度")
    if start_pos != -1:
        full_text = full_text[start_pos:]
    end_pos = full_text.find("註：")
    if end_pos != -1:
        full_text = full_text[:end_pos]

    matches = list(re.finditer(r"\b(20\d{2})\b", full_text))
    for i, m in enumerate(matches):
        yr = int(m.group(1))
        if not (2000 <= yr <= max_yr):
            continue
        seg_start = m.end()
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(full_text)
        segment = full_text[seg_start:seg_end]

        tokens = re.findall(r"(?:--|-|\d+(?:\.\d+)?)", segment)
        nums = [_clean_num(t) for t in tokens if _clean_num(t) is not None]
        if len(nums) >= 7:
            val = nums[6]
        elif len(nums) >= 3:
            val = nums[2]
        elif nums:
            val = nums[0]
        else:
            val = None

        if val is not None:
            div_map[str(yr)] = round(val, 4)

    return div_map


def fetch_fubon_div_and_diluted_eps(sess, code):
    div_map = {}
    eps_map = {}

    # (A) 股利政策：股利所屬年度「合計」
    url_div = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{code}.djhtm"
    try:
        r_div = sess.get(url_div, timeout=15, verify=False)
        r_div.encoding = "big5"
        soup_div = BeautifulSoup(r_div.text, "lxml")
        rows_div = _extract_rows_from_soup(soup_div)
        div_map = _parse_div_from_rows(rows_div)
    except Exception as e:
        print(f"[{code}] 抓取股利失敗: {e}")

    # (B) 年報損益表：每股盈餘－完全稀釋
    url_eps = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={code}"
    try:
        r_eps = sess.get(url_eps, timeout=15, verify=False)
        r_eps.encoding = "big5"
        soup_eps = BeautifulSoup(r_eps.text, "lxml")
        rows_eps = _extract_rows_from_soup(soup_eps)

        years_hdr = []
        diluted_vals = []
        for cells in rows_eps:
            first_col = cells[0] if cells else ""
            if any(k in first_col for k in ("期別", "年度")):
                parsed_yrs = [_parse_roc_or_ad_year(x) or "" for x in cells[1:]]
                if sum(1 for y in parsed_yrs if len(y) == 4) >= 2:
                    years_hdr = parsed_yrs
            elif "完全稀釋" in first_col:
                diluted_vals = [_clean_num(x) for x in cells[1:]]

        for yr_s, ep_v in zip(years_hdr, diluted_vals):
            if len(yr_s) == 4 and ep_v is not None:
                eps_map[yr_s] = round(ep_v, 2)
    except Exception as e:
        print(f"[{code}] 抓取完全稀釋EPS失敗: {e}")

    return div_map, eps_map


def export_merged_csv(target_stocks, latest_by_code):
    pe_pb_map = {}
    if os.path.exists(PE_PB_CSV):
        try:
            df_pe = pd.read_csv(PE_PB_CSV, dtype={"代碼": str})
            df_pe["代碼"] = df_pe["代碼"].apply(_clean_code)
            pe_pb_map = df_pe.set_index("代碼").to_dict(orient="index")
            print(f"已載入 {PE_PB_CSV} 共 {len(pe_pb_map)} 檔")
        except Exception as e:
            print(f"讀取 {PE_PB_CSV} 失敗: {e}")
    else:
        print(f"找不到 {PE_PB_CSV}")

    all_years = set()
    for rec in latest_by_code.values():
        for k in (rec.get("div_map") or {}).keys():
            if str(k).isdigit() and _is_valid_year(int(k)):
                all_years.add(int(k))
        for k in (rec.get("eps_map") or {}).keys():
            if str(k).isdigit() and _is_valid_year(int(k)):
                all_years.add(int(k))

    latest_yr = max(all_years) if all_years else (_max_valid_year() - 1)
    yr_cols = [str(latest_yr - i) for i in range(5)]

    rows = []
    div_ok_cnt = 0
    eps_ok_cnt = 0

    for code, name in target_stocks:
        pe_info = pe_pb_map.get(code, {})
        rec = latest_by_code.get(code, {})
        d_map = rec.get("div_map") or {}
        e_map = rec.get("eps_map") or {}

        has_div = any(d_map.get(y) not in (None, "") for y in yr_cols)
        has_eps = any(e_map.get(y) not in (None, "") for y in yr_cols)
        if has_div:
            div_ok_cnt += 1
        if has_eps:
            eps_ok_cnt += 1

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
        row["資料狀態"] = "已更新" if (has_div or has_eps) else "尚無資料"
        rows.append(row)

    df_final = pd.DataFrame(rows)
    df_final.to_csv(FINAL_CSV, index=False, encoding="utf-8-sig")
    print(
        f"已產生最終總表：{FINAL_CSV}（共 {len(df_final)} 檔，基準最新年度={latest_yr}，"
        f"有股利 {div_ok_cnt} 檔、有稀釋EPS {eps_ok_cnt} 檔）"
    )


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    now_dt = datetime.now()
    window_tag = get_announcement_window_tag(now_dt)
    force_all = os.environ.get("FORCE_REFRESH_ALL", "0") == "1"

    target_stocks = load_target_stocks()
    history_records, latest_by_code = load_cache_2years()

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
    })

    fetched_cnt = 0
    non_empty_cnt = 0
    for code, name in target_stocks:
        if fetched_cnt >= MAX_FETCH_PER_RUN:
            print(f"已達單次安全抓取上限 {MAX_FETCH_PER_RUN} 檔，其餘將於下次排程接續增量補齊。")
            break

        prev_rec = latest_by_code.get(code)
        if not need_update_stock(code, prev_rec, window_tag, force_all=force_all):
            continue

        div_map, eps_map = fetch_fubon_div_and_diluted_eps(sess, code)
        fetched_cnt += 1
        if div_map or eps_map:
            non_empty_cnt += 1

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
            print(f"已增量抓取 {fetched_cnt} 檔（本批成功抓到股利/EPS {non_empty_cnt} 檔）...")
            save_cache_2years(history_records)

        time.sleep(0.45)

    print(f"本輪抓取完成：共請求 {fetched_cnt} 檔，成功取得股利/EPS {non_empty_cnt} 檔。")
    save_cache_2years(history_records)
    export_merged_csv(target_stocks, latest_by_code)


if __name__ == "__main__":
    main()