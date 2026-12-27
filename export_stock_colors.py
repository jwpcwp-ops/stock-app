import json
import re
from pathlib import Path
import openpyxl
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
XLSX_PATH = BASE_DIR / "StockIDs.xlsx"
CSV_PATH = BASE_DIR / "基本面與估價總表.csv"

OUT_COLORS = BASE_DIR / "data" / "stock_colors.json"          # 保留相容性（文字色對照）
OUT_TEXT_COLORS = BASE_DIR / "data" / "stock_text_colors.json"
OUT_EPS = BASE_DIR / "data" / "eps_gt1_codes.json"

# 黑底用暖金字色（不加底色、降低光暈刺眼感）
EPS_TEXT_COLOR = "#F5D061"

EPS_COLS = [
    "稀釋EPS_Y1_2025",
    "稀釋EPS_Y2_2024",
    "稀釋EPS_Y3_2023",
    "稀釋EPS_Y4_2022",
    "稀釋EPS_Y5_2021",
]


def _norm_code(val) -> str:
    s = re.sub(r"\.0+$", "", str(val or "").strip())
    s = s.removeprefix("TW").removeprefix("tw")
    return s.zfill(4) if s.isdigit() else s


def _argb_to_hex(fill) -> str | None:
    if not fill or fill.fill_type is None:
        return None
    if getattr(fill.start_color, "type", None) != "rgb":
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


def _load_eps_gt1_codes() -> list[str]:
    if not CSV_PATH.is_file():
        return []
    df = pd.read_csv(CSV_PATH, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    code_col = "代碼" if "代碼" in df.columns else df.columns[0]
    existing_eps = [c for c in EPS_COLS if c in df.columns]
    if len(existing_eps) != len(EPS_COLS):
        return []

    num = df[existing_eps].apply(pd.to_numeric, errors="coerce")
    mask = (num > 1).all(axis=1)

    codes = []
    for raw in df.loc[mask, code_col]:
        code = _norm_code(raw)
        if code and code != "99991":
            codes.append(code)
    return sorted(set(codes))


def _load_xlsx_colors() -> dict[str, str]:
    color_map = {}
    if not XLSX_PATH.is_file():
        return color_map
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb["StockIDs"] if "StockIDs" in wb.sheetnames else wb.active
    for r in range(2, ws.max_row + 1):
        code = _norm_code(ws.cell(r, 1).value)
        if not code or code == "99991":
            continue
        cell_color = _argb_to_hex(ws.cell(r, 1).fill)
        if cell_color:
            color_map[code] = cell_color
    return color_map


def main():
    eps_codes = _load_eps_gt1_codes()
    xlsx_colors = _load_xlsx_colors()

    # 只針對 5 年稀釋 EPS 皆 > 1 的股票輸出文字色；不寫入背景底色
    text_color_map = {code: EPS_TEXT_COLOR for code in eps_codes}

    OUT_COLORS.parent.mkdir(parents=True, exist_ok=True)
    OUT_COLORS.write_text(
        json.dumps(text_color_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    OUT_TEXT_COLORS.write_text(
        json.dumps(text_color_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    OUT_EPS.write_text(
        json.dumps(eps_codes, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"EPS>1 (5年皆>1): {len(eps_codes)} 檔 -> {OUT_EPS}")
    print(f"文字色對照: {len(text_color_map)} 檔 -> {OUT_TEXT_COLORS}")
    if xlsx_colors:
        print(f"提示：偵測到 StockIDs.xlsx 既有底色 {len(xlsx_colors)} 筆（已略過底色，僅套用文字色）")


if __name__ == "__main__":
    main()