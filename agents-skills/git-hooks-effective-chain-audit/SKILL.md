---
name: git-hooks-effective-chain-audit
description: Use when a repo has no .husky or lint script and you must state which git hooks really gate the commit.
tags: ["git", "hooks", "自习"]
---

# Effective Git Hook Chain Audit

Before you claim "checks passed" or run a lint command that a generic commit skill told you to run, read `core.hooksPath` and the hook scripts themselves, then derive the real gate from what exists in this repo. It does NOT decide commit grouping (that is the commit/push skill's job), does NOT bypass hooks, and does NOT reinterpret a hook *skip* as a lint pass.

## When to Use

- Trigger phrases: "提交推送", "commit and push", "按规范检查后提交", or any request where a project-level commit skill demands `yarn lint-strict` / `pnpm lint` but `package.json` has no such script.
- `ls -la .husky` prints `ls: .husky: No such file or directory` and `ls .git/hooks | grep -v sample` is empty, yet commits clearly do run something.
- You are about to write "hooks 正常通过" in the final report and need to know what actually ran.
- Don't use for: choosing commit granularity or remote/refspec (use the repo's commit+push skill), Gerrit Change-Id problems on icode remotes beyond the one check below, or repairing a hook that is genuinely broken.

## Procedure

1. Identify the hook source in one call:
   `git config core.hooksPath; echo "=== .husky ==="; ls -la .husky 2>&1 | head -20; echo "=== .git/hooks ==="; ls .git/hooks 2>&1 | grep -v sample; echo "=== pkg scripts ==="; node -e "const p=require('./package.json');console.log(JSON.stringify(p.scripts,null,2))"`
   Reference result: hooksPath `/Users/liancong/.git-hooks`, no `.husky`, no `.git/hooks` entries, and scripts `dev / dev:web / build / relay / android / android:push / test / test:e2e / typecheck` — **no `lint` key at all**. That single reading is what makes the generic `yarn lint-strict` requirement inapplicable; say so explicitly instead of running a nonexistent script.
2. Read every hook the config points at, not just the names:
   `Read ~/.git-hooks/pre-commit` and `Read ~/.git-hooks/commit-msg`.
   - `pre-commit` (421 bytes) runs `bash "$H_PRECHECK" staged` when `$HOME/.codex/h-precheck/h-precheck.sh` is executable, then `bash "$GUARD" check --mode staged` when `$HOME/.codex/bin/agent-guard` is executable — **else** `echo "agent-guard: missing executable $GUARD" >&2; exit 1`.
   - `commit-msg` injects `Change-Id: I<hash>` **only** when `git remote get-url origin` contains `icode.baidu.com`; it then tries `<root>/.husky/commit-msg` and `<git-common-dir>/hooks/commit-msg` and unconditionally ends with `exit 0`, so it never blocks a GitHub-remote commit.
3. Prove the gate binaries exist before committing:
   `ls -la ~/.codex/bin/agent-guard; echo "---"; ls -la ~/.codex/h-precheck/h-precheck.sh`
   Reference: both `-rwxr-xr-x@` and non-empty (1262 / 8252 bytes). A non-executable or missing agent-guard turns every commit into `exit 1` with no other output.
4. Build the check list from scripts that actually exist, run each one with its real exit code, and never append `|| true`:
   `git diff --cached --check` (whitespace / conflict markers, prints nothing and `EXIT=0`),
   `pnpm test` (`node --test "packages/*/test/*.test.ts" "games/*/test/*.test.ts"`, reference run `tests 58 / pass 58 / fail 0`),
   `pnpm typecheck` (`tsc -p tsconfig.json`),
   `pnpm build`.
   Re-run the fast ones (`pnpm test`, `pnpm typecheck`) after *each* restage, not once at the top.
5. Commit normally and read the hook's own line in stdout. Reference: `agent-guard: no frontend project detected, skipped.` followed by `[main c574e41] …` and `COMMIT_EXIT=0`. Quote that line in the report and label it **skipped**, not passed — it means agent-guard found no frontend project, so no lint ran.
6. Confirm the push independently of the commit: `git push origin main 2>&1 | tail -20; echo "PUSH_EXIT=${PIPESTATUS[0]}"` (the `${PIPESTATUS[0]}` is required or the exit code is `tail`'s), then `git fetch origin` + `git rev-list --left-right --count origin/main...main` must print `0	0`.

## Pitfalls

- "No `.husky` and no `.git/hooks` entries → no gate" is wrong here. `core.hooksPath=/Users/liancong/.git-hooks` makes the global scripts run on every commit in every repo under this account.
- A `lint-strict` / `pnpm lint` step copied from another project's commit skill is not executable here. Running it fails on a missing script and hides the real gates; report "本仓库 package.json 没有 lint 脚本" plus the checks you did run.
- `agent-guard: no frontend project detected, skipped.` is a skip, not a lint pass. Writing "hooks 正常通过" without the skip caveat overstates the verification.
- `commit-msg` ends in `exit 0` on all paths, so it can be assumed to always succeed; do not count it as a quality gate, and expect no `Change-Id:` footer on a GitHub remote (injection is gated on `icode.baidu.com`).
- Empty `git diff --cached --check` output is the pass signal; the command prints nothing at all on success, so never read "no output" as "did not run".
- Untracked asset dirs can silently ride along. Grep the docs first — `grep -rn "screenshots\|docs/" README.md` returned nothing here — and when unreferenced, ask whether to commit (`docs/` was 8 files / 740K) instead of adding the whole directory.
- `.gitignore` here already covers `node_modules/`, `dist/`, `out/`, so a build before commit does not dirty the tree; verify with `git status --short` instead of assuming.
- Never reach for `--no-verify`, `HUSKY=0`, or a hooksPath override to get past a failing gate.

## Verification

`git config core.hooksPath` and `Read` of each hook file together explain every gate, and the commit stdout contains the hook's own line (`agent-guard: no frontend project detected, skipped.`) — reproduced verbatim in the report as skipped, alongside the real checks that exited 0 (`git diff --cached --check`, `pnpm test` 58/58, `pnpm typecheck`) and a post-push `git rev-list --left-right --count origin/main...main` of `0	0`.
