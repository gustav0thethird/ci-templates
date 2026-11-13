# Usage Instructions

This document provides instructions on how to utilize the `ci-templates` in your own repositories.

## Including CI Templates

To use the CI templates provided by `ci-templates`, include the following lines in your `.gitlab-ci.yml` file:

```yaml
include:
  - project: your-group/ci-templates
    file: ai-docs.yml
  - project: your-group/ci-templates
    file: mirror.yml
```

This configuration allows your repository to leverage the reusable jobs for generating documentation and mirroring to GitHub.

## AI Documentation Generation

To regenerate documentation using AI, you need to opt-in by including the `ai-docs.yml` file in your CI configuration:

```yaml
include:
  - project: your-group/ci-templates
    file: ai-docs.yml
```

### When It Runs

The AI documentation generation runs under the following conditions:

- **Default branch only**: It does not trigger on feature branches.
- **Only when source changed**: A push that only modifies documentation or configuration files will not trigger the job.
- **Never on its own commits**: Commits made by the CI process will carry `[skip ci]`, preventing loops.

### Configuration Variables

You need to set the following group CI variables in your GitLab project:

| Variable          | Notes                                                                 |
|-------------------|-----------------------------------------------------------------------|
| `OPENAI_API_KEY`  | Masked. The model token, seeded from Vault `secret/openai/docs`.     |
| `OPENAI_BASE_URL` | Endpoint; defaults to `https://api.openai.com/v1`.                   |
| `OPENAI_MODEL`    | Defaults to `gpt-4o`.                                                 |
| `GITLAB_TOKEN`    | Masked. Must have permissions to push to the repository.             |

### Model Constraints

The AI model is designed to document only what is verifiable from the repository's file tree, README, and a sample of source files. It does not invent features. Review the first generated documentation page as it serves as a draft.

### Cost Considerations

Each qualifying push incurs a cost of one chat completion, with the prompt capped at approximately 24,000 characters. This cap is intentional to manage costs effectively.

## Relevant Files Overview

The following files are part of the `ci-templates` repository and are relevant for documentation generation:

- **.gitlab-ci.yml**: Defines the CI/CD pipeline configuration for generating AI documentation and mirroring to GitHub.
- **ai-docs.yml**: Contains reusable jobs for generating multi-page MkDocs documentation from the repository's code.
- **catalog-info.yaml**: Describes the CI templates for generating documentation using OpenAI models in your repositories.
- **gen-docs.py**: A script that generates documentation using a two-pass process via an OpenAI-compatible endpoint.
- **merge-docs-mr.py**: Opens and merges a merge request for the generated documentation branch.
- **mirror.yml**: Defines a job for mirroring the repository to GitHub.
- **mkdocs.yml**: Defines the structure and navigation of the MkDocs documentation site.
- **review-docs.py**: Compares committed documentation against the code to identify discrepancies.

By following these instructions, you can effectively integrate the `ci-templates` into your own repositories for documentation generation and management.
