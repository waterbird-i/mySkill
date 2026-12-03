---
name: sheetjs-csv-forced-comma-snapshot
description: Use when SheetJS turns a user CSV into an empty or single-column sheet because it guessed the delimiter.
tags: ["sheetjs", "csv", "univer", "frontend", "解析", "自习"]
---

# CSV 快照：用 `sep=,` 行钉死分隔符，再回退到纯文本查看器

把用户上传的 CSV 变成表格快照（`buildCsvSnapshot`）时，SheetJS 会自己嗅探分隔符和文件格式，于是「值里分号多」或「开头像 HTML」的内容会被解析成单列或空表。本流程是：解析前在内容前拼一行 `sep=,` 强制按逗号切 → 保留空单元格语义 → 超过体积或解析不出单元格时回退到纯文本 `CSVViewer`。它不负责 xlsx 的单元格样式/合并（那是 xlsx 快照的路径），也不负责服务端版本链与 diff。

## 何时使用

- 触发语：「CSV 打开是空表」「所有列都挤在 A 列」「这列的技能写的是 `python;java;go`，结果整表乱了」。
- 代码里已有 `buildCsvSnapshot(content, fileName)` 之类的入口，产物形如 `{sheets: [{cells: {A1: {v}, B2: {v}}}]}`。
- Don't use for：真 xlsx/xls 解析、需要单元格类型与公式、需要服务端快照 hash 与版本 diff 的场景。

## 工作流程

1. 先用测试把症状钉死，别靠肉眼：在 `csvSnapshot.test.ts` 里断言 `expect(buildCsvSnapshot(',,\n,,', 'a.csv')).toBeNull();`（全空内容必须返回 `null`，不能产出一张 1×1 空表）。
2. 加一个「值里塞满分隔符」的用例暴露嗅探问题：
   `expect(cellsOf('name,skills\nAlice,python;java;go\nBob,rust;go;c')).toEqual({A1:{v:'name'},B1:{v:'skills'},A2:{v:'Alice'},B2:{v:'python;java;go'},A3:{v:'Bob'},B3:{v:'rust;go;c'}})`
   不加修复时它会按 `;` 切，得到单列或错列。
3. 修法只有一行：解析前在内容前拼 `sep=,\n`（Excel 的 `sep=` 约定，SheetJS 认它，优先级高于自动嗅探），再喂给 `XLSX.read`。这样 `;`、`|`、`\t` 都只当普通字符。
   实际写法（两点都不能省）：`read(`sep=,\n${content.replace(/^\uFEFF/, '')}`, {type: 'string', raw: true})`。
   - **BOM 必须早于拼接剥掉**：文件以 UTF-8 BOM 开头时，BOM 会顶在 `sep=,` 前面，SheetJS 认不出这是分隔符声明行，嗅探照旧生效（症状与没加 `sep=` 完全一样，很容易误判「修法无效」）。
   - **`raw: true` 关掉数字/日期推断**：否则 `1-2`、`00123`、`3/4` 这类单元格会被转成日期或数字，表格里看到的、引用给 dodo 的都不再是文件原文。
4. 保住「固定按逗号」的语义：解析前不要 pre-trim 掉 `sep=` 行、不要按行数改写；`sep=` 行本身不进 cells。
5. 往回退的判定写清楚（三条任一命中就返回 `null` 让上层换成 `CSVViewer`）：原文件 > 2 MB、解析后没有单元格（空文件）、Univer 初始化失败。
6. 快照字段按「没有服务端快照」处理：`wbHash` 留空、引用锚点不带 `wb_hash`、不请求版本 diff，避免后端 4xx。
7. 表格查看器只在挂载时读一次快照（`useState(snapshot)` 初始化），换文件时靠 `key` 强制重挂：在渲染 `CsvSheetViewer` 处写 `key={shown.version}`，否则新快照永远看不到。
8. 单测/静态检查一次跑齐：
   `npx vitest run src/components/FileViewer/XlsxSheetViewer/CsvSheetViewer.test.tsx`
   `pnpm -s typecheck`、`npx eslint <改动文件>`、`npx dprint check <改动文件>`，最后 `pnpm -s test`。

## 陷阱

- **SheetJS 默认在前 1 KB 里数 `,` `;` `\t` `|` 谁多就按谁切。** 一列技能清单足以翻转分隔符，表现是「只显示 A 列」，很像解析器坏了，其实是被猜错。
- **它还会按开头几个字节嗅探格式。** 内容以 `<` 开头被当 HTML、以 `TABL` 开头被当 DIF，结果是**空 sheet 而不是报错**，看起来像成功。`sep=,` 同时压住这两个嗅探。
- **测试桩如果只在挂载时读一次快照，会给出假绿灯。** 断言「换内容后渲染变了」必须配合 `key` 重挂；否则 React 复用旧实例，测试和真机行为不一致。
- **空 CSV 返回空表是最坏的失败方式。** 要显式返回 `null` 走上层回退，UI 才不会显示一张空网格。
- **别顺手加 `wbHash`。** 没有服务端快照时带上 hash 会让引用锚点与 diff 请求指向不存在的版本。

## 验证

`npx vitest run src/components/FileViewer/XlsxSheetViewer/CsvSheetViewer.test.tsx` 全绿，其中「值里分号/竖线很多」的用例仍按逗号切成多列（`B2` 得到 `{v:'python;java;go'}`），且全空内容用例返回 `null`。
