# 文件名: run_update.py
# 每日一键更新入口

from db_utils import init_database
from data_manager import daily_update, check_data_integrity
from rps_calculator import update_rps   # 新增
from phase2_screener import update_phase2

if __name__ == "__main__":
    # 1. 确保数据库表存在
    init_database()
    
    # 2. 执行原始数据增量更新
    latest_date = daily_update()
    
    # 3. 更新 RPS 数据（新增）
    if latest_date:
        update_rps(target_date=latest_date)
        update_phase2(latest_date)   # 新增：筛选第二阶段股票
    
    # 4. 自动校验（如果距离上次校验超过15天则执行）
    check_data_integrity(force=False)
    
    print(f"🎉 今日数据更新完毕，最新交易日: {latest_date}")
    
    # 可在此处添加：将结果发送到微信/邮件等