---
name: coop-round-end-grace-window
description: Use when a co-op round ends and late or duplicate player actions surface an error instead of being dropped.
tags: ["multiplayer", "state-machine", "coop", "animation", "qa", "自习"]
---

# 合作回合收尾：用本地宽限窗吸收「还在路上」的操作

当一个回合制合作游戏因为「双方同时达成条件」而结束，用户的手指往往还在动作中间——重复点提交、点撤回时对方刚好写出了同一个词。这些消息在结算之后才到达状态机，默认会弹出「当前没有进行中的对局」这类错误条。本技能的做法是**在游戏自己的时序里加一段宽限窗**（先放动画、再结算），宽限窗内的晚到操作被状态机按「已结算」静默丢弃。它**不**改共享 SDK 的既有语义（那会打破别的游戏的终局拒绝测试），也**不**负责帧预算（那是 `ws-relay-message-frame-budget`）、不负责脚本客人本身的搭建（那是 `local-multiplayer-board-browser-verify`）。

## When to Use

- 触发语：「决胜那轮连点两次提交换出现红条」「撤回的时候对方正好写出同一个词，报当前没有进行中的对局」「终局之后还在刷错误提示」。
- 现场特征：合作/对阵游戏有 `phase write → reveal → met/over` 状态机；视图在 `apps/guest-web`，规则在 `games/<game>/src/rules.ts`，共享层在 `packages/sdk`、`packages/ui/src/RoomScreen.tsx`。
- Don't use for：单机游戏；只是动画时长调优；共享协议本身要加字段（那次改动只需在 `packages/protocol/src/index.ts` 的结果类型加可选字段 `coop`，`RoomScreen` 看到它显示「一起通关！」，其他游戏不设该字段则显示不变）。

## Procedure

1. 先用浏览器在同一 tick 里连点两次「写好了」，**分两段时间采样**，别只截一张图：
   - ~150 ms：错误条 / `[role=alert]` 文本是否已出现，`banner` 是否已出现。
   - ~2450 ms：`banner` 是否出现。
   本次实测的四元组是 `bannerAt150ms: false`、`bannerAt2450ms: true`、`errorsAt150ms: []`、`errorsLater: []`——先拿到这个基线，才知道红条是「时序」还是「状态机」问题。
2. **不要**先动共享 SDK。第一次的修法是让对局结束后的操作在 SDK 里静默丢掉，结果打破了既有的「终局后落子被拒」测试（别的游戏依赖这个拒绝），只能撤回。
3. 把宽容度放进新游戏自己的时序：相遇/达成条件后先停 1.5 秒播相遇动画，**再**结束对局；这 1.5 秒内到达的重复提交和撤回由房间状态机按「已结算」静默丢弃，不产生错误条。
4. 把规则写成两条可跑的单测（放 `games/<game>/test/rules.test.ts`，套用本仓库既有命名风格）：
   - 「经过 HostRoom：相遇那一刻还在路上的重复提交和撤回不报错，放完动画再结算」
   - 「亮出前可以撤回重写；晚到的上一轮操作被静默丢掉」
5. 单文件先跑：`node --test games/same-word/test/*.test.ts`（本次 9 条全过）。
6. 再跑四道门禁，全部要绿：`pnpm -s typecheck`、`pnpm -s test`（本次 76 条）、`pnpm -s test:e2e`（本次 6 条）、`pnpm -s build`。
7. 端到端复验：`pkill -f "node bot.ts 8790"` 停掉上一局的脚本客人，再 `cd "$PI_SCRATCH_DIR" && node bot.ts 8790 <ROOM> '大海,蓝天,天空' > bot.log 2>&1` 后台起新客人；`bot.log` 末行应为 `bot over {"coop":true}`，浏览器 `console` 应为 `messages: []`。

## Pitfalls

- **`pnpm test` 全绿不等于红条消失。** 红条只在真实双击/撤回竞态里出现，必须用浏览器 evaluate 在同一 tick 连点两次，且分 150 ms / 2450 ms 两段采样；只跑单测会漏。
- **改共享 SDK 让操作静默丢弃会打破别的游戏。** 既有测试「终局后落子被拒」断言终局操作被拒，改完就红；正确位置是新游戏自己的 1.5 秒宽限窗，而不是共享层。
- **「没报错」不等于「体验对」。** 同一轮里还有两个连带问题要一起看：
  - 焦点被卸载带走：卡片/输入框卸载后 `document.activeElement` 掉回 `BODY`；亮词后要显式落到当轮卡片（本次 `afterRevealFocus: "SECTION[第 1 轮亮出的词]"`），提交后落到已写卡片（`afterSubmitFocus: "DIV(written-card)"`），准备按钮卸载后回到 `SECTION`。
  - 移动端点撤回后键盘要立刻弹出：输入框必须在点击回调里同步挂载并 focus，依赖 react-dom 的 `flushSync`（代价是该游戏包多一个 react-dom 依赖）；验证看 `syncAfterUnsay: { focused: true, inputMounted: true, value: "星星" }`——值要带回原词。
- **父级 `text-center` 会污染汇聚卡片右侧。** 相遇页右边那半「，小雨写了 <词>」会继承居中，离连线很远；修法是给该 span 加 `text-left`（`className="min-w-0 text-left [overflow-wrap:anywhere]"`），并用 `trailRightAlign: ["left", "left"]` 断言计算样式。
- **读屏分不清谁写的。** 两侧词各配一个 `sr-only` 前缀（本次是「你写了」「，{them}写了」，`labelsHidden` 采到 `["你","小雨"]`），否则语音朗读只是一串词。

## Verification

`bot.log` 末行出现 `bot over {"coop":true}`，同时浏览器 evaluate 返回 `bannerAt150ms === false`、`bannerAt2450ms === true`、`errorsAt150ms` 与 `errorsLater` 均为空数组，且 `pnpm -s test` / `pnpm -s test:e2e` 的 fail 计数为 0。
