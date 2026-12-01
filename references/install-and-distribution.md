# 安装与分发：一份真源，七个 harness 共享

本机 7 个 agent 工具都能读 skills，但各自的根目录不同。做法：**真源放一处，其余用硬链接
（同卷）或目录 junction（跨卷）接入**，改一处即全部生效。

## 1. 本机实测事实

用户可见路径 → 真实物理路径（`~` = `C:\Users\xiongjiabing`）：

| Harness | 用户可见 skills 根 | 物理路径 | 接入方式 |
|---|---|---|---|
| Antigravity | `~/.gemini/config/skills` | `D:\AppData\dotdirs\.gemini\config\skills` | 硬链接 |
| Claude Code | `~/.claude/skills`（junction） | `D:\AppData\dotdirs\.claude\skills` | 硬链接 |
| Codex | `~/.codex/skills`（junction） | `D:\CodexData\.codex\skills` | 硬链接 |
| ZCode | `~/.zcode/skills`（junction） | `D:\ZCodeData\.zcode\skills` | 硬链接 |
| Qoder CN | `~/.qoder-cn/skills`（junction） | `D:\QoderData\dot-qoder-cn\skills` | 硬链接 |
| WorkBuddy | `~/.workbuddy-ai/skills`（junction） | `D:\WorkBuddyData\.workbuddy-ai\skills` | 硬链接 |
| DSH（含 Desktop 与 Web） | `~/.agents/skills`（真实目录，在 C 盘） | `C:\Users\xiongjiabing\.agents\skills` | 目录 junction |

真源：`D:\SharedSkills\<skill-name>\`。

约束：

- 硬链接不能跨卷，所以 6 个 D 盘目标用硬链接；`.agents` 在 C 盘，只能建 junction
  （`New-Item -ItemType Junction` 不需要管理员权限）。
- 每个内容文件链接后的 `fsutil hardlink list` 应列出 **7 条**路径（真源 + 6 个 D 盘副本，
  junction 不计入，因为它指向同一文件）。
- Antigravity 的全局 customization root 为 `~/.gemini/config/`，技能路径为
  `skills/<name>/SKILL.md`；本机该 `skills/` 目录由分发脚本创建。

## 2. 各 harness 的发现规则（决定放哪里）

**DSH**（读 `dsh-skill-filesystem` 的 README）：

| 优先级 | 来源 | 路径 |
|---|---|---|
| 100 | project-dsh | `<项目根>/.dsh/skills` |
| 200 | project-agents | `<项目根>/.agents/skills` |
| 300 | custom | 配置项 `customSkillDirs` |
| 400 | user-dsh | `~/.dsh/skills`（`$DSH_HOME/skills`） |
| 500 | user-agents | `~/.agents/skills`（`$DSH_AGENTS_HOME/skills`） |

- 只认**一层**：`<root>/<name>/SKILL.md` 或 `<root>/<name>.md`；嵌套的 `**/SKILL.md` 不发现。
- frontmatter 必填 `name`（kebab-case）与 `description`；可选 `whenToUse`、`metadata`、
  `disable-model-invocation`、`user-invocable`（布尔值严格解析，写错整个 skill 被丢弃）。
- 根目录被 watch，新增/改名/删除下一轮即生效，无需重启（编辑正文也不需重启）。
- 支持目录符号链接（junction 视同普通目录）。

**Antigravity**（读内置 `agy-customizations` 指南）：

- 全局 customization root：`~/.gemini/config/`，技能为 `skills/<name>/SKILL.md`。
- 工作区 customization root：项目根 `.agents/`（兼容 `.agent/`、`_agents/`、`_agent/`）。
- 必填 `name` 与 `description`；推荐渐进披露：`SKILL.md` 保持简洁，详细内容放 `references/`。
- 优先级：工作区项目 > 声明配置 > 全局发现 > 内置。
- 不要用旧式 `~/.gemini/antigravity/skills`，也不要假设 Antigravity 自动读 `~/.agents/skills`。

**Codex**：`~/.codex/skills/<name>/SKILL.md`；frontmatter 只允许
`name` / `description` / `license` / `allowed-tools` / `metadata`，多写键会被校验器拒绝；
`description` ≤1024 字符且不能含 `<` `>`。校验器：`~/.codex/skills/.system/skill-creator/scripts/quick_validate.py`。

**Claude Code**：`~/.claude/skills/<name>/SKILL.md`。

**ZCode / WorkBuddy**：同布局 `<root>/<name>/SKILL.md`。

**Qoder CN**：`~/.qoder-cn/skills`，安装包内含 `SKILL.md` 扫描逻辑；另有 plugins 机制。
Qoder 可能需要重启后重新扫描。

## 3. 标准分发命令

用 `documentation-standard` 自带的跨 Harness 安装器（只用标准库）：

```bash
UV="$LOCALAPPDATA/Programs/Python/Python314/Scripts/uv.exe"
INST="D:/SharedSkills/documentation-standard/scripts/install_skill.py"
ALL="antigravity,workbuddy,qoder,claude,codex,zcode,dsh"

# 分发任意 skill 到全部 7 个 Harness（幂等；已是同一文件则跳过）
"$UV" run --no-project --python 3.12 python "$INST" --targets $ALL --shared-root "D:/SharedSkills/<skill>"

# 只校验不写入
"$UV" run --no-project --python 3.12 python "$INST" --targets $ALL --shared-root "D:/SharedSkills/<skill>" --verify

# 撤销（只删副本/链接，不动真源）
"$UV" run --no-project --python 3.12 python "$INST" --targets $ALL --shared-root "D:/SharedSkills/<skill>" --remove

# 预演（不落盘）
"$UV" run --no-project --python 3.12 python "$INST" --targets $ALL --shared-root "D:/SharedSkills/<skill>" --dry-run
```

本 skill 自带的 `sync_skill.py` 同样覆盖 7 个目标，可互换使用：

```bash
"$UV" run --no-project --python 3.12 python D:/SharedSkills/project-implementation-plan/scripts/sync_skill.py \
    --name project-implementation-plan
"$UV" run --no-project --python 3.12 python D:/SharedSkills/project-implementation-plan/scripts/sync_skill.py \
    --name project-implementation-plan --verify
```

两个脚本都支持 `--targets` 选择子集。若目标已是链接或内容不同，脚本报错而不静默覆盖。

PowerShell 等价手工命令（单个 harness）：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills\my-skill"
New-Item -ItemType HardLink -Path "$env:USERPROFILE\.codex\skills\my-skill\SKILL.md" `
  -Target "D:\SharedSkills\my-skill\SKILL.md"
New-Item -ItemType Junction -Path "$env:USERPROFILE\.agents\skills\my-skill" `
  -Target "D:\SharedSkills\my-skill"
```

注意：用脚本而不是手写 `New-Item`，因为一个 skill 通常有多个文件（references/、
scripts/、assets/），逐个手建容易漏。

## 4. 维护纪律（重要）

1. **必须原地编辑**真源文件。⚠️ 已实测：多数 agent 的 `write`/`edit` 工具
   用「临时文件 + 原子 rename」提交，**会换掉 inode 并打断硬链接**（链接数 2→1，
   副本内容停在旧版）。推荐用 `scripts/edit_inplace.py`，或 PowerShell
   `Set-Content`（不经编辑器「另存为」）。
2. 改完必校验：

```powershell
fsutil hardlink list "D:\SharedSkills\<skill>\SKILL.md"   # 应为 7 条
Get-FileHash "D:\SharedSkills\<skill>\SKILL.md"
Get-FileHash "C:\Users\xiongjiabing\.codex\skills\<skill>\SKILL.md"   # 哈希一致
```

3. 新增文件后**重新跑一次 sync**（新文件需要各自建链接），`--verify` 会报告缺链。
4. `.agents` 目录若被误删成真实空目录，重跑 sync 会重建 junction。
5. 若链接已被打断（`--verify` 报内容不符）：删掉该 harness 的副本目录，重跑 sync
   重建硬链接即可，真源内容不受影响。

### 原地编辑脚本

```bash
UV="$LOCALAPPDATA/Programs/Python/Python314/Scripts/uv.exe"
SKILL=D:/SharedSkills/project-implementation-plan

# 查看 inode 与链接数（links>1 表示存在硬链接副本）
"$UV" run --no-project --python 3.12 python "$SKILL/scripts/edit_inplace.py" "$SKILL/SKILL.md" --check

# 整体替换内容（大段改写时用它，避免逐段匹配失手）
"$UV" run --no-project --python 3.12 python "$SKILL/scripts/edit_inplace.py" "$SKILL/SKILL.md" --from-file new.md
```

脚本写入后校验 `st_ino` 未变，变了直接报错退出，不会静默断链。

## 5. 排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 某 harness 列表里没有新 skill | 该工具需重启重扫 / 根目录不同 | 重启该工具；`--verify` 确认链接在目标根下 |
| `fsutil hardlink list` 只有 1 条 | 有人用重建方式保存过文件 | 从存活副本复制内容过来，删掉孤立文件后重跑 sync |
| junction 创建失败 | 目标已存在且非空 | 先移动到备份目录再重建；脚本不会覆盖非空目录 |
| DSH catalog 不出现 | frontmatter 非法（name 非 kebab、缺 description） | 用 quick_validate 跑一遍；DSH 只在日志里 warning |
| 编辑后其他工具没变 | 编辑器换成了「原子替换」保存 | 改用原地写入，或编辑后重跑 sync 重建链接 |
| Codex 校验报 unexpected key | 写了 `description_zh` 等扩展键 | 扩展信息写 `metadata:` 下 |
| Codex 校验报 mapping values not allowed | description 里含未加引号的 `Trigger: "..."` | 用 `>-` 折叠块，冒号后的值不要以引号开头；改写后重跑 quick_validate |
| `--verify` 报「内容不符」 | 某处被独立修改过 | 用真源内容覆盖该副本后重跑 sync |
