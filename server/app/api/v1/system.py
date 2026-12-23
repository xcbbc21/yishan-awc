from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from ...agent_guide import public_base_url, render_agent_guide
from ...config import APP_VERSION, SERVICE_NAME, auth_required
from ...migrations import latest_schema_version

router = APIRouter()


@router.get('/health')
def health():
    return {
        'ok': True,
        'service': SERVICE_NAME,
        'version': APP_VERSION,
        'schema_version': latest_schema_version(),
        'auth_required': auth_required(),
    }

@router.get('/agent-onboarding.md', include_in_schema=False, response_class=PlainTextResponse)
def agent_onboarding(request: Request):
    """返回给 Agent 读取的动态接入说明（公开、只读、不含敏感信息）。"""
    base = public_base_url(str(request.base_url))
    return PlainTextResponse(render_agent_guide(base), media_type='text/markdown; charset=utf-8')
