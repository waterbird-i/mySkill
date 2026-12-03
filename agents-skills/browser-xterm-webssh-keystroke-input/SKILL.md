---
name: browser-xterm-webssh-keystroke-input
description: Use when typing commands into an xterm WebSSH terminal such as CNAP's through the PI Browser tool.
tags: ["browser", "webssh", "xterm", "cdp", "自习"]
---

# Typing into an xterm WebSSH terminal with the PI Browser tool

This skill covers opening a CNAP WebSSH page in the PI Browser tool, getting keyboard focus into the xterm terminal, and sending commands one key at a time with CDP. It does NOT cover logging in to the console, choosing which diagnostic commands to run, or any approach that avoids the browser (for example kubectl or an SSH client).

## When to Use

- Trigger phrases: "你自己在 WebSSH 里跑一下", "进容器看看", a URL containing `/runtime/webssh?appEnvUuid=...&container=...&pod=...`.
- The page title is like `CNAP: ...-运行时`, the WebSSH tab is shown, and the console session is already logged in.
- Don't use when: the user can paste the command output themselves, a local or kubectl shell to the same pod is available, or the page redirects to a login screen (ask the user to log in first).

## Procedure

1. Navigate with the Browser tool: `{"action":"navigate","url":"<the webssh URL>"}`. Wait with `bash` `sleep 8`, then `{"action":"snapshot"}`.
2. The snapshot shows `集群`, `Pod：`, `容器：` comboboxes (already filled from the URL query), radios `/bin/sh` and `/bin/bash`, and a button `连接`. Click the `连接` button by its uid (reference: `e222`), then `sleep 6`.
3. Find the terminal geometry: `{"action":"evaluate","expression":"(() => { const term = document.querySelector('.xterm'); const r = term.getBoundingClientRect(); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; })()"}`. Reference result: `x:170, y:455, w:1000, h:432`. `.xterm-rows` is not present, so use `.xterm`.
4. Give the terminal real focus with a CDP mouse click inside that rectangle:
   `{"action":"cdp","method":"Input.dispatchMouseEvent","params":{"type":"mousePressed","x":600,"y":520,"button":"left","clickCount":1}}`, then the same call with `"type":"mouseReleased"`.
5. Type each character as its own call:
   `{"action":"cdp","method":"Input.dispatchKeyEvent","params":{"text":"l","type":"char"}}`. A space is `"text":" "`.
6. Submit with Enter as a keyDown that carries `text`:
   `{"action":"cdp","method":"Input.dispatchKeyEvent","params":{"code":"Enter","key":"Enter","nativeVirtualKeyCode":13,"text":"\r","type":"keyDown","windowsVirtualKeyCode":13}}`.
7. To clear a half-typed line send Ctrl+C: `Input.dispatchKeyEvent` with `{"code":"KeyC","key":"c","modifiers":2,"type":"keyDown","windowsVirtualKeyCode":67}`, then the same with `"type":"keyUp"`.
8. Read the result with `{"action":"screenshot"}` after each Enter.
9. Budget the work first. Every character is one tool call (reference: `ps aux` cost about 8 calls, a 30-character `curl` line cost about 25). Pick the few short commands that answer the question, and report to the user what is still unchecked instead of typing long pipelines.

## Pitfalls

- `{"action":"fill","uid":"<tabpanel uid>","text":...}` returns `ok: true` but the text goes into the CNAP global search box, not the terminal. Correction: never use `fill` on WebSSH; press Escape (`Input.dispatchKeyEvent` key `Escape`, code `Escape`, `windowsVirtualKeyCode` 27) if the search box opened.
- `evaluate` with `document.querySelector('.xterm-helper-textarea').focus()` reports `activeElement` as `xterm-helper-textarea`, yet input still does not arrive. Correction: use the real mouse click in step 4.
- `Input.insertText` returns `{}` (looks like success) but nothing is committed to the shell, including multi-line heredocs written for `cat > /tmp/diag.sh`. Synthetic `KeyboardEvent`/`InputEvent` dispatched from `evaluate` also have no effect. Correction: use only `Input.dispatchKeyEvent` with `type: "char"`.
- A stray `^[` or a leftover character on the prompt line means an earlier key landed in the terminal. Send Ctrl+C (step 7) before the next command, or the command line will be prefixed with junk.
- `ok: true` from a CDP call does not prove the command ran. Correction: take a screenshot and look for the command output (reference: `hostname` printed `dodo-doc-converter-56f8877486-km5nx`).
- The page notice says WebSSH may misbehave with a Chinese input method. Correction: ASCII only in commands; do not type Chinese text.
- Do not run destructive or state-changing commands in a production or shared container without the user's explicit approval. Keep the first commands read-only (`hostname`, `ls`, `ps aux`, `cat`, `curl` to a health URL).

## Verification

A screenshot taken after Enter shows the typed command followed by its output in the terminal (for example `ls` listing the app files, or `hostname` printing the pod name from the URL's `pod=` parameter), and the prompt is back with no leftover `^[` characters.
