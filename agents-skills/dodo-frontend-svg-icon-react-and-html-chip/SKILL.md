---
name: dodo-frontend-svg-icon-react-and-html-chip
description: Use when a new svg icon must show in both React components and dodo's contentEditable chip HTML strings.
tags: ["dodo", "frontend", "svg", "icons", "contenteditable", "自习"]
---

# Add one svg icon that renders in React and in contentEditable chip HTML

Adds an svg to `frontend/src/icons/`, generates its `IconXxx` component, and reuses the same source file as an inline string for chips built as HTML (for example `buildChipHtml` in `ChatInput/inputAreaUtils.ts`). It does NOT redesign the icon, change theme tokens beyond removing ones that became unused, or fix unrelated formatting drift.

## When to Use

- Trigger phrases: "把字母徽标换成这个 svg 图标", "引用 chip 里换图标", "新增图标并在输入框 chip 里也显示".
- The same icon must appear in a React component and in a chip that is an HTML string inside a contentEditable input.
- Don't use for: icons used only in React (just run `pnpm generate-icons` and import `IconXxx`), or icons from antd.

## Procedure

1. Look at an existing source svg for the project format, for example `head -c 400 src/icons/artifacts/artifact-excel-colored.svg`. Write the new file as `frontend/src/icons/<kebab-name>.svg` (here `excel-badge-colored.svg`, 32x32 viewBox).
2. Run `git status --short`, then `cd frontend && pnpm generate-icons` (runs `sh scripts/icons/generate-icons.sh`: svgr with `--icon`, then `dprint fmt`). Run `git status --short` again. Expected new state: `M frontend/src/icons/index.ts`, `?? frontend/src/icons/ExcelBadgeColored.tsx`, `?? frontend/src/icons/<name>.svg`. The generated component has `width="1em" height="1em"`, and `index.ts` gains `IconExcelBadgeColored` plus an `iconsMap` entry. Do not hand-edit generated files.
3. React side: `import {IconExcelBadgeColored} from '@/icons';` and render `<IconExcelBadgeColored />`.
4. HTML-string side: `import excelBadgeSvg from '@/icons/excel-badge-colored.svg?raw';`. `frontend/src/vite-env.d.ts` references `vite/client`, so the `?raw` type exists. Collapse whitespace before inlining: `const EXCEL_BADGE_HTML = excelBadgeSvg.replace(/>\s+</g, '><').trim();`. Expose it through one helper (`getFileBadgeHtml(kind)` in `components/Tags/FileBadge.tsx`) so the chip, the quote card and the whole-file tag use the same icon.
5. Size with CSS on the wrapper class, because svgr output is `1em` while the raw string keeps the source `width="32" height="32"`: `> svg { display: block; width: 16px; height: 16px; }` inside `quoteFileBadgeCls`. Move background and radius to the variant that still needs them (`&[data-kind='slide']`).
6. Remove what the change made dead: unused exports and fields (`FILE_QUOTE_BADGE`, `FileQuoteDisplay.badge`), unused tokens (`--color-bg-file-badge-sheet` in `design/tokens/components/tag.css`). Confirm with `grep -rn '<name>' frontend/src` returning nothing.
7. Update docs that state counts or describe the icon: `frontend/src/icons/AGENTS.md` (root svg count, tsx count, `index.ts` export count, and the list of direct `icons/` imports, since `?raw` is a new direct reference), `ChatInput/README.md`, `utils/AGENTS.md`.
8. Update tests that asserted the old badge text, then run from `frontend/`: `pnpm exec vitest run src/utils/quote src/components/Tags src/components/ChatInput src/components/Message` (122 passed here), `pnpm typecheck`, `pnpm lint`.
9. Run `pnpm exec dprint check <file>` per touched file, not on the whole tree (see Pitfalls).

## Pitfalls

- A multi-line svg inlined as-is leaves whitespace text nodes inside the chip. `chip.querySelector('[data-kind="sheet"]')?.textContent` returned `'\n    \n    \n    \n\n'` instead of `''`, and `chip.textContent` assertions failed. Apply the `>\s+<` collapse from step 4, then assert `querySelector('[data-kind="sheet"] svg')` is not null and the text is `''`.
- An Edit `PUT 20.=23:` with one replacement line replaces the whole range. It silently deleted two CSS tokens (`--color-bg-file-badge-slide`, `--color-fg-file-badge`). Always read `git diff <file>` after a range edit; restore with `PUT >20:` plus the missing lines.
- An Edit `CUT` of a block that sits between two blank lines leaves two blank lines, and dprint then reports the file. Cut one blank line too and recheck.
- Edit can return `EDIT_LINES_UNSEEN` for lines outside the displayed window. Retry the same call with the same tag; the content is inlined in the error.
- `pnpm exec dprint check` from the repo root fails with `Command "dprint" not found`; run it inside `frontend/`. A whole-tree check there reports pre-existing drift (`DevMachineList.tsx`, the first `export {` in `utils/quote/index.ts`, `TagWrapper` in `Tags/styles.ts`, `inputAreaUtils.ts` near `filterRemainingChips`, README tables). Check each touched file and see whether the printed hunks touch your lines before fixing; report the rest as pre-existing instead of reformatting it.
- Import order in this repo: third party, then `@/api`, `@/interface`, `@/utils`, then other `@/` aliases, then relative paths. `@/utils/...` goes before `@/components/...`.
- The raw svg keeps its own `width`/`height`. The chip depends on the emotion class for 16px; keep `> svg` in the shared class and use the same class in both paths.
- When the user pastes the svg as a file (a `.txt` under `$PI_SCRATCH_DIR/pasted/`), copy it with `cp "$PI_SCRATCH_DIR/pasted/<file>.txt" src/icons/<kebab-name>.svg` from `frontend/` instead of retyping it. Then run `pnpm generate-icons`; expected new state is `M src/icons/index.ts`, `?? src/icons/PptBadgeColored.tsx`, `?? src/icons/ppt-badge-colored.svg`.
- Adding a second badge kind (for example PPT next to Excel): replace the per-kind constants (`EXCEL_BADGE_HTML`, `SLIDE_BADGE = 'P'`) with `const compactSvg = (svg: string) => svg.replace(/>\s+</g, '><').trim();` and `const BADGE_HTML: Record<FileQuoteKind, string> = {sheet: compactSvg(excelBadgeSvg), slide: compactSvg(pptBadgeSvg)};`. `getFileBadgeHtml` then returns `BADGE_HTML[kind]`, and `FileBadge` renders `<IconExcelBadgeColored />` or `<IconPptBadgeColored />`.
- Once every kind is a self-colored svg, delete the leftovers in the same change: the `&[data-kind='slide']` background and radius rule plus the `color` and `font-*` lines in `quoteFileBadgeCls` (`components/Tags/styles.ts`), and the tokens `--color-bg-file-badge-slide` and `--color-fg-file-badge` in `design/tokens/components/tag.css`. Then grep `frontend/src` for `file-badge`, `字母`, `橙底` and `P 徽标` and fix the stale comments and docs it finds (`utils/AGENTS.md`, `icons/AGENTS.md`, `ChatInput/README.md`, `PptDeckViewer/README.md`, `Tags/attachmentIcon.tsx`). Update the old test assertion in `inputAreaUtils.test.ts` that expected `chip.querySelector('[data-kind="slide"]')?.textContent` to be `'P'` and the matching `chip.textContent` string: assert the svg exists and the text is `''`.
- The counts in `frontend/src/icons/AGENTS.md` can already be stale before your change. Compare `find src/icons -name '*.svg' | wc -l` (printed 152 here) and `grep -c "^export const Icon" src/icons/index.ts` (120) with the doc (147 / 116). If they disagree, update only the line you affected and report the rest as pre-existing.

## Verification

- `pnpm typecheck` exits 0, `pnpm lint` prints `Great! This is a clean lint over hundreds of rules!`, and the vitest run in step 8 reports all tests passed.
- Re-running `pnpm generate-icons` adds no further diff (`git status --short frontend/src/icons` unchanged).
- Say plainly if no browser visual check was done; unit tests do not show the rendered size.
