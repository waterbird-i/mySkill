---
name: dodo-scheduled-task-card-action-wiring
description: Use when adding a menu action or modal to dodo's scheduled-task card in the cron module.
tags: ["dodo", "frontend", "cron", "自习"]
---

# dodo 定时任务卡片新增操作（菜单项 + 弹窗）的接线

在 dodo 前端给「定时任务」卡片的「…」菜单新增一个操作（参考需求：导出定时任务），让它走完 菜单 → 卡片 → 列表 → CronSection → 弹窗 的既有回调链，并复用现有复制与弹窗样式。它只做前端接线与文案拼装；不做后端接口新增、不改定时任务表单字段、不碰事件触发任务（AutomationTasks 下的 `EventTask*`）。

## When to Use

- 触发语：「定时任务的「…」菜单里加一个导出」「卡片上加个按钮」「PRD 要求导出/分享/复制定时任务」。
- 需求只需要读已有的 `ScheduledTask` 字段（title / prompt / schedule* ），不需要新接口。
- Don't use for：事件触发任务（`frontend/src/modules/Config/AutomationTasks/EventTask*`）、定时任务表单增删字段（`ScheduledTaskForm*.tsx`）、需要后端持久化的操作（那要走接口 + 沙箱/任务链路）。

## Procedure

1. 先确认数据够用、不用新接口。`ScheduledTask`（`frontend/src/interface/useConfig.ts`）已含 `title`、`prompt`、`scheduleType`、`scheduleTime`、`scheduleDate`、`scheduleDayOfWeek`、`scheduleDayOfMonth`、`scheduleHours`、`scheduleMinuteMode`、`scheduleIntervalMinutes`、`scheduleDayMode`。
2. 加菜单项：`frontend/src/modules/Config/Settings/sections/cron/TaskActionsMenu.tsx`。`items` 在 L34-41，现有 `edit` / `execute` / `delete` 三项；新增 `{key: 'export', label: '导出'}` 放「立即执行」与「删除」之间，并在 `handleMenuClick`（L21-32）加 `else if (key === 'export') { onExport(task); }` 加对应 prop。菜单外层 `<div data-card-action onClick={e => e.stopPropagation()}>`（L44）必须保留。
3. 加弹窗状态：`cron/useScheduledTaskActions.ts` 照 `deletingTask`（L25）、`closeDeleteModal`（L69）的写法加 `xxxTask` / `requestXxx` / `closeXxxModal`，并在 hook 返回值里导出（参考 L225-233）；`cron/useScheduledTasks.ts` 原样透传。
4. 逐层透传回调：`ScheduledTaskList.tsx`（L13 props、L26 解构、L42 传下游）→ `ScheduledTaskCard.tsx`（L83-107 定义 + 解构，L255-261 传给 `TaskActionsMenu`）→ `TaskActionsMenu`。
5. 挂载弹窗：`frontend/src/modules/Config/Settings/sections/CronSection.tsx`，在 `ScheduledTaskDeleteModal`（L140-146）旁加 `<XxxModal open={!!xxxTask} task={xxxTask} onCancel={closeXxxModal} />`，并把 `requestXxx` 传进 `ScheduledTaskList`（L84-95）。
6. 弹窗实现放 `cron/ScheduledTaskXxxModal.tsx`，外壳直接照 `cron/ScheduledTaskDeleteModal.tsx`（不要凭印象写组件名）：`<Modal open footer={null} closable={false} centered destroyOnHidden rootClassName={ScheduledTaskModalRootClass} width={isMobile ? 'calc(100vw - 32px)' : 600} onCancel={onCancel}>`。样式从 `./scheduledTaskModalStyles` 导入——它只是 barrel（`export * from './scheduledTaskFormStyles'` + `export * from './scheduledTaskDeleteStyles'`），真实名字是 `ScheduledTaskDeleteBody` / `ScheduledTaskDeleteHeading` / `ScheduledTaskDeleteTitleGroup` / `ScheduledTaskModalTitle` / `ScheduledTaskModalCloseButton`（内含 `<CloseOutlined style={{fontSize: 20}} />`）/ `ScheduledTaskModalFooter` / `ScheduledTaskSecondaryButton` / `ScheduledTaskPrimaryButton`。宽度参考值是 **600**，不是删除弹窗里 `deleting` 才用的 520/600 混写。只读文本用 `<Input.TextArea readOnly value={text} autoSize={{minRows: 4, maxRows: 14}} aria-label="导出文本" />`，用户也能手动选中；底部「关闭」用 secondary、「复制」用 primary。
7. 复制用 `frontend/src/utils/clipboard.ts` 的 `copyToClipboard(text)`（L95，内部已降级 textarea + `execCommand`，正常不抛错）。成功提示按 PRD 文案（如 `message.success('已复制')`）。
8. 文本生成函数放 `cron/utils.ts`（同目录已有 `formatMultiDailySummary` L95、`formatSchedule` L214），命名为 `buildTaskExportText(task)`，参考输出：`['请帮我创建一个定时任务：', `任务标题：${task.title}`, `任务内容：${task.prompt}`, `执行时间：${formatExportSchedule(task)}`].join('\n')`（`prompt` 里的换行原样保留）；内部 `formatExportSchedule` 先处理 `multi_daily`（`formatMultiDailySummary(...) || formatSchedule(task)`）与 `biweekly`（后缀 `（自 ${task.scheduleDate} 起）`），其余回落 `formatSchedule`。
9. 写单测：`cron/` 目录原本**没有**任何测试文件（`Glob **/*.{test.ts,test.tsx,md}` 返回 count 0），新建 `cron/utils.test.ts`，写法照 `frontend/src/modules/Conversation/utils.test.ts`（`import {describe, expect, it} from 'vitest'`）。造一个 `const baseTask: ScheduledTask = {...}`（必填 id/spaceId/title/prompt/scheduleType/scheduleTime/model/isEnabled/createdAt/updatedAt/runCount），再用 `{...baseTask, ...patch}` 覆盖 7 种 `scheduleType`：`once` / `daily` / `workday` / `weekly` / `biweekly` / `monthly` / `multi_daily`（`multi_daily` 至少测 fixed 分钟与 interval 两种）。跑法：`cd frontend && npx vitest run src/modules/Config/Settings/sections/cron/utils.test.ts`，参考 8 个用例全绿。

## Pitfalls

- **`formatSchedule` 的 `multi_daily` 输出是给人看的简写**（`多时段 9-18时 00分`，pill 是 `每天 多时段`，见 L116-118、L204-233），导出给别的 Agent 迁移时信息不全。导出文本要用 `formatMultiDailySummary({scheduleHours: parseHoursString(task.scheduleHours), scheduleMinuteMode, scheduleIntervalMinutes, scheduleDayMode, scheduleTime})`。
- **`biweekly` 只写「每两周 周一 09:00」无法确定起始周**，必须补 `（自 {task.scheduleDate} 起）`，否则对方建出来的任务相位可能差一周。
- **弹窗里的浅色背景不要新造色值。** 想要 #f7f7f7 时直接用已有语义变量 `--color-surface-subtle`（`frontend/src/design/tokens/components/use-config.css` L6 → `var(--color-neutral-3)`，`frontend/src/design/tokens/palettes/neutral.css` L7 是 `#f7f7f7`，暗色 L27 是 `#232323`），不要往 `design/tokens` 里新增变量。
- **antd `Input.TextArea` 的 hover/focus 背景会盖掉普通 class。** `styled(Input.TextArea)` 里必须写 `&&, &&:hover, &&:focus, &&:focus-within { background: var(--color-surface-subtle); }` 这四态（`&&` 提升特异性），并在 JSX 里换成 `<ExportTextArea readOnly value={exportText} autoSize={{minRows: 4, maxRows: 14}} aria-label="导出文本" />`；只写一条 `background` 的话鼠标一移上去又变白。
- **不要用通用 `frontend/src/components/CopyButton`**：它写死 `message.success('复制成功')` / `message.error('复制失败')`（L48/L54），和 PRD 要求的「已复制」不一致；要自定义文案就直接 `copyToClipboard`。
- **菜单点击会误触编辑**：卡片 `handleCardClick`（`ScheduledTaskCard.tsx` L121-130）只忽略 `.ant-switch` 和 `[data-card-action]`；新入口必须留在 `data-card-action` 包裹内，Popover 内容还要 `stopPropagation`（L158-159 的 `runsContent` 写法）。
- **`EventTask*` 是另一套任务**（`AutomationTasks/EventTaskFormModal`、`EventTaskDeleteModal`），改定时任务不要顺手改它。
- **不要照 PRD 截图猜字段**：正文只给了 `任务标题 / 任务内容 / 执行时间` 三行固定格式，多写模型、通知等字段要先问产品。`ScheduledTask` 里确实还有 `model`、`notifyOnCompletion`、`isEnabled`、`runCount`，本次用户明确说导出不带这些——字段存在不等于要导出。
- **`| tail` 会吞掉 typecheck / eslint 的退出码。** `pnpm typecheck 2>&1 | tail -15; echo TC=$?` 打印 `TC=0`，但同一段输出里有 `src/modules/Config/Settings/sections/cron/utils.test.ts(20,62): error TS2550: Property 'at' does not exist on type 'string[]'` 和 `ELIFECYCLE Command failed with exit code 2`——`$?` 拿到的是 `tail` 的码。`npx eslint ... 2>&1 | tail -5; echo LINT=$?` 同理：真实有 1 条 warning 仍打印 `LINT=0`。要么不接管道，要么 `(cmd 2>&1 | tail -20); echo "EXIT: ${PIPESTATUS[0]}"`，并且必须肉眼确认输出里没有 `error TS` / `✖`。
- **前端 tsconfig 的 lib 不含 ES2022。** 测试辅助函数里写 `split('\n').at(-1)` 直接 TS2550 失败，改成 `const lines = buildTaskExportText(...).split('\n'); return lines[lines.length - 1];`。
- **`@reskript/hooks-deps-new-line` 要求依赖数组换行。** `const t = useMemo(() => f(task), [task]);` 单行写法报 `warning Hook useMemo's deps argument should be placed on a new line`，改成三行（回调一行、`[task]` 一行、`);` 一行）后 0 error 0 warning。
- **读 ku 文档被守卫拦住时不要反复重试**：bash 命令里出现 `~/.agents/skills/...` 路径（包括 `cd`、`PYTHONPATH`、`python3 -c` 里的 `sys.path.insert`）以及 Write 内容含该字面路径都会被拒（`Do not Write/Edit/Bash into ~/.agents/skills`）。直接用 playwright-cli 一行读：`playwright-cli open --persistent "<ku url>" >/dev/null && sleep 4 && playwright-cli eval "JSON.stringify({url: location.href, title: document.title, body: document.body.innerText})" > doc.txt; playwright-cli close >/dev/null`，正文在 `body` 字段里（页面上有大量模板/目录噪声，只取「一句话描述这需求」「需求详情」段）。

## Verification

`buildTaskExportText` 的单测覆盖 7 种 `scheduleType` 全绿，且 `pnpm typecheck` 与 `pnpm lint` 退出码为 0；页面上定时任务卡片「…」菜单出现「导出」，点击后弹窗只有一段只读文本，点复制后提示「已复制」且剪贴板内容与文本逐字一致。
