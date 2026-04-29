# 文件名: config.py
# 存放所有配置信息

# --- Tushare 配置 ---
TUSHARE_TOKEN = "40e16e1be480e53f86f1f6c4ffe553284d9edd047c1063805e319ff4"

# --- 数据库配置 ---
DB_PATH = "stocks.db"  # SQLite 数据库文件路径

# --- 股票列表配置 ---
STOCK_LIST_TABLE = "stock_list"      # 存储股票基本信息的表名
DAILY_TABLE = "stock_daily"          # 存储日线行情的表名

# --- API 调用配置 ---
REQUEST_DELAY = 2                    # 每次请求间隔（秒），控制频率
MAX_RETRIES = 3                      # 请求失败最大重试次数
BATCH_SIZE = 100                     # 每下载多少只股票输出一次进度

# --- 数据校验配置 ---
CHECK_INTERVAL_DAYS = 15             # 多久进行一次完整性校验
LAST_CHECK_FILE = "last_check.txt"   # 记录上次校验时间的文件
RPS_TABLE = "rps_daily"          # RPS数据表名

# --- DeepSeek API 配置 ---
DEEPSEEK_API_KEY = "sk-24cf5f22d485420694520df258f099b2"  # 填入你的 DeepSeek API Key
DEEPSEEK_API_BASE = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = "deepseek-chat"                 # 默认模型

# --- AI 可用模型列表 ---
AI_MODELS = [
    {"id": "deepseek-chat", "name": "DeepSeek Chat"},
    {"id": "deepseek-v4-flash", "name": "DeepSeek V4 Flash"},
    {"id": "deepseek-v4-pro", "name": "DeepSeek V4 Pro"},
]