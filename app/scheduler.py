#!/usr/bin/env python3
"""
定时任务服务 - 专门处理订单同步和包裹创建
独立于 Web 服务运行
"""

import time
import schedule
import logging
from datetime import datetime, timedelta
import os
import re
import json

try:
    from .api_client import fetch_orders, create_package, ship_package, query_package
    from .storage import save_orders_to_db, save_packages_to_db
    from .utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time
except ImportError:
    # 当直接运行时使用绝对导入
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from api_client import fetch_orders, create_package, ship_package, query_package
    from storage import save_orders_to_db, save_packages_to_db
    from utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time

def extract_package_numbers(input_string):
    """从输入字符串中提取包裹号并返回一个数组"""
    # 定义正则表达式模式来匹配包裹号
    # 这里假设包裹号的格式为以"ME"开头，后面跟着数字
    pattern = r'包裹号([A-Z0-9]+)'
    # 使用正则表达式查找所有匹配的包裹号
    package_numbers = re.findall(pattern, input_string)
    # 去重并保持原始顺序
    unique_numbers = []
    for num in package_numbers:
        if num not in unique_numbers:
            unique_numbers.append(num)
    return unique_numbers

def create_hedan_group(orders, now) -> list:
    createDict = {}
    for order in orders:
        orderStatus = order.get('status', -1)
        if orderStatus != 0:    # 0 表示待发货
            continue

        group_tag = order.get('groupTag', '')  # 获取合单标识
        if group_tag not in createDict:
            createDict[group_tag] = []
        createDict[group_tag].append(order['subOrderId'])
        #生成合单分组，每组生成唯一 groupId
    create_groups = []
    now_str = now.strftime('%y%m%d%H%M')
    for idx, (group_tag, sub_order_ids) in enumerate(createDict.items(), 1):
        group_id = f"{now_str}{idx:04d}"
        group = {
             "groupId": group_id,
             "orders": [{"subOrderId": sid} for sid in sub_order_ids]
        }
        create_groups.append(group)
    return create_groups

def update_package_data(package_ids):
    """更新包裹单数据"""
    query_package_result = query_package(package_ids=package_ids)
    if query_package_result.get('success') and 'data' in query_package_result:
        save_packages_to_db(query_package_result['data'])
    else:
        print("未能成功获取包裹单数据，返回内容：")

def clean_text(text):
    if not isinstance(text, str):
        return text
    # 过滤掉所有非法的 surrogate 字符
    return text.encode('utf-8', 'surrogatepass').decode('utf-8', 'ignore')

def clean_order(order):
    return {k: clean_text(v) if isinstance(v, str) else v for k, v in order.items()}

def save_orders(orders):
    cleaned_orders = [clean_order(order) for order in orders]
    save_orders_to_db(cleaned_orders)

def job():
    """主要的定时任务逻辑"""
    now = get_current_time()
    # 判断是否为每日23:01的强制执行
    if now.strftime('%H:%M') == '23:01':
        end_time = now.replace(second=0, microsecond=0)
        begin_time = end_time - timedelta(minutes=5)
        logging.info("当前为每日23:01分强制执行任务。")
    else:
        # 优化：用上次拉取的结束时间作为本次的开始时间
        begin_time = get_last_fetch_time()
        end_time = now
    
    logging.info(f"拉取时间段: {begin_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    orders = fetch_orders(begin_time.strftime('%Y-%m-%d %H:%M:%S'), end_time.strftime('%Y-%m-%d %H:%M:%S'))
    logging.info(f"本次拉取订单数: {len(orders)}")

    save_orders(orders)
    logging.info(f"已保存 {len(orders)} 条订单。")
    logging.info(f"本次同步任务完成，总计保存订单数: {len(orders)}")
    
    # 只要不是23:01的强制任务，都更新拉取时间
    if now.strftime('%H:%M') != '23:01':
        set_last_fetch_time(end_time)

    # 合单分组创建
    if orders:
        create_groups = create_hedan_group(orders, now.replace(tzinfo=None))
        print("开始 创建合单分组")
        # 分批，每批最多20个group  
        BATCH_SIZE = 20
        total_groups = len(create_groups)
        for i in range(0, total_groups, BATCH_SIZE):
            batch = create_groups[i:i+BATCH_SIZE]

            create_package_result = create_package(batch) #创建包裹单 创建以后是数组·
            # 修正 packageId 处理方式 
            if create_package_result.get('success') and 'data' in create_package_result:    # 这里是一个数组 里面有多个对象  对单个对象逐个处理

                print(create_package_result['data'])
                for item in create_package_result['data']:

                    package_ids = [] # 包裹单号
                    sub_order_ids = [] # 未取消的子订单号合集
                    cancel_package_ids = [] # 取消的子订单号合集

                    code = item.get('code')
                    if code == "1001" and 'packageId' in item:           #创建包裹单成功
                        package_ids.append(item.get('packageId'))
                    elif code == "9981" and 'groupId' in item:        #用户取消订单  9981 自动作废包裹单+++++++++++++++++++++++++++++++++++++++++++++++
                        # 优化：提取未取消的子订单并重新创建包裹单
                        message = item.get('message', '')
                        # 提取所有被取消的子订单号
                        cancel_sub_order_ids = set(re.findall(r'(\d+)已取消', message))
                        print(f"取消的子订单号合集: {cancel_sub_order_ids}")

                        # 找到当前group下未被取消的子订单号
                        sub_order_ids = [
                            order['subOrderId']
                            for group in batch
                            if group.get('groupId') == item.get('groupId')
                            for order in group['orders']
                            if order['subOrderId'] not in cancel_sub_order_ids
                        ]
                 

                        if sub_order_ids:
                            now_str = now.strftime('%y%m%d%H%M')
                            # 这里groupId可以用原groupId加后缀，避免重复
                            group_id = f"{item.get('groupId')}"
                            new_group = {
                                "groupId": group_id,
                                "orders": [{"subOrderId": sid} for sid in sub_order_ids]
                            }
                            # 重新创建包裹单
                            new_create_package_result = create_package([new_group])
               
                            if new_create_package_result.get('success') and 'data' in new_create_package_result:
                                # 兼容返回为数组或单对象
                                data = new_create_package_result['data']
                                if isinstance(data, list) and data:
                                    package_id = data[0].get('packageId')
                                elif isinstance(data, dict):
                                    package_id = data.get('packageId')
                                else:
                                    package_id = None
                                if package_id:
                                    package_ids.append(package_id)
                                else:
                                    print("未能成功获取包裹单数据，返回内容：", new_create_package_result)
                            
                            else:
                                print("未能成功获取包裹单数据，返回内容：", new_create_package_result)

                    elif code == "9982" and 'groupId' in item: #包裹已经创建
                       
                        package_ids = extract_package_numbers(item.get('message', ''))
                    else:                                             # 其他情况 包裹创建失败
                        print("********************包裹创建失败 返回内容：", item.get('message'))
                        continue
                    # 优先按packageId查询，其次按subOrderId查询
                    if package_ids:
                        update_package_data(package_ids)
                    else: # 如果package_ids为空，则按合单号查询
                        print("package_ids为空，")
                        

            else: 
                print("未能成功获取 packageId，返回内容：")
    else:
        print("orders为空，需要更新本地的包裹单数据")
        pass

def main():
    """主函数 - 启动定时任务调度器"""
    setup_logging()
    logging.info("定时任务服务启动...")
    
    try:
        job()  # 立即执行一次，方便调试
        schedule.every(5).minutes.do(job)
        schedule.every().day.at("23:01").do(job)
        logging.info("订单同步服务启动。")
    except Exception as e:
        logging.error(f"启动定时任务失败: {e}")
    
    # 主循环
    while True:
        try:
            schedule.run_pending()
            time.sleep(1)
        except Exception as e:
            logging.error(f"定时任务执行失败: {e}")
            time.sleep(5)  # 出错时等待更长时间

if __name__ == "__main__":
    main()
