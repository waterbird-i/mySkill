---
name: electron-cdp-focus-gated-repro
description: Use when a renderer feature gated on document.hasFocus() must be reproduced in a dev Electron build.
tags: ["electron", "cdp", "focus", "desktop", "自习"]
---

# 在 dev Electron 构建里复现被 `document.hasFocus()` 挡住的前端行为

从 pnpm worktree 构建并启动 Electron（主进程 `--inspect=9229`、渲染进程 `--remote-debugging-port=9223`），用 CDP 同时驱动两侧，证明「前端代码因为窗口没焦点而压根没发请求」。它**不**做打包签名分发，也**不**替代 `tests/client-e2e` 的新旧客户端批量对比；只解决「桌面端行为与浏览器不一致，怀疑焦点守卫」这一类定位。

## When to Use

- 触发语：「客户端里点开对话蓝点不消失」「同一个功能 web 正常、桌面端没反应」「怀疑 `document.hasFocus()` 是 false」。
- 现场特征：`desktop/` 是 Electron 壳，前端代码里有 `if (!document.hasFocus()) return` 之类的早退；已安装的 `/Applications/<app>.app` 与源码可能不同步。
- Don't use for：打包/dmg/签名（见 `macos-unsigned-electron-adhoc-codesign`、`tauri-macos-adhoc-dmg-build`）、纯浏览器页面验证、真要跑整套客户端 e2e 对比。

## Procedure

1. 先分清「源码有守卫」和「装的版本有守卫」——直接读已安装 App 的前端产物：
   `cd /Applications/dodo.app/Contents/Resources/frontend/dist/assets && grep -l "Failed to mark result viewed" *.js`
   再打印上下文（hash 文件名每次构建都变，别写死）：
   `node -e 'const s=require("fs").readFileSync("index.<hash>.js","utf8"); const show=(l,n,b,a)=>{let i=s.indexOf(n);console.log("== "+l+" @"+i+"\n"+s.slice(Math.max(0,i-b),i+a).replace(/\s+/g," "))}; show("hasFocus","document.hasFocus()",200,300); show("mark","Failed to mark result viewed",1400,80);'`
   参考：`index.003dd31b1aafe99975e0.js` 里 `document.hasFocus()` 与 `Failed to mark result viewed` 同现，而同目录还留着旧构建 `index.081bde6d3f21eb9caccc.js`。
2. worktree 的 pnpm 没装原生模块 build 产物时，从主检出拷预编译 `.node`，别在离线环境重编：
   `M=<main>/desktop/node_modules/.pnpm/keytar@7.9.0/node_modules/keytar/build/Release; W=<worktree>/desktop/node_modules/.pnpm/keytar@7.9.0/node_modules/keytar/build/Release; mkdir -p "$W" && cp "$M/keytar.node" "$W/keytar.node"`
3. 构建主进程并确认产物是刚写的：
   `cd desktop && node scripts/build.mjs; echo "EXIT: ${PIPESTATUS[0]}"`
   `stat -f '%Sm %N' dist/main.js dist/preload.js`
4. 后台启动带两个调试口的 dev 构建：
   `cd desktop && exec ./node_modules/.bin/electron . --remote-debugging-port=9223 --inspect=9229 > "$PI_SCRATCH_DIR/electron.log" 2>&1`
   启动后先 `grep -iE "error|threw|Cannot find" "$PI_SCRATCH_DIR/electron.log" | head -8`。
5. 列 target 再连，选择规则必须写成回退链：
   `curl -s http://127.0.0.1:9223/json/list`
   `const page = targets.find(t => t.type === 'page' && t.url.includes('/space/')) ?? targets.find(t => t.type === 'page' && !t.url.startsWith('devtools://'))`
6. 主进程侧通过 `--inspect=9229` 的 target 执行表达式，`electron` 只能这么拿：
   `(async () => { const electron = process.mainModule.require('electron'); const {app, BrowserWindow} = electron; <expr> })()`
   先看窗口状态：`return BrowserWindow.getAllWindows().map(w => ({id: w.id, url: w.webContents.getURL().slice(0,60), visible: w.isVisible(), focused: w.isFocused(), devtools: w.webContents.isDevToolsOpened()}));`
7. 要「窗口真有焦点」必须先关 devtools 再抢焦点，并等约 800ms：
   `const w = BrowserWindow.fromId(1); w.webContents.closeDevTools(); app.focus({steal: true}); w.show(); w.focus(); await new Promise(r => setTimeout(r, 800)); return {focused: w.isFocused(), wcFocused: w.webContents.isFocused(), devtools: w.webContents.isDevToolsOpened()};`
8. 渲染进程侧读真相，别用主进程的 `isFocused()` 代替：
   `({hasFocus: document.hasFocus(), vis: document.visibilityState, url: location.pathname})`
   纯 headless Chrome 场景用 `Emulation.setFocusEmulationEnabled {enabled: true}` 强制有焦点，作为「有焦点时请求会发」的对照组。
8b. 要证明「失焦时没发请求」，两种手法都要留证据，别只凭一次观察：
   - 真失焦/回焦：先在页面里挂监听再把 `document.hasFocus()` 一起记进 `window.__focusLog`（`window.addEventListener('focus'/'blur', …)`、`document.addEventListener('visibilitychange', …)`），然后用 `osascript -e 'tell application id "com.github.Electron" to activate'` 与 `osascript -e 'tell application "Finder" to activate'` 交替切前后台，最后把 `window.__focusLog` 读出来核对事件序列和主进程 `w.isFocused()` 是否同步。
   - 模拟后台（省去跟 OS 抢焦点）：`(() => { document.hasFocus = () => false; window.dispatchEvent(new Event('blur')); return true })()`。它只骗过读 `document.hasFocus()` 的守卫，`document.visibilityState` 仍是 `visible`，所以对 `visibilitychange` / `document.hidden` 生效的守卫这条**不覆盖**，必须走真失焦。
9. 抓网络与异常证据：CDP 先 `Network.enable`、`Runtime.enable`，记录 `Network.requestWillBeSent` 里是否出现 `result-viewed` 这类端点，以及 `Runtime.exceptionThrown`/`console.error`。只有请求列表里出现该 URL 才算真的发了。
10. 撤场：`pgrep -fl "<worktree>/desktop/node_modules/.*Electron"` 取 pid 后 `kill`，再查一次为空，别让旧进程占着 9223/9229。

## Pitfalls

- **`/json/list` 里第一个 `type === 'page'` 不一定是应用页面。** 可能是 `devtools://` 或 `about:blank`，连上去所有 `document.querySelector` 都是 null，看起来像「页面挂了」。本次为此改了两次 target 选择逻辑。
- **`document.hasFocus()` 为 false 往往只是 devtools 开着。** 不关 devtools 就判断「点击后没发请求」，结论是假的。
- **蓝点不消失不一定卡在 `document.hasFocus()`，另一条独立根因是「行上读到的状态」与「进入对话时判定要不要标记已读用的状态」不是同一份数据。** 项目内对话不在「我的对话」/工区列表里，项目接口也不下发 `executionStatus`/`resultViewed`，行上蓝点来自空间任务事件覆盖值 `taskStatusOverrides`；此时若复用的是 `findConversationSummary(taskId, conversations, workspaceItems, taskStatusOverrides)`，对项目内对话返回 `undefined`，标记被整段跳过，蓝点永远不消失，且 CDP 里**根本不会出现** `result-viewed` 请求。区分方法：渲染进程侧 `({hasFocus: document.hasFocus(), url: location.pathname})` 为 `true`、网络里同样没有 `result-viewed`、且该对话属于项目 → 抄焦点方案是错的。修复方向是让判定和行上渲染共用一套合并口径：新增 `findConversationStatus(taskId, conversations, workspaceItems, taskStatusOverrides, projectTask)`（summary 命中优先，否则 `taskStatusOverrides[taskId]`，再否则 `projectTask` 的字段），并把 `ConversationInner` 的乐观清除改成同时 `applyTaskStatusUpdates(task.taskId, {resultViewed: true})` —— 不要只等空间任务事件回推，订阅按门控可能已断开。
- **`w.focus()` 不等于 `document.hasFocus()`。** 需要 `app.focus({steal: true})` + `w.show()` + `w.focus()` + 等待，然后从渲染进程侧复核；只信主进程返回值会把假阳性当结论。
- **worktree 里 Electron 起不来先看原生模块。** 报错含 `keytar.node` / `Cannot find module` 时，从主检出拷贝 `.node` 是最快路径；`ls node_modules/.pnpm/keytar@7.9.0/node_modules/keytar/` 没有 `build/` 就是证据。
- **grep 源码命中守卫不代表用户装的就是这版。** 必须同时查 `/Applications/<app>.app/Contents/Resources/frontend/dist/assets`，并注意同目录可能有多份 hash 文件并存。
- **主进程表达式写成裸语句会 SyntaxError。** 必须包成 `(async () => { ... })()`；`--inspect` 口没有 DOM，`electron` 只能走 `process.mainModule.require('electron')`。
- **留下后台 Electron 会污染下一轮验证。** 每次起新进程前先 `pgrep -fl` 清旧的，否则 CDP 连到上一版代码。

## Verification

在渲染进程侧确认 `document.hasFocus()` 为 `true`（或 `Emulation.setFocusEmulationEnabled` 已开启）后点击目标元素，CDP 记录的 `Network.requestWillBeSent` 中出现目标端点（如 `result-viewed`）的 URL；反例一侧同样要有证据：`document.hasFocus()` 为 `false`（或 `window.__focusLog` 最近一条是 `blur`）时同一个点击**不**产生该请求；且收尾时 `pgrep -fl "<worktree>/desktop/node_modules/.*Electron"` 输出为空。
