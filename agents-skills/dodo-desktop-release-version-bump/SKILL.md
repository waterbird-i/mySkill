---
name: dodo-desktop-release-version-bump
description: Use when asked to ship a new dodo desktop client version: bump desktop/package.json, open a release card, push a CR.
tags: ["自习"]
---

# dodo 桌面客户端发版：同步 master、改版本号、建发版卡、推 CR

This skill covers the version-only release commit for the dodo Electron client: sync the latest remote master, change the one version line in `desktop/package.json`, create an iCafe release card that lists the included changes, commit, and push to Gerrit for review. It does NOT build or package the client (see macos-unsigned-electron-adhoc-codesign for packaging), does NOT merge the CR, and does NOT move the card status.

## When to Use

- Trigger phrases: "现在可以发新版了", "发版", "发新版", "升版本号", "记得先拉取最新远程 master 代码".
- The workspace is the dodo repo and the user wants the next `dodo-desktop` version (reference: `0.1.29` to `0.1.30`).
- Don't use for: a feature or bug fix that merely touches `desktop/` (use icafe-card-commit-push-gerrit), amending an existing release CR (use icode-cr-lint-fix-amend-push), or a version number the user did not ask to change.

## Procedure

1. Sync first, even if you synced earlier in the session, because master moves between turns:
   `git fetch origin 2>&1 | tail -3; echo "FETCH_EXIT: ${PIPESTATUS[0]}"; git rev-list --left-right --count origin/master...HEAD; git log --oneline HEAD..origin/master; git status --short --branch`
   A result such as `1\t0` with `## bugfix...origin/master [behind 1]` means one commit is missing.
2. Check for hidden local changes, then fast-forward only:
   `git ls-files -v | grep -E '^[a-zS] '` (reference output: `S .gitignore`), then `git merge --ff-only origin/master 2>&1 | tail -8; echo "MERGE_EXIT: ${PIPESTATUS[0]}"`.
   Expect exit 0 and `git rev-list --left-right --count origin/master...HEAD` printing `0\t0`. Never use a plain merge or rebase here.
3. Read the current version with the Read tool on `desktop/package.json` (limit 10). The version is on line 3: `"version": "0.1.29",`. Edit only that line to the next patch version. Do not touch any other file.
4. Collect the changes the release contains: `git log --oneline <previous release commit>..HEAD | cat`. The previous release commit is the last one that changed the version line (reference: `0008db66` for v0.1.29; `git log --oneline -- desktop/package.json` lists candidates). Group the commits by card id for the card detail.
5. Create the card once:
   `icafe-cli card create --space dododododoit --type Task --title "dodo 桌面客户端发版 v0.1.30" --detail '<p>桌面客户端版本号 0.1.29 → 0.1.30。</p><p>主要变更：</p><ul><li>dododododoit-2511：...</li></ul>'`
   `--detail` must be HTML. Success output has `"status": 200`, `"message": "OK."`, `issues[0].sequence` (reference `2531`) and `issues[0].url`. If a previous release card for the same version may exist, search first with `icafe-cli card smart-find`.
6. Confirm which hooks apply: `git config core.hooksPath` prints `.husky`. `.husky/pre-commit` runs `pnpm run lint` and `pnpm run typecheck` only when `frontend/` is staged, and `scripts/pre-commit-backend.sh` only when `backend/` is staged. A `desktop/package.json`-only commit triggers neither, so state that no lint or typecheck ran and why.
7. Validate the file yourself: `node -e "const p=require('./desktop/package.json'); console.log('version:', p.version); console.log('JSON OK')"; echo "EXIT: $?"` must print the new version.
8. Stage exactly the one file and inspect it: `git add desktop/package.json && git status --short; git diff --cached --name-status; git diff --cached --check; echo "CHECK_EXIT: $?"; git diff --cached`. Expect `M  desktop/package.json` and a diff of one line removed and one added.
9. Commit without `--no-verify`: `git commit -m "dododododoit-2531 [Task] dodo 桌面客户端发版 v0.1.30"`. Then `git log -1 --format='%H%n%B'` must show a `Change-Id:` line, and `git rev-list --left-right --count origin/master...HEAD` must print `0\t1`.
10. Push for review: `git push origin HEAD:refs/for/master 2>&1 | tail -25; echo "PUSH_EXIT: ${PIPESTATUS[0]}"`. Success output has `refs: 1, new: 1`, `commit count: 1, latest commit: <7 hex>.  CHECK_SUCC`, `SUCCESS` and a CR line ending in `[NEW]` (reference `http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/123111220`). `[NEW]` is correct because this is a new CR.
11. Report: sync result, old and new version, card URL `https://console.cloud.baidu-int.com/devops/icafe/issue/<space>-<sequence>/show`, commit hash, CR URL, which checks ran, that the card is still 新建, that the CR needs a human +2, and any untracked local directories left alone (reference: `backups/`).

## Pitfalls

- **Syncing once earlier does not count.** When the user says to pull the latest master before releasing, run the fetch again in this turn. In the reference run a new commit (`8c5566a9`, card 2529) arrived between turns, so the release card would have missed it.
- **A 0 exit from `git commit` does not prove any lint ran.** For a `desktop/`-only change the pre-commit hook skips lint and typecheck. Report that instead of claiming a clean lint.
- **`git status --short` can hide files.** `.gitignore` is flagged `S` (skip-worktree) and `backups/` existed on disk yet did not appear in status. Use `git status --short --branch --untracked-files=normal` and `ls -d backups` before saying the tree is clean, and never commit or delete it.
- **The release card lists the range since the previous release commit, not the last few commits.** The reference range held about 40 commits. Listing only the newest one makes the card misleading.
- **Do not change other version strings.** The version lives in `desktop/package.json` line 3 only. If the user names a different file, ask.
- **`card create` is not idempotent.** If the output was lost, run `icafe-cli card smart-find --limit 50` for the title before creating again.
- **If the count after the commit is not `0\t1`, stop.** Extra commits would be pushed into the same review by `refs/for`. A push result with `new: 2` or more means unrelated local commits were included.
- Do not move the card to 开发完成 unasked. Offer it in the report.

## Verification

- The push output contains `SUCCESS`, `CHECK_SUCC`, `refs: 1, new: 1` and a CR link ending in `[NEW]`.
- `git show --stat HEAD` lists only `desktop/package.json` with 1 insertion and 1 deletion, and `git status --short --branch` shows `## <branch>...origin/master [ahead 1]`.
