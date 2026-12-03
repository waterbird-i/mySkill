---
name: dodo-quote-chip-file-type-display
description: Use when dodo quote chips must render Excel-range or PPT-element quotes differently from plain text quotes.
tags: ["dodo", "frontend", "quote", "ui", "自习"]
---

# dodo 引用 chip 按类型分展示（表格 / PPT / 普通文本）

给 dodo 的引用 chip 增加「文件类引用」外观时，把判定与文案收敛到一个纯函数 `getFileQuoteDisplay`，输入框 chip 与已发送气泡卡片共用它；协议侧只**新增**属性并存旧数据回退。本文不负责选区采集、不负责后端解析、也不负责把整文件引用（xlsx/pptx 全文件、文档标签）改成同款徽标——那是另一件事。

## 何时使用

- 触发语：「Excel/PPT 引用的 chip 和普通文本引用要有区别」「引用卡片加个文件徽标」「已发送气泡里的引用样式和输入框不一致」。
- 需要区分：普通文本引用（dodo 回答 / Markdown / 代码 / txt）、表格区域（锚点带 `range`）、PPT 元素（锚点带 `slide`）。
- Don't use for：整文件引用（无 `range`/`slide` 锚点）的样式、引用搜索定位与高亮（`utils/quote/locateQuote`）、后端引用存储结构（前端只用现有单条 `quote` 字段）。

## 工作流程

1. 先把判定收敛到一个纯函数，放 `frontend/src/utils/quote/display.ts`：
   `export function getFileQuoteDisplay({content, anchor}: QuoteChipPayload): FileQuoteDisplay | null`
   命中 `anchor?.slide` 返回 `kind: 'slide'`、命中 `anchor?.range` 返回 `kind: 'sheet'`，两者都不命中返回 `null`（普通文本沿用既有展示）。内部由 `buildFileQuoteDisplay({kind, fileName, location, text, note})` 产出 `{kind, badge, fileName, summary, tooltip}`。
2. 协议只加不改：PPT 的文件名新开 `deck` 属性，**不要**复用 `file`——`file` 存的是页面 SVG 路径 / 上传路径，是给 Agent 定位元素用的。读取侧必须兼容旧数据：
   `fileName: anchor.deckName || lastPathSegment(anchor.fileName)`
   并把「产物路径取最后一段」抽成 `lastPathSegment` 共用，避免表格侧与 PPT 侧各写一套。
3. 摘要与 hover 说明分离。`summary` 只放用户选中的内容（表格为单元格值，公式取缓存值），完整信息进 `tooltip`：
   `tooltip: [fileName, location, [text, note].filter(Boolean).join(' ')].filter(Boolean).join(' · ')`
   即「文件名 · 位置 · 内容」，不要因为卡片空间有限就丢掉内容（卡片只按 120px 截断 `summary`）。
4. **不能当单元格值的内容走 `note`。** 表格选区超限时，TSV 尾注行（`…已截断，共 N 格`）不是单元格值，但必须在 hover 里出现，否则用户以为整个选区都发给了 Agent：
   `note: content.split('\n').filter(line => line.startsWith(TRUNCATION_NOTE_PREFIX)).join(' ')`，配常量 `const TRUNCATION_NOTE_PREFIX = '…已截断';`，`getSheetQuoteValues` 继续只取单元格值。
5. 输入框与气泡共用同一个函数：输入框侧在 `frontend/src/components/ChatInput/inputAreaUtils.ts` 接入，已发送气泡把原内联实现拆成 `frontend/src/components/Message/QuoteInlineCard.tsx`；两处徽标都由 `frontend/src/components/Tags/FileBadge.tsx` 给出，是自带底色的彩色 svg 图标（表格 `icons/excel-badge-colored`、PPT `icons/ppt-badge-colored`），不再有字母徽标，也没有徽标底色 token；不要在组件里写死色值。换图标的流程见 `dodo-frontend-svg-icon-react-and-html-chip`。
6. 无文本元素的 PPT 元素（图片等）不要展示元素 id：`text: content === anchor.elementId ? '' : normalizeQuoteText(content)`，空串时 `summary` 自动回退到位置（`第 N 页` / `Sheet!B2:C3`）。
7. 同步文档：`frontend/src/components/ChatInput/README.md` 的 chip 段落写清「hover 说明内容与摘要同源」以及截断尾注规则；`FileViewer/PptDeckViewer`、`XlsxSheetViewer` 的 README 同步 `deck` 属性说明。
8. 验证：`cd frontend && pnpm -s typecheck`、改动文件 `npx eslint <files>`、新文件 dprint 检查、`npx vitest run src/utils/quote src/components/ChatInput src/components/Message`，最后 `pnpm -s test` 全量兜底。

## 陷阱

- **把 TSV 尾注当单元格值会污染摘要。** `…已截断，共 N 格` 这类行是说明不是数据；它只能进 `note`→`tooltip`，一旦进 `summary` 卡片会显示半句中文，用户还会误判选区没被截断。
- **复用 `file` 存文件名会破坏 Agent 定位。** `file` 是元素定位依据（SVG 路径 / 上传路径），展示需求必须新开属性；新属性上线前发出的引用只能靠 `lastPathSegment(anchor.fileName)` 兜底，会显示成该页 SVG 文件名——这是已知限制，要在交付说明里写明，而不是假装已修。
- **两处各写一套判定必然漂移。** 输入框 chip 与气泡卡片必须调用同一个 `getFileQuoteDisplay`；只改其中一处，用户会看到「发出去和发之前长得不一样」。
- **单元测试只断言 `summary` 会漏掉 hover 回归。** 参考用例同时断言两个字段：
  `expect(getFileQuoteDisplay(quoteOf(sheetQuoteText('A1:J30'), anchor))).toMatchObject({summary: 'id name AI-001', tooltip: '会议清单.xlsx · 会议!A1:J30 · id name AI-001 …已截断，共 300 格'})`。
- **CSS 计数器必须挂在 chip 根节点上，不能挂内层徽标。** 序号数字由 `counter-increment` 生成、徽标 `textContent` 留空；实测 Chrome 里把 `counter-increment` 写在 chip 内层徽标元素上时，Backspace 删掉前一个 chip 后序号停在 `2,3,4,5` 不重排，而挂在 chip 根节点 `[data-quote-indexed]` 上则正确变成 `1,2,3,4`。验证要读**实际渲染文本**（CDP `DOMSnapshot.captureSnapshot`），不要只看 DOM 结构。反证不要靠改代码重编译：用一条覆盖样式把计数器挪回内层徽标（`.input [data-quote-indexed]{counter-increment:none !important} .input [data-quote-chip-index]{counter-increment:quote-chip-index !important}`）复现「序号停在 2,3,4,5」，撤掉覆盖再读回 `1,2,3,4`，才算证明位置是根因。
- **撤销（Cmd+Z）恢复出来的 chip 有序号却发不出去。** Backspace 删掉一条引用 chip 再撤销，`handleMentionChipsChange` 按 id 已找不回载荷，发送时被 `resolveQuoteSend` 丢弃；而恢复出的节点沿用删除前的 HTML，在输入框按 state 重建之前仍带着 `data-quote-indexed`，于是画面上的编号把一条「不会发出去的引用」也算了进去。这是既有缺口，交付说明里要写明，不要当成序号 bug 再去调计数器。
- **只有带 `quote` 载荷的 chip 才加 `data-quote-indexed`、才输出序号徽标。** 无载荷 chip 发送时被 `resolveQuoteSend` 丢弃，若它也占号，输入框里的编号会与已发送气泡卡片、协议块 `<selection_quote index="k">` 整体错位。
- **CSV 框选引用有三个前置条件，缺一不可。** 命中灰度 `xlsx-sheet-viewer`、非本地文件、文件 ≤ 2 MB 才会走 Univer 只读查看器，否则继续用旧的 `CSVViewer` 纯文本预览，`anchor.range` 不会产生。CSV 引用不带 `wb_hash`，没有文件版本校验，别在 UI 或文档里承诺 diff。
- **CSV 解析必须用 `sep=,` 钉死分隔符**，否则 SheetJS 会按「前 1 KB 里谁多就按谁切」把 `python;java;go` 这类值切成单列或空表，详见 `sheetjs-csv-forced-comma-snapshot`。
- **样式改完要重看双主题。** 本次后续改动只动文件名取值与 hover 文案，才可以说「不必重新截图」；改了 token 或布局就必须再看浅色/深色两套。

## 验证

`cd frontend && pnpm -s test` 打印 `Test Files 116 passed (116)` / `Tests 1386 passed (1386)`，且 `pnpm -s typecheck`、改动文件 eslint、新文件 dprint 均 exit=0；`display.test.ts` 中「表格选区被截断」用例同时断言 `summary` 不含尾注、`tooltip` 以 `…已截断，共 300 格` 结尾。

序号要单独在真浏览器里验：启动一个 harness 页后用 `playwright-cli -s=<session> run-code --filename=<脚本>` 跑 `page.context().newCDPSession(page)` + `cdp.send('DOMSnapshot.captureSnapshot', {computedStyles: []})`，读出每个序号徽标 `::before` 生成文本并 join 成 `"1,2,3,4,5"`；再 `eval` 里 `document.querySelector('.input').focus()` 后连按 Backspace 删掉第一条，重读必须是 `"1,2,3,4"`——只断言 `data-quote-indexed` 属性通过不算验证。
