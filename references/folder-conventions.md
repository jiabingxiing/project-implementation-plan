# 目录与代码组织规范

计划里的「详细文件夹结构」一节必须按本文件落地。`scripts/scaffold_project.py` 生成的树与
本文件一致，改结构时两边同步。

## 1. 顶层布局（根目录只放元文件）

```text
project-root/
├── README.md               # 项目说明、快速开始、命令表
├── LICENSE                 # 许可证（商用项目必须明确）
├── .gitignore              # 数据/权重/缓存不入库
├── pyproject.toml          # 项目元数据 + ruff/pytest/mypy 配置
├── Makefile                # 常用命令（Linux/macOS/Git Bash）
├── justfile                # 跨平台等价命令（Windows 无 make 时用）
├── AGENTS.md               # 给 AI Agent 的目录与命令约定
├── src/                    # 源代码（src layout）
├── tests/                  # 单元 / 集成 / 端到端测试
├── docs/                   # 设计与评估文档
├── scripts/                # 一次性脚本（下载/转换/导出）
├── data/                   # 数据根（内容不入库）
├── configs/                # 运行配置（YAML）
├── notebooks/              # 探索性 notebook（可选）
└── .github/                # CI 工作流、PR/Issue 模板
```

规则：

- 根目录**不出现** `.py` 源文件、临时数据、日志、压缩包。
- 嵌套深度 ≤4 层（`src/<pkg>/tasks/<task>/x.py` 已是临界）。
- 命名统一 snake_case（目录与 `.py`），包名小写不含连字符；类名 CamelCase。
- 每个重要目录放 `README.md` 说明用途；仅用于占位的空目录放 `.gitkeep`。

## 2. `src/` （功能优先 + 分层）

```text
src/<package>/
├── __init__.py        # __version__ 与包级导出
├── __main__.py        # python -m <package> 入口，转调 cli
├── cli.py             # 命令行入口（子命令：train / infer / eval / serve）
├── config.py          # 读取并校验 configs/*.yaml
├── core/              # 跨任务共享：logging / seed / io / registry
├── data/              # 数据集、变换、采样、划分
├── models/            # 骨干、头、构建器（builder）
├── tasks/             # 业务任务，一任务一子包（feature-based）
│   └── <task_name>/   # 该任务的模型/后处理/指标
├── train/             # 训练循环、回调、检查点
├── infer/             # 预测器、批处理、导出前处理
├── eval/              # 指标、评测协议、报告生成
└── serve/             # API/服务封装（FastAPI 等）
```

分层约定（必要时才用，不强行制造抽象层）：

| 层 | 目录 | 职责 | 禁止 |
|---|---|---|---|
| 领域 | `tasks/<task>/` | 业务规则、标签语义、后处理 | 直接读环境变量、发网络请求 |
| 应用 | `train/` `infer/` `eval/` `serve/` | 编排流程、调用领域层 | 实现具体算子 |
| 基础设施 | `core/` `data/` `models/` | IO、日志、数据加载、网络构建 | 依赖 `tasks/` 内部符号 |

跨任务复用一律上提到 `core/` 或 `models/`，**不要** import 另一个任务的私有模块。

## 3. `tests/`

```text
tests/
├── conftest.py        # 共享夹具（仓库根、临时输出目录）
├── unit/              # 纯函数与形状检查，毫秒级
├── integration/       # 一次端到端推理（小样本、小分辨率）
└── e2e/               # 现场样本回归、指标门限校验
```

规则：测试文件 `test_<module>.py`；一个用例只验一件事；不在测试里下载大数据；
慢用例打 `@pytest.mark.slow`，CI 默认跳过。

## 4. `data/` 与 `.gitignore`

```text
data/
├── README.md          # 数据登记表（来源/许可/规模/时间）
├── raw/               # 原始数据，只读
├── interim/           # 中间产物
├── processed/         # 训练直接读取
├── external/          # 第三方数据（保留原许可文件）
└── splits/            # 划分索引（入库，数据本体不入库）
```

`.gitignore` 必须覆盖：`data/*`（保留 README）、`weights/`、`outputs/`、`runs/`、
`wandb/`、`*.pt|pth|ckpt|onnx|safetensors|engine`、缓存目录、`.venv/`、`.uv/`。

## 5. 禁止的噪音目录

`__pycache__/`、`.ipynb_checkpoints/`、`outputs/`、`runs/`、`logs/`、`tmp/`、`wandb/`、
`build/`、`dist/`、`*.egg-info/`、`.venv/`、编辑器目录（`.idea/`、`.vscode/` 视团队约定）。
这些只在 `.gitignore` 出现，不出现在提交树里。

## 6. `pyproject.toml` 基线

- 构建后端 `hatchling`，`[tool.hatch.build.targets.wheel] packages = ["src/<package>"]`。
- 运行依赖进 `[project].dependencies`；重型可选依赖进 `[project.optional-dependencies]`
  （`cv` / `serve` / `export`），用 `uv sync --extra cv` 安装。
- 开发工具进 `[dependency-groups].dev`（pytest / ruff / mypy / pytest-cov），
  用 `uv sync --group dev` 安装；这是 uv 原生分组，不是 extras。
- `[tool.ruff]` 行宽 100、`target-version = "py312"`、规则集 `E,F,I,UP,B,SIM,RUF`。
- `[tool.pytest.ini_options]` 设 `testpaths`、`addopts = "-q --strict-markers"`、markers。

## 7. 命令清单（Makefile / justfile 二选一或并存）

| 目标 | 命令 | 说明 |
|---|---|---|
| setup | `uv sync --group dev` | 建环境装依赖 |
| fmt | `uv run ruff format . && uv run ruff check . --fix` | 格式化 |
| lint | `uv run ruff check .` | 静态检查 |
| typecheck | `uv run mypy src` | 类型检查 |
| test | `uv run pytest -m "not slow"` | 快速测试 |
| test-all | `uv run pytest` | 全量测试 |
| build | `uv build` | 打包 |
| clean | 删缓存与构建产物 | — |

Windows 无 `make` 时用 `just <目标>` 或直接执行表中的 `uv run` 命令。

## 8. 项目级 `AGENTS.md` 必写内容

1. 目录规则（源码位置、任务子包位置、测试镜像关系）。
2. 命令（环境、格式化、测试）。
3. 数据与产物规则（什么不入库、新的数据子集如何登记）。
4. 代码风格（类型注解、docstring、日志、禁 print）。

模板见 `assets/project-template/AGENTS.md`。
