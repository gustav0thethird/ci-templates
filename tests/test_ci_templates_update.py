"""Rendering .gitlab/ci-templates.yml from the real gitlab/ templates, and the generated MR description."""

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


upd = load("ci_templates_update", "ci-templates-update.py")
release = load("release", "release.py")
TEMPLATES = {f"gitlab/{p.name}": p.read_text() for p in sorted((ROOT / "gitlab").glob("*.yml"))}
MR_TEMPLATE = (ROOT / "gitlab" / "templates" / "Default.md").read_text()


class Render(unittest.TestCase):
    def test_every_template_except_nested(self):
        files = upd.select_files(TEMPLATES)
        self.assertIn("gitlab/ci-templates-update.yml", files)
        self.assertIn("gitlab/ai-docs.yml", files)
        # ai-docs.yml includes graphify.yml itself
        self.assertNotIn("gitlab/graphify.yml", files)
        self.assertEqual(set(files) | {"gitlab/graphify.yml"}, set(TEMPLATES))

    def test_exclude_by_name_or_path(self):
        files = upd.select_files(TEMPLATES, ["mirror.yml", " gitlab/deploy-bump.yml", ""])
        self.assertNotIn("gitlab/mirror.yml", files)
        self.assertNotIn("gitlab/deploy-bump.yml", files)

    def test_scripts_pinned_to_the_same_ref(self):
        out = upd.render("your-group/ci-templates", "v9.9.9", TEMPLATES)
        self.assertIn("    ref: v9.9.9\n", out)
        for job in ("release", "mr_description", "ai_docs", "ai_docs_review", ".deploy_bump", "ci_templates_update"):
            self.assertIn(f"\n{job}:\n  variables:\n    CI_TEMPLATES_REF: v9.9.9\n", out, job)
        self.assertNotIn("graphify_publish:", out)  # does not use CI_TEMPLATES_REF
        self.assertEqual(upd.current_ref(out), "v9.9.9")

    def test_pins_only_jobs_that_are_included(self):
        out = upd.render("your-group/ci-templates", "v1.2.3", TEMPLATES, ["release.yml"])
        self.assertNotIn("\nrelease:\n", out)

    def test_jobs_using_templates_ref(self):
        text = "stages: [a]\nvariables:\n  CI_TEMPLATES_REF: x\njob_a:\n  variables:\n    CI_TEMPLATES_REF: main\njob_b:\n  script: [true]\n"
        self.assertEqual(upd.jobs_using_templates_ref(text), ["job_a"])

    def test_anchor_merges_are_followed(self):
        text = ".base: &base\n  variables:\n    CI_TEMPLATES_REF: main\n.rules: &rules\n  rules: []\njob_a:\n  <<: [*base, *rules]\njob_b:\n  <<: *rules\n"
        self.assertEqual(upd.jobs_using_templates_ref(text), [".base", "job_a"])


class Description(unittest.TestCase):
    def test_passes_the_mr_check(self):
        body = upd.mr_description(MR_TEMPLATE, "v2.0.0", "v2.1.0", ["gitlab/release.yml"])
        self.assertEqual(release.check_pr("ci: ci-templates v2.0.0 -> v2.1.0", body), [])
        self.assertIn("- [x] CI, tests or maintenance only", body)
        self.assertNotIn("<!--", body)


if __name__ == "__main__":
    unittest.main()
