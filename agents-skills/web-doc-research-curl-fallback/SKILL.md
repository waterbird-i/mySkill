---
name: web-doc-research-curl-fallback
description: Use when search or fetch tools lack an API key and public docs must be read with curl.
tags: ["自习"]
---

# Public Doc Research with curl When Search Tools Have No Key

Turns a "调研市面方案" request into fetched, quotable evidence when the built-in search tool is unusable: it probes each URL for status and size, fetches the ones that look real, strips HTML to text with a tiny script, and states which pages could not be read. It does NOT invent facts from memory to fill a failed fetch, does NOT use an unreachable reader proxy, and does NOT substitute for the local codebase reading the same question usually needs.

## When to Use

- Trigger phrases: "调研市面上 … 方案", "查一下官方文档", "对比几个开源库", after `deepseek_search` / `deepseek_fetch` returned a missing-key error.
- You need vendor facts (licensing split, hard limits, supported formats) and the answer will be judged on whether it traces to a page.
- Don't use for: GitHub repo intros (see github-repo-recon-and-intro, `gh` is authenticated), pages behind an intranet login, or anything where the primary evidence is local source code.

## Procedure

1. Fail the search tool once, not per query. `ToolSearch` activates `deepseek_search` / `deepseek_fetch`; every call then dies with `⚠️ deepseek_search 出错: 未找到可用的 DeepSeek API key。请满足其一：在 Pi 中配置 DeepSeek 模型 / 设置环境变量 DEEPSEEK_API_KEY / 已有 ~/.pi/agent/auth.json 中的 deepseek 凭据。`. Reporting it once and switching to `bash` + `curl` is the move; the reference run burned 5 search calls and 1 fetch call on the same error.
2. Do not route through a reader proxy. `curl -sL -m 30 -o /dev/null -w "%{http_code} %{size_download}\n" "https://r.jina.ai/https://example.com"` printed `000 0` (no route from this network). That says nothing about the target page — probe the origin URL directly.
3. Probe before quoting: `curl -sL -m 30 -o /dev/null -w "%{http_code} %{size_download}\n" "<url>"`. Read the pair, not the status alone: `200` + tens of KB = usable; `200` + ~16 KB = SPA shell with no article text; `403` + a few KB = WAF block; `404` + ~90 KB = soft "Sorry, page not found"; `000` = no route.
4. Fetch sequentially, browser UA, size printed: `curl -sL -m 20 -A "Mozilla/5.0" "<url>" -o "<name>.html"; echo "<name>.html $(wc -c < "<name>.html")"`. Do not background a batch with a trailing `&`: in the reference run every line printed `/bin/bash: line 1: claude_excel.md: No such file or directory` and no file was written.
5. Strip HTML with one scratch script instead of a proxy. Inside `python3` (heredoc into `txt.py`): remove `(?s)<(script|style|nav|footer|svg)[^>]*>.*?</\1>`, then `t = html.unescape(re.sub(r'<[^>]+>', '\n', s))`, collapse `[ \t]+` and `\n\s*\n+`, then print a window from a keyword offset: `i = max(t.find(k), 0); print(t[i:i+N])`. "JS rendered" docs sites still shipped 470 KB–570 KB of HTML with the copy in it (`support.claude.com/.../using-claude-in-excel` `200 470822`, `docs.univer.ai/.../import-export` `200 520399`) — strip first, declare unreadable later.
6. Prefer markdown sources over landing pages, in this order: repo raw `README` / `SKILL.md`, then a support or docs article, then the marketing page for positioning only. Reference yields: `univer_readme.md 27220`, `anthropic_xlsx_skill.md 8598`, `fortune_readme.md 6754`, `univer_mcp.md 5506`; `xspread_readme.md 14` bytes was a soft 404 and was dropped.
7. Keep every scratch file and map each sentence of the answer to one of them. Close with the pages you could not read and the consequence — in the reference run `techcommunity.microsoft.com/...` `403 8123`, `www.microsoft.com/en-us/microsoft-365/blog/.../vibe-working-...` `200 16384` (shell only), `support.microsoft.com/en-us/office/get-started-with-agent-mode-in-excel-...` `404 91281` — and say those products are therefore not cited.

## Pitfalls

- A broad "调研 X 的选择和编辑方案" typed inside a repo checkout is ambiguous: our implementation or the market? The first turn read dodo's own Excel chain; the user then re-scoped with "调研市面上 … dodo 现在没有这个能力". Reading the local chain first is cheap and useful, but name the scope you assumed in the first reply, or ask.
- `200` is not content. `https://www.microsoft.com/en-us/microsoft-365/blog/2025/09/29/vibe-working-introducing-agent-mode-and-office-agent-in-microsoft-365-copilot/` returned `200 16384` and the text was CSS/boilerplate. Gate on size, then on whether the stripped text actually contains the term you searched for.
- `403` and `404` bodies are large (`8123`, `97931` bytes) and look like successful downloads in `ls -l`. Always pair the file size with the probe line from step 3.
- The product page is the sales page; the limits live in the skill/doc. Anthropic's `xlsx` SKILL.md carried what the announcement page never said: no `XLOOKUP`, `XMATCH`, `SORT`, `FILTER`, `UNIQUE` or `SEQUENCE` under the runtime's LibreOffice; `_xlfn.` prefix required for `TEXTJOIN`, `CONCAT`, `IFS`, `SWITCH`, `MAXIFS`, `MINIFS`; `data_only=True` is destructive if you save; `.xlsm` needs `keep_vba=True`; openpyxl-written formulas have no cached values until recalculated. Cite those, not "AI can build models".
- The OSS/commercial boundary hides in a README section, not the feature page. Univer's "Open Source and Pro" table puts sheets import/export, collaboration, charts and pivot tables in the paid Pro layer while the core is Apache-2.0; extract it with `awk '/Open Source and Pro/{f++} f>=2' univer_readme.md` instead of trusting "open source spreadsheet SDK".
- An MCP-shaped integration can be dead on arrival for an intranet: `https://mcp.univer.ai/mcp/?univer_session_id=default` with `Authorization: Bearer <API_KEY>` from `console.univer.ai/apikeys`, and its own README marks charts / pivot / cross-platform as `[WIP]`. Read that before calling it an option.
- Shell `cd` inside a function that is then backgrounded, and heredocs mixed with `&`, silently change what runs. Keep fetch calls one per line, sequential, each with its own `-o` and size echo.

## Verification

- Every external claim in the answer maps to a file in `$PI_SCRATCH_DIR` whose own probe printed `200` (or whose raw README you fetched) and whose stripped text you printed in this turn, and the answer lists each page that returned `000`, `403`, `404`, or a shell-sized `200` as unread and uncited.
