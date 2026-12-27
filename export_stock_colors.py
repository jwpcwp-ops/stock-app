import json
import re
from pathlib import Path
import openpyxl

XLSX_CANDIDATES = [
    Path("StockIDs.xlsx"),
    Path(r"D:\2026Q1\下載網站\代碼設置\StockIDs.xlsx"),
]
OUT_PATH = Path("data/stock_colors.json")
DEFAULT_COLOR = "#2E5B3B"


def _norm_code(val) -> str:
    s = re.sub(r"\.0+$", "", str(val or "").strip())
    s = s.removeprefix("TW").removeprefix("tw")
    return s.zfill(4) if s.isdigit() else s


def _argb_to_hex(fill) -> str | None:
    if not fill or fill.fill_type is None:
        return None
    rgb = getattr(fill.start_color, "rgb", None)
    if not rgb or not isinstance(rgb, str):
        return None
    rgb = rgb.strip().upper()
    if rgb in {"00000000", "FFFFFFFF"}:
        return None
    if len(rgb) == 8:
        rgb = rgb[2:]
    return f"#{rgb}" if len(rgb) == 6 else None


def _find_xlsx() -> Path:
    for p in XLSX_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError("找不到 StockIDs.xlsx")


def main():
    xlsx_path = _find_xlsx()
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb["StockIDs"] if "StockIDs" in wb.sheetnames else wb.active

    headers = {
        str(ws.cell(1, c).value).strip(): c
        for c in range(1, ws.max_column + 1)
        if ws.cell(1, c).value is not None
    }
    code_col = headers.get("代碼") or headers.get("代號") or 1
    gt1_col = headers.get("EPS_GT1")

    color_map = {}
    for r in range(2, ws.max_row + 1):
        code = _norm_code(ws.cell(r, code_col).value)
        if not code or code == "99991":
            continue

        gt1 = int(ws.cell(r, gt1_col).value or 0) if gt1_col else 0
        cell_color = _argb_to_hex(ws.cell(r, code_col).fill)

        if gt1 == 1 or cell_color:
            color_map[code] = cell_color or DEFAULT_COLOR

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(color_map, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已從 {xlsx_path} 輸出 {len(color_map)} 檔底色對照 -> {OUT_PATH}")


if __name__ == "__main__":
    main()