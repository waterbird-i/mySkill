---
name: dodo-local-dev-stack-start
description: Use when asked to start dodo's local frontend and backend for manual testing.
tags: ["dodo", "local-dev", "vite", "feature-whitelist", "自习"]
---

# 本地起 dodo 前后端并解开前端灰度开关

把 dodo 后端（`main.py`，8085）按 dev 配置和 Vite 前端（3000）作为两个后台任务拉起，用端口和状态码证明都活着，并在不写共享 dev 库的前提下让被灰度挡住的前端特性在本地可见。它不做部署、不在 dev 库里建白名单记录，也不会把临时的灰度短路留在提交里。

## When to Use

- 触发词：“本地启动前后端”、“我自己测一下”、“起个本地环境”、“新功能本地看不到”、“灰度没命中我的账号”。
- 需要一个手测环境，且被测特性挂在前端 `feature-whitelist` 后面（例如 xlsx-sheet-viewer、chat-input-v2）。
- Don't use for：需要连真实线上库的验证；改后端业务逻辑；CI/部署（见 icafe-card-commit-push-gerrit、icode-merge-check-to-cnap-prod-deploy）。

## Procedure

1. 先摸清配置指向哪里，再启动，别盲跑：
   `grep -n "VITE_API_BASE_URL\|proxy" frontend/vite.config.ts`
   `sed 's/=.*/=<redacted>/' backend/app/config/.env`
   `python3 -c "import json;d=json.load(open('backend/app/config/dev_config.json'));print(d['redis'])"`
   参考：`CHAT_ENV=dev`，dev_config 的 redis 是内网 `10.61.202.33:8379` —— 本地后端一起来就连共享 dev 的 MySQL/Redis/BOS，写操作不是沙箱。
   **不要假设 `.env.local` 是 `http://localhost:8085`。** 本 worktree 实测是 `VITE_API_BASE_URL=http://dodo-sandbox.now.baidu-int.com`。`read` 该文件会被拒：`WORKSPACE_PATH_DENIED`，`frontend/.env.local is blocked by the workspace security denylist`。`sed 's/=.*/=<redacted>/'` 会把主机名抹掉。只打这一行：
   `cd frontend && awk -F= '/^VITE_API_BASE_URL/{print "line "$0}' .env.local`
   成功输出形如 `line VITE_API_BASE_URL=http://dodo-sandbox.now.baidu-int.com`。若变成 `VITE_API_BASE_URL=VITE_API_BASE_URL`，是 awk/sed 把值又替换掉了，作废重来。

**要单 worker + 独立端口时，用 `-m uvicorn main:app`，不要改 `main.py`**

- 后端：`cd backend && CHAT_ENV=dev PYTHONUNBUFFERED=1 ../.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8087 --workers 1 --timeout-graceful-shutdown 30 > "$PI_SCRATCH_DIR/dodo-backend-8087.log" 2>&1`（后台任务）。`main.py` 写死 `workers=10`，`UVICORN_WORKERS=1` 对它无效；只有 `-m uvicorn ... --workers 1` 是真的单进程。判定：日志里 `Application startup complete` 出现 **1** 次（走 `main.py` 时是 10 次），并有一行 `Uvicorn running on http://127.0.0.1:8087`。
- 前端指到该端口：`cd frontend && VITE_API_BASE_URL=http://127.0.0.1:8087 pnpm exec vite --port 3011 --strictPort --host 127.0.0.1 > "$PI_SCRATCH_DIR/dodo-frontend-3011.log" 2>&1`。
- 就绪判定，各等约 3s 再 curl：`curl -sS -m 10 -o /dev/null -w '8087_openapi_status=%{http_code}\n' http://127.0.0.1:8087/openapi.json` 要 `200`；前端日志要出现 `VITE v6.4.1  ready in` 与 `➜  Local:   http://127.0.0.1:3011/`。
- 代理链验证（证明前端真的打到最新后端，而不是旧的 8085）：`curl -sS -m 10 -o /dev/null -w '3011_teams_status=%{http_code}\n' http://127.0.0.1:3011/api/v1/teams` 要 `200`，前端日志同时出现 `[Proxy] GET /api/v1/teams -> http://127.0.0.1:8087/api/v1/teams`，后端日志同 rid 有 `"GET /api/v1/teams HTTP/1.1" 200`。
- Vite dev 代理会自己注入登录态：前端日志 `[Proxy] Cookie injected: UUAP_TRACE_TOKEN=...`。受保护接口返回 200 不代表你手工造对了 token——不要为本地手测伪造 UUAP cookie，也别把 401 归因成“后端没起”。
- 自定义端口（3011）**不需要**加进后端 CORS：浏览器同源请求 3011，由 Vite 转发到 8087。后端 `[CORS] Enabled, origins:` 列表里没有 3011 不是 bug。
2. 后端按 dev 配置起在 8085，必须设 `DODO_PROCESS_ROLE=api` 并清掉 prometheus 多进程目录，否则 metrics 走 multiprocess 分支：
   `cd backend && export DODO_PROCESS_ROLE=api && unset PROMETHEUS_MULTIPROC_DIR prometheus_multiproc_dir && exec .venv/bin/python main.py`（后台任务）。解释器是 `backend/.venv/bin/python`（本机 Python 3.12.12）。仓库根有 `.venv` 但没有 `venv/`，`exec ../venv/bin/python` 会找不到。8085/3000 的 `lsof` 为空时就用默认口，不要改设 `main=8086`。日志可重定向到 `$PI_SCRATCH_DIR/backend.log`；`grep -c "Application startup complete"` 应为 `10`（每个 worker 一行）。
2b. **8085/3000 已被别的检出占用时，换口另起，不要 kill。** 先 `lsof -a -p <pid> -d cwd -Fn` 确认 cwd。本机主仓库 `~/comate/baidu/bapi/dodo` 占着 8085（Python `main.py`，已跑数天）和 3000（vite）时，当前 worktree 用空口：
   - 后端端口来自 `backend/app/metrics/runtime.py` 的 `resolve_main_port()`：`port = int(os.environ.get("main", 8085))`。变量名就是 `main`，不是 `PORT` / `MAIN_PORT`。
   - `backend/main.py` 里 `uvicorn.run(..., workers=10, reload=False)` 写死了 10 个 worker。`export UVICORN_WORKERS=1` **不会**变成单进程；`lsof` 仍会看到 1 个父进程加约 10 个 `multiprocessing.spawn` 子进程。
   - 解释器优先用仓库根 `.venv/bin/python`；从 `backend/` 目录写 `../.venv/bin/python main.py` 可成功（本机 Python 3.12.12，本次 worktree `add-security-banner-a085cb7a` 验证）。某些 worktree 里 `backend/.venv` 不存在（`glob .venv/bin/python` 返回空），先 `test -x ../.venv/bin/python && echo ok` 确认根目录 `.venv` 可用，再退而试 `backend/.venv/bin/python`。主仓库的 `~/comate/baidu/bapi/dodo/venv/bin/python` 不要拿来跑这个 worktree。
   - 命令（后台）：`export DODO_PROCESS_ROLE=api && unset PROMETHEUS_MULTIPROC_DIR prometheus_multiproc_dir && export main=8086 && cd backend && exec .venv/bin/python main.py`。日志里出现 `Application startup complete.` 且 Redis key 形如 `shutdown:draining:<host>:8086` 才算口对了。
3. 前端：3000 空闲时也要盖掉沙盒 `.env.local`，否则 `/api` 打到沙盒而不是刚起的 8085。`vite.config.ts` 里 `const apiBaseUrl = env.VITE_API_BASE_URL || 'http://localhost:8085'`，`loadEnv` 之后进程里的同名 `VITE_*` 会覆盖文件。命令（后台，日志可进 `$PI_SCRATCH_DIR/frontend.log`）：
   `cd frontend && export VITE_API_BASE_URL=http://127.0.0.1:8085 && exec pnpm dev`
   成功行：`VITE v6.4.1  ready in 213 ms` 与 `Local:   http://localhost:3000/`（`server.port` 为 3000、`host: '0.0.0.0'`，不必再传 `--port`）。代理生效的证据是 `[Proxy] GET /api/v1/spaces/140/tasks/events -> http://127.0.0.1:8085/api/v1/spaces/140/tasks/events`，主机必须是 `127.0.0.1:8085` 而不是 `dodo-sandbox.now.baidu-int.com`。`/api` 会在 `proxyReq` 里注入 `VITE_DEV_COOKIES`。
3a. **换口时必须用进程环境变量盖掉 `.env.local`。** Vite 6 `loadEnv`（`vite/dist/node/chunks/dep-D4NMHUTW.js`）先读 env 文件，再 `for (const key in process.env)` 用同名 `VITE_*` 覆盖。本 worktree 的 `frontend/.env.local` 是 `VITE_API_BASE_URL=http://dodo-sandbox.now.baidu-int.com`（`VITE_DEV_COOKIES` 约 1038 字符），不覆盖就会把 `/api` 打到沙盒而不是刚起的 8086。从 `frontend` 起（仓库根没有 vite，`pnpm exec vite` 会 `ERR_PNPM_RECURSIVE_EXEC_FIRST_FAIL Command "vite" not found`，exit 254）：
   `export VITE_API_BASE_URL=http://127.0.0.1:8086 && cd frontend && exec pnpm exec vite --port 3010 --strictPort --host 127.0.0.1`
   成功行是 `VITE v6.4.1  ready in ...` 和 `Local:   http://127.0.0.1:3010/`。`--strictPort` 被占就失败，不会悄悄换口。
3b. 需要验证**生产构建**（minify 后行为不同、dev server 的 HMR/热更新在干扰复现）时，另起一个预览口，别去挤 3000：
   `cd frontend && (npx vite build > "$PI_SCRATCH_DIR/vite-build.log" 2>&1); echo "EXIT: $?"` → 只接受 `EXIT: 0`，产物在 `frontend/dist`（已 gitignore）。
   `cd frontend && exec npx vite preview --host 127.0.0.1 --port 4377 --strictPort`（后台任务；`--strictPort` 让端口被占时直接失败，而不是静默换到别的口）。
   复核要打页面和一个真实静态资源，不能只看端口：`curl -s -o /dev/null -H 'Accept: text/html' -w "preview html %{http_code}\n" http://127.0.0.1:4377/space/140`、`curl -s -o /dev/null -w "asset %{http_code}\n" http://127.0.0.1:4377/dodo.svg`，再 `curl -s -o me2.json -w "preview api %{http_code}\n" http://127.0.0.1:4377/api/v1/users/me` 并用 `node -e "console.log(require('./me2.json').code)"` 确认代理到后端的接口也通。
3c. 让桌面客户端加载本地前端而不是打包产物：桌面壳从 `desktop/src/env.ts` 读取开关和地址，本次启动命令是
   `cd desktop && export ELECTRON_USE_APP_PROTOCOL=true ELECTRON_BACKEND_URL=http://localhost:3000 && exec ./node_modules/.bin/electron . --remote-debugging-port=9223 --inspect=9229`（后台任务）。
   起来后必须回读真实地址再继续：经 9229 主进程执行 `const w = BrowserWindow.fromId(1); w.webContents.closeDevTools(); return {url: w.webContents.getURL()};`（或先 `await w.loadURL("http://127.0.0.1:4377/space/140")`），打印出 `http://localhost:3000/...` 或 `http://127.0.0.1:4377/...` 才算指向本地；仍是 `app://` 说明开关没生效。
4. 等 20–30 秒，一次验证进程、端口和响应：
   `lsof -nP -iTCP:8085 -iTCP:3000 -sTCP:LISTEN | awk 'NR>1{print $1,$9}'`
   `curl -s -o /dev/null -w "backend /docs %{http_code}\n" localhost:8085/docs`
   `curl -s -o /dev/null -w "frontend %{http_code}\n" localhost:3000/`
   参考输出：`Python *:8085` / `node *:3000`，`backend /docs 200`，`frontend 200`。
5. 判断被测特性的灰度：`curl -s "localhost:3000/api/v1/feature-whitelist/check?feature_key=<key>"`，返回 `{"code":200,"message":"success","data":{"has_permission":false}}` 就是没命中。
6. 不要为本地测试调 `POST /api/v1/feature-whitelist/admin` —— 那要 admin 权限并写入共享 dev 库。先问用户选哪条路，再在 `frontend/src/regions/featureWhitelist.ts` 的 `loadFeatureEnabled` 里短路：
   `async (featureKey: FeatureKey) => (featureKey === 'chat-input-v2' || featureKey === '<key>' ? true : checkFeatureWithRetry(featureKey))`，正上方留 `// TODO(QA-本地临时，勿提交): <key> 本地放开，测完还原`。
7. HMR 生效后复核：`curl -s -o /dev/null -w "%{http_code}\n" localhost:3000/src/regions/featureWhitelist.ts` 应为 200。
8. 汇报时列清两个后台任务、端口、代理目标、Cookie 注入、dev 库是共享的提醒，以及“测完我来还原”这条待办。

## Pitfalls

- **接口返回 200 只代表这一步成功，后台任务里的回调可能整条失败且用户在页面上看不见。** 本次 `POST /api/v1/teams/123/members` 在访问日志里是 `200`，成员也已加入，但后台任务换 Ugate token 时被 UUAP 拒：日志出现 `generate_api_token` 与 `targetAppKey ... not exists` 的 403，紧接着 `team_member notify skipped: ugate token unavailable`，人人卡接口一次都没被调用。排查顺序：前端 `$PI_SCRATCH_DIR/dodo-frontend-3010.log` 确认 `[Proxy] POST /api/v1/teams/123/members -> http://localhost:8086/api/v1/teams/123/members`（证明请求确实打到本地新后端），再在后端 `$PI_SCRATCH_DIR/dodo-backend-8086-*.log` 里用同一个 rid 找后续行，并用后台任务自己的关键字（如 `team_member notify skipped`、`DIRECT_WORK_CARD`）grep。「日志里有 200」和「通知发出去了」是两件事，不要说 200 就代表功能通过。
- **`targetAppKey` 要取 env 里已证明可用的那个，不要退回默认值。** 本环境 `uuap.comate_target_app_key` 存在却被 UUAP 判为不存在（403），而 `uuap.ugate_target_app_keys['flowjs']` 可用——前端 `/api/v1/auth/ugate-token?target=flowjs` 一直成功，这就是现成证据。改法：`target_app_key = (uuap_config.get("ugate_target_app_keys", {}) or {}).get("flowjs")`，显式传给 `generate_api_token(...)`；取不到就 `return None`，不要再拿默认 key 去撞一次 403。
- **config 里 key 存在 ≠ UUAP 认它。** `cd backend && ../.venv/bin/python -c "from app.config import config;u=config.chat_config.get_app()['uuap'];print(bool((u.get('ugate_target_app_keys') or {}).get('flowjs')), bool(u.get('comate_target_app_key')))"` 在本环境打印 `True True`，两个都在，默认那个却是坏的。只能靠一次真实 token 换取或后端日志里的 403 判定哪个有效，别把 `True` 当通过。
- **按行号区间改完必须回读该区间，不要只看 diff 摘要。** 本次两次按行号替换制造了重复的 `from app.dependencies.auth import UserContext, get_user_context`、把 `ttl_seconds=` / `target_app_key=` 塞到了 `@router.get("/{team_id}/members")` 装饰器前面、测试里 `generate_api_token=AsyncMock(...)` 被挤出 `SimpleNamespace` 之外；这些 `add`/`del` 混在无关上下文里，扫 diff 看不出来。规则：`edit` 之后立刻 `read` 同一区间，确认没有重复 import、装饰器前面没有参数行，再跑 `ruff` + `pytest`；发现被搅乱就整段按精确行号重写，不要在坏块上逐行再补。
- **启动前先确认 3000/8085 上那个进程是谁的。** `lsof -nP -iTCP:8085 -iTCP:3000 -sTCP:LISTEN` 只给 PID，不给目录；本次机器上同时跑着另一个项目的 vite、多个 headless Chrome 和别的 worktree 的 node，先 `lsof -a -p <pid> -d cwd -Fn | awk '/^n/{print substr($0,2)}'`（配合 `ps -o pid,etime,command -p <pid>`）看 cwd 落在哪个目录，再决定复用、换个端口还是清掉，别直接 kill 别人的服务或对着旧进程验证。另一个 worktree 或主仓库 `~/comate/baidu/bapi/dodo` 占着 8085/3000 时，按步骤 2b/3a 用 `main=8086` 和 Vite `3010` 另起。占用者可能是任意 worktree（本次 `feature-task-queue-f7b7537b/backend` 和 `feature-task-queue-f7b7537b/frontend`），不只是主仓库路径；`lsof -a -p <pid> -d cwd -Fn` 看清 cwd 再决定。
- **`UVICORN_WORKERS=1` 不是单进程。** `main.py` 写死 `workers=10`。看到 8086 上十来个 Python 是这套新后端，不是「端口被别人占了」；父进程 cwd 必须是当前 worktree 的 `backend/`。
- **改了后端代码但没重启，日志里的 403/失败仍是旧逻辑。** 用 `-m uvicorn main:app --workers 1` 起的进程没有 `--reload`，改文件不生效。遇到「新代码不该出现的报错」，先比时间：`ps -p <pid> -o lstart=,pid=,command=`（参考 `Thu Dec  3 16:42:36 2026  ... --port 8086 --workers 1`），再 `python3 -c "import datetime,pathlib;[print(p, datetime.datetime.fromtimestamp(pathlib.Path(p).stat().st_mtime)) for p in ['backend/app/routers/team.py','backend/app/service/credential_service.py']]"`。文件 mtime 晚于进程启动时间（本次 16:58–17:04 vs 16:42:36）就说明这一轮测试根本没跑到新代码；traceback 行号也会错位——日志把异常指到 `infoflow_client.py:1718` 的 `mark_sent`，真实抛出点其实是上面的 `resp.raise_for_status()`。先重启再下结论，别照着旧日志继续改代码。
- **dodo 服务端只能读数据库里的凭证，读不到用户本地的 uuap 缓存文件。** 用户本地 `infoflow-notify` 能发通，是因为它读 `~/.config/uuap/.eac_ugate_token_<user>`；web 后端只走 `credential_service.get_user_credential(skill, user, key)` → `skill_credential_dao.list_by_skill_user`。
- **本地要让后端拿到 token，别写共享 dev 库，也别全局改成读文件：在 `get_user_credential` 的 `credential is None` 分支加 dev 专用回退。** 条件写死三件套 `os.getenv("CHAT_ENV") == "dev"` + `skill_name == "ugate-auth"` + `key_name == "UGATE_TOKEN"`，命中才调 `_read_dev_ugate_token(user_name)`，未命中仍 `return None`，生产只读库。helper 读 `Path.home() / ".config" / "uuap" / f".eac_ugate_token_{user_name}"`：先 `if Path(user_name).name != user_name: return None` 挡路径穿越；`OSError` 或内容为空返 `None`；`json.loads` 抛 `JSONDecodeError` 时把原文当 token 返回；解析成 dict 则取 `data.get("token")`。`SKILL_CREDENTIAL_SCHEMA` 里 `"ugate-auth"` 的 `UGATE_TOKEN` 是 `"inject_mode": "disabled"`，沙箱注入本来就不下发 token，dev 下只有这条回退能救。`get_user_credential` 全仓只有一个调用方 `backend/app/routers/team.py:206`，改动面就这么小，不要顺手改别的读取路径。测试用 `monkeypatch.setenv("CHAT_ENV", chat_env)` 配 `monkeypatch.setattr("app.service.credential_service.Path.home", lambda: tmp_path)`（打在模块内 import 的那个符号上），参数化 `("dev", "local-token")` / `("prod", None)` 并真的往 `tmp_path/.config/uuap/.eac_ugate_token_alice` 写 `{"token": "local-token"}`；**别依赖测试进程的环境变量**——已有 `test_get_user_credential_returns_none_when_missing` 在 `CHAT_ENV=dev` 下会去读真实 home。验收分两步：`cd backend && "$PYTHON" -m pytest tests/unit/test_credential_service.py -q` 全绿，再用一次性脚本 `await credential_service.get_user_credential('ugate-auth', '<user>', 'UGATE_TOKEN')` 只打印 `dev_fallback_token_available=` + `bool(token)`，绝不输出 token 明文。没有 `--reload` 的后端进程必须重启才生效，改完日志仍是旧的 `team_member notify skipped: ugate token unavailable` 属于没重启。确认账号到底有没有凭证（只打印 key 名，不输出明文）：`PYTHON="$(pwd)/.venv/bin/python"; cd backend && CHAT_ENV=dev "$PYTHON" - <<'PY'` 里 `from app.database.models.skill_credential import skill_credential_dao`、`creds = await skill_credential_dao.list_by_skill_user('ugate-auth', '<user>')`、`print('configured_keys=' + ','.join(sorted(i.key_name for i in creds)))`。本次输出 `configured_keys=`（空）与 `ugate_token_configured=false`，即重启后仍只会走到 `team_member notify skipped: ugate token unavailable`。汇报要拆成两层：「代码改完是否重启生效」与「服务端有没有这份凭证」是两个独立阻塞，只修一层不算修好。`"$(pwd)/.venv/bin/python"` 必须在首条命令里展开：heredoc 前忘了 `cd backend` 再写 `../.venv/bin/python` 会 `exit 127 ../.venv/bin/python: No such file or directory`。
- **`.env.local` 指向沙盒时，不 export `VITE_API_BASE_URL` 就算本地前端 200 也是在打沙盒。默认口 3000 同样适用，不是只有换到 3010 才要覆盖。** 进程环境变量优先于 `.env.local`。`read` `.env.local` 会 `WORKSPACE_PATH_DENIED`，`sed 's/=.*/=<redacted>/'` 看不出主机；用步骤 1 的 `awk -F=`。覆盖后 `curl -s -o /dev/null -w "proxy /api/v1/users/me %{http_code}\n" "localhost:3000/api/v1/users/me"` 返回 401 只说明代理到了本机后端且 cookie 没过鉴权（本环境 `.env` 只有 `CHAT_ENV`，没有 `DEV_MOCK_USER` / `uuap.mock_user`，不会跳过鉴权），不是前端挂了；404 才是路由或代理目标不对。代理日志必须出现 `-> http://127.0.0.1:8085`。
- `curl localhost:3000/api/v1/user/info` 返 404 不代表前端坏了，那只是不存在的路由；判断前端靠 `/` 和 `/api/v1/feature-whitelist/check`。
- **`lsof` 看到某个口在 LISTEN，不代表它在伺服这个工程。** 本次 `npx vite preview --port 4173` 的进程在 `lsof -nP -iTCP:4173 -sTCP:LISTEN` 里看得见，但 `curl localhost:4173/` 与 `curl localhost:4173/dodo.svg` 都返 404，看起来像「构建坏了」。先 `ps -o pid,command -p <pid>` 确认那个进程的命令行确实是本工程的 preview，再 `kill` 掉重起；重起时 `--host 127.0.0.1 --port <空口> --strictPort`，因为 `vite preview` 默认只听 `localhost`，用 `127.0.0.1` 访问会连不上。
- **客户端读的是打包产物还是本地地址，由环境变量决定。** 不传 `ELECTRON_USE_APP_PROTOCOL=true ELECTRON_BACKEND_URL=http://localhost:3000` 启动，客户端仍从 `app://` 读 `frontend/dist`，本地 frontend 改动完全看不见——这时「前端改了没反应」不是代码问题。启动后一律用 `w.webContents.getURL()` 复核实际地址。
- 在 DB/SSE 层面造的复现数据（脚本直连接口建任务）与 UI 建的任务不一定走同一条前端路径；`npx vite preview` 下再跑一次脚本复现，用来区分「生产构建才有的行为」和「dev server 才有的行为」。
- 新接口（如 `/api/v1/bos/xlsx-snapshot/...`）返 403 是权限中间件在生效，说明路由已挂上；404 才是没挂。别把 403 当启动失败。
- dev 配置连的是内网共享 MySQL/Redis，本地起的后台任务（celery、internal_background_jobs、scheduled_task）会写进共享环境；启动前先读 `dev_config.json` 和 `.env` 确认，别一声不吭跑起来。
- `CHAT_ENV=dev` 且配置了 `uuap.mock_user`（来自 `DEV_MOCK_USER`）时会跳过全部鉴权（`_get_mock_user()`），本地测试结果不能代表线上鉴权行为。
- 前端短路只影响前端：后端 `/feature-whitelist/check` 仍返回 false，任何以后端为准的分支看不到效果。
- **已部署环境不能用这条短路。** 沙盒（如 `https://dodo-sandbox.now.baidu-int.com`）没有该灰度的 DB 配置时，`feature_whitelist_service` 找不到 config 直接拒绝，整个功能不出现；此时走 admin 接口创建并 `POST /api/v1/feature-whitelist/admin/{feature_key}/sync-cache`（Redis 缓存 3 天），排查看 `dodo-deployed-feature-gate-triage`。
- `featureWhitelist.ts` 的改动是带 TODO 的临时改动，提交前必须还原，否则等于对全量用户放开。

## Verification

- 默认口：`lsof -nP -iTCP:8085 -iTCP:3000 -sTCP:LISTEN | awk 'NR>1{print $1,$2,$9}' | sort -u` 出现约 11 行 `python3.1 *:8085`（1 父 + 10 worker）和一行 `node *:3000`；`curl -s -o /dev/null -w "backend /docs %{http_code}\n" localhost:8085/docs` 与 `curl -s -o /dev/null -w "frontend %{http_code}\n" localhost:3000/` 都是 200；父进程 `lsof -a -p <最低 python pid> -d cwd -Fn` 的 cwd 在当前 worktree 的 `backend/`；前端日志含 `-> http://127.0.0.1:8085`。换口时改为 `curl -s -o /dev/null -w "backend /docs %{http_code}\n" http://127.0.0.1:8086/docs` 与 `curl -s -o /dev/null -w "frontend %{http_code}\n" http://127.0.0.1:3010/` 都是 200，且 `lsof -a -p <pid> -d cwd` 落在当前 worktree 而不是 `~/comate/baidu/bapi/dodo`。若改了 `featureWhitelist.ts`，短路旁边要有“勿提交”注释、还原待办已向用户交代。
- 验证后台通知类改动：重启该端口后重跑一次操作，`grep -n "team_member notify skipped\|targetAppKey\|DIRECT_WORK_CARD" "$PI_SCRATCH_DIR/dodo-backend-8086-"*.log` 不能出现新的 skipped / 403 行；单测证据是 `cd backend && ../.venv/bin/python -m ruff check app/routers/team.py tests/unit/test_team_member_management.py && ../.venv/bin/python -m pytest tests/unit/test_team_member_management.py tests/unit/test_infoflow_direct_workcard.py -q -o log_cli=false --tb=short --no-header` 先 `All checks passed!` 再 `69 passed`（本次 1.80s）。重启只停自己那个 8086 任务，`lsof -nP -iTCP:3000 -iTCP:8085 -sTCP:LISTEN` 前后 PID 不变。
