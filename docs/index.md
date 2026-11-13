# Overview

ci-templates provides reusable GitLab CI building blocks for repositories within an organization. It is a collection of CI templates and configuration that can be included in other GitLab projects to automate documentation generation and other CI/CD tasks.

## Purpose

The primary purpose of ci-templates is to provide a standardized way to include CI functionality in your repositories. The templates are designed to be included via GitLab's CI include mechanism and provide pre-configured CI pipelines that handle common tasks.

## AI Documentation Generation

The core feature of ci-templates is AI-driven documentation generation. The `ai-docs.yml` template regenerates documentation from a repository's own code using an OpenAI-compatible model, producing output compatible with Backstage TechDocs.

### How it works

- The template reads a repository's file tree, README, and a sample of source files
- It instructs the model to document **only what the files show** and to omit anything it cannot verify
- The model does not invent features; it documents existing code
- The generated documentation is a draft that should be reviewed

### Trigger conditions

- Runs on the **default branch only** — never on feature branches
- Runs **only when source files have changed** — a docs- or config-only push does not trigger it
- Never runs on its own commits — commits carry `[skip ci]`

This combination keeps token spend proportional to real code changes and prevents infinite loops.

### Configuration

The template requires the following CI variables:

| Variable | Notes |
|---|---|
| `OPENAI_API_KEY` | Masked. The model token. Seeded from Vault `secret/openai/docs`. |
| `OPENAI_BASE_URL` | Endpoint; defaults to `https://api.openai.com/v1`. Can point at a proxy or local model to change providers. |
| `OPENAI_MODEL` | Defaults to `gpt-4o`. |
| `GITLAB_TOKEN` | Masked. Must be able to push to the repo. |

### Cost

One chat completion per qualifying push, with the prompt capped at approximately 24,000 characters. At gpt-4o pricing, this is a fraction of a cent per run. The cap is deliberate: without it, a large repository could send its entire tree.

## Site Structure

The ci-templates documentation site is organized as follows:

- **Overview** — This page
- **AI Documentation Generation** — Details on the AI docs template
- **CI/CD Pipeline Configuration** — Pipeline setup details
- **Catalog Information** — Backstage catalog configuration
- **Documentation Review Process** — How generated docs are reviewed
- **Merge Requests for Documentation** — How documentation changes are submitted
- **MkDocs Site Configuration** — Site configuration details
- **Code Graph Generation** — Code graph generation capabilities

## Usage

To include the AI documentation template in a repository:

```yaml
include:
  - project: your-group/ci-templates
    file: ai-docs.yml
```

This brings in the pre-configured CI template that handles documentation generation from the repository's own code.
