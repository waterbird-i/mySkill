---
name: uzi-stock-analysis
description: Use when the user asks to analyze an A-share, HK or US stock with UZI-Skill (游资 Skill): deep report, investor panel, hot-money/LHB, trap check, versus, portfolio or daily screen.
tags: ["自习"]
---

# UZI-Skill 个股分析（本地安装版）

上游仓库 https://github.com/wbh604/UZI-Skill （MIT，v3.9.4，commit 3dc556b）。
代码装在 `~/.local/share/uzi-skill`，Python 3.12 虚拟环境在 `~/.local/share/uzi-skill/.venv`（系统 python3 是 3.9，不要用）。

## When to Use
- 用户要分析某只股票：「分析贵州茅台」「看看 AAPL」「00700.HK 能买吗」
- 要某一派投资人视角：游资 / 价值 / 成长 / 量化 等
- 多股对比、组合体检、每日游资筛选
- 「群里老师推荐的票」→ 杀猪盘检测

## Procedure
所有命令都在仓库根目录执行，并关闭后台更新检查：

```bash
cd ~/.local/share/uzi-skill
export UZI_NO_UPDATE_CHECK=1
PY=.venv/bin/python

$PY run.py 600519.SH --no-browser                 # 默认 medium，5-8 分钟
$PY run.py 贵州茅台 --depth lite --no-browser       # 1-2 分钟快扫
$PY run.py AAPL --depth deep --no-browser          # 15-20 分钟，含多空辩论
$PY run.py 00700.HK --school F --no-browser        # 只看游资派（A价值 B成长 C宏观 D技术 E中国价投 F游资 G量化 H科技领袖 I Serenity）
$PY run.py --versus 600519.SH 000858.SZ --no-browser   # 2-4 只横向对比
$PY run.py --portfolio /abs/path/holdings.csv --no-browser  # CSV 列 ticker,weight,note
$PY run.py --screen daily --mode close --no-browser        # A+港股每日筛选
$PY run.py 600519.SH --from-modeling --no-browser          # 复用已抓数据只重算报告
```

运行时间长，Bash 调用给足 timeout（lite 300s，medium 900s，deep 1800s）。

输出在 `skills/deep-analysis/scripts/reports/<代码>_<日期>/`：
- `full-report-standalone.html` 完整报告（单文件可直接打开）
- `share-card.png` 分享卡、`war-report.png` 战报横图

细分工作流按需读取：
- 深度研究 / 估值 / IC memo：`skills/deep-analysis/SKILL.md`
- 投资人评审团：`skills/investor-panel/SKILL.md`
- 龙虎榜 / 游资席位：`skills/lhb-analyzer/SKILL.md`
- 杀猪盘检测：`skills/trap-detector/SKILL.md`
- 具体命令（dcf、comps、earnings 等）：`commands/*.md`

## Pitfalls
- 不要用系统 `python3`（3.9），依赖装在 `.venv`。
- 不要随手加 `--remote`：会把报告通过 Cloudflare Tunnel 暴露到公网；`--install-cloudflared` 会改系统，都要先问用户。
- 不加 `--no-browser` 会尝试自动打开浏览器。
- 脚本结果是数据和打分工具，不是投资建议；回复里不要编造数字，只引用脚本输出。
- 上游的 `hooks/session-start` 会联网检查更新，本安装未启用 hook。
- 更新：`cd ~/.local/share/uzi-skill && git pull`（浅克隆，必要时加 `--unshallow`），然后 `uv pip install --python .venv/bin/python -r requirements.txt` 补依赖。

## Verification
- 命令 exit 0，且日志末尾出现 `✅ 完成!` 和 `📄 报告路径: ...full-report-standalone.html`。
- 报告文件存在且约数百 KB。2026-11-04 用 `600519.SH --depth lite` 实测通过（748 KB）。
