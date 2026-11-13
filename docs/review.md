# Documentation Review Process

This document outlines the process for reviewing the generated documentation against the codebase in the `ci-templates` repository.

## Overview

The `ci-templates` repository provides reusable GitLab CI building blocks for your repositories. The documentation is generated using an OpenAI-compatible model, which creates documentation based on the repository's code and structure.

## Documentation Generation

The documentation is regenerated from the codebase using the `ai-docs.yml` configuration file. This process is triggered under specific conditions:

- It runs only on the default branch.
- It is triggered only when there are changes to the source code; documentation or configuration-only pushes do not initiate the process.
- It does not run on its own commits, which are marked with `[skip ci]`.

The generated documentation is considered a draft and should be reviewed for accuracy.

## Review Process

The review process is facilitated by the `review-docs.py` script, which compares the committed documentation against the codebase. The script performs the following tasks:

1. **Environment Setup**: The script requires specific environment variables to function:
   - `OPENAI_API_KEY`: The API key for accessing the OpenAI model.
   - `OPENAI_BASE_URL`: The endpoint for the OpenAI API, defaulting to `https://api.openai.com/v1`.
   - `OPENAI_MODEL`: The model to be used, defaulting to `gpt-4o`.

2. **Documentation Identification**: The script identifies all Markdown files in the `docs/` directory for review.

3. **Source Code Sampling**: It collects a sample of source files to provide context for the review.

4. **Prompt Construction**: A prompt is constructed for the OpenAI model, instructing it to review the documentation against the code. The model is asked to categorize findings into:
   - **Inaccurate**: Statements in the documentation that contradict the code.
   - **Stale**: Sections of the documentation that appear outdated.
   - **Missing Coverage**: Major areas of the code that lack documentation.
   - **OK**: Accurate statements in the documentation.

5. **Review Execution**: The script sends the constructed prompt to the OpenAI model and receives a response, which is formatted into a Markdown report.

6. **Output**: The results of the review are written to `docs-review.md`, which serves as a CI artifact. The review process does not modify any documentation and does not fail the pipeline; it is marked as `allow_failure`.

## Important Notes

- The generated documentation should be treated as a draft and is not considered final until reviewed.
- The review process is designed to ensure that the documentation accurately reflects the current state of the codebase.
- Any discrepancies identified during the review should be addressed in the documentation to maintain accuracy and relevance.

By following this process, the `ci-templates` repository aims to keep its documentation aligned with the codebase, ensuring clarity and usability for users and contributors.
