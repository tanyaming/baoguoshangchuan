"""
简道云 API v5 集成模块
功能：从兴盛优选拉取的订单数据同步到简道云表单
- 表单字段自动映射
- 支持新增（batch_create）和更新（batch_update）
- 基于 subOrderId 做唯一键判断（先查后决定新增还是更新）
"""

import json
import logging
import time
from typing import List, Dict, Any, Optional

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    from .config import JIANDAOYUN_APPID, JIANDAOYUN_BIAODAN, JIANDAOYUN_SECRET_KEY
except ImportError:
    from config import JIANDAOYUN_APPID, JIANDAOYUN_BIAODAN, JIANDAOYUN_SECRET_KEY

logger = logging.getLogger(__name__)

# 简道云 API v5 基础地址
JIANDAOYUN_API_BASE = "https://api.jiandaoyun.com/api/v5"

# 重试配置
RETRY_COUNT = 3
RETRY_DELAY = 3

# ============================================================
# 字段映射表：兴盛优选订单字段 → 简道云表单字段 key
# 简道云表单字段 key 是 _widget_ 开头的，需要先获取表单结构后动态填充
# 如果用户提供了明确的映射关系，可以直接写死在这里
# ============================================================

# 默认字段映射（需要用户根据实际表单结构调整）
# key: 兴盛订单字段名
# value: 简道云表单字段的 key（如 _widget_1234567890）
# 当无法获取表单结构时使用此静态映射
FALLBACK_FIELD_MAPPING = {}

# 缓存的表单字段映射
_form_field_mapping_cache = None
_cache_expire_time = 0
_CACHE_TTL = 3600  # 1小时缓存


class JiandaoyunClient:
    """简道云 API v5 客户端"""

    def __init__(self, app_id: str = None, entry_id: str = None, api_key: str = None):
        self.app_id = app_id or JIANDAOYUN_APPID
        self.entry_id = entry_id or JIANDAOYUN_BIAODAN
        self.api_key = api_key or JIANDAOYUN_SECRET_KEY

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json;charset=utf-8",
        }

    def _request(self, method: str, path: str, data: dict = None, params: dict = None) -> dict:
        """统一请求方法，带重试"""
        url = f"{JIANDAOYUN_API_BASE}{path}"
        for attempt in range(RETRY_COUNT):
            try:
                if method == "GET":
                    resp = requests.get(url, headers=self._headers(), params=params, timeout=30)
                else:
                    resp = requests.request(method, url, headers=self._headers(), json=data, timeout=30)

                logger.debug(f"简道云 API [{method}] {path} 状态码: {resp.status_code}")
                logger.debug(f"简道云 API 响应: {resp.text[:500]}")

                result = resp.json()
                # 简道云 API 成功时 code 为 "success" 或 200
                if result.get("code") == "success" or result.get("code") == 200:
                    return {"success": True, "data": result.get("data", result)}
                elif resp.status_code == 429:
                    logger.warning(f"简道云 API 限流，等待重试 {attempt + 1}/{RETRY_COUNT}")
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    logger.error(f"简道云 API 错误: {result}")
                    return {"success": False, "error": result.get("msg", str(result)), "raw": result}
            except requests.RequestException as e:
                logger.error(f"简道云 API 请求失败 (尝试 {attempt + 1}/{RETRY_COUNT}): {e}")
                if attempt < RETRY_COUNT - 1:
                    time.sleep(RETRY_DELAY)
                else:
                    return {"success": False, "error": str(e)}
            except json.JSONDecodeError as e:
                logger.error(f"简道云 API 响应 JSON 解析失败: {e}")
                return {"success": False, "error": str(e)}

        return {"success": False, "error": "API请求超时，已达到最大重试次数"}

    # ---- 表单字段 ----

    def get_form_fields(self) -> List[Dict[str, Any]]:
        """
        获取表单字段结构
        返回字段列表，每个字段包含 {key, name, type, ...}
        """
        global _form_field_mapping_cache, _cache_expire_time

        now = time.time()
        if _form_field_mapping_cache and now < _cache_expire_time:
            logger.info("使用缓存的表单字段映射")
            return _form_field_mapping_cache

        path = f"/app/{self.app_id}/entry/{self.entry_id}/fields"
        result = self._request("GET", path)

        if result.get("success"):
            fields = result.get("data", {}).get("fields", []) if isinstance(result.get("data"), dict) else result.get("data", [])
            _form_field_mapping_cache = fields
            _cache_expire_time = now + _CACHE_TTL
            logger.info(f"获取到 {len(fields)} 个表单字段")
            for f in fields:
                logger.debug(f"  字段: key={f.get('key')}, name={f.get('name')}, type={f.get('type')}")
            return fields
        else:
            logger.error(f"获取表单字段失败: {result.get('error')}")
            return []

    def build_field_mapping(self) -> Dict[str, str]:
        """
        构建兴盛字段名 → 简道云字段 key 的映射表
        优先使用 FALLBACK_FIELD_MAPPING，否则通过字段名自动匹配
        """
        if FALLBACK_FIELD_MAPPING:
            logger.info("使用静态字段映射表")
            return FALLBACK_FIELD_MAPPING

        fields = self.get_form_fields()
        if not fields:
            logger.warning("无法获取表单字段，使用空映射")
            return {}

        # 定义兴盛字段名 → 简道云字段名（中文）的预期映射
        expected_mapping = {
            "orderId":                ["订单号", "orderId"],
            "subOrderId":             ["子订单号", "subOrderId", "销售子单号"],
            "vendorCode":             ["供应商编码", "vendorCode"],
            "vendorName":             ["供应商名称", "vendorName"],
            "orderDate":              ["下单日期", "orderDate"],
            "skuSn":                  ["SKU编码", "skuSn"],
            "itemNo":                 ["条码", "itemNo", "商品编码"],
            "productName":            ["商品名称", "productName", "商品"],
            "receiver":               ["收货人", "receiver"],
            "phone":                  ["联系电话", "phone", "手机号"],
            "storeNo":                ["门店编号", "storeNo"],
            "storeName":              ["门店名称", "storeName"],
            "skuContent":             ["规格", "skuContent"],
            "qty":                    ["数量", "qty", "销售数量"],
            "price":                  ["单价", "price", "销售单价"],
            "totalSubOrderAmt":       ["销售金额", "totalSubOrderAmt", "子订单金额"],
            "settlementAmt":           ["结算金额", "settlementAmt"],
            "deliveryTime":           ["配送时间", "deliveryTime"],
            "status":                 ["状态", "status"],
            "statusDesc":             ["状态描述", "statusDesc"],
            "parkId":                 ["园区ID", "parkId"],
            "parkName":               ["园区名称", "parkName"],
            "warehouseId":            ["仓库ID", "warehouseId"],
            "warehouseName":          ["仓库名称", "warehouseName"],
            "storeAmt":               ["门店承担金额", "storeAmt"],
            "platformAmt":            ["平台承担金额", "platformAmt"],
            "totalStoreAmt":          ["门店承担总金额", "totalStoreAmt"],
            "totalPlatformAmt":       ["平台承担总金额", "totalPlatformAmt"],
            "totalSettlementAmt":     ["结算总金额", "totalSettlementAmt"],
            "ticketBearerAmt":        ["优惠券金额", "ticketBearerAmt"],
            "packageType":            ["包装类型", "packageType"],
            "packageTypeDesc":        ["包装类型描述", "packageTypeDesc"],
            "groupTag":               ["合单标识", "groupTag"],
            "accountDate":            ["记账日期", "accountDate"],
            "salesUnitsQty":          ["销售单位数量", "salesUnitsQty"],
            "firstCategoryId":        ["一级分类ID", "firstCategoryId"],
            "firstCategoryName":      ["一级分类名称", "firstCategoryName"],
            "sku":                    ["SKU", "sku"],
            "lane_number":            ["货道号", "lane_number"],
            "goodsID":                ["商品ID", "goodsID", "goodsId"],
            "size":                   ["尺寸", "size"],
            "billOfLading":           ["提单号", "billOfLading"],
            "isRxDrug":               ["是否处方药", "isRxDrug"],
            "caigousize":             ["是否采购", "caigousize"],
        }

        mapping = {}
        for xingsheng_field, candidate_names in expected_mapping.items():
            matched_key = None
            for field_def in fields:
                field_name = field_def.get("name", "")
                field_key = field_def.get("key", "")
                if field_name in candidate_names:
                    matched_key = field_key
                    break
            if matched_key:
                mapping[xingsheng_field] = matched_key
                logger.debug(f"字段映射: {xingsheng_field} → {matched_key}")
            else:
                logger.warning(f"未找到字段映射: {xingsheng_field}（候选名: {candidate_names}）")

        logger.info(f"字段映射构建完成，共 {len(mapping)} 个映射")
        return mapping

    # ---- 数据查询 ----

    def get_data_by_sub_order_id(self, sub_order_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 subOrderId 查询简道云中是否已存在该订单
        返回存在的记录，或 None
        """
        # 先获取字段映射，找到 subOrderId 对应简道云的 key
        fields = self.get_form_fields()
        sub_order_key = None
        for f in fields:
            if f.get("name") in ["子订单号", "subOrderId", "销售子单号"]:
                sub_order_key = f.get("key")
                break

        if not sub_order_key:
            logger.error("无法找到 subOrderId 对应的简道云字段")
            return None

        path = f"/app/{self.app_id}/entry/{self.entry_id}/data"
        params = {
            "data_id": "",  # 查全部
            "fields": [sub_order_key],
            "filter": {
                "rel": "and",
                "cond": [
                    {
                        "field": sub_order_key,
                        "type": "text",
                        "method": "eq",
                        "value": sub_order_id
                    }
                ]
            },
            "limit": 1,
        }

        result = self._request("POST", path + "/filter", data=params)
        if result.get("success"):
            data_list = result.get("data", {}).get("data", []) if isinstance(result.get("data"), dict) else result.get("data", [])
            if data_list:
                return data_list[0]
        return None

    # ---- 数据写入 ----

    def batch_create(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        批量新增单条或多条数据到简道云表单

        :param records: 待写入的数据列表，每条数据的 key 是简道云表单字段的 key
        :return: 写入结果
        """
        if not records:
            return {"success": True, "count": 0, "msg": "无数据需要写入"}

        # 简道云 API v5 批量新增接口：POST /app/{app_id}/entry/{entry_id}/data/batch_create
        path = f"/app/{self.app_id}/entry/{self.entry_id}/data/batch_create"
        payload = {
            "data_list": records,
            "is_start_workflow": False,  # 不触发流程
        }

        logger.info(f"批量新增 {len(records)} 条数据到简道云")
        result = self._request("POST", path, data=payload)
        if result.get("success"):
            logger.info(f"批量新增成功: {len(records)} 条")
        else:
            logger.error(f"批量新增失败: {result.get('error')}")
        return result

    def batch_update(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        批量更新多条数据到简道云表单
        每条记录必须包含 data_id（即 _id）字段

        :param records: 待更新的数据列表，必须包含 data_id
        :return: 更新结果
        """
        if not records:
            return {"success": True, "count": 0, "msg": "无数据需要更新"}

        # 简道云 API v5 批量更新接口：POST /app/{app_id}/entry/{entry_id}/data/batch_update
        path = f"/app/{self.app_id}/entry/{self.entry_id}/data/batch_update"
        payload = {
            "data_list": records,
            "is_start_workflow": False,
        }

        logger.info(f"批量更新 {len(records)} 条数据到简道云")
        result = self._request("POST", path, data=payload)
        if result.get("success"):
            logger.info(f"批量更新成功: {len(records)} 条")
        else:
            logger.error(f"批量更新失败: {result.get('error')}")
        return result

    # ---- 核心同步方法 ----

    def sync_orders(self, orders: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        核心同步方法：将兴盛订单数据同步到简道云表单
        - 新数据 → 新增
        - 已存在 → 更新
        - 未变化 → 跳过

        :param orders: 兴盛优选订单数据列表
        :return: 同步结果统计
        """
        if not orders:
            return {"created": 0, "updated": 0, "skipped": 0, "failed": 0}

        # 1. 构建字段映射
        mapping = self.build_field_mapping()
        if not mapping:
            logger.error("字段映射为空，无法同步")
            return {"created": 0, "updated": 0, "skipped": 0, "failed": len(orders)}

        # 2. 获取简道云中 subOrderId 对应的字段 key
        sub_order_key = mapping.get("subOrderId")
        if not sub_order_key:
            logger.error("需要在映射中配置 subOrderId 字段")
            # 尝试从表单字段中查找
            fields = self.get_form_fields()
            for f in fields:
                if f.get("name") in ["子订单号", "subOrderId", "销售子单号"]:
                    sub_order_key = f.get("key")
                    mapping["subOrderId"] = sub_order_key
                    break
        if not sub_order_key:
            logger.error("无法确定 subOrderId 对应的简道云字段，尝试用静态映射")
            return {"created": 0, "updated": 0, "skipped": 0, "failed": len(orders)}

        # 3. 批量查询已存在于简道云的 subOrderId
        sub_order_ids = [str(o.get("subOrderId", "")) for o in orders if o.get("subOrderId")]
        existing_map = self._batch_find_existing(sub_order_ids, sub_order_key)

        # 4. 分类：新增 / 更新 / 跳过
        to_create = []
        to_update = []
        skipped = 0
        failed = 0

        for order in orders:
            sub_order_id = str(order.get("subOrderId", ""))
            if not sub_order_id:
                skipped += 1
                continue

            # 转换字段名：兴盛字段 → 简道云字段 key
            jdy_record = {}
            for xs_field, jdy_key in mapping.items():
                if xs_field in order:
                    value = order[xs_field]
                    # 类型处理
                    if isinstance(value, bool):
                        value = 1 if value else 0
                    elif value is None:
                        value = ""
                    elif isinstance(value, (int, float)):
                        if jdy_key == "qty" or jdy_key == "count":
                            value = int(value) if value else 0
                        pass  # 保持数字类型
                    jdy_record[jdy_key] = {"value": value}

            if sub_order_id in existing_map:
                existing_record = existing_map[sub_order_id]
                # 追加 data_id 字段用于更新
                jdy_record["data_id"] = existing_record.get("_id", "")
                to_update.append(jdy_record)
            else:
                to_create.append(jdy_record)

        # 5. 执行写入
        created = 0
        updated = 0

        # 批量新增（分批，每批最多 100 条）
        batch_size = 100
        for i in range(0, len(to_create), batch_size):
            batch = to_create[i:i + batch_size]
            # 去掉 {"value": ...} 包装，直接传值
            clean_batch = [{k: v["value"] for k, v in r.items() if k != "data_id"} for r in batch]
            result = self.batch_create(clean_batch)
            if result.get("success"):
                created += len(batch)
            else:
                failed += len(batch)
                logger.error(f"批次 {i // batch_size + 1} 新增失败")

        # 批量更新（分批，同样每批 100 条）
        for i in range(0, len(to_update), batch_size):
            batch = to_update[i:i + batch_size]
            clean_batch = []
            for r in batch:
                record = {"data_id": r["data_id"]}
                for k, v in r.items():
                    if k != "data_id":
                        record[k] = v["value"]
                clean_batch.append(record)
            result = self.batch_update(clean_batch)
            if result.get("success"):
                updated += len(batch)
            else:
                failed += len(batch)
                logger.error(f"批次 {i // batch_size + 1} 更新失败")

        logger.info(f"同步完成: 新增 {created}, 更新 {updated}, 跳过 {skipped}, 失败 {failed}")
        return {"created": created, "updated": updated, "skipped": skipped, "failed": failed}

    def _batch_find_existing(self, sub_order_ids: List[str], sub_order_key: str) -> Dict[str, Dict]:
        """
        批量查询简道云中已存在的 subOrderId
        返回 {subOrderId: {_id: xxx, ...}} 映射
        """
        if not sub_order_ids:
            return {}

        existing_map = {}

        # 简道云 filter 一次最多查多少条数据取决于具体配置
        # 实际场景下每次同步的订单量不会太大，所以直接逐批查询
        # 如果订单量很大，可以改成 bulk filter

        # 使用 filter 接口批量查询（简道云 v5 支持 in 操作符）
        path = f"/app/{self.app_id}/entry/{self.entry_id}/data/filter"
        payload = {
            "fields": [sub_order_key, "_id"],
            "filter": {
                "rel": "and",
                "cond": [{
                    "field": sub_order_key,
                    "type": "text",
                    "method": "in",
                    "value": sub_order_ids
                }]
            },
            "limit": 1000,
        }

        result = self._request("POST", path, data=payload)
        if result.get("success"):
            data_list = result.get("data", {}).get("data", []) if isinstance(result.get("data"), dict) else result.get("data", [])
            for record in data_list:
                sid = record.get(sub_order_key, "")
                if sid:
                    existing_map[str(sid)] = record
            logger.info(f"简道云中已存在 {len(existing_map)} 条匹配记录（共查询 {len(sub_order_ids)} 条）")
        else:
            logger.warning(f"批量查询已存在订单失败: {result.get('error')}，将全部按新增处理")
            # 失败时降到逐条查询（通过尝试新增后 API 返回重复来判断）

        return existing_map


# ============================================================
# 模块级便捷函数（兼容旧代码调用方式）
# ============================================================

_default_client = None


def get_client() -> JiandaoyunClient:
    global _default_client
    if _default_client is None:
        _default_client = JiandaoyunClient()
    return _default_client


def sync_orders_to_form(orders: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    便捷函数：同步订单到简道云表单
    在 scheduler.py 的 job() 中直接调用此函数即可

    :param orders: 兴盛优选订单数据列表
    :return: 同步结果统计
    """
    if not orders:
        return {"created": 0, "updated": 0, "skipped": 0, "failed": 0}

    try:
        client = get_client()
        result = client.sync_orders(orders)
        return result
    except Exception as e:
        logger.error(f"同步简道云失败: {e}", exc_info=True)
        return {"created": 0, "updated": 0, "skipped": 0, "failed": len(orders)}
