#!/usr/bin/env bash
set -euo pipefail

CLI_BIN="${INFOFLOW_CLI_BIN:-infoflow-cli}"

echo "[infoflow-cli-installer] verifying schema list"
"${CLI_BIN}" schema list >/dev/null

echo "[infoflow-cli-installer] verifying im message commands"
"${CLI_BIN}" --dry-run im message send-to-user --user-id test --text "verify" --app-id test --app-secret test >/dev/null

echo "[infoflow-cli-installer] verifying knowledge doc methods"
"${CLI_BIN}" ku doc methods >/dev/null

echo "[infoflow-cli-installer] verifying knowledge datasheet methods"
"${CLI_BIN}" ku datasheet methods >/dev/null

echo "[infoflow-cli-installer] verifying native ku doc command"
"${CLI_BIN}" --dry-run ku doc content --url "https://ku.baidu-int.com/knowledge/demo" >/dev/null

echo "[infoflow-cli-installer] verifying calendar command"
"${CLI_BIN}" --dry-run calendar create \
  --calendar-id dummy --subject "test" \
  --start 1735725600 --end 1735729200 \
  --attendees "test@baidu.com" \
  --app-id test --app-secret test >/dev/null

echo "[infoflow-cli-installer] verifying meeting command"
"${CLI_BIN}" --dry-run meeting call \
  --invite-users "a@baidu.com,b@baidu.com" \
  --app-id test --app-secret test >/dev/null

echo "[infoflow-cli-installer] verify done"
