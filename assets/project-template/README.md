# {{title}}

{{description}}

## 快速开始

```bash
uv python pin 3.12
uv sync                       # 安装运行依赖
uv sync --group dev           # 另装开发依赖（pytest / ruff / mypy）
uv run python -m {{package}} --help
```

常用命令见 `Makefile`（或 `justfile`）：

| 命令 | 作用 |
|---|---|
| `make setup` | `uv sync --group dev` |
| `make fmt` | ruff 格式化 + 自动修复 |
| `make lint` | ruff 静态检查 |
| `make typecheck` | mypy 类型检查 |
| `make test` | pytest（不跑慢用例） |
| `make test-all` | pytest 全量 |
| `make clean` | 清理缓存与构建产物 |

## 目录

```text
.
├── configs/          # 运行配置（YAML）
├── data/             # 数据根（内容不入库，见 data/README.md）
├── docs/             # 设计、数据、评估文档
├── notebooks/        # 探索性 notebook
├── scripts/          # 一次性脚本（下载、转换、导出）
├── src/{{package}}/  # 源代码（src layout）
├── tests/            # unit / integration / e2e
├── AGENTS.md         # AI Agent 的目录与命令约定
└── pyproject.toml    # 项目元数据与工具配置
```

## 约定

- 见 `AGENTS.md`：新增模块的位置、命令入口、数据与权重的不入库规则。
- 见 `docs/architecture.md`：模块边界与数据流。
- 提交前必须 `make lint test` 通过。
