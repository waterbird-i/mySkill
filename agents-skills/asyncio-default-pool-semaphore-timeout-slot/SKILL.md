---
name: asyncio-default-pool-semaphore-timeout-slot
description: Use when an asyncio backend with tight memory needs bounded blocking work and timeouts must not free slots early.
tags: ["asyncio", "threads", "semaphore", "timeout", "pytest-asyncio", "mutation-test", "自习"]
---

# Bound blocking work with the default pool and a Semaphore, not a new executor

Replaces a module-level dedicated `ThreadPoolExecutor` with `asyncio.to_thread` (the default executor) and an `asyncio.Semaphore`. The slot is returned only when the worker thread really ends, not when the caller times out or is cancelled. It does NOT cover process pools, CPU work moved to another process, or the Celery worker/beat roles.

## When to Use

- Trigger phrases: "主服务内存吃紧，不要再新增线程池", "解析超时后线程还在跑", "限制同时解析的数量", "timeout 之后内存没降".
- Typical shape: a module creates `ThreadPoolExecutor(max_workers=N)` and awaits `loop.run_in_executor` under `asyncio.wait_for`. A timeout only stops waiting, so the thread keeps running and holding memory.
- Don't use when: the work is I/O that already has an async client, or a repo rule explicitly permits a dedicated executor for that module.

## Procedure

1. Back up each file you will edit before changing it (this turn used a `backups/<name>.<timestamp>.bak` copy at the repo root).
2. Read the existing timeout helper and its callers (`grep` for the executor name, `run_in_executor`, `wait_for`). Remove the dedicated executor and its shutdown hooks.
3. Add a named constant and a module-level semaphore. Reference implementation in dodo: `MAX_CONCURRENT_PARSES = 2` and `_PARSE_SLOTS = asyncio.Semaphore(MAX_CONCURRENT_PARSES)` in `backend/app/service/asset/xlsx_snapshot.py`.
4. Run the blocking function through `asyncio.to_thread`. Acquire the semaphore before starting the thread. Release it only when the thread itself finishes (completion callback), never in the timeout branch.
5. Add a `threading.Event` (`abandoned`). The caller sets it on timeout. A thin wrapper (`_run_unless_abandoned(abandoned, func, *args)`) checks it first and returns `None` without running when the job was still queued in the default pool. This replaces the old behaviour where a queued future was cancelled.
6. On `asyncio.CancelledError` from the caller, mark the job abandoned and re-raise. Do not swallow it. If the thread later raises, retrieve that exception so the log does not print `exception was never retrieved`.
7. Put the helper behind one function (`_parse_with_timeout(func, *args)`) so callers stay unchanged.
8. Add regression tests (pytest-asyncio, one per behaviour):
   - after a timeout the slot is still held until the thread finishes;
   - cancelling the caller propagates `CancelledError` and the slot returns after a late thread failure;
   - a job still queued when the timeout fires is skipped.
   Tests that need a small pool call `set_default_executor` with a 1-worker pool, and monkeypatch the module semaphore with their own.
9. Run the checks from the backend directory with the project venv:
   - `"$PY" -m ruff check app/service/asset/xlsx_snapshot.py "$F"`
   - `"$PY" -m pytest "$F" -q -o log_cli=false --no-header -p no:cacheprovider`
   Repeat the full file 3 times and the timeout tests 5 times to catch flakiness.
10. Mutation-check the tests. Apply each mutant temporarily and expect at least one failure: release the slot on timeout, go back to a dedicated pool, swallow cancel, skip retrieving the late exception, do not skip queued work. Restore the file after each.
11. Add one line to the backend rules file (here `backend/AGENTS.md`, section on concurrency and lifecycle): do not add thread or process pools in the API process, reuse the default pool, and limit memory-heavy work with `asyncio.Semaphore`; release slots only when the thread ends.

## Pitfalls

- Freeing the slot in the timeout branch looks fine in a single-request test but lets slow files stack up more than N live threads. The test must assert the slot is still held right after the timeout.
- A shared module semaphore leaks state between tests. After the full file runs, probe that the semaphore value is back to `MAX_CONCURRENT_PARSES` (probe printed `[slot-probe] remaining=2 expected=2`).
- Tests that install a 1-worker default executor can poison later tests if the loop is shared. Check the loop scope: with pytest-asyncio 1.3.0 `asyncio_default_test_loop_scope` defaults to `function`, and the session-scoped `event_loop` fixture in `backend/tests/conftest.py` is no longer used by the plugin. Run the 1-worker test first, then a test that needs 2 default-pool threads, in one pytest call.
- Ruff `EM101` rejects `raise Err("literal")` in test helpers. Assign the message to a variable first.
- A repo-level `.gitignore` rule such as `tests/` can hide the new test file: `git status --short` shows nothing for it. Check with `git status --short --ignored -- <test path>` and add it with `git add -f <path>` only if the user wants it in the change.
- A CI xdist run was not reproducible locally (`pytest-xdist not installed`). Say so in the report instead of claiming CI parity.

## Verification

The full test file passes (44 passed in this repo), the timeout tests pass 5 times in a row, every mutant from step 10 makes at least one test fail, and `git diff --check` exits 0.
