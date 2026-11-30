# Release compatibility

This component's declared release line is **0.2**. Owner CI checks
the tracked version policy on pull requests, main updates and tag pushes.
Patch versions advance independently and preserve the accepted package contract.

Keep any candidate metadata, the qualified artifact and its exported contract
tied to the owner build. Preserve immutable published artifacts and record
stable provenance in `releases/accepted`. See [Releasing](releasing.md) for
this repository's current publication channels.

Spanopticon consumes published component artifacts in its own [release and
qualification flow](https://github.com/hyperme-sh/spanopticon/blob/main/docs/releases.md).

Do not add required reviewers, branch protections, approval rulesets, environment
approvals, CODEOWNERS approval requirements, or release/deployment approval gates
unless the user explicitly requests that specific change. This includes production
releases. Automated tests and advisory reviews are welcome; human approval
prerequisites are not. GitHub plan upgrades are not release-adoption prerequisites.

## Artifact-backed model baseline

The accepted 0.24 baseline comes from the immutable release recorded in
`releases/accepted/provenance.json`. Its wheel bytes were checked against the
successful main-run Actions artifact and tested with the published protocol wheel.
The baseline is component-specific; it does not claim a complete coordinated
fleet release.

The candidate uses a content-addressed `urn:sha256:` identity for real built
wheel bytes. Package CI independently builds and tests those bytes and rejects
a candidate with another version, digest or exported contract. Exports include
every packaged runtime file, validator and gRPC adapter plus public root names;
this is intentionally conservative and detects implementation-only changes too.
Registry dependencies remain locked; the 0.24 protocol dependency is pinned to
an exact commit. Optional gRPC qualification remains an explicit test lane.

Original and sdist-rebuilt wheels must export identical contracts. Semantic and
provider qualification remain separate from this byte-level contract check.
Stable publication requires successful automated admission, without human
approval gates.

## Test qualification and stable acceptance

GitHub `test-<commit>` prereleases are development snapshots. Their embedded
package version does not reserve a stable version. Artifact and consumer evidence
lives under `releases/qualification`; the current wheel binding is still checked
by package CI, alongside any future explicit stable candidate. Earlier test
snapshot receipts are preserved there with an explicit non-stable classification.

The accepted bundle records the immutable stable release and its artifact
provenance. Use `releases/qualification` for development snapshots.


### Published stable distribution

The accepted record binds the existing immutable `v0.24.0` release to its actual
GitHub release ID, source revision and published asset digests. Test snapshots
remain under `releases/qualification` and do not establish stable acceptance.
Runtime deployment and coordinated consumer acceptance remain separate.
