from typing import Optional
from dataclasses import dataclass

def create_orders_table(cursor):
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            orderId VARCHAR(64) PRIMARY KEY,
            subOrderId VARCHAR(64),
            vendorCode VARCHAR(64),
            vendorName VARCHAR(128),
            orderDate DATETIME,
            skuSn VARCHAR(64),
            itemNo VARCHAR(64),
            productName VARCHAR(128),
            receiver VARCHAR(64),
            phone VARCHAR(32),
            storeNo VARCHAR(64),
            storeName VARCHAR(128),
            skuContent VARCHAR(128),
            isRxDrug BOOLEAN,
            qty INT,
            billOfLading INT,
            deliveryTime DATETIME,
            totalSubOrderAmt BIGINT,
            price BIGINT,
            storeAmt BIGINT,
            platformAmt BIGINT,
            settlementAmt BIGINT,
            totalStoreAmt BIGINT,
            totalPlatformAmt BIGINT,
            totalSettlementAmt BIGINT,
            ticketBearerAmt BIGINT,
            parkId VARCHAR(64),
            parkName VARCHAR(128),
            warehouseId VARCHAR(64),
            warehouseName VARCHAR(128),
            status INT,
            statusDesc VARCHAR(64),
            packageType VARCHAR(32),
            packageTypeDesc VARCHAR(64),
            groupTag VARCHAR(64),
            accountDate DATE,
            salesUnitsQty INT,
            firstCategoryId INT,
            firstCategoryName VARCHAR(128),
            sku VARCHAR(64),
            product_base_code VARCHAR(64),
            lane_number VARCHAR(64),
            size VARCHAR(8)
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
            packageId VARCHAR(64) PRIMARY KEY,
            groupId VARCHAR(64),
            deliveryTime DATE,
            parkId VARCHAR(64),
            parkName VARCHAR(128),
            warehouseId VARCHAR(64),
            warehouseName VARCHAR(128),
            stationCode VARCHAR(64),
            storeNo VARCHAR(64),
            storeName VARCHAR(128),
            preAssembleCode VARCHAR(64),
            packageType VARCHAR(32),
            packageTypeDesc VARCHAR(64),
            routeJobStatus VARCHAR(32),
            routeJobStatusDesc VARCHAR(64),
            orders TEXT,
            createTime DATETIME DEFAULT CURRENT_TIMESTAMP 
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    ''')
