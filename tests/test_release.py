"""Release tokens, description checks, version bumps, notes, and a full release against a temporary repo."""

import importlib.util
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

TEMPLATE = (ROOT / "gitlab" / "templates" / "Default.md").read_text()
GOOD_BODY = TEMPLATE.replace("- [ ] Bug fix", "- [x] Bug fix").replace("## Checklist", "## CHECKLIST")
GOOD_BODY = (
    GOOD_BODY[: GOOD_BODY.index("## CHECKLIST")]
    + "## Checklist\n\n"
    + "".join(line.replace("[ ]", "[x]") + "\n" for line in TEMPLATE[TEMPLATE.index("## Checklist") :].splitlines()[1:] if line.startswith("- [ ]"))
)
for heading, text in (
    ("Summary", "Adds a thing."),
    ("Why", "Because."),
    ("Ticket", "#12"),
    ("Operational impact", "New value board.foo, default off."),
    ("Implementation plan", "Small change."),
    ("Testing", "Unit tests."),
    ("Backout plan", "Revert the MR."),
    ("Breaking changes", "None"),
):
    GOOD_BODY = GOOD_BODY.replace(f"## {heading}\n", f"## {heading}\n\n{text}\n", 1)


class Tokens(unittest.TestCase):
    def test_bump_of(self):
        self.assertEqual(release.bump_of("Fix reaper [release:patch]"), "patch")
        self.assertEqual(release.bump_of("[Release:MINOR] board filters"), "minor")
        self.assertIsNone(release.bump_of("Fix reaper"))
        self.assertIsNone(release.bump_of("x [release:huge]"))
        self.assertIsNone(release.bump_of("x [release:patch] [release:major]"))

    def test_strip_token(self):
        self.assertEqual(release.strip_token("Fix  reaper [release:patch]"), "Fix reaper")


class CheckPr(unittest.TestCase):
    def test_filled_template_passes(self):
        self.assertEqual(release.check_pr("Add a thing [release:minor]", GOOD_BODY), [])

    def test_untouched_template_fails(self):
        problems = release.check_pr("x", TEMPLATE)
        # 8 empty text sections, no change type ticked, 5 unticked checklist items.
        self.assertEqual(len(problems), 14, problems)

    def test_change_type_needs_a_tick(self):
        problems = release.check_pr("x", GOOD_BODY.replace("- [x] Bug fix", "- [ ] Bug fix"))
        self.assertEqual(problems, ['section "## Change type": tick at least one box'])

    def test_checklist_needs_every_tick(self):
        body = GOOD_BODY.replace("- [x] No secrets", "- [ ] No secrets")
        problems = release.check_pr("x", body)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("unticked: No secrets", problems[0])

    def test_missing_section_and_bad_token(self):
        body = GOOD_BODY.replace("## Backout plan", "## Something else")
        problems = release.check_pr("x [release:big]", body)
        self.assertTrue(any("Backout plan" in p and "missing" in p for p in problems), problems)
        self.assertTrue(any("release:big" in p for p in problems), problems)

    def test_templates_are_one_template(self):
        self.assertEqual((ROOT / "github" / "templates" / "Default.md").read_text(), TEMPLATE)
        self.assertEqual((ROOT / ".gitlab" / "merge_request_templates" / "Default.md").read_text(), TEMPLATE)

    def test_truncated_description_checks_what_it_can_see(self):
        cut = GOOD_BODY[: GOOD_BODY.index("## Testing")]  # later sections lie beyond the cut
        warnings = []
        self.assertEqual(release.check_pr("x", cut, truncated=True, warn=warnings.append), [])
        self.assertTrue(any("Backout plan" in w for w in warnings), warnings)
        self.assertEqual(len(release.check_pr("x", cut)), 4)  # untruncated: really missing
        empty = cut.replace("Adds a thing.", "")
        self.assertEqual(
            release.check_pr("x", empty, truncated=True, warn=lambda _: None), ['section "## Summary" is empty (write "None" if that is the answer)']
        )

    def test_section_cut_off_at_the_limit_is_not_judged(self):
        cut = GOOD_BODY[: GOOD_BODY.index("## Testing") + len("## Testing\n")]  # heading kept, text cut
        warnings = []
        self.assertEqual(release.check_pr("x", cut, truncated=True, warn=warnings.append), [])
        self.assertTrue(any("Testing" in w and "cut off" in w for w in warnings), warnings)
        checklist = GOOD_BODY[: GOOD_BODY.index("- [x] No secrets")]  # only part of the checklist visible
        self.assertEqual(release.check_pr("x", checklist.replace("- [x] Small", "- [ ] Small"), truncated=True, warn=lambda _: None), [])

    def test_gitlab_truncation_is_detected_from_the_variable_or_the_length(self):
        cut = GOOD_BODY[: GOOD_BODY.index("## Testing")]
        env = {"CI_MERGE_REQUEST_TITLE": "x", "CI_MERGE_REQUEST_DESCRIPTION": cut, "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "feature/x"}
        self.assertEqual(release.cmd_check_pr(env), 1)
        self.assertEqual(release.cmd_check_pr({**env, "CI_MERGE_REQUEST_DESCRIPTION_IS_TRUNCATED": "true"}), 0)
        long_cut = (cut + " " * release.GITLAB_DESCRIPTION_LIMIT)[: release.GITLAB_DESCRIPTION_LIMIT]
        self.assertEqual(release.cmd_check_pr({**env, "CI_MERGE_REQUEST_DESCRIPTION": long_cut}), 0)

    def test_bot_branches_are_skipped(self):
        rc = release.cmd_check_pr({"CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "renovate/x", "CI_MERGE_REQUEST_TITLE": "x"})
        self.assertEqual(rc, 0)


class Versions(unittest.TestCase):
    def test_next_version(self):
        self.assertEqual(release.next_version(None, "patch"), (0, 0, 1))
        self.assertEqual(release.next_version((1, 2, 3), "patch"), (1, 2, 4))
        self.assertEqual(release.next_version((1, 2, 3), "minor"), (1, 3, 0))
        self.assertEqual(release.next_version((1, 2, 3), "major"), (2, 0, 0))
        self.assertIsNone(release.parse_version("v1.2"))
        self.assertEqual(release.parse_version("v10.0.2"), (10, 0, 2))


class Notes(unittest.TestCase):
    def test_groups_and_impact(self):
        changes = [
            {"ref": "#3", "title": "Break values [release:major]", "author": "a", "url": "u3", "body": GOOD_BODY},
            {"ref": "#2", "title": "Docs typo", "author": "b", "url": "u2", "body": "## Operational impact\nNone\n"},
            {"ref": "#1", "title": "Fix reaper [release:patch]", "author": "c", "url": "u1", "body": ""},
        ]
        n = release.release_notes("2.0.0", "v", "v1.4.0", changes, "https://x/compare")
        self.assertIn("### Breaking changes\n\n- Break values ([#3](u3)) by @a", n)
        self.assertIn("### Fixed\n\n- Fix reaper ([#1](u1))", n)
        self.assertIn("### Other changes\n\n- Docs typo ([#2](u2))", n)
        self.assertIn("**#3**: New value board.foo, default off.", n)
        self.assertNotIn("**#2**", n)
        self.assertIn("Changes since v1.4.0: https://x/compare.", n)


class GitLabRelease(unittest.TestCase):
    def test_release_is_an_annotated_tag_with_the_notes(self):
        sent = []
        orig = release.http
        release.http = lambda method, url, headers, body=None: sent.append((method, url, body))
        try:
            gl = release.GitLab({"CI_API_V4_URL": "https://gl/api/v4", "CI_PROJECT_ID": "7", "RELEASE_TOKEN": "t", "CI_COMMIT_SHA": "abc"})
            gl.create_release("v1.0.0", "v1.0.0", "notes")
        finally:
            release.http = orig
        method, url, body = sent[0]
        self.assertEqual((method, url), ("POST", "https://gl/api/v4/projects/7/releases"))
        self.assertEqual((body["ref"], body["description"], body["tag_message"]), ("abc", "notes", "notes"))


class FakeProvider:
    def __init__(self, sha, title, merged):
        self.sha, self.title, self.merged, self.created = sha, title, merged, None

    def change_for_commit(self, sha):
        return {"ref": "#9", "title": self.title, "author": "gus", "url": "u9", "body": "", "shas": {sha}, "merged_at": "9"}

    def merged_since(self, since):
        return self.merged

    def compare_url(self, old, new):
        return f"cmp/{old}...{new}"

    def create_release(self, tag, name, notes):
        self.created = (tag, notes)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.d.name)
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        os.environ.update(env)
        subprocess.run(["git", "init", "-q", "-b", "main"], check=True)
        self.c = lambda m: (subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", m], check=True), release.git("rev-parse", "HEAD"))[1]

    def tearDown(self):
        os.chdir(self.cwd)
        self.d.cleanup()

    def run_release(self, provider):
        out = pathlib.Path(self.d.name) / "out.env"
        orig = release.GitHub
        release.GitHub = lambda env: provider
        try:
            rc = release.cmd_release({"GITHUB_ACTIONS": "true", "GITHUB_OUTPUT": str(out)})
        finally:
            release.GitHub = orig
        return rc, out.read_text()

    def test_notes_cover_only_changes_since_last_tag(self):
        old = self.c("old")
        subprocess.run(["git", "tag", "v1.2.3"], check=True)
        a = self.c("a")
        b = self.c("b")
        merged = [
            {"ref": "#7", "title": "Older, already released", "author": "x", "url": "u7", "body": "", "shas": {old}, "merged_at": "1"},
            {"ref": "#8", "title": "Feature [release:minor]", "author": "y", "url": "u8", "body": "", "shas": {a}, "merged_at": "2"},
            {"ref": "#9", "title": "Fix [release:patch]", "author": "gus", "url": "u9", "body": "", "shas": {b}, "merged_at": "3"},
        ]
        p = FakeProvider(b, "Fix [release:patch]", merged)
        rc, out = self.run_release(p)
        self.assertEqual(rc, 0)
        self.assertIn("RELEASE_TAG=v1.2.4", out)
        tag, notes = p.created
        self.assertEqual(tag, "v1.2.4")
        self.assertIn("#8", notes)
        self.assertIn("#9", notes)
        self.assertNotIn("#7", notes)
        self.assertIn("cmp/v1.2.3...v1.2.4", notes)

    def test_no_token_no_release(self):
        sha = self.c("x")
        p = FakeProvider(sha, "Just a change", [])
        rc, out = self.run_release(p)
        self.assertEqual((rc, out.strip(), p.created), (0, "RELEASED=false", None))

    def test_first_release(self):
        sha = self.c("first")
        p = FakeProvider(sha, "Initial [release:minor]", [])
        _, out = self.run_release(p)
        self.assertIn("RELEASE_TAG=v0.1.0", out)
        self.assertIn("First release.", p.created[1])


if __name__ == "__main__":
    unittest.main()
