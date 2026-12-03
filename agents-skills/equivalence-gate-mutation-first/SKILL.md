---
name: equivalence-gate-mutation-first
description: Use when claiming a rebuild or codegen matches the original and every gate is already green.
tags: ["verification", "equivalence", "decompile", "自习"]
---

# 等价门必须先证明它会红：时序指纹与往返自检

当「重建产物 vs 原始产物」的每一道门都绿着、却仍可能不等价时，先构造一个能在已知错误产物上判红的门，再修实现。本文给出两类判据：终态快照看不见的**时序行为**（fixed-time frame + 关闭 settle），以及生成代码的**往返自检**（用另一套独立实现把输出编译回输入形态）。它不负责写重建本身，也不替代字节门和符号门。

## 何时使用

- 触发语：「所有门都过了但我觉得哪里不对」「reviewer 指出某关行为不一样」「新增一个门」「把生成器的输出证明一遍」。
- 你有「已知错误」的旧产物（旧构建、旧录制、修正前的 JSON），可以拿来当阴性样本。
- Don't use for：还没有任何可对比基线的任务、纯人工看 UI 验收、单测能覆盖的纯函数逻辑。

## 工作流程

1. 先列出每个门实际比的是什么，以及它**看不见**什么。参考的状态门是「滚动到静止后取 DOM/存储/cookie/焦点/日志」：`async function settle(p, { quiet = 450, max = 6000 } = {})` —— 它看不见首个事件是否立即生效（节流）还是延迟生效（防抖），两者终态相同。
2. 让 runner 支持「按固定时刻拍」。在 `scripts/verify-states.mjs` 的两处补 `noSettle`：
   `else if (st.eval) { await p.evaluate(st.eval); if (!st.noSettle) await settle(p); }`
   `else if (st.snap) { if (!st.noSettle) await settle(p); const s = await p.evaluate(SNAPSHOT); ... }`
3. 事件用 JS 派发而不是真实鼠标，避免布局/坐标依赖（React 在根节点委托，`clientX/clientY` 取自事件参数）：
   `p.parentElement.dispatchEvent(new MouseEvent("mousemove", { bubbles: true, clientX: 400, clientY: 400 }))`（写在 `p.evaluate` 的字符串里，先按文案定位容器，找不到就 `throw`）。
4. 写「事件后 150ms」的帧，配一个 settled 帧做对照。节流 leading=true 会立即生效，防抖要等 500ms，150ms 正好落在两者之间：
   `{ eval: moveOnWatermark(400, 400), noSettle: true }, { wait: 150 }, { snap: "enter-150ms", noSettle: true }, { wait: 800 }, { snap: "enter-settled" }`，移出方向同理拍 `leave-150ms`。
5. **先跑已知错误的那一侧。** 参考：修正前构建 `wm-src-bug` 得到 `enter-150ms:none  enter-settled:WATERMARK  leave-150ms:WATERMARK`，正确侧是 `enter-150ms:WATERMARK  enter-settled:WATERMARK  leave-150ms:none`；`diff` 必须报 `RESULT: FAIL (2 snaps differ)`。门不红就回去改门，不要接着修实现。
6. 修实现后重新录制两侧，要求全量一致（参考：55 个场景 `197/197 snaps identical`），并把旧录制保留成阴性样本（`docs/compare/states/src-1.json.gz`）。
7. 稳定性：新场景单独重录 3 次，镜像自比与跨侧都必须 PASS；只比**共有场景**，缺场景不算差异。
8. 生成代码另加往返自检：用独立实现把最终输出编译回输入形态再逐语句比对。参考实现用 Babel 官方 JSX 插件（`@babel/plugin-transform-react-jsx`，`runtime: "automatic"`）把 prettier 排版后的 JSX 编译回 `jsx()` 调用，两侧做同样归一化（删注释/`extra`/`loc`/`start`/`end`，`ObjectProperty.shorthand = false`，把 `jsx/jsxs/Fragment` 与 `_jsx/_jsxs/_Fragment` 统一成同一标识符，去掉 import 与后加的别名声明），`generate(st, { compact: true, comments: false })` 后逐条顶层语句比字符串，失败时报「第 N 条顶层语句不同，首个差异在第 K 个字符」并给出两侧上下文。
9. 再对自检本身做变异测试，8 个用例必须有预期结果：`same` PASS、`attr value` FAIL、`space merge` FAIL、`space kept` PASS、`children order` FAIL、`key` PASS、`bool` PASS、`wrap text` PASS。参考：97 个文件、`211` 条顶层语句往返一致，8/8 变异用例符合预期。

## 陷阱

- **历史门之所以没抓到这个 bug，是参数巧合。** `settle` 默认 `quiet = 450`，而防抖 `wait = 500`：按默认等待拍照时防抖还没触发，于是「没触发的那一帧」被当成基线存了下来。看到「默认等待 < 被观测延迟」就要立刻怀疑这类门结构性失明。
- **只看终态的两个实现会收敛。** 节流与防抖的 DOM 终态一致，所以 `194/194` 通过并不等于还原正确；报告里必须写清这个门覆盖不到「事件后首帧」。
- **镜像自比报 `snap missing on A` 不是行为差异。** 参考：`mirror-4 vs mirror-5` 打印 `194/197 ... RESULT: FAIL (3 snaps differ)`，3 个差异全是新场景在旧录制里不存在。只比共有场景，或两侧重录。
- **一个从没红过的门不算证据。** 新门必须在已知错误产物上判红一次，并把那次录制留档；否则你无法区分「实现正确」和「门恒真」。
- **往返自检跑在 prettier 之后**，所以 prettier 的合法排版（`{" "}` 被并成裸空格、超宽属性被折行）会以真实差异的形式出现，那是检查在尽责，不是误报；要改的是生成器，不是归一化。
- **别用「给异常加归一化」来换绿灯。** 每次新增 N 类归一化都要登记（参考 README 只承认计时器读数、完成时间、资产哈希、旋转角、调用栈、TypeError 表达式文本 N1–N6），否则门会被自己磨平。
- **静态形状相同不等于语义相同。** 两个 ahooks hook 的函数体逐行相同，只差内部调用的 lodash 函数（`throttle` 会向 debounce 传 `maxWait: wait`，且 `leading/trailing` 默认 true）；要判定必须去看被调用的那个 vendor 函数体，不能靠调用点形状。

## 验证

新场景在修正前产物上 `RESULT: FAIL (2 snaps differ)`（`enter-150ms`、`leave-150ms` 两帧），在修正后全量 `197/197 snaps identical`，且该场景连跑 3 次镜像自比与跨侧均 PASS；生成器侧 `decompile --check` 打印 113 个产物逐字节一致并报告往返语句数（参考 211），8 个变异用例 PASS/FAIL 与预期逐条相符。
