#!/usr/bin/env python3
# Open (or reuse) a merge request for the pushed docs branch and merge it. Used
# by ai-docs.yml so the doc bot (Document Duck) goes through an MR with an audit
# trail instead of pushing straight to a protected default branch.
#
# Env: CI_API_V4_URL, CI_PROJECT_ID, CI_DEFAULT_BRANCH (GitLab-provided),
#      DD_GITLAB_TOKEN (Document Duck's PAT, api scope, allowed to merge),
#      DOC_BRANCH (the rolling docs branch just force-pushed).
#
# History: this used to POST a new merge request every run, against a branch
# named document-duck/docs-$SHORT_SHA. When a merge failed - a conflict from two
# overlapping runs, or a mergeability check that took longer than the 60s wait -
# the merge request was abandoned and the next run opened another. By 2026-09-27
# the estate had 11 dead docs merge requests across 10 repos, the oldest three
# weeks old, every one of them conflicting.
#
# Two changes fix that: ai-docs.yml now force-pushes ONE branch rebuilt on the
# current default-branch tip (so a conflict cannot arise), and this script reuses
# the open merge request for that branch instead of stacking a new one. Any older
# per-SHA merge requests still open are closed as superseded - the docs are
# regenerated from scratch each run, so nothing in an old one is worth keeping.
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ["CI_API_V4_URL"].rstrip("/")
PID = os.environ["CI_PROJECT_ID"]
TOK = os.environ["DD_GITLAB_TOKEN"]
SRC = os.environ["DOC_BRANCH"]
TGT = os.environ["CI_DEFAULT_BRANCH"]
# The commit just pushed. Any merge status GitLab reports for an older head is a
# leftover computation and must not be acted on - see the loop below.
SHA = os.environ.get("DOC_SHA", "")


def call(method, path, **params):
    data = urllib.parse.urlencode(params).encode() if params else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method)
    req.add_header("PRIVATE-TOKEN", TOK)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as e:
        # Attach GitLab's own message. Without this a validation failure reaches
        # the job log as "HTTP Error 400: Bad Request" plus a urllib traceback,
        # which says nothing about what was actually wrong - it cost a round of
        # guessing on 2026-09-27.
        try:
            e.detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            e.detail = ""
        print(f"  {method} {path} -> HTTP {e.code} {e.detail}")
        raise


def open_docs_mrs():
    """Every open merge request whose source branch is a docs branch."""
    mrs = call("GET", f"/projects/{PID}/merge_requests?state=opened&per_page=100")
    return [m for m in mrs if m["source_branch"].startswith("document-duck/docs")]


def close_superseded(keep_iid):
    """Close the leftovers from the per-SHA era, and their branches.

    Safe because the docs are fully generated: an older merge request holds an
    older rendering of the same pages and nothing else.
    """
    for m in open_docs_mrs():
        if m["iid"] == keep_iid or m["source_branch"] == SRC:
            continue
        try:
            call("PUT", f"/projects/{PID}/merge_requests/{m['iid']}",
                 state_event="close")
            print(f"closed superseded MR !{m['iid']} ({m['source_branch']})")
        except urllib.error.HTTPError as e:
            print(f"could not close MR !{m['iid']}: {e.code}")
            continue
        branch = urllib.parse.quote(m["source_branch"], safe="")
        try:
            call("DELETE", f"/projects/{PID}/repository/branches/{branch}")
            print(f"  deleted branch {m['source_branch']}")
        except urllib.error.HTTPError as e:
            # 404 is fine: remove_source_branch may already have taken it.
            if e.code != 404:
                print(f"  could not delete {m['source_branch']}: {e.code}")


def find_or_open():
    """Reuse the open merge request for SRC, or open one.

    The POST is retried because it loses a race with its own push. ai-docs.yml
    force-pushes the branch and calls this immediately; GitLab has not always
    registered the new ref by then and answers 400 "Source branch does not
    exist". On 2026-09-27 that broke three repos at once, every one of them with
    the push logged 0.5s before the 400.
    """
    for m in open_docs_mrs():
        if m["source_branch"] == SRC:
            print(f"reusing open MR !{m['iid']}: {SRC} -> {TGT}")
            return m["iid"]

    for attempt in range(6):
        try:
            mr = call("POST", f"/projects/{PID}/merge_requests",
                      source_branch=SRC, target_branch=TGT,
                      remove_source_branch="true",
                      title="docs: regenerate MkDocs + catalog [skip ci]")
            print(f"opened MR !{mr['iid']}: {SRC} -> {TGT}")
            return mr["iid"]
        except urllib.error.HTTPError as e:
            detail = getattr(e, "detail", "")
            # Another process got there first - take theirs rather than retrying.
            if "already exists" in detail:
                for m in open_docs_mrs():
                    if m["source_branch"] == SRC:
                        print(f"adopting MR !{m['iid']} opened concurrently")
                        return m["iid"]
            if e.code not in (400, 409, 500, 502, 503) or attempt == 5:
                raise
            wait = 2 * (attempt + 1)
            print(f"  create failed ({e.code}) - retrying in {wait}s")
            time.sleep(wait)


iid = find_or_open()
close_superseded(iid)

# Wait for GitLab to finish computing mergeability, then merge. This instance
# requires the head sha on merge. The window is deliberately generous: a check
# that times out used to abandon the merge request permanently.
#
# Two things must hold before a status is believed:
#
#   1. The merge request's head sha is the commit we pushed. After a force-push
#      GitLab keeps serving the PREVIOUS computation for a moment, and on
#      2026-09-27 that made arch-dots read "conflict" against a head that no
#      longer existed - `has_conflicts` was False and the status settled to
#      "checking" seconds later.
#   2. For a conflict specifically, `has_conflicts` agrees. detailed_merge_status
#      alone is not enough to throw the job away over.
status = None
for attempt in range(24):
    d = call("GET", f"/projects/{PID}/merge_requests/{iid}")
    status = d.get("detailed_merge_status") or d.get("merge_status")
    if SHA and d.get("sha") != SHA:
        if attempt % 4 == 3:
            print(f"  waiting for GitLab to catch up to {SHA[:8]} "
                  f"(serving {str(d.get('sha'))[:8]}, {status})")
        time.sleep(5)
        continue
    if status in ("mergeable", "can_be_merged"):
        # [skip ci] on the merge commit too: ai_docs runs on every default-branch
        # pipeline now, so the merge must not trigger another (docs-only) run.
        call("PUT", f"/projects/{PID}/merge_requests/{iid}/merge",
             sha=d["sha"], should_remove_source_branch="true",
             merge_commit_message="docs: regenerate MkDocs + catalog [skip ci]")
        print(f"merged MR !{iid}")
        sys.exit(0)
    if status in ("cannot_be_merged", "conflict", "broken_status"):
        if not d.get("has_conflicts"):
            # The status is stale or the cause is not content. Keep waiting -
            # bailing here is what turned a recomputation into a failed job.
            if attempt % 4 == 3:
                print(f"  {status} but has_conflicts is false - still waiting")
            time.sleep(5)
            continue
        # Should be unreachable: the branch is rebuilt on the target's tip every
        # run. If it happens anyway, say so loudly rather than leaving a merge
        # request nobody looks at.
        print(f"MR !{iid} genuinely conflicts with {TGT} ({status})")
        print("The docs branch is rebuilt on the default branch tip, so a content "
              "conflict means something else wrote to these paths - check "
              "branch protection and whether Document Duck still has merge rights.")
        sys.exit(1)
    if attempt % 4 == 3:
        print(f"  still {status}...")
    time.sleep(5)

print(f"MR !{iid} not mergeable within 2m - status: {status}")
print("Left open on the rolling branch; the next run will reuse it rather than "
      "opening another.")
sys.exit(1)
