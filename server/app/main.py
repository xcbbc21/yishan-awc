"""Yishan_AWC · API 服务入口。

只提供 REST API（/api/v1/...、/health、/docs），不托管任何网页或静态资源。
启动方式：uvicorn server.app.main:app --host 127.0.0.1 --port 8765
"""
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from .api.v1 import api_router
from .config import APP_VERSION, allowed_hosts, cors_origins, expose_docs
from .migrations import MIGRATIONS, migrate
from .security import ensure_bootstrap_users


def _extract_host(raw_host: str) -> str:
    host = (raw_host or '').strip().lower()
    if not host:
        return ''
    if host.startswith('['):
        end = host.find(']')
        return host[1:end] if end != -1 else host
    return host.split(':', 1)[0].rstrip('.')


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    migrate()
    ensure_bootstrap_users()
    yield


def create_app() -> FastAPI:
    docs_enabled = expose_docs()
    application = FastAPI(
        title='Yishan_AWC API',
        version=APP_VERSION,
        lifespan=_lifespan,
        docs_url='/docs' if docs_enabled else None,
        redoc_url='/redoc' if docs_enabled else None,
        openapi_url='/openapi.json' if docs_enabled else None,
    )
    application.add_middleware(GZipMiddleware, minimum_size=1024)
    hosts = allowed_hosts()
    if hosts:
        allow_set = {h.rstrip('.') for h in hosts} | {'127.0.0.1', 'localhost', '::1'}

        @application.middleware('http')
        async def _enforce_allowed_hosts(request: Request, call_next):
            req_host = _extract_host(request.headers.get('host', ''))
            if req_host not in allow_set:
                return JSONResponse({'detail': 'Host not allowed'}, status_code=421)
            return await call_next(request)

    origins = cors_origins()
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=['*'],
            allow_headers=['*'],
        )
    application.include_router(api_router)
    return application


app = create_app()
if os.getenv('YISHAN_AWC_SKIP_IMPORT_INIT', '0').strip().lower() not in ('1', 'true', 'yes', 'on'):
    migrate()
    ensure_bootstrap_users()

# 兼容既有测试与外部脚本：from server.app.main import migrate
__all__ = ['app', 'create_app', 'migrate', 'MIGRATIONS']