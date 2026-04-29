# 文件名: rps_calculator.py
# RPS 动量计算模块（初始化 + 每日增量更新）

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime
from config import DB_PATH, RPS_TABLE, DAILY_TABLE
from db_utils import get_connection, save_rps_data, get_rps_latest_date, init_rps_table

# RPS 周期列表
RPS_PERIODS = [5, 10, 20, 50, 120, 250]

def calculate_rps_full():
    """
    初始化：计算全市场所有历史日期的RPS值。
    此函数一次性处理所有历史数据，耗时约5-15分钟。
    """
    print("🚀 开始全量计算 RPS 数据...")
    
    # 1. 从 stock_daily 加载全市场收盘价
    print("📥 正在加载全市场收盘价数据...")
    conn = get_connection()
    df = pd.read_sql(f"SELECT ts_code, trade_date, close FROM {DAILY_TABLE} ORDER BY ts_code, trade_date", conn)
    conn.close()
    
    # 2. 按股票分组，计算各周期涨幅
    print("🧮 正在计算各周期涨幅...")
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    
    # 使用 transform 避免循环，提高效率
    for period in RPS_PERIODS:
        df[f'ret_{period}'] = df.groupby('ts_code')['close'].pct_change(periods=period) * 100
    
    # 3. 按交易日分组，计算排名百分位
    print("📊 正在计算每日排名百分位...")
    rps_dfs = []
    for date, group in df.groupby('trade_date'):
        # 对于每个周期，计算当日排名
        for period in RPS_PERIODS:
            ret_col = f'ret_{period}'
            rps_col = f'rps_{period}'
            # 只对非空值排名
            valid_mask = group[ret_col].notna()
            if valid_mask.sum() > 0:
                group.loc[valid_mask, rps_col] = group.loc[valid_mask, ret_col].rank(pct=True, method='average') * 100
            else:
                group[rps_col] = np.nan
        
        # 提取需要的列
        cols = ['ts_code', 'trade_date'] + [f'rps_{p}' for p in RPS_PERIODS]
        rps_dfs.append(group[cols].copy())
        
        if len(rps_dfs) % 100 == 0:
            print(f"   已处理 {len(rps_dfs)} 个交易日...")
    
    # 合并所有日期
    rps_df = pd.concat(rps_dfs, ignore_index=True)
    rps_df['trade_date'] = rps_df['trade_date'].dt.strftime('%Y%m%d')
    
    # 4. 存入数据库
    print("💾 正在将 RPS 数据写入数据库...")
    init_rps_table()
    # 全量替换（因为是初始化）
    conn = get_connection()
    rps_df.to_sql(RPS_TABLE, conn, if_exists='replace', index=False)
    conn.close()
    
    print(f"✅ RPS 全量计算完成，共 {len(rps_df)} 条记录")


def update_rps(target_date=None):
    """
    每日增量更新：计算指定日期的RPS值（默认最新交易日）。
    """
    # 确定目标日期
    if target_date is None:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(f"SELECT MAX(trade_date) FROM {DAILY_TABLE}")
        target_date = cur.fetchone()[0]
        conn.close()
    
    print(f"🔄 正在更新 {target_date} 的 RPS 数据...")
    
    # 1. 加载目标日期的全市场收盘价
    conn = get_connection()
    df_today = pd.read_sql(f"SELECT ts_code, trade_date, close FROM {DAILY_TABLE} WHERE trade_date = ?", 
                           conn, params=(target_date,))
    if df_today.empty:
        print(f"⚠️ {target_date} 无行情数据，跳过 RPS 更新")
        return
    
    # 2. 加载每只股票 N 日前的收盘价
    # 由于需要 N 日前数据，我们一次性加载所有股票的近期历史数据（最多往前250个交易日）
    all_codes = df_today['ts_code'].tolist()
    # 计算需要的最早日期：target_date 往前推 250 个交易日
    # 简便方法：直接用自然日往前推 400 天，足以覆盖 250 个交易日
    start_date = (datetime.strptime(target_date, '%Y%m%d') - pd.Timedelta(days=400)).strftime('%Y%m%d')
    
    df_hist = pd.read_sql(f"""
        SELECT ts_code, trade_date, close FROM {DAILY_TABLE}
        WHERE ts_code IN ({','.join(['?']*len(all_codes))})
        AND trade_date >= ? AND trade_date <= ?
        ORDER BY ts_code, trade_date
    """, conn, params=all_codes + [start_date, target_date])
    conn.close()
    
    # 3. 为每只股票计算各周期前值
    results = []
    for ts_code in all_codes:
        hist = df_hist[df_hist['ts_code'] == ts_code].sort_values('trade_date')
        if hist.empty:
            continue
        
        # 获取今日收盘价
        today_row = hist[hist['trade_date'] == target_date]
        if today_row.empty:
            continue
        today_close = today_row['close'].iloc[0]
        
        # 获取今日在历史序列中的位置索引
        idx = hist[hist['trade_date'] == target_date].index[0]
        hist_idx = hist.index.get_loc(idx)
        
        # 计算各周期 RPS（先算涨幅，后面再统一排名）
        row = {'ts_code': ts_code, 'trade_date': target_date}
        for period in RPS_PERIODS:
            if hist_idx >= period:
                prev_close = hist.iloc[hist_idx - period]['close']
                ret = (today_close / prev_close - 1) * 100
                row[f'ret_{period}'] = ret
            else:
                row[f'ret_{period}'] = np.nan
        results.append(row)
    
    if not results:
        print(f"⚠️ {target_date} 无有效 RPS 数据")
        return
    
    df_ret = pd.DataFrame(results)
    
    # 4. 计算当日排名百分位
    for period in RPS_PERIODS:
        ret_col = f'ret_{period}'
        rps_col = f'rps_{period}'
        valid_mask = df_ret[ret_col].notna()
        if valid_mask.sum() > 0:
            df_ret.loc[valid_mask, rps_col] = df_ret.loc[valid_mask, ret_col].rank(pct=True, method='average') * 100
        else:
            df_ret[rps_col] = np.nan
    
    # 5. 整理并保存
    rps_cols = ['ts_code', 'trade_date'] + [f'rps_{p}' for p in RPS_PERIODS]
    df_rps = df_ret[rps_cols].copy()
    new_count = save_rps_data(df_rps)
    
    print(f"✅ {target_date} RPS 更新完成，新增 {new_count} 条记录")


if __name__ == "__main__":
    # 作为脚本单独运行时，执行全量初始化（谨慎，耗时较长）
    print("请选择操作：")
    print("1. 全量初始化 RPS（首次运行，耗时5-15分钟）")
    print("2. 更新最新交易日 RPS")
    choice = input("输入 1 或 2: ").strip()
    if choice == '1':
        calculate_rps_full()
    elif choice == '2':
        update_rps()
    else:
        print("无效选择")