---
name: icode-refs-for-push-rules
description: "Use when committing and pushing to an icode repo (baidu/bapi/dodo etc.) and a direct push is rejected or the branch has diverged. Always load together with the commit skill."
tags: ["自习"]
---

# icode 提交与推送规则

## When to Use
- 用户说"提交推送到 <分支>"，仓库远端是 `icode.baidu.com`（如 baidu/bapi/dodo）。
- `git push origin <branch>` 报 "Pushing directly to <branch> is forbidden"。
- 本地分支与 origin 出现 ahead/behind 分叉。
- 与 `commit` skill 同时使用：以 commit skill 的质量门禁为底线，本 skill 补充 icode 特有规则。

## Procedure
1. 确认分支与状态：
   `git branch --show-current && git status --short --branch`
2. 只暂存自己的文件（工作区常有别人的未提交改动，禁止 `git add .`）：
   `git add <file1> <file2>`，再 `git diff --cached --check`。
3. 提交信息：`卡片ID [Story|Bug|Task] 中文描述`。卡片 ID 沿用该分支最近提交的前缀（`git log --oneline -5` 查看，例如 `dododododoit-2511`），用户没给时直接沿用并告知，不必反复询问。
4. 后端改动提交前自检（commit hook 也会跑）：
   `cd backend && .venv/bin/python -m ruff check app/`
   仓库根：`backend/.venv/bin/python scripts/check_backend_import_contracts.py --require-absolute backend/app`
   解释器先探测仓库根 `.venv/bin/python`（本 worktree 是 Python 3.12.12，没有 `venv/bin/python`）。`cd backend` 后用根 `.venv` 跑 pytest 可以成功（本次 6 个 onetool 单测文件，`161 passed, 104 warnings in 2.03s`）。只有根 `.venv` 没有 pytest 时才改用 `backend/.venv/bin/python -m pytest`。
5. `git commit -m "..."`（不加 --no-verify）。
6. 同步远端：`git fetch origin <branch>`，`git status --short --branch`。
   - 落后或分叉：先告诉用户并问 rebase 还是 merge；不得强推。工作区有无关未提交改动时，merge 通常可直接执行（无重叠文件）。
   - **`git diff --name-only HEAD..origin/master` 不是「远端新提交改了哪些文件」。** 状态为 `## <branch>...origin/master [ahead 2, behind 1]` 时，两个 tip 的 diff 会把本分支自己改过、master 上还没有的文件也列出来。本次 `git diff --name-only HEAD..origin/master` 和 `git diff --name-only bcfe3c37c..origin/master` 都列出清单成员那 11 个文件，再用 `comm -12` 对 `bcfe3c37c..HEAD` 得到的「重叠」全是假阳性。先 `git log --oneline HEAD..origin/master` 拿到远端 SHA（本次 `bf5415aa1 dododododoit-2654 feat: expose query resume through open api`），再 `git show --stat --oneline bf5415aa1`。它只改了 `backend/app/routers/open_api/__init__.py` 与 `backend/app/routers/open_api/queries.py`，与本地 11 个文件无交集。
   - 用户选 rebase 后：`git rebase origin/master`。成功行是 `Successfully rebased and updated refs/heads/<branch>`，状态从 `ahead 2, behind 1` 变成 `ahead 2`（不再 behind）。哈希会变（本次 `2e1d75ccb` → `96e3d13e0`，`bcfe3c37c` → `c40f35a89`）。rebase 后必须重跑检查再推：`cd backend && .venv/bin/python -m ruff check app/`（`All checks passed!`）、` .venv/bin/python -m pytest tests/unit -k "team or validation or exception" -q`（本次 `234 passed, 7702 deselected`）、`cd frontend && pnpm run typecheck`（退出码 0）、`pnpm run lint`（成功行 `(๑ơ ₃ ơ)♥ Great! This is a clean lint over hundreds of rules!`）。上游是 `origin/master` 时推 `git push origin HEAD:refs/for/master`，不要因为本地分支名叫 `fb-...` 就推 `refs/for/fb-...`。`git rev-parse --abbrev-ref --symbolic-full-name @{u}` 打印 `origin/master` 即以此为准。
7. **推送一律走评审通道，不要先试直推**：
   `git push origin HEAD:refs/for/<分支>`
   输出含 `CHECK_SUCC`、`SUCCESS` 和 `myreview/changes/...` 链接才算成功。
8. 推送前后用 `git log --oneline --graph -10` 与 `git reflog -8` 核对 HEAD，发现外部进程改动（如 `pull (pick)` 重放）要如实报告。
9. 按评审意见修复后要更新**已有多张** CR 时，不要新起第三个提交。先 `git log --oneline -3` 确认要改的提交范围，`git reset --mixed HEAD~2` 回到基线，再按原标题 + **手写 Change-Id** 逐条重建：
   `git commit -m "dododododoit-2511 [Task] xlsx 快照提取图表数据，doc-converter 支持 xlsx 重算" -m "Change-Id: I9775e05daaa2628d77bd0ec74b9b089d23b25267"`
   一次 `git push origin HEAD:refs/for/<分支>` 即可更新两张 CR，成功输出含 `commit count: 2, latest commit: c57c05f.  CHECK_SUCC`、`SUCCESS`、`refs: 1, updated: 2, done`，两行评审链接都**不带** `[NEW]`。出现 `new: 1` 说明有 Change-Id 没对上，会多开一张 CR。

## Pitfalls
- 直推 `git push origin <branch>` 必被拒；浪费一轮并让用户重复确认。
- **本仓库没有 `lint-strict`。** `cd frontend && npm run lint-strict` 失败行是 `npm error Missing script: "lint-strict"`。`frontend/package.json` 里是 `"lint": "skr lint"`、`"typecheck": "tsc --noEmit"`。`.husky/pre-commit` 在暂存了 `frontend/` 时跑 `pnpm run lint` 和 `pnpm run typecheck`；仓库根 `pnpm run lint` 展开为 `cd frontend && pnpm run lint --strict` → `skr lint "--strict"`，成功行是 `(๑ơ ₃ ơ)♥ Great! This is a clean lint over hundreds of rules!`。`pnpm run typecheck` 展开为 `cd frontend && pnpm run typecheck` → `tsc --noEmit`，无输出且退出码 0。不要用 commit skill 里的 `yarn lint-strict` 代替这两条。
- **按评审意见修只有一张 CR 的提交时，把修复 amend 进原提交，保留原 Change-Id，不要新建第二个提交。** 先 `git fetch origin master -q && git status --short --branch`，确认头部是 `## <branch>...origin/master [ahead 1]`（提交未合入、没有落后），再只暂存本次改动的文件并 amend，然后 `git push origin HEAD:refs/for/master`。成功输出含 `refs: 1, updated: 1`、`commit count: 1, latest commit: fa5cace.  CHECK_SUCC`、`SUCCESS`，评审链接（参考 `http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/123107242`）后面不带 `[NEW]`。出现 `new: 1` 说明 Change-Id 丢了，多开了一张 CR。该仓库 `git config core.hooksPath` 为 `.husky`，`.git/hooks` 里有 `commit-msg`、`pre-commit`，没有 pre-push，所以 amend 前要自己跑完检查。
- `refs/for` 会把所有未评审的本地提交推成/更新为评审，推送前告知范围（几个提交）。
- `tests/` 被 .gitignore 忽略，新增测试不进提交，报告里要说明。
- 不要强推、不要 --no-verify、不要 HUSKY=0。
- 报告里别把别人的未提交改动当成自己的；逐文件暂存即可避免。
- **`updated: N` 与 `new: N` 要对照「新提交 vs 只更新既有 CR」的意图。** 只更新既有 CR 时，`updated: 2` 才代表两张既有 CR 各进了一个 patch set；此时 `new: 1` 意味着 Change-Id 没对上、多开了一张评审，列出链接请用户自己处理，不要替用户废弃。**若本来就在未评审提交之上又加了一个新提交**（本次 ahead 2：原 Story `c40f35a89` + 新 Task `96e3d13e0`），`refs: 1, new: 1, updated: 1, done` 且 `commit count: 2, latest commit: 96e3d13.  CHECK_SUCC`、`SUCCESS` 是正确结果：带 `[NEW]` 的是新 CR（`http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/123583798`），不带 `[NEW]` 的是原 CR 的新 patch set（`+/123567474`）。不要把这种 `new: 1` 当成 Change-Id 丢了。**父提交早已进过 refs/for、本次只是在其上新加一个提交时，Gerrit 只计新提交。** 本次 `git status --short --branch` 在 `git fetch origin master` 后是 `## feat/onetool-skill-name-conflict-check...origin/master [ahead 2]`（父提交 `4f1197cb8` 的 Change-Id `If54399767521d7902276df1ad8c72b1dd567afd3` 已在上一轮推过；本地仍 ahead 是因为 refs/for 不移动 origin/master）。`git rev-parse --abbrev-ref --symbolic-full-name '@{u}'` 打印 `origin/master`，所以尽管本地分支名叫 `feat/...` 仍推 `git push origin HEAD:refs/for/master`。成功行是 `refs: 1, new: 1, done`、`commit count: 1, latest commit: 8ceecf2.  CHECK_SUCC`、`SUCCESS`，只有一行带 `[NEW]` 的链接 `http://icode.baidu.com/myreview/changes/c/baidu/bapi/dodo/+/123589932`，没有 `updated: 1`。推完 `git status --short --branch` 仍是 `[ahead 2]`，工作区只剩无关的 `?? .pi/`、`?? .playwright-cli/`。这是新提交单独开 CR 的成功，不是父提交被丢掉，不要为了凑 `commit count: 2` 再推一次或 reset。
- **按评审意见回退「顺手重构」后，文件可能与基线完全一致而从 `git status` 消失。** 本次把 `countCellEdits` 的 `[...edits.values()].reduce(...)` 改回 `for...of` 循环后，该文件与 `HEAD~2` 完全相同，`git add` 后 `git status --short` 里不再出现——这是正确结果（正是「去掉无关重构」的目标），不要 `git add -f` 或另找改动硬塞进去。
- **改错误文案会打断断言旧文案的测试。** 先 `grep -rn "did not produce" --include=*.py --include=*.ts .` 排除 `node_modules` 与 `.venv`，本次就在 `doc-converter/test_concurrency.py:208` 找到 `self.assertIn("did not produce a PDF", ...)`，于是改用显式 `xlsx → an` 的冠词判断而不是改整句。

## Verification
- `git push` 输出含 `SUCCESS` 与评审链接，退出码 0。
- `git status --short --branch` 显示目标提交已在 ahead 列表中，工作区只剩无关改动。
- 最终回复列出评审链接、提交哈希、未提交的无关文件。
