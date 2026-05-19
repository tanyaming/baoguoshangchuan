#!/usr/bin/env python3
"""
WSGI 入口文件 - 专门用于 Gunicorn 部署
仅包含 Flask Web 服务，不包含定时任务
"""

import logging
from flask import Flask, request, jsonify
from datetime import datetime

try:
    from .api_client import fetch_orders, create_package, ship_package, query_package, print_waybill
    from .storage import (save_orders_to_db, save_packages_to_db, get_packages_from_db,
                         get_package_by_id, get_orders_by_suborder_ids, verify_user_login,
                         get_package_stats_by_date, get_all_lane_numbers,
                         update_packages_status_to_zuofei)
    from .utils import setup_logging
    from .main import update_package_data
except ImportError:
    # 当直接运行时使用绝对导入
    from api_client import fetch_orders, create_package, ship_package, query_package, print_waybill
    from storage import (save_orders_to_db, save_packages_to_db, get_packages_from_db,
                        get_package_by_id, get_orders_by_suborder_ids, verify_user_login,
                        get_package_stats_by_date, get_all_lane_numbers ,
                        update_packages_status_to_zuofei)
    from utils import setup_logging
    from main import update_package_data

# 初始化 Flask 应用
app = Flask(__name__)

# 设置日志
setup_logging()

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
        
        # 调用函数，传递warehouseId和vendorCode参数
        lane_numbers = get_all_lane_numbers(warehouse_id, vendor_code=vendor_code)
        return jsonify({"success": True, "data": lane_numbers})
    except Exception as e:
        logging.error(f"获取货道号接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500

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
      - laneNumbers: 货道号筛选，支持多字母前缀如"A"、"AB"、"ABX"等，默认空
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
    
    return jsonify({
        "success": True, 
        "data": packages, 
        "total": total_count, 
        "limit": limit, 
        "offset": offset
    })

@app.route('/api/package_stats_today', methods=['GET'])
def api_package_stats_today():
    """
    返回包裹统计数据
    新业务规则：
    总包裹数：当日创建的包裹数量（从前一日23点到本日23点），且deliveryTime为明天的包裹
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

        # 调用get_package_stats_by_date函数获取统计数据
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
            # 更新包裹数据
            update_package_data(package_ids)
            return jsonify({
               "code": result.get('code', ''),
                "success": True,
                "msg": "包裹发货成功",
                "data": result.get('data', [])
            })
        else:
            return jsonify({
                "code": result.get('code', ''),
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
        # 获取请求参数
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "msg": "请求参数格式错误"}), 400

        package_ids = data.get('packageIds')
        force_zuofei = data.get('force', False)

        # 参数验证
        if not package_ids:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        if not isinstance(package_ids, list):
            return jsonify({"success": False, "msg": "包裹号必须为数组格式"}), 400

        if len(package_ids) == 0:
            return jsonify({"success": False, "msg": "包裹号数组不能为空"}), 400

        # 验证包裹号格式
        for package_id in package_ids:
            if not isinstance(package_id, str) or not package_id.strip():
                return jsonify({"success": False, "msg": "包裹号格式不正确"}), 400

        # 调用更新包裹单状态为作废的函数
        result = update_packages_status_to_zuofei(package_ids)

        # 获取未取消的包裹单（远程接口调用成功的包裹单）
        uncancelled_packages = result.get('success_ids', [])

        # 返回结果
        if result.get('success'):
            return jsonify({
                "success": True,
                "msg": result.get('msg', '包裹单作废成功'),
                "data": {
                    "success_count": result.get('success_count', 0),
                    "failed_count": result.get('failed_count', 0),
                    "success_ids": result.get('success_ids', []),
                    "failed_ids": result.get('failed_ids', []),
                    "uncancelled_packages": uncancelled_packages  # 未取消的包裹单数组
                }
            })
        else:
            return jsonify({
                "success": False,
                "msg": result.get('msg', '包裹单作废失败'),
                "data": {
                    "success_count": result.get('success_count', 0),
                    "failed_count": result.get('failed_count', 0),
                    "success_ids": result.get('success_ids', []),
                    "failed_ids": result.get('failed_ids', []),
                    "uncancelled_packages": uncancelled_packages  # 未取消的包裹单数组
                }
            })

    except Exception as e:
        logging.error(f"作废包裹单接口异常: {e}")
        return jsonify({"success": False, "msg": "服务器内部错误"}), 500



# WSGI 应用对象，供 Gunicorn 使用
application = app

if __name__ == "__main__":
    # 开发环境直接运行
    app.run(host="0.0.0.0", port=59999, debug=True)
