from datetime import timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime

from ...http_cache import check_not_modified
from ...security import require_admin
from ...services import tasks as service

router = APIRouter()


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat() if dt is not None else None


@router.get('/tasks', dependencies=[Depends(require_admin)])
def tasks(
    request: Request,
    response: Response,
    agent: str | None = None,
    project: str | None = None,
    status: Literal['running', 'blocked', 'completed', 'failed', 'cancelled'] | None = None,
    q: str | None = None,
    from_: AwareDatetime | None = Query(default=None, alias='from'),
    to: AwareDatetime | None = None,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    f_iso = _utc_iso(from_)
    t_iso = _utc_iso(to)
    scope = f'tasks|a={agent or ""}|p={project or ""}|s={status or ""}|q={q or ""}|f={f_iso or ""}|t={t_iso or ""}|l={limit}|o={offset}'
    not_mod = check_not_modified(request, response, scope)
    if not_mod is not None:
        return not_mod
    return service.list_tasks(
        agent=agent,
        project=project,
        status=status,
        q=q,
        from_iso=f_iso,
        to_iso=t_iso,
        limit=limit,
        offset=offset,
    )


@router.get('/tasks/{task_id}', dependencies=[Depends(require_admin)])
def task_detail(task_id: UUID, request: Request, response: Response):
    not_mod = check_not_modified(request, response, f'task|{task_id}')
    if not_mod is not None:
        return not_mod
    return service.get_task(task_id)


@router.delete('/tasks/{task_id}')
def delete_task(task_id: UUID, who=Depends(require_admin)):
    return service.delete_task(task_id, who.name)
