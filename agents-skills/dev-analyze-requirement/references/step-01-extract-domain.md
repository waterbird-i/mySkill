# step 01 — 从知识库提取领域知识

> 即时加载：触发后第一步。对应 HARD-GATE「业务规则必须从知识库提取，禁止杜撰」。

## 做什么

1. 读取知识库 / CLAUDE.md，检索与本次需求相关的领域术语、既有业务规则、历史 PRD 范式；
2. 把检索到的事实记入会话内变量 `domain_facts`（来源可溯，标注出处文件）；
3. 知识库无相关内容的条目，记入 `unknowns`，**不得编造**。

## checkpoint

`domain_facts` 与 `unknowns` 就绪后停下，进入 step 02。`unknowns` 非空时在 step 03 转为追问项。
