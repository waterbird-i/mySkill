---
name: infoflow-cli-installer
description: 发布版安装与初始化 @baidu/infoflow-cli。适用于全局安装 infoflow-cli，并对 AK/SK 与 Ugate token 做自动探测、可选交互式配置和自动保存的场景。
tags: ["自习"]
---

# InfoFlow CLI — 完整使用指南

`infoflow-cli` 是如流平台命令行工具，面向 AI Agent 和开发者。本文件自包含全部内容，加载后无需再加载其他 Skill。

---

## When to Use（适用场景）

- 用户要求安装/升级 `infoflow-cli`（如流平台 CLI）。
- 需要给如流 CLI 配置凭据：AppKey/AppSecret（AK/SK）或 Ugate token。
- 需要以命令方式操作如流：发消息/发群通知、群组管理、日程、会议、知识库文档与数据表。
- CI/CD 流水线里需要往如流群或个人推送构建通知。
- 需要确认本机 `infoflow-cli` 是否安装成功、命令 schema 是否可用。

不适用：需要图形界面操作如流客户端；需要非如流平台的 IM（企业微信/飞书等）。

---

## Procedure（处理流程）

### 1. 安装

```bash
# 全局安装
npm install -g @baidu/infoflow-cli@latest --registry=http://registry.npm.baidu-int.com

# 一键安装 + 鉴权引导 + 验证
bash scripts/install_and_setup.sh

# 验证
infoflow-cli schema list
```

无 sudo 时脚本自动切换到 `~/.npm-global`，需将 `~/.npm-global/bin` 加入 PATH。

### 2. Agent 初始化步骤（必须按顺序执行）

**Agent 加载本 Skill 后，必须依次执行以下步骤，不可跳过：**

**步骤 1：安装 CLI**
```bash
npm install -g @baidu/infoflow-cli@latest --registry=http://registry.npm.baidu-int.com
```

**步骤 2：自动检测并配置凭据**
```bash
python3 scripts/setup_infoflow_cli_auth.py
```
脚本按以下优先级自动检测凭据：
- AK/SK：环境变量 `INFOFLOW_APP_KEY` / `INFOFLOW_APP_SECRET` → 交互输入
- Ugate token：`~/.ugate_token_cache` → `~/.config/uuap/.eac_ugate_token_<user>` → 自动获取脚本 → 交互输入

输出 JSON 说明哪些凭据已配置，例如：
```json
{"configured": true, "appKeySource": "env-or-interactive", "ugateSource": "/Users/xxx/.ugate_token_cache"}
```
`appKeySource` / `ugateSource` 为 `null` 表示对应凭据未配置，仅影响需要该凭据的命令。

**步骤 3：验证安装**
```bash
bash scripts/verify_infoflow_cli.sh
```

所有步骤完成后即可使用下方所有命令。

### 3. 凭据配置

```bash
# 方式一：命令内联（AI Agent 首选）
infoflow-cli -i <APP_KEY> -s <APP_SECRET> [-a <AGENT_ID>] <command>

# 方式二：环境变量
export INFOFLOW_APP_KEY=xxx
export INFOFLOW_APP_SECRET=yyy
export INFOFLOW_AGENT_ID=zzz   # 可选

# 方式三：持久化（之后命令无需传凭据）
infoflow-cli --app-id xxx --app-secret yyy --agent-id zzz config set-credentials
```

优先级：flag > 环境变量 > 本地存储。缺少 appId/appSecret 时报 exit 2。

### 4. 全局参数 & 输出

常用全局参数：`-i`(app-id) `-s`(app-secret) `-a`(agent-id) `-b`(base-url) `-f`(format: json/pretty/table) `--dry-run` `--quiet` `--verbose`

成功：`{"success":true,"code":"ok","data":{...}}`
失败：`{"success":false,"error":{"message":"...","detail":{}}}`

退出码：`0`=成功 `1`=API错误 `2`=认证失败 `3`=参数错误 `4`=网络错误 `5`=内部错误

### 5. im message — 消息

```bash
# 发单聊（返回 data.msgkey 用于撤回）
infoflow-cli im message send-to-user \
  --user-id <邮箱前缀> \
  [--text <string>] [--markdown <string>] \
  [--reply-id <msgId>] [--reply-uid <uid>] [--reply-preview <text>] [--reply-msgid2 <id>]

# 发群聊
infoflow-cli im message send-to-group \
  --group-id <id> \
  [--text <string>] [--markdown <string>] [--content <string>] [--msg-type <text|md|image>] \
  [--at-all] [--at-users <uid1,uid2>] \
  [--reply-id <msgId>] [--reply-preview <text>] [--reply-imid <id>]

# 撤回
infoflow-cli im message revoke-from-user --msg-key <msgkey>
infoflow-cli im message revoke-from-group --group-id <id> --message-id <id> --msg-seq-id <id>

# 其他
infoflow-cli im message pin-message  --group-id <id> --msg-id <id> [--op-type <1|2>]  # 1=置顶 2=取消
infoflow-cli im message get-message  --msg-id <id> --from-id <uid> --receiver-id <id> --receiver-type <2|7>
infoflow-cli im message add-emoji-reply    --chat-type 1 --base-msg-id <id> [--reply-content <emoji>] [--reply-desc <string>]
infoflow-cli im message delete-emoji-reply --chat-type 1 --base-msg-id <id> [--reply-content <emoji>]
```

> AT 提及必须用 `--at-all` / `--at-users`，消息文本中写 `@xxx` 无效。msg-id 类字段始终保持字符串。

### 6. im group — 群组

```bash
infoflow-cli im group create          --name <string> --owner <邮箱> [--members '<["uid1"]>']   # 返回 data.group_id
infoflow-cli im group disband         --group-id <id> --owner <邮箱>
infoflow-cli im group join-group      --group-id <id>
infoflow-cli im group get-members     --group-id <id>
infoflow-cli im group add-members     --group-id <id> --members '<["uid1","uid2"]>'
infoflow-cli im group remove-members  --group-id <id> --members '<["uid1"]>'
infoflow-cli im group update-name     --group-id <id> --name <string>
infoflow-cli im group update-bulletin --group-id <id> --content <string>
infoflow-cli im group set-managers    --group-id <id> --members '<["uid1"]>'
infoflow-cli im group support-auth    --group-id <id>
infoflow-cli im group cancel-auth     --group-id <id>
infoflow-cli im group modify-user-remark   --group-id <id> --user-id <uid> --remark <string>
infoflow-cli im group update-sidebar  --group-id <id> --sidebar-url <string>
infoflow-cli im group add-tab         --group-id <id> --tab-name <string> --tab-url <string>
infoflow-cli im group update-menu-visible  --group-id <id> --visible <true|false>
```

### 7. calendar — 日程

> Ugate token 鉴权（自动读 `~/.ugate_token_cache`），时间参数为 **10 位秒级时间戳**。

```bash
infoflow-cli calendar create-event \
  --calendar-id <id> --subject <string> \
  --start <ts> --end <ts> --attendees <email1,email2> \
  [--location <string>] [--body <string>] [--conference-type <video|none>]

# 更新前须先 get-event 拿原始数据，未修改字段必须原样回传
infoflow-cli calendar update-event \
  --calendar-id <id> --event-id <id> \
  --subject <string> --start <ts> --end <ts> --attendees <emails>

infoflow-cli calendar get-event    --calendar-id <id> --event-id <id>
infoflow-cli calendar delete-event --calendar-id <id> --event-id <id>   # 删除前须二次确认

# 查询忙闲（start/end 差不超过 1 天，最多 100 个邮箱）
infoflow-cli calendar free-busy --start <ts> --end <ts> --emails <email1,email2>
```

### 8. meeting — 会议

> 同样使用 Ugate token 鉴权。

```bash
# 立即开会（至少 2 人，最多 500 人，邮箱须含 @baidu.com）
infoflow-cli meeting call --invite-users <email1,email2> [--subject <string>] [--start-record] [--start-aigc]

# 会中邀请（最多 50 人）
infoflow-cli meeting invite --cid <cid> --invite-users <emails>

# 获取 ASR / AIGC / 入会链接（优先用 --event-id）
infoflow-cli meeting fetch-asr       [--event-id <id>] [--cid <cid>]
infoflow-cli meeting fetch-aigc      [--event-id <id>] [--cid <cid>] [--aigc-type <1|2>]
infoflow-cli meeting fetch-link-info [--event-id <id>] [--cid <cid>]
```

### 9. ku — 知识库

> `--auth-mode auto|xiaolongxia|digital`（默认 auto）。

**ID 提取**：URL `https://ku.baidu-int.com/knowledge/A/B/C/D` → `doc_id=D`，`repo_id=C`
数据表 URL `?tb=distId_viewId&type=dst` → `dist_id` 为 `_` 前部分，`view_id` 为 `_` 后部分

```bash
# 文档操作
infoflow-cli ku doc content    [--doc-id <id>] [--url <url>]
infoflow-cli ku doc list       --repo-id <id> [--page-num <n>] [--page-size <n>]
infoflow-cli ku doc create     --repository-guid <id> [--title <string>] [--content <string>] [--md-file-path <path>]
infoflow-cli ku doc edit       --doc-guid <id> --editor-username <user> --operations <JSON>
infoflow-cli ku doc permission --doc-id <id> --usernames <u1,u2>
infoflow-cli ku doc add-member --doc-id <id> --usernames <u1,u2> [--role-name <DocReader|DocMember|DocAdmin>]
infoflow-cli ku doc methods
infoflow-cli ku doc call <method> [--params <JSON>]

# 数据表操作
infoflow-cli ku datasheet fields        --dist-id <id>
infoflow-cli ku datasheet records       --dist-id <id> [--view-id <id>] [--page-size <n>]
infoflow-cli ku datasheet add-record    --dist-id <id> --view-id <id> --record-data '{"字段":"值"}'
infoflow-cli ku datasheet update-record --dist-id <id> --record-id <id> --record-data '{"字段":"值"}'
infoflow-cli ku datasheet delete-record --dist-id <id> --record-id <id>
infoflow-cli ku datasheet views         --dist-id <id>
infoflow-cli ku datasheet create        --doc-guid <id> --node-name <string>
infoflow-cli ku datasheet add-field     --dist-id <id> --field-name <string> --field-type <type>
infoflow-cli ku datasheet methods
infoflow-cli ku datasheet call <method> [--params <JSON>]

# 通用抓取
infoflow-cli ku fetch --url <知识库文档URL>
```

### 10. config / raw / schema

```bash
# 配置管理
infoflow-cli config set-credentials     # 需先传 --app-id/--app-secret
infoflow-cli config clear-credentials
infoflow-cli config list
infoflow-cli config get <key>
infoflow-cli config set <key> <value>

# 原始 API 调用
infoflow-cli raw <GET|POST|PUT|DELETE> <path> [--body <JSON>]

# 命令自省（不知道某命令参数时用）
infoflow-cli schema list
infoflow-cli schema show im.message.send-to-group
```

### 11. 常见工作流

```bash
# CI/CD 通知
infoflow-cli im message send-to-group \
  --group-id "$CI_GROUP" --markdown "## ✅ 构建成功\n分支: main" --at-all

# 创建群 → 拉人 → 发欢迎消息
GROUP_ID=$(infoflow-cli im group create \
  --name "项目群" --owner admin@example.com \
  --members '["uid_alice","uid_bob"]' | jq -r '.data.group_id')
infoflow-cli im message send-to-group --group-id "$GROUP_ID" --text "欢迎！"

# 发送后撤回
MSGKEY=$(infoflow-cli im message send-to-user --user-id user1 --text "临时通知" | jq -r '.data.msgkey')
sleep 5 && infoflow-cli im message revoke-from-user --msg-key "$MSGKEY"

# 错误处理
RESULT=$(infoflow-cli im message send-to-group --group-id "$GID" --text "$MSG")
[ "$(echo "$RESULT" | jq -r '.success')" = "true" ] || \
  echo "失败: $(echo "$RESULT" | jq -r '.error.message')" >&2

# 验证参数（不实际发送）
infoflow-cli --dry-run im message send-to-group --group-id test --text "验证" --app-id test --app-secret test
```

---

## Pitfalls（注意事项）

- **必须走百度的 npm registry**：`--registry=http://registry.npm.baidu-int.com`，公网 registry 上没有 `@baidu/infoflow-cli`。
- **PATH 问题**：无 sudo 权限时脚本回退到 `~/.npm-global`，并把 export 行追加到 `~/.zshrc` / `~/.bash_profile`；脚本内 `export PATH` 不会传回父 shell，需新开终端或 `source` 配置文件。`install_and_setup.sh` 已处理本会话的 PATH 同步。
- **AT 提及**：只能用 `--at-all` / `--at-users`，在文本里写 `@xxx` 不会产生提及。
- **calendar 时间戳**：必须是 10 位秒级时间戳；`free-busy` 的 start/end 间隔不超过 1 天、最多 100 个邮箱。
- **update-event 必须回传原始数据**：先 `get-event`，未修改的字段原样传回，否则会被清空。
- **删除类命令需二次确认**：`calendar delete-event`、`datasheet delete-record`、`im group disband`、`im message revoke-*` 等不可逆操作，执行前必须向用户确认。
- **凭据安全**：AK/SK 与 Ugate token 不要写入日志、提交到仓库或在回复中明文回显；优先用环境变量或 `config set-credentials`。脚本会把 token 写入 `~/.ugate_token_cache` 与 `~/.config/uuap/.eac_ugate_token_<user>`（权限 600）。
- **缺 appId/appSecret 报 exit 2**，不是网络问题；先检查凭据优先级 flag > 环境变量 > 本地存储。
- **meeting call** 邮箱必须含 `@baidu.com`，至少 2 人、最多 500 人。
- 本 Skill 脚本不删除任何文件、不外发数据、不含远程动态加载代码。

---

## 辅助脚本

| 脚本 | 说明 |
|------|------|
| `scripts/install_and_setup.sh` | 一键：安装 + 鉴权 + 验证 + 功能清单 |
| `scripts/install_infoflow_cli.sh` | 仅 npm 安装（自动处理 sudo 问题） |
| `scripts/setup_infoflow_cli_auth.py` | 自动探测/交互配置 AK/SK 和 Ugate token |
| `scripts/verify_infoflow_cli.sh` | 验证安装结果 |
| `scripts/show_infoflow_cli_features.sh` | 打印功能域清单 |

---

## Verification（验证）

```bash
# 1. CLI 是否在 PATH 上并可执行
which infoflow-cli && infoflow-cli schema list >/dev/null && echo "CLI OK"

# 2. 命令域自省是否齐全（im / ku）
infoflow-cli schema list | head -20
infoflow-cli ku doc methods >/dev/null && infoflow-cli ku datasheet methods >/dev/null && echo "ku OK"

# 3. 参数校验（不发真实请求，无需真实凭据）
infoflow-cli --dry-run im message send-to-user --user-id test --text verify --app-id test --app-secret test

# 4. 完整验证脚本
bash scripts/verify_infoflow_cli.sh
```

判定标准：`scripts/verify_infoflow_cli.sh` 全部通过并打印 `verify done`；凭据配置结果看
`python3 scripts/setup_infoflow_cli_auth.py` 输出的 JSON 中 `appKeySource` / `ugateSource` 是否为 `null`。
