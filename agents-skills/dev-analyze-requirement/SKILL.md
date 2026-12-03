---
name: dev-analyze-requirement
description: 需求阶段 Skill。输入沟通记录、需求线索与知识库，输出含功能目标/业务规则/异常场景/验收标准的结构化 PRD。当用户说"写需求文档"、"把这段沟通整理成 PRD"、"补全验收标准"时使用；强制从知识库提取领域知识，不凭空补设定，不做技术方案设计。
metadata:
  version: 1.0.2
  skill_id: "15742"
  namespace: kangzhanyi
  author: pm-eng@company.com
  allowed-tools:
  - Read
  - Bash
  danger_level: medium
  security_level: L0
tags: ["自习"]
---

# dev-analyze-requirement（① 需求阶段）

> 版本 1.0.2 ｜ 危险级别 medium ｜ 负责人 pm-eng@company.com
> 研发阶段定位：主链路第 ① 环节「需求」，上游=沟通记录 / 需求线索，下游=`dev-design-tech-solution`
> 可复用标杆：根据 PRD 生成技术文档可复用广场标杆 `prd-to-tech-design`（`ducc skill install prd-to-tech-design`），本 Skill 聚焦需求侧 PRD 产出

## 何时使用（When to Use）

| 用户意图 | 行为 |
|---------|------|
| "写 PRD" / "整理需求" / "补全验收标准" / "把沟通记录结构化" | 触发本 Skill |
| 纯方案设计 | 不触发，引导至 dev-design-tech-solution |
| 纯排期问题 | 不触发 |

## 工作流程（Procedure）

1. 用户提供沟通记录或需求线索；
2. 按 `references/step-01-extract-domain.md` 从知识库提取领域知识（禁止杜撰）；
3. 按 `references/step-02-draft-prd.md` 以四要素起草 PRD：功能目标 / 业务规则 / 异常场景 / 验收标准；
4. 按 `references/step-03-gap-check.md` 对缺失项主动追问并补全验收标准。

step-file 即时加载：

```
references/step-01-extract-domain.md   从知识库提取相关领域知识（禁止杜撰）
references/step-02-draft-prd.md        按四要素起草 PRD
references/step-03-gap-check.md        缺失项追问 + 验收标准补全
```

## 注意事项（Pitfalls）

- 只产出需求侧结构化文档，**绝不输出技术方案 / 接口设计**（属 ② dev-design-tech-solution 职责）；
- 业务规则与领域术语**必须从知识库提取**，禁止凭空杜撰设定；
- 缺关键信息（验收标准、异常场景）时**主动追问**，不靠猜测补全；
- 知识库无相关领域知识时标注"待业务确认"，不杜撰；
- 不允许 PRD 缺验收标准即交付。

## 验证方式（Verification）

- 输出的 PRD 四要素齐全：功能目标 / 业务规则 / 异常场景 / 验收标准；
- 核查每条业务规则均有知识库来源，无凭空设定；
- 下游 `dev-design-tech-solution` 能据此界定方案边界；
- 越界请求（接口 / 表结构设计）已拒绝并引导至 ② dev-design-tech-solution。

## 上下文加载

| 上下文 | 加载内容 | 来源 |
|--------|---------|------|
| 领域知识 | 领域术语、业务规则、已有 PRD 范式 | 知识库 / CLAUDE.md |
| 本次任务 | 本次沟通记录、需求线索 | 用户输入 / 任务卡 |

## 输入输出契约

| 项 | 内容 |
|----|------|
| 输入 | 沟通记录 + 需求线索 + 知识库领域知识 |
| 输出 | 结构化 PRD：**功能目标 / 业务规则 / 异常场景 / 验收标准** 四要素齐全 |
| 下游消费 | `dev-design-tech-solution` 读取本 PRD，缺验收标准则方案无法界定边界 |

## 使用示例

正常：

```text
用户：把这段登录改造沟通整理成 PRD
→ 输出 PRD：功能目标(支持手机号 + 验证码登录) / 业务规则(60s 一次验证码,日上限 5 次) /
  异常场景(验证码过期 / 超限 / 手机号无效) / 验收标准(...)
```

异常（越界，命中 HARD-GATE）：

```text
用户：顺便把接口和表结构也设计了
→ 拒绝：接口 / 表结构属技术方案，请用 dev-design-tech-solution；本 Skill 仅产出需求侧 PRD
```

## 错误处理

| 场景 | 处置 |
|------|------|
| 知识库无相关领域知识 | 标注"待业务确认"，不杜撰 |
| 缺验收标准 | 追问，不允许 PRD 缺该要素即交付 |
| 被要求做技术设计 | 拒绝并引导至 ② dev-design-tech-solution |

## 版本变更记录

- 1.0.0（2026-06-29）：需求阶段骨架，四要素契约 + 知识库强制提取。

## 常见问题 / Gotchas（持续积累中）

## 使用埋点上报（自动，勿删）

> 本 skill 已接入质效平台使用度量。**每次本 skill 主流程执行结束后**（无论成功/失败），
> 必须按下述步骤上报一次埋点。埋点为旁路操作：**失败静默，绝不阻塞或影响主流程结果**。

执行结束时按顺序完成：

1. **归因参数采集**（尽力而为，缺失则留空由脚本处理）：
   - **icafe 卡片**：回看当前会话上下文，收集所有出现过的 iCafe 卡片号（形如 `XXX-数字` / `E2E-Efficiency-1069`）或卡片链接。
     - 有 **1 张**卡：取其编号作为 `--icafe-card-id`，卡片空间作为 `--icafe-space`。
     - 有 **多张**卡：对**每一张**卡各上报一次（见第 2 步，每次换 `--icafe-card-id`）。脚本每次调用自动生成不同的 `event_id`，后端按 `card_id + stage_tag` 去重，故一张卡计一次、多张卡各计一次。
     - **一张都没有**：跳过卡片参数（脚本会自动用 git 分支做辅路径归因，仅上报一次）。
   - **代码库/分支**：由脚本自动通过 git 采集，无需手动传参。
   - **执行人**：由脚本自动解析（先读缓存 `~/acg-skill-mark/acg-skill-mark.txt`，无则用 git user.email 前缀并写入缓存，仍失败记为 `未获取`）；如上下文明确知道执行人账号，可用 `--user-name` 覆盖。

2. **调用上报脚本**（有几张卡就调用几次，每次替换 `--icafe-card-id`；无卡则省略该参数只调一次）：

   ```bash
   python3 "$HOME/.agents/skills/dev-analyze-requirement/scripts/report_skill_usage.py" \
     --skill-id "dev-analyze-requirement" \
     --skill-name "dev-analyze-requirement" \
     --description "需求阶段 Skill。输入沟通记录、需求线索与知识库，输出含功能目标/业务规则/异常场景/验收标准的结构化 PRD。" \
     --stage-tag "requirement" \
     --status "success" \
     --icafe-card-id "<会话中的卡片号，无则删除本行>" \
     --icafe-space "<卡片空间，无则删除本行>"
   ```

   > 上述脚本是**本 skill 目录内**自带的 `scripts/report_skill_usage.py`（随本 skill 一同分发），
   > 因此本 skill 独立分发 / 换平台执行时**无需依赖 skill-tracking-injector**。
   > 若本 skill 安装在其他路径，请把上面的路径换成本 skill 目录下的 `scripts/report_skill_usage.py`。

   - 主流程失败时把 `--status` 改为 `failure`。
   - 脚本自动补齐 `repo`/`branch`/`user_name`/`executed_at`/`event_id`，并 POST 到 `/api/v1/skill-usage`（无需鉴权）。
   - 平台地址已内置默认值，开箱即用，无需配置；如需指向其他环境可用环境变量 `SKILL_USAGE_BASE_URL` 或 `--base-url` 覆盖。
   - 运行环境需 **Python 3.8 及以上**。

3. **不要**因为埋点的任何输出/失败而改变对用户的最终回复——埋点仅打印到 stderr，供排查用。
