---
name: bundle-teardown-line-number-map
description: Use when reverse-engineering a minified production bundle and every finding needs a stable line number.
tags: ["reverse-engineering", "bundle", "js-beautify", "acorn", "teardown", "自习"]
---

# 混淆 bundle 拆解：钉版本美化建行号坐标，再用行号索引子系统

本流程把线上 minified JS 抓到 `probe/`，先固定可复现的指纹（抓取条件 + sha256），再用**钉死版本**的 js-beautify 展开、用 acorn 确认展开后仍可解析，然后靠「列 0 顶层语句 / 模块 wrapper 行号区间 / 字符串字面量 / DOM 钩子」建坐标系，所有结论都以「文件 sha256 + 行号」引用。它**不**判断能不能照抄（授权与版权结论单独做），也**不**负责按拆解结果重建站点或移植代码。

## 何时使用

- 触发语：「拆一下这个站怎么做的」「这个 three.js / GSAP 场景怎么实现的」「给我架构拆解文档，标行号」。
- 目标是一份线上 webpack/vite 产出的 `/js/*.js`，压缩成单行或极长行，文档里每条结论都要能点回位置。
- Don't use for：拿得到源码仓库（直接读源码更快）；只要交互层面行为、不需要代码证据；要做可运行的重建（那是移植流程，需要另一套门禁）。

## 工作流程

1. 先看 robots.txt 与状态码，再决定批量抓：
   `UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'`
   `curl -sL -A "$UA" -o probe/robots.txt -w 'robots code=%{http_code}\n' https://<host>/robots.txt`
   404 只说明没有该文件，不等于获得授权。
2. 抓首页并判断它是不是动态的（两次抓取间隔 5 秒）：
   `curl -sL -A "$UA" -o probe/a.html -w 'code=%{http_code} final=%{url_effective} redirects=%{num_redirects} time=%{time_total}s\n' https://<host>`
   `curl -sL -A "$UA" -o probe/b.html https://<host>` → `cmp -s probe/a.html probe/b.html && echo BYTE-IDENTICAL`
   不 byte-identical 时不要拿其中一个当唯一真本，把差异（`diff <(fold -w 80 probe/a.html) <(fold -w 80 probe/b.html) | head -20`）写进笔记。
3. 从 HTML 里挑 bundle 下载，带 referer 与 UA，逐个记录状态与大小：
   `curl -s -A "$UA" -e "https://<host>/" -o "probe/bundle-$i.js" -w "bundle-$i code=%{http_code} size=%{size_download} type=%{content_type}\n" "$url"`
   `code=403` 或 `type=text/html` 就是没拿到 JS（不要当成抓到了）。
4. 固化指纹：`shasum -a 256 probe/bundle-1.js probe/bundle-2.js probe/bundle-3.js`，把 sha256 写进笔记首行；后面所有行号只对这份输入有效。
5. 钉版本美化（版本号必须写死，不能用 latest）：
   `npx -y js-beautify@1.15.1 --type js -f probe/bundle-1.js -o "probe/_pretty/<原文件名>.js"`
   紧接 `npx -y acorn@8.14.0 --ecma2022 --silent "probe/_pretty/<原文件名>.js" && echo PARSE_OK`，没有 `PARSE_OK` 就先换 acorn 版本，不要拿半截输出写文档。
6. 建坐标系——不要依赖被压缩的标识符，用四类锚点：
   - 顶层语句：`grep -n -E '^[a-zA-Z_$]' "$F" | head -40`
   - 模块 wrapper 区间：`grep -n -E '^var [A-Za-z0-9_$]+ = VA\(' "$F" | cut -c1-60`（相邻两行之差即该懒加载模块的跨度；同名 wrapper 如 `DK(` 同样处理）
   - 版本指纹：`grep -n -E '__THREE__|"1[5-8][0-9]"' "$F" | head -5 | cut -c1-120`，license banner 用 `grep -n -E '/\*!|@license|Copyright|version: "|VERSION ?= ?"' "$F"`
   - 资源与外部主机清单：`grep -o -E '"[^"]*[.](glb|gltf|riv|ktx2|hdr|exr|png|jpg|jpeg|webp|avif|mp4|webm|json|wasm|drc|bin|woff2?)"' "$F" | sort | uniq -c | sort -rn | head -40`；`grep -o -E 'https?://[a-zA-Z0-9.-]+' "$F" | sort | uniq -c | sort -rn | head -25`
   - DOM 钩子：`grep -n -o -E 'querySelector(All)?\("[^"]+"\)' "$F" | sed -E 's/querySelector(All)?\("//; s/"\)$//'`
7. 文档写完后**批量**核对全部引用，别靠手点：先建一张 `行号<TAB>期望 token` 的 TSV（`cat > "$PI_SCRATCH_DIR/refs.tsv" <<'EOF'`，逐行写 `41<TAB>function ED`、`6121<TAB>3.13.0`、`46500<TAB>1.1.20`），再逐行 `awk -v s=<行号> 'NR==s' "$F"` 取出该行与 token 比对，命中计数、未命中打印 `MISS L<行号>: <token>`，末尾打印 `194/195 refs matched` 这样的汇总。token 只能选不会漂移的串：版本号、`__THREE__`、错误信息（如 `must provide a valid bitmap font`）、函数名、配置值；不要用压缩后的 `VA`/`DK`/`BZ`。

8. 写文档时每条结论后面跟「行号 + 该行前 120 字」，例如 `:5044`、`:33680`；单条抽查用
   `awk -v s=<行号> 'NR>s && NR<=s+3 {print NR": "substr($0,1,120)}' "$F"`，确认该行确实还是你以为的那句。
8. 交付结构：指纹（URL/sha256/日期）→ 区段地图（vendor 岛 vs 应用区，第三方库及版本）→ 子系统（启动与路由、滚动与动画、3D、着色器、状态机、DOM 约定）→ 已知缺口。

## 陷阱

- **行号只对某一版输入成立。** 重新 `curl` 一次 bundle 就是另一个 sha256，旧的 `:33680` 立刻失效；文档里必须同时出现「sha256 + 行号」，重新美化后要重新核对。
- **换 js-beautify 版本会整体错行。** 必须写死 `js-beautify@1.15.1`；只在命令行敲 `js-beautify` 会随最新版换缩进与折行规则。
- **美化成功 ≠ 可解析。** 缺 `PARSE_OK` 说明展开产物已经破坏语法（常见于带 `import.meta` 或 legacy 语法的块），此时行号可读但结构不可信。
- **压缩标识符不能当模块名写进文档。** `VA`、`DK`、`BL` 这类名字每次构建都会变；要引 `grep -n -E '^var <name> = VA\('` 得到的**行号区间**，或引字符串字面量/选择器。
- **文件名里的 `+` 要加引号。** 如 `probe/_pretty/lando-by-OFF+BRAND.05.js`，不加引号在 `grep`/`awk` 里会被当正则量词，命令看起来跑通但匹配为空。
- **esbuild 产物的区段边界只能是近似的。** 文件头四个运行时助手（`__toESM/__commonJS/__export/__esm`）之后，模块都包在惰性初始化闭包 `VA(() => {…})` 里，而 `class`/`function` 声明会被提升到顶层，应用类会夹进 vendor 段（本次资产管理类 `BZ` 落在 three 加载器区间 L41237）。区段地图写成「行区间 + 主要内容 + 归属」，把混合段直接标「混合」，不要硬切一条干净边界。
- **一条 `MISS` 不等于文档写错。** 批量核对报 `MISS L30158` 时，先看 token 是否落在所标区间外一行——本次 `high-performance` 在 L30159，文档标 `L30158–30161` 本身正确，改的是检查 token，不是文档。只有区间确实不含该 token 才回头改引用。
- **`code=200` 不代表拿到了 JS。** CDN 对不存在的 chunk 会回 `200` + `text/html`；看 `%{content_type}` 与 `size_download`。
- **首屏 HTML 是动态拼的。** 两次抓取不一致时，HTML 里的 bundle 列表可能缺懒加载 chunk；以网络面板/`drop` 出来的 chunk 名为准，别宣称「只有这些文件」。
- **不要把拆解写成照抄清单。** 行号引用用来解释机制，代码片段保持极短（几行、解释必需）；素材、logo、字体、模型不落地到仓库。

## 验证

文档里引用的每个行号都能用 `awk -v s=<行号> 'NR==s' "$F"` 复现出同一句代码（或该行前 120 字一致），且文档首行的 sha256 与 `shasum -a 256 "$F 的原始 bundle"` 输出一致；`probe/_pretty/` 下每个文件都在 `acorn --ecma2022 --silent` 下打印 `PARSE_OK`；批量核对脚本要输出 `MISS` 清单与命中计数，每条 `MISS` 都必须给出结论（token 写错 / 区间标错 / 删除该结论），不能留未解释的未命中。
