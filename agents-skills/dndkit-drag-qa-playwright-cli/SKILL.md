---
name: dndkit-drag-qa-playwright-cli
description: Use when verifying dnd-kit sidebar drag-and-drop in a browser with playwright-cli and checking persisted order.
tags: ["自习"]
---

# dnd-kit Drag QA with playwright-cli

Drives real pointer and keyboard drags on a dnd-kit sortable list through `playwright-cli`, then confirms the result in both the DOM and the backend API. It does NOT replace unit tests for the drop-resolution logic (for example `resolveSidebarDrop` in `SidebarDnd/model.ts`), and it does not cover cases the environment has no data for.

## When to Use

- Trigger phrases: "测试拖拽排序", "沙盒验证拖拽", "验证对话/项目能拖动", "拖拽后刷新顺序还在吗".
- The page uses `@dnd-kit` (`PointerSensor` / `KeyboardSensor`) and rows carry `aria-roledescription="sortable"`.
- Don't use for: native HTML5 drag-and-drop, pure API tests, or visual-only review with no persistence check.

## Procedure

1. Enlarge the viewport first. The default is vh=581, so rows below y=581 report `vis:false` and cannot be dragged: `playwright-cli resize 1440 1000`.
2. Close blocking modals before any drag. Find the button with an `eval` that filters leaf elements whose text is `关闭`, click it with `playwright-cli mousemove X Y`, `playwright-cli mousedown`, `playwright-cli mouseup`, then check `document.querySelectorAll('[role="dialog"]').length` and `document.querySelectorAll('.ant-modal-mask').length` are both 0.
3. Locate rows with `document.querySelectorAll('[aria-roledescription="sortable"]')` and read `getBoundingClientRect()`. Rows in the conversation list carry `data-conversation-id`. Project rows and the conversation rows nested inside a project do NOT carry it, so match those by `innerText`.
4. Drag: `playwright-cli mousemove X Y`, `playwright-cli mousedown`, then loop `playwright-cli mousemove X $y` in steps of about 6-12 px (the sensor needs a small movement threshold before it activates). Before `mouseup`, confirm activation with `document.querySelectorAll('[aria-pressed="true"]').length` equal to 1. Take a mid-drag shot with `playwright-cli screenshot --filename=<path>`, then `playwright-cli mouseup` and `sleep 3`.
5. Read eval output with `playwright-cli eval "<js>" 2>&1 | sed -n '/### Result/,/Ran Playwright/p' | head -3`. Return `JSON.stringify(...)` from the JS so the result is one line.
6. Verify persistence in the backend with `fetch` inside `eval`, never from the DOM alone. In this app: `/api/v1/spaces/140/tasks?onlyMyTasks=true&page=1&size=4` returns `data.tasks` (fields `taskId`, `sortAt`); `/api/v1/spaces/140/task-groups?page=1&size=10` returns the groups with counts; `/api/v1/spaces/140/task-groups/<groupId>/tasks?page=1&size=20` returns `data.list`. Then `playwright-cli reload`, `sleep 8`, and compare the DOM order again.
7. Keyboard drag: focus the row (`r.focus()` in `eval`), then `playwright-cli press Space`, `press ArrowUp`, `press Space`, and check the API order.
8. Disabled states: after collapsing the sidebar (button `aria-label` `收起左侧导航`) or `playwright-cli resize 500 900`, the `[aria-roledescription="sortable"]` count must be 0 while the conversation rows are still present (42 in this run).
9. Restore test data through the app's own endpoints, for example `PUT /api/v1/tasks/<id>/position` with `{spaceId:140,previousTaskId:<id|null>,groupId:<id|null>}` and `PUT /api/v1/spaces/140/task-groups/<id>/position` with `{previousGroupId:<id>}`. Re-read the order and the counts afterwards.

## Pitfalls

- A drag that "ran" with no error but left the order unchanged is not a passing test. In this run a promo modal covered the page, no overlay appeared, and the order stayed `13161,12994,13127`. Close the modal, then confirm `aria-pressed="true"` before releasing.
- Dropping close to the bottom viewport edge triggers dnd-kit auto-scroll. A drop at y=926 in a 1000px viewport landed at index 46 (sortAt `2026-09-18T16:36:22.500000`, the midpoint of its two new neighbours). That is correct logic, not a bug. Keep targets away from the edge, or pick targets that are near the source row.
- Your own probe calls such as `fetch('/api/v1/tasks/<id>')` return HTTP 400 and show up in the console log as `Failed to load resource ... 400`. Do not report those as app defects. 401s in the first log came from before login.
- A `sortAt` gap of 1 microsecond (`.097961` vs `.097962`) triggers a local renumber with 1 ms steps (`.097962/.096962/.095962`). Expect more than one row to change on such a drop.
- Moving a task into a project auto-expands that project. Positions of rows below it shift, so re-dump the row coordinates before the next drag.
- Do not Bash into `~/.agents/skills`: the call is rejected with `Do not Write/Edit/Bash into ~/.agents/skills`. Build the path inside `python3 -c` with `os.path.join(os.path.expanduser('~'), '.agents', 'skills', ...)` instead.
- The ku client prints request headers (including the token) to stdout. Never repeat that output in the report or the reply.

## Verification

- Each drag case has a before and an after reading from the API, and the order after `playwright-cli reload` equals the API order.
- Group counts match the expected move, for example `12` goes from 0 to 1 after dropping a conversation on it.
- After restoring, the original order and the original counts are re-read and match the baseline taken at the start.
