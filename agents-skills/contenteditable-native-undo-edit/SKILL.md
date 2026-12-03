---
name: contenteditable-native-undo-edit
description: Use when pasting or programmatic edits in a contentEditable input break Cmd/Ctrl+Z undo or redo.
tags: ["自习"]
---

# contentEditable: keep edits in the native undo stack

Fixes undo/redo bugs in a React contentEditable input (for example a chat input with `/` and `@` menus and mention chips) where paste or script edits corrupt the browser undo history. It covers how to insert text, how to treat replayed undo/redo input events, and how to verify in real Chrome. It does NOT cover rich-text editors with their own history (Slate, ProseMirror, Lexical) and does NOT cover image or file paste.

## When to Use

- Trigger phrases: 'paste then Cmd+Z deletes from the start of the line', 'undo jumps over the pasted text', 'redo gives garbled text such as PASTEDhello', 'undo/redo pops open the slash menu'.
- The editor is a `contenteditable` div and the paste handler calls `e.preventDefault()` and then edits the DOM itself.
- Don't use for: textarea/input elements (they keep native history), editors with a custom history stack, or plain value-sync bugs without undo involvement.

## Procedure

1. Use `grep` to find the paste handler and the insert helper (here `handlePaste` and `insertPlainTextAtCursor` in `frontend/src/components/ChatInput/InputArea.tsx`). Use `bash` with `git log -S` on the helper to see why direct DOM edits were introduced; the usual reason is that `insertText` with `'\n'` makes Chromium split `<div>` blocks.
2. Decision rule: DOM edits made through `Range.insertNode`, `textContent` or `innerHTML` are NOT in the native undo stack. Cmd/Ctrl+Z then undoes the earlier typing with stale offsets. Insert through `document.execCommand` instead.
3. Insert line by line: split with `/\r\n|\r|\n/`, call `document.execCommand('insertText', false, line)` for non-empty lines and `document.execCommand('insertLineBreak')` between lines. `insertLineBreak` in a `white-space: pre-wrap` editor inserts a `'\n'` text node, the same as Shift+Enter, and creates no `<div>` (confirmed in Chromium 156 and WebKit 26.5; only without pre-wrap does it insert `<br>`). Check the boolean return of every `execCommand` call and stop at the first `false`: `const inserted = (index === 0 || document.execCommand('insertLineBreak')) && (line === '' || document.execCommand('insertText', false, line));`. On `false` call `console.warn('[InputArea] 粘贴中止：...')` once and `break`. Do not put the pasted text in the warning.
4. Make the paste its own undo step: reset the selection once before and once after the inserts (`const range = sel.getRangeAt(0); sel.removeAllRanges(); sel.addRange(range);`). Without this the paste merges with neighbouring typing into one undo step.
5. Every `execCommand` fires a synchronous `input` event. Set a ref (`isPastingRef.current = true`) in a `try`/`finally` around the inserts, return early in `handleInput` while it is set, and call the value sync exactly once after the inserts.
6. Treat replayed history as non-typing. Detect it with `event.nativeEvent instanceof InputEvent && (inputType === 'historyUndo' || inputType === 'historyRedo')`. For those events sync value and chips, but close the slash/at menus and skip trigger detection. Otherwise redoing a paste that contains `/usr` opens the skill menu, and Enter then selects a skill instead of sending.
7. Add unit tests (jsdom has no `execCommand`): stub it with `Reflect.set(document, 'execCommand', fn)` that appends text and dispatches `new Event('input', {bubbles: true})`, record the command sequence, and assert `['insertText:L1', 'insertLineBreak', 'insertText:L2']` plus `onChange` called once. Fire history cases with `fireEvent.input(textbox, {inputType: 'historyRedo'})`. Mock heavy menu children with `vi.mock('@/components/SkillSelector', () => ({default: () => null}))`.
8. Prove the tests are load-bearing: copy the file to `$PI_SCRATCH_DIR`, `git show HEAD:<path> > <path>`, run the test file, confirm the new tests fail, then restore with `cp` and `cmp`. Also run an intermediate version (paste fix without the history fix) to see that the history test fails alone.
9. Verify in real Chrome, because jsdom cannot prove native undo. Mount the real component in a scratch Vite app under `$PI_SCRATCH_DIR/harness` (stub data-heavy children with a small `SkillSelectorStub.tsx` via `vite.config.mjs` alias), drive it with playwright-core `chromium.launch({channel: 'chrome'})` (if launch fails with `Executable doesn't exist at .../ms-playwright/chromium_headless_shell-<rev>/...` because the playwright-core revision differs from the cached browsers, run `ls "$HOME/Library/Caches/ms-playwright"` and pass `launch({executablePath})` for an existing build; WebKit uses `webkit-<rev>/pw_run.sh`), dispatch a synthetic paste, then press the undo/redo shortcuts and read the editor value and menu state after each step. Cover: type then paste, multi-line paste then type (expect exactly 3 undo steps), paste in the middle, paste over a selection, CRLF, paste next to a mention chip, redo of a paste containing `/` or `@`.
10. Run the project checks from `frontend`: `./node_modules/.bin/vitest run src/components/ChatInput`, `./node_modules/.bin/tsc --noEmit -p .`, `./node_modules/.bin/skr lint <files>`, `./node_modules/.bin/dprint check <files>`.
11. Stop the harness Vite server when done: find the pid with `lsof -nP -iTCP:<port> -sTCP:LISTEN -t`, confirm with `ps` that it is your harness, then `kill` it.

## Pitfalls

- `insertHTML` with escaped text looks ideal (1 ms for 1000 lines, one undo step) but swallowed a line break in one case ('before 1st of 2 <br>'). `insertHTML` with an Apple-interchange-newline wrapper produced 10 bad cases with `<div>x</div>`. Stay with line-by-line `insertText` + `insertLineBreak`; 16 of 16 matrix cases passed.
- `insertText` with a string containing `'\n'` becomes `<div>` paragraphs in Chromium and in WebKit (`a<div>b</div>` in both). Never pass newlines to it. Write code comments as "Chromium and WebKit", not Chromium only.
- Line-by-line insertion is O(n^2)-ish: 200 lines about 32 ms, 1000 one-character lines about 860 ms, 1999-char single line 1 ms. Mention this limit in the report; a long-paste threshold (here 2000 chars becomes an attachment) bounds it.
- A unit test that only checks the command list passes even when the selection resets or the paste flag reset are deleted. Record `addRange` calls into the same step list (shadow it on the selection instance: `Reflect.set(selection, 'addRange', ...)`, remove with `Reflect.deleteProperty` in `afterEach`) and fire one normal `input` after the paste to assert the sync resumed (`onChange` called 2 times). `vi.spyOn` plus `mockRestore` fails `tsc` with TS2339.
- Harness page error `Cannot read properties of null (reading 'useContext')` right after editing `vite.config.mjs` is a Vite dependency re-optimization (two React chunk hashes), not a product bug. Re-run; the second run gave `fails=0 pageErrors=0`.
- Without stubbing the skill selector, typing `/` crashes the harness React tree (`Cannot read properties of null (reading 'textContent')`). That is a missing provider in the harness, not a component defect.
- `dprint check` reporting 'Found 2 not formatted files' can be pre-existing. Check HEAD copies the same way and compare the flagged line numbers with your changed lines; only new overlaps are yours.
- A code-reviewer subagent can take over 20 minutes for a small diff. Use `TaskWait` with bounded timeouts and keep verifying in parallel; reproduce each finding in real Chrome before fixing.
- Known pre-existing limit: after undoing the removal of a mention/quote chip, the chip DOM returns but its payload does not. Report it, do not claim it fixed.
- `execCommand` returns `false` when the selection is not in editable content. In WebKit, after clicking a `contenteditable="false"` chip, the caret sits inside the chip and both `insertText` and `insertLineBreak` returned `false` with the DOM unchanged. Without the return-value check the paste is silently lost. Do not fall back to `Range.insertNode`: it writes text into the chip, outside the input value and the undo stack. Lines inserted before a mid-paste rejection stay and are synced, so describe it as "stop inserting the rest", not "nothing is inserted".
- A rejected-command unit test that rejects both `insertText` and `insertLineBreak` leaves the `insertLineBreak` return check untested. Add a second case with `recordEditing(textbox, ['insertLineBreak'])`, paste `'L1\nL2'`, and assert steps `['resetSelection','insertText:L1','insertLineBreak','resetSelection']` and `onChange` last called with `'L1'`. Also assert the warning text does not contain the pasted content.
- Undo grouping differs by engine. Chromium gave 3 undo steps (`hello L1\nL2`, `hello `, empty). Playwright WebKit 26.5 emptied the input on the first undo, and typing, arrow key, typing also merged into one step there. Treat it as a probable harness difference, say Safari undo is unverified, and ask for a manual check in real Safari. Firefox failed to launch with `Could not find profile folder`; report it as not verified.
- If the helper pushes the component past the eslint `max-lines` warning (800), move the helper into the sibling utils file (here `inputAreaUtils.ts`) rather than leaving the component bigger, and update the README file table.

## Verification

- The real-Chrome harness prints `fails=0 pageErrors=0`, and after paste then undo the value equals the pre-paste text (not an empty or reordered string).
- `./node_modules/.bin/vitest run src/components/ChatInput` passes, and the new tests fail when the file is reverted to `git show HEAD:<path>`.
- `tsc --noEmit -p .` exits 0 and `skr lint` reports a clean lint.
- Real WebKit run after clicking a chip and pasting: the DOM is unchanged and the console shows exactly one `[InputArea] 粘贴中止` warning. In Chromium a normal paste prints zero warnings.
