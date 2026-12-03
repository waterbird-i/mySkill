---
name: macos-gui-app-detached-launch
description: Use when a macOS GUI or Electron app launched from bash dies right after the tool call ends with no quit events.
tags: ["自习"]
---

# macOS GUI App: Launch Detached From the Agent Process Tree

Diagnoses an app that "keeps closing by itself" when it was started from a `bash` tool call, and keeps it alive by handing it to launchd with `launchctl submit`. It does NOT fix real app-side exits (an explicit `app.quit()`, a crash, a window `close` handler), and it does NOT make the app survive a reboot.

## When to Use

- Trigger phrases: "总是自动关闭", "一会儿就退出了", "app keeps closing", "悬浮窗/托盘应用启动后消失".
- The app (Electron or any macOS GUI process) was started by you with `&` or `nohup` inside `bash`, and it disappears around the time that tool call returns.
- Don't use for: an app that quits while you are not running anything from `bash` (look at its own quit/close handlers), headless servers, or Linux/Windows hosts.

## Procedure

1. Rule out app code first with `grep` on the main file, for example pattern `close|quit|destroy|setTimeout|interval|unref` in `main.js`. In the reference run the `close` handler only called `event.preventDefault()` and `win.hide()` when `quitting` was false, and `window-all-closed` was an empty handler. Nothing quit the app by itself. A narrower scan `app\.quit|before-quit|will-quit|window-all-closed|process\.exit` plus a `read` of each hit classifies every `app.quit()` (here: single-instance lock at line 31, tray menu 退出摸鱼挂机 at 191, IPC `app:quit` at 276). If the user only says "本地启动" for a project you already know at the same path, skip the probe/repro steps 2-5 after that scan and go straight to the `launchctl submit` in step 6.
2. Put an observer in `$PI_SCRATCH_DIR`, not in the project. `probe.js` registers `app.on("before-quit")`, `app.on("will-quit")` and `process.on("exit")` and logs each with a timestamp. `entry.js` does `require("<scratch>/probe.js")` and then `require("<project>/main.js")`.
3. Launch it the way that failed: `cd <project> && nohup ./node_modules/.bin/electron "$PI_SCRATCH_DIR/entry.js" > "$PI_SCRATCH_DIR/probe.log" 2>&1 &`. Check liveness with `pgrep -f "<project>/node_modules/electron/dist" | wc -l` in this call and again in a later call.
4. Read the result. The process alive in the first call (5 matches after `sleep 20`) but gone in the next call (0 matches), with `probe.log` showing only the load line and no `before-quit`, `will-quit` or exit event, means the process was removed from outside. It did not exit through app code.
5. Confirm the timing in the system log: `log show --last 10m --style compact --predicate 'eventMessage CONTAINS "<pid>"'`. In the reference run launch was 14:28:21 and `Process death` was 14:28:42, which is when the first `bash` call (ending its `sleep 20`) returned.
6. Fix by handing the app to launchd: `launchctl submit -l com.moyu.idle -- /Users/liancong/moyu-idle/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron /Users/liancong/moyu-idle`. Expect `submit rc=0`. Find the pid with `pgrep -fl "<project>/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"`.
   For an npm-script stack (Tauri: `npm start` = `tauri dev`) the job needs a shell plus an explicit PATH, because launchd does not inherit the login shell's nvm/cargo paths:
   `launchctl submit -l com.moyu.idle -- /bin/bash -c "export PATH='/Users/liancong/.nvm/versions/node/v24.20.0/bin:/Users/liancong/.cargo/bin:/usr/bin:/bin:/usr/sbin:/sbin'; cd /Users/liancong/moyu-idle && exec npm start > $PI_SCRATCH_DIR/dev.log 2>&1"; echo "submit rc=$?"`
   `exec` keeps a single chain (launchd bash → `npm start` → `node node_modules/.bin/tauri dev` → `target/debug/moyu-idle`). To restart an already-running job, `launchctl remove com.moyu.idle; sleep 3; pgrep -fl "moyu-idle"; echo ---` and then submit again — `remove` takes the whole tree down and the new submit rebuilds from source.
7. Verify from a separate later call: `sleep 45`, then `ps -o pid,ppid,etime,command -p <pid>` (PPID must be `1`) and `launchctl list | grep -i "<label>"` (expect `<pid>` then `0` then the label).
8. Clean up probe files by moving them (`mkdir -p "$PI_SCRATCH_DIR/trash" && mv ... "$PI_SCRATCH_DIR/trash/"`), do not delete, and do not touch project source.
9. Tell the user how to stop it (`launchctl remove <label>`), that the launchd job lasts only for the current login session, and that the app's own login-item setting handles restarts.

## Pitfalls

- `&` or `nohup` looks like it detaches the process but did not: the app was still reaped once the originating tool call ended. A survival check in the same call that started the app proves nothing. Re-check in a later call.
- Absence of any quit event is the signal. Do not conclude "the app crashed" or add `app.quit` logging to the product code before ruling out the launcher.
- Right after `launchctl submit`, a `ps -o pid,ppid,command` check that filters by a pattern can print nothing and make the call exit 1 even though the submit worked (`submit rc=0`). Look up the pid with `pgrep -fl` and rerun `ps -p <pid>`.
- Unsigned local Electron logs such as `Refusing connection from Electron(<pid>), process not properly entitled` in the system log are noise, not the cause.
- The cause was inferred from timing and the launchd outcome (alive at `ppid=1` after 53 s and later). It was not tied to a named killer process, so state it as the explanation that fit, not as a proven signal source.
- An existing `com.moyu.idle` label is often not the Electron binary but a leftover `/bin/bash -c "... exec npm start > ..."` wrapper from an earlier session. Read it with `launchctl list com.moyu.idle | head -30` (fields `Program`, `ProgramArguments`, `OnDemand = false`, `LastExitStatus = 0`) before guessing the start command. Its log path points at the *old* session's scratch dir (`~/.pi-desktop/scratch/<old-uuid>/dev.log`), so after a source change you must resubmit with the current `$PI_SCRATCH_DIR` or you will be reading a stale log.
- launchd jobs get a minimal PATH: without the `export PATH='<nvm>/bin:<cargo>/bin:/usr/bin:/bin:/usr/sbin:/sbin'` prefix the job dies at once on `npm: command not found` / `cargo` not found, while `submit rc=0` still prints success.
- `pgrep -fl "<project>"` printing nothing right after `launchctl remove` is expected (output was just `---`), not a failed shutdown. Judge the restart from a later call, not from that same one.

## Verification

- A `bash` call made at least 45 s after the submit shows the app pid with `PPID` `1` and `ELAPSED` past the old death point (about 20 s).
- `launchctl list | grep -i "<label>"` prints the pid and exit status `0`.
- The app's own state keeps updating (in the reference run the save file's `lastSeen` kept advancing). Find the `userData` dir even when the app name is non-ASCII with `for d in "$HOME/Library/Application Support"/*; do case "$(basename "$d")" in *moyu*) echo "$d"; ls -la "$d"/save.json 2>/dev/null;; esac; done` (here `/Users/liancong/Library/Application Support/摸鱼挂机/save.json`), then `F="<dir>/save.json"; date "+now=%s"; node -e 'const s=require(process.argv[1]);console.log("lastSeen=",s.lastSeen,"ago_sec=",Math.round((Date.now()-s.lastSeen)/1000))' "$F"` → `ago_sec` in the low single digits.
- A window is really rendering, not just a live main process: `pgrep -fl "<project>/node_modules/electron/dist/Electron.app/Contents/Frameworks" | wc -l` prints `3` helpers, and `ps -o pid,ppid,command -g $(ps -o pgid= -p <pid> | tr -d ' ')` shows the `--type=gpu-process`, `--type=utility ... NetworkService` and `Electron Helper (Renderer)` children parented to the main pid. Without them the main process can be alive with no UI.
- Tauri build: after `sleep 45`, `launchctl list | grep -i moyu` prints `<pid>	0	com.moyu.idle`, `ps -axo pid,ppid,etime,command | grep -E "tauri dev|debug/moyu-idle"` shows `node <project>/node_modules/.bin/tauri dev` with `target/debug/moyu-idle` as its child under the launchd bash, and `tail -5 "$PI_SCRATCH_DIR/dev.log"` ends with `Info Watching <project>/src-tauri for changes...`, `Running \`target/debug/moyu-idle\`` and `[moyu] 窗口 320×300 @ (<x>,<y>) 可见=true 置顶=true`. A negative window `y` there is an external display positioned above the main one, not a placement bug — say so instead of treating it as a failure.
