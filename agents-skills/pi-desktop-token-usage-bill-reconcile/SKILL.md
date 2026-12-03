---
name: pi-desktop-token-usage-bill-reconcile
description: Use when a model usage bill must be reconciled against local PI-Desktop token data.
tags: ["pi-desktop", "tokens", "billing", "sqlite", "自习"]
---

# 用本机数据核对模型用量账单

把用户贴来的「模型 / 费用 / 输入 / 输出 / 请求数」账单行与本机 PI-Desktop 的 token 记录对齐：先确认统计窗口，再拉 `pi.sqlite` 与 `pi.token-insights` 的分项，最后用工信部式的单价反推判断这张表是**口径不同**还是**单价配错**。它不替你查网关后台、不改 `api.json` 里的模型倍率，也不把本机估算的成本当成真实账单。

## 何时使用

- 触发语：「分析一下我 11 月模型的用量」「为什么 opus 比 sonnet 还贵」「这张表对不对」「检查一下是不是真的」。
- 用户贴来若干行 `<model> <cost> <input> <output> [cacheRead] [cacheWrite] <requests>` 并要求解释。
- Don't use for：只想看用量排行（直接调 `token_usage_summary` 即可）、要改模型倍率或 provider 配置、要统计某个具体会话的成本。

## 工作流程

1. **先钉住「今天」和窗口，别信口头的「11 月」。** `date +%Y-%m-%d` 打印 `2026-11-02`，本机 11 月只有 2 个活跃日、3.46 亿 tokens；用户表里 sonnet 581 / opus 277 次请求不可能是 11 月至今的本机数据。这一步决定后面是「分析数字」还是「找数据源」，先做完再往下走。
2. **拉本机汇总。** 先用 ToolSearch 激活 `plugin_pi_token_insights_token_usage_summary`，再调用：`{"groupBy":"model","since":"2026-11-01","limit":25}` 看当月，`{"groupBy":"model","since":"30d","limit":25}` 看滚动 30 天。读 `totals.cacheRead`、`totals.input`、`ranking[].total` 和 `text` 里的 `Window:` 行。`since` 接受 `YYYY-MM-DD` 与 `30d` 两种写法，`groupBy` 用 `model` / `day`。
3. **要按 turn / 按请求粒度就用 sqlite。**
   `sqlite3 ~/.pi-desktop/pi.sqlite "select model_id, count(*), sum(input_tokens), sum(output_tokens) from turns where started_at >= strftime('%s','2026-11-01') group by model_id order by 4 desc;"`
   `turns.started_at` 是 epoch 秒，必须 `strftime('%s', ...)` 转换；`turns` 的相关列是 `provider_id`、`model_id`、`input_tokens`、`output_tokens`、`usage_json`、`started_at`、`ended_at`。
4. **确认本机到底有没有钱。**
   `sqlite3 ~/.pi-desktop/pi.sqlite "select usage_json from turns where usage_json is not null and usage_json != '' and model_id like '%opus%' order by started_at desc limit 2;"`
   实测结构是 `{"aggregation":"aggregate","costStatus":"unknown","inputTokens":..,"outputTokens":..,"reasoningTokens":0,"totalTokens":..,"operations":[..]}`——**没有 cost 字段、没有 cacheRead/cacheWrite**，`costStatus` 恒为 `unknown`。所以本机给不出金额，任何金额都要标明是「按单价估算」。
5. **需要 cache 分项时读 `pi.token-insights` 的落盘事实表**：`~/.pi-desktop/plugins/data/pi.token-insights/settings.json` → `usageFacts`。`usageFacts.columns` 是 `['day','hour','source','model','provider','session','messages','input','output','cacheRead','cacheWrite','reasoning','total']`，`usageFacts.buckets` 是 5276 个**13 元素索引数组**，分别指向 `days` / `hour` / `sources` / `models` / `providers` / `sessions`。按索引聚合，不要去正则解析预渲染的 `text`。
6. **用输入输出 1:5 反推账单单价，判断表是否自洽。** Claude 系标准价结构是 input:output = 1:5。对每一行解两个未知数：`cost = input_M × p_in + output_M × p_out`，`p_out = 5 × p_in`。
   - sonnet 行 `174.26 / 86,751,769 / 271,218 / 581`：每请求输入 149.3K，解得 `p_in ≈ 1.978`、`p_out ≈ 9.89`，回算 `86.75×1.978 + 0.271×9.89 = 174.3` ≈ 174.26，**自洽**。
   - opus 行 `66.25 / 97,713,251 / 173,719 / 277`：每请求输入 352.8K，解得 `p_in ≈ 0.672`，只有 sonnet 的约 1/3；按「opus 应是 sonnet 的 5 倍」这行应为 **约 975**，账单只记 66.25。
   结论必须落成一句话：**不是 opus 便宜，是这行的单价被低估（或走了未计入的折扣/免费池）**，并给出应有的量级。
7. **把 cacheRead 占比算出来，这才是贵的原因。** 同一模型窗口内 `cacheRead / (input + cacheRead)`。实测 Claude 两行在 oneapi 上全期 `cacheRead = 0`（Opus 5.5 8,210 turns、input 1,720,348,063、cacheRead 0；Sonnet 5.5 3,071 turns、723,872,591、cacheRead 0），而同期 `DeepSeek-V4.1-Flash-baidu-oneapi` 22,252 turns、cacheRead 3,469,999,104、占比 96.6%。同一批上下文，一类按缓存价、一类按全价重算。
8. **无法对齐时直接问口径，不要硬凑。** 若本机每请求输入量与表里差 1.5 倍以上（本次 opus 209.5K vs 表里 352.8K），说明表来自网关后台或其它面板，报告里要明确问「这张表从哪个页面导的」以及「两列 `0 0` 是 cache_write/cache_read 还是别的字段」，因为「缓存没进费用」和「单价配错」的修法完全不同。

## 陷阱

- **「11 月」不等于整月。** 本次 `date` 是 2026-11-02，本机 `activeDays` 只有 2。看到 581/277 这种请求量先去核对窗口，否则会花好几个 turn 在 `pi.sqlite` 里找一个根本不在本机的月报。
- **本机没有金额，`costStatus` 永远是 `unknown`。** 把估算值说成「你的账单」是硬错误；每次给钱都要写「按 X 单价估算」。
- **`token_usage_summary` 的 `text` 是给人看的摘要，`ranking` 只有 `total`，丢了 cacheRead。** 要说缓存结构必须去 `usageFacts.buckets`，或者用 sqlite 单独取列。
- **`buckets` 是索引编码，不是字典列表。** 直接 `json.dumps(b[:2])` 会打印 `[[0, 19, 2, 29, 9, 734, 1, 11252, 17, 7424, 0, 0, 11269], ...]`——第 0 位是 `days` 的下标（`174` = `2026-11-01`），不是日期字符串。按位置对齐 `columns` 再聚合。
- **`turns.input_tokens` 的和不能当账单输入。** 本机按每 turn 全量输入计（Opus 1.72B / 8,210 turns = 209.5K per turn），账单按每请求计（97.7M / 277 = 352.8K）。两套口径并列陈述，不要试图让它们相等。
- **模型名三方不一致。** 账单用 `claude-opus-5-5` / `claude-sonnet-5.5`，本机显示名是 `Opus 5.5-baidu-oneapi` / `Claude Sonnet 5.5-baidu-oneapi`，且 `Opus 5.5 尝鲜-baidu-oneapi` 是**独立一行**（2026-09 有 695 turns / input 207,496,454）。匹配时大小写与连字符都要放宽，别把尝鲜行并进正式行。
- **`cc.mcii.session-usage/settings.json` 不是账本。** 它只有 `lastReport`（单个会话的 `byModel`、`hitRate`），拿来算月度用量会严重低估。
- **`icode-cli`-式的「先动手再想」在这里会浪费一整轮。** 本次先查了 `pragma table_info(messages)`（`messages` 表只有 `text`/`role`，没有 token）才转向 `turns`；直接看 `turns` 与 `pi.token-insights` 两个源即可。
- **别把「Claude 不缓存」当成模型事实。** 0% cacheRead 是 oneapi 网关这一侧的表现（同网关 DeepSeek 有 96.6%），报告里要写明这是链路/口径问题，而不是模型能力结论。

## 验证

- `buckets` 聚合出的窗口 `input + cacheRead` 与同一窗口工具返回的 `totals.input + totals.cacheRead` 对得上（本次 2026-11-01→02：`289,088,918` + `55,264,640`，与打印的 `in 289.09M, cache read 55.25M` 一致）。
- 每个数字都能指到出处：`turns`（sqlite 表名 + 列名）或 `usageFacts.columns[i]`（settings.json 路径），并附窗口起止日。
- 结论句必须同时含「口径」与「单价」两个判断：本次为「sonnet 行自洽、opus 行单价仅 sonnet 的 1/3、应为约 975 而记 66.25」，且明确说明本机 `cacheRead=0` 使 Claude 全价重算。
