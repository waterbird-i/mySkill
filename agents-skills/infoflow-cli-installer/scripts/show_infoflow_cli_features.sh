#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
[infoflow-cli-installer] 主要功能域：
- im：消息发送、撤回、置顶、表情回复、群组管理（创建/解散/成员/公告/侧边栏/标签页等）
- calendar：日程创建、更新、删除、忙闲查询
- meeting：会议呼叫、邀请、ASR/AIGC 摘要、入会链接/PIN 获取
- ku：知识库文档（内容/列表/创建/编辑/权限）、数据表（字段/记录/视图）、通用抓取
- config：凭据与配置管理（set-credentials/clear-credentials/get/set/list）
- raw：原始 API 调用（任意路径）
- schema：命令自描述（供 AI Agent 查询参数）
- ws：WebSocket 事件类型参考

加载使用指南 Skill：
- infoflow-cli-shared   必须首先加载，包含凭据、全局参数、输出格式、退出码规范
- infoflow-cli-im       IM 消息和群组命令详细用法
- infoflow-cli-workflow 多命令组合工作流示例
- infoflow-calendar     日程和会议命令详细用法
- ku-doc-manage         知识库文档管理
- ku-datasheet-manage   知识库数据表管理
- ku-doc-fetcher        知识库文档抓取与 Markdown 导出
EOF
