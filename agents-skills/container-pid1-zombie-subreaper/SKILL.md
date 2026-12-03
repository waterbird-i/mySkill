---
name: container-pid1-zombie-subreaper
description: Use when a container's PID 1 leaks zombie processes from a spawned tool such as LibreOffice and pids quota runs out.
tags: ["自习"]
---

# Container PID 1 zombie leak: subreaper wrapper

Diagnoses zombie processes that pile up under a container's PID 1 (for example a Python/uvicorn main process that only waits on its own workers) because a spawned tool double-forks. Fixes it by launching the tool through a small wrapper that becomes a child subreaper and reaps what the tool leaves behind. It does NOT replace PID 1 with an init (tini, dumb-init), and it does NOT deploy or restart anything.

## When to Use

- Trigger phrases: "容器里僵尸进程越来越多", "Cannot fork", "pids 配额打满", "转换一阵子后开始报 could not load the source file", "PID 1 名下残留".
- Symptoms: a service that shells out to a tool (here LibreOffice, which starts gpgconf / gpg / gpgsm through gpgme) works after a restart and fails after hours. Failures are SourceLoadError / `LibreOffice could not load the source file` or `Cannot fork`, not bad input.
- Don't use for: leaks of live (non-zombie) processes caused by a missing timeout kill (use process-group kill), containers that already run a real init as PID 1, or non-Linux hosts (`PR_SET_CHILD_SUBREAPER` is Linux only).

## Procedure

1. Read the code that spawns the tool (`grep` for `subprocess.Popen`, `start_new_session`, `killpg`) and note who PID 1 is. If PID 1 is the app server, orphans adopted by it stay zombies forever.
2. Reproduce locally with the same base image as production, running the Python repro as PID 1, as a non-root user: `docker run --rm --platform linux/amd64 --user 4242:4242 -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD/doc-converter:/doc-converter:ro" <image> python3 <repro.py>`. Put the image name BEFORE the command; with arguments before it, docker says `Unable to find image 'python3:latest' locally`.
3. In the repro, after each real conversion, list processes whose ppid is 1 by reading `/proc/<pid>/stat` (split after the last `)`; fields are state, ppid) and count by (comm, state). `Z` is zombie. Measured: 5 zombies per conversion (gpgconf x3, gpg x1, gpgsm x1). Also repro a timeout path: each timed-out conversion left 1 `soffice.bin` zombie.
4. Confirm quota exhaustion by adding `--pids-limit 100` to the same `docker run`. Before the fix the 20th conversion failed with `SourceLoadError: LibreOffice could not load the source file` and 93 leftovers.
5. Add a stdlib-only wrapper script (`lo_reaper.py`) and run the tool as `[sys.executable, "-I", <abs path of wrapper>, *command]` only when `sys.platform.startswith("linux")`. The wrapper: calls `prctl(36, 1, 0, 0, 0)` (`PR_SET_CHILD_SUBREAPER`) via ctypes with explicit `argtypes` (five `c_int`/`c_ulong`, `restype=c_int`, because prctl is variadic); runs the command with `subprocess.Popen`; passes through the exit code (signal death becomes 128+signal); then loops over `/proc` children with ppid equal to its own pid, SIGKILLs the non-zombies and `os.waitpid(-1, os.WNOHANG)` until `ChildProcessError`, with a 3 s deadline.
6. Wrapper rules: handle SIGTERM by SIGKILLing the command, then still run the cleanup; wrap cleanup in `try/except Exception` so it can never change the command's exit code; write diagnostics as single stderr lines with a fixed prefix (`[lo_reaper] reaped: ...`, `warning: ...`, `spawn-failed: ...`) that the caller strips and logs.
7. On the caller side, on timeout send `os.kill(proc.pid, signal.SIGTERM)` to the wrapper, then `proc.communicate(timeout=<wrapper cleanup limit> + 2)` so the stderr pipe is drained. If it does not exit in time, fall back to `os.killpg(pgid, SIGKILL)` only while `proc.returncode is None`. Map a `spawn-failed` line to `OSError` so existing retry/busy handling still applies.
8. Test in a Linux container, not only on the host: `docker run --rm --platform linux/amd64 --user 4242:4242 -e HOME=/ -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD/doc-converter:/doc-converter:ro" <image> python3 -m pytest -q -p no:cacheprovider -W ignore::DeprecationWarning`. Expect 64 passed for this service. Run the process tests again as root and 3 times in a row to expose timing flakes.
9. Prove the tests detect the leak: set `converter._USE_REAPER = False` in a Linux run and check that the reap tests FAIL. Re-run the real-LibreOffice repro in reaper mode: PID 1 leftovers must be 0 per conversion and per timeout.
10. Report that prod is unverified until a sandbox run. Give the check: `ps -eo stat=,ppid=,comm= | awk '$2==1 && $1 ~ /^Z/' | wc -l` should stay 0, and the INFO log `lo_reaper reaped LibreOffice leftovers: 5 leftover process(es), 5 zombie, 0 alive: ...` should appear. Existing pods already hold zombies; a rolling restart clears them and does not depend on the code change.
11. When the user comes back with "又失败了" after the fix merged, check whether the running image actually contains it before re-diagnosing the code. `~/.icafe-cli/bin/icafe-cli devinfo card --space dododododoit --sequences 2494` returns `codeReview[]` (one entry per CR with `status` `MERGED` / `PASSED` / `WAITING`) and `releaseInfo[]` (last release: `versionId`, `releaseTime`, `status`). In the reference run the fix CR `123001369` was `MERGED` and `PASSED`, the only release was `1.0.1973.1` at `Oct 27, 2026 12:12:21 AM` with `status: SUCC`, and the failing deploy ran at 20:22 on a later build number — so that failure was not a new merge. Then look for a follow-up rollback commit: `4fe3cdf6` ("回退 doc-converter 基础镜像到 v1 并移除 tini 入口") moved the base image back to v1 and dropped the tini entry because the `python3.12-lo-v2` image was not ready, and the reaper commit message itself records that the previous tini guard "随基础镜像回退到 v1 已不在容器入口，泄漏于是复发". Merged code is not the deployed container: read `Dockerfile` / `Dockerfile.base` on `origin/master` and state which image and entrypoint prod actually runs.

## Pitfalls

- `Popen.terminate()` / `send_signal()` calls `poll()` first. If the wrapper already died (for example OOM-killed), `poll()` reaps it, `returncode` is no longer None, the `killpg` guard skips, and the adopted LibreOffice runs on. Use `os.kill(proc.pid, signal.SIGTERM)` guarded by `proc.returncode is None`. The regression test script `sleep 30 & echo $$ $! > file; kill -9 $PPID; wait` failed with `11 survived after lo_reaper died` when `terminate()` was restored.
- A failed first request such as `could not load the source file` can be pid quota exhaustion rather than a bad document. Check the zombie count before blaming the input.
- Zombies accumulate only under PID 1; a host-side check on macOS proves nothing. Docker Desktop amd64 emulation has a different kernel from production, so say the final proof comes from sandbox.
- Exact-string tests on the reap report depend on timing (`sleep 0.1` must become a zombie before the shell's final `sleep`). Use `sleep 2`, not `sleep 1`, and a 3 s timeout instead of 0.5 s for the wrapper-startup path.
- Without reading stderr while waiting for the wrapper to stop, the wrapper can block on a full pipe. Use `communicate`, not `wait`.
- `build` scripts that copy the directory (`cp -R doc-converter/*`) already ship the new wrapper; check this instead of assuming a Dockerfile edit.
- Do not commit local `backups/` output or deploy before the user confirms the card, the Gerrit push and the sandbox step.
- A pasted appspace deploy log that shows only `...成功` up to the truncation proves nothing. Here the paste ended at line 30 (`无需注入appspace-bot-ccr Docker-Registry Secret`) while the real cause sits in the `*.event.log` / `*.stdout.log` URLs printed in the header lines 3-7. Ask for those links instead of deriving a code cause from the build number and commit hash quoted at the top.
- A merged fix that keeps failing is usually not deployed, not wrong. Compare CR status with `releaseInfo` (Procedure step 11) before touching code, and say plainly which of the two you verified.

## Verification

- In the PID-1 repro, every conversion and every forced timeout prints `PID1名下残留=0`, and the `--pids-limit 100` run finishes 40 of 40 conversions.
- The reap and timeout tests pass in the Linux container and fail when `_USE_REAPER` is forced to False.
