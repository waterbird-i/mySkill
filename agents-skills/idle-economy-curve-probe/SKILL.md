---
name: idle-economy-curve-probe
description: Use when idle-game balance constants change and the progression curve must be measured with a fake clock.
tags: ["idle-game", "balance", "simulation", "economy", "自习"]
---

# 假时钟跑曲线，再用 sed 副本试别的常量

用和线上同一条 `settle` / 购买逻辑，在假时钟上打印“段位 / 累计门槛 / 首次到达 / 本档耗时”表，断言离岗封顶这类设计规则，并靠在 scratch 目录里 sed 出一份改过常量的模块副本来对比不同参数。它不靠手算预估、不重写一份经济模型做测试、也不替用户决定平衡值。

## When to Use

- 触发词：“曲线退化了没”、“改完数值多久到下一档”、“跳槽第 2 轮多久”、“离岗封顶还够不够买下一件”、“PRESTIGE_STEP 调多少”。
- 一次改动多个经济常量（产出、价格、段位门槛、跳槽倍率），需要一张表向用户交代而不是拍脑袋。
- Don't use for：UI 动画/渲染（那归 smoke）；线上真实时长分布（那要看打点数据，不是模拟）。

## Procedure

1. 用生产代码跑，不复制逻辑：把 `src/economy.js` 里真正的 `settle` 拉进 `node` 测试，假时钟按目标时长一次推完（`E.settle(state, t)`），每档记录首次达到的刻度，输出“首次到达”和“本档耗时”两列差值。
2. 表至少四列，参考输出：`实习生 0 开局 —` / `正式员工 1.3万 6 分 4 分` / `摸鱼合伙人 180亿 8 小时 2 分 3 小时` / 末行 `八件满级 311亿 11 小时 16 分 3 小时 14 分` 与 `终局产出 117万/秒`。
3. 断言设计规则而不是具体秒数：一次离岗封顶 `4h × 40%` 折合 `1 小时 36 分` 在线产出，任何时刻的“下一件”都在这条线以内；跳槽后第 2、3 轮同样成立。
4. 想试别的常量，别改源码（源码要提交）：
   `cd $PI_SCRATCH_DIR && sed 's/const PRESTIGE_STEP = 0.25;/const PRESTIGE_STEP = 1 \/ 12;/' /Users/liancong/moyu-idle/src/economy.js > econ12.js && sed "s#/Users/liancong/moyu-idle/src/economy.js#$PI_SCRATCH_DIR/econ12.js#" probe.js > probe12.js && node probe12.js`
   参考：`PRESTIGE_STEP = 0.25`（即 `1 + 0.25 × 简历点`）每轮到合伙人 8 小时 2 分 / 4 小时 1 分 / 2 小时 40 分；换成 `1 / 12` 是 6 小时 2 分 / 4 小时 49 分。
5. 两组数字并列写进 README，然后把选择权交回用户，别自己改常量：实测比方案预估快（方案估第 2 轮约 6 小时、第 3 轮约 4.5 小时），这件事本身就是结论。
6. 计数用于向用户汇报：`node test/economy.test.js | grep -c "✓"` → `24`，`node test/pet-art.test.js | grep -c "✓"` → `9`。

## Pitfalls

- `grep -c "✓"` 数的是“打印了多少项”不是“过了多少项”。结论只看 `npm test 2>&1 | grep -E "✗|通过|失败"` 里的 `全部通过` / `N 项未通过`。
- 一次 flaky 不等于坏了。`读数隐藏时不跑补间动画 ({"rolling":false,"readoutHidden":false})` 挂过一次、随后两次全绿——测试时鼠标正停在窗口上触发了悬停。先 `for i in 1 2; do npm run smoke 2>&1 | grep -E "✗|自检|未通过|窗口 "; done` 复跑两次再决定动不动代码。
- 手算不可信：方案说第 2 轮约 6 小时，实测 4 小时 1 分。要么跑表，要么在 README 里标“未测”。
- sed 按常量声明原文替换（`const PRESTIGE_STEP = 0.25;`）；重命名或改成对象字段后它静默不替换，副本跑的仍是旧值。先 `grep -n PRESTIGE_STEP src/economy.js` 确认命中。
- debug 构建的 CPU/RSS 与 release 差一个量级，别混进同一张表：`ps -o rss,%cpu` 每 5 秒采样、共 5 分钟，宿主进程加它的 WebKit 子进程（WebContent / GPU / Networking）一起算，并在表里标清 debug/release 与空闲/交互后（参考值：debug 空闲 平均 103 MB、CPU 0.01%）。

## Verification

- `node test/economy.test.js` 结尾为 `全部通过`，曲线表里仍有 `八件满级 311亿` 这一行，且 README 引用的到达时间与本次输出逐字一致（改过常量时是两组数字并列，不是只留预估）。
