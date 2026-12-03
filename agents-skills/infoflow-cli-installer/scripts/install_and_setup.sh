#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

bash "${SCRIPT_DIR}/install_infoflow_cli.sh"

# install_infoflow_cli.sh 在子 shell 中运行，其 export PATH 不会传回本 shell。
# 此处检查 ~/.npm-global/bin（fallback 安装目录），若存在则同步到当前会话，
# 确保后续 setup_infoflow_cli_auth.py 和 verify_infoflow_cli.sh 能找到 infoflow-cli。
NPM_GLOBAL_BIN="${INFOFLOW_CLI_USER_PREFIX:-$HOME/.npm-global}/bin"
if [[ -f "${NPM_GLOBAL_BIN}/infoflow-cli" ]] && [[ ":${PATH}:" != *":${NPM_GLOBAL_BIN}:"* ]]; then
  export PATH="${NPM_GLOBAL_BIN}:${PATH}"
  echo "[infoflow-cli-installer] PATH 已同步: ${NPM_GLOBAL_BIN}"
fi

python3 "${SCRIPT_DIR}/setup_infoflow_cli_auth.py"
bash "${SCRIPT_DIR}/verify_infoflow_cli.sh"
bash "${SCRIPT_DIR}/show_infoflow_cli_features.sh"
