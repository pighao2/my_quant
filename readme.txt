文件名	作用	何时运行
config.py	存放所有配置（Token、路径、参数）	被其他文件引用
db_utils.py	数据库操作工具箱（建表、增删改查）	被其他文件调用
data_manager.py	核心管家：初始化、每日更新、数据校验	手动或定时执行
run_update.py	启动入口：一键执行每日更新+校验	每天收盘后手动运行

第一次使用（初始化）
将四个文件都创建在 D:\my_quant 文件夹下。

打开 config.py，填入你的 Tushare Token。

打开命令行，进入 D:\my_quant，运行以下命令进行全量下载：

cmd
python -c "from db_utils import init_database; init_database(); from data_manager import download_all_history; download_all_history()"
（这条命令较长，你也可以新建一个 init.py 文件，内容为上述代码，然后运行 python init.py）

日常使用（增量更新）
每天收盘后（15:00之后），双击 run_update.py 或在命令行执行：

cmd
python run_update.py
系统会自动：

检查最新交易日

只下载缺失的数据

每15天自动做一次完整性校验

📌 特别说明：手动更新 vs 定时任务
run_update.py 设计为手动运行，符合你的需求（Tushare数据在15:00-17:00更新，你可以选择在这个时间段手动执行）。

如果你以后想全自动，只需在 Windows 的“任务计划程序”中设置每天16:00执行 python D:\my_quant\run_update.py 即可。

✅ 总结
这套设计解决了你提出的所有问题：

增量更新：通过查询本地最新日期，只下载新增部分。

API优化：添加重试机制和请求间隔控制。

数据质量校验：每15天自动触发一次完整性检查，并输出缺失报告。

代码结构清晰：四个文件各司其职，即使你是小白，也能清楚地知道每段代码放在哪里。