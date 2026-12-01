#!/usr/bin/env python3
"""原地改写文本文件，保住 NTFS 硬链接（改一份 = 所有 harness 同步）。

背景：多数 agent 的 write/edit 工具用「临时文件 + 原子 rename」提交，会换掉 inode，
硬链接瞬间断开，其他 harness 看不到更新（实测：链接数 2 → 1，副本内容停在旧版）。
本脚本用「截断 + 重写同一个 inode」的方式写入，链接数与内容保持一致。

用法::

    python edit_inplace.py 文件 --replace 旧文本文件 新文本文件
    python edit_inplace.py 文件 --append 追加内容文件
    python edit_inplace.py 文件 --from-file 完整新内容文件
    python edit_inplace.py 文件 --check

参数文件都用 UTF-8。``--replace`` 要求旧文本在目标中恰好出现一次；
``--from-file`` 用新文件**整体替换**目标内容（大段改写时用它，避免逐段匹配失手）。
退出码：0 成功且 inode 未变；1 失败。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def write_in_place(target: Path, text: str) -> tuple[bool, str]:
    """保留 inode 地写入，返回 (是否成功, 说明)。"""
    before = target.stat()
    try:
        with target.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    except OSError as error:
        return False, f"写入失败: {error}"
    after = target.stat()
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        return False, "inode 变化：硬链接可能已断开，请用 sync_skill.py --verify 复查"
    return True, f"inode={after.st_ino} links={after.st_nlink} chars={len(text)}"


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(description="原地改写文件以保住硬链接")
    parser.add_argument("target", help="要改写的文件")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--replace", nargs=2, metavar=("OLD_FILE", "NEW_FILE"),
                       help="把 OLD_FILE 的内容替换为 NEW_FILE 的内容（必须唯一匹配）")
    group.add_argument("--append", metavar="TEXT_FILE", help="在文件末尾追加 TEXT_FILE 的内容")
    group.add_argument("--from-file", metavar="TEXT_FILE", help="用 TEXT_FILE 整体替换目标内容")
    group.add_argument("--prepend", metavar="TEXT_FILE", help="在文件开头插入 TEXT_FILE 的内容")
    group.add_argument("--check", action="store_true", help="只报告 inode 与链接数，不改写")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.is_file():
        print(f"[ERROR] 文件不存在: {target}", file=sys.stderr)
        return 1
    info = target.stat()

    if args.check:
        print(f"{target}")
        print(f"  inode={info.st_ino} links={info.st_nlink} bytes={info.st_size}")
        print("  links>1 表示存在硬链接副本；用 sync_skill.py --verify 检查各处是否一致")
        return 0

    original = target.read_text(encoding="utf-8")
    if args.replace:
        old_path, new_path = (Path(item) for item in args.replace)
        old = old_path.read_text(encoding="utf-8")
        new = new_path.read_text(encoding="utf-8")
        count = original.count(old)
        if count != 1:
            print(f"[ERROR] 旧文本匹配 {count} 处（要求恰好 1 处）", file=sys.stderr)
            return 1
        updated = original.replace(old, new, 1)
    elif args.append:
        updated = original + Path(args.append).read_text(encoding="utf-8")
    elif args.from_file:
        updated = Path(args.from_file).read_text(encoding="utf-8")
    else:
        updated = Path(args.prepend).read_text(encoding="utf-8") + original

    ok, message = write_in_place(target, updated)
    print(("OK " if ok else "FAIL ") + message)
    if not ok:
        return 1
    if os.name == "nt" and target.stat().st_nlink > 1:
        print("提示：仍有硬链接副本，内容已同步（同一 inode 共享数据）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
