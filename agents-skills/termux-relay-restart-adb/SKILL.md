---
name: termux-relay-restart-adb
description: Use when restarting a Node relay or server running inside Android Termux, driven from the host over adb.
tags: ["adb", "termux", "android", "relay", "restart", "自习"]
---

# 用 adb 重启 Termux 里的 node 中继：换 pid、保住 PORT、按内容验证

手机上那个 `node relay.mjs` 是 Termux 应用私有 uid 下的进程，`adb shell` 既杀不掉也起不来。本流程是：先在 shell 侧识别 pid → 用 `run-as com.termux` 发信号杀掉 → **不要**尝试从 adb shell/run-as 拉起 node（两种方式都会失败）→ 唤醒解锁屏幕、把焦点弄到 Termux、用 `input text` + `KEYCODE_ENTER` 在已有会话里敲命令 → `adb forward` + `/api/info` 与资源内容双重验证。它不负责构建与推送 bundle 本身（见 `adb-static-site-hashed-asset-refresh`），也不负责 Termux 首次安装与 node 二进制获取。

## 何时使用

- 触发语：「帮我重启」「手机上的服务挂了」「换版后中继没生效，重启一下」「relay 进程还在跑旧代码」。
- 目标进程形如 `node relay.mjs`，其 `Uid` 属于 Termux（参考 `/proc/<pid>/status` 里 `Uid: 10325`），设备通过 `adb devices` 可见。
- Don't use for：本机（macOS/Linux）上的进程重启、需要 `kill -9` 整个 Termux 应用、Termux 里根本没有活动会话（那就得先解决 Termux 启动，而不是重启）。

## 工作流程

1. 先定位进程，不要猜端口：
   `adb shell 'ps -A -o PID,PPID,NAME,ARGS 2>/dev/null | grep -i -E "node|relay" | grep -v grep'`
   参考输出 `17039 16962 node node relay.mjs`；同时看 Termux 主体 `adb shell 'ps -A -o PID,PPID,NAME,ARGS | grep -i termux | grep -v grep'` → ` 2118  1045 com.termux com.termux`。
2. 找出监听端口，别假设是默认 8787：`adb shell 'netstat -ltnp 2>/dev/null | grep -E "node|LISTEN"'`，参考实际是 `0.0.0.0:8788`（因为启动时带了 `PORT=8788`，bundle 里 `const port = Number(process.env.PORT ?? DEFAULT_PORT);`、`const DEFAULT_PORT = 8787;`）。
3. 停旧进程：`adb shell 'kill <pid>'` 会失败 —— 参考 `/system/bin/sh: kill: 17039: Operation not permitted`。改用 Termux 自己的身份：
   `adb shell 'run-as com.termux sh -c "kill 17039" 2>&1; echo "exit=$?"'`，参考 `exit=0`；紧接 `adb shell 'ps -A -o PID,ARGS 2>/dev/null | grep "node relay" | grep -v grep'` 应无输出。
4. **不要试图从 adb 侧拉起 node**，两条路都断：
   - `adb shell 'run-as com.termux sh -c "cd /data/data/com.termux/files/home && nohup /data/data/com.termux/files/usr/bin/node /sdcard/Download/duo/relay.mjs > ~/relay-new.log 2>&1 &"'` → 进程立刻消失，日志是 `Error: Cannot find module '/sdcard/Download/duo/relay.mjs'`（run-as 命名空间里看不到 `/sdcard` 挂载）。
   - `adb shell 'cd /data/local/tmp && nohup /data/data/com.termux/files/usr/bin/node ...'` → `nohup: exec /data/data/com.termux/files/usr/bin/node: Permission denied`（SELinux 不让 shell 域执行 app 私有可执行文件）。
   - `am start-foreground-service -n com.termux/com.termux.app.RunCommandService -a com.termux.RUN_COMMAND ...` → `Error: Requires permission com.termux.permission.RUN_COMMAND`。放弃这三条，走下一步。
5. 唤醒并解锁（先确认状态）：`adb shell 'dumpsys power | grep -E "mWakefulness="'`，参考 `mWakefulness=Asleep`。执行 `adb shell 'input keyevent KEYCODE_WAKEUP'`，再用 `adb shell 'dumpsys window | grep mCurrentFocus'` 看焦点是不是还在 `NotificationShade`；必要时 `input keyevent 82` 后上滑 `adb shell 'input swipe 540 1800 540 700 200'`。
6. 确认焦点到 Termux：`adb shell 'am start -n com.termux/.HomeActivity'`（参考会打印 `Warning: Activity not started, its current task has been brought to the front`，这是正常的「已在前台」），再 `adb shell 'dumpsys window | grep mCurrentFocus'` 应含 `com.termux/.app.TermuxActivity`。截图核对提示符与当前目录：`adb exec-out screencap -p > "$PI_SCRATCH_DIR/termux.png"`，用 `sips -Z 900 ... --out ...-s.png` 缩小后读图，参考提示符是 `PORT=8788 node relay.mjs`、目录 `~/Download/duo`。
7. 就地敲命令重启（**`PORT=` 前缀不能漏**，否则回到 8787）：
   `adb shell 'input text "PORT=8788 node relay.mjs"'` → `adb shell 'input keyevent KEYCODE_ENTER'` → `sleep 5` → `adb shell 'ps -A -o PID,ARGS | grep "node relay" | grep -v grep'`，参考新 pid `10979 node relay.mjs`。
8. 端口验证：`adb forward tcp:17878 tcp:8788`（本地端口取一个没占用的），`curl -s -m 5 http://127.0.0.1:17878/api/info` 应返回 `{"port":8788,"addresses":[]}`；`curl -s -m 5 -o /dev/null -w '%{http_code} %{size_download}\n' http://127.0.0.1:17878/` 参考 `200 1103`。
9. 换版重启时再验内容：`curl -s http://127.0.0.1:17878/ | grep -o '[a-zA-Z0-9_.-]*\.\(js\|css\)' | sort -u` 得到的是新 hash（参考 `games-CC7zjn-d.js`、`games-Dm_4GPpn.css`、`index-BM3rga2g.js`），且 `curl -s http://127.0.0.1:17878/assets/games-CC7zjn-d.js | grep -c '你画我猜'` 返回 `1`。
10. 交付时明确两件事：Termux 会话必须活着服务才在；手机被唤醒/解锁了，且若「杀死 Termux 后台」或重启手机，需要再敲一次 `PORT=8788 node relay.mjs`（目录 `~/Download/duo`）。

## 陷阱

- **`adb shell kill` 一定失败，别反复试。** 参考报错 `/system/bin/sh: kill: 17039: Operation not permitted`；同一 uid 的 `run-as com.termux sh -c "kill <pid>"` 才成功。
- **能杀不等于能起。** `run-as ... nohup node /sdcard/...` 的失败信息是 `MODULE_NOT_FOUND`（路径视角问题），`adb shell` 直接执行 node 的失败信息是 `Permission denied`（SELinux）。两者都长得像「脚本写错了」，其实是权限/命名空间；照这两条报错去改路径纯属浪费。
- **`run-as` 启动会把服务带成孤儿或立刻退出。** 即使路径改对，`nohup ... &` 在 `run-as` 会话结束时一起没了，`ps` 里看不到进程。只有 Termux 会话内前台/后台运行才稳。
- **锁屏挡住了所有 UI 操作。** `mWakefulness=Asleep` 时 `input text` 不会进 Termux；必须先 `KEYCODE_WAKEUP` + 解锁，并且用 `dumpsys window | grep mCurrentFocus` 确认焦点是 `com.termux/.app.TermuxActivity` 再敲字。
- **`input keyevent 82` 可能弹出悬浮菜单。** 参考出现 `AtchDlg:com.termux/com.termux.app.TermuxActivity`，此时敲字全进了菜单；先 `input keyevent KEYCODE_BACK` 关掉，再重新确认焦点。
- **`PORT` 前缀漏掉就静默换端口。** 默认 `8787`，`adb forward` 指向 8788 会一直连不上，看起来像「重启失败」。用 `/api/info` 返回的 `port` 字段对齐，不要用「端口能连」当唯一判据。
- **SPA 回退让旧资源也返回 200。** `curl -o /dev/null -w '%{http_code}' .../assets/games-<旧hash>.js` 参考是 `200`，因为中继 `const target = isFile(file) ? file : join(root, "index.html");` 兜底成首页。必须看响应头：旧路径是 `content-type: text/html; charset=utf-8`、body 以 `<!doctype html>` 开头；真资源是 `content-type: text/javascript; charset=utf-8` 且 `cache-control: public, max-age=31536000, immutable`。
- **mtime 不是版本证据。** 手机上的 `relay.mjs` 修改时间仍停在上一版，但内容其实已是新构建；用 `adb shell 'sha256sum /sdcard/Download/duo/relay.mjs'` 与本地 `shasum -a 256 out/android/relay.mjs` 对齐（参考两侧同为 `1ea64a714e9dd842d9dc76ffbc2aa633ab6c387802965a5dd5d7922c3f53e8df`）。
- **用一键脚本 `duo` 重启时，先发 ESC 再敲命令。** 参考顺序：`adb shell 'input keyevent KEYCODE_ESCAPE' </dev/null`、`adb shell 'input text "duo 8787"' </dev/null`、`adb shell 'input keyevent KEYCODE_ENTER' </dev/null`，`sleep 6` 后 `adb shell 'netstat -ltn 2>/dev/null | grep "0.0.0.0:8787"' </dev/null` 应出现 `LISTEN`。只改了前端、没改 relay 源码时，`relay.mjs` 的 sha256 前 16 位不变（参考 `ac9622e9dcefdcd7`，本地与手机一致），这是正常的。前端是否到位要比对 `web/assets` 下的 `games-*.js` / `games-*.css` 文件名，不要用 relay 的 sha 判断。
- **手机 Chrome 里残留的旧房主标签会顶掉新房主页。** 页面文字为 `房间已在另一个房主页面打开，本页已停用`，此时新页面不是房主。执行 `adb shell 'am force-stop com.android.chrome' </dev/null`，再 `adb shell 'am start -a android.intent.action.VIEW -d "http://127.0.0.1:8787/host.html" com.android.chrome' </dev/null`，等 8 秒用 `uiautomator dump` 确认出现 `服务器已就绪`。每次重开房主页都会生成新的房间码，要重新读取，不能沿用旧码。
- **`/api/info` 返回 `"addresses":[]` 且页面显示 `没读到热点地址`，说明热点没开，不是中继故障。** 用 `adb shell 'ip -4 addr show ap0 2>/dev/null | grep inet' </dev/null` 核对，无输出就是热点已关。此时 `adb forward tcp:17878 tcp:8787` 加本机 Node `ws` 客人或 Browser 页仍可连入做功能验证，但要告诉用户真机联机前先开热点。
- **想读 `/proc/<pid>/cwd` 会被拒。** 参考 `Permission denied`，也就无法从 cwd 反推启动目录；启动目录要靠 Termux 截图里的提示符判断。
- **`KEYCODE_WAKEUP` + `input swipe` 解不开锁时，加 `wm dismiss-keyguard`。** 参考：唤醒并 `input swipe 540 1800 540 700 200` 后 `mCurrentFocus` 仍是 `NotificationShade`；执行 `adb shell 'wm dismiss-keyguard'` 再 swipe 一次，焦点变为 `com.termux/com.termux.HomeActivity`（该机没有 PIN）。有 PIN 或图案锁时不要继续猜，请用户手动解锁。
- **`ps -A` 看不到 Termux 会话里的 shell 子进程，只列出 `com.termux`。** 不能据此判断会话不存在。终端界面存在的证据：`adb shell 'uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; cat /sdcard/ui.xml' | tr -d '\r' | grep -o 'text="[^"]*"'` 能列出 `ESC`、`CTRL`、`ALT`、`PGUP` 等额外按键行。
- **按键是否送达终端，用副作用证明，不要看截图。** `adb shell 'input text "touch /sdcard/Download/duo/typed-ok"'` + `input keyevent KEYCODE_ENTER` 后 `ls -la /sdcard/Download/duo/typed-ok` 能看到文件，说明输入已进 shell；验完用 `mv` 挪到 `/data/local/tmp/`，不要留在项目目录。
- **敲了命令但端口没起来、屏幕又读不了时，把输出重定向到文件再看。** `adb shell 'input text "duo >/sdcard/Download/duo/duo.log 2>&1"'` + ENTER，`sleep 5` 后 `adb shell 'cat /sdcard/Download/duo/duo.log'`，同时 `adb shell 'netstat -ltn | grep 0.0.0.0:8787'` 应出现 `LISTEN`。看完日志同样 `mv` 到 `/data/local/tmp/`，再用不带重定向的命令重启一次，作为最终状态。
- **往 Termux 私有目录写文件可以用 `run-as` + stdin，但执行不行。** 安装一键启动脚本：`adb shell 'run-as com.termux sh -c "mkdir -p /data/data/com.termux/files/usr/bin && cat > /data/data/com.termux/files/usr/bin/duo && chmod 700 /data/data/com.termux/files/usr/bin/duo"' < duo`；随后 `adb shell 'run-as com.termux sh -c "sh -n /data/data/com.termux/files/usr/bin/duo && echo SYNTAX_OK"'` 应输出 `SYNTAX_OK`，并用 `shasum -a 256 scripts/duo` 与 `adb shell "run-as com.termux sh -c 'sha256sum /data/data/com.termux/files/usr/bin/duo'"` 比对哈希一致。脚本要有 LF 换行和 `#!/data/data/com.termux/files/usr/bin/sh` 首行。启动仍要在 Termux 会话里敲，不要从 `run-as` 里拉起。

## 验证

`adb shell 'ps -A -o PID,ARGS | grep "node relay" | grep -v grep'` 输出的 pid 与重启前不同（参考 `17039` → `10979`），且 `curl -s -m 5 http://127.0.0.1:17878/api/info` 返回 `{"port":8788,"addresses":[]}`；换版场景下首页提取出的每个 `*.js`/`*.css` 都是新 hash，新 bundle 里 `grep -c '<新功能中文名>'` 为 `1`，旧 hash 路径的响应头是 `content-type: text/html`（SPA 回退）而非 `text/javascript`。
