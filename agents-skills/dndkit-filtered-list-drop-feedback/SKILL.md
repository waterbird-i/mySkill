---
name: dndkit-filtered-list-drop-feedback
description: Use when a dnd-kit sortable list is filtered and users get a silent no-op instead of a drop hint.
tags: ["自习"]
---

# dnd-kit: Drop Feedback When a Filtered List Cannot Reorder

Keeps a filtered/searched sortable list registered as a droppable with a `partial` flag, resolves the drop to `null`, and shows one hint on drag end so the user learns why the order did not change. It does NOT restore reordering, does NOT change which records the filter shows, and does NOT fix a drop that silently reorders the wrong row.

## When to Use

- Trigger phrases: "只显示部分对话不能调整顺序", "拖了没反应，给个提示", "筛选时禁止排序但要有反馈", "drop does nothing when filtered".
- A list switches to a read-only / `moveOnly` mode under filter or search and the drag-end handler receives `over === null`.
- Don't use for: lists that should keep sorting while filtered (fix the index math instead), or non-dnd UIs.

## Procedure

1. Read the drop layer before editing, in this order: `frontend/src/components/SidebarDnd/model.ts` (drop data types + `resolveSidebarDrop`), `frontend/src/components/SidebarDnd/index.tsx` (`onDragEnd`), `frontend/src/components/ConversationList/ConversationListView.tsx` (the `useSidebarDropZone(...)` call). Check the existing tests first: `cd frontend && grep -n "describe\|it(\|kind: 'list'" src/components/SidebarDnd/model.test.ts | head -40`.
2. Add an optional flag to the list drop data instead of a new kind:
   `| {kind: 'list', groupId: number | null, title: string, partial?: boolean};`
3. In the list view, keep the zone registered in the restricted mode and only change its payload. The third argument of `useSidebarDropZone` is the disabled flag — `dragMode !== 'sortable'` removes the zone and you never get `over`:
   `const MINE_PARTIAL_LIST_DROP_DATA = {...MINE_LIST_DROP_DATA, partial: true} as const;`
   `useSidebarDropZone(MINE_LIST_ID, dragMode === 'moveOnly' ? MINE_PARTIAL_LIST_DROP_DATA : MINE_LIST_DROP_DATA, dragMode === 'off')`.
4. Bail out in the outer entry function, not in the per-kind resolver — one guard here adds no cyclomatic complexity to `resolveTaskDrop`:
   `if (!active || !over || isPartialListDrop(active, over)) { return null; }`
5. Define the predicate above its first use (see Pitfalls) and export it so the drag layer can tell this case apart:
   `export function isPartialListDrop(active: SidebarDragData | null, over: SidebarDropData | null): boolean { return active?.kind === 'task' && over?.kind === 'list' && over.partial === true; }`
6. In `onDragEnd`, read `over` once into a variable, reuse it in `resolveSidebarDrop`, and branch before applying the action:
   `const over = readDropData(event.over?.data.current);` … `if (!action && isPartialListDrop(active, over)) { message.info(PARTIAL_LIST_HINT); return; }` … `if (action) { runAction(action, active)... }`
7. Keep the copy in one constant next to the other drag constants: `const PARTIAL_LIST_HINT = '当前只显示部分对话，不能调整顺序，清除筛选或搜索后再试';`
8. Add unit tests in `model.test.ts`: a `{kind: 'list', groupId: null, title: '我的对话', partial: true}` drop returns `null` for both a mine task and a project task, and `isPartialListDrop` is true only for `task → partial list` (false for `null`, for `partial: false`, and for a project drag).
9. Run the gates and require the tails: `npx vitest run src/components/SidebarDnd src/components/ConversationList src/components/ProjectList 2>&1 | grep -E "Test Files|Tests |FAIL"`; `npx tsc --noEmit -p . 2>&1 | tail -3`; `npx eslint $F`; `npx dprint check $F` (`F` = the changed files).
10. Verify in the browser with playwright-cli in both modes — filtered (hint, order unchanged, no reorder request) and full selection (still reorders, one move request). See Verification for the exact evidence to capture.

## Pitfalls

- Disabling the droppable looks like the tidy fix but removes the evidence: with the zone off, `event.over?.data.current` is undefined and you cannot tell "user meant to sort" from "nothing happened". Keep the zone and mark the payload.
- Re-registering the zone silently re-enables drops that were previously blocked (here: dragging a conversation from a project row back into `我的对话`). Because the partial list now resolves to `null`, behavior stays the same — but say so explicitly, and test the project→mine direction.
- `@typescript-eslint/no-use-before-define` still fires for a hoisted `function` declared below its caller: `'isPartialListDrop' was used before it was defined`. Moving the declaration above `resolveSidebarDrop` is the fix; do not add an eslint-disable.
- Adding the guard inside the inner resolver costs budget: `Function 'resolveTaskDrop' has a complexity of 11. Maximum allowed is 10  complexity`. Move it to the entry function instead.
- The filter button's lit state is separate from drop behavior. It comes from a predicate such as `isConversationFilterActive` (all sources selected) — leave it untouched when the ask also says "筛选按钮保持亮着", and rerun the drag tests to prove both.
- The PI edit tool rejects a delete written as a PUT: `EDIT_PARSE_FAILED` / `PUT with a colon requires at least one + body row; use CUT to delete`. Delete ranges with `CUT 147.=151`, and use `PUT >128:` to re-insert.
- Screen readers announce the drag ("移动到我的对话") while dragging; the hint only lands after drop. Report that gap instead of implying the flow is fully announced.
- Do not report success from `eslint` exit codes alone: a run that prints only `LINT_OK`/`FMT_OK` from a wrapper script can hide the error above it — read the raw lines and require 0 errors and 0 warnings.
- dodo 「全部来源」is NOT equal to ticking all 5 dodo children. The backend expresses `all` as an exclusion set: `backend/app/config/task_source_filter.py` has `DODO_SOURCE_EXCLUDED = (SOURCE_KU, SOURCE_OPEN_API)`, and `task_source_filter_service.build_source_filters` returns `if SOURCE_FILTER_ALL in sources: return normalized_sources, list(DODO_SOURCE_EXCLUDED)`, i.e. `source NOT IN ('ku','open_api')`. That still includes `knowledge` and any future source, which `['im','web','client','scheduled','event_trigger']` does not cover. So a children-only selection must stay `partial` / `moveOnly`; a review suggestion to “make them equivalent” would enable sorting over an incomplete list. Lock the behaviour with a test and leave the predicate alone.
- Keep the “is all” check in one derived helper. `isConversationFilterActive` used `value.sources.length === 1 && value.sources[0] === 'all'` while `isConversationFilterShowingAll` used `sources.includes('all')`. Unify to `function isAllDodoSources(sources: ConversationFilterValue['sources']): boolean { return sources.includes('all'); }` (the same reading as `getSourceParams`'s `sources.includes('all')`) and call it from both. `toggleGroupedFilter` makes parent and child exclusive, so the rewrite keeps behaviour identical.
- Never duplicate the third-party child list. Derive it: `const ALL_THIRD_PARTY_CHILDREN = THIRD_PARTY_FILTER_KEYS.filter(key => key !== 'third_party');` with `THIRD_PARTY_FILTER_KEYS` from `frontend/src/components/ConversationList/conversationFilterModel.ts`. A copied literal such as `['ku','an_sister','agentic_infra','other']` silently stops matching when a new third-party source is added.
- Decide “第三方全部” vs “全部子项” equivalence by reading the DAO, not by comparing query params. In `backend/app/database/models/task.py` `_build_source_filter_condition`, the `other` branch subtracts `OPEN_API_PLATFORM_OTHER_EXCLUDED`; when `an_sister`, `agentic_infra` and `other` are all selected `excluded_platforms` is empty and the condition collapses to `Task.source == SOURCE_OPEN_API`, which makes `['all','ku'] + 3 platforms` identical to the parent node `['all','ku','open_api']`. Different params on the wire do not prove different result sets.
- A passing vitest run can still print a long failure-looking stack (`at runWithCancel (.../@vitest/runner/dist/chunk-artifact.js ...)`) from an unhandled rejection in the test itself. Judge by the `Test Files N passed (N)` and `Tests N passed (N)` lines; do not declare the run failed, and if the trace has an unknown source, say you did not trace it.

## Verification

- Filtered view drag produces the toast and leaves the order alone: the captured probe returns `"toast":"当前只显示部分对话，不能调整顺序，清除筛选或搜索后再试"` with identical `before` and `after` and an empty `moves` list.
- Full-selection view still reorders: `before` `1,2,3,4,5,6` → `after` `2,3,1,4,5,6` with exactly one move payload such as `{"spaceId":140,"previousTaskId":3,"groupId":null}`.
- `npx vitest run src/components/SidebarDnd` ends with `Tests  15 passed (15)`, and `npx tsc --noEmit -p .` plus `npx eslint` on the changed files print no errors and no warnings.
- The filter-scope predicate is pinned by unit tests: `cd frontend && npx vitest run src/components/ConversationList` ends with `Test Files 8 passed (8)` and `Tests 86 passed (86)`, and `filter.test.ts` asserts `isConversationFilterShowingAll({...DEFAULT_FILTER_VALUE, sources: ['im','web','client','scheduled','event_trigger'], thirdPartySources: ['third_party']})` is `false`.
