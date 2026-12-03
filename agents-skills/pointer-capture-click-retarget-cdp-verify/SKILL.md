---
name: pointer-capture-click-retarget-cdp-verify
description: Use when a click listener on a child never fires after pointerdown calls setPointerCapture in a web or Tauri renderer.
tags: ["pointer-events", "cdp", "headless-chrome", "tauri", "自习"]
---

# Pointer capture swallows child click listeners; prove it with headless Chrome

Diagnoses and fixes the case where a renderer handler works when called directly but never runs from a real mouse click, because `pointerdown` calls `setPointerCapture` on a parent surface. It also gives the headless-Chrome (CDP) checks that show the fix works. It does NOT cover packaging, Electron focus gates (see `electron-cdp-focus-gated-repro`), or Tauri host-side (Rust) bugs.

## When to Use

- Trigger phrases: "点击没反应但直接调函数是好的", "click 监听收不到", "拖动和点击都挂在宠物上，点击不触发", "npm test 全绿但真点没效果".
- Typical shape: `surface = nodes.stage || nodes.pet`, `surface.addEventListener("pointerdown", ...)` calls `surface.setPointerCapture(event.pointerId)`, and a separate `nodes.pet.addEventListener("click", ...)` does the reaction.
- Don't use for: handlers that fail with a thrown exception (read the `Runtime.exceptionThrown` message first), or pages where nothing calls `setPointerCapture`.

## Procedure

1. Separate logic from the event path. In the page, call the handler directly (here `window.MOYU_PET_LIVE.tap(...)`). If the expected class appears (`pet-act act-squash`), the logic is fine and the event path is the problem.
2. Trace which events reach the element. Before dispatching the click, attach listeners for `['pointerdown','pointerup','click','mousedown']` on the element and push `type:target` strings into `window.__trace`. The failing run printed `trace: ["pointerdown:svg","mousedown:svg"]`: no `pointerup` and no `click` reached `.pet`.
3. Cause: after `setPointerCapture`, later pointer events and the resulting `click` are retargeted to the capturing element (`.pet-stage`), so a listener on the child `.pet` never sees them.
4. Fix: attach the `click` listener to the same element that captures (`surface.addEventListener("click", ...)`), and leave a comment saying why. Do not remove the capture; dragging needs it.
5. Rebuild the dist copy before re-running the browser check: `node tools/build-web.js` (copies every file under `renderer/` into `dist/`, so a new script only needs a `<script src=...>` tag in `renderer/index.html`).
6. Headless run: spawn `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` with `--headless=new` and `--remote-debugging-port=<PORT>`, open `dist/index.html`, and inject a stub of the host bridge before page scripts run. The stub must expose the same members as `src-tauri/bridge.js` (`load`, `save`, `setMode`, `dragStart`, `dragTo`, `dragEnd`, `hide`, `setSheet`, `quit`, `idleSeconds`, `skinsList`, `onMode`, `onFlush`, `flushed`, `onPower`). Real input comes from `Input.dispatchMouseEvent` (`mousePressed`, `mouseMoved`, `mouseReleased`, `clickCount: 1`).
7. Click three times in a row with about 120 ms between them and record the actor class after each. Expect the third to carry the combo action (`pet-act act-spin`).
8. Keep the scripts and Chrome profile in `$PI_SCRATCH_DIR`, not in the repo, and confirm `git status --short` shows only intended files.

## Pitfalls

- Unit tests and `node --check` pass while the real click does nothing. Only a real mouse event through CDP reproduces it.
- `element.className` on an SVG node is an `SVGAnimatedString`, which prints as `[object Object]` in check output. Read `getAttribute('class')`.
- A transient action class is removed after about 460 ms, so a sample taken after a `sleep` shows plain `pet-act` and reads as a failure (`✗ 拖动时蹬腿（act-twitch）  pet-act`). Install a class-change recorder before the gesture, then assert on the recorded list (it captured `pet-act act-twitch | pet-act`).
- "Is it at the wall" must be computed from the pet body rectangle, not the stage. In the mini window `.pet-stage` measured `width 498` of `innerWidth 500`, so a stage-based `dockedEdge()` returned `left` at all times and suppressed the drag animation. Use `petBodyRect()` from `getBBox` and compare with a few px limit.
- A throttle timestamp that starts at 0 suppresses the first reaction. Start it at `now() - interval` if the first drag step should react immediately.
- Range edits applied in a batch can leave the file syntactically valid but wrong (a function body with its lines in the wrong order passed `node --check`). Read the region back after each edit and run the browser check, not only the syntax check.
- A new script that is not added to the `npm run check` line in `package.json` is never syntax-checked; add `node --check renderer/<file>.js` there.
- A click swallowed with `event.stopPropagation()` (after a window drag, a charged release, or a sulk) does not suppress the `dblclick` that follows. If a quick click is followed by a second press that turns into a drag, the release still produces a `detail=2` click and then a `dblclick`. A `dblclick` handler that only hit-tests the pet will fire the double-click effect right after a drag. Use one predicate for both listeners (`const swallowed = () => moved || released === "drag" || released === "burst" || released === "sulk";`, then `if (!swallowed() && onPet(...)) petLove();`). Do not clear `moved` / `released` inside the click handler. Clear them in the `finishPress` `setTimeout(0)`, after the whole event round has dispatched.
- To prove the `dblclick` guard, register a capture-phase counter first (`document.addEventListener('dblclick', () => { window.__dbl += 1; }, true)`). Click once, press again within the double-click interval, drag, and release. Assert that `__dbl` increased (the browser did dispatch it) and that the double-click effect did not run. The headless run printed `✓ 点一下再按住拖走：dblclick 照样派发了，但不放双击彩蛋；只有第一下算点按`.
- A reaction triggered from inside the tap path (for example `watchMood` calling `LIVE.react("eager")` from `tap() → paint()`) is overwritten by the tap's own `playAct` and `sayPet`. Defer it with `window.setTimeout(() => { ... }, 0)`. Initialise the tracked face to `null` and only record it on the first observation, so a save that is already past the threshold does not replay the reaction on every launch. Add `await sleep(60)` in the harness before reading the bubble or class after such a state change.
- `npm run smoke` writes its save to `os.tmpdir()/moyu-idle-smoke.json`, and that file persists across runs. After many runs all eight levels were 50, the wider pet 8 was shown when the sheet opened, and `✗ 二级菜单紧贴宠物展开、不遮挡宠物  (side=left gap=30px width=530 ...)` appeared although the change did not touch that code. Before blaming the change, compare the old backup and current `renderer/pet-art.js` geometry. Then rerun on a clean directory: `TMPDIR="$PI_SCRATCH_DIR/smoke-tmp/" npm run smoke`. That run printed `✓ 二级菜单紧贴宠物展开、不遮挡宠物  (side=left gap=19px ...)` and `P0 自检全部通过（37 项）`. Report both runs. Do not call the default-TMPDIR failure a pass or a regression.

- A harness run that throws leaves headless Chrome alive on its `--remote-debugging-port` (here 9347). The next run attaches to the old page with stale hover and pose state, so a check can fail for no reason in the code. Look with `pgrep -fl "remote-debugging-port=9347"` and `kill <pid>`. Make the harness clean up with `process.on("exit", () => chrome.kill());`. After the runs, `pgrep -f "remote-debugging-port=9347" >/dev/null && echo "chrome left running" || echo "no chrome left"` must print `no chrome left`.
- Prove a new harness assertion can fail by running it against a broken copy of the build. Make the harness read `const DIST = process.env.DIST || "file:///Users/liancong/moyu-idle/dist";`. Then `mkdir -p "$PI_SCRATCH_DIR/mutant" && cp -R dist/. "$PI_SCRATCH_DIR/mutant/"`, apply one string replacement per fix in `mutant/app.js` or `mutant/style.css`, and run `DIST="file://$PI_SCRATCH_DIR/mutant" node pose-harness.mjs`. The first run died with `页面没起来：file:///.../mutant/index.html` because `index.html` loads `../src/economy.js`; fix with `mkdir -p "$PI_SCRATCH_DIR/src" && cp /Users/liancong/moyu-idle/src/economy.js "$PI_SCRATCH_DIR/src/"`. Expected result: the real build prints `全部通过（16 项）`, the mutant prints `4 项未通过`, and the failing lines are exactly the four fixes.
- `getComputedStyle(el).transform` read right after toggling a class returns the old value when the element has a short transition (`.pet-shift` has 0.06s). Set `el.style.transition = "none"` before the reads and `el.style.transition = ""` afterwards.
- Changing `state.levels[...]` in a harness can trigger a rank-up `celebrate`, which overwrites the bubble and makes the pet hop. The first scenario then showed `升职：正式员工` instead of the expected line. Stub it before setting state: `celebrate = () => {}`. If a later section needs the real one, save it first with `window.__celebrate = celebrate`.
- Removing a pose or sunk state and its clip in the same step lets a still-running CSS transition show the clipped part for a frame. Force the end state into computed style while transitions are off (`void getComputedStyle(shift).transform;`) before deleting `data-pose`.
- Labels positioned once on hover (`showReadout`, `sayPet`) go stale when the pet's head height changes. Add a hook that re-places them (here `hooks.onPose` wired as `onPose: refloatLabels`) and assert the gap between label and visible head, both after the change and after it is undone.
- An idle animation on a parent of the clipped element (`.pet-root` with `px-bob`, `px-nod`, `px-lift`) lifts the body above a fixed clip line, so the hidden part pokes out periodically. A cat pet has no such animation, so a cat-only test misses it. Stop it in the posed state (`.pet[data-pose] .pet-root { animation: none; }`) and test with a pet that has one (here the standing desk).

## Verification

The headless run prints `全部通过` with the click series ending in `pet-act act-spin`, `npm test` prints `全部通过` for every test file, and `npm run check` exits 0.
