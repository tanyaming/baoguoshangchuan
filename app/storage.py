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
from datetime import datetime, timedelta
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

            # 🔥 新增：根据itemNo查询producttab表获取商品信息
            item_no = cleaned_order.get('itemNo')
            if item_no:
                try:
                    # 🔍 调试1: 检查producttab表是否存在
                    cursor.execute("SHOW TABLES LIKE 'producttab'")
                    table_exists = cursor.fetchall()
                    if not table_exists:
                        print("❌ producttab表不存在!")
                        # 列出所有相关表
                        cursor.execute("SHOW TABLES LIKE '%product%'")
                        similar_tables = cursor.fetchall()
                        print(f"+++++++++++++相似表名: {similar_tables}")
                    else:
                        # 🔍 调试2: 检查表结构
                        cursor.execute("DESCRIBE producttab")
                        table_structure = cursor.fetchall()
                        print(f"+++++++++++++producttab表结构: {table_structure}")
                        
                        # 🔍 调试3: 检查表中的数据样本
                        cursor.execute("SELECT * FROM producttab LIMIT 3")
                        sample_data = cursor.fetchall()
                        print(f"+++++++++++++producttab样本数据: {sample_data}")
                        
                        # 🔍 调试4: 检查itemNo字段的数据
                        cursor.execute("SELECT DISTINCT itemNo FROM producttab LIMIT 5")
                        sample_itemno = cursor.fetchall()
                        print(f"+++++++++++++producttab中的itemNo样本: {sample_itemno}")
                        
                        # 🔍 调试5: 尝试不同的查询方式
                        
                        # 方式1: 原始查询
                        cursor.execute("""
                            SELECT sku, product_base_code, lane_number, size 
                            FROM producttab 
                            WHERE itemNo = %s 
                            LIMIT 1
                        """, (item_no,))
                        product_info = cursor.fetchone()
                        
                        if not product_info:
                            # 方式2: 模糊查询
                            cursor.execute("""
                                SELECT sku, product_base_code, lane_number, size, itemNo
                                FROM producttab 
                                WHERE itemNo LIKE %s 
                                LIMIT 3
                            """, (f'%{item_no}%',))
                            fuzzy_results = cursor.fetchall()
                            print(f"+++++++++++++方式2模糊查询结果: {fuzzy_results}")
                            
                            # 方式3: 检查数据类型是否匹配
                            cursor.execute("""
                                SELECT sku, product_base_code, lane_number, size, itemNo
                                FROM producttab 
                                WHERE CAST(itemNo AS CHAR) = %s 
                                LIMIT 1
                            """, (str(item_no),))
                            cast_result = cursor.fetchone()
                            print(f"+++++++++++++方式3类型转换查询结果: {cast_result}")
                            
                            # 方式4: 检查是否有空格或特殊字符
                            cursor.execute("""
                                SELECT sku, product_base_code, lane_number, size, itemNo, 
                                       CHAR_LENGTH(itemNo) as len, 
                                       HEX(itemNo) as hex_value
                                FROM producttab 
                                WHERE TRIM(itemNo) = %s 
                                LIMIT 1
                            """, (str(item_no).strip(),))
                            trim_result = cursor.fetchone()
                            print(f"+++++++++++++方式4去空格查询结果: {trim_result}")
                    
                    # 如果有查询结果，使用它
                    if product_info:
                        # 将查询到的商品信息添加到订单数据中
                        cleaned_order['sku'] = product_info[0] or ''
                        cleaned_order['product_base_code'] = product_info[1] or ''
                        cleaned_order['lane_number'] = product_info[2] or ''
                        cleaned_order['size'] = product_info[3] or ''
                    else:
                        # 如果没找到商品信息，设置默认值
                        cleaned_order['sku'] = cleaned_order.get('sku', '')
                        cleaned_order['product_base_code'] = ''
                        cleaned_order['lane_number'] = '未分配'
                        cleaned_order['size'] = ''
                        
                        print(f"+++++++++++++未找到商品信息，使用默认值")
                        logging.warning(f"未找到商品信息: itemNo={item_no}")
                        
                except Exception as e:
                    # 查询失败时设置默认值
                    cleaned_order['sku'] = cleaned_order.get('sku', '')
                    cleaned_order['product_base_code'] = ''
                    cleaned_order['lane_number'] = ''
                    cleaned_order['size'] = ''
                    
                    print(f"+++++++++++++查询异常: {e}")
                    logging.error(f"查询商品信息失败: itemNo={item_no}, 错误: {e}")
            else:
                print("+++++++++++++itemNo为空，跳过商品信息查询")
                # 如果没有itemNo，设置默认值
                cleaned_order['sku'] = cleaned_order.get('sku', '')
                cleaned_order['product_base_code'] = ''
                cleaned_order['lane_number'] = ''
                cleaned_order['size'] = ''
            
            try:
                print("+++++++++++++cleaned_order", cleaned_order)
                
                # �� 修复：去掉最后的反引号，改为普通括号
                cursor.execute(
                    """
                    REPLACE INTO orders (
                        orderId, subOrderId, vendorCode, vendorName, orderDate, skuSn, itemNo, productName, receiver, phone,
                        storeNo, storeName, skuContent, isRxDrug, qty, billOfLading, deliveryTime, totalSubOrderAmt, price,
                        storeAmt, platformAmt, settlementAmt, totalStoreAmt, totalPlatformAmt, totalSettlementAmt, ticketBearerAmt,
                        parkId, parkName, warehouseId, warehouseName, status, statusDesc, packageType, packageTypeDesc, groupTag,
                        accountDate, salesUnitsQty, firstCategoryId, firstCategoryName, sku, product_base_code, lane_number, size
                    ) VALUES (
                        %(orderId)s, %(subOrderId)s, %(vendorCode)s, %(vendorName)s, %(orderDate)s, %(skuSn)s, %(itemNo)s, %(productName)s, %(receiver)s, %(phone)s,
                        %(storeNo)s, %(storeName)s, %(skuContent)s, %(isRxDrug)s, %(qty)s, %(billOfLading)s, %(deliveryTime)s, %(totalSubOrderAmt)s, %(price)s,
                        %(storeAmt)s, %(platformAmt)s, %(settlementAmt)s, %(totalStoreAmt)s, %(totalPlatformAmt)s, %(totalSettlementAmt)s, %(ticketBearerAmt)s,
                        %(parkId)s, %(parkName)s, %(warehouseId)s, %(warehouseName)s, %(status)s, %(statusDesc)s, %(packageType)s, %(packageTypeDesc)s, %(groupTag)s,
                        %(accountDate)s, %(salesUnitsQty)s, %(firstCategoryId)s, %(firstCategoryName)s, %(sku)s, %(product_base_code)s, %(lane_number)s, %(size)s
                    )
                    """,
                    cleaned_order
                )
                saved_count += 1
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
def get_packages_from_db(limit=20, offset=0, filters=None,routeJobStatus='WAIT_VENDOR_SEND',warehouseId='',laneNumbers=''):
    """
    从数据库查询包裹单数据，支持分页和简单条件过滤。
    同时通过orders中的subOrderId查询orders表，获取商品数量和货道号信息。
    
    注意：为了解决分页场景下的排序问题，采用先排序再分页的策略

    :param limit: 返回的最大条数
    :param offset: 偏移量
    :param filters: 字典类型的过滤条件，如{"storeNo": "xxx"}
    :param routeJobStatus: 包裹单履约状态
    :param warehouseId: 仓库ID
    :param laneNumbers: 货道号精确匹配条件，每个字母代表一种商品的货道号前缀
                       例如：
                       - "A": 包裹中只有A开头货道号的商品
                       - "AB": 包裹中有A开头和B开头货道号的商品（恰好2种）
                       - "ABX": 包裹中有A开头、B开头、X开头货道号的商品（恰好3种）
    :return: (包裹单列表(包含totalQty和laneNumbers字段), 总数)
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询包裹单。")
        return [], 0
    try:
        cursor = conn.cursor(dictionary=True)

        # 构建基础WHERE条件
        base_where_clauses = []
        base_params = []

        # 添加过滤条件
        if filters:
            for k, v in filters.items():
                base_where_clauses.append(f"p.{k}=%s")
                base_params.append(v)

        # 添加订单状态条件
        if routeJobStatus:
            base_where_clauses.append("p.routeJobStatus=%s")
            base_params.append(routeJobStatus)

        # 添加仓库ID条件
        if warehouseId:
            base_where_clauses.append("p.warehouseId=%s")
            base_params.append(warehouseId)

        # 第一步：查询所有符合基础条件的包裹（不分页，用于排序）
        base_sql = "SELECT * FROM packages"
        if base_where_clauses:
            base_sql += " WHERE " + " AND ".join([clause.replace("p.", "") for clause in base_where_clauses])
            cursor.execute(base_sql, base_params)
        else:
            cursor.execute(base_sql)

        all_packages = cursor.fetchall()
        logging.info(f"查询到符合条件的包裹总数: {len(all_packages)}")

        # 第二步：处理货道号筛选（如果有的话）
        if laneNumbers and laneNumbers.strip():
            # 解析货道号前缀要求：每个字母代表一种商品的货道号前缀
            required_prefixes = list(laneNumbers.strip().upper())
            logging.info(f"货道号筛选条件: 需要包含 {len(required_prefixes)} 种货道号前缀: {required_prefixes}")

            # 在应用层筛选符合货道号条件的包裹
            filtered_package_ids = []

            for package in all_packages:
                package_id = package['packageId']
                orders_json = package.get('orders', '[]')

                try:
                    orders = json.loads(orders_json) if isinstance(orders_json, str) else orders_json
                    if not isinstance(orders, list):
                        continue

                    # 获取所有subOrderId
                    sub_order_ids = []
                    for order in orders:
                        if isinstance(order, dict) and 'subOrderId' in order:
                            sub_order_ids.append(order['subOrderId'])

                    if sub_order_ids:
                        # 查询这些订单的货道号
                        condition, query_params = build_safe_in_query("subOrderId", sub_order_ids)
                        lane_sql = f"SELECT DISTINCT lane_number FROM orders WHERE {condition} AND lane_number IS NOT NULL AND lane_number != ''"
                        cursor.execute(lane_sql, query_params)
                        lane_rows = cursor.fetchall()

                        # 收集包裹中所有有效的货道号前缀
                        package_lane_prefixes = set()
                        for lane_row in lane_rows:
                            lane_number = lane_row.get('lane_number', '')
                            if lane_number and isinstance(lane_number, str):
                                lane_upper = lane_number.strip().upper()
                                if lane_upper and lane_upper not in ['NULL', 'NONE', '未分配']:
                                    # 取货道号的第一个字符作为前缀
                                    prefix = lane_upper[0] if lane_upper else ''
                                    if prefix.isalpha():  # 确保是字母
                                        package_lane_prefixes.add(prefix)

                        # 检查是否精确匹配要求的货道号前缀组合
                        required_prefixes_set = set(required_prefixes)
                        if package_lane_prefixes == required_prefixes_set:
                            filtered_package_ids.append(package_id)
                            logging.debug(f"包裹 {package_id} 匹配货道号条件: {package_lane_prefixes}")
                        else:
                            logging.debug(f"包裹 {package_id} 不匹配货道号条件: 实际={package_lane_prefixes}, 要求={required_prefixes_set}")

                except Exception as e:
                    logging.warning(f"处理包裹 {package_id} 的货道号筛选时出错: {e}")
                    continue

            # 只保留符合货道号条件的包裹
            all_packages = [pkg for pkg in all_packages if pkg['packageId'] in filtered_package_ids]
            logging.info(f"货道号筛选后剩余包裹数: {len(all_packages)}")

        # 第三步：为所有包裹添加商品数量和货道号信息
        for row in all_packages:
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

            # 查询orders表获取商品数量和货道号
            if sub_order_ids:
                total_qty = 0
                lane_numbers = []
                products = []

                # 直接用subOrderId查询
                try:
                    condition, query_params = build_safe_in_query("subOrderId", sub_order_ids)
                    products_sql = f"SELECT subOrderId, qty, lane_number FROM orders WHERE {condition}"

                    cursor.execute(products_sql, query_params)
                    products = cursor.fetchall()

                    # 处理查询结果
                    for product in products:
                        # 累加qty字段
                        qty_value = product.get('qty')
                        if qty_value:
                            total_qty += qty_value

                        # 收集有效的货道号（排除"未分配"等无效值）
                        lane_no = product.get('lane_number')
                        if lane_no and lane_no.strip() and lane_no.strip() not in ['', '', 'null', 'NULL']:
                            lane_numbers.append(lane_no.strip())

                    row['totalQty'] = total_qty
                    # 去重并按照英语26个字母顺序排序
                    unique_lane_numbers = list(set(lane_numbers))
                    row['laneNumbers'] = sorted(unique_lane_numbers, key=lambda x: x.upper() if isinstance(x, str) else str(x))

                    # 调试日志
                    if not products and len(sub_order_ids) > 0:
                        logging.warning(f"包裹 {row.get('packageId')} 未找到商品信息，subOrderIds数量: {len(sub_order_ids)}")
                    elif len(products) > 20:  # 如果找到超过20条记录，记录警告
                        logging.warning(f"包裹 {row.get('packageId')} 查询到异常多的商品记录: {len(products)}条")

                except Exception as e:
                    logging.warning(f"查询包裹 {row.get('packageId')} 的商品信息失败: {e}")
                    row['totalQty'] = 0
                    row['laneNumbers'] = []

        # 第四步：对所有数据进行排序
        # 排序规则：按照laneNumbers的首个元素进行排序，考虑优先级和格式
        def get_sort_key(package):
            """
            获取包裹的排序键值
            排序优先级：单个货道号 > 多个货道号 > 未分配的
            对于货道号格式如 "A~1~3"，先按第一个英文字母排序，再按第二个数字排序，最后按第三个字母排序
            """
            lane_numbers = package.get('laneNumbers', [])
            
            # 如果没有货道号，返回最低优先级
            if not lane_numbers:
                return (3, 'ZZ', 999, 'ZZ')  # 优先级3，最大字母，最大数字，最大字母
            
            # 获取第一个货道号进行排序
            first_lane = lane_numbers[0] if lane_numbers else ''
            
            # 解析货道号格式，如 "A~1~3"
            if '~' in first_lane:
                parts = first_lane.split('~')
                if len(parts) >= 3:
                    try:
                        # 第一个部分：字母
                        first_char = parts[0].upper() if parts[0] else 'Z'
                        # 第二个部分：数字
                        second_num = int(parts[1]) if parts[1].isdigit() else 999
                        # 第三个部分：字母
                        third_char = parts[2].upper() if parts[2] else 'Z'
                        
                        # 优先级：单个货道号 = 1，多个货道号 = 2
                        priority = 1 if len(lane_numbers) == 1 else 2
                        
                        return (priority, first_char, second_num, third_char)
                    except (ValueError, IndexError):
                        pass
            
            # 简单格式或解析失败的情况
            first_char = first_lane[0].upper() if first_lane and first_lane[0].isalpha() else 'Z'
            priority = 1 if len(lane_numbers) == 1 else 2
            
            return (priority, first_char, 0, 'Z')
        
        # 对所有数据进行排序
        logging.info("开始对所有包裹数据进行排序...")
        sorted_packages = sorted(all_packages, key=get_sort_key)
        logging.info(f"排序完成，总包裹数: {len(sorted_packages)}")
        
        # 第五步：基于排序后的数据进行分页
        total_count = len(sorted_packages)
        start_idx = offset
        end_idx = offset + limit
        
        # 确保索引不越界
        if start_idx >= total_count:
            return [], total_count
        
        end_idx = min(end_idx, total_count)
        
        # 返回分页后的数据
        paged_packages = sorted_packages[start_idx:end_idx]
        logging.info(f"分页结果: offset={offset}, limit={limit}, 返回条数={len(paged_packages)}")
        
        return paged_packages, total_count
        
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
    返回的订单列表按照lane_number的首字母进行排序，排序规则是26个英文字母的先后顺序。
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
        
        # 按照lane_number的首字母进行排序
        def get_lane_initial(order):
            """获取订单的货道号首字母，用于排序"""
            lane_number = order.get('lane_number', '')
            if lane_number and isinstance(lane_number, str):
                lane_upper = lane_number.strip().upper()
                if lane_upper and lane_upper not in ['', 'null', 'NULL', '未分配']:
                    # 取货道号的第一个字符作为前缀
                    initial = lane_upper[0] if lane_upper else ''
                    if initial.isalpha():  # 确保是字母
                        return initial
            # 如果没有有效的货道号，返回一个较大的值，排在最后
            return 'ZZ'
        
        # 按照货道号首字母排序
        sorted_rows = sorted(rows, key=get_lane_initial)
        
        return sorted_rows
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

def get_package_stats_by_date(warehouseId, start_time=None, end_time=None):
    """
    查询包裹统计数据
    新业务规则：
    - 总包裹数：当日创建的包裹数量（从前一日22点到本日22点）
    - 待出库：数据库中，状态routeJobStatus为WAIT_VENDOR_SEND的包裹单数量
    - 已出库：数据库中，状态routeJobStatus为VENDOR_SEND的包裹单数量

    :param warehouseId: 仓库ID，如果为空则查询所有仓库
    :param start_time: 开始时间 (datetime对象) - 保留参数以兼容旧调用，但不再使用
    :param end_time: 结束时间 (datetime对象) - 保留参数以兼容旧调用，但不再使用
    :return: 包含pending_count, shipped_count, total_count的字典
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询包裹统计数据。")
        return {'pending_count': 0, 'shipped_count': 0, 'total_count': 0}

    try:
        cursor = conn.cursor(dictionary=True)

        
        now = datetime.now()
        
        if now.hour >= 22:
            # 当前时间>=22点，统计周期是今天22点到明天22点
            cycle_start = datetime(now.year, now.month, now.day, 22, 0, 0)
            cycle_end = cycle_start + timedelta(days=1)
        else:
            # 当前时间<22点，统计周期是昨天22点到今天22点
            cycle_end = datetime(now.year, now.month, now.day, 22, 0, 0)
            cycle_start = cycle_end - timedelta(days=1)

        logging.info(f"统计时间范围: {cycle_start} 到 {cycle_end}")


        # 将时间范围转换为groupId的前缀格式
        cycle_start_prefix = cycle_start.strftime('%y%m%d%H%M')
        cycle_end_prefix = cycle_end.strftime('%y%m%d%H%M')

        base_where_clauses = ["LEFT(groupId, 11) >= %s", "LEFT(groupId, 11) < %s"]
        base_params = [cycle_start_prefix, cycle_end_prefix]

        # 添加仓库ID条件
        if warehouseId:
            base_where_clauses.append("warehouseId = %s")
            base_params.append(warehouseId)

        where_clause = " WHERE " + " AND ".join(base_where_clauses)

        # 查询总包裹数
        total_sql = f"SELECT COUNT(*) as total FROM packages{where_clause}"
        cursor.execute(total_sql, base_params)
        total_result = cursor.fetchone()
        total_count = total_result['total'] if total_result else 0

        # 查询待出库包裹数（WAIT_VENDOR_SEND状态）
        # 注意：这里不限制时间范围，查询数据库中所有WAIT_VENDOR_SEND状态的包裹
        pending_where_clauses = ["routeJobStatus = %s"]
        pending_params = ['WAIT_VENDOR_SEND']

        # 添加仓库ID条件
        if warehouseId:
            pending_where_clauses.append("warehouseId = %s")
            pending_params.append(warehouseId)

        pending_where_clause = " WHERE " + " AND ".join(pending_where_clauses)
        pending_sql = f"SELECT COUNT(*) as pending FROM packages{pending_where_clause}"
        cursor.execute(pending_sql, pending_params)
        pending_result = cursor.fetchone()
        pending_count = pending_result['pending'] if pending_result else 0

        # 查询已出库包裹数（VENDOR_SEND状态）
        # 注意：这里不限制时间范围，查询数据库中所有VENDOR_SEND状态的包裹
        shipped_where_clauses = ["routeJobStatus = %s"]
        shipped_params = ['VENDOR_SEND']

        # 添加仓库ID条件
        if warehouseId:
            shipped_where_clauses.append("warehouseId = %s")
            shipped_params.append(warehouseId)

        shipped_where_clause = " WHERE " + " AND ".join(shipped_where_clauses)
        shipped_sql = f"SELECT COUNT(*) as shipped FROM packages{shipped_where_clause}"
        cursor.execute(shipped_sql, shipped_params)
        shipped_result = cursor.fetchone()
        shipped_count = shipped_result['shipped'] if shipped_result else 0

        # 记录调试信息
        logging.info(f"包裹统计结果 - 总数: {total_count}, 待出库: {pending_count}, 已出库: {shipped_count}")

        # 注意：由于待出库和已出库不限制时间范围，而总数限制时间范围，所以不进行一致性检查
        # 这是符合业务逻辑的：总数统计当日创建的包裹，而状态统计是全库范围的

        return {
            'pending_count': pending_count,
            'shipped_count': shipped_count,
            'total_count': total_count
        }

    except Exception as e:
        logging.error(f"查询包裹统计数据失败: {e}")
        return {'pending_count': 0, 'shipped_count': 0, 'total_count': 0}
    finally:
        close_db_connection(conn)


def get_all_lane_numbers(warehouse_id=''):
    """
    从数据库查询所有有包裹单的货道号首字母组合
    :param warehouse_id: 仓库ID，如果为空则查询所有仓库
    :return: 货道号首字母组合列表，去重并排序
    """
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，无法查询货道号。")
        return []
    
    try:
        cursor = conn.cursor(dictionary=True)
        
        # 构建仓库条件
        warehouse_condition = ""
        warehouse_params = []
        if warehouse_id:
            warehouse_condition = "AND warehouseId = %s"
            warehouse_params = [warehouse_id]
        
        # 查询所有包裹单（根据warehouseId过滤）
        packages_sql = f"SELECT packageId, orders FROM packages WHERE 1=1 {warehouse_condition}"
        cursor.execute(packages_sql, warehouse_params)
        packages = cursor.fetchall()
        
        logging.info(f"查询到 {len(packages)} 个包裹单，仓库ID: {warehouse_id}")
        
        lane_combinations = []
        
        for pkg in packages:
            orders = pkg.get('orders', [])
            if isinstance(orders, str):
                try:
                    orders = json.loads(orders)
                except Exception:
                    continue
            
            # 获取该包裹单中所有订单的subOrderId
            sub_order_ids = []
            for order in orders:
                if isinstance(order, dict) and 'subOrderId' in order:
                    sub_order_ids.append(order['subOrderId'])
                elif isinstance(order, str):
                    sub_order_ids.append(order)
            
            logging.info(f"包裹 {pkg['packageId']} 包含 {len(sub_order_ids)} 个订单")
            
            # 查询这些订单的货道号，仅查询status=0的订单
            if sub_order_ids:
                condition, params = build_safe_in_query("subOrderId", sub_order_ids)
                # 优化：在查询orders表时直接应用warehouseId条件
                if warehouse_id:
                    products_sql = f"SELECT lane_number FROM orders WHERE {condition} AND status = 0 AND warehouseId = %s"
                    params.append(warehouse_id)
                else:
                    products_sql = f"SELECT lane_number FROM orders WHERE {condition} AND status = 0"
                cursor.execute(products_sql, params)
                products = cursor.fetchall()
                
                logging.info(f"查询到 {len(products)} 个订单记录")
                
                # 收集有效的货道号首字母
                lane_initials = []
                for product in products:
                    lane_no = product.get('lane_number')
                    logging.info(f"货道号: {lane_no}")
                    if lane_no and lane_no.strip() and lane_no.strip() not in ['', '', 'null', 'NULL', '未分配']:
                        initial = lane_no.strip()[0]
                        if initial.isalpha():
                            lane_initials.append(initial)
                
                logging.info(f"提取到的有效货道号首字母: {lane_initials}")
                
                # 去重并排序
                unique_initials = sorted(list(set(lane_initials)))
                
                # 合并为字符串
                if unique_initials:
                    combination = ''.join(unique_initials)
                    lane_combinations.append(combination)
                    logging.info(f"生成货道号组合: {combination}")
        
        # 去重并按照字符串长度排序（单字母在前，双字母在后）
        unique_combinations = list(set(lane_combinations))
        # 先按长度排序，再按字母顺序排序
        sorted_combinations = sorted(unique_combinations, key=lambda x: (len(x), x))
        logging.info(f"最终返回的货道号组合: {sorted_combinations}")
        
        return sorted_combinations
    except Exception as e:
        logging.error(f"查询货道号失败: {e}")
        return []
    finally:
        close_db_connection(conn)

def delete_packages_from_db(package_ids):
    """
    从数据库中删除指定的包裹单数据
    
    Args:
        package_ids (list): 包裹号数组，如 ["ME123456", "ME789012"]
    
    Returns:
        dict: 删除结果，包含成功和失败的包裹号
    """
    try:
        # 获取数据库连接
        conn = get_db_connection()
        cursor = conn.cursor()
        
        success_ids = []
        failed_ids = []
        
        for package_id in package_ids:
            try:
                # 删除包裹单数据
                delete_sql = "DELETE FROM packages WHERE packageId = %s"
                cursor.execute(delete_sql, (package_id,))
                
                if cursor.rowcount > 0:
                    success_ids.append(package_id)
                    logging.info(f"成功删除包裹单: {package_id}")
                else:
                    failed_ids.append(package_id)
                    logging.warning(f"包裹单不存在或删除失败: {package_id}")
                    
            except Exception as e:
                failed_ids.append(package_id)
                logging.error(f"删除包裹单 {package_id} 时发生错误: {e}")
        
        # 提交事务
        conn.commit()
        
        result = {
            "success": True,
            "success_count": len(success_ids),
            "failed_count": len(failed_ids),
            "success_ids": success_ids,
            "failed_ids": failed_ids
        }
        
        if failed_ids:
            result["success"] = False
            result["msg"] = f"部分包裹单删除失败: {failed_ids}"
        else:
            result["msg"] = "所有包裹单删除成功"
            
        return result
        
    except Exception as e:
        logging.error(f"删除包裹单时发生数据库错误: {e}")
        return {
            "success": False,
            "msg": f"数据库操作失败: {str(e)}",
            "success_count": 0,
            "failed_count": len(package_ids),
            "success_ids": [],
            "failed_ids": package_ids
        }
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()
