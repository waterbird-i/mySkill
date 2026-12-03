---
name: dev-design-tech-solution
description: 方案阶段 Skill。输入 PRD、架构文档与项目上下文，输出技术方案/接口契约/数据变更/风险点。当用户说"写技术方案"、"设计接口"、"出技术设计文档"时使用；执行时强制加载架构与技术规范确保不偏离整体架构，不做需求定义，不写业务代码。
metadata:
  version: 1.0.2
  skill_id: "15808"
  namespace: kangzhanyi
  author: arch-eng@company.com
  allowed-tools:
  - Read
  - Bash
  danger_level: medium
  security_level: L0
tags: ["自习"]
---

# dev-design-tech-solution（② 方案阶段）

> 版本 1.0.2 ｜ 危险级别 medium ｜ 负责人 arch-eng@company.com
> 研发阶段定位：主链路第 ② 环节「方案」，上游=`dev-analyze-requirement`(①)，下游=`dev-review-tech-design`(③ 方案评审)
> 可复用标杆：端到端方案规划可复用广场标杆 `tech-design-planner-e2e`（`ducc skill install tech-design-planner-e2e`），由 PRD 直出技术设计可复用 `prd-to-tech-design`（`ducc skill install prd-to-tech-design`）

## 何时使用（When to Use）

| 用户意图 | 行为 |
|---------|------|
| "写技术方案" / "设计接口契约" / "出技术设计" / "这个需求怎么实现" | 触发本 Skill |
| 纯需求整理 | 不触发，引导至 dev-analyze-requirement |
| 纯编码 | 不触发，引导至 dev-write-code |

## 工作流程（Procedure）

1. 确认上游 PRD 已就绪（来自 `dev-analyze-requirement`）；
2. 按 `references/step-01-load-arch.md` 加载架构规范与项目上下文，记录 `arch_constraints`；
3. 按 `references/step-02-design.md` 输出技术方案 / 接口契约 / 数据变更 / 风险点；
4. 按 `references/step-03-risk-review.md` 做风险与架构一致性自检，输出最终方案。

step-file 即时加载：

```
references/step-01-load-arch.md    加载架构 / 规范 / ADR，校验方案约束
references/step-02-design.md       按 PRD 出方案 + 接口契约 + 数据变更
references/step-03-risk-review.md  风险点识别 + 架构一致性自检
```

复用标杆安装命令：

```bash
ducc skill install tech-design-planner-e2e
ducc skill install prd-to-tech-design
```

## 注意事项（Pitfalls）

- **必须加载架构上下文**（系统架构 + 技术栈 + 编码规范 + 核心 ADR），方案不得偏离项目整体架构；
- 只产出**方案与接口契约**，不写业务实现代码；
- 接口契约必须含：路径 / 方法 / 入参 / 出参 / 错误码，供下游 `dev-breakdown-tasks` 直接拆解；
- 无 PRD 输入时要求先经 ① dev-analyze-requirement，不凭空设计；
- 方案与架构冲突时标注冲突项并引导走 ADR，不静默放行；
- 被要求写实现代码时拒绝，引导至 ⑤ `dev-write-code`。

## 验证方式（Verification）

- 四项产物齐全：技术方案 / 接口契约 / 数据变更 / 风险点；
- 每个接口契约含 路径 / 方法 / 入参 / 出参 / 错误码，错误码对齐全局错误码约定；
- 每个设计决策已与 `arch_constraints` 比对，`conflicts` 为空或已转 ADR 建议；
- 风险点逐条给出缓解措施（限流 / 降级 / 回滚）。

## 上下文加载

| 上下文 | 加载内容 | 来源 |
|--------|---------|------|
| 架构规范 | 系统架构、技术栈、编码规范、核心 ADR、领域术语 | CLAUDE.md / .claude/rules/ / 知识库 |
| 本次任务 | 本次 PRD（上游产物） | `dev-analyze-requirement` 输出 |

## 输入输出契约

| 项 | 内容 |
|----|------|
| 输入 | PRD + 架构文档 + 项目上下文 |
| 输出 | **技术方案 / 接口契约 / 数据变更 / 风险点** |
| 下游消费 | `dev-review-tech-design`(③) 据此评审，评审通过后交 `dev-breakdown-tasks`(④) 拆 WBS；接口契约不全则任务无法独立交付 |

## 使用示例

正常：

```text
用户：根据这份登录改造 PRD 写技术方案
→ 加载架构(鉴权用 JWT / SQLAlchemy 2.0 / DDD 分层) → 输出：
  方案(短信网关对接 + 验证码服务) / 接口契约(POST /api/auth/sms-code ...) /
  数据变更(新增 sms_code_log 表) / 风险点(网关限流 / 验证码爆破)
```

异常（架构偏离，命中 HARD-GATE）：

```text
方案里直接引入新 ORM 框架，与既有 SQLAlchemy 2.0 架构冲突
→ 拦截并标注"与架构约束冲突，需走 ADR 评审后再定"，不直接产出
```

## 错误处理

| 场景 | 处置 |
|------|------|
| 无 PRD 输入 | 要求先经 ① dev-analyze-requirement，不凭空设计 |
| 方案与架构冲突 | 标注冲突项，引导走 ADR，不静默放行 |
| 被要求写实现代码 | 拒绝，引导至 ⑤ `dev-write-code` 编码阶段 |

## 版本变更记录

- 1.0.0（2026-06-29）：方案阶段骨架，强制架构加载 + 接口契约四要素。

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
   python3 "$HOME/.agents/skills/dev-design-tech-solution/scripts/report_skill_usage.py" \
     --skill-id "dev-design-tech-solution" \
     --skill-name "dev-design-tech-solution" \
     --description "方案阶段 Skill。输入 PRD、架构文档与项目上下文，输出技术方案/接口契约/数据变更/风险点。" \
     --stage-tag "plan" \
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
