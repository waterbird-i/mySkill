---
name: gerrit-merge-cr-new-patchset
description: Use when a Gerrit CI failure sits on a merge-commit CR and the fix needs a new patch set.
tags: ["git", "gerrit", "ci", "自习"]
---

# 合并提交 CR 补推新 patch set

当 iCode CI 的失败挂在一个**合并提交**（两个父提交）的 Gerrit CR 上时，本流程是：用 `refs/changes/...` 抓到该 CR 真实的 patch set 提交并确认它不等于本地 HEAD → 在分支提交上落修复 → 用原 Change-Id 重建同一个合并提交 → 把新 sha 推到 `refs/for/master` 变成原 CR 的新 patch set。它**不**做代码评审结论，**不**替你解真冲突，也**不**决定合并 CR 与其依赖 CR 的合入顺序。

## 何时使用

- 触发语：贴出一段 CI 失败后只说「提交推送」「修复这个编译错误」；「这个 CR 是 merge commit 怎么改」；推送 `refs/for/<分支>` 返回 `HCK_F400`（提示「将导致下列评审产生数据问题」）；直推分支返回 `HCK_F603`。
- 现场特征：`git ls-remote origin refs/changes/<xx>/<id>/<patch>` 拿到的 sha 不是 `git rev-parse HEAD`，且 `git log -1 --format='parents: %p' <sha>` 打印两个父提交。
- Don't use for：单提交 CR 的补丁（用 `icode-cr-lint-fix-amend-push` 的 `git commit --amend --no-edit`）、全新 CR（用 `icafe-card-commit-push-gerrit`）、需要在合并里真正解冲突的情况。

## 工作流程

1. 先抓 CR 的真实提交，别假设是 HEAD。`git ls-remote origin refs/changes/51/123047951/2` 打印 `<sha>\trefs/changes/51/123047951/2`，再 `git fetch origin refs/changes/51/123047951/2`，然后 `git log -1 --format='%h %s%n%b' b6535b98 | grep -E "^[0-9a-f]{7,}|Change-Id"`。本次得到 `b6535b98 merge fb-xlxs-sheet-viewer into master` + `Change-Id: I1d0e73d7b530936bcc0c7c5adae9ad6c342c2e3c`，而本地 HEAD 是分支提交 `ba837e60`。
2. 确认它是合并提交并读出两个父：`git log -1 --format='parents: %p' b6535b98` → `parents: e8471543 ba837e60`。第二个父通常就是分支头。
3. 证明代码与本地分支头一致，从而知道修复该落在分支提交上：`git diff --stat b6535b98 ba837e60 -- <子目录>`。输出为空即两者代码相同；有差异才需要先同步。
4. 改代码并本地验证。后端 CI 场景常是契约白名单漏登记，例如在 `backend/tests/unit/test_bos_service_domain_layout.py` 补 `SERVICE_ROOT / "asset" / "xlsx_snapshot.py": {"bos_service"},` 后 `cd backend && ../venv/bin/python -m pytest tests/unit/test_bos_service_domain_layout.py -q --no-header -o log_cli=false -p no:cacheprovider` 打印 `7 passed`，`../venv/bin/python -m ruff check <file>` 打印 `All checks passed!`，`git diff --check && echo CHECK_OK`。
5. 在分支上提交。若文件在 `.gitignore` 里但已被跟踪，`git add backend/tests/unit/<file>.py` 会报 `The following paths are ignored by one of your .gitignore files: backend/tests`；先 `git ls-files --error-unmatch <path>` 与 `git check-ignore -v <path>` 证实，再 `git add -u -- <path>`（不 `-f`），确认 `git diff --cached --stat` 是 `1 file changed, 1 insertion(+)`。提交信息沿用卡号格式 `dododododoit-2511 [Bug] <说明>`，hook 会跑 Ruff 与导入契约检查。
6. 不要直推分支。`git push origin HEAD:fb-xlsx-sheet-viewer` 会被拒：`remote: ERROR: CHECK_FAIL`、`HCK_F603`、`Pushing directly to fb-xlsx-sheet-viewer is forbidden`，并给出 `[    OK]  git push origin HEAD:refs/for/fb-xlsx-sheet-viewer`。要读 remote 原文先把颜色码去掉：`git push ... 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep -vE "^\s*$" | head -30`。
7. 重建合并提交并沿用原 Change-Id。先 `git merge-base --is-ancestor e8471543 f2990a52 && echo ANCESTOR_OK` 确认第一父仍在历史里，然后
   `NEW=$(printf 'merge fb-xlxs-sheet-viewer into master\n\nChange-Id: I1d0e73d7b530936bcc0c7c5adae9ad6c342c2e3c\n' | git commit-tree 'f2990a52^{tree}' -p e8471543 -p f2990a52)`
   推：`git push origin $NEW:refs/for/master`。成功输出含 `commit count: 2, latest commit: 6cacb41.  CHECK_SUCC`、`SUCCESS`、原合并 CR 链接（另有分支提交被自动建出的 `[NEW]` CR 链接），CR 行**不带** `[NEW]` 就是更新了原 CR。
8. 用远端核实 patch set 号涨价，而不是只看本地：`git ls-remote origin 'refs/changes/51/123047951/*' 'refs/changes/22/123061222/*'` 出现 `refs/changes/51/123047951/3` 且等于 `$NEW`。
9. 报告里必须写清：原合并 CR 有新 patch set，但**同时**多出一个依赖它的分支提交 CR（本次 `123061222`），两者要一起评审、一起合入；CI 结果还没回来之前不能说修复已验证通过。

## 陷阱

- **本地 HEAD 不等于 CR 的提交。** 本次 HEAD 是 `ba837e60`（卡 2518），失败的 patch set 2 是合并提交 `b6535b98`。对它 `git commit --amend` 会把修复挂到错误的提交上。必须从 `refs/changes/<xx>/<id>/<patch>` 取。
- **`git push origin HEAD:<branch>` 当成常规推送。** 它 exit 非 0 但输出被颜色码和进度行淹没，`| tail -4` 只剩 `error: failed to push some refs to ...`，看不出原因。用 `sed 's/\x1b\[[0-9;]*m//g'` 去色后再读，关键字是 `HCK_F603` 和 `[    OK]  git push origin HEAD:refs/for/<branch>`。
- **以为推分支成功就等于修了 CI。** 直接推被拒时，本地的修复提交只在本地；`git status --short --branch` 会显示 `## fb-xlsx-sheet-viewer...origin/fb-xlsx-sheet-viewer [ahead 1]`。要么按第 7 步重建合并提交，要么改推 `refs/for/<branch>` 走评审——两条路的产果不同，别混着说。
- **重建合并提交时忘了 `-p` 的顺序。** 第一父必须是原来的目标分支头（`e8471543`），否则 diff 会反、评审看到整棵树翻转。先 `git merge-base --is-ancestor` 再 `git commit-tree`。
- **`.gitignore` 的报错看起来像「文件没被跟踪」。** 实际它是已跟踪文件，`git add -f` 能用但不是答案；`git add -u -- <path>` 只暂存已跟踪改动，符合本场景（只改一行）。
- **新出现的 `[NEW]` CR 不是噪音。** 合并提交的第二父变了，Gerrit 自然为它单开一个 CR；合并 CR 依赖它，单独合并没有意义。也不要以为那条 `[NEW]` 行是在说原 CR 被新建了。
- **`HCK_F400` 不要照 Gerrit 给的命令做。** `git push origin HEAD:refs/for/fb-xlsx-sheet-viewer` 被拒，输出 `CHECK_FAIL`、`HCK_F400`、评审地址 `.../reviews/123047951`，并建议 `git fetch ... refs/changes/51/123047951/5` + `git reset --soft FETCH_HEAD` + 重新提交。原因是分支上已有提交属于该合并 CR。`git diff --stat FETCH_HEAD HEAD~1` 显示 60 个文件、530 插入、3332 删除，soft reset 后重提会把 master 合进来的改动回退掉。正确做法是第 1 步抓 `refs/changes/<xx>/<id>/<最新 patch>`，用 `git log -1 --format='parents: %p'` 读出两个父，再走第 7 步重建合并提交，目标是 `refs/for/master`。
- **重建合并提交前先看 master 有没有前进。** 先 `git fetch origin master fb-xlsx-sheet-viewer`，再 `git log --oneline <旧第一父>..origin/master`。若前进了（本次新增 `39f185de`），不能沿用旧第一父，要在最新 master 上重新合并：`git worktree add --detach $PI_SCRATCH_DIR/wt2 39f185de`，在其中 `git merge --no-ff --no-commit 9ec5a77c`（输出 `Automatic merge went well; stopped before committing as requested`，`git diff --name-only --diff-filter=U` 为空），`T=$(git write-tree)`，回主仓库 `printf 'merge fb-xlxs-sheet-viewer into master\n\nChange-Id: I1d0e73d7b530936bcc0c7c5adae9ad6c342c2e3c\n' | git commit-tree $T -p 39f185de -p 9ec5a77c`。第一父是最新 master，第二父是含修复的分支提交。有冲突就停下问用户，不要自行解。
- **在合并后的树上而不是主工作区跑检查。** 在 worktree 里跑 `ruff check app/`、`scripts/check_backend_import_contracts.py --require-absolute backend/app` 和相关 pytest。被 `.gitignore` 的 `tests/` 忽略且未跟踪的测试文件（`git ls-files --error-unmatch` 报 `Did you forget to 'git add'?`，`git check-ignore -v` 指向 `.gitignore:144:tests/`）不会出现在 worktree 里，pytest 会报 `ERROR: file or directory not found` 并以退出码 4 结束（`no tests ran`，看起来像没失败）。先 `cp` 到 worktree 的同路径再跑，本次 `51 passed`。用完 `git worktree remove --force <路径>` 清理。
- **推送前要确认目标。** 用户选的是 `refs/for/<分支>` 而 Gerrit 要求走合并 CR 的 `refs/for/master` 时，先说明原因并让用户确认，再推。
- **分支头多了新提交时，不能用 `<分支头>^{tree}` 的捷径，即使 master 没前进。** 第 7 步的 `git commit-tree 'f2990a52^{tree}'` 只适用于修复落在原分支头之上且合并结果等于分支头树的情况。本次在 `9ec5a77c` 之上新增了提交 `1aedd639`，patch set 6 是 `fbed77ea parents: 39f185de 9ec5a77c`，`git rev-parse --short origin/master` 仍是 `39f185de`。正确做法是重新合并：`git worktree add --detach $PI_SCRATCH_DIR/wt3 39f185de`，在其中 `git merge --no-ff --no-commit 1aedd639`（输出 `Automatic merge went well; stopped before committing as requested`，`git diff --name-only --diff-filter=U | wc -l` 为 0），`T=$(git write-tree)`，回主仓库 `printf 'merge fb-xlxs-sheet-viewer into master\n\nChange-Id: I1d0e73d7b530936bcc0c7c5adae9ad6c342c2e3c\n' | git commit-tree $T -p 39f185de -p 1aedd639`。第一父是当前 master，第二父是新的分支头。推送前在 worktree 里把被 `.gitignore` 忽略的新测试 `cp` 进去，再跑 `ruff check app/` 和相关 pytest（本次 `All checks passed!`、`33 passed`），然后 `git worktree remove --force <路径>`。成功输出含 `refs: 1, new: 1, updated: 1, done`、`commit count: 2, latest commit: 1dd1d57.  CHECK_SUCC`、`SUCCESS`，原合并 CR `123047951` 一行不带 `[NEW]`，分支提交 CR `123074921` 带 `[NEW]`。
- **`git commit ... 2>&1 | tail -15` 的退出码是 0，也可能提交根本没成功。** strict lint 的警告会让 pre-commit hook 失败：输出末尾是 `1 warning` 和 `ELIFECYCLE  Command failed with exit code 25.`，且没有 `[<分支> <sha>] <说明>` 那一行。判断提交成功要看这一行或 `git log -1`，不要看管道的退出码。该警告是 `useUniverWorkbook.ts:172:17  Unexpected dangling _ in __getInjector.  no-underscore-dangle`，处理方式是在该行上方加 `// By Design: <原因>` 和 `// eslint-disable-next-line no-underscore-dangle`，重新 `git add` 后再提交，不要用 `--no-verify`。
- **在分支提交上用 `git commit --amend -m "..."` 会冲掉 Change-Id。** `-m` 整体替换提交信息，hook 随后生成新的 Change-Id（本次 `Ie6667196a41519c04c0d9d2bf1ddef20ef2fbcda`，原为 `Iafd8049a37b5ed750c6c9e5a5030488fd440847b`）。照常重建合并提交并推 `refs/for/master`，输出仍是 `CHECK_SUCC`、`SUCCESS`，但分支提交那行带 `[NEW]`（`.../+/123078821`），而不是更新原分支 CR `123074921`。推送前先用 `git log -1 --format=%B | tail -3` 核对 Change-Id 与目标 CR 一致。只想改内容时用 `git commit --amend --no-edit`；要改提交信息时必须把 Change-Id 行写回去：`printf '<新标题>\n\nChange-Id: Iafd8049a37b5ed750c6c9e5a5030488fd440847b\n' > $PI_SCRATCH_DIR/msg.txt; git commit --amend -F $PI_SCRATCH_DIR/msg.txt`。已经多推了一个 CR 时：恢复 Change-Id、重新 `git commit-tree` 合并提交（第 7 步或陷阱里的 worktree 重新合并）再推一次，输出里 `123074921` 和 `123047951` 两行都不带 `[NEW]`。多出来的 CR 不要替用户 abandon，在报告里列出链接，请用户自己处理。
- **先加载本技能再推送。** 本次先后直推分支（`HCK_F603`）和推 `refs/for/fb-xlsx-sheet-viewer`（`HCK_F400`，提示 `refs/changes/51/123047951/6`）才想到合并 CR 流程。看到 `[ahead N]` 的 `fb-*` 分支且已有合并 CR 时，直接从第 1 步开始。
- **用户要的是「先推到我的 fb-* 分支，再由分支 merge 进 master」时，目标是 `refs/for/<fb-分支>`，不是 `refs/for/master`。** 不要因为 HCK_F400 把一批旧提交标成「分支: master」的评审，就推断新提交也该推 master；那些是历史遗留的 master 评审。做法：
  1. 先核对分支真名，用户的拼写可能有误：`git ls-remote --heads origin | grep -iE 'xls'` 只打印 `refs/heads/fb-xlsx-sheet-viewer`，`fb-xlxs-...` 只出现在合并提交信息里。
  2. 基于远端分支头重放改动：`git switch -c tmp-branch-review-fb-xlsx origin/fb-xlsx-sheet-viewer`，再 `git cherry-pick 146469b8`（本次 `15 files changed, 80 insertions(+), 36 deletions(-)`，`display.test.ts` 自动合并成功；有冲突就停下问用户）。
  3. 在这个新基底上重跑检查：`cd frontend && pnpm exec vitest run src/utils/quote src/components/ChatInput/inputAreaUtils.test.ts`（`75 passed`）和 `pnpm run typecheck`（exit 0）。
  4. 推：`git push origin HEAD:refs/for/fb-xlsx-sheet-viewer 2>&1 | tail -20`，成功输出含 `commit count: 1, latest commit: 5df1659.  CHECK_SUCC`、`SUCCESS` 和带 `[NEW]` 的 CR 链接 `123081796`。
  5. 用 `icode-cli api get_review_info -n 123081796 --output table` 核对 `Branch` 为 `fb-xlsx-sheet-viewer`、`Status` 为 `NEW`，不要只信 push 输出。
  6. `git diff --stat ba837e60 tmp-branch-review-fb-xlsx` 应与 cherry-pick 的统计一致，证明 CR 只含本次改动，父提交是分支头 `ba837e60`。
  cherry-pick 保留了 Change-Id，所以先前误推的 master CR（`123081776`）与新 CR 共用 `I1b6fe12dcdb724a24ac23b0a1bfdd3a43f2e560b`，但两者是不同分支上的独立评审。误建的 CR 不要替用户废弃，在报告里写出链接请用户自己处理。切回原分支后本地仍是 `[ahead 6]`，与 CR 不同源，要不要对齐本地分支需先问用户。
- **`icode-cli push --help` 会真的执行推送流程。** 本次输出 `No changes to push, using existing CR #123081796`、`Trigger AI code review? [Y/n]: ✓ AI review triggered`，并列出评审人候选。查 CLI 能力只用 `icode-cli --help`、`icode-cli api --help` 和 `icode-cli api <子命令> --help`。若已误触发，必须在报告里明确告诉用户发生了 AI 评审。
- **`icode-cli api` 没有废弃（abandon）评审的子命令。** 可用子命令包括 `get_review_info`、`submit_review`、`set_review_score`、`start_ai_review`，没有 abandon，所以误建的 CR 只能让用户在评审页点「废弃」。`get_review_info` 用 `-n <CR 号>`；`get_diff_file` 不支持 `-n`（报 `unknown shorthand flag: 'n' in -n`），它用 `--commit`、`--base`、`--repo`。
- **用户说「先把本地的提交推到 fb-* 分支，我再重推 merge」，而远端分支已前进时，不能直接推旧基线上的提交。** 旧基线上的提交会再次触发 `HCK_F400`。做法：
  1. `git fetch origin fb-xlsx-sheet-viewer master`，用 `git log --oneline ba837e60..56c3602c` 列出要推的区间（本次 5 个提交），用 `git log --oneline -1 origin/fb-xlsx-sheet-viewer` 看分支顶端（本次 `c0cdc50a`，旧基线是 `ba837e60`）。
  2. `git switch -c tmp-branch-5commits origin/fb-xlsx-sheet-viewer`，再用 `git rebase --onto` 把该区间重放到 `origin/fb-xlsx-sheet-viewer` 上。本次输出 `Successfully rebased and updated detached HEAD`，无冲突；有冲突就停下问用户。
  3. 重放后 `git status --short --branch` 显示 `## HEAD (no branch)`，要 `git switch -C tmp-branch-5commits` 重新挂到分支上，随后显示 `[ahead 5]`。
  4. 抽查 master 的内容没被回退（例如 `grep -c isSvgFile`，本次为 1），并确认关键新增文件还在（本次 `xlsx_edit.py` 455 行、`xlsx_snapshot.py` 926 行）。
  5. PY033 docstring 门禁按**单个评审**检查。先用 `git diff --name-only origin/fb-xlsx-sheet-viewer HEAD -- '*.py'` 取改动的 .py 文件，再用 `ast` 对比基线与 HEAD 的函数名，只统计**真正新增**且缺 docstring 的函数（本次 9 个：`xlsx_snapshot.py` 的 `_build_snapshot`、`_diff_workbooks`，`doc-converter/test_converter.py` 的 `_xlsx`、`run` 和 5 个 test 方法）。只按行号对比会得到 44 个，其中大多是历史欠账，不要去补。
  6. 用 `git log --oneline -S"def <符号>" origin/fb-xlsx-sheet-viewer..HEAD -- <文件>` 找到引入每个符号的提交，docstring 必须补在那个提交里，不能另起一个修复提交。
  7. 用交互式 rebase 停在这些提交上：写一个 `GIT_SEQUENCE_EDITOR` 脚本，内容是 `sed -i "" -e "s/^pick a00028f6/edit a00028f6/" -e "s/^pick 2500b09f/edit 2500b09f/" "$1"`，然后 `GIT_SEQUENCE_EDITOR=<脚本> git rebase -i origin/fb-xlsx-sheet-viewer`。每个停点补 docstring，`git add <文件>`，`git commit --amend --no-edit`（保留 Change-Id，pre-commit 输出 `Ruff 检查`、`导入契约检查`），再 `GIT_EDITOR=true git rebase --continue`。结束时输出 `Successfully rebased and updated refs/heads/tmp-branch-5commits`。
  8. 在重放后的树上跑 `pnpm run lint`、`pnpm run typecheck`（本次均 exit 0），后端用项目 venv 跑 pytest；若 venv 报 `No module named pytest`，在报告里写明后端单测未在本地验证，只靠平台 CI。
  9. 推：`git push origin HEAD:refs/for/fb-xlsx-sheet-viewer 2>&1 | tail -30`。成功输出含 `commit count: 5, latest commit: f282c26.  CHECK_SUCC`、`SUCCESS`，以及 5 条带 `[NEW]` 的 CR 链接（本次 `123082816` 到 `123082820`）。这 5 个 CR 是堆叠关系，要按提交顺序合入；报告里按序列出，并说明合完后用户才能重推合并 CR。
  10. 推完 `git switch fb-xlsx-sheet-viewer` 切回原分支。它会显示 `[ahead 6, behind 11]`，与新 CR 不同源。不要自行 `git reset --hard`，把该命令作为建议写进报告，由用户确认。

## 验证

- `git ls-remote origin 'refs/changes/51/123047951/*'` 出现新序号（`/3`）且 sha 等于本地 `$NEW`；push 输出同时含 `CHECK_SUCC`、`SUCCESS`、`commit count: 2`，且原合并 CR 那一行不以 `[NEW]` 结尾。
- 本地：目标单测 `7 passed`、`ruff check` 打印 `All checks passed!`、`git diff --check` 打印 `CHECK_OK`。CI 是否转绿必须等平台结果，未出结果就写明未确认。
