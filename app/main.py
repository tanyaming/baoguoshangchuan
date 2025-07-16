import time
import schedule
from api_client import fetch_orders, create_package, ship_package, query_package
from storage import save_orders_to_db, save_packages_to_db
from utils import setup_logging, get_last_fetch_time, set_last_fetch_time
import logging
from datetime import datetime, timedelta
import os
import re
from flask import Flask, request, jsonify
import threading

app = Flask(__name__)

# 路由注册区
@app.route('/webhook', methods=['GET', 'POST'])
def handle_webhook():
    data = request.json  # 获取POST请求中的JSON数据
    if not data:
        return jsonify({"status": "error", "message": "No data provided"}), 400
    # 处理数据，例如保存到数据库
    print(f"Received data: {data}")
    # 返回成功响应（简道云需要接收成功状态码）
    return jsonify({"status": "success", "message": "Data received"}), 200

# 业务逻辑函数
def job():
    logging.info("开始获取订单数据...")
    now = datetime.now()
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
        createDict = {}
        for order in orders:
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
        print("开始 创建合单分组")
        # 分批，每批最多20个group  
        BATCH_SIZE = 20
        total_groups = len(create_groups)
        for i in range(0, total_groups, BATCH_SIZE):
            batch = create_groups[i:i+BATCH_SIZE]
            print(f"正在处理第 {i//BATCH_SIZE+1}   {len(batch)} 个group")
            print(batch)
            create_package_result = create_package(batch) #创建包裹单 创建以后是数组·
            # 修正 packageId 处理方式 
            if create_package_result.get('success') and 'data' in create_package_result:    # 这里是一个数组 里面有多个对象  对单个对象逐个处理

                

                print(create_package_result['data'])
                for item in create_package_result['data']:
                    print("item++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++")
                    print(item)
                    package_ids = []
                    sub_order_ids = []
                    
                    code = item.get('code')
                    if code == "1001" and 'packageId' in item:        #创建包裹单成功
                        package_ids.append(item.get('packageId'))
                        print("********************包裹创建成功 保存包裹单")
                    elif code == "9981" and 'groupId' in item:        #用户取消订单  9981 自动作废包裹单
                        for group in batch:
                            if group.get('groupId') == item.get('groupId'):
                                sub_order_ids.extend([order['subOrderId'] for order in group['orders']])
                        print(f"********************用户取消订单 需要查询那些是还未取消的订单: {sub_order_ids}")
                    else:                                             # 其他情况 包裹创建失败
                        print("********************包裹创建失败 返回内容：", item.get('message'))
                        continue

                    print(f"本批次生成的 packageId: {package_ids}")
                    print(f"本批次的合单号 subOrderId: {sub_order_ids}")

                    # 优先按packageId查询，其次按subOrderId查询
                    if package_ids:
                        query_package_result = query_package(package_ids=package_ids)
                        print("根据 packageId 查询包裹单结果：")
                        print(query_package_result)
                        if query_package_result.get('success') and 'data' in query_package_result:#
                            save_packages_to_db(query_package_result['data'])
                        else:
                            print("未能成功获取包裹单数据，返回内容：", query_package_result)
                    else: # 如果package_ids为空，则按合单号查询
                        query_package_result = query_package(sub_order_ids=sub_order_ids)
                        print("包裹创建失败 根据 subOrderId 查询包裹单结果：")
                        print(query_package_result)
                        if query_package_result.get('success') and 'data' in query_package_result:
                            print("保存包裹数据：","+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++")
                            save_packages_to_db(query_package_result['data'])
                        else:
                            print("未能成功获取包裹单数据，返回内容：", query_package_result)
            else: 
                print("未能成功获取 packageId，返回内容：", create_package_result)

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

def main():
    setup_logging()
    job()  # 立即执行一次，方便调试
    schedule.every(5).minutes.do(job)
    schedule.every().day.at("23:01").do(job)
    logging.info("订单同步服务启动。")
    while True:
        schedule.run_pending()
        time.sleep(1)

def start_flask():
    app.run(host="0.0.0.0", port=55559, debug=False, use_reloader=False)

if __name__ == "__main__":
    # 启动 Flask 服务线程
    # flask_thread = threading.Thread(target=start_flask)
    # flask_thread.daemon = True
    # flask_thread.start()

    # 启动定时任务主循环
     main()