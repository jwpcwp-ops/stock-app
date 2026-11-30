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

# 抓取與批次設定（針對約 1,960 檔優化）
BATCH_SIZE = 40
BATCH_SLEEP = 1.5
RETRY_SLEEP = 1.0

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

print("=== 開始執行：300日資料維護與 9 大策略選股（整合版：1960 檔） ===")
print(f"使用股票清單路徑: {STOCK_IDS_PATH}")

if not os.path.exists(STOCK_IDS_PATH):
  print(f"❌ 找不到股票代碼檔: {STOCK_IDS_PATH}")
  exit(1)

df_ids = pd.read_excel(STOCK_IDS_PATH, sheet_name="StockIDs", dtype={"代碼": str})
df_ids["代碼"] = (
    df_ids["代碼"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
)

end_date = datetime.today().strftime("%Y-%m-%d")
start_date = (datetime.today() - timedelta(days=450)).strftime("%Y-%m-%d")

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
# 抓取與解析輔助函數
# ==========================================
def normalize_code(raw_val):
  s = str(raw_val).strip()
  if not s or s.lower() == "nan":
    return ""
  return s.zfill(4) if s.isdigit() and len(s) < 4 else s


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
  return sub[needed].dropna().tail(300)


def download_single_fallback(code, start, end):
  candidates = ["^TWII"] if code == "99991" else [f"{code}.TW", f"{code}.TWO"]
  for tk in candidates:
    for attempt in range(2):
      try:
        df_s = yf.download(
            tk, start=start, end=end, progress=False, auto_adjust=False
        )
        cleaned = extract_ohlcv(df_s, tk)
        if not cleaned.empty:
          return cleaned
      except Exception:
        pass
      time.sleep(RETRY_SLEEP * (attempt + 1))
  return pd.DataFrame()


# ==========================================
# 主迴圈：分批抓取 + 上櫃(.TWO)補抓 + 選股
# ==========================================
codes = []
col_name = "代碼" if "代碼" in df_ids.columns else df_ids.columns[0]
for val in df_ids[col_name]:
  c = normalize_code(val)
  if c and c not in codes:
    codes.append(c)

total_codes = len(codes)
saved_txt_count = 0

for batch_idx in range(0, total_codes, BATCH_SIZE):
  batch_codes = codes[batch_idx : batch_idx + BATCH_SIZE]
  ticker_map = {
      c: ("^TWII" if c == "99991" else f"{c}.TW") for c in batch_codes
  }
  tickers_str = " ".join(ticker_map.values())

  batch_frames = {}
  try:
    df_batch = yf.download(
        tickers_str,
        start=start_date,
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

  # 對批次內未抓到的代號進行個別補抓（含 .TWO 上櫃備援）
  for c in batch_codes:
    if c not in batch_frames:
      fb = download_single_fallback(c, start_date, end_date)
      if not fb.empty:
        batch_frames[c] = fb

  # 寫入 TXT 並執行 9 大策略
  for c in batch_codes:
    df_dl = batch_frames.get(c)
    if df_dl is None or df_dl.empty:
      continue

    try:
      txt_path = os.path.join(TXT_DIR, f"TW{c}.txt")
      k_records = []
      with open(txt_path, "w", encoding="utf-8") as f:
        for idx, r in df_dl.iterrows():
          date_str = idx.strftime("%Y/%m/%d")
          o, h, l, c_px, v = (
              float(r["Open"]),
              float(r["High"]),
              float(r["Low"]),
              float(r["Close"]),
              int(r["Volume"]),
          )
          f.write(f"{date_str} {o:.2f} {h:.2f} {l:.2f} {c_px:.2f} {v}\n")
          k_records.append({
              "date": date_str,
              "open": o,
              "high": h,
              "low": l,
              "close": c_px,
              "vol": v,
          })
      saved_txt_count += 1

      if check_accumulation_signal(k_records):
        strategy_results["主力底部吃貨"].append(c)
      if check_breakout_signal(k_records):
        strategy_results["突破前高"].append(c)
      if check_macd_signal(k_records):
        strategy_results["MACD 選股"].append(c)
      if check_kingkong_signal(k_records):
        strategy_results["金剛指標"].append(c)
      if check_ma_macd_signal(k_records):
        strategy_results["均線與MACD篩選"].append(c)
      if check_swing_signal(k_records):
        strategy_results["波段買點"].append(c)
      if check_trend_reversal_signal(k_records):
        strategy_results["多空轉折信號"].append(c)
      if check_ma_convergence_signal(k_records):
        strategy_results["5均線匯集"].append(c)
      if check_bottom_surge_signal(k_records):
        strategy_results["底部量大強漲"].append(c)
    except Exception as e:
      print(f"處理代號 {c} 發生錯誤: {e}")

  done_cnt = min(batch_idx + BATCH_SIZE, total_codes)
  print(
      f"進度: {done_cnt}/{total_codes} 檔 | 本批成功取得: {len(batch_frames)} 檔 |"
      f" 累計寫入 TXT: {saved_txt_count}"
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
    # 確保每個策略名稱都存在於 CSV 中，無股票時代碼填「無」
    output_data.append({"策略名稱": strat_name, "代碼": "無"})

res_df = pd.DataFrame(output_data)
res_df.to_csv(OUTPUT_CSV_PATH, index=False, encoding="utf-8-sig")
print(
    f"🎉 9 大策略資料已完整寫入 {OUTPUT_CSV_PATH}（共寫入"
    f" {saved_txt_count} 檔 TXT）"
)