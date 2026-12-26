 - low_min9) / (high_max9 - low_min9 + 1e-8) * 100
    df_full["kdj_k"] = rsv.ewm(com=2, adjust=False).mean()
    df_full["kdj_d"] = df_full["kdj_k"].ewm(com=2, adjust=False).mean()
    df_full["kdj_j"] = 3 * df_full["kdj_k"] - 2 * df_full["kdj_d"]
    df_full["kdj_diff"] = df_full["kdj_k"] - df_full["kdj_d"]

    delta = s_close.diff().fillna(0)
    gain6 = (delta.where(delta > 0, 0)).rolling(6, min_periods=1).mean()
    loss6 = (-delta.where(delta < 0, 0)).rolling(6, min_periods=1).mean()
    df_full["rsi_6"] = 100 - (100 / (1 + gain6 / (loss6 + 1e-8)))

    gain12 = (delta.where(delta > 0, 0)).rolling(12, min_periods=1).mean()
    loss12 = (-delta.where(delta < 0, 0)).rolling(12, min_periods=1).mean()
    df_full["rsi_12"] = 100 - (100 / (1 + gain12 / (loss12 + 1e-8)))
    df_full["rsi_diff"] = df_full["rsi_6"] - df_full["rsi_12"]

    df_full["w_r"] = (
        (high_max9 - s_close) / (high_max9 - low_min9 + 1e-8) * -100
    )

    qt_curve, qt_ma, qt_ratio, qt_spike, qt_labels, qt_colors = _compute_qt_series(
        df_full
    )
    df_full["qt"] = qt_curve
    df_full["qt_ma"] = qt_ma
    df_full["qt_ratio"] = qt_ratio
    df_full["qt_spike"] = qt_spike
    df_full["qt_label"] = qt_labels
    df_full["qt_color"] = qt_colors

    df_full["vol_ma5"] = (
        df_full["vol"].rolling(window=5, min_periods=1).mean().bfill()
    )
    df_full["vol_ma20"] = (
        df_full["vol"].rolling(window=20, min_periods=1).mean().bfill()
    )
    df_full["long_trend"] = (ema15 / ema30 - 1) * 100 > 0

    pan_shift = max(0, int(pan_offset or 0))
    total_avail = len(df_full)
    if pan_shift > 0 and total_avail > target_days:
        end_idx = max(target_days, total_avail - pan_shift)
        start_idx = max(0, end_idx - target_days)
        df_show = df_full.iloc[start_idx:end_idx].reset_index(drop=True)
    else:
        df_show = df_full.tail(target_days).reset_index(drop=True)

    cur_vol = float(df_show["vol"].iloc[-1]) if not df_show.empty else 0.0
    val_20ma = (
        float(df_show["vol_ma20"].iloc[-1])
        if not df_show.empty and not pd.isna(df_show["vol_ma20"].iloc[-1])
        else 1.0
    )
    cur_20ma = val_20ma if val_20ma > 0 else 1.0
    v_ratio = cur_vol / cur_20ma

    cache_dict = load_local_cache_cached()
    big_holder, sheep_holder, _, _ = get_holder_series_for_stock(
        stock_id, len(df_show), cache_dict=cache_dict
    )

    return df_show, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio

def _trend_token(label, val_txt, is_up, label_color="#FFFF00", up_color="#FF3333", dn_color="#00E64D"):
    arrow = "▲" if is_up else "▼"
    col = up_color if is_up else dn_color
    out = []
    if label:
        out.append({"text": label, "color": label_color})
    out.append({"text": f"{val_txt}{arrow}", "color": col})
    return out

def build_bar_analysis_snapshot(
    df,
    big_holder,
    sheep_holder,
    idx_r,
    selected_indicator,
    period_label,
    stock_id="",
):
    r = df.iloc[idx_r]
    c_open = float(r["open"])
    c_close = float(r["close"])
    c_high = float(r["high"])
    c_low = float(r["low"])
    c_vol = float(r["vol"])
    c_date = str(r["date"])

    prev_r = df.iloc[idx_r - 1] if idx_r > 0 else r
    p_open = float(prev_r["open"])
    p_high = float(prev_r["high"])
    p_low = float(prev_r["low"])
    p_close = float(prev_r["close"])
    p_vol = float(prev_r["vol"])

    ma5_v = float(r["ma_5"]) if "ma_5" in df.columns and pd.notna(r["ma_5"]) else 0.0
    ma10_v = float(r["ma_10"]) if "ma_10" in df.columns and pd.notna(r["ma_10"]) else 0.0
    ma20_v = float(r["ma_20"]) if "ma_20" in df.columns and pd.notna(r["ma_20"]) else 0.0
    ma60_v = float(r["ma_60"]) if "ma_60" in df.columns and pd.notna(r["ma_60"]) else 0.0

    if ma5_v > ma20_v > ma60_v:
        ma_status = "多頭排列"
    elif ma5_v < ma20_v < ma60_v:
        ma_status = "空頭排列"
    else:
        ma_status = "均線交錯"
    ma_cls = "t-val-red" if ma5_v > ma20_v else "t-val-green"
    ma_dir_txt = "多方" if ma5_v > ma20_v else "空方"

    bar_diff = c_close - p_close
    bar_chg_pct = (bar_diff / p_close * 100.0) if p_close > 0 else 0.0
    bar_amp_pct = ((c_high - c_low) / p_close * 100.0) if p_close > 0 else 0.0
    bar_chg_str = f"{bar_diff:+.2f} ({bar_chg_pct:+.2f}%)"
    bar_chg_cls = "t-val-red" if bar_diff >= 0 else "t-val-green"
    bar_amp_str = f"{bar_amp_pct:+.2f}%"

    b_slice = big_holder[-len(df) :] if len(big_holder) >= len(df) else big_holder
    s_slice = sheep_holder[-len(df) :] if len(sheep_holder) >= len(df) else sheep_holder
    b_val = float(b_slice[idx_r]) if len(b_slice) > idx_r else 0.0
    s_val = float(s_slice[idx_r]) if len(s_slice) > idx_r else 0.0

    k_v = float(r["kdj_k"]) if "kdj_k" in df.columns else 0.0
    d_v = float(r["kdj_d"]) if "kdj_d" in df.columns else 0.0
    j_v = float(r["kdj_j"]) if "kdj_j" in df.columns else 0.0
    kd_diff = k_v - d_v

    prev_k = float(df["kdj_k"].iloc[idx_r - 1]) if idx_r > 0 else k_v
    prev_d = float(df["kdj_d"].iloc[idx_r - 1]) if idx_r > 0 else d_v
    is_gc = prev_k <= prev_d and k_v > d_v
    is_dc = prev_k >= prev_d and k_v < d_v

    kdj_sig, kdj_cls = "中立觀望", "t-val-white"
    if k_v > 90:
        kdj_sig, kdj_cls = "【強力賣出】K>90超買", "t-val-green"
    elif j_v > 100:
        kdj_sig, kdj_cls = "【強力賣出】J>100超買", "t-val-green"
    elif kd_diff > 18:
        kdj_sig, kdj_cls = "【強力賣出】正乖離>+18", "t-val-green"
    elif is_dc:
        kdj_sig, kdj_cls = "【賣出訊號】KD死叉", "t-val-green"
    elif k_v < 9:
        kdj_sig, kdj_cls = "【強力買進】K<9超賣", "t-val-red"
    elif k_v < 9 and d_v < 9:
        kdj_sig, kdj_cls = "【強力買進】KD雙跌破9", "t-val-red"
    elif j_v < 0:
        kdj_sig, kdj_cls = "【強力買進】J<0超賣", "t-val-red"
    elif kd_diff < -18:
        kdj_sig, kdj_cls = "【強力買進】負乖離<-18", "t-val-red"
    elif is_gc:
        kdj_sig, kdj_cls = "【買進訊號】KD金交叉", "t-val-red"

    vol_ma5_v = (
        float(r["vol_ma5"])
        if "vol_ma5" in df.columns and pd.notna(r["vol_ma5"])
        else 1.0
    )
    vol_ma20_v = (
        float(r["vol_ma20"])
        if "vol_ma20" in df.columns and pd.notna(r["vol_ma20"])
        else 1.0
    )
    v_ratio_5 = c_vol / vol_ma5_v if vol_ma5_v > 0 else 1.0
    v_ratio_20 = c_vol / vol_ma20_v if vol_ma20_v > 0 else 1.0
    vol_status = "量能平穩" if v_ratio_5 < 1.5 else "量能顯著放大"
    vol_cls = "t-val-white" if v_ratio_5 < 1.5 else "t-val-red"

    is_bull = c_close >= ma60_v
    trend_txt = "多方主力掌控" if is_bull else "空方賣壓佔優"
    trend_cls = "t-val-red" if is_bull else "t-val-green"

    is_buy_s = bool(r["is_buy_signal"]) if "is_buy_signal" in df.columns else False
    is_sell_s = bool(r["is_sell_signal"]) if "is_sell_signal" in df.columns else False
    red_d = int(r["red_days"]) if "red_days" in df.columns else 0
    green_d = int(r["green_days"]) if "green_days" in df.columns else 0

    if is_buy_s:
        wave_txt, wave_cls = "★ 波段買進訊號", "t-val-red"
        wave_dir_txt = "多方"
    elif is_sell_s:
        wave_txt, wave_cls = "✖ 波段賣出訊號", "t-val-cyan"
        wave_dir_txt = "空方"
    elif red_d < green_d:
        wave_txt, wave_cls = "多方波段運行中", "t-val-red"
        wave_dir_txt = "多方"
    else:
        wave_txt, wave_cls = "空方波段整理中", "t-val-green"
        wave_dir_txt = "空方"

    prev_vol = float(df["vol"].iloc[idx_r - 1]) if idx_r > 0 else c_vol
    prev_v5 = float(df["vol_ma5"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma5_v
    prev_v20 = float(df["vol_ma20"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma20_v
    prev_vr5 = prev_vol / prev_v5 if (idx_r > 0 and prev_v5 > 0) else v_ratio_5
    prev_vr20 = prev_vol / prev_v20 if (idx_r > 0 and prev_v20 > 0) else v_ratio_20

    if v_ratio_5 >= 2.0 and c_close >= p_close:
        vol_comment = "【爆量攻擊】量增價漲多方強勢"
        vol_comment_col = "#FF3333"
    elif v_ratio_5 >= 2.0 and c_close < p_close:
        vol_comment = "【爆量下殺】高檔出量留意調節"
        vol_comment_col = "#00E64D"
    elif v_ratio_5 >= 1.4 and c_close >= p_close:
        vol_comment = "【溫和放量】買盤承接轉強"
        vol_comment_col = "#FF3333"
    elif v_ratio_5 >= 1.4 and c_close < p_close:
        vol_comment = "【放量走弱】賣壓湧現偏空"
        vol_comment_col = "#00E64D"
    elif v_ratio_5 <= 0.65:
        vol_comment = "【量縮整理】觀望氣氛濃等待表態"
        vol_comment_col = "#FFFF00"
    else:
        vol_comment = "【量能溫和】籌碼換手穩定"
        vol_comment_col = "#00FFFF"

    vol_tokens = (
        [{"text": "成交量:", "color": "#FFFFFF"}]
        + _trend_token("", f"{int(c_vol)}", c_vol >= prev_vol, "#FFFFFF")
        + _trend_token("5日:", f"{int(vol_ma5_v)}", vol_ma5_v >= prev_v5, "#FFFF00")
        + _trend_token("值5:", f"{v_ratio_5:.2f}", v_ratio_5 >= prev_vr5, "#FFFF00")
        + _trend_token("20日:", f"{int(vol_ma20_v)}", vol_ma20_v >= prev_v20, "#FF9900")
        + _trend_token("20日值:", f"{v_ratio_20:.2f}", v_ratio_20 >= prev_vr20, "#FF9900")
        + [{"text": f"｜解盤:{vol_comment}", "color": vol_comment_col}]
    )

    kdj_comment_col = "#00E64D" if kdj_cls == "t-val-green" else "#FFFF00"
    kdj_comment_bold = False
    if kdj_sig == "中立觀望":
        if k_v > d_v and k_v >= 50:
            kdj_comment = "多頭區金叉續航，偏多操作"
            kdj_comment_col = "#FFFFFF"
        elif k_v > d_v and k_v < 50:
            kdj_comment = "低檔黃金交叉醞釀反彈"
            kdj_comment_col = "#FFFFFF"
        elif k_v < d_v and k_v <= 50:
            kdj_comment = "弱勢死叉整理，靜待止跌"
            kdj_comment_col = "#00E64D"
        else:
            kdj_comment = "高檔鈍化拉回，留意獲利賣壓"
            kdj_comment_col = "#00E64D"
    else:
        kdj_comment = kdj_sig
        if kdj_cls == "t-val-red":
            kdj_comment_col = "#FFFFFF"

    kdj_tokens = [
        {"text": "KD(9,3,3)", "color": "#FFFFFF"},
        {"text": "K:", "color": "#FF00FF"},
        {"text": f"{k_v:.2f}", "color": "#FF00FF"},
        {"text": "D:", "color": "#00FFFF"},
        {"text": f"{d_v:.2f}", "color": "#00FFFF"},
        {"text": "J:", "color": "#FFFFFF"},
        {"text": f"{j_v:.2f}", "color": "#FFFFFF"},
        {"text": "乖離:", "color": "#FFFF00"},
        {"text": f"{kd_diff:.2f}{'▲' if kd_diff >= 0 else '▼'}", "color": "#FFFF00"},
        {
            "text": f"｜解盤:{kdj_comment}",
            "color": kdj_comment_col,
            "bold": kdj_comment_bold,
        },
    ]

    r6_v = float(r["rsi_6"])
    r12_v = float(r["rsi_12"])
    rdiff_v = float(r["rsi_diff"])
    prev_r6 = float(df["rsi_6"].iloc[idx_r - 1]) if idx_r > 0 else r6_v
    prev_r12 = float(df["rsi_12"].iloc[idx_r - 1]) if idx_r > 0 else r12_v
    rsi_comment_bold = False
    if r6_v >= 80:
        rsi_comment = "【嚴重超買】短線過熱防拉回"
        rsi_comment_col = "#00E64D"
    elif r6_v <= 20:
        rsi_comment = "【嚴重超賣】短線醞釀反彈契機"
        rsi_comment_col = "#FFFFFF"
    elif prev_r6 <= prev_r12 and r6_v > r12_v:
        rsi_comment = "【RSI黃金交叉】短線動能轉強"
        rsi_comment_col = "#FFFFFF"
    elif prev_r6 >= prev_r12 and r6_v < r12_v:
        rsi_comment = "【RSI死亡交叉】短線動能轉弱"
        rsi_comment_col = "#00E64D"
    elif r6_v > r12_v and r6_v >= 50:
        rsi_comment = "【多頭強勢】站穩50軸多方控盤"
        rsi_comment_col = "#FFFFFF"
    elif r6_v < r12_v and r6_v < 50:
        rsi_comment = "【空頭弱勢】50軸下偏空整理"
        rsi_comment_col = "#00E64D"
    else:
        rsi_comment = "【多空拉鋸】均軸附近震盪整理"
        rsi_comment_col = "#FFFF00"

    rsi_tokens = [
        {"text": "RSI(6,12)", "color": "#FFFFFF"},
        {"text": "RSI6:", "color": "#FF00FF"},
        {"text": f"{r6_v:.2f}", "color": "#FF00FF"},
        {"text": "RSI12:", "color": "#00FFFF"},
        {"text": f"{r12_v:.2f}", "color": "#00FF00"},
        {"text": "乖離:", "color": "#FFFF00"},
        {
            "text": f"{rdiff_v:.2f}{'▲' if rdiff_v >= 0 else '▼'}",
            "color": "#FFFF00",
        },
        {
            "text": f"｜解盤:{rsi_comment}",
            "color": rsi_comment_col,
            "bold": rsi_comment_bold,
        },
    ]
    wr_v = float(r["w_r"])
    prev_wr = float(df["w_r"].iloc[idx_r - 1]) if idx_r > 0 else wr_v
    wr_comment_bold = False
    if wr_v >= -20:
        wr_comment = "【超買警戒】進入-20強勢區留意反轉"
        wr_comment_col = "#00E64D"
    elif wr_v <= -80:
        wr_comment = "【超賣契機】跌入-80超賣區留意止跌反彈"
        wr_comment_col = "#FFFFFF"
    elif wr_v > -50 and wr_v >= prev_wr:
        wr_comment = "【偏多上攻】站上-50中軸多方轉強"
        wr_comment_col = "#FFFFFF"
    elif wr_v <= -50 and wr_v < prev_wr:
        wr_comment = "【偏空下探】跌落-50中軸空方主導"
        wr_comment_col = "#00E64D"
    else:
        wr_comment = "【中軸震盪】-50附近多空換手"
        wr_comment_col = "#FFFF00"

    wr_tokens = _trend_token("W%:", f"{wr_v:.2f}%", wr_v >= prev_wr, "#FFFFFF") + [
        {
            "text": f"｜解盤:{wr_comment}",
            "color": wr_comment_col,
            "bold": wr_comment_bold,
        }
    ]

    dif_v = float(r["macd_dif"])
    dem_v = float(r["macd_dem"])
    osc_v = float(r["macd_osc"])
    prev_dif = float(df["macd_dif"].iloc[idx_r - 1]) if idx_r > 0 else dif_v
    prev_dem = float(df["macd_dem"].iloc[idx_r - 1]) if idx_r > 0 else dem_v
    prev_osc = float(df["macd_osc"].iloc[idx_r - 1]) if idx_r > 0 else osc_v
    osc_col = "#FF3333" if osc_v >= 0 else "#00E64D"
    macd_comment_bold = False

    if prev_osc <= 0 and osc_v > 0:
        macd_comment = "【MACD黃金交叉】柱狀翻紅買盤啟動"
        macd_comment_col = "#FFFFFF"
    elif prev_osc >= 0 and osc_v < 0:
        macd_comment = "【MACD死亡交叉】柱狀翻綠留意轉弱"
        macd_comment_col = "#00E64D"
    elif dif_v > 0 and dem_v > 0 and osc_v > 0:
        if osc_v >= prev_osc:
            macd_comment = "【零軸上多頭】紅柱擴大主升續攻"
            macd_comment_col = "#FFFFFF"
        else:
            macd_comment = "【零軸上高檔】紅柱收斂防短線震盪"
            macd_comment_col = "#FFFF00"
    elif dif_v < 0 and dem_v < 0 and osc_v < 0:
        macd_comment = (
            "【零軸下空頭】綠柱擴大弱勢探底"
            if osc_v <= prev_osc
            else "【零軸下止跌】綠柱縮短醞釀反彈"
        )
        macd_comment_col = "#00E64D" if osc_v <= prev_osc else "#00FFFF"
    elif osc_v >= 0:
        macd_comment = "【多方修復】翻紅上攻測試零軸"
        macd_comment_col = "#FFFFFF"
    else:
        macd_comment = "【空方整理】綠柱壓抑靜待轉折"
        macd_comment_col = "#00E64D"

    macd_tokens = [
        {"text": "MACD(長)", "color": "#FFFFFF"},
        {"text": "DIF:", "color": "#FF00FF"},
        {"text": f"{dif_v:.2f}{'▲' if dif_v >= prev_dif else '▼'}", "color": "#FF00FF"},
        {"text": "DEA:", "color": "#00FFFF"},
        {"text": f"{dem_v:.2f}{'▲' if dem_v >= prev_dem else '▼'}", "color": "#00FFFF"},
        {"text": "MACD:", "color": osc_col},
        {"text": f"{osc_v:.2f}{'▲' if osc_v >= prev_osc else '▼'}", "color": osc_col},
        {
            "text": f"｜解盤:{macd_comment}",
            "color": macd_comment_col,
            "bold": macd_comment_bold,
        },
    ]

    bias_v = float(r["bias_val"])
    prev_bias = float(df["bias_val"].iloc[idx_r - 1]) if idx_r > 0 else bias_v
    bias_tokens = [
        {"text": "BIAS(60):", "color": "#FFFFFF"},
        {
            "text": f"{bias_v:.2f}%{'▲' if bias_v >= prev_bias else '▼'}",
            "color": "#FF3333" if bias_v >= 0 else "#00E64D",
        },
    ]

    qt_v = float(r["qt"])
    qt_ma_v = float(r["qt_ma"]) if "qt_ma" in df.columns else qt_v
    qt_rat_v = float(r["qt_ratio"]) if "qt_ratio" in df.columns else 1.0
    qt_lbl_s = str(r["qt_label"]) if "qt_label" in df.columns else ""
    qt_col_s = str(r["qt_color"]) if "qt_color" in df.columns else "#FFFF00"
    prev_qt = float(df["qt"].iloc[idx_r - 1]) if idx_r > 0 else qt_v
    prev_qt_ma = (
        float(df["qt_ma"].iloc[idx_r - 1])
        if (idx_r > 0 and "qt_ma" in df.columns)
        else qt_ma_v
    )
    qt_int = int(round(qt_v))
    qt_ma_int = int(round(qt_ma_v))
    qt_tokens = [
        {"text": "Q/T(每筆均量):", "color": "#FFFFFF"},
        {
            "text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}",
            "color": "#FFFF00",
        },
        {"text": "均5:", "color": "#00FFFF"},
        {
            "text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}",
            "color": "#00FFFF",
        },
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
        {"text": qt_lbl_s, "color": qt_col_s},
    ]
    qt_bar_tokens = [
        {"text": "Q/T長條:", "color": "#FFFFFF"},
        {
            "text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}",
            "color": "#FFFF00",
        },
        {"text": "5日均線:", "color": "#00FFFF"},
        {
            "text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}",
            "color": "#00FFFF",
        },
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
    ]

    chip_tokens = [
        {"text": "大戶:", "color": "#FFFFFF"},
        {"text": f"{b_val:.1f}%", "color": "#FF3333"},
        {"text": "羊群:", "color": "#FFFFFF"},
        {"text": f"{s_val:.1f}%", "color": "#00E64D"},
    ]

    ind_tokens, sub2_tokens, sub3_tokens = [], [], []
    if selected_indicator == "組合":
        ind_tokens, sub2_tokens, sub3_tokens = kdj_tokens, macd_tokens, vol_tokens
    elif selected_indicator == "組合1":
        ind_tokens, sub2_tokens, sub3_tokens = kdj_tokens, rsi_tokens, wr_tokens
    elif selected_indicator == "組合2":
        ind_tokens, sub2_tokens, sub3_tokens = qt_tokens, chip_tokens, qt_bar_tokens
    elif selected_indicator == "組合3":
        ind_tokens, sub2_tokens, sub3_tokens = macd_tokens, bias_tokens, vol_tokens
    elif selected_indicator == "波段":
        bdif_v = float(r["band_macd_dif"])
        bdem_v = float(r["band_macd_dem"])
        bosc_v = float(r["band_macd_osc"])
        bbias_rev_v = float(r["band_bias_val_rev"])
        mtm_v = float(r["mtm_val"])
        mtm_avg_v = float(r["mtm_ma1"])
        ind_tokens = [
            {"text": "波段 MACD(5,10,5)   ", "color": "#FFFFFF"},
            {"text": "DIF:", "color": "#FFFF00"},
            {"text": f"{bdif_v:.2f}", "color": "#FFFF00"},
            {"text": "DEA:", "color": "#FF3333"},
            {"text": f"{bdem_v:.2f}", "color": "#FF3333"},
            {"text": "OSC:", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
            {"text": f"{bosc_v:.2f}", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
        ]
        sub2_tokens = [
            {"text": "波段 BIAS(20,):  ", "color": "#FFFFFF"},
            {
                "text": f"{bbias_rev_v:.2f}%",
                "color": "#FF3333" if bbias_rev_v >= 0 else "#00E64D",
            },
        ]
        sub3_tokens = [
            {"text": "波段 MTM(10,1)  ", "color": "#FFFFFF"},
            {"text": "MTM: ", "color": "#FFFF00"},
            {"text": f"{mtm_v:.2f}", "color": "#FFFF00"},
            {"text": "Avg:", "color": "#00FF66"},
            {"text": f"{mtm_avg_v:.2f}", "color": "#00FF66"},
        ]

    header_tokens = [
        {"text": f"{c_date}", "color": "#FFFFFF"},
        {"text": "開:", "color": "#FFFFFF"},
        {
            "text": f"{c_open:.2f}{'▲' if c_open >= p_open else '▼'}",
            "color": "#FF3333" if c_open >= p_open else "#00E64D",
        },
        {"text": "高:", "color": "#FFFFFF"},
        {
            "text": f"{c_high:.2f}{'▲' if c_high >= p_high else '▼'}",
            "color": "#FF3333" if c_high >= p_high else "#00E64D",
        },
        {"text": "低:", "color": "#FFFFFF"},
        {
            "text": f"{c_low:.2f}{'▲' if c_low >= p_low else '▼'}",
            "color": "#FF3333" if c_low >= p_low else "#00E64D",
        },
        {"text": "收:", "color": "#FFFFFF"},
        {
            "text": f"{c_close:.2f}{'▲' if c_close >= p_close else '▼'}",
            "color": "#FF3333" if c_close >= p_close else "#00E64D",
        },
        {"text": "量:", "color": "#FFFFFF"},
        {
            "text": (
                f"{int(c_vol):,}{'張' if stock_id != '99991' else ''}"
                f"{'▲' if c_vol >= p_vol else '▼'}"
            ),
            "color": "#FF3333" if c_vol >= p_vol else "#00E64D",
        },
    ]

    chg_pts = c_close - p_close
    chg_pct = (chg_pts / p_close * 100.0) if p_close > 0 else 0.0
    amp_pct = ((c_high - c_low) / p_close * 100.0) if p_close > 0 else 0.0
    chg_is_up = chg_pts >= 0

    prev_b_val = float(b_slice[idx_r - 1]) if (idx_r > 0 and len(b_slice) > idx_r - 1) else b_val
    prev_s_val = float(s_slice[idx_r - 1]) if (idx_r > 0 and len(s_slice) > idx_r - 1) else s_val
    wave_hdr_col = "#FF3333" if wave_cls == "t-val-red" else ("#00FFFF" if wave_cls == "t-val-cyan" else "#00E64D")
    ma_hdr_col = "#FF3333" if ma_cls == "t-val-red" else "#00E64D"

    header_tokens.extend([
        {"text": "｜", "color": "#888888"},
        {"text": f"振:{amp_pct:.2f}%", "color": "#FFFF00"},
        {
            "text": (
                f"{'漲' if chg_is_up else '跌'}({abs(chg_pts):.2f}){chg_pct:+.2f}%"
                f"{'▲' if chg_is_up else '▼'}"
            ),
            "color": "#FF3333" if chg_is_up else "#00E64D",
        },
        {"text": "｜", "color": "#888888"},
        {"text": "大戶:", "color": "#FFFFFF"},
        {
            "text": f"{b_val:.1f}%{'▲' if b_val >= prev_b_val else '▼'}",
            "color": "#FF3333" if b_val >= prev_b_val else "#00E64D",
        },
        {"text": "羊群:", "color": "#FFFFFF"},
        {
            "text": f"{s_val:.1f}%{'▲' if s_val >= prev_s_val else '▼'}",
            "color": "#00E64D" if s_val >= prev_s_val else "#FF3333",
        },
        {"text": "｜", "color": "#888888"},
        {"text": "波段狀態: ", "color": "#FFFF00"},
        {"text": wave_dir_txt, "color": wave_hdr_col},
        {"text": "均線狀態: ", "color": "#FFFF00"},
        {"text": ma_dir_txt, "color": ma_hdr_col},
    ])

    return {
        "header_text": (
            f"{c_date}  開:{c_open:.2f} 高:{c_high:.2f} 低:{c_low:.2f}"
            f" 收:{c_close:.2f} 量:{int(c_vol):,}"
        ),
        "header_tokens": header_tokens,
        "trend_badge": "【季線多頭】" if is_bull else "【季線空頭】",
        "trend_badge_color": "#FF3333" if is_bull else "#00E64D",
        "period_badge": f" {period_label} ",
        "ind_tokens": ind_tokens,
        "sub2_tokens": sub2_tokens,
        "sub3_tokens": sub3_tokens,
        "vol_tokens": vol_tokens,
        "ma_status": ma_status,
        "ma_cls": ma_cls,
        "ma5": f"{ma5_v:.1f}",
        "ma20": f"{ma20_v:.1f}",
        "ma60": f"{ma60_v:.1f}",
        "bar_chg_str": bar_chg_str,
        "bar_chg_cls": bar_chg_cls,
        "bar_amp_str": bar_amp_str,
        "big_str": f"{b_val:.1f}%",
        "sheep_str": f"{s_val:.1f}%",
        "kdj_sig": kdj_sig,
        "kdj_cls": kdj_cls,
        "kd_str": f"{k_v:.1f} / {d_v:.1f}",
        "j_str": f"{j_v:.1f}",
        "kd_diff": f"{kd_diff:+.1f}",
        "vol_ratio": f"{v_ratio_5:.2f}倍",
        "vol_status": vol_status,
        "vol_cls": vol_cls,
        "vol_str": f"{int(c_vol):,}張",
        "trend_txt": trend_txt,
        "trend_cls": trend_cls,
        "wave_txt": wave_txt,
        "wave_cls": wave_cls,
        "red_days": f"{red_d}日",
        "green_days": f"{green_d}日",
        "v_date_str": c_date,
        "v_open_str": f"{c_open:.2f}",
        "v_high_str": f"{c_high:.2f}",
        "v_low_str": f"{c_low:.2f}",
        "v_close_str": f"{c_close:.2f}",
        "v_change_str": f"{bar_diff:+.2f}",
        "v_amp_str": f"{abs(bar_amp_pct):.2f}%",
        "v_big_str": f"{b_val:.1f}%",
        "v_sheep_str": f"{s_val:.1f}%",
        "v_swing_str": wave_dir_txt,
        "v_ma_str": ma_dir_txt,
        "v_qma_str": "多頭" if is_bull else "空頭",
        "v_rev_str": str(len(df) - idx_r),
    }

# ---------------------------------------------------------
# 6. 策略選股與籌碼過濾輔助函式
# ---------------------------------------------------------
def _try_read_csv_with_data():
    if not os.path.exists(SIGNAL_CSV_PATH):
        return None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_tmp = pd.read_csv(SIGNAL_CSV_PATH, dtype=str, encoding=enc)
            if df_tmp is None or df_tmp.empty:
                continue
            norm_m = {_norm_col(c): c for c in df_tmp.columns}
            c1w_k = next(
                (
                    norm_m[k]
                    for k in norm_m
                    if "近1週大戶變動" in k or "近1週大戶變化" in k
                ),
                None,
            )
            if not c1w_k:
                continue
            valid_nums = pd.to_numeric(
                df_tmp[c1w_k]
                .astype(str)
                .str.replace("%", "")
                .str.replace("+", "")
                .str.strip(),
                errors="coerce",
            ).dropna()
            if not valid_nums.empty:
                return df_tmp
        except Exception:
            continue
    return None

def _eval_qt_bottom_accum_metrics(df_stock, min_streak=3, min_qt_ratio=1.0):
    if df_stock is None or len(df_stock) < (min_streak + 1) or "qt" not in df_stock.columns:
        return None
    qt_s = pd.to_numeric(df_stock["qt"], errors="coerce").dropna()
    qt_ma_s = (
        pd.to_numeric(df_stock["qt_ma"], errors="coerce").dropna()
        if "qt_ma" in df_stock.columns
        else qt_s.rolling(window=QT_SMOOTH_WINDOW, min_periods=1).mean()
    )
    if len(qt_s) < (min_streak + 1) or len(qt_ma_s) < 1:
        return None

    qt_vals = qt_s.values
    streak = 0
    for i in range(len(qt_vals) - 1, 0, -1):
        if qt_vals[i] > qt_vals[i - 1]:
            streak += 1
        else:
            break

    qt_now = float(qt_vals[-1])
    qt_ma_now = float(qt_ma_s.iloc[-1])
    qt_ma_prev = float(qt_ma_s.iloc[-2]) if len(qt_ma_s) >= 2 else qt_ma_now
    qt_ratio_now = (
        float(pd.to_numeric(df_stock["qt_ratio"], errors="coerce").iloc[-1])
        if "qt_ratio" in df_stock.columns
        else (qt_now / qt_ma_now if qt_ma_now > 0 else 0.0)
    )
    above_ma = bool((qt_now > qt_ma_now) and (qt_ratio_now >= float(min_qt_ratio)))
    ma_rising = bool(qt_ma_now >= qt_ma_prev)
    passed = bool((streak >= int(min_streak)) and above_ma and ma_rising)

    return {
        "passed": passed,
        "qt_now": int(round(qt_now)),
        "qt_ma_now": int(round(qt_ma_now)),
        "qt_ratio": round(qt_ratio_now, 2),
        "qt_streak": int(streak),
        "above_ma": above_ma,
        "ma_rising": ma_rising,
    }

def _filter_chip_candidates(is_golden, th_val):
    results_list = []
    df_valid_csv = _try_read_csv_with_data()

    if df_valid_csv is not None:
        norm_map = {_norm_col(c): c for c in df_valid_csv.columns}
        code_c = next(
            (norm_map[k] for k in norm_map if "代號" in k or "代碼" in k), None
        )
        name_c = next((norm_map[k] for k in norm_map if "名稱" in k), None)
        sig_c = next((norm_map[k] for k in norm_map if "訊號" in k), None)
        c1w_big_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "近1週大戶變動" in k or "近1週大戶變化" in k
            ),
            None,
        )
        c1w_shp_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "近1週散戶變動" in k or "近1週散戶變化" in k
            ),
            None,
        )
        c4w_big_c = next(
            (
                norm_map[k]
                for k in norm_map
                if "近4週大戶變動" in k or "近4週大戶變化" in k
            ),
            None,
        )
        big_c = next((norm_map[k] for k in norm_map if "最新大戶" in k), None)
        shp_c = next((norm_map[k] for k in norm_map if "最新散戶" in k), None)
        dt_c = next(
            (norm_map[k] for k in norm_map if "最新日期" in k or "更新日期" in k),
            None,
        )

        for _, r in df_valid_csv.iterrows():
            s_id = _clean_code(r.get(code_c, ""))
            if not s_id or s_id == "99991" or s_id.lower() == "nan":
                continue
            s_sig = str(r.get(sig_c, "")).strip() if sig_c else ""
            if "無資料" in s_sig:
                continue
            try:
                v_1w_big = float(
                    str(r.get(c1w_big_c, ""))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
            except Exception:
                continue
            v_1w_shp = (
                float(
                    str(r.get(c1w_shp_c, "0"))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
                if c1w_shp_c
                else 0.0
            )
            v_4w_big = (
                float(
                    str(r.get(c4w_big_c, "0"))
                    .replace("%", "")
                    .replace("+", "")
                    .strip()
                )
                if c4w_big_c
                else 0.0
            )
            v_big = (
                float(str(r.get(big_c, "0")).replace("%", "").strip())
                if big_c
                else 0.0
            )
            v_shp = (
                float(str(r.get(shp_c, "0")).replace("%", "").strip())
                if shp_c
                else 0.0
            )
            cond = (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val))
            if cond:
                s_name = (
                    str(r.get(name_c, "")).strip()
                    if name_c
                    else ID_TO_NAME.get(s_id, "")
                )
                s_date = str(r.get(dt_c, "")).strip() if dt_c else ""
                results_list.append({
                    "代碼": s_id,
                    "名稱": s_name,
                    "最新日期": s_date,
                    "最新大戶": v_big,
                    "近1週大戶變動": v_1w_big,
                    "近4週大戶變動": v_4w_big,
                    "最新散戶": v_shp,
                    "近1週散戶變動": v_1w_shp,
                })
    else:
        cache_dict = load_local_cache_cached()
        seen_ids = set()
        for raw_k, c_item in cache_dict.items():
            s_id = _clean_code(c_item.get("stock_id", raw_k))
            if s_id in seen_ids or s_id == "99991":
                continue
            seen_ids.add(s_id)
            big_h, sheep_h, w_dates = extract_tdcc_arrays(c_item)
            if len(big_h) < 2:
                continue
            v_1w_big = float(big_h[-1]) - float(big_h[-2])
            v_1w_shp = (
                float(sheep_h[-1]) - float(sheep_h[-2])
                if len(sheep_h) >= 2
                else 0.0
            )
            v_4w_big = (
                float(big_h[-1]) - float(big_h[-5])
                if len(big_h) >= 5
                else (float(big_h[-1]) - float(big_h[0]))
            )
            v_big = float(big_h[-1])
            v_shp = float(sheep_h[-1]) if sheep_h else 0.0
            cond = (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val))
            if cond:
                results_list.append({
                    "代碼": s_id,
                    "名稱": ID_TO_NAME.get(s_id, ""),
                    "最新日期": w_dates[-1] if w_dates else "",
                    "最新大戶": round(v_big, 2),
                    "近1週大戶變動": round(v_1w_big, 2),
                    "近4週大戶變動": round(v_4w_big, 2),
                    "最新散戶": round(v_shp, 2),
                    "近1週散戶變動": round(v_1w_shp, 2),
                })

    if not results_list:
        return pd.DataFrame()
    return pd.DataFrame(results_list).sort_values(
        by="近1週大戶變動", ascending=(not is_golden)
    )

def _build_strategy_html_table(df_res, is_golden, enable_dw_cols=False):
    val_col_color = "#FF4444" if is_golden else "#00E64D"
    link_color = "#00FFFF" if is_golden else "#FACC15"
    thead_html = (
        "<tr>"
        "<th style='width:38px;'>序</th>"
        "<th style='width:105px;'>代碼</th>"
        "<th style='width:110px;'>名稱</th>"
        "<th style='width:95px;'>最新日期</th>"
        "<th style='width:95px;'>最新大戶</th>"
        "<th style='width:115px;'>近1週大戶變動</th>"
        "<th style='width:115px;'>近4週大戶變動</th>"
        "<th style='width:95px;'>最新散戶</th>"
        "<th style='width:115px;'>近1週散戶變動</th>"
        + (
            "<th style='width:78px;'>D/W狀態</th>"
            "<th style='width:72px;'>量能比</th>"
            "<th style='width:72px;'>漲跌%</th>"
            "<th style='width:82px;'>Q/T連增</th>"
            "<th style='width:78px;'>Q/T倍數</th>"
            "<th style='width:90px;'>均量比較</th>"
            if enable_dw_cols
            else ""
        )
        + "<th style='width:110px;'>神秘金字塔</th>"
        "</tr>"
    )
    rows_html = []
    for idx_i, (_, row) in enumerate(df_res.iterrows(), start=1):
        code_s = _clean_code(row["代碼"])
        name_s = str(row["名稱"])
        dt_s = str(row["最新日期"])
        big_v = f"{row['最新大戶']:.2f}%"
        c1w_v = f"{row['近1週大戶變動']:+.2f}%"
        c4w_v = f"{row['近4週大戶變動']:+.2f}%"
        shp_v = f"{row['最新散戶']:.2f}%"
        s1w_v = f"{row['近1週散戶變動']:+.2f}%"
        dw_cols_html = ""
        if enable_dw_cols:
            dw_st = str(row.get("D/W狀態", "--"))
            dw_vr = str(row.get("量能比", "--"))
            dw_ch = str(row.get("漲跌%", "--"))
            qt_st = str(row.get("Q/T連增", "--"))
            qt_rt = str(row.get("Q/T倍數", "--"))
            qt_ab = str(row.get("均量比較", "--"))
            dw_cols_html = (
                f"<td style='color:#FFFF00; font-weight:bold;'>{dw_st}</td>"
                f"<td style='color:#00FFFF; font-weight:bold;'>{dw_vr}</td>"
                f"<td style='color:#FF4444; font-weight:bold;'>{dw_ch}</td>"
                f"<td style='color:#FFFF00; font-weight:bold;'>{qt_st}</td>"
                f"<td style='color:#FF3333; font-weight:bold;'>{qt_rt}</td>"
                f"<td style='color:#00FFFF; font-weight:bold;'>{qt_ab}</td>"
            )
        rows_html.append(
            f"<tr>"
            f"<td>{idx_i}</td>"
            f"<td><a href='?goto={code_s}' target='_self' style='color:{link_color}; font-weight:900; text-decoration:underline;'>{code_s}</a></td>"
            f"<td style='color:#FFFF00; font-weight:bold;'>{name_s}</td>"
            f"<td>{dt_s}</td>"
            f"<td>{big_v}</td>"
            f"<td style='color:{val_col_color}; font-weight:900;'>{c1w_v}</td>"
            f"<td style='color:{val_col_color};'>{c4w_v}</td>"
            f"<td>{shp_v}</td>"
            f"<td>{s1w_v}</td>"
            f"{dw_cols_html}"
            f"<td><a href='{_pyramid_link(code_s)}' target='_blank' rel='noopener noreferrer' style='color:#60A5FA; text-decoration:underline;'>點此查籌碼</a></td>"
            f"</tr>"
        )
    return (
        "<style>"
        ".stk-tbl-wrap { width: 100%; overflow-x: auto; overflow-y: auto; max-height: 410px; border: 1px solid #334155; border-radius: 6px; background: #0b0d10; margin-top: 6px; }"
        ".stk-tbl { width: 100%; border-collapse: collapse; text-align: center; font-size: 13px; color: #f1f5f9; }"
        ".stk-tbl th { position: sticky; top: 0; background: #1e293b; color: #ffff00; font-weight: 800; padding: 7px 6px; border-bottom: 2px solid #00ffff; white-space: nowrap; z-index: 2; }"
        ".stk-tbl td { padding: 6px 6px; border-bottom: 1px solid #1e293b; white-space: nowrap; }"
        ".stk-tbl tr:hover { background: #162032; }"
        "</style>"
        f"<div class='stk-tbl-wrap'><table class='stk-tbl'><thead>{thead_html}</thead><tbody>{''.join(rows_html)}</tbody></table></div>"
    )

def _render_strategy_list_section(
    section_title,
    cache_key,
    default_th,
    is_golden=True,
    show_dw_panel=False,
):
    st.markdown(f'<p class="sub-header-14">{section_title}</p>', unsafe_allow_html=True)

    c1, c2, c3, _ = st.columns([0.16, 0.14, 0.14, 0.56])
    with c1:
        th_val = st.number_input(
            "近1週變動門檻(%)" if is_golden else "近1週減少門檻(%)",
            min_value=0.1,
            max_value=20.0,
            value=float(default_th),
            step=0.1,
            key=f"th_{cache_key}",
        )
    with c2:
        run_btn = st.button(
            "🔍 查詢符合清單", key=f"btn_{cache_key}", use_container_width=True
        )
    with c3:
        clear_btn = st.button(
            "🧹 清除結果", key=f"clr_{cache_key}", use_container_width=True
        )

    if clear_btn:
        st.session_state.pop(cache_key, None)

    if run_btn:
        with st.spinner("正在篩選符合條件之股票..."):
            st.session_state[cache_key] = _filter_chip_candidates(is_golden, th_val)

    dw_choice = st.session_state.get("dw_choice_select", "D")
    dw_mult = st.session_state.get("dw_vol_mult", 1.5)
    dw_val_up = st.session_state.get("dw_val_up_sel", 1.0)
    qt_min_streak = st.session_state.get("qt_min_streak", 3)
    qt_min_ratio = st.session_state.get("qt_min_ratio", 1.0)

    if show_dw_panel:
        dw_lbl = "日線" if dw_choice == "D" else "週線"
        active_val = st.session_state.get("dw_vol_active_filter", "")
        is_d_active = active_val == "D"
        is_w_active = active_val == "W"
        d_cls = "gold-tag-box gold-tag-active" if is_d_active else "gold-tag-box gold-tag-idle"
        w_cls = "gold-tag-box gold-tag-active" if is_w_active else "gold-tag-box gold-tag-idle"

        d_row = st.columns([0.08, 0.06, 0.06, 0.07, 0.06, 0.09, 0.08, 0.07, 0.14])
        with d_row[0]:
            st.markdown('<span class="gold-row-anchor"></span><span class="gold-status-text">已顯示</span>', unsafe_allow_html=True)
        with d_row[1]:
            st.markdown('<span class="gold-tag-box gold-dw-label">D/W</span>', unsafe_allow_html=True)
        with d_row[2]:
            dw_choice = st.selectbox("D/W", ["D", "W"], index=0, label_visibility="collapsed", key="dw_choice_select")
        with d_row[3]:
            st.markdown(f'<span class="{d_cls}">D:{dw_lbl}</span>', unsafe_allow_html=True)
        with d_row[4]:
            st.markdown(f'<span class="{w_cls}">W:週</span>', unsafe_allow_html=True)
        with d_row[5]:
            dw_mult = st.selectbox(
                "量能倍數",
                [1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0],
                index=2,
                format_func=lambda x: f"{x:.1f}倍",
                label_visibility="collapsed",
                key="dw_vol_mult",
            )
        with d_row[6]:
            dw_val_up = st.selectbox(
                "漲跌條件",
                [0.0, 0.5, 1.0, 2.0, 3.0, 5.0],
                index=2,
                format_func=lambda x: f"≥{x:.1f}%",
                label_visibility="collapsed",
                key="dw_val_up_sel",
            )
        with d_row[7]:
            st.button("重抓量能", key="btn_refresh_dw_vol")
        with d_row[8]:
            qt_bottom_btn = st.button("Q/T底部吃貨", key="btn_qt_bottom_accum", use_container_width=True)

        if qt_bottom_btn:
            st.session_state["dw_vol_active_filter"] = dw_choice
            base_df = st.session_state.get(cache_key)
            if base_df is None or base_df.empty:
                st.warning("請先點擊「🔍 查詢符合清單」取得候選股票。")
            else:
                with st.spinner("正在檢驗候選股 Q/T 底部連增與量能條件..."):
                    matched_rows = []
                    for _, r_cand in base_df.iterrows():
                        cid_s = _clean_code(r_cand["代碼"])
                        p_type = "週線" if dw_choice == "W" else "日線"
                        df_k_tmp, _, _, _, _, v_rat_tmp = get_continuous_stock_df(cid_s, target_days=60, period_type=p_type)
                        if df_k_tmp is None or len(df_k_tmp) < 5:
                            continue
                        prev_c_tmp = float(df_k_tmp["close"].iloc[-2])
                        cur_c_tmp = float(df_k_tmp["close"].iloc[-1])
                        chg_pct_tmp = ((cur_c_tmp - prev_c_tmp) / prev_c_tmp * 100.0) if prev_c_tmp > 0 else 0.0
                        qt_m = _eval_qt_bottom_accum_metrics(df_k_tmp, min_streak=qt_min_streak, min_qt_ratio=qt_min_ratio)
                        if qt_m and qt_m["passed"] and v_rat_tmp >= float(dw_mult) and chg_pct_tmp >= float(dw_val_up):
                            new_row = r_cand.to_dict()
                            new_row["D/W狀態"] = dw_choice
                            new_row["量能比"] = f"{v_rat_tmp:.2f}x"
                            new_row["漲跌%"] = f"{chg_pct_tmp:+.2f}%"
                            new_row["Q/T連增"] = f"{qt_m['qt_streak']}根"
                            new_row["Q/T倍數"] = f"{qt_m['qt_ratio']:.2f}x"
                            new_row["均量比較"] = "大於均量" if qt_m["above_ma"] else "小於均量"
                            matched_rows.append(new_row)
                    st.session_state[f"{cache_key}_qt_filtered"] = pd.DataFrame(matched_rows)

    show_df = st.session_state.get(f"{cache_key}_qt_filtered") if (show_dw_panel and f"{cache_key}_qt_filtered" in st.session_state) else st.session_state.get(cache_key)
    if show_df is None:
        st.info("請設定門檻後點擊「🔍 查詢符合清單」。")
        return
    if show_df.empty:
        st.warning("目前無符合條件之股票。")
        return

    st.success(f"共篩選出 **{len(show_df)}** 檔符合條件之標的：")
    has_dw_cols = all(col in show_df.columns for col in ["D/W狀態", "量能比", "漲跌%", "Q/T連增", "Q/T倍數", "均量比較"])
    st.markdown(
        _build_strategy_html_table(show_df, is_golden, enable_dw_cols=has_dw_cols),
        unsafe_allow_html=True,
    )

def render_golden_list_page():
    _render_strategy_list_section(
        "🟢 黃金清單（近 1 週大戶持股比例明顯增加）",
        "golden_df_cache",
        1.0,
        is_golden=True,
        show_dw_panel=True,
    )

def render_warning_list_page():
    _render_strategy_list_section(
        "🔴 警戒清單（近 1 週大戶持股比例明顯減少）",
        "warning_df_cache",
        1.0,
        is_golden=False,
        show_dw_panel=False,
    )

# ---------------------------------------------------------
# 7. 圖表繪製核心
# ---------------------------------------------------------
def _draw_k_candles(ax, x, df_plot, candle_w=0.62):
    opens = df_plot["open"].values
    highs = df_plot["high"].values
    lows = df_plot["low"].values
    closes = df_plot["close"].values
    for i in range(len(df_plot)):
        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        color = BAR_UP_COLOR if c >= o else BAR_DOWN_COLOR
        ax.plot([x[i], x[i]], [l, h], color=color, linewidth=0.75, zorder=2)
        body_low = min(o, c)
        body_h = max(abs(c - o), (h - l) * 0.015 if h > l else 0.01)
        ax.bar(
            x[i],
            body_h,
            bottom=body_low,
            width=candle_w,
            color=color if c < o else "#000000",
            edgecolor=color,
            linewidth=0.75,
            zorder=3,
        )

def _draw_token_line(ax, tokens, y_pos=0.985, x_start=0.005, fontsize=8.8):
    cur_x = x_start
    for tk in tokens:
        txt = str(tk.get("text", ""))
        col = tk.get("color", "#FFFFFF")
        bld = "bold" if tk.get("bold", True) else "normal"
        t_obj = ax.text(
            cur_x,
            y_pos,
            txt,
            transform=ax.transAxes,
            color=col,
            fontsize=fontsize,
            fontweight=bld,
            va="top",
            ha="left",
            path_effects=get_bright_effect("#000000", 2.0),
            zorder=20,
        )
        # 粗估字寬推進（中文字寬較大）
        width_factor = sum(0.0138 if ord(ch) > 127 else 0.0076 for ch in txt) * (fontsize / 8.8)
        cur_x += width_factor + 0.003

def render_four_panel_chart(
    df_plot,
    big_holder,
    sheep_holder,
    stock_id,
    stock_name,
    period_label,
    selected_indicator,
    selected_mas,
    crosshair_idx=-1,
):
    n = len(df_plot)
    if n == 0:
        return None
    x = np.arange(n)
    idx_show = n - 1 if (crosshair_idx < 0 or crosshair_idx >= n) else int(crosshair_idx)
    snap = build_bar_analysis_snapshot(
        df_plot,
        big_holder,
        sheep_holder,
        idx_show,
        selected_indicator,
        period_label,
        stock_id=stock_id,
    )

    fig_w, fig_h = (5.2, 6.2) if IS_MOBILE_UI else (13.8, 7.65)
    dpi_val = 125 if IS_MOBILE_UI else 135
    fig, axes = plt.subplots(
        4,
        1,
        figsize=(fig_w, fig_h),
        dpi=dpi_val,
        sharex=True,
        gridspec_kw={"height_ratios": [3.5, 1.2, 1.2, 1.2], "hspace": 0.06},
    )
    fig.patch.set_facecolor(BG_COLOR)

    for ax in axes:
        ax.set_facecolor(PANEL_BG)
        ax.tick_params(axis="y", colors="#FFFFFF", labelsize=7.2 if IS_MOBILE_UI else 8.2, length=2)
        ax.tick_params(axis="x", colors="#FFFFFF", labelsize=7.0 if IS_MOBILE_UI else 8.0, length=2)
        ax.grid(True, linestyle=":", linewidth=0.45, color=GRID_COLOR, alpha=0.85)
        for sp in ax.spines.values():
            sp.set_color("#444444")
            sp.set_linewidth(0.6)

    ax_k, ax_s1, ax_s2, ax_s3 = axes
    _draw_k_candles(ax_k, x, df_plot)

    for ma_key in selected_mas:
        if ma_key == "布林":
            if "boll_up" in df_plot.columns:
                ax_k.plot(x, df_plot["boll_up"].values, color="#38BDF8", linewidth=MA_LINE_WIDTH + 0.15, alpha=0.85, linestyle="--")
                ax_k.plot(x, df_plot["boll_mid"].values, color="#FACC15", linewidth=MA_LINE_WIDTH + 0.15, alpha=0.85)
                ax_k.plot(x, df_plot["boll_dn"].values, color="#38BDF8", linewidth=MA_LINE_WIDTH + 0.15, alpha=0.85, linestyle="--")
        elif ma_key == "分割":
            hi_all = float(df_plot["high"].max())
            lo_all = float(df_plot["low"].min())
            rng_all = hi_all - lo_all
            if rng_all > 0:
                for fib_r, fib_lbl in [(0.236, "23.6%"), (0.382, "38.2%"), (0.5, "50.0%"), (0.618, "61.8%"), (0.786, "78.6%")]:
                    y_f = hi_all - rng_all * fib_r
                    ax_k.axhline(y_f, color="#00FFFF", linewidth=0.5, linestyle=":", alpha=0.7)
                    ax_k.text(n - 1, y_f, f" {fib_lbl} ({y_f:.1f})", color="#00FFFF", fontsize=6.5, va="bottom", ha="right")
        elif f"ma_{ma_key}" in df_plot.columns:
            c_ma = MA_COLOR_MAP.get(ma_key, "#FFFFFF")
            ax_k.plot(x, df_plot[f"ma_{ma_key}"].values, color=c_ma, linewidth=MA_LINE_WIDTH + 0.2, alpha=0.95)

    # 波段買賣點標記
    if "is_buy_signal" in df_plot.columns:
        buy_idxs = np.where(df_plot["is_buy_signal"].values)[0]
        if len(buy_idxs) > 0:
            ax_k.scatter(buy_idxs, df_plot["low"].values[buy_idxs] * 0.985, marker="^", color="#FF3333", s=26, zorder=8)
    if "is_sell_signal" in df_plot.columns:
        sell_idxs = np.where(df_plot["is_sell_signal"].values)[0]
        if len(sell_idxs) > 0:
            ax_k.scatter(sell_idxs, df_plot["high"].values[sell_idxs] * 1.015, marker="v", color="#00E64D", s=26, zorder=8)

    # 十字線游標
    if 0 <= idx_show < n and crosshair_idx >= 0:
        for ax in axes:
            ax.axvline(idx_show, color="#FFFFFF", linewidth=0.55, linestyle="--", alpha=0.65, zorder=15)

    fs_hdr = 6.2 if IS_MOBILE_UI else 7.6
    _draw_token_line(ax_k, snap["header_tokens"], y_pos=0.992, x_start=0.004, fontsize=fs_hdr)

    # 副圖 1 / 2 / 3
    if selected_indicator == "組合":
        ax_s1.plot(x, df_plot["kdj_k"].values, color="#FF00FF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s1.plot(x, df_plot["kdj_d"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s1.plot(x, df_plot["kdj_j"].values, color="#FFFFFF", linewidth=IND_LINE_WIDTH, alpha=0.8)
        ax_s1.axhline(80, color="#555555", linewidth=0.45, linestyle="--")
        ax_s1.axhline(20, color="#555555", linewidth=0.45, linestyle="--")

        osc = df_plot["macd_osc"].values
        ax_s2.bar(x, osc, color=[BAR_UP_COLOR if v >= 0 else BAR_DOWN_COLOR for v in osc], width=0.55, alpha=0.85)
        ax_s2.plot(x, df_plot["macd_dif"].values, color="#FF00FF", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s2.plot(x, df_plot["macd_dem"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s2.axhline(0, color="#777777", linewidth=0.5)

        v_cols = [BAR_UP_COLOR if df_plot["close"].iloc[i] >= df_plot["open"].iloc[i] else BAR_DOWN_COLOR for i in range(n)]
        ax_s3.bar(x, df_plot["vol"].values, color=v_cols, width=0.62, alpha=0.88)
        ax_s3.plot(x, df_plot["vol_ma5"].values, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.15)
        ax_s3.plot(x, df_plot["vol_ma20"].values, color="#FF9900", linewidth=IND_LINE_WIDTH + 0.15)

    elif selected_indicator == "組合1":
        ax_s1.plot(x, df_plot["kdj_k"].values, color="#FF00FF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s1.plot(x, df_plot["kdj_d"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s1.plot(x, df_plot["kdj_j"].values, color="#FFFFFF", linewidth=IND_LINE_WIDTH, alpha=0.8)

        ax_s2.plot(x, df_plot["rsi_6"].values, color="#FF00FF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s2.plot(x, df_plot["rsi_12"].values, color="#00FF66", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s2.axhline(50, color="#666666", linewidth=0.45, linestyle="--")

        ax_s3.plot(x, df_plot["w_r"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s3.axhline(-20, color="#FF3333", linewidth=0.45, linestyle=":")
        ax_s3.axhline(-80, color="#00E64D", linewidth=0.45, linestyle=":")

    elif selected_indicator == "組合2":
        ax_s1.plot(x, df_plot["qt"].values, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s1.plot(x, df_plot["qt_ma"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.2)

        ax_s2.plot(x, big_holder[-n:], color="#FF3333", linewidth=IND_LINE_WIDTH + 0.35, label="大戶")
        ax_s2_r = ax_s2.twinx()
        ax_s2_r.plot(x, sheep_holder[-n:], color="#00E64D", linewidth=IND_LINE_WIDTH + 0.35, label="羊群")
        ax_s2_r.tick_params(axis="y", colors="#00E64D", labelsize=6.8 if IS_MOBILE_UI else 7.8)

        qt_cols = df_plot["qt_color"].tolist() if "qt_color" in df_plot.columns else ["#FFFF00"] * n
        ax_s3.bar(x, df_plot["qt"].values, color=qt_cols, width=0.62, alpha=0.88)
        ax_s3.plot(x, df_plot["qt_ma"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.2)

    elif selected_indicator == "組合3":
        osc = df_plot["macd_osc"].values
        ax_s1.bar(x, osc, color=[BAR_UP_COLOR if v >= 0 else BAR_DOWN_COLOR for v in osc], width=0.55, alpha=0.85)
        ax_s1.plot(x, df_plot["macd_dif"].values, color="#FF00FF", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s1.plot(x, df_plot["macd_dem"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s1.axhline(0, color="#777777", linewidth=0.5)

        b_vals = df_plot["bias_val"].values
        ax_s2.plot(x, b_vals, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s2.axhline(0, color="#777777", linewidth=0.5)

        v_cols = [BAR_UP_COLOR if df_plot["close"].iloc[i] >= df_plot["open"].iloc[i] else BAR_DOWN_COLOR for i in range(n)]
        ax_s3.bar(x, df_plot["vol"].values, color=v_cols, width=0.62, alpha=0.88)
        ax_s3.plot(x, df_plot["vol_ma5"].values, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.15)
        ax_s3.plot(x, df_plot["vol_ma20"].values, color="#FF9900", linewidth=IND_LINE_WIDTH + 0.15)

    elif selected_indicator == "波段":
        bosc = df_plot["band_macd_osc"].values
        ax_s1.bar(x, bosc, color=[BAR_UP_COLOR if v >= 0 else BAR_DOWN_COLOR for v in bosc], width=0.55, alpha=0.85)
        ax_s1.plot(x, df_plot["band_macd_dif"].values, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s1.plot(x, df_plot["band_macd_dem"].values, color="#FF3333", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s1.axhline(0, color="#777777", linewidth=0.5)

        ax_s2.plot(x, df_plot["band_bias_val_rev"].values, color="#00FFFF", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s2.axhline(0, color="#777777", linewidth=0.5)

        ax_s3.plot(x, df_plot["mtm_val"].values, color="#FFFF00", linewidth=IND_LINE_WIDTH + 0.25)
        ax_s3.plot(x, df_plot["mtm_ma1"].values, color="#00FF66", linewidth=IND_LINE_WIDTH + 0.2)
        ax_s3.axhline(0, color="#777777", linewidth=0.5)

    fs_sub = 5.9 if IS_MOBILE_UI else 7.2
    _draw_token_line(ax_s1, snap["ind_tokens"], y_pos=0.96, x_start=0.004, fontsize=fs_sub)
    _draw_token_line(ax_s2, snap["sub2_tokens"], y_pos=0.96, x_start=0.004, fontsize=fs_sub)
    _draw_token_line(ax_s3, snap["sub3_tokens"], y_pos=0.96, x_start=0.004, fontsize=fs_sub)

    step = max(1, n // (6 if IS_MOBILE_UI else 10))
    tick_locs = list(range(0, n, step))
    if (n - 1) not in tick_locs:
        tick_locs.append(n - 1)
    ax_s3.set_xticks(tick_locs)
    ax_s3.set_xticklabels(
        [str(df_plot["date"].iloc[i])[-5:] if IS_MOBILE_UI else str(df_plot["date"].iloc[i]) for i in tick_locs],
        rotation=0,
    )
    ax_k.set_xlim(-0.8, n - 0.2)
    fig.subplots_adjust(left=0.048 if not IS_MOBILE_UI else 0.085, right=0.955 if selected_indicator == "組合2" else 0.992, top=0.985, bottom=0.045)
    return fig

def mount_keyboard_and_auto_flip(auto_flip_on: bool, flip_seconds: int = 15):
    """僅在桌機版掛載鍵盤 PgUp/PgDn/左右方向鍵與自動翻閱計時器；手機版完全不掛載。"""
    if IS_MOBILE_UI:
        return
    flip_ms = max(3, int(flip_seconds)) * 1000
    auto_js = (
        f"""
        if (window.__stockAutoFlipTimer) clearInterval(window.__stockAutoFlipTimer);
        window.__stockAutoFlipTimer = setInterval(function () {{
            const btns = Array.from(window.parent.document.querySelectorAll('button'));
            const nextBtn = btns.find(b => b.innerText && b.innerText.includes('下一檔'));
            if (nextBtn) nextBtn.click();
        }}, {flip_ms});
        """
        if auto_flip_on
        else """
        if (window.__stockAutoFlipTimer) {
            clearInterval(window.__stockAutoFlipTimer);
            window.__stockAutoFlipTimer = null;
        }
        """
    )
    components.html(
        f"""
        <script>
        (function () {{
            const pDoc = window.parent.document;
            if (!window.parent.__stockKeyNavBound) {{
                window.parent.__stockKeyNavBound = true;
                pDoc.addEventListener('keydown', function (e) {{
                    const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
                    if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
                    const btns = Array.from(pDoc.querySelectorAll('button'));
                    if (e.key === 'PageUp' || e.key === 'ArrowUp') {{
                        const prevBtn = btns.find(b => b.innerText && b.innerText.includes('上一檔'));
                        if (prevBtn) {{ e.preventDefault(); prevBtn.click(); }}
                    }} else if (e.key === 'PageDown' || e.key === 'ArrowDown') {{
                        const nextBtn = btns.find(b => b.innerText && b.innerText.includes('下一檔'));
                        if (nextBtn) {{ e.preventDefault(); nextBtn.click(); }}
                    }}
                }});
            }}
            {auto_js}
        }})();
        </script>
        """,
        height=0,
    )

# ---------------------------------------------------------
# 8. Session State 初始化
# ---------------------------------------------------------
if "app_mode_state" not in st.session_state:
    st.session_state["app_mode_state"] = "📈 個股籌碼圖表"
if "selected_index" not in st.session_state:
    st.session_state["selected_index"] = 0
if "stock_select_version" not in st.session_state:
    st.session_state["stock_select_version"] = 0
if "period_state" not in st.session_state:
    st.session_state["period_state"] = "日線"
if "bar_count_state" not in st.session_state:
    st.session_state["bar_count_state"] = 150
if "k_pan_offset" not in st.session_state:
    st.session_state["k_pan_offset"] = 0
if "indicator_state" not in st.session_state:
    st.session_state["indicator_state"] = "組合"
if "auto_flip_on" not in st.session_state:
    st.session_state["auto_flip_on"] = False
if "show_fund_panel" not in st.session_state:
    st.session_state["show_fund_panel"] = False

if st.session_state.get("default_indicator_override"):
    st.session_state["indicator_state"] = st.session_state.pop("default_indicator_override")

def _step_stock(delta: int):
    if not stock_options:
        return
    st.session_state["k_pan_offset"] = 0
    st.session_state["selected_index"] = (st.session_state["selected_index"] + delta) % len(stock_options)
    st.session_state["stock_select_version"] = st.session_state.get("stock_select_version", 0) + 1

# ---------------------------------------------------------
# 9. 主導航列（手機版已移除翻閱功能，桌機版完整保留）
# ---------------------------------------------------------
if IS_MOBILE_UI:
    # 手機版：第1排（股票選單、週期、功能模式）— 已刪除翻閱功能
    m_row1 = st.columns([0.46, 0.24, 0.30])
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor"></span>', unsafe_allow_html=True)
        sel_idx = min(max(0, st.session_state["selected_index"]), max(0, len(stock_options) - 1))
        chosen_opt = st.selectbox(
            "股票",
            stock_options,
            index=sel_idx,
            label_visibility="collapsed",
            key=f"mob_stock_sel_{st.session_state['stock_select_version']}",
        )
        new_idx = stock_options.index(chosen_opt) if chosen_opt in stock_options else sel_idx
        if new_idx != st.session_state["selected_index"]:
            st.session_state["selected_index"] = new_idx
            st.session_state["k_pan_offset"] = 0
            st.rerun()
    with m_row1[1]:
        p_opts = ["日線", "週線", "月線", "5分", "10分", "15分", "30分", "60分"]
        p_cur = st.session_state["period_state"]
        p_idx = p_opts.index(p_cur) if p_cur in p_opts else 0
        p_new = st.selectbox("週期", p_opts, index=p_idx, label_visibility="collapsed", key="mob_period_sel")
        if p_new != p_cur:
            st.session_state["period_state"] = p_new
            st.rerun()
    with m_row1[2]:
        mode_opts = ["📈 個股籌碼圖表", "🟢 黃金清單", "🔴 警戒清單"]
        m_cur = st.session_state["app_mode_state"]
        m_idx = mode_opts.index(m_cur) if m_cur in mode_opts else 0
        m_new = st.selectbox("模式", mode_opts, index=m_idx, label_visibility="collapsed", key="mob_mode_sel")
        if m_new != m_cur:
            st.session_state["app_mode_state"] = m_new
            st.rerun()

    # 手機版：第2排（指標組合、K線根數、均線/基本面彈窗）
    m_row2 = st.columns([0.34, 0.24, 0.22, 0.20])
    with m_row2[0]:
        st.markdown('<span class="iphone-row2-anchor"></span>', unsafe_allow_html=True)
        i_cur = st.session_state["indicator_state"]
        i_idx = INDICATOR_BUTTONS.index(i_cur) if i_cur in INDICATOR_BUTTONS else 0
        i_new = st.selectbox("指標", INDICATOR_BUTTONS, index=i_idx, label_visibility="collapsed", key="mob_ind_sel")
        if i_new != i_cur:
            st.session_state["indicator_state"] = i_new
            st.rerun()
    with m_row2[1]:
        b_cur = st.session_state["bar_count_state"]
        b_idx = FEIHU_BAR_STEPS.index(b_cur) if b_cur in FEIHU_BAR_STEPS else 2
        b_new = st.selectbox("K線數", FEIHU_BAR_STEPS, index=b_idx, format_func=lambda v: f"{v}根", label_visibility="collapsed", key="mob_bar_sel")
        if b_new != b_cur:
            st.session_state["bar_count_state"] = b_new
            st.rerun()
    with m_row2[2]:
        with st.popover("均線"):
            selected_mas = st.multiselect(
                "顯示均線",
                ["5", "10", "20", "35", "60", "120", "200", "布林", "分割"],
                default=st.session_state.get("selected_mas_state", ["5", "10", "20", "60"]),
                key="mob_ma_ms",
            )
            st.session_state["selected_mas_state"] = selected_mas
    with m_row2[3]:
        if st.button("估價", key="mob_fund_btn", use_container_width=True):
            st.session_state["show_fund_panel"] = not st.session_state["show_fund_panel"]
            st.rerun()
else:
    # 桌機版：完整保留翻閱功能（上一檔 / 下一檔 / 15s 自動翻閱 / 鍵盤 PgUp/PgDn）
    d_cols = st.columns([0.16, 0.055, 0.055, 0.06, 0.07, 0.07, 0.14, 0.18, 0.07, 0.07, 0.07])
    with d_cols[0]:
        sel_idx = min(max(0, st.session_state["selected_index"]), max(0, len(stock_options) - 1))
        chosen_opt = st.selectbox(
            "股票",
            stock_options,
            index=sel_idx,
            label_visibility="collapsed",
            key=f"desk_stock_sel_{st.session_state['stock_select_version']}",
        )
        new_idx = stock_options.index(chosen_opt) if chosen_opt in stock_options else sel_idx
        if new_idx != st.session_state["selected_index"]:
            st.session_state["selected_index"] = new_idx
            st.session_state["k_pan_offset"] = 0
            st.rerun()
    with d_cols[1]:
        if st.button("◀上一檔", key="desk_prev_btn", use_container_width=True):
            _step_stock(-1)
            st.rerun()
    with d_cols[2]:
        if st.button("下一檔▶", key="desk_next_btn", use_container_width=True):
            _step_stock(1)
            st.rerun()
    with d_cols[3]:
        flip_lbl = "⏸停止翻" if st.session_state["auto_flip_on"] else "▶15s翻閱"
        if st.button(flip_lbl, key="desk_auto_flip_btn", use_container_width=True):
            st.session_state["auto_flip_on"] = not st.session_state["auto_flip_on"]
            st.rerun()
    with d_cols[4]:
        p_opts = ["日線", "週線", "月線", "5分", "10分", "15分", "30分", "60分"]
        p_cur = st.session_state["period_state"]
        p_idx = p_opts.index(p_cur) if p_cur in p_opts else 0
        p_new = st.selectbox("週期", p_opts, index=p_idx, label_visibility="collapsed", key="desk_period_sel")
        if p_new != p_cur:
            st.session_state["period_state"] = p_new
            st.rerun()
    with d_cols[5]:
        b_cur = st.session_state["bar_count_state"]
        b_idx = FEIHU_BAR_STEPS.index(b_cur) if b_cur in FEIHU_BAR_STEPS else 2
        b_new = st.selectbox("K線數", FEIHU_BAR_STEPS, index=b_idx, format_func=lambda v: f"{v}根", label_visibility="collapsed", key="desk_bar_sel")
        if b_new != b_cur:
            st.session_state["bar_count_state"] = b_new
            st.rerun()
    with d_cols[6]:
        ind_pick = st.pills(
            "指標組合",
            INDICATOR_BUTTONS,
            default=st.session_state["indicator_state"],
            label_visibility="collapsed",
            key="desk_ind_pills",
        )
        if ind_pick and ind_pick != st.session_state["indicator_state"]:
            st.session_state["indicator_state"] = ind_pick
            st.rerun()
    with d_cols[7]:
        mode_opts = ["📈 個股籌碼圖表", "🟢 黃金清單", "🔴 警戒清單"]
        m_cur = st.session_state["app_mode_state"]
        m_idx = mode_opts.index(m_cur) if m_cur in mode_opts else 0
        m_new = st.selectbox("模式", mode_opts, index=m_idx, label_visibility="collapsed", key="desk_mode_sel")
        if m_new != m_cur:
            st.session_state["app_mode_state"] = m_new
            st.rerun()
    with d_cols[8]:
        if st.button("◀左移", key="desk_pan_l", use_container_width=True):
            st.session_state["k_pan_offset"] = min(200, st.session_state.get("k_pan_offset", 0) + 20)
            st.rerun()
    with d_cols[9]:
        if st.button("右移▶", key="desk_pan_r", use_container_width=True):
            st.session_state["k_pan_offset"] = max(0, st.session_state.get("k_pan_offset", 0) - 20)
            st.rerun()
    with d_cols[10]:
        if st.button("估價/財報", key="desk_fund_btn", use_container_width=True):
            st.session_state["show_fund_panel"] = not st.session_state["show_fund_panel"]
            st.rerun()

    selected_mas = st.session_state.get("selected_mas_state", ["5", "10", "20", "60"])
    mount_keyboard_and_auto_flip(st.session_state["auto_flip_on"], flip_seconds=15)

# ---------------------------------------------------------
# 10. 頁面主體路由
# ---------------------------------------------------------
current_mode = st.session_state["app_mode_state"]
if current_mode == "🟢 黃金清單":
    render_golden_list_page()
elif current_mode == "🔴 警戒清單":
    render_warning_list_page()
else:
    cur_opt = stock_options[min(max(0, st.session_state["selected_index"]), len(stock_options) - 1)]
    parts = str(cur_opt).split(maxsplit=1)
    cur_stock_id = parts[0].strip()
    cur_stock_name = parts[1].strip() if len(parts) > 1 else ""

    df_plot, big_h, sheep_h, _, _, _ = get_continuous_stock_df(
        cur_stock_id,
        target_days=int(st.session_state["bar_count_state"]),
        period_type=st.session_state["period_state"],
        pan_offset=int(st.session_state.get("k_pan_offset", 0)),
    )

    if st.session_state["show_fund_panel"] and cur_stock_id != "99991":
        tab4_fund = fetch_stock_fundamentals(cur_stock_id)
        hist_60 = fetch_raw_history(cur_stock_id, "日線", 60)
        render_fundamental_tab_stock(
            cur_stock_id,
            cur_stock_name,
            tab4_fund,
            _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", "")),
            tab4_fund.get("fb_q_labels", []),
            tab4_fund.get("fb_q_vals", []),
            hist_60,
        )
    else:
        fig_main = render_four_panel_chart(
            df_plot,
            big_h,
            sheep_h,
            cur_stock_id,
            cur_stock_name,
            st.session_state["period_state"],
            st.session_state["indicator_state"],
            st.session_state.get("selected_mas_state", ["5", "10", "20", "60"]),
        )
        if fig_main is not None:
            st.pyplot(fig_main, use_container_width=True)
            plt.close(fig_main)
