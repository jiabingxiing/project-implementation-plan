#!/usr/bin/env python3
"""核验开源资源是否真实存在，并收集选型所需元信息（多源）。

支持 5 类源，按域名自动分派适配器：

* ``github.com``    → REST API ``/repos/{o}/{r}``
* ``huggingface.co`` → ``/api/models|datasets|spaces/{o}/{r}``
* ``gitee.com``     → ``/api/v5/repos/{o}/{r}``
* ``gitlab.com``    → ``/api/v4/projects/{urlencode(o/r)}?license=true``
* ``modelscope.cn`` → ``/api/v1/models/{o}/{r}``

用法::

    python verify_repos.py owner/repo https://github.com/owner/repo --json out.json
    python verify_repos.py https://huggingface.co/facebook/sam-vit-base --json out.json

裸 ``owner/repo``（无域名）按 GitHub 处理，保持旧调用方式不变。

输出：控制台 Markdown 表 + 可选 JSON。JSON 供 lint_plan.py 校验计划里的链接，
每条记录带 ``host`` 与 ``key``（``host/owner/repo``，小写）字段。

状态取值：

* ``verified``：源 API 可用，元信息完整
* ``verified-web``：API 限流/不可用时降级抓网页，已确认存在（元信息可能缺失）
* ``missing``：404，资源不存在或已改名
* ``reachable-unverified``：API 与网页均不可达，需人工判断

降级纪律（实测决定，不要放宽）：

* ModelScope 网页对**不存在**的模型也返回 200 → 网页不得作为存在性证据，只信 API。
* GitLab 网页对**不存在**的项目返回 403 → 同上，只信 API。
* Hugging Face 对不存在的模型返回 401（不是 404）→ 401/404 一律判 missing。

退出码：0 全部 verified 或 verified-web；2 存在 reachable-unverified；1 存在 missing。
只用标准库，可直接用 uv 运行。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

USER_AGENT = "project-implementation-plan-verify/1.1"
RETRIES = 1

GITHUB_API = "https://api.github.com/repos/{owner}/{repo}"
GITEE_API = "https://gitee.com/api/v5/repos/{owner}/{repo}"
GITLAB_API = "https://gitlab.com/api/v4/projects/{project}?license=true"
MODELSCOPE_API = "https://modelscope.cn/api/v1/models/{owner}/{repo}"
HF_API = "https://huggingface.co/api/{kind}/{owner}/{repo}"

HOSTS = ("github.com", "huggingface.co", "gitee.com", "gitlab.com", "modelscope.cn")
DEFAULT_HOST = "github.com"

URL_RE = re.compile(
    r"(?:(?P<host>github\.com|huggingface\.co|gitee\.com|gitlab\.com|modelscope\.cn)"
    r"[/:]+)?(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
# HF 的 /models|datasets|spaces 前缀，归一后不进 key
HF_KINDS = ("models", "datasets", "spaces")
# 非资源路径，出现在 URL 里时跳过
NON_RESOURCE_OWNERS = {"topics", "search", "features", "collections", "organizations", "settings"}


@dataclass
class RepoReport:
    """单个资源的核验结果。"""

    repo: str
    url: str
    status: str  # verified | verified-web | missing | reachable-unverified
    host: str = DEFAULT_HOST
    key: str = ""
    kind: str = "repo"  # repo | model | dataset | space
    stars: int | None = None
    forks: int | None = None
    license: str | None = None
    pushed_at: str | None = None
    archived: bool | None = None
    message: str = ""
    fetched_at: str = ""


def now_iso() -> str:
    """当前 UTC 时间（秒精度）。"""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def epoch_to_iso(value: object) -> str | None:
    """Unix 秒转 ISO 8601（ModelScope 用整数时间戳）。"""
    try:
        seconds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if seconds <= 0:
        return None
    return datetime.fromtimestamp(seconds, UTC).replace(microsecond=0).isoformat()


def normalize(spec: str) -> tuple[str, str, str, str]:
    """把 URL / git 地址 / owner/repo 归一化为 (host, owner, repo, kind)。"""
    text = spec.strip().rstrip("/")
    host = DEFAULT_HOST
    if "://" in text or text.startswith("//"):
        parsed = urllib.parse.urlsplit(text if "://" in text else text[1:])
        netloc = parsed.netloc.lower().split(":")[0]
        matched = next(
            (name for name in HOSTS if netloc == name or netloc.endswith("." + name)), None
        )
        if matched is None:
            raise ValueError(f"暂不支持的源: {netloc}（支持 {', '.join(HOSTS)}）")
        host = matched
        segments = [part for part in parsed.path.split("/") if part]
    else:
        segments = [part for part in text.split("/") if part]
    kind = "repo"
    if host == "huggingface.co":
        kind = "model"
        if segments and segments[0] in HF_KINDS:
            kind = {"datasets": "dataset", "spaces": "space", "models": "model"}[segments[0]]
            segments = segments[1:]
    elif host == "modelscope.cn" and segments and segments[0] == "models":
        kind = "model"
        segments = segments[1:]
    if len(segments) < 2:
        raise ValueError(f"无法解析资源标识: {spec!r}（需要 owner/repo）")
    owner = segments[-2].rstrip(".")
    repo = segments[-1].rstrip(".")
    if repo.endswith(".git"):
        repo = repo[: -len(".git")]
    if not owner or not repo or owner.lower() in NON_RESOURCE_OWNERS:
        raise ValueError(f"不是资源路径: {spec!r}")
    return host, owner, repo, kind


def make_key(host: str, owner: str, repo: str) -> str:
    """统一资源键：host/owner/repo（小写），与 lint_plan.py 对齐。"""
    return f"{host}/{owner}/{repo}".lower()


def build_report(
    host: str, owner: str, repo: str, kind: str, status: str, **fields: object
) -> RepoReport:
    """构造报告，自动填 repo/url/host/key/kind/fetched_at。"""
    full = f"{owner}/{repo}"
    return RepoReport(
        repo=full,
        url=_display_url(host, full, kind),
        status=status,
        host=host,
        key=make_key(host, owner, repo),
        kind=kind,
        fetched_at=now_iso(),
        **fields,  # type: ignore[arg-type]
    )


def _display_url(host: str, full: str, kind: str) -> str:
    """还原用户可点击的规范 URL。"""
    if host == "huggingface.co":
        prefix = {"dataset": "datasets/", "space": "spaces/"}.get(kind, "")
        return f"https://huggingface.co/{prefix}{full}"
    if host == "modelscope.cn":
        return f"https://modelscope.cn/models/{full}"
    return f"https://{host}/{full}"


def http_json(url: str, timeout: float, token: str | None = None) -> tuple[int, dict | None]:
    """GET 并解析 JSON；返回 (HTTP 状态码, 数据)。网络失败返回 (0, None)。"""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return 0, None


def http_text(url: str, timeout: float, limit: int = 600_000) -> tuple[int, str]:
    """GET 文本；返回 (HTTP 状态码, 正文)。网络失败返回 (0, "")。"""
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (urllib.error.URLError, TimeoutError):
        return 0, ""


def with_retry(fetcher, url: str, timeout: float, token: str | None = None):
    """对限流/5xx 做一次重试。"""
    result: tuple[int, object] = (0, None)
    for attempt in range(RETRIES + 1):
        result = fetcher(url, timeout, token)
        status = result[0]
        if status == 200 or status in (401, 403, 404):
            return result
        if attempt < RETRIES:
            time.sleep(1.5 * (attempt + 1))
    return result


# --------------------------------------------------------------------------- #
# 各源适配器：返回 RepoReport，None 表示 API 不可用（交给降级路径）
# --------------------------------------------------------------------------- #


def fetch_github(
    owner: str, repo: str, kind: str, timeout: float, token: str | None
) -> RepoReport | None:
    """GitHub REST API。"""
    status, data = with_retry(http_json, GITHUB_API.format(owner=owner, repo=repo), timeout, token)
    if status == 404:
        return build_report("github.com", owner, repo, "repo", "missing",
                            message="HTTP 404：仓库不存在或已改名")
    if status != 200 or not isinstance(data, dict):
        return None
    license_info = data.get("license") or {}
    return build_report(
        "github.com", owner, repo, "repo", "verified",
        stars=data.get("stargazers_count"),
        forks=data.get("forks_count"),
        license=license_info.get("spdx_id") or None,
        pushed_at=data.get("pushed_at"),
        archived=bool(data.get("archived")),
    )


def fetch_huggingface(
    owner: str, repo: str, kind: str, timeout: float, token: str | None
) -> RepoReport | None:
    """Hugging Face models / datasets / spaces API。"""
    hf_kind = {"dataset": "datasets", "space": "spaces"}.get(kind, "models")
    url = HF_API.format(kind=hf_kind, owner=owner, repo=repo)
    status, data = with_retry(http_json, url, timeout, token)
    # 实测：不存在的模型返回 401（不是 404），两者都判 missing
    if status in (401, 404):
        return build_report("huggingface.co", owner, repo, kind, "missing",
                            message=f"HTTP {status}：资源不存在或需登录（HF 对缺失资源返回 401）")
    if status != 200 or not isinstance(data, dict):
        return None
    card = data.get("cardData") or {}
    license_value = card.get("license")
    if isinstance(license_value, list):
        license_value = ", ".join(str(item) for item in license_value)
    gated = data.get("gated")
    message = "需授权访问权重（gated）" if gated and gated is not False else ""
    return build_report(
        "huggingface.co", owner, repo, kind, "verified",
        stars=data.get("likes"),
        license=str(license_value) if license_value else None,
        pushed_at=data.get("lastModified"),
        archived=False,
        message=message,
    )


def fetch_gitee(
    owner: str, repo: str, kind: str, timeout: float, token: str | None
) -> RepoReport | None:
    """Gitee 开放 API。"""
    status, data = with_retry(http_json, GITEE_API.format(owner=owner, repo=repo), timeout, token)
    if status == 404:
        return build_report("gitee.com", owner, repo, "repo", "missing",
                            message="HTTP 404：仓库不存在或已改名")
    if status != 200 or not isinstance(data, dict):
        return None
    return build_report(
        "gitee.com", owner, repo, "repo", "verified",
        stars=data.get("stargazers_count"),
        forks=data.get("forks_count"),
        license=data.get("license") or None,
        pushed_at=data.get("pushed_at"),
        archived=None,
    )


def fetch_gitlab(
    owner: str, repo: str, kind: str, timeout: float, token: str | None
) -> RepoReport | None:
    """GitLab API（项目 ID 需 urlencode；license 需显式参数）。"""
    project = urllib.parse.quote(f"{owner}/{repo}", safe="")
    status, data = with_retry(http_json, GITLAB_API.format(project=project), timeout, token)
    if status == 404:
        return build_report("gitlab.com", owner, repo, "repo", "missing",
                            message="HTTP 404：项目不存在或已改名")
    if status != 200 or not isinstance(data, dict):
        return None
    license_info = data.get("license") or {}
    return build_report(
        "gitlab.com", owner, repo, "repo", "verified",
        stars=data.get("star_count"),
        forks=data.get("forks_count"),
        license=license_info.get("name") or license_info.get("key") or None,
        pushed_at=data.get("last_activity_at"),
        archived=bool(data.get("archived")),
    )


def fetch_modelscope(
    owner: str, repo: str, kind: str, timeout: float, token: str | None
) -> RepoReport | None:
    """ModelScope API（信封结构 {Code, Data, Success}，只支持 models）。"""
    if kind != "model":
        return build_report("modelscope.cn", owner, repo, kind, "reachable-unverified",
                            message="ModelScope 只核验模型；datasets 接口实测不可用")
    status, data = with_retry(
        http_json, MODELSCOPE_API.format(owner=owner, repo=repo), timeout, token
    )
    if status == 404:
        return build_report("modelscope.cn", owner, repo, "model", "missing",
                            message="HTTP 404：模型不存在")
    if status != 200 or not isinstance(data, dict):
        return None
    body = data.get("Data")
    if not isinstance(body, dict):
        return None
    return build_report(
        "modelscope.cn", owner, repo, "model", "verified",
        stars=body.get("Stars"),
        license=body.get("License") or None,
        pushed_at=epoch_to_iso(body.get("LastUpdatedTime")),
        archived=False,
    )


ADAPTERS = {
    "github.com": fetch_github,
    "huggingface.co": fetch_huggingface,
    "gitee.com": fetch_gitee,
    "gitlab.com": fetch_gitlab,
    "modelscope.cn": fetch_modelscope,
}


def fetch_html(host: str, owner: str, repo: str, kind: str, timeout: float) -> RepoReport | None:
    """API 不可用时的降级核验。

    只对 GitHub 与 Gitee 开放：这两家的网页对缺失资源返回 404。
    ModelScope 网页对缺失模型返回 200、GitLab 网页返回 403，都不能当存在性证据；
    Hugging Face 有稳定 API，无需网页兜底。
    """
    if host not in ("github.com", "gitee.com"):
        return None
    url = _display_url(host, f"{owner}/{repo}", kind)
    status, html = http_text(url, timeout)
    if status == 404:
        return build_report(host, owner, repo, kind, "missing",
                            message="HTTP 404：资源网页不存在")
    if status != 200:
        return None
    stars = None
    match = re.search(r'id="repo-stars-counter-star"[^>]*title="([\d,]+)"', html)
    if match:
        stars = int(match.group(1).replace(",", ""))
    return build_report(
        host, owner, repo, kind, "verified-web", stars=stars,
        archived="has been archived" in html,
        message="API 限流或不可用，已用网页核验；stars/license 可能缺失",
    )


def fetch(spec: str, timeout: float, token: str | None) -> RepoReport:
    """核验单个资源：适配器 → 网页降级 → reachable-unverified。"""
    try:
        host, owner, repo, kind = normalize(spec)
    except ValueError as error:
        return RepoReport(
            repo=spec, url=spec, status="missing", message=str(error), fetched_at=now_iso()
        )
    adapter = ADAPTERS[host]
    report = adapter(owner, repo, kind, timeout, token)
    if report is not None:
        return report
    fallback = fetch_html(host, owner, repo, kind, timeout)
    if fallback is not None:
        return fallback
    return build_report(
        host, owner, repo, kind, "reachable-unverified",
        message="API 不可达且该源无可靠网页降级（检查网络或代理）",
    )


def to_markdown(reports: list[RepoReport]) -> str:
    """渲染 Markdown 表。"""
    lines = [
        "| 资源 | 源 | 类型 | 状态 | stars/likes | license | 最近更新 | archived |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in reports:
        lines.append(
            f"| [{item.repo}]({item.url}) | {item.host} | {item.kind} | {item.status} "
            f"| {item.stars if item.stars is not None else '-'} "
            f"| {item.license or '-'} | {item.pushed_at or '-'} | {item.archived} |"
        )
    warnings = [item for item in reports if item.message]
    if warnings:
        lines.append("")
        lines.append("备注：")
        lines.extend(f"- {item.repo}: {item.message}" for item in warnings)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(
        description="核验开源资源存在性与选型元信息（GitHub/HF/Gitee/GitLab/ModelScope）",
        epilog="示例: python verify_repos.py ultralytics/ultralytics "
               "https://huggingface.co/facebook/sam-vit-base",
    )
    parser.add_argument("repos", nargs="+", help="owner/repo 或资源 URL")
    parser.add_argument("--json", dest="json_path", help="把结果写入 JSON")
    parser.add_argument("--out", dest="md_path", help="把 Markdown 表写入文件")
    parser.add_argument("--timeout", type=float, default=20.0, help="单请求超时秒数")
    parser.add_argument("--no-token", action="store_true", help="忽略 GITHUB_TOKEN")
    args = parser.parse_args(argv)

    token = None if args.no_token else os.environ.get("GITHUB_TOKEN")
    reports: list[RepoReport] = []
    for spec in args.repos:
        print(f"[..] 核验 {spec}", file=sys.stderr)
        reports.append(fetch(spec, args.timeout, token))

    markdown = to_markdown(reports)
    print(markdown)

    if args.md_path:
        Path(args.md_path).write_text(markdown + "\n", encoding="utf-8")
    if args.json_path:
        payload = {
            "fetched_at": now_iso(),
            "repos": [asdict(item) for item in reports],
        }
        Path(args.json_path).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    statuses = {item.status for item in reports}
    if "missing" in statuses:
        return 1
    if "reachable-unverified" in statuses:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
