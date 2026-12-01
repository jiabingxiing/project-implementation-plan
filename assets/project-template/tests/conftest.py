"""pytest 共享夹具。只放跨用例复用、且创建成本低的夹具。"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def project_root() -> Path:
    """仓库根目录（tests/ 的上一级）。"""
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def tmp_out(tmp_path: Path) -> Path:
    """用例独占的输出目录，避免写入仓库。"""
    out = tmp_path / "out"
    out.mkdir()
    return out
