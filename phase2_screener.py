# 文件名: phase2_screener.py
# 第二阶段股票池筛选模块

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from config import DB_PATH, DAILY_TABLE, RPS_TABLE
from db_utils import get_connection, init_database

# 第二阶段条件参数（可根据初云文章调整）
RPS_THRESHOLD = 87           # RPS(50) 最低要求
MIN_PRICE = 5                # 最低股价（过滤仙股）
MIN_AVG_VOLUME = 2000000     # 最低20日均量（200万，过滤僵尸股）
DISTANCE_FROM_HIGH = 0.25    # 距52周高点最大距离（25%）
MIN_GAIN_FROM_LOW = 0.30     # 较52周低点最小涨幅（30%）

def calculate_phase2(date=None):
    """
    筛选指定日期的第二阶段股票。
    参数:
        date: 目标交易日，格式 '20260420'，默认最新交易日
    返回:
        DataFrame，包含符合条件的股票列表及关键指标
    """
    # 确定目标日期
    conn = get_connection()
    if date is None:
        cur = conn.cursor()
        cur.execute(f"SELECT MAX(trade_date) FROM {DAILY_TABLE}")
        date = cur.fetchone()[0]
    print(f"📅 正在筛选 {date} 的第二阶段股票...")
    
    # 1. 加载目标日期的全市场收盘价和均线数据
    # 为计算均线，需要每只股票往前推至少200个交易日
    start_date = (datetime.strptime(date, '%Y%m%d') - timedelta(days=400)).strftime('%Y%m%d')
    
    # 获取所有股票的最新数据及历史数据
    # 为了性能，分两步：先获取目标日期的股票列表，再批量获取其历史数据
    cur = conn.cursor()
    cur.execute(f"""
        SELECT DISTINCT ts_code FROM {DAILY_TABLE}
        WHERE trade_date = ? AND close >= ? AND vol >= ?
    """, (date, MIN_PRICE, MIN_AVG_VOLUME))
    candidate_codes = [row[0] for row in cur.fetchall()]
    print(f"   初筛通过价格和成交量过滤的股票: {len(candidate_codes)} 只")
    
    if not candidate_codes:
        print("⚠️ 无候选股票")
        return pd.DataFrame()
    
    # 批量获取这些股票的历史数据（用于计算均线和高低点）
    placeholders = ','.join(['?'] * len(candidate_codes))
    df_hist = pd.read_sql(f"""
        SELECT ts_code, trade_date, close, high, low, vol
        FROM {DAILY_TABLE}
        WHERE ts_code IN ({placeholders})
        AND trade_date >= ? AND trade_date <= ?
        ORDER BY ts_code, trade_date
    """, conn, params=candidate_codes + [start_date, date])
    conn.close()
    
    df_hist['trade_date'] = pd.to_datetime(df_hist['trade_date'])
    
    # 2. 加载 RPS 数据（仅目标日期）
    conn = get_connection()
    rps_df = pd.read_sql(f"""
        SELECT ts_code, rps_50, rps_120, rps_250
        FROM {RPS_TABLE}
        WHERE trade_date = ?
    """, conn, params=(date,))
    conn.close()
    
    # 3. 逐只股票检查条件
    results = []
    target_date_dt = datetime.strptime(date, '%Y%m%d')
    
    for ts_code in candidate_codes:
        # 该股票的历史数据
        hist = df_hist[df_hist['ts_code'] == ts_code].sort_values('trade_date')
        if hist.empty:
            continue
        
        # 获取目标日当天的数据
        today = hist[hist['trade_date'] == target_date_dt]
        if today.empty:
            continue
        today_idx = hist.index.get_loc(today.index[0])
        today_close = today['close'].iloc[0]
        
        # 检查是否有足够数据计算200日均线
        if today_idx < 200:
            continue
        
        # --- 计算均线 ---
        ma50 = hist['close'].iloc[today_idx-49:today_idx+1].mean()   # 包含当天，共50天
        ma150 = hist['close'].iloc[today_idx-149:today_idx+1].mean()
        ma200 = hist['close'].iloc[today_idx-199:today_idx+1].mean()
        
        # 条件1：价格位置
        if not (today_close > ma50 > ma150 > ma200):
            continue
        
        # --- 计算52周高低点（约250个交易日）---
        if today_idx >= 250:
            high_52w = hist['high'].iloc[today_idx-249:today_idx+1].max()
            low_52w = hist['low'].iloc[today_idx-249:today_idx+1].min()
        else:
            high_52w = hist['high'].iloc[:today_idx+1].max()
            low_52w = hist['low'].iloc[:today_idx+1].min()
        
        # 条件4：较52周低点涨幅
        if (today_close / low_52w - 1) < MIN_GAIN_FROM_LOW:
            continue
        
        # 条件5：距52周高点距离
        if (1 - today_close / high_52w) > DISTANCE_FROM_HIGH:
            continue
        
        # --- RPS 条件 ---
        rps_row = rps_df[rps_df['ts_code'] == ts_code]
        if rps_row.empty:
            continue
        rps50 = rps_row['rps_50'].iloc[0]
        if pd.isna(rps50) or rps50 < RPS_THRESHOLD:
            continue
        
        # 计算20日均量（用于过滤僵尸股）
        avg_vol_20 = hist['vol'].iloc[max(0, today_idx-19):today_idx+1].mean()
        if avg_vol_20 < MIN_AVG_VOLUME:
            continue
        
        # --- 全部通过，记录 ---
        results.append({
            'ts_code': ts_code,
            'trade_date': date,
            'close': today_close,
            'ma50': ma50,
            'ma150': ma150,
            'ma200': ma200,
            'rps_50': rps50,
            'high_52w': high_52w,
            'low_52w': low_52w,
            'avg_vol_20': avg_vol_20,
            'pct_from_high': (1 - today_close / high_52w) * 100,
            'gain_from_low': (today_close / low_52w - 1) * 100
        })
    
    df_result = pd.DataFrame(results)
    print(f"✅ 第二阶段股票数量: {len(df_result)}")
    return df_result


def save_phase2_result(df, date):
    """将筛选结果存入数据库表 phase2_stocks"""
    if df.empty:
        print("⚠️ 无结果，跳过保存")
        return
    
    conn = get_connection()
    # 创建表（如果不存在）
    conn.execute("""
        CREATE TABLE IF NOT EXISTS phase2_stocks (
            ts_code TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            close REAL,
            ma50 REAL,
            ma150 REAL,
            ma200 REAL,
            rps_50 REAL,
            high_52w REAL,
            low_52w REAL,
            avg_vol_20 REAL,
            pct_from_high REAL,
            gain_from_low REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    """)
    
    # 删除该日期的旧数据（如果存在），然后插入新数据
    conn.execute("DELETE FROM phase2_stocks WHERE trade_date = ?", (date,))
    df.to_sql('phase2_stocks', conn, if_exists='append', index=False)
    conn.commit()
    conn.close()
    print(f"💾 已保存 {len(df)} 只股票到 phase2_stocks 表")


def update_phase2(date=None):
    """每日更新入口：筛选并保存当日第二阶段股票池"""
    df = calculate_phase2(date)
    if df is not None and not df.empty:
        save_phase2_result(df, df['trade_date'].iloc[0])
    return df


if __name__ == "__main__":
    init_database()
    # 直接运行则筛选最新交易日
    df_result = update_phase2()
    if df_result is not None and not df_result.empty:
        print("\n📋 第二阶段股票列表（前20只）:")
        print(df_result[['ts_code', 'close', 'rps_50', 'pct_from_high', 'gain_from_low']].head(20).to_string(index=False))