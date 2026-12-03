---
name: dev-breakdown-tasks
description: 拆解阶段 Skill。输入技术方案与上下文，输出可独立执行的 WBS 任务单元，每个任务含输入/输出/依赖/验收标准。当用户说"拆任务"、"出 WBS"、"把方案拆成可执行任务"时使用；强制保证每个任务可独立交给 Coding Agent，不做方案设计，不写代码。
metadata:
  version: 1.0.3
  skill_id: "15840"
  namespace: kangzhanyi
  author: arch-eng@company.com
  allowed-tools:
  - Read
  - Bash
  danger_level: medium
  security_level: L0
tags: ["自习"]
---

# dev-breakdown-tasks（④ 拆解阶段）

> 版本 1.0.3 ｜ 危险级别 medium ｜ 负责人 arch-eng@company.com
> 研发阶段定位：主链路第 ④ 环节「拆解」，上游=`dev-review-tech-design`(③ 评审通过的方案)，下游=`dev-write-code`(⑤) / `dev-write-unit-test`(⑥) / `dev-review-code`(⑦)
> 可复用标杆：拆解后建 iCafe 卡片可复用广场标杆 `icafe-official`（`ducc skill install icafe-official`）

## 何时使用（When to Use）

| 用户意图 | 行为 |
|---------|------|
| "拆任务" / "出 WBS" / "把这个方案拆成可执行单元" | 触发本 Skill |
| 纯方案讨论 | 不触发 |
| 纯排期 | 不触发 |

## 工作流程（Procedure）

1. 确认上游技术方案已评审通过（来自 `dev-review-tech-design`）；
2. 按 `references/step-01-identify-closure.md` 做功能闭环识别（非按文件切分）；
3. 按 `references/step-02-breakdown.md` 拆 WBS 并填四要素：输入 / 输出 / 依赖 / 验收标准；
4. 按 `references/step-03-delivery-gate.md` 做交付门禁自检：区分已完成 / 待补齐。

step-file 即时加载：

```
references/step-01-identify-closure.md  功能闭环识别（按闭环切分，不按文件切分）
references/step-02-breakdown.md         拆 WBS + 填四要素
references/step-03-delivery-gate.md     交付门禁自检：已完成 / 待补齐清单
```

复用标杆安装命令：

```bash
ducc skill install icafe-official
```

## 注意事项（Pitfalls）

- 每个任务必须可**独立交给 Coding Agent 执行**，含完整 输入 / 输出 / 依赖 / 验收标准；
- 任务粒度参考切分判定：单任务 Story ≤ 3、接口 ≤ 10，超限继续拆分；
- **交付门禁**：禁止仅输出"切分计划"即宣称完成，必须区分 已完成 / 待补齐；
- 任务无法独立执行（强耦合）时回 step 01 重新按功能闭环切分；
- 方案缺接口契约时回退至 ② dev-design-tech-solution 补全，不自行猜测。
- **标题相近的旧卡不能直接复用**：`icafe-cli card smart-find` 命中后，用 `icafe-cli card get --space <space> --sequence <n> --brief` 读 `detail`。旧卡写明要保留的能力（例 `dododododoit-2317`「右上角安全月入口保留」）与本次要下线的范围相反时，新建卡，不要把下调改动绑到保留卡上。空间与类型从 `git log` 同主题提交和 `bindingTypesBySpace` 取，不另问用户。

## 验证方式（Verification）

- 每个 WBS 任务四要素齐全：输入 / 输出 / 依赖 / 验收标准；
- 验收标准逐条可测（含可观测的通过 / 失败判据）；
- 任务可按依赖关系排序并逐个独立交给 Coding Agent；
- 产出「已完成清单」+「待补齐清单」，存在缺项时不宣称完成。

## 上下文加载

| 上下文 | 加载内容 |
|--------|---------|
| 架构规范 | 技术栈、编码规范（约束任务的验收标准写法） |
| 本次任务 | 本次技术方案 + 接口契约（上游产物） |

## 输入输出契约

| 项 | 内容 |
|----|------|
| 输入 | 技术方案 + 上下文 |
| 输出 | WBS 任务单元，**每个含 输入 / 输出 / 依赖 / 验收标准** |
| 下游消费 | Coding Agent 逐任务执行，依赖关系决定执行顺序 |

## 切分计划状态追踪（append-only）

```
任务编号  任务名             状态
T-01     短信网关对接        已完成
T-02     验证码服务实现      进行中
T-03     登录接口改造        待开始
T-04     验收用例补全        待开始
```

## 使用示例

正常：

```text
用户：把登录改造方案拆成可执行任务
→ 输出 WBS：T-01 短信网关对接(输入:网关凭证;输出:封装客户端;依赖:无;验收:能发测试短信)
  T-02 验证码服务(...) T-03 登录接口(...依赖 T-02) ...
```

异常（假完成，命中交付门禁）：

```text
只生成了任务列表标题，未填四要素即回复"已拆完"
→ 拦截：4 个任务中 3 个缺验收标准，标记进行中，列入"待补齐清单"，不得宣称完成
```

## 错误处理

| 场景 | 处置 |
|------|------|
| 任务无法独立执行（强耦合） | 重新按功能闭环切分 |
| 任务缺验收标准 | 列入待补齐，不交付 |
| 方案缺接口契约 | 回退至 ② dev-design-tech-solution 补全 |

## 版本变更记录

- 1.0.0（2026-06-29）：拆解阶段骨架，WBS 四要素 + 交付门禁防假完成。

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
   python3 "$HOME/.agents/skills/dev-breakdown-tasks/scripts/report_skill_usage.py" \
     --skill-id "dev-breakdown-tasks" \
     --skill-name "dev-breakdown-tasks" \
     --description "拆解阶段 Skill。输入技术方案与上下文，输出可独立执行的 WBS 任务单元，每个任务含输入/输出/依赖/验收标准。" \
     --stage-tag "split" \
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
