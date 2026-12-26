keys(yr_cands))
                    break

        y_lb = soup_yr.find("span", string="每股盈餘－完全稀釋") or soup_yr.find("span", string=lambda s: s and "每股盈餘" in s)
        if y_lb and y_lb.find_parent():
            eps_y_list = [
                c.get_text(strip=True)
                for c in y_lb.find_parent().find_all("span", class_="table-cell")
                if "每股盈餘" not in c.get_text()
            ]
            for idx_y, y_str in enumerate(eps_y_years):
                if idx_y < len(eps_y_list):
                    eps_y_map[y_str] = _clean_num_fubon(eps_y_list[idx_y])
    except Exception:
        pass

    return {
        "periods_8": periods_8, "equity_8": equity_8, "ni_8": ni_8,
        "div_map": div_map, "div_years": div_years,
        "eps_y_map": eps_y_map, "eps_y_years": eps_y_years, "eps_y_list": eps_y_list,
    }


def _resolve_market_valuation_csv_path():
    repo_root = Path(__file__).resolve().parent
    candidates = [
        repo_root.joinpath(*MARKET_VAL_CSV_REL_PARTS),
        repo_root / "大盤估值基準.csv",
        Path.cwd().joinpath(*MARKET_VAL_CSV_REL_PARTS),
        Path.cwd() / "stock-app" / "data" / "大盤估值基準.csv",
        Path.cwd() / "大盤估值基準.csv",
    ]
    if repo_root.name.lower() == "stock-app":
        candidates.insert(0, repo_root / "data" / "大盤估值基準.csv")
    else:
        candidates.insert(1, repo_root / "stock-app" / "data" / "大盤估值基準.csv")

    for p in candidates:
        try:
            if p.is_file():
                return str(p)
        except Exception:
            continue

    for root_dir in [repo_root, Path.cwd()]:
        try:
            for found in root_dir.rglob("大盤估值基準.csv"):
                if found.is_file():
                    return str(found)
        except Exception:
            continue
    return None


@st.cache_data(ttl=600, show_spinner=False)
def load_market_valuation_benchmark_csv():
    csv_path = _resolve_market_valuation_csv_path()
    if not csv_path:
        return None

    df_m = None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_m = pd.read_csv(csv_path, encoding=enc, dtype=str, keep_default_na=False)
            if df_m is not None and not df_m.empty:
                break
        except Exception:
            df_m = None

    if df_m is None or df_m.empty:
        return None

    df_m.columns = [str(c).replace("\r", "").replace("\n", "").strip() for c in df_m.columns]
    norm_cols = {"".join(str(c).split()): c for c in df_m.columns}

    date_col = next((norm_cols[k] for k in norm_cols if "日期" in k), None)
    row = df_m.iloc[-1]
    if date_col:
        try:
            df_tmp = df_m.copy()
            df_tmp["_dt"] = pd.to_datetime(df_tmp[date_col], errors="coerce")
            if df_tmp["_dt"].notna().any():
                row = df_tmp.sort_values("_dt").iloc[-1]
        except Exception:
            pass

    cap_t_col = next((norm_cols[k] for k in norm_cols if "基準市值_兆" in k or "基準市值" in k), None)
    cap_100m_col = next((norm_cols[k] for k in norm_cols if "市值_億元" in k), None)
    pts_col = next((norm_cols[k] for k in norm_cols if "基準點位" in k), None)
    profit_col = next((norm_cols[k] for k in norm_cols if "全年淨利預估_兆" in k or "淨利預估" in k), None)
    src_col = next((norm_cols[k] for k in norm_cols if "資料來源" in k), None)
    upd_col = next((norm_cols[k] for k in norm_cols if "更新時間" in k), None)

    base_cap_t = _clean_csv_numeric_cell(row.get(cap_t_col), allow_negative=False) if cap_t_col else None
    if (base_cap_t is None or base_cap_t <= 0) and cap_100m_col:
        cap_100m = _clean_csv_numeric_cell(row.get(cap_100m_col), allow_negative=False)
        if cap_100m is not None and cap_100m > 0:
            base_cap_t = round(cap_100m / 10000.0, 4)

    base_pts = _clean_csv_numeric_cell(row.get(pts_col), allow_negative=False) if pts_col else None
    est_profit_t = _clean_csv_numeric_cell(row.get(profit_col), allow_negative=False) if profit_col else None

    if (base_cap_t is None or base_cap_t <= 0) and (base_pts is None or base_pts <= 0) and (est_profit_t is None or est_profit_t <= 0):
        return None

    return {
        "csv_path": csv_path,
        "date": str(row.get(date_col, "")).strip().replace("-", "/") if date_col else "",
        "base_cap_t": float(base_cap_t) if (base_cap_t and base_cap_t > 0) else None,
        "base_idx_pts": float(base_pts) if (base_pts and base_pts > 0) else None,
        "est_profit_t": float(est_profit_t) if (est_profit_t and est_profit_t > 0) else None,
        "source": str(row.get(src_col, "")).strip() if src_col else "",
        "updated_at": str(row.get(upd_col, "")).strip() if upd_col else "",
    }


def render_fundamental_tab_stock(
    stock_id, stock_name, tab4_fund, fb_eps4q, fb_q_labels, fb_q_vals, hist_60,
):
    clean_sid = str(stock_id).strip().replace(".0", "")
    if clean_sid == "99991":
        return

    _csv_val = get_csv_fundamental_valuation(clean_sid)
    zcq_data = fetch_fubon_zcq_statement(stock_id)
    eps_4q_num = (
        zcq_data.get("eps_4q_sum")
        if zcq_data.get("eps_4q_sum") is not None
        else (
            fb_eps4q
            if fb_eps4q is not None
            else _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
        )
    )

    latest_close_val = None
    for src_hist in (hist_60, fetch_raw_history(stock_id, "日線", 5) if not hist_60 else []):
        if src_hist:
            for item_h in reversed(src_hist):
                c_tmp = _parse_pos_float(item_h.get("close"))
                if c_tmp is not None and c_tmp > 0:
                    latest_close_val = float(c_tmp)
                    break
        if latest_close_val is not None:
            break

    close_disp = f"{latest_close_val:.2f}" if latest_close_val is not None else "--"

    yield_disp = tab4_fund.get("yield_str", "--")
    if (not yield_disp or yield_disp == "--") and _csv_val is not None and _csv_val.get("yield_pct") is not None:
        yield_disp = f"{float(_csv_val['yield_pct']):.2f}%"

    avg_pe_60d = None
    base_date_str = datetime.today().strftime("%m/%d")
    if hist_60:
        raw_d = str(hist_60[-1].get("date", "")).split(" ")[0]
        if raw_d:
            base_date_str = raw_d[-5:] if len(raw_d) >= 5 else raw_d

    if _csv_val is not None and _csv_val.get("pe_60d") is not None and float(_csv_val["pe_60d"]) > 0:
        avg_pe_60d = float(_csv_val["pe_60d"])
        if _csv_val.get("pe_end_date"):
            raw_csv_d = str(_csv_val["pe_end_date"]).strip().split(" ")[0]
            base_date_str = raw_csv_d[-5:] if len(raw_csv_d) >= 5 else raw_csv_d
    else:
        twse_60d = fetch_twse_60d_rolling_pe(stock_id, window=60)
        avg_pe_60d = twse_60d["rolling_pe"] if twse_60d.get("is_sufficient") else None
        if twse_60d.get("as_of_date"):
            raw_twse_d = str(twse_60d["as_of_date"]).split(" ")[0]
            base_date_str = raw_twse_d[-5:] if len(raw_twse_d) >= 5 else raw_twse_d

    latest_q_label = zcq_data.get("latest_period") or (fb_q_labels[0] if fb_q_labels else "近4季")

    tier_info = {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
    pe_0618 = pe_0800 = pe_1000 = pe_1200 = pe_1382 = None
    if eps_4q_num and eps_4q_num > 0 and avg_pe_60d and avg_pe_60d > 0:
        pe_0618 = avg_pe_60d * 0.618
        pe_0800 = avg_pe_60d * 0.800
        pe_1000 = avg_pe_60d * 1.000
        pe_1200 = avg_pe_60d * 1.200
        pe_1382 = avg_pe_60d * 1.382

        p_special = int(round(eps_4q_num * pe_0618))
        p_cheap = int(round(eps_4q_num * pe_0800))
        p_fair = int(round(eps_4q_num * pe_1000))
        p_exp = int(round(eps_4q_num * pe_1200))
        p_crazy = int(round(eps_4q_num * pe_1382))

        eps4q_disp = f"{eps_4q_num:.2f}"
        pe_cells = [f"{pe_0618:.2f}", f"{pe_0800:.2f}", f"{pe_1000:.2f}", f"{pe_1200:.2f}", f"{pe_1382:.2f}"]
        pr_cells = [f"{p_special}", f"{p_cheap}", f"{p_fair}", f"{p_exp}", f"{p_crazy}"]
        tier_info = classify_valuation_tier(
            latest_close_val,
            {"special": float(p_special), "cheap": float(p_cheap), "fair": float(p_fair), "expensive": float(p_exp), "crazy": float(p_crazy)},
        )
    else:
        eps4q_disp = f"{eps_4q_num:.2f}" if eps_4q_num is not None else "--"
        pe_cells = ["--"] * 5
        pr_cells = ["--"] * 5

    gap_str = f"{tier_info['gap_to_cheap_pct']:+.2f}%" if tier_info["gap_to_cheap_pct"] is not None else "--"

    _fb_fig1 = _fetch_fubon_fig1_bundle(stock_id)
    _p8 = _fb_fig1.get("periods_8") or []
    _eq8 = ([_clean_num_fubon(x) for x in (_fb_fig1.get("equity_8") or [])[:8]] + [0.0] * 8)[:8]
    _ni8 = ([_clean_num_fubon(x) for x in (_fb_fig1.get("ni_8") or [])[:8]] + [0.0] * 8)[:8]

    _dmap = dict(_fb_fig1.get("div_map") or {})
    _eymap = dict(_fb_fig1.get("eps_y_map") or {})
    _dyears = list(_fb_fig1.get("div_years") or [])
    _eyyears = list(_fb_fig1.get("eps_y_years") or [])
    _epsy = list(_fb_fig1.get("eps_y_list") or [])

    if _csv_val is not None:
        for _y_k, _d_v in (_csv_val.get("div_map") or {}).items():
            _dmap[_y_k] = _trunc_2dec(_clean_num_fubon(_d_v))
        for _y_k, _e_v in (_csv_val.get("eps_map") or {}).items():
            _eymap[_y_k] = _clean_num_fubon(_e_v)

    if _csv_val is not None and _csv_val.get("yr_cols"):
        yr_cols = list(_csv_val["yr_cols"])[:5]
    elif _dyears:
        latest_yr = int(_dyears[0])
        yr_cols = [str(latest_yr - i) for i in range(5)]
    elif _eyyears:
        latest_yr = int(_eyyears[0])
        yr_cols = [str(latest_yr - i) for i in range(5)]
    else:
        fallback_yr = datetime.today().year - 1
        yr_cols = [str(fallback_yr - i) for i in range(5)]

    _csv_eps_ordered = [_clean_num_fubon(_eymap[y]) for y in yr_cols if y in _eymap]
    _e0_top = _csv_eps_ordered[0] if len(_csv_eps_ordered) >= 1 else (_clean_num_fubon(_epsy[0]) if len(_epsy) >= 1 else 0.0)
    _e1_top = _csv_eps_ordered[1] if len(_csv_eps_ordered) >= 2 else (_clean_num_fubon(_epsy[1]) if len(_epsy) >= 2 else 0.0)
    _eps_growth_raw_top = round(((_e0_top - _e1_top) / abs(_e1_top)) * 100.0, 2) if _e1_top != 0 else 0.0
    # 套用 30% 上限規則
    _eps_growth_top = cap_growth_rate_30(_eps_growth_raw_top, cap=30.0)
    _eps_4q_top = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else _e0_top
    est_future_eps_val = round(_eps_4q_top * (1.0 + _eps_growth_top / 100.0), 2) if _eps_4q_top > 0 else None
    est_future_eps_card_disp = f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"

    if est_future_eps_val is not None and est_future_eps_val > 0 and pe_0618 is not None:
        r_p_special = int(round(est_future_eps_val * pe_0618))
        r_p_cheap = int(round(est_future_eps_val * pe_0800))
        r_p_fair = int(round(est_future_eps_val * pe_1000))
        r_p_exp = int(round(est_future_eps_val * pe_1200))
        r_p_crazy = int(round(est_future_eps_val * pe_1382))
        r_pr_cells = [f"{r_p_special}", f"{r_p_cheap}", f"{r_p_fair}", f"{r_p_exp}", f"{r_p_crazy}"]
        r_tier_info = classify_valuation_tier(
            latest_close_val,
            {"special": float(r_p_special), "cheap": float(r_p_cheap), "fair": float(r_p_fair), "expensive": float(r_p_exp), "crazy": float(r_p_crazy)},
        )
        r_gap_str = f"{r_tier_info['gap_to_cheap_pct']:+.2f}%" if r_tier_info["gap_to_cheap_pct"] is not None else "--"
    else:
        r_pr_cells = ["--"] * 5
        r_tier_info = {"tier": "資料不足", "color": "#94A3B8", "gap_to_cheap_pct": None}
        r_gap_str = "--"

    _csv_resolved = _resolve_fund_val_csv_path()
    src_label = "基本面與估價總表.csv" if _csv_val is not None else "富邦證券單季損益表"
    fubon_url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm"
    csv_note_html = "" if _csv_resolved else '　<span style="color:#fbbf24;">（未找到 股票應用程式/資料/基本面與估價總表.csv，已自動改用即時/備援資料）</span>'

    if IS_MOBILE_UI:
        mobile_dual_pe_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  :root {{
    --bg-card: #ffffff; --border-soft: #cbd5e1; --border-grid: #d9e1ec;
    --text-main: #1e293b; --accent-blue: #1d6fd8; --accent-pink: #d91b8d;
    --highlight-yellow: #ffff00; --badge-amber: #b47b00;
    --row-tint-blue: #eef3fb; --row-tint-peach: #fcece2;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 4px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
    background-color: transparent; color: var(--text-main);
  }}
  .mobile-tab-bar {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 6px; }}
  .mobile-tab-btn {{
    border: 1px solid #94a3b8; background: #f8fafc; color: #0f172a;
    padding: 5px 4px; border-radius: 6px; font-size: 11.5px; font-weight: 700; cursor: pointer;
  }}
  .mobile-tab-btn.active {{ background: var(--accent-blue); border-color: var(--accent-blue); color: #ffffff; }}
  .valuation-wrapper {{
    width: 100%; display: grid; grid-template-columns: 1fr; gap: 7px;
    border-bottom: 2px solid #1b36ff; padding-bottom: 5px;
  }}
  .valuation-card {{ background: var(--bg-card); border: 1px solid var(--border-soft); border-radius: 6px; padding: 5px 6px; min-width: 0; }}
  .valuation-card.mobile-hidden {{ display: none; }}
  .card-header {{ display: flex; align-items: center; justify-content: space-between; gap: 4px; margin-bottom: 4px; }}
  .card-title {{ margin: 0; font-size: 12.5px; font-weight: 800; color: var(--accent-blue); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .card-title .pink {{ color: var(--accent-pink); }}
  .status-badge {{ background: var(--badge-amber); color: #ffffff; font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 3px; white-space: nowrap; }}
  .val-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 10.5px; text-align: center; }}
  .val-table th, .val-table td {{ border: 1px solid var(--border-grid); padding: 3px 1px; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .row-header-blue td {{ background: var(--row-tint-blue); font-weight: 700; }}
  .row-peach td {{ background: var(--row-tint-peach); }}
  .hl-yellow {{ background: var(--highlight-yellow) !important; font-weight: 800; color: #000000; }}
  .txt-blue {{ color: var(--accent-blue); font-weight: 700; }}
</style>
</head>
<body>
  <div class="mobile-tab-bar" id="mobileTabBar">
    <button type="button" class="mobile-tab-btn active" data-target="all">雙表縮小顯示</button>
    <button type="button" class="mobile-tab-btn" data-target="known">已知本益比</button>
    <button type="button" class="mobile-tab-btn" data-target="forecast">預估EPS本益比</button>
  </div>
  <section class="valuation-wrapper">
    <article class="valuation-card" data-table-key="known">
      <div class="card-header">
        <h2 class="card-title">近4季EPS*<span class="pink">滾動式</span>本益比(已知)</h2>
        <span class="status-badge" style="background-color:{tier_info["color"]};">{tier_info["tier"]} | 距便宜 {gap_str}</span>
      </div>
      <table class="val-table">
        <tbody>
          <tr class="row-header-blue"><td>股票</td><td class="txt-blue">[{stock_id}] {stock_name}</td><td>收盤價</td><td class="txt-blue">{close_disp}</td><td>日期 {base_date_str}</td></tr>
          <tr><td class="hl-yellow">{latest_q_label}</td><td>近4季EPS</td><td class="hl-yellow">{eps4q_disp}</td><td>殖利率</td><td class="txt-blue">{yield_disp}</td></tr>
          <tr class="row-peach"><td>0.618*</td><td>0.8*</td><td>近60日</td><td>1.2*</td><td>1.382*</td></tr>
          <tr class="row-peach"><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td></tr>
          <tr><td>{pe_cells[0]}</td><td>{pe_cells[1]}</td><td class="hl-yellow">{pe_cells[2]}</td><td>{pe_cells[3]}</td><td>{pe_cells[4]}</td></tr>
          <tr class="row-peach"><td>特價</td><td>便宜</td><td>合理</td><td>昂貴</td><td>瘋狂</td></tr>
          <tr><td>{pr_cells[0]}</td><td>{pr_cells[1]}</td><td>{pr_cells[2]}</td><td>{pr_cells[3]}</td><td>{pr_cells[4]}</td></tr>
        </tbody>
      </table>
    </article>
    <article class="valuation-card" data-table-key="forecast">
      <div class="card-header">
        <h2 class="card-title">股東權益ROE<span class="pink">滾動式</span>預估EPS(下季)</h2>
        <span class="status-badge" style="background-color:{r_tier_info["color"]};">{r_tier_info["tier"]} | 距便宜 {r_gap_str}</span>
      </div>
      <table class="val-table">
        <tbody>
          <tr class="row-header-blue"><td>股票</td><td class="txt-blue">[{stock_id}] {stock_name}</td><td>收盤價</td><td class="txt-blue">{close_disp}</td><td>日期 {base_date_str}</td></tr>
          <tr><td class="hl-yellow">{latest_q_label}</td><td>預估未來EPS</td><td class="hl-yellow">{est_future_eps_card_disp}</td><td>殖利率</td><td class="txt-blue">{yield_disp}</td></tr>
          <tr class="row-peach"><td>0.618*</td><td>0.8*</td><td>近60日</td><td>1.2*</td><td>1.382*</td></tr>
          <tr class="row-peach"><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td><td>平均本益比</td></tr>
          <tr><td>{pe_cells[0]}</td><td>{pe_cells[1]}</td><td class="hl-yellow">{pe_cells[2]}</td><td>{pe_cells[3]}</td><td>{pe_cells[4]}</td></tr>
          <tr class="row-peach"><td>特價</td><td>便宜</td><td>合理</td><td>昂貴</td><td>瘋狂</td></tr>
          <tr><td>{r_pr_cells[0]}</td><td>{r_pr_cells[1]}</td><td>{r_pr_cells[2]}</td><td>{r_pr_cells[3]}</td><td>{r_pr_cells[4]}</td></tr>
        </tbody>
      </table>
    </article>
  </section>
  <script>
    (function () {{
      const tabButtons = document.querySelectorAll('.mobile-tab-btn');
      const cards = document.querySelectorAll('.valuation-card');
      tabButtons.forEach((btn) => {{
        btn.addEventListener('click', () => {{
          const target = btn.getAttribute('data-target');
          tabButtons.forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          cards.forEach((card) => {{
            const key = card.getAttribute('data-table-key');
            card.classList.toggle('mobile-hidden', !(target === 'all' || key === target));
          }});
        }});
      }});
    }})();
  </script>
</body>
</html>
"""
        components.html(mobile_dual_pe_html, height=445, scrolling=False)
        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：{src_label}　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a>{csv_note_html}</div>',
            unsafe_allow_html=True,
        )
        return

    main_left, main_right = st.columns([1.15, 1.0])

    with main_left:
        rolling_pe_html = f"""
        <style>
          .rpe-wrap {{
            background-color: #f8fafc; border: 1px solid #94a3b8; border-radius: 6px;
            padding: 5px 8px; font-family: 'Microsoft JhengHei', Arial, sans-serif;
            color: #0f172a; margin-bottom: 4px;
          }}
          .rpe-title {{
            font-size: 16px; font-weight: 900; color: #0e7490; margin-bottom: 4px;
            letter-spacing: 0.4px; display: flex; justify-content: space-between; align-items: center;
          }}
          .rpe-title span {{ color: #ec4899; }}
          .rpe-badge {{ font-size: 11.5px; font-weight: 800; padding: 1px 7px; border-radius: 4px; color: #ffffff; background-color: {tier_info["color"]}; }}
          .rpe-tbl {{ width: 100%; border-collapse: collapse; text-align: center; table-layout: fixed; font-size: 12.5px; font-weight: 700; }}
          .rpe-tbl td {{ border: 1px solid #cbd5e1; padding: 3px 3px; line-height: 1.2; white-space: nowrap; }}
          .rpe-top-lbl {{ background-color: #ffffff; color: #1e293b; }}
          .rpe-top-val {{ background-color: #ffffff; color: #0369a1; font-weight: 800; }}
          .rpe-hi-yellow {{ background-color: #ffff00 !important; color: #000000 !important; font-weight: 900 !important; }}
          .rpe-peach {{ background-color: #fde8d7; color: #7c2d12; }}
          .rpe-white {{ background-color: #ffffff; color: #0f172a; font-size: 13.5px; font-weight: 800; }}
          .fubon-src-box {{
            display: block; width: 100%; box-sizing: border-box; background-color: #0f172a;
            border: 1px solid #334155; border-radius: 6px; padding: 8px 12px; margin: 6px 0 8px 0;
            font-family: 'Microsoft JhengHei', Arial, sans-serif; font-size: 13px; color: #e2e8f0; line-height: 1.5; clear: both;
          }}
          .fubon-src-box a {{ color: #38bdf8; font-weight: 700; text-decoration: underline; word-break: break-all; }}
          .fubon-src-box a:hover {{ color: #7dd3fc; }}
        </style>
        <div class="rpe-wrap">
          <div class="rpe-title">
            <div>近4季EPS*<span>滾動式</span>本益比(已知)</div>
            <div class="rpe-badge">{tier_info["tier"]}｜距便宜 {gap_str}</div>
          </div>
          <table class="rpe-tbl">
            <tr><td class="rpe-top-lbl">股票</td><td class="rpe-top-val">[{stock_id}] {stock_name}</td><td class="rpe-top-lbl">收盤價</td><td class="rpe-top-val">{close_disp}</td><td class="rpe-top-lbl">日期 {base_date_str}</td></tr>
            <tr><td class="rpe-hi-yellow">{latest_q_label}</td><td class="rpe-top-lbl">近4季EPS</td><td class="rpe-hi-yellow">{eps4q_disp}</td><td class="rpe-top-lbl">殖利率</td><td class="rpe-top-val">{yield_disp}</td></tr>
            <tr><td class="rpe-peach">0.618*</td><td class="rpe-peach">0.8*</td><td class="rpe-peach">近60日</td><td class="rpe-peach">1.2*</td><td class="rpe-peach">1.382*</td></tr>
            <tr><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td></tr>
            <tr><td class="rpe-white">{pe_cells[0]}</td><td class="rpe-white">{pe_cells[1]}</td><td class="rpe-hi-yellow">{pe_cells[2]}</td><td class="rpe-white">{pe_cells[3]}</td><td class="rpe-white">{pe_cells[4]}</td></tr>
            <tr><td class="rpe-peach">特價</td><td class="rpe-peach">便宜</td><td class="rpe-peach">合理</td><td class="rpe-peach">昂貴</td><td class="rpe-peach">瘋狂</td></tr>
            <tr><td class="rpe-white">{pr_cells[0]}</td><td class="rpe-white">{pr_cells[1]}</td><td class="rpe-white">{pr_cells[2]}</td><td class="rpe-white">{pr_cells[3]}</td><td class="rpe-white">{pr_cells[4]}</td></tr>
          </table>
        </div>
        """
        roe_est_pe_html = f"""
        <div class="rpe-wrap">
          <div class="rpe-title">
            <div>股東權益ROE<span>滾動式</span>預估EPS(下季)</div>
            <div class="rpe-badge" style="background-color: {r_tier_info["color"]};">{r_tier_info["tier"]}｜距便宜 {r_gap_str}</div>
          </div>
          <table class="rpe-tbl">
            <tr><td class="rpe-top-lbl">股票</td><td class="rpe-top-val">[{stock_id}] {stock_name}</td><td class="rpe-top-lbl">收盤價</td><td class="rpe-top-val">{close_disp}</td><td class="rpe-top-lbl">日期 {base_date_str}</td></tr>
            <tr><td class="rpe-hi-yellow">{latest_q_label}</td><td class="rpe-top-lbl">預估未來EPS</td><td class="rpe-hi-yellow">{est_future_eps_card_disp}</td><td class="rpe-top-lbl">殖利率</td><td class="rpe-top-val">{yield_disp}</td></tr>
            <tr><td class="rpe-peach">0.618*</td><td class="rpe-peach">0.8*</td><td class="rpe-peach">近60日</td><td class="rpe-peach">1.2*</td><td class="rpe-peach">1.382*</td></tr>
            <tr><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td><td class="rpe-peach">平均本益比</td></tr>
            <tr><td class="rpe-white">{pe_cells[0]}</td><td class="rpe-white">{pe_cells[1]}</td><td class="rpe-hi-yellow">{pe_cells[2]}</td><td class="rpe-white">{pe_cells[3]}</td><td class="rpe-white">{pe_cells[4]}</td></tr>
            <tr><td class="rpe-peach">特價</td><td class="rpe-peach">便宜</td><td class="rpe-peach">合理</td><td class="rpe-peach">昂貴</td><td class="rpe-peach">瘋狂</td></tr>
            <tr><td class="rpe-white">{r_pr_cells[0]}</td><td class="rpe-white">{r_pr_cells[1]}</td><td class="rpe-white">{r_pr_cells[2]}</td><td class="rpe-white">{r_pr_cells[3]}</td><td class="rpe-white">{r_pr_cells[4]}</td></tr>
          </table>
        </div>
        """
        dual_pe_c1, dual_pe_c2 = st.columns(2)
        with dual_pe_c1:
            st.markdown(rolling_pe_html, unsafe_allow_html=True)
        with dual_pe_c2:
            st.markdown(roe_est_pe_html, unsafe_allow_html=True)

        st.markdown(
            f'<div class="fubon-src-box">🔗 資料來源：{src_label}　<a href="{fubon_url}" target="_blank" rel="noopener noreferrer">{fubon_url}</a>{csv_note_html}</div>',
            unsafe_allow_html=True,
        )

        q_vals_show = zcq_data.get("eps") if zcq_data.get("eps") else fb_q_vals
        q_lbls_show = zcq_data.get("periods") if zcq_data.get("periods") else fb_q_labels
        if q_vals_show:
            tail_n = min(6, len(q_vals_show))
            show_v = list(reversed(q_vals_show[-tail_n:]))
            show_l = (
                list(reversed(q_lbls_show[-tail_n:]))
                if q_lbls_show and len(q_lbls_show) >= tail_n
                else [f"近第{i+1}季" for i in range(tail_n)]
            )
            q_df = pd.DataFrame([dict(zip(show_l, [f"{v:.2f}" if v is not None else "--" for v in show_v]))])
            q_df["近4季合計"] = eps4q_disp
            with st.expander(f"📋 展開查看近4季單季 EPS 明細（合計：{eps4q_disp}）", expanded=False):
                st.dataframe(q_df, use_container_width=True, hide_index=True)

        q_top_default = [_p8[i] if i < len(_p8) else fallback_q for i, fallback_q in enumerate(["2026.2Q", "2026.1Q", "2025.4Q", "2025.3Q"])]
        q_bot_default = [_p8[4 + i] if (4 + i) < len(_p8) else fallback_q for i, fallback_q in enumerate(["2025.2Q", "2025.1Q", "2024.4Q", "2024.3Q"])]
        eq_top_default = [int(round(_eq8[i])) for i in range(4)]
        eq_bot_default = [int(round(_eq8[4 + i])) for i in range(4)]
        ni_top_default = [int(round(_ni8[i])) for i in range(4)]
        ni_bot_default = [int(round(_ni8[4 + i])) for i in range(4)]

        roe_rows_calc = []
        for idx_r in range(5):
            if idx_r + 3 < 8:
                q_lbl = _p8[idx_r] if idx_r < len(_p8) else f"近第{idx_r+1}季"
                s_ni4 = int(round(sum(_ni8[idx_r : idx_r + 4])))
                avg_eq4 = sum(_eq8[idx_r : idx_r + 4]) / 4.0
                r_pct = round((s_ni4 / avg_eq4) * 100.0, 2) if avg_eq4 != 0 else 0.0
                roe_rows_calc.append((q_lbl, s_ni4, int(round(avg_eq4)), r_pct))

        roe_trs_html = "".join(
            f"<tr><td class='f2-q-cell'>{rq}</td><td class='f2-num-cell'>{s_ni:,}</td>"
            f"<td class='f2-num-cell'>{a_eq:,}</td><td class='f2-roe-red'>{r_pct:.2f}</td></tr>"
            for rq, s_ni, a_eq, r_pct in roe_rows_calc
        )

        div_vals_5y = [
            f"{_trunc_2dec(_clean_num_fubon(_dmap[y])):.2f}" if (y in _dmap and _dmap[y] is not None) else "--"
            for y in yr_cols
        ]

        eps_vals_5y, eps_nums_5y = [], []
        for idx_y, y_str in enumerate(yr_cols):
            if y_str in _eymap:
                e_val = float(_eymap[y_str])
                eps_nums_5y.append(e_val)
                eps_vals_5y.append(f"{e_val:.2f}")
            elif idx_y < len(_epsy) and not _eyyears and _csv_val is None:
                e_val = _clean_num_fubon(_epsy[idx_y])
                eps_nums_5y.append(e_val)
                eps_vals_5y.append(f"{e_val:.2f}")
            else:
                eps_nums_5y.append(None)
                eps_vals_5y.append("--")

        payout_nums, payout_cells = [], []
        for y_idx in range(5):
            d_raw = _dmap.get(yr_cols[y_idx])
            e_num = eps_nums_5y[y_idx]
            if d_raw is not None and e_num is not None and e_num > 0:
                d_num = _trunc_2dec(_clean_num_fubon(d_raw)) or 0.0
                p_val = round((d_num / e_num) * 100.0, 2)
                payout_nums.append(p_val)
                payout_cells.append(f"{p_val:.2f}%")
            else:
                payout_cells.append("--")
        avg_payout_5y = f"{(sum(payout_nums) / len(payout_nums)):.2f}%" if payout_nums else "--"

        valid_eps_pair = [v for v in eps_nums_5y if v is not None]
        if len(valid_eps_pair) >= 2 and valid_eps_pair[1] != 0:
            eps_growth_raw = round(((valid_eps_pair[0] - valid_eps_pair[1]) / abs(valid_eps_pair[1])) * 100.0, 2)
            eps_growth_num = cap_growth_rate_30(eps_growth_raw, cap=30.0)
            eps_growth_disp = f"{eps_growth_num:.2f}%*" if eps_growth_raw > 30.0 else f"{eps_growth_num:.2f}%"
        else:
            eps_growth_num = 0.0
            eps_growth_disp = "--"

        eps_4q_curr = float(eps_4q_num) if (eps_4q_num is not None and eps_4q_num > 0) else (valid_eps_pair[0] if valid_eps_pair else 0.0)
        est_future_eps_val = round(eps_4q_curr * (1.0 + eps_growth_num / 100.0), 2) if eps_4q_curr > 0 else None
        est_future_eps_disp = f"{est_future_eps_val:.2f}" if est_future_eps_val is not None else "--"

        if eps_growth_num >= 20.0:
            eval_text, eval_cls = "成長型企業", "f2-eval-pass"
        elif eps_growth_num >= 10.0:
            eval_text, eval_cls = "成熟型企業", "f2-eval-pass"
        else:
            eval_text, eval_cls = "未達標準", "f2-eval-fail"

        fig1_roe_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background-color: #ffffff; font-family: 'Microsoft JhengHei', 'PMingLiU', Arial, sans-serif; color: #111827; padding: 2px; }}
  .f2-master-wrap {{ width: 100%; border: 2px solid #60a5fa; background-color: #ffffff; }}
  .f2-tbl {{ width: 100%; border-collapse: collapse; table-layout: fixed; text-align: center; }}
  .f2-tbl td, .f2-tbl th {{ border: 1px solid #93c5fd; padding: 2px 3px; vertical-align: middle; line-height: 1.12; }}
  .f2-banner-left {{ background-color: #e0f2fe; color: #0f172a; font-size: 12.5px; font-weight: 900; }}
  .f2-banner-right {{ background-color: #f0f9ff; color: #1d4ed8; font-size: 13px; font-weight: 900; text-decoration: underline; letter-spacing: 1px; }}
  .f2-row-hdr {{ background-color: #f8fafc; color: #0f172a; font-size: 11px; font-weight: 900; }}
  .f2-q-hdr {{ background-color: #f1f5f9; color: #334155; font-size: 11px; font-weight: 800; }}
  .f2-blue-val {{ background-color: #ffffff; color: #0284c7; font-size: 12px; font-weight: 800; }}
  .roe-bar-flex {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
  .roe-video-link {{
    color: #dc2626; text-decoration: none; font-size: 11px; font-weight: 800;
    background-color: #fef2f2; border: 1px solid #fca5a5; border-radius: 4px; padding: 1px 6px;
  }}
  .roe-video-link:hover {{ background-color: #fee2e2; }}
  .roe-guide-details {{ position: relative; display: inline-block; }}
  .roe-guide-summary {{
    list-style: none; cursor: pointer; background-color: #e0f2fe; color: #0369a1;
    border: 1px solid #60a5fa; border-radius: 4px; padding: 1px 6px; font-size: 10.5px; font-weight: 800; line-height: 1.2; user-select: none;
  }}
  .roe-guide-summary::-webkit-details-marker {{ display: none; }}
  .roe-guide-summary:hover {{ background-color: #bae6fd; }}
  .roe-guide-panel {{
    margin-top: 4px; background-color: #0f172a; color: #f8fafc; border: 1px solid #60a5fa;
    border-radius: 5px; padding: 6px 8px; font-size: 10.5px; font-weight: 500; line-height: 1.38; text-align: left;
  }}
  .roe-guide-item {{ margin-bottom: 3px; }}
  .roe-guide-item:last-child {{ margin-bottom: 0; }}
  .roe-guide-num {{ color: #38bdf8; font-weight: 800; margin-right: 2px; }}
  .roe-guide-k {{ color: #fde047; font-weight: 800; }}
  .roe-guide-v {{ color: #f1f5f9; }}
  .f2-roe-bar {{
    background-color: #ffffff; color: #0f172a; font-size: 12px; font-weight: 900; text-align: left;
    padding: 2px 8px; line-height: 1.15; border-top: 2px solid #60a5fa; border-bottom: 1px solid #93c5fd;
  }}
  .f2-bottom-grid {{ display: grid; grid-template-columns: 42% 58%; width: 100%; }}
  @media (max-width: 820px) {{ .f2-bottom-grid {{ grid-template-columns: 1fr; }} }}
  .f2-sub-hdr-sm {{ background-color: #eff6ff; color: #334155; font-size: 10px; font-weight: 800; }}
  .f2-sub-hdr-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 11px; font-weight: 900; }}
  .f2-q-cell {{ background-color: #f8fafc; color: #0f172a; font-size: 11px; font-weight: 900; }}
  .f2-num-cell {{ background-color: #ffffff; color: #1e293b; font-size: 11px; font-weight: 700; }}
  .f2-roe-red {{ background-color: #ffffff; color: #dc2626; font-size: 12px; font-weight: 900; }}
  .f2-yr-hdr {{ background-color: #eff6ff; color: #0f172a; font-size: 10.5px; font-weight: 800; }}
  .f2-link-blue {{ background-color: #eff6ff; color: #1d4ed8; font-size: 11px; font-weight: 900; text-decoration: underline; }}
  .f2-banner-right a, .f2-link-blue a {{ color: #1d4ed8; text-decoration: underline; font-weight: 900; }}
  .f2-banner-right a:hover, .f2-link-blue a:hover {{ color: #0e7490; }}
  .f2-muted-lbl {{ background-color: #f8fafc; color: #475569; font-size: 10.5px; font-weight: 800; }}
  .f2-dark-val {{ background-color: #ffffff; color: #0f172a; font-size: 11.5px; font-weight: 900; }}
  .f2-cyan-box {{ background-color: #a5f3fc; color: #0e7490; font-size: 10.5px; font-weight: 900; }}
  .f2-est-blue {{ background-color: #ffffff; color: #0284c7; font-size: 12px; font-weight: 900; }}
  .f2-beige-box {{ background-color: #fef3c7; color: #334155; font-size: 10.5px; font-weight: 800; }}
  .f2-eval-fail {{ background-color: #ffffff; color: #dc2626; font-size: 11px; font-weight: 900; }}
  .f2-eval-pass {{ background-color: #dcfce7; color: #15803d; font-size: 11px; font-weight: 900; }}
</style>
</head>
<body>
  <div class="f2-master-wrap">
    <table class="f2-tbl">
      <tr>
        <td class="f2-banner-left" style="width:24%;">母公司股東權益合計</td>
        <td class="f2-banner-right" colspan="4" style="width:76%;"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcp.djhtm?a={stock_id}&b=1&c=Q" target="_blank" rel="noopener noreferrer">資產負債簡表</a></td>
      </tr>
      <tr><td class="f2-row-hdr">項目 / 季度</td><td class="f2-q-hdr">{q_top_default[0]}</td><td class="f2-q-hdr">{q_top_default[1]}</td><td class="f2-q-hdr">{q_top_default[2]}</td><td class="f2-q-hdr">{q_top_default[3]}</td></tr>
      <tr><td class="f2-row-hdr">股東權益 (A)</td><td class="f2-blue-val">{eq_top_default[0]:,}</td><td class="f2-blue-val">{eq_top_default[1]:,}</td><td class="f2-blue-val">{eq_top_default[2]:,}</td><td class="f2-blue-val">{eq_top_default[3]:,}</td></tr>
      <tr><td class="f2-row-hdr">項目 / 季度</td><td class="f2-q-hdr">{q_bot_default[0]}</td><td class="f2-q-hdr">{q_bot_default[1]}</td><td class="f2-q-hdr">{q_bot_default[2]}</td><td class="f2-q-hdr">{q_bot_default[3]}</td></tr>
      <tr><td class="f2-row-hdr">股東權益 (A)</td><td class="f2-blue-val">{eq_bot_default[0]:,}</td><td class="f2-blue-val">{eq_bot_default[1]:,}</td><td class="f2-blue-val">{eq_bot_default[2]:,}</td><td class="f2-blue-val">{eq_bot_default[3]:,}</td></tr>
      <tr>
        <td class="f2-banner-left">歸屬母公司淨利（損）</td>
        <td class="f2-banner-right" colspan="4"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq.djhtm?a={stock_id}&b=Q" target="_blank" rel="noopener noreferrer">綜合損益表季表</a></td>
      </tr>
      <tr><td class="f2-row-hdr">項目 / 季度</td><td class="f2-q-hdr">{q_top_default[0]}</td><td class="f2-q-hdr">{q_top_default[1]}</td><td class="f2-q-hdr">{q_top_default[2]}</td><td class="f2-q-hdr">{q_top_default[3]}</td></tr>
      <tr><td class="f2-row-hdr">單季淨利 (B)</td><td class="f2-blue-val">{ni_top_default[0]:,}</td><td class="f2-blue-val">{ni_top_default[1]:,}</td><td class="f2-blue-val">{ni_top_default[2]:,}</td><td class="f2-blue-val">{ni_top_default[3]:,}</td></tr>
      <tr><td class="f2-row-hdr">項目 / 季度</td><td class="f2-q-hdr">{q_bot_default[0]}</td><td class="f2-q-hdr">{q_bot_default[1]}</td><td class="f2-q-hdr">{q_bot_default[2]}</td><td class="f2-q-hdr">{q_bot_default[3]}</td></tr>
      <tr><td class="f2-row-hdr">單季淨利 (B)</td><td class="f2-blue-val">{ni_bot_default[0]:,}</td><td class="f2-blue-val">{ni_bot_default[1]:,}</td><td class="f2-blue-val">{ni_bot_default[2]:,}</td><td class="f2-blue-val">{ni_bot_default[3]:,}</td></tr>
    </table>
    <div class="f2-roe-bar roe-bar-flex">
      <span>【ROE試算區】</span>
      <a href="https://www.youtube.com/watch?v=hy6eHihqUac" target="_blank" rel="noopener noreferrer" class="roe-video-link">🎬 影片教學指導</a>
      <details class="roe-guide-details">
        <summary class="roe-guide-summary">📖 公式與指標說明（13項）</summary>
        <div class="roe-guide-panel">
          <div class="roe-guide-item"><span class="roe-guide-num">1.</span><span class="roe-guide-k">股東權益 (A)：</span><span class="roe-guide-v">資產負債簡表各季母公司股東權益合計原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">2.</span><span class="roe-guide-k">單季淨利 (B)：</span><span class="roe-guide-v">綜合損益表季表各季歸屬母公司淨利（損）原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">3.</span><span class="roe-guide-k">近四季單季淨利合計（分子）：</span><span class="roe-guide-v">目標季起算連續 4 季「單季淨利 (B)」加總。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">4.</span><span class="roe-guide-k">近四季平均股東權益（分母）：</span><span class="roe-guide-v">同期連續 4 季「股東權益 (A)」加總 ÷ 4。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">5.</span><span class="roe-guide-k">近四季 ROE：</span><span class="roe-guide-v">(分子 ÷ 分母) × 100%（取至小數點後兩位）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">6.</span><span class="roe-guide-k">股息：</span><span class="roe-guide-v">各年度合計現金股利原始數值。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">7.</span><span class="roe-guide-k">查年度 EPS（稀釋）：</span><span class="roe-guide-v">各年度稀釋 EPS；納入可轉債、員工認股權等潛在股本稀釋影響，較基本 EPS 保守（無潛在股本時多與基本 EPS 相同）；點擊可跳轉連結。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">8.</span><span class="roe-guide-k">盈餘分配率：</span><span class="roe-guide-v">(股息 ÷ 年度 EPS) × 100%（EPS 為負值或 0 通常不計或顯示 `--`）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">9.</span><span class="roe-guide-k">盈餘成長率：</span><span class="roe-guide-v">(最新年度 EPS - 前一年度 EPS) ÷ |前一年度 EPS| × 100%；若算到 150% 等高成長，依規則超過 30% 則以 30% 上限計算（顯示 * 標記）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">10.</span><span class="roe-guide-k">近4季 EPS：</span><span class="roe-guide-v">最新連續 4 季單季 EPS 累計或匯入值，作推算基準；點擊可跳轉連結。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">11.</span><span class="roe-guide-k">盈餘分配率 5年平均：</span><span class="roe-guide-v">近 5 年有效盈餘分配率之平均，觀察長期配息水準。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">12.</span><span class="roe-guide-k">預估未來 EPS：</span><span class="roe-guide-v">近4季 EPS × (1 + EPS 成長率)（若成長率已套用 30% 上限，則以 30% 帶入推算）。</span></div>
          <div class="roe-guide-item"><span class="roe-guide-num">13.</span><span class="roe-guide-k">評價：</span><span class="roe-guide-v">依 EPS 成長率分級判斷（成長率計算上限為 30%）：&gt;= 20% 為「成長型企業」，10%～未滿 20% 為「成熟型企業」，其餘為「未達標準」。</span></div>
        </div>
      </details>
    </div>
    <div class="f2-bottom-grid">
      <table class="f2-tbl">
        <tr>
          <td class="f2-q-cell" style="width:22%;">季度</td>
          <td class="f2-sub-hdr-sm" style="width:27%;">近四季單季<br>淨利合計 (分子)</td>
          <td class="f2-sub-hdr-sm" style="width:28%;">近四季平均<br>股東權益 (分母)</td>
          <td class="f2-sub-hdr-blue" style="width:23%;">近四季ROE</td>
        </tr>
        {roe_trs_html}
      </table>
      <table class="f2-tbl">
        <tr>
          <td class="f2-q-cell" style="width:17%;">年度</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[0]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[1]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[2]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[3]}合計<br>股利</td>
          <td class="f2-yr-hdr" style="width:16.6%;">{yr_cols[4]}合計<br>股利</td>
        </tr>
        <tr>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcc/zcc_{stock_id}.djhtm" target="_blank" rel="noopener noreferrer">股息</a></td>
          <td class="f2-dark-val">{div_vals_5y[0]}</td><td class="f2-dark-val">{div_vals_5y[1]}</td>
          <td class="f2-dark-val">{div_vals_5y[2]}</td><td class="f2-dark-val">{div_vals_5y[3]}</td><td class="f2-dark-val">{div_vals_5y[4]}</td>
        </tr>
        <tr>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq0.djhtm?b=Y&a={stock_id}" target="_blank" rel="noopener noreferrer">查年度<br>EPS(稀釋)</a></td>
          <td class="f2-dark-val">{eps_vals_5y[0]}</td><td class="f2-dark-val">{eps_vals_5y[1]}</td>
          <td class="f2-dark-val">{eps_vals_5y[2]}</td><td class="f2-dark-val">{eps_vals_5y[3]}</td><td class="f2-dark-val">{eps_vals_5y[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>分配率</td>
          <td class="f2-dark-val">{payout_cells[0]}</td><td class="f2-dark-val">{payout_cells[1]}</td>
          <td class="f2-dark-val">{payout_cells[2]}</td><td class="f2-dark-val">{payout_cells[3]}</td><td class="f2-dark-val">{payout_cells[4]}</td>
        </tr>
        <tr>
          <td class="f2-muted-lbl">盈餘<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_disp}</td>
          <td class="f2-link-blue"><a href="https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{stock_id}.djhtm" target="_blank" rel="noopener noreferrer">近4季<br>EPS</a></td>
          <td class="f2-dark-val">{eps4q_disp}</td>
          <td class="f2-muted-lbl">盈餘分配率<br>5年平均</td>
          <td class="f2-dark-val">{avg_payout_5y}</td>
        </tr>
        <tr>
          <td class="f2-cyan-box">預估未來<br>EPS</td>
          <td class="f2-est-blue">{est_future_eps_disp}</td>
          <td class="f2-beige-box">EPS<br>成長率</td>
          <td class="f2-dark-val">{eps_growth_disp}</td>
          <td class="f2-cyan-box">評價</td>
          <td class="{eval_cls}">{eval_text}</td>
        </tr>
      </table>
    </div>
  </div>
</body>
</html>
"""
        components.html(fig1_roe_html, height=380, scrolling=True)

    with main_right:
        st.markdown(
            f'<p class="sub-header-14" style="margin-top:0px !important;">📊 擴充分析區（富邦單季財報）｜ [{stock_id}] {stock_name}</p>',
            unsafe_allow_html=True,
        )
        raw_p = zcq_data.get("periods") or []
        if raw_p:
            show_cnt = min(6, len(raw_p))
            quarters = raw_p[-show_cnt:]
            gm_vals = _series_with_fallback((zcq_data.get("gm_pct") or [])[-show_cnt:], [15.2, 16.5, 18.0, 17.2, 19.1, 20.0][-show_cnt:])
            om_vals = _series_with_fallback((zcq_data.get("om_pct") or [])[-show_cnt:], [8.1, 9.0, 10.5, 9.8, 11.2, 12.0][-show_cnt:])
            rev_vals = _series_with_fallback((zcq_data.get("rev_m") or [])[-show_cnt:], [12500, 13200, 14100, 13800, 15000, 15800][-show_cnt:])
            eps_vals = _series_with_fallback((zcq_data.get("eps") or [])[-show_cnt:], [0.85, 0.92, 1.15, 1.02, 1.30, 1.45][-show_cnt:])
        else:
            quarters = ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1"]
            gm_vals = [15.2, 16.5, 18.0, 17.2, 19.1]
            om_vals = [8.1, 9.0, 10.5, 9.8, 11.2]
            rev_vals = [12500, 13200, 14100, 13800, 15000]
            eps_vals = [0.85, 0.92, 1.15, 1.02, 1.30]

        rev_qoq = [
            0.0 if (idx_r == 0 or rev_vals[idx_r - 1] == 0)
            else round(((rv - rev_vals[idx_r - 1]) / abs(rev_vals[idx_r - 1])) * 100.0, 2)
            for idx_r, rv in enumerate(rev_vals)
        ]

        data_sets = [
            {"title": "毛利率與營業利益率 (%)", "val1": gm_vals, "lbl1": "毛利率%", "val2": om_vals, "lbl2": "營益率%"},
            {"title": "單季營業收入（百萬）與季增率 (%)", "val1": rev_vals, "lbl1": "單季營收(百萬)", "val2": rev_qoq, "lbl2": "季增率%"},
            {"title": "單季每股盈餘 (EPS)", "val1": eps_vals, "lbl1": "單季EPS", "val2": [], "lbl2": ""},
        ]
        plt.style.use("dark_background")
        for ds in data_sets:
            fig, ax = plt.subplots(figsize=(4.2, 1.55))
            ax.plot(quarters, ds["val1"], marker="o", markersize=3, color="#00FF66", linewidth=1.3, label=ds["lbl1"])
            if ds["val2"]:
                ax.plot(quarters, ds["val2"], marker="s", markersize=3, color="#00FFFF", linewidth=1.3, label=ds["lbl2"])
            ax.set_title(f"[{stock_id}] {ds['title']}", color="white", fontsize=8.5, fontweight="bold")
            ax.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
            ax.grid(True, linestyle=":", color="#555555", alpha=0.5)
            fig.tight_layout(pad=0.25)
            with st.expander(f"📊 {ds['title']}", expanded=False):
                st.pyplot(fig, use_container_width=True)
            plt.close(fig)

        yr_asc = list(reversed(yr_cols))
        div_asc_vals, payout_asc_vals, diluted_eps_asc_vals = [], [], []
        for y_code in yr_asc:
            d_raw_v = _dmap.get(y_code)
            d_num_v = _trunc_2dec(_clean_num_fubon(d_raw_v)) if d_raw_v is not None else None
            div_asc_vals.append(float(d_num_v) if d_num_v is not None else 0.0)

            e_raw_v = _eymap.get(y_code)
            e_num_v = float(e_raw_v) if e_raw_v is not None else None
            diluted_eps_asc_vals.append(e_num_v if e_num_v is not None else np.nan)

            if d_num_v is not None and e_num_v is not None and e_num_v > 0:
                payout_asc_vals.append(round((d_num_v / e_num_v) * 100.0, 2))
            else:
                payout_asc_vals.append(np.nan)

        roe_asc_list = [(rq, float(r_pct)) for rq, _, _, r_pct in reversed(roe_rows_calc)]
        roe_q_labels = [x[0] for x in roe_asc_list] if roe_asc_list else quarters[-5:]
        roe_q_values = [x[1] for x in roe_asc_list] if roe_asc_list else [0.0] * len(roe_q_labels)

        fig2_div, ax2_div = plt.subplots(figsize=(4.2, 1.65))
        bars_div = ax2_div.bar(yr_asc, div_asc_vals, width=0.45, color="#38BDF8", alpha=0.88, label="股息(元)")
        for b_rect, dv in zip(bars_div, div_asc_vals):
            ax2_div.annotate(f"{dv:.2f}", (b_rect.get_x() + b_rect.get_width() / 2.0, b_rect.get_height()),
                             textcoords="offset points", xytext=(0, 3), ha="center", fontsize=6.8, color="#7DD3FC")
        ax2_pay = ax2_div.twinx()
        ax2_pay.plot(yr_asc, payout_asc_vals, marker="o", markersize=3.5, color="#FACC15", linewidth=1.35, label="盈餘分配率(%)")
        for xi, pv in enumerate(payout_asc_vals):
            if np.isfinite(pv):
                ax2_pay.annotate(f"{pv:.1f}%", (xi, pv), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=6.8, color="#FDE047")
        ax2_div.set_title(f"[{stock_id}] 圖1. 股息 + 盈餘分配率", color="white", fontsize=8.5, fontweight="bold")
        ax2_div.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax2_pay.tick_params(axis="y", labelsize=7.0, colors="#FDE047")
        ax2_div.grid(True, linestyle=":", color="#555555", alpha=0.5)
        h1, l1 = ax2_div.get_legend_handles_labels()
        h2, l2 = ax2_pay.get_legend_handles_labels()
        ax2_div.legend(h1 + h2, l1 + l2, loc="best", fontsize=6.5, facecolor="#111111", edgecolor="#444444")
        fig2_div.tight_layout(pad=0.25)
        with st.expander("📊 圖1. 股息 + 盈餘分配率", expanded=False):
            st.pyplot(fig2_div, use_container_width=True)
        plt.close(fig2_div)

        fig3_eps, ax3_eps = plt.subplots(figsize=(4.2, 1.65))
        d_eps_x = [str(y) for y in yr_asc]
        d_eps_y = [float(v) if np.isfinite(v) else np.nan for v in diluted_eps_asc_vals]
        if any(np.isfinite(v) for v in d_eps_y):
            ax3_eps.plot(d_eps_x, d_eps_y, marker="s", markersize=3.5, linestyle="--", color="#FF66CC", linewidth=1.35, label="年度稀釋EPS")
            for xi, dv in enumerate(d_eps_y):
                if np.isfinite(dv):
                    ax3_eps.annotate(f"{dv:.2f}", (xi, dv), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=6.6, color="#FF66CC")
        ax3_eps.set_title(f"[{stock_id}] 圖2. 年度稀釋EPS 曲線圖", color="white", fontsize=8.5, fontweight="bold")
        ax3_eps.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax3_eps.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax3_eps.legend(loc="best", fontsize=6.8, facecolor="#111111", edgecolor="#444444")
        fig3_eps.tight_layout(pad=0.25)
        with st.expander("📊 圖2. 年度稀釋EPS 曲線圖", expanded=False):
            st.pyplot(fig3_eps, use_container_width=True)
        plt.close(fig3_eps)

        fig4_roe, ax4_roe = plt.subplots(figsize=(4.2, 1.65))
        ax4_roe.plot(roe_q_labels, roe_q_values, marker="o", markersize=3.8, color="#FF4444", linewidth=1.45, label="近四季ROE(%)")
        for xi, rv_roe in enumerate(roe_q_values):
            ax4_roe.annotate(f"{rv_roe:.2f}%", (xi, rv_roe), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=7.0, color="#FF8888")
        ax4_roe.set_title(f"[{stock_id}] 圖3. 近4季 ROE 曲線圖", color="white", fontsize=8.5, fontweight="bold")
        ax4_roe.tick_params(axis="both", labelsize=7.0, colors="#FFFFFF")
        ax4_roe.grid(True, linestyle=":", color="#555555", alpha=0.5)
        ax4_roe.legend(loc="best", fontsize=6.8, facecolor="#111111", edgecolor="#444444")
        fig4_roe.tight_layout(pad=0.25)
        with st.expander("📊 圖3. 近4季 ROE 曲線圖", expanded=False):
            st.pyplot(fig4_roe, use_container_width=True)
        plt.close(fig4_roe)


def _parse_eps_from_rows(rows_cells):
    quarter_headers = []
    for r_i in range(min(6, len(rows_cells))):
        row_vals = [str(v).strip() for v in rows_cells[r_i]]
        if any(("期別" in v) or ("Q" in v) or ("季" in v) for v in row_vals):
            quarter_headers = [v for v in row_vals[1:] if v and v != "期別"][:4]
            break

    for r_i in range(len(rows_cells)):
        row_vals = [str(v).strip() for v in rows_cells[r_i]]
        if not row_vals:
            continue
        row_name = row_vals[0].replace("\u3000", "").strip()
        if any(k in row_name for k in ["基本每股盈餘", "每股盈餘", "EPS"]):
            vals, headers_matched = [], []
            for c_i in range(1, min(5, len(row_vals))):
                v_num = _parse_pos_float(row_vals[c_i])
                if v_num is not None:
                    vals.append(float(v_num))
                    if c_i - 1 < len(quarter_headers):
                        headers_matched.append(quarter_headers[c_i - 1])
            if vals:
                q_lbls = headers_matched if len(headers_matched) == len(vals) else quarter_headers[: len(vals)]
                return round(sum(vals[:4]), 2), round(vals[0], 2), q_lbls[:4], vals[:4]
    return None, None, [], []


@st.cache_data(ttl=900)
def _fetch_fubon_4q_eps(stock_id):
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return None, None, [], []

    url = f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zcq/zcq_{clean_id}.djhtm"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://fubon-ebrokerdj.fbs.com.tw/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8, context=_build_ssl_context()) as resp:
            html_txt = resp.read().decode("big5", errors="ignore")

        try:
            tables = pd.read_html(StringIO(html_txt))
            for tbl in tables:
                if tbl is None or tbl.empty or tbl.shape[1] < 2:
                    continue
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(tbl.astype(str).values.tolist())
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals
        except Exception:
            pass

        soup = BeautifulSoup(html_txt, "html.parser")
        div_rows = soup.select("div.table-row")
        if div_rows:
            rows_cells = [[sp.get_text(" ", strip=True) for sp in dr.select("span.table-cell")] for dr in div_rows]
            rows_cells = [r for r in rows_cells if r]
            if rows_cells:
                eps_4q_sum, latest_q_eps, q_lbls, q_vals = _parse_eps_from_rows(rows_cells)
                if eps_4q_sum is not None:
                    return eps_4q_sum, latest_q_eps, q_lbls, q_vals
    except Exception as e:
        print(f"富邦近4季EPS抓取失敗 ({clean_id}): {e}")
    return None, None, [], []


@st.cache_data(ttl=1800)
def fetch_stock_fundamentals(stock_id):
    result = {
        "pe_str": "--", "eps_str": "--", "eps_4q_str": "--", "yield_str": "--",
        "q_eps_dates": [], "q_eps_vals": [], "eps_4q_dates": [], "eps_4q_vals": [],
        "cash_div_dates": [], "cash_div_vals": [], "latest_cash_div": None,
    }
    clean_id = str(stock_id).strip().replace(".0", "")
    if not clean_id or clean_id == "99991":
        return result

    base_code = clean_id.zfill(4) if clean_id.isdigit() else clean_id
    tickers = list(dict.fromkeys(f"{cand}{suf}" for cand in [clean_id, base_code] for suf in [".TW", ".TWO"]))

    info, last_price, q_inc, a_inc, divs = {}, None, None, None, None
    for tk in tickers:
        try:
            t = yf.Ticker(tk)
            try:
                tmp_info = t.info or {}
            except Exception:
                tmp_info = {}
            tmp_price = tmp_info.get("regularMarketPrice") or tmp_info.get("currentPrice") or tmp_info.get("previousClose")
            try:
                tmp_q_inc = t.quarterly_income_stmt
            except Exception:
                tmp_q_inc = None
            try:
                tmp_a_inc = t.income_stmt
            except Exception:
                tmp_a_inc = None
            try:
                tmp_divs = t.dividends
            except Exception:
                tmp_divs = None

            if tmp_price is None:
                try:
                    h_tmp = t.history(period="5d", interval="1d", auto_adjust=True)
                    if h_tmp is not None and not h_tmp.empty and "Close" in h_tmp.columns:
                        tmp_price = float(h_tmp["Close"].dropna().iloc[-1])
                except Exception:
                    pass

            if bool(tmp_info) or (tmp_q_inc is not None and not tmp_q_inc.empty) or (tmp_divs is not None and len(tmp_divs) > 0) or (tmp_price is not None):
                info, last_price, q_inc, a_inc, divs = tmp_info, tmp_price, tmp_q_inc, tmp_a_inc, tmp_divs
                break
        except Exception:
            continue

    single_eps, eps_4q = None, None
    q_eps_events, eps_4q_events = [], []

    q_row = _extract_eps_row_from_df(q_inc)
    if q_row is not None and not q_row.empty:
        vals = [float(v) for v in q_row.tolist()]
        dt_idx = list(q_row.index)
        single_eps = float(vals[-1])
        eps_4q = float(sum(vals[-4:])) if len(vals) >= 4 else float(sum(vals))
        for i_q, (q_dt, q_val) in enumerate(zip(dt_idx, vals)):
            try:
                eff_dt = (pd.to_datetime(q_dt) + pd.Timedelta(days=45)).strftime("%Y/%m/%d")
            except Exception:
                eff_dt = _norm_y_m_d(q_dt)
            q_eps_events.append((eff_dt, float(q_val)))
            eps_4q_events.append((eff_dt, float(sum(vals[max(0, i_q - 3) : i_q + 1]))))

    if single_eps is None or eps_4q is None:
        a_row = _extract_eps_row_from_df(a_inc)
        if a_row is not None and not a_row.empty:
            a_vals = [float(v) for v in a_row.tolist()]
            a_dt_idx = list(a_row.index)
            if eps_4q is None:
                eps_4q = float(a_vals[-1])
            if single_eps is None:
                single_eps = float(a_vals[-1]) / 4.0
            for a_dt, a_val in zip(a_dt_idx, a_vals):
                try:
                    eff_dt = (pd.to_datetime(a_dt) + pd.Timedelta(days=60)).strftime("%Y/%m/%d")
                except Exception:
                    eff_dt = _norm_y_m_d(a_dt)
                if not eps_4q_events:
                    eps_4q_events.append((eff_dt, float(a_val)))
                if not q_eps_events:
                    q_eps_events.append((eff_dt, float(a_val) / 4.0))

    if single_eps is None:
        for k_eps in ["epsCurrentQuarter", "epsForward", "trailingEps", "epsTrailingTwelveMonths"]:
            v_raw = info.get(k_eps)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    f_v = float(v_raw)
                    single_eps = f_v / 4.0 if k_eps in ["trailingEps", "epsTrailingTwelveMonths"] else f_v
                    break
                except Exception:
                    pass

    if eps_4q is None:
        for k_ttm in ["trailingEps", "epsTrailingTwelveMonths", "forwardEps"]:
            v_raw = info.get(k_ttm)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    eps_4q = float(v_raw)
                    break
                except Exception:
                    pass

    cash_div_events, annual_cash_div = [], None
    if divs is not None and len(divs) > 0:
        try:
            div_s = pd.to_numeric(divs, errors="coerce").dropna()
            if not div_s.empty:
                div_s.index = pd.to_datetime(div_s.index)
                if hasattr(div_s.index, "tz") and div_s.index.tz is not None:
                    div_s.index = div_s.index.tz_convert("Asia/Taipei").tz_localize(None)
                div_s = div_s.sort_index()
                for d_idx in div_s.index:
                    d_norm = pd.to_datetime(d_idx).normalize()
                    win_start = d_norm - pd.Timedelta(days=365)
                    rolling_cash = float(div_s[(div_s.index > win_start) & (div_s.index <= d_idx)].sum())
                    cash_div_events.append((d_norm.strftime("%Y/%m/%d"), rolling_cash))
                if cash_div_events:
                    annual_cash_div = float(cash_div_events[-1][1])
                    if annual_cash_div <= 0:
                        last_div_dt = div_s.index[-1]
                        last_yr_sum = float(div_s[(div_s.index > last_div_dt - pd.Timedelta(days=365)) & (div_s.index <= last_div_dt)].sum())
                        if last_yr_sum > 0:
                            annual_cash_div = last_yr_sum
                            cash_div_events[-1] = (datetime.today().strftime("%Y/%m/%d"), last_yr_sum)
        except Exception:
            pass

    if annual_cash_div is None:
        for k_div in ["dividendRate", "trailingAnnualDividendRate"]:
            v_raw = info.get(k_div)
            if v_raw is not None and pd.notna(v_raw):
                try:
                    annual_cash_div = float(v_raw)
                    break
                except Exception:
                    pass

    if annual_cash_div is None and last_price is not None and float(last_price) > 0:
        raw_yield = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
        if raw_yield is not None and pd.notna(raw_yield):
            try:
                y_f = float(raw_yield)
                annual_cash_div = ((y_f * 100.0 if y_f <= 0.5 else y_f) / 100.0) * float(last_price)
            except Exception:
                pass

    fb_eps_4q, fb_latest_q, fb_q_labels, fb_q_vals = _fetch_fubon_4q_eps(clean_id)
    if fb_eps_4q is not None:
        eps_4q = fb_eps_4q
    if fb_latest_q is not None:
        single_eps = fb_latest_q

    twse_pe, twse_yield = _fetch_twse_pe_yield(clean_id)
    if twse_pe is None or twse_yield is None:
        tpex_pe, tpex_yield = _fetch_tpex_pe_yield(clean_id)
        twse_pe = twse_pe if twse_pe is not None else tpex_pe
        twse_yield = twse_yield if twse_yield is not None else tpex_yield

    if last_price is None or float(last_price) <= 0:
        try:
            hist_df = fetch_raw_history(clean_id, "日線", 5)
            if hist_df:
                last_price = float(hist_df[-1]["close"])
        except Exception:
            pass

    if eps_4q is None and twse_pe is not None and twse_pe > 0 and last_price is not None and float(last_price) > 0:
        eps_4q = float(last_price) / float(twse_pe)
    if single_eps is None and eps_4q is not None:
        single_eps = float(eps_4q) / 4.0
    if annual_cash_div is None and twse_yield is not None and twse_yield >= 0 and last_price is not None and float(last_price) > 0:
        annual_cash_div = (float(twse_yield) / 100.0) * float(last_price)

    today_str = datetime.today().strftime("%Y/%m/%d")
    if single_eps is not None and not q_eps_events:
        q_eps_events.append((today_str, float(single_eps)))
    if eps_4q is not None and not eps_4q_events:
        eps_4q_events.append((today_str, float(eps_4q)))
    if annual_cash_div is not None and not cash_div_events:
        cash_div_events.append((today_str, float(annual_cash_div)))

    pe_val = None
    if last_price is not None and eps_4q is not None and float(eps_4q) > 0:
        pe_val = float(last_price) / float(eps_4q)
    if pe_val is None and twse_pe is not None and twse_pe > 0:
        pe_val = float(twse_pe)
    if pe_val is None:
        for k_pe in ["trailingPE", "forwardPE"]:
            raw_pe = info.get(k_pe)
            if raw_pe is not None and pd.notna(raw_pe) and float(raw_pe) > 0:
                pe_val = float(raw_pe)
                break

    yield_pct = None
    if annual_cash_div is not None and last_price is not None and float(last_price) > 0:
        yield_pct = (float(annual_cash_div) / float(last_price)) * 100.0
    if yield_pct is None and twse_yield is not None and twse_yield >= 0:
        yield_pct = float(twse_yield)
    if yield_pct is None:
        for k_y in ["dividendYield", "trailingAnnualDividendYield"]:
            raw_yield = info.get(k_y)
            if raw_yield is not None and pd.notna(raw_yield):
                y_f = float(raw_yield)
                yield_pct = y_f * 100.0 if y_f <= 0.5 else y_f
                break

    if pe_val is not None:
        result["pe_str"] = f"{pe_val:.2f}倍"
    if single_eps is not None:
        result["eps_str"] = f"{single_eps:.2f}元"
    if eps_4q is not None:
        result["eps_4q_str"] = f"{eps_4q:.2f}元"
    if yield_pct is not None:
        result["yield_str"] = f"{yield_pct:.2f}%"

    q_d, q_v = _build_asof_table(q_eps_events)
    e4_d, e4_v = _build_asof_table(eps_4q_events)
    cd_d, cd_v = _build_asof_table(cash_div_events)

    result.update({
        "q_eps_dates": q_d, "q_eps_vals": q_v,
        "eps_4q_dates": e4_d, "eps_4q_vals": e4_v,
        "cash_div_dates": cd_d, "cash_div_vals": cd_v,
        "latest_cash_div": annual_cash_div,
        "fb_q_labels": fb_q_labels, "fb_q_vals": fb_q_vals,
    })
    return result


def build_bar_fundamental_snap(fund_data, bar_date_str, bar_close_val):
    q_eps_v = _lookup_asof_value(fund_data.get("q_eps_dates", []), fund_data.get("q_eps_vals", []), bar_date_str)
    eps_4q_v = _lookup_asof_value(fund_data.get("eps_4q_dates", []), fund_data.get("eps_4q_vals", []), bar_date_str)
    cash_div_v = _lookup_asof_value(fund_data.get("cash_div_dates", []), fund_data.get("cash_div_vals", []), bar_date_str)
    if cash_div_v is None:
        cash_div_v = fund_data.get("latest_cash_div")

    eps_str = f"{q_eps_v:.2f}元" if q_eps_v is not None else fund_data.get("eps_str", "--")
    eps_4q_str = f"{eps_4q_v:.2f}元" if eps_4q_v is not None else fund_data.get("eps_4q_str", "--")
    denom_eps = eps_4q_v if eps_4q_v is not None else q_eps_v
    pe_str = f"{(float(bar_close_val) / float(denom_eps)):.2f}倍" if (bar_close_val and bar_close_val > 0 and denom_eps and denom_eps > 0) else fund_data.get("pe_str", "--")
    yield_str = f"{(float(cash_div_v) / float(bar_close_val)) * 100.0:.2f}%" if (bar_close_val and bar_close_val > 0 and cash_div_v is not None and float(cash_div_v) >= 0) else fund_data.get("yield_str", "--")

    return {"pe_str": pe_str, "eps_str": eps_str, "eps_4q_str": eps_4q_str, "yield_str": yield_str}


def _compute_qt_series(df_full):
    s_close = df_full["close"].astype(float)
    s_high = df_full["high"].astype(float)
    s_low = df_full["low"].astype(float)
    s_vol = df_full["vol"].astype(float).clip(lower=0.0)

    has_tx = "tx_count" in df_full.columns and pd.to_numeric(df_full["tx_count"], errors="coerce").dropna().gt(0).any()
    if has_tx:
        tx_s = pd.to_numeric(df_full["tx_count"], errors="coerce").replace(0, np.nan)
        qt_raw = s_vol / tx_s.ffill().bfill().clip(lower=1.0)
    else:
        prev_c = s_close.shift(1).fillna(s_close)
        bar_amp = ((s_high - s_low) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        body_chg = ((s_close - prev_c) / prev_c.replace(0, np.nan)).abs().fillna(0.0)
        qt_raw = s_vol * (1.0 + np.clip(bar_amp * 4.0 + body_chg * 3.0, 0.0, 3.0))

    qt_curve = qt_raw.rolling(window=3, min_periods=1).mean().fillna(0.0)
    qt_ma = qt_curve.rolling(window=QT_SMOOTH_WINDOW, min_periods=1).mean().bfill().fillna(0.0)
    qt_ratio = (qt_curve / qt_ma.replace(0.0, np.nan)).replace([np.inf, -np.inf], np.nan).fillna(1.0)

    ma60_ref = df_full.get("ma_60", s_close.rolling(60, min_periods=1).mean().bfill())
    hi60 = s_high.rolling(60, min_periods=1).max().bfill()
    lo60 = s_low.rolling(60, min_periods=1).min().bfill()
    pos_ratio = ((s_close - lo60) / (hi60 - lo60).replace(0.0, np.nan)).fillna(0.5)

    is_high_zone = (s_close >= ma60_ref) & (pos_ratio >= 0.65)
    is_low_zone = (s_close < ma60_ref) | (pos_ratio <= 0.35)
    is_spike = qt_ratio >= QT_SPIKE_RATIO

    qt_labels, qt_colors = [], []
    for spike_f, hi_f, lo_f, r_val in zip(is_spike, is_high_zone, is_low_zone, qt_ratio):
        if spike_f and hi_f:
            qt_labels.append(f"高檔Q/T放大({r_val:.2f}x)→財團大戶可能已溜走")
            qt_colors.append("#00E64D")
        elif spike_f and lo_f:
            qt_labels.append(f"低檔Q/T放大({r_val:.2f}x)→財團大戶可能已進場")
            qt_colors.append("#FF3333")
        elif spike_f:
            qt_labels.append(f"Q/T異常放大({r_val:.2f}x)→留意大單動向")
            qt_colors.append("#FFFF00")
        else:
            qt_labels.append(f"Q/T常態({r_val:.2f}x)")
            qt_colors.append("#00FFFF")

    return qt_curve, qt_ma, qt_ratio, is_spike, qt_labels, qt_colors


def get_continuous_stock_df(stock_id, target_days=250, period_type="日線", pan_offset=0):
    warmup_bars = 260
    fetch_len = target_days + warmup_bars
    raw_records = fetch_raw_history(stock_id, period_type, fetch_len)

    if raw_records:
        df_full = pd.DataFrame(raw_records)
    else:
        dates = pd.date_range(end=datetime.today(), periods=fetch_len, freq="B")
        prices = 100 + np.cumsum(np.random.randn(fetch_len) * 0.8)
        df_full = pd.DataFrame({
            "date": [d.strftime("%Y/%m/%d") for d in dates],
            "open": prices - 0.5, "high": prices + 1.0, "low": prices - 1.0,
            "close": prices,
            "vol": np.random.randint(1000, 5000, size=fetch_len).astype(float),
            "tx_count": np.full(fetch_len, np.nan),
        })

    s_close, s_high, s_low = df_full["close"], df_full["high"], df_full["low"]

    for period in [5, 10, 20, 35, 60, 120, 200]:
        eff_win = min(period, max(1, len(s_close)))
        df_full[f"ma_{period}"] = s_close.rolling(window=eff_win, min_periods=1).mean().ffill().bfill()

    boll_win = min(20, max(1, len(s_close)))
    boll_mid = s_close.rolling(window=boll_win, min_periods=1).mean().ffill().bfill()
    boll_std = s_close.rolling(window=boll_win, min_periods=1).std(ddof=0).fillna(0.0)
    df_full["boll_mid"] = boll_mid
    df_full["boll_up"] = boll_mid + 2.0 * boll_std
    df_full["boll_dn"] = boll_mid - 2.0 * boll_std

    ema3 = s_close.ewm(span=3, adjust=False).mean()
    ema15 = s_close.ewm(span=15, adjust=False).mean()
    ema30 = s_close.ewm(span=30, adjust=False).mean()

    cond1 = ema3 > ema15
    cond2 = ema15 < s_close
    slope_1 = (ema15 / ema30 - 1) * 100
    cond3 = slope_1 > 0.0
    cond4 = ema15 > ema30

    成立 = cond1 & cond2 & cond3 & cond4
    不成立 = (~cond1) & (~cond2) & (~cond3) & (~cond4)

    red_days, green_days = [], []
    r_cnt = g_cnt = 999
    for val_s, val_ns in zip(成立, 不成立):
        r_cnt = 0 if val_s else r_cnt + 1
        g_cnt = 0 if val_ns else g_cnt + 1
        red_days.append(r_cnt)
        green_days.append(g_cnt)
    df_full["red_days"] = red_days
    df_full["green_days"] = green_days

    raw_buy = 成立 & (df_full["red_days"] == 0)
    raw_sell = 不成立 & (df_full["green_days"] == 0)

    filtered_buy, filtered_sell = [], []
    last_state = 0
    for b, s in zip(raw_buy, raw_sell):
        b_flag = s_flag = False
        if b and last_state != 1:
            b_flag, last_state = True, 1
        elif s and last_state != -1:
            s_flag, last_state = True, -1
        filtered_buy.append(b_flag)
        filtered_sell.append(s_flag)

    df_full["is_buy_signal"] = filtered_buy
    df_full["is_sell_signal"] = filtered_sell

    df_full["band_macd_dif"] = s_close.ewm(span=5, adjust=False).mean() - s_close.ewm(span=10, adjust=False).mean()
    df_full["band_macd_dem"] = df_full["band_macd_dif"].ewm(span=5, adjust=False).mean()
    df_full["band_macd_osc"] = (df_full["band_macd_dif"] - df_full["band_macd_dem"]) * 2

    df_full["band_bias_base"] = s_close.rolling(window=min(20, max(1, len(s_close))), min_periods=1).mean().bfill()
    df_full["band_bias_val"] = ((s_close - df_full["band_bias_base"]) / (df_full["band_bias_base"] + 1e-8)) * 100
    df_full["band_bias_val_rev"] = -1.0 * df_full["band_bias_val"]

    df_full["mtm_val"] = (s_close - s_close.shift(10)).bfill()
    df_full["mtm_ma1"] = df_full["mtm_val"].rolling(window=1).mean()

    df_full["macd_dif"] = s_close.ewm(span=12, adjust=False).mean() - s_close.ewm(span=26, adjust=False).mean()
    df_full["macd_dem"] = df_full["macd_dif"].ewm(span=9, adjust=False).mean()
    df_full["macd_osc"] = (df_full["macd_dif"] - df_full["macd_dem"]) * 2

    df_full["bias_ma60"] = s_close.rolling(window=min(60, max(1, len(s_close))), min_periods=1).mean().bfill()
    df_full["bias_val"] = ((s_close - df_full["bias_ma60"]) / (df_full["bias_ma60"] + 1e-8)) * 100

    low_min9 = s_low.rolling(9, min_periods=1).min()
    high_max9 = s_high.rolling(9, min_periods=1).max()
    rsv = (s_close - low_min9) / (high_max9 - low_min9 + 1e-8) * 100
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
    df_full["w_r"] = (high_max9 - s_close) / (high_max9 - low_min9 + 1e-8) * -100

    qt_curve, qt_ma, qt_ratio, qt_spike, qt_labels, qt_colors = _compute_qt_series(df_full)
    df_full["qt"] = qt_curve
    df_full["qt_ma"] = qt_ma
    df_full["qt_ratio"] = qt_ratio
    df_full["qt_spike"] = qt_spike
    df_full["qt_label"] = qt_labels
    df_full["qt_color"] = qt_colors

    df_full["vol_ma5"] = df_full["vol"].rolling(window=5, min_periods=1).mean().bfill()
    df_full["vol_ma20"] = df_full["vol"].rolling(window=20, min_periods=1).mean().bfill()
    df_full["long_trend"] = slope_1 > 0

    pan_shift = max(0, int(pan_offset or 0))
    total_avail = len(df_full)
    if pan_shift > 0 and total_avail > target_days:
        end_idx = max(target_days, total_avail - pan_shift)
        start_idx = max(0, end_idx - target_days)
        df_show = df_full.iloc[start_idx:end_idx].reset_index(drop=True)
    else:
        df_show = df_full.tail(target_days).reset_index(drop=True)

    cur_vol = float(df_show["vol"].iloc[-1]) if not df_show.empty else 0.0
    val_20ma = float(df_show["vol_ma20"].iloc[-1]) if not df_show.empty and not pd.isna(df_show["vol_ma20"].iloc[-1]) else 1.0
    cur_20ma = val_20ma if val_20ma > 0 else 1.0
    v_ratio = cur_vol / cur_20ma

    cache_dict = load_local_cache_cached()
    big_holder, sheep_holder, _, _ = get_holder_series_for_stock(stock_id, len(df_show), cache_dict=cache_dict)

    return df_show, big_holder, sheep_holder, cur_vol, cur_20ma, v_ratio


def _trend_token(label, val_txt, is_up, label_color="#FFFF00", up_color="#FF3333", dn_color="#00E64D"):
    arrow = "▲" if is_up else "▼"
    col = up_color if is_up else dn_color
    out = [{"text": label, "color": label_color}] if label else []
    out.append({"text": f"{val_txt}{arrow}", "color": col})
    return out


def build_bar_analysis_snapshot(df, big_holder, sheep_holder, idx_r, selected_indicator, period_label, stock_id=""):
    r = df.iloc[idx_r]
    c_open, c_close, c_high, c_low, c_vol = float(r["open"]), float(r["close"]), float(r["high"]), float(r["low"]), float(r["vol"])
    c_date = str(r["date"])

    prev_r = df.iloc[idx_r - 1] if idx_r > 0 else r
    p_open, p_high, p_low, p_close, p_vol = float(prev_r["open"]), float(prev_r["high"]), float(prev_r["low"]), float(prev_r["close"]), float(prev_r["vol"])

    ma5_v = float(r["ma_5"]) if "ma_5" in df.columns and pd.notna(r["ma_5"]) else 0.0
    ma20_v = float(r["ma_20"]) if "ma_20" in df.columns and pd.notna(r["ma_20"]) else 0.0
    ma60_v = float(r["ma_60"]) if "ma_60" in df.columns and pd.notna(r["ma_60"]) else 0.0

    ma_status = "多頭排列" if (ma5_v > ma20_v > ma60_v) else ("空頭排列" if (ma5_v < ma20_v < ma60_v) else "均線交錯")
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

    k_v, d_v, j_v = float(r["kdj_k"]), float(r["kdj_d"]), float(r["kdj_j"])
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
    elif k_v < 9 and d_v < 9:
        kdj_sig, kdj_cls = "【強力買進】KD雙跌破9", "t-val-red"
    elif k_v < 9:
        kdj_sig, kdj_cls = "【強力買進】K<9超賣", "t-val-red"
    elif j_v < 0:
        kdj_sig, kdj_cls = "【強力買進】J<0超賣", "t-val-red"
    elif kd_diff < -18:
        kdj_sig, kdj_cls = "【強力買進】負乖離<-18", "t-val-red"
    elif is_gc:
        kdj_sig, kdj_cls = "【買進訊號】KD金交叉", "t-val-red"

    vol_ma5_v = float(r["vol_ma5"]) if pd.notna(r["vol_ma5"]) else 1.0
    vol_ma20_v = float(r["vol_ma20"]) if pd.notna(r["vol_ma20"]) else 1.0
    v_ratio_5 = c_vol / vol_ma5_v if vol_ma5_v > 0 else 1.0
    v_ratio_20 = c_vol / vol_ma20_v if vol_ma20_v > 0 else 1.0
    vol_status = "量能平穩" if v_ratio_5 < 1.5 else "量能顯著放大"
    vol_cls = "t-val-white" if v_ratio_5 < 1.5 else "t-val-red"

    is_bull = c_close >= ma60_v
    trend_txt = "多方主力掌控" if is_bull else "空方賣壓佔優"
    trend_cls = "t-val-red" if is_bull else "t-val-green"

    is_buy_s = bool(r["is_buy_signal"])
    is_sell_s = bool(r["is_sell_signal"])
    red_d, green_d = int(r["red_days"]), int(r["green_days"])

    if is_buy_s:
        wave_txt, wave_cls, wave_dir_txt = "★ 波段買進訊號", "t-val-red", "多方"
    elif is_sell_s:
        wave_txt, wave_cls, wave_dir_txt = "✖ 波段賣出訊號", "t-val-cyan", "空方"
    elif red_d < green_d:
        wave_txt, wave_cls, wave_dir_txt = "多方波段運行中", "t-val-red", "多方"
    else:
        wave_txt, wave_cls, wave_dir_txt = "空方波段整理中", "t-val-green", "空方"

    prev_vol = float(df["vol"].iloc[idx_r - 1]) if idx_r > 0 else c_vol
    prev_v5 = float(df["vol_ma5"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma5_v
    prev_v20 = float(df["vol_ma20"].iloc[idx_r - 1]) if idx_r > 0 else vol_ma20_v
    prev_vr5 = prev_vol / prev_v5 if (idx_r > 0 and prev_v5 > 0) else v_ratio_5
    prev_vr20 = prev_vol / prev_v20 if (idx_r > 0 and prev_v20 > 0) else v_ratio_20

    if v_ratio_5 >= 2.0 and c_close >= p_close:
        vol_comment, vol_comment_col = "【爆量攻擊】量增價漲多方強勢", "#FF3333"
    elif v_ratio_5 >= 2.0 and c_close < p_close:
        vol_comment, vol_comment_col = "【爆量下殺】高檔出量留意調節", "#00E64D"
    elif v_ratio_5 >= 1.4 and c_close >= p_close:
        vol_comment, vol_comment_col = "【溫和放量】買盤承接轉強", "#FF3333"
    elif v_ratio_5 >= 1.4 and c_close < p_close:
        vol_comment, vol_comment_col = "【放量走弱】賣壓湧現偏空", "#00E64D"
    elif v_ratio_5 <= 0.65:
        vol_comment, vol_comment_col = "【量縮整理】觀望氣氛濃等待表態", "#FFFF00"
    else:
        vol_comment, vol_comment_col = "【量能溫和】籌碼換手穩定", "#00FFFF"

    vol_tokens = (
        [{"text": "成交量:", "color": "#FFFFFF"}]
        + _trend_token("", f"{int(c_vol)}", c_vol >= prev_vol, "#FFFFFF")
        + _trend_token("5日:", f"{int(vol_ma5_v)}", vol_ma5_v >= prev_v5, "#FFFF00")
        + _trend_token("值5:", f"{v_ratio_5:.2f}", v_ratio_5 >= prev_vr5, "#FFFF00")
        + _trend_token("20日:", f"{int(vol_ma20_v)}", vol_ma20_v >= prev_v20, "#FF9900")
        + _trend_token("20日值:", f"{v_ratio_20:.2f}", v_ratio_20 >= prev_vr20, "#FF9900")
        + [{"text": f"｜解盤:{vol_comment}", "color": vol_comment_col}]
    )

    if kdj_sig == "中立觀望":
        if k_v > d_v and k_v >= 50:
            kdj_comment, kdj_comment_col = "多頭區金叉續航，偏多操作", "#FFFFFF"
        elif k_v > d_v and k_v < 50:
            kdj_comment, kdj_comment_col = "低檔黃金交叉醞釀反彈", "#FFFFFF"
        elif k_v < d_v and k_v <= 50:
            kdj_comment, kdj_comment_col = "弱勢死叉整理，靜待止跌", "#00E64D"
        else:
            kdj_comment, kdj_comment_col = "高檔鈍化拉回，留意獲利賣壓", "#00E64D"
    else:
        kdj_comment = kdj_sig
        kdj_comment_col = "#FFFFFF" if kdj_cls == "t-val-red" else ("#00E64D" if kdj_cls == "t-val-green" else "#FFFF00")

    kdj_tokens = [
        {"text": "KD(9,3,3)", "color": "#FFFFFF"},
        {"text": "K:", "color": "#FF00FF"}, {"text": f"{k_v:.2f}", "color": "#FF00FF"},
        {"text": "D:", "color": "#00FFFF"}, {"text": f"{d_v:.2f}", "color": "#00FFFF"},
        {"text": "J:", "color": "#FFFFFF"}, {"text": f"{j_v:.2f}", "color": "#FFFFFF"},
        {"text": "乖離:", "color": "#FFFF00"}, {"text": f"{kd_diff:.2f}{'▲' if kd_diff >= 0 else '▼'}", "color": "#FFFF00"},
        {"text": f"｜解盤:{kdj_comment}", "color": kdj_comment_col},
    ]

    r6_v, r12_v, rdiff_v = float(r["rsi_6"]), float(r["rsi_12"]), float(r["rsi_diff"])
    prev_r6 = float(df["rsi_6"].iloc[idx_r - 1]) if idx_r > 0 else r6_v
    prev_r12 = float(df["rsi_12"].iloc[idx_r - 1]) if idx_r > 0 else r12_v
    if r6_v >= 80:
        rsi_comment, rsi_comment_col = "【嚴重超買】短線過熱防拉回", "#00E64D"
    elif r6_v <= 20:
        rsi_comment, rsi_comment_col = "【嚴重超賣】短線醞釀反彈契機", "#FFFFFF"
    elif prev_r6 <= prev_r12 and r6_v > r12_v:
        rsi_comment, rsi_comment_col = "【RSI黃金交叉】短線動能轉強", "#FFFFFF"
    elif prev_r6 >= prev_r12 and r6_v < r12_v:
        rsi_comment, rsi_comment_col = "【RSI死亡交叉】短線動能轉弱", "#00E64D"
    elif r6_v > r12_v and r6_v >= 50:
        rsi_comment, rsi_comment_col = "【多頭強勢】站穩50軸多方控盤", "#FFFFFF"
    elif r6_v < r12_v and r6_v < 50:
        rsi_comment, rsi_comment_col = "【空頭弱勢】50軸下偏空整理", "#00E64D"
    else:
        rsi_comment, rsi_comment_col = "【多空拉鋸】均軸附近震盪整理", "#FFFF00"

    rsi_tokens = [
        {"text": "RSI(6,12)", "color": "#FFFFFF"},
        {"text": "RSI6:", "color": "#FF00FF"}, {"text": f"{r6_v:.2f}", "color": "#FF00FF"},
        {"text": "RSI12:", "color": "#00FFFF"}, {"text": f"{r12_v:.2f}", "color": "#00FF00"},
        {"text": "乖離:", "color": "#FFFF00"}, {"text": f"{rdiff_v:.2f}{'▲' if rdiff_v >= 0 else '▼'}", "color": "#FFFF00"},
        {"text": f"｜解盤:{rsi_comment}", "color": rsi_comment_col},
    ]

    wr_v = float(r["w_r"])
    prev_wr = float(df["w_r"].iloc[idx_r - 1]) if idx_r > 0 else wr_v
    if wr_v >= -20:
        wr_comment, wr_comment_col = "【超買警戒】進入-20強勢區留意反轉", "#00E64D"
    elif wr_v <= -80:
        wr_comment, wr_comment_col = "【超賣契機】跌入-80超賣區留意止跌反彈", "#FFFFFF"
    elif wr_v > -50 and wr_v >= prev_wr:
        wr_comment, wr_comment_col = "【偏多上攻】站上-50中軸多方轉強", "#FFFFFF"
    elif wr_v <= -50 and wr_v < prev_wr:
        wr_comment, wr_comment_col = "【偏空下探】跌落-50中軸空方主導", "#00E64D"
    else:
        wr_comment, wr_comment_col = "【中軸震盪】-50附近多空換手", "#FFFF00"

    wr_tokens = _trend_token("W%:", f"{wr_v:.2f}%", wr_v >= prev_wr, "#FFFFFF") + [{"text": f"｜解盤:{wr_comment}", "color": wr_comment_col}]

    dif_v, dem_v, osc_v = float(r["macd_dif"]), float(r["macd_dem"]), float(r["macd_osc"])
    prev_dif = float(df["macd_dif"].iloc[idx_r - 1]) if idx_r > 0 else dif_v
    prev_dem = float(df["macd_dem"].iloc[idx_r - 1]) if idx_r > 0 else dem_v
    prev_osc = float(df["macd_osc"].iloc[idx_r - 1]) if idx_r > 0 else osc_v
    osc_col = "#FF3333" if osc_v >= 0 else "#00E64D"

    if prev_osc <= 0 and osc_v > 0:
        macd_comment, macd_comment_col = "【MACD黃金交叉】柱狀翻紅買盤啟動", "#FFFFFF"
    elif prev_osc >= 0 and osc_v < 0:
        macd_comment, macd_comment_col = "【MACD死亡交叉】柱狀翻綠留意轉弱", "#00E64D"
    elif dif_v > 0 and dem_v > 0 and osc_v > 0:
        macd_comment, macd_comment_col = ("【零軸上多頭】紅柱擴大主升續攻", "#FFFFFF") if osc_v >= prev_osc else ("【零軸上高檔】紅柱收斂防短線震盪", "#FFFF00")
    elif dif_v < 0 and dem_v < 0 and osc_v < 0:
        macd_comment, macd_comment_col = ("【零軸下空頭】綠柱擴大弱勢探底", "#00E64D") if osc_v <= prev_osc else ("【零軸下止跌】綠柱縮短醞釀反彈", "#00FFFF")
    elif osc_v >= 0:
        macd_comment, macd_comment_col = "【多方修復】翻紅上攻測試零軸", "#FFFFFF"
    else:
        macd_comment, macd_comment_col = "【空方整理】綠柱壓抑靜待轉折", "#00E64D"

    macd_tokens = [
        {"text": "MACD(長)", "color": "#FFFFFF"},
        {"text": "DIF:", "color": "#FF00FF"}, {"text": f"{dif_v:.2f}{'▲' if dif_v >= prev_dif else '▼'}", "color": "#FF00FF"},
        {"text": "DEA:", "color": "#00FFFF"}, {"text": f"{dem_v:.2f}{'▲' if dem_v >= prev_dem else '▼'}", "color": "#00FFFF"},
        {"text": "MACD:", "color": osc_col}, {"text": f"{osc_v:.2f}{'▲' if osc_v >= prev_osc else '▼'}", "color": osc_col},
        {"text": f"｜解盤:{macd_comment}", "color": macd_comment_col},
    ]

    bias_v = float(r["bias_val"])
    prev_bias = float(df["bias_val"].iloc[idx_r - 1]) if idx_r > 0 else bias_v
    bias_tokens = [
        {"text": "BIAS(60):", "color": "#FFFFFF"},
        {"text": f"{bias_v:.2f}%{'▲' if bias_v >= prev_bias else '▼'}", "color": "#FF3333" if bias_v >= 0 else "#00E64D"},
    ]

    qt_v = float(r["qt"])
    qt_ma_v = float(r["qt_ma"]) if "qt_ma" in df.columns else qt_v
    qt_rat_v = float(r["qt_ratio"]) if "qt_ratio" in df.columns else 1.0
    qt_lbl_s = str(r["qt_label"]) if "qt_label" in df.columns else ""
    qt_col_s = str(r["qt_color"]) if "qt_color" in df.columns else "#FFFF00"
    prev_qt = float(df["qt"].iloc[idx_r - 1]) if idx_r > 0 else qt_v
    prev_qt_ma = float(df["qt_ma"].iloc[idx_r - 1]) if (idx_r > 0 and "qt_ma" in df.columns) else qt_ma_v
    qt_int, qt_ma_int = int(round(qt_v)), int(round(qt_ma_v))
    qt_tokens = [
        {"text": "Q/T(每筆均量):", "color": "#FFFFFF"},
        {"text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}", "color": "#FFFF00"},
        {"text": "均5:", "color": "#00FFFF"},
        {"text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}", "color": "#00FFFF"},
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
        {"text": qt_lbl_s, "color": qt_col_s},
    ]
    qt_bar_tokens = [
        {"text": "Q/T長條:", "color": "#FFFFFF"},
        {"text": f"{qt_int}{'▲' if qt_v >= prev_qt else '▼'}", "color": "#FFFF00"},
        {"text": "5日均線:", "color": "#00FFFF"},
        {"text": f"{qt_ma_int}{'▲' if qt_ma_v >= prev_qt_ma else '▼'}", "color": "#00FFFF"},
        {"text": "倍數:", "color": "#FFFFFF"},
        {"text": f"{qt_rat_v:.2f}x", "color": qt_col_s},
    ]
    chip_tokens = [
        {"text": "大戶:", "color": "#FFFFFF"}, {"text": f"{b_val:.1f}%", "color": "#FF3333"},
        {"text": "羊群:", "color": "#FFFFFF"}, {"text": f"{s_val:.1f}%", "color": "#00E64D"},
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
        bdif_v, bdem_v, bosc_v = float(r["band_macd_dif"]), float(r["band_macd_dem"]), float(r["band_macd_osc"])
        bbias_rev_v = float(r["band_bias_val_rev"])
        mtm_v, mtm_avg_v = float(r["mtm_val"]), float(r["mtm_ma1"])
        ind_tokens = [
            {"text": "波段 MACD(5,10,5)   ", "color": "#FFFFFF"},
            {"text": "DIF:", "color": "#FFFF00"}, {"text": f"{bdif_v:.2f}", "color": "#FFFF00"},
            {"text": "DEA:", "color": "#FF3333"}, {"text": f"{bdem_v:.2f}", "color": "#FF3333"},
            {"text": "OSC:", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
            {"text": f"{bosc_v:.2f}", "color": "#FF3333" if bosc_v >= 0 else "#00E64D"},
        ]
        sub2_tokens = [
            {"text": "波段 BIAS(20,):  ", "color": "#FFFFFF"},
            {"text": f"{bbias_rev_v:.2f}%", "color": "#FF3333" if bbias_rev_v >= 0 else "#00E64D"},
        ]
        sub3_tokens = [
            {"text": "波段 MTM(10,1)  ", "color": "#FFFFFF"},
            {"text": "MTM: ", "color": "#FFFF00"}, {"text": f"{mtm_v:.2f}", "color": "#FFFF00"},
            {"text": "Avg:", "color": "#00FF66"}, {"text": f"{mtm_avg_v:.2f}", "color": "#00FF66"},
        ]

    chg_pts = c_close - p_close
    chg_pct = (chg_pts / p_close * 100.0) if p_close > 0 else 0.0
    amp_pct = ((c_high - c_low) / p_close * 100.0) if p_close > 0 else 0.0
    chg_is_up = chg_pts >= 0
    prev_b_val = float(b_slice[idx_r - 1]) if (idx_r > 0 and len(b_slice) > idx_r - 1) else b_val
    prev_s_val = float(s_slice[idx_r - 1]) if (idx_r > 0 and len(s_slice) > idx_r - 1) else s_val
    wave_hdr_col = "#FF3333" if wave_cls == "t-val-red" else ("#00FFFF" if wave_cls == "t-val-cyan" else "#00E64D")
    ma_hdr_col = "#FF3333" if ma_cls == "t-val-red" else "#00E64D"

    header_tokens = [
        {"text": f"{c_date}", "color": "#FFFFFF"},
        {"text": "開:", "color": "#FFFFFF"}, {"text": f"{c_open:.2f}{'▲' if c_open >= p_open else '▼'}", "color": "#FF3333" if c_open >= p_open else "#00E64D"},
        {"text": "高:", "color": "#FFFFFF"}, {"text": f"{c_high:.2f}{'▲' if c_high >= p_high else '▼'}", "color": "#FF3333" if c_high >= p_high else "#00E64D"},
        {"text": "低:", "color": "#FFFFFF"}, {"text": f"{c_low:.2f}{'▲' if c_low >= p_low else '▼'}", "color": "#FF3333" if c_low >= p_low else "#00E64D"},
        {"text": "收:", "color": "#FFFFFF"}, {"text": f"{c_close:.2f}{'▲' if c_close >= p_close else '▼'}", "color": "#FF3333" if c_close >= p_close else "#00E64D"},
        {"text": "量:", "color": "#FFFFFF"}, {"text": f"{int(c_vol):,}{'張' if stock_id != '99991' else ''}{'▲' if c_vol >= p_vol else '▼'}", "color": "#FF3333" if c_vol >= p_vol else "#00E64D"},
        {"text": "｜", "color": "#888888"},
        {"text": f"振:{amp_pct:.2f}%", "color": "#FFFF00"},
        {"text": f"{'漲' if chg_is_up else '跌'}({abs(chg_pts):.2f}){chg_pct:+.2f}%{'▲' if chg_is_up else '▼'}", "color": "#FF3333" if chg_is_up else "#00E64D"},
        {"text": "｜", "color": "#888888"},
        {"text": "大戶:", "color": "#FFFFFF"}, {"text": f"{b_val:.1f}%{'▲' if b_val >= prev_b_val else '▼'}", "color": "#FF3333" if b_val >= prev_b_val else "#00E64D"},
        {"text": "羊群:", "color": "#FFFFFF"}, {"text": f"{s_val:.1f}%{'▲' if s_val >= prev_s_val else '▼'}", "color": "#00E64D" if s_val >= prev_s_val else "#FF3333"},
        {"text": "｜", "color": "#888888"},
        {"text": "波段狀態: ", "color": "#FFFF00"}, {"text": wave_dir_txt, "color": wave_hdr_col},
        {"text": "均線狀態: ", "color": "#FFFF00"}, {"text": ma_dir_txt, "color": ma_hdr_col},
    ]

    return {
        "header_text": f"{c_date}  開:{c_open:.2f} 高:{c_high:.2f} 低:{c_low:.2f} 收:{c_close:.2f} 量:{int(c_vol):,}",
        "header_tokens": header_tokens,
        "trend_badge": "【季線多頭】" if is_bull else "【季線空頭】",
        "trend_badge_color": "#FF3333" if is_bull else "#00E64D",
        "period_badge": f" {period_label} ",
        "ind_tokens": ind_tokens, "sub2_tokens": sub2_tokens, "sub3_tokens": sub3_tokens, "vol_tokens": vol_tokens,
        "ma_status": ma_status, "ma_cls": ma_cls, "ma5": f"{ma5_v:.1f}", "ma20": f"{ma20_v:.1f}", "ma60": f"{ma60_v:.1f}",
        "bar_chg_str": bar_chg_str, "bar_chg_cls": bar_chg_cls, "bar_amp_str": bar_amp_str,
        "big_str": f"{b_val:.1f}%", "sheep_str": f"{s_val:.1f}%",
        "kdj_sig": kdj_sig, "kdj_cls": kdj_cls, "kd_str": f"{k_v:.1f} / {d_v:.1f}", "j_str": f"{j_v:.1f}", "kd_diff": f"{kd_diff:+.1f}",
        "vol_ratio": f"{v_ratio_5:.2f}倍", "vol_status": vol_status, "vol_cls": vol_cls, "vol_str": f"{int(c_vol):,}張",
        "trend_txt": trend_txt, "trend_cls": trend_cls, "wave_txt": wave_txt, "wave_cls": wave_cls,
        "red_days": f"{red_d}日", "green_days": f"{green_d}日",
        "v_date_str": c_date, "v_open_str": f"{c_open:.2f}", "v_high_str": f"{c_high:.2f}", "v_low_str": f"{c_low:.2f}",
        "v_close_str": f"{c_close:.2f}", "v_change_str": f"{bar_diff:+.2f}", "v_amp_str": f"{abs(bar_amp_pct):.2f}%",
        "v_big_str": f"{b_val:.1f}%", "v_sheep_str": f"{s_val:.1f}%", "v_swing_str": wave_dir_txt,
        "v_ma_str": ma_dir_txt, "v_qma_str": "多頭" if is_bull else "空頭", "v_rev_str": str(len(df) - idx_r),
    }


def _try_read_csv_with_data():
    if not os.path.exists(SIGNAL_CSV_PATH):
        return None
    for enc in ["utf-8-sig", "utf-8", "cp950", "big5"]:
        try:
            df_tmp = pd.read_csv(SIGNAL_CSV_PATH, dtype=str, encoding=enc)
            if df_tmp is None or df_tmp.empty:
                continue
            norm_m = {_norm_col(c): c for c in df_tmp.columns}
            c1w_k = next((norm_m[k] for k in norm_m if "近1週大戶變動" in k or "近1週大戶變化" in k), None)
            if not c1w_k:
                continue
            valid_nums = pd.to_numeric(
                df_tmp[c1w_k].astype(str).str.replace("%", "").str.replace("+", "").str.strip(),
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
        "passed": passed, "qt_now": int(round(qt_now)), "qt_ma_now": int(round(qt_ma_now)),
        "qt_ratio": round(qt_ratio_now, 2), "qt_streak": int(streak),
        "above_ma": above_ma, "ma_rising": ma_rising,
    }


def _filter_chip_candidates(is_golden, th_val):
    results_list = []
    df_valid_csv = _try_read_csv_with_data()

    if df_valid_csv is not None:
        norm_map = {_norm_col(c): c for c in df_valid_csv.columns}
        code_c = next((norm_map[k] for k in norm_map if "代號" in k or "代碼" in k), None)
        name_c = next((norm_map[k] for k in norm_map if "名稱" in k), None)
        sig_c = next((norm_map[k] for k in norm_map if "訊號" in k), None)
        c1w_big_c = next((norm_map[k] for k in norm_map if "近1週大戶變動" in k or "近1週大戶變化" in k), None)
        c1w_shp_c = next((norm_map[k] for k in norm_map if "近1週散戶變動" in k or "近1週散戶變化" in k), None)
        c4w_big_c = next((norm_map[k] for k in norm_map if "近4週大戶變動" in k or "近4週大戶變化" in k), None)
        big_c = next((norm_map[k] for k in norm_map if "最新大戶" in k), None)
        shp_c = next((norm_map[k] for k in norm_map if "最新散戶" in k), None)
        dt_c = next((norm_map[k] for k in norm_map if "最新日期" in k or "更新日期" in k), None)

        for _, r in df_valid_csv.iterrows():
            s_id = _clean_code(r.get(code_c, ""))
            if not s_id or s_id == "99991" or s_id.lower() == "nan":
                continue
            s_sig = str(r.get(sig_c, "")).strip() if sig_c else ""
            if "無資料" in s_sig:
                continue
            try:
                v_1w_big = float(str(r.get(c1w_big_c, "")).replace("%", "").replace("+", "").strip())
            except Exception:
                continue
            v_1w_shp = float(str(r.get(c1w_shp_c, "0")).replace("%", "").replace("+", "").strip()) if c1w_shp_c else 0.0
            v_4w_big = float(str(r.get(c4w_big_c, "0")).replace("%", "").replace("+", "").strip()) if c4w_big_c else 0.0
            v_big = float(str(r.get(big_c, "0")).replace("%", "").strip()) if big_c else 0.0
            v_shp = float(str(r.get(shp_c, "0")).replace("%", "").strip()) if shp_c else 0.0
            if (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val)):
                results_list.append({
                    "代碼": s_id,
                    "名稱": str(r.get(name_c, "")).strip() if name_c else "",
                    "訊號": s_sig if s_sig else ("大戶增" if v_1w_big > 0 else "大戶減"),
                    "近1週大戶變動": round(v_1w_big, 2), "近1週散戶變動": round(v_1w_shp, 2),
                    "近4週大戶變動": round(v_4w_big, 2), "最新大戶%": round(v_big, 2),
                    "最新散戶%": round(v_shp, 2), "日期": str(r.get(dt_c, "")).strip() if dt_c else "",
                    "神秘金字塔": _pyramid_link(s_id),
                })
    else:
        cache_dict = load_local_cache_cached()
        for _, row in stock_df.iterrows():
            s_id = _clean_code(row["代碼"])
            if s_id == "99991":
                continue
            big_h, sheep_h, w_dates, _ = get_holder_series_for_stock(s_id, 10, cache_dict=cache_dict)
            if len(big_h) < 2:
                continue
            v_big = float(big_h[-1])
            v_shp = float(sheep_h[-1]) if len(sheep_h) > 0 else 0.0
            v_1w_big = float(big_h[-1]) - float(big_h[-2])
            v_1w_shp = float(sheep_h[-1]) - float(sheep_h[-2]) if len(sheep_h) >= 2 else 0.0
            v_4w_big = float(big_h[-1]) - float(big_h[-5]) if len(big_h) >= 5 else v_1w_big
            if (v_1w_big >= th_val) if is_golden else (v_1w_big <= -abs(th_val)):
                results_list.append({
                    "代碼": s_id, "名稱": str(row["名稱"]).strip(),
                    "訊號": "大戶增(快取)" if v_1w_big > 0 else "大戶減(快取)",
                    "近1週大戶變動": round(v_1w_big, 2), "近1週散戶變動": round(v_1w_shp, 2),
                    "近4週大戶變動": round(v_4w_big, 2), "最新大戶%": round(v_big, 2),
                    "最新散戶%": round(v_shp, 2), "日期": w_dates[-1] if w_dates else "",
                    "神秘金字塔": _pyramid_link(s_id),
                })

    results_list.sort(key=lambda x: x["近1週大戶變動"], reverse=is_golden)
    return results_list[:10]


DEFAULTS = {
    "selected_index": 0,
    "stock_select_version": 0,
    "selected_synth_strat": "主力底部吃貨",
    "app_mode_state": "📈 個股籌碼圖表",
    "k_bars_count": 80 if IS_MOBILE_UI else 100,
    "mobile_k_inited": IS_MOBILE_UI,
    "screened_results": [],
    "default_indicator_override": None,
    "show_qt_guide": False,
    "chip_1w_threshold_val": 0.00,
    "auto_flip_active": False,
    "auto_flip_interval": 15,
    "k_pan_offset": 0,
    "ma_active_map": {
        "5": False, "10": False, "20": False, "35": False, "60": True,
        "120": False, "200": False, "分割": False, "布林": False,
    },
}
for _k, _v in DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v.copy() if isinstance(_v, dict) else _v


def step_feihu_bars(current_bars, direction):
    if direction < 0:
        smaller = [v for v in FEIHU_BAR_STEPS if v < current_bars]
        return smaller[-1] if smaller else FEIHU_BAR_STEPS[0]
    larger = [v for v in FEIHU_BAR_STEPS if v > current_bars]
    return larger[0] if larger else FEIHU_BAR_STEPS[-1]


def step_stock_index(delta: int, total_count: int = None):
    n_stocks = len(stock_options) if total_count is None else int(total_count)
    if n_stocks <= 0:
        return
    cur_idx = int(st.session_state.get("selected_index", 0)) % n_stocks
    next_idx = (cur_idx + delta) % n_stocks
    st.session_state.selected_index = next_idx
    st.session_state.k_pan_offset = 0
    st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
    try:
        st.query_params["stock_idx"] = str(next_idx)
    except Exception:
        pass
    st.rerun()


def mount_keyboard_and_auto_flip(total_count: int, auto_active: bool, interval_sec: int):
    if total_count <= 1:
        return
    try:
        qp_val = st.query_params.get("stock_idx", None)
        if qp_val is not None:
            qp_idx = int(str(qp_val).strip()) % total_count
            cur_idx = int(st.session_state.get("selected_index", 0)) % total_count
            if qp_idx != cur_idx:
                st.session_state.selected_index = qp_idx
                st.session_state.stock_select_version = int(st.session_state.get("stock_select_version", 0)) + 1
                st.rerun()
    except Exception:
        pass

    components.html(
        f"""
        <script>
        (function() {{
          const autoActive = {str(bool(auto_active)).lower()};
          const intervalMs = {int(max(1, interval_sec)) * 1000};
          let lastStepTs = 0;

          function getDocs() {{
            const docs = [document];
            try {{
              if (window.parent && window.parent.document && window.parent.document !== document) {{
                docs.push(window.parent.document);
              }}
            }} catch (e) {{}}
            return docs;
          }}

          function clickNativeBtn(btnText) {{
            const now = Date.now();
            if (now - lastStepTs < 250) return;
            lastStepTs = now;
            for (const d of getDocs()) {{
              const target = Array.from(d.querySelectorAll("button")).find((b) => (b.innerText || "").trim() === btnText);
              if (target) {{ target.click(); return true; }}
            }}
            return false;
          }}

          function isTypingOrChartFocus(el) {{
            if (!el) return false;
            const tag = (el.tagName || "").toUpperCase();
            if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
            if (el.isContentEditable || el.id === "fx-chart-wrap") return true;
            if (el.closest && el.closest('[data-baseweb="select"], [role="combobox"], [role="listbox"]')) return true;
            return false;
          }}

          function handleKey(e) {{
            const active = document.activeElement || (window.parent && window.parent.document && window.parent.document.activeElement);
            if (isTypingOrChartFocus(active) || isTypingOrChartFocus(e.target)) return;
            if (e.key === "PageUp" || e.key === "ArrowUp") {{
              e.preventDefault(); e.stopPropagation(); clickNativeBtn("上一檔");
            }} else if (e.key === "PageDown" || e.key === "ArrowDown") {{
              e.preventDefault(); e.stopPropagation(); clickNativeBtn("下一檔");
            }} else if ((e.key === " " || e.key === "Escape") && autoActive) {{
              e.preventDefault(); e.stopPropagation();
              for (const d of getDocs()) {{
                const stopBtn = Array.from(d.querySelectorAll("button")).find((b) => (b.innerText || "").includes("停住"));
                if (stopBtn) {{ stopBtn.click(); break; }}
              }}
            }}
          }}

          if (!window.__fxKeyBound) {{
            window.__fxKeyBound = handleKey;
            window.addEventListener("keydown", handleKey, true);
            document.addEventListener("keydown", handleKey, true);
            try {{ if (window.parent && window.parent.document) window.parent.document.addEventListener("keydown", handleKey, true); }} catch (e) {{}}
          }}
          if (window.__fxAutoFlipTimer) {{ clearInterval(window.__fxAutoFlipTimer); window.__fxAutoFlipTimer = null; }}
          if (autoActive) {{ window.__fxAutoFlipTimer = setInterval(() => clickNativeBtn("下一檔"), intervalMs); }}
        }})();
        </script>
        """,
        height=0, width=0,
    )


AUTO_FLIP_SECONDS = 15
flip_on = bool(st.session_state.auto_flip_active)

if IS_MOBILE_UI:
    m_row1 = st.columns([0.001, 1.62, 0.92, 0.82, 0.98], gap="small")
    with m_row1[0]:
        st.markdown('<span class="iphone-row1-anchor" style="display:none;"></span>', unsafe_allow_html=True)

    with m_row1[1]:
        if st.session_state.selected_index >= len(stock_options):
            st.session_state.selected_index = 0
        mobile_stock_opts = list(stock_options)
        twii_opt_label = next((o for o in mobile_stock_opts if (o.split()[0].strip() if o.split() else "") == "99991"), None)
        if twii_opt_label is None:
            twii_opt_label = f"99991 {ID_TO_NAME.get('99991', '加權指數')}"
            mobile_stock_opts.insert(0, twii_opt_label)

        cur_idx_m = int(st.session_state.get("selected_index", 0))
        cur_opt_raw = stock_options[cur_idx_m] if 0 <= cur_idx_m < len(stock_options) else mobile_stock_opts[0]
        cur_code_m = cur_opt_raw.split()[0].strip() if cur_opt_raw.split() else cur_opt_raw.strip()
        if cur_code_m == "99991":
            cur_opt_m = twii_opt_label
        elif cur_opt_raw in mobile_stock_opts:
            cur_opt_m = cur_opt_raw
        else:
            mobile_stock_opts.insert(0, cur_opt_raw)
            cur_opt_m = cur_opt_raw

        m_box_idx = mobile_stock_opts.index(cur_opt_m) if cur_opt_m in mobile_stock_opts else 0

        def _on_mobile_stock_change():
            picked_val = st.session_state.get(f"m_stock_selectbox_{st.session_state.stock_select_version}")
            if not picked_val:
                return
            p_code = picked_val.split()[0].strip() if picked_val.split() else picked_val.strip()
            if p_code == "99991":
                idx_99991 = find_stock_index_by_code("99991")
                st.session_state.selected_index = idx_99991 if idx_99991 != -1 else 0
            else:
                hit_i = find_stock_index_by_code(p_code)
                if hit_i != -1:
                    st.session_state.selected_index = hit_i
                elif picked_val in stock_options:
                    st.session_state.selected_index = stock_options.index(picked_val)
                else:
                    stock_options.insert(0, picked_val)
                    st.session_state.selected_index = 0
            st.session_state.k_pan_offset = 0
            try:
                st.query_params["stock_idx"] = str(st.session_state.selected_index)
            except Exception:
                pass

        selected_stock = st.selectbox(
            "股票選單", mobile_stock_opts, index=m_box_idx, label_visibility="collapsed",
            key=f"m_stock_selectbox_{st.session_state.stock_select_version}", on_change=_on_mobile_stock_change,
        )
        stock_parts = selected_stock.split()
        stock_id = stock_parts[0]
        stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

    with m_row1[2]:
        pg_pop_lbl = f"⏸{AUTO_FLIP_SECONDS}s" if flip_on else "PgUp/Dn"
        with st.popover(pg_pop_lbl, use_container_width=True):
            c_pg1, c_pg2 = st.columns(2, gap="small")
            with c_pg1:
                if st.button("⬆ PgUp", key="m_pgup_btn", use_container_width=True):
                    st.session_state.auto_flip_active = False
                    step_stock_index(-1, len(stock_options))
            with c_pg2:
                if st.button("⬇ 下一檔", key="m_pgdn_btn", use_container_width=True):
                    step_stock_index(+1, len(stock_options))
            flip_lbl_m = f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱"
            if st.button(flip_lbl_m, key="m_auto_flip_btn", use_container_width=True):
                st.session_state.auto_flip_active = not flip_on
                st.rerun()

    with m_row1[3]:
        actual_chart_period = st.selectbox(
            "週期", ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0, label_visibility="collapsed", key="select_period_dropdown_top",
        )

    with m_row1[4]:
        mode_short_map = {
            "📈 個股籌碼圖表": "📈 K線圖", "⚡ 9大策略選股": "⚡ 策略",
            "📋 大戶總表": "📋 明細", "📊 基本面與圖表": "📊 基本面",
        }
        cur_m_lbl = mode_short_map.get(st.session_state.app_mode_state, "📈 K線圖")
        with st.popover(cur_m_lbl, use_container_width=True):
            for nav_label, target_mode, m_nav_key in [
                ("📈 K 線 圖", "📈 個股籌碼圖表", "m_go_chart"),
                ("⚡ 選股策略", "⚡ 9大策略選股", "m_go_strat"),
                ("📋 大戶明細", "📋 大戶總表", "m_go_table"),
                ("📊 基本面", "📊 基本面與圖表", "m_go_fund"),
            ]:
                if st.button(nav_label, key=m_nav_key, use_container_width=True):
                    st.session_state.auto_flip_active = False
                    st.session_state.app_mode_state = target_mode
                    st.rerun()
else:
    top_cols = st.columns([1.85, 0.44, 0.44, 0.95, 0.88, 1.25, 1.25, 1.05, 1.30])
    with top_cols[0]:
        if st.session_state.selected_index >= len(stock_options):
            st.session_state.selected_index = 0
        selected_stock = st.selectbox(
            "股票選單", stock_options, index=st.session_state.selected_index,
            label_visibility="collapsed", key=f"stock_select_box_top_{st.session_state.stock_select_version}",
        )
        try:
            st.session_state.selected_index = stock_options.index(selected_stock)
        except Exception:
            st.session_state.selected_index = 0
        stock_parts = selected_stock.split()
        stock_id = stock_parts[0]
        stock_name = stock_parts[1] if len(stock_parts) > 1 else ""

    with top_cols[1]:
        if st.button("上一檔", key="btn_prev_stock", use_container_width=True, help="上一檔 (鍵盤 PgUp / ↑)"):
            st.session_state.auto_flip_active = False
            step_stock_index(-1, len(stock_options))
    with top_cols[2]:
        if st.button("下一檔", key="btn_next_stock", use_container_width=True, help="下一檔 (鍵盤 PgDn / ↓)"):
            step_stock_index(+1, len(stock_options))
    with top_cols[3]:
        flip_lbl = f"⏸ 停住({AUTO_FLIP_SECONDS}s)" if flip_on else f"▶ {AUTO_FLIP_SECONDS}s翻閱"
        if st.button(flip_lbl, key="btn_auto_flip", use_container_width=True, help="切換 15 秒自動換股 (空白鍵/Esc 停住)"):
            st.session_state.auto_flip_active = not flip_on
            st.rerun()
    with top_cols[4]:
        actual_chart_period = st.selectbox(
            "週期", ["日線", "5分", "10分", "15分", "30分", "60分", "週線", "月線"],
            index=0, label_visibility="collapsed", key="select_period_dropdown_top",
        )
    for col_widget, nav_label, target_mode, nav_key in [
        (top_cols[5], "📈 K 線 圖", "📈 個股籌碼圖表", "nav_chart"),
        (top_cols[6], "⚡ 選股策略", "⚡ 9大策略選股", "nav_strat"),
        (top_cols[7], "📋 大戶明細", "📋 大戶總表", "nav_table"),
        (top_cols[8], "📊 基本面", "📊 基本面與圖表", "nav_fund"),
    ]:
        with col_widget:
            if st.button(nav_label, key=nav_key, use_container_width=True):
                st.session_state.auto_flip_active = False
                st.session_state.app_mode_state = target_mode
                st.rerun()

mount_keyboard_and_auto_flip(len(stock_options), flip_on, AUTO_FLIP_SECONDS)
app_mode = st.session_state.app_mode_state

if IS_MOBILE_UI:
    st.markdown(
        """
        <style>
            html, body, [data-testid="stAppViewContainer"], .main, .block-container {
                overflow-y: auto !important; -webkit-overflow-scrolling: touch !important;
                max-height: none !important; height: auto !important;
            }
            @media (max-width: 820px) {
                div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) {
                    flex-wrap: nowrap !important; gap: 3px !important; margin-bottom: 3px !important;
                }
                div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) button,
                div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-baseweb="select"],
                div[data-testid="stHorizontalBlock"]:has(.iphone-row1-anchor) [data-baseweb="select"] > div {
                    height: 30px !important; min-height: 30px !important; font-size: 11.5px !important; padding: 0 3px !important;
                }
                div[data-testid="stHorizontalBlock"]:has(.iphone-row2-anchor) {
                    flex-wrap: nowrap !important; gap: 3px !important; margin-bottom: 2px !important;
                }
                div[data-testid="stHorizontalBlock"]:has(.iphone-row2-anchor) button {
                    height: 28px !important; min-height: 28px !important; font-size: 11px !important; padding: 0 2px !important;
                }
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

if app_mode == "📈 個股籌碼圖表":
    ctrl_ma_keys = ["5", "10", "20", "35", "60", "120", "200", "分割", "布林"]
    st.session_state.setdefault("ind_choice_state", "組合")
    if st.session_state.default_indicator_override in INDICATOR_BUTTONS:
        st.session_state.ind_choice_state = st.session_state.default_indicator_override
        st.session_state.default_indicator_override = None

    def _toggle_ma_cb(m_k):
        st.session_state.ma_active_map[m_k] = not st.session_state.ma_active_map.get(m_k, False)

    def _step_bar_cb(direction):
        st.session_state.k_bars_count = step_feihu_bars(st.session_state.k_bars_count, direction)

    def _pan_k_cb(delta_bars):
        if delta_bars == 0:
            st.session_state.k_pan_offset = 0
        else:
            st.session_state.k_pan_offset = max(0, min(240, int(st.session_state.get("k_pan_offset", 0)) + delta_bars))

    if IS_MOBILE_UI:
        m_row2 = st.columns([0.001, 0.90, 0.90, 0.66, 0.66, 0.66, 0.66, 0.66], gap="small")
        with m_row2[0]:
            st.markdown('<span class="iphone-row2-anchor" style="display:none;"></span>', unsafe_allow_html=True)

        with m_row2[1]:
            cur_ind = st.session_state.get("ind_choice_state", "組合")
            with st.popover(f"指標:{cur_ind}", use_container_width=True):
                for _i_opt in INDICATOR_BUTTONS:
                    _lbl_i = f"✓ {_i_opt}" if _i_opt == cur_ind else _i_opt
                    if st.button(_lbl_i, key=f"m_ind_opt_{_i_opt}", use_container_width=True):
                        st.session_state.ind_choice_state = _i_opt
                        st.rerun()
        selected_indicator = st.session_state.get("ind_choice_state", "組合")

        with m_row2[2]:
            active_ma_cnt = sum(1 for _k in ctrl_ma_keys if st.session_state.ma_active_map.get(_k, False))
            with st.popover(f"均線({active_ma_cnt})", use_container_width=True):
                _ma_grid_cols = st.columns(3, gap="small")
                for _idx_m, _m_key in enumerate(ctrl_ma_keys):
                    _is_on = st.session_state.ma_active_map.get(_m_key, False)
                    with _ma_grid_cols[_idx_m % 3]:
                        st.button(
                            f"{'✓' if _is_on else ''}{_m_key}", key=f"m_ma_btn_{_m_key}",
                            use_container_width=True, on_click=_toggle_ma_cb, args=(_m_key,),
                        )

        with m_row2[3]:
            st.button("－", key="m_btn_zoom_out", use_container_width=True, on_click=_step_bar_cb, args=(+1,))
        with m_row2[4]:
            st.button("＋", key="m_btn_zoom_in", use_container_width=True, on_click=_step_bar_cb, args=(-1,))
        with m_row2[5]:
            st.button("◀", key="m_btn_pan_left", use_container_width=True, on_click=_pan_k_cb, args=(+20,))
        with m_row2[6]:
            st.button("▶", key="m_btn_pan_right", use_container_width=True, on_click=_pan_k_cb, args=(-20,))
        with m_row2[7]:
            st.button("最新", key="m_btn_pan_latest", use_container_width=True, on_click=_pan_k_cb, args=(0,))
    else:
        ctrl_cols = st.columns([3.80, 0.42, 0.42, 0.42, 0.42, 0.42, 0.42, 0.42, 0.46, 0.46, 0.36, 0.36, 0.36, 0.36, 0.38])
        with ctrl_cols[0]:
            cur_ind = st.session_state.get("ind_choice_state", "組合")
            picked_ind = st.pills(
                "指標組合", INDICATOR_BUTTONS, default=cur_ind,
                selection_mode="single", label_visibility="collapsed",
                key="ind_pills_main_bar",
            )
            if picked_ind in INDICATOR_BUTTONS:
                st.session_state.ind_choice_state = picked_ind
            selected_indicator = st.session_state.get("ind_choice_state", "組合")

        for i_m, m_key in enumerate(ctrl_ma_keys):
            with ctrl_cols[1 + i_m]:
                is_on = st.session_state.ma_active_map.get(m_key, False)
                st.button(
                    f"✓{m_key}" if is_on else m_key, key=f"ma_btn_{m_key}",
                    use_container_width=True, on_click=_toggle_ma_cb, args=(m_key,),
                )

        with ctrl_cols[10]:
            st.button("－", key="btn_zoom_out", use_container_width=True, on_click=_step_bar_cb, args=(+1,))
        with ctrl_cols[11]:
            st.button("＋", key="btn_zoom_in", use_container_width=True, on_click=_step_bar_cb, args=(-1,))
        with ctrl_cols[12]:
            st.button("◀", key="btn_pan_left", use_container_width=True, on_click=_pan_k_cb, args=(+20,))
        with ctrl_cols[13]:
            st.button("▶", key="btn_pan_right", use_container_width=True, on_click=_pan_k_cb, args=(-20,))
        with ctrl_cols[14]:
            st.button("最新", key="btn_pan_latest", use_container_width=True, on_click=_pan_k_cb, args=(0,))

    if st.session_state.get("show_qt_guide", False):
        st.markdown(
            """
            <div class="qt-guide-box">
                <div class="qt-guide-title">📌 什麼是「Q/T（每筆均量）」？看懂財團大戶進出動向</div>
                <span class="qt-bull-tag">低檔放大（紅字）：</span>代表單筆成交張數急增，財團或主力大戶可能正在低檔吃貨。<br>
                <span class="qt-bear-tag">高檔放大（綠字）：</span>代表高檔出現異常大單換手，需留意大戶逢高出貨風險。
            </div>
            """,
            unsafe_allow_html=True,
        )

    df_k, big_h, sheep_h, cur_vol, cur_20ma, v_ratio = get_continuous_stock_df(
        stock_id,
        target_days=int(st.session_state.k_bars_count),
        period_type=actual_chart_period,
        pan_offset=int(st.session_state.get("k_pan_offset", 0)),
    )

    if df_k is None or df_k.empty:
        st.warning("目前查無 K 線資料，請稍後再試或切換其他股票代碼。")
    else:
        snap = build_bar_analysis_snapshot(df_k, big_h, sheep_h, len(df_k) - 1, selected_indicator, actual_chart_period, stock_id=stock_id)
        hdr_html = " ".join(f'<span style="color:{t["color"]};font-weight:700;">{t["text"]}</span>' for t in snap["header_tokens"])
        st.markdown(
            f'<div style="background:#0a0d12;border:1px solid #334155;border-radius:4px;padding:3px 6px;font-size:11.5px;white-space:nowrap;overflow-x:auto;margin-bottom:2px;">{hdr_html}</div>',
            unsafe_allow_html=True,
        )

        fig_h = 5.4 if IS_MOBILE_UI else 6.1
        fig, axes = plt.subplots(
            4, 1, figsize=(12.8 if not IS_MOBILE_UI else 5.2, fig_h),
            sharex=True,
            gridspec_kw={"height_ratios": [3.2, 1.0, 1.0, 1.0], "hspace": 0.06},
        )
        fig.patch.set_facecolor(BG_COLOR)
        x_idx = np.arange(len(df_k))
        o_arr = df_k["open"].values
        h_arr = df_k["high"].values
        l_arr = df_k["low"].values
        c_arr = df_k["close"].values

        ax_k = axes[0]
        ax_k.set_facecolor(PANEL_BG)
        up_mask = c_arr >= o_arr
        dn_mask = ~up_mask
        ax_k.vlines(x_idx[up_mask], l_arr[up_mask], h_arr[up_mask], color=BAR_UP_COLOR, linewidth=0.8)
        ax_k.vlines(x_idx[dn_mask], l_arr[dn_mask], h_arr[dn_mask], color=BAR_DOWN_COLOR, linewidth=0.8)
        body_h = np.maximum(np.abs(c_arr - o_arr), (h_arr.max() - l_arr.min()) * 0.002)
        body_b = np.minimum(o_arr, c_arr)
        ax_k.bar(x_idx[up_mask], body_h[up_mask], bottom=body_b[up_mask], color=BAR_UP_COLOR, width=0.62, edgecolor=BAR_UP_COLOR, linewidth=0.4)
        ax_k.bar(x_idx[dn_mask], body_h[dn_mask], bottom=body_b[dn_mask], color=BAR_DOWN_COLOR, width=0.62, edgecolor=BAR_DOWN_COLOR, linewidth=0.4)

        for m_key in ["5", "10", "20", "35", "60", "120", "200"]:
            if st.session_state.ma_active_map.get(m_key, False) and f"ma_{m_key}" in df_k.columns:
                ax_k.plot(x_idx, df_k[f"ma_{m_key}"].values, color=MA_COLOR_MAP[m_key], linewidth=MA_LINE_WIDTH + 0.5, label=f"MA{m_key}")

        if st.session_state.ma_active_map.get("布林", False):
            ax_k.plot(x_idx, df_k["boll_up"].values, color="#38BDF8", linewidth=0.8, linestyle="--")
            ax_k.plot(x_idx, df_k["boll_mid"].values, color="#FACC15", linewidth=0.8, linestyle=":")
            ax_k.plot(x_idx, df_k["boll_dn"].values, color="#38BDF8", linewidth=0.8, linestyle="--")

        if st.session_state.ma_active_map.get("分割", False):
            hi_all, lo_all = float(h_arr.max()), float(l_arr.min())
            span_all = hi_all - lo_all
            for fib_r, fib_c in [(0.236, "#94A3B8"), (0.382, "#38BDF8"), (0.5, "#FFFF00"), (0.618, "#00FF66"), (0.786, "#FF9900")]:
                y_fib = hi_all - span_all * fib_r
                ax_k.axhline(y_fib, color=fib_c, linestyle=":", linewidth=0.7, alpha=0.8)

        ax_k.grid(True, color=GRID_COLOR, linestyle=":", linewidth=0.5)
        ax_k.tick_params(axis="y", colors="#E2E8F0", labelsize=8)
        ax_k.yaxis.tick_right()

        for ax_sub in axes[1:]:
            ax_sub.set_facecolor(PANEL_BG)
            ax_sub.grid(True, color=GRID_COLOR, linestyle=":", linewidth=0.5)
            ax_sub.tick_params(axis="y", colors="#E2E8F0", labelsize=7.5)
            ax_sub.yaxis.tick_right()

        if selected_indicator == "組合":
            axes[1].plot(x_idx, df_k["kdj_k"].values, color="#FF00FF", linewidth=0.9)
            axes[1].plot(x_idx, df_k["kdj_d"].values, color="#00FFFF", linewidth=0.9)
            axes[1].plot(x_idx, df_k["kdj_j"].values, color="#FFFFFF", linewidth=0.7)
            osc = df_k["macd_osc"].values
            axes[2].bar(x_idx, osc, color=np.where(osc >= 0, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.6)
            axes[2].plot(x_idx, df_k["macd_dif"].values, color="#FF00FF", linewidth=0.8)
            axes[2].plot(x_idx, df_k["macd_dem"].values, color="#00FFFF", linewidth=0.8)
            axes[3].bar(x_idx, df_k["vol"].values, color=np.where(up_mask, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.65)
            axes[3].plot(x_idx, df_k["vol_ma5"].values, color="#FFFF00", linewidth=0.8)
            axes[3].plot(x_idx, df_k["vol_ma20"].values, color="#FF9900", linewidth=0.8)
        elif selected_indicator == "組合1":
            axes[1].plot(x_idx, df_k["kdj_k"].values, color="#FF00FF", linewidth=0.9)
            axes[1].plot(x_idx, df_k["kdj_d"].values, color="#00FFFF", linewidth=0.9)
            axes[2].plot(x_idx, df_k["rsi_6"].values, color="#FF00FF", linewidth=0.9)
            axes[2].plot(x_idx, df_k["rsi_12"].values, color="#00FF00", linewidth=0.9)
            axes[3].plot(x_idx, df_k["w_r"].values, color="#00FFFF", linewidth=0.9)
            axes[3].axhline(-20, color="#00E64D", linestyle=":", linewidth=0.6)
            axes[3].axhline(-80, color="#FF3333", linestyle=":", linewidth=0.6)
        elif selected_indicator == "組合2":
            axes[1].plot(x_idx, df_k["qt"].values, color="#FFFF00", linewidth=1.0)
            axes[1].plot(x_idx, df_k["qt_ma"].values, color="#00FFFF", linewidth=0.9)
            axes[2].plot(x_idx, big_h[-len(df_k):], color="#FF3333", linewidth=1.1, label="大戶%")
            axes[2].plot(x_idx, sheep_h[-len(df_k):], color="#00E64D", linewidth=1.1, label="羊群%")
            axes[3].bar(x_idx, df_k["qt"].values, color=df_k["qt_color"].tolist(), width=0.65)
            axes[3].plot(x_idx, df_k["qt_ma"].values, color="#00FFFF", linewidth=0.85)
        elif selected_indicator == "組合3":
            osc = df_k["macd_osc"].values
            axes[1].bar(x_idx, osc, color=np.where(osc >= 0, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.6)
            axes[1].plot(x_idx, df_k["macd_dif"].values, color="#FF00FF", linewidth=0.8)
            axes[1].plot(x_idx, df_k["macd_dem"].values, color="#00FFFF", linewidth=0.8)
            axes[2].plot(x_idx, df_k["bias_val"].values, color="#00FFFF", linewidth=0.9)
            axes[2].axhline(0, color="#888888", linestyle="--", linewidth=0.6)
            axes[3].bar(x_idx, df_k["vol"].values, color=np.where(up_mask, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.65)
        else:
            bosc = df_k["band_macd_osc"].values
            axes[1].bar(x_idx, bosc, color=np.where(bosc >= 0, BAR_UP_COLOR, BAR_DOWN_COLOR), width=0.6)
            axes[1].plot(x_idx, df_k["band_macd_dif"].values, color="#FFFF00", linewidth=0.8)
            axes[1].plot(x_idx, df_k["band_macd_dem"].values, color="#FF3333", linewidth=0.8)
            axes[2].plot(x_idx, df_k["band_bias_val_rev"].values, color="#00FFFF", linewidth=0.9)
            axes[2].axhline(0, color="#888888", linestyle="--", linewidth=0.6)
            axes[3].plot(x_idx, df_k["mtm_val"].values, color="#FFFF00", linewidth=0.9)
            axes[3].plot(x_idx, df_k["mtm_ma1"].values, color="#00FF66", linewidth=0.8)

        step_x = max(1, len(df_k) // 8)
        tick_pos = list(range(0, len(df_k), step_x))
        axes[3].set_xticks(tick_pos)
        axes[3].set_xticklabels([str(df_k["date"].iloc[i])[-5:] for i in tick_pos], color="#E2E8F0", fontsize=7.5)
        fig.subplots_adjust(left=0.01, right=0.93, top=0.98, bottom=0.06)
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

elif app_mode == "⚡ 9大策略選股":
    st.markdown('<p class="sub-header-14">⚡ 9大策略選股與籌碼過濾</p>', unsafe_allow_html=True)
    sc1, sc2, sc3 = st.columns([2.2, 1.2, 1.0])
    with sc1:
        picked_strat = st.selectbox("選擇策略", ALL_STRATEGIES, index=ALL_STRATEGIES.index(st.session_state.selected_synth_strat) if st.session_state.selected_synth_strat in ALL_STRATEGIES else 0)
        st.session_state.selected_synth_strat = picked_strat
    with sc2:
        th_val = st.number_input("近1週大戶變動門檻(%)", value=float(st.session_state.chip_1w_threshold_val), step=0.5)
        st.session_state.chip_1w_threshold_val = th_val
    with sc3:
        is_golden = st.selectbox("方向", ["大戶增加 (偏多)", "大戶減少 (偏空)"]) == "大戶增加 (偏多)"

    if st.button("🔍 執行籌碼篩選 (前10名)", type="primary"):
        st.session_state.screened_results = _filter_chip_candidates(is_golden, th_val)

    if st.session_state.screened_results:
        res_df = pd.DataFrame(st.session_state.screened_results)
        st.dataframe(res_df, use_container_width=True, hide_index=True)
        j_col1, j_col2 = st.columns([2, 1])
        with j_col1:
            pick_c = st.selectbox("快速跳轉看圖", [f"{r['代碼']} {r['名稱']}" for r in st.session_state.screened_results])
        with j_col2:
            if st.button("📈 跳轉K線圖", use_container_width=True):
                parts = pick_c.split()
                _jump_to_chart_with_code(parts[0], parts[1] if len(parts) > 1 else "")
    else:
        st.info("請點擊上方按鈕執行篩選。")

elif app_mode == "📋 大戶總表":
    st.markdown('<p class="sub-header-14">📋 大戶與羊群籌碼明細總表</p>', unsafe_allow_html=True)
    df_csv = _try_read_csv_with_data()
    if df_csv is not None and not df_csv.empty:
        st.dataframe(df_csv, use_container_width=True, hide_index=True)
    else:
        st.warning(f"尚未找到有效的 `{SIGNAL_CSV_PATH}` 檔案。")

elif app_mode == "📊 基本面與圖表":
    tab4_fund = fetch_stock_fundamentals(stock_id)
    hist_60 = fetch_raw_history(stock_id, "日線", 60)
    fb_eps4q_raw = _parse_pos_float(str(tab4_fund.get("eps_4q_str", "")).replace("元", ""))
    fb_q_labels = tab4_fund.get("fb_q_labels", [])
    fb_q_vals = tab4_fund.get("fb_q_vals", [])

    if str(stock_id).strip() == "99991":
        bench = load_market_valuation_benchmark_csv()
        st.markdown('<p class="sub-header-14">📊 大盤估值模型（加權指數 99991）</p>', unsafe_allow_html=True)
        if bench:
            base_cap = bench.get("base_cap_t") or 0.0
            base_pts = bench.get("base_idx_pts") or 0.0
            est_prof = bench.get("est_profit_t") or 0.0
            pe_bands = [15.0, 17.5, 20.0, 22.5, 25.0]
            approx_pts = [
                f"{int(round((est_prof * pe / base_cap) * base_pts)):,}" if (base_cap > 0 and base_pts > 0 and est_prof > 0) else "--"
                for pe in pe_bands
            ]
            twii_html = f"""
            <table style="width:100%;border-collapse:collapse;text-align:center;background:#0f172a;color:#f8fafc;font-size:13px;">
              <tr style="background:#1e293b;">
                <th style="border:1px solid #334155;padding:6px;">本益比區間</th>
                <th style="border:1px solid #334155;padding:6px;">15.0x</th>
                <th style="border:1px solid #334155;padding:6px;">17.5x</th>
                <th style="border:1px solid #334155;padding:6px;">20.0x</th>
                <th style="border:1px solid #334155;padding:6px;">22.5x</th>
                <th style="border:1px solid #334155;padding:6px;">25.0x</th>
              </tr>
              <tr>
                <td style="border:1px solid #334155;padding:6px;font-weight:bold;color:#facc15;">概數點位</td>
                <td style="border:1px solid #334155;padding:6px;">{approx_pts[0]}</td>
                <td style="border:1px solid #334155;padding:6px;">{approx_pts[1]}</td>
                <td style="border:1px solid #334155;padding:6px;">{approx_pts[2]}</td>
                <td style="border:1px solid #334155;padding:6px;">{approx_pts[3]}</td>
                <td style="border:1px solid #334155;padding:6px;">{approx_pts[4]}</td>
              </tr>
            </table>
            <div style="margin-top:6px;font-size:12px;color:#94a3b8;">
              基準日期：{bench.get('date','--')} ｜ 基準市值：{base_cap:.2f}兆 ｜ 基準點位：{base_pts:,.0f} ｜ 全年淨利預估：{est_prof:.2f}兆
            </div>
            """
            st.markdown(twii_html, unsafe_allow_html=True)
        else:
            st.info("未偵測到 `data/大盤估值基準.csv`，請先執行大盤估值基準抓取腳本。")
    else:
        render_fundamental_tab_stock(
            stock_id=stock_id,
            stock_name=stock_name,
            tab4_fund=tab4_fund,
            fb_eps4q=fb_eps4q_raw,
            fb_q_labels=fb_q_labels,
            fb_q_vals=fb_q_vals,
            hist_60=hist_60,
        )
