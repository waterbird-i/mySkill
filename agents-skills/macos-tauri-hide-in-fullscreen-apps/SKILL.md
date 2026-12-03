---
name: macos-tauri-hide-in-fullscreen-apps
description: Use when a Tauri macOS floating window still shows over fullscreen apps despite a hide toggle.
tags: ["tauri", "macos", "objc2", "window", "自习"]
---

# Tauri macOS 浮窗「全屏应用里隐藏」失效的定位与改法

当菜单栏（Accessory）Tauri 应用的「全屏应用里隐藏」开关不起作用时，本流程是：核对 tao 对 collection behavior 的实际处理 → 判定仅去掉 `FullScreenAuxiliary` 为何不够 → 改成后台轮询「浮窗所在屏是否被别人的全屏窗口占满」并用主线程隐藏/恢复。它**不**管 Windows/Linux，不涉及打包签名（见 `tauri-macos-adhoc-dmg-build`），也**不**替你在真机上按 ⌃⌘F 验证——那一步必须留给用户。

## 何时使用

- 触发语：「全屏应用里隐藏不管用」「浮窗还盖在全屏的 Keynote 上」「菜单勾上了但还是浮在最前面」。
- 现场特征：Tauri 2 + `objc2-app-kit`，`app.set_activation_policy(tauri::ActivationPolicy::Accessory)`，`.always_on_top(true).visible_on_all_workspaces(true)`，代码里已有 `behavior &= !NSWindowCollectionBehavior::FullScreenAuxiliary;` 之类的写法。
- Don't use for：窗口贴不了屏幕顶边（那是 `allow_above_menu_bar` 里覆写 `constrainFrameRect:toScreen:`）、屏幕共享时不可见（`sharingType`）、纯打包/dmg/签名问题。

## 工作流程

1. 先读现有实现，别从开关名反推机制：`grep -n "join_fullscreen_spaces\|hide_fullscreen\|collectionBehavior" src-tauri/src/main.rs`。本次现场是 `join_fullscreen_spaces(win, show_in_fullscreen)` 里 `behavior |= CanJoinAllSpaces;` 再按 `show_in_fullscreen` 加/去 `FullScreenAuxiliary`。
2. 核对 Tauri/tao 自己会不会把标记加回来：
   `cd ~/.cargo/registry/src/index.crates.io-*/ && grep -rn "FullScreenAuxiliary\|CanJoinAllSpaces" tao-*/src/platform_impl/macos/*.rs`
   本次 tao-0.37.2 只命中两条：`window.rs:1509: collection_behavior |= NSWindowCollectionBehavior::CanJoinAllSpaces;` 与 `1511: &= !...CanJoinAllSpaces;`。结论是可证实的：`visible_on_all_workspaces(true)` 只切 `CanJoinAllSpaces`，与全屏 Space 无关，也不必去关它（关了窗口会从所有桌面消失）。
3. 写清根因假设：Accessory 激活策略 + `CanJoinAllSpaces` 的窗口仍会被 macOS 带进全屏 Space，所以只去掉 `FullScreenAuxiliary` 不生效。必须标明这是**源码 + 行为推断**，不是真机复现出来的结论。
4. 改成主动检测，不再依赖 collection behavior。后台线程按 `const FULLSCREEN_POLL: Duration = Duration::from_millis(500);` 轮询：取浮窗中心点（复用已有 `bounds()`），换算到所在屏的工作区（`work_areas()` 里已按 `scale_factor()` 把物理像素转成逻辑坐标，CoreGraphics 用的是逻辑点），判断这块屏上是否有**别的应用**的普通层窗口正好占满整屏——全屏窗口会盖住菜单栏区域，普通置顶窗不会。只读窗口几何、层级与 owner pid，不要截屏（需屏幕录制权限，500ms 一次代价过高）。
5. 状态机收窄副作用：缓存 `let mut was_fs = false;`，只在 `fs == was_fs` 变化时动作；进入全屏时仅当 `win.is_visible().unwrap_or(false)` 为真才 hide 并 `fs_hidden.store(true, Ordering::SeqCst)`；离开全屏时 `if shared.fs_hidden.swap(false, Ordering::SeqCst) { let _ = win.show(); }`，绝不无条件 show。
6. 窗口操作必须回主线程：`let handle = app.clone(); let _ = app.run_on_main_thread(move || apply_fullscreen_hide(&handle, fs));`，在 `apply_fullscreen_hide` 末尾调 `refresh_tray(app)` 让菜单文案跟着变。
7. 尊重用户操作：`show_window` / `hide_window` 开头都加 `app.state::<Shared>().fs_hidden.store(false, Ordering::SeqCst);`，用户在全屏期间自己用热键或菜单显示/隐藏过，出全屏就不再替他放回来。
8. 接线与退出：轮询循环里 `if shared.quitting.load(Ordering::SeqCst) { return; }`；启动位置放在 `create_tray(app)?;` 之后（smoke 分支在那之前已 `return Ok(())`，自检天然不跑这段）。
9. 编译与自检，保留真实退出码：
   `cd src-tauri && cargo build 2>&1 | grep -E "^(error|warning)|-->|^\s+\|" | head -40; echo "exit=${PIPESTATUS[0]}"` → 只接受 `exit=0` 且 grep 无输出；
   `npm run smoke 2>&1 | tail -15` → `P0 自检全部通过（32 项）`。
10. 交付说明写明边界：`cargo build` 与 32 项自检都不覆盖全屏检测（watcher 在 smoke 分支之后才启动），请用户手动按 ⌃⌘F 验证，并列出改动的单文件。

## 陷阱

- **去掉 `FullScreenAuxiliary` 看起来像修好了。** 函数返回 true、编译通过、`window.json` 里 `hideInFullscreen` 也写进去了，但窗口照旧浮在全屏 Space 上。「设置成功」不是「行为正确」的证据，必须回到第 4 步去实际检测全屏状态。
- **把 `visible_on_all_workspaces(true)` 当成元凶或解药。** tao 里它只切 `CanJoinAllSpaces`（`window.rs:1509/1511`），跟全屏无关；关掉它副作用更大（窗口不在任何其他桌面显示）。
- **在工作线程里直接 `win.hide()`。** AppKit 窗口操作必须主线程，走 `run_on_main_thread`；这跟 `register_power` 里因 modal panel 走 dispatch2 是两种不同理由，别混用。
- **出全屏时无条件 `win.show()` 的回归。** 用户可能在进入全屏前就用热键藏了窗，回来后凭空冒出来；只有 `fs_hidden` 标记为真才恢复。
- **用像素/截图判断全屏。** 需要屏幕录制权限，用户多半不会给；窗口列表的几何与层级足够了。
- **自检全绿不等于修好。** `if smoke { ... return Ok(()) }` 在 `watch_fullscreen(app)` 之前，32 项里没有一项覆盖这条路径。报告里必须写「未手动验证」，不能写「已修复」。
- **别顺手删掉原来的 collectionBehavior 代码。** `CanJoinAllSpaces` 决定「在所有桌面显示」，与轮询隐藏不冲突，删了会破坏既有行为。
- **新增 crate 前先看 `Cargo.lock`。** `objc2` / `objc2-app-kit` / `objc2-foundation` / `block2` / `dispatch2` 通常已在 `[target.'cfg(target_os = "macos")'.dependencies]` 里；要解析窗口列表（`NSArray`/`NSDictionary`）优先在现有 crate 的 features 上加，别在离线环境 `cargo add` 新依赖。

## 验证

`cd src-tauri && cargo build` 的 `exit=0` 且 grep 无 `error`/`warning`，`npm run smoke` 打印 `P0 自检全部通过（32 项）`；真机侧：菜单栏勾选「全屏应用里隐藏」后对任一应用按 ⌃⌘F，浮窗应在约 0.5 秒内消失、退出全屏后自行恢复，且中途用手动热键藏过则不自动恢复。用户确认之前，报告里这条只能写「未手动验证」。
