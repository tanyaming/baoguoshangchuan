import logging
import os
from datetime import datetime, timedelta
import pytz

LAST_TIME_FILE = "last_fetch_time.txt"

# 设置时区 - 中国标准时间
TIMEZONE = pytz.timezone('Asia/Shanghai')

def get_current_time():
    """获取当前的中国标准时间"""
    return datetime.now(TIMEZONE)

def setup_logging():
    """设置日志配置，同时输出到文件和标准输出"""
    log_level = os.getenv('LOG_LEVEL', 'INFO').upper()

    # 创建日志目录
    log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
    os.makedirs(log_dir, exist_ok=True)

    # 创建格式化器
    formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')

    # 创建根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level, logging.INFO))

    # 清除现有的处理器
    root_logger.handlers.clear()

    # 1. 标准输出处理器（用于 docker logs）
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # 2. 文件处理器（用于持久化日志，带轮转）
    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'app.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # 3. 错误日志文件处理器（带轮转）
    error_handler = RotatingFileHandler(
        os.path.join(log_dir, 'error.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=3,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    root_logger.addHandler(error_handler)

def get_last_fetch_time(last_time_file: str = "last_fetch_time.txt"):
    if os.path.exists(last_time_file):
        with open(last_time_file, "r", encoding="utf-8") as f:
            t = f.read().strip()
            try:
                # 解析时间并设置为中国时区
                naive_dt = datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
                return TIMEZONE.localize(naive_dt)
            except Exception:
                pass
    # 默认前5分钟
    return get_current_time() - timedelta(minutes=5)

def set_last_fetch_time(dt, last_time_file: str = "last_fetch_time.txt"):
    # 如果传入的是带时区的datetime，转换为中国时区
    if dt.tzinfo is not None:
        dt = dt.astimezone(TIMEZONE)
    else:
        # 如果是naive datetime，假设它是中国时区
        dt = TIMEZONE.localize(dt)

    with open(last_time_file, "w", encoding="utf-8") as f:
        f.write(dt.strftime("%Y-%m-%d %H:%M:%S"))