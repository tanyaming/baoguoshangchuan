#!/bin/bash

# 环境设置脚本 - 解决 externally-managed-environment 问题

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== GetXSOrder 环境设置 ===${NC}"

# 检查 Python 版本
echo -e "${YELLOW}检查 Python 环境...${NC}"
python3 --version

# 方案选择
echo -e "${YELLOW}选择安装方式:${NC}"
echo "1. 使用虚拟环境 (推荐)"
echo "2. 使用系统包管理器"
echo "3. 强制安装到系统环境"

read -p "请选择 (1-3): " choice

case $choice in
    1)
        echo -e "${GREEN}=== 使用虚拟环境方式 ===${NC}"
        
        # 创建虚拟环境
        if [ ! -d "venv" ]; then
            echo "创建虚拟环境..."
            python3 -m venv venv
            echo -e "${GREEN}✓ 虚拟环境创建完成${NC}"
        else
            echo -e "${GREEN}✓ 虚拟环境已存在${NC}"
        fi
        
        # 激活虚拟环境
        echo "激活虚拟环境..."
        source venv/bin/activate
        
        # 升级 pip
        pip install --upgrade pip
        
        # 安装依赖
        if [ -f "requirements.txt" ]; then
            echo "安装 Python 依赖..."
            pip install -r requirements.txt
            echo -e "${GREEN}✓ 依赖安装完成${NC}"
        fi
        
        echo -e "${GREEN}环境设置完成！${NC}"
        echo -e "${YELLOW}使用方法：${NC}"
        echo "1. 激活虚拟环境: source venv/bin/activate"
        echo "2. 启动服务: bash start_web_simple.sh"
        ;;
        
    2)
        echo -e "${GREEN}=== 使用系统包管理器方式 ===${NC}"
        
        echo "更新包列表..."
        sudo apt update
        
        echo "安装 Python 依赖..."
        sudo apt install -y \
            python3-flask \
            python3-mysql.connector \
            python3-requests \
            python3-schedule \
            gunicorn
            
        echo -e "${GREEN}✓ 系统依赖安装完成${NC}"
        echo -e "${YELLOW}使用方法：${NC}"
        echo "直接运行: bash start_web_simple.sh"
        ;;
        
    3)
        echo -e "${RED}=== 强制安装到系统环境 (不推荐) ===${NC}"
        
        if [ -f "requirements.txt" ]; then
            echo "强制安装 Python 依赖..."
            pip install -r requirements.txt --break-system-packages
            echo -e "${GREEN}✓ 依赖安装完成${NC}"
        fi
        
        echo -e "${YELLOW}使用方法：${NC}"
        echo "直接运行: bash start_web_simple.sh"
        ;;
        
    *)
        echo -e "${RED}无效选择${NC}"
        exit 1
        ;;
esac

echo -e "${GREEN}=== 环境设置完成 ===${NC}"
