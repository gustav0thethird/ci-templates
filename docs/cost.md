# Cost Considerations

When utilizing AI for documentation generation through the `ci-templates` repository, it is essential to understand the cost implications associated with this process. The AI documentation generation is primarily facilitated by the `ai-docs.yml` configuration, which integrates with an OpenAI-compatible model to regenerate documentation based on the repository's code.

## Cost Structure

1. **Token Usage**: Each qualifying push triggers one chat completion. The prompt for the AI model is capped at approximately 24,000 characters. Given the pricing model for the `gpt-4o` variant, the cost per run is minimal, typically a fraction of a cent.

2. **Cost Efficiency**: The design of the documentation generation process is intentionally cost-aware. The following mechanisms are in place to ensure that costs remain proportional to actual code changes:
   - **Default Branch Only**: The AI documentation generation runs exclusively on the default branch, preventing unnecessary executions on feature branches.
   - **Change Detection**: The process only triggers when there are changes to the source code. Documentation or configuration-only pushes do not initiate the generation, further controlling costs.
   - **Skip CI on Own Commits**: Commits made by the CI process itself include a `[skip ci]` tag, ensuring that these do not trigger additional runs.

3. **Prompt Cap**: The character limit on the prompt is a deliberate design choice. This cap prevents large repositories from sending excessive data to the AI model, which could lead to higher costs.

## Summary

The cost implications of using AI for documentation generation in the `ci-templates` project are designed to be minimal and efficient. By limiting the execution to relevant changes and employing a capped prompt size, the system ensures that costs remain manageable while still providing valuable documentation updates.
