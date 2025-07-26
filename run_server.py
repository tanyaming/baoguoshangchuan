#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
后端服务启动脚本
"""

import sys
import os
import threading
import time

# 添加app目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

def main():
    """启动后端服务"""
    print("=== 启动后端服务 ===")
    
    try:
        # 导入主模块
        from main import app, start_flask, main
        
        print("✅ 模块导入成功")
        
        # 启动Flask服务线程
        flask_thread = threading.Thread(target=start_flask)
        flask_thread.daemon = True
        flask_thread.start()
        
        print("✅ Flask服务线程已启动")
        print("🌐 服务地址: http://localhost:59999")
        
        # 启动定时任务主循环
        main()
        
    except Exception as e:
        print(f"❌ 启动失败: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main()) 