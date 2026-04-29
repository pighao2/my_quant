# 文件名: analysis_toolkit.py
# 基本分析工具箱：筛选、排序、排名、指标计算

import sqlite3
import pandas as pd
from config import DB_PATH, RPS_TABLE

def load_data(ts_code=None, start_date=None, end_date=None, fields='*', join_rps=False):
    """
    从数据库加载数据，类似 Excel 的数据透视表源。
    参数:
        ts_code: 股票代码，如 '600519.SH'，不填则加载全部
        start_date: 起始日期 '20240101'
        end_date: 截止日期
        fields: 需要的字段，默认全部。如果 join_rps=True，fields 应使用 's.column' 形式指定 stock_daily 的字段
        join_rps: 是否自动关联 RPS 数据
    返回:
        DataFrame
    """
    conn = sqlite3.connect(DB_PATH)
    params = []
    
    if join_rps:
        # 构建 JOIN 查询
        base_fields = fields if fields != '*' else 's.*'
        rps_fields = 'r.rps_5, r.rps_10, r.rps_20, r.rps_50, r.rps_120, r.rps_250'
        sql = f"""
            SELECT {base_fields}, {rps_fields}
            FROM stock_daily s
            LEFT JOIN {RPS_TABLE} r ON s.ts_code = r.ts_code AND s.trade_date = r.trade_date
            WHERE 1=1
        """
        # 注意：JOIN 查询中，WHERE 条件中的字段需要加表别名 's.'
        if ts_code:
            sql += " AND s.ts_code = ?"
            params.append(ts_code)
        if start_date:
            sql += " AND s.trade_date >= ?"
            params.append(start_date)
        if end_date:
            sql += " AND s.trade_date <= ?"
            params.append(end_date)
    else:
        sql = f"SELECT {fields} FROM stock_daily WHERE 1=1"
        if ts_code:
            sql += " AND ts_code = ?"
            params.append(ts_code)
        if start_date:
            sql += " AND trade_date >= ?"
            params.append(start_date)
        if end_date:
            sql += " AND trade_date <= ?"
            params.append(end_date)
    
    df = pd.read_sql(sql, conn, params=params)
    conn.close()
    
    # 确定用于排序的日期列名（JOIN 后可能是 'trade_date' 或 's.trade_date'，但 pandas 会去掉表前缀）
    date_col = 'trade_date' if 'trade_date' in df.columns else 's.trade_date'
    if date_col in df.columns:
        df[date_col] = pd.to_datetime(df[date_col])
        # 如果有 ts_code 列则按代码和日期排序
        if 'ts_code' in df.columns:
            df = df.sort_values(['ts_code', date_col])
        else:
            df = df.sort_values(date_col)
    else:
        if 'ts_code' in df.columns:
            df = df.sort_values('ts_code')
    
    return df


def rank_stocks(metric='pct_chg', date=None, ascending=False, top_n=20):
    """
    对某一天的某个指标进行全市场排名。
    例如：找出某日涨幅最大的20只股票。
    """
    if date is None:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT MAX(trade_date) FROM stock_daily")
        date = cur.fetchone()[0]
        conn.close()
    
    df = load_data(start_date=date, end_date=date, fields=f'ts_code,{metric}')
    df = df.sort_values(metric, ascending=ascending)
    return df.head(top_n)


def calculate_rsi(ts_code, period=14, end_date=None):
    """
    计算单只股票的 RSI 指标。
    """
    try:
        import talib
        use_talib = True
    except ImportError:
        import pandas_ta as ta
        use_talib = False

    df = load_data(ts_code=ts_code, fields='ts_code,trade_date,close')
    if end_date:
        df = df[df['trade_date'] <= pd.to_datetime(end_date)]
    
    if use_talib:
        df['RSI'] = talib.RSI(df['close'].values, timeperiod=period)
    else:
        df['RSI'] = ta.rsi(df['close'], length=period)
    return df[['trade_date', 'close', 'RSI']].dropna()


def moving_average(ts_code, windows=[5, 10, 20, 60], end_date=None):
    """
    计算单只股票的多条均线。
    """
    df = load_data(ts_code=ts_code, fields='ts_code,trade_date,close')
    if end_date:
        df = df[df['trade_date'] <= pd.to_datetime(end_date)]
    for w in windows:
        df[f'MA{w}'] = df['close'].rolling(window=w).mean()
    return df[['trade_date', 'close'] + [f'MA{w}' for w in windows]].dropna()


def filter_by_volume(ts_code, volume_ratio=1.5, lookback_days=20, date=None):
    """
    筛选某只股票是否出现放量（当日成交量 > 过去N日均量的 volume_ratio 倍）。
    """
    df = load_data(ts_code=ts_code, fields='ts_code,trade_date,vol')
    if date:
        df = df[df['trade_date'] <= pd.to_datetime(date)]
    df = df.tail(lookback_days + 1)
    if len(df) < 2:
        return False, None
    avg_vol = df['vol'].iloc[:-1].mean()
    today_vol = df['vol'].iloc[-1]
    return today_vol > avg_vol * volume_ratio, today_vol / avg_vol


if __name__ == "__main__":
    # 1. 查看涨幅榜前10
    print("今日涨幅榜前10：")
    print(rank_stocks(metric='pct_chg', top_n=10))
    
    # 2. 计算贵州茅台的 RSI
    print("\n贵州茅台 RSI(14):")
    rsi_df = calculate_rsi('600519.SH')
    print(rsi_df.tail())
    
    # 3. 均线
    print("\n贵州茅台均线:")
    ma_df = moving_average('600519.SH', windows=[20, 60])
    print(ma_df.tail())
    
    # 4. 演示关联 RPS 数据
    print("\n贵州茅台最新数据（含RPS）:")
    df_with_rps = load_data(ts_code='600519.SH', join_rps=True)
    print(df_with_rps.tail(1).to_string())