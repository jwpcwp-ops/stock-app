# -*- coding: utf-8 -*-
import json
import os
import ssl
import time
import urllib.request
from datetime import datetime, timedelta
import certifi
import numpy as np
import pandas as pd

DATA_DIR = "data"
HISTORY_JSON = os.path.join(DATA_DIR, "pe_pb_history_60d.json")
OUTPUT_CSV = os.path.join(DATA_DIR, "上市櫃60日本益比淨值比平均.csv")
STOCK_EXCEL = "StockIDs.xlsx"
WINDOW_DAYS = 60
KEEP_MARKET_DAYS = 75


def _ssl_ctx():
    try:
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _clean_code(val):
    s = str(val).strip().replace(".0", "")
    return s.zfill(4) if s.isdigit() else s


def _to_float(val):
    if val is None:
        return None
    s = str(val).replace(",", "").strip()
    if not s or s in ("-", "--", "N/A", "nan", "None", ""):
        return None
    try:
        v = float(s)
        return v if (np.isfinite(v) and v > 0) else None
    except Exception:
        return None


def load_target_stocks():
    df = pd.read_excel(STOCK_EXCEL, sheet_name="StockIDs", dtype={"代碼": str})
    df["代碼"] = df["代碼"].apply(_clean_code)
    df["名稱"] = df["名稱"].astype(str).str.strip()
    df = df[df["代碼"].notna() & (df["代碼"] != "") & (df["代碼"] != "99991")]
    return dict(zip(df["代碼"], df["名稱"]))


def _http_get_json(url, headers=None, timeout=15):
    req = urllib.request.Request(
        url,
        headers=headers
        or {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
        return json.loads(raw)


def fetch_twse_day(ymd_str):
    url = f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={ymd_str}&selectType=ALL&response=json"
    result = {}
    try:
        payload = _http_get_json(
            url,
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Referer": "https://www.twse.com.tw/zh/trading/historical/bwibbu-day.html",
            },
        )
        if not isinstance(payload, dict) or payload.get("stat") != "OK":
            return result
        fields = [str(f).strip() for f in payload.get("fields", [])]
        c_idx = fields.index("證券代號") if "證券代號" in fields else 0
        pe_idx = fields.index("本益比") if "本益比" in fields else -1
        pb_idx = fields.index("股價淨值比") if "股價淨值比" in fields else -1
        yld_idx = fields.index("殖利率(%)") if "殖利率(%)" in fields else -1
        if pe_idx < 0 or pb_idx < 0:
            return result
        for row in payload.get("data", []):
            if not isinstance(row, list) or len(row) <= max(c_idx, pe_idx, pb_idx):
                continue
            code = _clean_code(row[c_idx])
            pe = _to_float(row[pe_idx])
            pb = _to_float(row[pb_idx])
            yld = _to_float(row[yld_idx]) if (yld_idx >= 0 and len(row) > yld_idx) else None
            if pe is not None or pb is not None:
                result[code] = {"pe": pe, "pb": pb, "yield": yld}
    except Exception:
        pass
    return result


def fetch_tpex_day(dt_obj):
    roc_y = dt_obj.year - 1911
    roc_date = f"{roc_y}/{dt_obj.month:02d}/{dt_obj.day:02d}"
    ad_date = dt_obj.strftime("%Y/%m/%d")
    urls = [
        f"https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={ad_date}&response=json",
        f"https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php?l=zh-tw&o=json&d={roc_date}",
    ]
    result = {}
    for url in urls:
        try:
            payload = _http_get_json(
                url,
                {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "Referer": "https://www.tpex.org.tw/zh-tw/mainboard/trading/info/daily-pe.html",
                },
            )
            if not isinstance(payload, dict):
                continue
            rows = []
            if "tables" in payload and isinstance(payload["tables"], list) and payload["tables"]:
                rows = payload["tables"][0].get("data", [])
            elif "aaData" in payload:
                rows = payload.get("aaData", [])
            if not rows:
                continue
            for row in rows:
                if not isinstance(row, list) or len(row) < 7:
                    continue
                code = _clean_code(row[0])
                pe = _to_float(row[2])
                yld = _to_float(row[5])
                pb = _to_float(row[6])
                if pe is not None or pb is not None:
                    result[code] = {"pe": pe, "pb": pb, "yield": yld}
            if result:
                break
        except Exception:
            continue
    return result


def load_history():
    if os.path.exists(HISTORY_JSON):
        try:
            with open(HISTORY_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("twse", {})
                    data.setdefault("tpex", {})
                    return data
        except Exception:
            pass
    return {"twse": {}, "tpex": {}}


def save_history(hist):
    os.makedirs(DATA_DIR, exist_ok=True)
    for mkt in ("twse", "tpex"):
        dates_sorted = sorted(hist.get(mkt, {}).keys())
        if len(dates_sorted) > KEEP_MARKET_DAYS:
            for old_d in dates_sorted[:-KEEP_MARKET_DAYS]:
                del hist[mkt][old_d]
    with open(HISTORY_JSON, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False)


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    target_map = load_target_stocks()
    target_codes = set(target_map.keys())
    hist = load_history()

    need_backfill = (len(hist.get("twse", {})) < WINDOW_DAYS) or (len(hist.get("tpex", {})) < WINDOW_DAYS)
    lookback_days = 110 if need_backfill else 7

    today = datetime.now()
    for offset in range(lookback_days):
        dt_cur = today - timedelta(days=offset)
        if dt_cur.weekday() >= 5:
            continue
        ymd = dt_cur.strftime("%Y%m%d")

        if ymd not in hist["twse"]:
            twse_day = fetch_twse_day(ymd)
            if twse_day:
                hist["twse"][ymd] = {k: v for k, v in twse_day.items() if k in target_codes}
                print(f"[TWSE] 已更新 {ymd}（{len(hist['twse'][ymd])} 檔）")
            time.sleep(0.35)

        if ymd not in hist["tpex"]:
            tpex_day = fetch_tpex_day(dt_cur)
            if tpex_day:
                hist["tpex"][ymd] = {k: v for k, v in tpex_day.items() if k in target_codes}
                print(f"[TPEx] 已更新 {ymd}（{len(hist['tpex'][ymd])} 檔）")
            time.sleep(0.35)

        if len(hist["twse"]) >= WINDOW_DAYS + 5 and len(hist["tpex"]) >= WINDOW_DAYS + 5 and offset >= 5:
            break

    save_history(hist)

    twse_dates = sorted(hist.get("twse", {}).keys())[-WINDOW_DAYS:]
    tpex_dates = sorted(hist.get("tpex", {}).keys())[-WINDOW_DAYS:]

    rows_out = []
    pe_cnt_ok = 0
    pb_cnt_ok = 0

    for code in sorted(target_codes):
        name = target_map.get(code, "")
        market = ""
        pe_vals = []
        pb_vals = []
        latest_yield = None
        as_of_date = ""

        twse_hits = [d for d in twse_dates if code in hist["twse"].get(d, {})]
        tpex_hits = [d for d in tpex_dates if code in hist["tpex"].get(d, {})]

        if len(twse_hits) >= len(tpex_hits) and twse_hits:
            market = "上市"
            as_of_date = twse_hits[-1]
            for d in twse_hits:
                rec = hist["twse"][d][code]
                if rec.get("pe") is not None:
                    pe_vals.append(float(rec["pe"]))
                if rec.get("pb") is not None:
                    pb_vals.append(float(rec["pb"]))
                if rec.get("yield") is not None:
                    latest_yield = float(rec["yield"])
        elif tpex_hits:
            market = "上櫃"
            as_of_date = tpex_hits[-1]
            for d in tpex_hits:
                rec = hist["tpex"][d][code]
                if rec.get("pe") is not None:
                    pe_vals.append(float(rec["pe"]))
                if rec.get("pb") is not None:
                    pb_vals.append(float(rec["pb"]))
                if rec.get("yield") is not None:
                    latest_yield = float(rec["yield"])

        avg_pe = round(float(np.mean(pe_vals)), 2) if pe_vals else None
        avg_pb = round(float(np.mean(pb_vals)), 2) if pb_vals else None
        if avg_pe is not None:
            pe_cnt_ok += 1
        if avg_pb is not None:
            pb_cnt_ok += 1

        rows_out.append({
            "代碼": code,
            "名稱": name,
            "市場別": market or "未分類",
            "近60日平均本益比": avg_pe if avg_pe is not None else "",
            "近60日平均淨值比": avg_pb if avg_pb is not None else "",
            "PE有效筆數": len(pe_vals),
            "PB有效筆數": len(pb_vals),
            "最新殖利率": latest_yield if latest_yield is not None else "",
            "資料截止日": f"{as_of_date[:4]}/{as_of_date[4:6]}/{as_of_date[6:]}" if len(as_of_date) == 8 else "",
        })

    df_out = pd.DataFrame(rows_out)
    df_out.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    print(f"完成輸出：{OUTPUT_CSV}（共 {len(df_out)} 檔，有PE {pe_cnt_ok} 檔、有PB {pb_cnt_ok} 檔）")


if __name__ == "__main__":
    main()