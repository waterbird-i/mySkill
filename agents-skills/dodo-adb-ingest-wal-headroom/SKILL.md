---
name: dodo-adb-ingest-wal-headroom
description: Use when asked how much WAL headroom dodo-adb ingest has left or whether its backlog is growing.
tags: ["自习"]
---

# dodo-adb ingest WAL headroom

Reads live Prometheus metrics from the dodo-adb ingest role, computes inflow, drain rate and busy ratio, and compares them with the configured WAL limits. It gives an estimate of headroom. It does NOT change config, restart anything, or prove a hard maximum.

## When to Use

- Trigger phrases: "WAL 能承担多少", "还有多少到上限", "WAL 积压是不是又涨了", "ingest 排水够不够".
- Don't use for: event-data questions (use dodo-adb-sql-query), or deploy/compaction fixes.

## Procedure

1. Read the limits from code, not from memory: `grep` for `HARD_LIMIT|MAX_WAL_BYTES|BACKPRESSURE_WAL_DEPTH` in `dodo-adb/config/config.lakehouse.cnap.template.env` and `dodo-adb/cmd/lake_runtime_wiring.go`. Template values seen: `DODOADB_LAKE_BACKPRESSURE_WAL_DEPTH_HARD_LIMIT=40000`, `DODOADB_LAKE_MAX_WAL_BYTES=1610612736`, `DODOADB_LAKE_BACKPRESSURE_WAL_DEPTH=5000`, `DODOADB_LAKE_FLUSH_INTERVAL=15s`. Code default for the hard limit is 0 (disabled). Soft limit rejects only when the S3 `Head` probe fails (`s3_unhealthy_wal_depth`); the hard limit rejects on depth alone (`wal_depth_hard_limit`). In `lake_runtime_wiring.go`: `flushPassBatchLimit = 100`, `maxFlushPassesPerTick = 20`; in `internal/lake/ingest/flush.go`: `maxFlushRunSize = 32`.
2. Ports on `10.11.156.250`: 8501 ingest (single replica), 8601 query-worker, 8701 query-coordinator, 8801 maintenance. Per `docs/lakehouse/ingest-drain-bottleneck.md`, 8601 and 8701 sit behind an LB with several replicas, so group any delta by `process_start_time_seconds`.
3. Sample twice, 120 s apart, and diff: `curl -s -m 5 http://10.11.156.250:8501/metrics | grep -E 'dodoadb_lakehouse_(commit_latency_ms_(count|sum|max|last)|ingest_accepted|ingest_accepted_records|wal_depth|wal_bytes|oldest_uncommitted_wal_age_us|flush_failures|wal_capacity_rejections|ingest_backpressure|snapshot_visibility_us_(count|sum|last|max))|^process_start_time_seconds'`. Save each sample to a file under `$PI_SCRATCH_DIR`.
4. Compute: inflow = delta `ingest_accepted` / minutes; records per batch = `ingest_accepted_records` / `ingest_accepted`; batches per commit = delta accepted / delta `commit_latency_ms_count`; mean commit = delta `commit_latency_ms_sum` / delta count; uptime = now - `process_start_time_seconds`; busy ratio = `commit_latency_ms_sum` / (uptime in ms).
5. Estimate the drain ceiling as B / (commit_s + B x prepare_s) with B = 32. Prepare time per batch has no metric; bound it from the interval (commit period must fit in the 15 s tick) and report a range, not a point.
6. Time to fill = (hard limit - current depth) / net growth if drain stops; bytes limit = `MAX_WAL_BYTES` / (`wal_bytes` / `wal_depth`).
7. Check `file_count` and `compaction_succeeded` on 8801: commit time is dominated by manifest size, which follows file count.
8. Report current values, the estimated ceiling with its assumptions, and which limit would trigger first. State that live pod env vars were not checked unless you checked them.

## 提升排水上限的手段（代码层，按投入从小到大）

排水按「批数 / commit 次数 / 文件数」计费，跟记录条数关系不大；每批只有约 2.5 条记录是最大浪费。回答“还有没有提升空间”时按下面这张表给结论，并注明哪几条只是按线上指标推算、未实测。

| # | 手段 | 改哪里 | 预期效果 | 代价 |
|---|---|---|---|---|
| 1 | 调用方把批攒大（每批 2.5 条 → 10 条以上） | 前端 collector 及各后端调用方 | 流入批数降到 1/4 左右，等效上限翻 3–4 倍 | 要先去查已有前端改动是否真的上线、流量是否来自别的调用方 |
| 2 | 单次 commit 合并的批数 32 → 128/256 | `internal/lake/ingest/flush.go:79` 的 `maxFlushRunSize` | 一次约 8 s 的 manifest 读写摊到更多批；饱和上限约 100–130 → 150–220 批/min | 必须同时调大 `flushPassBatchLimit`（当前 100），否则每轮读不到那么多 WAL；单次 commit 失败重试代价变大 |
| 3 | run 内 prepare 并发化 | `flush.go:154` `flushRun` 里的 `for _, batch := range batches { f.prepareBatch(...) }` 目前串行 | 各批 PUT 互不依赖，并发 8 路时 prepare 时间约降到 1/8，与方案 2 叠加最好 | 要保住「毒批次只阻塞它后面的批」语义（`poisonBatchError` + `commitPreparedPrefix`），错误处理需重写 |
| 4 | 按表分组提交，不要求同一张表在 WAL 里物理连续 | `flush.go:127` `flushRunEnd`（同 tenant+table 才延长 run，`maxFlushRunSize` 封顶） | 多表交替写入时现在每次只提交 1 批，改后各表各自分组 | ack 只能推进到所有表都提交完的位置 |
| 5 | 一个 run 的多批合成一个 parquet 文件 | prepare / fragment 层 | 文件数增长降到 1/run，manifest 不再随批数膨胀 | fragment 与批次间的幂等、去重关系要重设计，改动大 |
| 6 | 增量 manifest（append 只追加引用） | catalog / commit / 读路径 / compaction | commit 成本从随文件数增长变为常数，消除“文件越多越慢”正反馈 | 要改格式契约，影响面最大，等真正逼近上限再立项 |

运维侧的等效手段：让 compaction 跑赢，把 `file_count` 压下来（本次约 21.6 万）。文件数降 → manifest 变小 → commit 变快 → 上限自然抬高。恢复期可调大 `DODOADB_LAKE_COMPACTION_MAX_INPUT_FILES`（如 4096）。

不要建议「多加几个 ingest 副本」提速：多副本写同一张热表要抢同一个 current 指针（CAS 竞争），失败方还留下孤儿 manifest；`siblingCommittedError` 去重只救重复批，吞吐不随副本数线性增长。

## 积压再次发生时的排查顺序

先分类，再动手，别直接调背压：

1. **流量涨了**：`ingest_accepted` 增速明显上去，而每次 commit 耗时（`commit_latency_ms_sum ÷ commit_latency_ms_count`）没变。→ 查是哪个调用方涨的，让它把批攒大（手段 1）。
2. **commit 变慢**：单次 commit 从约 8 s 涨到 10 s 以上，同时 `file_count` 在涨。→ compaction 没跟上，查 maintenance（8801）的 `compaction_succeeded` / `compaction_conflicted`，调大 compaction 输入上限。
3. **分组失效**：Δ`ingest_accepted` ÷ Δ`commit_latency_ms_count` 接近 1，说明多表交替写入、一次只提交 1 批。→ 手段 4，或让各表分别批量上报。
4. **出错了**：`flush_failures`、`s3_retry_exhausted` 在涨，或 `oldest_uncommitted_wal_age_us` 持续涨但 commit 次数不动。→ 毒批次或对象存储故障，查日志，不是性能问题。

止损只用硬背压 `DODOADB_LAKE_BACKPRESSURE_WAL_DEPTH_HARD_LIMIT`：到阈值直接返回 503，防止无限积压，但被拒数据只有客户端重试才不丢，不能当解决方案写进结论。

## Pitfalls

- 容量建议里把「按现有指标推算」写成结论会被当成实测。每条都要标出改动文件与行号、收益依据，并说明未做压测。
- 只调 `maxFlushRunSize` 而不动 `flushPassBatchLimit`，单轮仍读不到更多批，看似“改了没效果”。
- Unprefixed names such as `^(wal_depth|wal_bytes)` match nothing: only `process_start_time_seconds` came back. Metric names are `dodoadb_lakehouse_<name>{role="ingest"}`.
- A single `wal_depth` reading is not a backlog (it moved 9, 23, 24, 29 within minutes). Judge by `oldest_uncommitted_wal_age_us` and by depth after a full 15 s flush cycle.
- `file_count` and compaction metrics on 8501 are 0 because the role is ingest. Read them from 8801.
- Numbers in `ingest-drain-bottleneck.md` are dated snapshots (for example `file_count` 234,152). Quote them only as history.
- The ceiling assumes consecutive batches belong to one table (`flushRunEnd`). Alternating tables shrink the run and lower the ceiling.
- `s3_errors`, `s3_retry_attempts` and `s3_retry_exhausted` are not an object-store outage signal. `internal/lake/objectstore/retry.go:173-181` calls the observer for every failed attempt, and `cmd/lake_runtime.go:309-313` increments `s3_errors` each time, so non-transient results such as a NotFound existence check are counted too. Observed over a 180 s window: `s3_errors` +707 against +305 accepted batches (about 2 per batch). Judge object-store health from `flush_failures` and `oldest_uncommitted_wal_age_us`, and say the counter is not split by operation.
- Judge saturation from the window, not from one sample: over 180 s, `commit_latency_ms_sum` rose 154615 ms for 16 commits, so about 86% of the wall clock was inside commit before counting prepare time. Batches per commit was 305 / 16, about 19 (the 21.5 average was lifetime). A commit interval shorter than the 15 s tick means the loop is running consecutive passes, which is saturation, not idle headroom.
- Per-commit latency is bimodal (about 7 s versus 16-20 s in a 30-commit poll). A retry after the current pointer moved is a plausible cause, but there is no metric for it, so write it as a hypothesis and propose adding a retry counter.
- `snapshot_visibility_us_count` is incremented after the ack, while `commit_latency_ms_count` is incremented before it. A per-poll batch attribution therefore shows 0 then a doubled value; compare only totals over the window.
- When proposing `maxFlushRunSize` 32 to 128, also raise `flushPassBatchLimit` (100 in `cmd/lake_runtime_wiring.go:557`). `internal/lake/ingest/flush_group_commit_test.go:183-188` references the constant, so no assertion change is needed. First confirm commit `5c475b29` (receipt index near its cap, run ack failure) is deployed, since a larger run increases the batches per `AckThrough`.
- Low records per batch (about 2.5 seen) means the frontend batching change may not be active. Say so as an observation, not a cause.

## Verification

- Both samples contain `dodoadb_lakehouse_wal_depth{role="ingest"}` and `dodoadb_lakehouse_ingest_accepted{role="ingest"}`, and `process_start_time_seconds` is identical in both.
- The report states the sampling window and the identity inflow = commits x batches per commit + change in depth holds roughly.
