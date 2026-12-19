# Releasing controlplane-models

This repository has no package or wheel distribution and no standalone container image. The qualified runtime image is published on main as `ghcr.io/hyperme-sh/controlplane-models/runtime:latest` (moving at the main tip) and `sha-<revision>` (immutable). Service releases are the container images of the consuming services, identified by version tag per shared infra policy.

Pull-request version policy still checks the declared version line. The owner version policy also runs on tag pushes. The former package release-channel workflow has been removed.

Public container publication and the remaining Apache repositories are tracked in [FyberLabs/infra#993](https://github.com/FyberLabs/infra/issues/993).
