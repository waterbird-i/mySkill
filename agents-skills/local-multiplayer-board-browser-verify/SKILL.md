---
name: local-multiplayer-board-browser-verify
description: Use when verifying a local WebSocket relay board game in the browser with a scripted SDK guest bot.
tags: ["browser", "ws-relay", "e2e", "自习"]
---

# 本地双人棋：浏览器房主 + SDK 脚本客人

用浏览器插件操控房主页（选项、入座、准备、点格子），同时在 `$PI_SCRATCH_DIR` 里跑一个 Node 脚本客人，走 `RoomClient`/`WsTransport` 入座并自动走棋，从而在真实中继上验证一整轮对局。它不替代 `node:test` 单测，也不覆盖真实手机触控与断线重连（那部分看 `apps/dev-server/test/relay.test.ts` 里的 `b.stop()` + 带 token 重连写法）。

## 何时使用

- 触发语：「在本地实际下一局」「验证中继联机」「两个人对战有没有问题」「看看客人能不能入座/走棋」。
- 需要同时驱动两个客户端，而浏览器插件只能控制一个页面时。
- 不要用于：纯前端静态渲染检查（截个图就够）、需要真机/多网络的联调、只跑单测就能覆盖的规则逻辑。

## 工作流程

1. 先读端到端测试，别自己发明协议：`Read apps/dev-server/test/relay.test.ts`。客人侧的关键行是
   `const c = new RoomClient(new WsTransport(`${base}?room=${roomCode}`), { roomCode, store }); c.start();`，
   然后 `c.sit('乙')`、`c.ready()`、`c.act({ x, y })`；房主侧是 `new HostRelay({ url: `${base}?role=host&room=${code}`, room, onStatus })`。
2. 确认中继端口。默认 `8787` 可能被别的进程占用，改开 `8790`，从页面标题/房间码读实际房间，例如页面显示 `双人桌 · 中国跳棋房间 HXSM`、`http://172.25.97.135:8790/?room=HXSM`。
3. 选游戏：直接设 `select.value` 不会触发框架的 change 处理，要用原生 setter 再派发：
   `const s=document.querySelector('select'); const set=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set; set.call(s,'chinese-checkers'); s.dispatchEvent(new Event('change',{bubbles:true}));`
   返回 `[...s.options].map(o=>o.value+':'+o.selected)` 确认只有目标项 `true`。然后用页面快照里的 uid 点「入座」。
4. 写客人脚本到 scratch：`$PI_SCRATCH_DIR/bot.ts`，用绝对源码路径 import，因为 workspace 包 `"exports": {".": "./src/index.ts"}` 且 Node v24 可直接跑 TS：
   `import { RoomClient, WsTransport } from '/Users/liancong/it takes two/packages/sdk/src/index.ts';`
   脚本任务：`process.argv` 取 `port`、`roomCode`，自己实现 `get/set` 的 Map store，`start()` → 等 `state.room` → `sit('机器人')` → `ready()`，每次 `state.view` 轮到自己时选一步最靠前的合法走法 `act(...)` 并 `console.log('bot move', from, '->', to)`。
5. 后台跑：`cd "$PI_SCRATCH_DIR" && node bot.ts 8790 HXSM > bot.log 2>&1`，开 `runInBackground`。
6. 回页面点「准备」并等对手入座（在 `evaluate` 里 `await new Promise(r=>setTimeout(r,1500))` 后再取 `document.body.innerText`）：
   `const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='准备'); b?.click();`
   成功后座位 2 变成「机器人」，状态行出现 `你执黑· 轮到你走棋`。
7. 点格子用无障碍标签派发点击，不要用坐标：`const g=i=>document.querySelector(`[aria-label="孔 ${i}"]`); g(112).dispatchEvent(new MouseEvent('click',{bubbles:true}));`
8. 读合法落点：选中后高亮元素是 `[role=gridcell]` 里含 `circle.fill-accent` 的格子，取 `aria-label` 即 `孔 103`。
9. 批量探测哪颗子有跳：对一组己方孔位逐个点开再收集 targets，最后点「取消/再点原格」复位；返回 `{114: [90,105,106,112], 118: []}` 这样的表，再挑有远点的子走。
10. 落子后等机器人回合：`cat "$PI_SCRATCH_DIR/bot.log"` 应持续增长（例如 `bot move 3 -> 16 gain 2`、`bot move 0 -> 14 gain 4`），页面状态回到 `轮到你走棋`。
11. 收尾：`pkill -f "node bot.ts 8790" && echo bot-stopped`，截图留在 scratch 并在回复里给出路径。

## 陷阱

- 点空格子（如 `孔 102`）不会报错，只会让 targets 变空、状态仍是「选择落点」。别据此判断交互坏了，先换一颗有子的孔位。
- 只看当前那颗子的 targets 就说「没有跳」是错的：前排子只有相邻两孔，连跳落点在后排子（114 → 90）。必须批量探测。
- 页面标题和 select 是两套状态：切完下拉要读 `document.querySelector('h1,header h1,[role=heading]')?.textContent` 确认已变成 `中国跳棋房间`，否则可能入座了旧游戏。
- 截图文件写在 scratch 里，agent 未必真的看到图像内容；不要凭「截图看起来对」下结论，用 DOM 文本、`[role=gridcell]` 数量和 `bot.log` 交叉验证。
- `console` 动作返回 `{"messages": [], "ok": true}` 才表示无报错；非空要逐条看。
- 端口被别的进程（如 codex-mix 占 8787）占用时页面只是旧的另一套服务，房间码对不上。先确认中继确实在你说谎的端口上。
- 中继端口用环境变量覆盖：`PORT=8799 pnpm relay`（`pnpm relay` 跑的是已构建的 dist）。收尾要按端口杀，`pkill -f "PORT=8799"` 杀不掉子进程：`pkill -f "node bot.ts 8799"; lsof -ti tcp:8799 | xargs kill`，再 `lsof -ti tcp:8799 || echo relay-stopped` 确认。
- **客人猜不到答案，要用文件交接。** 猜词类游戏的 `view.word` 对猜的一方是 `null`，脚本无法自己答对。做法是房主页确认答案后 `cd "$PI_SCRATCH_DIR" && echo 风车 > bot-answer.txt`，脚本轮询 `existsSync('bot-answer.txt')` → `readFileSync(...).trim()` → `act({ t: 'guess', text })`。参考日志：`bot guesses, len 2 strokes 0` / `bot guesses 风车` / `reveal 风车 solved true scores 5:10`。
- 新游戏注册漏一处，客人页就是「没有这个游戏」。三处都要改：`apps/guest-web/src/games.ts` 里加 loader（`'draw-guess': () => import('@duo/draw-guess').then((m) => m.default)`）和 `gameNames`，`apps/guest-web/src/host.tsx` 里 import `<pkg>/rules` 并加进 rules 映射，`apps/guest-web/package.json` 加 `"@duo/draw-guess": "workspace:*"`；改完 `pnpm install --offline` 再重跑。
- **3 人及以上：一个进程一个客人，各用自己的 Map store 和日志。** 参考：`cd "$PI_SCRATCH_DIR" && (node pbot.ts 8799 CHDY 机器人甲 > bot1.log 2>&1 &) ; (node pbot.ts 8799 CHDY 机器人乙 > bot2.log 2>&1 &) ; sleep 2; cat bot1.log bot2.log`，输出 `机器人甲 ready seat 2`、`机器人乙 ready seat 1`。共用同一个 store 会让第二个客人拿到第一个的 token 而顶掉座位。收尾用 `pkill -f "pbot.ts 8799"; pkill -f "gbot.ts 8799"`，再 `lsof -ti tcp:8799 | xargs kill`。
- **多人游戏的 minSeats 小于座位数时，要先让所有人入座，再点准备。** 规则的 `minSeats` 是 2 时，只要已入座的人全部准备就会开局，第三个人还没坐下游戏就已经开始。顺序：房主入座 → 起全部客人脚本 → 确认页面座位列表里都是名字 → 房主点「准备」。
- **evaluate 里不能顶层 await。** 直接写 `await new Promise(r=>setTimeout(r,1200)); ...` 返回 `SyntaxError: await is only valid in async functions and the top level bodies of modules`。改成 `(async()=>{await new Promise(r=>setTimeout(r,1000)); return document.body.innerText.slice(0,700)})()`。
- **房主页重新 navigate 会换房间码。** 参考 `CHDY` 重载后变成 `MBTM`，旧客人脚本还连着旧码。每次重载后先读新房间码（标题 `h1` 文本形如 `同词相遇 MBTM`），再重起客人脚本。
- **选游戏的控件可能是卡片而不是 select。** 房主页若用 `[role=radiogroup]` 卡片，点法是 `[...document.querySelectorAll('[role=radio]')].find(b=>b.textContent.includes('同词相遇')).click()`，之后读 `h1` 确认游戏名已变。对局进行中卡片被收起，要先点按钮 `结束对局回大厅` 再切换。
- 画布类游戏要用 PointerEvent 派发，别用鼠标坐标：`const ev=(t,x,y)=>c.dispatchEvent(new PointerEvent(t,{bubbles:true,isPrimary:true,pointerId:1,clientX:r.left+x*r.width,clientY:r.top+y*r.height}))`，先 `pointerdown` 再连续 `pointermove`。

## 验证

- `bot.log` 至少包含一行 `bot move <from> -> <to>`，且页面状态行匹配 `/你执.*/` 时显示 `轮到你走棋`（说明回合在两端之间来回切换）。
- 页面文本同时含 `座位 2` 与其后的 `机器人`、以及 `进营 黑 0/10 · 白 0/10` 计数行；浏览器 `console` 返回空 `messages`。
- `pkill -f "node bot.ts 8790"` 输出 `bot-stopped`，且 `ls "$PI_SCRATCH_DIR"/*.jpg` 列出本轮截图。
- **远端渲染要用像素统计证明，别凭截图判断。** 截图早于重构建时看到的是旧界面（参考：改完 `UndoBar` 后截图里仍有「悔棋」按钮）。取画布像素：`const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data; let ink=0; for(let i=0;i<d.length;i+=16){ if(Math.abs(d[i]-d[0])+Math.abs(d[i+1]-d[1])+Math.abs(d[i+2]-d[2])>60) ink++ }` — 参考第 2 轮客人画时返回 `{ ink: 5613 }`，同时页面文本是 `第 2/6 轮 · 机器人 在画`。
- 页面文本要交叉断言三件事：轮次行（`第 N/M 轮`）、双方比分（`你 5 分 / 机器人 10 分`）、以及猜的一方看不到词（文本里只有 `猜一个 2 个字的词`，不含答案）。
