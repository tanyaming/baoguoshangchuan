#!/bin/bash

# Gunicorn 启动脚本 - 解决模块导入问题

set -e

# 获取脚本所在目录的绝对路径
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "脚本目录: $SCRIPT_DIR"

# 切换到项目根目录
cd "$SCRIPT_DIR"
echo "当前工作目录: $(pwd)"

# 设置 PYTHONPATH
export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"
echo "PYTHONPATH: $PYTHONPATH"

# 创建日志目录
mkdir -p logs
touch logs/gunicorn_access.log logs/gunicorn_error.log

# 检查 wsgi 文件是否存在
if [ ! -f "app/wsgi.py" ]; then
    echo "错误: app/wsgi.py 文件不存在"
    exit 1
fi

# 测试模块导入
echo "测试模块导入..."
python3 -c "
import sys
sys.path.insert(0, '$SCRIPT_DIR')
try:
    from app.wsgi import application
    print('✓ 模块导入成功')
except ImportError as e:
    print(f'✗ 模块导入失败: {e}')
    sys.exit(1)
"

# 启动 Gunicorn
echo "启动 Gunicorn..."
exec gunicorn \
    --config gunicorn.conf.py \
    --pythonpath "$SCRIPT_DIR" \
    app.wsgi:application
