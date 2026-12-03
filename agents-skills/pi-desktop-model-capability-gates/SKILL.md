---
name: pi-desktop-model-capability-gates
description: Use when asked which PI-Desktop provider models can generate images, be AI-delegated, or search natively.
tags: ["pi-desktop", "electron", "asar", "sqlite", "model-config", "自习"]
---

# 判定 PI-Desktop 里某组模型能不能生图 / 被 AI 调度 / 原生联网搜索

这个问题不能靠设置页上的勾选框回答，也不能靠厂商文档：PI-Desktop 把模型存在 `~/.pi-desktop/pi.sqlite` 的 `providers` / `models` 表，把「哪种配置算合格」写死在打包后的 `app.asar` 里。本技能给出三份证据链——数据库现状、asar 里的判定函数、网关的真实回包——再据此回答「现在几个可用 / 怎么打开」。它**不**替用户改配置（勾选是用户在设置里点的），**不**验证上游厂商是否真的支持某能力（那要花额度发真实请求），也**不**用 `~/.pi/agent/models.json`（那是 pi agent 的配置，不是桌面端的）。

## When to Use

- 触发语：「我配置的模型里哪些能当生图模型」「哪些能被 AI 自动调度」「哪些支持原生联网搜索」「这些开关到底有没有用」。
- 现场特征：用户装了 `/Applications/PI-Desktop.app`；数据在 `~/.pi-desktop/pi.sqlite`；某个本地网关（本项目是 Codex Mixin，`http://127.0.0.1:8787/v1`）作为 oneapi 服务的 baseUrl。
- Don't use for：真正调用付费接口证明上游能力；替用户改模型设置；判定 dodo 之类服务端灰度（见 `dodo-deployed-feature-gate-triage`）。

## 工作流程

1. 先确认配置在 SQLite 而不是 JSON，别把 `~/.pi/agent/models.json` 当答案：
   `cd ~/.pi-desktop && sqlite3 -readonly pi.sqlite ".tables"`
   相关表是 `providers`、`models`、`kv`。`providers.config_json` 里存着该服务**已启用**的模型清单，`models` 表行数会多于它（本次 29 行 vs 配置里 17 个），回答「我配置了哪些」以 `config_json` 为准。
2. 拉出目标 provider：
   `sqlite3 -readonly -header pi.sqlite "select id,name,vendor_key,type,protocol,api_style,base_url,enabled,default_model_id,config_json from providers;"`
   记下 `id`（后面按它过滤 `models`）和 `api_style`（决定第 6 步搜索能不能勾）。
3. 逐模型看能力位：
   `sqlite3 -readonly -header pi.sqlite "select model_id,display_name,source,capabilities_json,deprecated from models where provider_id='<provider-id>';"`
   `capabilities_json` 里的 `vision` 是**能看图**，不是能生图；别拿它当生图依据。
4. 全局设置（默认模型、是否已配生图模型）：
   `sqlite3 -readonly pi.sqlite "select value_json from kv where ns='app' and key='app';" | jq .`
   本次里面**没有** `imageGeneration` 键，即「没配生图模型」；`promptEnhancementModelId` 为空说明增强模型未选。
5. 判定规则去 asar 里读，别猜：
   `cd "$PI_SCRATCH_DIR" && npx --yes @electron/asar extract /Applications/PI-Desktop.app/Contents/Resources/app.asar asar`
   主进程在 `asar/out/main/index.js` 与 `asar/out/main/chunks/*.js`，设置页在 `asar/out/renderer/assets/SettingsPage-*.js`。
6. 三条规则的关键符号（本次实测位置）：
   - 生图：`function createImageBinding` 要求 `known.type === "image"` 且 `known.api` 是 `openrouter-images` 或 `OPENAI_IMAGES_API`；`imageModelOfferedByProvider` 要求 modelId 在该 provider 的 models 里（oauth 的 codex 账号例外，固定 `gpt-image-2.5` / `gpt-image-2`）。不合格抛 `IMAGE_MODEL_UNAVAILABLE` / `IMAGE_AUTH_UNSUPPORTED`。
   - AI 调度：模型级布尔 `availableForSubagents`（在 `MODEL_FIELDS` 白名单里）；子代理选择处是 `models.find(item => item.availableForSubagents)`，请求未开启的模型会报 `PERMISSION_DENIED`，文案 `Model "<x>" is not enabled for AI delegation`。
   - 原生搜索：`NATIVE_WEB_SEARCH_WIRE_APIS = ["anthropic-messages","openai-responses","azure-openai-responses","openai-codex-responses"]`，且 `resolveNativeWebSearch({wireApi, modelWebSearch})` 两者都满足才返回 `"on"`；设置页另有一层 `nativeWebSearchUnsupported` 禁用态，可勾条件是 `responses` / `anthropic_messages` / `openai_codex_responses`，或 baseUrl 命中 `SEARCH_ROUTES`（`api.deepseek.com`、`api.x.ai`、`api.openai.com`）后能映射成这三种之一。
7. 读压缩后的单行产物用 python，不要用 `grep -oE '.{0,700}...'`——超过 255 次重复直接报 `grep: maximum repetition exceeds 255`。模板：`python3 - <<'EOF'` + `import re; s=open('SettingsPage-*.js').read(); m=re.search('nativeWebSearchUnsupported',s); print(s[m.start()-1200:m.end()+300])` + `EOF`。确认符号存在后改用 read 工具按行看上下文更省 token（`main/index.js#7288` 是 `nativeWebSearchTransport`，`#38731` 是调用点）。
8. 用网关真实回包交叉验证，别只读代码：
   `curl -s -m 10 http://127.0.0.1:8787/v1/models | jq -r '.data[] | [.id,.owned_by,(.supports_image|tostring),(.supports_tool_search|tostring)] | @tsv'`
   `supports_image: true` 仍是「支持图片输入」；`supports_tool_search: false` 说明网关侧不认这模型的搜索能力。
9. 生图渠道是否存在，用**空请求**探测，不花额度：
   `curl -s -m 15 -X POST http://127.0.0.1:8787/v1/images/generations -H 'content-type: application/json' -d '{}'`
   本次回包 `provider baidu-oneapi image endpoint returned 503 ... 当前分组 default 下对于模型 dall-e-2 无可用渠道`，足以证明分组没有生图渠道且网关兜底路由到 `dall-e-2`。对照组 `curl -s -m 10 -X POST http://127.0.0.1:8787/v1/nonexistent -H 'content-type: application/json' -d '{}' -w ' [%{http_code}]'` 返 404，说明 502/503 不是「路由不存在」。
10. AI 调度的选择规则读 `asar/out/main/chunks/index-*.js` 里 `case "session/collaboration/spawn"`（本次在 `index-CrUJHd1c.js` 约 47117-47139 行），用 read 工具按行看：
    - 请求里带 `modelKey`：`models.find(item => item.key === requested)`；若 `!chosen.availableForSubagents && !chosen.isDefault`，抛 `PERMISSION_DENIED`，文案 `Model "<x>" is not enabled for AI delegation`。
    - 请求里不带 `modelKey`：`models.find(item => item.availableForSubagents)`，取列表里第一个开了开关的模型，不看任务内容，不比较模型优劣。
    - 所以「开了开关就会自动挑最合适的」不成立，只有主 AI 在派任务时显式指定 `modelKey` 才是挑选。
    - 「一个都没开」会怎样，本次没有实测，回答时标为未验证。
11. 想知道某个模型能不能真的联网搜索，对网关的 Responses 接口发一条小请求，请求体与 PI-Desktop 开启原生搜索时一致（`openai-responses` 适配器里 `model.webSearch === true` 时加 `tools: [{ type: "web_search" }]` 和 `include: ["web_search_call.action.sources"]`，可用 `grep -n -E 'webSearch|web_search' openai-responses-*.js` 在 `asar/out/main/chunks` 里确认）：
    `KEY=$(jq -r '.providers["codex-mixin"].apiKey' ~/.pi/agent/models.json)`，key 只放进变量用于请求头，不要打印。
    `body=$(jq -n --arg m "$m" '{model:$m,stream:true,input:"请联网搜索：今天（2026-10-31）百度热搜第一条是什么？给出来源URL。若你无法联网，请直接回答“无法联网”。",tools:[{type:"web_search"}],include:["web_search_call.action.sources"]}')`，用循环对每个候选模型 id 各发一次。请求 URL 用该 provider 的 base_url 下的 Responses 路径。
    - 必须 `stream:true`。`stream:false` 会立刻返回 HTTP 400：`Codex gateway currently requires stream=true`。
    - 判定「真搜索」看事件流，不看回答措辞：事件里出现 `response.web_search_call.in_progress` / `searching` / `completed`（本次 `gpt-6.1-sol-baidu-oneapi` 出现 2 组，耗时约 14 秒）并且有 `url_citation` 类来源。
    - 判定「不能搜」：事件里没有任何 `web_search_call` 事件，回答是提示词里预设的「无法联网」（本次 Claude Sonnet 5.5 / Haiku 5.5 / Opus 5.5、DeepSeek-V4.1-Flash、Gemini 4 Argon、auto 都是这样，耗时 1 到 3 秒）。
    - 判定「根本调不了」：HTTP 400 且回包为 `provider baidu-oneapi model is not routable`（Kimi K2.6）或 `unknown model slug: <id>`（gpt-6-astra），这两种不能算「不支持搜索」。
    - 用一个带日期的、答案会变的问题（热搜榜首），并要求「无法联网就直接说」，这样模型编造的答案和真搜索的答案能分开。
12. 交付按三个问题分开写，每问三段：**代码要求什么 / 现状几个 / 怎么打开**。联网搜索已按第 11 步实测的，写出每个模型的结果和请求次数（本次共 8 次小请求）；没验证的明写「未验证」，例如没在 PI-Desktop 里勾选开关后再测、没测的其他模型。测试产生的 `ws_*.sse` / `ws_*.json` 用 `mv` 移到 `~/.Trash/pi-scratch-ws/`，不要 `rm`。

## Pitfalls

- **`~/.pi/agent/models.json` 不是 PI-Desktop 的模型配置。** 那是 pi agent 的（`providers.<name>.models` 结构），桌面端在 `~/.pi-desktop/pi.sqlite`；拿错文件会把网关自己的模型列表当成用户配置，多花几轮。
- **`kv` 表列名是 `value_json` 不是 `value`。** `select value from kv` 直接 `Parse error ... no such column: value`。
- **`models` 表行数 ≠ 已配置模型数。** 历史条目会残留（本次 29 行而 `config_json` 里 17 个）；回答「我配置了哪些」必须以 `config_json` 为准，否则会把已删模型算进去。
- **`supports_image: true` / `capabilities_json: ["vision"]` 是图片输入，不是能生图。** 生图要求模型 `type === "image"` 且走 OpenAI Images 适配器；对话模型全部不合格。
- **设置页「设为生图模型」勾选框对每个模型都出现，不代表勾了就能用。** 判定发生在保存后与调用时：`imageModelOfferedByProvider` 不通过返回 `IMAGE_MODEL_UNAVAILABLE`（文案 `The configured image model is unavailable`）。
- **原生搜索只看接口格式，不看厂商宣传。** `api_style` 是 `responses` 就全可勾（本次 17/17），但真生效还要求模型 `webSearch` / `modelWebSearch === true`，配置里没人设置过；网关侧 `supports_tool_search` 全 false。所以「能勾」和「能用」必须分开陈述，并把后者标为未验证。
- **`grep -oE '.{0,700}...'` 在压缩产物上必然失败。** 上限 255，报 `maximum repetition exceeds 255` 且无输出，看起来像「符号不存在」；改用 python `re.finditer` 或 read 工具按行读。
- **不要用真实 prompt 探生图。** 会花钱；空 body `-d '{}'` 的回包已足以区分「渠道缺失」（503 + `无可用渠道`）与「鉴权失败」（`IMAGE_AUTH_FAILED`）。
- **默认 `dall-e-2` 兜底会掩盖真实原因。** 网关没有匹配模型时把请求转给 oneapi 默认生图模型，报错里出现的是 `dall-e-2` 而不是你查的 id；看到这种文案要判断成「分组没有生图渠道」，不是「模型 id 写错」。
- **别在 scratch 里 `rm -rf`。** 本次为解压 asar 顺手跑了一次 `rm -rf asar`，目录当时不存在、什么都没删，但违反不执行删除命令的约定；解压到新目录即可，要重来就换目录名。
- **加密的网关配置不是证据。** `~/.codex-mixin/config.json` 是 `aes-256-gcm` 密文（只有 `nonce` / `ciphertext`），读不到路由规则；要判断路由只能看 `gateway.log` 与真实回包。
- **HTTP 200 不等于模型能联网。** 不能搜的模型也返回 200 和一段正常文本（`无法联网`），只有事件流里出现 `response.web_search_call.*` 才算搜索真的发生。
- **`stream:false` 的 400 会让所有模型看起来都失败。** 回包 `Codex gateway currently requires stream=true` 与模型能力无关，改成 `stream:true` 再判断。
- **`is not routable` 和 `unknown model slug` 不是能力结论。** 这两个 400 说明模型当前调不通，报告里单独列为「无法测试」，不要和「不支持联网」混在一行。
- **能勾选原生搜索不等于能用，反过来也不能只凭 `api_style` 下结论。** 本次 17 个模型都能勾，实测只有 `gpt-6.1-sol-baidu-oneapi` 触发了搜索，因此回答「该勾哪个」要以实测事件流为准。

## Verification

三个问题各自都附了可复核依据：生图结论能对上 `createImageBinding` 的 `type === "image"` 条件与 `/v1/images/generations` 空请求的 503 `无可用渠道` 回包；AI 调度结论能对上 `availableForSubagents` 在 `models` 表与 `config_json` 里全部未设置；原生搜索结论能对上 `NATIVE_WEB_SEARCH_WIRE_APIS` 与 provider 的 `api_style` 值，并明确标注「上游是否真能搜未验证」。同时报出的「已配置模型数」与 `config_json` 里 models 数组长度一致。
