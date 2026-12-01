from datetime import datetime, timedelta
import logging
import os
import time
import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# ===========================================================
# 9 大策略參數設定區
# ===========================================================
LOOKBACK_DAYS = 250
LOW_PRICE_RATIO = 1.10
MIN_VOLUME = 500
VOL_MULTIPLIER = 2.0

MIN_BREAKOUT_VOLUME = 10000
VOLUME_FACTOR = 2.0

MIN_MACD_VOLUME = 500
MACD_VOL_MULTIPLIER = 1.5

MIN_KINGKONG_VOLUME = 10000
KINGKONG_VOL_MULTIPLIER = 3.0

MIN_MA_MACD_VOLUME = 5000
MA_MACD_VOL_MULTIPLIER = 2.0

MIN_SWING_VOLUME = 5000
SWING_VOL_MULTIPLIER = 2.0

MIN_TREND_REV_VOLUME = 5000
TREND_REV_VOL_MULTIPLIER = 2.0

MIN_MA_CONV_VOLUME = 500
MA_CONV_VOL_MULTIPLIER = 1.5
MA_CONV_THRESHOLD = 0.025

MIN_BOTTOM_SURGE_VOLUME = 1000
BOTTOM_VOL_MA_PERIOD = 20
BOTTOM_SURGE_MULTIPLIER_MIN = 1.4
BOTTOM_SURGE_MULTIPLIER_MAX = 2.0
BOTTOM_RANGE_PCT = 0.20

MAX_KEEP_BARS = 300
FULL_HISTORY_DAYS = 450
BATCH_SIZE = 50
BATCH_SLEEP = 0.2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TXT_DIR = os.path.join(BASE_DIR, "txt_data")
os.makedirs(TXT_DIR, exist_ok=True)

LOCAL_STOCK_IDS_PATH = r"D:\2026Q1\下載網站\代碼設置\StockIDs.xlsx"
REPO_STOCK_IDS_PATH = os.path.join(BASE_DIR, "StockIDs.xlsx")
STOCK_IDS_PATH = (
    REPO_STOCK_IDS_PATH
    if os.path.exists(REPO_STOCK_IDS_PATH)
    else LOCAL_STOCK_IDS_PATH
)
OUTPUT_CSV_PATH = os.path.join(BASE_DIR, "smart_selected_output.csv")

if not os.path.exists(STOCK_IDS_PATH):
  print(f"❌ 找不到股票代碼檔: {STOCK_IDS_PATH}", flush=True)
  exit(1)

df_ids = pd.read_excel(STOCK_IDS_PATH, sheet_name="StockIDs", dtype={"代碼": str})
df_ids["代碼"] = (
    df_ids["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
)

today_dt = datetime.today().date()
end_date = (today_dt + timedelta(days=1)).strftime("%Y-%m-%d")
full_start_date = (today_dt - timedelta(days=FULL_HISTORY_DAYS)).strftime("%Y-%m-%d")

ALL_STRATEGIES = [
    "主力底部吃貨",
    "突破前高",
    "MACD 選股",
    "金剛指標",
    "均線與MACD篩選",
    "波段買點",
    "多空轉折信號",
    "5均線匯集",
    "底部量大強漲",
]
strategy_results = {name: [] for name in ALL_STRATEGIES}


# ==========================================
# 9 大策略判斷函數
# ==========================================
def check_accumulation_signal(k_records):
  if len(k_records) < LOOKBACK_DAYS:
    return False
  closes = [i["close"] for i in k_records]
  vols = [i["vol"] for i in k_records]
  idx = len(k_records) - 1
  lowest_val = min(closes[max(0, idx - (LOOKBACK_DAYS - 1)) : idx + 1])
  vol_ma = sum(vols[max(0, idx - 19) : idx + 1]) / 20
  return (
      closes[idx] <= lowest_val * LOW_PRICE_RATIO
      and vols[idx] >= vol_ma * VOL_MULTIPLIER
      and vols[idx] >= MIN_VOLUME
  )


def check_breakout_signal(k_records):
  if len(k_records) < 60:
    return False
  highs = [i["high"] for i in k_records]
  vols = [i["vol"] for i in k_records]
  idx = len(k_records) - 1
  ch60 = highs[idx] >= max(highs[max(0, idx - 59) : idx])
  vol_ma = sum(vols[max(0, idx - 19) : idx + 1]) / 20
  return (
      ch60
      and vols[idx] > vol_ma * VOLUME_FACTOR
      and vols[idx] >= MIN_BREAKOUT_VOLUME
  )


def check_macd_signal(k_records):
  if len(k_records) < 50:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  dif = (
      s_close.ewm(span=12, adjust=False).mean()
      - s_close.ewm(span=26, adjust=False).mean()
  )
  dem = dif.ewm(span=9, adjust=False).mean()
  vol_ma = s_vol.rolling(window=20).mean().iloc[-1]
  idx = len(k_records) - 1
  return (
      dif.iloc[idx - 1] <= dem.iloc[idx - 1]
      and dif.iloc[idx] > dem.iloc[idx]
      and dif.iloc[idx] > 0
      and s_vol.iloc[idx] > (vol_ma * MACD_VOL_MULTIPLIER)
      and s_vol.iloc[idx] >= MIN_MACD_VOLUME
  )


def check_kingkong_signal(k_records):
  if len(k_records) < 200:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  idx = len(k_records) - 1
  ma200 = s_close.rolling(window=200).mean().iloc[idx]
  ma20_vol = s_vol.rolling(window=20).mean().iloc[idx]
  is_ok = (
      s_close.ewm(span=3, adjust=False).mean().iloc[idx]
      > s_close.ewm(span=15, adjust=False).mean().iloc[idx]
  )
  return (
      is_ok
      and s_close.iloc[idx] > ma200
      and s_close.iloc[idx] >= max(s_close.iloc[idx - 2 : idx])
      and s_vol.iloc[idx] > ma20_vol * KINGKONG_VOL_MULTIPLIER
      and s_vol.iloc[idx] >= MIN_KINGKONG_VOLUME
  )


def check_ma_macd_signal(k_records):
  if len(k_records) < 40:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  ma3 = s_close.rolling(window=3).mean()
  ma7 = s_close.rolling(window=7).mean()
  dif = (
      s_close.ewm(span=12, adjust=False).mean()
      - s_close.ewm(span=26, adjust=False).mean()
  )
  dem = dif.ewm(span=9, adjust=False).mean()
  vol_ma20 = s_vol.rolling(window=20).mean()
  idx = len(k_records) - 1
  return (
      (ma3.iloc[idx - 1] <= ma7.iloc[idx - 1])
      and (ma3.iloc[idx] > ma7.iloc[idx])
      and (dif.iloc[idx - 1] <= dem.iloc[idx - 1])
      and (dif.iloc[idx] > dem.iloc[idx])
      and (dif.iloc[idx] > 0)
      and (s_vol.iloc[idx] > vol_ma20.iloc[idx] * MA_MACD_VOL_MULTIPLIER)
      and (s_vol.iloc[idx] >= MIN_MA_MACD_VOLUME)
  )


def check_swing_signal(k_records):
  if len(k_records) < 35:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  ema3 = s_close.ewm(span=3, adjust=False).mean()
  ema15 = s_close.ewm(span=15, adjust=False).mean()
  ema30 = s_close.ewm(span=35, adjust=False).mean()
  seishin = (ema3 > ema15) & (s_close > ema15) & (ema15 > ema30)
  idx = len(k_records) - 1
  if idx < 1:
    return False
  is_new = seishin.iloc[idx] and not seishin.iloc[idx - 1]
  is_cont = (
      seishin.iloc[idx] and seishin.iloc[idx - 1] and not seishin.iloc[idx - 2]
      if idx >= 2
      else False
  )
  vol_ma5 = s_vol.rolling(window=5).mean().iloc[idx]
  return (
      (is_new or is_cont)
      and s_vol.iloc[idx] > vol_ma5 * SWING_VOL_MULTIPLIER
      and s_vol.iloc[idx] >= MIN_SWING_VOLUME
  )


def check_trend_reversal_signal(k_records):
  if len(k_records) < 30:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  ema3 = s_close.ewm(span=3, adjust=False).mean()
  ma5 = s_close.rolling(window=5).mean()
  vol_ma20 = s_vol.rolling(window=20).mean()
  idx = len(k_records) - 1
  if idx < 1:
    return False
  return (
      (ema3.iloc[idx - 1] <= ma5.iloc[idx - 1])
      and (ema3.iloc[idx] > ma5.iloc[idx])
      and (s_vol.iloc[idx] > vol_ma20.iloc[idx] * TREND_REV_VOL_MULTIPLIER)
      and (s_vol.iloc[idx] >= MIN_TREND_REV_VOLUME)
  )


def check_ma_convergence_signal(k_records):
  if len(k_records) < 130:
    return False
  s_close = pd.Series([i["close"] for i in k_records])
  s_vol = pd.Series([i["vol"] for i in k_records])
  ema3 = s_close.ewm(span=3, adjust=False).mean()
  ema7 = s_close.ewm(span=7, adjust=False).mean()
  ema35 = s_close.ewm(span=35, adjust=False).mean()
  ema60 = s_close.ewm(span=60, adjust=False).mean()
  ema120 = s_close.ewm(span=120, adjust=False).mean()
  idx = len(k_records) - 1
  vals = [
      ema3.iloc[idx],
      ema7.iloc[idx],
      ema35.iloc[idx],
      ema60.iloc[idx],
      ema120.iloc[idx],
  ]
  is_conv = (max(vals) - min(vals)) / min(vals) <= MA_CONV_THRESHOLD
  dif = (
      s_close.ewm(span=12, adjust=False).mean()
      - s_close.ewm(span=26, adjust=False).mean()
  )
  dem = dif.ewm(span=9, adjust=False).mean()
  macd_bar = (dif - dem) * 2
  is_macd = (macd_bar.iloc[idx] > macd_bar.iloc[idx - 1]) and (
      dif.iloc[idx] > dem.iloc[idx] or macd_bar.iloc[idx] > 0
  )
  ma5 = s_close.rolling(window=5).mean()
  vol_ma20 = s_vol.rolling(window=20).mean().iloc[idx]
  return (
      is_conv
      and is_macd
      and (ema3.iloc[idx] > ma5.iloc[idx])
      and (s_vol.iloc[idx] > vol_ma20 * MA_CONV_VOL_MULTIPLIER)
      and (s_vol.iloc[idx] >= MIN_MA_CONV_VOLUME)
  )


def check_bottom_surge_signal(k_records):
  if len(k_records) < 60:
    return False
  highs = [i["high"] for i in k_records]
  lows = [i["low"] for i in k_records]
  closes = [i["close"] for i in k_records]
  opens = [i["open"] for i in k_records]
  vols = [i["vol"] for i in k_records]
  idx = len(k_records) - 1
  period_high = max(highs[max(0, idx - 59) : idx])
  period_low = min(lows[max(0, idx - 59) : idx])
  if period_low == 0:
    return False
  price_range_ratio = (period_high - period_low) / period_low
  vol_ma = (
      sum(vols[max(0, idx - BOTTOM_VOL_MA_PERIOD) : idx])
      / BOTTOM_VOL_MA_PERIOD
  )
  return (
      price_range_ratio < BOTTOM_RANGE_PCT
      and vols[idx] >= MIN_BOTTOM_SURGE_VOLUME
      and vols[idx] >= vol_ma * BOTTOM_SURGE_MULTIPLIER_MIN
      and vols[idx] <= vol_ma * BOTTOM_SURGE_MULTIPLIER_MAX
      and closes[idx] > opens[idx]
      and (highs[idx] - closes[idx]) / (highs[idx] - lows[idx] + 1e-6) < 0.15
  )


# ==========================================
# 讀寫、補齊與選股輔助
# ==========================================
def normalize_code(raw_val):
  s = str(raw_val).strip()
  if not s or s.lower() == "nan":
    return ""
  return s.zfill(4) if s.isdigit() and len(s) < 4 else s


def load_local_txt_df(txt_path):
  if not os.path.exists(txt_path):
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  rows = []
  try:
    with open(txt_path, "r", encoding="utf-8", errors="ignore") as f:
      for line in f:
        parts = line.strip().split()
        if len(parts) < 6:
          continue
        rows.append({
            "date": parts[0].strip(),
            "open": float(parts[1]),
            "high": float(parts[2]),
            "low": float(parts[3]),
            "close": float(parts[4]),
            "vol": int(float(parts[5])),
        })
  except Exception:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  if not rows:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  df_loc = pd.DataFrame(rows)
  df_loc["_dt"] = pd.to_datetime(df_loc["date"], format="%Y/%m/%d", errors="coerce")
  return (
      df_loc.dropna(subset=["_dt"])
      .sort_values("_dt")
      .drop_duplicates(subset=["date"], keep="last")
      .tail(MAX_KEEP_BARS)
      .drop(columns=["_dt"])
      .reset_index(drop=True)
  )


def df_to_records(df_clean):
  if df_clean is None or df_clean.empty:
    return []
  return [
      {
          "date": str(r["date"]).strip(),
          "open": float(r["open"]),
          "high": float(r["high"]),
          "low": float(r["low"]),
          "close": float(r["close"]),
          "vol": int(float(r["vol"])),
      }
      for _, r in df_clean.iterrows()
  ]


def write_txt(df_clean, txt_path):
  recs = df_to_records(df_clean)
  with open(txt_path, "w", encoding="utf-8") as f:
    for r in recs:
      f.write(
          f"{r['date']} {r['open']:.2f} {r['high']:.2f} {r['low']:.2f} {r['close']:.2f} {r['vol']}\n"
      )
  return recs


def merge_and_trim(df_old, df_new):
  frames = [d for d in (df_old, df_new) if d is not None and not d.empty]
  if not frames:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  df_m = pd.concat(frames, ignore_index=True)
  df_m["_dt"] = pd.to_datetime(df_m["date"], format="%Y/%m/%d", errors="coerce")
  return (
      df_m.dropna(subset=["_dt"])
      .sort_values("_dt")
      .drop_duplicates(subset=["date"], keep="last")
      .tail(MAX_KEEP_BARS)
      .drop(columns=["_dt"])
      .reset_index(drop=True)
  )


def yf_df_to_records_df(df_sub):
  if df_sub is None or df_sub.empty:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  out = []
  for idx, r in df_sub.iterrows():
    try:
      dt_obj = pd.to_datetime(idx)
      if hasattr(dt_obj, "tz") and dt_obj.tz is not None:
        dt_obj = dt_obj.tz_convert("Asia/Taipei").tz_localize(None)
      out.append({
          "date": dt_obj.strftime("%Y/%m/%d"),
          "open": float(r["Open"]),
          "high": float(r["High"]),
          "low": float(r["Low"]),
          "close": float(r["Close"]),
          "vol": int(float(r["Volume"])),
      })
    except Exception:
      continue
  return pd.DataFrame(out)


def extract_ohlcv(df, ticker_key):
  if df is None or df.empty:
    return pd.DataFrame()
  if isinstance(df.columns, pd.MultiIndex):
    lvl0 = df.columns.get_level_values(0)
    lvl1 = df.columns.get_level_values(1)
    if ticker_key in lvl1:
      sub = df.xs(ticker_key, axis=1, level=1)
    elif ticker_key in lvl0:
      sub = df.xs(ticker_key, axis=1, level=0)
    else:
      df.columns = lvl0
      sub = df
  else:
    sub = df
  needed = ["Open", "High", "Low", "Close", "Volume"]
  return sub[needed].dropna() if all(c in sub.columns for c in needed) else pd.DataFrame()


def quick_two_fallback(code, start_str, end_str):
  tk = f"{code}.TWO"
  try:
    df_s = yf.download(
        tk, start=start_str, end=end_str, progress=False, auto_adjust=False
    )
    return extract_ohlcv(df_s, tk)
  except Exception:
    return pd.DataFrame()


def run_strategies(code, k_records):
  if not k_records:
    return
  if check_accumulation_signal(k_records):
    strategy_results["主力底部吃貨"].append(code)
  if check_breakout_signal(k_records):
    strategy_results["突破前高"].append(code)
  if check_macd_signal(k_records):
    strategy_results["MACD 選股"].append(code)
  if check_kingkong_signal(k_records):
    strategy_results["金剛指標"].append(code)
  if check_ma_macd_signal(k_records):
    strategy_results["均線與MACD篩選"].append(code)
  if check_swing_signal(k_records):
    strategy_results["波段買點"].append(code)
  if check_trend_reversal_signal(k_records):
    strategy_results["多空轉折信號"].append(code)
  if check_ma_convergence_signal(k_records):
    strategy_results["5均線匯集"].append(code)
  if check_bottom_surge_signal(k_records):
    strategy_results["底部量大強漲"].append(code)


# ==========================================
# 1. 自動補齊當日／缺漏資料
# ==========================================
codes = []
col_name = "代碼" if "代碼" in df_ids.columns else df_ids.columns[0]
for val in df_ids[col_name]:
  c = normalize_code(val)
  if c and c not in codes:
    codes.append(c)

mkt_last_dt = None
try:
  df_mkt = yf.download(
      "^TWII",
      start=(today_dt - timedelta(days=10)).strftime("%Y-%m-%d"),
      end=end_date,
      progress=False,
      auto_adjust=False,
  )
  mkt_clean = extract_ohlcv(df_mkt, "^TWII")
  mkt_df = yf_df_to_records_df(mkt_clean)
  if not mkt_df.empty:
    mkt_last_dt = pd.to_datetime(mkt_df["date"], format="%Y/%m/%d", errors="coerce").max()
except Exception:
  mkt_last_dt = None

plan_items = []
for c in codes:
  txt_path = os.path.join(TXT_DIR, f"TW{c}.txt")
  df_loc = load_local_txt_df(txt_path)
  if df_loc.empty:
    plan_items.append({
        "code": c,
        "txt_path": txt_path,
        "df_loc": df_loc,
        "mode": "full",
        "start_str": full_start_date,
    })
  else:
    last_dt_loc = pd.to_datetime(df_loc["date"], format="%Y/%m/%d", errors="coerce").max()
    if (
        mkt_last_dt is not None
        and pd.notna(last_dt_loc)
        and last_dt_loc.date() >= mkt_last_dt.date()
    ):
      plan_items.append({
          "code": c,
          "txt_path": txt_path,
          "df_loc": df_loc,
          "mode": "skip",
          "start_str": None,
      })
    else:
      next_start = (
          (last_dt_loc.date() + timedelta(days=1))
          if pd.notna(last_dt_loc)
          else (today_dt - timedelta(days=3))
      )
      plan_items.append({
          "code": c,
          "txt_path": txt_path,
          "df_loc": df_loc,
          "mode": "incr",
          "start_str": next_start.strftime("%Y-%m-%d"),
      })

full_cnt = sum(1 for x in plan_items if x["mode"] == "full")
incr_cnt = sum(1 for x in plan_items if x["mode"] == "incr")
skip_cnt = sum(1 for x in plan_items if x["mode"] == "skip")
print(
    f"共 {len(codes)} 檔｜新股全量 {full_cnt}｜補最新日 {incr_cnt}｜已最新 {skip_cnt}",
    flush=True,
)

need_fetch = [x for x in plan_items if x["mode"] in ("full", "incr")]
updated_txt = 0

for batch_idx in range(0, len(need_fetch), BATCH_SIZE):
  batch_slice = need_fetch[batch_idx : batch_idx + BATCH_SIZE]
  batch_start_str = min(x["start_str"] for x in batch_slice if x["start_str"])
  ticker_map = {
      x["code"]: ("^TWII" if x["code"] == "99991" else f"{x['code']}.TW")
      for x in batch_slice
  }

  batch_frames = {}
  try:
    df_batch = yf.download(
        " ".join(ticker_map.values()),
        start=batch_start_str,
        end=end_date,
        group_by="ticker",
        progress=False,
        auto_adjust=False,
        threads=True,
    )
    for c, tk in ticker_map.items():
      cleaned = extract_ohlcv(df_batch, tk)
      if not cleaned.empty:
        batch_frames[c] = cleaned
  except Exception:
    pass

  for item in batch_slice:
    c = item["code"]
    df_dl = batch_frames.get(c)
    if (df_dl is None or df_dl.empty) and c != "99991":
      df_dl = quick_two_fallback(c, item["start_str"], end_date)

    df_new = yf_df_to_records_df(df_dl)
    df_merged = merge_and_trim(
        item["df_loc"] if item["mode"] == "incr" else None, df_new
    )
    if not df_merged.empty:
      write_txt(df_merged, item["txt_path"])
      updated_txt += 1

  print(
      f"補檔進度: {min(batch_idx + BATCH_SIZE, len(need_fetch))}/{len(need_fetch)}"
      f" | 已更新 TXT: {updated_txt}",
      flush=True,
  )
  time.sleep(BATCH_SLEEP)

# ==========================================
# 2. 資料補齊完成後，直接執行 9 大智慧選股
# ==========================================
print("開始執行 9 大智慧選股...", flush=True)
for c in codes:
  txt_path = os.path.join(TXT_DIR, f"TW{c}.txt")
  df_ready = load_local_txt_df(txt_path)
  if not df_ready.empty:
    run_strategies(c, df_to_records(df_ready))

output_data = []
for strat_name in ALL_STRATEGIES:
  hits = strategy_results[strat_name]
  if hits:
    for c in hits:
      output_data.append({"策略名稱": strat_name, "代碼": c})
  else:
    output_data.append({"策略名稱": strat_name, "代碼": "無"})

pd.DataFrame(output_data).to_csv(OUTPUT_CSV_PATH, index=False, encoding="utf-8-sig")
print(f"✅ 完成！已補齊 TXT {updated_txt} 檔並產出 {OUTPUT_CSV_PATH}", flush=True)