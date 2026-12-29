import pathlib

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from ...agent_guide import configured_public_url, fallback_base_url, public_base_url, render_agent_guide
from ...config import APP_VERSION, SERVICE_NAME, auth_required
from ...migrations import latest_schema_version

router = APIRouter()

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_CLIENT_FILES = {
    'onboard.py': (('scripts', 'onboard.py'), 'text/x-python; charset=utf-8'),
    'agent_cli.py': (('agent_cli.py',), 'text/x-python; charset=utf-8'),
    'mcp_server.py': (('mcp_server.py',), 'text/x-python; charset=utf-8'),
    'SKILL.md': (('docs', 'SKILL.md'), 'text/markdown; charset=utf-8'),
}


@router.get('/health')
def health(request: Request):
    configured = configured_public_url()
    effective = configured or str(request.base_url).strip().rstrip('/')
    fallback = fallback_base_url(effective)
    return {
        'ok': True,
        'service': SERVICE_NAME,
        'version': APP_VERSION,
        'schema_version': latest_schema_version(),
        'auth_required': auth_required(),
        'public_url': configured or None,
        'onboarding_url': f'{configured}/agent-onboarding.md' if configured else None,
        'fallback_url': fallback or None,
        'fallback_onboarding_url': f'{fallback}/agent-onboarding.md' if fallback else None,
    }


@router.get('/agent-onboarding.md', include_in_schema=False, response_class=PlainTextResponse)
def agent_onboarding(request: Request):
    """返回给 Agent 读取的动态接入说明（公开、只读、不含敏感信息）。"""
    base = public_base_url(str(request.base_url))
    fallback = fallback_base_url(base)
    return PlainTextResponse(render_agent_guide(base, fallback), media_type='text/markdown; charset=utf-8')


@router.get('/api/v1/client/{filename}', include_in_schema=False, response_class=PlainTextResponse)
def download_client_script(filename: str):
    """提供纯标准库客户端脚本与标准 SKILL.md 模板下载（仅限白名单 4 个公开文件，不含任何密钥或配置）。"""
    spec = _CLIENT_FILES.get(filename)
    if not spec:
        raise HTTPException(404, 'Client file not found')
    rel, media_type = spec
    target = _PROJECT_ROOT.joinpath(*rel)
    if not target.is_file():
        raise HTTPException(404, 'Client file unavailable')
    return PlainTextResponse(target.read_text(encoding='utf-8'), media_type=media_type)
