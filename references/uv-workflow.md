# uv 工作流（本机既定：uv 0.11.x，Python 3.12）

本机约定：**Python 环境统一用 uv 管理**，不用手工 `python -m venv` + `pip install`。

## 1. 本机事实

| 项 | 值 |
|---|---|
| uv 路径 | `%LOCALAPPDATA%\Programs\Python\Python314\Scripts\uv.exe`（已在 PATH） |
| 已缓存解释器 | 3.11.15 / 3.12.13 / 3.13.13 / 3.14.0 等 |
| 全局镜像 | `%APPDATA%\uv\uv.toml` 已配 `https://mirrors.aliyun.com/pypi/simple`（default） |
| pypi.org 直连 | 不可达，**必须**走镜像；不要在项目里再写一份 index 覆盖全局 |

C 盘只有 100GB，uv 缓存默认在 `%LOCALAPPDATA%\uv\cache`。大项目前设置：

```powershell
[Environment]::SetEnvironmentVariable('UV_CACHE_DIR', 'D:\AppData\uv-cache', 'User')
[Environment]::SetEnvironmentVariable('UV_PYTHON_INSTALL_DIR', 'D:\AppData\uv-python', 'User')
```

## 2. 新项目初始化

```bash
uv python pin 3.12          # 写 .python-version，锁定项目解释器
uv init --package myproj    # 生成 pyproject + src 布局（模板已自带时跳过）
uv sync                     # 按 pyproject/uv.lock 建 .venv
uv sync --group dev         # 追加开发依赖组
uv add numpy pillow         # 加运行依赖（写入 [project].dependencies）
uv add --group dev pytest ruff mypy pytest-cov
uv add --optional cv ultralytics   # 重型可选项写进 extras
uv sync --extra cv          # 需要时才装
```

用 `scaffold_project.py` 生成的项目已含 `pyproject.toml`，直接 `uv sync --group dev` 即可；
首次会生成 `uv.lock`，**必须提交** `uv.lock` 与 `.python-version`。

## 3. 日常命令

| 目的 | 命令 |
|---|---|
| 同步（按锁文件） | `uv sync --frozen` |
| 检查锁是否与 pyproject 一致 | `uv lock --check` |
| 升级锁 | `uv lock --upgrade` |
| 运行脚本 | `uv run python scripts/x.py --flag` |
| 运行测试 | `uv run pytest -q` |
| 一次性实验（不污染项目环境） | `uv run --no-project --with pandas --with seaborn python - <<'PY' ... PY` |
| 打包 | `uv build` |
| 导出 requirements（给老流程用） | `uv export --format requirements-txt --no-hashes -o requirements.txt` |
| 离线安装（内网/断网） | `uv sync --offline`；先在有网机器 `uv export` + 下载 wheelhouse |

## 4. 依赖分组纪律

| 位置 | 放什么 | 安装方式 |
|---|---|---|
| `[project].dependencies` | 运行必需，轻量 | `uv add` |
| `[project.optional-dependencies]` | 可选能力（cv / serve / export） | `uv add --optional cv`；`uv sync --extra cv` |
| `[dependency-groups].dev` | pytest / ruff / mypy / pytest-cov | `uv add --group dev`；`uv sync --group dev` |

规则：`torch`、`onnxruntime-gpu`、`ultralytics` 这类重型/平台相关包不要放默认依赖，
一律放 extras，避免 CPU 机器被拖入 CUDA 依赖。

## 5. Windows / 本机注意事项

- 全局镜像已配，**不要再** `uv add --index-url https://pypi.org/simple`。
- torch 的 CUDA wheel 不在 PyPI 镜像里：需要 GPU 时显式
  `uv add torch --index-url https://download.pytorch.org/whl/cu124`；本机（Radeon 核显）
  默认用 CPU 版，训练只做小规模验证。
- 路径含空格（如 `D:\xiongjiabing OneDrive\...`）时，命令用引号包裹整个项目路径。
- PowerShell 里激活 venv 不必手动做，`uv run` 会自动使用项目 `.venv`。

## 6. CI（GitHub Actions）

```yaml
- uses: astral-sh/setup-uv@v6
  with:
    python-version: "3.12"
    enable-cache: true
- run: uv sync --group dev
- run: uv run ruff check .
- run: uv run pytest -m "not slow" -q
```

有锁文件后改 `uv sync --frozen` 保证可复现；内网 CI 用 `--offline` + 本地 wheelhouse。

## 7. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 解析依赖极慢或超时 | 走了 pypi.org | 确认 `%APPDATA%\uv.toml` 的 index 未被覆盖 |
| `uv sync` 要下载新解释器 | 未 pin 或版本不匹配 | `uv python pin 3.12` 后重试 |
| 锁文件冲突 | 多人同时 `uv add` | `uv lock --upgrade` 后重跑测试再提交 |
| 装了包但 import 失败 | 用了全局 python | 必须 `uv run python ...`，不要直接 `python ...` |
| C 盘爆满 | uv 缓存默认在 C: | 迁移 `UV_CACHE_DIR` 到 D: |
