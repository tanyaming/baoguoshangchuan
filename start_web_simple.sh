#!/bin/bash

# 简化的 Web 服务启动脚本

set -e

echo "=== 启动 GetXSOrder Web 服务 ==="

# 检查并创建虚拟环境
if [ ! -d "venv" ]; then
    echo "创建虚拟环境..."
    python3 -m venv venv
    echo "✓ 虚拟环境创建完成"
fi

# 激活虚拟环境
echo "激活虚拟环境..."
source venv/bin/activate
echo "✓ 虚拟环境已激活"

# 检查并安装依赖
if [ -f "requirements.txt" ]; then
    echo "检查 Python 依赖..."
    pip install -r requirements.txt
    echo "✓ 依赖安装完成"
fi

# 获取当前目录
CURRENT_DIR=$(pwd)
echo "当前目录: $CURRENT_DIR"

# 设置 PYTHONPATH
export PYTHONPATH="$CURRENT_DIR:$PYTHONPATH"
echo "PYTHONPATH: $PYTHONPATH"

# 创建日志目录
mkdir -p logs

# 测试模块导入
echo "测试模块导入..."
python3 -c "
import sys
import os
sys.path.insert(0, '$CURRENT_DIR')
try:
    from app.wsgi import application
    print('✓ 模块导入成功')
    print('✓ Flask应用对象类型:', type(application))
except Exception as e:
    print('✗ 模块导入失败:', e)
    import traceback
    traceback.print_exc()
    sys.exit(1)
"

if [ $? -eq 0 ]; then
    echo "✓ 模块导入测试通过"
else
    echo "✗ 模块导入测试失败"
    exit 1
fi

# 启动 Gunicorn
echo "启动 Gunicorn..."
exec gunicorn \
    --bind 0.0.0.0:59999 \
    --workers 4 \
    --timeout 30 \
    --pythonpath "$CURRENT_DIR" \
    --access-logfile logs/gunicorn_access.log \
    --error-logfile logs/gunicorn_error.log \
    --log-level info \
    app.wsgi:application
