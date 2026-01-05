import os
import requests
import time
import hashlib
import logging
import json
import urllib3
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

# 禁用SSL证书验证警告（因为服务器使用自签名证书）
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()
try:
    from .config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, API_BASE_URL, APPID, SECRET_KEY
except ImportError:
    # 当直接运行时使用绝对导入
    from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, API_BASE_URL, APPID, SECRET_KEY

# 获取日志记录器
logger = logging.getLogger(__name__)

RETRY_COUNT = 3
RETRY_DELAY = 5
PAGE_SIZE = 10

def gen_sha256(data: str) -> str:
    return hashlib.sha256(data.encode('utf-8')).hexdigest()

def gen_sign(sha256: str, secret_key: str) -> str:
    to_sign = sha256 + secret_key
    return hashlib.md5(to_sign.encode('utf-8')).hexdigest()

logger.info(f"当前API_BASE_URL: {API_BASE_URL}")
logger.info(f"当前APPID: {APPID}")


def get_api_config():
    """动态获取API配置"""
    load_dotenv()  # 每次调用时重新加载
    return {
        'API_BASE_URL':API_BASE_URL,
        'APPID': APPID,
        'SECRET_KEY':SECRET_KEY
    }

# 查询订单
def fetch_orders(begin_time: str, end_time: str) -> List[Dict[str, Any]]:
    """
    查询订单
    :param begin_time: 开始时间
    :param end_time: 结束时间
    :return: 订单列表
    """
    config = get_api_config() 
    API_URL = API_BASE_URL + "/vendor/orders/query"
    all_orders = []
    scroll_id = None
    logger.info(f"++++appID: {APPID}")
    logger.info(f"+++++++secret_key: {SECRET_KEY}")

    while True:
        payload = {
            "beginTime": begin_time,
            "endTime": end_time,
            "pageSize": PAGE_SIZE
        }
        if scroll_id:
            payload["scrollId"] = scroll_id
        data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
        sha256 = gen_sha256(data_str)
        sign = gen_sign(sha256, SECRET_KEY)
        headers = {
            'APPID': APPID,
            'sha256': sha256,
            'sign': sign,
            'Content-Type': 'application/json'
        }
        for attempt in range(RETRY_COUNT):
            try:
                # 禁用SSL证书验证，因为服务器使用自签名证书
                resp = requests.post(API_URL, headers=headers, data=data_str, timeout=10, verify=False)
                logger.info(f"请求体: {data_str}")
                logger.info(f"响应内容: {resp.text}")
                resp.raise_for_status()
                data = resp.json().get('data', {})
                orders = data.get('orders', [])
                all_orders.extend(orders)
                scroll_id = data.get('scrollId')
                break
            except Exception as e:
                logger.info(f"API请求失败: {e}，重试 {attempt+1}/{RETRY_COUNT}")
                time.sleep(RETRY_DELAY)
        else:
            logger.info("API连续重试失败，终止本次拉取。")
            break
        if not scroll_id or not orders:
            break
    return all_orders

# 创建包裹单
def create_package(groups: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    创建包裹单
    :param groups: 包裹组信息 [{groupId: str, orders: [{subOrderId: str}]}]
    :return: 创建结果
    """
    API_URL = f"{API_BASE_URL}/vendor/package/create"
    payload = {"groups": groups}
    data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    sha256 = gen_sha256(data_str)
    sign = gen_sign(sha256, SECRET_KEY)
    headers = {
        'APPID': APPID,
        'sha256': sha256,
        'sign': sign,
        'Content-Type': 'application/json'
    }
    for attempt in range(RETRY_COUNT):
        try:
            # 禁用SSL证书验证，因为服务器使用自签名证书
            resp = requests.post(API_URL, headers=headers, data=data_str, timeout=10, verify=False)
            logger.info(f"[create_package] 请求体: {data_str}")
            logger.info(f"[create_package] 响应: {resp.text}")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.info(f"[create_package] API请求失败: {e}，重试 {attempt+1}/{RETRY_COUNT}")
            time.sleep(RETRY_DELAY)
    else:
        return {"success": False, "message": "API连续重试失败"}
    return {"success": True, "message": "API请求成功"}

# 包裹单发货
def ship_package(package_ids: List[str]) -> Dict[str, Any]:
    """
    包裹单发货
    :param package_ids: 包裹单号列表
    :return: 发货结果
    """
    API_URL = f"{API_BASE_URL}/vendor/package/shipping"
    payload = {"packageIds": package_ids}
    data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    sha256 = gen_sha256(data_str)
    sign = gen_sign(sha256, SECRET_KEY)
    headers = {
        'APPID': APPID,
        'sha256': sha256,
        'sign': sign,
        'Content-Type': 'application/json'
    }
    for attempt in range(RETRY_COUNT):
        try:
            # 禁用SSL证书验证，因为服务器使用自签名证书
            resp = requests.post(API_URL, headers=headers, data=data_str, timeout=10, verify=False)
            logger.info(f"[ship_package] 请求体: {data_str}")
            logger.info(f"[ship_package] 响应: {resp.text}")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.info(f"[ship_package] API请求失败: {e}，重试 {attempt+1}/{RETRY_COUNT}")
            time.sleep(RETRY_DELAY)
    return {"success": False, "message": "API连续重试失败"}

# 查询包裹单
def query_package(package_ids: Optional[List[str]] = None, sub_order_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    查询包裹单
    :param package_ids: 包裹单号列表
    :param sub_order_ids: 销售子单号列表
    :return: 查询结果
    """
    API_URL = f"{API_BASE_URL}/vendor/package/query"
    payload = {}
    if package_ids:
        payload["packageIds"] = package_ids
    if sub_order_ids:
        payload["subOrderIds"] = sub_order_ids
    data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    sha256 = gen_sha256(data_str)
    sign = gen_sign(sha256, SECRET_KEY)
    headers = {
        'APPID': APPID,
        'sha256': sha256,
        'sign': sign,
        'Content-Type': 'application/json'
    }
    for attempt in range(RETRY_COUNT):
        try:
            # 禁用SSL证书验证，因为服务器使用自签名证书
            resp = requests.post(API_URL, headers=headers, data=data_str, timeout=10, verify=False)
          
            logger.info(f"[query_package] 请求体: {data_str}")
            logger.info(f"[query_package] 响应: {resp.text}")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.info(f"[query_package] API请求失败: {e}，重试 {attempt+1}/{RETRY_COUNT}")
            time.sleep(RETRY_DELAY)
    return {"success": False, "message": "API连续重试失败"}

# 打印面单
def print_waybill(package_ids: List[str]) -> Dict[str, Any]:
    """
    打印面单
    :param package_ids: 包裹单号列表
    :return: 打印结果
    """
    API_URL = f"{API_BASE_URL}/vendor/package/printWaybill"
    payload = {"packageIds": package_ids}
    data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    sha256 = gen_sha256(data_str)
    sign = gen_sign(sha256, SECRET_KEY)
    headers = {
        'APPID': APPID,
        'sha256': sha256,
        'sign': sign,
        'Content-Type': 'application/json'
    }
    for attempt in range(RETRY_COUNT):
        try:
            # 禁用SSL证书验证，因为服务器使用自签名证书
            resp = requests.post(API_URL, headers=headers, data=data_str, timeout=10, verify=False)
            logger.info(f"[print_waybill] 请求体: {data_str}")
            logger.info(f"[print_waybill] 响应: {resp.text}")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.info(f"[print_waybill] API请求失败: {e}，重试 {attempt+1}/{RETRY_COUNT}")
            time.sleep(RETRY_DELAY)
    return {"success": False, "message": "API连续重试失败"}

def cancel_package(package_ids: List[str]) -> Dict[str, Any]:
    """
    作废包裹单接口
    
    Args:
        package_ids (List[str]): 包裹号数组，最多传20个
    
    Returns:
        Dict[str, Any]: 作废结果
    """
    
    API_URL = f"{API_BASE_URL}/vendor/package/cancel"
    
    # 验证包裹号数量限制
    if len(package_ids) > 20:
        logging.error(f"包裹号数量超过限制: {len(package_ids)} > 20")
        return {
            "success": False,
            "message": "包裹号数量超过限制，最多20个",
            "data": []
        }
    
    payload = {
        "packageIds": package_ids
    }
    
    data_str = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    sha256 = gen_sha256(data_str)
    sign = gen_sign(sha256, SECRET_KEY)
    
    headers = {
        'APPID': APPID,
        'sha256': sha256,
        'sign': sign,
        'Content-Type': 'application/json'
    }
    
    logging.info(f"作废包裹单请求体: {data_str}")
    
    for attempt in range(RETRY_COUNT):
        try:
            # 禁用SSL证书验证，因为服务器使用自签名证书
            resp = requests.post(API_URL, headers=headers, data=data_str, timeout=30, verify=False)
            logging.info(f"响应状态码: {resp.status_code}")
            logging.info(f"作废包裹单响应内容: {resp.text}")
            
            resp.raise_for_status()
            result = resp.json()
            
            # 检查响应格式
            if not isinstance(result, dict):
                logging.error(f"响应格式错误，期望dict，实际: {type(result)}")
                return {
                    "success": False,
                    "message": "响应格式错误",
                    "data": []
                }
            
            # 检查每个包裹单的作废结果
            success_count = 0
            failed_count = 0
            success_ids = []
            failed_ids = []
            
            if 'data' in result and isinstance(result['data'], list):
                for item in result['data']:
                    if isinstance(item, dict):
                        package_id = item.get('packageId', '')
                        code = item.get('code', '')
                        message = item.get('message', '')
                        
                        if code == '1001':  # 成功
                            success_count += 1
                            success_ids.append(package_id)
                            logging.info(f"包裹单 {package_id} 作废成功: {message}")
                        else:  # 失败
                            failed_count += 1
                            failed_ids.append(package_id)
                            logging.warning(f"包裹单 {package_id} 作废失败: {message}")
                    else:
                        logging.warning(f"响应数据项格式错误: {item}")
                        failed_count += 1
            else:
                logging.warning(f"响应中缺少data字段或格式错误: {result}")
                failed_count = len(package_ids)
                failed_ids = package_ids
            
            # 构建返回结果
            api_result = {
                "success": result.get('success', False),
                "rspCode": result.get('rspCode', ''),
                "rspDesc": result.get('rspDesc', ''),
                "data": result.get('data', []),
                "success_count": success_count,
                "failed_count": failed_count,
                "success_ids": success_ids,
                "failed_ids": failed_ids
            }
            
            logging.info(f"作废包裹单接口调用完成: 成功 {success_count} 个，失败 {failed_count} 个")
            return api_result
            
        except requests.exceptions.RequestException as e:
            logging.error(f"作废包裹单接口请求异常 (尝试 {attempt+1}/{RETRY_COUNT}): {e}")
            if attempt < RETRY_COUNT - 1:
                time.sleep(RETRY_DELAY)
            else:
                return {
                    "success": False,
                    "message": f"接口请求失败: {str(e)}",
                    "data": [],
                    "success_count": 0,
                    "failed_count": len(package_ids),
                    "success_ids": [],
                    "failed_ids": package_ids
                }
        except json.JSONDecodeError as e:
            logging.error(f"作废包裹单接口响应JSON解析失败: {e}")
            return {
                "success": False,
                "message": f"响应JSON解析失败: {str(e)}",
                "data": [],
                "success_count": 0,
                "failed_count": len(package_ids),
                "success_ids": [],
                "failed_ids": package_ids
            }
        except Exception as e:
            logging.error(f"作废包裹单接口调用异常: {e}")
            return {
                "success": False,
                "message": f"接口调用异常: {str(e)}",
                "data": [],
                "success_count": 0,
                "failed_count": len(package_ids),
                "success_ids": [],
                "failed_ids": package_ids
            }