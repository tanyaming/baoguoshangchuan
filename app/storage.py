try:
    from .db import get_db_connection, close_db_connection
    from .models import create_orders_table, create_packages_table
except ImportError:
    # 当直接运行时使用绝对导入
    from db import get_db_connection, close_db_connection
    from models import create_orders_table, create_packages_table
from typing import List, Dict
import logging
import re
import json

def clean_text(text):
    if not isinstance(text, str):
        return text
    # 过滤掉所有非法的 surrogate 字符
    return re.sub(r'[\ud800-\udfff]', '', text)

def clean_order(order):
    cleaned = {k: clean_text(v) if isinstance(v, str) else v for k, v in order.items()}
    # 记录清洗前后差异（如有）
    for k in order:
        if isinstance(order[k], str) and order[k] != cleaned[k]:
            logging.info(f"字段 {k} 清洗前: {order[k]} | 清洗后: {cleaned[k]}")
    return cleaned

def save_orders_to_db(orders: List[Dict]):
    if not orders:
        logging.info("无订单需要保存。")
        return
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，订单未保存。")
        return
    try:
        cursor = conn.cursor()
        create_orders_table(cursor)
        saved_count = 0
        for order in orders:
            cleaned_order = clean_order(order)
            try:
                cursor.execute(
                    """
                    REPLACE INTO orders (
                        orderId, subOrderId, vendorCode, vendorName, orderDate, skuSn, itemNo, productName, receiver, phone,
                        storeNo, storeName, skuContent, isRxDrug, qty, billOfLading, deliveryTime, totalSubOrderAmt, price,
                        storeAmt, platformAmt, settlementAmt, totalStoreAmt, totalPlatformAmt, totalSettlementAmt, ticketBearerAmt,
                        parkId, parkName, warehouseId, warehouseName, status, statusDesc, packageType, packageTypeDesc, groupTag,
                        accountDate, salesUnitsQty, firstCategoryId, firstCategoryName
                    ) VALUES (
                        %(orderId)s, %(subOrderId)s, %(vendorCode)s, %(vendorName)s, %(orderDate)s, %(skuSn)s, %(itemNo)s, %(productName)s, %(receiver)s, %(phone)s,
                        %(storeNo)s, %(storeName)s, %(skuContent)s, %(isRxDrug)s, %(qty)s, %(billOfLading)s, %(deliveryTime)s, %(totalSubOrderAmt)s, %(price)s,
                        %(storeAmt)s, %(platformAmt)s, %(settlementAmt)s, %(totalStoreAmt)s, %(totalPlatformAmt)s, %(totalSettlementAmt)s, %(ticketBearerAmt)s,
                        %(parkId)s, %(parkName)s, %(warehouseId)s, %(warehouseName)s, %(status)s, %(statusDesc)s, %(packageType)s, %(packageTypeDesc)s, %(groupTag)s,
                        %(accountDate)s, %(salesUnitsQty)s, %(firstCategoryId)s, %(firstCategoryName)s
                    )
                    """,
                    cleaned_order
                )
                saved_count += 1
                logging.info(f"订单 {cleaned_order.get('orderId')} 保存成功。")
            except Exception as e:
                logging.error(f"保存订单失败: {cleaned_order.get('orderId')}，原因: {e}")
        conn.commit()
        logging.info(f"本次共保存订单数: {saved_count}")
    except Exception as e:
        logging.error(f"批量保存订单失败: {e}")
    finally:
        close_db_connection(conn)

def save_packages_to_db(packages: List[Dict]):
    if not packages:
        logging.info("无包裹单需要保存。")
        return
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，包裹单未保存。")
        return
    allowed_fields = [
        'packageId', 'groupId', 'deliveryTime', 'parkId', 'parkName', 'warehouseId', 'warehouseName',
        'stationCode', 'storeNo', 'storeName', 'preAssembleCode', 'packageType', 'packageTypeDesc',
        'routeJobStatus', 'routeJobStatusDesc', 'orders'
    ]
    try:
        cursor = conn.cursor()
        create_packages_table(cursor)
        saved_count = 0
        for pkg in packages:
            cleaned_pkg = {}
            for k in allowed_fields:
                v = pkg.get(k)
                if k == 'orders':
                    # orders 字段转 json 字符串
                    cleaned_pkg[k] = json.dumps(v, ensure_ascii=False) if v is not None else None
                elif isinstance(v, str):
                    cleaned_pkg[k] = clean_text(v)
                elif isinstance(v, (list, dict)):
                    cleaned_pkg[k] = json.dumps(v, ensure_ascii=False)
                else:
                    cleaned_pkg[k] = v
            try:
                cursor.execute(
                    """
                        REPLACE INTO packages (
                            packageId, groupId, deliveryTime, parkId, parkName, warehouseId, warehouseName,
                            stationCode, storeNo, storeName, preAssembleCode, packageType, packageTypeDesc,
                            routeJobStatus, routeJobStatusDesc, orders
                        ) VALUES (
                            %(packageId)s, %(groupId)s, %(deliveryTime)s, %(parkId)s, %(parkName)s, %(warehouseId)s, %(warehouseName)s,
                            %(stationCode)s, %(storeNo)s, %(storeName)s, %(preAssembleCode)s, %(packageType)s, %(packageTypeDesc)s,
                            %(routeJobStatus)s, %(routeJobStatusDesc)s, %(orders)s
                        )
                        """,
                    cleaned_pkg
                )
                saved_count += 1
                logging.info(f"包裹单 {cleaned_pkg.get('packageId')} 保存成功。")
            except Exception as e:
                logging.error(f"保存包裹单失败: {cleaned_pkg.get('packageId')}，原因: {e}")
        conn.commit()
        logging.info(f"本次共保存包裹单数: {saved_count}")
    except Exception as e:
        logging.error(f"批量保存包裹单失败: {e}")
    finally:
        close_db_connection(conn)


#开发接口给安卓原生应用调用
def get_packages_from_db(limit=20, offset=0, filters=None,routeJobStatus='WAIT_VENDOR_SEND',warehouseId=''):
    """
    从数据库查询包裹单数据，支持分页和简单条件过滤。
    同时通过orders中的subOrderId查询orders_with_products表，获取商品数量和货道号信息。
    :param limit: 返回的最大条数
    :param offset: 偏移量
    :param filters: 字典类型的过滤条件，如{"storeNo": "xxx"}
    :param routeJobStatus: 包裹单履约状态
    :param warehouseId: 仓库ID
    :return: (包裹单列表(包含totalQty和laneNumbers字段), 总数)
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询包裹单。")
        return [], 0
    try:
        cursor = conn.cursor(dictionary=True)
        
        # 先查询总数
        count_sql = "SELECT COUNT(*) as total FROM packages"
        count_params = []
        where_clauses = []
        
        # 添加过滤条件
        if filters:
            for k, v in filters.items():
                where_clauses.append(f"{k}=%s")
                count_params.append(v)
        
        # 添加订单状态条件
        if routeJobStatus:
            where_clauses.append("routeJobStatus=%s")
            count_params.append(routeJobStatus)

        # 添加仓库ID条件
        if warehouseId:
            where_clauses.append("warehouseId=%s")
            count_params.append(warehouseId)
        
        # 构建WHERE子句
        if where_clauses:
            count_sql += " WHERE " + " AND ".join(where_clauses)
        
        cursor.execute(count_sql, count_params)
        total_count = cursor.fetchone()['total']
        
        # 调试：查询所有数据的routeJobStatus
        cursor.execute("SELECT DISTINCT routeJobStatus, COUNT(*) as count FROM packages GROUP BY routeJobStatus")
        all_status = cursor.fetchall()
        logging.info(f"数据库中所有routeJobStatus值: {all_status}")
        
        # 调试：查询包含VENDOR的所有状态
        cursor.execute("SELECT packageId, routeJobStatus FROM packages WHERE routeJobStatus LIKE '%VENDOR%'")
        vendor_rows = cursor.fetchall()
        logging.info(f"包含VENDOR的记录: {vendor_rows}")
        
        # 查询分页数据
        sql = "SELECT * FROM packages"
        params = []
        where_clauses = []
        
        # 添加过滤条件
        if filters:
            for k, v in filters.items():
                where_clauses.append(f"{k}=%s")
                params.append(v)
        
        # 添加订单状态条件
        if routeJobStatus:
            where_clauses.append("routeJobStatus=%s")
            params.append(routeJobStatus)

        # 添加仓库ID条件
        if warehouseId:
            where_clauses.append("warehouseId=%s")
            params.append(warehouseId)
        
        # 构建WHERE子句
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        
        sql += " ORDER BY createTime DESC LIMIT %s OFFSET %s"
        params.extend([limit, offset])
        
        # 添加调试日志
        logging.info(f"执行SQL: {sql}")
        logging.info(f"参数: {params}")
        logging.info(f"总数: {total_count}")
        
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        
        # 添加返回数据调试
        logging.info(f"实际返回条数: {len(rows)}")
        
        # orders字段为json字符串，转为对象，并添加商品数量和货道号信息
        for row in rows:
            if row.get('orders'):
                try:
                    row['orders'] = json.loads(row['orders'])
                except Exception:
                    pass
            
            # 添加商品数量和货道号信息
            row['totalQty'] = 0
            row['laneNumbers'] = []

            
            # 解析orders字段获取subOrderId列表
            orders = row.get('orders', [])
            sub_order_ids = []
            
            for order in orders:
                if isinstance(order, dict) and 'subOrderId' in order:
                    sub_order_ids.append(order['subOrderId'])
                elif isinstance(order, str):
                    sub_order_ids.append(order)
            
            # 查询orders_with_products表获取商品数量和货道号

            if sub_order_ids:
                total_qty = 0
                lane_numbers = []
                products = []
                
                # 方式1: 直接用subOrderId查询
                try:

                    condition, params = build_safe_in_query("subOrderId", sub_order_ids)
                    products_sql = f"SELECT subOrderId, qty FROM orders WHERE {condition}"

                    print("+++++++++++++products_sql",products_sql)
                    print("+++++++++++++params",params)
                    cursor.execute(products_sql, params)
                    products = cursor.fetchall()
                    print("+++++++++++++查询到的数据：",products)
                   


                    # if not products:
                    #     # 方式2: 检查表结构，尝试其他可能的字段
                    #     cursor.execute("DESCRIBE orders_with_products")
                    #     columns = cursor.fetchall()
                    #     field_names = [col['Field'] for col in columns]
                        
                    #     # 尝试其他可能的关联字段
                    #     possible_fields = ['subOrderId', 'orderId', 'orderNo', 'sub_order_id']
                    #     for field in possible_fields:
                    #         if field in field_names and field != 'subOrderId':
                    #             try:
                    #                 products_sql = f"""
                    #                     SELECT subOrderId, qty, 货道号 
                    #                     FROM orders_with_products 
                    #                     WHERE {field} IN ({format_strings})
                    #                 """
                    #                 cursor.execute(products_sql, tuple(sub_order_ids))
                    #                 products = cursor.fetchall()
                    #                 if products:
                    #                     logging.info(f"使用字段 {field} 查询到 {len(products)} 条数据")
                    #                     break
                    #             except Exception:
                    #                 continue
                        
                    #     # 方式3: 数字类型转换查询（已禁用，因为存在数据匹配问题）
                    #     if False:  # 禁用此查询方式
                    #         try:
                    #             numeric_ids = []
                    #             for sid in sub_order_ids:
                    #                 try:
                    #                     numeric_ids.append(int(sid))
                    #                 except:
                    #                     numeric_ids.append(sid)
                                
                    #             # 重新生成格式字符串，因为可能ID数量不同
                    #             numeric_format_strings = ','.join(['%s'] * len(numeric_ids))
                    #             products_sql = f"""
                    #                 SELECT subOrderId, qty, 货道号 
                    #                 FROM orders_with_products 
                    #                 WHERE subOrderId IN ({numeric_format_strings})
                    #             """
                                
                    #             cursor.execute(products_sql, tuple(numeric_ids))
                    #             products = cursor.fetchall()
                    #             if products:
                    #                 logging.info(f"使用数字类型查询到 {len(products)} 条数据")
                    #         except Exception as e:
                    #             logging.warning(f"数字类型查询失败: {e}")
                    
                    # 处理查询结果
                    for product in products:
                        # 累加qty字段
                        qty_value = product.get('qty')
                        if qty_value:
                            total_qty += qty_value
                        
                        # 收集有效的货道号（排除"未分配"等无效值）
                        lane_no = product.get('货道号')
                        if lane_no and lane_no.strip() and lane_no.strip() not in ['未分配', '', 'null', 'NULL']:
                            lane_numbers.append(lane_no.strip())
                    
                    row['totalQty'] = total_qty
                    row['laneNumbers'] = list(set(lane_numbers))  # 去重
                    
                    # 调试日志
                    if not products and len(sub_order_ids) > 0:
                        logging.warning(f"包裹 {row.get('packageId')} 未找到商品信息，subOrderIds数量: {len(sub_order_ids)}")
                    elif len(products) > 20:  # 如果找到超过20条记录，记录警告
                        logging.warning(f"包裹 {row.get('packageId')} 查询到异常多的商品记录: {len(products)}条")
                        
                except Exception as e:
                    logging.warning(f"查询包裹 {row.get('packageId')} 的商品信息失败: {e}")
                    row['totalQty'] = 0
                    row['laneNumbers'] = []
        
        return rows, total_count
    except Exception as e:
        logging.error(f"查询包裹单失败: {e}")
        return [], 0
    finally:
        close_db_connection(conn)

def build_safe_in_query(column: str, values: list) -> tuple[str, list]:
    """
    安全构建SQL的IN子句
    
    参数:
        column: 列名
        values: 参数值列表
        
    返回:
        (SQL字符串, 参数列表)
    """
    if not values:
        return "1=0", []  # 空值列表返回不可能条件
    
    placeholders = ", ".join(["%s"] * len(values))
    sql = f"{column} IN ({placeholders})"
    return sql, values

def get_package_by_id(package_id):
    """
    根据包裹单号查询包裹详情。
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询包裹单。")
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM packages WHERE packageId=%s"
        cursor.execute(sql, (package_id,))
        row = cursor.fetchone()
        if row and row.get('orders'):
            try:
                row['orders'] = json.loads(row['orders'])
            except Exception:
                row['orders'] = []
        return row
    except Exception as e:
        logging.error(f"查询包裹单失败: {e}")
        return None
    finally:
        close_db_connection(conn)

def get_orders_by_suborder_ids(suborder_ids):
    """
    根据subOrderId列表批量查询订单详情。
    """
    if not suborder_ids:
        return []
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询订单。"); return []
    try:
        cursor = conn.cursor(dictionary=True)
        # 构造IN查询
        format_strings = ','.join(['%s'] * len(suborder_ids))
        sql = f"SELECT * FROM orders WHERE subOrderId IN ({format_strings})"
        cursor.execute(sql, tuple(suborder_ids))
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        logging.error(f"批量查询订单失败: {e}")
        return []
    finally:
        close_db_connection(conn)

def verify_user_login(account, password):
    """
    验证用户登录，根据账号和密码查询用户信息
    :param account: 用户账号
    :param password: 用户密码
    :return: 用户信息字典或None
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法验证用户登录。")
        return None
    
    try:
        cursor = conn.cursor(dictionary=True)
        
        # 先查询是否存在该账号
        check_account_sql = "SELECT account, password, username FROM users WHERE account = %s"
        cursor.execute(check_account_sql, (account,))
        account_exists = cursor.fetchone()
        
        if account_exists:
            logging.info(f"找到账号 {account}，密码匹配检查中...")
            logging.info(f"数据库中的密码: {account_exists['password']}")
            logging.info(f"输入的密码: {password}")
            
            # 再查询账号密码匹配
            sql = "SELECT account, password, username FROM users WHERE account = %s AND password = %s"
            cursor.execute(sql, (account, password))
            user = cursor.fetchone()
            
            if user:
                logging.info(f"用户 {account} 登录成功")
                return user
            else:
                logging.warning(f"用户 {account} 密码错误")
                return None
        else:
            logging.warning(f"账号 {account} 不存在")
            # 查询一下数据库中有哪些用户（用于调试）
            cursor.execute("SELECT account FROM users LIMIT 5")
            existing_users = cursor.fetchall()
            logging.info(f"数据库中现有用户: {[u['account'] for u in existing_users]}")
            return None
            
    except Exception as e:
        logging.error(f"验证用户登录失败: {e}")
        return None
    finally:
        close_db_connection(conn) 