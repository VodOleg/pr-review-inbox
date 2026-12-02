---
name: pr-review-inbox
description: List the open PRs waiting on my review - nobody has reviewed yet, I was @-mentioned, or I reviewed and it changed since - then review the ones I pick. Use on "what needs my review", "review inbox", "any PRs waiting on me", "/pr-review-inbox". Posts nothing.
---

# PR review inbox

## 1. Collect

Run `candidates.py` in this skill's directory. It returns JSON, one row per PR, each
with a `reason`:

| reason | meaning |
|---|---|
| `amended` | I reviewed it, commits landed after |
| `answered` | no new commits, but someone replied after my last word |
| `unreviewed` | nobody has reviewed it yet |
| `tagged` | I was @-mentioned |

It searches "review requested from me" and "mentions me", across one org when
`~/.pr-review-inbox/org` names one. A standing
review request is the search pool, not a reason - on its own it admits everything.

A PR I read and chose not to comment on looks identical to one I never opened, so it
comes back every run. `./candidates.py --reviewed <repo>#<num>` records its current head
in `reviewed.json`; it stays out until new commits land.

Then check Slack `#consumer_services_il` (underscores; `CJP9K7MK3`) for github.com PR
links from the last 3 days.
Add any that are open, not mine, and either unreviewed or where I was @-mentioned;
mark them `slack`. Slack unreachable → say so in one line and carry on.

## 2. Show me the list

One line per PR, longest-waiting first (`waiting_since`), `slack` rows last:

```
3 waiting on you

1. [unreviewed] billing-api#197 - Migrate to the new pricing contract (5 days)
2. [amended]    web-client#189 - Store the most recent locale (2 commits since your review, 1 day)
3. [slack]      admin-console#49 - posted by @teammate 2 days ago
```

For `amended`, say how many commits landed since my review - that is the whole signal.
Nothing waiting → say "nothing waiting on you" and stop.

Then ask, in plain text: which numbers should I review? (`1,3`, `all`, or `none`)

`skip N` instead marks N as read at its current head via `--reviewed`, so it stops
appearing without anything being posted to the PR. `ignore N` drops an abandoned PR for
good via `--ignore`.

## 3. Review what I pick

Invoke `cs-skills:pr-review` on each chosen PR, one at a time, and hand me each
checklist as it lands. Roughly 85k tokens per PR, so never review one I did not pick.

Post nothing anywhere - no comments, no approvals, no resolved threads - unless I ask
in a later turn. `cs-skills:pr-review` has its own posting step; that step is mine to
trigger, not yours.

Then record each one you reviewed: `./candidates.py --reviewed <repo>#<num>`, at the
head you just read. Do this as the last step of every PR, without asking - not only
when I say `skip`. Only a *posted* review is visible to `candidates.py`; a review I
read and chose not to post looks like no review at all, so without the record the
same PR comes back as `amended` on the next run. Skip the record only if I had you
post, since the posted review already moves it out.

Never write a checklist saying "you already reviewed this, nothing changed" - that
means the record was missed on the previous run. Record it and move on.
