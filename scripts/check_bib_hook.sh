#!/usr/bin/env bash
# Claude Code Stop hook: run the offline bibliography check (scripts/check_bib.py
# --hook).  Exit code 2 with the errors on stderr makes Claude fix them before it
# finishes; 0 lets it stop.  Configured in .claude/settings.json.
#
# Uses python3 when it works (Linux, macOS, the devcontainer, CI).  On the
# Windows machine Python exists only in WSL, so it falls back to `wsl`.
#
# What blocks and what does not:
#  * check_bib.py exits 2 on every bibliography error, including a bib file it
#    cannot parse and a crash inside its checks: the stop is blocked.
#  * When the stop is already a retry caused by this hook (stop_hook_active),
#    it exits 0: the hook blocks once per stop, it cannot loop.
#  * With no python3 and no wsl it exits 0 with a warning.  If wsl exists but
#    its python3 does not, wsl's own exit code (e.g. 127) is passed on: Claude
#    Code reports that as a hook error but does not block.  So the hook is a
#    reminder that can fail open, not a guarantee.
set -u
cd "${CLAUDE_PROJECT_DIR:-$(dirname "${BASH_SOURCE[0]}")/..}" || exit 0

if python3 -c 'import sys' >/dev/null 2>&1; then
  exec python3 scripts/check_bib.py --hook
fi
if command -v wsl >/dev/null 2>&1; then
  # pwd -W (Git Bash) gives C:/... which `wsl --cd` accepts; MSYS_NO_PATHCONV
  # stops Git Bash from rewriting the arguments.
  win_dir="$(pwd -W 2>/dev/null || pwd)"
  MSYS_NO_PATHCONV=1 exec wsl -d Ubuntu --cd "$win_dir" -- python3 scripts/check_bib.py --hook
fi
echo "check_bib_hook: no Python found, bibliography not checked" >&2
exit 0
