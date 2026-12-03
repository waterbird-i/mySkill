---
name: macos-launchctl-submitted-respawn-stop
description: Use when a dev server or app on macOS comes back with a new PID after kill and a launchctl submitted job may own it.
tags: ["macos", "launchctl", "process", "自习"]
---

# Stopping a respawning macOS process owned by a launchctl submitted job

This skill stops a project's processes (for example `npm start` -> `tauri dev` -> `target/debug/<app>`) when they restart after being killed, because a job registered with `launchctl submit` keeps relaunching them. It removes only that one job. It does NOT delete project files, uninstall plist-based LaunchAgents, or touch processes that belong to other projects.

## When to Use

- Trigger phrases: "关闭本项目", "停掉这个服务", "kill 了又起来了", "PID 一直在变", "端口杀完又被占".
- A project process was killed, and a later `ps` shows the same command with a different PID.
- Don't use when: the process stays dead after a plain `kill` (nothing to remove), the owner is a plist under `~/Library/LaunchAgents` (that is persistent configuration; ask the user before unloading it), or the user means closing the PI-Desktop workspace instead of stopping services (ask).

## Procedure

1. List the project's processes and listeners, and keep only those whose command path is under the workspace:
   `ps aux | grep -iE "moyu|vite|tauri|cargo" | grep -v grep | head -30`
   `lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | grep -iE "node|moyu|vite" | head -20`
   Leave unrelated processes alone (reference: a vite under `/Users/liancong/f1` on 5173 and a preview on 4179 belonged to other projects).
2. Read the `scripts` block of `package.json` with the Read tool so you know the chain (reference: `"start": "tauri dev"`).
3. Stop the processes with `kill <pids>`, wait with `sleep 5`, and run `ps` again. If the PIDs changed (reference: 47338/47403 became 47930/47993, then 48699/48762), something is respawning them. Do not keep killing; go to step 4.
4. Walk the parent chain from the respawned process until ppid is 0 or 1:
   `CUR=<ppid>; for i in 1 2 3 4 5 6; do LINE=$(ps -o pid=,ppid=,command= -p $CUR); echo "$LINE"; P2=$(echo "$LINE" | awk '{print $2}'); if [ -z "$P2" ] || [ "$P2" = "0" ] || [ "$P2" = "1" ]; then break; fi; CUR=$P2; done`
   Reference result: `48690     1 npm start`, a root whose parent is launchd.
5. Look for a launchd job: `launchctl list 2>/dev/null | grep -iE "moyu|tauri|npm"`. Reference row: `48937  -9  com.moyu.idle`, where the first column is the PID of the job's current process.
6. Inspect the job before removing it: `launchctl print gui/$(id -u)/com.moyu.idle 2>/dev/null | head -30` and `ls -la ~/Library/LaunchAgents/com.moyu.idle.plist 2>/dev/null`. Proceed only if the output shows `type = Submitted`, the `arguments` run `cd <this workspace> && exec npm start`, and no plist file exists.
7. Remove the job: `launchctl remove com.moyu.idle 2>&1; echo "exit=$?"` (reference: `exit=0`). Removing the job stops its process tree.
8. Wait and recheck: `sleep 5; ps aux | grep -iE "moyu-idle|tauri dev|npm start" | grep -v grep || echo "无残留进程"` and `lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | grep -E ":1420|:1430" || echo "端口已释放"`.
9. Report which job was removed, that project files were not deleted, any log file the job wrote (reference: `dev.log` under `~/.pi-desktop/scratch/<session>/`), and which other processes were left running.

## Pitfalls

- Killing only the leaf process (`tauri dev` or the app binary) looks like success for a second or two, then the parent relaunches it. Correction: after every kill, wait 5 seconds and compare PIDs before saying it is stopped.
- `kill -9` on the whole chain does not help either, because the launchd job starts a fresh `npm start`. Correction: find and remove the job (steps 4-7).
- In bash, `PPID` is a read-only variable. Using it as a loop variable fails with `/bin/bash: PPID: readonly variable`. Correction: use another name such as `P2`.
- An empty `~/Library/LaunchAgents` listing for the label does not mean no job exists. A `launchctl submit` job has no plist, so `launchctl list` and `launchctl print gui/$(id -u)/<label>` are the only places it shows up.
- Do not remove a label just because its name looks related. Confirm in `launchctl print` that the `arguments` point at the workspace you were asked to stop.
- If `launchctl print` shows a plist-backed job (it has a `path` to a plist rather than `type = Submitted`), it will come back at login. Stop and ask the user before unloading it.

## Verification

`launchctl list | grep -i <label>` prints nothing, `ps aux | grep -iE "<app>|tauri dev|npm start" | grep -v grep` shows no processes 5 seconds after the removal, and the dev-server port from `lsof -nP -iTCP -sTCP:LISTEN` is no longer listed.
