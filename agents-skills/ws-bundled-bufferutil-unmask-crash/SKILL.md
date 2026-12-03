---
name: ws-bundled-bufferutil-unmask-crash
description: Use when a bundled Node ws relay crashes with bufferUtil$1.unmask is not a function on the first browser client.
tags: ["自习"]
---

# Bundled ws relay crashes on bufferutil unmask

This skill diagnoses and fixes a Node WebSocket relay that works from source but dies after being bundled with vite/esbuild, because the optional native `bufferutil` package is replaced by an empty object. It does NOT cover relay protocol bugs, room logic, or Termux process management (see termux-relay-restart-adb for restarts).

## When to Use

- The relay process exits right after a guest or browser connects. The log shows `TypeError: bufferUtil$1.unmask is not a function` with a stack through `Receiver.getData`.
- Trigger phrases: "中继一连就崩", "客人一入座服务就没了", "源码测试全过但打包版崩", "bufferUtil unmask is not a function".
- Don't use when: the close code is `4004` with `room not found` (the host must connect first, by design), the relay never starts, or the crash stack names a different function.

## Procedure

1. Read the relay log from the phone and find the stack. If the relay runs in Termux and was started with output redirected:
   `adb shell 'run-as com.termux sh -c "cat /data/data/com.termux/files/home/duo.log"' </dev/null | tr -d '\r'`
   Expect the error string `TypeError: bufferUtil$1.unmask is not a function`.
2. Confirm in the bundle with grep. Search the built `relay.mjs` for `bufferUtil$1` and `__viteOptionalPeerDep`. The bad bundle has `const bufferUtil$1 = /* @__PURE__ */ getAugmentedNamespace(...)` (an empty object) and an override `bufferUtil.exports.unmask = function (buffer, mask)` that calls `bufferUtil$1.unmask` when `buffer.length` is 32 or more.
3. Use ws's own compile-time switches. Edit the relay's vite config (`apps/dev-server/vite.config.ts` in the reference project) and add to `define`:
   `'process.env.WS_NO_BUFFER_UTIL': '"1"',`
   `'process.env.WS_NO_UTF_8_VALIDATE': '"1"',`
   Do not hand-edit the bundle and do not add `bufferutil` as a dependency.
4. Rebuild with the project's build script and re-grep the bundle. The count of `__viteOptionalPeerDep` must drop (reference: 1 to 0), and only the pure-JS `unmask: _unmask` remains.
5. Deploy the new `relay.mjs` and compare hashes on the device, for example `adb shell 'sha256sum /sdcard/Download/duo/relay.mjs' </dev/null | tr -d '\r' | cut -c1-16`, so you know the running copy is the fixed one.
6. Test the bundle, not the source. Use the `ws` package from a Node script as a client; Node `ws` clients mask frames like browsers do.
   - Host mock: connect to `ws://127.0.0.1:<forwarded port>/ws?role=host&room=ABCD` with header `origin: http://127.0.0.1:<relay port>`.
   - Guest mock: connect to `ws://127.0.0.1:<forwarded port>/ws?room=ABCD` and send `{"t":"join","name":"iPhone-mock"}` (at least 32 bytes).
   - For a stress check, run 10 guests sending 200+ byte messages. The host should receive 30 frames (peer:open, peer:msg, peer:close each).
   - To keep this check permanently, commit it as an automated test that spawns the built bundle. Recipe and exact snippets: `references/bundle-smoke-test.md`. Run it with `node --test apps/dev-server/test/bundle-smoke.test.ts`; `pnpm test:e2e` picks it up through the `apps/dev-server/test/*.test.ts` glob.
   - Prove the test can fail before trusting it: remove the `define` block from the vite config, rebuild with `pnpm --filter @duo/dev-server bundle`, and run the test. It must fail (reference: `timeout: 房主收到 peer:msg`, bundle 129.47 kB, `grep -c '__viteOptionalPeerDep' out/android/relay.mjs` printed 8). Restore the config, rebuild (127.06 kB, count 0) and the test must pass.
7. Check the relay log tail and process list again. There must be no stack trace, and `ps` should still show `node relay.mjs`.

## Pitfalls

- Unit and e2e tests (`pnpm test`, `pnpm test:e2e`) all pass while the bundle is broken, because they run `src/relay.ts`, where `require('bufferutil')` throws and ws falls back to pure JS. Passing source tests does not prove the bundle works. Correction: always send a masked frame of 32 bytes or more to the built `relay.mjs`.
- Short messages under 32 bytes take the pure-JS path, so a tiny ping can make the bundle look healthy. Correction: use payloads over 48 bytes in the smoke test.
- A guest closing with `4004` and `room not found` before the host is online is expected. Correction: start the host mock first.
- A room code that is not 4 letters makes the host connection close immediately, so the smoke test times out with `timeout: 房主连上` and looks like a relay or bundle failure. The rule is `/^[A-HJ-NP-Z]{4}$/` (`isRoomCode` in `packages/protocol/src/index.ts`): 4 uppercase letters, no I or O. The reference run used `SMOKE` (5 letters, rejected) and then `SMRK`. Correction: use a valid code, and record the close code and reason in the failure message.
- The smoke test only builds the bundle when `out/android/relay.mjs` is missing, so a stale bundle is tested silently. Correction: run `pnpm --filter @duo/dev-server bundle` before the test whenever the vite config or ws version changed, and always after a mutation check.
- Typing the spawned child as `ChildProcessWithoutNullStreams` while using `stdio: ['ignore', 'pipe', 'pipe']` passes `node --test` but fails `pnpm typecheck` with `Types of property 'stdin' are incompatible.` and `Type 'null' is not assignable to type 'Writable'.`. Correction: type it `ChildProcessByStdio<null, Readable, Readable>` (import `type Readable` from `node:stream`).
- A one-off `node -e "require('ws')"` from the repo root fails with `Cannot find module 'ws'` under pnpm isolation, which looks like a broken install. Correction: run it from `apps/dev-server`, where `ws` resolves.
- The relay's Origin check wants the host Origin port to equal the relay's own port. If you forward 17878 to 8787, set the host header `origin` to `http://127.0.0.1:8787`, not the forwarded port. A browser page opened on the forwarded port will be rejected as host.
- If local port 8787 is already taken, check `ps -p <pid> -o pid,command` before doing anything. In the reference session it was PI-Desktop itself; do not kill it. Pick another relay port instead.
- `adb shell 'input text ...'` types into whatever window has focus. Check `adb shell 'dumpsys window | grep mCurrentFocus'` first. If focus is not `com.termux`, run `adb shell 'am start -n com.termux/.app.TermuxActivity'` and re-check. A screencap (`adb exec-out screencap -p`) shows leftover typed text in the terminal.

## Verification

The guest mock sends a 32+ byte masked message, the host mock logs the full `peer:msg` payload, and the relay log contains no `TypeError` while `ps` still lists `node relay.mjs`.

For the committed smoke test: `node --test apps/dev-server/test/bundle-smoke.test.ts` reports `pass 1` against the fixed bundle (0 `__viteOptionalPeerDep`) and fails against a bundle built without the `define` block (8 occurrences). `pnpm typecheck` also exits 0.
