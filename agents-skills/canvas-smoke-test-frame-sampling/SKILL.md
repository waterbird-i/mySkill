---
name: canvas-smoke-test-frame-sampling
description: Use when canvas or WebGL smoke checks pass on builds that are visibly broken.
tags: ["测试", "自习"]
---

# Hardening Canvas / WebGL Smoke Checks

Turns flaky or toothless headless-browser checks over a `<canvas>` scene into assertions that fail on a genuinely broken build: multi-frame sampling, an ink-mass floor, a visibility alpha floor, and a mutation run that proves the check can fail. It does NOT tune the scene itself, does NOT replace a real-device pass, and does NOT prove frame pacing (GPU timings here are cost, not felt smoothness).

## When to Use

- Trigger phrases: "这组检查时好时坏", "检查全绿但页面上有问题", "把烟雾测试加严", "证明这个修复有效".
- A Playwright/Chromium smoke suite drives a particle/shader scene and you must state whether a change actually fixed a visual defect.
- Don't use for: DOM-only assertions (no canvas), or when the failure is a hard JS error / non-200 asset — read the console and network log first.

## Procedure

1. Read the suite before editing. `npm test` starts a local server plus headless Chromium and prints the check count; on this site it went `跑 66 项检查` → `跑 79 项检查`, screenshots land in `tests/artifacts/`.
2. Get a broken baseline, do not trust a green run. Keep the pre-change tree at `backups/<project>-pre-<topic>/` and run the same suite against it. Expect real failures; observed: the 66-check version failed 15 of its own checks once the assertions were tightened. If the old tree is all green, the check is weak, not the code.
3. Sample frames, not one frame. A single `requestAnimationFrame` grab is a coin flip: replace it with 6 consecutive frames and aggregate the worst frame. Maixmum over frames, then compare against the bound.
4. Add a mass floor so an empty canvas cannot pass. Require the ink to cover at least 0.3% of the frame in each of the 6 sampled frames; a blank or fully faded scene then fails instead of trivially "not overflowing".
5. Add a visibility floor for "visible". Treat a pixel as ink only when `alpha > 8` (0-255); anything fainter is invisible to the eye and must not be counted as a violation either.
6. Assert the frame edge itself, not the viewport. Shapes that sat at `1399/1440` were the real cause; a bounding-box test against the viewport passed while the shape was visibly clipping. Sample the projected body, then assert no visible ink crosses the frame's hard edge.
7. Mutation-run every new assertion. Revert the fix by hand and confirm the suite catches it: removing the shader edge fade produced 8 failures; removing the scroll-anchor compensation moved `#contact` by about 578–580 px. Record those numbers in the README next to the check list.
8. Compare page width against the screen, not against the window. `document.documentElement.scrollWidth === window.innerWidth` hides horizontal overflow because the overflowing element widens `innerWidth` too. Measure against the emulated viewport size (the old check missed a page stretched to 447–465 px on a 390 px phone).
9. Cover the touch sizes explicitly: `320×568`, `844×390`, `768×1024` plus `390×844`. Assert page width equals screen width, no title wraps, and every nav item is on screen.

## Pitfalls

- Green suite on the broken backup — the assertions are too loose. Go back to step 3, not to shipping.
- Counting faint pixels: without the `alpha > 8` floor, the fade-out tail reports constant overflow and you "fix" a non-bug.
- "Two layers cost 2x" from per-call medians. Wipes measured `0.71–1.04 ms` per layer across runs, ranges overlapping the baseline, so the honest claim is "each layer computes, but only draws one side, so the whole frame is not more expensive than rest" plus the caveat that the scenes differ.
- Reporting one run per configuration. Run before and after twice each and quote medians with ranges (1440×900@2 rest 2.1 → 1.7 ms; wipes 2.0 → 1.4–1.5 ms; 390×844@3 0.81 → 0.52 ms), all still far under the 8.3 ms 120 Hz budget.
- Headless mobile emulation cannot reproduce the address-bar collapse; say so instead of implying a real-device pass.

## Verification

`npm test` exits 0 with the new check count (79), and a single deliberate revert (delete the shader edge fade) drops it to at least 8 failures — that pair is the proof the checks are load-bearing.
