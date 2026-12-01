# 示例：小型图像分类项目实现计划

> 这是 `project-implementation-plan` skill 的自检样例，用于演示 9 节契约的**最小合格形态**。
> 真实计划应在此基础上补充业务细节、数据来源与量化目标。

## 1. 项目概述与目标

在变电站巡检图像中识别「绝缘子破损」与「正常」两类状态，替代人工抽检。

| 项 | 内容 |
|---|---|
| 目标用户 | 运维值班人员，按日批量复核巡检图片 |
| 使用场景 | 上传单张图片 → 返回类别、置信度、热力图 |
| 量化成功标准 | 测试集 F1 ≥ 0.90；单张 CPU 推理 ≤ 200 ms；人工复核量下降 50% |
| 范围外 | 不做缺陷定位框、不做视频流实时分析 |
| 假设与约束 | 现有标注 3 000 张；边缘盒子无 GPU；数据不得出内网 |

## 2. 开源调研与借鉴方案

检索矩阵：GitHub（`insulator defect detection`、`industrial anomaly classification`）、
Hugging Face（`insulator` 数据集、`sam` 权重）、Gitee（`mindspore` 镜像）、
HF Papers（`anomaly detection`）。筛选 5 个资源：

| 仓库/资源 | 角色 | 核心思路 | 可复用部分 | 优点 | 缺点/风险 | 许可证 | 二次开发方式 |
|---|---|---|---|---|---|---|---|
| https://github.com/ultralytics/ultralytics | 检测/分类基座 | YOLO 系列统一训练与导出 | 训练循环、导出脚本、数据增强 | 工程成熟、导出 ONNX 方便 | 默认超参面向通用场景 | AGPL-3.0 | fork 后替换数据集与类别头 |
| https://github.com/open-mmlab/mmdetection | 算法参考库 | 模块化检测框架 | 骨干网络与损失实现 | 配置化程度高 | 依赖重、部署链路长 | Apache-2.0 | 只借骨干与损失，训练沿用自有流程 |
| https://github.com/huggingface/transformers | 预训练权重 | ViT 系列图像分类 | 预训练权重与特征提取 | 权重多、接口统一 | 推理开销高于轻量 CNN | Apache-2.0 | 作为教师模型做蒸馏 |
| https://huggingface.co/facebook/sam-vit-base | 分割权重 | Segment Anything 可提示分割 | 掩膜生成头与权重 | 零样本分割强，省标注 | 显存占用高 | apache-2.0 | 离线生成伪掩膜，蒸馏到轻量分割头 |
| https://gitee.com/mindspore/mindspore | 国产框架镜像 | 昇腾/CPU 推理栈 | 图编译与量化工具 | 内网可部署、镜像拉取快 | 生态小于 PyTorch | Apache-2.0 | 仅作部署端备选，训练仍用 PyTorch |

组合结论：以轻量 CNN 为主干做分类（满足 CPU 时延），用 ViT 教师做蒸馏提升小样本精度，
数据增强直接复用 ultralytics 的实现，导出走 ONNX + onnxruntime。
许可证按事实记录，**不参与排序**：AGPL-3.0 的 ultralytics 与 Apache-2.0 的 mmdetection
在同一评分口径下比较，谁的效果好、复现成本低就用谁。

未采用项：通用异常检测框架（PaDiM 类）因需要正常样本建模、与现有标注体系不匹配，暂不采用。

## 3. 系统架构与算法设计

| 输入 | 输出 | 约束 |
|---|---|---|
| 单张 RGB 图像，长边缩放到 512 | 类别（正常/破损）、置信度 0–1、热力图 | 单张 ≤ 200 ms（CPU 4 核） |

| 指标 | 类型 | 目标 |
|---|---|---|
| 宏 F1 | 主指标 | ≥ 0.90 |
| 破损类召回率 | 业务指标 | ≥ 0.95 |
| 单张时延（CPU） | 性能指标 | ≤ 200 ms |
| 误报率 | 业务指标 | ≤ 5% |

```mermaid
flowchart LR
  A[图像上传] --> B[预处理/缩放]
  B --> C[分类模型]
  C --> D[后处理: 阈值+热力图]
  D --> E[结果落库/告警]
```

模型选型：MobileNetV3（主选，时延低）/ ViT-S（教师，精度高）。训练流程：
预训练权重加载 → 分层学习率微调 → 知识蒸馏 → 量化导出。部署形态：内网边缘盒子
（onnxruntime CPU）为主，云侧留批量复核接口。可解释性：Grad-CAM 热力图随结果返回。

## 4. 详细文件夹结构

```text
insulator-cls/
├── README.md
├── AGENTS.md
├── pyproject.toml
├── Makefile
├── justfile
├── .github/workflows/ci.yml
├── configs/default.yaml
├── data/raw、data/processed、data/splits
├── docs/architecture.md、docs/eval.md
├── scripts/export_onnx.py
├── notebooks/探索.ipynb
├── src/insulator_cls/
│   ├── cli.py、config.py
│   ├── core/  (logging、seed、io)
│   ├── data/  (datasets、transforms)
│   ├── models/(builder)
│   ├── tasks/insulator/(model)
│   ├── train/ infer/ eval/ serve/
└── tests/unit、tests/integration、tests/e2e
```

路径纪律（**位置无关**）：所有项目内路径相对项目根常量 `PROJ`
（`src/insulator_cls/core/paths.py`），不写盘符、不写用户名；真外部资源经
`paths.external()` 解析（环境变量 → `configs/paths.local.yaml` → 项目内默认）；
清单与配置只存项目相对 POSIX 路径，读取历史绝对路径时经 `resolve_legacy()` 重锚。
本机映射 `configs/paths.local.yaml` 不入库，模板 `configs/paths.example.yaml` 入库。
整个仓库复制到任意盘符与任意上级目录后均可直接运行。

## 5. 分阶段开发计划

| 里程碑 | 目标 | 周期 | 交付物 | 验收标准 | 依赖 |
|---|---|---|---|---|---|
| M0 骨架 | 环境与数据底座 | 1 周 | 仓库骨架、数据登记、基线脚本 | `uv run pytest` 通过；数据可加载 | 无 |
| M1 MVP | 可演示分类 | 2 周 | 训练脚本、基线模型、CLI | 测试集 F1 ≥ 0.85 | M0 |
| M2 精度 | 蒸馏与增强 | 2 周 | 蒸馏模型、增强消融记录 | F1 ≥ 0.90，召回 ≥ 0.95 | M1 |
| M3 部署 | 边缘上线 | 2 周 | ONNX 模型、服务镜像、验收报告 | CPU 时延 ≤ 200 ms，连续 72h 稳定 | M2 |

| ID | 任务 | 依赖 | 产出物 | 负责角色 | 估时 |
|---|---|---|---|---|---|
| T1 | 仓库骨架与 CI | 无 | 可运行模板 | 工程 | 2 人日 |
| T2 | 数据清洗与划分 | T1 | 划分索引文件 | 数据 | 3 人日 |
| T3 | 基线训练 | T2 | 基线权重与报告 | 算法 | 5 人日 |
| T4 | 蒸馏与调参 | T3 | 蒸馏权重 | 算法 | 8 人日 |
| T5 | ONNX 导出与服务 | T4 | 镜像与压测报告 | 工程 | 6 人日 |

关键路径：T1 → T2 → T3 → T4 → T5。T2 与骨架开发可并行。

## 6. 数据与模型训练策略

| 数据源 | 规模 | 许可 | 获取方式 | 标注情况 |
|---|---|---|---|---|
| 现场巡检图（内网） | 3 000 张 | 企业授权 | 内部平台导出 | 已标注两类 |
| 公开绝缘子数据集 | 待评估 | 研究用途 | 见调研记录 | 需重映射标签 |

标注规范：破损边界按「伞裙缺口 > 5 mm」判定；疑难样本双人标注、第三人仲裁，质检比例 10%。
增强：随机光照、雨雾合成、运动模糊、JPEG 压缩、随机裁剪。
划分：按线路与时段切分，同一线路样本只进一个集合，索引写入 `data/splits/`。
训练配方：MobileNetV3 预训练权重、AdamW、lr 3e-4、余弦退火、批大小 32、早停 10 轮。
领域适应：先公开数据预训练 → 现场数据微调 → ViT 教师蒸馏 → INT8 量化。

## 7. 测试、评估与部署建议

| 层 | 用例 | 门禁 |
|---|---|---|
| 单元 | 预处理形状、指标函数、配置解析 | 覆盖率 ≥ 70% |
| 集成 | 单张图端到端推理 | 输出字段齐全 |
| e2e | 200 张现场样本回归 | F1 不低于基线 1 个点 |

部署：Docker 镜像 + onnxruntime CPU，单实例 2 并发，超时 1 s；GPU 节点保留批量复核任务。
CI/CD：lint → 单测 → 集成 → 构建镜像 → 冒烟 → 发布。上线验收：精度、时延、72h 稳定性、
日志可追溯、一键回滚演练。监控：输入亮度/尺寸分布、置信度分布、人工复核命中率，
当周复核命中率下降 10% 触发再训练评估。

## 8. 风险与后续优化方向

| 风险 | 概率 | 影响 | 触发信号 | 缓解措施 | 兜底方案 |
|---|---|---|---|---|---|
| 现场分布漂移 | 高 | 精度下降 | 复核命中率周环比降 10% | 定期增量标注 | 回退上一版本模型 |
| 小目标漏检 | 中 | 召回不足 | 破损类召回 < 0.95 | 提升分辨率、加热力图复核 | 人工全检兜底 |
| 边缘算力不足 | 中 | 时延超标 | P95 时延 > 200 ms | INT8 量化、输入降分辨率 | 改为云侧推理 |
| 数据合规 | 低 | 项目阻塞 | 数据出域审计未通过 | 全流程内网、脱敏 | 暂停外发接口 |

后续优化：主动学习循环（价值高、成本中）、异常检测补充（成本高、价值中）、
多任务联合（先评估标注成本）。

## 9. 推荐技术栈与工具链

| 用途 | 选型 | 版本/约束 | 理由 | 替代方案 |
|---|---|---|---|---|
| 语言与包管理 | Python + uv | 3.12 / uv 0.11 | 锁定可复现环境 | conda（团队已弃用） |
| 深度学习 | PyTorch | 2.x CPU 版 | 生态成熟 | TensorFlow |
| 推理 | onnxruntime | 1.20+ | CPU 友好、部署简单 | OpenVINO |
| 服务 | FastAPI + uvicorn | 最新稳定 | 轻量、异步 | Flask |
| 实验管理 | MLflow | 2.x | 记录指标与权重 | wandb（外网受限） |
| 测试 | pytest | 8.x | 标准选择 | unittest |

命令清单：

```bash
uv python pin 3.12
uv sync --group dev
uv run pytest -q
uv run python -m insulator_cls train --config configs/default.yaml
uv run python scripts/export_onnx.py --checkpoint outputs/best.pt
uv run uvicorn insulator_cls.serve.app:create_app --factory --port 8000
```
