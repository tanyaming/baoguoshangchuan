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