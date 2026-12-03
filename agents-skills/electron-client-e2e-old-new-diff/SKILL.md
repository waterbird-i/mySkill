---
name: electron-client-e2e-old-new-diff
description: Use when comparing an old and a new packaged Electron client with tests/client-e2e and triaging failures.
tags: ["自习"]
---

# Electron Client E2E: Old vs New Diff and Triage

Runs the `tests/client-e2e` harness against two packaged builds (baseline and candidate), lists failures that exist only on the candidate, and decides whether each is a regression, a flaky environment effect, or an old problem. It does NOT prove signing, notarization, Windows behaviour or the production backend, and it does NOT replace unit tests.

## When to Use

- Trigger phrases: "发版前回归", "新旧版本对比", "跑一遍客户端 e2e", "相对上个版本新增的改动要测".
- The workspace has `tests/client-e2e/` with `harness/run.mjs`, `harness/aggregate.mjs` and `harness/check-sideeffects.sh`.
- Don't use for: single-feature debugging in dev mode, browser-only frontend tests, or projects without the old/new harness.

## Procedure

1. Work in `tests/client-e2e`. The full run goes through `run.sh both all` after `prepare.sh` prepares the OLD and NEW artifacts (17 suites x 2 versions in the reference run). One suite on one version: `node harness/run.mjs <old|new> <suite>`.
2. Aggregate: `node harness/aggregate.mjs`. It writes `.work/report/summary.md`, `diff.md` and `appendix.md`. Per-case results are `.work/results/<version>-<suite>.json`, an array of `{id, suite, title, version, status, detail}` with status PASS / FAIL / SKIP / INFO.
3. Compute the verdict from the JSON, not from the table. Load every `old-*.json` and `new-*.json` into a map keyed by `id`, then list (a) OLD PASS -> NEW FAIL and (b) cases that FAIL on both versions. Only (a) counts as a regression candidate.
4. For every case in (a): read the test code (`grep -n -B3 -A30 "<ID>" tests/client-e2e/suites/<suite>.mjs`), read the source the case exercises, then re-run that suite on the OLD version with `node harness/run.mjs old <suite>` at least once. If the old version now fails with the same `detail`, the case is environment-dependent and not a regression. Run `node harness/aggregate.mjs` again afterwards, because a re-run overwrites the stored results.
5. For (b), compare `old` and `new` `detail` strings. Identical details mean an existing problem. Group them: assertions that hard-code the old version, entry hash or bundle contents; focus-dependent cases; locators that no longer match; mock gaps; real product defects (report these, do not hide them).
6. If the changed code is not reachable from existing suites, add a suite `suites/<name>.mjs` that exports `async function run(ctx)`. Use `boot(ctx, tag, {settle})`, `rec.step/check/info/skip`, `mock.on(method, regex, handler)` and `app.ctl(code)`. Launch with a different environment via `boot(ctx, tag, {launch: {extraEnv: {...}}})`. Keep a baseline-version branch that asserts the old behaviour, so the suite shows the bug that was fixed. Run it on both versions: `node harness/run.mjs new <suite>` and `node harness/run.mjs old <suite>`.
7. Read recorded main-process events by `e.kind` (for example `kind === 'notification.show'`), not `e.type`.
8. Run the extra unit checks that exist: `cd frontend && npx vitest run <paths>`, `cd desktop && npx tsc --noEmit`. If `sh: vitest: command not found` appears in `desktop`, report the desktop unit tests as not run. Do not install packages without asking.
9. Check hygiene: `./harness/check-sideeffects.sh after` must print `OK   真实 profile 未变化`, `OK   dodo:// 处理器未变` and `OK   无残留被测进程`.
10. Archive: copy `.work/results/*.json`, `summary.md`, `diff.md`, `appendix.md` to `baseline/<date>_v<old>-vs-v<new>/` and write the report next to them. `tests/` is in `.gitignore` (line 144) in this repo, so these files will not show in `git status`.
11. Report: totals per version, the regression count, the grouped list of old problems, what was not covered (platforms, signing, unit tests not run).

## Pitfalls

- A first-run OLD PASS -> NEW FAIL looks like a regression but can be window focus. `desktop/src/notification-manager.ts` skips the system notification and Dock badge when `targetWindow.isFocused()` is true. `SYS-03a/c/d` passed on the old build once, then failed on the old build with the same detail `{"n":[],"badge":""}`. Check the gating code, then re-run the old build before blaming the candidate.
- The suite summary table can differ from per-id counts (table 99 failures vs 98 from the JSON). Quote the per-id numbers and say which method you used.
- Cases that hard-code the previous version (`0.1.24`, entry hash `index.<hash>.js`, bundle-content checks) fail on both builds after the baseline moves. Update the expectations in a separate step. Do not treat them as product failures.
- A probe script that filters events by `e.type` returns `[]` even when the notification fired. The badge value showed the code path ran. Use `e.kind`.
- A passing candidate suite is not end-to-end proof unless it drives the real component. In the reference run the telemetry proxy was only proven by a case that dispatched `pagehide` and observed the real collector's POST receive `202`.
- Do not describe untested platforms (Windows title bar) or unsigned local builds as verified.

## Verification

- `node harness/aggregate.mjs` output shows `OLD PASS -> NEW FAIL` with 0 entries, or every remaining entry has been re-run on the old version and explained.
- `./harness/check-sideeffects.sh after` prints three `OK` lines.
- The archive folder `baseline/<date>_v<old>-vs-v<new>/` contains `results/`, `summary.md`, `diff.md`, `appendix.md` and the report.
