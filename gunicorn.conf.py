# Gunicorn 配置文件
import multiprocessing
import os

# 服务器套接字
bind = "0.0.0.0:59999"
backlog = 2048

# Worker 进程
workers = multiprocessing.cpu_count() * 2 + 1  # 推荐的 worker 数量
worker_class = "sync"  # 同步 worker 类型，适合 I/O 密集型应用
worker_connections = 1000
timeout = 30
keepalive = 2

# 重启
max_requests = 1000  # 每个 worker 处理的最大请求数，防止内存泄漏
max_requests_jitter = 50  # 随机化重启，避免所有 worker 同时重启
preload_app = True  # 预加载应用，提高性能

# 日志
accesslog = "logs/gunicorn_access.log"
errorlog = "logs/gunicorn_error.log"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# 进程命名
proc_name = "getxsorder_web"

# 用户和组（生产环境建议设置）
# user = "www-data"
# group = "www-data"

# 临时目录
tmp_upload_dir = None

# 安全
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190

# 性能调优
worker_tmp_dir = "/dev/shm"  # 使用内存文件系统提高性能（Linux）

# 钩子函数
def on_starting(server):
    """服务器启动时调用"""
    server.log.info("Gunicorn server is starting...")

def on_reload(server):
    """服务器重载时调用"""
    server.log.info("Gunicorn server is reloading...")

def when_ready(server):
    """服务器准备就绪时调用"""
    server.log.info("Gunicorn server is ready. Listening on: %s", server.address)

def worker_int(worker):
    """Worker 收到 SIGINT 信号时调用"""
    worker.log.info("worker received INT or QUIT signal")

def pre_fork(server, worker):
    """Worker 进程 fork 之前调用"""
    server.log.info("Worker spawned (pid: %s)", worker.pid)

def post_fork(server, worker):
    """Worker 进程 fork 之后调用"""
    server.log.info("Worker spawned (pid: %s)", worker.pid)

def post_worker_init(worker):
    """Worker 进程初始化完成后调用"""
    worker.log.info("Worker initialized (pid: %s)", worker.pid)

def worker_abort(worker):
    """Worker 进程异常退出时调用"""
    worker.log.info("Worker aborted (pid: %s)", worker.pid)

# 环境变量
import os
current_dir = os.getcwd()
raw_env = [
    f'PYTHONPATH={current_dir}',
]
