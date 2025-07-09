import os
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
from typing import Optional

load_dotenv()

def get_db_connection() -> Optional[mysql.connector.connection.MySQLConnection]:
    try:
        conn = mysql.connector.connect(
            host=os.getenv('DB_HOST'),
            port=int(os.getenv('DB_PORT', 3306)),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD'),
            database=os.getenv('DB_NAME')
        )
        if conn.is_connected():
            return conn
    except Error as e:
        print(f"数据库连接失败: {e}")
    return None

def close_db_connection(conn):
    if conn and conn.is_connected():
        conn.close() 