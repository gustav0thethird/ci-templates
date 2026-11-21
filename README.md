# ci-templates

Reusable CI building blocks for GitLab CI and GitHub Actions. Every check has a GitLab template and
a GitHub action with the same name, running the same script or the same tool versions.

| | GitLab (`gitlab/`) | GitHub (`github/`) |
|---|---|---|
| Code quality and security: gitleaks, semgrep, trivy, ruff, vulture, pip-audit, eslint/knip/dependency-cruiser/npm audit, shellcheck, hadolint, yamllint, kubeconform | `gitlab/quality.yml` (report-only until `QUALITY_ENFORCE=1`) | `github/quality` (enforcing; `enforce: "0"` to report only) |
| MR/PR description check against the template | `gitlab/mr-checks.yml` | `github/mr-checks` |
| Title-driven releases (`[release:patch\|minor\|major]`), notes listing every MR/PR since the last release | `gitlab/release.yml` | `github/release` |
| MR/PR description template | `gitlab/templates/Default.md` → `.gitlab/merge_request_templates/Default.md` | `github/templates/Default.md` → `.github/pull_request_template.md` |
| GitOps image-tag bump | `gitlab/deploy-bump.yml` | |
| Stay on the latest release with every template (managed `.gitlab/ci-templates.yml`, auto-merged MR) | `gitlab/ci-templates-update.yml` | |
| AI docs, code graph, GitHub mirror | `gitlab/ai-docs.yml`, `gitlab/graphify.yml`, `gitlab/mirror.yml` | |

GitLab pipelines run in stages, each one waiting for the one before:

```
.pre      mr_description
lint      py_ruff, py_vulture, js_quality, sh_shellcheck, docker_hadolint, yaml_lint, k8s_kubeconform
test      your repo's own tests
security  secrets_gitleaks, sast_semgrep, vuln_trivy, py_audit
build     your images
deploy    deploy-bump (and your deploy jobs)
docs      ai_docs, ai_docs_review, graphify
mirror    mirror_to_github (runs even when earlier stages failed, so GitHub never falls behind)
.post     release, ci_templates_update
```

Every `gitlab/` template declares this `stages:` list, so any combination of them works. A repo that
declares its own `stages:` must include these names in this order (adding its own between them).
Quality jobs are `allow_failure` until `QUALITY_ENFORCE=1`, so findings show without blocking later
stages; a failing `mr_description` in `.pre` does block them.

**v1 compatibility.** The root files (`quality.yml`, `ai-docs.yml`, `graphify.yml`, `mirror.yml`,
`deploy-bump.yml`) are frozen at **v1.0.1**: everything in `test`, ordered with `needs:`, which fits
repos with their own `stages:` lists. Move a repo to v2 by including `gitlab/<name>.yml` with
`ref: v2.0.0` (and the stage names above, if it declares `stages:`).

Shared scripts live in `scripts/` (standard-library Python). The root-level `ai-docs.yml`,
`graphify.yml`, `mirror.yml`, `quality.yml` and `deploy-bump.yml` are one-line includes of their
`gitlab/` versions, kept so existing `include:` lines keep working.

## Using it

**Recommended (GitLab): every template, always the latest release.** Include one generated file
and let `ci_templates_update` keep it current:

```yaml
# .gitlab-ci.yml
include:
  - local: .gitlab/ci-templates.yml   # generated: never edit by hand
# the repo's own jobs (test, build, ...) go here
```

Create `.gitlab/ci-templates.yml` once with `python3 scripts/ci-templates-update.py render` (it needs
`CI_API_V4_URL`, `RELEASE_TOKEN` and `CI_PROJECT_ID` in the environment), or copy it from a repo that has one.
It includes every `gitlab/*.yml` at the latest release tag and pins `CI_TEMPLATES_REF` to that tag on
every job that downloads a script, so YAML and scripts always come from the same release. On each
default-branch pipeline `ci_templates_update` re-renders it for the newest release (and syncs the MR
template); if anything changed it opens an MR from `ci-templates/update` and sets it to merge when its
pipeline passes. Leave templates out with `CI_TEMPLATES_EXCLUDE=mirror.yml,...`.

Needs `RELEASE_TOKEN` (protected, masked, scope `api`, Maintainer), the same token `release` uses.

GitLab, same instance, choosing templates by hand:

```yaml
include:
  - project: your-group/ci-templates
    ref: v2.0.0            # or main
    file: [gitlab/mr-checks.yml, gitlab/quality.yml, gitlab/release.yml]
```

GitLab, any other instance (scripts are then read from GitHub: set
`CI_TEMPLATES_RAW_URL=https://raw.githubusercontent.com/gustav0thethird/ci-templates/v2.0.0`):

```yaml
include:
  - remote: https://raw.githubusercontent.com/gustav0thethird/ci-templates/v2.0.0/gitlab/mr-checks.yml
  - remote: https://raw.githubusercontent.com/gustav0thethird/ci-templates/v2.0.0/gitlab/release.yml
```

GitHub Actions:

```yaml
jobs:
  quality:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: gustav0thethird/ci-templates/github/quality@v2.0.0
  pr-description:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-24.04
    steps:
      - uses: gustav0thethird/ci-templates/github/mr-checks@v2.0.0
```

and a `release` job as shown at the top of `github/release/action.yml`.

## Release token

`gitlab/release.yml` needs `RELEASE_TOKEN` to tag releases. `gitlab/mr-checks.yml` also uses it,
when visible, to read the full MR description (the `CI_MERGE_REQUEST_DESCRIPTION` variable is cut
at 2700 characters). Set it once for every project:

| | |
|---|---|
| where | CI/CD variable `RELEASE_TOKEN` on your top-level GitLab group (Settings → CI/CD → Variables), inherited by every project and subgroup |
| flags | protected (only protected branches and tags see it: `release` runs on the default branch, so it does; MR pipelines from unprotected branches do not, and `mr_description` falls back to the cut variable), masked, all environments |
| value | the **release-bot** group access token on that group: role Maintainer (can create tags, including protected ones), scopes `api`, `write_repository`, set an expiry and rotate it |
| used by | `release` (tags releases), `ci_templates_update` (opens and auto-merges the template-update MRs), and `mr_description` where the variable is visible |

A project-level `RELEASE_TOKEN` overrides the group one for that project; your-group/ci-templates still
has one (a `release-bot` project access token, has an expiry), which can go once the group
token is the only one wanted.

**Rotate** before expiry: Group → Settings → Access tokens → rotate `release-bot` (or create a new
one with the same role and scopes), paste the new value into the group variable, then revoke the old
token. Nothing else changes; the next default-branch pipeline uses it.

**Outside your group:** create a project or group access token (Maintainer, `api`) and store it as a
protected, masked `RELEASE_TOKEN` variable. Without it the `release` job does not run.

## Releases of this repository

Merge requests here use the same rules: fill in `Default.md`, and put `[release:patch]`,
`[release:minor]` or `[release:major]` in the title to cut a release when it merges. Pin a tag
(`v2.0.0`) rather than `main` from outside the your group.

## ai-docs.yml

Regenerates `docs/index.md` from a repo's own code with an OpenAI-compatible
model, for Backstage TechDocs. Opt a repo in:

```yaml
include:
  - project: your-group/ci-templates
    file: gitlab/ai-docs.yml
```

### When it runs

- **Default branch only** - never on feature branches.
- **Only when source changed** - a docs- or config-only push does not trigger it.
- **Never on its own commits** - they carry `[skip ci]`.

That combination keeps token spend proportional to real code changes and makes
loops impossible.

### Configuration (group CI variables on your group)

| Variable | Notes |
|---|---|
| `OPENAI_API_KEY` | masked. The model token. Kept in your secret store, never in the repo. |
| `OPENAI_BASE_URL` | endpoint; defaults to `https://api.openai.com/v1`. Point at a proxy or a local model to change providers. |
| `OPENAI_MODEL` | defaults to `gpt-4o`. |
| `GITLAB_TOKEN` | masked. Must be able to push to the repo. |

### What the model is and isn't allowed to do

The prompt is built from the repo's file tree, README and a sample of source
files, and the model is instructed to document **only what the files show** and
to omit anything it cannot verify. It does not invent features. Review the first
generated page per repo - it is a draft, not gospel.

### Cost

One chat completion per qualifying push, prompt capped at ~24k characters. At
gpt-4o pricing that is a fraction of a cent per run. The cap is deliberate:
without it a large repo could send its whole tree.

## Licence

Apache-2.0, see [LICENSE](LICENSE).
