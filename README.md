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
| AI docs, code graph, GitHub mirror | `gitlab/ai-docs.yml`, `gitlab/graphify.yml`, `gitlab/mirror.yml` | |

GitLab jobs run in a fixed order. Only the stages every repo already has are used (`.pre`, `test`,
`.post`), so repos with their own `stages:` need no changes, and `needs:` chains order the jobs inside
`test`:

```
.pre   mr_description
test   lint: py_ruff, py_vulture, js_quality, sh_shellcheck, docker_hadolint, yaml_lint
         -> security: secrets_gitleaks, sast_semgrep, vuln_trivy, py_audit, k8s_kubeconform
           -> ai_docs, graphify -> ai_docs_review -> mirror_to_github
.post  release
```

Quality jobs stay `allow_failure`, so a red lint job keeps the order without blocking docs or the mirror.

Shared scripts live in `scripts/` (standard-library Python). The root-level `ai-docs.yml`,
`graphify.yml`, `mirror.yml`, `quality.yml` and `deploy-bump.yml` are one-line includes of their
`gitlab/` versions, kept so existing `include:` lines keep working.

## Using it

GitLab, same instance:

```yaml
include:
  - project: your-group/ci-templates
    ref: v1.0.0            # or main
    file: [gitlab/quality.yml, gitlab/mr-checks.yml, gitlab/release.yml]
```

GitLab, any other instance (scripts are then read from GitHub: set
`CI_TEMPLATES_RAW_URL=https://raw.githubusercontent.com/gustav0thethird/ci-templates/v1.0.0`):

```yaml
include:
  - remote: https://raw.githubusercontent.com/gustav0thethird/ci-templates/v1.0.0/gitlab/mr-checks.yml
  - remote: https://raw.githubusercontent.com/gustav0thethird/ci-templates/v1.0.0/gitlab/release.yml
```

GitHub Actions:

```yaml
jobs:
  quality:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: gustav0thethird/ci-templates/github/quality@v1.0.0
  pr-description:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-24.04
    steps:
      - uses: gustav0thethird/ci-templates/github/mr-checks@v1.0.0
```

and a `release` job as shown at the top of `github/release/action.yml`.

## Releases of this repository

Merge requests here use the same rules: fill in `Default.md`, and put `[release:patch]`,
`[release:minor]` or `[release:major]` in the title to cut a release when it merges. Pin a tag
(`v1.0.0`) rather than `main` from outside the your group.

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
