---
name: generated-image-map-pixel-verification
description: Use when script-generated texture maps must be proven visible and distinct before wiring into a 3D scene.
tags: ["assets", "png", "verification", "threejs", "自习"]
---

# 脚本生成的贴图组：先按像素证明，再进 3D 场景

`node scripts/gen-assets.mjs` 这类脚本跑完只证明「文件写出来了」，不证明 color / depth / alpha / normal / roughness / shadow 各自承载了正确信息。本流程是：先直接探测生成源（SDF/几何函数）的形状，再把 PNG 当数据解码、在语义点上逐图取色比对，最后才把贴图接到场景里。它**不**判断美术好不好看，也**不**替代真机/浏览器里的最终观感确认。

## 何时使用

- 触发语：「生成 hero 的贴图」「跑一下 gen-assets」「这几张 png 看着不对」「页面里模型像一块黑板」。
- 现场特征：一个 Node 脚本用 raymarch/SDF 或 canvas 程序化生成一组 PNG（本次 `public/gl/portrait/high/{color,shadow,depth,alpha,normal,roughness}.png` 与 `low/`），随后被 three.js 材质消费。
- Don't use for：用户提供的照片或第三方素材（没有生成源可探测）、纯 CSS/SVG 图标、canvas 运行期黑屏排查（那看 canvas-smoke-test-frame-sampling）。

## 工作流程

1. 先跑脚本并记录耗时与产出尺寸，别只看 exit 0：
   `cd <app> && time node scripts/gen-assets.mjs && ls -la public/gl/portrait/high public/gl/portrait/low | awk '{print $5, $9}'`
   两个 tier 的尺寸写在脚本里（本次 `const TIERS = { high: [768, 960], low: [384, 480] }`），尺寸对不上说明 tier 参数没生效。
2. 分离「形状错了」和「渲染错了」：直接对生成源的 SDF 做截面探测，不经过 PNG。本次逐行求命中的 x 范围：
   `node -e "import('./scripts/lib/bust.mjs').then(({sdf}) => { for (const y of [1.05, 0.62, 0.0, -0.6]) { let minx=9,maxx=-9; for (let x=-1;x<=1;x+=0.01){let t=0,hit=false;for(let s=0;s<120&&t<4;s++){const d=sdf(x,y,2-t);if(d<0.0008){hit=true;break}t+=d} if(hit){minx=Math.min(minx,x);maxx=Math.max(maxx,x)}} console.log('y',y.toFixed(2), minx<9?'x '+minx.toFixed(2)+'..'+maxx.toFixed(2):'none') } })"`
   头顶（y 大）应窄、胸口（y 负）应宽；某行打印 `none` 就是形状被裁掉了。
3. 把一组图丢进一个临时 HTML 里看，产物放 scratch 目录而不是仓库里：
   `mkdir -p "$PI_SCRATCH_DIR/portrait" && cp public/gl/portrait/high/*.png "$PI_SCRATCH_DIR/portrait/"`，再写 `index.html`（深色底 `#444`，每张 `width:300px`）用 `BrowserPreview` 打开。
4. 用浏览器按语义点取色，一次拿到多张图的同一批点：
   `plugin_pi_browser_Browser {"action":"evaluate","expression":"(async () => { const out={}; for (const name of ['color','shadow','depth','alpha','normal']) { const img=[...document.images].find(i=>i.src.endsWith(name+'.png')); await img.decode(); const c=document.createElement('canvas'); c.width=img.naturalWidth; c.height=img.naturalHeight; const g=c.getContext('2d'); g.drawImage(img,0,0); const pts={face:[384,290],cheek:[330,330],chest:[384,760],band:[384,680],bg:[40,60],neck:[384,450]}; out[name]={}; for (const [k,[x,y]] of Object.entries(pts)) out[name][k]=Array.from(g.getImageData(x,y,1,1).data).slice(0,3).join(','); } return JSON.stringify(out) })()"}`
   判定：`alpha.bg` 必须是 `0,0,0`（背景透明）、`alpha.face` 是 `255,255,255`；`color.face` ≠ `color.bg`；`normal` 在正面点接近 `128,128,255`；`depth` 在脸和胸口必须不同。
5. 想在 CI/无浏览器环境复核，就走纯 Node：`scripts/lib/png.mjs` 里用 `inflateSync` 解 IDAT，只接受 8-bit 非隔行、`colorType` 2 或 6，再统计「不同颜色数」与「最常见颜色占比」。整帧只有一种颜色或占比 > 0.9 就是空图/纯色图，哪怕它有几百 KB。
6. 需要端到端截图时用 Node 全局 `WebSocket` 直连 CDP，不引入 puppeteer：
   `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --remote-debugging-port=9334 --user-data-dir=$TMPDIR/kestrel-probe-XXXX`，`spawn` 拉起后读 `http://127.0.0.1:9334/json` 取 target，再发 `Page.captureScreenshot`，截图交给第 5 步的解码器做帧普查。
7. 以上全绿才把贴图接进材质；报告里写每张图的采样结论，而不是「生成了 12 个文件」。

## 陷阱

- **`ls` 有字节数、`file` 说是 PNG，都不等于有内容。** 纯色或全透明 PNG 同样几十 KB。必须按像素/颜色统计判断。
- **只看 color 一张图。** depth/alpha/normal/roughness 全错时 color 依然好看；必须同一批语义点跨图比对，尤其 alpha 的背景值（不是 0 就是遮罩画反了）。
- **拿 CSS 显示尺寸当图尺寸。** `img.naturalWidth / naturalHeight` 才是原图坐标；本次 high 是 768×960，页面上只有 300px 宽，用显示尺寸取点会取错位置。
- **在 `img.decode()` 之前 `getImageData`。** 未解码完取到的是全 0，看起来像「整张透明」；每张图 `await img.decode()` 后再画到 canvas。
- **把浏览器探测当形状验证。** 页面上「有点像人」不能证明 SDF 正确；第 2 步的截面范围才是形状证据，两者都要。
- **让脚本依赖外部照片或第三方素材。** 本次主体是 SDF 现造的虚构半身像，正是为了不引入版权素材；不要为了「更像」去下载图片。
- **把临时预览物写进仓库再决定。** 预览 HTML、截图、探针脚本放 `$PI_SCRATCH_DIR`，只有 `public/gl/...` 的产物才该进版本库。

## 验证

第 4 步的 JSON 同时满足：`alpha.bg` 为 `0,0,0`、`alpha.face` 为 `255,255,255`、`color.face` 与 `color.bg` 不同、`normal.face` 落在 `128±20,128±20,255±10`、`depth.face` ≠ `depth.chest`；且两个 tier 的 PNG 实际像素尺寸等于脚本里的 `TIERS`（high 768×960 / low 384×480）。
