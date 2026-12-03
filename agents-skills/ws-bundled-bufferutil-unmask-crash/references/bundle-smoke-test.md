# Bundle smoke test recipe (node:test)

Reference file: `apps/dev-server/test/bundle-smoke.test.ts`. It runs the built `out/android/relay.mjs`, not `src/relay.ts`.

## Structure

1. Path and build guard:
   `const BUNDLE = resolve(import.meta.dirname, '../../../out/android/relay.mjs');`
   If `existsSync(BUNDLE)` is false, run `execFileSync('pnpm', ['--filter', '@duo/dev-server', 'bundle'], { stdio: 'inherit' })`.
2. Start the bundle on a free port:
   `spawn(process.execPath, [BUNDLE], { env: { ...process.env, PORT: '0' }, stdio: ['ignore', 'pipe', 'pipe'] })`.
   Read the real port from stdout with `/http:\/\/127\.0\.0\.1:(\d+)/` (the relay prints `房主页: http://127.0.0.1:<port>/host.html`). Reject if no port appears within 5000 ms or if the child exits before reporting a port.
3. Type the child as `ChildProcessByStdio<null, Readable, Readable>`.
4. Connect the host: `new WebSocket(`ws://127.0.0.1:${port}/ws?role=host&room=SMRK`)` using `import { WebSocket } from 'ws'`. The `ws` client sends no Origin header, which the relay allows for the host. Room code must match `/^[A-HJ-NP-Z]{4}$/`.
5. Connect the guest: `ws://127.0.0.1:${port}/ws?room=SMRK`. Wait until the host has a message with `t === 'peer:open'`.
6. Send a payload longer than 32 bytes, for example `JSON.stringify({ t: 'action', actionId: 'a1', action: { from: 3, to: 16 }, note: 'x'.repeat(64) })`.
7. Assertions:
   - the host's `peer:msg` has `data` equal to the payload exactly (the unmask result is right, not only "no crash");
   - `child.exitCode === null`;
   - `stderr` does not contain `is not a function`.
8. Send one short frame (`{ t: 'ping', ts: 1 }`) and wait for a second `peer:msg`, to cover both unmask paths.
9. Cleanup with `t.after(() => child.kill())` and `t.after(() => guest.close())`.

## Mutation check (do this once after writing or changing the test)

1. `cp apps/dev-server/vite.config.ts /tmp/vite.config.backup.ts`
2. Remove the `define` block with `'process.env.WS_NO_BUFFER_UTIL': '"1"'` and `'process.env.WS_NO_UTF_8_VALIDATE': '"1"'`.
3. `pnpm --filter @duo/dev-server bundle`, then `grep -c '__viteOptionalPeerDep' out/android/relay.mjs` (expect 8).
4. `node --test apps/dev-server/test/bundle-smoke.test.ts` must fail with `timeout: 房主收到 peer:msg`.
5. `cp /tmp/vite.config.backup.ts apps/dev-server/vite.config.ts`, rebuild, grep count must be 0, and the test must pass.
6. `git diff --stat apps/dev-server/vite.config.ts` should show only the intended fix, with no leftover mutation.

## Editing note

If a multi-op line-number edit to the test file shifts lines and leaves duplicated or truncated blocks, read the whole file and rewrite it with one write call instead of stacking more line edits.
