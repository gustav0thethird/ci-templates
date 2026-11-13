# GitLab CI Configuration

This document provides an overview of the GitLab CI configuration for the `ci-templates` repository, focusing on reusable jobs and their purposes.

## Overview

The GitLab CI configuration is designed to facilitate the generation of AI documentation and to mirror repositories to GitHub while maintaining the integrity of the commit history. The configuration is primarily defined in the `.gitlab-ci.yml` file, which includes reusable templates from the `ci-templates` repository.

### Key Components

1. **AI Documentation Generation (`ai-docs.yml`)**
   - This job regenerates `docs/index.md` from a repository's code using an OpenAI-compatible model, specifically for integration with Backstage TechDocs.
   - It runs only on the default branch and is triggered by changes to the source code, excluding documentation-only or configuration-only pushes.
   - The job is designed to avoid unnecessary token usage by not running on its own commits, which carry a `[skip ci]` directive.

   **Configuration Variables:**
   - `OPENAI_API_KEY`: Masked variable for the model token.
   - `OPENAI_BASE_URL`: Endpoint for the OpenAI API, defaulting to `https://api.openai.com/v1`.
   - `OPENAI_MODEL`: Defaults to `gpt-4o`.
   - `GITLAB_TOKEN`: Masked variable that must have push access to the repository.

   The model is instructed to document only what is verifiable from the repository's files, ensuring accuracy and reliability.

2. **GitHub Mirroring (`mirror.yml`)**
   - This job is responsible for mirroring the repository to GitHub, ensuring that the GitHub history remains intact.
   - It operates under a fast-forward only policy, meaning it will not overwrite or destroy the GitHub side's history.
   - The job will create the destination repository as private if it does not already exist.

   **Configuration Variables:**
   - `DESTINATION_TOKEN`: Masked variable for a GitHub Personal Access Token with repository scope.
   - `GITHUB_USER`: Defaults to `gustav0thethird`.

   **Job Behavior:**
   - The mirroring job runs after the AI documentation jobs have completed, ensuring that GitHub receives the finalized documentation state.
   - It includes rules to prevent execution during merge request events, thus avoiding duplicate actions.

### Job Definitions

- **AI Documentation Job**
  - Defined in `ai-docs.yml`, this job is included in the main `.gitlab-ci.yml` file to automate the documentation generation process.

- **Mirroring Job**
  - Defined in `mirror.yml`, this job is also included in the main `.gitlab-ci.yml` file to handle the synchronization of the repository with GitHub.

### Conclusion

The GitLab CI configuration for the `ci-templates` repository is structured to efficiently manage the generation of documentation and the mirroring of repositories. By utilizing reusable jobs, it ensures that processes are standardized and maintainable across the your repositories.
