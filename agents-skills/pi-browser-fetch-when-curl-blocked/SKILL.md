---
name: pi-browser-fetch-when-curl-blocked
description: Use when curl to a public page times out or is blocked but PI-Desktop's Browser tool may still load it.
tags: ["pi-desktop", "browser", "research", "自习"]
---

# Read a page with the Browser tool when curl cannot reach it

This skill covers pulling the text of a public web page through PI-Desktop's `plugin_pi_browser_Browser` tool after `curl` fails with a timeout. It also covers getting repository files from GitHub without the browser. It does not bypass login walls or anti-bot checks, and it does not replace `web-doc-research-curl-fallback` for sites where curl works.

## When to Use

- Trigger phrases: "read this linux.do post", "fetch this article", "curl just hangs on this URL", "find the official original text".
- `curl` returns `curl: (28) Connection timed out after 25005 milliseconds` or `000 0` for a site, while other sites work.
- Don't use for: pages that need a login (Zhihu, WeChat), bulk crawling, or sites where `curl` already returns 200 with real content.

## Procedure

1. Separate "network down" from "this site is unreachable". Run a known-good control and the target in one command:
   `curl -sS --max-time 20 -o /dev/null -w "%{http_code}\n" https://www.baidu.com ; curl -sS --max-time 25 -A "Mozilla/5.0" -o t1.json -w "%{http_code} %{size_download}\n" "<URL>"`
   Control `200` plus target `000 0` means only the target is blocked from the shell.
2. Optional diagnosis. `scutil --proxy` showing `ProxyAutoConfigEnable : 1` means the shell goes through a PAC file. `env | grep -i proxy` printing nothing is normal in that case. Do not spend more than one turn here.
3. Activate the browser tool: ToolSearch with `{"query":"Browser"}`. It reports `Activated on-demand tools: BrowserPreview, plugin_pi_browser_Browser`, and the tool is usable on the next model turn.
4. Navigate: `{"action":"navigate","url":"<URL>"}`. The result `ok: true` with `isLoading: true` only means the load started.
5. Wait, then read: Bash `sleep 8; echo ok` (use `sleep 5` or `sleep 6` for lighter pages), then
   `{"action":"evaluate","expression":"JSON.stringify({len:document.body.innerText.length,title:document.title,url:location.href,head:document.body.innerText.slice(0,300)})"}`
6. If `len` is greater than 0 and the title matches the expected page, extract only the content node. For Discourse (linux.do) use `.topic-post` and read `.cooked` of the first post, and filter the links to non-site hosts. This returned the full 9.6k-character first post without screenshots.
7. Search for an official original through Bing in the same tab: navigate to `https://www.bing.com/search?q=<url-encoded query>`, then read `li.b_algo` with `h2 a` and `cite`. The `href` values are `bing.com/ck/a?...&u=a1<base64>` redirects. Strip the leading `a1` from `u=` and base64-decode it to get the real URL.
8. For GitHub repository files, skip the browser:
   - `curl -sS --max-time 20 -o readme_main.md -w "%{http_code} %{size_download}\n" "https://raw.githubusercontent.com/<owner>/<repo>/main/README.md"` returned `200 2571`.
   - Directory listing: `gh api repos/<owner>/<repo>/contents/<path> --jq '.[] | "\(.type) \(.name)"'`.
   - Save into `$PI_SCRATCH_DIR` and open with Read.
9. To check whether a company publishes an article on its own site, read `https://<site>/sitemap.xml` with curl and `grep -o "<loc>[^<]*</loc>"`. If the slug is not listed, the article is not on that site.

## Pitfalls

- An immediate `evaluate` after `navigate` can return the title with `len: 0`. The page has not rendered yet. Wait and read again, and do not conclude the page is empty.
- A login or verification wall looks like success. Zhihu returned `title: "安全验证 - 知乎"` with `len: 29` and the text `请您登录后查看更多专业优质内容。`. `api.zhihu.com` returned `403` with `"code":40362`. Report the page as unreadable and ask the user to paste it. Do not retry with other user agents.
- `curl https://api.github.com/repos/.../contents/` unauthenticated returned `API rate limit exceeded`, and piping that JSON to Python raised `TypeError: string indices must be integers`. Use `gh api` instead.
- Bing queries with `site:a.com OR site:b.com` returned `[]` (no results). Drop the `site:` operators and search by the exact title in quotes.
- A Bing result can resolve to a site root only (`https://mp.weixin.qq.com/`). That is not the article.
- Large `evaluate` results hit output limits. Slice text and return only the needed node and a link list.
- A repository's docs are not the same as the announcement article. The prototype README here said the code differs from the article. Label which source each claim comes from.

## Verification

- `evaluate` returns `len` greater than 0 and a `title` matching the target page (for example `通了个宵，终于把 Super-Agent 架构玩明白了。 - 开发调优 - LINUX DO`).
- For GitHub files, the curl `-w` output starts with `200` and a non-zero size, and Read shows the expected heading.
- The final report names every page that could not be read (login wall or 403) instead of presenting a mirror as the original.
