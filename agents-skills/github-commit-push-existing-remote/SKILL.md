---
name: github-commit-push-existing-remote
description: Use when committing a dirty worktree and pushing it to an already-configured GitHub remote.
tags: ["自习"]
---

# Commit a dirty worktree to an existing GitHub remote

Takes a working tree with modified and untracked files, confirms that the configured `origin` belongs to the same account `gh` is logged in as, splits the changes into a few thematic commits, pushes to `main`, and proves the remote ref moved. It does NOT create a repo, add a remote, open a PR, or verify that the project actually runs (a doc claim of "all green" is not a test run).

## When to Use

- Trigger phrases: "所有改动提交到我的 github", "把这些改动推到我的仓库", "推上去".
- `git remote -v` already prints a `github.com` URL but the branch is dirty.
- Don't use for: a project with no `origin` at all (use github-publish-local-project), fixing a rejected push / non-fast-forward, or reviewing the diff for correctness.

## Procedure

1. Read state before touching anything:
   `pwd && git status --short && echo "---REMOTE---" && git remote -v && echo "---BRANCH---" && git branch -vv`.
2. Prove the remote is the user's account, not just a plausible URL:
   `gh auth status 2>&1 | head -20; gh api user -q .login; gh repo view <owner>/<repo> --json nameWithOwner,visibility,pushedAt`.
   The `gh api user` login must equal the owner segment of the `origin` URL. If it does not, stop and ask instead of pushing.
3. Inspect what would be added: `git diff --stat`, plus `ls -la <untracked dir>/` and `cat .gitignore` for every `??` entry. Timestamped backup dirs (for example `backups/20261027-180735`) are local rollback snapshots and do not belong in the repo. Prove the ignore rules with `git check-ignore -v .server/mobile dist .tournament` — it prints `path<TAB>.gitignore:30:.server` style lines, and a path that prints nothing is NOT ignored and would be swept in by `git add .`.
4. Gate the commit on cheap checks that exist in `package.json`: `cat package.json`, then `for f in <entry files>; do node --check "$f" && echo "OK $f"; done`, and `npm test 2>&1 | tail -20`. Skip `npm run smoke` when it needs a real Electron window; say it was not run.
   Read the `scripts` block before assuming `npm test` exists. In the reference run there was none; the real gates were `npx tsc --noEmit` (silent, exit 0), `npm run test:table` → tail `tableController: all 18 checks passed`, and `npm run test:multiplayer` → tail `multiplayer: all 12 checks passed`. `npm run build` / `npm run pack:server` only emit artifacts — it is acceptable to skip them when the changed code path is type-checked and covered by tests, but then list them under a "未做的事" section instead of implying packaging was verified.
5. Exclude local artifacts by editing `.gitignore` (add `backups/` under a `# 本地备份` comment) rather than by remembering to skip them in `git add`.
6. Commit in 2-4 thematic groups, never `git add .`. Stage explicit paths and use a heredoc message:
   `git add src/economy.js main.js preload.js && git commit -q -F - <<'EOF'` … `EOF`, then `git log --oneline -1`.
   Typical split: core/economy + IPC bridge, renderer/UI, docs + config + `.gitignore`.
7. Push and read the summary line: `git push origin main 2>&1 | tail -10` (timeout 180). Expect `6d0e272..a0567fb  main -> main`.
8. Prove it from the remote: `git status -sb`, `git ls-remote origin main`, `gh repo view <owner>/<repo> --json pushedAt -q .pushedAt`.
9. Report: target repo and visibility, old→new short hashes, the commit table, which judgments were yours (e.g. "backups/ was ignored, say the word and I'll add it"), and what was NOT verified.

## Pitfalls

- `git remote -v` showing `github.com:<owner>/<repo>` does not prove the logged-in account can push there; a private repo under a different account fails at push time. Run `gh api user -q .login` and compare. The remote is often the https form (`https://github.com/<owner>/<repo>.git`) rather than ssh; only the owner segment has to match, and `git push origin main` works on the https URL as long as `gh`/credential helper is logged in.
- `git add .` sweeps in untracked timestamped backup dirs and `dist`/`out` leftovers. Stage explicit paths every time.
- The commit summary lands on **stderr** as `agent-guard: no frontend project detected, skipped.` while stdout holds the new hash. Exit code 0 with that line is a skipped repo check, not a failed commit.
- A README diff claiming "21 项全绿" is documentation, not evidence. If `npm run smoke` needs an Electron window and you did not run it, report the smoke list as copied from the diff and unverified.
- `git status --short` printing nothing after the last commit means the tree is clean; a leftover `M .gitignore` means you edited it after staging — restage before pushing.
- The repo may be `PRIVATE`; state the visibility in the report so the user knows the changes are not public.
- Do not force-push or amend to "tidy" the history you just created; grouped commits are the deliverable.

## Verification

- `git status -sb` prints `## main...origin/main` with no `[ahead N]`.
- `git ls-remote origin main` prints the same full hash as `git rev-parse HEAD`, and `gh repo view <owner>/<repo> --json pushedAt -q .pushedAt` shows a timestamp from this run.
