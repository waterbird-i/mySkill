---
name: idle-prestige-currency-balance-sim
description: Use when designing an idle game's prestige currency or upgrade shop and the numbers need proof first.
tags: ["idle-game", "balance", "prestige", "simulation", "自习"]
---

# 跳槽货币与升级商店：先在临时目录证伪规则，再谈价格

在 `$PI_SCRATCH_DIR` 写 `proto.js` / `tune.js`，只 `require` 项目的 `src/economy.js` 借常量和曲线，用假时钟跑「不买技能 / 买技能 / 从真实存档出发」三组曲线，先证明简历点公式和「花点是否降倍率」这两条规则站得住，再把价格表和一串可断言的数字交给用户确认。它**不**改项目文件、**不**写实现和单测，也**不**替代只改常量后复测现有曲线（那是 `idle-economy-curve-probe` 的活）。

## 何时使用

- 触发语：「加个跳槽/转生商店」「简历点怎么算」「技能表定个价」「先把数值排出来给我确认」「待我确认」之后再动手。
- 现场特征：`src/economy.js` 已有 `RANKS` / `rateOf` / `costOf` / `MAX_LEVEL` / `fmtDuration`；README 里记着无技能时的基准时长（本项目：合伙人 8 小时 2 分、八件满级 11 小时 16 分）；真实存档在 `~/Library/Application Support/摸鱼挂机/save.json`。
- Don't use for：只调常量后复测既有曲线（`idle-economy-curve-probe`）、直接改 UI 布局、写 `npm test` 断言本身。

## 工作流程

1. 先读基准与公式，把「回归基线」抄下来，别凭记忆：
   `grep -n "RANKS\|rateOf\|costOf\|MAX_LEVEL\|fmtDuration" src/economy.js`
   `grep -rn "8 小时 2 分\|11 小时 16 分\|合伙人" README.md`
2. 原型放临时目录，只 require 项目 `economy.js` 的绝对路径，绝不往仓库里写文件：
   `cd "$PI_SCRATCH_DIR" && node -e 'const E=require("/Users/<you>/moyu-idle/src/economy.js");console.log(E.RANKS.length)'`
   `proto.js` 的最小结构：`SKILLS`（id / 每级效果 / 各级价格）+ `effectsOf(state, cfg)`（把技能叠成离岗效率、离岗封顶、点击折算、段位倍率、产出倍率）+ 跳槽循环（攒到顶段 → 按 policy 决定跳不跳 → 算点数）+ 三种起点（空档、真实存档、指定倍率）。
3. 先跑回归：不买技能时第一轮必须**逐秒**等于 README（本项目 `合伙人 8 小时 2 分，八件满级 11 小时 16 分`，即 `partnerMs=28957000`、`maxMs=40606000`）。差一秒就停下改模型，不要继续调价——否则后面所有数字都建在错的模型上。
4. 对比两种点数公式，每种都跑「能跳就跳」30 轮并记最后 5 轮最短时长：
   - 只看本轮：本项目第 1 跳 4 点、第 30 跳仍 4 点，最短 16 分钟 → 跳槽退化成刷点。
   - 历史总累计：`pts = floor(sqrt(lifetime / 1e9)) - already`，第 30 跳最短 1 小时 42 分 → 「挂久一点多拿 1 点」才成立。
5. 对比「花点是否降倍率」，这是最容易把商店做成陷阱的一条。跑「攒着不花」和「按顺序买」两行，参考本项目 20 个工作日：
   - 花点扣倍率：不花 118 点 ×30.50；按序买 42 点 ×1.75 → 每买一级都永久压低后续收入，理性玩家永不购买，商店无效。
   - 花点不扣（点数按拿到过的总量算，Cookie Clicker 式）：237 点 ×73.23，选择才变成「先买哪个」。
6. 用真实存档校准「现在跳能拿几点」，把结论写成区间：
   `const s=JSON.parse(fs.readFileSync(process.env.HOME+"/Library/Application Support/摸鱼挂机/save.json","utf8"))`
   `pts=Math.floor(Math.sqrt((s.prestige.lifetimeEarned+s.earned)/1e9))`，距下一点还差 `(pts+1)**2*1e9 - lifetime`，除当前速率换成分钟。游戏在后台跑、`save.json` 每 30 秒自动存一次，两次读到会不同（本次 13 点 → 约 7 分钟后 14 点）。
7. 逐个技能单独开关跑同一组作息，只留能改变决策的。本项目「跳槽后从 N 级起步」实测 ×1 只省 33 分钟、×10 只省 3 分钟 → 删掉，换成「向上管理」（段位倍率 1.2 → 1.26，合伙人处 ×4.30 → ×6.35）。
8. 交付三样，并明确「项目文件一个没改，原型在 `$PI_SCRATCH_DIR`」：待定的规则（逐条写不这么定会怎样）、技能价格表、一组带数字的 `npm test` 断言。具体表见 `references/moyu-idle-prestige-shop.md`。
9. 用户回「待我确认」之后进入实现阶段时，把结论**照抄**成 goal 任务再动手，不要在任务描述里重新定价：
   - `plugin_pi_goal_x_create_goal`：`objective` 逐条写死规则（花点不降倍率 `1 + 0.25 × 总简历点`、跳槽得点 `floor(sqrt((往轮累计 + 本轮累计) / 10亿)) - 已拿总点数`）、7 个技能各自的级数与该级价格、`effectsOf(state)` 改造点（`rateOf` / `settle` / `describe` / 点击收益都从它读加成）、存档 `skills { id: 级 }` + `sanitizeSave` 丢弃未知 id 并夹取级数、界面位置（装备列表右侧并排「人脉」列、900px 宽不加高）、`npm test` + `npm run smoke` + README 四件套；`verification_contract` 写全曲线数字（本项目：不买技能第 1 轮合伙人 8 小时 2 分、满级 11 小时 16 分；首跳 4 点、满级 5 点；先买提速技能连跳 30 轮最后 5 轮每轮 ≥ 1.5 小时）。
   - `plugin_pi_goal_x_set_goal_tasks`：首次必须 `expected_revision: 0`，每个任务自带可判定的 `verification_contract`（如「老存档 sanitize 后字段齐全」「6 条曲线断言逐条出现在输出里」「新增项出现在 smoke 输出里」），顺序按 备份 → economy → tests → ui → smoke → readme → 审查。
   - 开工前 `plugin_pi_goal_x_update_goal_task {task_id, status: "start"}`，并同步一份 `TodoWrite` 清单；动手先 `git diff --stat` + `cat .gitignore` + `cat package.json` 确认工作区与脚本，再备份待改文件。

## 实现阶段：人脉面板与自检（价格表已确认之后）

结论照抄进 goal 任务后，界面与自检按下面几条落地，别在实现时重新定价：

1. 位置与尺寸：完整界面把装备表外面包一层 `.desk { flex: 1; min-height: 0; display: flex; gap: 14px }`，右侧 `.skills { flex: none; width: 300px; display: flex; flex-direction: column }`。窗口不加宽也不加高，七行技能一屏放下、列表不出滚动条。
2. 每行固定五列：`.skill { display: grid; grid-template-columns: 18px 64px 1fr 30px 50px }`（emoji / 名字 / 效果 / 级数 / 价格），效果与级数加 `text-overflow: ellipsis; white-space: nowrap`，否则中文效果文字会把价格挤出面板。
3. 效果文字一律现算：`const fx = E.effectsOf(state)` 后按 `SKILL_EFFECT` 表取（`offlineEfficiency*100`、`offlineCapMs/3600000`、`clickSeconds`、`activeBonus*100`、`rankBase`、`gild`），下一级的效果是「假装升一级再调一次 `E.effectsOf`」，前端绝不重写公式。
4. 点击价格走 `E.buySkill(state, id)` 返回的 `{ ok, level, free }`，成功后立刻 `saveNow()` + `paint()` + 纸条提示「学到 N 级，还剩 M 点」，不要先改 UI 再存档。
5. 代购是唯一带开关的技能：学了才显示开关，效果那格与开关二选一（`row.text.hidden = toggled`）；在线循环里 `if (settled.continuous && E.effectsOf(state).autobuy) E.buyCheapest(state)`，离岗那一下不买。
6. 自检（smoke）跑在真实存档上且跨次保留，凡是临时改 `prestige / skills / autobuy` 的用例必须 `const keep = JSON.stringify({ prestige: state.prestige, skills: state.skills, autobuy: state.autobuy })` 开头、结尾写回，否则第二次跑会因「技能已学过」而假失败。
   写回之后还要补 `saveNow()`，并把整块包进 try/finally：点 `[data-skill]` 时 `learnSkill` 已经落盘，只 `Object.assign(state, JSON.parse(keep))` + `paint()` 只改内存；本次连跑三次「可用点」是 `123 → 164 → 205`，补 `saveNow()` 后才稳定。中途抛错会直接跳过还原，把 `state.prestige.points += 40` 和学到的技能永久写进自检存档。

自检断言写死可判定的三条：

- 跳槽按钮：未到合伙人 `hidden === true`；`state.earned = E.PRESTIGE_NEED` 后 `hidden === false`；点第一次只进入待确认（`prestige.count` 不变），点第二次才结算，且 `prestige.points` 增量等于 `E.hopGain(state)`。
- 学技能：先 `state.prestige.points += 40`（够 15 点的镀金 + 3 点的代购），点价格后 `E.skillLevel(state,'gild') === 1`、`E.freePoints` 减少 15、`E.prestigeMult(state)` 不变（花点不降倍率）。
- 布局：`box.left >= list.right && Math.abs(box.top - list.top) < 2`，且 `panel.scrollHeight - panel.clientHeight <= 1`、`.skill-list` 同样 `<= 1`。

CSS 陷阱：`.toggle { display: inline-flex }` 会压过 `hidden` 属性，必须显式补 `.skill .effect [hidden] { display: none; }`，否则代购开关和效果文字同时出现。

## Pitfalls

- **模拟从 `newGame(0)` 起跑会一秒都不结算。** `settle` 把 `lastSeen === 0` 当「第一次打开」直接返回，曲线第一条就是 0、后面全部错位；起点一律 `newGame(SECOND)`。
- **几十轮的曲线断言不能每条重跑一次推演。** 一次 40 小时推演就是十几万次 `settle`，用 `once(fn)` 包住 `baseRun()` / `prestigeRuns(3)` 只算一次，否则 `npm test` 会从几秒涨到几分钟甚至超时。
- **基准回归要逐毫秒相等，不是「差不多 8 小时」。** 写成 `const BASELINE = { partnerMs: 28957000, maxedMs: 40606000 }`，断言 `rankAt.at(-1) === BASELINE.partnerMs && maxedAt === BASELINE.maxedMs`；用 `Math.abs(...) < 60000` 会漏掉技能改动几秒的漂移。
- **加技能最怕某个指标悄悄变低而没人发现。** 每条技能每级都拿四个指标比一次：`describe(s, 1).rate`（在线，按当前活跃上限）、`settle(clone 后把 lastSeen/clockHigh 置 SECOND, 12*HOUR+SECOND).gain`（离岗）、`describe(s).clickPower`（点一下）、`prestigeMult(s)`（倍率），除代购外每级至少一样变高、任何一样都不许变低。
- **换点数公式后老存档会一夜归零。** 旧存档只存 `lifetimeEarned`，新公式 `floor(sqrt(lifetime/1e9))` 解出的点数可能少于 `prestige.points`；迁移时把 `lifetimeEarned` 抬到 `points ** 2 * 1e9`，并让 `sanitizeSave` 丢弃未知技能 id、夹取级数、已花点数超过总额的技能整份退回。
- **终端里的中英混排表格要按显示宽度补空格。** `padEnd` 按字符数算，中文占两列，曲线表会歪；先写 `width()`（`/[\u2E80-\uA4CF\uAC00-\uD7A3\uF900-\uFAFF\uFE30-\uFE4F\uFF00-\uFF60]/` 命中算 2），再 `pad(text, target)`。
- **花点降倍率会让商店变成负收益陷阱。** 点数按「已赚总量」算又扣掉花掉的部分时，每买一级都永久降低后续收入；实测 20 天从 118 点掉到 42 点。看到「按顺序买比攒着差」就先怀疑这条规则，而不是调价格。
- **不封顶的乘法技能不能按等差涨价，只跑 25 天看不出来。** 镀金原价 `15 + 5×级` 在前 25 天一切正常，但同一套工作日作息跑 1500 天的长周期模拟显示：第 160 天 11683 点，第 180 天 25091 点，第 190 天 111713 点，第 192 天简历点冲到上限 1000000，倍率 ×5.32e18。改成每级贵 25% 向上取整（`15 / 19 / 24 / 30 / 37`），前 5 级累计仍是 125 点，所以前 25 天的数字一个没变；第 300 天 9667 点、×7073、镀金 22 级。简历点到 100 万点上限时也只学得到 43 级。定价后必须加一条 300 天长周期断言：简历点每 10 天都在涨，倍率不发散，镀金不到三位数。
- **新断言要用变异检验证明它会红。** 在 `$PI_SCRATCH_DIR` 复制 `economy.js`，每次只改一处，再对复制件跑同一份测试，每处至少要有一条 `✗`。本次三处：`const CAREER_MAX = 1e300;` 改回 `Number.MAX_SAFE_INTEGER`（跳槽单测和长周期各红）；镀金价格改回等差（技能单测和长周期各红）；段位底数加 1 ulp（基线逐位断言红）。只在全绿状态下看到 pass，不能证明断言有效。
- **代购连买会反复叫醒静止的宠物。** 跳槽后一次要连着买几百级，如果 `renderPet` 里每次升级都 `wake()`，省电的静止状态永远进不去。做法：`tick` 里 `const autoBought = settled.continuous && E.effectsOf(state).autobuy ? E.buyCheapest(state).bought : 0;`，绘制时置 `quietPet = autoBought > 0`，`renderPet` 里写 `if (!quietPet) wake();`，造型仍照常重画。smoke 用例：`setStill(true)`，余额给 `1e5`（买不满任何一件，不会顺手解锁成就去播庆祝），`tick()` 后断言 `still && redrawn`；临时把 `dist/app.js` 里的 `if (!quietPet) wake();` 改回 `wake();`，该项应变成 `✗`。
- **价格涨到几万以后按钮会被撑破。** 价格文字用 `E.fmtShort(skill.cost)`（显示成 `17.6万 点`），网格列改成 `grid-template-columns: 18px 64px 1fr 30px 64px`，面板宽 `width: 320px`，`.skill .buy` 加 `min-width: 0; padding: 5px 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap`。smoke 里把镀金拨到 42 级后断言 `clipped: []` 且右沿在窗口内。
- **点数只看本轮 → 一到顶段就跳、得点恒定。** 每轮都 4 点、第 30 轮 16 分钟，跳槽就是刷点；必须换成历史总累计开方才有取舍。
- **「能跳就跳」是压力测试，不是玩家行为。** 攒点策略（攒到够买下一级再跳）会把时长拉长数倍；报告里必须写明用的是哪条 policy，否则数字会被当成真实体验。
- **不跑回归就调价必然漂移。** `effectsOf` 任何改动都可能悄悄改掉第一轮时长，先证明 `8 小时 2 分` 没变。
- **真实存档是活的。** 同一轮会话里先读到 `earned=194499878758`，几分钟后就变成「多 1 点还差 4.93 亿 ≈ 7 分」；报固定数字会被当场打脸。
- **模拟不算点击和活跃加成，点收益类技能看不出好处。** 必须单独换算：点击频率 × 每下折算秒 ÷ 在线速率（本次 0.1026 下/秒 ≈ 在线产出 10.3%，满级后 ≈ 50%）。
- **加商店解决不了「装备很快满级」。** 第 8 天跳完 29 分钟满、第 20 天 6 分钟满；报告要点名下一项（取消等级上限）才能解决，不要暗示商店一并修好。
- **原型文件写进项目目录会污染 `git status`。** 一律放 `$PI_SCRATCH_DIR`，收尾用 `git -C <repo> status --short` 证明干净。
- **确认过的价格表在下游任务里被“顺手优化”等于推翻结论。** 用户在模拟阶段点头的数字要逐级照抄进 goal 任务（`2/4/7/11`、`5/10`、`8/14/22`、`15 + 5×级` 这类），不要把 `向上管理` 从「段位倍率底数 +0.02/级」改回早期方案的「1.2 → 1.26」，否则实现出来和用户确认的不是一个东西。
- **曲线模拟和线上代购必须走同一段代码。** 把「从便宜到贵、买得起就买」抽成 `buyCheapest(state, limit)`，`npm test` 的曲线模拟和 `实习生代购` 的每秒 tick 都调它；两边各写一遍就会「测试全绿、线上不买东西」。
- **`describe` 要分层暴露倍率，不能只有一个 `mult`。** 段位倍率 `rankMultOf(rankIndex, fx.rankBase)` 和跳槽 × 镀金 `fx.mult` 是两个数，装备行显示「+x/秒」必须乘 `rankMult × mult`，只给 `mult` 会让界面少算段位那一层。
- **`clickPower` 用基础速率算，不吃活跃加成。** 摸鱼手法加的是「摸一下多算几秒产出」，必须是 `clickPower(baseRate, fx.clickSeconds)`；传已乘 `1 + activeBonus` 的 `rate` 进去会让卷王和摸鱼手法互相放大。
- **只写规则不写 `effectsOf` 的改造点，实现会漏算点击收益。** 原型里点击收益是单独换算的（不下注在离线模拟里），交任务时必须点名 `rateOf` / `settle` / `describe` / 点击收益四处都改从 `effectsOf(state)` 读，否则「摸鱼手法」「卷王」这类技能在线上没有效果。
- **别把简历点总量按 `Number.MAX_SAFE_INTEGER` 夹。** `floor(sqrt(9.007e15 / 1e9)) = 3001`，一旦夹住 `hopGain` 恒为 0、跳槽按钮再也不出现，界面却仍提示「再挂 0 秒多 1 点」。总量是浮点数，夹到 `1e300` 这种大上限就够；真要封顶就让 `nextPointGap` 返回 `Infinity` 并把文案改成「已到上限」。
- **`clampInt` / `num` 会把 `Infinity` 当 0，于是 `buyCheapest(state, Infinity)` 一件都不买。** 同一份代码里 `purchase(state, id, Infinity)` 表示拉满；抽 `buyCheapest` 时必须把 `Infinity` 和 `undefined` 一样按上限处理，否则「能买就买」的模拟和线上 tick 会分叉。
- **「离岗结算那一秒不买代购」默认没有任何断言，而模拟的做法正好相反。** workdays 曲线在离岗 `settle` 后立刻 `buyCheapest`，应用里是 `if (settled.continuous && E.effectsOf(state).autobuy)` 才买。要么在 smoke 里把 `lastSeen` 拨回 10 分钟调一次 `tick()`，断言 `levels` 不变、下一次 tick 才买；要么在 README 写明模拟是上界。
- **只比两个整秒的到达时刻抓不到回归。** 「第 1 轮 `28957000` / `40606000` ms」只覆盖合伙人、满级两个点，且全程连续在线、不带活跃加成；离岗、加成、跳槽倍率上的偏差照样通过。再加一条记 `earned` / `value` 常量并 `===` 比较的短跑（`points = 4`、含一次 8 小时离岗、`bonus = 0.1`）。
- **布局自检只查 `panel.scrollHeight - panel.clientHeight <= 1` 证明不了不截断。** 七项技能一行五列，后期「简历镀金 31 级」的价格会先被截断；把 `state.skills` 临时设成 `{ remote:3, leave:3, hands:3, grind:1, boss:2, gild:31 }`，`paint()` 后遍历 `.skill .name, .skill .effect, .skill .level, .skill .buy` 断言 `scrollWidth <= clientWidth + 1`（本次 `clipped: []`），再还原。

## Verification

`cd "$PI_SCRATCH_DIR" && node proto.js all` 的第一行仍是 `回归（不买技能）：合伙人 8 小时 2 分，八件满级 11 小时 16 分`（与 README 一致），输出中同时存在「不买技能」「能多 1 点就跳」「从你的存档出发」三组曲线，且 `git -C <repo> status --short` 为空。
