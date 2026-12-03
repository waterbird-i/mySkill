---
name: dodo-deployed-feature-gate-triage
description: Use when a deployed dodo sandbox loses a gated feature such as Excel quoting and you must tell gate from build.
tags: ["dodo", "feature-whitelist", "sandbox", "deploy", "自习"]
---

# 已部署环境里「功能没出现」：先分清设计没做、灰度没配、还是构建太旧

用户说「沙盒上既不能引用 excel 也不能在线编辑」时，本流程把问题拆成三层：组件本身是否只读（设计层）、`feature-whitelist` 灰度是否命中（配置层）、部署的 ref 是否包含后端新路由（构建层），每层都给可执行的判定命令。它**不**替用户登录沙盒做浏览器验证，也**不**把「灰度没配」当成代码 bug 去改前端；本地 dev 短路请走 `dodo-local-dev-stack-start`。

## 何时使用

- 触发语：「沙盒里功能用不了」「我已经部署了但引用/预览不生效」「线上/预发为什么没有这个新功能」。
- 现场特征：新功能挂在 `FeatureKey` 灰度后面（本次 `xlsx-sheet-viewer`），代码里有「未命中 → 回退旧组件」的判定链，部署环境是 `https://dodo-sandbox.now.baidu-int.com/...` 这类共享沙盒。
- Don't use for：本地 dev server 起栈与本地短路（`dodo-local-dev-stack-start`）、Univer 查看器本身的接入实现（`univer-readonly-xlsx-viewer`）、纯前端 bug 复现。

## 工作流程

1. 先读组件 README 与入口回退链，把「设计上有没有这个能力」钉死，再谈环境：
   `grep -rn "只读\|readonly\|ReadOnly" frontend/src/components/FileViewer/XlsxSheetViewer/README.md`
   本次结论：它是**只读**查看器，`getWorkbookPermission().setReadOnly()` 拦截撤销/重做，提示统一成「当前为只读预览，如需修改请框选后引用给 dodo」。所以「不能在线编辑」是没做这个功能，不是部署问题——不要建议用户去排灰度。
2. 找灰度 key 与使用点，别靠记忆：
   `grep -rn "xlsx-sheet-viewer" frontend/src`
   常量落在 `frontend/src/components/FileViewer/constants.ts:22`：`export const XLSX_VIEWER_FEATURE = 'xlsx-sheet-viewer';`；ment 型在 `frontend/src/interface/featureWhitelist.ts` 的 `FeatureKey` 联合里新增一项。
3. 把入口判定抄成清单，每条都是「回退到旧 `ExcelViewer`」的理由，用户看到的症状都是「旧界面、不能框选引用」：
   - 灰度 `xlsx-sheet-viewer` 未命中或接口失败；
   - 文件不是带 `bosKey` 的 `.xlsx` / `.xlsm`（`.xls`、本地文件、云盘文件都算）；
   - `GET /bos/xlsx-snapshot/{bosKey}` 返回 `null`（超 20 MB、解析失败、超时）或请求报错；
   - Univer 初始化或建表失败（`onUnavailable`）。
4. 读后端灰度判定，别猜默认值：
   `sed -n '215,270p' backend/app/service/feature_whitelist/service.py`
   要点：Redis key 是 `cfg:feature:whitelist:{feature_key}`（`RedisKeys.get_feature_whitelist_config_key`），`hgetall` 为空就回源 DB；`_load_feature_config` 返回 `None` 时**直接拒绝**（`logger.info("...No config found in DB, denied...")`）；只有配置存在且 `config.get("is_enabled") == "0"` 才是全量放行。新功能在新环境里「谁都没权限」是预期行为。
5. 灰度写入与缓存：缓存 3 天（key 同上）；直接改 DB 不会立刻生效，必须 `POST /api/v1/feature-whitelist/admin/{feature_key}/sync-cache`；创建走 `POST /api/v1/feature-whitelist/admin`，修改走 `PATCH /api/v1/feature-whitelist/admin/{feature_key}`。
6. 核对部署的 ref 是否包含所需提交，不要把「我已经部署了」当证据：
   `git diff <旧ref> <新ref> -- backend/app/routers/bos_proxy.py | head -90`
   `git show --stat --format='%s' <新ref> | grep -E "frontend" | head -40`
   看 `@router.get("/xlsx-snapshot/{bos_key:path}")` 与 `_check_xlsx_read_access` 是否在该 ref 内；后端缺这条路由时前端请求 404 并静默回退。
7. 交给用户的验证要写成具体请求，不是「看一下 Network」：
   - `feature-whitelist/check?feature_key=xlsx-sheet-viewer` 看 `data.has_permission`；
   - 是否发出 `GET /bos/xlsx-snapshot/...`，以及状态码与 `data` 是否为 `null`。
8. 报告里显式声明「未登录沙盒验证，结论来自源码」，并把每层「不满足的后果 + 怎么判断」列成表，不会覆盖没验证的部分。

## 陷阱

- **「功能没做」与「部署不对」是两种相反结论。** README 写「只读」就是没做在线编辑，别让用户去排灰度；反过来，只读是真的、但框选引用失效，往往只是灰度或版本，不要把用户的两个抱怨合成一个原因。
- **`config is None` 是拒绝而不是放行。** 把「沙盒里没这条配置」误读成「默认全开」会得出完全相反的建议；全量放行的条件是 `is_enabled == "0"` 且配置存在。
- **`/api/v1/feature-whitelist/check` 不能证明沙箱一定生效。** 仓库文档（`backend/app/doc/灵盾/环境变量更新.md`）写明这个通用判断 `is_enabled=0` 会直接返回有权限、且始终忽略部门配置；要证明具体分支，得看它自己的判定路径。
- **403 与 404 语义不同。** 新接口 403 是权限中间件生效（路由已挂上、只是没权限），404 才是路由不存在（部署的是旧版本）。把 404 当权限问题会白查一轮。
- **直接改 DB 后忘记 `sync-cache`。** Redis 缓存 3 天，改完立刻截图给别人看会看到旧结果。
- **本地短路对已部署环境无效。** `frontend/src/regions/featureWhitelist.ts` 里临时 `return true` 只影响本地 dev server，不能作为沙盒的修复方案。
- **看到 `setReadOnly()` 就认为用户误操作。** 只读是设计约束（为了框选引用而不是编辑），报告里要点明需要另开需求。

## 验证

只有在用户贴回的 `feature-whitelist/check?feature_key=xlsx-sheet-viewer` 响应中 `data.has_permission` 为 `true`，**且** `GET /bos/xlsx-snapshot/{bosKey}` 返回非 `null` 的 `data` 时，才能说「这个环境应当支持框选引用」；否则报告必须点名失败的那一层（灰度未命中 / 部署 ref 缺路由导致 404 / 快照为 `null`），并保留「未在沙盒验证」的声明。
