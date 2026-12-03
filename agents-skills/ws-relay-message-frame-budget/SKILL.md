---
name: ws-relay-message-frame-budget
description: Use when a WebSocket relay caps message size and user-generated content must still fit one frame.
tags: ["ws-relay", "encoding", "frame-budget", "自习"]
---

# 中继单帧预算：先把用户生成内容压缩成定长字母表，再设总量上限

中继（自建 WebSocket 服务或宿主转发）通常对单条消息有硬上限，而画布笔画、操作日志这类用户生成内容会无限增长。做法是先确认上限常量，再设计一种每点固定 2 字符的紧凑编码，配合房主侧的总量上限，最后用「最坏情况状态必须装进一帧」的测试锁死预算。本文不负责传输层重连与心跳（那属于 transport），也不负责渲染质量与压感。

## 何时使用

- 触发语：「中继单帧有上限怎么办」「笔画/涂鸦发不出去」「状态太大被服务器踢掉」「加一个你画我猜/白板类玩法」。
- 内容规模由用户行为决定（画画、粘贴、连续操作），而协议层已有 `MAX_FRAME_BYTES` 之类的常量。
- Don't use for：消息本身很小（聊天文本）、可以改成多帧分片且中继支持分片、内容不需要跨端同步的纯本地渲染。

## 工作流程

1. 先去协议包里读出真实上限，不要凭印象：`import { MAX_FRAME_BYTES } from '@duo/protocol';`（本项目为 16 KB）。同时确认房主侧状态里除用户内容外还有什么（词、比分、历史），把它们的字节数从预算里先扣掉。
2. 定预算表再写代码：每个点 2 字符，`export const MAX_INK = 8000;`（≈4000 点）、`export const MAX_STROKES = 200;`、单条消息 `const MAX_CHUNK = 2000;`。这三个常量的关系必须是「一帧装得下、单条远小于一帧」。
3. 设计只含 `[0-9a-zA-Z-_]` 的 64 字符字母表，坐标归一化到 `0..999`，一笔编码成纯 ASCII 字符串，这样 JSON 序列化时不需要任何转义：
   `export const ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_';`
   `export const CANVAS = 1000;`
   格式：颜色(1) 粗细(1) 起点 x(2) 起点 y(2)，之后每点 dx(1) dy(1)，`export const MAX_DELTA = 31;`。
4. 起点用两次 6 位拆分：`export const encodeStart = (color, width, x, y) => `${color}${width}${ALPHABET[x >> 6]}${ALPHABET[x & 63]}${ALPHABET[y >> 6]}${ALPHABET[y & 63]}`;`，增量 `export const encodeDelta = (dx, dy) => `${ALPHABET[dx + 32]}${ALPHABET[dy + 32]}`;`。
5. 解码必须双向校验，否则一条恶意字符串就能画出画布外或无限长的笔画：先过正则 `const STROKE_RE = /^[0-5][0-2][0-9a-zA-Z_-]{4}(?:[0-9a-zA-Z_-]{2})*$/;`，再逐点累加并 `const inRange = (v) => v >= 0 && v < CANVAS;`，任何越界返回 `null`；追加片段单独用 `const DELTAS_RE = /^(?:[0-9a-zA-Z_-]{2})+$/;` 校验。
6. 客户端把大步拆成 ≤31 的多步，而不是截断丢点：`while (dx || dy) { const sx = clampDelta(dx); const sy = clampDelta(dy); s.d += encodeDelta(sx, sy); s.x += sx; s.y += sy; dx -= sx; dy -= sy; }`。
7. 房主侧二次校验（客户端校验不算数）：新起一笔走 `decodeStroke(d)`，追加走 `isDeltas(d) && decodeStroke(last)`，`last` 是 `s.strokes[s.strokes.length - 1] + d`。
8. 超限是**正常状态**不是错误：`const overflow = { ...s, open: false, full: true };`，把 `full` 放进 view，界面显示「画布满了，撤销几笔或清空后再画」。不要 `return gameError(...)`，否则手指没抬起时每 100ms 刷一次错误提示。
9. 写一条专门的最坏情况测试，断言编码后的完整状态（含词、比分、历史）序列化后小于 `MAX_FRAME_BYTES`：参考用例名「画布写满后不再接收，最大状态仍装得进中继单帧」。
10. 跑 `node --test games/draw-guess/test/*.test.ts` 与 `pnpm typecheck`，再 `pnpm test` 全量兜底。

## 陷阱

- **用 JSON 存点数组会在 16 KB 里只剩几百个点。** 每个数字至少 2–3 字符再加逗号，`[123,456]` 就 9 字节；改成每点 2 字符的字母表编码后同样预算能放约 4000 点。差距是量级，不是优化。
- **只压缩不设上限仍然会炸。** 编码再紧，用户也能画满一小时；`MAX_INK`/`MAX_STROKES` 必须在房主侧生效，客户端只做体验优化。
- **超限报错会变成错误风暴。** 画布满了之后画的一方手指还在移动，每 100ms 一条 `line`，一条 `gameError` 就是满屏红字。静默丢并置 `full`。
- **已结束的一笔继续追加也要静默。** `if (!s.open || s.strokes.length === 0) return s;` —— 返回同一个 state 引用，别返回错误。
- **行号偏移会让编辑落到错误的函数里。** 参考：本想替换 `line()` 里的校验行，`PUT 172.=172` 实际落在 `if (!cont) {` 之后，结果把 `decodeStroke` 校验连同行一起删掉、还留下一个假的分支；必须紧跟一次 `Read` 核对（`164-183` 行）再补一次 `PUT 172.=177` 修回来。改这种长文件时，编辑后立刻读回目标函数。
- **`EDIT_LINES_UNSEEN` 不是内容错误。** 提示「anchors reference lines never displayed」时先 `Read` 那几行再原样重发同一个 tag，不要猜内容改 tag。
- **别把上限散落在组件里。** 常量与编解码都放 `games/<game>/src/codec.ts`，规则层和 Board 层都 import 同一份，否则两边阈值漂移。

## 验证

`node --test games/draw-guess/test/*.test.ts` 输出 `ℹ pass 9` / `ℹ fail 0`，其中「画布写满后不再接收，最大状态仍装得进中继单帧」一条通过，说明最坏情况序列化后仍小于 `MAX_FRAME_BYTES`；`pnpm typecheck` 无输出错误，`pnpm test` 打印 `ℹ tests 67 / ℹ pass 67`。
