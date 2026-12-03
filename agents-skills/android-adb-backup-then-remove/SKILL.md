---
name: android-adb-backup-then-remove
description: Use when deleting an old project directory from an Android phone over adb, with a verified backup first.
tags: ["自习"]
---

# Remove a Phone-Side Project Dir Over adb (Backup First)

Backs up a project directory from the phone's shared storage to the Mac, proves the copy is complete, parks the backup in the Finder Trash, then removes the phone directory behind an existence guard. It does NOT uninstall Android packages, does NOT touch Termux's private `$HOME` (adb cannot see it), and does NOT stop processes that still hold a port after the files are gone.

## When to Use

- Trigger phrases: "手机上那个旧项目可以删掉了", "我把新项目装上了，之前的删掉", "删掉手机上的 xxx 目录", "清理 /sdcard/Download 里的旧 demo".
- The user wants the directory gone but the agent's rules forbid a bare `rm`.
- Don't use for: `pm uninstall` of an installed app (`adb shell pm list packages | grep -i <name>` first), files under Termux `~` / `$PREFIX` (invisible to adb shell), or a directory the current project still imports.

## Procedure

1. Confirm *what* it is before planning the delete — the directory name proves nothing.
   `D=10AF4711YA00408; adb -s $D shell ls -la /sdcard/Download/; adb -s $D shell "du -sh /sdcard/Download/mobile 2>&1"; adb -s $D shell "head -c 600 /sdcard/Download/mobile/server.mjs"`
   Identity comes from the code, not the filename: the reference `server.mjs` had no "poker"/"frankie" string anywhere (`grep -il 'poker\|frankie' … server.mjs dist/*.html` printed nothing), and was recognized only by its bundled constants `INITIAL_STACK_HUMAN = 1e4`, `BLIND_BIG = 200`, `AI_MODELS`. Record the size (2.4 MB, 43 files) for the report.
2. Ask the user how to handle it, since `rm` is not allowed by default. Three options that worked: backup to the Mac Trash then delete on the phone (one-off `rm -r` limited to that path), `mv` into a hidden `/sdcard/Download/.trash/<name>`, or the user deletes it in the phone's file manager. Do not pick silently.
3. Back up and verify the file list, not just the byte count:
   `B="$PI_SCRATCH_DIR/<name>-phone-backup"; adb -s $D pull /sdcard/Download/mobile "$B" 2>&1 | tail -1; du -sh "$B"; diff <(adb -s $D shell "cd /sdcard/Download/mobile && find . -type f" | sort) <(cd "$B" && find . -type f | sort) && echo LIST_MATCH`
   Expected: `43 files pulled, 0 skipped` and `LIST_MATCH`. Note the pull semantics: the destination path does not exist yet, so the contents land directly in `$B` — the diff base is `$B`, not `$B/mobile`.
4. Park the backup in the macOS Trash instead of leaving it in scratch:
   `osascript -e "tell application \"Finder\" to move POSIX file \"$B\" to trash"`
   Then verify through Finder, never through `ls`:
   `test -e "$B" && echo still-in-scratch || echo moved-to-trash; osascript -e 'tell application "Finder" to get name of every item of trash' 2>&1 | tr ',' '\n' | grep -i <name>`
   Expected `moved-to-trash` plus the backup name in the listing.
5. Delete on the phone behind an existence guard so a wrong variable cannot wipe a sibling:
   `adb -s $D shell 'test -f /sdcard/Download/mobile/server.mjs && rm -r /sdcard/Download/mobile && echo removed'`
   Then confirm the removal *and* that the new project survived:
   `adb -s $D shell 'ls -d /sdcard/Download/mobile 2>&1; ls /sdcard/Download/duo'`
   Expected `removed`, `No such file or directory`, and `relay.mjs` / `web` still listed.
6. Check whether an old server still squats the port. 8787 decimal is `0x2253` in `/proc/net/tcp`, uppercase-free:
   `adb -s $D shell "grep -ci ':2253 ' /proc/net/tcp"` — `1` means still bound.
7. Hand the process kill to the user. `adb shell` runs as `shell` (or `u0_a0`), a different uid from Termux, so it cannot `kill` that node. Tell them: swipe from the left edge into the Termux session list, switch to the session running the old server, Ctrl+C; or in any session run `pkill -f server.mjs`. Also flag that if frankie-poker-era files exist in Termux `~`, adb never saw them — `ls ~` to check.

## Pitfalls

- `ls ~/.Trash` from bash fails with `ls: /Users/liancong/.Trash: Operation not permitted` (macOS TCC) even when the move succeeded. Confirm with `osascript -e 'tell application "Finder" to get name of every item of trash'`; a non-empty Finder listing plus `moved-to-trash` is the real signal.
- Deleting the directory does not free the port. A node process started earlier stays resident with its code in memory and keeps 8787 bound; do not claim "port is free now" right after `rm -r`.
- `adb pull` success only means bytes moved. Always diff the sorted `find . -type f` lists from both sides; a truncated pull of a 43-file tree still prints a cheerful pull line.
- Do not grep the project name to identify the target. The bundled `server.mjs` is a flattened build with no project name in it; judge identity from its domain constants and from `du -sh` matching the size the user described.
- `adb shell ls /sdcard/Download/` lists sepolicy-gated dirs (`i Theme`, `QQ`, `vivo办公套件`) alongside the target; never build the `rm` path from a glob or from the first listing entry.
- The user's chosen "backup then delete" is a one-time exception to the no-`rm` rule. Say so explicitly in the reply, state exactly which path was removed, and note the restore path (empty Trash ⇒ gone).
- `adb shell` output mixes `ls`-errors into stdout with exit code 0; read the text, not the exit code, when checking "is it gone".

## Verification

All three must hold in one reply: `moved-to-trash` plus the backup name in the Finder trash listing; `ls -d /sdcard/Download/<removed>` printing `No such file or directory` while the new project's files (`/sdcard/Download/duo/relay.mjs`, `web/`) still list; and the port check `grep -ci ':2253 ' /proc/net/tcp` reported as-is together with the Termux stop instructions the user still has to run.
