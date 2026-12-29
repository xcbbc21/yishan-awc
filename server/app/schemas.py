from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class BatchDeleteEvents(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_ids: list[UUID] = Field(min_length=1, max_length=500)


class Event(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schema_version: Literal['1.0'] = '1.0'
    task_id: UUID
    event_id: UUID
    event_type: Literal['started', 'progress', 'blocked', 'finished']
    status: Literal['running', 'blocked', 'completed', 'failed', 'cancelled']
    occurred_at: AwareDatetime
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=4000)
    kind: Literal['task', 'knowledge'] = 'task'
    project: str | None = None
    outcome: str | None = None
    blocker: str | None = None
    next_action: str | None = None
    artifacts: list[dict] = Field(default_factory=list, max_length=20)
    session_ref: str | None = None
    parent_task_id: UUID | None = None

class LoginRequest(BaseModel):
    username: str = 'admin'
    password: str


class LoginResponse(BaseModel):
    token: str
    expires_at: str
    role: str = 'admin'
    name: str = 'admin'


class MeResponse(BaseModel):
    username: str
    name: str
    role: str
    auth_type: str
    expires_at: str | None = None
    agent_id: str | None = None


class LogoutResponse(BaseModel):
    ok: bool


class AgentEnrollRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    agent_name: str = Field(min_length=1, max_length=64)
    instance_label: str = Field(default='', max_length=128)
    secret_hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    note: str = Field(default='', max_length=500)


class AgentEnrollResponse(BaseModel):
    agent_id: str
    status: str
    created_at: str


class AgentStatusResponse(BaseModel):
    agent_id: str
    agent_name: str
    instance_label: str
    status: str
    created_at: str
    decided_by: str = ''
    decided_at: str | None = None
    last_seen_at: str | None = None


class AgentListItem(BaseModel):
    agent_id: str
    agent_name: str
    instance_label: str
    status: str
    note: str = ''
    created_at: str
    decided_by: str = ''
    decided_at: str | None = None
    last_seen_at: str | None = None


class AdminUserItem(BaseModel):
    username: str
    role: str
    is_active: bool
    created_at: str
    updated_at: str


class AdminUserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: Literal['admin', 'super_admin'] = 'admin'


class AdminUserPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    password: str | None = Field(default=None, min_length=8, max_length=256)
    role: Literal['admin', 'super_admin'] | None = None
    is_active: bool | None = None


class SystemStatus(BaseModel):
    version: str
    schema_version: int
    auth_required: bool
    users: int
    agents: dict[str, int]
    tasks: int
    events: int


LlmProtocol = Literal['openai_compatible', 'anthropic', 'gemini']
TaskStatusLiteral = Literal['running', 'blocked', 'completed', 'failed', 'cancelled']


class LlmProviderCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    protocol: LlmProtocol = 'openai_compatible'
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=160)
    api_key: str = Field(default='', max_length=2048)
    extra_headers: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=35, ge=5, le=180)
    is_default: bool = False
    enabled: bool = True


class LlmProviderPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, min_length=1, max_length=80)
    protocol: LlmProtocol | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=500)
    model: str | None = Field(default=None, min_length=1, max_length=160)
    api_key: str | None = Field(default=None, max_length=2048)
    extra_headers: dict[str, str] | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=180)
    is_default: bool | None = None
    enabled: bool | None = None


class LlmProviderItem(BaseModel):
    id: str
    name: str
    protocol: LlmProtocol
    base_url: str
    model: str
    has_api_key: bool
    api_key_masked: str = ''
    extra_headers: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int
    is_default: bool
    enabled: bool
    created_at: str
    updated_at: str


class LlmProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider_id: str | None = None
    protocol: LlmProtocol | None = None
    base_url: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, max_length=160)
    api_key: str | None = Field(default=None, max_length=2048)
    extra_headers: dict[str, str] | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=180)


class LlmProviderTestResponse(BaseModel):
    ok: bool
    latency_ms: int
    model: str = ''
    reply_preview: str = ''
    error: str | None = None


class SemanticSearchRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: str = Field(min_length=1, max_length=500)
    provider_id: str | None = None
    agent: str | None = None
    project: str | None = None
    status: TaskStatusLiteral | None = None
    limit: int = Field(default=20, ge=1, le=50)


class SemanticInterpretedFilters(BaseModel):
    date_from: str | None = None
    date_to: str | None = None
    agent: str | None = None
    status: str | None = None
    keywords: list[str] = Field(default_factory=list)
    intent_summary: str = ''


class SemanticSearchItem(BaseModel):
    task_id: str
    score: int
    reason: str
    task: dict | None = None
    latest_event: dict
    matched_event_count: int


class SemanticSearchResponse(BaseModel):
    query: str
    provider_id: str
    provider_name: str
    model: str
    answer: str
    interpreted_filters: SemanticInterpretedFilters
    total: int
    items: list[SemanticSearchItem]
    latency_ms: int
    mode: Literal['single_pass', 'two_stage', 'empty']
