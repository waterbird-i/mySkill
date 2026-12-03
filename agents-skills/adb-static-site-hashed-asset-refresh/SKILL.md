---
name: adb-static-site-hashed-asset-refresh
description: Use when pushing a new hashed-asset web build to an Android phone over adb and stale bundles must not linger.
tags: ["adb", "android", "deploy", "静态站点", "自习"]
---

# 安卓静态站点换版：adb 覆盖推送后清理旧 hash 资源并逐个核对 html 引用

把本地重新构建的 `out/android/` 推到手机的 `/sdcard/Download/duo/` 时，`adb push` 只会新增/覆盖同名文件，**不会删掉上一版带 hash 的 asset**。本流程是：先 `adb pull` 备份 → 推送 → 用本地构建做集合差找出手机上已失效的 hash 文件 → `mv` 到 `_old-` 前缀而不是 `rm` → 从手机上的 html 里反查引用并逐个确认存在。它不负责重启手机上的 node 中继进程（另见 Termux/relay 相关 skill），也不负责 pnpm 构建本身的正确性。

## 何时使用

- 触发语：「提交推送并更新到我的手机上」「把新版本推到手机」「手机上的页面还是旧界面」。
- 站点是 vite/rollup 这类产出 `index-<hash>.js`、`games-<hash>.css` 的构建，手机目录是「累积覆盖」语义。
- Don't use for：手机上只有单文件（`relay.mjs`）要换、App APK 安装、需要清空整个目录（那是 backup-then-remove 的场景）、iOS/其他设备。

## 工作流程

1. 确认设备在线并拿到型号：`adb devices -l`，应出现类似 `10AF4711YA00408        device usb:1-1.3 product:PD2405M model:V2405A device:PD2405 transport_id:4`。先用 `adb shell 'ls -la /sdcard/Download/duo/; ls -la /sdcard/Download/duo/web'` 看现状与时间戳。
2. 推送前必须备份（scratch 目录，会话结束会没，交付时提醒用户另存）：
   `mkdir -p "$PI_SCRATCH_DIR/phone-backup-$(date +%Y%m%d-%H%M%S)" && B=$(ls -d "$PI_SCRATCH_DIR"/phone-backup-* | tail -1) && adb pull /sdcard/Download/duo/. "$B/duo"`
   参考输出 `13 files pulled, 0 skipped`，备份 424K。
3. 用项目自带脚本构建并推送，不要手拼 adb 命令。参考仓库 `package.json`：
   `"android": "pnpm build && pnpm --filter @duo/dev-server bundle && cp -R apps/guest-web/dist out/android/web"`
   `"android:push": "pnpm android && adb push out/android/. /sdcard/Download/duo/"`
   跑 `pnpm android:push`，成功行是 `out/android/./: 15 files pushed, 0 skipped`。
4. 以本地构建为基准找出手机上已失效的旧文件（先 `tr -d '\r'`，adb shell 输出是 CRLF）：
   `P=/sdcard/Download/duo && STALE=$(adb shell "ls $P/web/assets" | tr -d '\r' | while read f; do [ -f "out/android/web/assets/$f" ] || echo "$f"; done) && echo "$STALE"`
   参考得到 10 个：`games-BjsW2jhq.js`、`games-DqQLyMyc.css`、`host-DWON02XS.js`、`index-B6_SONje.js`、`index-BmSEmiAD.js`、`index-CpMgTL2G.js`、`index-F_ew1rbd.js`、`rules-B8f4E9e8.js`、`rules-C744xKXr.js`、`rules-Dz2MEQnx.js`。
5. **挪走而不是删除**，并且要挪出 `web/assets/` 目录（挪到父目录 `duo/_old-*`），否则静态目录里仍是一个可被访问的 `.js`：
   `for f in $STALE; do adb shell "mv $P/web/assets/$f $P/_old-$f" && echo "已移到 _old- → $f"; done`
6. 从手机上的 html 反查引用，不要相信本地构建清单：
   `adb shell 'cat /sdcard/Download/duo/web/index.html; echo; cat /sdcard/Download/duo/web/host.html' | tr -d '\r' | grep -o '[a-zA-Z0-9_.-]*\.\(js\|css\)' | sort -u`
   参考得到 8 个引用（`games-CC7zjn-d.js`、`games-Dm_4GPpn.css`、`host-U53WrM8_.js`、`index-BM3rga2g.js`、`rules-BFCOh6Y3.js`、`rules-DFZUVsKg.js`、`rules-tJkdL3kb.js`、`rules-y2z-w7sB.js`），再逐个 `OK   <file>` 比对手机上是否真的存在；数量也要对得上（本地 `out/android/web/assets` 12 个 vs 手机 `ls ... | wc -l` 12 个）。
7. 内容级验证：`adb shell 'grep -l "<新功能中文名>" /sdcard/Download/duo/web/assets/*.js'`。参考 `grep -l "你画我猜"` 命中 `games-CC7zjn-d.js` 与 `rules-y2z-w7sB.js`，证明推上去的确实是含新功能的 bundle。
8. 交付时明确告知：手机上调起的是旧进程时新前端连不上新中继，需要先停掉再重启（参考：Termux 里跑着的 `node relay.mjs` 必须停掉重跑 `node /sdcard/Download/duo/relay.mjs`）。

## 陷阱

- **`adb push` 是增量覆盖，旧 hash 文件会一直堆着。** 目录里同时存在新旧两套 `index-*.js` 时，谁被加载取决于 html 里写的是哪一个；只更新文件不核对引用，页面就是白屏或旧版本。
- **adb shell 输出带 `\r`。** 不 `tr -d '\r'` 就做文件名比较，本地每个文件都会被判成「不存在」。
- **`while read` 循环里的 `adb shell` 会吃掉循环的 stdin。** 步骤 6 的逐个引用核对只输出了一行 `OK   games--h_maMUj.css` 就结束，看起来像「只有 1 个引用」，而 html 里其实有 9 个。给循环里每一条 `adb shell` 都加 `</dev/null`（包括外层取 `cat index.html` 的那条），修正后输出 9 行 `OK`，`引用数: 9`。核对引用数量与 html 实际 `<script>`/`<link>` 条数是否一致，不要接受只有 1 行的结果。步骤 4 的 STALE 循环同样适用：循环体里的 `adb shell "mv ..."` 也要带 `</dev/null`，否则只会挪走第一个文件。
- **时间戳不是证据。** `ls -la` 显示 `2026-10-30 15:44` 只能说明被写过，不能说明内容是新的；必须 `grep -l "你画我猜"` 这种内容断言 + html 引用存在性两条一起给。
- **不要先 `rm` 再验证。** 顺序必须是 pull 备份 → push → 挪旧文件 → 核对引用。反过来一旦新 bundle 少一个 chunk，手机端就没有可回退的副本（scratch 备份会随会话消失）。
- **`_old-` 文件不要留在 `web/assets/` 里。** 留在静态目录里的 `.js` 仍可被访问，也会被「列目录」类的排查误当成在用资源；挪到 `duo/` 根下。
- **本地工作区干净不等于远端已更新。** 推送后要 `git fetch origin main && git show-ref origin/main && git status -sb`，看到 `## main...origin/main` 且 ref 指向最后一次提交（参考 `d153660841836a13b11eccc9c622d55b772918ae`）才算完成；在 fetch 之前对 `origin/main` 做 rev-parse 可能直接 `fatal: Needed a single revision`。
- **一次推送里混多种主题会让回滚困难。** 参考做法：功能本体和截图分成两个提交（`da8d845 添加你画我猜`、`d153660 补充 README 用的实机截图`），再一次性 `git push origin main`。

## 验证

`adb shell 'ls /sdcard/Download/duo/web/assets | wc -l'` 与本地 `ls out/android/web/assets | wc -l` 数量相同（参考两侧都是 12），且从手机 html 提取出的每一个 `*.js`/`*.css` 都能在手机上 `ls` 到（参考 8 个引用全部 `OK`）；同时 `git status -sb` 输出 `## main...origin/main` 无 ahead/behind，`git show-ref origin/main` 指向最后一次提交。
