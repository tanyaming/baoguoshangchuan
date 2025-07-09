import time
import schedule
from api_client import fetch_orders
from storage import save_orders
from utils import setup_logging
import logging
from datetime import datetime, timedelta
import os



def job():
    logging.info("开始获取订单数据...")
    now = datetime.now()
    begin_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = now
    step = timedelta(hours=2)
    t1 = begin_time
    total_orders = 0
    while t1 < end_time:
        t2 = min(t1 + step, end_time)
        logging.info(f"拉取时间段: {t1.strftime('%Y-%m-%d %H:%M:%S')} ~ {t2.strftime('%Y-%m-%d %H:%M:%S')}")
        orders = fetch_orders(t1.strftime('%Y-%m-%d %H:%M:%S'), t2.strftime('%Y-%m-%d %H:%M:%S'))
        logging.info(f"本次拉取订单数: {len(orders)}")
        if orders:
            save_orders(orders)
            logging.info(f"已保存 {len(orders)} 条订单。")
            total_orders += len(orders)
        t1 = t2
    logging.info(f"本次同步任务完成，总计保存订单数: {total_orders}")

def main():
    setup_logging()
    job()  # 立即执行一次，方便调试
    schedule.every(10).minutes.do(job)
    schedule.every().day.at("23:01").do(job)
    logging.info("订单同步服务启动。")
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == "__main__":
    main()