---
name: dodo-adb-lakehouse-compaction-drain-audit
description: Use when asked whether dodo-adb lakehouse compaction is really shrinking file count or only keeping pace.
tags: ["dodo-adb", "lakehouse", "metrics", "自习"]
---

# dodo-adb Lakehouse Compaction Drain Audit

Reads the maintenance-role Prometheus endpoint of the dodo-adb lakehouse, converts the compaction counters into per-round averages, and decides whether compaction is actually reducing the partition file count or merely matching the ingest write rate. It also lists the effective compaction limits from code so an "increase the input cap" proposal can be judged. It does NOT measure ingest WAL backlog or headroom — for that use `dodo-adb-ingest-wal-headroom` — and it does not change config or restart anything.

## When to Use

- Trigger phrases: "compaction 是不是没在降文件数", "file_count 为什么不动", "compaction 跟得上吗", "要不要把 compaction 输入上限调大", or a claim in an existing analysis doc that file_count is "缓慢下降".
- A headroom/backlog answer already exists and someone asks the follow-up: is the maintenance role healthy, or is it the bottleneck?
- Don't use for: WAL depth / backpressure / batch-rate headroom (`dodo-adb-ingest-wal-headroom`), or for actually editing `config.lakehouse.cnap.template.env`.

## Procedure

1. Sample the maintenance metrics twice (the counters are process-lifetime cumulative, so one sample can only give averages, not a rate):

   `curl -s -m 5 http://10.11.156.250:8801/metrics | grep -vE '^#|_bucket' | grep -E 'compaction_(input_files|output_files|commit_latency_ms)_(count|sum|last|max)|compaction_backlog_age|actionable'`

   Ingest (WAL) metrics live on a different port, `8501`: `curl -s -m 5 http://10.11.156.250:8501/metrics`. Use a 128 s gap between the two ingest samples; that was the interval used in the original headroom analysis.
2. Metric names are `dodoadb_` prefixed and carry `{role="maintenance"}`:
   - `dodoadb_lakehouse_compaction_actionable_backlog` — partitions currently eligible for a round.
   - `dodoadb_lakehouse_compaction_backlog_age_us` — age of the oldest actionable partition, in microseconds (`4.12e+07` ≈ 41 s, i.e. fine).
   - `dodoadb_lakehouse_compaction_commit_latency_ms_{count,sum,last,max}`.
   - `dodoadb_lakehouse_compaction_input_files_{count,sum,last,max}` and `dodoadb_lakehouse_compaction_output_files_{count,sum,last,max}`.
3. Compute the per-round shape before drawing any conclusion:
   - rounds = `input_files_count` (one increment per round).
   - avg inputs per round = `input_files_sum / input_files_count`.
   - avg commit seconds = `commit_latency_ms_sum / commit_latency_ms_count / 1000`.
   - outputs per round = `output_files_sum / input_files_count`. A value of exactly 1 means every round rewrites to a single file, which is the intended steady state — it is not evidence of progress.
4. Compare `output_files_last` against `max` and `last` against `count`: if `max` is far above the average (e.g. max 128 inputs vs average 14.9), the configured cap is rarely the binding constraint, so raising the cap only helps the few partitions that exceed it. Say that explicitly instead of recommending a cap increase unconditionally.
5. Decide "keeping pace" vs "draining" with the maintenance `file_count` gauge across two samples a day or more apart, not from a single counter delta. A flat value (observed: 216,352 → 216,357 over ~2 days while `input_files_sum` reached 255,206) means compaction is keeping pace and NOT reducing file count. Write that as the finding; do not repeat an older doc's "slowly declining".
6. Read the effective limits from code rather than from the template (most are commented out in `dodo-adb/config/config.lakehouse.cnap.template.env`, and `DODOADB_LAKE_ENABLE_COMPACTION_EXECUTION=false` is a template default that does not mean the live role is off):
   - `dodo-adb/internal/lake/maintenance/coordinator.go` `limits()` defaults: `SmallFileBytes = 32 * 1024 * 1024`, `MinInputFiles = 32`, `MinInputBytes = 512 * 1024 * 1024`, `MaxInputFiles = 128`, `MaxInputBytes = 1024 * 1024 * 1024` (hard-clamped to 1 GiB).
   - `const maxCompactionInputFiles = 4096` in the same file — the highest legal `MaxInputFiles`, and the number an older doc may have recommended. A live `input_files_max` of 128 proves the raise was never applied.
   - `dodo-adb/internal/lake/runtime/loader.go`: `CompactionTargetBytes: 128 * 1024 * 1024`, `CompactionSmallFileBytes: 32 * 1024 * 1024`, `CompactionMinInputFiles: 32`, `CompactionMaxInputFiles: 128`.
   - Eligibility gate, `dodo-adb/internal/lake/maintenance/compaction.go:143`: `normalEligible := len(inputs) >= limits.MinInputFiles || totalBytes >= limits.MinInputBytes` — a partition with <32 files but >512 MiB total still qualifies.
7. If asked "will new instrumentation cause backlog again", answer at batch granularity, not record granularity: the ingest drain ceiling is set by batches per commit, so
   - same collector + same publishable key + same table → only more records per batch → safe;
   - a new table or a second reporting client → batches of different tables interleave in the WAL, and `flushRunEnd` in `dodo-adb/internal/lake/ingest/flush.go:127` truncates the merge run at the table switch, so each commit may coalesce only 1–2 batches and the ceiling drops several-fold. Flag this as the risky option.
8. Report per-commit coalescing as evidence, not theory: batches per commit = accepted batches / `commit_latency_ms_count` delta over the sample window (observed 16 in a 128 s window, 12.3 process-lifetime). Compare with `maxFlushRunSize=32`; being well under 32 means a "merge 32 → 128 batches" proposal has no headroom to exploit until traffic saturates.

## Pitfalls

- `output_files_sum == input_files_count` (1 output per round) reads like perfect compaction but says nothing about total file count — always pair it with the `file_count` gauge over days.
- The maintenance endpoint is `8801`, the ingest endpoint is `8501`. Hitting 8801 and grepping for `wal_depth` returns nothing and looks like the feature is gone.
- `DODOADB_LAKE_ENABLE_COMPACTION_EXECUTION=false` in the config template is not proof the live role is idle; the `{role="maintenance"}` counters incrementing (17,179 rounds) is the proof it is running.
- `backlog_age_us` is microseconds. `4.12e+07` is ~41 s, healthy; reading it as milliseconds makes a healthy role look hours behind.
- Averages hide the binding limit: `input_files_max 128` with `input_files_sum / count ≈ 14.9` means the cap binds on few partitions. Do not claim the 4096 recommendation "did not work" without first checking the per-partition file-count distribution (that query was left unverified).
- Commit cost dominates the ceiling: `commit_latency_ms_max` observed at ~19,042 ms against a ~5,930 ms last sample and ~8,250 ms average. A single `last` value is noisy; quote the average and the max together.
- A flat `file_count` can mean most files are never eligible, not only that compaction keeps pace. Read `dodoadb_lakehouse_compaction_eligible_files`, `dodoadb_lakehouse_compaction_eligible_bytes`, `dodoadb_lakehouse_compaction_active_bytes` and `dodoadb_lakehouse_compaction_pressure` from 8801 next to `file_count`. Observed: `file_count` 216381, `eligible_files` 85, `active_bytes` 1.126720872e+09 (about 5 KB per file), `pressure` 1, `candidates` 1. The cause is in code: `dodo-adb/internal/lake/maintenance/compaction.go:83` is `if entry.SchemaID != snapshot.SchemaID || entry.PartitionSpecID != snapshot.PartitionSpecID { continue }`, so files written under an older schema or partition spec version are skipped permanently. `compactionGroupKey` (line 542) already includes SchemaID, so grouping is not the blocker. Report it as: only files of the current schema are compacted, which explains why `input_files_max` stays at 128 and a MaxInputFiles raise does not shrink `file_count`.
- Before proposing a fix for old-schema files, `grep` for `SchemaID` in `compaction.go` and note that `CompactionPlan.SchemaID` is taken from the snapshot (line 155) and reused in the rewrite path (lines 248, 461, 732, 748). A fix has to carry the group's own schema through plan, rewrite and validation. Present it as a development task with tests, not a config change.
- `DodoADB` pressure mode: `defaultPressureFileCount = 192` in `coordinator.go:19`. `compaction_pressure` = 1 only means active files exceeded that threshold; it lets groups of at least 2 files compact but does not lift the schema filter.
- `compaction_failed`, `compaction_conflicted` and `lease_lost` are cumulative. Quote deltas over the sampling window (observed conflicted 295 and failed 5 unchanged over 150 s, `lease_lost` 2). The compaction lease TTL is 2 min (`CompactionLeaseTTL` in `internal/lake/runtime/loader.go`), and one round took about 20 s of `rewrite_latency_ms_last` with about 61 input files on average.
- Do not present drain-ceiling numbers as measured throughput. The 95–135 batches/min figure is an estimate derived from coalescing × per-commit cost; the mean per-batch prepare cost has no metric, so it is still borrowed from the earlier analysis.

## Verification

Re-run the step 1 command: `input_files_count` and `commit_latency_ms_count` must both be monotonically increasing with `output_files_sum / input_files_count == 1`, and the reported conclusion must quote the maintenance `file_count` gauge from two samples at least 24 h apart (e.g. 216,352 → 216,357) to justify "keeping pace" rather than "draining".
