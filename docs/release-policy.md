# Release compatibility

This component's declared release line is **0.2**. Owner CI checks
the tracked version policy on pull requests, main updates and tag pushes.
Patch versions advance independently and preserve the accepted package contract.

Use the immutable `sha-<revision>` container tag (or matching digest) to identify
a published runtime image and verify bytes. See [Releasing](releasing.md) for
registry tags on this repository.

Spanopticon consumes published component artifacts in its own [release and
qualification flow](https://github.com/hyperme-sh/spanopticon/blob/main/docs/releases.md).

Do not add required reviewers, branch protections, approval rulesets, environment
approvals, CODEOWNERS approval requirements, or release/deployment approval gates
unless the user explicitly requests that specific change. This includes production
releases. Automated tests and advisory reviews are welcome; human approval
prerequisites are not. GitHub plan upgrades are not release-adoption prerequisites.

## Artifact qualification

Package CI checks runtime models, validators and adapter behavior against the source, installed wheel and wheel rebuilt from the source distribution. The optional gRPC lane also checks the declared protocol dependency.

The archived release record preserves the original source revision and published asset digests. [Historical provenance](https://github.com/hyperme-sh/controlplane-models/blob/b3e27383cf017450773cc8bada0eab81cec7f968/releases/accepted/provenance.json)
