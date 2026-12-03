---
name: electron-offline-binary-install
description: Use when an Electron binary download fails with fetch failed and a cached zip may allow an offline install.
tags: ["自习"]
---

# Electron Offline Binary Install and Smoke Check

Gets a project's `electron` dependency running on macOS when the npm package installs but the binary download is blocked. It reuses a zip already in the local Electron cache by pinning the matching version, then checks the app with a smoke run and an idle CPU/RSS sample. It does NOT fix a missing cache (if there is no cached zip, the network must be unblocked) and does NOT prove the app works on other machines.

## When to Use

- Trigger phrases: `npx electron --version` throws from `node_modules/electron/cli.js`, `TypeError: fetch failed` from `install.js`, "electron 装不上", "Electron.app 不存在".
- `npm install --save-dev electron` finished, but `node_modules/electron/` has no `dist/` and no `path.txt`.
- Don't use for: electron-builder or packaging problems, npm registry failures (the package itself did not install), or non-macOS cache paths.

## Procedure

1. Install the package: `npm install --save-dev electron --no-audit --no-fund`. In the reference run this resolved to `electron@45.0.0`.
2. Check the binary: `ls node_modules/electron/` (no `dist`) and `cat node_modules/electron/path.txt` (empty). `npx electron --version` fails with a stack trace at `node_modules/electron/cli.js`.
3. Retry the download once: `node node_modules/electron/install.js`. Output `TypeError: fetch failed` means the network is blocked. Do not loop on it.
4. Look for an already downloaded zip: `ls ~/Library/Caches/electron ~/.cache/electron`. The reference run had `electron-v41.0.3-darwin-arm64.zip` plus a hash directory.
5. Pin the exact cached version and install offline: `npm install --save-dev electron@41.0.3 --prefer-offline --no-audit --no-fund`. Expect the warning `electron@41.0.3 (postinstall: node install.js)` under `install-scripts`; the binary was still extracted from the cache.
6. Confirm: `ls node_modules/electron/dist` lists `Electron.app`, and `cat node_modules/electron/path.txt` prints `Electron.app/Contents/MacOS/Electron`.
7. Run the app's own self-check if it has one (here `npx electron . --smoke`, which opens the real window and prints a list of checks). Read each line; all must be marked passing.
8. Sample idle cost for a resident app: start it with `(npx electron . > "$PI_SCRATCH_DIR/run.log" 2>&1 &)`, `sleep 22`, collect pids with `pgrep -f "<project>/node_modules/electron/dist/Electron.app"`, then `ps -o pid,%cpu,rss,etime,comm -p "$PIDS"` and sum the `%cpu` and `rss` columns. Reference result: 4 processes, CPU 0.6%, RSS 337 MB.
9. Stop it: `pkill -9 -f "<project>/node_modules/electron/dist"`, then `pgrep -f "<project>/node_modules/electron/dist" | wc -l` must print 0. If it does not, list what is left with `pgrep -fl` and `kill <pid>` the main process (see Pitfalls).
10. Tell the user that the version was pinned to the cached one (41.0.3 instead of the latest 45.0.0) and why.

## Pitfalls

- `npm install` exiting 0 looks like success but only the JS package was installed. The binary is a separate postinstall download. Check `dist/` and `path.txt`, not the exit code.
- Only the cached version works offline. Running `npm install --save-dev electron` again without a version pulls the newest release and fails the same way.
- A probe script run outside the project (`npx electron "$PI_SCRATCH_DIR/probe.js"`) reports `name= Electron` and `userData= .../Application Support/Electron`, not your app's. The app name comes from `package.json` (`productName`) only when started as `electron .` in the project directory. To get the true save path, add a flag to the app that prints it and exits (here `--where` printed `/Users/liancong/Library/Application Support/摸鱼挂机/save.json`).
- Do not add always-true checks to a smoke test (for example `!win.isResizable() || true`). Write the real condition, otherwise the green result means nothing.
- The summed RSS of the Electron processes double counts shared memory, so quote it as an upper bound.
- Lines such as `GPU process exited unexpectedly: exit_code=15` and `Network service crashed or was terminated` in the log after `pkill -9` are caused by the kill, not app defects.
- A smoke run only proves the window layer on this machine. It does not prove the tray icon, the global hotkey, or login-item behaviour; say so unless you tested them.
- A green smoke run can hide a crash on the non-smoke path. In the reference run the `--smoke` branch returned before `createTray()`, so 13 checks passed while a real launch logged `UnhandledPromiseRejectionWarning: ReferenceError: HOTKEY is not defined` and no tray icon was created. Fix: move the menu into a pure function (`trayMenuTemplate()`) and have the smoke run call `Menu.buildFromTemplate(trayMenuTemplate())`. Also add checks that the tray icon file loads and the hotkey string is valid (17 checks after the change). Add `.catch` on `app.whenReady().then(start)` that prints `[moyu] 启动失败：` and calls `app.exit(1)`, so a startup error is never silent.
- Always do one real launch after the smoke run and read the log: `(cd <project> && npm start > "$PI_SCRATCH_DIR/live.log" 2>&1)` as a background task, then `sleep 6`, `grep -v "^$" live.log | tail`, and `pgrep -f "<project>/node_modules/electron/dist" | wc -l`. Print the window state at startup (`win.getBounds()`, `isVisible()`, `isAlwaysOnTop()`) so the log proves where the window is. The user cannot see an app that was launched and killed within seconds, so tell them it is running now and how to stop it.
- `npx electron . --smoke` printing nothing and exiting 0 means another instance of the same app still holds the single-instance lock (`SingletonLock` in the userData directory); Electron treats the smoke run as a second launch. Stop the resident instance first. Do not read the empty output as a pass.
- `pkill -f "<project>/node_modules/electron/dist"` killed only the helper processes in the reference run; the main process (pid 1016) survived and `pgrep ... | wc -l` still printed 3. Find it with `pgrep -fl "<project>/node_modules/electron/dist" | head`, run `kill <pid>`, and re-check that the count is 0. A leftover `SingletonLock` symlink after the process is gone is a stale lock and harmless.
- Do not edit `main.js` by line number from memory. Two consecutive `PUT <a>.=<b>:` edits replaced ranges that held other declarations: the first deleted `HOTKEY`, the second (restoring it) deleted `SMOKE`, giving `ReferenceError: SMOKE is not defined` at `start`. Re-read the exact block right before each range edit, include every line of the range in the replacement, and run `node --check main.js` plus the smoke run after each edit.

## Verification

- `ls node_modules/electron/dist` shows `Electron.app` and `cat node_modules/electron/path.txt` prints `Electron.app/Contents/MacOS/Electron`.
- The smoke run prints no failing check line and exits 0.
- `pgrep -f "<project>/node_modules/electron/dist" | wc -l` prints `0` after cleanup.
