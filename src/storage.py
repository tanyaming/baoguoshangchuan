from db import get_db_connection, close_db_connection
from models import create_orders_table
from typing import List, Dict
import logging

def save_orders(orders: List[Dict]):
    if not orders:
        return
    conn = get_db_connection()
    if not conn:
        logging.error("无法连接数据库，订单未保存。")
        return
    try:
        cursor = conn.cursor()
        create_orders_table(cursor)
        for order in orders:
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
                    order
                )
            except Exception as e:
                logging.error(f"保存订单失败: {order.get('orderId')}，原因: {e}")
        conn.commit()
    except Exception as e:
        logging.error(f"批量保存订单失败: {e}")
    finally:
        close_db_connection(conn) 