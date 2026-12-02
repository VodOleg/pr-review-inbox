# For agents

A menu-bar badge showing the open PRs waiting on this user's review. You are most likely
here to install it, change its behavior, or work out why it shows the wrong number.

## Install

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/inna-gelfer/pr-review-inbox/main/install.sh)"
```

Needs macOS, `swiftc` (`xcode-select --install`), and `gh` already authenticated. Re-run it
to upgrade; it keeps the user's agent choice and settings. [herdr](https://herdr.dev) is
optional — without it, Review opens a plain Ghostty window instead of a labelled tab.

## How it is put together

`menubar.swift` is only a display. Every decision about *which* PRs are waiting lives in
`skill/candidates.py`, installed to `~/.claude/skills/pr-review-inbox/`. Change the rules
there, not in the Swift. The app shells out to it, parses the JSON, and renders a row each.

| Path | |
|---|---|
| `~/.pr-review-inbox/` | binary, settings, cached inbox, `review.log` |
| `~/.claude/skills/pr-review-inbox/` | `candidates.py`, `SKILL.md`, and `reviewed.json` |
| `~/Library/LaunchAgents/com.pr-review-inbox.badge.plist` | keeps it running |

`reviewed.json` is the user's own skip/reviewed ledger. Never ship, reset or rewrite it;
the installer leaves an existing skill directory alone precisely so it survives upgrades.

## Settings — one-line files in `~/.pr-review-inbox/`

| File | |
|---|---|
| `agent` | `claude` or `codex` — which one Review starts |
| `org` | narrows the search to one org, and drops its prefix when passing a PR to `pr-review`; unset searches everywhere |
| `user` | whose review to look for; unset asks `gh` who it is logged in as |
| `checkout-root` | reviews start in `<checkout-root>/<repo>`; falls back to `~/src`, then `$HOME` |
| `workspace` | herdr workspace to review in (default `PR review`) |
| `candidates-path` | where the app looks for `candidates.py` |

## Rules worth more than they look

- **Never compile over the running binary.** Build to `*.new`, `codesign --force --sign -`,
  then `mv`. Replacing a mapped image invalidates its signature and macOS kills the app with
  `OS_REASON_CODESIGNING` — the badge disappears with no error anywhere.
- **Always `bootout` then `bootstrap` the launchd job, with a retry.** `kickstart` keeps the
  loaded plist, so an edited plist never takes and a job wedged in `EX_CONFIG` stays wedged.
  bootout is asynchronous, hence the retry loop.
- **launchd hands the job a minimal PATH.** The plist sets `EnvironmentVariables` PATH; drop
  it and `gh` is not found, so the inbox is silently empty rather than broken.
- **herdr reports errors on stderr with empty stdout.** Parse its JSON defensively and return
  empty on failure, or one stale id aborts every fallback. Agent names are capped at 32 chars.
- A badge of `👀 0` is dimmed but never hidden: an icon that vanishes is indistinguishable
  from one that died.

## Checking it is alive

```bash
launchctl print "gui/$UID/com.pr-review-inbox.badge" | grep -E 'state|last exit'
tail -20 ~/.pr-review-inbox/review.log
python3 ~/.claude/skills/pr-review-inbox/candidates.py   # the inbox as JSON, ~10s
```

A wrong count is almost always `candidates.py` or `gh` auth, not the Swift.
