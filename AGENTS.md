# controlplane-models

Standing operating rules live in [FyberLabs/infra/AGENTS.md](https://github.com/FyberLabs/infra/blob/main/AGENTS.md). Public roadmap and architecture live in [hyperme-sh/docs](https://github.com/hyperme-sh/docs).

## Validation

Run `bash scripts/check.sh` for source, wheel, and source-distribution checks. Use `--grpc` for the optional gRPC qualification lane. Keep public contracts, wire bytes, and package versions stable for packaging-only changes. Do not import service implementations or search parent checkouts for dependencies.

CI on this repository uses isolated workers with read-only checkout for validation jobs; container publication is the narrow step that receives registry write credentials after qualification.

## Container image

`ghcr.io/hyperme-sh/controlplane-models/runtime` is a non-root consumer image built from the qualified wheel. Main merges publish immutable `sha-<revision>` tags and `:latest` at the current main tip only. See [docs/publication/README.md](docs/publication/README.md).

## Components

This package is consumed as a version-tagged artifact. It does not import workflows or code from parent or consumer repositories.