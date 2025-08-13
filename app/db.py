import os
from typing import Optional
import mysql.connector
try:
    from .config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
except ImportError:
    # 当直接运行时使用绝对导入
    from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
from mysql.connector import pooling, Error

# # 创建数据库连接池
DB_CONFIG = {
    "host":DB_HOST,
    "port": DB_PORT,
    "user": DB_USER,
    "password": DB_PASSWORD,
    "database": DB_NAME,
    "connect_timeout": 5,  # 减少连接超时时间
    "autocommit": True,
    "connection_timeout": 5,  # 添加连接超时
    "raise_on_warnings": False,  # 不因警告抛出异常
    "time_zone": "+08:00",  # 设置数据库连接时区为中国标准时间 (UTC+8)
}

pool = None
print("++++数据库连接池初始化延迟到首次连接时创建++++")

# 从连接池获取连接

def get_db_connection() -> Optional[mysql.connector.connection.MySQLConnection]:
    global pool
    if pool is None:
        try:
            print("++++数据库连接池创建开始++++")
            print(f"连接目标: {DB_HOST}:{DB_PORT}")

            # 先测试基本连接
            print("测试数据库连接...")
            test_conn = mysql.connector.connect(**DB_CONFIG)
            test_conn.close()
            print("数据库连接测试成功")

            print("++++数据库连接池配置++++",DB_CONFIG)
            pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=3,  # 减少连接池大小
                pool_reset_session=True,
                **DB_CONFIG
            )
            print("++++数据库连接池创建成功++++")
        except Exception as e:
            print(f"创建数据库连接池失败: {e}")
            print("应用将在无数据库模式下运行")
            return None
    
    try:
        conn = pool.get_connection()
        if conn.is_connected():
            # 设置数据库连接的时区为中国标准时间
            try:
                cursor = conn.cursor()
                cursor.execute("SET time_zone = '+08:00'")
                cursor.execute("SET NAMES utf8mb4")
                cursor.close()
                print("++++数据库连接成功，时区设置为 +08:00++++")
            except Exception as e:
                print(f"设置数据库时区失败: {e}")
                print("++++数据库连接成功，但时区设置失败++++")
            return conn
    except Error as e:
        print(f"数据库连接失败: {e}")
    except Exception as e:
        print(f"数据库连接异常: {e}")
    return None

def close_db_connection(conn):
    if conn and conn.is_connected():
        conn.close() 