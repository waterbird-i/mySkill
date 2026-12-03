---
name: univer-readonly-xlsx-viewer
description: Use when embedding Univer as a read-only xlsx viewer with selection quoting and diff highlight.
tags: ["univer", "xlsx", "readonly", "frontend", "自习"]
---

# Univer as a Read-Only Spreadsheet Viewer

Embeds the open-source Univer workbook so a user can look at a server-rendered xlsx snapshot, box-select a range and quote it to an agent, and see which cells changed versus the previous version. It does NOT make the sheet editable, does NOT recompute formulas, and does NOT replace a full Excel renderer for files the snapshot endpoint refuses.

## When to Use

- Trigger phrases: "用 Univer 渲染表格", "只读预览 xlsx", "框选区域引用给 agent", "本版改动高亮".
- You have a backend that already returns a JSON snapshot (`cells`, `features`, `rowCount`, `hash`) and the browser must only draw it.
- Don't use for editing, for `.xls` (the snapshot endpoint usually refuses it), or when a plain `ExcelViewer` fallback is enough.

## Procedure

1. Gate the viewer behind a whitelist switch and a 4-step fallback chain, and never mount the old viewer while the decision is pending (otherwise the whole file downloads and is then replaced): switch miss or API failure → legacy viewer; not `.xlsx`/`.xlsm` or no `bosKey` → legacy viewer; `GET /bos/xlsx-snapshot/{bosKey}` returns `null` (>20 MB, parse failure, timeout) → legacy viewer; Univer `onUnavailable` → legacy viewer.
2. Build `IWorkbookData` in a pure module (`workbookData.ts`) with unit tests: cached values only (no formulas, so the browser cannot compute a different result than Excel), formula text shown when no cached value, column width `chars * 7 + 5`, row height `pt * 4/3`, and an empty placeholder table for sheets that are not loaded yet so the bottom tabs are complete.
3. Lock the sheet with `getWorkbookPermission().setReadOnly()`. `setEditable(false)` alone does not stop double-click value editing or Delete.
4. Make changes by rebuilding, not writing. `useUniverWorkbook.ts` creates the instance once at mount and rebuilds the whole workbook when `model` or `highlight` changes. Programmatic writes into an already-built read-only workbook are silently rejected — that is why lazy sheets and diff highlight both go through a rebuild.
5. Reset the "user has interacted" flag and the last selection after every rebuild. Univer dispatches a default selection while creating the sheet; without the reset it fires a quote popup the user never asked for. Only report from `fWorkbook.onSelectionChange` after a pointer-down or key event, and only on pointer-up (keyboard expansion reports immediately).
6. Split the Univer bundle: in `vite.config.ts` `manualChunks`, put `node_modules/@univerjs/` into its own `univer` chunk left out of the `vendor` whitelist. Budget honestly — a real build came out at 2.75 MB gzip against a 1.7 MB estimate.
7. Cap the quote text server-side of the UI and keep the note inside the cap. With `MAX_QUOTE_CELLS = 200` and `MAX_QUOTE_CHARS = 4000`, over-long selections keep the first row and first column and end with `…已截断，共 ${total} 格`. Reserve `note.length + 1` characters before slicing — `clipWithNote(text, note, always)` — so the downstream quote protocol layer, which clips at the same 4000, cannot cut the note off.
8. Anchor a quote as `file` + `sheet` + `range` (A1, comma-joined for up to 5 ranges) + `wb_hash`, and register a locator per `attachmentId` returning `revealed` / `pending` / `missing` so `locateQuote` can jump back, re-fetch a lazy sheet and poll.
9. On the backend, parse snapshots in a dedicated small pool (`max_workers=2`), never the asyncio default executor — a hung xlsx parse otherwise starves Redis and BOS calls. Write a failure marker on parse error/timeout (10 min TTL, so reopening does not retry) and cache the diff keyed by both file hashes for 24 h.
10. Key any Redis cache by the full SHA256. A 12-char prefix collides; keep the 12-char form only in the quote anchor where it is cosmetic.
11. Keep the loading/failure overlay `pointer-events: none` so the bottom sheet tabs stay clickable while a lazy sheet is loading or failed.
12. Compute "sheet deleted" from the full sheet list and only run the per-cell diff over the first ~20 sheets; otherwise a sheet moved past position 20 is reported as deleted.

## Pitfalls

- HTTP 200 + a rendered blank grid is not success: it means the workbook was built before the diff arrived. Bake highlight into the initial data; a late `highlight` rebuild destroys the user's selection.
- `setEditable(false)` looks like read-only and is not. Double-click still edits, Delete still clears. Only `setReadOnly()` is the guard; also rewrite the library's "no permission, contact the owner" strings into "当前为只读预览，如需修改请框选后引用给 dodo".
- A `custom === N` count from `querySelectorAll` proves DOM presence, not that the element is visible or clickable — pair it with an overflow/pointer-events assertion.
- `…已截断` appended after the slice loop disappears if the same limit is applied again downstream. Verify with a test that asserts `text.length <= 4000 && text.endsWith('\n…已截断，共 300 格')`.
- Only-added/deleted worksheets ship zero cell changes; hide the whole diff bar and the case looks broken. Show the bar with the prev/next buttons disabled and list the added/removed sheet names instead.
- `@typescript-eslint/no-use-before-define` rejects a helper declared below its caller (`'clipWithNote' was used before it was defined`). Move the helper above; do not add an eslint-disable for a two-function file.
- A diff/render smoke test run before review fixes does not describe the shipped tree. Re-run after the last edit and quote only that output.

## Verification

- `npx tsc --noEmit -p .`, `npx eslint <changed files>`, `npx dprint check` and `pnpm vitest run` all clean, `pnpm build` succeeds, and a unit test asserts the 4000-char quote keeps its truncation note while a read-only sheet ignores double-click and Delete.
