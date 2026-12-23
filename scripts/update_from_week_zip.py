import io
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

WEEK_PAGE_URL = "https://www.twse.com.tw/zh/trading/statistics/week.html"
CANDIDATE_PAGE_URLS = [
    "https://wwwc.twse.com.tw/zh/trading/statistics/week.html",
    "https://www.twse.com.tw/zh/trading/statistics/week.html",
]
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
    return CANDIDATE_CSV[0]


def _looks_like_zip(data: bytes) -> bool:
    return len(data) >= 4 and data[:2] == b"PK"


def download_week_zip(zip_url: str | None = None) -> bytes:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": WEEK_PAGE_URL,
    }
    urls_to_try = [zip_url] if zip_url else list(CANDIDATE_ZIP_URLS)

    # 1. 先嘗試直接下載候選 week.zip
    for u in urls_to_try:
        if not u:
            continue
        try:
            resp = requests.get(u, headers=headers, timeout=60)
            if resp.ok and _looks_like_zip(resp.content):
                print(f"直接下載成功：{u}")
                return resp.content
            print(f"直接下載非 ZIP：{u} (status={resp.status_code}, head={resp.content[:80]!r})")
        except Exception as e:
            print(f"直接下載失敗 {u}：{e}")

    # 2. 若直連失敗，再從頁面放寬比對任何 week 相關壓縮/表格連結
    for page_url in CANDIDATE_PAGE_URLS:
        try:
            resp = requests.get(page_url, headers=headers, timeout=30)
            resp.raise_for_status()
            html = resp.text
            matches = re.findall(
                r'["\']([^"\']*week\.(?:zip|csv|xls|xlsx)[^"\']*)["\']',
                html,
                re.I,
            )
            for m in matches:
                candidate = requests.compat.urljoin(page_url, m)
                r2 = requests.get(candidate, headers=headers, timeout=60)
                if r2.ok and _looks_like_zip(r2.content):
                    print(f"由頁面解析下載成功：{candidate}")
                    return r2.content
        except Exception as e:
            print(f"頁面解析失敗 {page_url}：{e}")

    raise RuntimeError("無法取得合法 week.zip（可能是 TWSE 阻擋雲端 IP 或下載路徑已變更）")


def read_table_from_zip(zip_bytes: bytes) -> tuple[str, pd.DataFrame]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        target = next(
            (n for n in names if n.lower().endswith((".csv", ".xls", ".xlsx"))),
            None,
        )
        if not target:
            raise RuntimeError(f"ZIP 內沒有可解析的表格檔，內容為：{names}")

        raw = zf.read(target)
        ext = Path(target).suffix.lower()
        if ext == ".xlsx":
            return target, pd.read_excel(io.BytesIO(raw))
        if ext == ".xls":
            return target, pd.read_excel(io.BytesIO(raw), engine="xlrd")

        for enc in ("utf-8-sig", "cp950", "big5"):
            try:
                text = raw.decode(enc)
                return target, pd.read_csv(io.StringIO(text))
            except UnicodeDecodeError:
                continue
        raise RuntimeError(f"{target} 無法以常見編碼解碼")


def extract_number(val) -> float | None:
    if pd.isna(val):
        return None
    s = str(val).replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def parse_cap_and_index(df: pd.DataFrame) -> tuple[float, float]:
    """
    從解開的表格中嘗試抓取：
    - cap_trillion：總市值（兆元）
    - idx_pts：加權指數點位
    ※ 若第一次執行 log 顯示單位或欄位名稱不同，調整下方關鍵字與單位換算即可。
    """
    cap_keywords = ("總市值", "上市總市值", "市值")
    idx_keywords = ("發行量加權股價指數", "加權指數", "收盤指數", "指數")

    cap_val = None
    cap_col_name = ""
    idx_val = None

    for col in df.columns:
        col_str = str(col)
        if cap_val is None and any(k in col_str for k in cap_keywords):
            nums = [extract_number(v) for v in df[col].dropna()]
            nums = [n for n in nums if n and n > 0]
            if nums:
                cap_val = nums[-1]
                cap_col_name = col_str
        if idx_val is None and any(k in col_str for k in idx_keywords):
            nums = [extract_number(v) for v in df[col].dropna()]
            nums = [n for n in nums if n and n > 0]
            if nums:
                idx_val = nums[-1]

    if cap_val is None or idx_val is None:
        raise RuntimeError(
            f"無法自動對應市值或指數欄位，請檢查 log：\n欄位={list(df.columns)}\n前5列：\n{df.head(5)}"
        )

    # 依欄位單位提示換算為「兆元」
    if "百萬元" in cap_col_name or "百萬" in cap_col_name:
        cap_trillion = cap_val / 1e6
    elif "千元" in cap_col_name:
        cap_trillion = cap_val / 1e9
    elif "億元" in cap_col_name or "億" in cap_col_name:
        cap_trillion = cap_val / 1e4
    elif cap_val > 1e10:  # 視為元
        cap_trillion = cap_val / 1e12
    else:
        cap_trillion = cap_val

    # 合理性防護，避免單位誤判覆蓋 CSV
    if not (20.0 <= cap_trillion <= 500.0):
        raise ValueError(f"換算後的總市值異常：{cap_trillion:.4f} 兆元（原始值={cap_val}，欄位={cap_col_name}）")
    if not (5000.0 <= idx_val <= 150000.0):
        raise ValueError(f"抓到的加權指數異常：{idx_val}")

    return round(cap_trillion, 4), round(idx_val, 2)


def atomic_write_csv(df: pd.DataFrame, target_path: Path) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".csv.tmp")
    df.to_csv(tmp_path, index=False, encoding="utf-8-sig")
    os.replace(tmp_path, target_path)


def main() -> None:
    zip_bytes = download_week_zip()
    member_name, df = read_table_from_zip(zip_bytes)
    print(f"已解出：{member_name}，列數={len(df)}，欄位={list(df.columns)}")
    print(df.head(5))

    cap_trillion, idx_pts = parse_cap_and_index(df)
    print(f"解析結果：base_cap_t={cap_trillion} 兆元，base_idx_pts={idx_pts} 點")

    csv_path = resolve_csv_path()
    if csv_path.exists():
        bench = pd.read_csv(csv_path, encoding="utf-8-sig")
        est_profit_t = float(bench["est_profit_t"].iloc[-1]) if "est_profit_t" in bench.columns and not bench.empty else 7.8
    else:
        bench = pd.DataFrame(
            columns=["updated_at", "base_cap_t", "base_idx_pts", "est_profit_t", "source_member"]
        )
        est_profit_t = 7.8

    today = datetime.now().strftime("%Y-%m-%d")
    new_row = {
        "updated_at": today,
        "base_cap_t": cap_trillion,
        "base_idx_pts": idx_pts,
        "est_profit_t": est_profit_t,
        "source_member": member_name,
    }

    # 同日重複執行時覆蓋當天那一列，避免無限膨脹
    if not bench.empty and "updated_at" in bench.columns and str(bench["updated_at"].iloc[-1]) == today:
        bench.iloc[-1] = new_row
    else:
        bench = pd.concat([bench, pd.DataFrame([new_row])], ignore_index=True)

    atomic_write_csv(bench, csv_path)
    print(f"已更新：{csv_path}")


if __name__ == "__main__":
    main()
