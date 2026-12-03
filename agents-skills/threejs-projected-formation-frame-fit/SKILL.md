---
name: threejs-projected-formation-frame-fit
description: Use when 3D particle formations overflow the page frame or sit behind body text.
tags: ["threejs", "webgl", "粒子", "布局", "smoke-test", "自习"]
---

# 把 3D 墨点/粒子形状收进 UI 画框（投影包围盒 + 着色器边缘淡出）

按视口量出「画框」（页边 + 页眉），把每个目标形状按**投影后**的包围盒（含倾角、转角、摇摆、透视）收进画框，再在绘制着色器里对越界点淡出兜底。本文只管「形状不越界、不压字」，不管滚动→形状序号的编排语义、不管加载策略与构建流程。

## 何时使用

- 触发语：「墨点跑出画框」「粒子穿到导航栏上面」「手机上有黑点飞出屏幕」「形状压到正文文字上」「滚到侧面那节就漏墨」。
- 现场条件：滚动驱动的 WebGL 场景（three.js / GPUComputationRenderer 一类），每个阶段有一组程序生成的目标形状。
- Don't use for：纯 2D canvas 粒子、需要真正遮挡/深度关系的场景、需要物理碰撞解算的场景。

## 工作流程

1. **画框从 DOM 量，不要写死像素。** 由页面左右页边 + 页眉高度算出 `{left, right, top, bottom}`，交给墨点场（本项目 `js/main.js` 量出画框后传给墨点场）；窄屏改版后重算，不要沿用桌面常量。
2. **包围盒要含姿态，不能只用原始半径。** 每个形状先定一个 `BODY` 包围盒（不含飘散细尾），再按倾角、转角、摇摆与透视算出实际投影包围盒；实测只用原始半径会低估 20%–30%。
3. **缩放因子一次算到底。** 以画框宽/高与投影包围盒比例取小者，乘一个安全系数，再回写形状矩阵；不要在各调用点零散乘 `0.95`，否则每加一处特效就要重调。
4. **按视口把形状放进文字留出的那半屏**，再按第 2–3 步收进画框（形状在屏幕上的落点与包围盒收紧是两件事，分开写）。
5. **绘制着色器兜底。** 绘制 pass 只读模拟结果：越界点按画框边缘 `smoothstep` 淡出或直接 `discard`，让越界表现为淡出而不是硬切一截；位置/速度仍在 GPU 浮点纹理里算。
6. **窄屏连续滚动换形时先退再回。** 旧墨点群后退、侧转，然后回到前景，避免过渡中途把新形状顶出画框。
7. **手机端单独处理**：按设备降粒子数；`viewport-fit=cover` 安全区；地址栏伸缩时重新量画框（`dvh` 或 resize 回调），并保证 `document.documentElement.scrollWidth === window.innerWidth`。

## 陷阱

- **只按未加姿态的半径算包围盒 = 假通过。** 正面静态截图看着在框内，滚到侧面那节才漏；必须叠加倾角/转角/透视后重算。
- **只在着色器里 `discard`、不做 CPU 侧收进画框。** 形状会被整块切掉一截，观感是「墨少了一半」，比越界更像 bug。
- **只取一帧做越界检查会漏。** 弹簧回弹与摇摆过冲只在部分帧越界，至少连续 6 帧取样。
- **无头软件渲染（SwiftShader）下帧率低，场景切换被拉长。** 测量前必须等场景归位：
  `await page.waitForFunction(() => !window.__stage?.enabled || (window.__stage.velocity === 0 && window.__stage.progress === window.__stage.target()), null, { timeout: 10000 });`
- **平滑滚动让 `scrollIntoView` 之后的测量落在中间态。** 先 `document.documentElement.style.scrollBehavior = "auto"`，再 `scrollIntoView({ block: "start" })`，并给淡入留固定窗口（本项目 3200ms）。
- **形状在画框内 ≠ 不压字。** 正文所占矩形要作为独立禁区断言「文字背后的墨量为 0」，1440×900 与 1024×768 都要过。

## 验证

`npm test`（起本地服务 + 无头 Chromium，66 项检查，截图落 `tests/artifacts/`）连续两次全绿，且输出里必须包含这些断言：零控制台错误、零失败请求、零外联；墨点场在跑并画在右半屏；1440×900 与 1024×768 下每节文字背后的墨量为 0；**连续 6 帧墨点都不出画框**；390×844 下页面宽度等于屏幕宽度、导航都在屏内、墨点不出画框、实践/方向/联系三节的文字从墨带下方开始。最后人工复核截图：宽屏 `1440x900-top` / `1440x900-contact` / `1440x900-process` 与 `mobile-hero` / `mobile-directions`。
