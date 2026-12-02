#!/usr/bin/env python3
"""Open PRs worth my attention, by exactly three criteria:

  unreviewed  nobody has reviewed it yet - it is blocked on a first look
  tagged      I was specifically @-mentioned
  amended     I reviewed it before and commits landed after my review

An approved PR drops out whoever approved it, unless my review is still
requested - somebody else has signed it off and it is not waiting on me.
  answered    no new commits, but someone replied after I last spoke - a refusal
              to change still needs my decision

The search pool is "review requested from me", "mentions me" and "reviewed by me",
limited to PRs touched in the last 30 days (PR_INBOX_WINDOW_DAYS); a standing review
request is not itself a criterion, or it would re-admit everything.

A PR I read but chose not to comment on looks identical to one I never opened,
so `--reviewed <repo>#<num>` records its current head in reviewed.json and this
drops it until the head moves again. `--ignore <repo>#<num>` drops an abandoned PR for
good. Prints a JSON list, longest-waiting first.
"""
import datetime, json, os, subprocess, sys

# Reviewing puts a PR in the pool for good, so without a window the inbox fills with
# year-old branches nobody is waiting on.
WINDOW_DAYS = int(os.environ.get("PR_INBOX_WINDOW_DAYS", "30"))
SEEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reviewed.json")


def setting(name, fallback=""):
    """One-line files in the badge's app dir, so both halves read one setting."""
    try:
        with open(os.path.expanduser("~/.pr-review-inbox/" + name)) as f:
            return f.read().strip() or fallback
    except Exception:
        return fallback


def gh(args, default=None):
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=90)
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else default
    except Exception:
        return default


# Whoever gh is logged in as; an org narrows the search, and no org searches everywhere.
ME = os.environ.get("PR_INBOX_USER") or setting("user") or \
    (gh(["api", "user"], default={}) or {}).get("login", "")
ORG = os.environ.get("PR_INBOX_ORG") or setting("org")


def load_seen():
    try:
        with open(SEEN) as f:
            return json.load(f)
    except Exception:
        return {}


def qualify(spec):
    repo, _, num = spec.rpartition("#")
    return (repo if "/" in repo or not ORG else f"{ORG}/{repo}"), num


if len(sys.argv) > 1 and sys.argv[1] == "--ignore":
    seen = load_seen()
    for spec in sys.argv[2:]:
        repo, num = qualify(spec)
        seen[f"{repo}#{num}"] = {"ignore": True}
        print(f"ignoring {repo}#{num}", file=sys.stderr)
    with open(SEEN, "w") as f:
        json.dump(seen, f, indent=1, sort_keys=True)
    sys.exit()

if len(sys.argv) > 1 and sys.argv[1] == "--reviewed":
    seen = load_seen()
    for spec in sys.argv[2:]:
        repo, num = qualify(spec)
        d = gh(["pr", "view", num, "--repo", repo, "--json", "headRefOid"])
        if not d:
            sys.exit(f"cannot read {repo}#{num}")
        seen[f"{repo}#{num}"] = {"sha": d["headRefOid"],
                                 "at": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ")}
        print(f"marked {repo}#{num} reviewed at {d['headRefOid'][:8]}", file=sys.stderr)
    with open(SEEN, "w") as f:
        json.dump(seen, f, indent=1, sort_keys=True)
    sys.exit()


def record(key):
    """A reviewed.json entry as (head, time) - older entries are a bare head."""
    v = seen.get(key)
    return (v, "") if isinstance(v, str) else ((v or {}).get("sha", ""), (v or {}).get("at", ""))


THREADS = {}


def answered_since(repo, num, when, issue_comments):
    """Somebody else replied after I last spoke - a refusal still needs my eyes.
    Inline replies cost an extra call per PR, so fetch them once."""
    if not when:
        return False
    if (repo, num) not in THREADS:
        THREADS[(repo, num)] = gh(
            ["api", f"repos/{repo}/pulls/{num}/comments", "--paginate", "--jq",
             "[.[] | {who: .user.login, at: .created_at}]"], default=[]) or []
    return any(r["who"] != ME and r["at"] > when
               for r in THREADS[(repo, num)] + issue_comments)


def search(flag):
    since = (datetime.date.today() - datetime.timedelta(days=WINDOW_DAYS)).isoformat()
    owner = ["--owner=" + ORG] if ORG else []
    rows = gh(["search", "prs", "--state=open", f"--{flag}=@{ME}", *owner,
               f"--updated=>={since}", "--limit", "40",
               "--json", "repository,number,title"], default=[]) or []
    return {(r["repository"]["nameWithOwner"], r["number"]): r["title"] for r in rows}


requested = search("review-requested")
mentioned = search("mentions")
# GitHub drops you from reviewRequests the moment you submit a review, so a PR you
# reviewed leaves that pool - and "amended" could never fire for it. This pool keeps it.
reviewed_by = search("reviewed-by")
seen = load_seen()

out = []
for key, title in {**requested, **mentioned, **reviewed_by}.items():
    repo, num = key
    if (seen.get(f"{repo}#{num}") or {}) == {"ignore": True}:
        continue
    d = gh(["pr", "view", str(num), "--repo", repo,
            "--json", "headRefOid,reviews,commits,isDraft,author,comments"])
    if not d or d.get("isDraft") or d.get("author", {}).get("login") == ME:
        continue
    commits = [c["committedDate"] for c in d.get("commits", [])]
    if not commits:
        continue
    reviews = d.get("reviews", [])
    # Someone approved it: it is moving with or without me, unless my review is
    # the one being waited on.
    if any(r.get("state") == "APPROVED" for r in reviews) and key not in requested:
        continue
    talk = [{"who": c.get("author", {}).get("login"), "at": c["createdAt"]}
            for c in d.get("comments", [])]
    # my last word on it, by review or by comment
    mine = [r["submittedAt"] for r in reviews if r.get("author", {}).get("login") == ME]
    mine += [c["at"] for c in talk if c["who"] == ME]
    said, when = record(f"{repo}#{num}")
    if said == d["headRefOid"] and not answered_since(repo, num, when, talk):
        continue                                    # read at this head, nobody has replied

    if not reviews:
        reason = "unreviewed"                       # 1. waiting on anyone's first look
    elif mine and max(commits) > max(mine):
        reason = "amended"                          # 3. changed since I reviewed
    elif mine and answered_since(repo, num, max(mine), talk):
        reason = "answered"                         # 4. no new code, but they replied
    elif mine:
        continue                                    # reviewed at this head, mention or not
    elif key in mentioned:
        reason = "tagged"                           # 2. someone pinged me directly
    else:
        continue

    # waiting since the first commit after my last word, or since my last word if they only replied
    after = [c for c in commits if not mine or c > max(mine)]
    since = min(after) if after else max(mine)
    out.append({"url": f"https://github.com/{repo}/pull/{num}", "repo": repo.split("/")[1],
                "number": num, "title": title, "sha": d["headRefOid"][:8], "reason": reason,
                "waiting_since": since})

out.sort(key=lambda r: r["waiting_since"])

cap = int(sys.argv[1]) if len(sys.argv) > 1 else len(out)
if len(out) > cap:
    print("deferred to a later run: " + ", ".join(f"{r['repo']}#{r['number']}" for r in out[cap:]),
          file=sys.stderr)
json.dump(out[:cap], sys.stdout, indent=1)
