# 使用官方 Python 运行环境
FROM python:3.9-slim

# 设置工作目录
WORKDIR /app

# 复制依赖文件
COPY requirements.txt ./
# 复制 last_fetch_time.txt 文件
COPY last_fetch_time.txt ./

# 安装依赖
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 复制项目代码
COPY . .

# 暴露后端服务端口（根据代码中端口填写，如5000）​
EXPOSE 5000

# 启动命令（假设入口为 main.py）
CMD [ "python","app/main.py"]