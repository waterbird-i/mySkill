---
name: office-artifact-editing-feasibility
description: Use when judging feasibility of turning a read-only office artifact preview into online editing.
tags: ["自习", "office", "可行性"]
---

# 只读文档预览升级为在线编辑的可行性分析

对一个已经有「预览 + 元素选区引用」的 office 产物链路（dodo 的 xlsx / pptx），在**不修改代码**的前提下给出可行性结论、分阶段实施方案和必须先定的前置项。它不做需求定义，不写实现代码，也不核实商业授权——所有成本估算与许可证信息一律标注「未核实」。

## When to Use

- 触发语：「Excel/PPT 在线编辑能不能做」「分析一下可行性和实施方案」「不修改代码，给个方案」。
- 已有只读预览（Univer 只读表格 / SVG deck 幻灯片），产品问下一步能不能让用户直接改单元格、改文字。
- Don't use for：已经在排期的实现任务（用编码阶段 skill）、前端渲染 bug、需要交付正式 SPEC 文档（那是方案阶段 skill 的活）、以及需要真机 benchmark 的性能验收。

## Procedure

1. 先定位链路，不要凭 skill 或组件名猜。两条 grep 一起发：
   `grep -rn "univer|pptx|xlsx|presentation|spreadsheet" frontend/src`（本次命中 51 个文件）；
   `grep -rn "pptx|xlsx|openpyxl|python-pptx|libreoffice|soffice" backend/app --include=**/*.py`
   （不限 `include` 时 60+ 命中里大半是 `backend/logs/app-*.log`，会把真实实现挤掉）。
2. 读三个决定可行性的实现点，缺一个结论就会错：
   - `frontend/src/components/FileViewer/XlsxSheetViewer/useUniverWorkbook.ts` — 只读靠 `await fWorkbook.getWorkbookPermission().setReadOnly();`（L171），文件内 By Design 注释写明 `setEditable(false)` 挡不住双击改值和 Delete。
   - `backend/app/service/asset/xlsx_snapshot.py` — `workbook_hash()` = `sha256(content).hexdigest()[:WB_HASH_LENGTH]`，`WB_HASH_LENGTH = 12`；`_detect_features()` 按 zip 部件名给出 `hasCharts` / `hasImages` / `hasPivot` / `hasExternalLinks`。
   - `backend/app/service/asset/ppt_deck.py` + `pptx_shapes.py` — manifest 里 `"versionNo": 0`（注释「一期没有 deck 版本表」），形状 id 为 `shape-{cNvPr/@id}`，`EMU_PER_PX = 9525`。
3. 确认版本链与回写通道是否存在，这决定工作量落在哪一端：
   - 版本链：`backend/app/database/models/task_output_file.py` 用同一 `file_path` 的多行记录当版本，方法已有 `insert_output_file` / `get_latest_output_file` / `get_output_content_hashes`。
   - 回写：`grep -rn "saveArtifact|updateArtifactContent|update_output_file|save_output_file"` 本次 **0 命中** ⇒ 当前没有产物写回接口，这是必须新建的部分，不要在报告里假设已有 PUT/PATCH。
   - 沙箱同步：`backend/app/service/sandbox_service.py:1141 async def write_file_async(self, file_path: str, content: Any) -> bool:`、`sandbox_workspace_manager.py:229`。
   - 路由落点：与 `ppt-deck-manifest` 同组，放 `backend/app/routers/bos_proxy.py`（`/api/v1/bos`）。
4. 先读已有 SPEC 再下结论，避免重复设计：`tasks/spec-xlsx-artifact-select-edit.md` 的 §2 关键决策、§9.1 验证结果、§13 二期（`PATCH /api/v1/bos/xlsx-cells/{bos_key}`，入参 `{wbHash, sheet, cells}`，`wbHash` 不一致返回 409）。
5. 分端给结论，先讲「难在哪」再给阶段：Excel 是「可行，难点在保存回原文件不丢内容」；PPT 是「有限编辑（改文字/移动/缩放/删除）可行，Office 级完整编辑要另起 OnlyOffice/Collabora 方向」。阶段表与实测数据见 `references/editing-phase-plan.md`。
6. 列出与编辑器无关的公共前置项（这部分才是真正工作量）：保存成新版本 + 内容哈希乐观锁；保存后**同步回沙箱**；与运行中 Agent 互斥（Redis 锁，key 集中到 `backend/app/config/redis_keys.py`）；下一轮把「用户手改过某文件、改了哪些」写进上下文（可直接复用现有 diff）；权限（仅任务所有者可编辑，分享/只读视图保持只读，上传附件与 `local-file` 一期不开放）；`featureWhitelist` 灰度开关。
7. 未定项单列一节并点名决策人：LibreOffice 重算放 doc-converter（`backend/app/service/asset/preview.py` 的 `/render-svg`，`DOC_CONVERTER_TIMEOUT_SECONDS = 130`）还是沙箱；PPT 的 SVG 源文件同步策略；第三方授权与部署成本。

## Pitfalls

- **删掉 `setReadOnly()` 不等于有了编辑器。** Univer 开源版没有 xlsx 导入导出（这部分在 `@univerjs-pro`），因此保存只能「前端提交稀疏补丁 `{wbHash, sheet, cells}` + 后端 openpyxl 写回」，不能设计成「Univer 导出整份 xlsx」。
- **只写 BOS 不同步沙箱 = 用户改动下一轮被 Agent 覆盖。** Agent 读的是沙箱里的旧文件，保存时必须 `write_file_async` 写回；并处理沙箱已回收时以 BOS 最新版为准。同理 `capture_outputs` 可能把用户存下的版本重复记成 Agent 产物，用 `get_output_content_hashes` 去重。
- **openpyxl 整读整写会丢图表、图片、透视表、外部链接缓存、宏。** 拦截条件直接用现成的 `features`，报告里必须写清「含这些内容的文件先禁止编辑或强提示」，并给降级路径（上一版本仍在 BOS 可下载）。
- **结构性操作放到最后。** `openpyxl` 的 `insert_rows` 不更新公式引用与合并区域，插入/删除行列、排序属于最高风险档，不要和「改值」排在同一阶段。
- **PPT 的真相源不是 pptx。** 技能把每页存成 `svg_output/NN_xxx.svg`（`DECK_SVG_DIR_NAME = "svg_output"`），pptx 只是导出物；预览优先内联 SVG（`_manifest_from_svg_files`），SVG 元素 id 与 pptx 形状 id 是两套。改 pptx 后预览和 Agent 下一轮都会漂移——必须先选「把 deck 标记为 SVG 已过期、之后统一走 pptx 渲染」或「改 SVG 源文件再回沙箱重导出」，不要两头都改。
- **`versionNo` 固定 0** 意味着引用锚点里的 `deck_version` 现在区分不了版本，别在报告里承诺「按版本号定位到用户当时看到的那一版」。
- **只读实例上装了 `BeforeUndo` / `BeforeRedo` 取消钩子**，转成可编辑后这些钩子会吞掉用户撤销。本会话只复现过一次（程序写入高亮后 Cmd+Z 把高亮撤掉），当成已知风险写进验证项，不要当结论。
- **别把估算写成事实。** 「E1 约 2–3 周」是未扣 E0 结果的粗估；许可证也要标「需核实」（记忆值：OnlyOffice 社区版 AGPL、PPTist AGPL、Collabora MPL 或商业版），写清「未核实」。
- **用户说「不修改代码」时，报告开头就要声明「没有改代码、没有跑测试」**，不能拿 SPEC §9.1 的历史验证数据冒充本轮验证。

## Verification

回复同时回答 Excel 与 PPT 两端，且每端都点名到具体文件与常量（`setReadOnly()` 所在文件、`workbook_hash` 的 12 位、`"versionNo": 0`、`PATCH /api/v1/bos/xlsx-cells/{bos_key}` 与 409），并单列「未定事项 + 需要谁决策」；若用户要求不修改代码，报告必须明确写出未改代码、未跑测试。
