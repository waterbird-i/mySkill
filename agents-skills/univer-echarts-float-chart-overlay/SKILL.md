---
name: univer-echarts-float-chart-overlay
description: Use when a Univer xlsx viewer must overlay Excel charts with ECharts without breaking cell selection.
tags: ["dodo", "frontend", "univer", "echarts", "xlsx", "charts", "自习"]
---

# Univer 只读表格里叠加 ECharts 图表

在基于 Univer 的只读 xlsx 查看器里把后端提取出的图表数据画成 ECharts，并用 Univer 的浮动 DOM 机制钉在锚点单元格上，同时保证选区引用链路不受影响。本文只覆盖「已有图表数据 → 前端渲染」这一段（含后端提取的字段约定与限额）；它不负责把 Excel 图表像素级还原、不负责图表编辑、也不负责把图片/透视表等其他 `features` 渲染出来。

## 何时使用

- 触发语：「xlsx 里图表能不能显示出来」「表格预览把柱状图/饼图画出来」「图表锚点超出数据范围后工作簿打不开」「切 sheet 后图表消失」。
- 已有快照 sheet 数据里能拿到 `charts`（或正准备加），需要前端浮层渲染 + 选区共存。
- Don't use for：只读预览的其他 `features`（图片、数据透视表、外部链接）、图表拖拽缩放/编辑、Excel 外观还原、选区引用本身的采集与上报（那是 `univer-readonly-xlsx-viewer` 的范围）。

## 工作流程

1. **后端提取收敛到一个模块**：`backend/app/service/asset/xlsx_charts.py` 暴露 `extract_sheet_charts`，把柱状/条形、折线、面积、饼/环形、散点图写进 sheet 的 `charts`；其余类型只累加到 `unsupportedCharts` 计数，不要为了「都能画」硬塞。限额写死在提取侧：每 sheet ≤ 20 张、每图 ≤ 20 个系列、每系列 ≤ 1,000 点。数据优先取单元格缓存值，缺失时回退图表自带缓存。
2. **快照缓存 key 必须升版**：`xlsx_snapshot.py` 的缓存 key 从 `v1` 升到 `v2`，否则 24 小时内命中的旧快照里根本没有 `charts` 字段，表现是「代码没问题但图表永远不出现」。
3. **类型先定 anchor**：`frontend/src/interface/xlsx.ts` 增加 `XlsxChart`：`{type, title, anchor: {from: {row, col, rowOff, colOff}, to, width, height}, categories, series}`。`to` 为 `null` 表示单单元格锚点，只能靠 `width/height` 像素估算覆盖范围。
4. **转换层是纯函数**：`chartOption.ts` 负责 图表 → echarts option，配 `chartOption.test.ts`。只还原类型、标题、数据、堆叠方式；配色、字体、刻度不还原，别在测试里断言这些。
5. **浮层组件**：`SheetChart.tsx` 用 Univer 开源的 `@univerjs/preset-sheets-drawing` 的 `addFloatDomToRange` 把 ECharts 实例浮在锚点单元格上，随滚动移动；`allowTransform: false` 关掉拖动缩放。echarts 懒加载，且只 `use` 用到的图表类型（按需注册），否则首屏包体明显变大。
6. **补足锚点范围：`workbookData.chartsExtent`**。返回 `{rows, columns}`：无图表 `{rows: 0, columns: 0}`；双单元格锚点取 `to` 再各留 2 行 2 列（`to.row 16 / to.col 22` → `{rows: 18, columns: 24}`）；单单元格锚点按像素估算（行高按 20、列宽按 64，`from.row 1 / from.col 14 / 400x300` → `rows ≥ 1 + ceil(300/20)`、`columns ≥ 14 + ceil(400/64)`）；多图取最大范围。`buildWorkbookData` 建表时用这个上限，锚点单元格才一定在表内。
7. **挂载时机在 `useUniverWorkbook.ts`**：工作簿建好后挂当前 sheet 的图表；**每次切 sheet 都要重挂**（浮动 DOM 切 sheet 后不会保留）；主题切换后也重挂。单张图表挂载失败只 `try/catch` 跳过它，不能让整个查看器回退成旧预览。
8. **提示文案并入现有 notices**：`index.tsx` 的 `notices` 数组加一条
   ``activeLoaded?.unsupportedCharts ? `此表有 ${activeLoaded.unsupportedCharts} 张图表（类型暂不支持）未显示，完整内容请下载查看` : null``
   与既有的 `features` 提示、行截断提示同处渲染，并在提示语里注明「图表已可预览，提示针对修改」。
9. **同步文档**：`frontend/src/components/FileViewer/XlsxSheetViewer/README.md` 增加「图表」小节，写清限额、缓存 key `v2`、`allowTransform: false`、切 sheet 重挂、`chartsExtent` 的存在理由、以及「图表盖住的单元格点不到 / 图表不可引用」。
10. **ECharts 6 兼容**：`containLabel` 在 6 里已弃用，需补上兼容特性注册（`use([...])` 里带上对应 feature），否则控制台告警、布局可能和 5 不一致。
11. 临时验证页用完即清：`mv harness-tmp $PI_SCRATCH_DIR/harness-tmp-used`，`pkill -f "vite --port 5201"`。

## 陷阱

- **锚点超出数据范围会让工作簿创建失败并静默回退旧预览。** 页面看起来「只剩旧版预览」，很容易误判成图表组件的问题；真正原因是锚点单元格不在表内。修正方式就是 `chartsExtent` 多开行列，不要去改 `addFloatDomToRange` 的调用。
- **切 sheet 后图表消失 ≠ 渲染 bug。** 浮动 DOM 不随 sheet 保留，必须在每次切 sheet 时重挂；只在一个 sheet 上验证通过，提交就会翻车。
- **缓存 key 不升版等于没做。** 旧快照 24 小时内一直命中，本地看是「偶尔有图表」，线上是「一直没有」。
- **公式从未重算过时图表系列为空。** 没有缓存值又没有图表自带缓存时，系列就是空的——这是数据限制，要在交付说明里写清，不要在前端补假数据。
- **图表盖住的单元格点不到，从图表上开始的拖选不会触发选区。** 图表背后的数据区域若在图表外仍可照常框选引用；图表本身不可引用、不可编辑。这是可接受取舍，但要写进交付说明，不要当成 bug 去改选区上报。
- **新增依赖可能被 `skip-worktree` 吞掉，而且 `git diff` 会替它撒谎。** 若 `frontend/package.json` 被设成 `skip-worktree`（`git ls-files -v` 首字母 `S`），`git status --short`、`git diff`、甚至 `git diff HEAD -- frontend/package.json` 全都报「无改动」，本次真新增的 `echarts 6.1.0`、`@univerjs/preset-sheets-drawing` 就这样藏了一整轮。可靠的检测是比较对象哈希而非 diff：`git hash-object frontend/package.json` 与 `git rev-parse :frontend/package.json` 不相等即说明工作区有隐藏改动（本次 7 个 `S` 文件：`.gitignore`、`frontend/.gitignore`、`frontend/.eslintrc.cjs`、`frontend/package.json`、`frontend/vite.config.ts`、`package.json`、`pnpm-lock.yaml` 全部不等）。只对要提交的那一个取消：`git update-index --no-skip-worktree frontend/package.json`，随后 `git ls-files -v frontend/package.json` 应显示 `H`。新增的本地目录别写进 `.gitignore`——它自己就是 `S` 且有本地改动，按仓库既有约定追加到 `.git/info/exclude`（该文件里已有注释「用 .git/info/exclude 而非 .gitignore，避免忽略规则本身被提交」），`git check-ignore -v backups/` 应打印 `.git/info/exclude:32:backups/`。同时留意 `pnpm-lock.yaml` 里 pnpm 版本带来的 `libc:` 行格式噪声（本次 18 处），别把整段当成真实变更 review。
- **只断言 canvas 存在会漏掉空画布。** 采样时读 `canvas.width/height`，`0x0` 的画布说明浮层挂上了但没尺寸。
- **`numeric()` 必须处理 boolean。** 后端 `_clean_value`（`xlsx_charts.py:66-72`）对 `None` 与 `bool` 原样返回，`XlsxChart` 类型也声明了 `boolean`；前端只认 `typeof value === 'number'` 会把引用 TRUE/FALSE 单元格的点静默置 null。按 Excel 语义先判布尔：`if (typeof value === 'boolean') return value ? 1 : 0;`，并补单测 `expect(option.series[0].data).toEqual([1, 0])`。
- **`echartsPromise ??= loadEcharts()` 会把 rejected promise 永久缓存。** 一次动态导入失败（弱网、分包下载中断）后，本会话后续所有图表都不再重试，切 sheet / 切主题重挂也无效，只剩一条 console.error。改成 `async function getEcharts()`，`try { return await loading } catch (error) { echartsPromise = null; throw error }`，即失败时清缓存再抛。
- **`normalizeStacked` 的 totals 长度不能取 `chart.categories.length`。** 后端 `_build_chart` 在系列无 `cat` 引用、引用 sheet 缺失时 `categories` 就是 `[]`（`chartOption.test.ts` 的「缺失分类名用序号」也以 `categories: []` 为合法输入），此时 `totals[index]` 越界为 undefined，`!totals[index]` 为真 → percentStacked 整图空白，而同一数据在 stacked / clustered 下按序号分类名正常渲染。抽 `categoryCountOf(chart) = Math.max(chart.categories.length, ...chart.series.map(i => i.values.length))`，让 totals 与类别轴共用同一长度。
- **`chartsExtent` 单单元格锚点要把 `anchor.from.rowOff/colOff` 算进去**：`anchor.from.row + Math.ceil(((anchor.height ?? 0) + anchor.from.rowOff) / MIN_ROW_PX)`，列同理用 `MIN_COLUMN_PX`。但不要顺手改 `MIN_ROW_PX = 16` / `MIN_COLUMN_PX = 40` 这两个下限——`workbookData.test.ts` 用 20 / 64 做 `>=` 断言，下限本来就偏保守，被 `+2` 行列兜住，改常数只会让断言失去意义。
- **`_read_ranges` 的 `MAX_SCAN_ROWS` 只限跨度、不管起始行，挡不住远行引用。** values 版工作簿是 `load_workbook(io.BytesIO(content), data_only=True, read_only=True, keep_links=False)`（`xlsx_snapshot.py:295`），openpyxl 3.1.5 的 `ReadOnlyWorksheet._cells_by_row` 从 XML 第一行 `parser.parse()`、到 `idx > max_row` 才 break，`min_row` 只影响输出不跳过解析——成本是 O(high) 而不是 O(high-low)。所以 `high = min(max(ref.max_row ...), low + MAX_SCAN_ROWS - 1)` 对「起始行本身就在 50 万行」的引用毫无作用，且该 values 表此前已被 `_read_cells` 完整解析过一次。修法是整条跳过并回落图表自带缓存：`if ref.min_row > MAX_SCAN_ROWS: continue`，配注释写清 O(high) 的理由。这类修复对外输出不变（越界引用本来就回落缓存），写不出可区分修复前后的断言，靠既有 `test_xlsx_charts.py` 回归并在交付说明里讲明。
- **`_sheet_bounds` 合并重构后空表会少读 1 行 1 列。** 旧 `_content_extent` 以 `max(1, ...)` 为基数，合并成扫 `ws._cells` 后 `content_row` 从 0 起算，纯样式 / 空 sheet 上就少了 1 行 1 列。修正为 `max_row = min(ws.max_row, max(1, content_row) + STYLE_ONLY_EXTRA_ROWS)`（列同理）。
- **改 `ConversionError` 文案前先 grep 断言。** `doc-converter/test_concurrency.py:208` 断言了 `self.assertIn("did not produce a PDF", str(ctx.exception))`，直接换成 `did not produce {output_type} output` 会打断既有测试。用 `article = "an" if output_type.lower() == "xlsx" else "a"` 修 `a xlsx` 这个冠词错误，同时保住 `an PDF` 原文案。

## 验证

- `cd frontend && pnpm typecheck` 通过；`npx eslint src/components/FileViewer/XlsxSheetViewer src/interface/xlsx.ts` 无输出；`npx vitest run src/components/FileViewer` 全绿（含新增 `chartOption`、`chartsExtent` 用例）。
- 后端：`cd backend && PYTHONPATH=. ../venv/bin/python -m pytest tests/unit/test_xlsx_charts.py` 通过，`ruff` 通过，新增 Python 文件 docstring 检查 0 缺失。
- 浏览器实证：临时页挂真实 `XlsxSheetViewer`，`document.querySelectorAll('canvas')` 的数量与尺寸随 sheet 切换变化（无 `0x0`）；切到另一个 sheet 再切回，图表仍重新挂载；在图表外的数据区拖选仍能上报引用。
