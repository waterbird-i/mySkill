---
name: obsidian-vault-adb-sync
description: Use when mirroring a local Obsidian vault with its .obsidian config to an Android phone over adb.
tags: ["自习"]
---

# Obsidian Vault adb Sync

Copies a whole local Obsidian vault (notes, attachments, `.obsidian` config, plugins, themes, optionally `.git`) from a macOS machine to an Android phone as one tar archive over `adb`. It does NOT configure git credentials on the phone, does NOT open the vault inside the Obsidian app, and does NOT keep the two sides in sync afterwards.

## When to Use

- Trigger phrases: "把手机上的 obsidian 调到和本机一样", "同步 Obsidian 仓库到手机", "把笔记和插件配置传到手机".
- A phone is connected by USB and `adb devices -l` lists it as `device`.
- Don't use for: ongoing two-way sync (use git, Syncthing or Obsidian Sync), iOS devices, or a phone without adb authorization.

## Procedure

1. Confirm the device: `adb devices -l`. The line must end in `device`, not `unauthorized`. Check the app with `adb shell pm list packages | grep -i obsidian` (expect `package:md.obsidian`).
2. Inspect the target before writing: `adb shell "ls -la /sdcard/Documents/obsidian/"`. A target with no `.obsidian` folder is an empty vault and is safe to replace. Get the free space with `adb shell "df -h /sdcard"`. Get the local sizes with `du -sh .git attachments .obsidian` inside the vault.
3. Ask the user whether to include `.git` (it was 128 MB of a 271 MB vault). Without `.git` the phone cannot use git sync. Do not decide this silently.
4. Remove the old target only if step 2 showed it empty or disposable: `adb shell "rm -rf /sdcard/Documents/obsidian"`. Ask first if it holds notes.
5. Pack on the computer: `tar -czf "$PI_SCRATCH_DIR/obsidian-vault.tar.gz" --exclude='.DS_Store' --exclude='.git/index.lock' -C /Users/liancong Obsidian`. The messages `Could not pack extended attributes: Operation not supported` and `pax format cannot archive sockets` (for `.git/fsmonitor--daemon.ipc`) are warnings and did not break the archive.
6. Push: `adb push obsidian-vault.tar.gz /sdcard/obsidian-vault.tar.gz`. 247 MB took about 7 s at 34.6 MB/s.
7. Unpack on the phone: `adb shell "cd /sdcard/Documents && mkdir -p obsidian && cd obsidian && tar -xzf /sdcard/obsidian-vault.tar.gz --strip-components=1"`. Expect `tar: had errors`. Read each error before acting (see Pitfalls).
8. Delete macOS AppleDouble files that the archive carried over: `adb shell "find /sdcard/Documents/obsidian -name '._*' -delete"`. Repeat the command if the first run only echoed file names. The count check in step 9 decides whether it worked.
9. Compare the Markdown counts. Phone: `adb shell "find /sdcard/Documents/obsidian -name '*.md' | wc -l"`. Local: `find <vault> -name '*.md' -type f | wc -l`. If they differ, list the gap with `comm -23 /tmp/L.txt /tmp/P.txt`, where both files hold sorted relative paths (`find . -name '*.md' | sed 's|^\./||' | sort`).
10. Push any file that failed to unpack on its own. If its name contains `"`, push it under a renamed copy that uses `「」` instead of the quotes, and tell the user the new name.
11. Compare the config, not just file counts: the `cssTheme` and `baseFontSize` fields of `.obsidian/appearance.json` on both sides (read the phone side with `adb shell "cat ..."` piped through `tr -d '\r'`), and the plugin folder count `ls .obsidian/plugins | wc -l` on both sides.
12. Clean up: remove the local archive and temp lists, and run `adb shell "rm -f /sdcard/obsidian-vault.tar.gz"`.
13. Tell the user to open Obsidian on the phone, choose the open-folder-as-vault option, and select `Documents/obsidian`. Also tell them that `obsidian-git` credentials were not migrated (the computer uses the macOS keychain) and must be entered again on the phone.

## Pitfalls

- A Markdown count about double the local one (1256 vs 628 here) looks like "symlinks were followed" but was `._*` AppleDouble files, one per note. Deleting symlink targets did not change the number. Identify the extras with `sed 's|.*/||' | sort` on both lists and look at the names before deleting anything.
- `tar: can't link 'dodo/issues' -> '...': Permission denied` means a local symlink that points outside the vault could not be recreated on the phone. The link is simply missing there. The external content was not copied, so nothing needs cleaning. Find the links with `find . -type l -not -path "./.git/*"`.
- `tar: ...: Operation not permitted` on one `.md` file, and `adb: error: failed to copy ... remote couldn't create file: Operation not permitted` on `adb push`, both mean the file name contains `"`, which the Android storage layer rejects. A direct push cannot fix it. Push a renamed copy (step 10). The vault then differs from the local one by that name, and wikilinks to the old name will break.
- Equal Markdown counts do not prove equal attachments or hidden folders. The size check (`du -sh /sdcard/Documents/obsidian` was 273M against 271M local) is a second signal.
- The phone `.git` came out larger (141M vs 128M) because of the unpacked metadata. This is normal.
- Opening the vault in the Obsidian app was not tested in the session. Do not claim that the vault loads, or that plugins are enabled, until the user confirms it.
- Keep `obsidian-git` auto-push off on the phone if the computer also pushes, to avoid conflicts. Changing the plugin config over adb needs the user's approval first.

## Verification

- The phone Markdown count equals the local count (628 = 628 in the reference run) after the `._*` cleanup and the renamed-file push.
- `appearance.json` reports the same `cssTheme` and `baseFontSize` on both sides, and the plugin folder counts match (17 and 17).
- `adb shell "ls /sdcard/obsidian-vault.tar.gz"` finds nothing, so the temporary archive is gone.
