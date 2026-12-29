"""自定义 LLM 模型厂商配置 CRUD、默认切换与连通性测试服务。"""
from datetime import datetime, timezone
import json
import sqlite3
import time
import uuid

from fastapi import HTTPException
import httpx

from .. import config
from ..crypto import decrypt_secret, encrypt_secret, mask_secret
from ..db import connect
from ..schemas import LlmProviderCreate, LlmProviderPatch, LlmProviderTestRequest
from .audit import record_audit
from .llm_client import (
    LlmProviderConfig,
    LlmUpstreamError,
    chat_completion,
    sanitize_extra_headers,
    validate_base_url,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_headers_json(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
    except ValueError:
        pass
    return {}


def _serialize_provider_row(row: sqlite3.Row) -> dict:
    has_key = bool(row['api_key_enc'])
    return {
        'id': row['id'],
        'name': row['name'],
        'protocol': row['protocol'],
        'base_url': row['base_url'],
        'model': row['model'],
        'has_api_key': has_key,
        'api_key_masked': row['api_key_hint'] if has_key else '',
        'extra_headers': _parse_headers_json(row['extra_headers']),
        'timeout_seconds': int(row['timeout_seconds']),
        'is_default': bool(row['is_default']),
        'enabled': bool(row['enabled']),
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def _row_to_config(row: sqlite3.Row) -> LlmProviderConfig:
    api_key = ''
    if row['api_key_enc']:
        try:
            api_key = decrypt_secret(row['api_key_enc'])
        except ValueError as exc:
            raise HTTPException(
                500,
                f"模型配置「{row['name']}」的 API Key 无法解密，请确认 YISHAN_AWC_SECRET_KEY 或重新录入密钥",
            ) from exc
    return LlmProviderConfig(
        id=row['id'],
        name=row['name'],
        protocol=row['protocol'],
        base_url=row['base_url'],
        model=row['model'],
        api_key=api_key,
        extra_headers=_parse_headers_json(row['extra_headers']),
        timeout_seconds=int(row['timeout_seconds']),
    )


def list_providers() -> list[dict]:
    with connect() as c:
        rows = c.execute(
            'SELECT * FROM llm_providers ORDER BY is_default DESC, enabled DESC, created_at ASC'
        ).fetchall()
    return [_serialize_provider_row(r) for r in rows]


def create_provider(req: LlmProviderCreate, who: str) -> dict:
    name = req.name.strip()
    model = req.model.strip()
    if not name:
        raise HTTPException(422, '配置名称不能为空')
    if not model:
        raise HTTPException(422, '模型名称不能为空')
    try:
        base_url = validate_base_url(req.base_url)
        extra_headers = sanitize_extra_headers(req.extra_headers)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    raw_key = req.api_key.strip()
    api_key_enc = encrypt_secret(raw_key) if raw_key else ''
    api_key_hint = mask_secret(raw_key) if raw_key else ''
    timeout_s = int(req.timeout_seconds or config.llm_default_timeout_seconds())
    enabled = 1 if req.enabled else 0
    pid = str(uuid.uuid4())
    now = _now_iso()

    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            has_default = c.execute(
                'SELECT 1 FROM llm_providers WHERE is_default=1 AND enabled=1 LIMIT 1'
            ).fetchone()
            make_default = 1 if (req.is_default or (enabled and not has_default)) else 0
            if make_default:
                enabled = 1
                c.execute('UPDATE llm_providers SET is_default=0 WHERE is_default=1')
            c.execute(
                'INSERT INTO llm_providers('
                'id, name, protocol, base_url, model, api_key_enc, api_key_hint, '
                'extra_headers, timeout_seconds, is_default, enabled, created_at, updated_at'
                ') VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (
                    pid,
                    name,
                    req.protocol,
                    base_url,
                    model,
                    api_key_enc,
                    api_key_hint,
                    json.dumps(extra_headers, ensure_ascii=False),
                    timeout_s,
                    make_default,
                    enabled,
                    now,
                    now,
                ),
            )
            record_audit(
                c, None, who, None, 'admin_action', 'llm_provider_created',
                f'id={pid} name={name} protocol={req.protocol} model={model} default={bool(make_default)}',
                None, now,
            )
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (pid,)).fetchone()
            c.execute('COMMIT')
        except Exception:
            try:
                c.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
    return _serialize_provider_row(row)


def update_provider(provider_id: str, req: LlmProviderPatch, who: str) -> dict:
    now = _now_iso()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            if not row:
                c.execute('ROLLBACK')
                raise HTTPException(404, '未找到对应的模型厂商配置')

            fields: list[str] = []
            params: list[object] = []

            if req.name is not None:
                name = req.name.strip()
                if not name:
                    c.execute('ROLLBACK')
                    raise HTTPException(422, '配置名称不能为空')
                fields.append('name=?')
                params.append(name)

            if req.protocol is not None:
                fields.append('protocol=?')
                params.append(req.protocol)

            if req.base_url is not None:
                try:
                    base_url = validate_base_url(req.base_url)
                except ValueError as exc:
                    c.execute('ROLLBACK')
                    raise HTTPException(422, str(exc)) from exc
                fields.append('base_url=?')
                params.append(base_url)

            if req.model is not None:
                model = req.model.strip()
                if not model:
                    c.execute('ROLLBACK')
                    raise HTTPException(422, '模型名称不能为空')
                fields.append('model=?')
                params.append(model)

            if req.api_key is not None:
                raw_key = req.api_key.strip()
                fields.append('api_key_enc=?')
                params.append(encrypt_secret(raw_key) if raw_key else '')
                fields.append('api_key_hint=?')
                params.append(mask_secret(raw_key) if raw_key else '')

            if req.extra_headers is not None:
                try:
                    clean_headers = sanitize_extra_headers(req.extra_headers)
                except ValueError as exc:
                    c.execute('ROLLBACK')
                    raise HTTPException(422, str(exc)) from exc
                fields.append('extra_headers=?')
                params.append(json.dumps(clean_headers, ensure_ascii=False))

            if req.timeout_seconds is not None:
                fields.append('timeout_seconds=?')
                params.append(int(req.timeout_seconds))

            new_enabled = int(bool(req.enabled)) if req.enabled is not None else int(row['enabled'])
            new_default = int(bool(req.is_default)) if req.is_default is not None else int(row['is_default'])
            if new_default:
                new_enabled = 1
                c.execute('UPDATE llm_providers SET is_default=0 WHERE id<>?', (provider_id,))
            elif not new_enabled:
                new_default = 0

            fields.append('enabled=?')
            params.append(new_enabled)
            fields.append('is_default=?')
            params.append(new_default)
            fields.append('updated_at=?')
            params.append(now)
            params.append(provider_id)

            c.execute(f"UPDATE llm_providers SET {', '.join(fields)} WHERE id=?", params)

            # 若原本是默认项且被停用/取消默认，自动把下一个启用项设为默认
            if row['is_default'] and not new_default:
                next_row = c.execute(
                    'SELECT id FROM llm_providers WHERE enabled=1 AND id<>? ORDER BY created_at ASC LIMIT 1',
                    (provider_id,),
                ).fetchone()
                if next_row:
                    c.execute('UPDATE llm_providers SET is_default=1 WHERE id=?', (next_row['id'],))

            record_audit(
                c, None, who, None, 'admin_action', 'llm_provider_updated',
                f'id={provider_id} enabled={bool(new_enabled)} default={bool(new_default)}',
                None, now,
            )
            updated = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            c.execute('COMMIT')
        except HTTPException:
            raise
        except Exception:
            try:
                c.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
    return _serialize_provider_row(updated)


def delete_provider(provider_id: str, who: str) -> dict:
    now = _now_iso()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            if not row:
                c.execute('ROLLBACK')
                raise HTTPException(404, '未找到对应的模型厂商配置')
            was_default = bool(row['is_default'])
            c.execute('DELETE FROM llm_providers WHERE id=?', (provider_id,))
            if was_default:
                next_row = c.execute(
                    'SELECT id FROM llm_providers WHERE enabled=1 ORDER BY created_at ASC LIMIT 1'
                ).fetchone()
                if next_row:
                    c.execute('UPDATE llm_providers SET is_default=1 WHERE id=?', (next_row['id'],))
            record_audit(
                c, None, who, None, 'admin_action', 'llm_provider_deleted',
                f"id={provider_id} name={row['name']}",
                None, now,
            )
            c.execute('COMMIT')
        except HTTPException:
            raise
        except Exception:
            try:
                c.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
    return {'ok': True, 'id': provider_id}


def set_default_provider(provider_id: str, who: str) -> dict:
    now = _now_iso()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            if not row:
                c.execute('ROLLBACK')
                raise HTTPException(404, '未找到对应的模型厂商配置')
            c.execute('UPDATE llm_providers SET is_default=0 WHERE is_default=1')
            c.execute(
                'UPDATE llm_providers SET is_default=1, enabled=1, updated_at=? WHERE id=?',
                (now, provider_id),
            )
            record_audit(
                c, None, who, None, 'admin_action', 'llm_provider_default_set',
                f"id={provider_id} name={row['name']}",
                None, now,
            )
            updated = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            c.execute('COMMIT')
        except HTTPException:
            raise
        except Exception:
            try:
                c.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
    return _serialize_provider_row(updated)


def resolve_provider(provider_id: str | None = None) -> LlmProviderConfig:
    """解析用于调用的模型配置：优先指定 ID，其次默认启用项，最后首个启用项。"""
    with connect() as c:
        if provider_id:
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (provider_id,)).fetchone()
            if not row:
                raise HTTPException(404, '所选 LLM 模型配置不存在或已被删除')
            if not row['enabled']:
                raise HTTPException(400, f"模型配置「{row['name']}」已停用，请先启用或切换其他模型")
            return _row_to_config(row)
        row = c.execute(
            'SELECT * FROM llm_providers WHERE enabled=1 ORDER BY is_default DESC, created_at ASC LIMIT 1'
        ).fetchone()
    if not row:
        raise HTTPException(
            400,
            '尚未配置可用的 LLM 模型厂商，请先在「系统管理 → AI 模型」中添加配置',
        )
    return _row_to_config(row)


def test_provider(req: LlmProviderTestRequest, *, transport: httpx.BaseTransport | None = None) -> dict:
    """按已保存 ID 或表单草稿（支持 ID + 局部覆写）执行轻量连通性测试。"""
    if req.provider_id:
        with connect() as c:
            row = c.execute('SELECT * FROM llm_providers WHERE id=?', (req.provider_id,)).fetchone()
        if not row:
            raise HTTPException(404, '未找到对应的模型厂商配置')
        base_cfg = _row_to_config(row)
        try:
            protocol = req.protocol or base_cfg.protocol
            base_url = validate_base_url(req.base_url if req.base_url is not None else base_cfg.base_url)
            model = (req.model if req.model is not None else base_cfg.model).strip()
            api_key = req.api_key.strip() if req.api_key is not None else base_cfg.api_key
            extra_headers = (
                sanitize_extra_headers(req.extra_headers)
                if req.extra_headers is not None
                else base_cfg.extra_headers
            )
            timeout_s = int(req.timeout_seconds if req.timeout_seconds is not None else base_cfg.timeout_seconds)
        except ValueError as exc:
            return {'ok': False, 'latency_ms': 0, 'model': req.model or base_cfg.model, 'reply_preview': '', 'error': str(exc)}
        cfg = LlmProviderConfig(
            id=base_cfg.id,
            name=base_cfg.name,
            protocol=protocol,
            base_url=base_url,
            model=model,
            api_key=api_key,
            extra_headers=extra_headers,
            timeout_seconds=timeout_s,
        )
    else:
        if not req.base_url or not req.model:
            raise HTTPException(422, '测试未保存配置时必须提供 base_url 和 model')
        try:
            base_url = validate_base_url(req.base_url)
            extra_headers = sanitize_extra_headers(req.extra_headers)
        except ValueError as exc:
            return {'ok': False, 'latency_ms': 0, 'model': req.model or '', 'reply_preview': '', 'error': str(exc)}
        cfg = LlmProviderConfig(
            id='draft',
            name='draft',
            protocol=req.protocol or 'openai_compatible',
            base_url=base_url,
            model=req.model.strip(),
            api_key=(req.api_key or '').strip(),
            extra_headers=extra_headers,
            timeout_seconds=int(req.timeout_seconds or 20),
        )

    started = time.perf_counter()
    try:
        res = chat_completion(
            cfg,
            'You are a connectivity test assistant.',
            'Reply with OK only.',
            json_mode=False,
            max_tokens=32,
            timeout_override=min(cfg.timeout_seconds, 20),
            transport=transport,
        )
        preview = (res.content or '').replace('\n', ' ').strip()[:120]
        return {
            'ok': True,
            'latency_ms': res.latency_ms,
            'model': res.model,
            'reply_preview': preview or 'OK',
            'error': None,
        }
    except LlmUpstreamError as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        return {
            'ok': False,
            'latency_ms': elapsed,
            'model': cfg.model,
            'reply_preview': '',
            'error': exc.message,
        }
