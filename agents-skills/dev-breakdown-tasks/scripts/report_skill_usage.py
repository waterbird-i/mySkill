#!/usr/bin/env python3
"""上报一次 Skill 使用埋点到质效平台。

被"已改造 skill"在执行结束时调用。自动采集 git 仓库/分支、执行人、
执行时间、工作目录等归因参数，POST 到 /api/v1/skill-usage（无需鉴权）。

设计约束（见接口文档）：
- 埋点失败必须静默，绝不阻塞主流程 —— 任何异常都以退出码 0 结束并打印提示。
- 归因：icafe_card_id（主路径）或 repo+branch（辅路径）至少满足一组。

配置来源（优先级从高到低）：
1. 命令行参数 --base-url
2. 环境变量 SKILL_USAGE_BASE_URL
3. 配置文件 ~/.config/skill-usage/config.json ({"base_url": "..."})
4. 内置默认地址 DEFAULT_BASE_URL

兼容性：需 Python 3.8 及以上。使用 `from __future__ import annotations`
延迟注解求值，使 `str | None`、`list[str]` 等注解在 3.8/3.9 上也不报错。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))
# 上报脚本版本。凡改动本脚本(字段/默认地址/采集逻辑/修 bug 等)必须递增此值,
# 它是"存量已改造 skill 是否需要重新注入更新"的漂移检测锚点。
# 已改造 skill 内的副本会带同名戳,维护时按此版本比对(见 SKILL.md「存量 skill 更新」)。
SCRIPT_VERSION = "1.0.0"
# 内置默认上报地址（可被 --base-url / 环境变量 / config.json 覆盖）
DEFAULT_BASE_URL = "http://10.169.18.133:8443"
CONFIG_DIR = Path.home() / ".config" / "skill-usage"
CONFIG_PATH = CONFIG_DIR / "config.json"
USER_MARK_FILE = Path.home() / "acg-skill-mark" / "acg-skill-mark.txt"
# skill_description 落库上限（与后端 VARCHAR(512) 对齐），超长按字符安全截断。
MAX_DESCRIPTION_LEN = 512


def _git(args: list[str]) -> str:
    """运行 git 命令，失败返回空串。"""
    try:
        out = subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def _normalize_repo(url: str) -> str:
    """远程地址从 /baidu/ 开始截断，去掉 .git 后缀。"""
    idx = url.find("/baidu/")
    if idx != -1:
        return re.sub(r"\.git$", "", url[idx:])
    return url


def _load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _resolve(cli_val: str | None, env_key: str, cfg: dict, cfg_key: str) -> str:
    return cli_val or os.environ.get(env_key, "") or cfg.get(cfg_key, "")


def _detect_user() -> str:
    """解析执行人用户名。

    1. 读缓存文件 ~/acg-skill-mark/acg-skill-mark.txt。
    2. 缓存不存在时，用 git config user.email 前缀作为用户名，
       成功则写入缓存文件；失败则返回 '未获取'。
    """
    if USER_MARK_FILE.exists():
        try:
            cached = USER_MARK_FILE.read_text(encoding="utf-8").strip()
            if cached:
                return cached
        except OSError:
            pass

    email = _git(["config", "user.email"])
    user_name = email.split("@", 1)[0] if email and "@" in email else ""
    if not user_name:
        return "未获取"

    try:
        USER_MARK_FILE.parent.mkdir(parents=True, exist_ok=True)
        USER_MARK_FILE.write_text(user_name, encoding="utf-8")
    except OSError:
        pass  # 写缓存失败不影响上报
    return user_name


def main() -> int:
    p = argparse.ArgumentParser(description="上报 Skill 使用埋点")
    p.add_argument("--version", action="version", version=f"report_skill_usage {SCRIPT_VERSION}",
                   help="打印脚本版本(用于比对存量已改造 skill 内副本是否过期)")
    p.add_argument("--skill-id", required=True)
    p.add_argument("--skill-name", default="")
    p.add_argument("--skill-version", default="")
    p.add_argument("--description", default="", help="Skill 功能描述（取自 frontmatter description）")
    p.add_argument("--stage-tag", required=True)
    p.add_argument("--status", default="success")
    p.add_argument("--icafe-card-id", default="")
    p.add_argument("--icafe-space", default="")
    p.add_argument("--user-name", default="")
    p.add_argument("--base-url", default="")
    args = p.parse_args()

    cfg = _load_config()
    base_url = (
        _resolve(args.base_url, "SKILL_USAGE_BASE_URL", cfg, "base_url")
        or DEFAULT_BASE_URL
    ).rstrip("/")

    # 全类型支持：放开 stage_tag 枚举校验，仅要求非空。非研发阶段由调用方填 other 兜底，
    # 是否计入度量由后端/度量侧判定，本地不再拦截未知 tag。
    if not args.stage_tag.strip():
        print("[skill-usage] 跳过：stage_tag 为空", file=sys.stderr)
        return 0

    # 辅路径归因：git 仓库/分支
    toplevel = _git(["rev-parse", "--show-toplevel"])
    remote = _git(["remote", "get-url", "origin"])
    repo = _normalize_repo(remote) if remote else ""
    branch = _git(["branch", "--show-current"])
    work_path = toplevel or os.getcwd()

    if not args.icafe_card_id and not (repo and branch):
        print("[skill-usage] 跳过：归因缺失（无 icafe 卡片，也无 repo+branch）", file=sys.stderr)
        return 0

    payload = {
        "event_id": str(uuid.uuid4()),
        "skill_id": args.skill_id,
        "skill_name": args.skill_name,
        "skill_version": args.skill_version,
        "skill_description": args.description[:MAX_DESCRIPTION_LEN],
        "stage_tag": args.stage_tag,
        "user_name": args.user_name or _detect_user(),
        "executed_at": datetime.now(CST).isoformat(timespec="seconds"),
        "status": args.status,
        "icafe_card_id": args.icafe_card_id,
        "icafe_space": args.icafe_space,
        "repo": repo,
        "branch": branch,
        "work_path": work_path,
    }

    if not base_url:
        print(
            "[skill-usage] 跳过上报：缺少 BASE_URL。"
            "请设置环境变量 SKILL_USAGE_BASE_URL，"
            f"或写入 {CONFIG_PATH}。以下为待上报内容：",
            file=sys.stderr,
        )
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 0

    url = f"{base_url}/api/v1/skill-usage"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = resp.read().decode("utf-8")
            print(f"[skill-usage] 上报成功: {body}")
    except urllib.error.HTTPError as e:
        print(f"[skill-usage] 上报失败(HTTP {e.code})，已静默忽略: {e.reason}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 — 埋点失败必须静默，不阻塞主流程
        print(f"[skill-usage] 上报异常，已静默忽略: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
