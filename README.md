# pyeek-ai-plan-viewer

Long plans are hard to review in a terminal. This Claude Code plugin turns your plan files into a local web page,
`~/plan-reviews/index.html`, and keeps every version of each plan, so text that is later overwritten is not lost.

## Install

    /plugin marketplace add <owner>/pyeek-ai-plan-viewer
    /plugin install pyeek-ai-plan-viewer@pyeek

From a local clone, use its path in the first command. Restart Claude Code, then open
`~/plan-reviews/index.html`. The page rebuilds when Claude writes or edits a file, and again at the end of each turn; reload it to see
changes.

Needs `python3` (3.9 or later) on macOS or Linux. Windows is not supported.

## What it reads and writes

- Reads `*.md` in `plans/` under your Claude config folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`). It never changes them.
- If you use several config folders, each is added the first time Claude runs with it, and listed under its own heading.
- Writes only to `~/plan-reviews` (`PLAN_OUT` changes this), readable by you alone. Nothing is sent anywhere.
- Plans kept somewhere else: list those folders in `PLAN_SOURCES`, separated by `:`.

Versions are saved when the page is built, so history starts when you install. Delete `~/plan-reviews` to clear it.

## Test

    python3 -I scripts/plans_page.py --test
