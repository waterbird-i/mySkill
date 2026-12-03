---
name: json-save-schema-migration
description: Use when a single-JSON save file gains new fields and old saves on disk must keep working.
tags: ["save", "migration", "sanitize", "tauri", "自习"]
---

# 单文件 JSON 存档升版：读进来补默认值，写回去只写认识的字段

把一个 app 的全部状态放在一个 `save.json` 里的项目从 v1 升到 v2：加载和写盘都过 `sanitizeSave` 补默认值，并在动用户真实存档之前先备份、事后逐字段对照证明没丢东西。它不写“原地改写磁盘文件”的一次性迁移脚本，不负责多写入者并发安全（那要锁 + 临时文件 rename，见 Pitfalls），也不会为了让自检变绿去伪造绝对值。

## When to Use

- 触发词：“存档升到 v2”、“加个字段但老存档还得能用”、“sanitize 补默认值”、“我开着的 app 把 save.json 改了”。
- 存档是 `~/Library/Application Support/<app>/save.json` 这种单文件，新版要加 `prestige` / `achievements` / `sound` 一类 v1 没有的字段。
- Don't use for：数据库 schema 迁移；app 每次重写的配置文件；两个进程/线程同时写同一个文件（先按最后一条 Pitfall 加锁）。

## Procedure

1. 版本号递增，新字段全部在 `sanitizeSave` 里补默认：`prestige: { count, points, lifetimeEarned }`、`achievements: { id: 解锁时间戳 }`、`sound: false`；achievement 只保留认识的 id。读写两条路径都过 sanitize（桥的 load 和 write 各一次），于是“读 v1 → 内存 v2 → 写回 v2”不需要单独迁移函数。
2. 动用户真实存档之前先备份。`tauri dev` 在你保存源码后自动重启，第一次落盘就把旧文件拷成 `save.json.bak`、把 `save.json` 写成新版——备份窗口只有这一份 .bak，下一次落盘就覆盖：
   `cd /Users/liancong/moyu-idle && d=backups/plan-1-6-20261029191644; cp "$HOME/Library/Application Support/摸鱼挂机/save.json.bak" "$d/user-save.json.bak-v1" && cp "$HOME/Library/Application Support/摸鱼挂机/window.json" "$d/user-window.json"; cat "$d/user-save.json.bak-v1"; echo; cat "$HOME/Library/Application Support/摸鱼挂机/save.json"`
   参考：v1 是 `{"activeBonus":true,...,"levels":[50,...],"taps":12172,"v":1,"value":48298728934.42523}`；v2 在同一份数据上多了 `"achievements":{"leader":1793273078642,...}`、`"prestige":{"count":0,"lifetimeEarned":0,"points":0}`、`"sound":false`，`v` 变 2，余额/装备/点击次数一个都没变。
3. 先确认“到底发生过什么”再下结论：`ps -o pid,lstart,etime,command -p 19754,82665; ls -la "$HOME/Library/Application Support/摸鱼挂机/" | grep -E "save|window"`。`target/debug/moyu-idle` 的 STARTED 晚于你最后一次编辑，就说明 dev watcher 已加载新代码并写过盘。
4. 新断言用差值，不用绝对值（自检存档跨次保留）：先 `const before = { count: state.prestige.count, points: state.prestige.points };`，再断言 `count: state.prestige.count - before.count`、`points: state.prestige.points - before.points`。
5. 老存档首开时已满足的成就静默补上，不弹庆祝：`boot` 里先 `lastRank = E.rankIndexFor(state.earned);`，再 `if (E.checkAchievements(state, Date.now()).length) dirty = true;`；之后 `checkProgress(live)` 才播庆祝，离岗结算和跳槽都走 `live=false`。
6. 写回只认字段不认顺序：逐字段 `body["hideInFullscreen"] = json!(hide_fullscreen);`，其余原样保留，别整份重写。

## Pitfalls

- 等你想起备份时 `save.json` 已经是 v2 了。判据就是 `save.json.bak` 里 `"v":1` 而 `save.json` 里 `"v":2`——那份 .bak 恰是升级前副本，先 `cp` 出来再继续改。
- 绝对断言会让自检假红：`state.prestige.count === 0` 在有历史的临时存档上直接失败，失败信息还会连累下一条断言。改成差值断言。
- sanitize 只做“补默认 + 丢未知”，别把业务计算塞进去，否则跳槽/离线结算会在读档时被偷偷跑一遍。
- 两个写者共用 `window.json`（拖动落位置、托盘切开关）会读到半截 JSON、解析失败回退成 `{}` 把另一字段抹掉。读-改-写整段持锁并写 `.tmp` 再 rename：`static WRITE: Mutex<()> = Mutex::new(());`、`let _guard = lock(&WRITE);`、`let tmp = sibling(&path, ".tmp"); if fs::write(&tmp, body.to_string()).is_ok() { let _ = fs::rename(&tmp, &path); }`。
- 存档升级不是改完就完：README 的存档字段说明、`v` 号、自检项数（26 → 30）要在同一提交更新，否则文档和 `npm run smoke` 对不上。

## Verification

- `cat "$HOME/Library/Application Support/摸鱼挂机/save.json"` 里 `"v":2`、新键齐全，且 `earned` / `levels` / `taps` 与备份的 v1 逐字段一致；`npm test` 打印 `全部通过`，`cargo test --quiet --manifest-path src-tauri/Cargo.toml` 打印 `test result: ok. 2 passed`，`npm run smoke` 打印 `P0 自检全部通过（30 项）` 且零 `✗`。
