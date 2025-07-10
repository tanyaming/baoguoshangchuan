import os
from typing import Optional
import mysql.connector
from mysql.connector import pooling, Error

# 创建数据库连接池
DB_CONFIG = {
    "host": os.getenv('DB_HOST'),
    "port": int(os.getenv('DB_PORT', 3306)),
    "user": os.getenv('DB_USER'),
    "password": os.getenv('DB_PASSWORD'),
    "database": os.getenv('DB_NAME')
}

try:
    print("++++数据库连接池创建开始++++")
    print("++++数据库连接池配置++++",DB_CONFIG)
    pool = pooling.MySQLConnectionPool(
        pool_name="mypool",
        pool_size=5,  # 可根据实际并发需求调整
        **DB_CONFIG
    )
    print("++++数据库连接池创建成功++++")
except Error as e:
    print(f"创建数据库连接池失败: {e}")
    pool = None

# 从连接池获取连接

def get_db_connection() -> Optional[mysql.connector.connection.MySQLConnection]:
    if pool is None:
        print("数据库连接池未初始化！")
        return None
    try:
        conn = pool.get_connection()
        if conn.is_connected():
            print("++++数据库连接成功++++")
            return conn
    except Error as e:
        print(f"数据库连接失败: {e}")
    return None

def close_db_connection(conn):
    if conn and conn.is_connected():
        conn.close() 