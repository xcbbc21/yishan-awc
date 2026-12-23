from datetime import timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime

from ...schemas import BatchDeleteEvents, Event
from ...security import Principal, identity, require_admin
from ...services import events as service

router = APIRouter()


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat() if dt is not None else None


@router.post('/events')
def report(e: Event, who: Principal = Depends(identity)):
    """Agent 上报事件。"""
    if who.role in ('admin', 'super_admin'):
        raise HTTPException(403, 'Agent required')
    return service.report_event(e, who.name)


@router.get('/events', dependencies=[Depends(require_admin)])
def events(
    task_id: UUID | None = None,
    agent: str | None = None,
    project: str | None = None,
    event_type: Literal['started', 'progress', 'blocked', 'finished'] | None = None,
    q: str | None = None,
    from_: AwareDatetime | None = Query(default=None, alias='from'),
    to: AwareDatetime | None = None,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    return service.list_events(
        task_id=str(task_id) if task_id else None,
        agent=agent,
        project=project,
        event_type=event_type,
        q=q,
        from_iso=_utc_iso(from_),
        to_iso=_utc_iso(to),
        limit=limit,
        offset=offset,
    )


@router.post('/events/batch-delete')
def delete_events(req: BatchDeleteEvents, who=Depends(require_admin)):
    return service.delete_events(req.event_ids, who.name)


@router.delete('/events/{event_id}')
def delete_event(event_id: UUID, who=Depends(require_admin)):
    return service.delete_event(event_id, who.name)