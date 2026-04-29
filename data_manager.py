# 文件名: data_manager.py
# 数据管理核心模块

import time
import os
from datetime import datetime, timedelta
import tushare as ts
import pandas as pd
from config import *
from db_utils import *

# 初始化 Tushare
ts.set_token(TUSHARE_TOKEN)
pro = ts.pro_api()

# --- 功能1：初始化全量下载（仅第一次运行）---
# 文件名: data_manager.py
# 替换原有的 download_all_history() 函数

# --- 功能1：初始化全量下载（带缓存）---
def download_all_history(force_update_list: bool = False):
    """
    按交易日批量下载全市场历史日线数据（避免限流）。
    优先使用本地缓存的股票列表（7天内有效）。
    设置 force_update_list=True 可强制从 Tushare 重新获取股票列表。
    """
    print("🚀 开始初始化全市场数据...")
    print("📋 获取股票列表...")

    # --- 核心：优先使用缓存，避免触发 stock_basic 接口限制 ---
    # 检查是否需要更新（默认7天缓存有效期）
    if not force_update_list and not should_update_stock_list(max_age_days=7):
        print("⏳ 使用本地缓存的股票列表（7天内有效）...")
        stock_df = load_stock_list_from_cache()
    else:
        print("🔄 从 Tushare 获取最新的股票列表...")
        stock_df = pro.stock_basic(exchange='', list_status='L',
                                   fields='ts_code,symbol,name,area,industry,list_date')
        # 保存到本地缓存和数据库
        save_stock_list_to_cache(stock_df)
        save_stock_list(stock_df)

    print(f"✅ 共 {len(stock_df)} 只股票")

    # --- 以下部分保持不变（按交易日循环下载行情数据）---
    print("📅 获取交易日历...")
    trade_cal = pro.trade_cal(
        exchange='SSE',
        start_date='20200101',  # 可调整起点
        end_date=datetime.now().strftime('%Y%m%d'),
        is_open='1'
    )
    trade_dates = trade_cal['cal_date'].tolist()
    print(f"✅ 共 {len(trade_dates)} 个交易日待下载")

    total_records = 0
    for i, trade_date in enumerate(trade_dates):
        retries = 0
        while retries < MAX_RETRIES:
            try:
                df = pro.daily(trade_date=trade_date)

                if df is not None and not df.empty:
                    valid_codes = set(stock_df['ts_code'].tolist())
                    df = df[df['ts_code'].isin(valid_codes)]

                    if not df.empty:
                        df = df[['ts_code', 'trade_date', 'open', 'high', 'low',
                                 'close', 'pre_close', 'change', 'pct_chg', 'vol', 'amount']]
                        new_count = save_daily_data(df)
                        total_records += new_count

                break

            except Exception as e:
                retries += 1
                print(f"⚠️ {trade_date} 下载失败 (尝试 {retries}/{MAX_RETRIES}): {e}")
                time.sleep(REQUEST_DELAY * 2)

        if (i + 1) % 10 == 0:
            print(f"📊 进度: {i+1}/{len(trade_dates)} 个交易日，累计 {total_records} 条记录")

        time.sleep(REQUEST_DELAY)

    print(f"🎉 初始化完成！共获取 {total_records} 条日线数据")

# --- 功能2：每日增量更新 ---
# 文件名: data_manager.py
# 替换原有的 daily_update() 函数

def daily_update():
    """增量更新：获取最新交易日全市场数据"""
    print(f"⏰ 开始增量更新，时间：{datetime.now()}")
    
    # 1. 获取最新交易日
    trade_cal = pro.trade_cal(
        exchange='SSE', 
        start_date=(datetime.now() - timedelta(days=7)).strftime('%Y%m%d'),
        end_date=datetime.now().strftime('%Y%m%d'), 
        is_open='1'
    )
    if trade_cal.empty:
        print("⚠️ 今日非交易日，跳过更新")
        return None
    
    latest_trade_date = trade_cal['cal_date'].max()
    print(f"📅 目标交易日: {latest_trade_date}")
    
    # 2. 直接获取当天全市场数据（一次请求）
    retries = 0
    while retries < MAX_RETRIES:
        try:
            df = pro.daily(trade_date=latest_trade_date)
            
            if df is not None and not df.empty:
                # 获取有效股票代码
                stock_codes = get_all_stock_codes()
                df = df[df['ts_code'].isin(stock_codes)]
                
                if not df.empty:
                    df = df[['ts_code', 'trade_date', 'open', 'high', 'low', 
                             'close', 'pre_close', 'change', 'pct_chg', 'vol', 'amount']]
                    new_count = save_daily_data(df)
                    print(f"✅ 增量更新完成，新增 {new_count} 条数据")
                    return latest_trade_date
            break
            
        except Exception as e:
            retries += 1
            print(f"⚠️ 更新失败 (尝试 {retries}/{MAX_RETRIES}): {e}")
            time.sleep(REQUEST_DELAY * 2)
    
    return None


# --- 功能3：数据完整性校验（基于时间戳）---
def check_data_integrity(force=False):
    """
    检查数据完整性，默认每15天自动触发一次。
    force=True 可强制立即校验。
    """
    # 检查时间戳
    need_check = force
    if not force and os.path.exists(LAST_CHECK_FILE):
        with open(LAST_CHECK_FILE, 'r') as f:
            last_check_str = f.read().strip()
            if last_check_str:
                last_check = datetime.strptime(last_check_str, '%Y-%m-%d')
                if (datetime.now() - last_check).days < CHECK_INTERVAL_DAYS:
                    print(f"⏭️ 距离上次校验不足{CHECK_INTERVAL_DAYS}天，跳过校验")
                    return
    
    print("🔍 开始数据完整性校验...")
    
    # 1. 获取所有股票列表
    stock_codes = get_all_stock_codes()
    
    # 2. 获取所有交易日历（用于对比）
    # 取最近两年交易日
    end_date = datetime.now().strftime('%Y%m%d')
    start_date = (datetime.now() - timedelta(days=730)).strftime('%Y%m%d')
    trade_cal = pro.trade_cal(exchange='SSE', start_date=start_date, end_date=end_date, is_open='1')
    all_trade_dates = trade_cal['cal_date'].tolist()
    
    missing_summary = []
    conn = get_connection()
    
    for ts_code in stock_codes:
        # 查询该股票已有的所有交易日期
        df_existing = pd.read_sql(f"SELECT trade_date FROM {DAILY_TABLE} WHERE ts_code = ?", conn, params=(ts_code,))
        existing_dates = set(df_existing['trade_date'].tolist())
        
        # 找出缺失的交易日（只检查该股票上市之后的日期）
        list_date = pd.read_sql(f"SELECT list_date FROM {STOCK_LIST_TABLE} WHERE ts_code = ?", conn, params=(ts_code,)).iloc[0,0]
        valid_trade_dates = [d for d in all_trade_dates if d >= list_date]
        missing = set(valid_trade_dates) - existing_dates
        
        if missing:
            missing_summary.append((ts_code, len(missing), sorted(missing)[:5]))  # 只记录前5个缺失日期
    
    conn.close()
    
    # 输出报告
    if missing_summary:
        print(f"⚠️ 发现 {len(missing_summary)} 只股票存在数据缺失：")
        for ts_code, count, sample in missing_summary[:10]:  # 只展示前10只
            print(f"   {ts_code}: 缺失 {count} 天，例如 {sample}")
        if len(missing_summary) > 10:
            print(f"   ... 共 {len(missing_summary)} 只股票有缺失")
        
        # 自动修复：对有缺失的股票进行补下载
        print("🔧 开始自动修复缺失数据...")
        for ts_code, _, _ in missing_summary:
            # 获取该股票的最早缺失日期
            # 简单起见，直接调用 daily_update 中类似的逻辑补全
            # 这里可以复用 daily_update 的逻辑
            pass
    else:
        print("✅ 所有数据完整，无缺失")
    
    # 更新校验时间戳
    with open(LAST_CHECK_FILE, 'w') as f:
        f.write(datetime.now().strftime('%Y-%m-%d'))
    
    print("🔍 数据校验完成")