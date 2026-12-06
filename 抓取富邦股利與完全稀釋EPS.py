# -*- coding: utf-8 -*-
import json
import os
import re
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from lxml import html as lxml_html
import pandas as pd
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DATA_DIR = "data"
CACHE_JSONL = os.path.join(DATA_DIR, "富邦股利與稀釋EPS_fetch_cache.jsonl")
PE_PB_CSV = os.path.join(DATA_DIR, "上市櫃60日本益比淨值比平均.csv")
FINAL_CSV = os.path.join(DATA_DIR, "基本面與估價總表.csv")
STOCK_EXCEL = "StockIDs.xlsx"
RETENTION_DAYS = 730
MAX_FETCH_PER_RUN = int(os.environ.get("FUBON_BATCH_LIMIT", "500"))


def _max_valid_year() -> int:
    return datetime.now().year


def _is_valid_year(yr_int: int) -> bool:
    return 2000 <= yr_int <= _max_valid_year()


def _clean_code(val) -> str:
    s = str(val or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.strip()
    return s.zfill(4) if s.isdigit() else s


def _clean_num(text) -> Optional[float]:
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
    if not s or s in ("--", "-", "N/A", "nan", "None", "null", ""):
        return None
    if re.fullmatch(r"(?:19|20)\d{2}", s) or re.fullmatch(r"1[0-4]\d", s):
        return None
    try:
        if s.startswith("(") and s.endswith(")"):
            return -float(s[1:-1].strip())
        return float(s)
    except Exception:
        return None


def _normalize_period_token(tok: str) -> str:
    t = (tok or "").strip().upper()
    if not t:
        return "FY"
    if "上" in t or t in ("1H", "H1"):
        return "1H"
    if "下" in t or t in ("2H", "H2"):
        return "2H"
    for q in ("1", "2", "3", "4"):
        if q in t:
            return f"{q}Q"
    if any(k in t for k in ("全年", "合計", "年度合計")):
        return "FY"
    return "FY"


def _parse_year_and_period(text: str) -> Tuple[Optional[str], str]:
    if not text:
        return None, "FY"
    s = str(text).strip()
    if re.search(r"\d{2,4}[/-]\d{1,2}[/-]\d{1,2}", s):
        return None, "FY"

    max_yr = _max_valid_year()
    m_ad = re.fullmatch(
        r"((?:19|20)\d{2})\s*(?:[/\-]|\s+)?\s*(第?[1-4][QH季]|[QH][1-4]|(上|下)半年度?)?",
        s,
        re.IGNORECASE,
    )
    if m_ad:
        yr_int = int(m_ad.group(1))
        if 2000 <= yr_int <= max_yr:
            p_tag = _normalize_period_token(m_ad.group(2) or "")
            return str(yr_int), p_tag

    m_roc = re.fullmatch(
        r"(?:民國)?\s*(\d{2,3})\s*年?\s*(?:[/\-]|\s+)?\s*(第?[1-4][QH季]|[QH][1-4]|(上|下)半年度?)?",
        s,
        re.IGNORECASE,
    )
    if m_roc:
        roc_val = int(m_roc.group(1))
        if 89 <= roc_val <= (max_yr - 1911):
            p_tag = _normalize_period_token(m_roc.group(2) or "")
            return str(roc_val + 1911), p_tag

    return None, "FY"


def _parse_roc_or_ad_year(text: str) -> Optional[str]:
    yr, _ = _parse_year_and_period(text)
    return yr


def _detect_period_tag(text: str) -> str:
    _, p = _parse_year_and_period(text)
    if p != "FY":
        return p
    s = (text or "").strip()
    m_q = re.search(r"([1-4]Q|Q[1-4]|第?([1-4])季)", s, re.IGNORECASE)
    if m_q:
        return _normalize_period_token(m_q.group(1))
    m_h = re.search(r"([1-2]H|H[1-2]|(上|下)半年度?)", s, re.IGNORECASE)
    if m_h:
        return _normalize_period_token(m_h.group(1))
    return "FY"


def _sum_period_entries(entries: List[Tuple[str, str, float]]) -> Dict[str, float]:
    by_year_fy: Dict[str, float] = {}
    by_year_periods: Dict[str, Dict[str, float]] = {}

    for yr, period, val in entries:
        if period == "FY":
            by_year_fy[yr] = round(val, 4)
        else:
            by_year_periods.setdefault(yr, {})
            by_year_periods[yr][period] = round((by_year_periods[yr].get(period, 0.0) + val), 4)

    result: Dict[str, float] = {}
    for yr in set(by_year_fy.keys()) | set(by_year_periods.keys()):
        if yr in by_year_fy:
            result[yr] = round(by_year_fy[yr], 4)
        elif yr in by_year_periods:
            result[yr] = round(sum(by_year_periods[yr].values()), 4)
    return result


def load_target_stocks() -> List[Tuple[str, str]]:
    df = pd.read_excel(STOCK_EXCEL, sheet_name="StockIDs", dtype={"代碼": str})
    df["代碼"] = df["代碼"].apply(_clean_code)
    df["名稱"] = df["名稱"].astype(str).str.strip()
    df = df[df["代碼"].notna() & (df["代碼"] != "") & (df["代碼"] != "99991")]
    return list(zip(df["代碼"], df["名稱"]))


def load_cache_2years() -> Tuple[List[dict], Dict[str, dict]]:
    records: List[dict] = []
    latest_by_code: Dict[str, dict] = {}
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
                            str(k): v
                            for k, v in (obj.get("div_map") or {}).items()
                            if str(k).isdigit() and _is_valid_year(int(k)) and isinstance(v, (int, float))
                        }
                        clean_eps = {
                            str(k): v
                            for k, v in (obj.get("eps_map") or {}).items()
                            if str(k).isdigit() and _is_valid_year(int(k)) and isinstance(v, (int, float))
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


def save_cache_2years(records: List[dict]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CACHE_JSONL, "w", encoding="utf-8") as f:
        for obj in records:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def get_announcement_window_tag(now_dt: datetime) -> Optional[str]:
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


def need_update_stock(code: str, latest_rec: Optional[dict], window_tag: Optional[str], force_all: bool = False) -> bool:
    if force_all or latest_rec is None:
        return True
    div_map = latest_rec.get("div_map") or {}
    eps_map = latest_rec.get("eps_map") or {}
    if not div_map or not eps_map:
        return True
    if window_tag and latest_rec.get("window_tag") != window_tag:
        return True
    return False


def _detect_dynamic_offsets(header_cells: List[str]) -> Tuple[int, int, int]:
    total_offset: Optional[int] = None
    cash_sub_offset: Optional[int] = None
    stock_sub_offset: Optional[int] = None

    leaf_cols = [
        h for h in header_cells
        if h and "之股利政策" not in h and not h.startswith("單位") and h not in ("現金股利", "股票股利")
    ]
    if "股利所屬年度" in leaf_cols:
        yr_pos = leaf_cols.index("股利所屬年度")
        after_yr = leaf_cols[yr_pos + 1 :]
        for idx, lbl in enumerate(after_yr, start=1):
            if "合計" in lbl and total_offset is None:
                total_offset = idx
            elif lbl == "小計":
                if cash_sub_offset is None:
                    cash_sub_offset = idx
                elif stock_sub_offset is None:
                    stock_sub_offset = idx

    return (
        total_offset if total_offset is not None else 7,
        cash_sub_offset if cash_sub_offset is not None else 3,
        stock_sub_offset if stock_sub_offset is not None else 6,
    )


def parse_fubon_div_html(html_text: str) -> Dict[str, float]:
    if not html_text:
        return {}

    pos_hdr = html_text.find("股利所屬年度")
    if pos_hdr == -1:
        return {}

    before_hdr = html_text[:pos_hdr]
    tbl_starts = [m.start() for m in re.finditer(r"<table\b[^>]*>", before_hdr, re.I)]
    start_idx = tbl_starts[-1] if tbl_starts else pos_hdr

    sub = html_text[start_idx:]
    m_end = re.search(r'(?:<td[^>]*class=[\"\']?t3t1[\"\']?|<script\b)', sub, re.I)
    if m_end:
        sub = sub[:m_end.start()]
    else:
        m_close = re.search(r"</table>", sub, re.I)
        if m_close:
            sub = sub[:m_close.start()]

    td_matches = re.findall(r"<td\b[^>]*>(.*?)</td>", sub, re.S | re.I)
    cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip() for t in td_matches]

    first_data_idx: Optional[int] = None
    for idx, c_txt in enumerate(cells):
        yr, _ = _parse_year_and_period(c_txt)
        if yr is not None:
            first_data_idx = idx
            break

    if first_data_idx is None:
        return {}

    total_offset, cash_sub_offset, stock_sub_offset = _detect_dynamic_offsets(cells[:first_data_idx])
    row_stride = max(total_offset + 1, 8)

    entries: List[Tuple[str, str, float]] = []
    i = first_data_idx
    while i < len(cells):
        yr, period = _parse_year_and_period(cells[i])
        if yr:
            val: Optional[float] = None
            if i + total_offset < len(cells):
                val = _clean_num(cells[i + total_offset])
            if val is None:
                c_v = _clean_num(cells[i + cash_sub_offset]) if (i + cash_sub_offset < len(cells)) else None
                s_v = _clean_num(cells[i + stock_sub_offset]) if (i + stock_sub_offset < len(cells)) else 0.0
                if c_v is not None or (s_v or 0.0) > 0:
                    val = (c_v or 0.0) + (s_v or 0.0)
            if val is not None:
                entries.append((yr, period, val))

            nxt = i + row_stride
            if nxt < len(cells) and _parse_year_and_period(cells[nxt])[0] is None:
                if nxt + 1 < len(cells) and _parse_year_and_period(cells[nxt + 1])[0] is not None:
                    i = nxt + 1
                else:
                    i = nxt
            else:
                i = nxt
        else:
            i += 1

    return _sum_period_entries(entries)


def _extract_expanded_rows(html_text: str) -> List[List[str]]:
    if not html_text:
        return []
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return []

    grid: Dict[Tuple[int, int], str] = {}
    max_r = 0
    max_c = 0

    for r_idx, tr in enumerate(doc.xpath("//tr")):
        c_cursor = 0
        for cell in tr.xpath("./td|./th"):
            while (r_idx, c_cursor) in grid:
                c_cursor += 1
            txt = re.sub(r"\s+", " ", cell.text_content()).strip()
            try:
                rowspan = max(1, int(cell.get("rowspan") or 1))
            except Exception:
                rowspan = 1
            try:
                colspan = max(1, int(cell.get("colspan") or 1))
            except Exception:
                colspan = 1

            for dr in range(rowspan):
                for dc in range(colspan):
                    grid[(r_idx + dr, c_cursor + dc)] = txt
                    if r_idx + dr > max_r:
                        max_r = r_idx + dr
                    if c_cursor + dc > max_c:
                        max_c = c_cursor + dc
            c_cursor += colspan

    rows: List[List[str]] = []
    for r in range(max_r + 1):
        row_vals = [grid.get((r, c), "") for c in range(max_c + 1)]
        if any(x != "" for x in row_vals):
            rows.append(row_vals)
    return rows


def _parse_diluted_eps_from_rows(rows: List[List[str]]) -> Dict[str, float]:
    eps_map: Dict[str, float] = {}
    col_meta: List[Tuple[Optional[str], str]] = []
    diluted_cells: List[str] = []

    for cells in rows:
        first_col = cells[0].strip() if cells else ""
        if any(k in first_col for k in ("期別", "年度", "季別")) and len(cells) >= 3:
            candidate_meta: List[Tuple[Optional[str], str]] = []
            carry_yr: Optional[str] = None
            valid_cnt = 0
            for x in cells[1:]:
                p_yr = _parse_roc_or_ad_year(x)
                p_tag = _detect_period_tag(x)
                if p_yr:
                    carry_yr = p_yr
                    valid_cnt += 1
                    candidate_meta.append((p_yr, p_tag))
                elif carry_yr and p_tag != "FY":
                    valid_cnt += 1
                    candidate_meta.append((carry_yr, p_tag))
                else:
                    candidate_meta.append((None, "FY"))
            if valid_cnt >= 2:
                col_meta = candidate_meta
        elif "完全稀釋" in first_col and len(cells) >= 3:
            diluted_cells = cells[1:]

    if col_meta and diluted_cells:
        entries: List[Tuple[str, str, float]] = []
        for (yr_s, p_tag), raw_v in zip(col_meta, diluted_cells):
            if yr_s:
                val = _clean_num(raw_v)
                if val is not None:
                    entries.append((yr_s, p_tag, val))
        eps_map = {k: round(v, 2) for k, v in _sum_period_entries(entries).items()}

    return eps_map


def fetch_fubon_div_and_diluted_eps(sess: requests.Session, code: str) -> Tuple[Dict[str, float], Dict[str, float]]:
    div_map: Dict[str, float] = {}
    eps_map: Dict[str, float] = {}

    url_div = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{code}.djhtm"
    try:
        r_div = sess.get(url_div, timeout=15, verify=False)
        r_div.encoding = "big5"
        div_map = parse_fubon_div_html(r_div.text)
    except Exception as e:
        print(f"[{code}] 抓取股利失敗: {e}")

    url_eps = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={code}"
    try:
        r_eps = sess.get(url_eps, timeout=15, verify=False)
        r_eps.encoding = "big5"
        rows_eps = _extract_expanded_rows(r_eps.text)
        eps_map = _parse_diluted_eps_from_rows(rows_eps)
    except Exception as e:
        print(f"[{code}] 抓取完全稀釋EPS失敗: {e}")

    return div_map, eps_map


def export_merged_csv(target_stocks: List[Tuple[str, str]], latest_by_code: Dict[str, dict]) -> None:
    pe_pb_map: Dict[str, dict] = {}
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
        for k, v in (rec.get("div_map") or {}).items():
            if str(k).isdigit() and _is_valid_year(int(k)) and isinstance(v, (int, float)):
                all_years.add(int(k))
        for k, v in (rec.get("eps_map") or {}).items():
            if str(k).isdigit() and _is_valid_year(int(k)) and isinstance(v, (int, float)):
                all_years.add(int(k))

    # 只要快取或抓取結果中有最新年度（包含 2026），即自動往回推算 5 年；否則回退至去年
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


def main() -> None:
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
