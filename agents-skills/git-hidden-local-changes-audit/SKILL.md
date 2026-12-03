---
name: git-hidden-local-changes-audit
description: Use before committing when git status looks clean but files may be skip-worktree or gitignored.
tags: ["git", "commit", "gitignore", "自习"]
---

# Audit What `git status` Is Hiding

Finds the local edits that `git status --short` omits — skip-worktree pinned files and paths matched by a repo `.gitignore` — and puts them back in view before a commit. It does NOT change what is committed, does NOT rewrite history, and does NOT decide whether the files should be tracked.

## When to Use

- Trigger phrases: "git status 看不到我改的文件", "提交前检查", "这个文件怎么没出现在 untracked 里", "写了测试但没进提交".
- A dependency or build-config file (`package.json`, `vite.config.ts`, lockfiles) was pinned locally, or a new backend test file sits under a directory the repo ignores.
- Don't use for ordinary dirty trees, or to mass-unignore a directory — narrow it to the files that belong in this change.

## Procedure

1. Compare intent with output: `git status --short` showing fewer files than you edited is the signal, not an error message.
2. List pinned files and read the flag column: `git ls-files -v frontend/package.json frontend/vite.config.ts`. A leading `S` means skip-worktree (visible only with `-v`; lowercase letters mean assume-unchanged / other states).
3. Unpin before committing: `git update-index --no-skip-worktree frontend/package.json frontend/vite.config.ts`, then re-check `git status --short`.
4. For a file that never appears as untracked, ask git why: `git check-ignore -v backend/tests/unit/test_xlsx_snapshot.py` prints `path:line:pattern<TAB>file`, e.g. `.gitignore:144:tests/<TAB>backend/tests/unit/test_xlsx_snapshot.py`.
5. Add the ignored file explicitly rather than editing `.gitignore`: `git add -f backend/tests/unit/test_xlsx_snapshot.py`, then confirm with `git status --short`.
6. Leave scratch artifacts out of the change: local backups such as `backups/xlsx-select-edit/` are deleted or moved aside, not committed.

## Pitfalls

- An empty-looking `git status` for a file you just edited reads as "my edit was lost". Run `git ls-files -v <file>` before re-editing anything — the content is on disk.
- `git check-ignore` returning nothing means the file is not ignored; look at skip-worktree or the sparse checkout of the parent directory instead.
- `git add -f` is per file. Unignoring a whole directory silently pulls in build output; keep the force-add narrow.
- Re-pinning after the commit is a separate decision — say so explicitly instead of leaving the repo half-pinned.

## Verification

- `git status --short` after the audit lists every file the change touches, including the previously pinned and force-added ones, and `git diff --cached --stat` contains no build output or backup directory.
