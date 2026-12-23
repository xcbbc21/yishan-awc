import os
from pathlib import Path

# 仓库根目录：server/app/config.py -> server/app -> server -> repo root
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = str(ROOT / 'data.sqlite3')

SERVICE_NAME = 'yishan_awc'
APP_VERSION = '0.5.0'
TERMINAL_STATUSES = ('completed', 'failed', 'cancelled')
ROLES = ('super_admin', 'admin')


def db_path():
    """当前请求使用的 SQLite 数据库文件路径（可由 YISHAN_AWC_DB 覆盖）。"""
    return os.getenv('YISHAN_AWC_DB', DEFAULT_DB)


def auth_required():
    """本地回环运行默认免验证；设置 YISHAN_AWC_REQUIRE_AUTH=1 强制验证。"""
    return os.getenv('YISHAN_AWC_REQUIRE_AUTH', '0').strip().lower() in ('1', 'true', 'yes', 'on')


def cors_origins():
    """跨域白名单：YISHAN_AWC_CORS_ORIGINS 逗号分隔，例如 https://calendar.example.com。
    留空表示不启用 CORS（同源部署，例如由 Nginx/Caddy 同时托管网页和 /api）。"""
    raw = os.getenv('YISHAN_AWC_CORS_ORIGINS', '')
    return [origin.strip() for origin in raw.split(',') if origin.strip()]


def trust_proxy_headers():
    """是否信任反向代理转发的 X-Real-IP / X-Forwarded-For（云端 Caddy/Nginx 反代时设为 1）。"""
    return os.getenv('YISHAN_AWC_TRUST_PROXY', '0').strip().lower() in ('1', 'true', 'yes', 'on')


def expose_docs():
    """是否对外暴露 /docs 与 /openapi.json：本地默认开启，云端开启认证后默认关闭，可通过 YISHAN_AWC_EXPOSE_DOCS 显式覆写。"""
    raw = os.getenv('YISHAN_AWC_EXPOSE_DOCS', '').strip().lower()
    if raw in ('1', 'true', 'yes', 'on'):
        return True
    if raw in ('0', 'false', 'no', 'off'):
        return False
    return not auth_required()

def admin_password():
    """首次启动时用于初始化 admin 用户的明文密码（仅从环境或本地凭据文件读取，不入库、不进 Git）。"""
    return os.getenv('YISHAN_AWC_ADMIN_PASSWORD', '')


def admin_password_hash():
    """可直接提供预计算的密码哈希（格式：pbkdf2_sha256$迭代次数$盐$哈希）。"""
    return os.getenv('YISHAN_AWC_ADMIN_PASSWORD_HASH', '')


def session_ttl_days():
    try:
        days = int(os.getenv('YISHAN_AWC_SESSION_DAYS', '30'))
    except ValueError:
        days = 30
    return max(1, min(days, 365))


def login_max_attempts():
    try:
        n = int(os.getenv('YISHAN_AWC_LOGIN_MAX_ATTEMPTS', '5'))
    except ValueError:
        n = 5
    return max(1, n)


def login_window_seconds():
    try:
        n = int(os.getenv('YISHAN_AWC_LOGIN_WINDOW_SECONDS', '300'))
    except ValueError:
        n = 300
    return max(10, n)


def superadmin_username():
    return (os.getenv('YISHAN_AWC_SUPERADMIN_USERNAME', 'superadmin') or 'superadmin').strip() or 'superadmin'


def superadmin_password():
    """首次启动用于初始化超级管理员的明文密码（不入库、不进 Git）。"""
    return os.getenv('YISHAN_AWC_SUPERADMIN_PASSWORD', '')


def superadmin_password_hash():
    return os.getenv('YISHAN_AWC_SUPERADMIN_PASSWORD_HASH', '')


def enroll_max_attempts():
    try:
        n = int(os.getenv('YISHAN_AWC_ENROLL_MAX_ATTEMPTS', '10'))
    except ValueError:
        n = 10
    return max(1, n)


def enroll_window_seconds():
    try:
        n = int(os.getenv('YISHAN_AWC_ENROLL_WINDOW_SECONDS', '600'))
    except ValueError:
        n = 600
    return max(10, n)
