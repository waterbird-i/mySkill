---
name: python-backend-ci-failure-triage
description: Use when a python backend CI build fails and local repro mixes real failures with missing tools.
tags: ["backend", "ci", "pytest", "triage", "自习"]
---

# 后端 CI 编译失败分诊：本地复现后按「真失败 / 缺依赖 / 缺系统工具」三桶归类

CI 只给一句「发现 N 个错误」时，本流程是：读清 CI profile 实际执行的脚本 → 在本地按同样顺序跑一遍 → 把本地跑出来的失败逐条归入「契约/代码真失败」「本地缺 Python 依赖」「本地缺系统命令」三桶 → 只修真失败那一桶。它**不**修业务逻辑缺陷本身，**不**代替完整 CI（CentOS 镜像里的 flock/timeout 与并行 pytest 本地复现不了），也**不**解释被截断的 CI 日志正文。

## 何时使用

- 触发语：「后端编译失败了，分析什么原因」「CI 报错但日志没贴全」「本地跑单测一堆失败，哪些是 CI 会挂的」。
- 贴过来的日志只有几十行、停在 `ci.yml` 正文，看不到 pytest 的 FAILED 列表。
- Don't use for：前端 lint/typecheck 失败（直接读 eslint 输出）、单测自身写错而你只想让它变绿、以及需要看真实 CI 产物的部署期错误。

## 工作流程

1. 先读 CI 到底跑什么，别从错误列表反推。dodo 里 `ci.yml` 的 profile `build_backend` 是 `mode: AGENT`、`image: DECK_STD_CENTOS7`、`tools: [{python: 3.12.0}]`、`build.command: sh scripts/build-backend.sh`、`artifacts.paths: [output/backend/**]`、`cache.paths: [build-cache]`。
2. 按 `scripts/build-backend.sh` 的顺序逐段跑，顺序即优先级：
   - `python3 scripts/check_backend_import_contracts.py --require-absolute backend/app`（失败会先于任何测试）
   - `cd backend` 后 `python3 -m pip install -r requirements.txt -r requirements-test.txt`（CI 用 `PIP_INDEX_URL=https://pip.baidu-int.com/simple/`、`PIP_CACHE_DIR=build-cache/pip`）
   - `python3 -m ruff check app/`
   - `python3 -c "import app.routers.open_api"` 和 `python3 -c "import main"`
   - `python3 -m pytest tests/unit -m 'not integration and not local_dev' -q --tb=short --no-header -o log_cli=false -n 4 --dist=loadfile`
   - `python3 -m pytest tests/metrics -m 'not integration and not local_dev' -q --tb=short --no-header -o log_cli=false`（串行）
3. 本地用项目 venv 复现同一条命令（`../venv/bin/python -m pytest ...`），**必须**先加 `-p no:cacheprovider` 之类无关紧要的选项没关系，但不要改 `-m` 表达式——被 marker 排除的测试本地也不该跑。
4. 分清 CR 到底改了哪些后端文件：`git show --stat HEAD` 只说明**最后一个 commit**，而 CI 编译的是整条分支。必须跑 `git diff --stat origin/master...HEAD -- backend`；本次 `git show HEAD` 只有 34 个前端文件，后者才露出 `backend/app/service/asset/xlsx_snapshot.py | 709 +++`。再用 `git log --oneline -1 -- <path>` 定位引入它的 commit（`6488f047 dododododoit-2511 [Story] xlsx 产物接入 Univer 只读查看器…`）。
5. 归桶一：契约白名单类真失败。`tests/unit/test_bos_service_domain_layout.py::test_bos_production_callers_use_only_canonical_modules` 用 `SERVICE_CALLER_IMPORTS` 白名单枚举所有允许 `from app.service.bos.service import bos_service` 的生产文件，断言 `_actual_callers(SERVICE_MODULE) == SERVICE_CALLER_IMPORTS`。新增文件 `xlsx_snapshot.py:40` 导入了 `bos_service` 但白名单没登记，断言输出正是 `Left contains 1 more item: {PosixPath('.../service/asset/xlsx_snapshot.py'): {'bos_service'}}`。
6. 修法是在白名单里补一行（放在 `SERVICE_ROOT / "asset" / "ppt_deck.py": {"bos_service"},` 附近）：`SERVICE_ROOT / "asset" / "xlsx_snapshot.py": {"bos_service"},`。从规范模块 `app.service.bos.service` 导入本身合规，补登记就够，不要改 import 路径绕过契约。
7. 归桶二：本地缺 Python 依赖。`pip show pytest-httpx pytest-xdist` 打印 `WARNING: Package(s) not found`，于是 `tests/unit/test_external_brain_dream_client.py` 的用例报 `fixture 'httpx_mock' not found`（12 个 error），`-n 4 --dist=loadfile` 直接报 `ERROR: usage: __main__.py [options] ... unrecognized arguments: -n --dist=loadfile`。`requirements-test.txt` 里写着 `pytest-xdist>=3.6,<4`、`pytest-httpx==0.31.2`，CI 会装，所以这些**不是** CI 失败；本地去掉 `-n 4 --dist=loadfile` 串行跑（本次 6484 passed 用了 354s）。
8. 归桶三：本地缺系统命令。`which flock timeout gtimeout` 三者皆空（macOS），`tests/unit/test_agent_shield_settings.py` 的 20 个用例报 `AssertionError: assert 'AGENT_SHIELD...ter_failure\n' == ''` / `+ AGENT_SHIELD_SETTINGS_PREFLIGHT:outer_failure`。`git diff --stat origin/master...HEAD -- backend` 不包含该模块时，可判定为本地环境差异，CentOS 镜像里有这些工具。
9. 结论要写清「哪一条会让 CI 挂、哪几条只是本地」，并给出 amend 到同一 CR 的下一步；本次只有 BOS 契约这一条是真失败，其余 20+12 条均为环境。

## 陷阱

- **`git show --stat HEAD` 不是 CR 的文件清单。** CR 是分支相对 `origin/master` 的全部提交；只看 HEAD 会得出「本分支只改前端、后端失败与我无关」的错误结论，实际后端 709 行是上一个 commit 带进来的。
- **Bash 工具报 `exitCode: 0` 时 pytest 可能已经失败。** 命令里 `| grep -E "FAILED|..."` 或 `| tail -40` 会把退出码换成管道尾的退出码，本次 21 failed 仍显示 `exitCode: 0`。要判定成败就写 `(cmd 2>&1 | tail -40); echo "EXIT: ${PIPESTATUS[0]}"`。
- **贴来的日志被截断就当没有信息。** 本次只有 37 行、停在 `ci.yml` 的 `Profiles:` 段，连 `发现3个错误` 的具体条目都没有；不要从首行残留的 `build_backend` 猜错误内容，先本地复现。
- **把本地环境失败当 CI 阻塞会浪费时间。** `fixture 'httpx_mock' not found` 与 `AGENT_SHIELD_SETTINGS_PREFLIGHT:outer_failure` 各占一半失败数，看起来像大面积回归；先用 `pip show` / `which` 证明是缺依赖/缺命令，再决定是否动代码。
- **本地依赖版本与 CI 不一致时不要顺手改 `requirements-test.txt`。** 文件里已经钉了 CI 需要的版本，缺的是本地 venv，装本地环境即可。
- **不要用 `SKIP_TESTS=true` 或改 `build-backend.sh` 绕过。** 脚本里 `SKIP_TESTS` 只用于本地跳过，提交这种改动等于让 CI 失去门禁。
- **契约白名单不是「随便加文件」。** 只有确认新文件从 `app.service.bos.service` 这个规范模块导入才登记；若是绕过 `bos_access_control` / `bos_text_inline` 的越权导入，要改代码而不是补白名单。

## 验证

`cd backend && ../venv/bin/python -m pytest tests/unit/test_bos_service_domain_layout.py -q` 全绿（本次 7 items，修复前在该文件的第 4 个用例上 `1 failed, 3 passed`）；报告里每条剩余失败都必须附一条环境证据（`pip show pytest-httpx pytest-xdist` 输出 `Package(s) not found`，或 `which flock timeout gtimeout` 无输出），不允许把未归因的失败留在结论里。
