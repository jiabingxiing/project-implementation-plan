#!/usr/bin/env python3
"""把 skill 分发到本机全部 Harness，并校验链接完整性。

真源：``D:\\SharedSkills\\<name>``
目标：7 个 Harness。6 个在 D 盘（同卷建硬链接）；``~/.agents/skills`` 在 C 盘，
      建目录 junction（DSH 从该根发现）。

| target      | 用户 skills 根              | 机制     |
|-------------|-----------------------------|----------|
| antigravity | ~/.gemini/config/skills     | 硬链接   |
| claude-code | ~/.claude/skills            | 硬链接   |
| codex       | ~/.codex/skills             | 硬链接   |
| zcode       | ~/.zcode/skills             | 硬链接   |
| qoder-cn    | ~/.qoder-cn/skills          | 硬链接   |
| workbuddy   | ~/.workbuddy-ai/skills      | 硬链接   |
| dsh         | ~/.agents/skills            | junction |

用法::

    python sync_skill.py --name project-implementation-plan
    python sync_skill.py --name project-implementation-plan --verify
    python sync_skill.py --name project-implementation-plan --remove
    python sync_skill.py --name project-implementation-plan --dry-run
    python sync_skill.py --name X --targets antigravity,claude-code

退出码：0 成功；1 有问题；2 参数错误。
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path

SHARED_ROOT = Path(r"D:\SharedSkills")

# (harness 名称, 用户可见 skills 根)；这些目录是 junction 到 D 盘，可建硬链接
HARNESSES: tuple[tuple[str, Path], ...] = (
    ("antigravity", Path.home() / ".gemini" / "config" / "skills"),
    ("claude-code", Path.home() / ".claude" / "skills"),
    ("codex", Path.home() / ".codex" / "skills"),
    ("zcode", Path.home() / ".zcode" / "skills"),
    ("qoder-cn", Path.home() / ".qoder-cn" / "skills"),
    ("workbuddy", Path.home() / ".workbuddy-ai" / "skills"),
)

# DSH 的 user-agents 根；在 C 盘，只能 junction
DSH_HARNESS = ("dsh", Path.home() / ".agents" / "skills")

ALL_NAMES: tuple[str, ...] = tuple(name for name, _ in (*HARNESSES, DSH_HARNESS))


def sha256(path: Path) -> str:
    """文件内容哈希。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_reparse(path: Path) -> bool:
    """是否为重解析点（junction / symlink）。"""
    try:
        info = path.lstat()
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def same_file(left: Path, right: Path) -> bool:
    """是否指向同一文件（硬链接 / 同一目标）。"""
    try:
        return os.path.samefile(left, right)
    except OSError:
        return False


def nearest_existing(path: Path) -> Path:
    """向上找到最近的已存在祖先。"""
    current = path
    while not current.exists() and current.parent != current:
        current = current.parent
    return current


def same_volume(left: Path, right: Path) -> bool:
    """两个路径是否在同一卷（决定能否建硬链接）。"""
    try:
        return os.stat(nearest_existing(left)).st_dev == os.stat(nearest_existing(right)).st_dev
    except OSError:
        return False


def make_junction(link: Path, target: Path) -> tuple[bool, str]:
    """用 mklink /J 建目录 junction（不需要管理员权限）。"""
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip()[:200]
    return True, ""


def remove_junction(link: Path) -> tuple[bool, str]:
    """删除 junction 本身，不动目标目录内容。"""
    result = subprocess.run(
        ["cmd", "/c", "rmdir", str(link)],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip()[:200]
    return True, ""


def list_files(root: Path) -> list[Path]:
    """列出目录下所有文件的相对路径。"""
    return sorted(path.relative_to(root) for path in root.rglob("*") if path.is_file())


def link_files(source: Path, dest: Path, dry_run: bool) -> tuple[int, list[str]]:
    """把 source 下所有文件以硬链接方式放到 dest，返回 (成功数, 问题列表)。"""
    problems: list[str] = []
    linked = 0
    for relative in list_files(source):
        src_file = source / relative
        dst_file = dest / relative
        if dst_file.exists() or is_reparse(dst_file):
            if same_file(src_file, dst_file):
                linked += 1
            else:
                problems.append(f"目标已存在且不是同一文件（需人工处理）: {dst_file}")
            continue
        if dry_run:
            linked += 1
            continue
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src_file, dst_file)
            linked += 1
        except OSError as error:
            if error.errno == errno.EXDEV:
                problems.append(f"跨卷无法建硬链接: {dst_file}")
            else:
                problems.append(f"建链接失败 {dst_file}: {error}")
            break
    return linked, problems


def sync_hardlink_harness(
    name: str, root: Path, source: Path, dry_run: bool
) -> tuple[bool, str, int]:
    """在单个 harness 根目录下建硬链接副本。"""
    dest = root / name
    if not same_volume(root, source):
        return False, "不在同一卷，需改用 junction", 0
    if is_reparse(dest):
        return False, "该位置已是链接，请先 --remove", 0
    if not dry_run:
        root.mkdir(parents=True, exist_ok=True)
        dest.mkdir(parents=True, exist_ok=True)
    linked, problems = link_files(source, dest, dry_run)
    detail = "；".join(problems) if problems else ""
    return not problems, detail, linked


def sync_junction_harness(
    name: str, root: Path, source: Path, dry_run: bool
) -> tuple[bool, str, int]:
    """在 DSH 的 skills 根建目录 junction。"""
    dest = root / name
    if is_reparse(dest):
        target = Path(os.path.realpath(dest))
        if target.resolve() == source.resolve():
            return True, "junction 已存在", len(list_files(source))
        return False, f"junction 指向错误: {target}", 0
    if dest.exists():
        return False, "目标目录已存在且不是链接（请先 --remove 或人工清理）", 0
    if dry_run:
        return True, "dry-run", len(list_files(source))
    root.mkdir(parents=True, exist_ok=True)
    ok, message = make_junction(dest, source)
    return ok, message, len(list_files(source)) if ok else 0


def verify_one(name: str, root: Path, source: Path) -> tuple[bool, str, int]:
    """校验某个 harness 下的副本。"""
    dest = root / name
    if is_reparse(dest):
        target = Path(os.path.realpath(dest))
        ok = target.resolve() == source.resolve()
        return ok, "junction" if ok else f"junction 指向 {target}", len(list_files(source))
    if not dest.is_dir():
        return False, "缺失", 0
    expected = list_files(source)
    missing = 0
    mismatched = 0
    for relative in expected:
        src_file = source / relative
        dst_file = dest / relative
        if not dst_file.exists():
            missing += 1
            continue
        if not same_file(src_file, dst_file) or sha256(src_file) != sha256(dst_file):
            mismatched += 1
    if missing or mismatched:
        return False, f"硬链接（缺 {missing}，内容不符 {mismatched}）", len(expected) - missing
    return True, "硬链接", len(expected)


def selected_targets(raw: str) -> tuple[list[tuple[str, Path]], tuple[str, Path]]:
    """解析 --targets；返回 (硬链接目标, DSH junction 目标)。"""
    if raw == "auto":
        return list(HARNESSES), DSH_HARNESS
    wanted = [item.strip().lower() for item in raw.split(",") if item.strip()]
    unknown = sorted(set(wanted) - set(ALL_NAMES))
    if unknown:
        raise ValueError("未知 target: " + ", ".join(unknown) + "；可选: " + ", ".join(ALL_NAMES))
    hardlink = [(name, root) for name, root in HARNESSES if name in wanted]
    dsh = DSH_HARNESS if DSH_HARNESS[0] in wanted else ("dsh", Path("__skipped__"))
    return hardlink, dsh


def print_summary(rows: list[tuple[str, bool, str, int]], expected_links: int) -> None:
    """打印分发结果。"""
    print(f"{'harness':<14}{'状态':<6}{'机制/问题':<34}文件数")
    print("-" * 68)
    for harness, ok, detail, count in rows:
        status = "OK" if ok else "FAIL"
        print(f"{harness:<14}{status:<6}{detail:<34}{count}")
    print(f"\n硬链接副本数={expected_links}；每个内容文件的 LinkCount 期望={expected_links + 1}")


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(description="把 skill 分发到本机全部 agent harness")
    parser.add_argument("--name", required=True, help="skill 目录名（kebab-case）")
    parser.add_argument("--shared-root", default=str(SHARED_ROOT), help="真源根目录")
    parser.add_argument("--targets", default="auto", help="auto 或逗号分隔: " + ",".join(ALL_NAMES))
    parser.add_argument("--verify", action="store_true", help="只校验，不写入")
    parser.add_argument("--remove", action="store_true", help="删除各 harness 的副本/链接")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划")
    args = parser.parse_args(argv)

    source = Path(args.shared_root) / args.name
    if not (source / "SKILL.md").is_file():
        print(f"[ERROR] 真源缺少 SKILL.md: {source}", file=sys.stderr)
        return 2
    try:
        hardlink_targets, dsh_target = selected_targets(args.targets)
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 2
    use_dsh = dsh_target[1].name != "__skipped__"

    rows: list[tuple[str, bool, str, int]] = []

    if args.verify:
        for harness, root in hardlink_targets:
            ok, detail, count = verify_one(args.name, root, source)
            rows.append((harness, ok, detail, count))
        if use_dsh:
            ok, detail, count = verify_one(args.name, dsh_target[1], source)
            rows.append((dsh_target[0], ok, detail, count))
        print_summary(rows, len(hardlink_targets))
        link_count = os.stat(source / "SKILL.md").st_nlink
        expected = len(hardlink_targets) + 1
        print(f"SKILL.md 实际 LinkCount={link_count}（期望 {expected}）")
        failed = [row for row in rows if not row[1]]
        return 0 if not failed and link_count >= expected else 1

    if args.remove:
        for harness, root in hardlink_targets:
            dest = root / args.name
            if not dest.is_dir() or is_reparse(dest):
                rows.append((harness, True, "未安装", 0))
                continue
            removed = 0
            for relative in list_files(dest):
                dst_file = dest / relative
                src_file = source / relative
                if src_file.exists() and same_file(src_file, dst_file):
                    if not args.dry_run:
                        dst_file.unlink()
                    removed += 1
                else:
                    rows.append((harness, False, f"非本 skill 文件，跳过: {dst_file}", removed))
            if not args.dry_run:
                for folder in sorted(dest.rglob("*"), reverse=True):
                    if folder.is_dir():
                        with contextlib.suppress(OSError):
                            folder.rmdir()
                with contextlib.suppress(OSError):
                    dest.rmdir()
            rows.append((harness, True, "已删除链接", removed))
        if use_dsh:
            dest = dsh_target[1] / args.name
            if is_reparse(dest):
                ok, message = (True, "dry-run") if args.dry_run else remove_junction(dest)
                rows.append((dsh_target[0], ok, "已删除 junction" if ok else message, 0))
            else:
                rows.append((dsh_target[0], True, "未安装", 0))
        print_summary(rows, len(hardlink_targets))
        return 0 if all(row[1] for row in rows) else 1

    for harness, root in hardlink_targets:
        ok, detail, count = sync_hardlink_harness(args.name, root, source, args.dry_run)
        rows.append((harness, ok, detail or "硬链接", count))
    if use_dsh:
        ok, detail, count = sync_junction_harness(args.name, dsh_target[1], source, args.dry_run)
        rows.append((dsh_target[0], ok, detail or "junction", count))
    print_summary(rows, len(hardlink_targets))

    failed = any(not row[1] for row in rows)
    if failed:
        print("\n[FAIL] 存在未完成项，见上表。", file=sys.stderr)
        return 1
    if not args.dry_run:
        link_count = os.stat(source / "SKILL.md").st_nlink
        print(f"SKILL.md LinkCount={link_count}（期望 {len(hardlink_targets) + 1}）")
        print("下一步：python sync_skill.py --name " + args.name + " --verify")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
