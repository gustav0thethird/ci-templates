#!/usr/bin/env python3
"""Merge-request hygiene and title-driven releases, for GitLab CI and GitHub Actions alike.

  release.py check-pr   In a merge/pull request pipeline: every section of the description template
                        is filled in, and any release token in the title is well formed.
  release.py release    On the default branch: if the MR/PR that produced this commit has
                        [release:patch], [release:minor] or [release:major] in its title, bump the
                        latest vX.Y.Z tag, and create the tag and a release whose notes list every
                        MR/PR merged since the previous release. Otherwise do nothing.

Standard library only. Needs the full Git history (GitLab GIT_DEPTH: 0, GitHub fetch-depth: 0).

GitLab:  RELEASE_TOKEN (project access token, scope api, role Maintainer if tags are protected);
         uses CI_API_V4_URL, CI_PROJECT_ID, CI_COMMIT_SHA, CI_MERGE_REQUEST_TITLE/DESCRIPTION.
GitHub:  GITHUB_TOKEN (contents: write, pull-requests: read); uses GITHUB_API_URL, GITHUB_REPOSITORY,
         RELEASE_SHA (default GITHUB_SHA), PR_TITLE/PR_BODY.
Both:    PR_SECTIONS (required headings), PR_ONE_OF (checkbox sections needing one tick), PR_ALL_OF
         (checkbox sections needing every tick), all comma-separated; MR_CHECK_SKIP_BRANCHES (regex of
         bot branches not checked); TAG_PREFIX (default "v").
Writes RELEASE_VERSION / RELEASE_TAG / RELEASED to $GITHUB_OUTPUT, or to release.env (a dotenv
report for later GitLab jobs).
"""

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

SECTIONS = (
    "Summary",
    "Why",
    "Ticket",
    "Change type",
    "Operational impact",
    "Implementation plan",
    "Testing",
    "Backout plan",
    "Breaking changes",
    "Checklist",
)
ONE_OF = ("Change type",)  # checkbox sections where at least one box must be ticked
ALL_OF = ("Checklist",)  # checkbox sections where every box must be ticked
BOX_RE = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+(.*)$", re.M)
BUMPS = ("patch", "minor", "major")
TOKEN_RE = re.compile(r"\[release:([^\]]*)\]", re.I)
NOTE_HEADINGS = {"major": "Breaking changes", "minor": "Added", "patch": "Fixed", None: "Other changes"}


# ---- pure logic (unit-tested) -------------------------------------------------------------------


def release_tokens(title):
    """All [release:x] tokens in a title, lower-cased (well formed or not)."""
    return [t.strip().lower() for t in TOKEN_RE.findall(title or "")]


def bump_of(title):
    """The bump a title asks for, or None. Malformed or multiple tokens count as none."""
    toks = release_tokens(title)
    return toks[0] if len(toks) == 1 and toks[0] in BUMPS else None


def strip_token(title):
    return re.sub(r"\s{2,}", " ", TOKEN_RE.sub("", title or "")).strip()


def sections(body):
    """{heading: text} for each '## heading' in a Markdown body, HTML comments removed."""
    body = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if m:
            cur = m.group(1).strip().lower()
            out[cur] = ""
        elif cur is not None:
            out[cur] += line + "\n"
    return {k: v.strip() for k, v in out.items()}


def boxes(text):
    """[(ticked, label)] for each Markdown task-list item."""
    return [(m.group(1) != " ", m.group(2).strip()) for m in BOX_RE.finditer(text or "")]


# GitLab truncates CI_MERGE_REQUEST_DESCRIPTION to this many characters.
GITLAB_DESCRIPTION_LIMIT = 2700


def check_pr(title, body, required=SECTIONS, one_of=ONE_OF, all_of=ALL_OF, truncated=False, warn=None):
    """Problems with a merge request's title and description; empty when it is fine.

    truncated: the body is the start of a longer description, so a section missing from it may
    simply lie beyond the cut. Such sections are reported through `warn`, not as problems; every
    section that is present is still checked in full.
    """
    problems = []
    toks = release_tokens(title)
    if len(toks) > 1:
        problems.append(f"the title has {len(toks)} release tokens; use at most one")
    for t in toks:
        if t not in BUMPS:
            problems.append(f"[release:{t}] is not a release token; use [release:patch], [release:minor] or [release:major]")
    found = sections(body)
    # The cut may fall inside the last visible section: do not judge that one either.
    cut_short = list(found)[-1] if truncated and found else None
    for name in required:
        text = found.get(name.lower())
        if text is None:
            if truncated:
                if warn:
                    warn(f'section "## {name}" is not in the first {GITLAB_DESCRIPTION_LIMIT} characters GitLab passes to CI: not checked')
                continue
            problems.append(f'section "## {name}" is missing from the description')
        elif name.lower() == cut_short:
            if warn:
                warn(f'section "## {name}" may be cut off by the {GITLAB_DESCRIPTION_LIMIT}-character limit: not checked')
        elif not text:
            problems.append(f'section "## {name}" is empty (write "None" if that is the answer)')
    for name in one_of:
        if name.lower() == cut_short:
            continue
        items = boxes(found.get(name.lower()))
        if items and not any(t for t, _ in items):
            problems.append(f'section "## {name}": tick at least one box')
    for name in all_of:
        if name.lower() == cut_short:
            continue
        for ticked, label in boxes(found.get(name.lower())):
            if not ticked:
                problems.append(f'section "## {name}": unticked: {label}')
    return problems


def parse_version(tag, prefix="v"):
    m = re.fullmatch(re.escape(prefix) + r"(\d+)\.(\d+)\.(\d+)", tag or "")
    return tuple(int(x) for x in m.groups()) if m else None


def next_version(current, bump):
    major, minor, patch = current or (0, 0, 0)
    if bump == "major":
        return (major + 1, 0, 0)
    if bump == "minor":
        return (major, minor + 1, 0)
    return (major, minor, patch + 1)


def fmt(v):
    return "%d.%d.%d" % v


def release_notes(version, prefix, previous_tag, changes, web_compare=None):
    """Markdown notes. changes: dicts with ref, title, author, url, body (newest first)."""
    lines = [f"## {prefix}{version}", ""]
    if not changes:
        lines += ["No merged changes since the previous release.", ""]
    for bump in ("major", "minor", "patch", None):
        group = [c for c in changes if bump_of(c["title"]) == bump]
        if not group:
            continue
        lines += [f"### {NOTE_HEADINGS[bump]}", ""]
        for c in group:
            who = f" by @{c['author']}" if c.get("author") else ""
            lines.append(f"- {strip_token(c['title'])} ([{c['ref']}]({c['url']})){who}")
        lines.append("")
    impacts = []
    for c in changes:
        s = sections(c.get("body"))
        impact = s.get("operational impact", "")
        if impact and impact.lower().rstrip(".") not in ("none", "n/a", "no"):
            impacts.append(f"- **{c['ref']}**: " + " ".join(impact.split()))
    if impacts:
        lines += ["### Operational impact", ""] + impacts + [""]
    if previous_tag:
        lines.append(f"Changes since {previous_tag}" + (f": {web_compare}" if web_compare else "") + ".")
    else:
        lines.append("First release.")
    return "\n".join(lines).rstrip() + "\n"


# ---- git ------------------------------------------------------------------------------------------


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def latest_tag(prefix):
    """The highest vX.Y.Z tag reachable from HEAD, or None."""
    tags = git("tag", "--merged", "HEAD", "--list", prefix + "*").split()
    versions = sorted((v, t) for t in tags if (v := parse_version(t, prefix)))
    return versions[-1][1] if versions else None


def commits_since(tag, sha):
    rng = f"{tag}..{sha}" if tag else sha
    return set(git("rev-list", rng).split())


def tag_date(tag):
    return git("log", "-1", "--format=%cI", tag) if tag else None


# ---- providers ------------------------------------------------------------------------------------


def http(method, url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={**headers, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


class GitLab:
    def __init__(self, env):
        self.api = env["CI_API_V4_URL"].rstrip("/") + "/projects/" + urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
        self.web = env.get("CI_PROJECT_URL", "")
        self.h = {"PRIVATE-TOKEN": env["RELEASE_TOKEN"]}
        self.sha = env["CI_COMMIT_SHA"]
        self.branch = env.get("CI_DEFAULT_BRANCH", "main")

    def change_for_commit(self, sha):
        mrs = http("GET", f"{self.api}/repository/commits/{sha}/merge_requests", self.h) or []
        merged = [m for m in mrs if m.get("state") == "merged"]
        return self._norm(merged[0]) if merged else None

    def merged_since(self, since):
        out, page = [], 1
        while True:
            q = {"state": "merged", "target_branch": self.branch, "per_page": 100, "page": page, "order_by": "updated_at"}
            if since:
                q["updated_after"] = since
            batch = http("GET", f"{self.api}/merge_requests?" + urllib.parse.urlencode(q), self.h) or []
            out += [self._norm(m) for m in batch]
            if len(batch) < 100:
                return out
            page += 1

    def _norm(self, m):
        return {
            "ref": "!%d" % m["iid"],
            "title": m["title"],
            "author": (m.get("author") or {}).get("username"),
            "url": m["web_url"],
            "body": m.get("description") or "",
            "shas": {s for s in (m.get("merge_commit_sha"), m.get("squash_commit_sha"), m.get("sha")) if s},
            "merged_at": m.get("merged_at") or "",
        }

    def compare_url(self, old, new):
        return f"{self.web}/-/compare/{old}...{new}" if self.web else None

    def create_release(self, tag, name, notes):
        # tag_message makes it an annotated tag carrying the notes, so a mirror (e.g. GitHub) can
        # publish the same notes from the tag alone.
        http("POST", f"{self.api}/releases", self.h, {"tag_name": tag, "ref": self.sha, "name": name, "description": notes, "tag_message": notes})


class GitHub:
    def __init__(self, env):
        self.api = env.get("GITHUB_API_URL", "https://api.github.com").rstrip("/") + "/repos/" + env["GITHUB_REPOSITORY"]
        self.web = env.get("GITHUB_SERVER_URL", "https://github.com") + "/" + env["GITHUB_REPOSITORY"]
        self.h = {"Authorization": "Bearer " + env["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"}
        self.sha = env.get("RELEASE_SHA") or env["GITHUB_SHA"]
        self.branch = env.get("DEFAULT_BRANCH", "main")

    def change_for_commit(self, sha):
        prs = http("GET", f"{self.api}/commits/{sha}/pulls", self.h) or []
        merged = [p for p in prs if p.get("merged_at") and p["base"]["ref"] == self.branch]
        return self._norm(merged[0]) if merged else None

    def merged_since(self, since):
        out, page = [], 1
        while True:
            q = {"state": "closed", "base": self.branch, "sort": "updated", "direction": "desc", "per_page": 100, "page": page}
            batch = http("GET", f"{self.api}/pulls?" + urllib.parse.urlencode(q), self.h) or []
            out += [self._norm(p) for p in batch if p.get("merged_at")]
            if len(batch) < 100 or (since and batch[-1]["updated_at"] < since):
                return out
            page += 1

    def _norm(self, p):
        return {
            "ref": "#%d" % p["number"],
            "title": p["title"],
            "author": (p.get("user") or {}).get("login"),
            "url": p["html_url"],
            "body": p.get("body") or "",
            "shas": {s for s in (p.get("merge_commit_sha"), (p.get("head") or {}).get("sha")) if s},
            "merged_at": p.get("merged_at") or "",
        }

    def compare_url(self, old, new):
        return f"{self.web}/compare/{old}...{new}"

    def create_release(self, tag, name, notes):
        http("POST", f"{self.api}/releases", self.h, {"tag_name": tag, "target_commitish": self.sha, "name": name, "body": notes})


# ---- commands -------------------------------------------------------------------------------------


def write_outputs(env, **values):
    lines = "".join(f"{k}={v}\n" for k, v in values.items())
    path = env.get("GITHUB_OUTPUT") or "release.env"
    with open(path, "a") as f:
        f.write(lines)


def gitlab_mr(env):
    """Title and description of the pipeline's MR, read live so that editing the description and
    re-running the job is enough; falls back to the (possibly truncated) predefined variables."""
    if env.get("RELEASE_TOKEN") and env.get("CI_MERGE_REQUEST_IID"):
        gl = GitLab({**env, "CI_COMMIT_SHA": env.get("CI_COMMIT_SHA", "")})
        mr = http("GET", f"{gl.api}/merge_requests/{env['CI_MERGE_REQUEST_IID']}", gl.h)
        return mr["title"], mr.get("description") or ""
    return env.get("CI_MERGE_REQUEST_TITLE", ""), env.get("CI_MERGE_REQUEST_DESCRIPTION", "")


def cmd_check_pr(env):
    branch = env.get("CI_MERGE_REQUEST_SOURCE_BRANCH_NAME") or env.get("GITHUB_HEAD_REF") or ""
    skip = env.get("MR_CHECK_SKIP_BRANCHES", r"^(renovate|dependabot|document-duck)/")
    if skip and re.search(skip, branch):
        print(f"branch {branch} is a bot's (MR_CHECK_SKIP_BRANCHES): description not checked")
        return 0
    if "PR_TITLE" in env or "PR_BODY" in env:
        title, body = env.get("PR_TITLE", ""), env.get("PR_BODY", "")
    else:
        title, body = gitlab_mr(env)
    # Read from the predefined variable, the description may be cut short (gitlab_mr returns the
    # live one when it has a token).
    truncated = (
        "PR_BODY" not in env
        and not (env.get("RELEASE_TOKEN") and env.get("CI_MERGE_REQUEST_IID"))
        and (env.get("CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED") == "true" or len(body) >= GITLAB_DESCRIPTION_LIMIT)
    )

    def listed(name, default):
        return [x.strip() for x in env[name].split(",") if x.strip()] if env.get(name) else default

    warnings = []
    problems = check_pr(title, body, listed("PR_SECTIONS", SECTIONS), listed("PR_ONE_OF", ONE_OF), listed("PR_ALL_OF", ALL_OF), truncated, warnings.append)
    for w in warnings:
        print("::warning::" + w if env.get("GITHUB_ACTIONS") else "WARNING: " + w)
    if truncated:
        print("The description is longer than GitLab passes to CI. Set RELEASE_TOKEN (scope read_api is enough) to check all of it.")
    for p in problems:
        print("::error::" + p if env.get("GITHUB_ACTIONS") else "ERROR: " + p)
    if problems:
        print("\nFill in the description template (Default.md) and push again, or edit the description and re-run this job.")
        return 1
    bump = bump_of(title)
    print(f"description OK; merging this will cut a {bump} release" if bump else "description OK; no release token, so merging this will not cut a release")
    return 0


def cmd_release(env):
    prefix = env.get("TAG_PREFIX", "v")
    p = GitHub(env) if env.get("GITHUB_ACTIONS") else GitLab(env)
    change = p.change_for_commit(p.sha)
    bump = bump_of(change["title"]) if change else None
    if not bump:
        print(f"{change['ref'] if change else 'this commit'} has no release token in its title: no release")
        write_outputs(env, RELEASED="false")
        return 0
    if git("tag", "--points-at", p.sha, "--list", prefix + "*"):
        print("this commit is already tagged: no release")
        write_outputs(env, RELEASED="false")
        return 0
    prev = latest_tag(prefix)
    version = fmt(next_version(parse_version(prev, prefix), bump))
    tag = prefix + version
    in_range = commits_since(prev, p.sha)
    since = tag_date(prev)
    changes = [c for c in p.merged_since(since) if c["shas"] & in_range]
    if change["ref"] not in {c["ref"] for c in changes}:
        changes.insert(0, change)
    changes.sort(key=lambda c: c["merged_at"], reverse=True)
    notes = release_notes(version, prefix, prev, changes, p.compare_url(prev, tag) if prev else None)
    p.create_release(tag, tag, notes)
    print(f"released {tag} ({bump}, from {change['ref']}) with {len(changes)} change(s):\n\n{notes}")
    write_outputs(env, RELEASED="true", RELEASE_VERSION=version, RELEASE_TAG=tag)
    return 0


def main(argv):
    cmds = {"check-pr": cmd_check_pr, "release": cmd_release}
    if len(argv) != 2 or argv[1] not in cmds:
        print(__doc__)
        return 2
    return cmds[argv[1]](os.environ)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
