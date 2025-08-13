# 使用官方 Python 运行环境
FROM python:3.9-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖和时区数据
RUN apt-get update && apt-get install -y \
    gcc \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# 设置时区为中国标准时间
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# 复制依赖文件
COPY requirements.txt ./
# 复制 last_fetch_time.txt 文件
COPY last_fetch_time.txt ./

# 安装 Python 依赖（包括 Gunicorn）
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt gunicorn

# 复制项目代码
COPY . .

# 创建日志目录
RUN mkdir -p logs

# 设置启动脚本权限
RUN chmod +x start_services.sh

# 暴露后端服务端口
EXPOSE 59999

# 设置环境变量
ENV PYTHONPATH=/app

# 启动命令 - 默认启动所有服务
CMD ["./start_services.sh", "all"]