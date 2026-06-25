#!/usr/bin/env python3
"""
定时任务服务 - 专门处理订单同步和包裹创建
独立于 Web 服务运行
"""

import time
import schedule
import logging
import sys
from datetime import datetime, timedelta
import os
import re
import json
import logging
try:
    from .api_client import fetch_orders, create_package, ship_package, query_package
    from .storage import save_packages_to_db
    from .utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time
except ImportError:
    # 当直接运行时使用绝对导入
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from api_client import fetch_orders, create_package, ship_package, query_package
    from storage import save_packages_to_db
    from utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time

# 获取日志记录器
logger = logging.getLogger(__name__)

startTimeStr = "15:00:00"
endTimeStr = "23:15:00"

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

# 验证group中的orders是否具有相同的deliveryTime
def validate_group_delivery_time(group, orders):
    """
    验证group中的orders是否具有相同的deliveryTime
    
    Args:
        group: 包含orders的group字典
        orders: 原始订单列表
    
    Returns:
        tuple: (is_valid, delivery_time, error_msg)
    """
    delivery_times = set()
    for order in orders:
        if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
            delivery_times.add(order.get('deliveryTime', ''))
    
    if len(delivery_times) == 1:
        return True, list(delivery_times)[0], None
    else:
        return False, None, f"group {group.get('groupId', 'unknown')} 中存在不同的deliveryTime: {delivery_times}"

def create_hedan_group(orders, now) -> list:
    createDict = {}
    large_orders = []  # 存储size为"大"的订单，需要单独创建包裹单
    
    for order in orders:
        group_tag = order.get('groupTag', '')  # 获取合单标识
        delivery_time = order.get('deliveryTime', '')  # 获取配送时间
        size = order.get('size', '').strip()  # 获取订单尺寸
        
        # logging.info(f"商品的大小属性是++++++++++++++++++++++++++++++++++++++++++++++++： {size} ")
        # logging.info(f"商品的group_tag属性是++++++++++++++++++++++++++++++++++++++++++++++++： {group_tag} ")
   

        # 判断订单尺寸，如果是"大"则单独处理
        if size == "大":
            large_orders.append(order)
            logging.info(f"订单 {order.get('subOrderId')} 尺寸为'大'，将单独创建包裹单")
            continue
        
        # 对于非"大"尺寸的订单，使用groupTag、deliveryTime和size的组合作为分组键
        # 添加size到分组键中，确保不同尺寸的订单不会混合
        group_key = f"{group_tag}_{delivery_time}_{size}"
        
        if group_key not in createDict:
            createDict[group_key] = []
        createDict[group_key].append(order)
        
    #生成合单分组，每组生成唯一 groupId
    create_groups = []
    now_str = now.strftime('%y%m%d%H%M')
    group_idx = 1
    
    # 首先处理尺寸为"大"的订单，每个订单单独创建一个包裹单
    for large_order in large_orders:
        group_id = f"{now_str}{group_idx:04d}"
        group_idx += 1
        
        large_group = {
            "groupId": group_id,
            "orders": [{"subOrderId": large_order['subOrderId']}],
            "deliveryTime": large_order.get('deliveryTime', ''),
            "size": large_order.get('size', ''),
            "groupType": "large_size"  # 标记为大尺寸单独包裹
        }
        create_groups.append(large_group)
        logging.info(f"创建大尺寸单独包裹 {group_id}，订单: {large_order.get('subOrderId')}，deliveryTime: {large_order.get('deliveryTime', '')}")
    
    # 然后处理普通尺寸的订单分组
    for group_key, group_orders in createDict.items():
        group_id = f"{now_str}{group_idx:04d}"
        group_idx += 1
        
        # 验证该组中所有订单的deliveryTime和size是否相同
        delivery_times = set(order.get('deliveryTime', '') for order in group_orders)
        sizes = set(order.get('size', '').strip() for order in group_orders)
        
        if len(delivery_times) > 1:
            logging.warning(f"警告：group {group_id} 中存在不同的deliveryTime: {delivery_times}")
            # 如果存在不同的deliveryTime，需要进一步细分
            sub_groups = {}
            for order in group_orders:
                dt = order.get('deliveryTime', '')
                if dt not in sub_groups:
                    sub_groups[dt] = []
                sub_groups[dt].append(order)
            
            # 为每个不同的deliveryTime创建单独的子组
            for sub_idx, (dt, sub_orders) in enumerate(sub_groups.items(), 1):
                sub_group_id = f"{group_id}_{sub_idx:02d}"
                sub_group = {
                    "groupId": sub_group_id,
                    "orders": [{"subOrderId": order['subOrderId']} for order in sub_orders],
                    "deliveryTime": dt,
                    "size": sub_orders[0].get('size', '').strip() if sub_orders else '',
                    "groupType": "normal_size"
                }
                create_groups.append(sub_group)
                logging.info(f"创建子组 {sub_group_id}，deliveryTime: {dt}，size: {sub_orders[0].get('size', '')}，订单数: {len(sub_orders)}")
        else:
            # 所有订单的deliveryTime都相同
            group_size = list(sizes)[0] if sizes else ''
            group = {
                "groupId": group_id,
                "orders": [{"subOrderId": order['subOrderId']} for order in group_orders],
                "deliveryTime": list(delivery_times)[0],
                "size": group_size,
                "groupType": "normal_size"
            }
            create_groups.append(group)
            logging.info(f"创建组 {group_id}，deliveryTime: {list(delivery_times)[0]}，size: {group_size}，订单数: {len(group_orders)}")
    
    return create_groups

def update_package_data(package_ids, account_key: str = "default"):
    """更新包裹单数据"""
    query_package_result = query_package(package_ids=package_ids, account_key=account_key)
    if query_package_result.get('success') and 'data' in query_package_result:
        save_packages_to_db(query_package_result['data'], account_key=account_key)
    else:
        logger.info(f"[{account_key}] 未能成功获取包裹单数据")

def clean_text(text):
    if not isinstance(text, str):
        return text
    # 过滤掉所有非法的 surrogate 字符
    return text.encode('utf-8', 'surrogatepass').decode('utf-8', 'ignore')

def clean_order(order):
    return {k: clean_text(v) if isinstance(v, str) else v for k, v in order.items()}

# 业务逻辑函数
def job(account_key: str = "default", last_time_file: str = "last_fetch_time.txt"):
    """
    定时任务执行函数
    核心规则：
    - 每日 18:00:00 首次执行，拉取前一日 23:00 至当日 18:00 的订单
    - 后续每 5 分钟执行一次，拉取上次执行结束时间至当前时间的订单
    - 22:59:59 前最后一次执行，确保不超过暂停时间
    - 仅在 18:00:00 至 22:59:59 时间范围内执行
    
    新业务逻辑：
    - 订单数据不再存入本地 MySQL，直接同步到简道云表单
    - 新数据新增，已有数据更新
    - 原有的合单创建包裹单逻辑保留不变
    
    :param account_key: 账号标识，用于区分不同供应商
    :param last_time_file: 上次拉取时间记录文件路径
    """
    try:
        from .utils import get_last_fetch_time as _get_last, set_last_fetch_time as _set_last
    except ImportError:
        from utils import get_last_fetch_time as _get_last, set_last_fetch_time as _set_last
    
    now = get_current_time()
    current_time_str = now.strftime('%H:%M:%S')
    
    # 时间范围检查：仅在 18:00:00 至 22:59:59 之间执行
    if current_time_str < startTimeStr or current_time_str > endTimeStr:
        logging.debug(f"[{account_key}] 当前时间 {current_time_str} 不在执行时间范围内（{startTimeStr} ~ {endTimeStr}），跳过执行")
        return
    
    # 判断是否为每日 18:00:00 的首次执行
    if current_time_str == startTimeStr:
        # 首次执行：拉取前一日 23:00 至当日 18:00 的订单
        begin_time = _get_last(last_time_file)
        end_time = now 
        logging.info(f"[{account_key}] 首次执行（{startTimeStr}）：拉取 {begin_time.strftime('%Y-%m-%d %H:%M:%S')} 至 {end_time.strftime('%Y-%m-%d %H:%M:%S')} 的订单")
    elif current_time_str == endTimeStr:
        begin_time = _get_last(last_time_file)
        end_time = now
        logging.info(f"[{account_key}] 最后一次执行（{endTimeStr}）：拉取从上次执行结束时间至 {endTimeStr} 的订单")
    else:
        # 后续每 5 分钟执行一次：拉取上次执行结束时间至当前时间的订单
        begin_time = _get_last(last_time_file)
        end_time = now
        logging.info(f"[{account_key}] 后续执行（每 5 分钟）：拉取增量订单")
    
    logging.info(f"[{account_key}] 拉取时间段: {begin_time.strftime('%Y-%m-%d %H:%M:%S')} ~ {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    
    orders = fetch_orders(begin_time.strftime('%Y-%m-%d %H:%M:%S'), end_time.strftime('%Y-%m-%d %H:%M:%S'), account_key=account_key)
    logging.info(f"[{account_key}] 本次拉取订单数: {len(orders)}")

    # ========== 新逻辑：同步订单到简道云表单 ==========
    if orders:
        cleaned_orders = [clean_order(order) for order in orders]
        try:
            from .jiandaoyun import sync_orders_to_form
        except ImportError:
            from jiandaoyun import sync_orders_to_form
        
        sync_result = sync_orders_to_form(cleaned_orders)
        logging.info(f"[{account_key}] 简道云同步结果: 新增 {sync_result.get('created', 0)}, "
                     f"更新 {sync_result.get('updated', 0)}, "
                     f"跳过 {sync_result.get('skipped', 0)}, "
                     f"失败 {sync_result.get('failed', 0)}")
    
    _set_last(end_time, last_time_file)    #更新拉取时间

    # 合单分组创建包裹单
    if updated_orders:
        create_groups = create_hedan_group(updated_orders, now)
        logging.info(f"[{account_key}] 开始创建合单分组，共 {len(create_groups)} 个组")

        validated_groups = []
        for group in create_groups:
            is_valid, delivery_time, error_msg = validate_group_delivery_time(group, updated_orders)
            if is_valid:
                validated_groups.append(group)
            else:
                logging.error(f"[{account_key}] 验证失败：{error_msg}")
                sub_groups = {}
                for order in updated_orders:
                    if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                        dt = order.get('deliveryTime', '')
                        if dt not in sub_groups:
                            sub_groups[dt] = []
                        sub_groups[dt].append(order['subOrderId'])
                for dt, sub_order_ids in sub_groups.items():
                    validated_groups.append({"groupId": f"{group['groupId']}_{dt}", "orders": [{"subOrderId": sid} for sid in sub_order_ids]})

        BATCH_SIZE = 20
        delivery_time_groups = {}
        for group in validated_groups:
            delivery_times = set()
            for order in updated_orders:
                if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                    delivery_times.add(order.get('deliveryTime', ''))
            if len(delivery_times) == 1:
                dt = list(delivery_times)[0]
                delivery_time_groups.setdefault(dt, []).append(group)

        for delivery_time, groups_with_same_time in delivery_time_groups.items():
            logging.info(f"[{account_key}] 处理deliveryTime: {delivery_time}，{len(groups_with_same_time)} 个groups")
            for i in range(0, len(groups_with_same_time), BATCH_SIZE):
                batch = groups_with_same_time[i:i+BATCH_SIZE]
                final_batch = []
                for group in batch:
                    is_valid, gdt, err = validate_group_delivery_time(group, updated_orders)
                    if is_valid and gdt == delivery_time:
                        final_batch.append(group)
                if not final_batch:
                    continue
                create_result = create_package(final_batch, account_key=account_key)
                if create_result.get('success') and 'data' in create_result:
                    for item in create_result['data']:
                        package_ids = []
                        code = item.get('code')
                        if code == "1001" and 'packageId' in item:
                            package_ids.append(item.get('packageId'))
                        elif code == "9982" and 'groupId' in item:
                            package_ids = extract_package_numbers(item.get('message', ''))
                        else:
                            continue
                        if package_ids:
                            qr = query_package(package_ids=package_ids, account_key=account_key)
                            if qr.get('success') and 'data' in qr:
                                save_packages_to_db(qr['data'], account_key=account_key)
                else:
                    logging.error(f"[{account_key}] create_package 失败: {create_result.get('message')}")

        

    # # 合单分组创建 - 使用更新后的订单数据
    # if updated_orders:
    #     create_groups = create_hedan_group(updated_orders, now)
    #     logger.info("开始 创建合单分组")
        
    #     # 验证每个group中的orders都具有相同的deliveryTime
    #     validated_groups = []
    #     for group in create_groups:
    #         is_valid, delivery_time, error_msg = validate_group_delivery_time(group, updated_orders)
            
    #         if is_valid:
    #             validated_groups.append(group)
    #             logging.info(f"验证通过：group {group['groupId']}，deliveryTime: {delivery_time}")
    #         else:
    #             logging.error(f"验证失败：{error_msg}")
    #             # 如果验证失败，按deliveryTime重新分组
    #             sub_groups = {}
    #             for order in updated_orders:
    #                 if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
    #                     dt = order.get('deliveryTime', '')
    #                     if dt not in sub_groups:
    #                         sub_groups[dt] = []
    #                     sub_groups[dt].append(order['subOrderId'])
                
    #             for dt, sub_order_ids in sub_groups.items():
    #                 sub_group = {
    #                     "groupId": f"{group['groupId']}_{dt}",
    #                     "orders": [{"subOrderId": sid} for sid in sub_order_ids]
    #                 }
    #                 validated_groups.append(sub_group)
    #                 logging.info(f"重新分组：{sub_group['groupId']}，deliveryTime: {dt}")
        
    #     # 分批，每批最多20个group  
    #     BATCH_SIZE = 20
    #     total_groups = len(validated_groups)
        
    #     # 按deliveryTime对groups进行分组
    #     delivery_time_groups = {}
    #     for group in validated_groups:
    #         # 获取该group中所有订单的deliveryTime
    #         delivery_times = set()
    #         for order in updated_orders:
    #             if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
    #                 delivery_times.add(order.get('deliveryTime', ''))
            
    #         if len(delivery_times) == 1:
    #             delivery_time = list(delivery_times)[0]
    #             if delivery_time not in delivery_time_groups:
    #                 delivery_time_groups[delivery_time] = []
    #             delivery_time_groups[delivery_time].append(group)
    #             logging.info(f"按deliveryTime分组：{delivery_time}，group: {group['groupId']}")
    #         else:
    #             logging.error(f"验证失败：group {group['groupId']} 中存在不同的deliveryTime: {delivery_times}")
        
    #     # 为每个不同的deliveryTime分别调用创建包裹单接口
    #     for delivery_time, groups_with_same_time in delivery_time_groups.items():
    #         logging.info(f"开始处理deliveryTime: {delivery_time}，共 {len(groups_with_same_time)} 个groups")
            
    #         # 分批处理相同deliveryTime的groups
    #         for i in range(0, len(groups_with_same_time), BATCH_SIZE):
    #             batch = groups_with_same_time[i:i+BATCH_SIZE]
    #             logging.info(f"处理批次 {i//BATCH_SIZE + 1}，包含 {len(batch)} 个groups，deliveryTime: {delivery_time}")
                
    #             # 最终验证：确保batch中每个group的orders都具有相同的deliveryTime
    #             final_validated_batch = []
    #             for group in batch:
    #                 is_valid, group_delivery_time, error_msg = validate_group_delivery_time(group, updated_orders)
                    
    #                 if is_valid and group_delivery_time == delivery_time:
    #                     final_validated_batch.append(group)
    #                     logging.info(f"最终验证通过：group {group['groupId']}，deliveryTime: {group_delivery_time}")
    #                 else:
    #                     logging.error(f"最终验证失败：{error_msg}")
    #                     # 跳过这个group，不创建包裹单
    #                     continue
                
    #             if not final_validated_batch:
    #                 logging.warning(f"批次 {i//BATCH_SIZE + 1} 中没有有效的group，跳过创建包裹单")
    #                 continue

    #             # 调试日志：显示将要传递的batch数据
    #             logging.info(f"准备调用create_package接口，deliveryTime: {delivery_time}")
    #             logging.info(f"batch包含 {len(final_validated_batch)} 个groups:")
    #             for group in final_validated_batch:
    #                 logging.info(f"  - groupId: {group['groupId']}, orders: {len(group['orders'])}")
                
    #             # 最终验证：确保整个batch中所有订单的deliveryTime都相同
    #             all_delivery_times = set()
    #             for group in final_validated_batch:
    #                 for order in updated_orders:
    #                     if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
    #                         all_delivery_times.add(order.get('deliveryTime', ''))
                
    #             if len(all_delivery_times) == 1:
    #                 logging.info(f"✅ 最终验证通过：整个batch的deliveryTime一致: {list(all_delivery_times)[0]}")
    #             else:
    #                 logging.error(f"❌ 最终验证失败：整个batch中存在不同的deliveryTime: {all_delivery_times}")
    #                 continue

    #             create_package_result = create_package(final_validated_batch) #创建包裹单 创建以后是数组·
    #             # 修正 packageId 处理方式 
    #             if create_package_result.get('success') and 'data' in create_package_result:    # 这里是一个数组 里面有多个对象  对单个对象逐个处理

    #                 logger.info(create_package_result['data'])
    #                 for item in create_package_result['data']:

    #                     package_ids = [] # 包裹单号
    #                     sub_order_ids = [] # 未取消的子订单号合集
    #                     cancel_package_ids = [] # 取消的子订单号合集

    #                     code = item.get('code')
    #                     if code == "1001" and 'packageId' in item:           #创建包裹单成功
    #                         package_ids.append(item.get('packageId'))
    #                     elif code == "9981" and 'groupId' in item:        #用户取消订单  9981 自动作废包裹单+++++++++++++++++++++++++++++++++++++++++++++++
    #                         # 优化：提取未取消的子订单并重新创建包裹单
    #                         message = item.get('message', '')
    #                         # 提取所有被取消的子订单号
    #                         cancel_sub_order_ids = set(re.findall(r'(\d+)已取消', message))
    #                         logger.info(f"取消的子订单号合集: {cancel_sub_order_ids}")

    #                         # 找到当前group下未被取消的子订单号
    #                         sub_order_ids = [
    #                             order['subOrderId']
    #                             for group in batch
    #                             if group.get('groupId') == item.get('groupId')
    #                             for order in group['orders']
    #                             if order['subOrderId'] not in cancel_sub_order_ids
    #                         ]
                 
    #                         if sub_order_ids:
    #                             now_str = now.strftime('%y%m%d%H%M')
    #                             # 这里groupId可以用原groupId加后缀，避免重复
    #                             group_id = f"{item.get('groupId')}"
    #                             new_group = {
    #                                 "groupId": group_id,
    #                                 "orders": [{"subOrderId": sid} for sid in sub_order_ids]
    #                             }
    #                             # 重新创建包裹单
    #                             new_create_package_result = create_package([new_group])
               
    #                             if new_create_package_result.get('success') and 'data' in new_create_package_result:
    #                                 # 兼容返回为数组或单对象
    #                                 data = new_create_package_result['data']
    #                                 if isinstance(data, list) and data:
    #                                     package_id = data[0].get('packageId')
    #                                 elif isinstance(data, dict):
    #                                     package_id = data.get('packageId')
    #                                 else:
    #                                     package_id = None
    #                                 if package_id:
    #                                     package_ids.append(package_id)
    #                                 else:
    #                                     logger.info(f"未能成功获取包裹单数据，返回内容：{new_create_package_result}")
                                
    #                             else:
    #                                 logger.info(f"未能成功获取包裹单数据，返回内容：{new_create_package_result}")

    #                     elif code == "9982" and 'groupId' in item: #包裹已经创建
                           
    #                         package_ids = extract_package_numbers(item.get('message', ''))
    #                     else:                                             # 其他情况 包裹创建失败
    #                         logger.info(f"********************包裹创建失败 返回内容：{item.get('message')}")
    #                         continue
    #                     # 优先按packageId查询，其次按subOrderId查询
    #                     if package_ids:
    #                         update_package_data(package_ids)
                            

    #             else: 
    #                 logger.info("未能成功获取 packageId，返回内容：")
    #     else:
    #         # logger.info("orders为空，需要更新本地的包裹单数据")
    #         pass  
    #   

def run_scheduler_for_account(account_key: str, last_time_file: str):
    """
    为指定账号启动独立的定时任务调度器
    
    核心规则：
    - 每日 18:00:00 启动，首次执行批量建包
    - 后续每 5 分钟执行一次
    - 22:59:59 最后一次执行
    - 22:59:59 后暂停所有任务，等待次日 18:00:00 重启
    
    :param account_key: 账号标识
    :param last_time_file: 上次拉取时间记录文件路径
    """
    logging.info(f"[{account_key}] 定时任务调度器启动...")
    
    # 每个账号独立的 schedule 实例
    import schedule as sched_module
    sched = sched_module.Scheduler()
    
    try:
        # 使用 lambda 绑定参数
        sched.every().day.at(startTimeStr).do(lambda: job(account_key=account_key, last_time_file=last_time_file))
        sched.every(5).minutes.do(lambda: job(account_key=account_key, last_time_file=last_time_file))
        sched.every().day.at(endTimeStr).do(lambda: job(account_key=account_key, last_time_file=last_time_file))
       
        logging.info(f"[{account_key}] 定时任务调度规则已设置：{startTimeStr} 首次执行，每 5 分钟执行一次，({endTimeStr}) 最后执行")
    except Exception as e:
        logging.error(f"[{account_key}] 启动定时任务失败: {e}")
        return
    
    # 主循环
    while True:
        try:
            now = get_current_time()
            current_time_str = now.strftime('%H:%M:%S')
            
            if current_time_str > endTimeStr:
                logging.info(f"[{account_key}] 当前时间 {current_time_str} 已超过 {endTimeStr}，暂停，等待次日 {startTimeStr} 重启")
                while True:
                    now = get_current_time()
                    current_time_str = now.strftime('%H:%M:%S')
                    if current_time_str == startTimeStr:
                        logging.info(f"[{account_key}] 次日 {startTimeStr} 到达，重新启动定时任务")
                        break
                    time.sleep(1)
            else:
                sched.run_pending()
                time.sleep(1)
                
        except Exception as e:
            logging.error(f"[{account_key}] 定时任务执行失败: {e}")
            time.sleep(5)

def main():
    """
    主函数 - 启动多账号定时任务调度器
    每个账号在独立线程中运行，互不干扰
    """
    setup_logging()
    
    logging.info("========================================")
    logging.info("多账号定时任务调度服务启动...")
    
    # 定义各账号配置
    accounts = [
        {"key": "default", "last_time_file": "last_fetch_time.txt", "label": "主账号"},
        # {"key": "account2", "last_time_file": "last_fetch_time_account2.txt", "label": "账号2"},
    ]
    
    threads = []
    for acc in accounts:
        t = threading.Thread(
            target=run_scheduler_for_account,
            args=(acc["key"], acc["last_time_file"]),
            name=f"scheduler-{acc['key']}",
            daemon=True
        )
        t.start()
        threads.append(t)
        logging.info(f"[{acc['label']}] 调度线程已启动")
    
    logging.info(f"所有 {len(threads)} 个账号调度线程已启动")
    logging.info("========================================")
    
    # 主线程保持运行
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        logging.info("收到退出信号，调度服务停止")

if __name__ == "__main__":
    import threading
    main()
