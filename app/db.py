import os
import logging
from typing import Optional
import mysql.connector
try:
    from .config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
except ImportError:
    # 当直接运行时使用绝对导入
    from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
from mysql.connector import pooling, Error

# 获取日志记录器
logger = logging.getLogger(__name__)

# # 创建数据库连接池
DB_CONFIG = {
    "host": DB_HOST,
    "port": DB_PORT,
    "user": DB_USER,
    "password": DB_PASSWORD,
    "database": DB_NAME,
    "connect_timeout": 10,  # 增加连接超时时间
    "autocommit": True,
    "raise_on_warnings": False,  # 不因警告抛出异常
    "use_unicode": True,
    "charset": "utf8mb4",
    "allow_local_infile": True,  # 允许本地文件加载
    # 尝试不同的认证方式
    "ssl_disabled": False,  # 启用SSL
    "ssl_verify_cert": False,  # 不验证证书
    "ssl_verify_identity": False,  # 不验证身份
}

pool = None
logger.info("数据库连接池初始化延迟到首次连接时创建")

# 从连接池获取连接

def get_db_connection() -> Optional[mysql.connector.connection.MySQLConnection]:
    global pool
    if pool is None:
        try:
            logger.info("数据库连接池创建开始")
            logger.info(f"连接目标: {DB_HOST}:{DB_PORT}")
            logger.info(f"数据库名: {DB_NAME}")
            logger.info(f"用户名: {DB_USER}")

            logger.debug(f"数据库连接池配置: {DB_CONFIG}")

            # 先测试单个连接
            logger.info("测试数据库连接")
            test_conn = mysql.connector.connect(**DB_CONFIG)
            if test_conn.is_connected():
                logger.info("单个连接测试成功")
                test_conn.close()

            # 创建连接池
            pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=10,  # 增加连接池大小
                pool_reset_session=True,
                **DB_CONFIG
            )
            logger.info("数据库连接池创建成功")
        except mysql.connector.Error as e:
            logger.error(f"MySQL错误: {e}")
            # 安全地访问错误属性
            if hasattr(e, 'errno'):
                logger.error(f"错误代码: {e.errno}")
            if hasattr(e, 'sqlstate'):
                logger.error(f"SQL状态: {e.sqlstate}")
            if hasattr(e, 'msg'):
                logger.error(f"错误消息: {e.msg}")
            logger.warning("应用将在无数据库模式下运行")
            return None
        except Exception as e:
            logger.error(f"创建数据库连接池失败: {e}")
            logger.error(f"错误类型: {type(e).__name__}")
            logger.error(f"详细信息: {str(e)}")
            logger.warning("应用将在无数据库模式下运行")
            return None
    
    try:
        conn = pool.get_connection()
        if conn.is_connected():
            logger.debug("数据库连接成功")
            return conn
        else:
            logger.error("数据库连接失败：连接未建立")
            return None
    except pooling.PoolError as e:
        if "pool exhausted" in str(e).lower():
            logger.warning(f"连接池耗尽，等待可用连接: {e}")
            # 等待一段时间后重试
            import time
            time.sleep(1)
            try:
                conn = pool.get_connection()
                if conn.is_connected():
                    logger.info("重试后成功获取数据库连接")
                    return conn
            except Exception as retry_e:
                logger.error(f"重试获取连接失败: {retry_e}")
        else:
            logger.error(f"连接池错误: {e}")
    except Error as e:
        logger.error(f"MySQL数据库连接失败: {e}")
    except Exception as e:
        logger.error(f"数据库连接异常: {e}")
    return None

def close_db_connection(conn):
    if conn and conn.is_connected():
        conn.close() 