"""日历视图专用聚合查询服务（按时间窗口与按需加载，避免全库拉取）。"""
from collections import defaultdict

from ..db import connect
from .events import serialize_event_row
from .tasks import serialize_task_row

ALL_STATUSES = ('running', 'blocked', 'completed', 'failed', 'cancelled')
STATUS_WEIGHT = {'blocked': 0, 'running': 1, 'failed': 2, 'completed': 3, 'cancelled': 4}


def _empty_status_counts() -> dict[str, int]:
    return {s: 0 for s in ALL_STATUSES}


def _event_filter_clauses(
    *,
    agent: str | None = None,
    project: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> tuple[list[str], list[object]]:
    """构造 events e JOIN tasks t 的通用过滤条件，与前端 eventMatches 语义一致。"""
    clauses: list[str] = []
    params: list[object] = []
    if agent:
        clauses.append('COALESCE(NULLIF(t.agent, ""), e.agent) = ?')
        params.append(agent)
    if project:
        clauses.append('COALESCE(NULLIF(t.project, ""), e.project) = ?')
        params.append(project)
    if status:
        clauses.append('COALESCE(t.status, e.status) = ?')
        params.append(status)
    needle = (q or '').strip().casefold()
    if needle:
        clauses.append('(INSTR(e.search_text, ?) > 0 OR INSTR(COALESCE(t.search_text, ""), ?) > 0)')
        params.extend([needle, needle])
    return clauses, params


def get_overview(
    *,
    agent: str | None = None,
    project: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> dict:
    """返回侧边栏与顶栏所需的全局轻量元数据（筛选选项、总计数、状态统计、未结事项）。"""
    with connect() as c:
        total_tasks = c.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        total_events = c.execute('SELECT COUNT(*) FROM events').fetchone()[0]

        agent_rows = c.execute(
            "SELECT agent, COUNT(*) AS cnt FROM tasks WHERE agent != '' GROUP BY agent"
        ).fetchall()
        agents = [[r['agent'], int(r['cnt'])] for r in agent_rows]

        proj_map: dict[str, int] = {}
        for r in c.execute(
            "SELECT project, COUNT(*) AS cnt FROM tasks WHERE project IS NOT NULL AND project != '' GROUP BY project"
        ).fetchall():
            proj_map[r['project']] = int(r['cnt'])
        # 兼容只在事件中出现 project 的历史记录（与 filterOptions 保持一致）
        for r in c.execute(
            "SELECT project, COUNT(*) AS cnt FROM events WHERE project IS NOT NULL AND project != '' GROUP BY project"
        ).fetchall():
            if r['project'] not in proj_map:
                proj_map[r['project']] = int(r['cnt'])
        projects = [[k, v] for k, v in proj_map.items()]

        # status_totals：按 agent/project/q 过滤，忽略 status 本身（按任务去重）
        status_totals = _empty_status_counts()
        needle = (q or '').strip().casefold()
        if not agent and not project and not needle:
            for r in c.execute('SELECT status, COUNT(*) AS cnt FROM tasks GROUP BY status').fetchall():
                st = r['status']
                if st in status_totals:
                    status_totals[st] = int(r['cnt'])
        elif not project and not needle and agent:
            for r in c.execute(
                'SELECT status, COUNT(*) AS cnt FROM tasks WHERE agent = ? GROUP BY status',
                (agent,),
            ).fetchall():
                st = r['status']
                if st in status_totals:
                    status_totals[st] = int(r['cnt'])
        else:
            ev_clauses, ev_params = _event_filter_clauses(agent=agent, project=project, status=None, q=q)
            sql = (
                'SELECT COALESCE(t.status, e.status) AS st, COUNT(DISTINCT e.task_id) AS cnt '
                'FROM events e LEFT JOIN tasks t ON t.id = e.task_id'
            )
            if ev_clauses:
                sql += ' WHERE ' + ' AND '.join(ev_clauses)
            sql += ' GROUP BY st'
            for r in c.execute(sql, ev_params).fetchall():
                st = r['st']
                if st in status_totals:
                    status_totals[st] = int(r['cnt'])

        # 未结事项（running / blocked），按当前全部筛选条件过滤
        open_clauses = ["status IN ('running', 'blocked')"]
        open_params: list[object] = []
        if status and status != 'all':
            open_clauses.append('status = ?')
            open_params.append(status)
        if agent:
            open_clauses.append('agent = ?')
            open_params.append(agent)
        if project:
            open_clauses.append('project = ?')
            open_params.append(project)
        if needle:
            open_clauses.append('INSTR(search_text, ?) > 0')
            open_params.append(needle)
        open_sql = (
            'SELECT agent, created_at, updated_at, finished_at, payload FROM tasks '
            'WHERE ' + ' AND '.join(open_clauses) + ' ORDER BY occurred_at DESC LIMIT 500'
        )
        open_rows = c.execute(open_sql, open_params).fetchall()
        open_tasks = [serialize_task_row(r) for r in open_rows]

    return {
        'total_tasks': int(total_tasks),
        'total_events': int(total_events),
        'agents': agents,
        'projects': projects,
        'status_totals': status_totals,
        'open_tasks': open_tasks,
    }


def get_window(
    *,
    from_day: str,
    to_day: str,
    scope_from: str | None = None,
    scope_to: str | None = None,
    include_previews: bool = True,
    agent: str | None = None,
    project: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> dict:
    """返回指定日期窗口（月/周网格）内每日聚合指标与当前范围汇总，不读取事件大文本 payload。"""
    s_from = scope_from or from_day
    s_to = scope_to or to_day
    clauses, params = _event_filter_clauses(agent=agent, project=project, status=status, q=q)
    clauses.insert(0, 'e.occurred_day >= ? AND e.occurred_day <= ?')
    params = [from_day, to_day, *params]

    sql = (
        'SELECT e.task_id, e.occurred_day, e.occurred_at, e.received_at, e.rowid AS rid, '
        'e.status AS event_status, t.status AS task_status, t.title AS task_title '
        'FROM events e LEFT JOIN tasks t ON t.id = e.task_id '
        'WHERE ' + ' AND '.join(clauses) + ' '
        'ORDER BY e.occurred_at ASC, e.received_at ASC, e.rowid ASC'
    )
    with connect() as c:
        rows = c.execute(sql, params).fetchall()

    # 按日聚合：每个任务取当日最新事件的 status/time，精确对齐前端 daySummary()
    day_event_counts: dict[str, int] = defaultdict(int)
    day_tasks: dict[str, dict[str, tuple[str, str, str]]] = defaultdict(dict)
    scope_event_count = 0
    scope_task_statuses: dict[str, str] = {}

    for r in rows:
        day = r['occurred_day']
        if not day:
            continue
        tid = str(r['task_id'])
        ev_status = r['event_status'] or 'running'
        t_status = r['task_status'] or ev_status
        title = r['task_title'] or ''
        occ = r['occurred_at'] or ''

        day_event_counts[day] += 1
        # 因查询已按 occurred_at ASC, received_at ASC, rowid ASC 排序，后出现的即当日最新事件
        day_tasks[day][tid] = (ev_status, occ, title)

        if s_from <= day <= s_to:
            scope_event_count += 1
            scope_task_statuses[tid] = t_status

    days_out: dict[str, dict] = {}
    for day, tmap in day_tasks.items():
        st_counts = _empty_status_counts()
        for ev_status, _occ, _title in tmap.values():
            if ev_status in st_counts:
                st_counts[ev_status] += 1
        entry: dict = {
            'task_count': len(tmap),
            'event_count': day_event_counts[day],
            'status_counts': st_counts,
        }
        if include_previews:
            # 排序与 groupDayByTask 一致：阻塞/进行中优先，同权重按最新事件时间倒序
            items = [
                (STATUS_WEIGHT.get(ev_status, 9), occ, tid, title, ev_status)
                for tid, (ev_status, occ, title) in tmap.items()
            ]
            items.sort(key=lambda x: x[1], reverse=True)
            items.sort(key=lambda x: x[0])
            entry['previews'] = [
                {
                    'task_id': tid,
                    'title': title,
                    'latest_status': ev_status,
                    'occurred_at': occ,
                }
                for _w, occ, tid, title, ev_status in items[:2]
            ]
        days_out[day] = entry

    scope_status_counts = _empty_status_counts()
    for st in scope_task_statuses.values():
        if st in scope_status_counts:
            scope_status_counts[st] += 1

    return {
        'from': from_day,
        'to': to_day,
        'scope_from': s_from,
        'scope_to': s_to,
        'days': days_out,
        'scope_stats': {
            'task_count': len(scope_task_statuses),
            'event_count': scope_event_count,
            'current_status_counts': scope_status_counts,
        },
    }


def get_day(
    *,
    date_key: str,
    agent: str | None = None,
    project: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> dict:
    """返回指定上海日期的完整事件列表、关联任务快照及各任务全库事件总数。"""
    clauses, params = _event_filter_clauses(agent=agent, project=project, status=status, q=q)
    clauses.insert(0, 'e.occurred_day = ?')
    params = [date_key, *params]

    sql = (
        'SELECT e.task_id, e.agent, e.received_at, e.applied, e.late, e.payload '
        'FROM events e LEFT JOIN tasks t ON t.id = e.task_id '
        'WHERE ' + ' AND '.join(clauses) + ' '
        'ORDER BY e.occurred_at ASC, e.received_at ASC, e.rowid ASC'
    )
    with connect() as c:
        event_rows = c.execute(sql, params).fetchall()
        events_out = [serialize_event_row(r) for r in event_rows]
        task_ids = list(dict.fromkeys(str(r['task_id']) for r in event_rows))
        tasks_out: list[dict] = []
        task_event_counts: dict[str, int] = {}
        if task_ids:
            placeholders = ','.join('?' * len(task_ids))
            t_rows = c.execute(
                f'SELECT agent, created_at, updated_at, finished_at, payload FROM tasks WHERE id IN ({placeholders})',
                task_ids,
            ).fetchall()
            tasks_out = [serialize_task_row(r) for r in t_rows]
            cnt_rows = c.execute(
                f'SELECT task_id, COUNT(*) AS cnt FROM events WHERE task_id IN ({placeholders}) GROUP BY task_id',
                task_ids,
            ).fetchall()
            task_event_counts = {str(r['task_id']): int(r['cnt']) for r in cnt_rows}

    return {
        'date': date_key,
        'events': events_out,
        'tasks': tasks_out,
        'task_event_counts': task_event_counts,
    }


def search_calendar(
    *,
    q: str,
    agent: str | None = None,
    project: str | None = None,
    status: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict:
    """跨全部日期按关键词检索任务与事件，按任务去重并分页，仅反序列化当前页结果。"""
    needle = (q or '').strip()
    if not needle:
        return {'total': 0, 'limit': limit, 'offset': offset, 'has_more': False, 'items': []}

    clauses, params = _event_filter_clauses(agent=agent, project=project, status=status, q=needle)
    sql = (
        'SELECT e.id AS event_id, e.task_id, e.occurred_at, e.received_at, e.rowid AS rid '
        'FROM events e LEFT JOIN tasks t ON t.id = e.task_id '
        'WHERE ' + ' AND '.join(clauses) + ' '
        'ORDER BY e.occurred_at ASC, e.received_at ASC, e.rowid ASC'
    )
    with connect() as c:
        rows = c.execute(sql, params).fetchall()

        grouped: dict[str, tuple[int, str, str]] = {}
        for r in rows:
            tid = str(r['task_id'])
            occ = r['occurred_at'] or ''
            eid = str(r['event_id'])
            prev = grouped.get(tid)
            if prev is None:
                grouped[tid] = (1, eid, occ)
            else:
                grouped[tid] = (prev[0] + 1, eid, occ)

        ordered = sorted(grouped.items(), key=lambda kv: kv[1][2], reverse=True)
        total = len(ordered)
        page = ordered[offset: offset + limit]

        items_out: list[dict] = []
        if page:
            page_task_ids = [tid for tid, _ in page]
            page_event_ids = [info[1] for _, info in page]
            t_ph = ','.join('?' * len(page_task_ids))
            e_ph = ','.join('?' * len(page_event_ids))
            t_rows = c.execute(
                f'SELECT id, agent, created_at, updated_at, finished_at, payload FROM tasks WHERE id IN ({t_ph})',
                page_task_ids,
            ).fetchall()
            task_map = {str(r['id']): serialize_task_row(r) for r in t_rows}
            e_rows = c.execute(
                f'SELECT id, agent, received_at, applied, late, payload FROM events WHERE id IN ({e_ph})',
                page_event_ids,
            ).fetchall()
            event_map = {str(r['id']): serialize_event_row(r) for r in e_rows}

            for tid, (matched_count, latest_eid, _occ) in page:
                latest_ev = event_map.get(latest_eid)
                if not latest_ev:
                    continue
                items_out.append({
                    'task_id': tid,
                    'task': task_map.get(tid),
                    'matched_event_count': matched_count,
                    'latest_event': latest_ev,
                })

    return {
        'total': total,
        'limit': limit,
        'offset': offset,
        'has_more': offset + len(items_out) < total,
        'items': items_out,
    }
