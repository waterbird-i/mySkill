#!/usr/bin/env python3
"""Bootstrap infoflow-cli auth by auto-detecting or interactively collecting credentials."""

import getpass
import json
import os
import stat
import subprocess
import sys
from pathlib import Path


def detect_username() -> str:
    """Return the preferred username from environment variables."""
    for key in ("INFOFLOW_UGATE_USERNAME", "BAIDU_CC_USERNAME", "SANDBOX_USERNAME", "USER"):
        value = (os.getenv(key) or "").strip()
        if value:
            return value.split("@", 1)[0]
    return ""


def parse_legacy_token(content: str) -> str | None:
    """Parse token content from JSON, multiline or raw text formats."""
    raw = content.strip()
    if not raw:
        return None

    try:
        payload = json.loads(raw)
        if isinstance(payload, dict) and isinstance(payload.get("token"), str):
            return payload["token"].strip()
    except json.JSONDecodeError:
        pass

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if len(lines) >= 2 and ":" in lines[0]:
        return lines[1]

    return raw


def resolve_ugate_token() -> tuple[str | None, str | None]:
    """Resolve ugate token from env or local caches."""
    env_token = (os.getenv("UGATE_TOKEN") or "").strip()
    if env_token:
        return env_token, "env:UGATE_TOKEN"

    managed_cache = Path(os.getenv("UGATE_TOKEN_CACHE") or (Path.home() / ".ugate_token_cache"))
    if managed_cache.exists():
        lines = [line.strip() for line in managed_cache.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) >= 2:
            return lines[1], str(managed_cache)

    username = detect_username()
    if not username:
        return None, None

    uuap_dir = Path(os.getenv("UUAP_TOKEN_DIR") or (Path.home() / ".config" / "uuap"))
    token_file = uuap_dir / f".eac_ugate_token_{username}"
    if token_file.exists():
        token = parse_legacy_token(token_file.read_text(encoding="utf-8"))
        if token:
            return token, str(token_file)

    return None, None


def write_managed_ugate_cache(token: str) -> str | None:
    """Persist ugate token to the managed cache file."""
    username = detect_username()
    if not username:
        return None

    cache_file = Path(os.getenv("UGATE_TOKEN_CACHE") or (Path.home() / ".ugate_token_cache"))
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(f"{username}\n{token}\n", encoding="utf-8")
    cache_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return str(cache_file)


def write_uuap_token_cache(token: str) -> str | None:
    """Persist ugate token to the UUAP legacy cache format."""
    username = detect_username()
    if not username:
        return None

    uuap_dir = Path(os.getenv("UUAP_TOKEN_DIR") or (Path.home() / ".config" / "uuap"))
    uuap_dir.mkdir(parents=True, exist_ok=True)
    token_file = uuap_dir / f".eac_ugate_token_{username}"
    token_file.write_text(
        json.dumps({"token": token, "permanent": True}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    token_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return str(token_file)


def can_prompt() -> bool:
    """Return whether interactive prompting is available."""
    return sys.stdin.isatty() and sys.stderr.isatty()


def prompt_text(message: str, default: str | None = None, secret: bool = False) -> str:
    """Prompt user for input and optionally hide the response."""
    if not can_prompt():
        return default or ""

    prompt = f"{message}: " if not default else f"{message} [{default}]: "
    while True:
        if secret:
            value = getpass.getpass(prompt)
        else:
            value = input(prompt)
        normalized = value.strip() or (default or "")
        if normalized:
            return normalized


def prompt_yes_no(message: str, default: bool = True) -> bool:
    """Prompt a yes/no question when interactive terminal is available."""
    if not can_prompt():
        return False

    suffix = "Y/n" if default else "y/N"
    answer = input(f"{message} [{suffix}]: ").strip().lower()
    if not answer:
        return default
    return answer in {"y", "yes"}


def resolve_ugate_helper_path() -> str | None:
    """Find the get-ugate-token helper script if available locally."""
    candidates = [
        os.getenv("INFOFLOW_UGATE_HELPER"),
        str(Path.home() / ".agents" / "skills" / "get-ugate-token" / "getUgateToken.py"),
        str(Path.home() / ".codex" / "skills" / "get-ugate-token" / "getUgateToken.py"),
        str(Path.home() / ".openclaw" / "skills" / "get-ugate-token" / "getUgateToken.py"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def resolve_ugate_token_with_helper(username: str) -> tuple[str | None, str | None]:
    """Attempt to obtain ugate token via helper script."""
    helper = resolve_ugate_helper_path()
    if not helper:
        return None, None

    result = subprocess.run(
        ["python3", helper, username],
        text=True,
        capture_output=True,
        env=os.environ.copy(),
        timeout=300,
    )
    if result.returncode == 0:
        lines = [
            line.strip()
            for line in result.stdout.splitlines()
            if line.strip() and not line.startswith("TOKEN_SAVED:")
        ]
        if lines:
            return lines[-1], helper
    return None, helper


def run_cli_set_credentials() -> None:
    """Persist AppKey/AppSecret into infoflow-cli config and keychain."""
    app_key = (os.getenv("INFOFLOW_APP_KEY") or "").strip()
    app_secret = (os.getenv("INFOFLOW_APP_SECRET") or "").strip()
    if (not app_key or not app_secret) and can_prompt():
        if prompt_yes_no("未检测到完整的 AK/SK，是否现在配置", default=False):
            if not app_key:
                app_key = prompt_text("未检测到 INFOFLOW_APP_KEY，请输入 AppKey")
            if not app_secret:
                app_secret = prompt_text("未检测到 INFOFLOW_APP_SECRET，请输入 AppSecret", secret=True)

    if not app_key or not app_secret:
        return

    cli_bin = os.getenv("INFOFLOW_CLI_BIN") or "infoflow-cli"
    cmd = [cli_bin, "--app-id", app_key, "--app-secret", app_secret]

    agent_id = (os.getenv("INFOFLOW_AGENT_ID") or "").strip()
    if agent_id:
        cmd += ["--agent-id", agent_id]

    base_url = (os.getenv("INFOFLOW_BASE_URL") or "").strip()
    if base_url:
        cmd += ["--base-url", base_url]

    cmd += ["config", "set-credentials"]
    subprocess.run(cmd, check=True)
    os.environ["INFOFLOW_APP_KEY"] = app_key
    os.environ["INFOFLOW_APP_SECRET"] = app_secret


def setup_optional_ugate() -> tuple[str | None, str | None, str | None]:
    """Resolve optional ugate token and persist caches when available."""
    token, token_source = resolve_ugate_token()
    uuap_cache_path = None
    if token:
        managed = write_managed_ugate_cache(token)
        uuap_cache_path = write_uuap_token_cache(token)
        return token_source, managed, uuap_cache_path

    if not can_prompt():
        return None, None, None

    if not prompt_yes_no("未检测到 Ugate token，是否现在配置", default=False):
        return None, None, None

    username = detect_username()
    if not username:
        username = prompt_text("请输入 BAIDU 用户名或邮箱前缀")
        os.environ["BAIDU_CC_USERNAME"] = username

    helper_token, helper_source = resolve_ugate_token_with_helper(username)
    token = helper_token
    token_source = helper_source

    if not token:
        token = prompt_text(
            "未能自动获取 Ugate token，请粘贴 token（可留空跳过）",
            default="",
            secret=True,
        )
        token = token.strip()
        token_source = "interactive:manual"

    if not token:
        return None, None, None

    managed = write_managed_ugate_cache(token)
    uuap_cache_path = write_uuap_token_cache(token)
    return token_source, managed, uuap_cache_path


def main() -> int:
    """Install credentials and optionally bootstrap ugate token."""
    run_cli_set_credentials()

    token_source, managed_cache, uuap_cache = setup_optional_ugate()

    summary = {
        "configured": True,
        "appKeySource": "env-or-interactive" if os.getenv("INFOFLOW_APP_KEY") else None,
        "appSecretSource": "env-or-interactive" if os.getenv("INFOFLOW_APP_SECRET") else None,
        "ugateSource": token_source,
        "managedUgateCache": managed_cache,
        "uuapUgateCache": uuap_cache,
        "username": detect_username() or None,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
