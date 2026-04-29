# 文件名: extract_stock_list.py
# 临时脚本：从 stocks.db 中提取股票列表，生成缓存文件

import sqlite3
import pandas as pd
from datetime import datetime

DB_PATH = "stocks.db"
LIST_CACHE_FILE = "stock_list_cache.csv"
LIST_CACHE_META = "stock_list_meta.txt"

print("🔍 正在从 stocks.db 中读取股票列表...")
conn = sqlite3.connect(DB_PATH)

# 假设数据库中的股票列表表名为 stock_list
# 如果表名不同，请自行修改
df = pd.read_sql("SELECT * FROM stock_list", conn)
conn.close()

print(f"✅ 成功读取 {len(df)} 只股票")

# 保存为缓存文件
df.to_csv(LIST_CACHE_FILE, index=False, encoding='utf-8-sig')
with open(LIST_CACHE_META, 'w', encoding='utf-8') as f:
    f.write(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

print(f"✅ 股票列表已缓存至 {LIST_CACHE_FILE}")