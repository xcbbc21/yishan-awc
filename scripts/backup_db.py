#!/usr/bin/env python3
"""SQLite 在线备份：使用 sqlite3 backup API 复制一致性快照，并按保留份数清理旧备份。"""
import argparse
import datetime
import pathlib
import sqlite3
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description='备份 Yishan_AWC SQLite 数据库')
    ap.add_argument('--db', default='data.sqlite3', help='源数据库路径')
    ap.add_argument('--out', default='backups', help='备份输出目录')
    ap.add_argument('--keep', type=int, default=14, help='最多保留的备份份数（默认 14）')
    args = ap.parse_args(argv)

    src_path = pathlib.Path(args.db)
    if not src_path.exists():
        print(f'数据库不存在：{src_path}', file=sys.stderr)
        return 1
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    dest_path = out_dir / f'{src_path.stem}-{stamp}.sqlite3'

    src = sqlite3.connect(str(src_path), timeout=15)
    try:
        dst = sqlite3.connect(str(dest_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    try:
        dest_path.chmod(0o600)
    except OSError:
        pass

    backups = sorted(out_dir.glob(f'{src_path.stem}-*.sqlite3'))
    removed = 0
    for old in backups[:-max(1, args.keep)]:
        old.unlink()
        removed += 1
    print(f'已备份：{dest_path}（清理旧备份 {removed} 份，保留 {min(len(backups), max(1, args.keep))} 份）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
