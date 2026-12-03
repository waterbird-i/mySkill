---
name: termux-adb-run-node-server
description: Use when driving Termux on Android over adb to run a Node server and fix libc++ link errors.
tags: ["自习"]
---

# Run a Node server inside Termux from the host over adb

Types commands into an interactive Termux session on a USB-attached Android phone, grants storage access, repairs the `CANNOT LINK EXECUTABLE` libc++ failure, and proves the server listens by reading `/proc/net/tcp` and bridging the port to the host with `adb forward`. It does NOT install Termux, does NOT root the device, and does NOT set up the phone hotspot (that stays manual: 设置 → 个人热点, disable 客户端隔离).

## When to Use

- Trigger phrases: "帮我执行 termux-setup-storage", "在手机上起 server.mjs", "Termux 里跑起来", "安卓当服务器", "libc++ 报错".
- You must run a long-lived foreground process (a Node/WebSocket server) on the phone and then test it from the host machine.
- Don't use for: installing APKs, file mirroring into the phone (see obsidian-vault-adb-sync), or anything needing root.

## Procedure

1. Find the device id and bring Termux to the foreground:
   `D=10AF4711YA00408; adb -s $D shell am start -n com.termux/.app.TermuxActivity`.
   `Warning: Activity not started, intent has been delivered to currently running top-most instance.` is success, not an error.
2. Use two different channels and pick deliberately:
   - One-shot read-only commands: `adb -s $D shell "<cmd>"` prints stdout directly. Prefer this always.
   - Long-running servers / interactive prompts: type into the Termux session with
     `adb -s $D shell "input text '<command>'"` followed by `adb -s $D shell input keyevent 66` (keyevent 66 = Enter).
3. Read the result with a screenshot, because a typed command's stdout is not captured:
   `adb -s $D exec-out screencap -p > "$PI_SCRATCH_DIR/now.png"` then `read` the PNG. `sleep 3`-`8` before the screencap; `node server.mjs` needed ~8 s.
4. Grant storage. `/sdcard/Download/...` printing `Permission denied` means the grant is missing, and running `termux-setup-storage` only raises the system dialog. Type `termux-setup-storage`, Enter, screencap, then tap 允许 by coordinates with `adb -s $D shell input tap 1001 1349` (read the coordinates off the screenshot on this device). Screencap again and confirm the path prompt turns green with no error.
5. If Node exits with `CANNOT LINK EXECUTABLE "node": cannot locate symbol "_ZNSt6__ndk113..."`, the Termux bootstrap / `libc++_shared.so` is older than the nodejs package. Do not try `ldd` (not installed) and do not reinstall nodejs alone. Run `pkg upgrade -y`, and when it asks about the `sources.list` conflict answer `N` so the mirror config is kept (`input text 'N'` + Enter). Upgrade takes ~1-2 min; poll with screencaps.
6. Confirm the fix with `adb -s $D shell "node -v"` typed in the session → `v24.22.1`. Only then start the server: type `cd /sdcard/Download/mobile && node server.mjs`.
7. Success line to look for in the screenshot:
   `[server] listening on http://localhost:8787` plus `[server] table page: /table   websocket: /ws?code=<ROOM>` and `[server] serving static files from /storage/emulated/0/Download/mobile...`.
8. Prove the listener without any on-device tooling: `adb -s $D shell "grep -i ':2253' /proc/net/tcp"` must print a row like
   `4: 00000000:2253 00000000:0000 0A ...`.
   `/proc/net/tcp` column 2 is `hexIP:hexPort`; **8787 = 0x2253** and `00000000` means all interfaces (0.0.0.0). Compute the hex for any other port before grepping.
9. Verify end to end from the host: `adb -s $D forward --remove-all; adb -s $D forward tcp:8901 tcp:8787`, then
   `curl -s --max-time 8 http://127.0.0.1:8901/healthz` → `{"ok":true,"rooms":0,"uptimeSeconds":43}` and
   `curl -s -o /dev/null -w '%{http_code}\n' --max-time 8 http://127.0.0.1:8901/table` → `200`.
10. Run the real protocol test through that tunnel, for example
    `node "$PI_SCRATCH_DIR/lan-two-device.mjs" 127.0.0.1:8901 ANDROIDTEST` and require the tail `LAN simulation: 11/11 passed` with per-seat hole-card privacy lines.
11. Clean up the tunnel with `adb -s $D forward --remove-all` and re-check the listener still answers (`grep -c ':2253' /proc/net/tcp` > 0). Leave the server running and tell the user `Ctrl+C` in Termux is how to stop it.

## Pitfalls

- `input text` does not expand shell variables for you and quoting is fragile. `input text 'ldd \$PREFIX/bin/node'` mangled the command; prefer `adb -s $D shell "..."` for anything with `$PREFIX`, `$?` or subshells.
- The Android shell has almost nothing installed: `curl` → `/system/bin/sh: curl: inaccessible or not found`, `ldd` → not found, and `awk` is mawk, so `strtonum` fails with `awk: calling undefined function strtonum`. Never build the port check on those; read `/proc/net/tcp` and convert hex yourself.
- `ip addr show wlan0` printed nothing on this phone — the only interface with an `inet` address was `ccmni0` (mobile data, `100.102.198.24`), because the hotspot was not on. Use `adb -s $D shell ip -4 addr | grep -E 'inet |^[0-9]+:'` to see what actually exists, and do not quote a LAN IP that no interface has.
- Do not try to start the server with `adb shell "cd ... && node server.mjs"`: the server blocks that shell and you get no exit code, no output, no way to stop it. Interactive typing is the right channel for a foreground daemon, one-shot `adb shell` for everything else.
- `pkg upgrade -y` stopping at a `sources.list` prompt is not a hang. Answering `Y` can overwrite the user's mirror; answer `N` unless the user says otherwise.
- A screenshot showing the directory in green means the `cd` succeeded, not that `node` ran. Read the actual error/`listening on` lines before reporting success.
- Phones with aggressive background policies kill Termux when the hotpot starts or the screen locks (vivo OriginOS here). Tell the user to set 设置 → 应用 → Termux → 电池 → 不限制, allow autostart, and lock it in recents; otherwise the server dies mid-game.
- The `8787` port is this project's default. Recompute the `/proc/net/tcp` hex for any other port instead of grepping `:2253` blindly.

## Verification

- `adb -s $D shell "grep -i ':2253' /proc/net/tcp"` returns a row starting `00000000:2253`.
- After `adb -s $D forward tcp:8901 tcp:8787`, `curl -s http://127.0.0.1:8901/healthz` returns JSON containing `"ok":true` and `/table` returns `200`.
