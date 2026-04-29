# 文件名: db_utils.py
# 数据库操作工具箱

import sqlite3
import pandas as pd
from config import DB_PATH, STOCK_LIST_TABLE, DAILY_TABLE, RPS_TABLE

def get_connection():
    """获取数据库连接"""
    return sqlite3.connect(DB_PATH)

def init_database():
    """初始化数据库：创建必要的表（如果不存在）"""
    conn = get_connection()
    cursor = conn.cursor()
    
    # 1. 股票列表表
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {STOCK_LIST_TABLE} (
            ts_code TEXT PRIMARY KEY,
            symbol TEXT,
            name TEXT,
            area TEXT,
            industry TEXT,
            list_date TEXT
        )
    """)
    
    # 2. 日线行情表（复合主键防止重复）
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {DAILY_TABLE} (
            ts_code TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            pre_close REAL,
            change REAL,
            pct_chg REAL,
            vol REAL,
            amount REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    """)
    
        # 新增：创建 RPS 表
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {RPS_TABLE} (
            ts_code TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            rps_5 REAL,
            rps_10 REAL,
            rps_20 REAL,
            rps_50 REAL,
            rps_120 REAL,
            rps_250 REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    """)
    
    conn.commit()
    conn.close()
    print("✅ 数据库表初始化完成")

def save_stock_list(df):
    """保存股票列表到数据库（全量替换）"""
    conn = get_connection()
    df.to_sql(STOCK_LIST_TABLE, conn, if_exists='replace', index=False)
    conn.close()

def get_all_stock_codes():
    """从数据库获取所有股票代码"""
    conn = get_connection()
    df = pd.read_sql(f"SELECT ts_code FROM {STOCK_LIST_TABLE}", conn)
    conn.close()
    return df['ts_code'].tolist() if not df.empty else []

def get_latest_date(ts_code):
    """获取某只股票在数据库中的最新交易日期"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"""
        SELECT MAX(trade_date) FROM {DAILY_TABLE} WHERE ts_code = ?
    """, (ts_code,))
    result = cursor.fetchone()[0]
    conn.close()
    return result

def save_daily_data(df):
    """保存日线数据到数据库（追加模式，主键冲突则忽略）"""
    conn = get_connection()
    # 使用 append 模式，并设置 method=None 避免因主键冲突报错
    # SQLite 在 pandas 中默认是 if_exists='append'，冲突时会报错
    # 所以改用先读取已有主键，只插入不存在的记录
    existing_keys = pd.read_sql(f"SELECT ts_code, trade_date FROM {DAILY_TABLE}", conn)
    if not existing_keys.empty:
        # 找出不在已有记录中的数据
        merged = df.merge(existing_keys, on=['ts_code', 'trade_date'], how='left', indicator=True)
        new_data = merged[merged['_merge'] == 'left_only'].drop(columns=['_merge'])
    else:
        new_data = df
    
    if not new_data.empty:
        new_data.to_sql(DAILY_TABLE, conn, if_exists='append', index=False)
    
    conn.close()
    return len(new_data)

def get_missing_dates(ts_code, start_date, end_date):
    """检查某只股票在指定日期区间内缺失的交易日"""
    # 这里需要一个交易日历，暂时用 Tushare 的 trade_cal 接口
    # 具体实现见后文
    pass


# --- 股票列表缓存操作 (在 db_utils.py 文件末尾追加) ---
import os
from datetime import datetime

LIST_CACHE_FILE = "stock_list_cache.csv"
LIST_CACHE_META = "stock_list_meta.txt"

def should_update_stock_list(max_age_days: int = 7) -> bool:
    """检查缓存是否存在以及是否过期 (默认7天)"""
    if not os.path.exists(LIST_CACHE_FILE) or not os.path.exists(LIST_CACHE_META):
        return True
    try:
        with open(LIST_CACHE_META, 'r') as f:
            cache_time_str = f.read().strip()
            cache_time = datetime.strptime(cache_time_str, '%Y-%m-%d %H:%M:%S')
        return (datetime.now() - cache_time).days >= max_age_days
    except:
        return True

def load_stock_list_from_cache():
    """从本地CSV文件加载股票列表"""
    return pd.read_csv(LIST_CACHE_FILE)

def save_stock_list_to_cache(df):
    """保存股票列表到本地CSV文件，并记录时间戳"""
    df.to_csv(LIST_CACHE_FILE, index=False, encoding='utf-8-sig')
    with open(LIST_CACHE_META, 'w', encoding='utf-8') as f:
        f.write(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print(f"✅ 股票列表已缓存至 {LIST_CACHE_FILE}，下次将优先使用。")
    
    # 在 db_utils.py 末尾追加

# --- RPS 数据相关操作 ---
def save_rps_data(df):
    """保存RPS数据到数据库（增量追加，主键冲突则忽略）"""
    conn = get_connection()
    # 读取已有主键，只插入新数据
    existing_keys = pd.read_sql(f"SELECT ts_code, trade_date FROM {RPS_TABLE}", conn)
    if not existing_keys.empty:
        merged = df.merge(existing_keys, on=['ts_code', 'trade_date'], how='left', indicator=True)
        new_data = merged[merged['_merge'] == 'left_only'].drop(columns=['_merge'])
    else:
        new_data = df
    if not new_data.empty:
        new_data.to_sql(RPS_TABLE, conn, if_exists='append', index=False)
    conn.close()
    return len(new_data)

def get_rps_latest_date():
    """获取RPS表中已计算的最新交易日"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT MAX(trade_date) FROM {RPS_TABLE}")
    result = cursor.fetchone()[0]
    conn.close()
    return result

def init_rps_table():
    """创建RPS数据表（如果不存在）"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {RPS_TABLE} (
            ts_code TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            rps_5 REAL,
            rps_10 REAL,
            rps_20 REAL,
            rps_50 REAL,
            rps_120 REAL,
            rps_250 REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    """)
    conn.commit()
    conn.close()