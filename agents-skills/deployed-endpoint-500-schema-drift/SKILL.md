---
name: deployed-endpoint-500-schema-drift
description: Use when a deployed backend endpoint returns 500 and a new ORM column may be missing from the online MySQL table.
tags: ["自习"]
---

# Deployed Endpoint 500: Schema Drift Check

Finds out whether a 500 on an already deployed backend endpoint is caused by the ORM model reading a column that the online MySQL table does not have yet. It compares the code on origin/master with the online schema through the read-only oncall toolkit. It does NOT run DDL, does NOT change code, and does NOT replace the real traceback from online logs.

## When to Use

- Trigger phrases: "这个接口线上报错 500", "我已经部署好新版本的后端了，分析是什么问题", "Unknown column".
- The backend was just deployed, the endpoint worked before, and the local branch does not reproduce the error.
- Don't use for: 401/403/404 responses (auth or ownership problems, not schema), frontend-only errors, or 500s where the traceback is already in hand.

## Procedure

1. Check which code is deployed, not which branch you are on: `git branch --show-current`, then `git fetch -q origin`, then `git log --oneline -1 origin/master`. The worktree branch in the reference run (`feat/scheduled-task-prompt-fullscreen`) did not contain the breaking commit.
2. List recent master commits that touch the model and service chain of the endpoint: `git log --format='%h %ad %s' --date=short HEAD..origin/master -- backend/app/routers/space.py backend/app/service/space backend/app/database/models/task.py backend/app/database/models/query.py backend/app/database/models/task_share.py backend/app/database/models/space.py backend/app/models/cc_knowledge/space_vo.py`.
3. For each suspect commit, read what it adds: `git show --stat <sha> | grep -v frontend | head -40` and `git show <sha> -- backend/app/database/models/task.py backend/migrations`. Look for a new `Column(` in the model plus a new file in `backend/migrations/` (here `cfc67816` added `sort_at` and `backend/migrations/add_sort_at_to_tasks.sql`).
4. Read the migration from master: `git show origin/master:backend/migrations/<file>.sql`. Note the required release order in its header comment.
5. Read the online schema with the read-only toolkit. From `backend/app/resources/skills/dodo-data-analysis/scripts` run `../../../../../../.venv/bin/python oncall_toolkit.py --env online query --sql "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_NAME='tasks' AND TABLE_SCHEMA=DATABASE()"` (Bash timeout 60). Use the project virtualenv python, because system python may lack dependencies.
6. Compare the column list with the `Column(` lines of the model (`grep` with pattern `= Column\(|mapped_column\(`). A model column missing online (here `sort_at`, 17 online columns without it) means MySQL fails with `Unknown column 'tasks.sort_at'`, which surfaces as a 500.
7. Rule out data problems before concluding: check the space row (`SELECT space_id, is_deleted, updated_at FROM spaces WHERE space_id=<id>`), run the endpoint's filter query with `LIMIT 20`, and repeat the other tables the service reads (`queries`, `task_shares`, `spaces`) against `information_schema.COLUMNS` with `TABLE_NAME IN (...)`.
8. Report: the missing column, the commit that introduced it, the migration file, and the order from the migration header (add column and indexes, backfill, release backend, rerun backfill, then NOT NULL). Say that the backend went out before the DDL and give the two options: run step 1 of the migration, or roll the backend back to a version without the commit. Warn that `ADD COLUMN ... DEFAULT CURRENT_TIMESTAMP(6)` rebuilds the table, so run it off-peak or with gh-ost / pt-online-schema-change.

## Pitfalls

- Local logs under `backend/logs/` showing `GET /api/v1/spaces/140/tasks?... 200` look like proof the endpoint is fine but are from the local dev server and a different space. They say nothing about online.
- A clean local branch looks like "code is fine" but is not the deployed code. Always diff against `origin/master` (step 1) before blaming data.
- `... WHERE q.query_id IN (SELECT MAX(query_id) FROM queries WHERE task_id IN (...))` ended with `DatabaseSafetyError: Database query exceeded the allowed execution time.` This is a slow dependent subquery, not an online fault. Run the derived-table join form that the app itself uses; it returned rows normally.
- `timeout 50 python ...` failed with `/bin/bash: timeout: command not found` on macOS. Use the Bash tool timeout parameter instead.
- Calling the endpoint with curl returns `401` with `UUAP authentication required`. It proves the service is reachable but gives no error text, so do not treat it as a reproduction. `/api/v1/health` returned 404.
- Reading the schema from the read-only replica assumes it matches the primary. State that assumption in the report.
- Without the real traceback the conclusion is an inference. Say so and ask for a log search on `Unknown column 'tasks.sort_at'` (or the column name found) for final confirmation.
- Do not run DDL or any write against the online database during diagnosis; the toolkit's `query` command is for reviewed read-only SQL only.

## Verification

- The report names one model column that is present in `origin/master` code and absent from the `information_schema.COLUMNS` output, plus the commit and migration file that introduced it.
- Data checks (space exists with `is_deleted` = 0, filter query returns rows) are shown to pass, so the schema gap is the only remaining explanation.
- The report states what was not verified (no online traceback, replica schema) and that no code or online data was changed.
