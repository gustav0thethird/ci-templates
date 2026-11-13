# Catalog Information

This document describes the CI templates for generating documentation and how they integrate with Backstage TechDocs.

## Overview

The `ci-templates` repository provides reusable GitLab CI building blocks specifically designed for generating AI-driven documentation from code repositories. The templates utilize an OpenAI-compatible model to regenerate documentation based on the repository's code, ensuring that the documentation reflects the actual state of the codebase.

## ai-docs.yml

The `ai-docs.yml` file is responsible for regenerating the `docs/index.md` file from the repository's code. To integrate this functionality, a repository must include the following in its CI configuration:

```yaml
include:
  - project: your-group/ci-templates
    file: ai-docs.yml
```

### Execution Conditions

- **Default Branch Only**: The documentation generation process runs exclusively on the default branch and does not trigger on feature branches.
- **Source Change Requirement**: The process only executes when there are changes to the source code. Documentation or configuration-only pushes do not trigger the generation.
- **Skip CI on Own Commits**: Commits made by the CI process itself are marked with `[skip ci]`, preventing infinite loops.

This setup ensures that the token usage is proportional to actual code changes, optimizing resource expenditure.

### Configuration Variables

The following group CI variables must be configured in the `your-org` group:

| Variable           | Notes                                                                 |
|--------------------|-----------------------------------------------------------------------|
| `OPENAI_API_KEY`   | Masked. The model token, seeded from Vault `secret/openai/docs`.     |
| `OPENAI_BASE_URL`  | Endpoint; defaults to `https://api.openai.com/v1`. Can be pointed to a proxy or local model. |
| `OPENAI_MODEL`     | Defaults to `gpt-4o`.                                                 |
| `GITLAB_TOKEN`     | Masked. Must have permissions to push to the repository.             |

### Model Limitations

The AI model is designed to document only what is verifiable from the repository's file structure, README, and a sample of source files. It is instructed to avoid inventing features or content that cannot be confirmed. Users are encouraged to review the first generated documentation page, as it serves as a draft rather than a definitive version.

### Cost Considerations

The cost of using the AI model is minimal, with one chat completion per qualifying push and a prompt character limit of approximately 24,000 characters. This cap is intentional to prevent large repositories from overwhelming the system with excessive data.

## Relevant Files

- **catalog-info.yaml**: Defines the `ci-templates` component and its API for generating AI-driven documentation from code repositories.

## Source

### catalog-info.yaml

```yaml
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: ci-templates
  annotations:
    backstage.io/techdocs-ref: dir:.
    example.com/capabilities: Regenerates documentation from a repo's code using an
      OpenAI-compatible model.; Summarizes code and configuration files for documentation
      purposes.; Creates a structured documentation plan based on the README and code
      map.; Writes documentation pages based on the generated plan and source files.
  description: Reusable GitLab CI templates for generating AI-driven documentation
    from code repositories.
  tags:
  - gitlab-ci
  - ai-documentation
  - reusable-templates
  - code-generation
  - techdocs
spec:
  type: service
  lifecycle: production
  owner: your-org
  providesApis:
  - ci-templates-api

---
apiVersion: backstage.io/v1alpha1
kind: API
metadata:
  name: ci-templates-api
  description: HTTP API exposed by ci-templates
spec:
  type: openapi
  lifecycle: production
  owner: your-org
  definition: "openapi: 3.0.0\ninfo:\n  title: ci-templates API\n  version: 1.0.0\n\
    paths:\n  /v1/chat/completions:\n    post:\n      summary: Generates chat completions\
    \ using an OpenAI-compatible model.\n      responses:\n        '200':\n      \
    \    description: OK\n"
```
