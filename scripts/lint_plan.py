#!/usr/bin/env python3
"""检查实现计划文档是否符合交付契约。

用法::

    python lint_plan.py 实现计划.md
    python lint_plan.py 实现计划.md --repos repos.json --strict

检查项：

* E1 九个必备小节齐全且顺序正确
* E2 目录结构一节包含规范要求的顶层项
* E3 开源调研一节推荐 3–8 个可核验资源
* E4 无 TODO / 待补充 等占位符（代码块内除外）
* E5 分阶段一节至少有里程碑表与任务表，且表头含“验收”
* E6 数据策略一节写到“划分”与“标注”
* E7 技术栈一节有选型表
* E8 每个引用的仓库都能在 --repos JSON 中找到 verified 记录
* E9 计划声明「存储位置无关」（关键词 + 解析入口），且正文无宿主绝对路径
* E10 计划不得以开源许可证为由扣分、排除或附加隔离要求（效果优先）

退出码：0 通过；1 存在错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# (节名, 标题必须同时包含的关键词)
SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("项目概述与目标", ("项目概述",)),
    ("开源调研与借鉴方案", ("开源调研",)),
    ("系统架构与算法设计", ("架构",)),
    ("详细文件夹结构", ("文件夹结构",)),
    ("分阶段开发计划", ("分阶段",)),
    ("数据与模型训练策略", ("数据",)),
    ("测试、评估与部署", ("测试", "部署")),
    ("风险与后续优化方向", ("风险",)),
    ("推荐技术栈与工具链", ("技术栈",)),
)

REQUIRED_TREE_TOKENS = (
    "src/",
    "tests/",
    "docs/",
    "scripts/",
    "data/",
    "configs/",
    ".github/",
    "AGENTS.md",
    "pyproject.toml",
)

PLACEHOLDER_PATTERNS = (
    re.compile(r"\bTODO\b", re.IGNORECASE),
    re.compile(r"\bTBD\b", re.IGNORECASE),
    re.compile(r"\bFIXME\b", re.IGNORECASE),
    re.compile(r"待补充"),
    re.compile(r"待确定"),
    re.compile(r"待完善"),
    re.compile(r"xxxx", re.IGNORECASE),
    re.compile(r"\?\?\?"),
)

REPO_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github.com", re.compile(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")),
    ("gitee.com", re.compile(r"gitee\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")),
    ("gitlab.com", re.compile(r"gitlab\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")),
    ("modelscope.cn", re.compile(r"modelscope\.cn/(?:models/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")),
    (
        "huggingface.co",
        re.compile(r"huggingface\.co/(?:models|datasets|spaces)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"),
    ),
    (
        "huggingface.co",
        re.compile(
            r"huggingface\.co/(?!(?:models|datasets|spaces)/)"
            r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"
        ),
    ),
)

NON_RESOURCE_OWNERS = {"topics", "search", "features", "collections", "organizations", "settings"}

HEADING_RE = re.compile(r"^(#{2})\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


@dataclass
class Report:
    """检查结果容器。"""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, code: str, message: str) -> None:
        self.errors.append(f"{code} {message}")

    def warn(self, code: str, message: str) -> None:
        self.warnings.append(f"{code} {message}")


def split_document(text: str) -> tuple[list[tuple[str, int]], list[str], list[bool]]:
    """返回 (H2 标题与行号列表, 全部行, 每行是否在代码块内)。"""
    lines = text.splitlines()
    headings: list[tuple[str, int]] = []
    in_fence = False
    fence_flags: list[bool] = []
    for index, line in enumerate(lines):
        fence_flags.append(in_fence)
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        match = HEADING_RE.match(line)
        if match:
            headings.append((match.group(2).strip(), index))
    return headings, lines, fence_flags


def section_body(
    headings: list[tuple[str, int]], lines: list[str], index: int, total: int
) -> list[str]:
    """取第 index 个 H2 小节正文。"""
    start = headings[index][1] + 1
    end = headings[index + 1][1] if index + 1 < total else len(lines)
    return lines[start:end]


def find_section(headings: list[tuple[str, int]], keywords: tuple[str, ...]) -> int | None:
    """按关键词找第一个匹配的小节下标。"""
    for position, (title, _) in enumerate(headings):
        if all(keyword in title for keyword in keywords):
            return position
    return None


def tables_in(lines: list[str]) -> list[list[str]]:
    """提取 Markdown 表格的表头行集合（每张表返回其表头行）。"""
    headers: list[list[str]] = []
    separator = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
    for index, line in enumerate(lines[:-1]):
        if line.strip().startswith("|") and separator.match(lines[index + 1]):
            headers.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return headers


def collect_repos(lines: list[str], fence_flags: list[bool]) -> dict[str, str]:
    """收集文中出现的代码/模型托管资源（归一为 host/owner/repo，小写）。"""
    found: dict[str, str] = {}
    for index, line in enumerate(lines):
        if fence_flags[index]:
            continue
        for host, pattern in REPO_PATTERNS:
            for match in pattern.finditer(line):
                owner = match.group(1).rstrip(".")
                repo = match.group(2).rstrip(".")
                if repo.endswith(".git"):
                    repo = repo[: -len(".git")]
                if not owner or not repo or owner.lower() in NON_RESOURCE_OWNERS:
                    continue
                key = f"{host}/{owner}/{repo}".lower()
                found.setdefault(key, f"{host}/{owner}/{repo}")
    return found


def check_sections(headings: list[tuple[str, int]], report: Report) -> list[int | None]:
    """E1：九节齐全且顺序正确。"""
    indices: list[int | None] = []
    previous = -1
    for name, keywords in SECTIONS:
        index = find_section(headings, keywords)
        indices.append(index)
        if index is None:
            report.error("E1", f"缺少必需小节：{name}（H2 标题需包含关键词 {keywords}）")
            continue
        if index <= previous:
            report.error("E1", f"小节顺序错误：{name} 出现在第 {index + 1} 个 H2，应在其后")
        previous = max(previous, index)
    return indices


def check_tree(
    lines: list[str], headings: list[tuple[str, int]], index: int | None, report: Report
) -> None:
    """E2：目录结构必需项。"""
    if index is None:
        return
    body = "\n".join(section_body(headings, lines, index, len(headings)))
    missing = [token for token in REQUIRED_TREE_TOKENS if token not in body]
    if missing:
        report.error("E2", "目录结构一节缺少必需项：" + "、".join(missing))


def check_placeholders(lines: list[str], fence_flags: list[bool], report: Report) -> None:
    """E4：占位符检查。"""
    for index, line in enumerate(lines):
        if fence_flags[index]:
            continue
        for pattern in PLACEHOLDER_PATTERNS:
            if pattern.search(line):
                report.error("E4", f"第 {index + 1} 行含未完成内容：{line.strip()[:80]}")
                break


def check_stages(
    lines: list[str], headings: list[tuple[str, int]], index: int | None, report: Report
) -> None:
    """E5：里程碑表与验收列。"""
    if index is None:
        return
    body = section_body(headings, lines, index, len(headings))
    headers = tables_in(body)
    if len(headers) < 2:
        report.error("E5", f"分阶段一节只有 {len(headers)} 张表，至少需要里程碑表与任务表")
    if not any(any("验收" in cell for cell in header) for header in headers):
        report.error("E5", "分阶段一节缺少含“验收”列的表头")


def check_data(
    lines: list[str], headings: list[tuple[str, int]], index: int | None, report: Report
) -> None:
    """E6：数据策略要点。"""
    if index is None:
        return
    body = "\n".join(section_body(headings, lines, index, len(headings)))
    for keyword in ("划分", "标注"):
        if keyword not in body:
            report.error("E6", f"数据策略一节未提到“{keyword}”")


def check_stack(
    lines: list[str], headings: list[tuple[str, int]], index: int | None, report: Report
) -> None:
    """E7：技术栈选型表。"""
    if index is None:
        return
    body = section_body(headings, lines, index, len(headings))
    if not tables_in(body):
        report.error("E7", "技术栈一节没有选型表（用途/选型/理由）")


# 「位置无关」声明的最低要求：出现在计划正文里，且指明解析入口。
PORTABILITY_KEYWORDS = (
    "位置无关", "可移植", "换盘", "换机器", "换位置", "路径解析",
)
PORTABILITY_ENTRY_HINTS = (
    "paths.py", "paths.py", "resolve_legacy", "PROJ", "相对路径", "rel_posix",
    "external(", "environment variable", "环境变量", "GX_",
)
# 宿主绝对路径：盘符形式（D:\ D:/）或 Unix 家目录。/ 与 URL 由调用方先剔除。
HOST_PATH_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]{1,2}")
URL_STRIP_RE = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>)|]*")
CODE_SPAN_RE = re.compile(r"`[^`]*`")


def check_portability(
    lines: list[str],
    headings: list[tuple[str, int]],
    fence_flags: list[bool],
    indices: list[int | None],
    report: Report,
) -> None:
    """E9：计划必须声明存储位置无关，且不得残留宿主绝对路径。

    判据（2026-11-16 定）：
    * 全文中出现任意 portability 关键词，且至少命中一个解析入口提示 → 通过；
    * 正文（非代码块）出现宿主盘符路径 → 每处报错；
    * 两条都不满足 → 报错，提示补写模板。
    """
    body_parts: list[str] = []
    for slot in (indices[3], indices[6]):
        if slot is not None:
            body_parts.extend(section_body(headings, lines, slot, len(headings)))
    body = "\n".join(body_parts)

    has_keyword = any(word in body for word in PORTABILITY_KEYWORDS)
    has_entry = any(hint in body for hint in PORTABILITY_ENTRY_HINTS)
    if not (has_keyword and has_entry):
        missing = []
        if not has_keyword:
            missing.append("位置无关/可移植/换盘 等关键词")
        if not has_entry:
            missing.append("路径解析入口（如 paths.py / PROJ / 相对路径）")
        report.error(
            "E9",
            "计划缺少「存储位置无关」要求（缺：" + "、".join(missing) + "）。"
            "补写模板：本项目所有路径相对项目根解析，不写死盘符；"
            "真外部资源经 paths.py 的 external() 解析；"
            "清单与配置只存项目相对 POSIX 路径。",
        )

    for index, line in enumerate(lines):
        if fence_flags[index]:
            continue
        cleaned = URL_STRIP_RE.sub("", line)
        cleaned = CODE_SPAN_RE.sub("", cleaned)
        if HOST_PATH_RE.search(cleaned):
            report.error(
                "E9",
                f"第 {index + 1} 行含宿主绝对路径（换盘即失效）：{line.strip()[:80]}。"
                "改为项目相对路径，或写进代码块/环境变量说明。",
            )


# E10「许可证不得作为门槛」：许可证只记录事实，不参与排序与排除。
# 只扫描「开源调研」一节，且只匹配把许可证当作取舍依据的措辞。
LICENSE_GATE_PATTERNS = (
    re.compile(r"许可证\s*友好"),
    re.compile(r"因许可证"),
    re.compile(r"许可证\s*(?:否决|不通过|不合格|一票否决)"),
    re.compile(r"许可证\s*(?:风险|不合规)\s*(?:排除|扣分)"),
)
LICENSE_MENTION_RE = re.compile(
    r"(?:AGPL|GPL|LGPL|MPL|无\s*license|未声明许可|未标注许可)", re.IGNORECASE
)
LICENSE_DEMOTE_ACTION_RE = re.compile(r"扣分|排除|不得采用|不可用|不予考虑|降级|否决|不作推荐")


def check_license_gate(
    lines: list[str],
    headings: list[tuple[str, int]],
    fence_flags: list[bool],
    index: int | None,
    report: Report,
) -> None:
    """E10：计划不得以开源许可证为由扣分、排除或附加隔离要求。

    判据（2026-11-27 定）：许可证是客观事实，可以写进推荐表；
    但一旦把它当作选型门槛（扣分、排除、隔离要求），就违背「以效果优先」。
    数据合规不在此列——它属于项目约束，不是开源许可证。
    """
    if index is None:
        return
    start = headings[index][1] + 1
    end = headings[index + 1][1] if index + 1 < len(headings) else len(lines)
    for offset in range(start, end):
        if fence_flags[offset]:
            continue
        line = lines[offset]
        hit = next((pat for pat in LICENSE_GATE_PATTERNS if pat.search(line)), None)
        if hit is None and LICENSE_MENTION_RE.search(line) and LICENSE_DEMOTE_ACTION_RE.search(line):
            hit = LICENSE_MENTION_RE
        if hit is not None:
            report.error(
                "E10",
                f"第 {offset + 1} 行把许可证当作选型门槛：{line.strip()[:80]}。"
                "本项目选型以效果/性能优先：许可证只作事实记录，不扣分、不排除、"
                "不附加隔离要求；请改写为客观陈述（如「AGPL-3.0，已核对」）。",
            )


def check_repos(
    index: int | None,
    lines: list[str],
    headings: list[tuple[str, int]],
    report: Report,
    verified: dict[str, str] | None,
    strict: bool,
) -> None:
    """E3/E8：推荐数量与链接核验。"""
    if index is None:
        return
    body = "\n".join(section_body(headings, lines, index, len(headings)))
    body_repos = collect_repos(body.splitlines(), [False] * len(body.splitlines()))
    count = len(body_repos)
    if not 3 <= count <= 8:
        report.error("E3", f"开源调研一节有 {count} 个资源引用，要求 3–8 个")
    if verified is None:
        report.warn("E8", "未提供 --repos 核验 JSON，无法确认链接真实存在")
        return
    for key, display in sorted(body_repos.items()):
        status = verified.get(key)
        if status is None:
            report.error("E8", f"{display} 不在核验结果中，请先跑 verify_repos.py")
        elif status not in {"verified", "verified-web"}:
            message = f"{display} 核验状态为 {status}，不能进入推荐表"
            if strict:
                report.error("E8", message)
            else:
                report.warn("E8", message)


def load_verified(path: Path) -> dict[str, str]:
    """读取 verify_repos.py 的 JSON，返回 {host/owner/repo: status}。

    优先用记录里的 ``key``（多源版本写入）；旧版 JSON 没有 key，
    回退为 ``github.com/{repo}``，保证旧文件仍可用。
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    statuses: dict[str, str] = {}
    for item in payload.get("repos", []):
        status = str(item.get("status", ""))
        key = str(item.get("key", "")).lower()
        if key:
            statuses[key] = status
        repo = str(item.get("repo", "")).lower()
        if repo:
            statuses.setdefault(f"github.com/{repo}", status)
    return statuses


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(description="校验实现计划是否符合 9 节交付契约")
    parser.add_argument("plan", help="计划 Markdown 文件")
    parser.add_argument("--repos", help="verify_repos.py 输出的 JSON")
    parser.add_argument("--strict", action="store_true", help="把链接未核验视为错误")
    args = parser.parse_args(argv)

    plan_path = Path(args.plan)
    if not plan_path.exists():
        print(f"[ERROR] 计划文件不存在: {plan_path}", file=sys.stderr)
        return 1

    text = plan_path.read_text(encoding="utf-8")
    headings, lines, fence_flags = split_document(text)
    if not headings:
        print("[ERROR] 文档没有任何 H2 小节", file=sys.stderr)
        return 1

    report = Report()
    indices = check_sections(headings, report)
    check_tree(lines, headings, indices[3], report)
    check_placeholders(lines, fence_flags, report)
    check_stages(lines, headings, indices[4], report)
    check_data(lines, headings, indices[5], report)
    check_stack(lines, headings, indices[8], report)
    check_portability(lines, headings, fence_flags, indices, report)

    verified = load_verified(Path(args.repos)) if args.repos else None
    all_repos = collect_repos(lines, fence_flags)
    check_repos(indices[1], lines, headings, report, verified, args.strict)
    check_license_gate(lines, headings, fence_flags, indices[1], report)

    for item in report.errors:
        print(f"[FAIL] {item}")
    for item in report.warnings:
        print(f"[WARN] {item}")
    print(f"\n小节数={len(headings)} 引用资源={len(all_repos)} 错误={len(report.errors)}")
    if report.errors:
        print("结果：不通过")
        return 1
    print("结果：通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
