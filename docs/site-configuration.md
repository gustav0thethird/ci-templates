# MkDocs Site Configuration

This document explains the configuration and navigation structure for the MkDocs documentation project associated with the `ci-templates` repository.

## Overview

The MkDocs site for the `ci-templates` project is structured to provide clear and organized access to documentation related to reusable GitLab CI building blocks for your repositories. The configuration is defined in the `mkdocs.yml` file.

## Navigation Structure

The navigation structure of the MkDocs site is defined in the `mkdocs.yml` file and includes the following sections:

- **Overview**: This section links to `index.md`, which serves as the introductory page for the documentation.
- **AI Documentation Generation**: This section links to `ai-docs.md`, detailing the process and configuration for generating documentation using AI.
- **CI/CD Pipeline Configuration**: This section links to `ci-pipeline.md`, which outlines the configuration for CI/CD pipelines.
- **Catalog Information**: This section links to `catalog-info.md`, providing information related to cataloging within the project.
- **Documentation Review Process**: This section links to `documentation-review.md`, explaining the process for reviewing documentation.
- **Merge Requests for Documentation**: This section links to `merge-requests.md`, detailing how to handle merge requests related to documentation.
- **MkDocs Site Configuration**: This section links back to this document, providing information on the site configuration itself.

## Configuration File

The primary configuration file for the MkDocs site is `mkdocs.yml`. Below is a summary of its key components:

```yaml
site_name: ci-templates
nav:
- Overview: index.md
- AI Documentation Generation: ai-docs.md
- CI/CD Pipeline Configuration: ci-pipeline.md
- Catalog Information: catalog-info.md
- Documentation Review Process: documentation-review.md
- Merge Requests for Documentation: merge-requests.md
- MkDocs Site Configuration: site-configuration.md
```

### Key Elements

- **site_name**: This specifies the name of the site as it will appear in the browser title and navigation.
- **nav**: This section defines the navigation structure of the site, listing the pages and their corresponding markdown files.

This configuration ensures that users can easily navigate through the documentation and find relevant information regarding the `ci-templates` project.
