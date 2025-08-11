import os
from typing import Optional
import mysql.connector
from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
from mysql.connector import pooling, Error

# # 创建数据库连接池
DB_CONFIG = {
    "host":DB_HOST,
    "port": DB_PORT,
    "user": DB_USER,
    "password": DB_PASSWORD,
    "database": DB_NAME,
    "connect_timeout": 10,
    "autocommit": True
}

pool = None
print("++++数据库连接池初始化延迟到首次连接时创建++++")

# 从连接池获取连接

def get_db_connection() -> Optional[mysql.connector.connection.MySQLConnection]:
    global pool
    if pool is None:
        try:
            print("++++数据库连接池创建开始++++")
            print("++++数据库连接池配置++++",DB_CONFIG)
            pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=5,
                pool_reset_session=True,
                **DB_CONFIG
            )
            print("++++数据库连接池创建成功++++")
        except Exception as e:
            print(f"创建数据库连接池失败: {e}")
            return None
    
    try:
        conn = pool.get_connection()
        if conn.is_connected():
            print("++++数据库连接成功++++")
            return conn
    except Error as e:
        print(f"数据库连接失败: {e}")
    except Exception as e:
        print(f"数据库连接异常: {e}")
    return None

def close_db_connection(conn):
    if conn and conn.is_connected():
        conn.close() 