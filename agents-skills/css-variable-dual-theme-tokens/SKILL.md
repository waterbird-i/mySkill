---
name: css-variable-dual-theme-tokens
description: Use when adding light/dark themes to a web app with shared CSS variable tokens and no flash.
tags: ["css", "theme", "dark-mode", "tailwind", "自习"]
---

# Dual Light/Dark Theme via Semantic CSS Variable Tokens

Refactors hardcoded palette classes into semantic CSS custom properties (`--bg`, `--surface`, `--fg`, `--muted`, `--line`, `--accent`, `--accent-text`, `--warn`, `--danger`, plus board-specific tokens) defined once in the app's `index.css` for both modes, then exposes one toggle that persists to `localStorage`. It does NOT build a design system, does NOT extract tokens into a published package, and does NOT measure real contrast ratios — it only removes hardcoded colours and proves both modes render.

## When to Use

- Trigger phrases: "加个深色模式", "支持浅色/深色主题", "跟随系统 + 手动切换", "暗黑主题看得眼睛疼", "主题切换会白屏闪一下".
- The app already has a single global stylesheet and Tailwind (or plain CSS) classes scattered across `.tsx` components.
- Don't use for: per-component theming with a CSS-in-JS provider, native/Electron chrome theming, or when the design already ships tokens from a package (just consume them).

## Procedure

1. Audit how much hardcoding exists before editing:
   `Grep pattern: (stone|emerald|amber|red)-\d|#[0-9a-fA-F]{6}  include: {packages,games,apps/guest-web/src}/**/*.tsx`
   Every hit in a component is a class to replace with a token name. Hits in the theme file itself (`const META_COLOR = { light: '#f6f4ef', dark: '#121110' };`) are the ones you keep.
2. Define the tokens once in the app `index.css` under `:root` (light) and `[data-theme='dark']` (dark). Name by role, never by colour: board tokens (`--board`, `--stone-black`, `--stone-white`, `--win-line`) are legitimate because they have no semantic equivalent.
3. Add `color-scheme: light` / `color-scheme: dark` to each block so native controls (select, input, scrollbar) recolour too. Without it a dark page still shows a white `<select>` popup.
4. Inline a blocking script in the `<head>` of every entry HTML *before* the bundle loads:
   read `localStorage.getItem('duo:theme')` (`'light' | 'dark' | null`), resolve `null` via `matchMedia('(prefers-color-scheme: dark)')`, set `document.documentElement.dataset.theme`, and update `document.querySelector('meta[name=theme-color]').content` from `META_COLOR`. This is what prevents the white flash — a React effect runs after paint and cannot.
5. Ship one toggle component in the shared UI package (`packages/ui/src/theme.tsx`) cycling `跟随系统 → 浅色 → 深色`, writing `duo:theme` and calling `localStorage.removeItem('duo:theme')` for the system option. Export the shared `btnSecondary` / `inputClass` strings from the same package so both host and guest pages use identical controls.
6. Restore legibility where tokens collide: in dark mode a black stone on a dark board needs a light stroke, and the winning-line colour needs its own brighter token. Check each pair visually, not by intuition.
7. Grep again to prove nothing was missed; the only remaining raw hex must be the theme script's `META_COLOR`.
8. Gate in one line, exactly as run here:
   `pnpm typecheck 2>&1 | tail -10 && pnpm test 2>&1 | grep -E "^ℹ (pass|fail)" && pnpm build 2>&1 | grep -E "built|error|css"`
   Reference greens: `ℹ pass 28 / ℹ fail 0`, `✓ built in 459ms`, `dist/assets/games-yoHztbYK.css 14.42 kB`.
9. Serve and smoke: start the dev relay backgrounded into scratch (`(PORT=8788 node apps/dev-server/src/main.ts > "$PI_SCRATCH_DIR/relay.log" 2>&1 &)`), then `sleep 1; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8788/host.html` must print `200`. Use 8788 when 8787 is already taken.
10. Screenshot both modes from a *live* state, not an empty lobby: drive the browser to start a game and place a few stones first, then `Browser action: screenshot`. Toggle assertions to read, not guess:
    `[...document.querySelectorAll('button')].find(b => b.textContent.includes('跟随系统')).click()` then return `document.documentElement.dataset.theme + ' ' + localStorage.getItem('duo:theme') + ' ' + document.querySelector('meta[name=theme-color]').content` → reference `light light #f6f4ef`; the reverse toggle returned `dark`.
11. Clean up both side effects: `localStorage.removeItem('duo:theme'); window.__g?.close();` in the page, then `pkill -f "apps/dev-server/src/main.ts"; sleep 0.3; pgrep -fl "dev-server/src/main.ts" || echo relay stopped`.

## Pitfalls

- A range edit that inserts a block whose body already ends with a closing tag duplicates `</div>` / `</section>`; here both `Board.tsx` and `host.tsx` ended with two closers and the build only failed later. After any range-based edit, `Read` the tail (`offset` near EOF) before moving on, and fix with an explicit `CUT <line>.=<line>`.
- Editing a second file before fixing the first leaves you juggling two broken files; finish and re-read one file at a time.
- Without the inline `<head>` script the page paints light then flips — that reads as a bug in every screenshot and on every reload. React `useEffect` is too late by definition.
- `meta[name=theme-color]` is part of the theme, not decoration: on mobile the browser bar stays the old colour if you only change `data-theme`.
- The host panel showing the name `客人` for seat 1 is a shared-origin `localStorage` artefact from an earlier guest tab in the same browser profile — expected, not a theming regression. Say so instead of "fixing" it.
- Estimated contrast is not measured contrast. State it honestly ("按配色估算": 正文/次要文字 ≥ 4.5:1, 其余 ≥ 5.5:1) and list what was never checked on device ("还没有在 iPhone Safari 真机上看过").
- Do not rename tokens mid-refactor; a token referenced in one page and still spelled `emerald-700` in the other passes typecheck and looks broken only in the theme you didn't screenshot.

## Verification

- The Grep for `(stone|emerald|amber|red)-\d|#[0-9a-fA-F]{6}` across `.tsx` returns exactly 1 file/1 hit (`packages/ui/src/theme.tsx` META_COLOR), `pnpm test` ends `ℹ fail 0`, `pnpm build` prints `✓ built`, the dev server returns `200`, and toggling the theme in the browser returns `light light #f6f4ef` then `dark` from the evaluate expression with a screenshot captured for each mode.
