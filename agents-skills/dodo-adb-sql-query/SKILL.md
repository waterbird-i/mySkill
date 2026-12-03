---
name: dodo-adb-sql-query
description: 查询 dodoADB Dashboard SQL（10.11.156.250:8901/sql），默认表 frontend_events_new，用于查埋点/事件数据。时间范围、行数、超时由用户选择，query 转成一条 SELECT。
---

# dodoADB SQL 查询

## When to Use

用户要查询 dodoADB Dashboard（`http://10.11.156.250:8901/sql`）的数据，默认表 `frontend_events_new`。
典型触发：查埋点事件量、按 event_name / page / feature 聚合、查看 app_version 分布、抓错误事件样本；新版本发布后验证登录打点（`login_*`）和各端板块 PV/UV（`page_viewed`）是否生效。

## 前置事实（已实测）

- 该页面是 Next.js 前端，实际走 JSON API：`POST /v1/queries` → 轮询 `GET /v1/queries/{id}` → `GET /v1/queries/{id}/results`。
- 鉴权：先 `POST /v1/dashboard/session`（body `{"password": "..."}`，必须带 `Origin` 和 `X-DodoADB-CSRF: 1`），
  拿到 `dodoadb_session` cookie（HTTP 部署下无 `__Host-` 前缀）后，所有后续请求复用该 cookie。
  写操作（POST）一律要 `Origin: <base>` + `X-DodoADB-CSRF: 1`，否则 403。
- 只接受 **SELECT**；DDL/DML 返回 `bad_request: only SELECT is supported`。
- 时间范围是**强制**的，服务端硬上限 31 天；超过返回 `query_limit: time_range exceeds limit`。
- `max_rows` 有效上限 1000（前端下拉就是 100/500/1000）；`timeout_ms` 前端给 30s/2m/5m，服务端 `max_timeout` 5m。
- 可查的表只有三张：`backend_query_attempts`、`backend_query_summary`、`frontend_events_new`。
- **`backend_query_summary` / `backend_query_attempts` 实际查不动。** 任意 `SELECT` 返回 `ERROR unavailable: query planning failed`，`details: {"reason": "query_planning_unavailable"}`——注意不是 `query_limit`，别去缩小时间范围、降低行数或调大超时重试。正确做法是先 `grep` backend 代码确认这两张表有没有写入方（本次 `backend/app/metrics` 下没有写入 `backend_query_summary` 的代码，当前快照为空）；没有数据源就结论写成「该表无可用数据」，改用 MySQL 业务表（如 `task_output_files`）或 `frontend_events_new` 取数，并说明两家数据需在离线按 id 关联，dodo-adb 不能 JOIN MySQL。
- `frontend_events_new` 字段：`event_name`、`user_hash`、`session_id`、`page`、`feature`、`duration_ms`、
  `success`、`query_id`、`app_version`、`props`（json）、`platform`、`os`、`os_version`、`arch`、`browser`、`browser_version`。分区时间字段 `_event_time_us`（按天）。
  用 `--describe` 实测确认：表里**没有** `task_id` 列。要按任务聚合埋点只能先按 `query_id` 分组，再到 MySQL 用 `query_id → task_id` 映射；没有 queryId 的入口（如部分分享页）会漏算，报告里要写明。

## 前端点位清单（查埋点前先读）

用户问「有没有某个埋点」「某个功能的 PV」「都埋了哪些点」时，先确定点位名和口径，再写 SQL：

1. **在 dodo 仓库内**：读 `frontend/src/utils/instrument/catalog.ts`。这是前端实际会上传的点位的唯一登记表：
   - `FEATURE_CATALOG`：`event_name='feature_used'` 下逐个放行的 `feature`，每条有 `meaning`（含义与统计口径）、
     `trigger`（调用位置，路径相对 `frontend/src`）、`props`（props 字段含义）。
   - `FEATURE_FAMILY_CATALOG`：按前缀整族放行的 feature（如 `quote_`、`login_`），`members` 列出全部成员。
   - `EVENT_CATALOG`：`feature_used` 之外放行的 `event_name`（`page_viewed`、`device_snapshot`）。
     `page_viewed` 只覆盖 `frontend/src/utils/instrument/pageViewSections.ts` 登记的路由，`page` 列存路由模板。
   - 不在登记表里的点位当前前端不会上传。反过来，表里偶尔出现登记表没有的点（如 `error_occurred`、`web_vitals`），
     来自未升级的旧版客户端，量很小，不代表当前代码在上报。
   - 登记表里有、但表里查不到的点，多半是刚上线、线上还没发版，先看 `git log` 确认点位合入时间。
     同理，回答「有没有某个埋点」时，登记表只代表当前代码有，线上是否已在上报以数据为准。
   - 用户用中文页面名（如「技能广场」）问 `page_viewed` 时，先在 `pageViewSections.ts` 里找对应路由，
     对不上或可能有多个（列表页 / 详情页）就先和用户确认。
2. **不在 dodo 仓库内**（读不到前端代码）：用数据反查实际入库的点位，再请用户确认含义：
   `SELECT event_name, feature, count(*) AS n FROM frontend_events_new GROUP BY event_name, feature ORDER BY n DESC LIMIT 100`。
   这只能看到时间窗口内真正触发过的点，看不出触发位置和口径。

把点位映射到 SQL 时，以 `meaning` 写明的口径为准向用户说明结果（例如「点击保存即计，不代表保存成功」）。

## Procedure（工作流程）

### 1. 先定三个选项，问用户

除用户已明确指定，否则用 asktool 让用户选（括号内为默认）：

- 时间范围：`1h` / `6h` / `24h`（默认）/ `today` / `7d` / `14d` / `30d`
- 结果行数：`100`（默认）/ `500` / `1000`
- 超时：`30s`（默认）/ `2m` / `5m`

用户一次说清的部分不要再问，只补没说的。

### 2. 把用户的 query 转成一条 SELECT

- 指标类 → 聚合：`SELECT event_name, count(*) AS n FROM frontend_events_new GROUP BY event_name ORDER BY n DESC LIMIT 10`
- 明细类 → 投影 + 过滤：`SELECT event_name, page, duration_ms FROM frontend_events_new WHERE event_name = 'error_occurred' ORDER BY duration_ms DESC LIMIT 20`
- 明细查询也要带 `LIMIT`，且不超过用户选的行数。
- 不要写多表 JOIN、CTE、窗口函数的复杂形态——服务端部分支持但会落到单 worker 限制路径，容易 `query_limit`。
- 时间过滤交给 `--range`，不要在 SQL 里写时间条件；`_event_time_us` 由服务端按 time_range 剪枝。

### 3. 执行

```bash
python3 ~/.agents/skills/dodo-adb-sql-query/scripts/dodo_sql.py \
  --range 24h --rows 100 --timeout 30s \
  --sql "SELECT event_name, count(*) AS n FROM frontend_events_new GROUP BY event_name ORDER BY n DESC LIMIT 10"
```

其他开关：`--table`（默认 `frontend_events_new`）、`--json`（打印原始 JSON）、
`--base-url`（默认 `http://10.11.156.250:8901`）。

凭据不随本 skill 分发。运行前需配置 Dashboard 密码，二选一：

- 环境变量：`export DODOADB_DASHBOARD_PASSWORD=<密码>`
- 本地凭据文件：`~/.config/dodo-adb/credentials.json`，内容 `{"password": "<密码>"}`

两者都没有时脚本会以 `ERROR unauthorized` 退出并提示。表结构不确定时，加 `--describe`：

```bash
python3 ~/.agents/skills/dodo-adb-sql-query/scripts/dodo_sql.py --describe --table frontend_events_new
```

### 4. 报告结果

- 贴表格或聚合结果，并说明：表名、时间范围、行数上限、耗时、query_id。
- 报错时按 `error.code` 处理：
  - `query_limit` → 缩小时间范围或降低行数后重试，并说明撞到哪个边界。
  - `bad_request` → SQL 不合法（多半不是 SELECT，或用了不支持的语法），改写后重试。
  - `timed_out` → 换更大超时或收窄范围。

## Pitfalls（陷阱）

- **不要用 curl 手写整条链路**：登录要带 Origin+CSRF，还要轮询；直接调脚本。
- **`Origin` 必须与访问地址完全一致**（`http://10.11.156.250:8901`）。少了它登录 403。
- **HTTP 部署下 cookie 名是 `dodoadb_session`，不是 `__Host-dodoadb_session`**，别照抄 openapi 文档。
- **别在 SQL 里写时间过滤**：服务端 time_range 才是剪枝依据。
- **`props` 是 json 类型**，整列投影可能很宽；不确定服务端支持的访问方式就别取。
- **GROUP BY 只支持裸列**：`CAST(...)`、整除分桶等表达式会报 `complex GROUP BY is not supported`。
  要按天拆分时，若明细不超过 1000 行，`SELECT _event_time_us, user_hash ... LIMIT 1000` 拉明细后在本地按日期分组；
  否则按天逐段查（脚本只有预设 `--range`，自定义起止需直接调 `DashboardClient.run` 传 `start_us` / `end_us`）。
- **不带聚合的 SELECT 必须写 `LIMIT`**，否则报 `query_limit: raw select requires LIMIT`。
- 结果可能是外部工件（`result` 字段而非 `rows`）；脚本会提示，需收窄查询使其内联返回。
- **`--rows` 只接受 100/500/1000**：传 10 会报 `dodo_sql.py: error: argument --rows: invalid choice: 10 (choose from 100, 500, 1000)`。要少量行，用 SQL 里的 `LIMIT`。
- **按 `feature` 过滤查某个点位时，若输出 `Result is an external artifact (not inline rows): n/a` 和 `Narrow the query so it returns inline rows.`，不要当成「数据太多」而一味缩小范围或加大超时。** 实测 24h、7d、`--timeout 2m` 均如此，而这些点位后来确认为 0 条。改查全量分布：`SELECT feature, count(*) AS n FROM frontend_events_new WHERE event_name = 'feature_used' GROUP BY feature ORDER BY n DESC LIMIT 100`，在返回的行里确认目标 feature 是否存在。该写法在 1h、24h、7d 窗口均内联返回。
- **「某点位没数据」先排除整端缺失。** 先跑 `SELECT platform, count(*) AS n, count(DISTINCT user_hash) AS uv FROM frontend_events_new GROUP BY platform ORDER BY n DESC LIMIT 20` 和 `SELECT app_version, count(*) AS n FROM frontend_events_new GROUP BY app_version ORDER BY n DESC LIMIT 50`（30d 窗口约 10s）。若目标端（如 `electron`）整体 0 行，结论是该端整体没有数据到达，而不是单个点位失效。报告里写「代码已在发版提交内，库里 0 条」，并给出可验证的下一步（例如在目标客户端触发一次，5 分钟内再查），不要凭推测断言原因。
- **低频事件别只看 1h。** 登录类点位 1h 内无数据不能说明未上线，用 24h 和 7d 对照。若 1h、6h、24h 的 `page_viewed` 总数完全相同（本次都是 74），说明该点位刚开始上报，不是稳定流量。
- **`props` 字段可以在 WHERE 里用 `json_extract_string` 过滤，只是不能分组。** 实测 7d 窗口 `SELECT count(*) AS n FROM frontend_events_new WHERE feature = 'quote_bar_shown' AND json_extract_string(props, '$.source_kind') = 'artifact' LIMIT 100` 正常返回 `n = 11640`（在 bash 双引号里写成 `'\$.source_kind'`）。需要按 props 维度对比时，每个取值各写一条 WHERE 查询，不要尝试一条 GROUP BY。只有顶层列（如 `platform`、`feature`、`app_version`）能分组。该工作区也可能没有 `frontend/src/utils/instrument/catalog.ts`（`ls` 返回 `no catalog.ts`），这时改读 `events.ts` 的 `ENABLED_FEATURES` 与 `ENABLED_FEATURE_PREFIXES` 确认放行的点位。
- **不能对 `props` 用 `json_extract_string` 做分组。** `SELECT platform, json_extract_string(props, '$.section') AS section, count(*) ... GROUP BY platform, section` 返回 `bad_request: aggregate json_extract_string is not supported`（HTTP 400）。板块 PV/UV 改按 `page`（不带 id 的路由模板）分组：`SELECT platform, page, count(*) AS pv, count(DISTINCT user_hash) AS uv FROM frontend_events_new WHERE event_name = 'page_viewed' GROUP BY platform, page ORDER BY platform, pv DESC LIMIT 100`，再用 `frontend/src/utils/instrument/pageViewSections.ts` 的 `PAGE_VIEW_SECTIONS` 把 page 映射成板块名。要确认 `props.section` 本身写对了，只做明细抽样：`SELECT platform, page, props FROM frontend_events_new WHERE event_name = 'page_viewed' LIMIT 8`（样本形如 `{"section":"home"}`）。
- **验证「新版本打点是否生效」的固定顺序。** 先用 `read` / `grep` 读代码确认事件名和放行规则（`frontend/src/utils/instrument/catalog.ts` 与 `events.ts` 的 `ENABLED_FEATURES`、`ENABLED_FEATURE_PREFIXES`，登录类是 `feature_used` + `login_` 前缀，板块类是 `page_viewed`）。再依次查：1）24h 的 `SELECT platform, app_version, count(*) AS n, count(DISTINCT user_hash) AS uv FROM frontend_events_new GROUP BY platform, app_version ORDER BY n DESC LIMIT 40`，确认目标端和目标版本（如 electron / 0.1.28）有行；2）按 platform 的 `page_viewed` 分布；3）7d 的 `SELECT platform, app_version, feature, count(*) AS n, count(DISTINCT user_hash) AS uv FROM frontend_events_new WHERE event_name = 'feature_used' GROUP BY platform, app_version, feature ORDER BY n DESC LIMIT 100` 里找 `login_` 开头的 feature。30d 窗口的同类 feature 分组曾返回 `external artifact, not inline`，改用 7d。
- **登录类点位 0 条不等于失效。** `login_clicked` / `login_browser_failed` / `login_succeeded` / `login_callback_failed` / `login_network_retry` 只在点击登录、登录回调、网络错误页点重试时上报；已登录会话里切页面不会触发。结论写成「尚无真实登录行为触发」，下一步是在目标客户端退出再登录，约 5 分钟后重查 `login_*`；不要写成打点失效。
- **看到 `user_hash = 'unknown'` 要单独统计，不要直接算入 UV。** 用 `SELECT platform, count(*) AS n FROM frontend_events_new WHERE user_hash = 'unknown' GROUP BY platform LIMIT 20` 对比各端占比。某端全部事件都是 `unknown`（本次 electron 4 条）时，UV 无法统计，先报告现象和占比，原因（如 `setInstrumentUser` 未在事件 flush 前执行、`crypto.subtle` 不可用）未查实前不要断言。
- **Bash 调用提到 `~/.agents/skills` 路径时可能被拦截**，返回 `Do not Write/Edit/Bash into ~/.agents/skills. Create or patch skills only with skill_manage.`。不要重试同一路径。可用 `read` 读出 `scripts/dodo_sql.py`，在 `$PI_SCRATCH_DIR` 里用 `write` 写一个只含登录、提交、轮询、取结果的精简客户端（同一套 `POST /v1/dashboard/session` → `POST /v1/queries` → `GET /v1/queries/{id}` → `GET /v1/queries/{id}/results`，带 `Origin` 和 `X-DodoADB-CSRF: 1`，密码仍只从 `DODOADB_DASHBOARD_PASSWORD` 或 `~/.config/dodo-adb/credentials.json` 读取），再用 `bash` 在 scratch 目录执行。报告里说明用了精简客户端。
- **验证本地包/某次运行的打点（如 `user_hash` 是否还是 `unknown`）要按自己的 session 过滤，不要看全量。** 1h 窗口里几十个线上会话（没跑新代码）的 `user_hash` 全是 `unknown`，全量聚合会掩盖结果。先在目标页面读 `sessionStorage` 里的 `dodo_instrument_session_id`（代码在 `frontend/src/utils/instrument/events.ts` 的 `getSessionId`；经 CDP 的 Runtime.evaluate 读取），再查 `SELECT _event_time_us, event_name, feature, page, user_hash FROM frontend_events_new WHERE session_id = '<id>' LIMIT 100`。结果出现非 `unknown` 的哈希（本次 `3792cb1147`）即证明修复生效。上报有批量延迟：启动时的 `page_viewed` 约 60 s 内入库，随后用 `history.pushState` + `popstate` 模拟的切页在查询时仍未入库。只依据已入库的行下结论，并说明未入库的事件可能还在延迟里。
- **验证已发布的客户端版本是否真的上报 `user_hash`，先确认本机跑的就是那个版本，再等批量上报入库。** 版本号取两处：`defaults read /Applications/dodo.app/Contents/Info.plist CFBundleShortVersionString`，以及 `pgrep -fl dodo` 输出里渲染进程命令行的 `--app-version=0.1.29`。启动时间用 `ps -o lstart=,etime= -p <pid>`；`etime` 只有 30 秒时库里查不到是正常的上报延迟，等 60–90 秒再查（本次启动 20:35:55，20:35:58 入库首条）。
- **别信 `~/Library/Application Support/dodo/DevToolsActivePort`，它经常是上一次运行的残留。** 本次文件里是 `9334`，`curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9334/json/version` 返回 `000`。真实监听端口用 `lsof -nP -a -p <pid> -iTCP -sTCP:LISTEN` 查（本次 `19876` 返回 `426 Upgrade Required`、`64433` 对 GET 返回 `405`，都不是能直接读的 HTTP CDP）。拿不到 CDP 时直接走 SQL 验证，不要卡在调试端口上。
- **`lsof -p <pid> -iTCP` 不加 `-a` 会把 `-p` 和 `-i` 当成「或」关系**，输出里混进 mongod、adb、figma 等无关进程；必须写 `lsof -nP -a -p <pid> -iTCP -sTCP:LISTEN`。
- **`user_hash` 可以用 shasum 反查对应哪个用户名**：`printf '%s' liancong | shasum -a 256 | cut -c1-10` → `3792cb1147`（`zhangsan` → `82721d844c`）。报告里把「库里 N 条真实哈希」和「哈希等于当前登录用户」一起写出才算证明链路跑通，不要只贴一个非 `unknown` 的值。
- **「新版本打点带上用户信息」的收尾口径。** 先 `SELECT app_version, user_hash, count(*) AS n FROM frontend_events_new WHERE platform = 'electron' GROUP BY app_version, user_hash ORDER BY n DESC LIMIT 20` 看新旧版本对照（旧版本如 0.1.28 全 `unknown` 是修复前基线），再 `SELECT count(*) AS n_unknown FROM frontend_events_new WHERE platform = 'electron' AND app_version = '0.1.29' AND user_hash = 'unknown'`，`n_unknown = 0` 才算通过。样本只有本机会话时，报告必须写明「1 个用户、N 条事件，其他用户升级后未验证」，并给出后续复查的 SQL。
- 不要把密码写进对话正文、日志或本 skill 的任何文件。

## Verification（验证）

```bash
python3 ~/.agents/skills/dodo-adb-sql-query/scripts/dodo_sql.py --range 24h --rows 100 --timeout 30s \
  --sql "SELECT count(*) AS n FROM frontend_events_new"
```

预期：打印 `query_id`、`elapsed`、`snapshots`，表格中一行 `n` > 0，退出码 0。
再跑一条分组查询确认聚合路径可用。若返回 `ERROR unauthorized`，说明未配置密码或密码已轮换——
按上面「执行」一节配置 `DODOADB_DASHBOARD_PASSWORD` 或本地凭据文件后重试。
