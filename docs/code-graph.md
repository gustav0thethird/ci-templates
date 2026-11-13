# Code Graph Generation

This document describes the jobs for generating and publishing code graphs within the `ci-templates` repository. These jobs provide insights into code changes and their impact.

## Overview

The code graph generation process is defined in the `graphify.yml` file, which includes two primary jobs:

1. **graphify_impact**: This job runs on merge requests to build a graph of the changes introduced in the merge request (MR) and compares it with the published graph of the default branch. It provides insights into the files affected, hubs that have grown, and any removed symbols. This job is advisory and does not block the merge request.

2. **graphify_publish**: This job runs on the default branch and is responsible for rebuilding the graph and publishing it to a designated location (`your-group/estate-graph`). This published graph can be utilized for further analysis and insights.

## Job Details

### graphify_impact

- **Trigger**: This job is triggered on merge requests when there are changes to specific file types.
- **File Types Monitored**: The job monitors changes in various programming languages, including Python, TypeScript, JavaScript, Go, and more.
- **Functionality**:
  - It updates the graph based on the current state of the code.
  - It fetches the target branch and compares the changes against it.
  - It posts a comment summarizing the impact of the changes.

### graphify_publish

- **Trigger**: This job runs only on the default branch.
- **Functionality**:
  - It rebuilds the code graph and publishes it to the specified repository location.
  - This job ensures that the latest state of the code graph is always available for reference.

## Configuration

The following CI variables are used in the graph generation process:

| Variable           | Notes                                                                 |
|--------------------|-----------------------------------------------------------------------|
| `GRAPH_BOT_TOKEN`  | Token for the graph bot, with permissions to read and comment on MRs. |
| `DD_GITLAB_TOKEN`  | Protected token for publishing the graph, used only in default branch pipelines. |
| `GRAPHIFY_DISABLED` | Set to `1` to opt out of graph generation for a specific repository. |

## Execution Environment

Both jobs utilize a Python-based environment for executing the graph generation scripts. The environment is configured with necessary dependencies and tools to ensure smooth execution.

### Base Configuration

The base configuration for the graph jobs includes:

- **Image**: `python:3.12-slim`
- **Timeout**: 15 minutes
- **Allow Failure**: True
- **Interruptible**: True

## Conclusion

The code graph generation jobs in the `ci-templates` repository provide essential insights into code changes and their impacts. By leveraging these jobs, developers can better understand the effects of their changes on the overall codebase, facilitating informed decision-making during the development process.
