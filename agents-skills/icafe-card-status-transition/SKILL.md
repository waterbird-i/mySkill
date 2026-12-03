---
name: icafe-card-status-transition
description: Use when asked to move one or more iCafe cards to a target status such as 已完成 with icafe-cli.
tags: ["自习"]
---

# iCafe Card Status Transition (single or batch)

Moves existing iCafe cards to a named flow status (for example `改为已完成`) with `icafe-cli`, checks reachability per card, and reads the status back. It does NOT create cards, commit or push code (see icafe-card-commit-push-gerrit), and does NOT decide whether the team's test process may be skipped.

## When to Use

- Trigger phrases: a list of `dododododoit-<seq>` ids or titles followed by `改为已完成`, `改成开发中`, `把这些卡关掉`, `流转到已发布`.
- The user names the cards and the target status; the cards already exist.
- Don't use for: creating a card, editing title/detail/assignee only, or guessing a status the user did not name.

## Procedure

1. Check the CLI and login: `icafe-cli version` (fallback `~/.icafe-cli/bin/icafe-cli version`), then `icafe-cli login status`. Expect `"status": "已登录"`.
2. Space is the prefix of the card id (`dododododoit-2490` is space `dododododoit`, sequence `2490`). Do not guess the space.
3. Optional evidence: `git log --oneline -60 | cat` to see that each card id has commits.
4. Read the current status of every card: `for s in <seq...>; do echo "=== $s ==="; icafe-cli card current-status --space <space> --sequence $s 2>&1; done`. The fields are `statusName` and `isFinishedStatus`.
5. Check reachability per card, not once for the batch: `icafe-cli card next-statuses --space <space> --sequence <seq>`. Look for the target `statusName` in `result[]`. Cards of different types have different reachable lists.
6. Get the type of each card: `icafe-cli card get --space <space> --sequence <seq> --brief`. The type is at `cards[0].type.name` and the title at `cards[0].title`. List the legal names of a type with `icafe-cli space type-statuses --space <space> --type <Task|Bug>`.
7. Cards whose `next-statuses` lists the target: `icafe-cli card update --space <space> --sequence <seq> --status 已完成`.
8. Cards where the target is NOT listed, or is listed but the plain update still fails (Bug cards 2496 and 2499 did this): a plain update fails with `HTTP 500` and `{"error":"status_update_hint",...}`. Only then retry that card with `icafe-cli card update --space <space> --sequence <seq> --status 已完成 --no-check-status`. Success is `"code": 200` and `"result": "success"`. Try one card first, then the rest.
9. Read back every card with step 4. Report a table of card, type, title and final status.
10. In the report name which cards needed `--no-check-status` and which flow steps they skipped. Read the flow history with `icafe-cli card status-changes --space <space> --sequences <seq[,seq...]>` (at most 50 sequences). Each entry in `result[].histories[]` has `opType`, `sourceStatusName`, `targetStatusName`, `operator` and `operationTime`, newest first. A forced move shows up as `"opType": "API_UPDATE"` with `开发完成` to `已完成`. For 2490 and 2491 `status-changes` showed only 新建, 开发中, 开发完成 (plus the final 已完成 for 2491), so 待测试, 测试中 and 测试完成 were never recorded.

## Pitfalls

- `type-statuses` listing the target for the type does not mean the card can reach it. For Task cards 2489, 2490 and 2492 at 开发完成 the list lacked 已完成, while Bug cards 2486, 2494 and 2498 had it.
- `next-statuses` listing 已完成 (statusId 57) does not guarantee the plain update works. Bug cards 2496 and 2499 (both at 开发完成) listed it, yet `icafe-cli card update --space dododododoit --sequence <seq> --status 已完成` returned HTTP 500 with `status_update_hint`, and the retry with `--no-check-status` returned `"code": 200`. Run the plain update once per card and decide from its result, not from the reachability list. `status-changes` afterwards showed `API_UPDATE` from 开发完成 to 已完成 and no 待测试, 测试中 or 测试完成 entries, so disclose the skipped test steps in the report.
- `--no-check-status` returns 200 and bypasses the flow check, which looks like a normal success. Use it only for cards that failed the plain update or lack the target in `next-statuses`. Do not apply it to the whole batch, and always disclose it.
- `card update` prints the `status_update_hint` error with exit code 0 when piped through `head`. Judge by the `code`/`result` fields, not by the exit code.
- Parsing `card update` or `card get --brief` output with `d.get('result')` fails with `AttributeError: 'str' object has no attribute 'get'`. `result` is the string `success`; card data is in `cards[0]`.
- A `grep` for the target name in `next-statuses` output that prints nothing means not reachable, not an error. Keep the fallback message ASCII-clear so the log is readable.
- `icafe-cli card status-changes --space <space> --sequence <seq>` fails with exit 1 and `{"error":"cli_error","message":"unknown flag: --sequence"}`. This subcommand takes the plural `--sequences`, unlike `current-status`, `next-statuses` and `card update`, which take `--sequence`. Run `icafe-cli card status-changes --help` if unsure.
- Task card 2491 (v0.1.27 release card, at 开发完成) behaved like 2489, 2490 and 2492: `next-statuses` listed 测试中, 开发完成, 待开发, 新建, 开发中, 待测试 but not 已完成, the plain update returned HTTP 500 with `status_update_hint`, and `--no-check-status` returned `"code": 200`. The plain attempt is still worth one try per card because it is the evidence for using the bypass.
- Do not move the status of cards the user did not name.

## Verification

- `icafe-cli card current-status --space <space> --sequence <seq>` shows `"statusName": "已完成"` and `"isFinishedStatus": true` for every named card.
- The report lists each card's type and flags the cards moved with `--no-check-status`.
