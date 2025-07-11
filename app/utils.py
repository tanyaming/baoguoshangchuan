import logging
import os
from datetime import datetime, timedelta

LAST_TIME_FILE = "last_fetch_time.txt"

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
                return datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
            except Exception:
                pass
    # 默认前5分钟
    return datetime.now() - timedelta(minutes=5)

def set_last_fetch_time(dt):
    with open(LAST_TIME_FILE, "w", encoding="utf-8") as f:
        f.write(dt.strftime("%Y-%m-%d %H:%M:%S")) 