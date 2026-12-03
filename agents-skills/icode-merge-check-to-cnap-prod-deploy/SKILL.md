---
name: icode-merge-check-to-cnap-prod-deploy
description: Use when a Gerrit change may already be merged and you must pick the CNAP build for prod deploy.
tags: ["自习"]
---

# From merged iCode review to CNAP prod deploy

Confirms that an iCode/Gerrit review is actually merged into `origin/master`, then reads the CNAP 构建打包 build list to identify the artifact that was built **after** the merge, and hands the deploy step to the user. It does NOT press 部署 in prod, does NOT review code diffs, and does NOT fix a failed build.

## When to Use

- Trigger phrases: "我现在只要部署上线就可以了是吧", "评审合入了吗", "包构建出来没有", "可以发版了吗".
- You just pushed a change to Gerrit and the user asks what is left before prod.
- Don't use for: creating the card / commit / push (see icafe-card-commit-push-gerrit), fixing lint and amending a review (see icode-cr-lint-fix-amend-push), or moving card status (see icafe-card-status-transition).

## Procedure

1. Read the review page with playwright-cli instead of guessing: `playwright-cli open --persistent "http://icode.baidu.com/myreview/changes/c/<group>/<repo>/+/<changeId>"`, `sleep 9`, then
   `playwright-cli eval "JSON.stringify({ url: location.href, title: document.title, body: document.body.innerText.replace(/\n{2,}/g,'\n').slice(0, 3000) })"`.
   Look for `已合入` and the `+2` / `自动化任务检查通过` lines in the returned body.
2. Prove it from git, not from the web page:
   `git fetch origin master --quiet`,
   `git cat-file -e origin/master:<path/to/new_file> && echo "yes: <path> 已在 origin/master"`,
   `git log --oneline -1 origin/master -- <path/to/changed_file>`, and `git log --oneline -3 origin/master`.
   A merge shows as `Merge "<card title>"` on top, with the change commit right below it.
3. Open the CNAP build list: `playwright-cli goto "https://console.cloud.baidu-int.com/devops/appspace/account/<accountId>/application/<appId>/deploy?appEnvUuid=<envUuid>"`, `sleep 8`, `playwright-cli snapshot > s.txt`.
4. Switch to the build tab by ref, then read text (the table is virtualized and usually absent from the snapshot):
   `R=$(grep -oE 'tab "构建打包" \[ref=[a-z0-9]+\]' s.txt | grep -oE 'ref=[a-z0-9]+' | cut -d= -f2)`,
   `playwright-cli click "$R"`, `sleep 6`, then re-run the `eval` innerText dump from step 1.
5. Parse the rows: columns are 包版本 / 构建时间 / 构建用时 / 构建来源 / 操作 (查看日志 部署 重新构建). Prefer the `工作流` row whose 构建时间 is later than the merge commit — that is the post-merge build. `工作流` builds take ~17s; `手动构建` can take ~5min.
6. `暂无包版本` in the 包版本 cell means that build has no artifact yet (still running or failed), not a deployable package. Wait and re-read rather than picking it.
7. Close the browser before reporting: `playwright-cli close`.
8. Report: review state, the merge commit hash, the table of candidate builds, which one to deploy and why, and how to verify after deploy. Ask the user to run the prod deploy (or ask for explicit permission) — do not click 部署 on prod yourself.

## Pitfalls
- A build row marked `仅限测试环境` is built from an **unmerged** change and must not go to prod.
- **A request like "merge fb-* into master" may already be done on Gerrit.** Prove it before creating any merge commit: `git fetch origin master`, then `git merge-base --is-ancestor HEAD origin/master && echo YES || echo NO`, and `git log --oneline origin/master..HEAD` (empty means nothing is left to merge). Read the merge commit with `git log -1 --format="%H %p%n%s" <sha>`: it has two parents, the master side and the branch tip. `git diff --stat <branch tip> <merge sha>` printing nothing means a pure merge with no conflict rewrites. origin/master shows the Gerrit submit as `Merge "<merge CR subject>"` on top. If it is already merged, report the evidence and do not push another `refs/for/master`.
- Local `master` is often behind after a merge. `git rev-list --left-right --count master...origin/master` printed `0\t36`. Fast-forward it without switching branches or touching the worktree: `git fetch origin master:master`. `git status --short --branch` showing `[ahead 2]` on the feature branch is normal, since those commits reached master through the merge CR, not through the branch remote.
- **When the user asks for deploy dependencies and order, derive them from the repo, not from memory.** (1) Release units: `grep -nE "name:|command:" ci.yml` lists the `build_*` profiles (here `build_frontend`, `build_backend`, `build_doc_converter`), and each is deployed separately in CNAP. (2) Database: confirm every column the new code writes exists on master with `git show origin/master:<model path> | grep -nE "Column|__tablename__"`. If all exist and there is no migration file, report "no DDL". (3) New cross-service endpoints: the callee deploys first (here doc-converter `POST /recalc-xlsx` before backend). Say what degrades in the reverse order (a 503 on save versus a silent frontend fallback). (4) New config: read the config module and `prod_config.json`, and read the backend's prod target URL from the source (here `_PROD_DOC_CONVERTER_URL` in `backend/app/service/asset/preview.py`). (5) New Redis key prefixes and env vars: grep `redis_keys.py` and the feature-flag name. Also list the checks you could not run (for example doc-converter tests with no `libreoffice` or pytest locally, and the CNAP build list) instead of implying they passed. Only deploy a build whose 构建时间 is after the merge.
- Picking a `手动构建` artifact just because it is newest is wrong when a `工作流` build from master exists; the manual one may predate the merge.
- After `goto` the deploy URL the page redirects to `/deploy/deployment...` and the build table is not in the snapshot refs, so `grep '查看日志' s.txt` returns nothing. Read `document.body.innerText` instead.
- The review page printing `已合入` is not proof of what master contains; always run `git cat-file -e origin/master:<path>` as well.
- Do not treat a rolling deploy as "also restart ` to clear leftovers": state that the rolling update rebuilds the pods, so no separate restart is needed.
- Prod deploy touches live traffic. Never click 部署 / 确认 on prod without the user's go-ahead, and say which account/env you would deploy to.

## Verification
- `git cat-file -e origin/master:<path>` succeeds and `git log --oneline -1 origin/master -- <path>` prints the change commit.
- The CNAP build list shows a `工作流` row with a real 包版本 (not 暂无包版本) whose 构建时间 is later than that merge commit.
