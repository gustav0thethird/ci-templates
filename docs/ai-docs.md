# AI Documentation Generation

## Overview

The `ci-templates` repository provides reusable GitLab CI building blocks for your repos. One of these building blocks is `ai-docs.yml`, which regenerates `docs/index.md` from a repo's own code using an OpenAI-compatible model, producing Backstage TechDocs documentation.

## Opt-in

A repo opts in by including the template:

```yaml
include:
  - project: your-group/ci-templates
    file: ai-docs.yml
```

## Configuration

The template uses group CI variables set on the `your-org` group. These variables are masked and seeded from Vault.

| Variable | Notes |
|---|---|
| `OPENAI_API_KEY` | Masked. The model token, seeded from Vault `secret/openai/docs`. |
| `OPENAI_BASE_URL` | Endpoint; defaults to `https://api.openai.com/v1`. Point at a proxy or a local model to change providers. |
| `OPENAI_MODEL` | Defaults to `gpt-4o`. |
| `GITLAB_TOKEN` | Masked. Must be able to push to the repo. |

Optional variables:

| Variable | Notes |
|---|---|
| `DOCS_REPLAN` | Set to `1` to rebuild the page structure. |
| `DOCS_MAX_PAGES` | Default 8. |
| `DOCS_MAX_FILES` | Default 400. |

## How It Works

The process is a two-pass, diff-aware MkDocs documentation generator:

1. **MAP** — Summarizes every code/config file in one sentence into `docs/.codemap.json`. This is diff-aware: only files whose content changed are re-summarized.
2. **PLAN** — From the README (the authoritative source for the project's purpose) and the full code map, chooses the page set into `docs/.docsplan.json`.
3. **WRITE** — Each page is generated from the README, the map entries, and the actual source of the files that feed it. Only pages whose inputs changed are rebuilt.
4. **NAV / CATALOG** — Rewrites `mkdocs.yml` nav and refreshes `catalog-info.yaml` description and tags.

The generator is invoked by `gen-docs.py`, which uses an OpenAI-compatible endpoint (OpenWebUI is the gateway in this estate). It requires Python 3 and PyYAML.

## Diff-Aware Regeneration

The generator is designed to be diff-aware:

- It plans the page set for the repo, then rebuilds **only** the pages whose source globs changed in the push.
- It skips when no source files changed (docs-only or metadata pushes).
- It never runs on feature branches — only on the default branch.
- It never runs on its own commits (they carry `[skip ci]`).

This combination keeps token spend proportional to real code changes and makes loops impossible.

## What the Model Is and Isn't Allowed to Do

The prompt is built from the repo's file tree, README, and a sample of source files. The model is instructed to document **only what the files show** and to omit anything it cannot verify. It does not invent features.

Review the first generated page per repo — it is a draft, not gospel.

## Cost

One chat completion per qualifying push, prompt capped at ~24k characters. At gpt-4o pricing, that is a fraction of a cent per run. The cap is deliberate: without it, a large repo could send its whole tree.

## Operational Details

- The template includes `graphify.yml` for code graphs.
- Both `ai_docs` and `ai_docs_review` jobs are part of the template. `ai_docs_review` is advisory: it reviews the committed docs against the code and publishes `docs-review.md` as an artifact. It never blocks, never edits docs.
- The generator exits cleanly with exit code 3 ("no doc changes") when nothing changed, so an unconditional run is cheap.
- The self-merge commit carries `[skip ci]`, so regeneration cannot loop.
- Scheduled pipelines only trigger regeneration if `DOCS_REPLAN=1` is set, preventing daily churn from schedule-based pipelines.
