# CI/CD Pipeline Configuration

This document outlines the CI/CD pipeline setup for generating AI documentation and mirroring to GitHub for the `ci-templates` repository.

## Overview

The CI/CD pipeline is designed to automate the generation of documentation using an OpenAI-compatible model and to maintain a mirror of the repository on GitHub. The pipeline consists of job definitions and triggers that ensure efficient and controlled execution.

## Job Definitions

### AI Documentation Generation

The job responsible for generating documentation is defined in `ai-docs.yml`. This job regenerates `docs/index.md` from the repository's code, utilizing an OpenAI model. 

#### Triggers
- **Default Branch Only**: The job runs exclusively on the default branch and does not trigger on feature branches.
- **Source Change Detection**: The job only executes when there are changes to the source code. Documentation or configuration-only pushes do not trigger the job.
- **Skip CI on Own Commits**: Commits that include `[skip ci]` do not trigger the job.

#### Configuration Variables
| Variable           | Notes                                                                 |
|--------------------|-----------------------------------------------------------------------|
| `OPENAI_API_KEY`   | Masked. The model token, seeded from Vault `secret/openai/docs`.     |
| `OPENAI_BASE_URL`  | Endpoint; defaults to `https://api.openai.com/v1`.                   |
| `OPENAI_MODEL`     | Defaults to `gpt-4o`.                                                 |
| `GITLAB_TOKEN`     | Masked. Must have permissions to push to the repository.             |

### GitHub Mirroring

The mirroring job is defined in `mirror.yml`. This job ensures that the repository is mirrored to GitHub without overwriting history.

#### Features
- **Fast-Forward Only**: The job uses a fast-forward strategy and does not overwrite or destroy the GitHub history.
- **Auto-Creation of Repository**: If the destination GitHub repository does not exist, it is created as a private repository.
- **Allow Failure**: The job allows failure for non-fast-forward pushes, reporting divergence without blocking the pipeline.

#### Configuration Variables
| Variable           | Notes                                                                 |
|--------------------|-----------------------------------------------------------------------|
| `DESTINATION_TOKEN`| Masked. A GitHub PAT with repository scope.                          |
| `GITHUB_USER`      | Defaults to `gustav0thethird`.                                        |

## Execution Flow

The CI/CD pipeline is defined in `.gitlab-ci.yml`, which includes the following components:

1. **AI Documentation Job**: This job is responsible for generating the documentation.
2. **GitHub Mirroring Job**: This job mirrors the repository to GitHub after the documentation job has completed.

### Job Dependencies
The GitHub mirroring job is configured to run after the AI documentation job and its review, ensuring that the latest documentation is mirrored.

### Rules for Execution
- The mirroring job does not execute on merge request events to prevent duplicate actions.
- The job runs on successful completion of the preceding jobs.

## Conclusion

This CI/CD pipeline configuration provides a structured approach to generating AI documentation and maintaining a mirrored repository on GitHub. The defined jobs and triggers ensure that the process is efficient and aligned with the repository's development practices.
