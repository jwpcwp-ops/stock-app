from datetime import datetime, timedelta
import logging
import os
import time
import pandas as pd
import yfinance as yf

# 關閉 yfinance 查無時區／除名這類冗長提示
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# ===========================================================
# 9 大策略參數設定區
# ===========================================================
LOOKBACK_DAYS = 250
LOW_PRICE_RATIO = 1.10
VOL_MA_PERIOD = 20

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

# 資料維護與抓取設定
MAX_KEEP_BARS = 300
FULL_HISTORY_DAYS = 450
INCREMENTAL_OVERLAP_DAYS = 2
BATCH_SIZE = 40
BATCH_SLEEP = 1.0
RETRY_SLEEP = 0.8

# 路徑設定：優先使用腳本所在目錄的 StockIDs.xlsx（雲端/本機皆適用），找不到則退回本機固定路徑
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

print("=== 開始執行：增量補檔 / 新股回補（最多300根）與 9 大策略選股 ===")
print(f"使用股票清單路徑: {STOCK_IDS_PATH}")

if not os.path.exists(STOCK_IDS_PATH):
  print(f"❌ 找不到股票代碼檔: {STOCK_IDS_PATH}")
  exit(1)

df_ids = pd.read_excel(STOCK_IDS_PATH, sheet_name="StockIDs", dtype={"代碼": str})
df_ids["代碼"] = (
    df_ids["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
)

today_dt = datetime.today().date()
end_date = (today_dt + timedelta(days=1)).strftime("%Y-%m-%d")
full_start_date = (today_dt - timedelta(days=FULL_HISTORY_DAYS)).strftime("%Y-%m-%d")

# 定義固定的 9 大策略名稱清單
all_strategies = [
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

strategy_results = {name: [] for name in all_strategies}


# ==========================================
# 9 大策略判斷函數
# ==========================================
def check_accumulation_signal(k_records):
  if len(k_records) < LOOKBACK_DAYS:
    return False
  closes = [item["close"] for item in k_records]
  volumes = [item["vol"] for item in k_records]
  idx = len(k_records) - 1
  lowest_val = min(closes[max(0, idx - (LOOKBACK_DAYS - 1)) : idx + 1])
  vol_ma = sum(volumes[max(0, idx - 19) : idx + 1]) / 20
  return (
      closes[idx] <= lowest_val * LOW_PRICE_RATIO
      and volumes[idx] >= vol_ma * VOL_MULTIPLIER
      and volumes[idx] >= MIN_VOLUME
  )


def check_breakout_signal(k_records):
  if len(k_records) < 60:
    return False
  highs = [item["high"] for item in k_records]
  vols = [item["vol"] for item in k_records]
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
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close = pd.Series(closes)
  s_vol = pd.Series(volumes)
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
      and volumes[idx] > (vol_ma * MACD_VOL_MULTIPLIER)
      and volumes[idx] >= MIN_MACD_VOLUME
  )


def check_kingkong_signal(k_records):
  if len(k_records) < 200:
    return False
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close, s_vol = pd.Series(closes), pd.Series(volumes)
  idx = len(k_records) - 1
  ma200 = s_close.rolling(window=200).mean().iloc[idx]
  ma20_vol = s_vol.rolling(window=20).mean().iloc[idx]
  is_成立 = (
      s_close.ewm(span=3, adjust=False).mean().iloc[idx]
      > s_close.ewm(span=15, adjust=False).mean().iloc[idx]
  )
  return (
      is_成立
      and closes[idx] > ma200
      and closes[idx] >= max(closes[idx - 2 : idx])
      and volumes[idx] > ma20_vol * KINGKONG_VOL_MULTIPLIER
      and volumes[idx] >= MIN_KINGKONG_VOLUME
  )


def check_ma_macd_signal(k_records):
  if len(k_records) < 40:
    return False
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close = pd.Series(closes)
  s_vol = pd.Series(volumes)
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
      and (volumes[idx] > vol_ma20.iloc[idx] * MA_MACD_VOL_MULTIPLIER)
      and (volumes[idx] >= MIN_MA_MACD_VOLUME)
  )


def check_swing_signal(k_records):
  if len(k_records) < 35:
    return False
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close = pd.Series(closes)
  s_vol = pd.Series(volumes)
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
      and volumes[idx] > vol_ma5 * SWING_VOL_MULTIPLIER
      and volumes[idx] >= MIN_SWING_VOLUME
  )


def check_trend_reversal_signal(k_records):
  if len(k_records) < 30:
    return False
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close = pd.Series(closes)
  s_vol = pd.Series(volumes)
  ema3 = s_close.ewm(span=3, adjust=False).mean()
  ma5 = s_close.rolling(window=5).mean()
  vol_ma20 = s_vol.rolling(window=20).mean()
  idx = len(k_records) - 1
  if idx < 1:
    return False
  return (
      (ema3.iloc[idx - 1] <= ma5.iloc[idx - 1])
      and (ema3.iloc[idx] > ma5.iloc[idx])
      and (volumes[idx] > vol_ma20.iloc[idx] * TREND_REV_VOL_MULTIPLIER)
      and (volumes[idx] >= MIN_TREND_REV_VOLUME)
  )


def check_ma_convergence_signal(k_records):
  if len(k_records) < 130:
    return False
  closes = [i["close"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  s_close = pd.Series(closes)
  s_vol = pd.Series(volumes)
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
      and (volumes[idx] > vol_ma20 * MA_CONV_VOL_MULTIPLIER)
      and (volumes[idx] >= MIN_MA_CONV_VOLUME)
  )


def check_bottom_surge_signal(k_records):
  if len(k_records) < 60:
    return False
  highs = [i["high"] for i in k_records]
  lows = [i["low"] for i in k_records]
  closes = [i["close"] for i in k_records]
  opens = [i["open"] for i in k_records]
  volumes = [i["vol"] for i in k_records]
  idx = len(k_records) - 1
  period_high = max(highs[max(0, idx - 59) : idx])
  period_low = min(lows[max(0, idx - 59) : idx])
  if period_low == 0:
    return False
  price_range_ratio = (period_high - period_low) / period_low
  vol_ma = (
      sum(volumes[max(0, idx - BOTTOM_VOL_MA_PERIOD) : idx])
      / BOTTOM_VOL_MA_PERIOD
  )
  return (
      price_range_ratio < BOTTOM_RANGE_PCT
      and volumes[idx] >= MIN_BOTTOM_SURGE_VOLUME
      and volumes[idx] >= vol_ma * BOTTOM_SURGE_MULTIPLIER_MIN
      and volumes[idx] <= vol_ma * BOTTOM_SURGE_MULTIPLIER_MAX
      and closes[idx] > opens[idx]
      and (highs[idx] - closes[idx]) / (highs[idx] - lows[idx] + 1e-6) < 0.15
  )


# ==========================================
# 本地 TXT 讀寫、增量合併與抓取輔助函數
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
        dt_str = parts[0].strip()
        try:
          o_v = float(parts[1])
          h_v = float(parts[2])
          l_v = float(parts[3])
          c_v = float(parts[4])
          v_v = int(float(parts[5]))
          rows.append({
              "date": dt_str,
              "open": o_v,
              "high": h_v,
              "low": l_v,
              "close": c_v,
              "vol": v_v,
          })
        except Exception:
          continue
  except Exception:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])

  if not rows:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])

  df_loc = pd.DataFrame(rows)
  df_loc["_dt"] = pd.to_datetime(df_loc["date"], format="%Y/%m/%d", errors="coerce")
  df_loc = (
      df_loc.dropna(subset=["_dt"])
      .sort_values("_dt")
      .drop_duplicates(subset=["date"], keep="last")
      .tail(MAX_KEEP_BARS)
      .drop(columns=["_dt"])
      .reset_index(drop=True)
  )
  return df_loc


def df_to_records_and_write_txt(df_merged, txt_path):
  if df_merged is None or df_merged.empty:
    return []
  df_clean = df_merged.copy()
  df_clean["_dt"] = pd.to_datetime(df_clean["date"], format="%Y/%m/%d", errors="coerce")
  df_clean = (
      df_clean.dropna(subset=["_dt"])
      .sort_values("_dt")
      .drop_duplicates(subset=["date"], keep="last")
      .tail(MAX_KEEP_BARS)
      .drop(columns=["_dt"])
      .reset_index(drop=True)
  )
  if df_clean.empty:
    return []

  k_records = []
  with open(txt_path, "w", encoding="utf-8") as f:
    for _, r in df_clean.iterrows():
      d_s = str(r["date"]).strip()
      o_f = float(r["open"])
      h_f = float(r["high"])
      l_f = float(r["low"])
      c_f = float(r["close"])
      v_i = int(float(r["vol"]))
      f.write(f"{d_s} {o_f:.2f} {h_f:.2f} {l_f:.2f} {c_f:.2f} {v_i}\n")
      k_records.append({
          "date": d_s,
          "open": o_f,
          "high": h_f,
          "low": l_f,
          "close": c_f,
          "vol": v_i,
      })
  return k_records


def yf_df_to_records_df(df_sub):
  if df_sub is None or df_sub.empty:
    return pd.DataFrame(columns=["date", "open", "high", "low", "close", "vol"])
  out_rows = []
  for idx, r in df_sub.iterrows():
    try:
      dt_obj = pd.to_datetime(idx)
      if hasattr(dt_obj, "tz") and dt_obj.tz is not None:
        dt_obj = dt_obj.tz_convert("Asia/Taipei").tz_localize(None)
      d_s = dt_obj.strftime("%Y/%m/%d")
      out_rows.append({
          "date": d_s,
          "open": float(r["Open"]),
          "high": float(r["High"]),
          "low": float(r["Low"]),
          "close": float(r["Close"]),
          "vol": int(float(r["Volume"])),
      })
    except Exception:
      continue
  return pd.DataFrame(out_rows)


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
  if not all(col in sub.columns for col in needed):
    return pd.DataFrame()
  return sub[needed].dropna()


def download_single_fallback(code, start_str, end_str):
  candidates = ["^TWII"] if code == "99991" else [f"{code}.TW", f"{code}.TWO"]
  for tk in candidates:
    for attempt in range(2):
      try:
        df_s = yf.download(
            tk, start=start_str, end=end_str, progress=False, auto_adjust=False
        )
        cleaned = extract_ohlcv(df_s, tk)
        if not cleaned.empty:
          return cleaned
      except Exception:
        pass
      time.sleep(RETRY_SLEEP * (attempt + 1))
  return pd.DataFrame()


def run_strategies_for_records(code, k_records):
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
# 1. 讀取 StockIDs 並先檢查本地 txt_data 狀態
# ==========================================
codes = []
col_name = "代碼" if "代碼" in df_ids.columns else df_ids.columns[0]
for val in df_ids[col_name]:
  c = normalize_code(val)
  if c and c not in codes:
    codes.append(c)

total_codes = len(codes)

# 參考大盤 (^TWII) 判斷目前最新交易日，若本地已追平則可直接跳過下載
mkt_last_dt = None
mkt_fb = download_single_fallback(
    "99991",
    (today_dt - timedelta(days=10)).strftime("%Y-%m-%d"),
    end_date,
)
if not mkt_fb.empty:
  mkt_df = yf_df_to_records_df(mkt_fb)
  if not mkt_df.empty:
    mkt_last_dt = pd.to_datetime(mkt_df["date"], format="%Y/%m/%d", errors="coerce").max()

# 規劃每檔是「略過抓檔」、「增量補檔」或「新股全量回補」
plan_items = []
for c in codes:
  txt_path = os.path.join(TXT_DIR, f"TW{c}.txt")
  df_loc = load_local_txt_df(txt_path)

  if df_loc.empty:
    # 本地無檔案或空檔（含新加入 StockIDs.xlsx 的股票）：全量抓歷史資料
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
      # 已與最新交易日同步，無需再向外部抓檔
      plan_items.append({
          "code": c,
          "txt_path": txt_path,
          "df_loc": df_loc,
          "mode": "skip",
          "start_str": None,
      })
    else:
      # 本地有歷史資料：從最後一筆往前重疊幾天開始增量抓最新日期
      overlap_start = (
          (last_dt_loc.date() - timedelta(days=INCREMENTAL_OVERLAP_DAYS))
          if pd.notna(last_dt_loc)
          else (today_dt - timedelta(days=10))
      )
      plan_items.append({
          "code": c,
          "txt_path": txt_path,
          "df_loc": df_loc,
          "mode": "incr",
          "start_str": overlap_start.strftime("%Y-%m-%d"),
      })

full_cnt = sum(1 for x in plan_items if x["mode"] == "full")
incr_cnt = sum(1 for x in plan_items if x["mode"] == "incr")
skip_cnt = sum(1 for x in plan_items if x["mode"] == "skip")
print(
    f"本地檢查完成（共 {total_codes} 檔）："
    f"新股/全量回補 {full_cnt} 檔｜增量補最新日 {incr_cnt} 檔｜已最新略過抓檔 {skip_cnt} 檔"
)

# ==========================================
# 2. 執行增量補檔 / 新股歷史回補 → 合併保留最多 300 根 → 跑 9 大策略
# ==========================================
need_fetch_items = [x for x in plan_items if x["mode"] in ("full", "incr")]
skip_items = [x for x in plan_items if x["mode"] == "skip"]

# 已最新者直接轉為 records 並跑策略
for item in skip_items:
  try:
    recs = df_to_records_and_write_txt(item["df_loc"], item["txt_path"])
    run_strategies_for_records(item["code"], recs)
  except Exception as e:
    print(f"處理既有代號 {item['code']} 發生錯誤: {e}")

saved_txt_count = 0
for batch_idx in range(0, len(need_fetch_items), BATCH_SIZE):
  batch_slice = need_fetch_items[batch_idx : batch_idx + BATCH_SIZE]
  batch_start_str = min(x["start_str"] for x in batch_slice if x["start_str"])

  ticker_map = {
      x["code"]: ("^TWII" if x["code"] == "99991" else f"{x['code']}.TW")
      for x in batch_slice
  }
  tickers_str = " ".join(ticker_map.values())

  batch_frames = {}
  try:
    df_batch = yf.download(
        tickers_str,
        start=batch_start_str,
        end=end_date,
        group_by="ticker",
        progress=False,
        auto_adjust=False,
        threads=False,
    )
    for c, tk in ticker_map.items():
      cleaned = extract_ohlcv(df_batch, tk)
      if not cleaned.empty:
        batch_frames[c] = cleaned
  except Exception as e:
    print(f"⚠️ 批次抓取例外（第 {batch_idx // BATCH_SIZE + 1} 批）: {e}")

  for item in batch_slice:
    c = item["code"]
    df_dl = batch_frames.get(c)
    if df_dl is None or df_dl.empty:
      fb = download_single_fallback(c, item["start_str"], end_date)
      if not fb.empty:
        df_dl = fb

    df_new = yf_df_to_records_df(df_dl)
    if item["mode"] == "incr" and not item["df_loc"].empty:
      if not df_new.empty:
        df_combined = pd.concat([item["df_loc"], df_new], ignore_index=True)
      else:
        df_combined = item["df_loc"]
    else:
      df_combined = df_new

    if df_combined is None or df_combined.empty:
      continue

    try:
      k_records = df_to_records_and_write_txt(df_combined, item["txt_path"])
      if k_records:
        saved_txt_count += 1
        run_strategies_for_records(c, k_records)
    except Exception as e:
      print(f"處理代號 {c} 發生錯誤: {e}")

  done_cnt = min(batch_idx + BATCH_SIZE, len(need_fetch_items))
  print(
      f"補檔進度: {done_cnt}/{len(need_fetch_items)} 檔 | 本批成功取得: {len(batch_frames)} 檔 |"
      f" 本輪更新寫入 TXT: {saved_txt_count}"
  )
  time.sleep(BATCH_SLEEP)

# ==========================================
# 3. 強制寫入全部 9 大策略至 CSV
# ==========================================
output_data = []
for strat_name in all_strategies:
  codes_hit = strategy_results[strat_name]
  if codes_hit:
    for c in codes_hit:
      output_data.append({"策略名稱": strat_name, "代碼": c})
  else:
    output_data.append({"策略名稱": strat_name, "代碼": "無"})

res_df = pd.DataFrame(output_data)
res_df.to_csv(OUTPUT_CSV_PATH, index=False, encoding="utf-8-sig")
print(
    f"🎉 9 大策略資料已完整寫入 {OUTPUT_CSV_PATH}（本輪更新寫入"
    f" {saved_txt_count} 檔 TXT，保留上限 {MAX_KEEP_BARS} 根）"
)