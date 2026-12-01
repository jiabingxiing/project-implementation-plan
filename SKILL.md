---
name: project-implementation-plan
description: >-
  Turn a software, ML, or computer-vision project request into a detailed,
  executable implementation plan with nine fixed sections: goals and metrics,
  verified open-source research, architecture and algorithm design, folder
  conventions, staged roadmap, data and training strategy, testing and
  deployment, risks, and toolchain. Use it when the user asks for a project
  implementation plan, 项目实现计划, 技术方案, 实施方案, 开源调研, 架构设计,
  or asks to plan an image-recognition / detection / classification project.
  Every resource link is verified through its host API (GitHub, Hugging Face,
  Gitee, GitLab, ModelScope) before it is cited, the folder layout follows src
  layout conventions, Python environments are managed with uv, and the produced
  plan is linted. Open-source licences are recorded as facts only: they never
  score, filter, or disqualify a candidate, because selection is optimised for
  the best achievable accuracy and performance. Not for single-file coding
  tasks, code review, or sprint-level task scheduling.
metadata:
  short-description: 把项目需求拆成 9 节可执行实现计划（真调研 + 效果优先 + 目录规范 + uv）
---

# 项目实现计划（project-implementation-plan）

把一句项目需求变成**可执行、可验收、链接真实可查**的实施计划。核心不是写漂亮文档，
而是让下一个执行者（人或 Agent）照着计划就能开工，且第一条命令不报错。

## 1. 什么时候用 / 不用

用：

- 「给我一份 X 项目的实现计划 / 技术方案 / 实施方案 / 开发计划」
- 「调研一下开源方案，再规划怎么做」
- 算法项目立项：要输出架构、数据策略、路线图、目录结构
- 已有计划需要补调研、补目录规范、补验收标准

不用：

- 单文件改代码、修 bug、写测试 → 直接做
- 纯任务排期（人天甘特图） → 用项目管理工具
- 只问一个 APID/概念问题 → 直接答

## 2. 八条铁律

1. **链接必须核验**。任何仓库/数据集/模型链接先跑 `scripts/verify_repos.py`
   （支持 GitHub / Hugging Face / Gitee / GitLab / ModelScope）；
   核验不通过的单列「未核验候选」，不得进推荐表。禁凭记忆写 URL。
2. **计划必须可执行**。每条任务有产出物，每个里程碑有验收标准，命令可复制粘贴。
3. **目录必须合规**。按 `references/folder-conventions.md`，根目录只放元文件。
4. **环境必须用 uv**。给出的命令一律 `uv ...`，不出现 `pip install` / `conda`。
5. **不确定就标注**。写「未确认」+ 确认方法，不写「大概/应该是」。
6. **不越权**。默认只产出计划文档；不擅自改别的代码库、不提交、不推送。
7. **必须位置无关**。计划里的路径一律相对项目根解析，不写盘符、不写用户名；
   真外部资源经 `paths.py` 的 `external()` 解析；清单只存项目相对 POSIX 路径。
   验收方式是**实跑迁移演练**：整项目复制到另一盘符并改上级目录名后回归一致，
   不以「应该没问题」代替。`.venv` 不得手工搬运，换位置后重建。

   为什么单列一条（2026-11-16 实测）：某项目从 D 盘搬到 E 盘后，
   父项目 267 个测试全过、子工程 9 个测试文件直接崩——因为 `.venv` 的 editable
   安装写死旧盘符，且中间目录名也改了。这类缺陷**开发期完全看不见，换位置才爆**，
   计划阶段不强制就没人检查，测试也覆盖不到。

8. **选型以效果优先，许可证只记录事实**。调研与选型**不受开源许可证约束**：
   AGPL / GPL / LGPL / MPL / 无 license 与 Apache-2.0 / MIT 同等对待，都可作直接复用、
   fork 或基座候选。许可证仅作为事实写入推荐表供决策者知悉，**不参与评分、不作排除依据、
   不要求隔离策略、不写风险评级**（`lint_plan.py` 的 E10 会拒绝「因许可证排除/扣分」式措辞）。
   选型排序只看：场景匹配度、可复用性、数据与权重可得、维护活跃度，以及实测精度/速度/显存。

   唯一保留的硬约束是**数据合规**：客户实拍数据的脱敏、出域审批、标注外包保密、
   第三方数据集使用条款。它属于项目约束，**不属于开源许可证范畴**，不因第 8 条而放宽。

## 3. 工作流（七步，逐步产出门）

| 步 | 动作 | 产出 | 通过门 |
|---|---|---|---|
| S1 | 读需求，提取场景/用户/约束/交付形态 | 目标与范围草案 | 有至少 1 条可度量成功标准 |
| S2 | 定义问题与 I/O 契约、指标 | I/O 表 + 指标表 | 输入输出字段可写进代码接口 |
| S3 | 开源调研（见 `references/research-protocol.md`） | 检索矩阵 + 推荐清单 | `verify_repos.py` 全部 verified |
| S4 | 架构与算法选型（含对比与取舍） | 架构图 + 选型对比表 | 每个选择有数据前提与约束；**许可证不参与取舍** |
| S5 | 数据与训练策略 | 数据源表 + 训练配方 | 写清「数据不够怎么办」 |
| S6 | 工程落地：目录、uv、配置、测试 | 目录树 + 命令清单 | 与 `scaffold_project.py` 一致 |
| S7 | 路线图、风险、技术栈，自检 | 完整 9 节计划 | `lint_plan.py` 返回 0 |

S3 之前不要动笔写架构；S6 之前不要画过深的目录树（先定任务边界）。

## 4. 输出契约（9 节，顺序固定）

详表见 `references/output-template.md`，每节的必备要素与质量红线都在里面。

1. 项目概述与目标
2. 开源调研与借鉴方案
3. 系统架构与算法设计
4. 详细文件夹结构
5. 分阶段开发计划
6. 数据与模型训练策略
7. 测试、评估与部署建议
8. 风险与后续优化方向
9. 推荐技术栈与工具链

`lint_plan.py` 按这 9 个 H2 标题关键词校验，缺节或乱序直接判不合格。

## 5. 交付形态

| 场景 | 做法 |
|---|---|
| DSH / 支持计划的 harness 的 plan 模式 | 把计划填进计划通道，批准后按计划执行 |
| 普通对话 | 写 `<项目名>-实现计划.md` 到工作区，正文同时给摘要 |
| 需要 Word | 转 Markdown 后用 `pandoc-md2word` skill 转中文版式 docx |
| 项目已存在 | 先把生成的树与现有树 diff，只补缺，不覆盖 |

## 6. 自检门（未通过不得交付）

```powershell
# 用 uv 跑，不要依赖全局 python
$uv = "$env:LOCALAPPDATA\Programs\Python\Python314\Scripts\uv.exe"

# 1) 核验所有引用资源（GitHub/HF/Gitee/GitLab/ModelScope），产出 JSON 与 Markdown 表
& $uv run --no-project --python 3.12 python scripts\verify_repos.py owner/repo1 owner/repo2 --json repos.json

# 2) 计划合规性检查（9 节 + 目录 + 链接 + 占位符 + 验收列 + E9 位置无关 + E10 许可证不作门槛）
& $uv run --no-project --python 3.12 python scripts\lint_plan.py 实现计划.md --repos repos.json

# 3) 可选：生成项目骨架，确认目录与计划一致
& $uv run --no-project --python 3.12 python scripts\scaffold_project.py --target .\myproj --package mypkg --title "项目名"

# 4) 改完本 skill 后自检（语法/契约/脚手架/分发状态，一条命令）
& $uv run --no-project --python 3.12 python scripts\selftest.py
```

`lint_plan.py` 返回 0 才算通过；返回 1 时按打印的条目逐条修。
GitHub API 限流时 `verify_repos.py` 会自动降级抓仓库网页（状态 `verified-web`），
此时 stars/license 可能缺失，报告里注明即可。
核验 JSON 每条含 `host` 与 `key`（`host/owner/repo`），`lint_plan.py` 按 `key` 对齐；
旧版只有 `repo` 字段的 JSON 仍可用（回退按 GitHub 处理）。

## 7. 脚本与资源

| 路径 | 用途 |
|---|---|
| `scripts/verify_repos.py` | 多源资源核验（GitHub / Hugging Face / Gitee / GitLab / ModelScope），输出 Markdown 表 + JSON（stars/license/pushed_at/archived/host/key） |
| `scripts/scaffold_project.py` | 按规范生成项目骨架（src layout + uv + 测试 + CI + **位置无关基础设施**：`core/paths.py`、`scripts/preflight.py`、`tests/unit/test_no_host_paths.py`） |
| `scripts/lint_plan.py` | 计划文档合规检查（9 节/目录/链接/占位符/验收列/**E9 位置无关**/**E10 许可证不作门槛**） |
| `scripts/sync_skill.py` | 把本 skill 分发到本机 7 个 harness（6 处硬链接 + 1 处 junction），含 `--verify` |
| `scripts/selftest.py` | 自检套件：语法 / frontmatter / lint 正反例 / 多源归一 / 脚手架 / 分发状态 |
| `scripts/edit_inplace.py` | 原地改写文件并校验 inode（`--replace` / `--append` / `--prepend` / `--from-file`），防止硬链接被打断 |
| `references/output-template.md` | 9 节模板与质量红线 |
| `references/research-protocol.md` | 检索渠道、关键词、核验字段、评分 rubric（无许可证维度）、许可证记录规则 |
| `references/folder-conventions.md` | 目录规范、包结构、命名、禁止目录、pyproject 基线 |
| `references/uv-workflow.md` | uv 命令、依赖分组、本机镜像与 Windows 注意事项 |
| `references/install-and-distribution.md` | 本机各 harness 的 skills 路径与分发/校验方法 |
| `assets/project-template/` | 项目骨架模板（pyproject/Makefile/justfile/CI/AGENTS.md 等） |
| `assets/examples/plan-example.md` | 最小合格计划样例（可作 lint 回归基准） |

## 8. 反模式（见到就改）

- 推荐清单里出现没核验过的链接，或「相关项目还有」后面不写名字。
- 成功标准只有 mAP/mIoU，没有业务指标（误报率、响应时延、人工复核成本）。
- 目录树里出现 `utils/`、`misc/`、`temp/`、`test2/`、`new/`。
- 用 `pip install` 写命令，或同时给 conda 与 uv 两套环境说明。
- 里程碑没有验收标准，只有「完成开发」。
- 数据一节只有「收集数据、标注数据」，没有来源、规模、许可、划分。
- 风险一节写「可能过拟合」这类无缓解措施的套话。
- 计划里出现 `D:\...`、`/home/...` 这类宿主绝对路径——换盘即失效；`lint_plan.py` 的 E9 会拒绝。
- 只说「用相对路径」，却不给解析入口（`paths.py` / `PROJ` / `external()`），执行者无从落地。
- 把 `.venv`、`outputs/` 当成可随项目复制的产物：前者换位置必坏，后者若禁止重跑模型则不可再生。
- **因许可证（AGPL/GPL/无 license）排除效果更好的候选，或给它扣分、要求隔离部署**——E10 会拒绝。
- **给许可证打「高/中/低风险」评级**：只写 SPDX 事实，风险判断由项目负责人做，不进选型表。
- **推荐表只有许可证结论，没有实测精度/速度/显存与数据前提**：排序依据必须是效果。
- 把客户数据合规（脱敏、出域）和开源许可证混为一谈：前者照旧执行，后者不设门槛。

## 9. 本机路径

| 用途 | 路径 |
|---|---|
| 真源 | `D:\SharedSkills\project-implementation-plan\` |
| 分发 | **6 处硬链接**（Antigravity / Claude Code / Codex / ZCode / Qoder CN / WorkBuddy）+ **1 处 junction**（`~/.agents/skills`，DSH 读取），共 7 个 harness；`SKILL.md` 的 LinkCount 应为 7 |
| uv | `%LOCALAPPDATA%\Programs\Python\Python314\Scripts\uv.exe` |
| 分发命令 | `uv run --no-project --python 3.12 python scripts\sync_skill.py --name project-implementation-plan` |

维护纪律：改真源文件必须**原地编辑**，重建文件会打断硬链接。实测 `write`/`edit` 类工具
用原子 rename 会断链，改用 `scripts/edit_inplace.py --replace/--append`（写入后校验 inode 未变）。
详见 `references/install-and-distribution.md`。
