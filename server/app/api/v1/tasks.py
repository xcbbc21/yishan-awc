from datetime import timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime

from ...security import require_admin
from ...services import tasks as service

router = APIRouter()


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat() if dt is not None else None


@router.get('/tasks', dependencies=[Depends(require_admin)])
def tasks(
    agent: str | None = None,
    project: str | None = None,
    status: Literal['running', 'blocked', 'completed', 'failed', 'cancelled'] | None = None,
    q: str | None = None,
    from_: AwareDatetime | None = Query(default=None, alias='from'),
    to: AwareDatetime | None = None,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    return service.list_tasks(
        agent=agent,
        project=project,
        status=status,
        q=q,
        from_iso=_utc_iso(from_),
        to_iso=_utc_iso(to),
        limit=limit,
        offset=offset,
    )


@router.get('/tasks/{task_id}', dependencies=[Depends(require_admin)])
def task_detail(task_id: UUID):
    return service.get_task(task_id)


@router.delete('/tasks/{task_id}')
def delete_task(task_id: UUID, who=Depends(require_admin)):
    return service.delete_task(task_id, who.name)