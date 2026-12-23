#!/usr/bin/env python3
"""导出服务端 OpenAPI 契约快照到 contracts/openapi.json。

用法：.venv/bin/python scripts/export_openapi.py
在临时数据库上导入应用，不会触碰真实 data.sqlite3。
"""
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TMP = tempfile.TemporaryDirectory()
os.environ.setdefault('YISHAN_AWC_DB', os.path.join(TMP.name, 'openapi.sqlite3'))

from server.app.main import app  # noqa: E402


def main():
    out = ROOT / 'contracts' / 'openapi.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    out.write_text(json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {out} ({len(schema.get("paths", {}))} paths)')


if __name__ == '__main__':
    main()