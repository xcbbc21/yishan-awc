"""LLM 自定义模型厂商管理与语义查询 API 路由。"""
from fastapi import APIRouter, Depends

from ... import security
from ...schemas import (
    LlmProviderCreate,
    LlmProviderItem,
    LlmProviderPatch,
    LlmProviderTestRequest,
    LlmProviderTestResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from ...services import llm_providers as provider_service
from ...services import semantic as semantic_service

router = APIRouter()


@router.get('/llm/providers', response_model=list[LlmProviderItem])
def list_llm_providers(who: security.Principal = Depends(security.require_admin)):
    return provider_service.list_providers()


@router.post('/llm/providers', response_model=LlmProviderItem, status_code=201)
def create_llm_provider(req: LlmProviderCreate, who: security.Principal = Depends(security.require_admin)):
    return provider_service.create_provider(req, who.name)


@router.patch('/llm/providers/{provider_id}', response_model=LlmProviderItem)
def patch_llm_provider(
    provider_id: str,
    req: LlmProviderPatch,
    who: security.Principal = Depends(security.require_admin),
):
    return provider_service.update_provider(provider_id, req, who.name)


@router.delete('/llm/providers/{provider_id}')
def delete_llm_provider(provider_id: str, who: security.Principal = Depends(security.require_admin)):
    return provider_service.delete_provider(provider_id, who.name)


@router.post('/llm/providers/{provider_id}/default', response_model=LlmProviderItem)
def set_default_llm_provider(provider_id: str, who: security.Principal = Depends(security.require_admin)):
    return provider_service.set_default_provider(provider_id, who.name)


@router.post('/llm/providers/test', response_model=LlmProviderTestResponse)
def test_llm_provider(
    req: LlmProviderTestRequest,
    who: security.Principal = Depends(security.require_admin),
):
    return provider_service.test_provider(req)


@router.post('/calendar/semantic-search', response_model=SemanticSearchResponse)
def semantic_search_calendar(
    req: SemanticSearchRequest,
    who: security.Principal = Depends(security.require_admin),
):
    return semantic_service.semantic_search(req)
