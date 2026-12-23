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
