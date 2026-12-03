---
name: parallel-worktree-repo-audit
description: Use when a full-repo audit must not touch the user's branch and can be split across parallel subagents.
tags: ["git", "audit", "subagent", "自习"]
---

# 隔离 worktree + 并行子代理的全仓审计

把远程 master 拉到一个 detached 的 scratch worktree，先按目录量出代码规模，再把范围切块丢给多个只读 explorer 子代理并行审查，最后按可删行数排序合并成一份报告。它不做单文件 review、不修改任何代码、也不负责后续修复；适用于 over-engineering / 复杂度类全仓盘点。

## 何时使用

- 触发语：「拉取远程 master 最新代码，全量分析该项目后端代码库」「repo-wide audit」「把整个仓库扫一遍」「找出可以删的代码」。
- 用户当前分支有未提交/未推送的工作，不能 `git checkout master`，也不该 `git pull` 污染工作区。
- 待审代码量远超单次上下文（参考：backend 生产 Python 约 27 万行），必须切块并行。
- Don't use for：只看某个 diff / 单个 CR 的 review、需要改代码或修 bug 的任务、需要真机跑测试拿性能数据的任务、只看依赖的轻量检查。

## 工作流程

1. 先看现场，别切分支：
   `git status -sb | head -20; git branch --show-current; git remote -v | head -2`
   参考：`## fb-skill-chat-edit...origin/fb-skill-chat-edit`，origin 为 `ssh://liancong@icode.baidu.com:8235/baidu/bapi/dodo`。工作区干净才继续。
2. 拉 master 到隔离 worktree，用 `--detach` 避免占用分支名：
   `cd "$(git rev-parse --show-toplevel)" && git fetch origin master 2>&1 | tail -3 && git worktree add --detach "$PI_SCRATCH_DIR/master" origin/master 2>&1 | tail -2 && cd "$PI_SCRATCH_DIR/master" && git log -1 --oneline`
   参考：`HEAD is now at e8471543 dododododoit-2510 [Task] ...`，`4489/4489` 文件更新完成。
3. 量规模，用它决定切几块、怎么切。按三级目录聚合，用 `-z` 处理空格与中文路径：
   `cd backend && git ls-files -z '*.py' | xargs -0 wc -l 2>/dev/null | grep -v ' total$' | awk '{n=split($2,a,"/"); k=(a[1]=="app")?a[1]"/"a[2]"/"a[3]:a[1]; s[k]+=$1} END{for(k in s) print s[k], k}' | sort -rn | head -45`
   参考输出前三：`228410 tests`、`31830 app/resources/skills`、`26618 app/database/models`；再 `cat requirements.txt | grep -v '^#' | grep -c .` 得 `32` 个依赖。结论：生产 app 代码约 27 万行，单代理扫不完 ⇒ 必须并行。
4. 切 4 块并行发 Task（agent 用 `explorer`，一次全部发出，不要串行）。每块提示词必须带齐三条硬约束：绝对 worktree 路径、`Do NOT modify any file`、`Do not look at tests/`。切法参考：
   - `app/service` 的 sandbox / task / prewarm 相关文件；
   - `app/service/query/` + `app/database/` + `app/models/` + `app/utils/`；
   - `app/routers/` + `main.py` + 其余 `app/service/`（需显式列出排除项，避免与前两块重叠）；
   - `requirements*.txt` + `scripts/` + `celery_scheduler/` + `app/resources/`。
   同时规定输出格式 `<tag> <what to cut>. <replacement>. [path]`、tag 集合（`delete:` / `stdlib:` / `native:` / `yagni:` / `shrink:`）、以及「按可删行数从大到小排序」。
5. `TaskWait {"timeoutSeconds":900}` 收敛，中途不要猜结果。
6. 合并前先做去重：同一处代码常被两个子代理同时点名（本会话 DAO 的 `try: commit / except: rollback; raise` 样板、KnowledgeConfig 死链、sandbox 死方法各出现两次），总数必须标注「扣除重叠后的估算」。
7. 统一排序口径为「可删行数降序」，每条给 tag + 替代方案 + `路径:行号`；结尾一行 `net: -<N> lines, -<M> deps possible.`（无事可删则 `Lean already. Ship.`）。
8. 报告末尾单列**未确认项**：取决于别的仓库是否下线（新旧前端调用方）、团队是否仍在人工使用某脚本、沙箱镜像里是否已装某包；并写明死代码清理要连带删对应测试。
9. 收尾只给清理命令，不替用户删：`git worktree remove "$PI_SCRATCH_DIR/master"`；审计脚本（如 `$PI_SCRATCH_DIR/dead.py`、`dead.txt`）保留并告知位置。

## 陷阱

- **`git ls-files '*.py' | xargs wc -l` 会在含空格的路径上散架。** 本会话 stderr 出现 `wc: copy.py: open: No such file or directory`、`wc: app/doc/…/serve.py: open: No such file or directory`、`wc: app/resources/local_computer/sandbox_ws_bridge/__main__: open: No such file or directory`。必须 `git ls-files -z '*.py' | xargs -0 wc -l`。
- **总行数会被 tests 和 resources 撑大。** `506919 total` 里 `tests` 占 228410、`app/resources/skills` 占 31830。报「后端代码量」前先剔除这两块，否则并行切块比例会错。
- **「0 调用者」必须给出可复现判定范围。** 本次口径：名字在 `app/`、`main.py`、`celery_scheduler/`、`scripts/`、`script/` 内除定义行外无出现，不计 `tests/`；并显式排除 Pydantic validator 与 SQLAlchemy `@event.listens_for`。不写口径的「死代码」清单无法复核。
- **只被 tests 引用的生产函数不能当纯死码。** 参考 `parse_mountinfo`、`write_temp_ndjson`、`SandboxStandbyStore.publish_ready`、`_wait_for_recent_metric_writes_for_tests`、`build_cfs_workspace_key`：删它们必须同步删测试，报告要写清。
- **估算要标成估算。** 「66 个 Protocol 约 700 行」那条只逐一核实了 7 个，合并时必须保留「这条是估算」，不能把估算写成实测。
- **`getattr` 字符串动态分派无法靠静态分析排除。** 能用 `f"_handle_{x}"` 拼名的调用点要人工确认后再定性为 0 调用。
- **子代理的「取证方法」自述合并时删掉，但「未完成项」必须保留**——那是审计边界（本会话：ORM 没人读写的列、没人设置的配置开关未扫），吞掉会让报告显得比实际完整。
- **别把 worktree 建在用户工作目录里**，一律放 `$PI_SCRATCH_DIR/master`，否则 `git status` 会多出 untracked 目录；审计结束后用户分支的 `git status -sb` 必须与第 1 步完全一致。
- **用户要的是「拉最新 master」时不要 `git checkout master`**：切分支会打断正在跑的任务，detached worktree 才等价且安全。

## 验证

三条同时成立：`git -C "$PI_SCRATCH_DIR/master" log -1 --format=%H` 与 `git rev-parse origin/master` 相同；用户工作区 `git status -sb` 仍是审计前那行（如 `## fb-skill-chat-edit...origin/fb-skill-chat-edit`）且无新增改动；最终回复按可删行数降序、每条含 tag + 替代方案 + 路径、以 `net: -<N> lines, -<M> deps possible.` 结尾，并附未确认项与 `git worktree remove` 清理命令。
