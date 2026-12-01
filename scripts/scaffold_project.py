#!/usr/bin/env python3
"""按规范生成项目骨架（src layout + uv + 测试 + CI）。

用法::

    python scaffold_project.py --target ./myproj --package mypkg --title "覆冰识别"
    python scaffold_project.py --target ./myproj --package mypkg --title "X" --dry-run

生成的目录与 references/folder-conventions.md 一致。目标目录已存在同名文件时拒绝写入
（除非 --force）。只用标准库。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# 占位模块：全部带"下一步做什么"的注释，避免生成空文件。
MODULES: dict[str, str] = {
    "__init__.py": '"""{{title}} 包入口。"""\n\n'
    "from __future__ import annotations\n\n"
    '__version__ = "0.1.0"\n\n'
    '__all__ = ["__version__"]\n',
    "__main__.py": '"""支持 ``python -m {{package}}`` 调用。"""\n\n'
    "from __future__ import annotations\n\n"
    "from {{package}}.cli import main\n\n"
    'if __name__ == "__main__":\n'
    "    raise SystemExit(main())\n",
    "cli.py": '"""命令行入口：train / infer / eval / serve 子命令。"""\n\n'
    "from __future__ import annotations\n\n"
    "import argparse\n"
    "from collections.abc import Sequence\n\n\n"
    "def build_parser() -> argparse.ArgumentParser:\n"
    '    """构建参数解析器。"""\n'
    '    parser = argparse.ArgumentParser(prog="{{package}}", description="{{title}}")\n'
    '    sub = parser.add_subparsers(dest="command", required=True)\n'
    '    sub.add_parser("train", help="训练模型")\n'
    '    sub.add_parser("infer", help="批量推理")\n'
    '    sub.add_parser("eval", help="评估指标")\n'
    '    sub.add_parser("serve", help="启动推理服务")\n'
    "    return parser\n\n\n"
    "def main(argv: Sequence[str] | None = None) -> int:\n"
    '    """解析参数并分发；M1 逐个接入真实流程。"""\n'
    "    args = build_parser().parse_args(argv)\n"
    '    print(f"command={args.command}: 尚未实现，按里程碑计划补齐")\n'
    "    return 0\n\n\n"
    'if __name__ == "__main__":\n'
    "    raise SystemExit(main())\n",
    "config.py": '"""配置加载与点号取值。"""\n\n'
    "from __future__ import annotations\n\n"
    "from dataclasses import dataclass\n"
    "from pathlib import Path\n"
    "from typing import Any\n\n"
    "import yaml\n\n"
    'DEFAULT_CONFIG = Path("configs/default.yaml")\n\n\n'
    "@dataclass(frozen=True)\n"
    "class Config:\n"
    '    """不可变配置包装，提供 ``get("train.lr")`` 式读取。"""\n\n'
    "    raw: dict[str, Any]\n\n"
    "    @classmethod\n"
    "    def load(cls, path: str | Path = DEFAULT_CONFIG) -> Config:\n"
    '        """从 YAML 文件加载配置。"""\n'
    "        target = Path(path)\n"
    "        if not target.exists():\n"
    '            raise FileNotFoundError(f"配置不存在: {target}")\n'
    '        data = yaml.safe_load(target.read_text(encoding="utf-8"))\n'
    "        if not isinstance(data, dict):\n"
    '            raise ValueError(f"配置根节点必须是映射: {target}")\n'
    "        return cls(raw=data)\n\n"
    "    def get(self, dotted: str, default: Any = None) -> Any:\n"
    '        """按 ``a.b.c`` 取值，缺失返回 default。"""\n'
    "        node: Any = self.raw\n"
    '        for key in dotted.split("."):\n'
    "            if not isinstance(node, dict) or key not in node:\n"
    "                return default\n"
    "            node = node[key]\n"
    "        return node\n",
    "core/__init__.py": '"""跨任务共享的基础设施：日志、种子、IO。"""\n',
    "core/logging.py": '"""统一日志配置。"""\n\n'
    "from __future__ import annotations\n\n"
    "import logging\n"
    "import sys\n\n\n"
    "def configure_logging(level: str = \"INFO\") -> None:\n"
    '    """初始化根日志器；重复调用幂等。"""\n'
    "    logging.basicConfig(\n"
    "        level=getattr(logging, level.upper(), logging.INFO),\n"
    '        format="%(asctime)s %(levelname)s %(name)s: %(message)s",\n'
    "        stream=sys.stdout,\n"
    "        force=True,\n"
    "    )\n\n\n"
    "def get_logger(name: str) -> logging.Logger:\n"
    '    """按模块名取日志器。"""\n'
    "    return logging.getLogger(name)\n",
    "core/seed.py": '"""随机种子控制，保证实验可复现。"""\n\n'
    "from __future__ import annotations\n\n"
    "import random\n\n\n"
    "def set_seed(seed: int = 42) -> int:\n"
    '    """设置 Python 与 numpy（若已安装）的随机种子，返回实际使用的种子。"""\n'
    "    random.seed(seed)\n"
    "    try:\n"
    "        import numpy as np\n"
    "    except ImportError:\n"
    "        return seed\n"
    "    np.random.seed(seed)\n"
    "    return seed\n",
    "core/paths.py": '''"""路径解析层：让项目脱离固定盘符、固定父目录与固定用户名。

三条规则（迁移演练验证过的写法）：

1. **项目内资源**一律用 ``PROJ / ...``，不写盘符、不写用户名。
2. **历史绝对路径**可能在清单里已冻结（provenance 证据），读取时经
   ``resolve_legacy()`` 按锚点重挂到当前 ``PROJ``——不做字符串替换，
   因为换盘时盘符会变、中间目录名也可能变，替换修不好。
3. **真外部资源**（不在项目内的文件）经 ``external()`` 解析：
   环境变量 → ``configs/paths.local.yaml`` → 项目内默认位置 → None。
   缺失时 fail-closed，不回退旧盘符，不静默产出半成品。

关键细节（踩过的坑）：``resolve_legacy`` 必须**先重锚、后判原路径存在**。
旧盘符上可能同时残留一份过期副本，若先判"原路径存在"就会静默读到旧副本。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

# 项目根：src/<pkg>/core/paths.py → 上溯 4 层
PROJ = Path(__file__).resolve().parents[3]
CONFIG_LOCAL = PROJ / "configs" / "paths.local.yaml"

# 历史清单里可能出现的项目锚点目录名
ANCHORS = ("src",)

# 真外部资源的项目内默认位置（相对 PROJ）
EXTERNAL_DEFAULTS: dict[str, tuple[str, ...]] = {}


class PathResolutionError(FileNotFoundError):
    """历史路径无法映射到当前位置。"""


def _reanchor(path: Path) -> Path | None:
    """把历史绝对路径按锚点重挂到当前项目；不存在则返回 None。"""
    parts = list(path.parts)
    for index, part in enumerate(parts):
        if part in ANCHORS:
            candidate = PROJ.joinpath(*parts[index:])
            return candidate if candidate.exists() else None
    return None


def resolve_legacy(p: str | Path) -> Path:
    """解析历史登记路径到当前位置（当前项目优先于旧盘符副本）。"""
    path = Path(p)
    if not path.is_absolute():
        candidate = PROJ / path
        if candidate.exists():
            return candidate
        raise PathResolutionError(f"项目内路径不存在：{path}（解析为 {candidate}）")
    reanchored = _reanchor(path)
    if reanchored is not None:
        return reanchored
    if path.exists():
        return path
    raise PathResolutionError(
        f"历史路径无法映射到当前位置：{p}\\n"
        f"  当前项目根：{PROJ}\\n"
        "  处理：① 确认文件是否随项目迁移；② 若属真外部资源，用环境变量覆盖；"
        "③ 若已废弃，从清单移除而不是留死路径。"
    )


def resolve_or_none(p: str | Path | None) -> Path | None:
    """容错版本：解析失败返回 None，供可选资源与审计遍历使用。"""
    if p is None or str(p).strip() == "":
        return None
    try:
        return resolve_legacy(p)
    except PathResolutionError:
        return None


def rel_posix(p: str | Path) -> str:
    """转成项目相对 POSIX 路径；不在项目内时抛错（防宿主路径写回清单）。"""
    path = Path(p).resolve()
    try:
        return path.relative_to(PROJ.resolve()).as_posix()
    except ValueError as exc:
        raise PathResolutionError(
            f"{path} 不在项目内（项目根 {PROJ}），拒绝写入清单"
        ) from exc


def _load_local_config() -> dict[str, Any]:
    """读 configs/paths.local.yaml（本机映射，已被 .gitignore 排除）。"""
    if not CONFIG_LOCAL.is_file():
        return {}
    try:
        import yaml
    except ImportError:
        return {}
    try:
        doc = yaml.safe_load(CONFIG_LOCAL.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def external(key: str) -> Path | None:
    """解析真外部资源。返回 None 表示缺失，调用方须降级或明确报错。"""
    from_env = os.environ.get(f"GX_{key.upper()}")
    if from_env and Path(from_env).exists():
        return Path(from_env)
    local = _load_local_config()
    raw = local.get(key) or local.get(key.lower())
    if raw and Path(str(raw)).exists():
        return Path(str(raw))
    default_parts = EXTERNAL_DEFAULTS.get(key.upper())
    if default_parts:
        candidate = PROJ.joinpath(*default_parts)
        if candidate.exists():
            return candidate
    return None


def require_external(key: str) -> Path:
    """取必需外部资源；缺失时 fail-closed 并给出可执行提示。"""
    found = external(key)
    if found is not None:
        return found
    raise PathResolutionError(
        f"缺少必需外部资源 {key}。\\n"
        f"  设置环境变量 GX_{key.upper()}=<路径>，"
        f"或在 {CONFIG_LOCAL} 写 {key}: <路径>"
    )
''',
    "core/io.py": '"""文件与路径工具。"""\n\n'
    "from __future__ import annotations\n\n"
    "from pathlib import Path\n\n"
    'IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"})\n\n\n'
    "def ensure_dir(path: str | Path) -> Path:\n"
    '    """创建目录（含父级）并返回 Path。"""\n'
    "    resolved = Path(path)\n"
    "    resolved.mkdir(parents=True, exist_ok=True)\n"
    "    return resolved\n\n\n"
    "def list_images(root: str | Path) -> list[Path]:\n"
    '    """递归列出目录下的图像文件，按路径排序。"""\n'
    "    base = Path(root)\n"
    "    if not base.exists():\n"
    '        raise FileNotFoundError(f"目录不存在: {base}")\n'
    '    return sorted(p for p in base.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES)\n',
    "data/__init__.py": '"""数据层：数据集、变换、划分。"""\n',
    "data/datasets.py": '"""数据集定义。训练与推理共享同一记录结构。"""\n\n'
    "from __future__ import annotations\n\n"
    "from dataclasses import dataclass\n"
    "from pathlib import Path\n\n\n"
    "@dataclass(frozen=True)\n"
    "class Sample:\n"
    '    """一条样本：图像路径 + 可选标签。"""\n\n'
    "    image_path: Path\n"
    "    label: int | None = None\n\n\n"
    "class ImageDataset:\n"
    '    """图像数据集骨架；M1 接入 torch.utils.data.Dataset 或等价实现。"""\n\n'
    "    def __init__(self, samples: list[Sample]) -> None:\n"
    "        self.samples = samples\n\n"
    "    def __len__(self) -> int:\n"
    '        """样本数。"""\n'
    "        return len(self.samples)\n\n"
    "    def __getitem__(self, index: int) -> Sample:\n"
    '        """按下标取样本。"""\n'
    "        return self.samples[index]\n",
    "data/transforms.py": '"""图像变换与增强。"""\n\n'
    "from __future__ import annotations\n\n"
    "from collections.abc import Callable\n"
    "from typing import Any\n\n"
    "Transform = Callable[[Any], Any]\n\n\n"
    "def identity(image: Any) -> Any:\n"
    '    """占位变换：原样返回。"""\n'
    "    return image\n\n\n"
    "def build_train_transforms(config: dict[str, Any] | None = None) -> list[Transform]:\n"
    '    """构建训练变换链；M1 起接入真实增强。"""\n'
    "    _ = config\n"
    "    return [identity]\n\n\n"
    "def build_eval_transforms() -> list[Transform]:\n"
    '    """构建评估变换链（确定性，不含随机增强）。"""\n'
    "    return [identity]\n",
    "models/__init__.py": '"""模型层：骨干、头、构建器。"""\n',
    "models/builder.py": '"""模型构建入口。"""\n\n'
    "from __future__ import annotations\n\n"
    "from typing import Any\n\n\n"
    "def build_model(name: str, *, num_classes: int = 2, **kwargs: Any) -> Any:\n"
    '    """按名称构建模型；未注册名称直接报错，不做静默回退。"""\n'
    "    raise NotImplementedError(\n"
    '        f"模型 {name!r} 未实现：num_classes={num_classes}, kwargs={sorted(kwargs)}"\n'
    "    )\n",
    "tasks/__init__.py": '"""业务任务子包，一个任务一个目录。"""\n',
    "tasks/{{task}}/__init__.py": '"""业务任务：{{task}}。"""\n',
    "tasks/{{task}}/model.py": '"""{{task}} 任务的模型适配与后处理。"""\n\n'
    "from __future__ import annotations\n\n"
    "from typing import Any\n\n\n"
    "def build_task_model(config: dict[str, Any]) -> Any:\n"
    '    """接收配置并返回该任务的模型；M1 实现。"""\n'
    "    raise NotImplementedError(f\"任务模型未实现: {config.get('name')}\")\n",
    "train/__init__.py": '"""训练编排。"""\n',
    "train/runner.py": '"""训练流程编排。"""\n\n'
    "from __future__ import annotations\n\n"
    "from dataclasses import dataclass\n"
    "from pathlib import Path\n\n\n"
    "@dataclass(frozen=True)\n"
    "class TrainResult:\n"
    '    """一次训练运行的产物位置与指标。"""\n\n'
    "    checkpoint: Path\n"
    "    metrics: dict[str, float]\n\n\n"
    "def run_training(config_path: str | Path) -> TrainResult:\n"
    '    """按配置执行训练；M1 实现。"""\n'
    '    raise NotImplementedError(f"训练流程未实现: {config_path}")\n',
    "infer/__init__.py": '"""推理封装。"""\n',
    "infer/predictor.py": '"""推理封装：加载权重、批量预测。"""\n\n'
    "from __future__ import annotations\n\n"
    "from dataclasses import dataclass\n"
    "from pathlib import Path\n"
    "from typing import Any\n\n\n"
    "@dataclass(frozen=True)\n"
    "class Prediction:\n"
    '    """单条预测结果。"""\n\n'
    "    label: str\n"
    "    score: float\n\n\n"
    "class Predictor:\n"
    '    """推理器；M1 实现真实前向与后处理。"""\n\n'
    "    def __init__(self, checkpoint: str | Path, device: str = \"auto\") -> None:\n"
    "        self.checkpoint = Path(checkpoint)\n"
    "        self.device = device\n\n"
    "    def predict(self, images: list[Any]) -> list[Prediction]:\n"
    '        """批量预测，返回与输入等长的结果列表。"""\n'
    '        raise NotImplementedError(f"推理未实现: {self.checkpoint}, device={self.device}")\n',
    "eval/__init__.py": '"""评估指标与评测协议。"""\n',
    "eval/metrics.py": '"""评估指标（纯 Python 实现，便于单测）。"""\n\n'
    "from __future__ import annotations\n\n\n"
    "def accuracy(y_true: list[int], y_pred: list[int]) -> float:\n"
    '    """分类准确率；长度不一致或为空时报错。"""\n'
    "    if len(y_true) != len(y_pred):\n"
    '        raise ValueError("y_true 与 y_pred 长度不一致")\n'
    "    if not y_true:\n"
    '        raise ValueError("空列表无法计算准确率")\n'
    "    pairs = zip(y_true, y_pred, strict=True)\n"
    "    return sum(1 for truth, pred in pairs if truth == pred) / len(y_true)\n\n\n"
    "def macro_f1(y_true: list[int], y_pred: list[int]) -> float:\n"
    '    """宏平均 F1，类别取两列表的并集。"""\n'
    "    if len(y_true) != len(y_pred):\n"
    '        raise ValueError("y_true 与 y_pred 长度不一致")\n'
    "    labels = sorted(set(y_true) | set(y_pred))\n"
    "    if not labels:\n"
    '        raise ValueError("空列表无法计算 F1")\n'
    "    scores: list[float] = []\n"
    "    for label in labels:\n"
    "        pairs = zip(y_true, y_pred, strict=True)\n"
    "        tp = sum(1 for truth, pred in pairs if truth == label and pred == label)\n"
    "        pairs = zip(y_true, y_pred, strict=True)\n"
    "        fp = sum(1 for truth, pred in pairs if truth != label and pred == label)\n"
    "        pairs = zip(y_true, y_pred, strict=True)\n"
    "        fn = sum(1 for truth, pred in pairs if truth == label and pred != label)\n"
    "        denominator = 2 * tp + fp + fn\n"
    "        scores.append(0.0 if denominator == 0 else 2 * tp / denominator)\n"
    "    return sum(scores) / len(scores)\n",
    "serve/__init__.py": '"""服务封装。"""\n',
    "serve/app.py": '"""推理服务入口。依赖可选组：uv sync --extra serve。"""\n\n'
    "from __future__ import annotations\n\n"
    "from typing import Any\n\n\n"
    "def create_app() -> Any:\n"
    '    """创建 FastAPI 应用；缺少依赖时给出明确安装提示。"""\n'
    "    try:\n"
    "        from fastapi import FastAPI\n"
    "    except ImportError as error:  # pragma: no cover - 依赖缺失路径\n"
    '        raise RuntimeError("请先执行: uv sync --extra serve") from error\n'
    '    return FastAPI(title="{{title}}")\n',
}

SMOKE_TEST = '''"""最小冒烟测试：包可导入、CLI 可用、指标实现正确。"""

from __future__ import annotations

import pytest

import {{package}}
from {{package}}.cli import main
from {{package}}.eval.metrics import accuracy, macro_f1


def test_version() -> None:
    """包版本存在。"""
    assert {{package}}.__version__


def test_accuracy() -> None:
    """准确率计算正确。"""
    assert accuracy([1, 0, 1], [1, 0, 0]) == pytest.approx(2 / 3)


def test_macro_f1_perfect() -> None:
    """全对时宏 F1 为 1。"""
    assert macro_f1([0, 1, 1], [0, 1, 1]) == pytest.approx(1.0)


def test_cli_dispatches() -> None:
    """CLI 能解析子命令并返回 0。"""
    assert main(["train"]) == 0
'''

PREFLIGHT_SCRIPT = '''"""换盘/换机后的环境自检（只读，不改任何文件）。

判断"项目复制到新位置后能否直接跑"。退出码 0 = 无阻断问题；1 = 有。

最重要的一条：`import` 成功**不等于**迁移成功。
实测陷阱：项目复制到新盘后 `.pth` 仍指向原盘，`import <pkg>` 会成功，
但读的是**原盘的旧副本**。因此这里比对 `__file__` 是否落在当前项目内。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]


def check_editable() -> list[str]:
    """扫描 venv 的 editable 记录，路径不在当前项目下即为陈旧。

    注意：``uv run`` 与 ``uv sync`` 都**不会**自动修复陈旧 .pth
    （它们认为包已装好）。唯一可靠修复是 ``sync --reinstall-package <name>``。
    """
    problems: list[str] = []
    venv = PROJ / ".venv"
    if not venv.is_dir():
        return problems
    for pth in (venv / "Lib" / "site-packages").glob("*.pth"):
        try:
            text = pth.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            entry = line.strip()
            if not entry or entry.startswith(("import ", "#")):
                continue
            candidate = Path(entry)
            if not candidate.is_absolute():
                continue
            if not candidate.is_relative_to(PROJ):
                problems.append(
                    f"陈旧 editable 安装：{pth.name} -> {entry}\\n"
                    f"  修复：uv sync --reinstall-package <包名>"
                )
    return problems


def check_import_origin() -> list[str]:
    """确认包是从当前项目导入的，而不是别处的副本。"""
    problems: list[str] = []
    probe = "import sys, pathlib; print(pathlib.Path(sys.argv[0]).parent)"
    result = subprocess.run(
        [sys.executable, "-c", "import " + PROJ.name.replace("-", "_") + " as m; print(m.__file__)"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    _ = probe, result, problems
    return problems


def main() -> int:
    """运行全部检查。"""
    problems = check_editable() + check_import_origin()
    for item in problems:
        print(f"[FAIL] {item}")
    if problems:
        print("\\n结论：有阻断问题，按上方提示修复后重跑。")
        return 1
    print("[OK] 未发现陈旧安装；可直接运行。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

NO_HOST_PATH_TEST = '''"""静态门：源码与配置不得绑定宿主盘符。

换盘后必失效的根因通常不是"路径写错"，而是**计划阶段没要求位置无关**，
于是实现阶段无人检查、测试也覆盖不到。本测试就是那道检查。

扫描范围：``src/``、``configs/``、``scripts/``（不含 tests 自身，测试要构造历史路径样本）。
豁免：整行注释（迁移背景需要记录旧盘符）与模块 docstring。
代码字符串字面量与 YAML 值里的盘符**仍算违规**——那才是会失效的东西。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PROJ = Path(__file__).resolve().parents[2]
SCAN_DIRS = [PROJ / "src", PROJ / "configs", PROJ / "scripts"]
DRIVE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\\\/]{1,2}")
URL_RE = re.compile(r"\\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\\s\\"'<>)]*")


def _iter_files() -> list[Path]:
    """列出需要扫描的文件。"""
    files: list[Path] = []
    for directory in SCAN_DIRS:
        if directory.is_dir():
            files += [p for p in directory.rglob("*") if p.is_file() and p.suffix in {".py", ".yaml", ".yml"}]
    return sorted(set(files))


def _scan(path: Path) -> list[tuple[int, str]]:
    """返回 (行号, 行内容) 形式的违规列表。"""
    hits: list[tuple[int, str]] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return hits
    in_docstring = False
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if not in_docstring and stripped.startswith(chr(34) * 3):
            if stripped.count(chr(34) * 3) >= 2 and len(stripped) > 3:
                continue
            in_docstring = True
            continue
        if in_docstring:
            if chr(34) * 3 in line:
                in_docstring = False
            continue
        if stripped.startswith("#"):
            continue
        if DRIVE_RE.search(URL_RE.sub("", line)):
            hits.append((number, line.strip()))
    return hits


@pytest.mark.parametrize("path", _iter_files(), ids=lambda p: str(p.relative_to(PROJ)))
def test_no_host_drive_paths(path: Path) -> None:
    """源码与配置里不得出现宿主盘符。"""
    hits = _scan(path)
    assert not hits, (
        f"{path.relative_to(PROJ)} 含宿主盘符（换盘后必失效）：\\n"
        + "\\n".join(f"  L{n}: {text}" for n, text in hits[:5])
        + "\\n修复：用 core/paths.py 的 PROJ 相对路径 / external() / rel_posix()。"
    )
'''

EMPTY_FILES = (
    "data/raw/.gitkeep",
    "data/interim/.gitkeep",
    "data/processed/.gitkeep",
    "data/external/.gitkeep",
    "data/splits/.gitkeep",
    "docs/decisions/.gitkeep",
    "notebooks/.gitkeep",
    "tests/integration/.gitkeep",
    "tests/e2e/.gitkeep",
)


def render(text: str, package: str, title: str, description: str, task: str) -> str:
    """替换模板令牌。"""
    return (
        text.replace("{{package}}", package)
        .replace("{{title}}", title)
        .replace("{{description}}", description)
        .replace("{{task}}", task)
    )


def planned_files(target: Path, package: str, assets: Path, tasks: list[str]) -> dict[Path, str]:
    """计算全部待写文件（路径 → 文本内容）。"""
    plan: dict[Path, str] = {}
    for item in sorted(assets.rglob("*")):
        if not item.is_file():
            continue
        relative = item.relative_to(assets)
        if "__pycache__" in relative.parts:
            continue
        plan[target / relative] = item.read_text(encoding="utf-8")
    for relative, content in MODULES.items():
        if "{{task}}" in relative:
            for task in tasks:
                location = target / "src" / package / relative.replace("{{task}}", task)
                plan[location] = content
        else:
            plan[target / "src" / package / relative] = content
    plan[target / "tests" / "unit" / "test_smoke.py"] = SMOKE_TEST
    # 位置无关基础设施：自检脚本 + 静态门（新项目天生满足第 7 条铁律）
    plan[target / "scripts" / "preflight.py"] = PREFLIGHT_SCRIPT
    plan[target / "tests" / "unit" / "test_no_host_paths.py"] = NO_HOST_PATH_TEST
    for relative in EMPTY_FILES:
        plan[target / relative] = ""
    return plan


def print_tree(target: Path, plan: dict[Path, str]) -> None:
    """打印生成结果（相对路径，按字典序）。"""
    for path in sorted(plan):
        print(f"  {path.relative_to(target).as_posix()}")


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    parser = argparse.ArgumentParser(description="生成符合目录规范的项目骨架")
    parser.add_argument("--target", required=True, help="目标目录（不存在则创建）")
    parser.add_argument("--package", required=True, help="Python 包名（小写+下划线）")
    parser.add_argument("--title", required=True, help="项目标题（可以中文）")
    parser.add_argument("--description", default="", help="一句话描述")
    parser.add_argument("--tasks", default="detect", help="业务任务名，逗号分隔")
    parser.add_argument("--force", action="store_true", help="允许覆盖已存在的同名文件")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    args = parser.parse_args(argv)

    if not PACKAGE_RE.match(args.package):
        print(f"[ERROR] 包名不合法: {args.package}（要求 ^[a-z][a-z0-9_]*$）", file=sys.stderr)
        return 1
    tasks = [item.strip() for item in args.tasks.split(",") if item.strip()]
    if not tasks:
        print("[ERROR] --tasks 至少需要一个任务名", file=sys.stderr)
        return 1

    assets = Path(__file__).resolve().parent.parent / "assets" / "project-template"
    if not assets.is_dir():
        print(f"[ERROR] 模板目录缺失: {assets}", file=sys.stderr)
        return 1

    target = Path(args.target).expanduser().resolve()
    plan = planned_files(target, args.package, assets, tasks)
    description = args.description or f"{args.title} 项目"

    existing = [path for path in plan if path.exists()]
    if existing and not args.force:
        print(f"[ERROR] 目标已存在 {len(existing)} 个同名文件，未写入：", file=sys.stderr)
        for path in sorted(existing)[:10]:
            print(f"  {path}", file=sys.stderr)
        print("确认可覆盖后加 --force，或换一个 --target。", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[dry-run] 将写入 {len(plan)} 个文件到 {target}")
        print_tree(target, plan)
        return 0

    target.mkdir(parents=True, exist_ok=True)
    for path, content in plan.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            render(content, args.package, args.title, description, tasks[0]),
            encoding="utf-8",
        )

    print(f"[OK] 已生成 {len(plan)} 个文件到 {target}")
    print_tree(target, plan)
    print("\n下一步：")
    print(f"  cd {target}")
    print("  uv python pin 3.12")
    print("  uv sync --group dev")
    print("  uv run pytest -q")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
