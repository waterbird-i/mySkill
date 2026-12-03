#!/usr/bin/env bash
set -euo pipefail

INSTALL_SOURCE="${INFOFLOW_CLI_INSTALL_SOURCE:-registry}"
REGISTRY="${INFOFLOW_CLI_REGISTRY:-http://registry.npm.baidu-int.com}"
PACKAGE_SPEC="${INFOFLOW_CLI_PACKAGE_SPEC:-@baidu/infoflow-cli@latest}"
USER_PREFIX="${INFOFLOW_CLI_USER_PREFIX:-$HOME/.npm-global}"

echo "[infoflow-cli-installer] install source=${INSTALL_SOURCE}"
echo "[infoflow-cli-installer] installing globally"

ensure_user_prefix() {
  mkdir -p "${USER_PREFIX}/bin"
  npm config set prefix "${USER_PREFIX}"
  echo "[infoflow-cli-installer] 已切换到用户级 npm global 目录: ${USER_PREFIX}"

  # 自动写入 PATH 到 shell profile
  local shell_rc=""
  case "${SHELL:-}" in
    */zsh)  shell_rc="$HOME/.zshrc" ;;
    */bash) shell_rc="$HOME/.bash_profile" ;;
  esac

  local export_line="export PATH=\"${USER_PREFIX}/bin:\$PATH\""
  if [[ -n "$shell_rc" ]] && ! grep -qF "${USER_PREFIX}/bin" "$shell_rc" 2>/dev/null; then
    printf '\n# infoflow-cli user-level npm global\n%s\n' "${export_line}" >> "$shell_rc"
    echo "[infoflow-cli-installer] 已写入 PATH 到 ${shell_rc}"
    echo "[infoflow-cli-installer] 请执行: source ${shell_rc}"
  else
    echo "[infoflow-cli-installer] 请手动将以下内容加入 shell 配置文件:"
    echo "  ${export_line}"
  fi

  # 使当前 shell 会话立即生效
  export PATH="${USER_PREFIX}/bin:${PATH}"
}

install_global() {
  local package_spec="$1"
  local registry="$2"
  if npm install -g "${package_spec}" --registry="${registry}"; then
    return 0
  fi

  echo "[infoflow-cli-installer] 默认全局目录不可写，切换到用户级全局安装方案"
  echo "[infoflow-cli-installer] 步骤:"
  echo "[infoflow-cli-installer] 1. 创建用户级全局安装目录"
  echo "[infoflow-cli-installer] 2. 配置 npm 使用新的 prefix"
  echo "[infoflow-cli-installer] 3. 提示更新 PATH"
  echo "[infoflow-cli-installer] 4. 在用户目录下继续安装"
  ensure_user_prefix
  npm install -g "${package_spec}" --registry="${registry}"
}

case "${INSTALL_SOURCE}" in
  registry)
    echo "[infoflow-cli-installer] running: npm install -g ${PACKAGE_SPEC} --registry=${REGISTRY}"
    install_global "${PACKAGE_SPEC}" "${REGISTRY}"
    ;;
  package-spec)
    echo "[infoflow-cli-installer] running: npm install -g ${PACKAGE_SPEC} --registry=${REGISTRY}"
    install_global "${PACKAGE_SPEC}" "${REGISTRY}"
    ;;
  *)
    echo "[infoflow-cli-installer] unsupported INFOFLOW_CLI_INSTALL_SOURCE=${INSTALL_SOURCE}" >&2
    exit 1
    ;;
esac

echo "[infoflow-cli-installer] done"
