# AGENTS.md — {{title}}

给 AI Agent 与协作者的目录约定。改代码前先读本文件。

## 目录规则

- 源码一律放 `src/{{package}}/`，**根目录不放代码**。
- 新增业务能力放 `src/{{package}}/tasks/<task_name>/`，一个业务任务一个子包；
  共享工具放 `core/`，不要跨任务直接 import 对方内部符号。
- 测试镜像源码结构：`tests/unit/`、`tests/integration/`、`tests/e2e/`。
- 配置只写 `configs/`，**不要**把超参硬编码在训练/推理函数里。
- 一次性脚本放 `scripts/`，可复用逻辑必须回迁到 `src/`。

## 命令

```bash
uv sync --group dev    # 环境
uv run ruff format . && uv run ruff check . --fix
uv run mypy src
uv run pytest -q
```

Windows 无 `make` 时用 `just` 或直接执行表格中对应的 `uv run` 命令。

## 数据与产物

- `data/`、`outputs/`、`runs/`、`*.ckpt`、`*.onnx`、`*.pt` **一律不入库**。
- 新的数据子集先写 `data/README.md` 的来源、规模、许可，再放文件。
- 交付模型与配置成对出现（`configs/*.yaml` + 权重路径），不要只交权重。

## 换盘 / 换位置后的首步（位置无关）

项目可整体复制到任意盘符与任意上级目录后运行；`.venv` **不要**手工搬。

```bash
uv sync --reinstall-package {{package}}   # 1) 重写 .pth 指向当前位置
uv run python scripts/preflight.py        # 2) 自检：陈旧安装 / 导入越界
uv run pytest -q                          # 3) 回归
```

- 所有路径相对项目根 `PROJ`（`src/{{package}}/core/paths.py`），不写盘符与用户名。
- 真外部资源经 `paths.external()` 解析：环境变量 `GX_<KEY>` → `configs/paths.local.yaml` → 项目内默认。
- `configs/paths.local.yaml` 存本机路径，已加入 `.gitignore`；模板 `paths.example.yaml` 入库。
- 静态门 `tests/unit/test_no_host_paths.py` 阻止把盘符写回代码与配置。
- 若本项目禁止重跑训练，`outputs/` 属不可再生资产，必须纳入备份并落在不同物理盘。

## 代码风格

- Python ≥3.12，类型注解齐全；公共函数必须有 docstring（一句话说明输入输出）。
- 行宽 100，ruff 规则集见 `pyproject.toml`；不要新增 noqa 压制告警，除非写明原因。
- 日志用 `logging`，禁止 `print` 出现在 `src/`（CLI 输出除外）。
