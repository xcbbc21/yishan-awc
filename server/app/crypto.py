"""标准库认证加密工具（HKDF/HMAC-SHA256 CTR + Encrypt-then-MAC）。

零重型依赖，用于加密持久化 LLM 厂商 API Key。
主密钥来源优先级：
1. 环境变量 YISHAN_AWC_SECRET_KEY（经 SHA-256 归一化为 32 字节）；
2. 若当前数据库为 `:memory:`，使用进程内临时随机密钥；
3. 否则在数据库文件同目录原子生成 0600 权限的 `.yishan_awc_secret.key`。
"""
import base64
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import threading

from . import config

_key_lock = threading.Lock()
_key_cache: dict[tuple[str, str], bytes] = {}
_memory_key: bytes | None = None
KEY_FILENAME = '.yishan_awc_secret.key'
TOKEN_VERSION = 'v1'


def _derive_subkeys(master: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(master, b'yishan-awc-enc-v1', hashlib.sha256).digest()
    mac_key = hmac.new(master, b'yishan-awc-mac-v1', hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    if not data:
        return b''
    out = bytearray(len(data))
    offset = 0
    counter = 0
    while offset < len(data):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, 'big')).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def _read_or_create_key_file(path: Path) -> bytes:
    if path.exists():
        raw = path.read_text(encoding='utf-8').strip()
        if raw:
            try:
                key = bytes.fromhex(raw)
                if len(key) >= 16:
                    return hashlib.sha256(key).digest()
            except ValueError:
                pass
    path.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_bytes(32)
    hex_key = generated.hex()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(str(path), flags, 0o600)
        try:
            os.write(fd, (hex_key + '\n').encode('ascii'))
        finally:
            os.close(fd)
        try:
            os.chmod(str(path), 0o600)
        except OSError:
            pass
        return generated
    except FileExistsError:
        raw = path.read_text(encoding='utf-8').strip()
        try:
            key = bytes.fromhex(raw)
            if len(key) >= 16:
                return hashlib.sha256(key).digest()
        except ValueError as exc:
            raise RuntimeError(f'Corrupted secret key file: {path}') from exc
        raise RuntimeError(f'Empty secret key file: {path}')


def _master_key() -> bytes:
    global _memory_key
    env_key = config.llm_secret_key()
    db_path = config.db_path()
    if env_key:
        cache_key = (env_key, '')
        with _key_lock:
            cached = _key_cache.get(cache_key)
            if cached is None:
                cached = hashlib.sha256(env_key.encode('utf-8')).digest()
                _key_cache[cache_key] = cached
            return cached
    if db_path == ':memory:':
        with _key_lock:
            if _memory_key is None:
                _memory_key = secrets.token_bytes(32)
            return _memory_key
    db_dir = str(Path(db_path).resolve().parent)
    cache_key = ('', db_dir)
    with _key_lock:
        cached = _key_cache.get(cache_key)
        if cached is None:
            cached = _read_or_create_key_file(Path(db_dir) / KEY_FILENAME)
            _key_cache[cache_key] = cached
        return cached


def encrypt_secret(plain: str) -> str:
    """将敏感明文加密为 `v1:<nonce>:<ciphertext>:<mac>` 字符串；空串原样返回。"""
    if not plain:
        return ''
    enc_key, mac_key = _derive_subkeys(_master_key())
    nonce = secrets.token_bytes(16)
    ciphertext = _xor_keystream(enc_key, nonce, plain.encode('utf-8'))
    mac = hmac.new(mac_key, b'v1' + nonce + ciphertext, hashlib.sha256).digest()
    return ':'.join((
        TOKEN_VERSION,
        base64.urlsafe_b64encode(nonce).decode('ascii'),
        base64.urlsafe_b64encode(ciphertext).decode('ascii'),
        base64.urlsafe_b64encode(mac).decode('ascii'),
    ))


def decrypt_secret(token: str) -> str:
    """校验 MAC 并解密敏感密文；空串原样返回，篡改或损坏抛出 ValueError。"""
    if not token:
        return ''
    parts = token.split(':')
    if len(parts) != 4 or parts[0] != TOKEN_VERSION:
        raise ValueError('Invalid encrypted secret format')
    try:
        nonce = base64.urlsafe_b64decode(parts[1].encode('ascii'))
        ciphertext = base64.urlsafe_b64decode(parts[2].encode('ascii'))
        mac = base64.urlsafe_b64decode(parts[3].encode('ascii'))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError('Invalid encrypted secret encoding') from exc
    if len(nonce) != 16:
        raise ValueError('Invalid encrypted secret nonce')
    enc_key, mac_key = _derive_subkeys(_master_key())
    expected = hmac.new(mac_key, b'v1' + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected):
        raise ValueError('Invalid encrypted secret MAC')
    plain_bytes = _xor_keystream(enc_key, nonce, ciphertext)
    try:
        return plain_bytes.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('Invalid encrypted secret payload') from exc


def mask_secret(plain: str) -> str:
    """生成用于前端展示的脱敏密钥掩码，绝不暴露完整密钥。"""
    s = (plain or '').strip()
    if not s:
        return ''
    if len(s) <= 8:
        return '****'
    return f'{s[:4]}****{s[-4:]}'
