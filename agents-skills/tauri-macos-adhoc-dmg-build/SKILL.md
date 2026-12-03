---
name: tauri-macos-adhoc-dmg-build
description: Use when packaging a Tauri 2 macOS app as a dmg with ad-hoc signing and no notarization.
tags: ["tauri", "macos", "dmg", "codesign", "自习"]
---

# Tauri 2 macOS dmg with Ad-Hoc Signing

Turns a Tauri 2 app that only bundles `.app` into one that also produces a `.dmg`, ad-hoc signed so it runs on the build machine and on another Mac after right-click-open, and proves the signature and the disk image are intact. It does NOT notarize, does NOT create a Developer ID signature, and does NOT make Gatekeeper accept the app silently on a fresh machine.

## When to Use

- Trigger phrases: "打包 dmg", "ad-hoc 签名", "只给自己用，不用公证", "targets 只有 app 出不了 dmg", a backlog item like "打包 dmg + ad-hoc 签名，方便换机".
- `src-tauri/tauri.conf.json` has `"bundle": { "active": true, "targets": ["app"] }` and no `signingIdentity`.
- Don't use for: App Store or notarized distribution (that needs a real identity plus `APPLE_ID` / `APPLE_PASSWORD` / `APPLE_TEAM_ID` or `APPLE_API_KEY*`), or Electron apps (see macos-unsigned-electron-adhoc-codesign).

## Procedure

1. Back the config up before editing: `mkdir -p backups && cp src-tauri/tauri.conf.json backups/tauri.conf.json.bak`.
2. In `src-tauri/tauri.conf.json` set `"targets": ["app", "dmg"],` and add `"signingIdentity": "-"` inside `"macOS"` (the single hyphen is the ad-hoc marker).
3. `npm run build`. Expected lines, all normal: `Signing with identity "-"` (twice), `replacing existing signature`, and `Warn skipping app notarization, no APPLE_ID & APPLE_PASSWORD & APPLE_TEAM_ID or APPLE_API_KEY & APPLE_API_ISSUER & APPLE_API_KEY_PATH environment variables found`.
4. Take the paths from `Finished 2 bundles at:` — reference: `src-tauri/target/release/bundle/macos/摸鱼挂机.app (5.65 MiB)` and `src-tauri/target/release/bundle/dmg/摸鱼挂机_0.1.0_aarch64.dmg (1.93 MiB)`.
5. Verify signature, image and the packaged binary in one call:
   `B=src-tauri/target/release/bundle; codesign -dv "$B/macos/<app>.app" 2>&1 | grep -E "Signature|Identifier|Format"; codesign --verify --deep --strict "$B/macos/<app>.app" && echo VERIFY_OK; hdiutil verify "$B/dmg/<name>.dmg" 2>&1 | tail -2; "$B/macos/<app>.app/Contents/MacOS/<binary>" --smoke 2>&1 | grep -E "✗|全部通过|未通过"`
   Reference output: `Identifier=local.moyu-idle`, `Format=app bundle with Mach-O thin (arm64)`, `Signature=adhoc`, `TeamIdentifier=not set`, `VERIFY_OK`, `hdiutil: verify: checksum of "..." is VALID`, `P0 自检全部通过（26 项）`.
6. Rebuild after any later source change and repeat step 5 — the `.app` embeds a copy of the frontend and is stale otherwise.
7. Commit the config on its own (`build: 打包 dmg + ad-hoc 签名`) so the packaging change reverts independently, and refresh README size/count claims in the same turn.

## Pitfalls

- `"targets": ["app"]` alone produces no dmg and no error; `bundle/dmg/` simply never appears. Do not go looking for a build failure.
- `Warn skipping app notarization` and `TeamIdentifier=not set` are the expected state here, not defects.
- Ad-hoc is not portable trust: on another Mac the first launch still needs right-click → 打开 (or `xattr -d com.apple.quarantine`). Say that instead of "拷给别人双击就能开".
- The reference run on macOS 27.0.1 built the dmg through `bundle_dmg.sh` with no Finder "automation" prompt; the `hdiutil create` fallback was unnecessary. If a prompt does appear, allow it rather than switching strategy.
- `--smoke` on the bundled binary is a different signal from `npm run smoke`: the packaged one proves the embedded frontend and CSP are the shipped bits.
- Re-verify after the last code change: the reference `.app` predated a review fix, so the earlier `VERIFY_OK` described a build that no longer matched the tree. Quote only output from the rebuild.

## Verification

- `codesign -dv` prints `Signature=adhoc`, `codesign --verify --deep --strict` exits 0 with `VERIFY_OK`, `hdiutil verify` ends `checksum of "..." is VALID`, and `.../Contents/MacOS/<binary> --smoke` prints `P0 自检全部通过（N 项）` — read N from the current README/`npm run smoke`, it grows as the gate grows (26 → 30 in a later change); don't assume 26 — with zero `✗`.
