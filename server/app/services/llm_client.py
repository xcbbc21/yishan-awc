"""多协议 LLM HTTP 客户端（OpenAI 兼容 / Anthropic / Google Gemini）。"""
from dataclasses import dataclass, field
import json
import re
import time
from urllib.parse import quote, urlparse

import httpx

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_EXTRA_HEADERS = 20
FORBIDDEN_HEADER_KEYS = {'host', 'content-length', 'transfer-encoding'}
THINK_BLOCK_RE = re.compile(r'<think>.*?</think>', re.DOTALL | re.IGNORECASE)
CODE_FENCE_RE = re.compile(r'```(?:json)?\s*(.*?)\s*```', re.DOTALL | re.IGNORECASE)


class LlmUpstreamError(Exception):
    """上游模型服务调用失败（已脱敏，不包含 API Key）。"""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class LlmProviderConfig:
    id: str
    name: str
    protocol: str
    base_url: str
    model: str
    api_key: str = ''
    extra_headers: dict[str, str] = field(default_factory=dict)
    timeout_seconds: int = 35


@dataclass(frozen=True)
class LlmChatResult:
    content: str
    latency_ms: int
    model: str


def _sanitize_text(text: str, secret: str) -> str:
    msg = (text or '').strip()
    if secret and len(secret) >= 4:
        msg = msg.replace(secret, '***')
    if len(msg) > 400:
        msg = msg[:400] + '…'
    return msg


def validate_base_url(raw_url: str) -> str:
    """校验并规范化 LLM Base URL：仅允许 http/https，且不含控制字符。"""
    url = (raw_url or '').strip()
    if not url:
        raise ValueError('Base URL 不能为空')
    if any(ch in url for ch in ('\r', '\n', '\x00')):
        raise ValueError('Base URL 包含非法字符')
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise ValueError('Base URL 必须是有效的 http:// 或 https:// 地址')
    return url.rstrip('/')


def sanitize_extra_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """过滤并校验自定义 HTTP 请求头。"""
    if not headers:
        return {}
    if not isinstance(headers, dict):
        raise ValueError('自定义请求头必须是 JSON 对象')
    if len(headers) > MAX_EXTRA_HEADERS:
        raise ValueError(f'自定义请求头最多支持 {MAX_EXTRA_HEADERS} 项')
    clean: dict[str, str] = {}
    for raw_k, raw_v in headers.items():
        k = str(raw_k).strip()
        v = str(raw_v).strip()
        if not k:
            continue
        if any(ch in k or ch in v for ch in ('\r', '\n', '\x00')):
            raise ValueError(f'请求头 {k} 包含非法控制字符')
        if k.lower() in FORBIDDEN_HEADER_KEYS:
            raise ValueError(f'不允许覆写保留请求头: {k}')
        clean[k] = v
    return clean


def _build_request(
    cfg: LlmProviderConfig,
    system_prompt: str,
    user_prompt: str,
    *,
    json_mode: bool,
    max_tokens: int,
) -> tuple[str, dict[str, str], dict]:
    base = validate_base_url(cfg.base_url)
    extra = sanitize_extra_headers(cfg.extra_headers)
    protocol = cfg.protocol
    model = cfg.model.strip()
    if not model:
        raise ValueError('模型名称不能为空')

    if protocol == 'openai_compatible':
        url = base if base.endswith('/chat/completions') else f'{base}/chat/completions'
        headers = {'Content-Type': 'application/json'}
        if cfg.api_key:
            headers['Authorization'] = f'Bearer {cfg.api_key}'
        headers.update(extra)
        body = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
            'temperature': 0.2,
            'max_tokens': max_tokens,
        }
        return url, headers, body

    if protocol == 'anthropic':
        url = base if base.endswith('/messages') else f'{base}/messages'
        headers = {
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01',
        }
        if cfg.api_key:
            headers['x-api-key'] = cfg.api_key
        headers.update(extra)
        body = {
            'model': model,
            'max_tokens': max_tokens,
            'temperature': 0.2,
            'system': system_prompt,
            'messages': [
                {'role': 'user', 'content': user_prompt},
            ],
        }
        return url, headers, body

    if protocol == 'gemini':
        if ':generateContent' in base:
            url = base
        else:
            url = f'{base}/models/{quote(model, safe="-._")}:generateContent'
        headers = {'Content-Type': 'application/json'}
        # 通过请求头传递密钥，杜绝 API Key 留在 URL query 中被代理或日志记录
        if cfg.api_key:
            headers['x-goog-api-key'] = cfg.api_key
        headers.update(extra)
        gen_cfg: dict[str, object] = {
            'temperature': 0.2,
            'maxOutputTokens': max_tokens,
        }
        if json_mode:
            gen_cfg['responseMimeType'] = 'application/json'
        body = {
            'systemInstruction': {'parts': [{'text': system_prompt}]},
            'contents': [{'role': 'user', 'parts': [{'text': user_prompt}]}],
            'generationConfig': gen_cfg,
        }
        return url, headers, body

    raise ValueError(f'不支持的协议类型: {protocol}')


def _extract_error_detail(raw_text: str) -> str:
    try:
        data = json.loads(raw_text)
    except ValueError:
        return raw_text.strip()
    if isinstance(data, dict):
        err = data.get('error')
        if isinstance(err, dict):
            msg = err.get('message') or err.get('status') or ''
            if msg:
                return str(msg)
        elif isinstance(err, str) and err:
            return err
        for key in ('message', 'detail'):
            if data.get(key):
                return str(data[key])
    return raw_text.strip()


def _parse_response_content(protocol: str, data: dict) -> tuple[str, str]:
    if not isinstance(data, dict):
        raise LlmUpstreamError('上游模型返回格式异常（非 JSON 对象）', 502)

    if protocol == 'openai_compatible':
        choices = data.get('choices')
        if not isinstance(choices, list) or not choices:
            err = _extract_error_detail(json.dumps(data, ensure_ascii=False))
            raise LlmUpstreamError(f'上游模型未返回有效结果：{err}' if err else '上游模型未返回 choices', 502)
        msg = choices[0].get('message') if isinstance(choices[0], dict) else None
        content = msg.get('content') if isinstance(msg, dict) else None
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get('text'):
                    parts.append(str(item['text']))
                elif isinstance(item, str):
                    parts.append(item)
            text = ''.join(parts)
        else:
            text = str(choices[0].get('text') or '')
        return text.strip(), str(data.get('model') or '')

    if protocol == 'anthropic':
        blocks = data.get('content')
        if not isinstance(blocks, list):
            err = _extract_error_detail(json.dumps(data, ensure_ascii=False))
            raise LlmUpstreamError(f'Anthropic 返回格式异常：{err}' if err else 'Anthropic 未返回 content', 502)
        parts = [
            str(b.get('text', ''))
            for b in blocks
            if isinstance(b, dict) and b.get('type') == 'text' and b.get('text') is not None
        ]
        return ''.join(parts).strip(), str(data.get('model') or '')

    if protocol == 'gemini':
        candidates = data.get('candidates')
        if not isinstance(candidates, list) or not candidates:
            prompt_fb = data.get('promptFeedback')
            raise LlmUpstreamError(
                f'Gemini 未返回候选结果：{prompt_fb}' if prompt_fb else 'Gemini 未返回 candidates',
                502,
            )
        content = candidates[0].get('content') if isinstance(candidates[0], dict) else None
        parts = content.get('parts') if isinstance(content, dict) else None
        if not isinstance(parts, list):
            return '', str(data.get('modelVersion') or '')
        texts = [str(p.get('text', '')) for p in parts if isinstance(p, dict) and p.get('text') is not None]
        return ''.join(texts).strip(), str(data.get('modelVersion') or '')

    raise LlmUpstreamError(f'不支持的协议类型: {protocol}', 400)


def chat_completion(
    cfg: LlmProviderConfig,
    system_prompt: str,
    user_prompt: str,
    *,
    json_mode: bool = True,
    max_tokens: int = 1500,
    timeout_override: int | None = None,
    transport: httpx.BaseTransport | None = None,
) -> LlmChatResult:
    """调用上游 LLM 完成单轮对话并返回耗时与文本结果。"""
    try:
        url, headers, body = _build_request(
            cfg, system_prompt, user_prompt, json_mode=json_mode, max_tokens=max_tokens,
        )
    except ValueError as exc:
        raise LlmUpstreamError(str(exc), 400) from exc

    timeout_s = float(timeout_override if timeout_override is not None else cfg.timeout_seconds)
    timeout_s = max(5.0, min(timeout_s, 180.0))
    timeout = httpx.Timeout(timeout_s, connect=min(10.0, timeout_s))

    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, transport=transport) as client:
            with client.stream('POST', url, headers=headers, json=body) as resp:
                raw_chunks = []
                total = 0
                for chunk in resp.iter_bytes():
                    total += len(chunk)
                    if total > MAX_RESPONSE_BYTES:
                        raise LlmUpstreamError('上游模型响应体超过 2MB 限制', 502)
                    raw_chunks.append(chunk)
                raw_text = b''.join(raw_chunks).decode('utf-8', errors='replace')
                status = resp.status_code
    except LlmUpstreamError:
        raise
    except httpx.TimeoutException as exc:
        raise LlmUpstreamError(f'请求模型超时（>{int(timeout_s)}s），请检查网络或调大超时时间', 504) from exc
    except httpx.HTTPError as exc:
        detail = _sanitize_text(str(exc), cfg.api_key)
        raise LlmUpstreamError(f'连接模型服务失败：{detail}', 502) from exc

    latency_ms = int((time.perf_counter() - started) * 1000)

    if status < 200 or status >= 300:
        detail = _sanitize_text(_extract_error_detail(raw_text), cfg.api_key)
        if status in (401, 403):
            msg = f'模型鉴权失败（HTTP {status}）：{detail or "请检查 API Key 是否有效"}'
        elif status == 404:
            msg = f'模型接口或名称不存在（HTTP 404）：{detail or "请检查 Base URL 与 Model"}'
        elif status == 429:
            msg = f'模型接口限流（HTTP 429）：{detail or "请稍后重试"}'
        else:
            msg = f'上游模型返回异常（HTTP {status}）：{detail or "未知错误"}'
        raise LlmUpstreamError(msg, 502)

    try:
        data = json.loads(raw_text)
    except ValueError as exc:
        snippet = _sanitize_text(raw_text, cfg.api_key)
        raise LlmUpstreamError(f'上游模型返回非 JSON 内容：{snippet}', 502) from exc

    text, resp_model = _parse_response_content(cfg.protocol, data)
    return LlmChatResult(content=text, latency_ms=latency_ms, model=resp_model or cfg.model)


def extract_json_object(text: str) -> dict | None:
    """从模型输出中提取最外层 JSON 对象，兼容 `<think>` 块与 Markdown 代码围栏。"""
    if not text:
        return None
    cleaned = THINK_BLOCK_RE.sub('', text).strip()
    if not cleaned:
        return None

    candidates: list[str] = [cleaned]
    for m in CODE_FENCE_RE.finditer(cleaned):
        inner = m.group(1).strip()
        if inner:
            candidates.insert(0, inner)

    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
        start = cand.find('{')
        end = cand.rfind('}')
        if start != -1 and end > start:
            try:
                obj = json.loads(cand[start:end + 1])
                if isinstance(obj, dict):
                    return obj
            except ValueError:
                pass
    return None
