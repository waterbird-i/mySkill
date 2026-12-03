# step 01 — 加载架构上下文并校验约束

> 即时加载：触发后第一步。对应 HARD-GATE「必须加载架构上下文，方案不得偏离整体架构」。

## 做什么

1. 加载架构上下文：系统架构、技术栈、编码规范、核心 ADR、领域术语（来源 CLAUDE.md / .claude/rules/ / 知识库）；
2. 加载本次 PRD（上游 dev-analyze-requirement 产物）；
3. 把架构硬约束记入 `arch_constraints`（如"鉴权统一 JWT""ORM 统一 SQLAlchemy 2.0""DDD 分层"）。

## checkpoint

`arch_constraints` 与 PRD 就绪后停下，进入 step 02。无 PRD 输入 → 中止并要求先经 dev-analyze-requirement。
