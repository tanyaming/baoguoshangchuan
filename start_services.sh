#!/bin/bash

# 启动脚本 - 用于生产环境部署

set -e

# 创建日志目录
mkdir -p logs

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== GetXSOrder 服务启动脚本 ===${NC}"

# 检查 Python 环境
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}错误: Python3 未安装${NC}"
    exit 1
fi

# 检查依赖
echo -e "${YELLOW}检查 Python 依赖...${NC}"
python3 -c "import flask, mysql.connector, schedule, requests" 2>/dev/null || {
    echo -e "${RED}错误: 缺少必要的 Python 依赖${NC}"
    echo "请运行: pip install -r requirements.txt"
    exit 1
}

# 检查数据库连接
echo -e "${YELLOW}检查数据库连接...${NC}"
if [ -f "test_db_connection.py" ]; then
    python3 test_db_connection.py || {
        echo -e "${YELLOW}警告: 数据库连接失败，应用将在无数据库模式下运行${NC}"
    }
else
    echo -e "${YELLOW}警告: test_db_connection.py 文件不存在，跳过数据库连接测试${NC}"
fi

# 检查 Gunicorn
if ! command -v gunicorn &> /dev/null; then
    echo -e "${YELLOW}安装 Gunicorn...${NC}"
    pip install gunicorn
fi

# 函数：启动 Web 服务
start_web() {
    echo -e "${GREEN}启动 Web 服务 (Gunicorn)...${NC}"

    # 确保日志目录存在且有正确权限
    mkdir -p logs
    touch logs/gunicorn_access.log logs/gunicorn_error.log
    chmod 666 logs/gunicorn_access.log logs/gunicorn_error.log 2>/dev/null || true

    # 设置 PYTHONPATH 确保模块能正确导入
    export PYTHONPATH=/app:$PYTHONPATH
    gunicorn --config gunicorn.conf.py app.wsgi:app &
    WEB_PID=$!
    echo "Web 服务 PID: $WEB_PID"
}

# 函数：启动定时任务服务
start_scheduler() {
    echo -e "${GREEN}启动定时任务服务...${NC}"
    echo "当前工作目录: $(pwd)"
    echo "检查 scheduler.py 文件:"
    ls -la app/scheduler.py
    echo "设置 PYTHONPATH: $PYTHONPATH"
    cd /app && python3 app/scheduler.py &
    SCHEDULER_PID=$!
    echo "定时任务服务 PID: $SCHEDULER_PID"
}

# 函数：停止服务
stop_services() {
    echo -e "${YELLOW}正在停止服务...${NC}"
    if [ ! -z "$WEB_PID" ]; then
        kill $WEB_PID 2>/dev/null || true
        echo "Web 服务已停止"
    fi
    if [ ! -z "$SCHEDULER_PID" ]; then
        kill $SCHEDULER_PID 2>/dev/null || true
        echo "定时任务服务已停止"
    fi
    exit 0
}

# 捕获退出信号
trap stop_services SIGINT SIGTERM

# 解析命令行参数
echo -e "${YELLOW}启动参数: ${1:-all}${NC}"
case "${1:-all}" in
    "web")
        echo -e "${GREEN}=== 仅启动 Web 服务模式 ===${NC}"
        start_web
        echo -e "${GREEN}Web 服务已启动，访问: http://localhost:59999${NC}"
        echo -e "${YELLOW}注意: 定时任务服务未启动${NC}"
        wait $WEB_PID
        ;;
    "scheduler")
        echo -e "${GREEN}=== 仅启动定时任务服务模式 ===${NC}"
        start_scheduler
        echo -e "${GREEN}定时任务服务已启动${NC}"
        echo -e "${YELLOW}注意: Web 服务未启动${NC}"
        wait $SCHEDULER_PID
        ;;
    "all"|"")
        echo -e "${GREEN}=== 启动所有服务模式 ===${NC}"
        start_web
        start_scheduler
        echo -e "${GREEN}所有服务已启动${NC}"
        echo -e "${GREEN}Web 服务: http://localhost:59999${NC}"
        echo -e "${GREEN}按 Ctrl+C 停止所有服务${NC}"
        wait
        ;;
    "dev")
        echo -e "${GREEN}=== 开发模式 ===${NC}"
        echo -e "${GREEN}启动开发模式...${NC}"
        cd app
        python3 main.py
        ;;
    *)
        echo "用法: $0 [web|scheduler|all|dev]"
        echo "  web       - 仅启动 Web 服务 (Gunicorn)"
        echo "  scheduler - 仅启动定时任务服务"
        echo "  all       - 启动所有服务 (默认)"
        echo "  dev       - 开发模式 (混合启动)"
        exit 1
        ;;
esac
