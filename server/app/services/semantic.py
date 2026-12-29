"""自适应单阶段 / 两阶段 LLM 语义检索引擎。"""
from datetime import datetime, timezone
import json
import re
import time

from fastapi import HTTPException
import httpx

from ..db import connect
from ..schemas import SemanticSearchRequest
from .events import serialize_event_row
from .indexing import SHANGHAI_TZ, shanghai_day_and_hour
from .llm_client import LlmUpstreamError, chat_completion, extract_json_object
from .llm_providers import resolve_provider
from .tasks import serialize_task_row

SINGLE_PASS_LIMIT = 40
MAX_CANDIDATES = 40
MIN_KEYWORD_RECALL = 15
VALID_STATUSES = ('running', 'blocked', 'completed', 'failed', 'cancelled')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
TOKEN_RE = re.compile(r'[\u4e00-\u9fff]{2,}|[A-Za-z0-9_.-]{2,}')
WEEKDAYS_ZH = ('周一', '周二', '周三', '周四', '周五', '周六', '周日')


def _clip(text: object, max_len: int) -> str:
    s = str(text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if len(s) > max_len:
        return s[:max_len] + '…'
    return s


def _today_shanghai_label() -> tuple[str, str]:
    now = datetime.now(timezone.utc).astimezone(SHANGHAI_TZ)
    return now.strftime('%Y-%m-%d'), WEEKDAYS_ZH[now.weekday()]


def _task_digest(row) -> dict:
    try:
        payload = json.loads(row['payload'])
    except (ValueError, TypeError):
        payload = {}
    created_day, _ = shanghai_day_and_hour(row['created_at'])
    updated_day, _ = shanghai_day_and_hour(row['updated_at'] or row['occurred_at'])
    digest = {
        'task_id': str(row['id']),
        'title': _clip(row['title'] or payload.get('title'), 100),
        'agent': row['agent'],
        'project': row['project'] or '',
        'status': payload.get('status') or row['status'],
        'created_day': created_day or '',
        'updated_day': updated_day or '',
        'summary': _clip(payload.get('summary'), 220),
    }
    if payload.get('outcome'):
        digest['outcome'] = _clip(payload.get('outcome'), 180)
    if payload.get('blocker'):
        digest['blocker'] = _clip(payload.get('blocker'), 140)
    if payload.get('next_action'):
        digest['next_action'] = _clip(payload.get('next_action'), 140)
    return digest


def _heuristic_keywords(query: str) -> list[str]:
    stop = {'最近', '本周', '上周', '今天', '昨天', '哪些', '什么', '一下', '帮我', '总结', '查看', '任务', '记录', '工作', '有没有'}
    tokens = []
    for tok in TOKEN_RE.findall(query):
        low = tok.casefold()
        if low in stop:
            continue
        if low not in tokens:
            tokens.append(low)
    return tokens[:8]


def _base_scope_clauses(req: SemanticSearchRequest) -> tuple[list[str], list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    if req.agent:
        clauses.append('agent = ?')
        params.append(req.agent)
    if req.project:
        clauses.append('project = ?')
        params.append(req.project)
    if req.status:
        clauses.append('status = ?')
        params.append(req.status)
    return clauses, params


def _clean_date(val: object) -> str | None:
    if not val:
        return None
    s = str(val).strip()
    return s if DATE_RE.match(s) else None


def _clean_keywords(raw: object, fallback_query: str) -> list[str]:
    out: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            kw = str(item or '').strip().casefold()
            if kw and kw not in out:
                out.append(kw)
            if len(out) >= 12:
                break
    if not out:
        out = _heuristic_keywords(fallback_query)
    return out


def _clean_interpreted_filters(raw: object, fallback_intent: str = '') -> dict:
    d = raw if isinstance(raw, dict) else {}
    st = str(d.get('status') or '').strip().lower()
    return {
        'date_from': _clean_date(d.get('date_from')),
        'date_to': _clean_date(d.get('date_to')),
        'agent': str(d.get('agent')).strip() if d.get('agent') else None,
        'status': st if st in VALID_STATUSES else None,
        'keywords': [str(k).strip() for k in (d.get('keywords') or []) if str(k).strip()][:12]
        if isinstance(d.get('keywords'), list) else [],
        'intent_summary': _clip(d.get('intent_summary') or fallback_intent, 120),
    }


def _recall_candidates(
    req: SemanticSearchRequest,
    interpreted: dict,
    *,
    use_inferred_dates: bool = True,
    use_inferred_agent: bool = True,
    use_inferred_status: bool = True,
) -> list:
    clauses, params = _base_scope_clauses(req)

    if use_inferred_agent and not req.agent and interpreted.get('agent'):
        clauses.append('agent = ?')
        params.append(interpreted['agent'])
    if use_inferred_status and not req.status and interpreted.get('status'):
        clauses.append('status = ?')
        params.append(interpreted['status'])

    date_from = interpreted.get('date_from') if use_inferred_dates else None
    date_to = interpreted.get('date_to') if use_inferred_dates else None
    if date_from and date_to:
        clauses.append(
            'EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.occurred_day >= ? AND e.occurred_day <= ?)'
        )
        params.extend([date_from, date_to])
    elif date_from:
        clauses.append(
            'EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.occurred_day >= ?)'
        )
        params.append(date_from)
    elif date_to:
        clauses.append(
            'EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.occurred_day <= ?)'
        )
        params.append(date_to)

    where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
    keywords = [k.casefold() for k in (interpreted.get('keywords') or []) if k.strip()]

    with connect() as c:
        if keywords:
            score_parts = []
            score_params: list[object] = []
            for kw in keywords:
                score_parts.append(
                    '(CASE WHEN INSTR(tasks.search_text, ?) > 0 THEN 2 '
                    'WHEN EXISTS (SELECT 1 FROM events ev WHERE ev.task_id = tasks.id AND INSTR(ev.search_text, ?) > 0) THEN 1 '
                    'ELSE 0 END)'
                )
                score_params.extend([kw, kw])
            score_expr = ' + '.join(score_parts)
            sql = (
                f'SELECT tasks.*, ({score_expr}) AS _kw_score '
                f'FROM tasks {where_sql} '
                'ORDER BY _kw_score DESC, occurred_at DESC LIMIT ?'
            )
            rows = c.execute(sql, [*score_params, *params, MAX_CANDIDATES]).fetchall()
            matched = [r for r in rows if r['_kw_score'] > 0]
            if len(matched) >= MIN_KEYWORD_RECALL:
                return matched[:MAX_CANDIDATES]
            return rows[:MAX_CANDIDATES]

        sql = f'SELECT tasks.* FROM tasks {where_sql} ORDER BY occurred_at DESC LIMIT ?'
        return c.execute(sql, [*params, MAX_CANDIDATES]).fetchall()


def _hydrate_matches(raw_matches: object, candidate_ids: set[str], limit: int) -> list[dict]:
    if not isinstance(raw_matches, list):
        return []
    best: dict[str, tuple[int, str]] = {}
    for item in raw_matches:
        if not isinstance(item, dict):
            continue
        tid = str(item.get('task_id') or '').strip()
        if not tid or tid not in candidate_ids:
            continue
        try:
            score = int(round(float(item.get('score', 0))))
        except (ValueError, TypeError):
            score = 0
        score = max(0, min(100, score))
        reason = _clip(item.get('reason') or '语义相关', 180)
        prev = best.get(tid)
        if prev is None or score > prev[0]:
            best[tid] = (score, reason)

    ordered = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)[:limit]
    if not ordered:
        return []

    ids = [tid for tid, _ in ordered]
    ph = ','.join('?' * len(ids))
    with connect() as c:
        t_rows = c.execute(
            f'SELECT id, agent, created_at, updated_at, finished_at, payload FROM tasks WHERE id IN ({ph})',
            ids,
        ).fetchall()
        task_map = {str(r['id']): serialize_task_row(r) for r in t_rows}

        e_rows = c.execute(
            f'SELECT task_id, agent, received_at, applied, late, payload, rowid AS rid '
            f'FROM events WHERE task_id IN ({ph}) '
            'ORDER BY occurred_at ASC, received_at ASC, rowid ASC',
            ids,
        ).fetchall()
        latest_event_map: dict[str, dict] = {}
        event_count_map: dict[str, int] = {}
        for er in e_rows:
            tid = str(er['task_id'])
            event_count_map[tid] = event_count_map.get(tid, 0) + 1
            latest_event_map[tid] = serialize_event_row(er)

    hydrated: list[dict] = []
    for tid, (score, reason) in ordered:
        latest_ev = latest_event_map.get(tid)
        task_obj = task_map.get(tid)
        if not latest_ev and task_obj:
            latest_ev = task_obj
        if not latest_ev:
            continue
        hydrated.append({
            'task_id': tid,
            'score': score,
            'reason': reason,
            'task': task_obj,
            'latest_event': latest_ev,
            'matched_event_count': event_count_map.get(tid, 1 if task_obj else 0),
        })
    return hydrated


def semantic_search(req: SemanticSearchRequest, *, transport: httpx.BaseTransport | None = None) -> dict:
    """执行自适应单阶段 / 两阶段 LLM 语义查询与总结。"""
    started = time.perf_counter()
    query = req.query.strip()
    if not query:
        raise HTTPException(422, '查询内容不能为空')

    provider = resolve_provider(req.provider_id)
    clauses, params = _base_scope_clauses(req)
    where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''

    with connect() as c:
        total_in_scope = int(c.execute(f'SELECT COUNT(*) FROM tasks {where_sql}', params).fetchone()[0])
        agent_list = [r[0] for r in c.execute("SELECT DISTINCT agent FROM tasks WHERE agent != '' ORDER BY agent").fetchall()]
        project_list = [
            r[0] for r in c.execute("SELECT DISTINCT project FROM tasks WHERE project IS NOT NULL AND project != '' ORDER BY project").fetchall()
        ]

    if total_in_scope == 0:
        return {
            'query': query,
            'provider_id': provider.id,
            'provider_name': provider.name,
            'model': provider.model,
            'answer': '当前筛选范围内暂无工作记录可供语义查询。',
            'interpreted_filters': _clean_interpreted_filters(None, '无匹配数据'),
            'total': 0,
            'items': [],
            'latency_ms': int((time.perf_counter() - started) * 1000),
            'mode': 'empty',
        }

    today_str, weekday_str = _today_shanghai_label()
    active_model = provider.model

    if total_in_scope <= SINGLE_PASS_LIMIT:
        mode = 'single_pass'
        with connect() as c:
            candidate_rows = c.execute(
                f'SELECT * FROM tasks {where_sql} ORDER BY occurred_at DESC',
                params,
            ).fetchall()
        digests = [_task_digest(r) for r in candidate_rows]
        candidate_ids = {d['task_id'] for d in digests}

        system_prompt = (
            '你是 Yishan_AWC（一闪工作日历）的智能语义检索助手。'
            '请严格基于提供的真实任务 JSON 列表回答用户问题，严禁编造任何不存在的任务 ID 或事实。'
            '只输出一个合法 JSON 对象，不要包含 Markdown 代码围栏或额外解释。'
        )
        user_prompt = json.dumps({
            'today_shanghai': f'{today_str} ({weekday_str})',
            'available_agents': agent_list,
            'available_projects': project_list,
            'user_query': query,
            'candidate_tasks': digests,
            'output_schema': {
                'answer': '用简洁中文直接回答用户问题并总结关键发现',
                'interpreted_filters': {
                    'date_from': 'YYYY-MM-DD 或 null',
                    'date_to': 'YYYY-MM-DD 或 null',
                    'agent': '匹配到的 Agent 名或 null',
                    'status': 'running|blocked|completed|failed|cancelled 或 null',
                    'keywords': ['用于理解查询的关键词或同义词'],
                    'intent_summary': '一句话概括查询意图',
                },
                'matches': [
                    {
                        'task_id': '必须原样来自 candidate_tasks',
                        'score': '0 到 100 的整数相关度评分',
                        'reason': '一句话中文说明为何匹配用户查询',
                    }
                ],
            },
            'rules': [
                '只把与用户查询相关度 >= 25 的任务放入 matches，并按 score 降序排列。',
                '若没有相关任务，matches 返回空数组 []，并在 answer 中明确说明。',
                f'最多返回 {req.limit} 条 matches。',
            ],
        }, ensure_ascii=False)

        try:
            res = chat_completion(
                provider, system_prompt, user_prompt,
                json_mode=True, max_tokens=1800, transport=transport,
            )
            active_model = res.model or active_model
        except LlmUpstreamError as exc:
            raise HTTPException(exc.status_code, exc.message) from exc

        parsed = extract_json_object(res.content)
        if parsed is None:
            answer = _clip(res.content, 1000) or '模型未返回可解析的 JSON 结果。'
            interpreted = _clean_interpreted_filters({'keywords': _heuristic_keywords(query)}, query)
            fallback_matches = [
                {'task_id': d['task_id'], 'score': 50, 'reason': '候选范围内记录（模型返回非结构化总结）'}
                for d in digests[:min(req.limit, 10)]
            ]
            items = _hydrate_matches(fallback_matches, candidate_ids, req.limit)
        else:
            answer = str(parsed.get('answer') or '').strip() or '已完成语义检索。'
            interpreted = _clean_interpreted_filters(parsed.get('interpreted_filters'), query)
            items = _hydrate_matches(parsed.get('matches'), candidate_ids, req.limit)
    else:
        mode = 'two_stage'
        # Stage 1: 解析查询意图、相对时间与同义扩展词
        stage1_system = (
            '你是搜索查询规划器。请将用户的中文/英文自然语言工作日志查询解析为结构化 JSON 检索条件。'
            '只输出一个合法 JSON 对象，不要包含 Markdown 围栏或多余解释。'
        )
        stage1_user = json.dumps({
            'today_shanghai': f'{today_str} ({weekday_str})',
            'available_agents': agent_list,
            'available_projects': project_list,
            'user_query': query,
            'output_schema': {
                'date_from': 'YYYY-MM-DD 或 null',
                'date_to': 'YYYY-MM-DD 或 null',
                'agent': '仅在用户明确提到时填入 available_agents 中的精确名称，否则 null',
                'status': '仅在用户明确提到时填入 running|blocked|completed|failed|cancelled，否则 null',
                'keywords': ['5 到 10 个核心检索词及中英文同义词，短词优先'],
                'intent_summary': '一句话概括查询意图',
            },
        }, ensure_ascii=False)

        try:
            s1_res = chat_completion(
                provider, stage1_system, stage1_user,
                json_mode=True, max_tokens=500, transport=transport,
            )
            active_model = s1_res.model or active_model
        except LlmUpstreamError as exc:
            raise HTTPException(exc.status_code, exc.message) from exc

        s1_obj = extract_json_object(s1_res.content)
        interpreted = _clean_interpreted_filters(s1_obj, query)
        interpreted['keywords'] = _clean_keywords(interpreted.get('keywords'), query)

        # SQLite 混合召回（若推断日期过严导致 0 命中，则自动放宽日期再召回一次）
        candidate_rows = _recall_candidates(req, interpreted, use_inferred_dates=True)
        if not candidate_rows and (interpreted.get('date_from') or interpreted.get('date_to')):
            candidate_rows = _recall_candidates(req, interpreted, use_inferred_dates=False)
        if not candidate_rows and (interpreted.get('agent') or interpreted.get('status')):
            candidate_rows = _recall_candidates(
                req, interpreted,
                use_inferred_dates=False, use_inferred_agent=False, use_inferred_status=False,
            )

        digests = [_task_digest(r) for r in candidate_rows]
        candidate_ids = {d['task_id'] for d in digests}

        # Stage 2: 语义精排与智能总结
        stage2_system = (
            '你是 Yishan_AWC（一闪工作日历）的智能语义检索助手。'
            '请严格基于提供的真实候选任务 JSON 列表回答用户问题，严禁编造任何不存在的任务 ID 或事实。'
            '只输出一个合法 JSON 对象，不要包含 Markdown 代码围栏或额外解释。'
        )
        stage2_user = json.dumps({
            'today_shanghai': f'{today_str} ({weekday_str})',
            'user_query': query,
            'interpreted_intent': interpreted.get('intent_summary') or query,
            'candidate_tasks': digests,
            'output_schema': {
                'answer': '用简洁中文直接回答用户问题并总结关键发现',
                'matches': [
                    {
                        'task_id': '必须原样来自 candidate_tasks',
                        'score': '0 到 100 的整数相关度评分',
                        'reason': '一句话中文说明为何匹配用户查询',
                    }
                ],
            },
            'rules': [
                '只把与用户查询相关度 >= 25 的任务放入 matches，并按 score 降序排列。',
                f'最多返回 {req.limit} 条 matches。',
            ],
        }, ensure_ascii=False)

        try:
            s2_res = chat_completion(
                provider, stage2_system, stage2_user,
                json_mode=True, max_tokens=1800, transport=transport,
            )
            active_model = s2_res.model or active_model
        except LlmUpstreamError as exc:
            raise HTTPException(exc.status_code, exc.message) from exc

        s2_obj = extract_json_object(s2_res.content)
        if s2_obj is None:
            answer = _clip(s2_res.content, 1000) or '已完成召回，但模型返回非结构化内容。'
            fallback_matches = [
                {'task_id': d['task_id'], 'score': 55, 'reason': '关键词与时间范围召回'}
                for d in digests[:min(req.limit, 10)]
            ]
            items = _hydrate_matches(fallback_matches, candidate_ids, req.limit)
        else:
            answer = str(s2_obj.get('answer') or '').strip() or '已完成语义检索。'
            items = _hydrate_matches(s2_obj.get('matches'), candidate_ids, req.limit)

    return {
        'query': query,
        'provider_id': provider.id,
        'provider_name': provider.name,
        'model': active_model,
        'answer': answer,
        'interpreted_filters': interpreted,
        'total': len(items),
        'items': items,
        'latency_ms': int((time.perf_counter() - started) * 1000),
        'mode': mode,
    }
