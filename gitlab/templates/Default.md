<!--
Title: what changes, in a few words. To cut a release when this merges, add ONE token:
  [release:patch]  fixes only
  [release:minor]  new, backwards-compatible behaviour or configuration
  [release:major]  breaking: removed/renamed config or API, manual upgrade or migration steps
No token: it merges and is listed in the next release's notes.

CI (mr_description) fails if a required section is empty, if no change type is ticked, or if a
Checklist box is unticked. Write "None" where that is the honest answer; the prompts (HTML comments)
are ignored. Copy this file to .gitlab/merge_request_templates/Default.md (GitLab) or
.github/pull_request_template.md (GitHub).
-->

## Summary

<!-- What changes, in two to four sentences, then one bullet per file or area touched:
     * `path/to/file`: what and why -->

## Why

<!-- The problem this solves, for whom, and why now. Link evidence: an issue, a log, a failing run. -->

## Ticket

<!-- Issue key or link, and its approval state. "None" only for a trivial fix. -->

## Change type

- [ ] Bug fix (reproducible; linked above)
- [ ] Security fix or hardening
- [ ] New feature or configuration (backwards-compatible)
- [ ] Breaking change (removed/renamed config or API, migration, manual upgrade step)
- [ ] Dependency or image version bump
- [ ] Infrastructure or deployment (manifests, Helm, GitOps, Terraform)
- [ ] Docs only
- [ ] CI, tests or maintenance only (no change to what gets deployed)

## Operational impact

<!-- What changes for whoever runs this. Cover each, or write "None":
     - Deploy: how it rolls out (GitOps sync, image bump, manual step), restarts, downtime.
     - Configuration and secrets: new or changed env vars, values, secrets (say where they live,
       never their values).
     - Data: migrations, schema or volume changes, backfills.
     - Security and access: permissions, network/egress, exposed endpoints.
     - Resources, cost and monitoring: CPU/memory, paid APIs, alerts or dashboards to watch. -->

## Implementation plan

<!-- How it is built and the order it lands in: approach, alternatives rejected and why, follow-ups
     split out of this MR, and what ships in which release if it spans several. -->

## Testing

<!-- What was run, where, and the result (commands, environments, links to pipelines).
     Then state plainly what was NOT tested and why. -->

## Backout plan

<!-- How to undo it after release, step by step: revert MR, rollback command, config or data to
     restore, and how long it takes. If it cannot be undone cleanly, say so here. -->

## Breaking changes

<!-- "None", or exactly what breaks and the steps a user must take. Needs [release:major]. -->

## Scope boundaries

<!-- Optional. What this deliberately does not change, known limitations, and follow-ups. -->

## Screenshots / logs

<!-- Optional. UI changes need a before/after; behaviour changes a log excerpt or run link. -->

## Checklist

- [ ] Small and focused on one problem; no unrelated refactors or drive-by changes.
- [ ] No secrets or credentials in the diff, the description or the logs.
- [ ] Tests added or updated for the changed behaviour, and the testing above is real.
- [ ] Docs and configuration comments updated for anything new or changed.
- [ ] Operational impact and backout plan reviewed by whoever will deploy it.
