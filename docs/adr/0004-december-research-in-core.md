# ADR-0004 · December market experiments in core

Accepted 23 December 2026. This decision narrows the legacy boundary in [ADR-0002](0002-repository-runtime-evidence-and-archive-boundaries.md) for the December restart.

The project owner selected pycson-core as the required home for this work. Sixteen December updates had gone to the older footprints repository while core was still on its 14 December revision. To repair the gap, this change brings over the final December milestone documents, preserving their original words and recording their revision IDs. No legacy Git ancestry or remote was added. The earlier V-series remains historical. Further research updates belong here first. The footprints repository can remain unchanged.

The working market lab, its tests and the reconstruction pipeline have different inputs and guarantees. Keep the lab under research/pycson30 and maintain the original pipeline under src/pycson. Fixed release manifests and aggregate experimental results live with the lab. Large snapshots, live identifiers, per-account output, credentials and runtime state stay outside the checkout. Build workspaces into a separate directory. Use the SHA-256 manifest to identify matching private packages.

This change does not alter repository visibility, publish a Release, enable transactions or satisfy the Steam evidence milestone.
