---
name: macos-app-cached-config-restart-fix
description: Use when a macOS status/tray app reports expired credentials though the config file was just refreshed.
tags: ["macos", "cookie", "troubleshooting", "自习"]
---

# macOS 应用「配置已更新但仍显示过期」的定位与修复

当一个 macOS 状态栏/托盘类应用（参考：`~/Applications/OneAPIStatus.app`）显示「已过期 / 未登录」，而配置文件里的 cookie 或 token 其实已被外部脚本刷新时，用本 skill 判断是「凭据失效」还是「应用只在启动时读一次配置」，并把自动重启逻辑写进同步脚本。它不负责重新登录（UUAP 指纹登录仍要用户自己点），也不去逆向或 patch 应用二进制。

## When to Use

- 触发语：「现在过期了帮我解决一下」「明明刚同步了 cookie 还是显示过期」「重启一下就好了但每次都要手动重启」。
- 有一个外部同步脚本（如 `~/.config/oneapi-status/sync/sync-cookie.mjs`）会把浏览器 cookie 写进 app 的 `config.json`，app 是长驻进程。
- Don't use for：凭据真的过期（此时 curl 也会返回登录页 HTML）、需要改应用本身、或 app 根本没在运行（先 `pgrep` 确认）。

## Procedure

1. 先比「进程启动时间」和「配置写入时间」，这一步几乎直接给出答案：
   `ps -o pid,lstart,command -p $(pgrep -f OneAPIStatus.app/Contents/MacOS); stat -f '%Sm %N' ~/.config/oneapi-status/config.json ~/.config/oneapi-status/last-response.txt`
   参考结果：进程启动 `Thu Oct 29 10:38:48 2026`，而 `config.json` 是 `10:39:36` —— 配置比进程晚 48 秒写入，app 仍在用启动那一刻的旧 cookie。
2. 看 app 最近一次请求到底拿到了什么，而不是只看 UI 文案：
   `grep -c . ~/.config/oneapi-status/last-response.txt; grep -ioE 'uuap[a-z/._-]{0,40}' ~/.config/oneapi-status/last-response.txt | head`
   若出现 `uuapstatic/...`、`error-auth.png`、`logo-in`，说明请求被 302 到 UUAP 登录页，app 拿 HTML 当数据，于是判定「过期」。
3. 用同一份配置手工验证凭据本身是否有效，区分「凭据过期」和「读取时机」：
   `cd ~/.config/oneapi-status; C=$(jq -r '.extraHeaders.Cookie' config.json); for u in $(jq -r '.resolvedEndpoint,.quotaEndpoint' config.json); do echo "== $u"; curl -s -m 12 -H "Cookie: $C" -H 'Accept: application/json' "$u" | head -c 300; echo; done`
   参考结果：`/api/mine/model_status?hours=1` 和 `/api/mine/quota_info` 都返回正常 JSON（含 `"data"`、`monthly_remaining_quota`）。**curl 通而 UI 过期 ⇒ 不是 cookie 问题，是 app 缓存了旧配置。**
4. 确认 app 有没有热重载入口（通常没有，别在这上面耗）：
   `strings ~/Applications/OneAPIStatus.app/Contents/MacOS/OneAPIStatus | grep -iE 'reload|config\.json|login|登录|过期|cookie' | head -40`
   参考：只看到 `config.json`、`autoImportCookieFromBrowser` 和 Chromium 的 `SELECT host_key, name, value, encrypted_value, path, expires_utc, has_expires FROM cookies`，没有 reload 字样 —— stripped 二进制里 grep 不到不等于不存在，但结合第 1、2 步已足够下结论。
5. 手动重启一次并当场验证恢复（quit 要确认真的退出）：
   `osascript -e 'quit app "OneAPIStatus"'; sleep 3; pgrep -f OneAPIStatus.app/Contents/MacOS || echo stopped; open ~/Applications/OneAPIStatus.app; sleep 15; pgrep -lf OneAPIStatus.app/Contents/MacOS; stat -f '%Sm' ~/.config/oneapi-status/last-response.txt; head -c 300 ~/.config/oneapi-status/last-response.txt`
   期望：`stopped`、新 PID、`last-response.txt` mtime 刷新、首行是 `# source: https://oneapi-comate.baidu-int.com/api/mine/model_status?hours=1` 且正文为 JSON。
6. 把「配置更新后自动重启」写进同步脚本，先备份：
   `cd ~/.config/oneapi-status/sync && cp -p sync-cookie.mjs sync-cookie.mjs.bak-$(date +%Y%m%d%H%M%S) && ls sync-cookie.mjs.bak-*`
7. 脚本里做两处改动（参考实现）：
   - 在「写入成功」分支调用重启，`if (result === 'updated') { log(...); restartApp(); }`，不要无条件调用，否则每次 cron 都重启一次。
   - 新增 `restartApp()`：`execSync('pgrep -f "OneAPIStatus.app/Contents/MacOS/OneAPIStatus" || true')` 判空即 return；`execSync('/usr/bin/osascript -e \'quit app "OneAPIStatus"\'', { stdio: 'ignore', timeout: 10000 })`；`execSync('sleep 2; /usr/bin/open -g "$HOME/Applications/OneAPIStatus.app"', { stdio: 'ignore', timeout: 15000 })`；成功 log `已重启 OneAPIStatus.app 以加载新 cookie`，整段包 try/catch，失败只记日志不让同步失败。
8. 验证脚本：语法、真实运行、以及重启函数单独跑一次——
   `N=~/.nvm/versions/node/v24.20.0/bin/node; S=~/.config/oneapi-status/sync/sync-cookie.mjs; $N --check $S && echo syntax-ok; $N $S 2>&1 | tail -3`
   真实运行通常是 `config.json 已是最新（8 个 cookie），未改动`，不会进重启分支，所以再用 awk 抽出主函数替换成只调 `restartApp()` 的临时脚本跑一遍：
   `cd $PI_SCRATCH_DIR; awk '/^main\(\);$/{print "restartApp();"; next} {print}' $S > rt.mjs; $N rt.mjs; sleep 12; pgrep -lf OneAPIStatus.app/Contents/MacOS; stat -f '%Sm' ~/.config/oneapi-status/last-response.txt`
   期望：`已重启 OneAPIStatus.app 以加载新 cookie`、PID 变化、mtime 刷新。
9. 报告里分开写：原因（启动时读一次）、已经做的改动（含备份文件名）、仍要用户手动处理的部分（如 `UUAP_P_TOKEN` 到期时双击 `~/.config/oneapi-status/sync/login.command` 做一次指纹登录）。

## Pitfalls

- **先别怀疑 cookie 过期。** `config.json` 的 mtime 晚于进程启动时间、且用同一份 cookie curl 能拿到 JSON，就说明凭据有效，问题在读取时机。
- **`last-response.txt` 里出现 `uuapstatic/*` 才是关键证据**，那是登录页 HTML；只看到 UI 上「已过期」不能定位。
- **ESM 里不能用 `require`。** `.mjs` 文件里写 `require('node:child_process')` 会直接崩，必须改成顶层 `import { spawn, execSync } from 'node:child_process';`；改完 `node --check` 必跑。
- **`osascript -e 'quit app ...'` 不保证退出**，后面必须 `pgrep -f ... || echo stopped` 确认，否则 `open` 只是把旧实例前置，测试会假通过。
- **用 `open -g` 而不是 `open`**，避免同步脚本在后台把窗口抢到前台。
- **真实运行跑到「已是最新，未改动」不代表重启逻辑正确**，必须把 `restartApp()` 单独抽出来执行验证一次。
- **不要顺手清空/重建 `config.json`** 或删 cookie 数据库；本次凭据自始至终有效，清掉反而要用户重新登录。
- 自动重启只在脚本真的写入新 cookie 时触发；如果用户手动改了配置，仍需自己重启 app，报告里要说明。

## Verification

重启后 `stat -f '%Sm' ~/.config/oneapi-status/last-response.txt` 的时间为当前时刻，且 `head -c 300` 显示首行 `# source: https://oneapi-comate.baidu-int.com/api/mine/model_status?hours=1`、正文是含 `"data"` 的 JSON（不再是 UUAP 登录页 HTML），同时 `pgrep -lf OneAPIStatus.app/Contents/MacOS` 的 PID 与重启前不同。
