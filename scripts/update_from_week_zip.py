import io
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

# 可透過環境變數 WEEK_ZIP_URL 指定最新網址；未設定時依序嘗試候選來源
DEFAULT_WEEK_ZIP_URLS = [
    "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX_WEEK?response=zip",
    "https://www.twse.com.tw/zh/page/afterTrading/MI_INDEX_WEEK.html",
    "https://www.twse.com.tw/rwd/zh/afterTrading/week?response=zip",
]

CANDIDATE_CSVS = [
    Path("data/大盤估值基準.csv"),
    Path("資料/大盤估值基準.csv"),
    Path("股票應用程式/資料/大盤估值基準.csv"),
]

CANDIDATE_LOCAL_ZIPS = [
    Path("week.zip"),
    Path("data/week.zip"),
    Path("資料/week.zip"),
]

TARGET_COLS = [
    "日期",
    "基準市值_兆",
    "市值_億元",
    "基準點位",
    "全年淨利預估_兆",
    "資料來源",
    "更新時間",
]


def _to_float(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace(" ", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _normalize_date(raw: str):
    s = str(raw).strip().replace("-", "/")
    m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", s)
    if not m:
        return None
    y, mo, d = m.groups()
    return f"{y}/{int(mo):02d}/{int(d):02d}"


def download_week_zip() -> bytes:
    env_url = os.environ.get("WEEK_ZIP_URL", "").strip()
    urls = [env_url] + DEFAULT_WEEK_ZIP_URLS if env_url else DEFAULT_WEEK_ZIP_URLS

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.twse.com.tw/",
    }
    last_err = None
    for url in urls:
        if not url:
            continue
        try:
            resp = requests.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            content = resp.content
            if zipfile.is_zipfile(io.BytesIO(content)):
                print(f"[INFO] 成功下載 week.zip: {url} ({len(content)} bytes)")
                return content
            print(f"[WARN] 回應非有效 ZIP: {url}")
        except Exception as e:
            last_err = e
            print(f"[WARN] 下載失敗 {url}: {e}")

    for local_zip in CANDIDATE_LOCAL_ZIPS:
        if local_zip.exists() and zipfile.is_zipfile(local_zip):
            print(f"[INFO] 改用本機 ZIP: {local_zip}")
            return local_zip.read_bytes()

    raise RuntimeError(f"無法取得有效的 TWSE week.zip: {last_err}")


def _parse_weekly_cap_dataframe(df: pd.DataFrame):
    """解析兩欄式週市值表（A欄: 日期, B欄: 總市值 單位億元，如 week1-new.xls）。"""
    if df is None or df.empty or df.shape[1] < 2:
        return None

    cleaned = df.dropna(how="all").copy()
    rows = []
    for _, row in cleaned.iterrows():
        dt_norm = _normalize_date(row.iloc[0])
        val_100m = _to_float(row.iloc[1])
        if dt_norm and val_100m is not None and val_100m > 10000:
            rows.append((dt_norm, val_100m))

    if not rows:
        return None

    week_date, cap_100m = rows[-1]
    cap_trillion = round(cap_100m / 10000.0, 4)
    return week_date, cap_trillion, round(cap_100m, 2)


def _parse_text_or_csv(raw_bytes: bytes):
    text = None
    for enc in ("utf-8-sig", "cp950", "big5", "utf-8"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return None

    # 1. 先嘗試兩欄式 CSV/TSV
    for sep in (",", "\t"):
        try:
            df = pd.read_csv(io.StringIO(text), sep=sep, header=None)
            parsed = _parse_weekly_cap_dataframe(df)
            if parsed:
                week_date, cap_t, _ = parsed
                return week_date, cap_t, None
        except Exception:
            pass

    # 2. 再嘗試單行關鍵字擷取（相容舊版報表格式）
    cap_trillion = None
    idx_pts = None
    week_date = None

    for line in text.splitlines():
        clean = line.replace('"', "").strip()
        m_dt = re.search(r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2})\b", clean)
        if m_dt:
            week_date = _normalize_date(m_dt.group(1)) or week_date

        if any(k in clean for k in ("上市股票總市值", "股票總市值", "總市值")):
            nums = [_to_float(x) for x in re.split(r"[,\t|]+", clean)]
            nums = [n for n in nums if n is not None and n > 1000]
            if nums:
                val = nums[0]
                if "百萬元" in clean or "百萬" in clean:
                    cap_trillion = val / 1_000_000.0
                elif "千元" in clean:
                    cap_trillion = val / 1_000_000_000.0
                elif "億元" in clean or "億" in clean:
                    cap_trillion = val / 10_000.0
                elif val > 10_000_000:
                    cap_trillion = val / 1_000_000.0
                else:
                    cap_trillion = val / 10_000.0

        if any(k in clean for k in ("發行量加權股價指數", "加權指數", "TAIEX")):
            nums = [_to_float(x) for x in re.split(r"[,\t|]+", clean)]
            nums = [n for n in nums if n is not None and 5000 < n < 200000]
            if nums:
                idx_pts = nums[0]

    if cap_trillion is not None or idx_pts is not None:
        return week_date, round(cap_trillion, 4) if cap_trillion else None, idx_pts
    return None


def _read_excel_sheets(raw_bytes: bytes, ext: str):
    engines = ["openpyxl"] if ext == ".xlsx" else ["xlrd", "openpyxl"]
    last_err = None
    for eng in engines:
        try:
            xls = pd.ExcelFile(io.BytesIO(raw_bytes), engine=eng)
            return xls
        except Exception as e:
            last_err = e
    raise RuntimeError(f"無法開啟 Excel ({ext}): {last_err}")


def parse_week_zip(zip_bytes: bytes):
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        print(f"[INFO] ZIP 內容: {names}")

        # 優先處理 Excel 週報（如 week1-new.xls）
        ordered = sorted(
            [n for n in names if not n.endswith("/")],
            key=lambda n: (0 if n.lower().endswith((".xls", ".xlsx")) else 1, n),
        )

        for name in ordered:
            data = zf.read(name)
            lower = name.lower()

            if lower.endswith((".xls", ".xlsx")):
                ext = ".xlsx" if lower.endswith(".xlsx") else ".xls"
                try:
                    xls = _read_excel_sheets(data, ext)
                    for sheet in xls.sheet_names:
                        df_raw = xls.parse(sheet, header=None)
                        parsed = _parse_weekly_cap_dataframe(df_raw)
                        if parsed:
                            week_date, cap_t, _ = parsed
                            return f"{name}:{sheet}({week_date})", week_date, cap_t, None

                        blob = "\n".join(
                            ",".join(str(x) for x in row) for row in df_raw.fillna("").values.tolist()
                        )
                        parsed_txt = _parse_text_or_csv(blob.encode("utf-8"))
                        if parsed_txt:
                            week_date, cap_t, idx = parsed_txt
                            return f"{name}:{sheet}", week_date, cap_t, idx
                except Exception as e:
                    print(f"[WARN] 解析 Excel 失敗 {name}: {e}")

            elif lower.endswith((".csv", ".txt", ".tsv")):
                parsed_txt = _parse_text_or_csv(data)
                if parsed_txt:
                    week_date, cap_t, idx = parsed_txt
                    return name, week_date, cap_t, idx

    return None, None, None, None


def load_existing_benchmark():
    for path in CANDIDATE_CSVS:
        if path.exists():
            try:
                df = pd.read_csv(path, encoding="utf-8-sig")
                print(f"[INFO] 讀取既有基準檔: {path} ({len(df)} 列)")
                return path, df
            except Exception as e:
                print(f"[WARN] 讀取 {path} 失敗: {e}")
    default_path = CANDIDATE_CSVS[0]
    default_path.parent.mkdir(parents=True, exist_ok=True)
    return default_path, pd.DataFrame(columns=TARGET_COLS)


def main():
    target_path, bench = load_existing_benchmark()

    prev_cap = 126.0519
    prev_idx = 48000.0
    est_profit_t = 7.8

    if not bench.empty:
        last = bench.iloc[-1]
        for col in ("基準市值_兆", "基準市值", "base_cap_t"):
            if col in bench.columns and _to_float(last.get(col)) is not None:
                prev_cap = _to_float(last.get(col))
                break
        for col in ("基準點位", "base_idx_pts"):
            if col in bench.columns and _to_float(last.get(col)) is not None:
                prev_idx = _to_float(last.get(col))
                break
        for col in ("全年淨利預估_兆", "est_profit_t"):
            if col in bench.columns and _to_float(last.get(col)) is not None:
                est_profit_t = _to_float(last.get(col))
                break

    cap_trillion = None
    idx_pts = None
    week_date = None
    source_member = "fallback_prev"

    try:
        zip_bytes = download_week_zip()
        member, parsed_date, parsed_cap, parsed_idx = parse_week_zip(zip_bytes)
        if member:
            source_member = member
        if parsed_date:
            week_date = parsed_date
        if parsed_cap is not None and parsed_cap > 0:
            cap_trillion = parsed_cap
        if parsed_idx is not None and parsed_idx > 0:
            idx_pts = parsed_idx
    except Exception as e:
        print(f"[WARN] 抓取或解析 week.zip 失敗，沿用前值: {e}")

    if cap_trillion is None:
        cap_trillion = round(prev_cap, 4)
    if idx_pts is None:
        idx_pts = round(prev_idx, 2)

    now = datetime.now()
    row_date = week_date or now.strftime("%Y/%m/%d")
    cap_100m = round(cap_trillion * 10000.0, 2)

    new_row = {
        "日期": row_date,
        "基準市值_兆": round(float(cap_trillion), 4),
        "市值_億元": cap_100m,
        "基準點位": round(float(idx_pts), 2),
        "全年淨利預估_兆": round(float(est_profit_t), 4),
        "資料來源": source_member,
        "更新時間": now.strftime("%Y/%m/%d %H:%M:%S"),
    }

    if bench.empty or "日期" not in bench.columns:
        out_df = pd.DataFrame([new_row], columns=TARGET_COLS)
    else:
        out_df = bench.copy()
        for c in TARGET_COLS:
            if c not in out_df.columns:
                out_df[c] = None
        out_df["日期"] = out_df["日期"].astype(str).str.strip().str.replace("-", "/", regex=False)
        match_idx = out_df.index[out_df["日期"] == row_date].tolist()
        if match_idx:
            target_idx = match_idx[-1]
            for k, v in new_row.items():
                out_df.loc[target_idx, k] = v
        else:
            out_df = pd.concat([out_df, pd.DataFrame([new_row])], ignore_index=True)
        out_df = out_df[TARGET_COLS]

    target_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(target_path, index=False, encoding="utf-8-sig")
    print(f"[OK] 已寫入 {target_path}: {new_row}")


if __name__ == "__main__":
    main()
