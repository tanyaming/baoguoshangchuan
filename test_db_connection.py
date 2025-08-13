#!/usr/bin/env python3
"""
数据库连接测试脚本
"""

import sys
import socket
import mysql.connector
from mysql.connector import Error

# 从配置文件导入数据库配置
try:
    # 尝试不同的导入路径
    try:
        from app.config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
    except ImportError:
        # 如果在app目录下运行，直接导入
        from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
except ImportError as e:
    print(f"❌ 无法导入配置文件: {e}")
    print("请确保在正确的目录下运行此脚本")
    sys.exit(1)

def test_network_connection():
    """测试网络连接"""
    print(f"🔍 测试网络连接到 {DB_HOST}:{DB_PORT}")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        result = sock.connect_ex((DB_HOST, DB_PORT))
        sock.close()
        
        if result == 0:
            print("✅ 网络连接正常")
            return True
        else:
            print(f"❌ 网络连接失败，错误码: {result}")
            return False
    except Exception as e:
        print(f"❌ 网络连接异常: {e}")
        return False

def test_mysql_connection():
    """测试MySQL连接"""
    print(f"🔍 测试MySQL连接")
    try:
        config = {
            "host": DB_HOST,
            "port": DB_PORT,
            "user": DB_USER,
            "password": DB_PASSWORD,
            "database": DB_NAME,
            "connect_timeout": 5,
            "autocommit": True,
            "connection_timeout": 5,
            "raise_on_warnings": False,
        }
        
        conn = mysql.connector.connect(**config)
        
        if conn.is_connected():
            print("✅ MySQL连接成功")
            
            # 测试查询
            cursor = conn.cursor()
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()
            print(f"📊 MySQL版本: {version[0]}")
            
            cursor.close()
            conn.close()
            return True
        else:
            print("❌ MySQL连接失败")
            return False
            
    except Error as e:
        print(f"❌ MySQL连接错误: {e}")
        return False
    except Exception as e:
        print(f"❌ MySQL连接异常: {e}")
        return False

def main():
    print("=== 数据库连接测试 ===")
    print(f"目标数据库: {DB_HOST}:{DB_PORT}")
    print(f"数据库名: {DB_NAME}")
    print(f"用户名: {DB_USER}")
    print()
    
    # 测试网络连接
    network_ok = test_network_connection()
    print()
    
    if network_ok:
        # 测试MySQL连接
        mysql_ok = test_mysql_connection()
        print()
        
        if mysql_ok:
            print("🎉 所有测试通过，数据库连接正常！")
            sys.exit(0)
        else:
            print("💥 MySQL连接失败")
            sys.exit(1)
    else:
        print("💥 网络连接失败，请检查：")
        print("   1. 数据库服务器是否运行")
        print("   2. 防火墙设置")
        print("   3. 网络连通性")
        sys.exit(1)

if __name__ == "__main__":
    main()
