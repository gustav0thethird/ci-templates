# Merge Requests for Documentation

This document outlines the process for opening merge requests (MRs) for generated documentation in the `ci-templates` repository and merging them into the default branch.

## Overview

The `ci-templates` repository includes a configuration file, `ai-docs.yml`, which regenerates `docs/index.md` from a repository's code using an OpenAI-compatible model. This process is designed to ensure that documentation reflects the current state of the codebase.

## Opening Merge Requests

1. **Triggering Documentation Generation**: 
   - The documentation generation process runs only on the default branch and is triggered by changes to the source code. 
   - It does not run for documentation-only or configuration-only pushes, nor does it trigger on its own commits (which are marked with `[skip ci]`).

2. **Merge Request Creation**:
   - The script `merge-docs-mr.py` manages the creation and merging of documentation merge requests in GitLab.
   - When documentation is generated, the script checks for an existing merge request associated with the documentation branch. If one exists, it reuses that MR instead of creating a new one. This prevents the accumulation of abandoned MRs due to conflicts.

3. **Audit Trail**:
   - Using merge requests provides an audit trail for changes made to the documentation, ensuring that all modifications are tracked and reviewed.

## Merging Merge Requests

1. **Review Process**:
   - Once a merge request is created, it should be reviewed to ensure that the generated documentation accurately reflects the codebase.
   - Reviewers should check that the documentation does not include unverifiable information or features not present in the code.

2. **Merging**:
   - After approval, the merge request can be merged into the default branch. The merge should be performed by a user with the necessary permissions.

3. **Closing Old Merge Requests**:
   - Any older merge requests that are superseded by the current documentation generation should be closed automatically by the script, as they will not contain relevant updates.

## Environment Variables

The following environment variables are required for the documentation generation and merge request process:

| Variable              | Notes                                                                 |
|-----------------------|-----------------------------------------------------------------------|
| `CI_API_V4_URL`      | GitLab API URL.                                                       |
| `CI_PROJECT_ID`      | The ID of the GitLab project.                                        |
| `CI_DEFAULT_BRANCH`   | The default branch of the repository.                                 |
| `DD_GITLAB_TOKEN`    | A personal access token for Document Duck, with API scope and merge permissions. |
| `DOC_BRANCH`         | The branch where the generated documentation is pushed.              |

## Conclusion

This process ensures that documentation is consistently updated and accurately reflects the state of the codebase. By following the outlined steps for opening and merging merge requests, contributors can maintain a clear and organized documentation workflow.
