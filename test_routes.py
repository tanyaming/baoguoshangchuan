#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app

def test_routes():
    """测试所有路由是否正确注册"""
    with app.test_client() as client:
        # 测试 package_stats_today 路由
        response = client.get('/api/package_stats_today')
        print(f"package_stats_today 路由状态码: {response.status_code}")
        print(f"响应内容: {response.get_data(as_text=True)}")
        
        # 测试其他路由
        response = client.get('/api/packages')
        print(f"packages 路由状态码: {response.status_code}")
        
        # 列出所有路由
        print("\n所有注册的路由:")
        for rule in app.url_map.iter_rules():
            print(f"  {rule.rule} -> {rule.endpoint}")

if __name__ == "__main__":
    test_routes() 