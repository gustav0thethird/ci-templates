# Configuration Variables

This document provides a detailed list of configuration variables used in the CI setup for the `ci-templates` repository. Each variable is described along with its purpose and usage.

## ai-docs.yml Configuration Variables

The `ai-docs.yml` file contains reusable jobs for generating multi-page MkDocs documentation from the repository's code. The following configuration variables are utilized within this setup:

| Variable             | Notes                                                                                     |
|----------------------|-------------------------------------------------------------------------------------------|
| `OPENAI_API_KEY`     | Masked. The model token, seeded from Vault `secret/openai/docs`.                        |
| `OPENAI_BASE_URL`    | The endpoint for the OpenAI API; defaults to `https://api.openai.com/v1`. Can be pointed at a proxy or a local model to change providers. |
| `OPENAI_MODEL`       | Defaults to `gpt-4o`. This specifies the model to be used for generating documentation.   |
| `GITLAB_TOKEN`       | Masked. A token that must have permissions to push to the repository.                    |
| `DOCS_REPLAN`        | Optional. Set to `1` to rebuild the page structure.                                      |
| `DOCS_MAX_PAGES`     | Optional. Limits the number of pages to generate; defaults to `8`.                       |

## Job Descriptions

### ai_docs

- **Purpose**: Regenerates a multi-page MkDocs site (including `docs/*.md` and the navigation in `mkdocs.yml`) from the repository's own code.
- **Behavior**: The job is diff-aware, meaning it plans the page set for the repository and rebuilds only the pages whose source files have changed in the push. It commits the results to the repository.

### ai_docs_review

- **Purpose**: Provides an advisory review of the committed documentation against the code.
- **Behavior**: Publishes `docs-review.md` as an artifact. This job never blocks the pipeline and does not edit documentation.

## Execution Conditions

The jobs defined in `ai-docs.yml` are designed to be loop-safe and cost-aware:

- **Branch Restrictions**: The jobs run only on the default branch and are skipped if no source files have changed (e.g., during documentation-only or metadata pushes).
- **Commit Behavior**: Commits made by the CI carry the `[skip ci]` flag, preventing the CI from triggering on its own commits.

## CI Rules

The following rules ensure that the CI pipeline remains functional and efficient:

- The pipeline must never be empty; it runs on the default branch for any trigger (push, API, web, schedule, or branch merge).
- If the commit reference name does not match the default branch, the job will not run.

## Additional Notes

- The prompt for the OpenAI model is constructed from the repository's file tree, README, and a sample of source files. The model is instructed to document only what is verifiable from the files and to omit any unverifiable information.
- The cost of running the model is minimized by capping the prompt length to approximately 24,000 characters, ensuring that large repositories do not incur excessive costs.
