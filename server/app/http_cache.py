"""只读列表/聚合接口的 ETag 与 304 条件缓存工具。"""
import hashlib

from fastapi import Request, Response

from .db import connect, get_data_revision


def make_etag(rev: str, scope: str) -> str:
    digest = hashlib.blake2b(scope.encode('utf-8'), digest_size=8).hexdigest()
    return f'W/"{rev}-{digest}"'


def _matches_if_none_match(header_value: str | None, etag: str) -> bool:
    if not header_value:
        return False
    raw = header_value.strip()
    if raw == '*':
        return True
    target = etag.removeprefix('W/').strip()
    for part in raw.split(','):
        candidate = part.strip().removeprefix('W/').strip()
        if candidate == target:
            return True
    return False


def check_not_modified(request: Request, response: Response, scope: str) -> Response | None:
    """读取当前数据版本号并设置 ETag/Cache-Control；若命中 If-None-Match 返回 304 响应。"""
    with connect() as c:
        rev = get_data_revision(c)
    etag = make_etag(rev, scope)
    headers = {
        'ETag': etag,
        'Cache-Control': 'private, no-cache',
    }
    if _matches_if_none_match(request.headers.get('if-none-match'), etag):
        return Response(status_code=304, headers=headers)
    response.headers['ETag'] = etag
    response.headers['Cache-Control'] = 'private, no-cache'
    return None
