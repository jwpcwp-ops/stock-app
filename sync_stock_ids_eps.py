import re
from pathlib import Path
import openpyxl
import pandas as pd

CSV_CANDIDATES = [
    Path("資料/基本面與估價總表.csv"),
    Path("基本面與估價總表.csv"),
]
XLSX_PATH = Path("StockIDs.xlsx")
TARGET_COLS = ("EPS_GT1", "EPS_5Y_MIN", "EPS_YEARS")


def _clean_code(val) -> str:
    s = re.sub(r"\.0+$", "", str(val or "").strip()).strip()
    return s.zfill(4) if s.isdigit() else s


def _parse_num(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("%", "").strip()
    if not s or s in {"-", "--", "N/A", "nan", "None", "未公告", ""}:
        return None
    try:
        num = float(s)
        return num if pd.notna(num) else None
    except ValueError:
        return None


def _find_csv() -> Path:
    for p in CSV_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError("找不到 基本面與估價總表.csv")


def load_eps_5y_map(csv_path: Path) -> dict[str, dict]:
    df = None
    for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
        try:
            df = pd.read_csv(csv_path, encoding=enc, dtype=str, keep_default_na=False)
            if not df.empty:
                break
        except Exception:
            df = None
    if df is None or df.empty:
        return {}

    df.columns = [str(c).replace("\r", "").replace("\n", "").strip() for c in df.columns]
    code_col = next((c for c in df.columns if "代碼" in c or "代號" in c), None)
    if not code_col:
        return {}

    eps_cols = []
    for c in df.columns:
        m = re.match(r"^稀釋EPS_Y([1-5])_(\d{4})$", c)
        if m:
            eps_cols.append((int(m.group(1)), m.group(2), c))
    eps_cols.sort(key=lambda x: x[0])
    if len(eps_cols) < 5:
        return {}
    eps_cols = eps_cols[:5]

    years = [y for _, y, _ in eps_cols]
    span = f"{years[-1]}~{years[0]}"

    result = {}
    for _, row in df.iterrows():
        code = _clean_code(row.get(code_col, ""))
        if not code or code == "99991":
            continue

        vals = [_parse_num(row.get(col, "")) for _, _, col in eps_cols]
        all_gt_1 = all(v is not None and v > 1.0 for v in vals)
        valid_vals = [v for v in vals if v is not None]

        result[code] = {
            "EPS_GT1": 1 if all_gt_1 else 0,
            "EPS_5Y_MIN": round(min(valid_vals), 2) if valid_vals else None,
            "EPS_YEARS": span,
        }
    return result


def _pick_sheet(wb: openpyxl.Workbook):
    for name in ("StockIDs", "代碼", "Sheet1"):
        if name in wb.sheetnames:
            return wb[name]
    return wb.active


def main():
    if not XLSX_PATH.is_file():
        raise FileNotFoundError(f"找不到 {XLSX_PATH}")

    csv_path = _find_csv()
    eps_map = load_eps_5y_map(csv_path)

    wb = openpyxl.load_workbook(XLSX_PATH)
    ws = _pick_sheet(wb)

    headers = {str(ws.cell(1, c).value).strip(): c for c in range(1, ws.max_column + 1) if ws.cell(1, c).value is not None}
    code_col_idx = headers.get("代碼") or headers.get("代號")
    if not code_col_idx:
        raise ValueError("StockIDs.xlsx 找不到「代碼」欄")

    col_indices = {}
    next_col = ws.max_column + 1
    for col_name in TARGET_COLS:
        if col_name in headers:
            col_indices[col_name] = headers[col_name]
        else:
            ws.cell(1, next_col, col_name)
            col_indices[col_name] = next_col
            next_col += 1

    matched_gt1 = 0
    for r in range(2, ws.max_row + 1):
        raw_code = ws.cell(r, code_col_idx).value
        code = _clean_code(raw_code)
        if not code:
            continue

        rec = eps_map.get(code) or eps_map.get(str(raw_code).strip())
        if rec:
            flag = rec["EPS_GT1"]
            min_eps = rec["EPS_5Y_MIN"]
            span = rec["EPS_YEARS"]
        else:
            flag, min_eps, span = 0, None, ""

        ws.cell(r, col_indices["EPS_GT1"], flag)
        ws.cell(r, col_indices["EPS_5Y_MIN"], min_eps)
        ws.cell(r, col_indices["EPS_YEARS"], span)
        if flag == 1:
            matched_gt1 += 1

    wb.save(XLSX_PATH)
    print(f"完成同步（來源: {csv_path}）：{matched_gt1} 檔 5 年稀釋 EPS 皆 > 1")


if __name__ == "__main__":
    main()