---
name: macos-unsigned-electron-adhoc-codesign
description: Use when a locally packaged unsigned Electron .app on Apple silicon dies at launch with Code Signature Invalid.
tags: ["自习"]
---

# Run a locally packed unsigned Electron app on Apple silicon

Diagnoses a locally built Electron `.app` (for example `desktop/build/mac-arm64/dodo.app`) that exits right after launch with no window and no log, and makes it runnable with an ad-hoc signature. It does NOT produce a distributable build: no Developer ID, no notarization, no entitlements work.

## When to Use

- Trigger phrases: "本地包起不来", "打包后的客户端闪退", "open 之后进程不在", "用打包版验证打点/登录".
- Symptoms: `open -n <app> --args ...` returns silently, `pgrep -fl "mac-arm64/dodo.app"` prints nothing, `curl -s http://127.0.0.1:<port>/json/list` prints nothing, and the stdout/stderr log file is 0 bytes.
- Don't use for: apps launched from a dev server (`electron .`), apps that run but crash with a JS error (read the log instead), or Intel builds.

## Procedure

1. Stop any older instance first, including the dev Electron. Its path is under `node_modules/.pnpm/electron@<ver>/...`, so a pattern for the packaged `.app` path misses it. Check with `pgrep -fl "Electron.app/Contents/MacOS/Electron|desktop/build/mac-arm64/dodo.app/Contents/MacOS/dodo" | cut -c1-200`, then `kill <pid>` and confirm with `pgrep -f "desktop/node_modules/.pnpm/electron" || echo DEV_GONE`.
2. Launch the binary directly (not through `open`) in the background so stderr is captured: `<app>/Contents/MacOS/dodo --remote-debugging-port=9334 > "$PI_SCRATCH_DIR/packed.log" 2>&1` with bash `runInBackground`. Use a port different from the dev instance (the dev instance used 9333).
3. If the process is gone and the log is empty, read the newest crash report: `ls -t ~/Library/Logs/DiagnosticReports 2>/dev/null | head -3`, then `f=~/Library/Logs/DiagnosticReports/<name>.ips; jq -r 'select(.exception) | {exception, termination, procPath}' <(tail -n +2 "$f")`. The first line of an `.ips` file is a separate JSON header, so skip it with `tail -n +2`.
4. Match the signature: `"signal": "SIGKILL (Code Signature Invalid)"`, `"namespace": "CODESIGNING"`, `"indicator": "Invalid Page"`. Only then apply the fix.
5. Ad-hoc sign the local build artifact: `A=<abs path>/desktop/build/mac-arm64/dodo.app; codesign --force --deep -s - "$A" 2>&1 | tail -2; codesign -v "$A" && echo SIGN_OK`. Expect `replacing existing signature` and `SIGN_OK`. Use `timeout` 300 for the command.
6. Relaunch as in step 2, wait about 15 s, then `curl -s http://127.0.0.1:9334/json/list | jq -r '.[] | "\(.type) \(.url)"'`. A running app lists `page app://localhost/...` entries.
7. When the test is done, quit the local app with `pkill -f "desktop/build/mac-arm64/dodo.app/Contents/MacOS/dodo"` and reopen the installed one with `open -a /Applications/dodo.app`. Check with `pgrep -f /Applications/dodo.app/Contents/MacOS/dodo`.

## Pitfalls

- `open -n <app> --args ...` printing nothing and returning exit 0 looks like a successful launch. It is not; check `pgrep` and the CDP `json/list`.
- The app exposes several CDP pages (`/lightweight-chat`, `/desktop-pet`, `/desktop-pet-bubble`, `/space/<id>/conversation/new`). A script that takes the first `app://localhost/` page can land on the pet window. Select by URL, for example `p.url.includes('/space/')`.
- Resource timing (`performance.getEntriesByType('resource')`) returned an empty list for requests made over the `app://` scheme, so it does not prove a request was sent. Check the server side or the response status from `fetch` instead.
- Ad-hoc signing changes only `desktop/build/`; it does not make the package distributable. Say so in the report and do not commit build output.
- A locally launched build may take over the `dodo://` login-callback protocol registration. After switching back to `/Applications/dodo.app`, state that the callback registration was not verified.
- Do not quit the user's installed app silently. Name it in the report when you had to close and reopen it.

## Verification

- `codesign -v "$A" && echo SIGN_OK` prints `SIGN_OK`.
- `curl -s http://127.0.0.1:9334/json/list` lists at least one `page app://localhost/space/...` entry, and `pgrep -fl "mac-arm64/dodo.app"` shows the process.
