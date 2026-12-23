import io
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

CANDIDATE_ZIP_URLS = [
    "https://wwwc.twse.com.tw/zh/trading/statistics/week.zip",
    "https://www.twse.com.tw/zh/trading/statistics/week.zip",
    "https://wwwc.twse.com.tw/rwd/zh/trading/statistics/week.zip",
    "https://www.twse.com.tw/rwd/zh/trading/statistics/week.zip",
]
CANDIDATE_CSV = [
    Path("data/大盤估值基準.csv"),
    Path("資料/大盤估值基準.csv"),
    Path("股票應用程式/資料/大盤估值基準.csv"),
]


def resolve_csv_path() -> Path:
    for p in CANDIDATE_CSV:
        if p.exists():
            return p
    return Path("資料/大盤估值基準.csv")


def _looks_like_zip(data: bytes) -> bool:
    return len(data) >= 4 and data[:2] == b"PK"


def try_download_week_zip() -> bytes | None:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.twse.com.tw/zh/trading/statistics/week.html",
    }
    for u in CANDIDATE_ZIP_URLS:
        try:
            resp = requests.get(u, headers=headers, timeout=30)
            if resp.ok and _looks_like_zip(resp.content):
                print(f"ZIP 下載成功：{u}")
                return resp.content
        except Exception as e:
            print(f"ZIP 嘗試失敗 {u}：{e}")
    return None


def fetch_latest_taiex_from_fmtqik() -> tuple[float, str] | None:
    """備援：從證交所 FMTQIK 抓最新交易日的發行量加權股價指數。"""
    headers = {"User-Agent": "Mozilla/5.0"}
    now = datetime.now()
    months = [now.strftime("%Y%m01")]
    prev_month = (now.replace(day=1) - pd.Timedelta(days=1)).strftime("%Y%m01")
    months.append(prev_month)

    for ym in months:
        url = f"https://www.twse.com.tw/exchangeReport/FMTQIK?response=json&date={ym}"
        try:
            resp = requests.get(url, headers=headers, timeout=30)
            data = resp.json()
            rows = data.get("data") or []
            for row in reversed(rows):
                if len(row) >= 5:
                    val = str(row[4]).replace(",", "").strip()
                    m = re.search(r"\d+(?:\.\d+)?", val)
                    if m:
                        idx_pts = float(m.group(0))
                        if 5000.0 <= idx_pts <= 150000.0:
                            return round(idx_pts, 2), f"FMTQIK:{row[0]}"
        except Exception as e:
            print(f"FMTQIK 查詢失敗 ({ym})：{e}")
    return None


def read_table_from_zip(zip_bytes: bytes) -> tuple[str, pd.DataFrame]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        target = next((n for n in names if n.lower().endswith((".csv", ".xls", ".xlsx"))), None)
        if not target:
            raise RuntimeError(f"ZIP 內沒有可解析的表格檔：{names}")
        raw = zf.read(target)
        ext = Path(target).suffix.lower()
        if ext == ".xlsx":
            return target, pd.read_excel(io.BytesIO(raw))
        if ext == ".xls":
            return target, pd.read_excel(io.BytesIO(raw), engine="xlrd")
        for enc in ("utf-8-sig", "cp950", "big5"):
            try:
                return target, pd.read_csv(io.StringIO(raw.decode(enc)))
            except UnicodeDecodeError:
                continue
        raise RuntimeError(f"{target} 無法解碼")


def extract_number(val) -> float | None:
    if pd.isna(val):
        return None
    s = str(val).replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def parse_cap_and_index(df: pd.DataFrame) -> tuple[float, float]:
    cap_val = None
    cap_col = ""
    idx_val = None
    for col in df.columns:
        col_str = str(col)
        if cap_val is None and any(k in col_str for k in ("總市值", "上市總市值", "市值")):
            nums = [extract_number(v) for v in df[col].dropna()]
            nums = [n for n in nums if n and n > 0]
            if nums:
                cap_val, cap_col = nums[-1], col_str
        if idx_val is None and any(k in col_str for k in ("發行量加權股價指數", "加權指數", "收盤指數", "指數")):
            nums = [extract_number(v) for v in df[col].dropna()]
            nums = [n for n in nums if n and n > 0]
            if nums:
                idx_val = nums[-1]
    if cap_val is None or idx_val is None:
        raise RuntimeError(f"無法對應欄位：{list(df.columns)}")
    if "百萬" in cap_col:
        cap_t = cap_val / 1e6
    elif "千元" in cap_col:
        cap_t = cap_val / 1e9
    elif "億" in cap_col:
        cap_t = cap_val / 1e4
    elif cap_val > 1e10:
        cap_t = cap_val / 1e12
    else:
        cap_t = cap_val
    return round(cap_t, 4), round(idx_val, 2)


def atomic_write_csv(df: pd.DataFrame, target_path: Path) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".csv.tmp")
    df.to_csv(tmp_path, index=False, encoding="utf-8-sig")
    os.replace(tmp_path, target_path)


def main() -> None:
    csv_path = resolve_csv_path()
    if csv_path.exists():
        bench = pd.read_csv(csv_path, encoding="utf-8-sig")
    else:
        bench = pd.DataFrame(
            columns=["updated_at", "base_cap_t", "base_idx_pts", "est_profit_t", "source_member"]
        )

    prev_cap = float(bench["base_cap_t"].iloc[-1]) if "base_cap_t" in bench.columns and not bench.empty else 157.0
    prev_idx = float(bench["base_idx_pts"].iloc[-1]) if "base_idx_pts" in bench.columns and not bench.empty else 48000.0
    est_profit_t = float(bench["est_profit_t"].iloc[-1]) if "est_profit_t" in bench.columns and not bench.empty else 7.8

    zip_bytes = try_download_week_zip()
    if zip_bytes is not None:
        member_name, df = read_table_from_zip(zip_bytes)
        cap_trillion, idx_pts = parse_cap_and_index(df)
    else:
        fallback = fetch_latest_taiex_from_fmtqik()
        if fallback is None:
            raise RuntimeError("week.zip 與 FMTQIK 備援皆無法取得資料")
        idx_pts, member_name = fallback
        # 以既有基準比例推估市值，避免完全停擺；若想嚴格只收官方總市值可改為保留 prev_cap
        ratio = (idx_pts / prev_idx) if prev_idx > 0 else 1.0
        cap_trillion = round(prev_cap * ratio, 4)
        print(f"改用備援指數：{member_name} ({idx_pts})，推估市值={cap_trillion} 兆元")

    today = datetime.now().strftime("%Y-%m-%d")
    new_row = {
        "updated_at": today,
        "base_cap_t": cap_trillion,
        "base_idx_pts": idx_pts,
        "est_profit_t": est_profit_t,
        "source_member": member_name,
    }

    if not bench.empty and "updated_at" in bench.columns and str(bench["updated_at"].iloc[-1]) == today:
        bench.iloc[-1] = new_row
    else:
        bench = pd.concat([bench, pd.DataFrame([new_row])], ignore_index=True)

    atomic_write_csv(bench, csv_path)
    print(f"已更新：{csv_path} -> {new_row}")


if __name__ == "__main__":
    main()
