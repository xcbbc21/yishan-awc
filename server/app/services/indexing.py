"""SQLite 索引列与上海时区日期/检索文本提取工具。"""
from datetime import datetime, timedelta, timezone

SHANGHAI_TZ = timezone(timedelta(hours=8))


def shanghai_day_and_hour(iso_str: str | None) -> tuple[str | None, int | None]:
    """将 ISO-8601 时间戳转换为 Asia/Shanghai（固定 UTC+8）的日期键 YYYY-MM-DD 与小时 0-23。"""
    if not iso_str:
        return None, None
    s = str(iso_str).strip()
    if not s:
        return None, None
    if s.endswith('Z') or s.endswith('z'):
        s = s[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None, None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    sh = dt.astimezone(SHANGHAI_TZ)
    return sh.strftime('%Y-%m-%d'), sh.hour


def build_search_text(payload: dict | None, agent: str | None = None) -> str:
    """生成用于 SQLite 大小写无关子串检索的归一化文本（兼容 1~2 字中文检索）。"""
    d = payload if isinstance(payload, dict) else {}
    parts: list[str] = []
    for key in ('title', 'summary', 'outcome', 'blocker', 'next_action', 'project'):
        v = d.get(key)
        if v is not None:
            text = str(v).strip()
            if text:
                parts.append(text)
    ag = agent if agent is not None else d.get('agent')
    if ag:
        text = str(ag).strip()
        if text:
            parts.append(text)
    return '\n'.join(parts).casefold()


def extract_task_index_fields(payload: dict | None, agent: str) -> tuple[str | None, str, str, str]:
    """提取 tasks 表的结构化索引列：(project, kind, title, search_text)。"""
    d = payload if isinstance(payload, dict) else {}
    proj = d.get('project')
    project = str(proj) if proj not in (None, '') else None
    kind = str(d.get('kind') or 'task')
    title = str(d.get('title') or '')
    return project, kind, title, build_search_text(d, agent)


def extract_event_index_fields(
    payload: dict | None,
    agent: str,
    occurred_at: str | None,
) -> tuple[str | None, str | None, str | None, str | None, int | None, str]:
    """提取 events 表的结构化索引列：(project, event_type, status, occurred_day, occurred_hour, search_text)。"""
    d = payload if isinstance(payload, dict) else {}
    proj = d.get('project')
    project = str(proj) if proj not in (None, '') else None
    event_type = str(d.get('event_type')) if d.get('event_type') else None
    status = str(d.get('status')) if d.get('status') else None
    occ = occurred_at or d.get('occurred_at')
    day, hour = shanghai_day_and_hour(occ)
    return project, event_type, status, day, hour, build_search_text(d, agent)
