"""日历按需聚合与分页检索 API。"""
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from ...http_cache import check_not_modified
from ...security import require_admin
from ...services import calendar as service

router = APIRouter()

StatusParam = Literal['running', 'blocked', 'completed', 'failed', 'cancelled'] | None
DATE_PATTERN = r'^\d{4}-\d{2}-\d{2}$'


@router.get('/calendar/overview', dependencies=[Depends(require_admin)])
def calendar_overview(
    request: Request,
    response: Response,
    agent: str | None = None,
    project: str | None = None,
    status: StatusParam = None,
    q: str | None = None,
):
    scope = f'overview|a={agent or ""}|p={project or ""}|s={status or ""}|q={q or ""}'
    not_mod = check_not_modified(request, response, scope)
    if not_mod is not None:
        return not_mod
    return service.get_overview(agent=agent, project=project, status=status, q=q)


@router.get('/calendar/window', dependencies=[Depends(require_admin)])
def calendar_window(
    request: Request,
    response: Response,
    from_: str = Query(alias='from', pattern=DATE_PATTERN),
    to: str = Query(pattern=DATE_PATTERN),
    scope_from: str | None = Query(default=None, pattern=DATE_PATTERN),
    scope_to: str | None = Query(default=None, pattern=DATE_PATTERN),
    include_previews: bool = True,
    agent: str | None = None,
    project: str | None = None,
    status: StatusParam = None,
    q: str | None = None,
):
    scope = (
        f'window|f={from_}|t={to}|sf={scope_from or ""}|st={scope_to or ""}|'
        f'ip={int(include_previews)}|a={agent or ""}|p={project or ""}|s={status or ""}|q={q or ""}'
    )
    not_mod = check_not_modified(request, response, scope)
    if not_mod is not None:
        return not_mod
    return service.get_window(
        from_day=from_,
        to_day=to,
        scope_from=scope_from,
        scope_to=scope_to,
        include_previews=include_previews,
        agent=agent,
        project=project,
        status=status,
        q=q,
    )


@router.get('/calendar/day', dependencies=[Depends(require_admin)])
def calendar_day(
    request: Request,
    response: Response,
    date: str = Query(pattern=DATE_PATTERN),
    agent: str | None = None,
    project: str | None = None,
    status: StatusParam = None,
    q: str | None = None,
):
    scope = f'day|d={date}|a={agent or ""}|p={project or ""}|s={status or ""}|q={q or ""}'
    not_mod = check_not_modified(request, response, scope)
    if not_mod is not None:
        return not_mod
    return service.get_day(date_key=date, agent=agent, project=project, status=status, q=q)


@router.get('/calendar/search', dependencies=[Depends(require_admin)])
def calendar_search(
    request: Request,
    response: Response,
    q: str = Query(default=''),
    agent: str | None = None,
    project: str | None = None,
    status: StatusParam = None,
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    scope = f'search|q={q}|a={agent or ""}|p={project or ""}|s={status or ""}|l={limit}|o={offset}'
    not_mod = check_not_modified(request, response, scope)
    if not_mod is not None:
        return not_mod
    return service.search_calendar(
        q=q,
        agent=agent,
        project=project,
        status=status,
        limit=limit,
        offset=offset,
    )
