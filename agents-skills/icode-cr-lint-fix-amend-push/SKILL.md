---
name: icode-cr-lint-fix-amend-push
description: Use when fixing code-style lint errors on an icode CR and pushing an amended commit to the same review.
tags: ["自习"]
---

# icode CR Lint Fix, Amend and Push

Fixes mandatory code-style findings (for example `[PY033]` missing docstring) reported on a Baidu icode change request, verifies them locally, folds the fix into the existing commit and pushes it so the same CR gets a new patch set. It does NOT fix pre-existing violations outside the change, and it does NOT prove the platform check passes.

## When to Use

- Trigger phrases: "解决然后提交推送" after pasting 编码规范 errors, "PY033", "补 docstring", "更新同一个 CR".
- The pasted text lists `Error` / `编码规范` / `[强制] [PYxxx]` entries per file, and the commit is already in review (status `WAITING`).
- Don't use for: opening a brand-new CR, fixing failing tests, or findings in code the change did not touch.

## Procedure

1. Read the pasted findings file and count the entries per file (the paste had 29 `[PY033]` entries for `doc-converter/test_concurrency.py`). Read the target file before editing.
2. Confirm the CR is still open: `~/.icafe-cli/bin/icafe-cli devinfo card --space dododododoit --sequences 2494`. Expect `codeReview[].status` to be `WAITING`, and note `changeId` and the review `url`.
   When the ask is only `改完提交推送` after review feedback, local state is enough to pick the target: `git status --short --branch` printing `## bugfix...origin/master [ahead 1, behind 1]` plus `git show -s --format='%B' HEAD` starting with the same `<space>-<sequence> [Bug] <subject>` line and a `Change-Id:` means HEAD is that card's unpushed-to-branch CR commit, so `git commit --amend --no-edit` keeps the review id instead of opening a new CR. Run `git diff --cached --check && echo CHECK_OK` and `cd frontend && pnpm run lint && pnpm run typecheck && echo ALL_OK` before the amend; the pre-commit hook reruns them during the amend (its `> tsc --noEmit` line appears right before `[bugfix 1d5d1ed4] ...`).
3. Scan ALL files the commit adds or edits, not only the file named in the paste. Use the project virtualenv python (here `/Users/liancong/comate/baidu/bapi/dodo/.venv/bin/python`) with an AST walk that reports every module, class, function, method and nested function where `ast.get_docstring(node) is None`.
4. Separate new code from history. For each remaining hit run `git show HEAD:<path> | grep -n "def <name>"`. If the definition already exists at HEAD it is pre-existing and out of scope (here `_safe_int` in `converter.py`). Tell the user instead of fixing it.
5. Add docstrings in the language and style of the file (here Chinese, triple double quotes, say what and why instead of repeating the name). Do not change behaviour.
6. Verify: the AST scan reports 0 missing for new code, `git diff --cached --check` exits 0, no line exceeds the project limit (120 here), `py_compile` passes, and the unit tests pass (`Ran 47 tests ... OK` in the reference run).
7. Stage only the touched files by name, for example `git add doc-converter/test_concurrency.py doc-converter/locks.py doc-converter/converter.py doc-converter/routes.py`, then `git commit --amend --no-edit`. Check `git log -1 --format=%B`: the `Change-Id:` line must be unchanged, otherwise a new CR is created.
8. Push the patch set: `git push origin HEAD:refs/for/master`. Success output contains `CHECK_SUCC`, `SUCCESS`, `updated: 1` and the same CR URL (`http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/122981511`).
9. Optional platform check: `icafe-cli ai-pre-review start --space dododododoit --sequence 2494`, then poll `icafe-cli ai-pre-review result --conversation-id <id>`. Status goes `RUNNING` then `PROCESSING` then `FINISHED` or `FAIL`; it took 5-6 minutes to reach `FAIL`.

## Pitfalls

- The pasted list names one file, but sibling new files carried the same violations (`locks.py`, `converter.py`, `routes.py` had 8 more). Fixing only the named file leaves the CR failing.
- Several adjacent range edits issued in one batch (`PUT 28.=28:`, `PUT 29.=42:`, ...) replaced the wrong lines and left duplicated `def` lines. Looks like an applied edit, but the file is broken. Recover with `git checkout -- <file>` (only when the file has no other uncommitted work), then rewrite the file or apply one anchored edit per hunk, and read the returned diff: additions should be docstring lines only, deletions 0.
- `git commit --amend` is right here only because the commit is the unpushed-to-branch CR commit and the user asked to update the CR. Keep the Change-Id; never use `--no-verify`.
- `[ahead 1, behind 1]` before the amend is not a blocker and is not a reason to rebase or merge. Pushing `git push origin HEAD:refs/for/master` still returned `CHECK_SUCC`, `SUCCESS`, `updated: 1` and the same CR URL (`http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/123030684`). Do not rebase an in-review CR just to sync with origin/master — the rebase rewrites the commit and can collide with the open review. Push as-is and state the branch is behind N commits so a merge may need a rebase, instead of silently rebasing.
- `icafe-cli ai-pre-review rules --space dododododoit` returned HTTP 403 (`权限不足`). Start the review without `--rules`.
- `ai-pre-review` ending in `FAIL` with `服务端错误（503），已重试1次仍未恢复` twice is a service outage, not a verdict on the code. Do not report it as pass or as fail; say the platform confirmation is missing and local AST evidence is what was verified.
- A clean AST scan is not the platform's own check. State that explicitly.
- The pasted `[PY033]` list can be stale history. In the reference run 29 entries for `doc-converter/test_concurrency.py` were already fixed: an AST scan reported 0 missing for module, class, function and method in the working file and in all three revisions (`f9ebe2ea`, `62dada88`, `eb42891f`), every `.py` under `doc-converter/` had a module docstring, and CR `123001369` was `MERGED` + `PASSED`. Run `devinfo card` and the AST scan before editing; if both are clean, report the paste as out of date and change nothing.
- `icafe-cli ai-pre-review result --conversation-id <id>` can return `{"data": "代理请求到新架构失败，请稍后重试", "message": "服务异常！", "status": "INTERNAL_SERVER_ERROR"}`. That is a service error, like the 503 case, not a verdict on the patch set.
- Uncommitted changes left in the worktree after the first push (for example `M doc-converter/converter.py` and `M doc-converter/test_concurrency.py`, branch line `[ahead 1]`) are not covered by the amended CR. A plain `git commit -m ...` gives them a NEW `Change-Id:` (`I600de97379d7294474909a99b0a0f1fb86b028ea` in the reference run). `git push origin HEAD:refs/for/master` then succeeds with `CHECK_SUCC` and `SUCCESS`, but the CR line ends in `[NEW]` (`.../+/122982659`) instead of `updated: 1`. That looks like a normal push but is a second CR that depends on the first and cannot be merged alone. Before committing leftovers, run `git status --short --branch` and `git log --oneline -3`. If the leftovers belong to the existing CR, stage them by name and run `git commit --amend --no-edit` (only when HEAD is that CR's commit), then compare `git log -1 --format=%B` with `changeId` from `devinfo card`. If they are a separate change, a new commit is fine, but ask the user or tell them that card 2494 now has two CRs and the merge order is first CR then second CR.
- After pushing, confirm the CR count with `~/.icafe-cli/bin/icafe-cli devinfo card --space dododododoit --sequences 2494 | grep -E '"id"|"status"|"url"|"changeId"'`. The card should list the expected number of distinct `id` values, all `WAITING`.
- Frontend fixes: ESLint on the touched files passing (exit 0) does not mean the format check passes. In the reference run `cd frontend && pnpm exec dprint check <touched files>` exited 20 with `Found 1 not formatted file.` (a trailing comma after the last argument of a multi-line call, which `frontend/dprint.json` forbids via `arguments.trailingCommas: never`). Run `pnpm exec eslint <files>`, `pnpm exec dprint check <files>` and the targeted `pnpm exec vitest run <test files>`, then the full `pnpm run lint` and `pnpm run typecheck` from the repo root, before staging. The `.husky/pre-commit` hook only runs `pnpm run lint` and `pnpm run typecheck`.
- Rule violations on touched code in `frontend/` (`max-len` over 120, `max-statements` over 30, `react-hooks/exhaustive-deps` on a cache-version token kept in a dependency array) are resolved with a split import or a `// By Design: <reason>` comment followed by `// eslint-disable-next-line <rule>`. Do not leave warnings for the hook to find.
- A range edit that replaces a multi-line import closer can drop the tail (`} from './project';` became `}`). `tsc` and ESLint may not point at it, but vitest fails with `SyntaxError ... Unexpected token, expected "from"`. After any range edit on an import block, read the returned diff and run the targeted vitest before moving on.
- Confirm the push target before pushing a worktree branch: `git ls-remote --heads origin bugfix master` listed only `refs/heads/master`, so the CR is updated with `git push origin HEAD:refs/for/master` (output `updated: 1`, `CHECK_SUCC`, `SUCCESS`, CR `.../+/123068522`), never a same-name branch push. `git status --short --branch` showing `## bugfix...origin/master [ahead 1]` plus `?? backups/` is the expected clean state afterwards; leave `backups/` unstaged.
- Check every checkout, not just the one you edited. In the reference run the main repo (`/Users/liancong/comate/baidu/bapi/dodo`) held only `?? backups/` (not a code change, do not commit it), and the real leftovers were in the worktree. Run `git status --short --branch` in both before saying nothing is missing.

## Verification

- The AST scan prints `MISSING: 0` for the new code, and the only remaining hits are names found by `git show HEAD:<path>`.
- `git log -1 --format=%B` shows the same `Change-Id` as the `changeId` from `devinfo card`.
- The push output contains `CHECK_SUCC` and the original CR URL.
