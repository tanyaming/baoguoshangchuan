from typing import Optional
from dataclasses import dataclass

def create_orders_table(cursor):
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            orderId VARCHAR(32) ,
            subOrderId VARCHAR(32) PRIMARY KEY,
            vendorCode VARCHAR(16),
            vendorName VARCHAR(64),
            orderDate VARCHAR(32),
            skuSn VARCHAR(32),
            itemNo VARCHAR(32),
            productName VARCHAR(64),
            receiver VARCHAR(32),
            phone VARCHAR(16),
            storeNo VARCHAR(16),
            storeName VARCHAR(64),
            skuContent VARCHAR(32),
            isRxDrug BOOLEAN,
            qty INT,
            count INT,
            billOfLading INT,
            deliveryTime VARCHAR(32),
            totalSubOrderAmt BIGINT,
            price BIGINT,
            storeAmt BIGINT,
            platformAmt BIGINT,
            settlementAmt BIGINT,
            totalStoreAmt BIGINT,
            totalPlatformAmt BIGINT,
            totalSettlementAmt BIGINT,
            ticketBearerAmt BIGINT,
            parkId VARCHAR(16),
            parkName VARCHAR(64),
            warehouseId VARCHAR(16),
            warehouseName VARCHAR(32),
            status INT,
            statusDesc VARCHAR(32),
            packageType VARCHAR(32),
            packageTypeDesc VARCHAR(32),
            groupTag VARCHAR(64),
            accountDate DATE,
            salesUnitsQty INT,
            firstCategoryId INT,
            firstCategoryName VARCHAR(32),
            sku VARCHAR(32),
            lane_number VARCHAR(16),
            goodsID VARCHAR(16),
            size VARCHAR(6),
            caigousize VARCHAR(8)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    ''')

@dataclass
class Order:
    orderId: str
    subOrderId: str
    vendorCode: str
    vendorName: str
    orderDate: str
    skuSn: str
    itemNo: str
    productName: str
    receiver: str
    phone: str
    storeNo: str
    storeName: str
    skuContent: str
    isRxDrug: bool
    qty: int
    billOfLading: int
    deliveryTime: str
    totalSubOrderAmt: int
    price: int
    storeAmt: int
    platformAmt: int
    settlementAmt: int
    totalStoreAmt: int
    totalPlatformAmt: int
    totalSettlementAmt: int
    ticketBearerAmt: int
    parkId: str
    parkName: str
    warehouseId: str
    warehouseName: str
    status: int
    statusDesc: str
    packageType: str
    packageTypeDesc: str
    groupTag: str
    accountDate: str
    salesUnitsQty: int
    firstCategoryId: int
    firstCategoryName: str


def create_packages_table(cursor):
    """
    创建包裹单表，字段参考包裹单接口返回的典型数据结构
    """
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS packages (
            packageId VARCHAR(32) PRIMARY KEY,
            groupId VARCHAR(32),
            deliveryTime VARCHAR(32),
            parkId VARCHAR(16),
            parkName VARCHAR(64),
            warehouseId VARCHAR(16),
            warehouseName VARCHAR(64),
            stationCode VARCHAR(32),
            storeNo VARCHAR(16),
            storeName VARCHAR(64),
            preAssembleCode VARCHAR(32),
            packageType VARCHAR(32),
            packageTypeDesc VARCHAR(32),
            routeJobStatus VARCHAR(32),
            routeJobStatusDesc VARCHAR(32),
            orders TEXT,
            vendorCode VARCHAR(16),
            vendorName VARCHAR(64)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    ''')
