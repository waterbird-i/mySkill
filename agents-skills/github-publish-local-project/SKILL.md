---
name: github-publish-local-project
description: Use when asked to publish a local project with no git remote to the user's own GitHub account via gh.
tags: ["自习"]
---

# Publish a Local Project to GitHub with gh

Turns a local directory (possibly not yet a git repo) into a committed `main` branch pushed to a new repository on the user's own GitHub account, using the already logged-in `gh` CLI. It does NOT open pull requests, does NOT push to an existing shared repo, and does NOT change the user's global git config or make a repo public unasked.

## When to Use

- Trigger phrases: "提交本项目到我的 github", "把这个项目推到 GitHub", "发布到我的 github", "push this project to my GitHub".
- The workspace has no `.git`, or has a repo with no `origin` remote, and the user did not name a target repository.
- Don't use for: pushing to an existing remote (use plain `git push`), Gerrit/iCode reviews (see icafe-card-commit-push-gerrit), or forks and PRs.

## Procedure

1. Read the state with `bash`: `pwd`, `git rev-parse --show-toplevel`, `git status --short`, `git remote -v`. Exit code 128 with `fatal: not a git repository (or any of the parent directories): .git` means the directory must be initialised.
2. List the files before staging: `ls -la`, `find . -not -path "./node_modules/*" -not -path "./.git/*" -type f | head -60`, `du -sh node_modules`. Read `package.json` (or the project manifest) for the name, description and the `test` / `check` scripts.
3. Check the account: `gh auth status`. Expect `Logged in to github.com account <login>` and token scopes that include `repo`. Never echo the token. Then `git config --global user.name` and `git config --global user.email`. In the reference run they were the literal placeholders `{用户名}` and `{邮箱}`.
4. Run the project's own checks before committing, read from the manifest rather than assumed: `npm test` / `npm run check` for an npm project, or for a pnpm workspace `pnpm test` (reference green: `ℹ tests 28` / `ℹ pass 28` / `ℹ fail 0`) followed by `pnpm typecheck` (prints only `$ tsc -p tsconfig.json` and exits 0). Capture exit codes and do not publish a tree whose tests fail without telling the user.
5. Have a `.gitignore` in place BEFORE `git add`. Minimum: `node_modules/`, `.DS_Store`, `._*`, `dist/`, `out/`, `*.log`, `npm-debug.log*`, `.vscode/`, `.idea/`. If one already exists, extend it with `edit` instead of overwriting — the pnpm workspace shipped only `node_modules/`, `dist/`, `.DS_Store`, `*.log` and needed `npm-debug.log*`, `._*`, `out/`, `.vscode/`, `.idea/` appended. The reference projects had a 290M and an 87M `node_modules`. Then `git add -A` and read `git status --short` plus `git diff --cached --stat | tail -3` (reference: `38 files changed, 4512 insertions(+)`).
6. Initialise with a repo-local identity, never `--global`: `git init -b main`, `git config user.name "<gh login>"`, `git config user.email "<gh login>@users.noreply.github.com"`.
7. Stage everything that survived the ignore file and inspect it: `git add -A`, `git status --short`, `git diff --cached --stat | tail -3`. Confirm no `node_modules`, `.env`, key or credential file is listed; if one is, unstage it and extend `.gitignore`.
8. Commit with a heredoc: `git commit -q -F - <<'EOF'` followed by a subject line and a short body, then `EOF`. Use a subject that matches the project's language and describes the project (for example `feat: <project> P0 骨架 (...)`).
9. Create and push in one command: `gh repo create <name> --private --source=. --remote=origin --push --description "<one-line description>"`. Success prints `https://github.com/<login>/<name>`, `* [new branch]      HEAD -> main` and `branch 'main' set up to track 'origin/main'.`
10. Verify, then report: `git status -sb`, `git ls-remote origin`, `gh repo view <login>/<name> --json name,visibility,url,defaultBranchRef`.
11. Report the repo URL, the visibility and why, the commit hash, the file and line counts, which checks ran, and that the global git config was left untouched.

## Pitfalls

- Default visibility is `--private`. Do not choose public on your own, even for an open-looking project. Offer the switch instead: `gh repo edit <login>/<name> --visibility public`.
- Running `git add -A` before `.gitignore` exists stages `node_modules` (290M here) and makes the first commit huge and hard to undo cleanly. Always write `.gitignore` first and read `git status --short`.
- An unset or placeholder global git identity (`{用户名}`, `{邮箱}`) produces commits with a bogus author. Fix it with the repo-local `git config user.name` / `user.email` and tell the user. Do not run `git config --global` unasked; give them the command instead.
- The line `agent-guard: no frontend project detected, skipped.` on stderr during `git commit` is a hook notice, not a failure. Confirm success with `git log --stat --oneline -1` instead.
- `gh repo create` exiting 0 does not prove the push landed. Compare `git ls-remote origin` against the local commit.
- If `gh repo create` reports that the name already exists, do not force-push or overwrite. Ask the user for another name or whether to attach to the existing repo.
- Do not paste the `gh auth status` token line (`gho_...`) into the reply.

## Verification

- `git status -sb` prints `## main...origin/main` with no `ahead` or `behind` marker and no pending files.
- The hash on `refs/heads/main` from `git ls-remote origin` equals `git rev-parse HEAD`.
- `gh repo view <login>/<name> --json name,visibility,url,defaultBranchRef` shows `"visibility":"PRIVATE"` (unless the user asked otherwise) and `"defaultBranchRef":{"name":"main"}`.
