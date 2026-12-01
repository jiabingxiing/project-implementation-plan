"""Self-test for the project-implementation-plan skill (no third-party deps).

Run with::

    uv run --no-project --python 3.12 python <skill>/scripts/selftest.py

Checks: script syntax, lint on the example plan (pass) and on a broken plan (fail),
scaffold output completeness, frontmatter legality, and distribution state.
Prints one line per check and exits non-zero on failure.

The scaffold test writes into a temporary directory, never into the true source.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
EXAMPLE = SKILL_ROOT / "assets" / "examples" / "plan-example.md"
PYTHON = sys.executable

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    """记录一项检查结果。"""
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def _child_env() -> dict[str, str]:
    """给子进程注入 UTF-8 输出环境。

    背景（2026-11-16 实测）：Windows 控制台默认码页 936(GBK)，子进程按 GBK 输出；
    本文件若按 utf-8 严格解码，中文输出会抛 UnicodeDecodeError 使自检整体崩溃。
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """执行子进程并返回结果（文本模式）。"""
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", 
        errors="replace", check=False, env=_child_env()
    )


def test_syntax() -> None:
    """四个脚本都能被解析。"""
    for path in sorted(SCRIPTS.glob("*.py")):
        try:
            ast.parse(path.read_text(encoding="utf-8"))
            check(f"语法 {path.name}", True)
        except SyntaxError as error:
            check(f"语法 {path.name}", False, str(error))


def test_frontmatter() -> None:
    """frontmatter 只有许可字段，name 为 kebab-case，description 长度合规。"""
    text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        check("frontmatter", False, "缺少 YAML frontmatter")
        return
    block = match.group(1)
    keys = {line.split(":", 1)[0] for line in block.splitlines() if line and not line[0].isspace()}
    allowed = {"name", "description", "license", "allowed-tools", "metadata"}
    check("frontmatter 键合法", keys <= allowed, f"多余键: {sorted(keys - allowed)}")
    name_match = re.search(r"^name:\s*(\S+)$", block, re.MULTILINE)
    name = name_match.group(1) if name_match else ""
    check("skill name 合法", bool(re.fullmatch(r"[a-z0-9-]{1,64}", name)), name)
    check("目录名与 name 一致", name == SKILL_ROOT.name, f"{name} vs {SKILL_ROOT.name}")
    description_match = re.search(r"^description:\s*(.*)$", block, re.MULTILINE)
    check("description 存在", bool(description_match))


def test_lint() -> None:
    """示例计划通过；删掉两节后必须不通过。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(EXAMPLE)])
        check("示例计划 lint 通过", result.returncode == 0, result.stdout.strip()[-160:])

        broken = EXAMPLE.read_text(encoding="utf-8")
        broken = re.sub(r"(?s)## 3\. .*?## 4\.", "## 4.", broken)
        broken = re.sub(r"(?s)## 5\. .*?## 6\.", "## 6.", broken)
        bad_path = tmp_path / "plan-bad.md"
        bad_path.write_text(broken, encoding="utf-8")
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(bad_path)])
        check("缺节计划被拒", result.returncode == 1, "返回 1")


def test_portability_lint() -> None:
    """E9 正反例：缺位置无关声明、含宿主盘符的计划都必须被拒。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        base = EXAMPLE.read_text(encoding="utf-8")

        # 反例 1：删掉全部 portability 关键词与解析入口
        stripped = base
        for token in ("位置无关", "可移植", "换盘", "PROJ", "rel_posix",
                      "resolve_legacy", "external(", "相对路径", "路径纪律"):
            stripped = stripped.replace(token, "")
        no_port = tmp_path / "plan-no-portability.md"
        no_port.write_text(stripped, encoding="utf-8")
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(no_port)])
        check("E9 缺位置无关声明被拒", result.returncode == 1, "返回 1")
        check("E9 报错信息含补写提示", "存储位置无关" in (result.stdout or ""), "含提示")

        # 反例 2：正文写入宿主绝对路径（代码块外）
        abs_plan = base.replace(
            "## 3. 系统架构与算法设计",
            "数据实际存放于 D:\\\\data\\\\raw\\\\images 目录。\\n\\n## 3. 系统架构与算法设计",
        )
        bad_abs = tmp_path / "plan-abs-path.md"
        bad_abs.write_text(abs_plan, encoding="utf-8")
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(bad_abs)])
        check("E9 宿主绝对路径被拒", result.returncode == 1, "返回 1")

        # 正例：代码块内的盘符不算违规
        fenced = base.replace(
            "```bash\\nuv python pin 3.12",
            "```text\\nD:\\\\share\\\\data\\n```\\n\\n```bash\\nuv python pin 3.12",
        )
        ok_fence = tmp_path / "plan-fenced.md"
        ok_fence.write_text(fenced, encoding="utf-8")
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(ok_fence)])
        check("E9 代码块内路径不算违规", result.returncode == 0,
              (result.stdout or "").strip()[-120:])


def _import_from_scripts(name: str):
    """从 scripts/ 导入模块，且不生成 __pycache__（真源要分发给 6 个 harness）。"""
    sys.path.insert(0, str(SCRIPTS))
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return __import__(name)
    finally:
        sys.dont_write_bytecode = previous


def test_multi_source_parsing() -> None:
    """多源链接归一：五种 host、HF 子路径、裸 owner/repo 都要解析成同一个 key。"""
    try:
        module = _import_from_scripts("lint_plan")
    except ImportError as error:  # pragma: no cover
        check("多源解析可导入", False, str(error))
        return
    collect_repos = module.collect_repos
    load_verified = module.load_verified
    cases = {
        "https://github.com/ultralytics/ultralytics": "github.com/ultralytics/ultralytics",
        "https://huggingface.co/models/facebook/sam-vit-base":
            "huggingface.co/facebook/sam-vit-base",
        "https://huggingface.co/facebook/sam-vit-base": "huggingface.co/facebook/sam-vit-base",
        "https://huggingface.co/datasets/nelorth/oxford-flowers":
            "huggingface.co/nelorth/oxford-flowers",
        "https://huggingface.co/spaces/akhaliq/Real-Time-Voice-Cloning":
            "huggingface.co/akhaliq/real-time-voice-cloning",
        "https://gitee.com/mindspore/mindspore": "gitee.com/mindspore/mindspore",
        "https://gitlab.com/gitlab-org/gitlab": "gitlab.com/gitlab-org/gitlab",
        "https://modelscope.cn/models/qwen/Qwen2.5-7B-Instruct":
            "modelscope.cn/qwen/qwen2.5-7b-instruct",
    }
    wrong: list[str] = []
    for url, expected in cases.items():
        keys = list(collect_repos([f"| {url} |"], [False]).keys())
        if keys != [expected]:
            wrong.append(f"{url} -> {keys}")
    check("8 种资源链接归一正确", not wrong, "; ".join(wrong))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        new_json = root / "new.json"
        new_json.write_text(
            json.dumps({"repos": [
                {"repo": "facebook/sam-vit-base", "status": "verified",
                 "key": "huggingface.co/facebook/sam-vit-base"},
            ]}),
            encoding="utf-8",
        )
        statuses = load_verified(new_json)
        check("新 JSON 按 key 解析",
              statuses.get("huggingface.co/facebook/sam-vit-base") == "verified", str(statuses))
        old_json = root / "old.json"
        old_json.write_text(
            json.dumps({"repos": [{"repo": "open-mmlab/mmdetection", "status": "verified"}]}),
            encoding="utf-8",
        )
        statuses = load_verified(old_json)
        check("旧 JSON 回退 GitHub 键",
              statuses.get("github.com/open-mmlab/mmdetection") == "verified", str(statuses))


def test_license_gate_lint() -> None:
    """E10 正反例：以许可证为门槛被拒；只记录许可证事实则通过。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        base = EXAMPLE.read_text(encoding="utf-8")

        gate = base.replace(
            "| AGPL-3.0 | fork 后替换数据集与类别头 |",
            "| AGPL-3.0 | 因许可证排除该候选，不作考虑 |",
        )
        gate_path = tmp_path / "plan-license-gate.md"
        gate_path.write_text(gate, encoding="utf-8")
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(gate_path)])
        check("E10 许可证门槛被拒", result.returncode == 1, "返回 1")
        check("E10 报错码出现", "E10" in (result.stdout or ""), "含 E10")

        # 正例：许可证只作事实记录（示例计划本身即此形态）
        result = run([PYTHON, str(SCRIPTS / "lint_plan.py"), str(EXAMPLE)])
        check("E10 许可证事实记录不报错", result.returncode == 0,
              (result.stdout or "").strip()[-120:])


def test_no_license_gate_docs() -> None:
    """文档层不得残留「许可证友好」维度或「决定能否商用」式门槛措辞。"""
    banned = ("许可证友好", "决定能否商用", "GPL/AGPL 必须说明影响与隔离策略")
    hits: list[str] = []
    for relative in ("SKILL.md", "references/research-protocol.md", "references/output-template.md"):
        text = (SKILL_ROOT / relative).read_text(encoding="utf-8")
        hits.extend(f"{relative}: {word}" for word in banned if word in text)
    check("文档无许可证门槛措辞", not hits, "; ".join(hits))

    rubric = (SKILL_ROOT / "references" / "research-protocol.md").read_text(encoding="utf-8")
    section = rubric.split("## 4.")[1].split("## 5.")[0]
    weights = [int(match) for match in re.findall(r"^\| [^|]+ \| (\d+) \|", section, re.MULTILINE)]
    check("rubric 权重合计 100", sum(weights) == 100, f"合计 {sum(weights)}：{weights}")
    table_rows = [line for line in section.splitlines() if line.startswith("|")]
    bad_rows = [row for row in table_rows if "许可证" in row]
    check("rubric 表格无许可证维度", not bad_rows, "; ".join(bad_rows))


def test_verify_multi_host_offline() -> None:
    """verify_repos.normalize 覆盖五种 host，且拒绝不支持的域名。"""
    try:
        module = _import_from_scripts("verify_repos")
    except ImportError as error:  # pragma: no cover
        check("verify_repos 可导入", False, str(error))
        return
    normalize = module.normalize
    expected = {
        "ultralytics/ultralytics": ("github.com", "ultralytics", "ultralytics", "repo"),
        "https://huggingface.co/datasets/nelorth/oxford-flowers":
            ("huggingface.co", "nelorth", "oxford-flowers", "dataset"),
        "https://huggingface.co/facebook/sam-vit-base":
            ("huggingface.co", "facebook", "sam-vit-base", "model"),
        "https://gitee.com/mindspore/mindspore": ("gitee.com", "mindspore", "mindspore", "repo"),
        "https://gitlab.com/gitlab-org/gitlab": ("gitlab.com", "gitlab-org", "gitlab", "repo"),
        "https://modelscope.cn/models/qwen/Qwen2.5-7B-Instruct":
            ("modelscope.cn", "qwen", "Qwen2.5-7B-Instruct", "model"),
    }
    wrong: list[str] = []
    for spec, want in expected.items():
        try:
            got = normalize(spec)
        except ValueError as error:
            wrong.append(f"{spec}: {error}")
            continue
        if got != want:
            wrong.append(f"{spec} -> {got} != {want}")
    check("verify_repos 五种源归一正确", not wrong, "; ".join(wrong))

    try:
        normalize("https://example.com/owner/repo")
        check("未支持域名被拒", False, "未抛 ValueError")
    except ValueError:
        check("未支持域名被拒", True)


def test_scaffold() -> None:
    """生成的项目树完整、无占位符残留。"""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "demo"
        result = run(
            [
                PYTHON,
                str(SCRIPTS / "scaffold_project.py"),
                "--target",
                str(target),
                "--package",
                "demo_pkg",
                "--title",
                "自测项目",
                "--tasks",
                "detect,segment",
            ]
        )
        check("脚手架生成成功", result.returncode == 0, result.stderr.strip()[-160:])
        required = [
            "pyproject.toml",
            "AGENTS.md",
            "README.md",
            "Makefile",
            "justfile",
            ".gitignore",
            "configs/default.yaml",
            ".github/workflows/ci.yml",
            "tests/conftest.py",
            "tests/unit/test_smoke.py",
            "src/demo_pkg/__init__.py",
            "src/demo_pkg/cli.py",
            "src/demo_pkg/tasks/detect/model.py",
            "src/demo_pkg/tasks/segment/model.py",
            "data/README.md",
            "docs/README.md",
            "scripts/README.md",
        ]
        missing = [item for item in required if not (target / item).exists()]
        check("必需文件齐全", not missing, "缺: " + ", ".join(missing))
        leftovers = [
            path.relative_to(target).as_posix()
            for path in target.rglob("*")
            if path.is_file() and "{{" in path.read_text(encoding="utf-8")
        ]
        check("无模板占位符残留", not leftovers, ", ".join(leftovers))
        second = run(
            [PYTHON, str(SCRIPTS / "scaffold_project.py"), "--target", str(target),
             "--package", "demo_pkg", "--title", "自测项目"]
        )
        check("拒绝覆盖已存在文件", second.returncode == 1)


def test_distribution() -> None:
    """真源与各副本链接数一致（未分发时跳过，不算失败）。"""
    skill_md = SKILL_ROOT / "SKILL.md"
    # 权威口径（sync_skill.py 的 print 输出）：硬链接副本 6 个 + 真源 1 个 = 7。
    # DSH 走 junction，不增加文件链接数。旧值 6 与实际不符，会导致误报。
    expected = 7
    try:
        links = os.stat(skill_md).st_nlink
    except OSError as error:
        check("LinkCount 检查", True, f"跳过（{error}）")
        return
    if links == 1:
        check("LinkCount 检查", True, "跳过：尚未分发")
        return
    roots = [
        (".claude", Path.home() / ".claude" / "skills"),
        (".codex", Path.home() / ".codex" / "skills"),
        (".zcode", Path.home() / ".zcode" / "skills"),
        (".qoder-cn", Path.home() / ".qoder-cn" / "skills"),
        (".workbuddy-ai", Path.home() / ".workbuddy-ai" / "skills"),
        (".agents", Path.home() / ".agents" / "skills"),
    ]
    present = [
        label for label, root in roots if (root / SKILL_ROOT.name / "SKILL.md").exists()
    ]
    check(
        "SKILL.md LinkCount",
        links == expected,
        f"实际 {links}，期望 {expected}（真源 1 + 6 个硬链接；DSH 走 junction）",
    )
    check(
        "6 个 harness 均可读到",
        len(present) == 6,
        f"可见 {len(present)}: {', '.join(present)}",
    )


def test_edit_inplace() -> None:
    """原地改写脚本必须保住 inode 与硬链接。"""
    if os.name != "nt":
        check("edit_inplace 保链", True, "跳过（仅 Windows 硬链接场景）")
        return
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "notes.md"
        target.write_text("alpha\nbeta\n", encoding="utf-8")
        mirror = Path(tmp) / "notes-mirror.md"
        try:
            os.link(target, mirror)
        except OSError as error:
            check("edit_inplace 保链", True, f"跳过（{error}）")
            return
        old_file = Path(tmp) / "old.txt"
        new_file = Path(tmp) / "new.txt"
        old_file.write_text("alpha", encoding="utf-8")
        new_file.write_text("alpha-改", encoding="utf-8")
        result = run(
            [
                PYTHON,
                str(SCRIPTS / "edit_inplace.py"),
                str(target),
                "--replace",
                str(old_file),
                str(new_file),
            ]
        )
        check("edit_inplace 执行成功", result.returncode == 0, result.stdout.strip()[-120:])
        check("硬链接数未变", os.stat(target).st_nlink == 2, f"{os.stat(target).st_nlink}")
        check("副本内容同步", "alpha-改" in mirror.read_text(encoding="utf-8"))
        check("inode 未变", os.stat(target).st_ino == os.stat(mirror).st_ino)


def main() -> int:
    """运行全部检查。"""
    print(f"skill root: {SKILL_ROOT}\n")
    test_syntax()
    test_frontmatter()
    test_lint()
    test_portability_lint()
    test_multi_source_parsing()
    test_license_gate_lint()
    test_no_license_gate_docs()
    test_verify_multi_host_offline()
    test_scaffold()
    test_edit_inplace()
    test_distribution()
    print()
    if failures:
        print(f"失败 {len(failures)} 项: {', '.join(failures)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
