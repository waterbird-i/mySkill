---
name: learning-checkpoint-feedback
description: learning-skill/plus 补充：生成课程笔记时用 Obsidian callout 生动排版；用户说"检查/批改/答完了"时把彩色逐题评价写回课程文件。
tags: ["自习"]
---

# Learning Checkpoint Feedback（学习笔记生动化 + 检查站评价落档）

本技能是 `learning-skill` 与 `learning-skill-plus` 的补充规则，两者任一被使用时都一并遵守。所有输出使用中文，语法遵循 Obsidian Flavored Markdown（参考 `obsidian-markdown` 技能）。

## When to Use

- 生成新课 `XX_标题.md`、补充课 `XXb_补充.md`、复习笔记时 → 执行「A. 生动生成笔记」。
- 用户说"检查 / 批改 / 答完了 / 检查站回答完了"，答案写在课程文件里 → 执行「B. 评价写回文档」。
- 两种场景都要同时更新 `进度.md`（以及 plus 版的 `错题与遗漏.md`、`复习计划.md`，若存在）。

## Procedure

### A. 生动生成笔记

1. 文件顶部加 frontmatter：

```yaml
---
title: 第 N 课：标题
date: YYYY-MM-DD
tags:
  - learn/主题
  - lesson
---
```

2. 正文按 learning-skill 的课程结构写，但用 Obsidian 语法增加层次和颜色：
   - 核心定义 → `> [!info] 一句话定义`
   - 类比 / 生活例子 → `> [!example] 打个比方`
   - 常见误区 → `> [!danger] 常见误区`
   - 小技巧 / 工程经验 → `> [!tip]`
   - 苏格拉底追问 → `> [!question] 先想一想`，答案可用折叠 `> [!question]- 点开看答案`
   - 小结 → `> [!abstract] 小结`
   - 最关键的一两句用 `==高亮==`，每节不超过 3 处，避免满屏黄。
   - 流程/循环/关系用 mermaid 图（`flowchart LR` 或 `sequenceDiagram`）。
   - 关联已有课程用 wikilink：`[[01b_State是什么]]`、`[[进度]]`。
3. 检查站题目保留普通编号列表，每题下方留空行给学习者作答。

### B. 评价写回文档

1. 获取日期（不要猜）：

```bash
date +%F
```

2. 用 `Read` 读完整课程文件，拿到最新内容与 tag；学习者的原始答案一字不改。
3. 在每题答案正下方**先空一行**，按结果插入一个 callout：

```markdown
> [!success] 评价（YYYY-MM-DD）：✅ 达标
> 说明，关键结论用 ==高亮==。

> [!warning] 评价（YYYY-MM-DD）：⚠️ 小偏差
> - ✅ 做对的点
> - ❌ 遗漏/偏差，关键词用 ==高亮==，并给出更完整的说法

> [!failure] 评价（YYYY-MM-DD）：❌ 未达标
> 错在哪里 + 正确理解 + 一个换角度的例子。
```

   未作答的题用 `> [!todo] 评价（YYYY-MM-DD）：⏳ 未作答`。
4. 最后一题之后追加汇总：

```markdown
> [!abstract] 检查结果（YYYY-MM-DD）
> - **掌握程度**：==完全掌握 / 基本掌握 / 部分理解 / 尚未理解==
> - **亮点**：……
> - **关键偏差**：……
> - **下一步**：……
```

5. 用一次 `Edit` 写入所有评价块（不要逐题多次编辑）。
6. 更新 `进度.md`。先 `Read` 将要改的行（当前课程、课程表、答题记录、`## 关键误区记录`、`## 下一步计划`），再 `Edit`；改完再 `Read` 误区与待复习的边界。日期只用上面 `date +%F` 的输出（本例 `2026-10-08`），不要猜，也不要留着旧的最后学习日期（本例改前仍是 `2026-09-30`）。
   - `- 当前课程：` 指到下一课；
   - 课程表该行改成已完成和本次掌握程度，例如 `| 02 | LLM API、消息结构与状态 | 已完成 | 基本掌握 | 复写一次状态对象，再进入第 3 课 |`（改前是 `进行中 | 待判断 | 阅读并回答检查站`）；
   - 答题记录追加一行，含课次、题号结论和掌握程度；
   - 新误区只追加在 `## 关键误区记录` 最后一条后面；
   - `- 最后学习日期：` 与 `## 下一步计划` 同步到同一天。
7. 聊天回复给出简短逐题结论，并说明已写入哪个文件。

## Pitfalls

- callout 紧贴编号列表会被吞进列表项 → 前后必须各留一个空行。
- 已有旧评价时不要覆盖，按新日期追加新的 callout，保留学习轨迹。
- 高亮滥用会失去重点；每个评价块最多 1–2 处 `==…==`。
- 不要为了鼓励把 ⚠️ 改成 ✅；判定仍按 learning-skill 的掌握度表。
- callout 类型拼写必须是 Obsidian 内置类型（success/warning/failure/abstract/info/example/tip/danger/question/todo），拼错会退化成默认蓝色 note。
- 改从未 `Read` 过的行会失败：`EDIT_LINES_UNSEEN`，`anchors reference lines never displayed (7). The current content is inlined; retry the same tag unchanged`。用报错里内联的原文、同一个 tag 重试，不要猜行号。
- Edit 新增行丢掉行首 `+` 会整段失败：`EDIT_PARSE_FAILED`，`body or context row without a header at op line 11`。失败例是裸行 `- 状态对象要按**本次任务**生成，照抄模板会让字段变成空壳。`。另一次是 `body or context row without a header at op line 12: - \`requires_confirmation\` 由==系统规则兜底==：模型只能建议，系统只能升级风险、不能被模型降级。`。这不是文件已写上。
- 同一插入间隙不能叠两个 op：`PUT >98:` 再加 `PUT 99.=99:` 报 `EDIT_RANGE_INVALID`，`two ops target the same insert gap (index 98)`。改用互不重叠的行锚（本例 `PUT >87:` / `PUT >89:` / `PUT >91:` / `PUT 99.=99:` / `PUT >100:`），一次 Edit 写入全部评价块。
- `Edit` 返回 `status: modified` 仍可能删掉标题。用 PUT 换掉 `## 待复习概念` 时，新误区会掉进待复习列表，标题从 diff 里消失。误区只追加在 `## 关键误区记录` 下；若已经删掉，先删错位条目，再把 `## 待复习概念` 补回待复习列表之前。

## Verification

- 用 `Grep` 在课程文件中搜 `\[!(success|warning|failure|todo)\] 评价`，数量应等于检查站题数。
- 用 `Grep` 搜 `\[!abstract\] 检查结果`，本次日期应出现 1 次。
- 用 `Read` 抽查一处 callout：上一行为空行、学习者原答案未被改动。
- `进度.md` 的答题记录和 `- 最后学习日期：` 都是本次 `date +%F`（本例 `2026-10-08`）。
- `Read` `进度.md`：`## 关键误区记录` 与 `## 待复习概念` 两个标题都在，新误区在前者下面、不在待复习列表里。
