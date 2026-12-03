---
name: npm-before-lockfile-build-window-pinning
description: Use when a rebuilt bundle's JS hash changes between builds and transitive deps drifted.
tags: ["npm", "reproducible-build", "vite", "自习"]
---

# 用构建窗口时间点重钉 lockfile，让构建可复现

当一份「应该逐字节可复现」的前端工程连续两次构建产出不同的 chunk 名时，先怀疑传递依赖解析到了原包构建窗口之后发布的版本，用 `npm install --before=<ISO 时间>` 重建 lockfile 把整棵依赖树拉回那个时间点。它不解决源码差异、不解决 vite/rollup 大版本差异，也不替你判断某个包该不该升级。

## 何时使用

- 触发语：「同一份源码构建出来的 JS 每次都不一样」「A3 临时构建与 dist 不一致」「hash 变了但 git status 是干净的」。
- 从 bundle 里还原出来的工程：直接依赖能从 bundle 里的版本字符串取证，传递依赖只能靠时间点推断。
- Don't use for：源码刚改过导致 hash 变化、CSS/HTML 字节门失败、单测失败、dev 模式下的 HMR 差异。

## 工作流程

1. 先确认真的不确定。连续两次原地构建，比对 chunk 名：
   `cd src && for i in 1 2; do npx vite build --logLevel warn >/dev/null 2>&1; ls dist/assets | grep "index-.*js"; done`
   参考：两次都是 `index-Bsd-P_Hw.js`（原地确定），但同一份源码的冷拷贝目录产出 `index-hC5unNzd.js` —— 换目录就变，说明不是时间也不是并发，而是依赖解析。
2. 归一化 chunk 名后再 diff，否则你只能看到「hash 不同」：
   `node -e 'const n=s=>s.replace(/index-[A-Za-z0-9_-]{8}\.js/g,"index-X.js"); /* 读两个构建产物，打印首个差异偏移与上下文 */'`
   参考差异：`catch(Wz)` vs `catch(Gz)`，以及 `Function.prototype.call`/`apply` 一处是惰性包装、一处是直接赋值 —— **不是源码 bug，是 vendor 版本不同**。
3. 拿到实际打包进去的版本清单：`vite build --sourcemap --outDir $PI_SCRATCH_DIR/smap --emptyOutDir`，遍历 `.js.map` 的 `sources` 读取 `node_modules/<pkg>/package.json`，拼成 `name@version`。参考清单里出现 `qs@6.17.1`、`call-bind-apply-helpers@1.0.2`、`tslib@2.8.1`，全部晚于原 bundle 的构建窗口。
4. 备份而非删除，然后按时间点重解析（`npm ci` 不会重解析，必须先移走 lockfile）：
   `ts=$(date +%Y%m%d-%H%M%S) && cp src/package-lock.json backups/src-package-lock.json.$ts.bak`
   `mkdir -p $PI_SCRATCH_DIR/trash && mv src/package-lock.json $PI_SCRATCH_DIR/trash/ && mv src/node_modules $PI_SCRATCH_DIR/trash/src-node_modules-$ts`
   `cd src && npm install --before=2024-10-25T00:00:00Z --registry=https://registry.npmmirror.com --no-audit --no-fund`
   时间点取「原 bundle 构建窗口的上界」（参考工程从源站 CSS/资产日期推断为 2024-10-14 ~ 11-03，取 `2024-10-25T00:00:00Z`）。
5. 抽查被怀疑的包是否回到窗口内：用 `node -e` 读新 `package-lock.json` 的 `packages` 打印版本。参考：`qs 6.13.0`、`get-intrinsic 1.2.4`、`tslib 2.8.0`、`lodash 4.17.21`、`js-cookie 3.0.5`。
6. 连跑 2–3 次原地构建，chunk 名必须完全一致；再跑两次冷拷贝门 `node scripts/verify-standalone.mjs`（A1 `npm ci --offline`、A2 `vite build`、A3 临时构建与 `src/dist` 逐字节一致）确认 lockfile 自包含。

## 陷阱

- **A3 失败不一定是刚改的那行代码。** 参考：改完文档与反编译器后 A3 报 `文件列表不同：临时 18 个，src/dist 18 个`，实际是 `src/dist` 还是旧构建（`index-hC5unNzd.js`），重新 build 就过；真正的根因是下一次 A3 又失败才查出的传递依赖漂移。
- **两份产物长度只差 151 字节、hash 不同，用 md5 比对毫无信息量。** 必须归一化 chunk 名后逐字符 diff，第一个差异点会直接指向 vendor 代码形状（`get-intrinsic` 的惰性 `Function.prototype.call` 包装 vs 直接赋值）。
- **vite 的 commonjs 插件 `strictRequires: "auto"`** 是否给某个模块加 `__commonJS` 包装取决于模块图与依赖版本，所以不同 node_modules 会产出结构不同的 bundle；看到这层差异先查依赖版本，别怀疑自己还原的源码。
- **`--before` 需要干净解析**：已有 lockfile 时 `npm install --before=...` 不会把已钉死的版本往回拉。旧 lockfile 与 `node_modules` 移到 scratch，不要 `rm -rf`，否则想知道原解析结果就只能重新装。
- **一次绿灯不算复现。** 变确定性必须连续多次（参考：原地 3 次 + 冷拷贝 2 次）都得到同一 hash，并在报告里写清次数。
- 重钉后仍需重跑依赖包内的门（构建、状态、符号映射），因为 vendor 变体可能影响运行时行为；本次重钉后 `src vs mirror` 从 `src-2` 重录为 `src-3` 才拿到最终 197/197。

## 验证

`cd src && for i in 1 2 3; do npx vite build --logLevel warn >/dev/null 2>&1; ls dist/assets | grep "index-.*\.js"; done` 三次输出同一文件名，且 `node scripts/verify-standalone.mjs` 连续两次打印 `RESULT: PASS（A1–A3）`。
