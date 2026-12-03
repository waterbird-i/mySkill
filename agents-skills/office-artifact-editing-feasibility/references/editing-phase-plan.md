# 编辑化方案模板：现状对比、公共能力、分端阶段

用于回答「xlsx / pptx 在线编辑能不能做、怎么做」。数据来自 dodo 2026-10-29 的实现与验证记录，换项目时按同样位置重新取值，不要照抄数字。

## 1. 现状对比表（先给这张，结论才有依据）

| 方面 | Excel | PPT |
|---|---|---|
| 前端渲染 | Univer 1.2.0 开源版本身就是表格编辑器，现在靠 `setReadOnly()` 并关掉 toolbar / formulaBar / contextMenu 来只读 | 每页一张 SVG，元素可选靠叠一层形状包围盒热区（`PptShape.id/x/y/w/h/rot`）；前端没有可编辑的幻灯片数据模型 |
| 后端解析 | openpyxl 出结构化快照，带 `wbHash` 与单元格级 diff（`MAX_DIFF_CHANGES_PER_SHEET = 2_000`），能探测 openpyxl 会丢的能力 | `pptx_shapes` 导出形状 id / 包围盒 / 文本；页面外观来自技能内联 SVG，或 doc-converter（LibreOffice）`/render-svg` |
| 版本 | 复用 `task_output_files` 同一 `file_path` 的多行记录，diff 已用上 | manifest `versionNo` 固定 0，无版本概念 |
| 已有规划 | SPEC §13 二期 `PATCH /api/v1/bos/xlsx-cells/{bos_key}` + `wbHash` 冲突 409 | 无 |
| 限额（决定编辑范围） | `MAX_XLSX_SNAPSHOT_BYTES = 20MB`、`MAX_SNAPSHOT_CELLS_PER_SHEET = 100_000`、`MAX_SNAPSHOT_SHEETS = 20`、`SNAPSHOT_TIMEOUT_SECONDS = 20` | `MAX_DECK_SLIDES = 200`、`MAX_SLIDE_SVG_BYTES = 2MB`、`MAX_DECK_SVG_TOTAL_BYTES = 20MB`、`MAX_PPTX_BYTES = 50MB` |

## 2. 公共前置能力（与用哪个编辑器无关）

1. 保存成新版本：插入一条 `TaskOutputFile`，`file_path` 不变，复用现有版本链与 diff；内容哈希做乐观锁，不一致 409。
2. 同步回沙箱：`sandbox_service.write_file_async`；沙箱已回收则以 BOS 最新版为准。
3. 与运行中 Agent 互斥：任务运行中禁止编辑，或按文件加带 token 的 Redis 锁（key 定义在 `redis_keys.py`）。
4. 让 Agent 感知用户改动：下一轮注入「用户手动修改了 X，主要改动 …」（可用现有 diff 生成）。
5. 权限：仅任务所有者可编辑；分享 / 只读视图保持只读；上传附件与 `local-file` 一期不开放。
6. 灰度：挂 `featureWhitelist` 开关，出问题关开关即回到只读，不涉及数据回滚。

## 3. Excel 阶段与实测依据

选型：Univer 只负责编辑交互，保存提交补丁，后端 openpyxl 改原文件 + LibreOffice 重算。

| 阶段 | 内容 | 关键点 |
|---|---|---|
| E0 技术验证 | 能否可靠捕获修改（单元格值事件 / 命令执行事件）；Univer 前端公式结果与 LibreOffice 重算是否一致；openpyxl 打补丁后的保真度；重算放 doc-converter 还是沙箱、耗时多少 | 任一项不通过就要调整整体方案 |
| E1 单元格编辑 | 打开编辑模式（公式栏 + 精简工具栏）；修改在前端累积，保存提交 `{wbHash, sheet, cells}`；后端写入、重算、存新版本、同步沙箱 | 含图表/图片/透视表时禁止编辑或强提示（用 `features`）；被截断的 sheet 只允许改已加载区域 |
| E2 结构操作 | 插入删除行列、排序、增删 sheet | `openpyxl` 不更新公式引用与合并区域，需自己补或直接改 sheet XML，风险最高，最后做 |
| E3（可选）高保真 | 直接改 sheet XML 打补丁，不经 openpyxl 完整读写 | 能保住图表/图片/透视表，工作量看 E1 被拦截文件的占比 |

V4 实测（M4 本机，openpyxl 3.1.5）：5 万格快照 0.63–0.73 s，JSON 1.16 MB / gzip 154 KB，前端挂载 37 ms，滚动帧 P95 8.9 ms；20 万格 2.7–3.4 s、JSON 4.9 MB / gzip 633 KB、挂载 85 ms。结论是格数上限先压到 10 万，等网关确认压缩再放宽。

V3 包体积：首屏 JS 不变（gzip 272 KB，仅 React + antd）；打开表格时懒加载 preset 模式 gzip 1,747 KB、精简插件模式 1,619 KB、CSS 17 KB。

## 4. PPT 三条路线

| 路线 | 保真度 | 成本 | 与现有引用功能 |
|---|---|---|---|
| A. 在现有预览上做有限编辑（推荐先做） | 高（直接改原 pptx） | 中 | 完全复用 |
| B. PPTist 一类网页编辑器 | 低（导入导出靠转换，有损失） | 中高 | 需重做 |
| C. OnlyOffice / Collabora（iframe + WOPI） | 最高，Excel 也能一起覆盖 | 高：部署、运维、授权 | 基本失效，要靠插件 API 重接 |

路线 A 的阶段：P0 验证（python-pptx 改文字后格式能否保住，沿用首个 run 的格式；`/render-svg` 单页重渲染耗时；SVG 与 pptx 不同步怎么处理）→ P1 改文字（形状热区上叠 contentEditable，提交 `{hash, slide, shapeId, text}`，后端改 pptx、出新版本、重渲染该页）→ P2 几何操作（移动/缩放/删除/层级，改 `xfrm`，旋转与组合形状要换算坐标）→ P3 新增元素（文本框、图片、复制页——此时应重新评估是否转路线 C）。

## 5. 建议顺序

1. 先做公共能力 + Excel E0/E1：编辑器现成，解析、哈希、diff 都已具备，性价比最高。
2. PPT 先做 P0 + P1（改文字），同时把 SVG 源文件不对齐的策略定下来。
3. 明确要 Office 级完整编辑时，把 OnlyOffice / Collabora 作为独立方向评估（部署、授权、引用功能能否接回），不要与上面几步混做。
