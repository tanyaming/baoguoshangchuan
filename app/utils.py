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
    log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler()]
    )

def get_last_fetch_time():
    if os.path.exists(LAST_TIME_FILE):
        with open(LAST_TIME_FILE, "r", encoding="utf-8") as f:
            t = f.read().strip()
            try:
                # 解析时间并设置为中国时区
                naive_dt = datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
                return TIMEZONE.localize(naive_dt)
            except Exception:
                pass
    # 默认前5分钟
    return get_current_time() - timedelta(minutes=5)

def set_last_fetch_time(dt):
    # 如果传入的是带时区的datetime，转换为中国时区
    if dt.tzinfo is not None:
        dt = dt.astimezone(TIMEZONE)
    else:
        # 如果是naive datetime，假设它是中国时区
        dt = TIMEZONE.localize(dt)

    with open(LAST_TIME_FILE, "w", encoding="utf-8") as f:
        f.write(dt.strftime("%Y-%m-%d %H:%M:%S"))