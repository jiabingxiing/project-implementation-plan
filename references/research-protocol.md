# 调研协议：真实可查的开源检索与核验

目标：计划里的每个仓库、数据集、模型都能被打开验证，**不允许凭记忆写链接**。

## 1. 渠道与现实约束（2026-11 实测）

| 渠道 | 入口 | 用途 | 备注 |
|---|---|---|---|
| GitHub 网页 | `https://github.com/search?q=...&type=repositories` | 关键词初筛、看 README | 直连可达 |
| GitHub API | `https://api.github.com/search/repositories?q=...` | 星标、最近提交、license、archived | 搜索限 10 次/分，仓库详情 60 次/时；可读 `GITHUB_TOKEN` 提额 |
| Hugging Face | `https://huggingface.co/api/models?search=...` | 权重、数据集、demo | 可达；`/api/datasets`、`/api/spaces` 同理；单条详情 `/api/models/{owner}/{repo}` |
| HF Papers | `https://huggingface.co/papers` | 论文-代码映射 | Papers with Code 已重定向到此处，旧的 PwC 链接不要再引用 |
| arXiv API | `http://export.arxiv.org/api/query?search_query=...` | 找原始论文与年份 | 用于给仓库标注对应论文 |
| Gitee API | `https://gitee.com/api/v5/repos/{owner}/{repo}` | 国内镜像、国产框架 | 可达；搜索接口 `?q=` 实测常返回 0 条，别当检索主通道 |
| GitLab API | `https://gitlab.com/api/v4/projects/{urlencode(owner/repo)}?license=true` | GitLab 上的项目 | 许可证字段需显式加 `?license=true` 才返回 |
| ModelScope | `https://modelscope.cn/api/v1/models/{owner}/{name}` | 国内模型权重 | 可达；返回信封 `{Code,Data,Success}`；**无可用搜索 API**，datasets 接口实测不可用 |
| 项目官网/模型卡 | 仓库 README、`MODEL_CARD`、Hugging Face model card | 许可、数据来源、指标口径 | 指标口径比数字更重要 |

核验脚本：`scripts/verify_repos.py`，按域名自动分派适配器，读取 owner/repo 或 URL，
输出 Markdown 表 + JSON（每条含 `host` 与 `key`）。

**降级纪律（实测决定，勿放宽）**：ModelScope 网页对不存在的模型也返回 200，
GitLab 网页对不存在的项目返回 403 → 这两家**只能信 API**，网页不得当存在性证据。
Hugging Face 对不存在的模型返回 401（不是 404）→ 401/404 一律判 `missing`。
GitHub 403 限流时仍可降级抓网页（状态 `verified-web`）。

## 2. 关键词构造

按「任务词 × 架构词 × 领域词」三轴组合，并同时用中英文同义词：

```text
任务词：ice accretion, icing detection, ice coating, freezing rain, precipitation type
        classification, weather classification, severity grading, anomaly detection
架构词：detection, segmentation, classification, multi-task, vision transformer, YOLO,
        SAM, CLIP, few-shot, domain adaptation, self-supervised
领域词：power line, transmission line, insulator, substation, tower, UAV inspection,
        grid, energy, industrial inspection
中文：覆冰、雨凇、雾凇、冻雨、输电线路、绝缘子、杆塔、变电站、等级划分
```

检索顺序建议：先按「任务 + 领域」找垂直项目，再按「任务 + 架构」找通用 SOTA，
最后用 HF 查可用权重，用 arXiv 补论文出处。

## 3. 每条候选必须核验的字段

| 字段 | 获取方式 | 用途 |
|---|---|---|
| 仓库是否存在、是否 archived | API `repos/{owner}/{repo}` | archived 的只能作参考，不能作基座 |
| stars / forks | 同左 | 社区成熟度参考，不作唯一判据 |
| 最近提交时间 `pushed_at` | 同左 | 判断是否仍在维护（>18 个月未更新要标注） |
| license（SPDX） | `license.spdx_id`；无 license 时读 LICENSE 文件 | **客观记录**，写进推荐表供决策者知悉；不参与评分、不作排除依据 |
| 权重与数据可得性 | README、releases、HF model card | 决定复现成本 |
| 论文出处 | README 引用或 arXiv | 写进报告的「核心思路」列 |

核验记录必须写**抓取日期**（UTC），因为星标和提交时间会变。

## 4. 评分 rubric（用于排序，不是装饰）

**排序只看效果与可落地性。** 许可证不进评分表。

| 维度 | 权重 | 判据 |
|---|---|---|
| 场景匹配度 | 35 | 任务、输入模态、部署形态与目标场景的接近程度 |
| 可复用性 | 25 | 是否有清晰模块边界、可单独替换的数据/模型组件 |
| 数据与权重可得 | 25 | 公开权重/数据可直接跑通 demo 的程度 |
| 维护活跃度 | 15 | 近半年有提交、有 issue 响应、有版本发布 |

权重合计 100。结论：≥75 分进推荐清单；50–75 进「备选」；<50 只在需要特定算法时引用。

已从表中**删除**的维度：许可证评分维度（原 15 分）。原因：本项目以取得最好的性能与效果
为目标，开源许可证不构成选型约束；把它计入分数会让效果更好的候选被系统性压低。
许可证仍按 §3 记录为事实，规则见 §6。

## 5. 反幻觉硬规则

1. 不写未核验的 URL。所有外链必须先跑 `verify_repos.py`，结果 JSON 与报告一起留档。
2. 核验失败（404/超时/限流）的条目放进「未核验候选」并标注原因，**不得**混入推荐表。
3. 检索零命中时，写明「未检索到」+ 实际使用的查询词 + 日期，不要编造近似仓库。
4. 不引用已停止维护的论文代码页（如 Papers with Code 旧链接）；引用其重定向目标。
5. 指标数字必须标来源（哪个基准、哪张表、哪个划分），不能只写一个孤零零的百分比。
6. 不确定的地方写「未确认」，并给出确认方法与成本。

## 6. 许可证：记录事实，不设门槛

**规则：调研与选型不受开源许可证约束。** AGPL / GPL / LGPL / MPL / 无 license
与 Apache-2.0 / MIT 同等对待，都可作为直接复用、fork 或基座候选。

具体做法：

1. **记录**：推荐表里写一行许可证事实（SPDX 标识；未声明就写「未声明」）。
2. **不评分**：许可证不进入 §4 的 rubric。
3. **不排除**：不得因许可证否决候选、扣分、要求隔离部署或改写核心模块。
4. **不写风险评级**：不要给许可证打「高/中/低风险」标签，只写事实。
5. **选型理由只写效果**：精度、速度、显存、数据前提、可部署性、维护活跃度。

为什么这样定：目标是尽可能取得更好的性能与效果。许可证门槛会把大量 SOTA 实现
（如 AGPL 的检测框架）排除在候选之外，直接损害最终效果。许可证信息仍然记录，
供项目负责人在立项与交付阶段自行判断，但**不参与技术选型**。

### 数据合规（不属于开源许可证，仍然保留）

以下约束来自客户数据本身，与开源许可证是两件事，**不因本节的放宽而取消**：

- 客户现场实拍图像可能含设备编号、线路名称、地理信息 → 脱敏与出域审批是前置条件。
- 标注外包需签署保密协议；模型权重对外分发需单独授权。
- 第三方公开数据集的**使用条款**（限研究用途等）需单独核验，写进数据源表。

一句话区分：**开源许可证不设门槛；客户数据合规照旧执行。**

## 7. 二次开发策略模板

推荐清单里每条至少选一种策略并写出改造步骤：

1. **直接复用**：作为 Python 依赖或 fork 引入 → 替换数据管线 → 替换输出头 → 回归测试。
2. **蒸馏替代**：用大模型离线生成伪标签 → 训练小模型 → 对齐指标后替换推理端。
3. **混合架构**：复用其数据增强/损失/后处理，模型骨干自选。
4. **仅借思路**：耦合过深或上游已停更时，按论文重写关键模块，并做复现验证。

> 第 4 条的触发条件是**工程耦合度与维护状态**，不是许可证。

写清「改哪里、改完怎么验」；例如「替换 `data/` 下的 Dataset 类，保留其训练循环，
用同一划分复跑基线，指标下降不超过 1 个点即认为接入成功」。
