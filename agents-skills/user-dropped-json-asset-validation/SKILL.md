---
name: user-dropped-json-asset-validation
description: Use when a desktop app loads user-dropped JSON asset files and must validate before rendering.
tags: ["tauri", "json", "validation", "自习"]
---

# User-Dropped JSON Assets: Host Reads Text, Renderer Validates

Adds a "drop a JSON file into a folder and the app picks it up" feature where the native host only reads bytes under hard caps and every semantic check happens in the renderer, producing one readable reason per rejected file. It does NOT design the schema for the built-in assets, does NOT hot-reload on filesystem events (the scan runs on the next menu open), and does NOT sandbox what the renderer may draw.

## When to Use

- Trigger phrases: "自定义造型", "把文件放进目录就能用", "skins/*.json", "用户自己丢的配置文件", "别被恶意文件搞坏", "最多读几个 / 每个多大".
- A packaged desktop app (Tauri or Electron) hands the user an app-support folder and must survive garbage, oversized or hostile files in it.
- Don't use for: assets bundled at build time, config the app itself writes (that is a save-format problem), or when the file must be fully parsed natively.

## Procedure

1. Split the responsibilities in a comment the next reader sees: host reads and caps, renderer parses and validates ("和存档一样：Rust 只管读写，校验在 renderer/pet-art.js"). `skins_list` returns `[{name, text}, {name, error}]` so one bad file never fails the batch.
2. Host side, two constants and a listing that skips what it cannot trust:
   `const SKINS_MAX: usize = 16; const SKIN_BYTES: u64 = 32 * 1024;`
   keep only entries where `entry.file_type()?.is_file()` (does not follow symlinks, so links, subdirs and FIFOs drop out) and `name.ends_with(".json") && !name.starts_with('.')`, then `files.sort(); files.truncate(SKINS_MAX);`.
3. Read under a hard cap and get the reason right: `file.take(SKIN_BYTES + 1).read_to_end(&mut bytes)`, then `if bytes.len() as u64 > SKIN_BYTES { return Err("超过 32 KB".into()) }`, then `String::from_utf8(bytes).map_err(|_| "不是 UTF-8 文本".to_string())`. Never `read_to_string` on the truncated reader (see Pitfalls).
4. Validator returns a discriminated result, never throws: `{ ok: true, skin }` or `{ ok: false, error: "skins/x.json：body 第 3 行不是 16 格" }`. Every message names the file and the field, in the end user's language, not log-speak.
5. Whitelist field by field — the reference rules: filename `中英文/数字/-/_` max 12 chars; `palette` keys exactly `c1..c4` (this is what rejects `__proto__`), values `^#[0-9a-f]{6}$` lowercased; `body` exactly 15 rows of 16 chars drawn from `.abcedwrygp`; `eyes` = `[left, right, top]` integers, columns 1–14, row 0–13; `idle`/`act` limited to the animation class names the built-in art already ships (`idle-bob`, `act-wiggle`, …); `parts` ≤ 4, exactly 2 frames each, `flip` 0.4–5 s, frames must not run past the canvas.
6. Keep user strings out of HTML. Build the extra buttons with `document.createElement`, set `dataset` / `title` / `textContent`; the SVG receives only regex-checked colours in a `style` attribute plus whitelisted class names.
7. Report once per distinct failure and cap the noise: dedupe into a `Set`, then `problems.length > 1 ? `${problems[0]}（另有 ${problems.length - 1} 个造型文件没过校验）` : problems[0]`.
8. Missing file ≠ deleted setting: when the locked asset is gone, `currentSkin()` returns null, the UI highlights 自动, and `custom:<name>` stays in the save so putting the file back restores it.
9. Isolate the self-test from the user's folder: `skins_dir: if smoke { seed_smoke_skins() } else { support.join("skins") }`, with `std::env::temp_dir().join("moyu-idle-smoke-skins")` seeded from `include_str!("../../docs/skin-example.json")`, so the smoke gate measures the 8-file case without touching real data.
10. Wire the gate: `"test": "node test/economy.test.js && node test/pet-art.test.js"` and add `node --check renderer/pet-art.js` to `check`. Write the validator test as `rejects(label, mutate, keyword, name = "x")`, which mutates one field of the example JSON and asserts both "refused" and "the message contains the keyword".

## Pitfalls

- `file.take(SKIN_BYTES + 1).read_to_string(&mut text)` reports a 32 KB-plus file as `不是 UTF-8 文本` whenever the cut lands mid multi-byte character: the file is still rejected, the stated reason is wrong. Read bytes, compare length, convert afterwards.
- Replace-and-rebuild owns only what it replaces: `nodes.petPicker.innerHTML = petPickerButtons()` wipes the sibling label `<span>宠物外观</span>`. Keep the label outside the replaced node, or re-append the buttons instead of rewriting the container.
- Eight extra buttons overflowed the sheet panel by 2px (`page=0px panel=2px custom=8`) although the panel is `overflow: hidden` inside a 320×300 window. Fix inside the block, not the panel: `.sheet-pets { min-height: 0 }` plus `.sheet-pets .pet-picker { min-height: 0; overflow-y: auto }`, and cap the count in code (`SKINS_SHOWN = 8`).
- That 2px is position dependent — the same smoke printed `panel=0px` with `side=right` and `panel=2px` when the panel opened on the other side. Re-run twice (`for i in 1 2; do npm run smoke 2>&1 | grep -E "✗|二级菜单无溢出|全部通过"; done`) before declaring a fix.
- A `custom === 8` count from `querySelectorAll('.sheet [data-pet^="custom:"]')` proves DOM presence, not visibility. Pair it with the panel/page overflow numbers, which are what actually caught the bug.
- Several `PUT n.=n:` ops in one Edit call are applied in order, so insertions shift the later targets: after adding 2 lines near 86, the op aimed at 486 landed on `let toggle = ...`, deleted it and duplicated `let full = ...`. Read the returned diff for `del` lines you did not intend, and `Read` around each target between batches.
- README counts go stale the moment the gate grows (`23 项`, `15 项` here): update `26 项` / `27 项` (经济 18 + 造型 9) in the same commit, or the docs contradict `npm test`.

## Verification

- `npm test` ends with `全部通过` twice (economy, then pet-art with 9 green lines), and `npm run smoke` prints `✓ 二级菜单无溢出（页面与面板都不裁切，含 8 个自定义造型）  (page=0px panel=0px custom=8)`, `✓ 自定义造型可加载并切换  ({"files":8,"open":true,"look":"custom","on":true})` and `P0 自检全部通过（26 项）` with zero `✗`.
