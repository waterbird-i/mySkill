---
name: localhost-ws-relay-hardening
description: Use when a localhost WebSocket relay lets local pages spoof the host role or tabs loop on reconnect.
tags: ["relay", "websocket", "security", "自习"]
---

# Hardening a Localhost WebSocket Relay (Host Role, Origin, Replace/Seat Codes)

Turns a working-but-naive LAN relay (`ws://127.0.0.1:<port>/ws?role=host|room=XXXX`) into one that cannot be hijacked by another local page and cannot enter mutual-replacement reconnect loops, then proves it with real-socket regression tests. It does NOT design the game protocol, does NOT replace a server that needs auth tokens, and does NOT cover WSS/TLS or internet-exposed relays.

## When to Use

- Trigger phrases: "互踢", "一直显示重连中", "开两个页面就打架", "座位被释放了还显示在座", "任意网页都能连 127.0.0.1 冒充房主", after a read-only review of a LAN game / dev relay.
- A browser page on the host machine owns the authoritative room and guests connect over WebSocket; two host tabs, or two guest tabs sharing one token, are possible.
- Don't use for: relays behind a real auth layer, public/internet relays (need TLS + token, not localhost bind checks), or non-WebSocket transports.

## Procedure

1. Bind and gate on two things in the `upgrade` handler, not one: the peer address must be loopback (`127.0.0.1`) AND `Origin` must equal the relay's own origin (or be absent, for native clients). Without the `Origin` half, any page the host user visits can open `ws://127.0.0.1:<port>/ws?role=host&room=XXXX` and take the room. Reference test that must pass: a client created with `new WebSocket(url, { headers: { origin: 'http://evil.example' } } as never)` gets `onerror`, not `onopen`.
2. Give every refusal a distinct close code and document it in one place:
   - `4009` a new host connection replaced this one, or the same guest token connected from another page
   - `4003` the seat was released by the host (`room.kick(seat)`)
   - `4001` host went away, so every guest is disconnected
   - `4004` room code not found
   Reference README bullet: "`ws /ws?role=host&room=XXXX`：只接受 127.0.0.1，且 `Origin` 必须是中继自己的源（或不带 Origin）；新房主连接会以 4009 顶掉旧的（旧页面收到 4009 后不再重连），同时断开所有客人（4001）".
3. Kill auto-reconnect at the client, not at the server. On `4009` / `4003` set an explicit flag that suppresses the reconnect timer, keep the last room view on screen, and reconnect only on a user action (page focus / 重新进入). A server-side close alone cannot stop the loop, because the loser reconnects instantly and replaces the winner back.
4. Derive seat state from the server on every open: on `4003` clear `state.seat` and the player's own view, otherwise the page still renders "我在座" while the room has freed the seat.
5. Guard double-starts. React StrictMode runs the connect effect twice in dev and leaks one extra socket, which looks like a server-side duplicate peer; start the socket in a `useEffect` whose cleanup calls `stop()`, and assert exactly one `open` per client.
6. Write the loop test as a status-sequence assertion, not a single-state check. Reference shape (node:test, real relay on port 0):
   - `const relay = await startRelay({ port: 0, host: '127.0.0.1' }); const base = \`ws://127.0.0.1:${relay.port}/ws\`;`
   - `await until(() => statuses.includes('replaced'), 'h1 replaced');`
   - `await new Promise((r) => setTimeout(r, 800));` then `assert.equal(statuses.filter((s) => s === 'connecting').length, 1, 'h1 不应重连');`
   - guest duplicate: `await until(() => tab2.state.seat === 0 && tab1.state.closeCode === 4009, 'tab2 takes over');` wait 1000 ms, then `assert.equal(tab1.state.link, 'closed'); assert.equal(tab2.state.link, 'open');`
7. Sequence edits before test runs. Do not interleave an `Edit` with a `Bash` that runs the suite; the reference turn got lucky that the edit landed first.
8. Run the whole gate in one line: `pnpm typecheck 2>&1 | tail -15 && pnpm test 2>&1 | grep -E "^ℹ (pass|fail)" && pnpm test:e2e 2>&1 | grep -E "^(✔|✖|ℹ (pass|fail))|Error|assert" | head -30`. Reference greens: `ℹ pass 28 / ℹ fail 0` unit, `ℹ pass 6 / ℹ fail 0` e2e.
9. Smoke it in the real browser against a rebuilt bundle: `pnpm build 2>&1 | grep -E "built|error"`, then `PORT=8788 node apps/dev-server/src/main.ts` and `curl -s -m 2 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8788/host.html` → `200`, then drive host + guest iframe (`入座` → read room code from `h1 .font-mono` → join → play to the win banner).
10. Stop the scratch relay when done: `pkill -f "apps/dev-server/src/main.ts"; sleep 0.3; pgrep -fl "dev-server/src/main.ts" || echo relay stopped`.

## Pitfalls

- A replacement loop does not throw and does not log an error; the UI just flickers between `连接中` and `已连接`. Asserting `open` once passes in a looping system. Only "count of `connecting` after a quiet window equals 1" catches it — 800–1000 ms of quiet is enough at localhost latency.
- `127.0.0.1`-only binding is not a security boundary against the host's own browser: local pages reach loopback fine. The `Origin` check is the actual defense; drop only the `Origin` half for native clients, never both.
- Suppressing reconnect on `4009` must not also suppress the manual path — if the flag is never cleared, the user is stuck on "已断开" even after reopening the room.
- Treating `4003` as a plain network drop leaves a stale local seat; the next `sit()` then collides with the seat the host already freed.
- After a snippet-style edit on a markdown list, re-`Read` the file: the reference edit left the same `ws /ws?role=host` bullet twice (lines 38 and 40) and needed a second pass to restore `GET /api/info`.
- The default dev port is often already taken by another local service (`8787` by another proxy here). Probe with `curl -m 2` and fall back to `PORT=8788` instead of debugging a silent bind failure.
- `git status --short` printing nothing in a directory that is not a repo is not "clean" — say the project was never initialised instead of implying the work was committed.
- Do the read-only review pass over the finished code before declaring done; here it produced all five real defects (mutual host replacement, duplicate guest token fight, stale seat, StrictMode leak, local-page host spoof) and each one then got its own regression test.

## Verification

- `pnpm test` and `pnpm test:e2e` both end with `ℹ fail 0`, and the e2e output contains `✔ 房主被新房主页顶替后停止重连（不互踢）；外站 Origin 不能当房主` plus `✔ 同一 token 的两个客人页不互踢：被顶替的一方停止自动重连`; a browser smoke run returns host `你赢了！` and guest `获胜`.
