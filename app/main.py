import time
import logging
import schedule
try:
    from .api_client import fetch_orders, create_package, ship_package, query_package, print_waybill
    from .storage import (save_orders_to_db, save_packages_to_db, get_packages_from_db, 
                         get_package_by_id, get_orders_by_suborder_ids, verify_user_login,
                         get_package_stats_by_date, get_all_lane_numbers, 
                         update_packages_status_to_zuofei)
    from .utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time
except ImportError:
    # 当直接运行时使用绝对导入
    from api_client import fetch_orders, create_package, ship_package, query_package, print_waybill
    from storage import (save_orders_to_db, save_packages_to_db, get_packages_from_db,
                        get_package_by_id, get_orders_by_suborder_ids, verify_user_login,
                        get_package_stats_by_date, get_all_lane_numbers,
                        update_packages_status_to_zuofei)   
    from utils import setup_logging, get_last_fetch_time, set_last_fetch_time, get_current_time
import logging
from datetime import datetime, timedelta
import os
import re
from flask import Flask, request, jsonify
import threading

# 获取日志记录器
logger = logging.getLogger(__name__)

app = Flask(__name__)

@app.route('/api/login', methods=['POST'])
def api_login():
    """
    用户登录接口
    请求参数：
      - account: 用户账号
      - password: 用户密码
    返回：用户信息（账号、密码、用户名）
    """
    try:
        # 获取请求参数
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "msg": "请求参数格式错误"}), 400
        
        account = data.get('account')
        password = data.get('password')
        
        # 参数验证
        if not account or not password:
            return jsonify({"success": False, "msg": "账号和密码不能为空"}), 400
        
        # 验证用户登录
        user = verify_user_login(account, password)
        
        if user:
            return jsonify({
                "success": True, 
                "msg": "登录成功",
                "data": {
                    "account": user['account'],
                    "password": user['password'],
                    "username": user['username']
                }
            })
        else:
            return jsonify({"success": False, "msg": "账号密码不存在联系供应商核实账号密码信息"}), 401
            
    except Exception as e:
        logging.error(f"登录接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500

#返回有商品的货道号
@app.route('/api/lane_numbers', methods=['GET'])
def get_lane_numbers():
    """
    获取所有有包裹单的货道号
    参数:
      - warehouseId: 仓库ID（可选），如果不提供则查询所有仓库
    返回：货道号列表
    """ 
    try:
        # 获取warehouseId参数
        warehouse_id = request.args.get('warehouseId', '')
        vendor_code = request.args.get('vendorCode', '')
        
        # 调用修改后的函数，传递warehouseId和vendorCode参数
        lane_numbers = get_all_lane_numbers(warehouse_id, vendor_code=vendor_code)
        return jsonify({"success": True, "data": lane_numbers})
    except Exception as e:
        logging.error(f"获取货道号接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500

# 路由注
@app.route('/api/packages', methods=['GET'])
def api_get_packages():
    """
    查询包裹单数据，支持分页和简单条件过滤。
    当日待发货筛选规则：仅返回deliveryTime为明天的包裹数据
    例如今天是2025-12-03，则仅返回deliveryTime为2025-12-04的包裹
    
    参数：
      - limit: 每页条数，默认20
      - offset: 偏移量，默认0
      - routeJobStatus: 包裹单履约状态，默认WAIT_VENDOR_SEND
      - warehouseId: 仓库id，默认空
      - laneNumbers: 货道号精确匹配筛选，每个字母代表一种商品的货道号前缀
                    例如：
                    "A" -> 包裹中只有A开头货道号的商品（1种商品）
                    "AB" -> 包裹中有A开头和B开头货道号的商品（恰好2种商品）
                    "ABX" -> 包裹中有A、B、X开头货道号的商品（恰好3种商品）
      - 其他字段作为过滤条件，如storeNo、packageId等
    返回：包裹完整信息 + 商品数量统计和货道号信息
      - 原有所有包裹字段（packageId, groupId, orders等）
      - totalQty: 包裹中的商品总数量（新增）
      - laneNumbers: 货道号数组（新增）
    """
    limit = int(request.args.get('limit', 20))
    offset = int(request.args.get('offset', 0))
    routeJobStatus = request.args.get('routeJobStatus', 'WAIT_VENDOR_SEND')
    warehouseId = request.args.get('warehouseId', '')
    laneNumbers = request.args.get('laneNumbers', '')
    vendorCode = request.args.get('vendorCode', '')

    # 支持的过滤字段
    filter_fields = [
        'packageId', 'groupId', 'parkId', 'warehouseId', 'stationCode', 'storeNo', 'preAssembleCode', 'packageType', 'routeJobStatus'
    ]
    filters = {}
    for field in filter_fields:
        value = request.args.get(field)
        if value:
            filters[field] = value
    
    # 建议添加参数验证
    if limit <= 0 or limit > 1000:  # 防止过大的查询
        limit = 20
    if offset < 0:
        offset = 0
    
    # 使用优化的查询函数
    packages, total_count = get_packages_from_db(
        limit=limit, 
        offset=offset, 
        filters=filters,
        routeJobStatus=routeJobStatus,
        warehouseId=warehouseId,
        laneNumbers=laneNumbers,
        vendorCode=vendorCode
    )
    
    logger.info(f"++++++++++++++++++++pageages: {packages}")
    
    return jsonify({
        "success": True, 
        "data": packages, 
        "total": total_count, 
        "limit": limit, 
        "offset": offset
    })

#需要根据仓库来查询数据
@app.route('/api/package_stats_today', methods=['GET'])
def api_package_stats_today():
    """
    返回包裹统计数据
    新业务规则：
    - 总包裹数：当日创建的包裹数量（从前一日23点到本日23点），且deliveryTime为明天的包裹
    - 待出库：状态为WAIT_VENDOR_SEND且deliveryTime为明天的包裹数量
    - 已出库：状态为VENDOR_SEND且deliveryTime为明天的包裹数量
    - 当日待发货筛选：仅统计deliveryTime为明天（相对于今天）的包裹

    参数：
      - warehouseId: 仓库ID（可选），如果不提供则查询所有仓库
    返回：
      - pending_count: 待出库包裹数量（WAIT_VENDOR_SEND状态且deliveryTime为明天的包裹）
      - shipped_count: 已出库包裹数量（VENDOR_SEND状态且deliveryTime为明天的包裹）
      - total_count: 总包裹数量（当日创建且deliveryTime为明天的包裹总数）
      - warehouse_info: 仓库信息（如果指定了warehouseId）
    """
    try:
        warehouseId = request.args.get('warehouseId', '')
        vendorCode = request.args.get('vendorCode', '')

        # 调用get_package_stats_by_date函数获取统计数据（不再传递日期参数）
        stats = get_package_stats_by_date(warehouseId, vendorCode=vendorCode)

        response_data = {
            "pending_count": stats.get('pending_count', 0),
            "shipped_count": stats.get('shipped_count', 0),
            "total_count": stats.get('total_count', 0)
        }
        
        # 如果指定了仓库ID，添加仓库信息
        if warehouseId:
            response_data["warehouse_info"] = {
                "warehouseId": warehouseId,
                "query_scope": "当日创建的包裹（从前一日23点到本日23点）"
            }
        
        return jsonify({
            "success": True,
            "data": response_data
        })
    except Exception as e:
        logging.error(f"package_stats_today接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500


@app.route('/api/package_detail', methods=['GET'])
def api_package_detail():
    """
    查询单个包裹详情，并返回解析后的订单详情列表。
    参数：packageId
    返回：包裹详情 + orders_detail（订单详情列表）
    优化：接口返回的orders字段为对象数组
    """
    try:
        package_id = request.args.get('packageId')
        if not package_id:
            return jsonify({"success": False, "msg": "缺少packageId参数"}), 400
        
        package = get_package_by_id(package_id)
        if not package:
            return jsonify({"success": False, "msg": "未找到包裹单"}), 404

        # 解析orders字段，确保为对象数组
        orders = package.get('orders', [])
        orders_obj_list = []
        sub_order_ids = []

        for item in orders:
            if isinstance(item, dict) and 'subOrderId' in item:
                orders_obj_list.append(item)
                sub_order_ids.append(item['subOrderId'])
            elif isinstance(item, str):
                # 兼容orders为字符串数组的情况，转为对象
                orders_obj_list.append({'subOrderId': item})
                sub_order_ids.append(item)

        # 查询订单详情
        orders_detail = get_orders_by_suborder_ids(sub_order_ids)
        package['orders'] = orders_obj_list  # 优化：返回对象数组
        package['orders_detail'] = orders_detail

        logger.info(f"+++++++***************************************************+++++++package_detail: {package}")

        return jsonify({"success": True, "data": package})
        
    except Exception as e:
        logging.error(f"package_detail接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500


@app.route('/api/print_waybill', methods=['POST'])
def api_print_waybill():
    """
    打印面单接口
    请求参数：
      - packageIds: 包裹号数组，如 ["ME123456", "ME789012"]
    返回：打印面单的结果数据
    """
    try:
        # 获取请求参数
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "msg": "请求参数格式错误"}), 400

        package_ids = data.get('packageIds')

        # 参数验证
        if not package_ids:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        if not isinstance(package_ids, list):
            return jsonify({"success": False, "msg": "包裹号必须为数组格式"}), 400

        if len(package_ids) == 0:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        # 调用print_waybill接口
        result = print_waybill(package_ids)

        # 返回结果
        if result.get('success'):
            return jsonify({
                "success": True,
                "msg": "打印面单成功",
                "data": result.get('data', [])
            })
        else:
            return jsonify({
                "success": False,
                "msg": result.get('message', '打印面单失败'),
                "data": result.get('data', [])
            })

    except Exception as e:
        logging.error(f"打印面单接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500

@app.route('/api/ship_package', methods=['POST'])
def api_ship_package():
    """
    包裹单发货接口
    请求参数：
      - packageIds: 包裹号数组，如 ["ME123456", "ME789012"]
    返回：发货结果数据
    """
    try:
        # 获取请求参数
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "msg": "请求参数格式错误"}), 400

        package_ids = data.get('packageIds')

        # 参数验证
        if not package_ids:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        if not isinstance(package_ids, list):
            return jsonify({"success": False, "msg": "包裹号必须为数组格式"}), 400

        if len(package_ids) == 0:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        # 调用ship_package接口
        result = ship_package(package_ids)

        # 返回结果
        if result.get('success'):
            
            update_package_data(package_ids)
            return jsonify({
                "success": True,
                "msg": "包裹发货成功",
                "data": result.get('data', [])
            })
        else:
            return jsonify({
                "code":result.get('code', ''), #失败的话9981是取消订单 
                "success": False,
                "msg": result.get('message', '包裹发货失败'),
                "data": result.get('data', [])
            })

    except Exception as e:
        logging.error(f"包裹发货接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500


#作废包裹单，如果包裹单中还有未取消的订单则把剩余的订单创建新的包裹单，
@app.route('/api/delete_packages', methods=['POST'])
def api_delete_packages():
    """
    作废包裹单接口
    请求参数：
      - packageIds: 包裹号数组，如 ["ME123456", "ME789012"]
      - force: 是否强制作废（可选），默认false
    返回：作废结果数据，包含未取消的包裹单数组
    """
    try:
        logging.info("=== 开始执行 api_delete_packages 接口 ===")
        
        # 获取请求参数
        data = request.get_json()
        logging.info(f"接收到的请求数据: {data}")
        
        if not data:
            logging.warning("请求参数格式错误：data 为空")
            return jsonify({"success": False, "msg": "请求参数格式错误"}), 400

        package_ids = data.get('packageIds')
        force_zuofei = data.get('force', False)
        
        logging.info(f"解析后的参数 - packageIds: {package_ids}, force: {force_zuofei}")

        # 参数验证
        if not package_ids:
            logging.warning("参数验证失败：packageIds 为空")
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        if not isinstance(package_ids, list):
            logging.warning(f"参数验证失败：packageIds 类型错误，期望 list，实际 {type(package_ids)}")
            return jsonify({"success": False, "msg": "包裹号必须为数组格式"}), 400

        if len(package_ids) == 0:
            logging.warning("参数验证失败：packageIds 数组长度为 0")
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        logging.info(f"参数验证通过，包裹单数量: {len(package_ids)}")

        # 验证包裹号格式
        invalid_package_ids = []
        for package_id in package_ids:
            if not isinstance(package_id, str) or not package_id.strip():
                invalid_package_ids.append(package_id)
                logging.warning(f"包裹号格式不正确: {package_id} (类型: {type(package_id)})")
        
        if invalid_package_ids:
            logging.error(f"发现 {len(invalid_package_ids)} 个格式不正确的包裹号: {invalid_package_ids}")
            return jsonify({"success": False, "msg": "包裹号格式不正确"}), 400

        logging.info(f"包裹号格式验证通过，所有包裹号: {package_ids}")

        # 调用更新包裹单状态为作废的函数
        logging.info("开始调用 update_packages_status_to_zuofei 函数...")
        result = update_packages_status_to_zuofei(package_ids)
        logging.info(f"update_packages_status_to_zuofei 函数执行完成，返回结果: {result}")

        # 获取未取消的包裹单（远程接口调用成功的包裹单）
        uncancelled_packages = result.get('success_ids', [])
        logging.info(f"提取未取消的包裹单数量: {len(uncancelled_packages)}")
        if uncancelled_packages:
            logging.info(f"未取消的包裹单列表: {uncancelled_packages}")

        # 构建返回数据
        response_data = {
            "success_count": result.get('success_count', 0),
            "failed_count": result.get('failed_count', 0),
            "success_ids": result.get('success_ids', []),
            "failed_ids": result.get('failed_ids', []),
            "uncancelled_packages": uncancelled_packages  # 未取消的包裹单数组
        }
        
        logging.info(f"构建的返回数据: {response_data}")

        # 返回结果
        if result.get('success'):
            logging.info("包裹单作废操作成功，准备返回成功响应")
            return jsonify({
                "success": True,
                "msg": result.get('msg', '包裹单作废成功'),
                "data": response_data
            })
        else:
            logging.warning("包裹单作废操作失败，准备返回失败响应")
            return jsonify({
                "success": False,
                "msg": result.get('msg', '包裹单作废失败'),
                "data": response_data
            })

    except Exception as e:
        logging.error(f"=== api_delete_packages 接口执行异常 ===")
        logging.error(f"异常类型: {type(e).__name__}")
        logging.error(f"异常信息: {str(e)}")
        logging.error(f"异常详情: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500
    finally:
        logging.info("=== api_delete_packages 接口执行结束 ===")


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

#待发货的包裹创建合单分组
def create_hedan_group(orders,now)->list:
    createDict = {}
    large_orders = []  # 存储size为"大"的订单，需要单独创建包裹单
    
    for order in orders:
        group_tag = order.get('groupTag', '')  # 获取合单标识
        delivery_time = order.get('deliveryTime', '')  # 获取配送时间
        size = order.get('size', '').strip()  # 获取订单尺寸

        logging.info(f"商品的大小属性是++++++++++++++++++++++++++++++++++++++++++++++++： {size} ")
        logging.info(f"商品的group_tag属性是++++++++++++++++++++++++++++++++++++++++++++++++： {group_tag} ")
        logging.info(f"商品的delivery_time属性是++++++++++++++++++++++++++++++++++++++++++++++++： {delivery_time} ")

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

# 业务逻辑函数
def job(account_key: str = "default"):

    now = get_current_time()
    # 判断是否为每日22:59:59的强制执行
    if now.strftime('%H:%M:%S') == '22:59:59':
        end_time = now.replace(second=0, microsecond=0)
        begin_time = get_last_fetch_time() 
        logging.info(f"[{account_key}] 当前为每日22:59:59分强制执行任务。")
    else:
        # 优化：用上次拉取的结束时间作为本次的开始时间
        begin_time = get_last_fetch_time()
        end_time = now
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
    
    set_last_fetch_time(end_time) # 更新拉取时间

    # 合单分组创建 - 使用原始订单数据
    if orders:
        cleaned_orders = [clean_order(order) for order in orders]
        create_groups = create_hedan_group(cleaned_orders, now)
        logger.info("开始 创建合单分组")
        
        # 验证每个group中的orders都具有相同的deliveryTime
        validated_groups = []
        for group in create_groups:
            is_valid, delivery_time, error_msg = validate_group_delivery_time(group, cleaned_orders)
            
            if is_valid:
                validated_groups.append(group)
                logging.info(f"验证通过：group {group['groupId']}，deliveryTime: {delivery_time}")
            else:
                logging.error(f"验证失败：{error_msg}")
                # 如果验证失败，按deliveryTime重新分组
                sub_groups = {}
                for order in cleaned_orders:
                    if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                        dt = order.get('deliveryTime', '')
                        if dt not in sub_groups:
                            sub_groups[dt] = []
                        sub_groups[dt].append(order['subOrderId'])
                
                for dt, sub_order_ids in sub_groups.items():
                    sub_group = {
                        "groupId": f"{group['groupId']}_{dt}",
                        "orders": [{"subOrderId": sid} for sid in sub_order_ids]
                    }
                    validated_groups.append(sub_group)
                    logging.info(f"重新分组：{sub_group['groupId']}，deliveryTime: {dt}")
        
        # 分批，每批最多20个group  
        BATCH_SIZE = 20
        total_groups = len(validated_groups)
        
        # 按deliveryTime对groups进行分组
        delivery_time_groups = {}
        for group in validated_groups:
            # 获取该group中所有订单的deliveryTime
            delivery_times = set()
            for order in cleaned_orders:
                if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                    delivery_times.add(order.get('deliveryTime', ''))
            
            if len(delivery_times) == 1:
                delivery_time = list(delivery_times)[0]
                if delivery_time not in delivery_time_groups:
                    delivery_time_groups[delivery_time] = []
                delivery_time_groups[delivery_time].append(group)
                logging.info(f"按deliveryTime分组：{delivery_time}，group: {group['groupId']}")
            else:
                logging.error(f"验证失败：group {group['groupId']} 中存在不同的deliveryTime: {delivery_times}")
        
        # 为每个不同的deliveryTime分别调用创建包裹单接口
        for delivery_time, groups_with_same_time in delivery_time_groups.items():
            logging.info(f"开始处理deliveryTime: {delivery_time}，共 {len(groups_with_same_time)} 个groups")
            
            # 分批处理相同deliveryTime的groups
            for i in range(0, len(groups_with_same_time), BATCH_SIZE):
                batch = groups_with_same_time[i:i+BATCH_SIZE]
                logging.info(f"处理批次 {i//BATCH_SIZE + 1}，包含 {len(batch)} 个groups，deliveryTime: {delivery_time}")
                
                # 最终验证：确保batch中每个group的orders都具有相同的deliveryTime
                final_validated_batch = []
                for group in batch:
                    is_valid, group_delivery_time, error_msg = validate_group_delivery_time(group, cleaned_orders)
                    
                    if is_valid and group_delivery_time == delivery_time:
                        final_validated_batch.append(group)
                        logging.info(f"最终验证通过：group {group['groupId']}，deliveryTime: {group_delivery_time}")
                    else:
                        logging.error(f"最终验证失败：{error_msg}")
                        # 跳过这个group，不创建包裹单
                        continue
                
                if not final_validated_batch:
                    logging.warning(f"批次 {i//BATCH_SIZE + 1} 中没有有效的group，跳过创建包裹单")
                    continue

                # 调试日志：显示将要传递的batch数据
                logging.info(f"准备调用create_package接口，deliveryTime: {delivery_time}")
                logging.info(f"batch包含 {len(final_validated_batch)} 个groups:")
                for group in final_validated_batch:
                    logging.info(f"  - groupId: {group['groupId']}, orders: {len(group['orders'])}")
                
                # 最终验证：确保整个batch中所有订单的deliveryTime都相同
                all_delivery_times = set()
                for group in final_validated_batch:
                    for order in cleaned_orders:
                        if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                            all_delivery_times.add(order.get('deliveryTime', ''))
                
                if len(all_delivery_times) == 1:
                    logging.info(f"✅ 最终验证通过：整个batch的deliveryTime一致: {list(all_delivery_times)[0]}")
                else:
                    logging.error(f"❌ 最终验证失败：整个batch中存在不同的deliveryTime: {all_delivery_times}")
                    continue

                create_package_result = create_package(final_validated_batch) #创建包裹单 创建以后是数组·
                # 修正 packageId 处理方式 
                if create_package_result.get('success') and 'data' in create_package_result:    # 这里是一个数组 里面有多个对象  对单个对象逐个处理

                    logger.info(create_package_result['data'])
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
                            logger.info(f"取消的子订单号合集: {cancel_sub_order_ids}")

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
                                        logger.info(f"未能成功获取包裹单数据，返回内容：{new_create_package_result}")
                                
                                else:
                                    logger.info(f"未能成功获取包裹单数据，返回内容：{new_create_package_result}")

                        elif code == "9982" and 'groupId' in item: #包裹已经创建
                           
                            package_ids = extract_package_numbers(item.get('message', ''))
                        else:                                             # 其他情况 包裹创建失败
                            logger.info(f"********************包裹创建失败 返回内容：{item.get('message')}")
                            continue
                        # 优先按packageId查询，其次按subOrderId查询
                        if package_ids:
                            update_package_data(package_ids)
                            # query_package_result = query_package(package_ids=package_ids)
                            # logger.info(query_package_result)
                            # if query_package_result.get('success') and 'data' in query_package_result:#
                            #     save_packages_to_db(query_package_result['data'])
                            # else:
                            #     logger.info("未能成功获取包裹单数据，返回内容：")
                        else: # 如果package_ids为空，则按合单号查询
                            logger.info("package_ids为空，")
                            

                else: 
                    logger.info("未能成功获取 packageId，返回内容：")
        else:
            logger.info("orders为空，需要更新本地的包裹单数据")
            pass            

#更新包裹单数据
def update_package_data(package_ids, account_key: str = "default"):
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

def job_with_last_time(account_key: str):
    """带独立时间文件的任务包装
    新业务逻辑：订单数据同步到简道云表单，不再存入本地数据库
    """
    try:
        from .utils import get_last_fetch_time as _get_last, set_last_fetch_time as _set_last
    except ImportError:
        from utils import get_last_fetch_time as _get_last, set_last_fetch_time as _set_last
    last_file = f"last_fetch_time_{account_key}.txt" if account_key != "default" else "last_fetch_time.txt"
    
    now = get_current_time()
    if now.strftime('%H:%M:%S') == '22:59:59':
        end_time = now.replace(second=0, microsecond=0)
        begin_time = _get_last(last_file)
        logging.info(f"[{account_key}] 当前为每日22:59:59分强制执行任务。")
    else:
        begin_time = _get_last(last_file)
        end_time = now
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
    
    _set_last(end_time, last_file)

    # 合单分组创建 - 使用原始订单数据
    if orders:
        cleaned_orders = [clean_order(order) for order in orders]
        create_groups = create_hedan_group(cleaned_orders, now)
        logging.info(f"[{account_key}] 开始创建合单分组，共 {len(create_groups)} 个组")

        # 验证每个group中的orders都具有相同的deliveryTime
        validated_groups = []
        for group in create_groups:
            is_valid, delivery_time, error_msg = validate_group_delivery_time(group, cleaned_orders)
            if is_valid:
                validated_groups.append(group)
                logging.info(f"[{account_key}] 验证通过：group {group['groupId']}，deliveryTime: {delivery_time}")
            else:
                logging.error(f"[{account_key}] 验证失败：{error_msg}")
                sub_groups = {}
                for order in cleaned_orders:
                    if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                        dt = order.get('deliveryTime', '')
                        if dt not in sub_groups:
                            sub_groups[dt] = []
                        sub_groups[dt].append(order['subOrderId'])
                for dt, sub_order_ids in sub_groups.items():
                    sub_group = {"groupId": f"{group['groupId']}_{dt}", "orders": [{"subOrderId": sid} for sid in sub_order_ids]}
                    validated_groups.append(sub_group)
                    logging.info(f"[{account_key}] 重新分组：{sub_group['groupId']}，deliveryTime: {dt}")

        BATCH_SIZE = 20
        # 按deliveryTime对groups进行分组
        delivery_time_groups = {}
        for group in validated_groups:
            delivery_times = set()
            for order in cleaned_orders:
                if order['subOrderId'] in [o['subOrderId'] for o in group['orders']]:
                    delivery_times.add(order.get('deliveryTime', ''))
            if len(delivery_times) == 1:
                delivery_time = list(delivery_times)[0]
                if delivery_time not in delivery_time_groups:
                    delivery_time_groups[delivery_time] = []
                delivery_time_groups[delivery_time].append(group)
            else:
                logging.error(f"[{account_key}] 验证失败：group {group['groupId']} 中存在不同的deliveryTime: {delivery_times}")

        for delivery_time, groups_with_same_time in delivery_time_groups.items():
            logging.info(f"[{account_key}] 开始处理deliveryTime: {delivery_time}，共 {len(groups_with_same_time)} 个groups")
            for i in range(0, len(groups_with_same_time), BATCH_SIZE):
                batch = groups_with_same_time[i:i+BATCH_SIZE]
                final_validated_batch = []
                for group in batch:
                    is_valid, group_delivery_time, error_msg = validate_group_delivery_time(group, cleaned_orders)
                    if is_valid and group_delivery_time == delivery_time:
                        final_validated_batch.append(group)
                    else:
                        logging.error(f"[{account_key}] 最终验证失败：{error_msg}")
                        continue
                if not final_validated_batch:
                    logging.warning(f"[{account_key}] 批次 {i//BATCH_SIZE + 1} 中没有有效的group，跳过创建包裹单")
                    continue

                logging.info(f"[{account_key}] 准备调用create_package接口，deliveryTime: {delivery_time}，{len(final_validated_batch)} 个groups")
                create_package_result = create_package(final_validated_batch, account_key=account_key)
                if create_package_result.get('success') and 'data' in create_package_result:
                    logging.info(f"[{account_key}] create_package 返回: {create_package_result['data']}")
                    for item in create_package_result['data']:
                        package_ids = []
                        code = item.get('code')
                        if code == "1001" and 'packageId' in item:
                            package_ids.append(item.get('packageId'))
                        elif code == "9982" and 'groupId' in item:
                            package_ids = extract_package_numbers(item.get('message', ''))
                        else:
                            logging.info(f"[{account_key}] 包裹创建结果: code={code}, message={item.get('message')}")
                            continue
                        if package_ids:
                            update_package_data(package_ids, account_key=account_key)
                else:
                    logging.error(f"[{account_key}] create_package 失败: {create_package_result.get('message')}")

def main():
    setup_logging()
    
    accounts = [
        {"key": "default", "label": "主账号"},
        # {"key": "account2", "label": "账号2"},
    ]
    
    try:
        for acc in accounts:
            job_with_last_time(acc["key"])
            schedule.every(5).minutes.do(job_with_last_time, account_key=acc["key"])
            schedule.every().day.at("22:59:59").do(job_with_last_time, account_key=acc["key"])
        logging.info("多账号订单同步服务启动。")
    except Exception as e:
        logging.error(f"启动定时任务失败: {e}")
        logging.info("继续启动Flask服务...")
    
    while True:
        try:
            schedule.run_pending()
            time.sleep(1)
        except Exception as e:
            logging.error(f"定时任务执行失败: {e}")
            time.sleep(5)

def start_flask():
    app.run(host="0.0.0.0", port=59999, debug=False, use_reloader=False)

if __name__ == "__main__":
    import sys

    # 检查启动模式
    if len(sys.argv) > 1 and sys.argv[1] == "scheduler":
        # 仅启动定时任务
        logger.info("启动定时任务模式...")
        main()
    elif len(sys.argv) > 1 and sys.argv[1] == "web":
        # 仅启动 Web 服务（适合 Gunicorn）
        logger.info("启动 Web 服务模式...")
        # 不启动定时任务，仅提供 Flask app
        pass
    else:
        # 默认模式：同时启动（开发环境）
        logger.info("启动混合模式（开发环境）...")
        # 启动 Flask 服务线程
        flask_thread = threading.Thread(target=start_flask)
        flask_thread.daemon = True
        flask_thread.start()

        # 启动定时任务主循环
        main()

