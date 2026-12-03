---
name: github-repo-recon-and-intro
description: Use when asked what a GitHub project does and must read its README and docs before answering.
tags: ["自习"]
---

# GitHub Repo Recon and Project Intro

Reads a public GitHub repository through the authenticated `gh` CLI — metadata, file tree, README and the `docs/` files — then writes an intro that separates what the project does from what it only plans to do. It does NOT install, clone-and-run, or benchmark the project, and it does not review its code quality.

## When to Use

- Trigger phrases: "介绍这个项目", "这个仓库能干嘛", "what does this repo do", "值不值得用", usually with a `https://github.com/<owner>/<repo>` URL.
- You need stars/license/last-push plus real doc content (capabilities, limits, templates) to answer.
- Don't use for: cloning and running the code, comparing two repos' code, or publishing a local project (see github-publish-local-project / github-commit-push-existing-remote).

## Procedure

1. Do not start with `curl` on the REST API. `curl -sL --max-time 30 https://api.github.com/repos/<owner>/<repo>` returns `{"message":"API rate limit exceeded for <ip>. ..."}` from shared egress IPs. Use `gh`.
2. Confirm the CLI is authenticated and get the repo: `gh auth status 2>&1 | head -20; echo "---"; gh repo view <owner>/<repo> 2>&1 | head -60`. `gh repo view` prints the README, rendered with raw HTML tables — it is readable but noisy.
3. Page the rest of the README if it is long: `gh repo view <owner>/<repo> 2>&1 | sed -n '60,200p'`.
4. Pull hard numbers from the API, not from README badges:
   `gh api repos/<owner>/<repo> 2>/dev/null | python3 -c "import json,sys; d=json.load(sys.stdin); print({k:d.get(k) for k in ['full_name','description','stargazers_count','forks_count','open_issues_count','language','created_at','pushed_at','license','topics','homepage','size']})"`
5. Map the layout: `gh api repos/<owner>/<repo>/git/trees/main 2>/dev/null | python3 -c "import json,sys\nd=json.load(sys.stdin)\nfor t in d.get('tree',[]): print(t['type'], t['path'])"`. Then list `docs/` and any `skills/`, `kits/`, `src/` dir with the contents endpoint, which returns a JSON array of `{type, name, path}`:
   `gh api repos/<owner>/<repo>/contents/docs 2>/dev/null | python3 -c "import json,sys\nfor f in json.load(sys.stdin): print(f['type'], f['path'])"`
6. Read individual docs as raw text. The Accept header is what returns the body instead of base64 JSON:
   `cd $PI_SCRATCH_DIR && gh api repos/<owner>/<repo>/contents/docs/capabilities.md -H "Accept: application/vnd.github.raw" > capabilities.md 2>/dev/null; wc -l capabilities.md; head -100 capabilities.md`
7. Fetch the files that answer "what can it actually do" and "what does it not do": a capabilities/features doc, a templates/gallery doc, a verification or limitations doc (`docs/verification.md` ends with a `What remains outside these claims` list), and the entry `package.json` or `SKILL.md` for the real stack:
   `gh api repos/<owner>/<repo>/contents/kits/remotion/package.json -H "Accept: application/vnd.github.raw" 2>/dev/null > pkg.json` then parse `scripts` and `dependencies` with python.
8. For an agent-skill project also read `skills/<name>/SKILL.md` (frontmatter `description`) and the `scripts/` listing with sizes — it names the real CLI surface.
9. Answer in the user's language with: one-line what-it-is, the problem it solves, 2-3 concrete usage flows quoted from the docs, the technical stack (framework + versions from package.json), the distribution/install form, and a separate **limits** section. Attribute marketing claims ("saves tokens", "exact recreation") as claims when the repo publishes no benchmark.

## Pitfalls
-
- Unauthenticated REST calls fail on shared IPs: `API rate limit exceeded for 164.52.124.87.` stops everything after it. `gh` is already logged in on this machine (`Logged in to github.com account <user> (keyring)`, scopes `gist, read:org, repo, workflow`), so switch to it instead of adding a token.
- `gh repo view` output is the rendered README, so HTML like `<img src="docs/assets/...">` and badges appear inline. Do not quote badge numbers as facts; run step 4.
- `-H "Accept: application/vnd.github.raw"` only works on a **file** path. On a directory it errors — list directories without the header and parse the JSON array.
- The README is the sales page. Version/status, tested platforms and missing features live in `docs/verification.md` and the capabilities doc's "external and future capabilities" section. In the reference run the README said "video and voice are not generated" only in passing, while the capabilities doc spelled out that URL retrieval, OCR, ASR, TTS, stem separation and video generation are **not bundled**. Always read one limits doc before describing capabilities.
- A `.vvv`/package format, "25+ agents", or "no benchmark published yet" are claims to report, not to verify. State which ones you did not test.
- Do not clone, `npm install` or render anything when the ask is "介绍". Running the project turns a 2-minute answer into an unrequested build.
- Early-stage repos (version `0.1`, verified only on macOS ARM64) need that qualifier in the intro; the README usually buries it in the last table row.

## Verification

- The answer's repo facts match one `gh api repos/<owner>/<repo>` call: `stargazers_count`, `forks_count`, `license.spdx_id`, `created_at` / `pushed_at`, `homepage`.
- Every capability and every limitation you state traces to a file you actually fetched in this turn (capabilities doc, verification doc, `package.json`, `SKILL.md`), and the answer names that limits section explicitly.
- The stack versions you quote appear verbatim in the fetched `package.json` (for example `remotion 4.0.534`, `react 19.2.3`), not inferred from the README.
